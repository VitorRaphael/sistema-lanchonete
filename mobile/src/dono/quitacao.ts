/**
 * O pedido de quitação de consumo: montar, enviar e acompanhar.
 *
 * **O app nunca altera saldo.** Ele cria um *pedido* em `restaurantes/{id}/pedidos`
 * (as regras do Firestore deixam o dono só criar) e o PDV aplica, valida o saldo na
 * hora e responde no próprio pedido (`nuvem/pedidos.py`). Por isso este módulo também
 * não compara o valor com o saldo: quem sabe o saldo de verdade é o PDV, e ele recusa
 * com o motivo escrito.
 *
 * **O valor nunca vira número.** O dono digita dígitos; eles viram o texto `"12.50"`
 * por manipulação de texto, que é o formato que o PDV lê (um texto de dinheiro,
 * nunca um número de ponto flutuante).
 *
 * **Reenviar é seguro.** O id do pedido nasce uma vez por confirmação. Se o envio
 * "falhar" mas o pedido tiver chegado (a resposta que se perde no Wi-Fi), tentar de
 * novo com o mesmo id não duplica: o PDV trata cada id uma vez só.
 */

import { Firestore, doc, getDoc, setDoc } from 'firebase/firestore';

import type { PedidoDeFuncionario } from './equipe';
import { formatarReais } from './metricas';

/** Qualquer pedido que o app cria: o PDV decide pelo `tipo`. */
export type PedidoDoApp = PedidoDeQuitacao | PedidoDeFuncionario;

export const TIPO_DO_PEDIDO = 'QUITACAO_CONSUMO';
/** R$ 999.999,99: o teto do teclado, para o campo nunca virar um número absurdo. */
export const MAXIMO_DE_DIGITOS = 8;

export type ModoDaQuitacao = 'TOTAL' | 'PARCIAL';

// ---------------------------------------------------------------------------
// O valor digitado
// ---------------------------------------------------------------------------

/** `"1250"` → `"12.50"`; `"5"` → `"0.05"`; vazio ou só zeros → `null`. Só texto. */
export function digitosParaValor(digitos: string): string | null {
  if (!/^\d+$/.test(digitos)) return null;
  const limpos = digitos.replace(/^0+/, '');
  if (limpos === '') return null;
  const completos = limpos.padStart(3, '0');
  return `${completos.slice(0, -2)}.${completos.slice(-2)}`;
}

/** O que o campo mostra enquanto o dono digita: `"R$ 12,50"` (e `"R$ 0,00"` vazio). */
export function digitosParaTela(digitos: string): string {
  return formatarReais(digitosParaValor(digitos) ?? '0.00');
}

// ---------------------------------------------------------------------------
// O pedido
// ---------------------------------------------------------------------------

export type DadosDoPedido = {
  funcionarioId: number;
  funcionarioNome: string;
  modo: ModoDaQuitacao;
  /** Só no PARCIAL: os dígitos que o dono digitou. */
  digitos?: string;
  /** O e-mail do dono: quem pediu, para a auditoria. */
  email: string;
};

export type PedidoDeQuitacao = {
  tipo: typeof TIPO_DO_PEDIDO;
  status: 'PENDENTE';
  funcionario_id: number;
  funcionario_nome: string;
  modo: ModoDaQuitacao;
  valor: string | null;
  criado_em: string;
  criado_por: string;
};

export type ResultadoDaMontagem =
  | { ok: true; pedido: PedidoDeQuitacao }
  | { ok: false; mensagem: string };

export function montarPedido(dados: DadosDoPedido, agora: Date = new Date()): ResultadoDaMontagem {
  let valor: string | null = null;
  if (dados.modo === 'PARCIAL') {
    valor = digitosParaValor(dados.digitos ?? '');
    if (valor === null) return { ok: false, mensagem: 'Digite o valor que quer quitar.' };
  }
  return {
    ok: true,
    pedido: {
      tipo: TIPO_DO_PEDIDO,
      status: 'PENDENTE',
      funcionario_id: dados.funcionarioId,
      funcionario_nome: dados.funcionarioNome,
      modo: dados.modo,
      valor,
      criado_em: agora.toISOString(),
      criado_por: dados.email,
    },
  };
}

// ---------------------------------------------------------------------------
// Enviar
// ---------------------------------------------------------------------------

export type ResultadoDoEnvio = { ok: true; id: string } | { ok: false; mensagem: string };

export function mensagemDoErroDoPedido(erro: unknown): string {
  const codigo =
    typeof erro === 'object' && erro !== null && 'code' in erro
      ? String((erro as { code: unknown }).code)
      : '';
  switch (codigo) {
    case 'permission-denied':
      return 'O Firestore não aceitou o pedido. Confira se as regras de pedidos foram publicadas (docs/nuvem, seção 9).';
    case 'unavailable':
    case 'deadline-exceeded':
      return 'Sem conexão agora. O pedido não foi enviado: tente de novo quando a internet voltar.';
    case 'unauthenticated':
      return 'A sessão expirou. Entre de novo.';
    default:
      return 'Não foi possível enviar o pedido agora. Nada foi alterado.';
  }
}

/**
 * Grava o pedido. `id` é gerado por quem chama, UMA vez por confirmação.
 *
 * Se o `setDoc` falhar, confere se o documento existe: um pedido que chegou mas cuja
 * resposta se perdeu NÃO é um erro, e dizer "não enviado" levaria o dono a enviar de novo.
 */
export async function enviarPedido(
  banco: Firestore,
  restauranteId: string,
  pedido: PedidoDoApp,
  id: string,
): Promise<ResultadoDoEnvio> {
  const referencia = doc(banco, 'restaurantes', restauranteId, 'pedidos', id);
  try {
    await setDoc(referencia, pedido);
    return { ok: true, id };
  } catch (erro) {
    try {
      if ((await getDoc(referencia)).exists()) return { ok: true, id };
    } catch {
      // sem conexão para conferir: vale o erro original
    }
    return { ok: false, mensagem: mensagemDoErroDoPedido(erro) };
  }
}

// ---------------------------------------------------------------------------
// Acompanhar
// ---------------------------------------------------------------------------

export type RespostaDoPedido = {
  status: 'APLICADO' | 'RECUSADO';
  motivo: string | null;
  valorAplicado: string | null;
  saldoDepois: string | null;
};

export function lerResposta(dados: unknown): RespostaDoPedido | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  if (t.status !== 'APLICADO' && t.status !== 'RECUSADO') return null;
  const t2 = (k: string) => (typeof t[k] === 'string' ? (t[k] as string) : null);
  return {
    status: t.status,
    motivo: t2('motivo'),
    valorAplicado: t2('valor_aplicado'),
    saldoDepois: t2('saldo_depois'),
  };
}

export type DesfechoDoPedido =
  | { nome: 'RESPONDIDO'; resposta: RespostaDoPedido }
  /** O PDV não respondeu no prazo: o pedido continua na fila. NÃO é erro, e NÃO é para reenviar. */
  | { nome: 'SEM_RESPOSTA' }
  | { nome: 'CANCELADO' };

export type OpcoesDeAcompanhamento = {
  intervaloMs?: number;
  limiteMs?: number;
  /** `true` quando a tela saiu: para de consultar. */
  cancelado?: () => boolean;
  /** Para os testes: não esperar de verdade. */
  esperar?: (ms: number) => Promise<void>;
  agora?: () => number;
};

const ESPERAR_DE_VERDADE = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/**
 * Consulta o pedido até o PDV responder. O PDV olha os pedidos a cada 30 s, então o
 * prazo padrão é de 3 minutos (seis voltas e folga). Errar uma consulta (internet
 * fraca) não encerra: tenta na volta seguinte.
 */
export async function acompanharPedido(
  banco: Firestore,
  restauranteId: string,
  id: string,
  opcoes: OpcoesDeAcompanhamento = {},
): Promise<DesfechoDoPedido> {
  const {
    intervaloMs = 3000,
    limiteMs = 180_000,
    cancelado = () => false,
    esperar = ESPERAR_DE_VERDADE,
    agora = Date.now,
  } = opcoes;
  const referencia = doc(banco, 'restaurantes', restauranteId, 'pedidos', id);
  const limite = agora() + limiteMs;
  while (!cancelado()) {
    try {
      const instantaneo = await getDoc(referencia);
      const resposta = instantaneo.exists() ? lerResposta(instantaneo.data()) : null;
      if (resposta !== null) return { nome: 'RESPONDIDO', resposta };
    } catch {
      // internet fraca: tenta na próxima volta
    }
    if (agora() >= limite) return { nome: 'SEM_RESPOSTA' };
    await esperar(intervaloMs);
  }
  return { nome: 'CANCELADO' };
}

/**
 * A equipe e o histórico de consumo, como o PDV os publica
 * (`nuvem/equipe.py` → `metricas/equipe`; `nuvem/consumo.py` → `consumo/mes-AAAA-MM`).
 *
 * O app só lê e mostra. Cadastrar, editar e demitir são PEDIDOS (`pedidos`), e o
 * PDV decide; demitir é desligar, e nunca apaga o histórico de quem saiu.
 */

import { Firestore, doc, getDoc } from 'firebase/firestore';

export const CARGOS = ['Gerente', 'Caixa', 'Garçom', 'Cozinha', 'Entregador'] as const;

export type FuncionarioDaEquipe = {
  id: number;
  nome: string;
  cargo: string | null;
  telefone: string | null;
  turnoHorario: string | null;
  ativo: boolean;
};

const texto = (v: unknown): string | null => (typeof v === 'string' ? v : null);

export function lerEquipe(dados: unknown): FuncionarioDaEquipe[] | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  if (!Array.isArray(t.funcionarios)) return null;
  const saida: FuncionarioDaEquipe[] = [];
  for (const bruto of t.funcionarios) {
    const f = (bruto ?? {}) as Record<string, unknown>;
    const nome = texto(f.nome);
    if (typeof f.id !== 'number' || nome === null) continue;
    saida.push({
      id: f.id,
      nome,
      cargo: texto(f.cargo),
      telefone: texto(f.telefone),
      turnoHorario: texto(f.turno_horario),
      ativo: f.ativo !== false,
    });
  }
  return saida;
}

export async function lerEquipeDaLoja(banco: Firestore, restauranteId: string): Promise<FuncionarioDaEquipe[] | null> {
  const s = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', 'equipe'));
  return s.exists() ? lerEquipe(s.data()) : null;
}

// ---------------------------------------------------------------------------
// Consumo mês a mês
// ---------------------------------------------------------------------------

export type SituacaoDaRetirada = 'ABERTO' | 'PARCIAL' | 'PAGO';

/** Uma linha do que o funcionário levou na retirada. Tudo vem pronto do PDV. */
export type ItemDaRetirada = {
  produto: string;
  quantidade: number;
  valorUnitario: string;
  /** Preço × quantidade, calculado no PDV. */
  valor: string;
  /** Quando o item foi lançado (a data da retirada, nos itens antigos). ISO sem fuso. */
  em: string;
};

export type RetiradaDoMes = {
  id: number;
  funcionarioId: number;
  nome: string;
  /** Hora da loja, ISO sem fuso. */
  em: string;
  valor: string;
  quitado: string;
  pendente: string;
  situacao: SituacaoDaRetirada;
  /** O JSON do traço da assinatura; `null` nos consumos de antes da assinatura existir. */
  assinatura: string | null;
  /** O que foi levado. Vazio nos documentos que o PDV ainda não republicou. */
  itens: ItemDaRetirada[];
};

/** O total e o em aberto de um funcionário no período, somados pelo PDV. */
export type TotalDoFuncionario = {
  funcionarioId: number;
  nome: string;
  retiradas: number;
  total: string;
  emAberto: string;
  /** 1 = quem mais consumiu no período (a ordem é do PDV). */
  pos: number;
};

export type TotaisDoDia = { total: string | null; emAberto: string | null; funcionarios: TotalDoFuncionario[] };

/**
 * Um documento `consumo/mes-AAAA-MM` ou `consumo/semana-AAAA-Www` (Fase D, 2026-11-22). Os
 * totais vêm prontos: `porFuncionario` para Semana e Mês, `porDia` para Dia; `null` nos
 * documentos que o PDV publicou antes disso (a tela mostra "—", nunca soma).
 */
export type ConsumoDoMes = {
  /** `AAAA-MM` no mês; o primeiro dia (`AAAA-MM-DD`) na semana. */
  mes: string;
  total: string | null;
  emAberto: string | null;
  porFuncionario: TotalDoFuncionario[] | null;
  porDia: Record<string, TotaisDoDia> | null;
  retiradas: RetiradaDoMes[];
};

function lerTotais(bruto: unknown): TotalDoFuncionario[] {
  if (!Array.isArray(bruto)) return [];
  const saida: TotalDoFuncionario[] = [];
  for (const b of bruto) {
    const f = (b ?? {}) as Record<string, unknown>;
    const nome = texto(f.nome);
    const total = texto(f.total);
    const emAberto = texto(f.em_aberto);
    if (typeof f.funcionario_id !== 'number' || nome === null || total === null || emAberto === null) continue;
    saida.push({
      funcionarioId: f.funcionario_id,
      nome,
      retiradas: typeof f.retiradas === 'number' ? f.retiradas : 0,
      total,
      emAberto,
      pos: typeof f.pos === 'number' ? f.pos : 0,
    });
  }
  return saida;
}

function lerPorDia(bruto: unknown): Record<string, TotaisDoDia> | null {
  if (typeof bruto !== 'object' || bruto === null || Array.isArray(bruto)) return null;
  const saida: Record<string, TotaisDoDia> = {};
  for (const [dia, valor] of Object.entries(bruto)) {
    const d = (valor ?? {}) as Record<string, unknown>;
    saida[dia] = { total: texto(d.total), emAberto: texto(d.em_aberto), funcionarios: lerTotais(d.funcionarios) };
  }
  return saida;
}

/** Item malformado é descartado; nunca derruba a leitura do mês inteiro. */
function lerItensDaRetirada(bruto: unknown): ItemDaRetirada[] {
  if (!Array.isArray(bruto)) return [];
  const itens: ItemDaRetirada[] = [];
  for (const b of bruto) {
    const i = (b ?? {}) as Record<string, unknown>;
    const produto = texto(i.produto);
    const valor = texto(i.valor);
    const em = texto(i.em);
    if (produto === null || valor === null || em === null || typeof i.quantidade !== 'number') continue;
    itens.push({ produto, quantidade: i.quantidade, valorUnitario: texto(i.valor_unitario) ?? valor, valor, em });
  }
  return itens;
}

export function lerConsumoDoMes(dados: unknown): ConsumoDoMes | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const mes = texto(t.mes) ?? texto(t.inicio);
  if (mes === null || !Array.isArray(t.retiradas)) return null;
  const retiradas: RetiradaDoMes[] = [];
  for (const bruto of t.retiradas) {
    const r = (bruto ?? {}) as Record<string, unknown>;
    const nome = texto(r.nome);
    const em = texto(r.em);
    const valor = texto(r.valor);
    if (typeof r.id !== 'number' || typeof r.funcionario_id !== 'number' || nome === null || em === null || valor === null) continue;
    const situacao: SituacaoDaRetirada = r.situacao === 'PAGO' || r.situacao === 'PARCIAL' ? r.situacao : 'ABERTO';
    retiradas.push({
      id: r.id,
      funcionarioId: r.funcionario_id,
      nome,
      em,
      valor,
      quitado: texto(r.quitado) ?? '0.00',
      pendente: texto(r.pendente) ?? valor,
      situacao,
      assinatura: texto(r.assinatura),
      itens: lerItensDaRetirada(r.itens),
    });
  }
  return {
    mes,
    total: texto(t.total),
    emAberto: texto(t.em_aberto),
    porFuncionario: Array.isArray(t.por_funcionario) ? lerTotais(t.por_funcionario) : null,
    porDia: lerPorDia(t.por_dia),
    retiradas,
  };
}

/** Um documento de consumo pelo id (`mes-AAAA-MM` ou `semana-AAAA-Www`); ausente é `null` (sem consumo, ou ainda não espelhado). */
export async function consumoPorId(banco: Firestore, restauranteId: string, id: string): Promise<ConsumoDoMes | null> {
  const s = await getDoc(doc(banco, 'restaurantes', restauranteId, 'consumo', id));
  return s.exists() ? lerConsumoDoMes(s.data()) : null;
}

// ---------------------------------------------------------------------------
// A assinatura (traço)
// ---------------------------------------------------------------------------

export type Traco = { largura: number; altura: number; tracos: [number, number][][] };

/** Lê o JSON do traço; qualquer coisa fora do formato vira `null` (a tela mostra "sem assinatura"). */
export function lerTraco(json: string | null): Traco | null {
  if (json === null) return null;
  try {
    const t = JSON.parse(json) as Record<string, unknown>;
    if (typeof t.w !== 'number' || typeof t.h !== 'number' || !Array.isArray(t.tracos)) return null;
    const tracos = (t.tracos as unknown[])
      .map((linha) =>
        Array.isArray(linha)
          ? (linha as unknown[]).filter(
              (p): p is [number, number] => Array.isArray(p) && typeof p[0] === 'number' && typeof p[1] === 'number',
            )
          : [],
      )
      .filter((linha) => linha.length > 0);
    return tracos.length === 0 ? null : { largura: t.w, altura: t.h, tracos };
  } catch {
    return null;
  }
}

/** O atributo `d` de um `<Path>`: um `M x y L x y …` por traço. */
export function caminhoDoTraco(linha: [number, number][]): string {
  return linha.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x} ${y}`).join(' ');
}

// ---------------------------------------------------------------------------
// Os pedidos de funcionário
// ---------------------------------------------------------------------------

export type PedidoDeFuncionario = {
  tipo: 'FUNCIONARIO_CRIAR' | 'FUNCIONARIO_EDITAR' | 'FUNCIONARIO_DEMITIR';
  status: 'PENDENTE';
  funcionario_id?: number;
  nome?: string;
  cargo?: string | null;
  telefone?: string | null;
  turno_horario?: string | null;
  criado_em: string;
  criado_por: string;
};

export type DadosDoCadastro = { nome: string; cargo: string | null; telefone: string; turno: string };

export type MontagemDoPedido = { ok: true; pedido: PedidoDeFuncionario } | { ok: false; mensagem: string };

function vazioParaNulo(v: string): string | null {
  const t = v.trim();
  return t === '' ? null : t;
}

export function pedidoDeCadastro(
  dados: DadosDoCadastro,
  email: string,
  funcionarioId: number | null,
  agora: Date = new Date(),
): MontagemDoPedido {
  const nome = dados.nome.trim();
  if (nome === '') return { ok: false, mensagem: 'Informe o nome do funcionário.' };
  return {
    ok: true,
    pedido: {
      tipo: funcionarioId === null ? 'FUNCIONARIO_CRIAR' : 'FUNCIONARIO_EDITAR',
      status: 'PENDENTE',
      ...(funcionarioId === null ? {} : { funcionario_id: funcionarioId }),
      nome,
      cargo: dados.cargo,
      telefone: vazioParaNulo(dados.telefone),
      turno_horario: vazioParaNulo(dados.turno),
      criado_em: agora.toISOString(),
      criado_por: email,
    },
  };
}

export function pedidoDeDemissao(funcionarioId: number, email: string, agora: Date = new Date()): PedidoDeFuncionario {
  return {
    tipo: 'FUNCIONARIO_DEMITIR',
    status: 'PENDENTE',
    funcionario_id: funcionarioId,
    criado_em: agora.toISOString(),
    criado_por: email,
  };
}

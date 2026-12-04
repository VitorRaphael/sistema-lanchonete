/**
 * A leitura das vendas espelhadas — aba Vendas do app do dono.
 *
 * Cada venda é um documento de `restaurantes/{id}/vendas` que o PDV montou
 * inteiro (itens, pagamentos, cancelamento com motivo). O app só lê e mostra:
 * todo dinheiro continua `string`, e nenhuma soma acontece aqui.
 *
 * **Duas consultas, e por quê.** Venda fechada tem `fechada_em` e venda
 * cancelada tem `cancelada_em` (e não o outro). Uma consulta por campo, cada
 * uma com faixa e ordem no MESMO campo, é o que o Firestore atende sem índice
 * composto — e o cancelamento é justamente o que o dono quer ver de longe.
 */

import {
  Firestore,
  collection,
  getDocs,
  limit,
  orderBy,
  query,
  where,
} from 'firebase/firestore';

import { mensagemDoErroDaNuvem } from './nuvem';

/** Teto por consulta. Um dia de food truck não chega perto; se chegar, a tela avisa. */
export const LIMITE_POR_CONSULTA = 100;

export type ItemDaVenda = {
  produto: string;
  quantidade: number;
  precoUnitario: string | null;
  total: string | null;
  cancelado: boolean;
  observacao: string | null;
  motivoCancelamento: string | null;
};

export type PagamentoDaVenda = {
  forma: string;
  valor: string | null;
  troco: string | null;
  funcionarioConsumo: string | null;
};

export type VendaDoEspelho = {
  id: string;
  cancelada: boolean;
  mesa: number | null;
  atendente: string | null;
  operador: string | null;
  /** Hora da loja: `fechada_em` ou, na cancelada, `cancelada_em`. */
  quando: string | null;
  motivoCancelamento: string | null;
  valorBruto: string | null;
  valorDesconto: string | null;
  valorTotal: string | null;
  itens: ItemDaVenda[];
  pagamentos: PagamentoDaVenda[];
};

function texto(valor: unknown): string | null {
  return typeof valor === 'string' ? valor : null;
}

function numero(valor: unknown): number | null {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : null;
}

function lerItem(bruto: unknown): ItemDaVenda | null {
  const i = (bruto ?? null) as Record<string, unknown> | null;
  if (i === null || typeof i !== 'object') return null;
  return {
    produto: texto(i.produto) ?? '(item sem nome)',
    quantidade: numero(i.quantidade) ?? 0,
    precoUnitario: texto(i.preco_unitario),
    total: texto(i.total),
    cancelado: i.cancelado === true,
    observacao: texto(i.observacao),
    motivoCancelamento: texto(i.motivo_cancelamento),
  };
}

function lerPagamento(bruto: unknown): PagamentoDaVenda | null {
  const p = (bruto ?? null) as Record<string, unknown> | null;
  const forma = p === null ? null : texto(p.forma);
  if (p === null || forma === null) return null;
  return {
    forma,
    valor: texto(p.valor),
    troco: texto(p.troco),
    funcionarioConsumo: texto(p.funcionario_consumo),
  };
}

/** Lê um documento de venda; sem o `valor_total` ele não é uma venda que se possa mostrar. */
export function lerVenda(id: string, dados: unknown): VendaDoEspelho | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const cancelada = t.status === 'CANCELADA';
  const valorTotal = texto(t.valor_total);
  if (valorTotal === null) return null;
  return {
    id,
    cancelada,
    mesa: numero(t.mesa),
    atendente: texto(t.atendente),
    operador: texto(t.operador),
    quando: cancelada ? texto(t.cancelada_em) : texto(t.fechada_em),
    motivoCancelamento: texto(t.motivo_cancelamento),
    valorBruto: texto(t.valor_bruto),
    valorDesconto: texto(t.valor_desconto),
    valorTotal,
    itens: Array.isArray(t.itens)
      ? t.itens.map(lerItem).filter((x): x is ItemDaVenda => x !== null)
      : [],
    pagamentos: Array.isArray(t.pagamentos)
      ? t.pagamentos.map(lerPagamento).filter((x): x is PagamentoDaVenda => x !== null)
      : [],
  };
}

/** `"2026-10-31"` → `"2026-11-01"`. Calendário, não dinheiro. */
export function diaSeguinte(dia: string): string {
  const [a, m, d] = dia.split('-').map(Number);
  const proximo = new Date(a, m - 1, d + 1);
  const mes = String(proximo.getMonth() + 1).padStart(2, '0');
  const diaDoMes = String(proximo.getDate()).padStart(2, '0');
  return `${proximo.getFullYear()}-${mes}-${diaDoMes}`;
}

export type ResultadoDasVendas =
  | { ok: true; vendas: VendaDoEspelho[]; cortou: boolean }
  | { ok: false; mensagem: string };

async function consultar(
  banco: Firestore,
  restauranteId: string,
  campo: 'fechada_em' | 'cancelada_em',
  dia: string,
) {
  const lidos = await getDocs(
    query(
      collection(banco, `restaurantes/${restauranteId}/vendas`),
      where(campo, '>=', `${dia}T00:00:00`),
      where(campo, '<', `${diaSeguinte(dia)}T00:00:00`),
      orderBy(campo, 'desc'),
      limit(LIMITE_POR_CONSULTA),
    ),
  );
  return lidos.docs;
}

/** As vendas do dia (fechadas e canceladas), da mais recente para a mais antiga. */
export async function vendasDoDia(
  banco: Firestore,
  restauranteId: string,
  dia: string,
): Promise<ResultadoDasVendas> {
  try {
    const [fechadas, canceladas] = await Promise.all([
      consultar(banco, restauranteId, 'fechada_em', dia),
      consultar(banco, restauranteId, 'cancelada_em', dia),
    ]);
    const vendas = [...fechadas, ...canceladas]
      .map((d) => lerVenda(d.id, d.data()))
      .filter((v): v is VendaDoEspelho => v !== null)
      // ISO-8601 ordena igual em texto e em tempo (é para isso que ele serve).
      .sort((a, b) => (b.quando ?? '').localeCompare(a.quando ?? ''));
    return {
      ok: true,
      vendas,
      cortou:
        fechadas.length >= LIMITE_POR_CONSULTA || canceladas.length >= LIMITE_POR_CONSULTA,
    };
  } catch (erro) {
    return { ok: false, mensagem: mensagemDoErroDaNuvem(erro) };
  }
}

/** Rótulo do local da venda: mesa, ou "Balcão" quando não há mesa. */
export function localDaVenda(venda: Pick<VendaDoEspelho, 'mesa'>): string {
  return venda.mesa === null ? 'Balcão' : `Mesa ${venda.mesa}`;
}

/**
 * O produto que dá rosto à venda na lista (o avatar e a primeira palavra da
 * linha de apoio): o primeiro item que não foi cancelado; numa venda toda
 * cancelada, o primeiro item. `null` sem itens.
 */
export function itemPrincipal(venda: Pick<VendaDoEspelho, 'itens'>): string | null {
  const vivo = venda.itens.find((i) => !i.cancelado) ?? venda.itens[0];
  return vivo ? vivo.produto : null;
}

/** Quantas unidades a venda levou ("2 itens"). Conta peças, não dinheiro. */
export function unidadesDaVenda(venda: Pick<VendaDoEspelho, 'itens' | 'cancelada'>): number {
  const contados = venda.cancelada ? venda.itens : venda.itens.filter((i) => !i.cancelado);
  return contados.reduce((total, i) => total + i.quantidade, 0);
}

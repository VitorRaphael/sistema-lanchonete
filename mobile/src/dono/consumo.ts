/**
 * O consumo em aberto dos funcionários, como o PDV o publica
 * (`nuvem/consumo.py` → `restaurantes/{id}/consumo/em_aberto`).
 *
 * O app só lê e mostra: quem calcula saldo é o PDV, e o app nem soma as retiradas.
 * Também lê os pedidos de quitação que ainda esperam o PDV (`pedidos` com
 * `status == "PENDENTE"`), só para impedir um segundo pedido para a mesma pessoa
 * enquanto o primeiro não foi aplicado — dois "quitar tudo" seguidos são o jeito
 * mais fácil de quitar duas vezes sem querer.
 */

import { Firestore, collection, doc, getDoc, getDocs, query, where } from 'firebase/firestore';

export type RetiradaEmAberto = {
  id: number;
  em: string | null;
  valor: string;
  quitado: string;
  pendente: string;
};

export type FuncionarioEmAberto = {
  funcionarioId: number;
  nome: string;
  ativo: boolean;
  saldo: string;
  retiradas: RetiradaEmAberto[];
  /** Retiradas que ficaram fora da lista (o saldo sempre cobre todas). */
  retiradasOmitidas: number;
};

export type ConsumoEmAberto = {
  geradoEm: string | null;
  totalEmAberto: string;
  funcionarios: FuncionarioEmAberto[];
};

function texto(valor: unknown): string | null {
  return typeof valor === 'string' ? valor : null;
}

function inteiro(valor: unknown): number {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : 0;
}

function lerRetirada(bruto: unknown): RetiradaEmAberto | null {
  const r = (bruto ?? null) as Record<string, unknown> | null;
  if (r === null || typeof r !== 'object') return null;
  const valor = texto(r.valor);
  const pendente = texto(r.pendente);
  if (typeof r.id !== 'number' || valor === null || pendente === null) return null;
  return { id: r.id, em: texto(r.em), valor, quitado: texto(r.quitado) ?? '0.00', pendente };
}

function lerFuncionario(bruto: unknown): FuncionarioEmAberto | null {
  const f = (bruto ?? null) as Record<string, unknown> | null;
  if (f === null || typeof f !== 'object') return null;
  const nome = texto(f.nome);
  const saldo = texto(f.saldo);
  // O id é o que vai no pedido: sem ele não há como quitar, então a linha não existe.
  if (typeof f.funcionario_id !== 'number' || nome === null || saldo === null) return null;
  const retiradas = Array.isArray(f.retiradas)
    ? f.retiradas.map(lerRetirada).filter((x): x is RetiradaEmAberto => x !== null)
    : [];
  return {
    funcionarioId: f.funcionario_id,
    nome,
    ativo: f.ativo !== false,
    saldo,
    retiradas,
    retiradasOmitidas: inteiro(f.retiradas_omitidas),
  };
}

/** Lê `consumo/em_aberto`. Sem a lista de funcionários ou o total, não é um documento do PDV. */
export function lerConsumoEmAberto(dados: unknown): ConsumoEmAberto | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const total = texto(t.total_em_aberto);
  if (total === null || !Array.isArray(t.funcionarios)) return null;
  return {
    geradoEm: texto(t.gerado_em),
    totalEmAberto: total,
    funcionarios: t.funcionarios.map(lerFuncionario).filter((x): x is FuncionarioEmAberto => x !== null),
  };
}

export async function lerConsumoDaLoja(
  banco: Firestore,
  restauranteId: string,
): Promise<ConsumoEmAberto | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'consumo', 'em_aberto'));
  return instantaneo.exists() ? lerConsumoEmAberto(instantaneo.data()) : null;
}

/** Os funcionários que já têm um pedido de quitação esperando o PDV. */
export async function funcionariosComPedidoPendente(
  banco: Firestore,
  restauranteId: string,
): Promise<number[]> {
  const lidos = await getDocs(
    query(collection(banco, 'restaurantes', restauranteId, 'pedidos'), where('status', '==', 'PENDENTE')),
  );
  const ids = new Set<number>();
  for (const d of lidos.docs) {
    const dados = d.data() as Record<string, unknown>;
    if (dados.tipo === 'QUITACAO_CONSUMO' && typeof dados.funcionario_id === 'number') {
      ids.add(dados.funcionario_id);
    }
  }
  return [...ids];
}

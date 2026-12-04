/**
 * O estoque de DEMONSTRAÇÃO do app da dona.
 *
 * **Só para a apresentação.** O estoque de verdade é a Fase 2: mora no caixa
 * (livro-razão, reserva, mínimo, item que sai do ar sozinho) e chega ao app
 * pela nuvem. Aqui os saldos são de exemplo e os movimentos ficam guardados só
 * neste celular (AsyncStorage), para a dona ver como vai ser: saldo atual, o que
 * está abaixo do mínimo e a entrada ou o ajuste sempre como diferença ("+24").
 *
 * As regras que já valem aqui são as do escopo, para a demo não prometer nada
 * diferente do produto:
 * - estoque nunca negativo (D06): um ajuste que deixaria o saldo abaixo de zero
 *   é recusado;
 * - só produto vendido como unidade (D07): salgado do expositor, bebida e doce.
 *   O que vai para a chapa não tem estoque na V1.
 */

import AsyncStorage from '@react-native-async-storage/async-storage';

export type ItemDoEstoque = {
  nome: string;
  categoria: string;
  saldo: number;
  minimo: number;
};

export type Movimento = {
  nome: string;
  /** A diferença registrada: `+24` numa entrada, `-2` num ajuste. */
  delta: number;
  tipo: 'ENTRADA' | 'AJUSTE';
  /** ISO 8601. */
  em: string;
};

export type EstoqueDemo = { itens: ItemDoEstoque[]; movimentos: Movimento[] };

export type Situacao = 'OK' | 'BAIXO' | 'ESGOTADO';

/** Os itens de unidade do cardápio de demonstração do caixa (`repository/seed.py`). */
export const ESTOQUE_INICIAL: readonly ItemDoEstoque[] = [
  { nome: 'Coxinha', categoria: 'Salgados', saldo: 34, minimo: 10 },
  { nome: 'Esfiha de carne', categoria: 'Salgados', saldo: 18, minimo: 8 },
  { nome: 'Enroladinho de salsicha', categoria: 'Salgados', saldo: 6, minimo: 8 },
  { nome: 'Empada de frango', categoria: 'Salgados', saldo: 12, minimo: 6 },
  { nome: 'Pão de queijo', categoria: 'Salgados', saldo: 40, minimo: 15 },
  { nome: 'Guaracamp', categoria: 'Bebidas', saldo: 48, minimo: 24 },
  { nome: 'Água sem gás 500 ml', categoria: 'Bebidas', saldo: 30, minimo: 12 },
  { nome: 'Água com gás 500 ml', categoria: 'Bebidas', saldo: 9, minimo: 12 },
  { nome: 'Refrigerante lata Coca-Cola', categoria: 'Bebidas', saldo: 26, minimo: 12 },
  { nome: 'Refrigerante lata Guaraná', categoria: 'Bebidas', saldo: 0, minimo: 12 },
  { nome: 'Refrigerante lata Coca-Cola Zero', categoria: 'Bebidas', saldo: 14, minimo: 6 },
  { nome: 'Suco de laranja 300 ml', categoria: 'Bebidas', saldo: 11, minimo: 6 },
  { nome: 'Bolo de pote', categoria: 'Doces', saldo: 7, minimo: 4 },
  { nome: 'Brigadeiro', categoria: 'Doces', saldo: 25, minimo: 10 },
  { nome: 'Barra de cereal', categoria: 'Doces', saldo: 3, minimo: 6 },
];

/** Ao chegar no mínimo o item sai do ar no totem (D06); zerado, está esgotado. */
export function situacao(item: ItemDoEstoque): Situacao {
  if (item.saldo <= 0) return 'ESGOTADO';
  if (item.saldo <= item.minimo) return 'BAIXO';
  return 'OK';
}

export function novoEstoque(): EstoqueDemo {
  return { itens: ESTOQUE_INICIAL.map((i) => ({ ...i })), movimentos: [] };
}

export type ResultadoDoMovimento = { ok: true; estoque: EstoqueDemo } | { ok: false; motivo: string };

/** Registra uma entrada (delta > 0) ou um ajuste (delta ≠ 0), sempre como diferença. */
export function registrar(
  estoque: EstoqueDemo,
  nome: string,
  delta: number,
  tipo: Movimento['tipo'],
  agora: Date = new Date(),
): ResultadoDoMovimento {
  if (!Number.isInteger(delta) || delta === 0) return { ok: false, motivo: 'Informe quantas unidades.' };
  if (tipo === 'ENTRADA' && delta < 0) return { ok: false, motivo: 'Entrada é sempre para mais. Para tirar, use o ajuste.' };
  const item = estoque.itens.find((i) => i.nome === nome);
  if (!item) return { ok: false, motivo: 'Produto não encontrado.' };
  if (item.saldo + delta < 0) {
    return { ok: false, motivo: `O estoque não fica negativo: há ${item.saldo} ${item.saldo === 1 ? 'unidade' : 'unidades'}.` };
  }
  return {
    ok: true,
    estoque: {
      itens: estoque.itens.map((i) => (i.nome === nome ? { ...i, saldo: i.saldo + delta } : i)),
      movimentos: [{ nome, delta, tipo, em: agora.toISOString() }, ...estoque.movimentos].slice(0, 50),
    },
  };
}

export function resumo(estoque: EstoqueDemo) {
  const baixos = estoque.itens.filter((i) => situacao(i) === 'BAIXO').length;
  const esgotados = estoque.itens.filter((i) => situacao(i) === 'ESGOTADO').length;
  return { baixos, esgotados, total: estoque.itens.length };
}

export function textoDoDelta(delta: number): string {
  return delta > 0 ? `+${delta}` : `${delta}`;
}

const CHAVE = 'estoque_demo_v1';

export async function carregarEstoque(): Promise<EstoqueDemo> {
  try {
    const bruto = await AsyncStorage.getItem(CHAVE);
    if (!bruto) return novoEstoque();
    const lido = JSON.parse(bruto) as EstoqueDemo;
    if (!Array.isArray(lido.itens) || !Array.isArray(lido.movimentos)) return novoEstoque();
    return lido;
  } catch {
    return novoEstoque();
  }
}

export async function guardarEstoque(estoque: EstoqueDemo): Promise<void> {
  await AsyncStorage.setItem(CHAVE, JSON.stringify(estoque));
}

export async function recomecarEstoque(): Promise<EstoqueDemo> {
  await AsyncStorage.removeItem(CHAVE);
  return novoEstoque();
}

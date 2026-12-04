/**
 * A leitura do ranking de produtos — aba Produtos do app do dono.
 *
 * O app NÃO ordena por dinheiro: cada produto chega com a posição em cada
 * ranking (`posFaturamento`, `posQuantidade`, `posLucro`, inteiros), e aqui só
 * se ordena por esse inteiro. Este módulo escolhe palavras.
 */

import { ProdutoDoRanking } from './metricas';

export type Criterio = 'quantidade' | 'faturamento' | 'lucro';

/** Os produtos na ordem do critério. Sem posição de lucro, o produto fica de fora. */
export function ordenarPor(produtos: ProdutoDoRanking[], criterio: Criterio): ProdutoDoRanking[] {
  const posicao = (p: ProdutoDoRanking): number | null =>
    criterio === 'quantidade' ? p.posQuantidade : criterio === 'faturamento' ? p.posFaturamento : p.posLucro;
  return produtos
    .filter((p) => posicao(p) !== null)
    .sort((a, b) => (posicao(a) as number) - (posicao(b) as number));
}

/** `"12.5"` → `"12,5%"`. Texto, sem conta. */
export function mostrarPorcentagem(valor: string | null): string {
  return valor === null ? '—' : `${valor.replace('.', ',')}%`;
}

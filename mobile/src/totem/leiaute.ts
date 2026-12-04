/**
 * O leiaute do cardápio do totem pelo tamanho REAL da tela (2026-11-26).
 *
 * O quiosque só trava em paisagem quando o menor lado tem 600 dp ou mais
 * (`quiosque.ts`): num aparelho menor o totem fica em pé, e as três colunas
 * fixas (trilho + grade + sacola) esmagavam a grade em cartões de 60 dp com o
 * preço quebrado. Daqui sai quanto espaço cada parte ganha.
 */

/** Com menos que isto de largura a sacola sai da lateral e vira barra embaixo. */
export const LARGURA_PARA_SACOLA_FIXA = 1000;
/** Com menos que isto a folha do lanche empilha a foto em cima das opções. */
export const LARGURA_PARA_FOLHA_LADO_A_LADO = 860;

export const LARGURA_DA_SACOLA = 330;
export const ESPACO_ENTRE_CARTOES = 14;
const LARGURA_MINIMA_DO_CARTAO = 180;
const MAXIMO_DE_COLUNAS = 4;

export type LeiauteDoCardapio = {
  sacolaFixa: boolean;
  larguraDoTrilho: number;
};

export function leiauteDoCardapio(larguraDaTela: number): LeiauteDoCardapio {
  return {
    sacolaFixa: larguraDaTela >= LARGURA_PARA_SACOLA_FIXA,
    larguraDoTrilho: larguraDaTela >= 900 ? 200 : 136,
  };
}

/** Quantas colunas cabem na grade sem o cartão ficar menor que o mínimo. */
export function colunasDaGrade(larguraDaGrade: number): number {
  const cabem = Math.floor(
    (larguraDaGrade + ESPACO_ENTRE_CARTOES) / (LARGURA_MINIMA_DO_CARTAO + ESPACO_ENTRE_CARTOES),
  );
  return Math.max(1, Math.min(MAXIMO_DE_COLUNAS, cabem));
}

/** A largura exata de cada cartão, para a última linha não esticar. */
export function larguraDoCartao(larguraDaGrade: number, colunas: number): number {
  return Math.floor((larguraDaGrade - ESPACO_ENTRE_CARTOES * (colunas - 1)) / colunas);
}

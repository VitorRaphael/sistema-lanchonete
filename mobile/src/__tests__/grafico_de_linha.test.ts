/** O gráfico de linha corta nos dias sem documento: ausência não é "não vendeu". */

import { trechos } from '../telas/GraficoDeLinha';

// O jest sobe o mock antes do import mesmo escrito aqui embaixo.
jest.mock('react-native-svg', () => ({}));

const p = (dia: string, valor: string | null, altura: number) => ({ dia, valor, altura });

describe('trechos', () => {
  it('dias seguidos com dado viram uma linha só', () => {
    expect(trechos([p('a', '1.00', 10), p('b', '2.00', 20)])).toEqual([
      [
        { i: 0, altura: 10 },
        { i: 1, altura: 20 },
      ],
    ]);
  });

  it('um dia sem documento quebra a linha em dois trechos, guardando a posição de cada dia', () => {
    const t = trechos([p('a', '1.00', 10), p('b', null, 0), p('c', '3.00', 30), p('d', '0.00', 0)]);
    expect(t).toEqual([[{ i: 0, altura: 10 }], [{ i: 2, altura: 30 }, { i: 3, altura: 0 }]]);
  });

  it('dia que vendeu zero é ponto (zero é dado); sem nenhum dado, nenhum trecho', () => {
    expect(trechos([p('a', '0.00', 0)])).toEqual([[{ i: 0, altura: 0 }]]);
    expect(trechos([p('a', null, 0), p('b', null, 0)])).toEqual([]);
  });
});

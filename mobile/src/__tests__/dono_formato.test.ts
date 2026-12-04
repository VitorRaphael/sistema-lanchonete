/** Datas, iniciais e o número da venda do layout de 2026-11-01. Só texto: nenhum dinheiro passa aqui. */

import { dataCurta, diaDaSemanaCurto, diaEMes, iniciais, instanteCurto, numeroDaVenda } from '../dono/formato';

describe('datas', () => {
  it('escreve a data no formato daqui', () => {
    expect(dataCurta('2026-10-31')).toBe('31/10/2026');
    expect(diaEMes('2026-10-31')).toBe('31/10');
  });

  it('a "Última atualização" leva data e hora da loja, sem fuso', () => {
    expect(instanteCurto('2026-11-01T07:08:33')).toBe('01/11/2026 07:08');
    expect(instanteCurto('2026-11-01')).toBe('01/11/2026');
    expect(instanteCurto(null)).toBeNull();
    expect(instanteCurto('lixo')).toBeNull();
  });

  it('texto torto volta como veio, nunca "undefined"', () => {
    expect(dataCurta('ontem')).toBe('ontem');
    expect(diaDaSemanaCurto('ontem')).toBe('ontem');
  });

  it('o dia da semana do eixo do gráfico vem do calendário', () => {
    expect(diaDaSemanaCurto('2026-11-01')).toBe('Dom');
    expect(diaDaSemanaCurto('2026-10-26')).toBe('Seg');
    expect(diaDaSemanaCurto('2026-10-31')).toBe('Sáb');
  });
});

describe('iniciais', () => {
  it('primeira e última palavra, como "SL" de Scooby Lanches', () => {
    expect(iniciais('Scooby Lanches')).toBe('SL');
    expect(iniciais('Bar do Zé da Esquina')).toBe('BE');
    expect(iniciais('Ana')).toBe('A');
  });

  it('o avatar do produto usa só a primeira', () => {
    expect(iniciais('X-Bacon', 1)).toBe('X');
    expect(iniciais('  água mineral ', 1)).toBe('Á');
  });

  it('nome vazio ou só símbolos vira "?"', () => {
    expect(iniciais('')).toBe('?');
    expect(iniciais('— ·')).toBe('?');
  });
});

describe('numeroDaVenda', () => {
  it('tira o número do id do espelho', () => {
    expect(numeroDaVenda('venda-768')).toBe('768');
    expect(numeroDaVenda('sem-numero')).toBe('sem-numero');
  });
});

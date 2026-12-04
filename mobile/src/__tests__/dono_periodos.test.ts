/**
 * O calendário das telas navegáveis (Fase D, 2026-11-22): só datas e rótulos. Cada escolha
 * (dia, semana ISO, mês) é UM documento que o PDV publica pronto; o app não soma nada.
 */

import * as periodos from '../dono/periodos';
import {
  diasAteHoje,
  diasDoMes,
  idDoDocumento,
  moverMes,
  moverSemana,
  rotuloDaSemana,
  rotuloDoMes,
  segundaDaSemana,
} from '../dono/periodos';

describe('calendário', () => {
  it('navega entre meses atravessando o ano', () => {
    expect(moverMes('2026-01', -1)).toBe('2025-12');
    expect(moverMes('2026-12', 1)).toBe('2027-01');
  });
  it('conhece o tamanho do mês e só mostra dias que já passaram', () => {
    expect(diasDoMes('2028-02')).toHaveLength(29);
    expect(diasAteHoje('2026-11', new Date(2026, 10, 3))).toEqual(['2026-11-01', '2026-11-02', '2026-11-03']);
    expect(rotuloDoMes('2026-11')).toBe('Novembro 2026');
  });
});

describe('semana ISO, de segunda a domingo', () => {
  it('acha a segunda de qualquer dia, inclusive do domingo e da virada do mês', () => {
    expect(segundaDaSemana('2026-11-01')).toBe('2026-10-26'); // domingo: fecha a semana de 26/out
    expect(segundaDaSemana('2026-11-02')).toBe('2026-11-02'); // segunda
    expect(segundaDaSemana('2027-01-01')).toBe('2026-12-28'); // sexta, na virada do ano
  });
  it('navega de semana em semana atravessando mês e ano', () => {
    expect(moverSemana('2026-10-26', 1)).toBe('2026-11-02');
    expect(moverSemana('2026-01-05', -1)).toBe('2025-12-29');
  });
  it('escreve a semana com os dois dias e o mês', () => {
    expect(rotuloDaSemana('2026-11-16')).toBe('16 a 22 nov 2026');
    expect(rotuloDaSemana('2026-10-26')).toBe('26 out a 1 nov 2026');
    expect(rotuloDaSemana('2025-12-29')).toBe('29 dez 2025 a 4 jan 2026');
  });
});

describe('cada escolha é o id de um documento do PDV', () => {
  it('dia, semana e mês leem o documento do mesmo nome que o PDV grava', () => {
    expect(idDoDocumento({ tipo: 'dia', dia: '2026-11-04' }, '2026-11')).toBe('dia-2026-11-04');
    expect(idDoDocumento({ tipo: 'semana', segunda: '2026-10-26' }, '2026-11')).toBe('semana-2026-W44');
    expect(idDoDocumento({ tipo: 'semana', segunda: '2026-12-28' }, '2026-12')).toBe('semana-2026-W53');
    expect(idDoDocumento({ tipo: 'mes' }, '2026-11')).toBe('mes-2026-11');
  });

  it('não sobrou conta de dinheiro: somar, converter centavos e fatiar saíram do app', () => {
    for (const nome of ['somarDias', 'centavos', 'emDecimal', 'fatiaPct', 'diasDaSelecao']) {
      expect(nome in periodos).toBe(false);
    }
  });
});

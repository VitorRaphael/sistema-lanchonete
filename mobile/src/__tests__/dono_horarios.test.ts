/**
 * Horários no app. O que se prende: o pico e os dias fortes vêm da classe do
 * PDV (o app não compara dinheiro), classe desconhecida não vira destaque nem
 * alerta, e nenhuma frase sugere que a loja parou de vender.
 */

import {
  capitalizar,
  horaEmTexto,
  leituraDosDias,
  leituraDosHorarios,
  listarHoras,
} from '../dono/horarios';
import { lerMetricasDoDia } from '../dono/metricas';

const hora = (h: string, classe: string, extra: Record<string, unknown> = {}) => ({
  hora: h,
  vendas: classe === 'SEM_VENDA' ? 0 : 3,
  faturamento: '30.00',
  participacao_pct: '25.0',
  barra_faturamento: 50,
  barra_vendas: 50,
  pos_faturamento: classe === 'SEM_VENDA' ? null : 1,
  classe,
  ...extra,
});

const dia = (nome: string, classe: string, medio = '60.00') => ({
  dia: 0,
  nome,
  dias: 2,
  vendas: 8,
  faturamento: '120.00',
  faturamento_medio: medio,
  barra: 100,
  pos: 1,
  classe,
});

const lido = (extra: Record<string, unknown>) =>
  lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00', ...extra })!;

describe('lerMetricasDoDia: horários e dias', () => {
  it('lê as horas com a barra e a classe do PDV, dinheiro como texto', () => {
    const h = lido({ horarios: [hora('20', 'PICO')] }).horarios[0];
    expect(h).toMatchObject({ hora: '20', faturamento: '30.00', classe: 'PICO', barraFaturamento: 50, posFaturamento: 1 });
  });

  it('classe desconhecida vira NORMAL: nem destaque nem alerta inventado', () => {
    expect(lido({ horarios: [hora('20', 'TALVEZ')] }).horarios[0].classe).toBe('NORMAL');
    expect(lido({ dias_da_semana: [dia('sáb', 'XYZ')] }).diasDaSemana[0].classe).toBe('NORMAL');
  });

  it('barra fora de 0–100 é travada', () => {
    const h = lido({ horarios: [hora('20', 'PICO', { barra_faturamento: 700, barra_vendas: -1 })] }).horarios[0];
    expect([h.barraFaturamento, h.barraVendas]).toEqual([100, 0]);
  });

  it('documento antigo, sem horários, continua legível', () => {
    const m = lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00' })!;
    expect(m.horarios).toEqual([]);
    expect(m.diasDaSemana).toEqual([]);
  });

  it('hora ou dia sem os campos essenciais é descartado', () => {
    expect(lido({ horarios: [{ vendas: 2 }, null, hora('10', 'FORTE')] }).horarios).toHaveLength(1);
    expect(lido({ dias_da_semana: [{ nome: 'sáb' }] }).diasDaSemana).toEqual([]);
  });
});

describe('texto', () => {
  it('hora e lista de horas', () => {
    expect(horaEmTexto('07')).toBe('7h');
    expect(horaEmTexto('20')).toBe('20h');
    expect(listarHoras([])).toBe('');
    expect(listarHoras(['15'])).toBe('15h');
    expect(listarHoras(['15', '16'])).toBe('15h e 16h');
    expect(listarHoras(['14', '15', '16'])).toBe('14h, 15h e 16h');
  });

  it('capitaliza para abrir frase', () => {
    expect(capitalizar('sáb')).toBe('Sáb');
  });
});

describe('leituraDosHorarios', () => {
  const horarios = lido({
    horarios: [
      hora('12', 'FRACA'),
      hora('13', 'SEM_VENDA'),
      hora('19', 'FORTE'),
      hora('20', 'PICO', { participacao_pct: '33.3' }),
      hora('21', 'NORMAL'),
    ],
  }).horarios;

  it('acha o pico, as fortes, as fracas e as paradas pela classe', () => {
    const l = leituraDosHorarios(horarios);
    expect(l.pico?.hora).toBe('20');
    expect(l.fortes).toEqual(['19']);
    expect(l.fracas).toEqual(['12']);
    expect(l.paradas).toEqual(['13']);
  });

  it('as frases usam a participação do PDV e dão uma ação', () => {
    const f = leituraDosHorarios(horarios).frases;
    expect(f[0]).toBe('O pico é às 20h, com 33,3% do faturamento.');
    expect(f).toContain('Prepare os ingredientes e a equipe antes das 20h.');
    expect(f.join(' ')).toMatch(/Horas mais fracas: 12h/);
    expect(f).toContain('Sem nenhuma venda às 13h.');
  });

  it('sem pico não inventa frase', () => {
    expect(leituraDosHorarios([]).frases).toEqual([]);
    expect(leituraDosHorarios([]).pico).toBeNull();
  });

  it('nenhuma frase sugere que a loja parou de vender', () => {
    for (const f of leituraDosHorarios(horarios).frases) expect(f).not.toMatch(/parou|fechou a loja|sem vender/i);
  });
});

describe('leituraDosDias', () => {
  it('melhor e mais fraco, pela média do PDV', () => {
    const dias = lido({
      dias_da_semana: [dia('dom', 'MELHOR', '100.00'), dia('sex', 'NORMAL'), dia('sáb', 'FRACO', '10.00')],
    }).diasDaSemana;
    expect(leituraDosDias(dias)).toEqual([
      'Dom é o dia mais forte: média de R$ 100,00 por dia.',
      'Sáb é o mais fraco, com média de R$ 10,00 por dia.',
    ]);
  });

  it('sem dias da semana, sem frase', () => {
    expect(leituraDosDias([])).toEqual([]);
  });
});

/**
 * A leitura dos agregados do dia. O que esta suíte prende: dinheiro continua
 * texto, dia sem documento não vira zero, e documento torto não vira NaN.
 */

import {
  lerComparativo,
  diaEmTexto,
  formatarReais,
  formatarReaisCompacto,
  horaDoInstante,
  idDaSemana,
  idDoMes,
  lerMetricasDoDia,
  metricasDosDias,
  nomeDaForma,
  ultimosDias,
} from '../dono/metricas';

const mockPegarDoc = jest.fn();
jest.mock('firebase/firestore', () => ({
  doc: (_b: unknown, ...partes: string[]) => ({ caminho: partes.join('/') }),
  getDoc: (ref: unknown) => mockPegarDoc(ref),
}));

const COMPLETO = {
  dia: '2026-10-30',
  gerado_em: '2026-10-30T23:00:00',
  vendas_fechadas: 3,
  vendas_canceladas: 1,
  faturamento: '1234.50',
  ticket_medio: '411.50',
  lucro_itens: '500.00',
  itens_com_custo: 8,
  itens_sem_custo: 2,
  pagamentos: { DINHEIRO: '200.00', PIX: '1034.50', LIXO: 7 },
};

describe('lerMetricasDoDia', () => {
  it('lê o documento do PDV e mantém o dinheiro como texto', () => {
    const m = lerMetricasDoDia(COMPLETO);
    expect(m?.faturamento).toBe('1234.50');
    expect(m?.lucroItens).toBe('500.00');
    expect(m?.vendasFechadas).toBe(3);
    expect(m?.pagamentos).toEqual({ DINHEIRO: '200.00', PIX: '1034.50' });
  });

  it('recusa documento sem dia ou sem faturamento', () => {
    expect(lerMetricasDoDia({})).toBeNull();
    expect(lerMetricasDoDia(null)).toBeNull();
    expect(lerMetricasDoDia({ dia: '2026-10-30' })).toBeNull();
  });

  it('contagem torta vira 0, nunca NaN', () => {
    const m = lerMetricasDoDia({ ...COMPLETO, vendas_fechadas: 'x', itens_sem_custo: NaN });
    expect(m?.vendasFechadas).toBe(0);
    expect(m?.itensSemCusto).toBe(0);
  });

  it('ticket médio ausente continua ausente', () => {
    expect(lerMetricasDoDia({ ...COMPLETO, ticket_medio: null })?.ticketMedio).toBeNull();
  });
});

describe('dias', () => {
  it('diaEmTexto completa com zeros', () => {
    expect(diaEmTexto(new Date(2026, 0, 5))).toBe('2026-01-05');
  });

  it('ultimosDias vai do mais novo ao mais velho e atravessa o mês', () => {
    expect(ultimosDias(new Date(2026, 10, 2), 4)).toEqual([
      '2026-11-02',
      '2026-11-01',
      '2026-10-31',
      '2026-10-30',
    ]);
  });
});

describe('metricasDosDias', () => {
  beforeEach(() => mockPegarDoc.mockReset());

  it('lê um documento por dia, no caminho certo, e dia ausente é null', async () => {
    mockPegarDoc.mockImplementation(async (ref: { caminho: string }) =>
      ref.caminho.endsWith('dia-2026-10-30')
        ? { exists: () => true, data: () => COMPLETO }
        : { exists: () => false, data: () => undefined },
    );
    const lidos = await metricasDosDias({} as never, 'loja', ['2026-10-30', '2026-10-29']);
    expect(lidos['2026-10-30']?.faturamento).toBe('1234.50');
    expect(lidos['2026-10-29']).toBeNull();
    expect(mockPegarDoc.mock.calls[0][0].caminho).toBe('restaurantes/loja/metricas/dia-2026-10-30');
  });
});

describe('texto', () => {
  it('formata reais só com texto, com milhar e vírgula', () => {
    expect(formatarReais('1234.50')).toBe('R$ 1.234,50');
    expect(formatarReais('0.30')).toBe('R$ 0,30');
    expect(formatarReais('1234567.00')).toBe('R$ 1.234.567,00');
    expect(formatarReais(null)).toBe('—');
  });

  it('abrevia reais em "mil" só com texto, truncando sem arredondar', () => {
    expect(formatarReaisCompacto('30100.00')).toBe('R$ 30,1 mil');
    expect(formatarReaisCompacto('30199.99')).toBe('R$ 30,1 mil');
    expect(formatarReaisCompacto('10000')).toBe('R$ 10,0 mil');
    expect(formatarReaisCompacto('1234567.89')).toBe('R$ 1.234,5 mil');
    expect(formatarReaisCompacto('-25000.00')).toBe('-R$ 25,0 mil');
    expect(formatarReaisCompacto('9999.99')).toBe('R$ 9.999,99');
    expect(formatarReaisCompacto('0.30')).toBe('R$ 0,30');
    expect(formatarReaisCompacto(null)).toBe('—');
  });

  it('hora da loja sai do próprio texto', () => {
    expect(horaDoInstante('2026-10-30T23:05:09')).toBe('23:05');
    expect(horaDoInstante(null)).toBeNull();
  });

  it('forma desconhecida aparece como veio', () => {
    expect(nomeDaForma('PIX')).toBe('Pix');
    expect(nomeDaForma('VALE')).toBe('VALE');
  });
});

describe('semana e mês', () => {
  it('os ids batem com o PDV (semana ISO, segunda a domingo)', () => {
    expect(idDaSemana(new Date(2026, 9, 31))).toBe('semana-2026-W44'); // sábado
    expect(idDaSemana(new Date(2026, 10, 1))).toBe('semana-2026-W44'); // domingo
    expect(idDaSemana(new Date(2026, 10, 2))).toBe('semana-2026-W45'); // segunda
    expect(idDaSemana(new Date(2026, 0, 1))).toBe('semana-2026-W01');
    expect(idDaSemana(new Date(2027, 0, 1))).toBe('semana-2026-W53'); // sexta, ainda 2026
    expect(idDoMes(new Date(2026, 2, 9))).toBe('mes-2026-03');
  });

  it('documento de período usa inicio/fim no lugar de dia', () => {
    const m = lerMetricasDoDia({
      inicio: '2026-10-26',
      fim: '2026-11-01',
      faturamento: '10.00',
    });
    expect(m?.dia).toBe('2026-10-26');
    expect(m?.fim).toBe('2026-11-01');
  });
});

describe('campos do layout de 2026-11-01', () => {
  it('lê a perda por cancelamento como texto e as barras dos pagamentos como inteiro travado', () => {
    const m = lerMetricasDoDia({
      ...COMPLETO,
      valor_cancelado: '42.00',
      pagamentos_barra: { PIX: 46, DINHEIRO: 160, LIXO: 'x', NEG: -5 },
    });
    expect(m?.valorCancelado).toBe('42.00');
    expect(m?.pagamentosBarra).toEqual({ PIX: 46, DINHEIRO: 100, LIXO: 0, NEG: 0 });
  });

  it('documento de antes do layout novo: perda ausente, barras vazias, nada de NaN', () => {
    const m = lerMetricasDoDia(COMPLETO);
    expect(m?.valorCancelado).toBeNull();
    expect(m?.pagamentosBarra).toEqual({});
  });

  it('o anterior leva a perda por cancelamento quando o PDV mandou', () => {
    const m = lerMetricasDoDia({
      ...COMPLETO,
      anterior: { inicio: '2026-10-23', fim: '2026-10-23', faturamento: '10.00', valor_cancelado: '3.50' },
    });
    expect(m?.anterior?.valorCancelado).toBe('3.50');
    expect(lerMetricasDoDia({ ...COMPLETO, anterior: { inicio: '2026-10-23', fim: '2026-10-23' } })?.anterior?.valorCancelado).toBeNull();
  });
});

describe('lerComparativo', () => {
  const bruto = {
    mes: '2026-11',
    ate_dia: 15,
    metricas: [
      {
        id: 'faturamento',
        unidade: 'REAIS',
        atual: '300.00',
        anteriores: [
          { mes: '2026-10', valor: '200.00', variacao_pct: '+50.0', situacao: 'MELHOROU' },
          { mes: '2026-09', valor: null, variacao_pct: null, situacao: 'SEM_BASE' },
        ],
      },
      { id: 'desconhecida', unidade: 'QTD', atual: 1, anteriores: [] },
      {
        id: 'projecao',
        unidade: 'REAIS',
        atual: '3000.00',
        por_dia: '100.00',
        anteriores: [{ mes: '2026-10', valor: '3100.00', variacao_pct: '-3.2', situacao: 'PIOROU' }],
      },
    ],
  };

  it('lê as métricas conhecidas e descarta as outras', () => {
    const c = lerComparativo(bruto);
    expect(c?.ateDia).toBe(15);
    expect(c?.metricas).toHaveLength(2);
    const fat = c?.metricas[0];
    if (!fat) throw new Error('esperava Vendas');
    expect(fat.anteriores[0]).toMatchObject({ mes: '2026-10', variacaoPct: '+50.0', situacao: 'MELHOROU' });
    expect(fat.anteriores[1].situacao).toBe('SEM_BASE');
  });

  it('a projeção traz o total projetado, o ritmo por dia e o total de cada mês fechado', () => {
    const proj = lerComparativo(bruto)?.metricas[1];
    expect(proj).toMatchObject({ id: 'projecao', atual: '3000.00', porDia: '100.00' });
    expect(proj?.anteriores[0]).toMatchObject({ mes: '2026-10', valor: '3100.00', variacaoPct: '-3.2', situacao: 'PIOROU' });
  });

  it('sem mês ou sem lista de métricas é null', () => {
    expect(lerComparativo({})).toBeNull();
    expect(lerComparativo({ mes: '2026-11' })).toBeNull();
  });
});

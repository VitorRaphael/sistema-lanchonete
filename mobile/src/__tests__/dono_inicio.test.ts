/**
 * O que o Início lê do PDV e como fala: consultor, comparativo e gráfico.
 * Nada aqui compara dinheiro — se o teste precisar disso, o código errou.
 */

import {
  dicaDaMetrica,
  leituraDoConsultor,
  rotuloDaMetrica,
  rotuloDoAnterior,
} from '../dono/consultor';
import { lerMetricasDoDia, lerPainel, mostrarMetrica } from '../dono/metricas';

const metrica = (id: string, situacao: string, extra = {}) => ({
  id,
  unidade: 'REAIS',
  atual: '10.00',
  anterior: '8.00',
  variacao_pct: '+25.0',
  situacao,
  ...extra,
});

const doc = (consultor: unknown) => ({
  dia: '2026-10-31',
  faturamento: '10.00',
  consultor,
  anterior: { inicio: '2026-10-24', fim: '2026-10-24', faturamento: '8.00', vendas_fechadas: 3 },
});

describe('lerMetricasDoDia: anterior e consultor', () => {
  it('lê o período anterior e o consultor do PDV', () => {
    const m = lerMetricasDoDia(
      doc({ veredito: 'ATENCAO', melhoraram: 1, pioraram: 2, metricas: [metrica('faturamento', 'PIOROU')] }),
    );
    expect(m?.anterior?.faturamento).toBe('8.00');
    expect(m?.anterior?.vendasFechadas).toBe(3);
    expect(m?.consultor?.veredito).toBe('ATENCAO');
    expect(m?.consultor?.metricas[0].variacaoPct).toBe('+25.0');
  });

  it('situação que o app não conhece vira SEM_BASE, nunca melhora nem piora', () => {
    const m = lerMetricasDoDia(
      doc({ veredito: 'XYZ', metricas: [metrica('faturamento', 'TALVEZ')] }),
    );
    expect(m?.consultor?.metricas[0].situacao).toBe('SEM_BASE');
    expect(m?.consultor?.veredito).toBe('SEM_BASE');
  });

  it('documento antigo, sem consultor, continua legível', () => {
    const m = lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00' });
    expect(m?.consultor).toBeNull();
    expect(m?.anterior).toBeNull();
  });

  it('descarta métrica sem id ou com unidade desconhecida', () => {
    const m = lerMetricasDoDia(
      doc({ veredito: 'BEM', metricas: [metrica('a', 'IGUAL', { unidade: 'KG' }), { situacao: 'IGUAL' }] }),
    );
    expect(m?.consultor?.metricas).toEqual([]);
  });
});

describe('rotuloDoAnterior', () => {
  it('dia usa o dia da semana do período anterior', () => {
    expect(rotuloDoAnterior('hoje', '2026-10-24')).toBe('Último sáb');
    expect(rotuloDoAnterior('ontem', '2026-10-25')).toBe('Último dom');
  });
  it('semana e mês têm nome próprio', () => {
    expect(rotuloDoAnterior('semana', '2026-10-19')).toBe('Semana passada');
    expect(rotuloDoAnterior('mes', '2026-09-01')).toBe('Mês passado');
  });
  it('sem data válida não inventa dia', () => {
    expect(rotuloDoAnterior('hoje', null)).toBe('Período anterior');
  });
});

describe('leituraDoConsultor', () => {
  const c = (metricas: unknown[]) =>
    lerMetricasDoDia(doc({ veredito: 'BEM', metricas }))!.consultor!;

  it('uma piora pede atenção e traz a dica', () => {
    const l = leituraDoConsultor(c([metrica('cancelamentos', 'PIOROU', { unidade: 'PCT', atual: '25.00' })]));
    expect(l.tom).toBe('atencao');
    expect(l.titulo).toBe('1 métrica pode melhorar');
    expect(l.podeMelhorar).toHaveLength(1);
    expect(dicaDaMetrica('cancelamentos')).toMatch(/cancelamentos/);
  });

  it('plural na contagem', () => {
    const l = leituraDoConsultor(c([metrica('a', 'PIOROU'), metrica('b', 'PIOROU')]));
    expect(l.titulo).toBe('2 métricas podem melhorar');
  });

  it('sem piora e com melhora: indo bem', () => {
    const l = leituraDoConsultor(c([metrica('faturamento', 'MELHOROU'), metrica('vendas', 'IGUAL')]));
    expect(l.tom).toBe('ok');
    expect(l.indoBem).toHaveLength(2);
  });

  it('dia em andamento não vira "indo bem" nem "piorou"', () => {
    const l = leituraDoConsultor(c([metrica('faturamento', 'EM_ANDAMENTO'), metrica('vendas', 'EM_ANDAMENTO')]));
    expect(l.tom).toBe('neutro');
    expect(l.aguardandoFechar).toBe(true);
    expect(l.titulo).toMatch(/quando o período fechar/);
  });

  it('só sem base: não afirma nada', () => {
    const l = leituraDoConsultor(c([metrica('faturamento', 'SEM_BASE')]));
    expect(l.tom).toBe('neutro');
    expect(l.titulo).toBe('Ainda não há base para comparar');
  });

  it('nenhuma frase sugere que a loja parou de vender', () => {
    const textos = ['faturamento', 'vendas', 'ticket_medio', 'lucro', 'cancelamentos', 'falta_no_caixa', 'itens_sem_custo']
      .flatMap((id) => [dicaDaMetrica(id), rotuloDaMetrica(id)]);
    for (const t of textos) expect(t).not.toMatch(/parou|parada|sem vender|fechou a loja/i);
  });
});

describe('mostrarMetrica', () => {
  it('formata sem criar número', () => {
    expect(mostrarMetrica({ unidade: 'REAIS', atual: '1234.50' })).toBe('R$ 1.234,50');
    expect(mostrarMetrica({ unidade: 'PCT', atual: '8.33' })).toBe('8,33%');
    expect(mostrarMetrica({ unidade: 'QTD', atual: 7 })).toBe('7');
    expect(mostrarMetrica({ unidade: 'REAIS', atual: null })).toBe('—');
  });
});

describe('lerPainel', () => {
  const serie = (altura: number) => ({
    unidade: 'REAIS',
    maximo: '400.00',
    pontos: [{ dia: '2026-10-31', valor: '100.00', altura }],
    anteriores: [{ dia: '2026-10-24', valor: null, altura: 0 }],
  });
  const bruto = (altura = 25) => ({
    gerado_em: '2026-10-31T12:00:00',
    series: { faturamento: serie(altura), itens: serie(altura), lucro: serie(altura) },
  });

  it('lê as três séries com a altura que o PDV mandou', () => {
    const p = lerPainel(bruto());
    expect(p?.series.faturamento.pontos[0]).toEqual({ dia: '2026-10-31', valor: '100.00', altura: 25 });
    expect(p?.series.lucro.anteriores[0].valor).toBeNull();
  });

  it('altura fora de 0–100 é travada, para a barra nunca estourar o gráfico', () => {
    expect(lerPainel(bruto(900))?.series.itens.pontos[0].altura).toBe(100);
    expect(lerPainel(bruto(-5))?.series.itens.pontos[0].altura).toBe(0);
  });

  it('o nome da loja vem do PDV, limpo; vazio ou ausente vira null', () => {
    expect(lerPainel({ ...bruto(), loja: '  Scooby Lanches ' })?.loja).toBe('Scooby Lanches');
    expect(lerPainel({ ...bruto(), loja: '   ' })?.loja).toBeNull();
    expect(lerPainel(bruto())?.loja).toBeNull();
  });

  it('série faltando recusa o painel inteiro', () => {
    const b = bruto() as { series: Record<string, unknown> };
    delete b.series.lucro;
    expect(lerPainel(b)).toBeNull();
    expect(lerPainel(null)).toBeNull();
  });
});

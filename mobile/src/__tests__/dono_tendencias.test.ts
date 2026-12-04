/**
 * A tendência por pessoa no app. O que se prende: o app nunca afirma tendência
 * sem a palavra COM_BASE do PDV, o tom descreve em vez de julgar, e o que falta
 * (tempo de casa, dias trabalhados) é dito com os números.
 */

import { lerTendencias } from '../dono/metricas';
import { leituraDaTendencia, linhaDaMetrica, textoDaVariacao } from '../dono/pessoas';

const janela = (dias: number, fat = '4000.00') => ({
  dias_trabalhados: dias,
  vendas: 100,
  faturamento: fat,
  faturamento_por_dia: '200.00',
  ticket_medio: '40.00',
  taxa_cancelamento_pct: '1.00',
});

const metrica = (id: string, atual: string, anterior: string, variacao: string | null, situacao = 'MELHOROU') => ({
  id,
  unidade: id === 'cancelamentos' ? 'PCT' : 'REAIS',
  atual,
  anterior,
  variacao_pct: variacao,
  situacao,
});

const doc = (pessoa: Record<string, unknown>) =>
  lerTendencias({ gerado_em: '2026-10-31T08:00:00', ate: '2026-10-30', pessoas: [pessoa] })!;

const COM_BASE = {
  nome: 'Ana',
  dias_de_casa: 90,
  janela_dias: 30,
  situacao: 'COM_BASE',
  motivo: null,
  faltam_dias: null,
  direcao: 'SUBINDO',
  atual: janela(20),
  anterior: janela(18),
  metricas: [
    metrica('faturamento_por_dia', '400.00', '200.00', '+100.0'),
    metrica('cancelamentos', '1.00', '1.00', null, 'IGUAL'),
    metrica('ticket_medio', '40.00', '40.00', null, 'SEM_BASE'),
  ],
};

describe('lerTendencias', () => {
  it('lê o documento do PDV com as janelas e métricas, dinheiro como texto', () => {
    const t = doc(COM_BASE).pessoas[0];
    expect(t).toMatchObject({ nome: 'Ana', diasDeCasa: 90, janelaDias: 30, situacao: 'COM_BASE', direcao: 'SUBINDO' });
    expect(t.atual?.diasTrabalhados).toBe(20);
    expect(t.atual?.faturamento).toBe('4000.00');
    expect(t.metricas[0]).toMatchObject({ id: 'faturamento_por_dia', variacaoPct: '+100.0' });
  });

  it('sem a palavra COM_BASE do PDV, o app assume que não há base', () => {
    expect(doc({ ...COM_BASE, situacao: 'TALVEZ' }).pessoas[0].situacao).toBe('SEM_BASE');
    expect(doc({ nome: 'Ana' }).pessoas[0].situacao).toBe('SEM_BASE');
  });

  it('direção desconhecida vira null, nunca "subindo" por conta própria', () => {
    expect(doc({ ...COM_BASE, direcao: 'DISPAROU' }).pessoas[0].direcao).toBeNull();
  });

  it('documento sem lista de pessoas, ou pessoa sem nome, não derruba', () => {
    expect(lerTendencias({ pessoas: 'x' })).toBeNull();
    expect(lerTendencias(null)).toBeNull();
    expect(lerTendencias({ pessoas: [{ dias_de_casa: 3 }, COM_BASE] })!.pessoas).toHaveLength(1);
  });
});

describe('leituraDaTendencia', () => {
  it('com base: ritmo em palavras neutras, janela e cada métrica com o "antes"', () => {
    const l = leituraDaTendencia(doc(COM_BASE).pessoas[0]);
    expect(l.tom).toBe('comBase');
    expect(l.titulo).toBe('Ritmo maior');
    expect(l.frases[0]).toBe('Últimos 30 dias contra os 30 anteriores, por dia trabalhado.');
    expect(l.frases).toContain('Faturamento por dia trabalhado: R$ 400,00 (antes R$ 200,00, +100,0%)');
    expect(l.frases).toContain('Taxa de cancelamento: 1,00% (antes 1,00%)');
    // a métrica sem base não vira linha
    expect(l.frases.join(' ')).not.toMatch(/Ticket médio/);
  });

  it('ritmo menor é descrição, e não nota', () => {
    const l = leituraDaTendencia(doc({ ...COM_BASE, direcao: 'CAINDO' }).pessoas[0]);
    expect(l.titulo).toBe('Ritmo menor');
    for (const texto of [l.titulo, ...l.frases]) expect(texto).not.toMatch(/piorou|pior|culpa|fraco|ruim|queda/i);
  });

  it('pouco tempo de casa diz quantos dias faltam', () => {
    const l = leituraDaTendencia(
      doc({ nome: 'Beto', dias_de_casa: 20, situacao: 'SEM_BASE', motivo: 'POUCO_TEMPO', faltam_dias: 8 }).pessoas[0],
    );
    expect(l.tom).toBe('semBase');
    expect(l.titulo).toBe('Ainda sem base para comparar');
    expect(l.frases[0]).toBe('20 dias de casa. A comparação começa com 28 (faltam 8).');
  });

  it('um dia de casa usa o singular', () => {
    const l = leituraDaTendencia(
      doc({ nome: 'C', dias_de_casa: 1, situacao: 'SEM_BASE', motivo: 'POUCO_TEMPO', faltam_dias: 27 }).pessoas[0],
    );
    expect(l.frases[0]).toMatch(/^1 dia de casa/);
  });

  it('poucos dias trabalhados mostra os dois números e o mínimo', () => {
    const l = leituraDaTendencia(
      doc({
        ...COM_BASE,
        situacao: 'SEM_BASE',
        motivo: 'POUCOS_DIAS',
        direcao: null,
        atual: janela(3),
        anterior: janela(20),
        metricas: [],
      }).pessoas[0],
    );
    expect(l.titulo).toBe('Poucos dias trabalhados para comparar');
    expect(l.frases[0]).toBe('Foram 3 dias no período atual e 20 no anterior. O mínimo para comparar é 5 em cada um.');
  });
});

describe('textos', () => {
  it('variação com vírgula, só texto', () => {
    expect(textoDaVariacao('+12.5')).toBe('+12,5%');
    expect(textoDaVariacao('-3.0')).toBe('-3,0%');
    expect(textoDaVariacao(null)).toBeNull();
  });

  it('linha da métrica sem variação não deixa vírgula sobrando', () => {
    const m = doc(COM_BASE).pessoas[0].metricas[1];
    expect(linhaDaMetrica(m)).toBe('Taxa de cancelamento: 1,00% (antes 1,00%)');
  });
});

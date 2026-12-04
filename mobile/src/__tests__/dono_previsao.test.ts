/**
 * A previsão do Desempenho, agora LIDA do PDV (`metricas/previsao`, Fase D 2026-11-22).
 *
 * A conta (média por dia da semana, desvio, fator de feriado) foi para o Python, com os mesmos
 * casos que este arquivo testava (`tests/unit/test_previsao_da_nuvem.py`). Aqui só se prende a
 * leitura: dinheiro como veio, nada inventado, documento antigo ou torto nunca vira NaN.
 */

import * as previsao from '../dono/previsao';
import { lerPrevisao } from '../dono/previsao';

const DOC = {
  tipo: 'PREVISAO',
  gerado_em: '2026-11-04T22:00:00',
  hoje: '2026-11-04',
  modelo: { dias_de_historico: 24, feriados_vistos: 0, fator_de_feriado: '1.20', semanas_de_historico: 8 },
  proximos_dias: [
    { dia: '2026-11-05', dia_da_semana: 'quinta', feriado: null, fechado: true, previsto: null, minimo: null, maximo: null, barra: 0 },
    { dia: '2026-11-07', dia_da_semana: 'sábado', feriado: null, fechado: false, previsto: '300.00', minimo: '280.00', maximo: '320.00', barra: 100 },
  ],
  mes: { mes: '2026-11', realizado: '150.00', previsto: '2590.00', minimo: '2500.00', maximo: '2680.00', dias_restantes: 26 },
  ranking_da_semana: [
    { dia: 'sábado', media: '300.00', amostras: 8, barra: 100 },
    { dia: 'sexta', media: '200.00', amostras: 8, barra: 67 },
  ],
  melhores_dias_pct: '83.3',
  ultimos_30_dias: {
    faturamento: '150.40',
    lucro: '85.00',
    margem_pct: '56.5',
    mais_vendido: { produto: 'Água', quantidade: 9, participacao_pct: '33.2' },
    mais_lucro: { produto: 'Água', lucro: '45.00' },
    algum_sem_custo: true,
  },
};

describe('lerPrevisao', () => {
  it('lê o documento do PDV com o dinheiro em texto, como veio', () => {
    const p = lerPrevisao(DOC)!;
    expect(p.modelo).toEqual({ diasDeHistorico: 24, feriadosVistos: 0, fatorDeFeriado: '1.20' });
    expect(p.proximosDias[1]).toEqual({
      dia: '2026-11-07', diaDaSemana: 'sábado', feriado: null, fechado: false,
      previsto: '300.00', minimo: '280.00', maximo: '320.00', barra: 100,
    });
    expect(p.proximosDias[0]).toMatchObject({ fechado: true, previsto: null });
    expect(p.mes).toEqual({ realizado: '150.00', previsto: '2590.00', minimo: '2500.00', maximo: '2680.00', diasRestantes: 26 });
    expect(p.rankingDaSemana.map((d) => [d.dia, d.media, d.barra])).toEqual([['sábado', '300.00', 100], ['sexta', '200.00', 67]]);
    expect(p.melhoresDiasPct).toBe('83.3');
    expect(p.ultimos30).toEqual({
      faturamento: '150.40', lucro: '85.00', margemPct: '56.5',
      maisVendido: { produto: 'Água', quantidade: 9, participacaoPct: '33.2' },
      maisLucro: { produto: 'Água', lucro: '45.00' },
      algumSemCusto: true,
    });
  });

  it('sem documento, ou sem o modelo, é null: a tela diz "ainda sem histórico"', () => {
    expect(lerPrevisao(undefined)).toBeNull();
    expect(lerPrevisao({ tipo: 'PREVISAO' })).toBeNull();
  });

  it('linha torta é descartada e barra de fora é travada de 0 a 100', () => {
    const p = lerPrevisao({
      ...DOC,
      proximos_dias: [{ dia_da_semana: 'x' }, { ...DOC.proximos_dias[1], barra: 250, previsto: 300 }],
      ranking_da_semana: 'quebrado',
      ultimos_30_dias: null,
    })!;
    expect(p.proximosDias).toHaveLength(1);
    expect(p.proximosDias[0]).toMatchObject({ previsto: null, barra: 100 }); // número não é dinheiro: some
    expect(p.rankingDaSemana).toEqual([]);
    expect(p.ultimos30).toBeNull();
    expect(JSON.stringify(p)).not.toMatch(/NaN|undefined/);
  });

  it('não sobrou conta: aprender, prever e feriados saíram do app', () => {
    for (const nome of ['aprender', 'preverDia', 'preverMes', 'preverProximosDias', 'rankingDaSemana', 'feriadosDoAno']) {
      expect(nome in previsao).toBe(false);
    }
  });
});

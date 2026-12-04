/**
 * A aba Desempenho lê `metricas/previsao` (Fase D, 2026-11-22): a previsão, as barras, as
 * porcentagens e os campeões de 30 dias vêm prontos do PDV. A tela só escreve.
 */

import { render, screen } from '@testing-library/react-native';

import type { EstadoDasMetricas } from '../dono/metricas';
import { lerPrevisao } from '../dono/previsao';
import { DesempenhoTela } from '../telas/DesempenhoTela';

const PREVISAO = lerPrevisao({
  hoje: '2026-11-04',
  modelo: { dias_de_historico: 24, feriados_vistos: 2, fator_de_feriado: '1.35', semanas_de_historico: 8 },
  proximos_dias: [
    { dia: '2026-11-05', dia_da_semana: 'quinta', feriado: null, fechado: true, previsto: null, minimo: null, maximo: null, barra: 0 },
    { dia: '2026-11-07', dia_da_semana: 'sábado', feriado: null, fechado: false, previsto: '300.00', minimo: '280.00', maximo: '320.00', barra: 100 },
    { dia: '2026-11-15', dia_da_semana: 'domingo', feriado: 'Proclamação da República', fechado: false, previsto: null, minimo: null, maximo: null, barra: 0 },
  ],
  mes: { mes: '2026-11', realizado: '150.00', previsto: '2590.00', minimo: '2500.00', maximo: '2680.00', dias_restantes: 26 },
  ranking_da_semana: [
    { dia: 'sábado', media: '300.00', amostras: 8, barra: 100 },
    { dia: 'sexta', media: '200.00', amostras: 8, barra: 67 },
  ],
  melhores_dias_pct: '83.3',
  ultimos_30_dias: {
    faturamento: '150.40', lucro: '85.00', margem_pct: '56.5',
    mais_vendido: { produto: 'Água', quantidade: 9, participacao_pct: '33.2' },
    mais_lucro: { produto: 'X-Bacon', lucro: '40.00' },
    algum_sem_custo: true,
  },
});

function pronto(previsao: ReturnType<typeof lerPrevisao> | undefined): EstadoDasMetricas {
  return {
    nome: 'pronto', dias: [], semana: null, mes: null, painel: null, tendencias: null, consumo: null,
    pedidosPendentes: [], previsao,
  };
}

describe('Desempenho', () => {
  it('mostra a previsão do PDV: valores, faixa, fator de feriado e dias da semana como vieram', async () => {
    await render(<DesempenhoTela metricas={pronto(PREVISAO)} aoAbrirHorarios={jest.fn()} />);
    expect(screen.getByText('R$ 2.590,00')).toBeTruthy();
    expect(screen.getByText('Entre R$ 2.500,00 e R$ 2.680,00')).toBeTruthy();
    expect(screen.getByText('Já vendido: R$ 150,00 · faltam 26 dias')).toBeTruthy();
    expect(screen.getAllByText('R$ 300,00')).toHaveLength(2); // o sábado previsto e a média do sábado
    expect(screen.getByText('R$ 280,00–R$ 320,00')).toBeTruthy();
    expect(screen.getByText('Proclamação da República')).toBeTruthy();
    expect(screen.getByText(/feriados pesam ×1,35, aprendido com 2 no seu histórico/)).toBeTruthy();
    expect(screen.getByText('sábado e sexta são os dias que mais rendem: 83,3% das médias da semana.')).toBeTruthy();
  });

  it('mostra os campeões e a margem dos 30 dias que o PDV somou', async () => {
    await render(<DesempenhoTela metricas={pronto(PREVISAO)} aoAbrirHorarios={jest.fn()} />);
    expect(screen.getByText('9 un · 33,2% das vendas')).toBeTruthy();
    expect(screen.getByText('R$ 40,00 de lucro')).toBeTruthy();
    expect(screen.getByText('R$ 85,00')).toBeTruthy();
    expect(screen.getByText('de R$ 150,40 vendidos · margem 56,5% (só itens com custo)')).toBeTruthy();
    expect(screen.getByText(/Alguns itens estão sem custo cadastrado/)).toBeTruthy();
  });

  it('sem o documento do PDV, diz que ainda não há histórico e não quebra', async () => {
    await render(<DesempenhoTela metricas={pronto(null)} aoAbrirHorarios={jest.fn()} />);
    expect(screen.getByText('Ainda sem histórico')).toBeTruthy();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
  });

  it('enquanto as métricas carregam, mostra o carregando', async () => {
    await render(<DesempenhoTela metricas={{ nome: 'carregando' }} aoAbrirHorarios={jest.fn()} />);
    expect(screen.getByText('Analisando o histórico…')).toBeTruthy();
  });
});

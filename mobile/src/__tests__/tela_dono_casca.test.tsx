/**
 * O app do dono MONTADO, no redesign 2026-11-22:
 * - barra inferior com 4 abas (Visão Geral, Bater Pedidos, Avisos, Menu)
 * - Dashboard com cabeçalho da loja, vendas do mês com projeção e chips Out/Set/Ago,
 *   Análise de Hoje (2×2 KPIs + cancelamentos) e Contexto e Insights
 * - todas as ferramentas (Produtos, Funcionários, Desempenho, Horários, quitação)
 *   seguem alcançáveis pelo Menu e pelos atalhos.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import { ConsumoEmAberto } from '../dono/consumo';
import { EstadoDasMetricas, MetricasDoDia, lerComparativo, lerMetricasDoDia, lerPainel } from '../dono/metricas';
import { lerPrevisao } from '../dono/previsao';
import { ABAS_DA_BARRA, FERRAMENTAS, IdDaFerramenta } from '../dono/menu';
import { cores } from '../dono/tema';
import { MENSAGEM_FORA_DA_REDE } from '../dono/redeLocal';
import { DonoCasca, EstadoDoInicio } from '../telas/DonoCasca';
import { ProvedorDeTema } from '../ui';

// O que os Avisos lembram (visto, apagado, filtro) mora no AsyncStorage: o mock oficial.
jest.mock('@react-native-async-storage/async-storage', () =>
  jest.requireActual('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);

jest.mock('expo-crypto', () => ({
  getRandomBytesAsync: jest.fn(),
  digestStringAsync: jest.fn(),
  randomUUID: () => 'id-de-teste',
  CryptoDigestAlgorithm: { SHA256: 'SHA-256' },
}));
jest.mock('../cofre', () => ({
  getItemAsync: jest.fn().mockResolvedValue(null),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));
jest.mock('firebase/firestore', () => ({}));

const HOJE = lerMetricasDoDia({
  dia: '2026-11-01',
  gerado_em: '2026-11-01T07:08:00',
  vendas_fechadas: 41,
  vendas_canceladas: 1,
  faturamento: '994.00',
  ticket_medio: '24.24',
  lucro_itens: '412.00',
  itens_com_custo: 10,
  itens_sem_custo: 0,
  valor_cancelado: '42.00',
  pagamentos: { PIX: '457.24', CREDITO: '377.72', DINHEIRO: '159.04' },
  pagamentos_barra: { PIX: 46, CREDITO: 38, DINHEIRO: 16 },
  caixa: { turnos: 1, conferidos: 1, com_diferenca: 0, faltas: '0.00', sobras: '0.00' },
  anterior: {
    inicio: '2026-10-25',
    fim: '2026-10-25',
    faturamento: '901.65',
    vendas_fechadas: 38,
    vendas_canceladas: 0,
    valor_cancelado: '0.00',
    ticket_medio: '23.73',
    lucro_itens: '384.20',
  },
  consultor: {
    veredito: 'BEM',
    melhoraram: 1,
    pioraram: 0,
    metricas: [{ id: 'cancelamentos', unidade: 'PCT', atual: '2.44', anterior: '0.00', variacao_pct: null, situacao: 'SEM_BASE' }],
  },
  por_produto: [
    {
      produto: 'X-Bacon', categoria: 'Lanches', quantidade: 42, faturamento: '1050.00', lucro: '504.00',
      margem_pct: '48.0', pos_faturamento: 1, pos_quantidade: 2, pos_lucro: 1,
      barra_faturamento: 100, barra_quantidade: 72, barra_lucro: 100,
    },
    {
      produto: 'Refrigerante lata', categoria: 'Bebidas', quantidade: 58, faturamento: '348.00', lucro: '142.00',
      margem_pct: '41.0', pos_faturamento: 2, pos_quantidade: 1, pos_lucro: 2,
      barra_faturamento: 33, barra_quantidade: 100, barra_lucro: 28,
    },
  ],
});

const SEMANA = lerMetricasDoDia({
  dia: '2026-10-26',
  fim: '2026-11-01',
  faturamento: '4870.00',
  vendas_fechadas: 218,
  pessoas: {
    atendentes: [
      { nome: 'Bruno', vendas: 71, faturamento: '1680.00', pos_faturamento: 2 },
      { nome: 'Ana', vendas: 92, faturamento: '2140.00', pos_faturamento: 1 },
    ],
    operadores: [],
    consumo: [],
  },
  horarios: [
    { hora: '18', vendas: 10, faturamento: '300.00', barra_faturamento: 60, barra_vendas: 60, classe: 'FORTE' },
    { hora: '19', vendas: 20, faturamento: '500.00', barra_faturamento: 100, barra_vendas: 100, classe: 'PICO' },
  ],
});

const COMPARATIVO = lerComparativo({
  gerado_em: '2026-11-21T11:23:00',
  mes: '2026-11',
  ate_dia: 21,
  dias_do_mes: 30,
  andamento_pct: 70,
  metricas: [
    {
      id: 'faturamento',
      atual: '30100.00',
      anteriores: [
        { mes: '2026-10', valor: '24750.00', variacao_pct: '+21.6', situacao: 'MELHOROU' },
        { mes: '2026-09', valor: '24040.00', variacao_pct: '+25.2', situacao: 'MELHOROU' },
        { mes: '2026-08', valor: '25140.00', variacao_pct: '+19.7', situacao: 'MELHOROU' },
      ],
    },
    {
      id: 'projecao',
      atual: '43000.00',
      por_dia: '1433.33',
      anteriores: [],
    },
    {
      id: 'ticket_medio',
      atual: '86.39',
      anteriores: [],
    },
  ],
});

const serie = {
  unidade: 'REAIS',
  maximo: '380.00',
  pontos: [{ dia: '2026-11-01', valor: '380.00', altura: 100 }],
  anteriores: [{ dia: '2026-10-25', valor: '200.00', altura: 52 }],
};
const PAINEL = lerPainel({
  gerado_em: '2026-11-01T07:08:00',
  loja: 'Scooby Lanches',
  series: { faturamento: serie, itens: serie, lucro: serie },
});

const CONSUMO: ConsumoEmAberto = {
  geradoEm: '2026-11-01T07:00:00',
  totalEmAberto: '55.00',
  funcionarios: [{ funcionarioId: 7, nome: 'Zé da Chapa', ativo: true, saldo: '55.00', retiradas: [], retiradasOmitidas: 0 }],
};

// O mês corrente como o PDV publica (`mes-2026-11`): a aba Produtos lê a fatia pronta dele.
const MES = lerMetricasDoDia({
  inicio: '2026-11-01',
  fim: '2026-11-30',
  faturamento: '1398.00',
  vendas_fechadas: 49,
  dias_com_venda: 1,
  por_produto: [
    {
      produto: 'X-Bacon', categoria: 'Lanches', quantidade: 42, faturamento: '1050.00', participacao_pct: '75.1',
      pos_faturamento: 1, pos_quantidade: 2, barra_quantidade: 72,
    },
    {
      produto: 'Refrigerante lata', categoria: 'Bebidas', quantidade: 58, faturamento: '348.00', participacao_pct: '24.9',
      pos_faturamento: 2, pos_quantidade: 1, barra_quantidade: 100,
    },
  ],
});

// A aba Desempenho lê `metricas/previsao`, calculada no PDV.
const PREVISAO = lerPrevisao({
  modelo: { dias_de_historico: 30, feriados_vistos: 0, fator_de_feriado: '1.20' },
  proximos_dias: [
    { dia: '2026-11-02', dia_da_semana: 'segunda', feriado: 'Finados', fechado: false, previsto: '480.00', minimo: '400.00', maximo: '560.00', barra: 100 },
  ],
  mes: { mes: '2026-11', realizado: '994.00', previsto: '12000.00', minimo: '11000.00', maximo: '13000.00', dias_restantes: 29 },
  ranking_da_semana: [{ dia: 'sábado', media: '400.00', amostras: 4, barra: 100 }],
  melhores_dias_pct: null,
  ultimos_30_dias: {
    faturamento: '12000.00', lucro: '5000.00', margem_pct: '41.7',
    mais_vendido: { produto: 'X-Bacon', quantidade: 42, participacao_pct: '75.1' },
    mais_lucro: { produto: 'X-Bacon', lucro: '504.00' },
    algum_sem_custo: false,
  },
});

function metricas(extra: Partial<Extract<EstadoDasMetricas, { nome: 'pronto' }>> = {}): EstadoDasMetricas {
  return {
    nome: 'pronto',
    dias: [
      { dia: '2026-11-01', metricas: HOJE },
      { dia: '2026-10-31', metricas: null },
    ],
    semana: SEMANA,
    mes: null,
    painel: PAINEL,
    comparativo: COMPARATIVO,
    tendencias: null,
    consumo: CONSUMO,
    pedidosPendentes: [],
    previsao: PREVISAO,
    ...extra,
  };
}

const ESTADO: EstadoDoInicio = {
  nome: 'pronto',
  restauranteId: 'foodtruck',
  resumo: { vendas: 218, turnos: 5, movimentos: 4, ultimaVenda: null },
};

async function montar(m: EstadoDasMetricas = metricas(), estado: EstadoDoInicio = ESTADO) {
  return await render(
    <ProvedorDeTema paleta={cores}>
      <DonoCasca
        uid="dono1"
        email="loja@exemplo.com"
        estado={estado}
        metricas={m}
        hoje={new Date(2026, 10, 1, 10, 0)}
        carregarVendas={jest.fn().mockResolvedValue({ ok: true, vendas: [], cortou: false })}
        carregarDias={jest.fn().mockImplementation(async (dias: string[]) =>
          Object.fromEntries(
            dias.map((d) => [
              d,
              d === '2026-11-01' ? HOJE : lerMetricasDoDia({ dia: d, faturamento: '400.00', vendas_fechadas: 8, por_produto: [] }),
            ]),
          ),
        )}
        carregarMetrica={jest.fn().mockImplementation(async (id: string) =>
          (({ 'mes-2026-11': MES, 'dia-2026-11-01': HOJE }) as Record<string, MetricasDoDia | null>)[id] ?? null,
        )}
        canalDaQuitacao={{ enviar: jest.fn(), acompanhar: jest.fn() }}
        conectarNaLoja={jest.fn().mockResolvedValue({ ok: false, motivo: 'fora_da_rede', mensagem: MENSAGEM_FORA_DA_REDE })}
        carregarAvisos={jest.fn().mockResolvedValue([])}
        aoRecarregar={jest.fn()}
        aoSair={jest.fn()}
      />
    </ProvedorDeTema>,
  );
}

describe('Dashboard', () => {
  it('o topo mostra o nome da loja, a atualização e a barra inferior tem as 4 abas', async () => {
    await montar();
    expect(screen.getByText('Scooby Lanches')).toBeTruthy();
    expect(screen.getByText('Última atualização: 01/11/2026 07:08')).toBeTruthy();
    const abas = screen.getAllByRole('tab').map((a) => a.props.accessibilityLabel);
    expect(abas.slice(-4)).toEqual(['Visão Geral', 'Estoque', 'Avisos', 'Menu']);
  });

  it('com Contexto e Insights na tela, o sino leva até eles (A1-13)', async () => {
    await montar();
    expect(screen.getByRole('button', { name: /alertas e insights|Insights da loja/ })).toBeTruthy();
  });

  it('sem Contexto e Insights, o sino não aparece: não há para onde ir (A1-13)', async () => {
    await montar(metricas({ dias: [{ dia: '2026-11-01', metricas: null }], comparativo: null }));
    expect(screen.queryByRole('button', { name: /alertas e insights|Insights da loja/ })).toBeNull();
  });

  it('sem nome cadastrado no PDV, o topo mostra o código da loja', async () => {
    await montar(metricas({ painel: PAINEL ? { ...PAINEL, loja: null } : null }));
    expect(screen.getByText('foodtruck')).toBeTruthy();
  });

  it('exibe o hero mensal com projeção do PDV e as pílulas Out, Set e Ago', async () => {
    await montar();
    expect(screen.getByText('Vendas (Novembro)')).toBeTruthy();
    expect(screen.getAllByText('R$ 30,1 mil').length).toBeGreaterThan(0);
    expect(screen.getByText(/alcançados de/)).toBeTruthy();
    expect(screen.getByText(/70% do mês/)).toBeTruthy();
    expect(screen.getByText('Out')).toBeTruthy();
    expect(screen.getByText('▲ 21,6%')).toBeTruthy();
    expect(screen.getByText('Set')).toBeTruthy();
    expect(screen.getByText('▲ 25,2%')).toBeTruthy();
    expect(screen.getByText('Ago')).toBeTruthy();
    expect(screen.getByText('▲ 19,7%')).toBeTruthy();
  });

  it('comparativo antigo, sem o andamento do PDV: não mostra "% do mês" nem NaN (Fase D)', async () => {
    const antigo = lerComparativo({ mes: '2026-11', ate_dia: 21, metricas: [] });
    await montar(metricas({ comparativo: antigo }));
    expect(screen.getByText('Dia 21 de 30')).toBeTruthy();
    expect(screen.queryByText(/% do mês/)).toBeNull();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
  });

  it('exibe os cartões de Análise de Hoje e Contexto e Insights', async () => {
    await montar();
    expect(screen.getByText('Análise de Hoje')).toBeTruthy();
    expect(screen.getByText('Pedidos')).toBeTruthy();
    expect(screen.getByText('Faturamento')).toBeTruthy();
    expect(screen.getByText('R$ 994,00')).toBeTruthy();
    expect(screen.getByText('Lucro estimado')).toBeTruthy();
    expect(screen.getByText('Ticket Médio')).toBeTruthy();
    expect(screen.getByText('Perda por cancelamento')).toBeTruthy();
    expect(screen.getByText('R$ 42,00')).toBeTruthy();
    expect(screen.getByText('Último dom R$ 901,65')).toBeTruthy();
    expect(screen.getByText('2,44%')).toBeTruthy(); // taxa de cancelamento, calculada no PDV
    expect(screen.getByText('218')).toBeTruthy(); // vendas sincronizadas
    expect(screen.getByText('Contexto e Insights')).toBeTruthy();
  });

  it('documento antigo, sem a perda por cancelamento: mostra "—", nunca NaN nem undefined', async () => {
    const antigo = lerMetricasDoDia({ dia: '2026-11-01', faturamento: '10.00' });
    await montar(metricas({ dias: [{ dia: '2026-11-01', metricas: antigo }, { dia: '2026-10-31', metricas: null }] }));
    expect(screen.getByText('Perda por cancelamento')).toBeTruthy();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
    expect(screen.getAllByText('—').length).toBeGreaterThan(0);
  });

  it('dia sem documento diz "sem dados" e não sugere loja parada', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Ontem' }));
    expect(screen.getByText(/Sem dados neste período/)).toBeTruthy();
    expect(screen.getByText(/segue vendendo normalmente/)).toBeTruthy();
  });
});

describe('a barra de abas e o Menu', () => {
  it('o Menu leva ao Financeiro (Caixa), com as barras das formas de pagamento', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Financeiro' }));
    expect(screen.getByText('O dinheiro bateu?')).toBeTruthy();
    expect(await screen.findByText('Por forma de pagamento')).toBeTruthy();
    expect(screen.getByText('Pix')).toBeTruthy();
    expect(screen.getByText('Diferença: R$ 0,00')).toBeTruthy();
  });

  it('o Menu leva a Vendas', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Vendas' }));
    expect(await screen.findByText('Vendas R$')).toBeTruthy();
    expect(screen.getByText('Novembro 2026')).toBeTruthy();
    expect(screen.getByText('Mês')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Dia 1', { exact: true }));
    expect(await screen.findByText('Nenhuma venda espelhada')).toBeTruthy();
  });

  it('Menu mostra ferramentas, o pico e a conta, sem equipe nem funcionários (a lanchonete não tem garçom)', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    expect(screen.getByRole('button', { name: 'Produtos' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Funcionários' })).toBeNull();
    expect(screen.queryByText(/Equipe/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Desempenho' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Horários' })).toBeTruthy();
    expect(screen.getByText('loja@exemplo.com')).toBeTruthy();
    expect(screen.getByText('Sair desta conta')).toBeTruthy();
    expect(screen.getByText(/Pico às/)).toBeTruthy();
  });
});

describe('todas as ferramentas continuam alcançáveis pelo Menu e pelo Dashboard', () => {
  it('Menu → Produtos mostra o ranking do mês e mantém a aba Menu acesa', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Produtos' }));
    expect(await screen.findByText('X-Bacon')).toBeTruthy();
    expect(screen.getByText('42 un')).toBeTruthy();
    expect(screen.getByText('Refrigerante lata')).toBeTruthy();
    expect(screen.getByText('58 un')).toBeTruthy();
    expect(screen.getByText('75,1%')).toBeTruthy();
    const menu = screen.getByRole('tab', { name: 'Menu' });
    expect(menu.props.accessibilityState).toEqual(expect.objectContaining({ selected: true }));
    expect(screen.getByRole('button', { name: 'Voltar para Menu' })).toBeTruthy();
  });

  it('o Dashboard não lista Funcionários nem Pessoas', async () => {
    await montar();
    expect(screen.queryByRole('button', { name: 'Pessoas' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Funcionários' })).toBeNull();
  });

  it('a aba Estoque mostra o estoque de demonstração', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Estoque' }));
    expect(await screen.findByText('Saldo dos itens vendidos por unidade')).toBeTruthy();
    expect(screen.getByText('Demonstração')).toBeTruthy();
  });

  it('Menu → Desempenho analisa o histórico e abre Horários com voltar para Desempenho', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Desempenho' }));
    expect(await screen.findByText('Os campeões · últimos 30 dias')).toBeTruthy();
    expect(screen.getByText('Previsão da semana')).toBeTruthy();
    expect(screen.getByText('Previsão do mês')).toBeTruthy();
    expect(screen.queryByText(/Em breve/)).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver horários de pico' }));
    expect(screen.getByText('Quando a loja enche?')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Voltar para Desempenho' })).toBeTruthy();
  });

  it('a lista de Ferramentas do Dashboard abre Horários com voltar para Dashboard', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('button', { name: 'Horários' }));
    expect(screen.getByText('Quando a loja enche?')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Voltar para Visão Geral' })).toBeTruthy();
  });
});

/**
 * Invariante anti-tela-fantasma (A1-12): toda ferramenta do mapa (`FERRAMENTAS`) tem um caminho
 * TOCÁVEL na tela renderizada até ela, e tocar abre a tela certa. Ferramenta nova no mapa sem
 * marcador aqui, ou sem caminho na UI, reprova.
 */
describe('toda ferramenta tem caminho na UI e abre a tela certa', () => {
  // Um texto que só a tela da ferramenta mostra (não o rótulo, que também aparece nas listas).
  const MARCADOR: Record<IdDaFerramenta, string> = {
    inicio: 'Última atualização: 01/11/2026 07:08',
    estoque: 'Saldo dos itens vendidos por unidade',
    avisos: 'Nenhum aviso aqui',
    caixa: 'O dinheiro bateu?',
    vendas: 'Dia a dia: valor, mesas, ticket, cancelamentos e consumo',
    produtos: 'O que mais vende, do primeiro ao último',
    desempenho: 'O que os seus números dizem',
    horarios: 'Quando a loja enche?',
  };
  const NA_BARRA = new Set<string>(ABAS_DA_BARRA.map((a) => a.id));
  const FORA_DA_BARRA = FERRAMENTAS.filter((f) => !NA_BARRA.has(f.id));

  it('o marcador cobre exatamente as ferramentas do mapa', () => {
    expect(Object.keys(MARCADOR).sort()).toEqual(FERRAMENTAS.map((f) => f.id).sort());
  });

  it.each(FERRAMENTAS.map((f) => [f.id, f.rotulo] as const))(
    'pela barra ou pela lista Ferramentas do Dashboard: %s',
    async (id, rotulo) => {
      await montar();
      if (NA_BARRA.has(id)) {
        await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
        await fireEvent.press(screen.getByRole('tab', { name: rotulo }));
      } else {
        await fireEvent.press(screen.getByRole('button', { name: rotulo }));
      }
      expect(await screen.findByText(MARCADOR[id])).toBeTruthy();
    },
  );

  it.each(FORA_DA_BARRA.map((f) => [f.id, f.rotulo] as const))('pelo Menu: %s', async (id, rotulo) => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    await fireEvent.press(screen.getByRole('button', { name: rotulo }));
    expect(await screen.findByText(MARCADOR[id])).toBeTruthy();
  });

  it('inverso: os botões de ferramenta do Menu são exatamente as ferramentas fora da barra', async () => {
    await montar();
    await fireEvent.press(screen.getByRole('tab', { name: 'Menu' }));
    const rotulos = FERRAMENTAS.map((f) => f.rotulo);
    const noMenu = screen
      .getAllByRole('button')
      .map((b) => b.props.accessibilityLabel as string)
      .filter((nome) => rotulos.includes(nome));
    expect(noMenu.sort()).toEqual(FORA_DA_BARRA.map((f) => f.rotulo).sort());
  });

  it('inverso: a lista Ferramentas do Dashboard só tem ferramentas do mapa, sem repetir', async () => {
    await montar();
    const dashboard = FERRAMENTAS.filter((f) => f.id !== 'inicio').map((f) => f.rotulo);
    for (const rotulo of dashboard) {
      expect(screen.getAllByRole('button', { name: rotulo })).toHaveLength(1);
    }
  });
});

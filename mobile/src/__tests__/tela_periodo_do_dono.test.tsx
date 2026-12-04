/**
 * Dia / Semana / Mês nas telas navegáveis (Fase D, 2026-11-22): cada escolha lê UM documento do
 * PDV (`dia-…`, `semana-AAAA-Www`, `mes-AAAA-MM`) e mostra o que veio. Não existe mais o
 * "Período" (intervalo livre), que obrigava o app a somar dias.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import { MetricasDoDia, TendenciasDoPeriodo, lerMetricasDoDia, lerTendencias } from '../dono/metricas';
import { AtendentesAba } from '../telas/AtendentesAba';
import { ProdutosTela } from '../telas/ProdutosTela';
import { VendasTela } from '../telas/VendasTela';

const HOJE = new Date(2026, 10, 4, 10, 0); // quarta, semana ISO 45 (2 a 8 nov)

const produto = (nome: string, qtd: number, fat: string, pct: string, pos: number, barra: number) => ({
  produto: nome, quantidade: qtd, faturamento: fat, participacao_pct: pct,
  pos_quantidade: pos, pos_faturamento: pos, barra_quantidade: barra, barra_faturamento: barra,
});

const MES = lerMetricasDoDia({
  inicio: '2026-11-01',
  fim: '2026-11-30',
  faturamento: '100.00',
  vendas_fechadas: 2,
  dias_com_venda: 2,
  mesas_atendidas: 1,
  ticket_medio: '50.00',
  vendas_canceladas: 1,
  pagamentos: { PIX: '90.00', CONSUMO_INTERNO: '10.00' },
  por_produto: [produto('Lanche', 9, '94.45', '94.5', 1, 100), produto('Bolo', 1, '5.55', '5.6', 2, 11)],
  pessoas: {
    atendentes: [
      { nome: 'Bia', vendas: 1, faturamento: '94.45', participacao_pct: '94.5', barra_faturamento: 100, pos_faturamento: 1 },
      { nome: 'Ana', vendas: 1, faturamento: '5.55', participacao_pct: '5.6', barra_faturamento: 6, pos_faturamento: 2 },
    ],
    operadores: [{ nome: 'Caixa 1', vendas: 2, faturamento: '100.00', participacao_pct: '100.0', barra: 100, pos: 1 }],
    consumo: [],
  },
});

const SEMANA_45 = lerMetricasDoDia({
  inicio: '2026-11-02', fim: '2026-11-08', faturamento: '40.00', vendas_fechadas: 1, dias_com_venda: 1,
  por_produto: [produto('Suco', 4, '40.00', '100.0', 1, 100)],
});
const SEMANA_44 = lerMetricasDoDia({
  inicio: '2026-10-26', fim: '2026-11-01', faturamento: '7.00', vendas_fechadas: 1, dias_com_venda: 1,
  por_produto: [produto('Água', 2, '7.00', '100.0', 1, 100)],
});
const DIA = lerMetricasDoDia({
  dia: '2026-11-04', faturamento: '12.00', vendas_fechadas: 1, dias_com_venda: 1,
  por_produto: [produto('Pastel', 2, '12.00', '100.0', 1, 100)],
});

function carregador(docs: Record<string, MetricasDoDia | null>) {
  return jest.fn(async (id: string) => docs[id] ?? null);
}

describe('Produtos: um documento por escolha', () => {
  it('Mês lê mes-AAAA-MM e mostra a fatia que o PDV mandou, sem recalcular', async () => {
    const carregar = carregador({ 'mes-2026-11': MES });
    await render(<ProdutosTela carregarDias={null} carregarMetrica={carregar} hoje={HOJE} />);

    expect(await screen.findByText('Bolo')).toBeTruthy();
    expect(carregar).toHaveBeenCalledWith('mes-2026-11');
    expect(screen.getByText('5,6%')).toBeTruthy(); // 555/10000: o PDV arredonda para 5,6 (o float do app dava 5,5)
    expect(screen.getByText('94,5%')).toBeTruthy();
    expect(screen.getByText(/^2 dias com venda/)).toBeTruthy();
    expect(screen.getAllByRole('tab').map((t) => t.props.accessibilityLabel)).toEqual(['Dia', 'Semana', 'Mês']);
    expect(screen.queryByRole('tab', { name: 'Período' })).toBeNull();
  });

  it('Semana lê semana-AAAA-Www, navega para a semana anterior e não passa da semana de hoje', async () => {
    const carregar = carregador({ 'mes-2026-11': MES, 'semana-2026-W45': SEMANA_45, 'semana-2026-W44': SEMANA_44 });
    await render(<ProdutosTela carregarDias={null} carregarMetrica={carregar} hoje={HOJE} />);
    await screen.findByText('Bolo');

    await fireEvent.press(screen.getByRole('tab', { name: 'Semana' }));
    expect(await screen.findByText('Suco')).toBeTruthy();
    expect(screen.getByText('2 a 8 nov 2026')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Próxima semana' }).props.accessibilityState).toEqual(
      expect.objectContaining({ disabled: true }),
    );

    await fireEvent.press(screen.getByRole('button', { name: 'Semana anterior' }));
    expect(await screen.findByText('Água')).toBeTruthy();
    expect(screen.getByText('26 out a 1 nov 2026')).toBeTruthy(); // a semana que atravessa o mês
    expect(carregar).toHaveBeenCalledWith('semana-2026-W44');
  });

  it('Dia lê o documento do dia escolhido', async () => {
    const carregar = carregador({ 'mes-2026-11': MES, 'dia-2026-11-04': DIA });
    await render(<ProdutosTela carregarDias={null} carregarMetrica={carregar} hoje={HOJE} />);
    await screen.findByText('Bolo');

    await fireEvent.press(screen.getByRole('tab', { name: 'Dia' }));
    expect(await screen.findByText('Pastel')).toBeTruthy();
    expect(carregar).toHaveBeenCalledWith('dia-2026-11-04');
  });

  it('documento antigo sem dias_com_venda omite a contagem; sem documento diz "sem dados"', async () => {
    const antigo = lerMetricasDoDia({ inicio: '2026-11-01', faturamento: '5.55', por_produto: [produto('Bolo', 1, '5.55', '100.0', 1, 100)] });
    await render(<ProdutosTela carregarDias={null} carregarMetrica={carregador({ 'mes-2026-11': antigo })} hoje={HOJE} />);
    await screen.findByText('Bolo');
    expect(screen.queryByText(/dias com venda/)).toBeNull();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();

    await fireEvent.press(screen.getByRole('tab', { name: 'Semana' }));
    expect(await screen.findByText('Sem dados neste período')).toBeTruthy();
  });
});

const TENDENCIAS: TendenciasDoPeriodo = lerTendencias({
  gerado_em: '2026-11-04T06:00:00',
  ate: '2026-11-03',
  pessoas: [
    {
      nome: 'Ana', dias_de_casa: 90, janela_dias: 30, situacao: 'COM_BASE', motivo: null, faltam_dias: null,
      direcao: 'SUBINDO',
      atual: { dias_trabalhados: 20, vendas: 100, faturamento: '4000.00' },
      anterior: { dias_trabalhados: 18, vendas: 90, faturamento: '3000.00' },
      metricas: [{ id: 'ticket_medio', unidade: 'REAIS', atual: '40.00', anterior: '33.33', variacao_pct: '+20.0', situacao: 'MELHOROU' }],
    },
    {
      nome: 'Bia', dias_de_casa: 18, janela_dias: null, situacao: 'SEM_BASE', motivo: 'POUCO_TEMPO', faltam_dias: 10,
      direcao: null, atual: null, anterior: null, metricas: [],
    },
  ],
})!;

describe('Funcionários → Atendentes', () => {
  it('lê pessoas do documento do período: atendentes e caixa com o que o PDV mandou', async () => {
    await render(
      <AtendentesAba carregarDias={null} carregarMetrica={carregador({ 'mes-2026-11': MES })} tendencias={null} hoje={HOJE} versao={0} />,
    );
    expect(await screen.findByText('Bia')).toBeTruthy();
    expect(screen.getAllByText('R$ 94,45').length).toBeGreaterThan(0);
    expect(screen.getAllByText('94,5%').length).toBeGreaterThan(0);
    expect(screen.getByText('Caixa 1')).toBeTruthy();
    expect(screen.getByText(/Total vendido no período: R\$ 100,00/)).toBeTruthy();
    expect(screen.queryByRole('tab', { name: 'Período' })).toBeNull();
  });

  it('cada atendente ganha o selo da tendência com o texto que vem do PDV', async () => {
    await render(
      <AtendentesAba carregarDias={null} carregarMetrica={carregador({ 'mes-2026-11': MES })} tendencias={TENDENCIAS} hoje={HOJE} versao={0} />,
    );
    await screen.findByText('Caixa 1');
    expect(screen.getByText('Ritmo maior')).toBeTruthy();
    expect(screen.getByText('Últimos 30 dias contra os 30 anteriores, por dia trabalhado.')).toBeTruthy();
    expect(screen.getByText('Ticket médio: R$ 40,00 (antes R$ 33,33, +20,0%)')).toBeTruthy();
    expect(screen.getByText('Ainda sem base para comparar')).toBeTruthy();
    expect(screen.getByText('18 dias de casa. A comparação começa com 28 (faltam 10).')).toBeTruthy();
  });

  it('sem o documento de tendências, diz que ainda não chegou e não quebra', async () => {
    await render(
      <AtendentesAba carregarDias={null} carregarMetrica={carregador({ 'mes-2026-11': MES })} tendencias={null} hoje={HOJE} versao={0} />,
    );
    await screen.findByText('Caixa 1');
    expect(screen.getByText(/O PDV ainda não publicou a tendência/)).toBeTruthy();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
  });
});

describe('Vendas: o rodapé do mês vem do documento do mês', () => {
  const dias = async (lista: string[]) =>
    Object.fromEntries(lista.map((d) => [d, d === '2026-11-02' ? lerMetricasDoDia({ dia: d, faturamento: '40.00', vendas_fechadas: 1 }) : null]));

  it('o total, as mesas, o ticket, as canceladas e o consumo do rodapé são os do mes-AAAA-MM', async () => {
    const vendas = jest.fn().mockResolvedValue({ ok: true, vendas: [], cortou: false });
    await render(<VendasTela carregar={vendas} carregarDias={dias} carregarMetrica={carregador({ 'mes-2026-11': MES })} hoje={HOJE} />);
    expect(await screen.findByText('100,00')).toBeTruthy(); // o rodapé: o PDV somou, não o app
    expect(screen.getByText('50,00')).toBeTruthy();
    expect(screen.getByText('10,00')).toBeTruthy();
    expect(screen.getByText('40,00')).toBeTruthy(); // a linha do dia 2
  });

  it('sem o documento do mês o rodapé mostra "—", nunca uma soma feita no app', async () => {
    const vendas = jest.fn().mockResolvedValue({ ok: true, vendas: [], cortou: false });
    await render(<VendasTela carregar={vendas} carregarDias={dias} carregarMetrica={carregador({})} hoje={HOJE} />);
    expect(await screen.findByText('40,00')).toBeTruthy();
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
    expect(screen.getByLabelText('Total do mês: sem documento do PDV')).toBeTruthy();
  });
});

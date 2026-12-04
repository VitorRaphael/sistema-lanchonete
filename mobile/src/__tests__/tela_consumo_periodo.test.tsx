/**
 * Funcionários → Consumo em Dia / Semana / Mês (Fase D, 2026-11-22): o total e o em aberto de
 * cada funcionário vêm prontos do PDV (`por_funcionario`, `por_dia`, `consumo/semana-…`). O app
 * não soma centavo nenhum; documento antigo sem os campos mostra "—".
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import { ConsumoDoMes, lerConsumoDoMes } from '../dono/equipe';
import { ConsumoAba } from '../telas/ConsumoAba';

const HOJE = new Date(2026, 10, 7, 10, 0); // sábado, semana ISO 45

const retirada = (id: number, funcionario_id: number, nome: string, em: string, valor: string, pendente: string) => ({
  id, funcionario_id, nome, em, valor, quitado: '0.00', pendente,
  situacao: pendente === '0.00' ? 'PAGO' : 'ABERTO', assinatura: null, itens: [],
});
const total = (funcionario_id: number, nome: string, t: string, aberto: string, pos: number) => ({
  funcionario_id, nome, retiradas: 1, total: t, em_aberto: aberto, pos,
});

const MES = lerConsumoDoMes({
  mes: '2026-11',
  total: '31.50',
  em_aberto: '7.50',
  por_funcionario: [total(9, 'Ana', '24.00', '0.00', 1), total(7, 'Zé', '7.50', '7.50', 2)],
  por_dia: {
    '2026-11-03': { total: '24.00', em_aberto: '0.00', funcionarios: [total(9, 'Ana', '24.00', '0.00', 1)] },
    '2026-11-04': { total: '7.50', em_aberto: '7.50', funcionarios: [total(7, 'Zé', '7.50', '7.50', 1)] },
  },
  retiradas: [
    retirada(2, 7, 'Zé', '2026-11-04T19:00:00', '7.50', '7.50'),
    retirada(1, 9, 'Ana', '2026-11-03T20:15:00', '24.00', '0.00'),
  ],
})!;

const SEMANA = lerConsumoDoMes({
  inicio: '2026-11-02',
  fim: '2026-11-08',
  total: '0.30',
  em_aberto: '0.30',
  por_funcionario: [total(7, 'Zé', '0.30', '0.30', 1)],
  por_dia: {},
  retiradas: [retirada(5, 7, 'Zé', '2026-11-05T12:00:00', '0.30', '0.30')],
})!;

function montar(docs: Record<string, ConsumoDoMes | null>) {
  const carregar = jest.fn(async (id: string) => docs[id] ?? null);
  return {
    carregar,
    tela: render(
      <ConsumoAba carregar={carregar} emAberto={null} pedidosPendentes={[]} aoQuitar={null} hoje={HOJE} versao={0} />,
    ),
  };
}

describe('consumo por período', () => {
  it('Mês: lê consumo/mes-AAAA-MM e mostra os totais de cada um como vieram', async () => {
    const { carregar, tela } = montar({ 'mes-2026-11': MES });
    await tela;
    expect(await screen.findByText('R$ 31,50')).toBeTruthy(); // Consumido
    expect(screen.getByText('R$ 7,50 no período · R$ 7,50 em aberto')).toBeTruthy();
    expect(screen.getByText('R$ 24,00 no período · tudo pago')).toBeTruthy();
    expect(carregar).toHaveBeenCalledWith('mes-2026-11');
    // a ordem é a do PDV (pos): Ana, que consumiu mais, primeiro
    const nomes = screen.getAllByText(/^(Ana|Zé)$/).map((n) => n.props.children);
    expect(nomes).toEqual(['Ana', 'Zé']);
  });

  it('Dia: os totais são os do dia, lidos de por_dia, e só as retiradas do dia aparecem', async () => {
    const { tela } = montar({ 'mes-2026-11': MES });
    await tela;
    await screen.findByText('R$ 31,50');
    await fireEvent.press(screen.getByRole('tab', { name: 'Dia' }));
    await fireEvent.press(screen.getByLabelText('Dia 4', { exact: true }));
    expect(await screen.findByText('R$ 7,50 no período · R$ 7,50 em aberto')).toBeTruthy();
    expect(screen.queryByText(/^Ana$/)).toBeNull();
  });

  it('Semana: lê consumo/semana-AAAA-Www (a soma 0,10 + 0,20 é do PDV)', async () => {
    const { carregar, tela } = montar({ 'mes-2026-11': MES, 'semana-2026-W45': SEMANA });
    await tela;
    await screen.findByText('R$ 31,50');
    await fireEvent.press(screen.getByRole('tab', { name: 'Semana' }));
    expect(await screen.findByText('R$ 0,30 no período · R$ 0,30 em aberto')).toBeTruthy();
    expect(carregar).toHaveBeenCalledWith('semana-2026-W45');
  });

  it('documento antigo, sem os totais por funcionário: mostra "—" e nunca NaN', async () => {
    const antigo = lerConsumoDoMes({
      mes: '2026-11', total: '31.50', em_aberto: '7.50',
      retiradas: [retirada(2, 7, 'Zé', '2026-11-04T19:00:00', '7.50', '7.50')],
    })!;
    const { tela } = montar({ 'mes-2026-11': antigo });
    await tela;
    expect(await screen.findByText('R$ 31,50')).toBeTruthy(); // o total do mês já existia
    expect(screen.getByText('— no período')).toBeTruthy();
    await fireEvent.press(screen.getByRole('tab', { name: 'Dia' }));
    await fireEvent.press(screen.getByLabelText('Dia 4', { exact: true }));
    expect(screen.getAllByText('—').length).toBeGreaterThan(0);
    expect(screen.queryByText(/NaN|undefined/)).toBeNull();
  });
});

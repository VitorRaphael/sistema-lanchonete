/**
 * Abrir uma retirada na aba Consumo (2026-11-07): abaixo da assinatura vêm os
 * itens que o funcionário levou, com a data de cada um e o valor.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import { ConsumoDoMes } from '../dono/equipe';
import { ConsumoAba } from '../telas/ConsumoAba';

const MES: ConsumoDoMes = {
  mes: '2026-11',
  total: '30.00',
  emAberto: '30.00',
  porFuncionario: null,
  porDia: null,
  retiradas: [
    {
      id: 1,
      funcionarioId: 3,
      nome: 'Ana',
      em: '2026-11-03T20:15:00',
      valor: '24.00',
      quitado: '0.00',
      pendente: '24.00',
      situacao: 'ABERTO',
      assinatura: null,
      itens: [
        { produto: 'X-Burger', quantidade: 2, valorUnitario: '12.00', valor: '24.00', em: '2026-11-03T20:10:00' },
      ],
    },
    {
      id: 2,
      funcionarioId: 3,
      nome: 'Ana',
      em: '2026-11-04T19:00:00',
      valor: '6.00',
      quitado: '0.00',
      pendente: '6.00',
      situacao: 'ABERTO',
      assinatura: null,
      itens: [],
    },
  ],
};

async function montar() {
  await render(
    <ConsumoAba
      carregar={async () => MES}
      emAberto={null}
      pedidosPendentes={[]}
      aoQuitar={null}
      hoje={new Date(2026, 10, 7)}
      versao={0}
    />,
  );
}

describe('a retirada aberta', () => {
  it('mostra os itens levados, com a data do item e o valor, abaixo da assinatura', async () => {
    await montar();
    await fireEvent.press(await screen.findByLabelText('Retirada de R$ 24,00'));

    expect(screen.getByText('ITENS RETIRADOS')).toBeTruthy();
    expect(screen.getByText('2× X-Burger')).toBeTruthy();
    expect(screen.getByText('03/11 às 20:10')).toBeTruthy();
    expect(screen.getAllByText('R$ 24,00').length).toBeGreaterThan(0);
  });

  it('retirada que o PDV ainda não republicou diz isso, em vez de ficar em branco', async () => {
    await montar();
    await fireEvent.press(await screen.findByLabelText('Retirada de R$ 6,00'));

    expect(screen.getByText('O PDV ainda não enviou os itens desta retirada.')).toBeTruthy();
  });

  it('os itens só aparecem na retirada aberta', async () => {
    await montar();
    await screen.findByLabelText('Retirada de R$ 24,00');

    expect(screen.queryByText('2× X-Burger')).toBeNull();
  });
});

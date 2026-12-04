/**
 * O fechamento do caixa no app do dono (2026-11-07): cada turno traz, como a
 * bobina do PDV, tudo o que saiu nele — quantidade, produto, preço praticado e
 * valor. A tela só exibe: nenhuma conta é feita aqui.
 */

import { render, screen } from '@testing-library/react-native';

import { lerMetricasDoDia } from '../dono/metricas';
import { CaixaTela } from '../telas/CaixaTela';

const TURNO = {
  id: 5,
  numero: 1,
  aberto_por: 'Pai',
  fechado_por: 'Pai',
  fechado_em: '2026-11-06T23:00:00',
  situacao: 'EXATO',
  comandas: 3,
  esperado_dinheiro: '110.00',
  contado_dinheiro: '110.00',
  diferenca_dinheiro: '0.00',
  esperado_maquininha: '0.00',
  contado_maquininha: '0.00',
  diferenca_maquininha: '0.00',
};

function montar(itens: unknown) {
  const doc = lerMetricasDoDia({
    dia: '2026-11-06',
    faturamento: '82.00',
    caixa: { turnos: 1, conferidos: 1, com_diferenca: 0, faltas: '0.00', sobras: '0.00' },
    turnos: [{ ...TURNO, ...(itens === undefined ? {} : { itens }) }],
  });
  return render(
    <CaixaTela carregarDias={async () => ({ '2026-11-06': doc })} hoje={new Date(2026, 10, 6)} />,
  );
}

describe('itens do turno fechado', () => {
  it('lista tudo o que saiu, com o preço praticado e o valor como vieram', async () => {
    await montar([
      { produto: 'Aipim Frito', quantidade: 3, valor_unitario: '20.00', valor: '60.00' },
      { produto: 'Aipim Frito', quantidade: 1, valor_unitario: '22.00', valor: '22.00' },
    ]);

    expect(await screen.findByText('Itens vendidos no turno')).toBeTruthy();
    expect(screen.getByText('3× Aipim Frito')).toBeTruthy();
    expect(screen.getByText('R$ 20,00 cada')).toBeTruthy();
    expect(screen.getByText('R$ 60,00')).toBeTruthy();
    // O mesmo produto a outro preço é outra linha, como na bobina.
    expect(screen.getByText('1× Aipim Frito')).toBeTruthy();
    expect(screen.getByText('R$ 22,00 cada')).toBeTruthy();
  });

  it('turno que o PDV ainda não republicou diz isso, em vez de parecer que nada saiu', async () => {
    await montar(undefined);

    expect(await screen.findByText('O PDV ainda não enviou os itens deste turno.')).toBeTruthy();
  });
});

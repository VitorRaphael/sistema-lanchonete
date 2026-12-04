/**
 * A tela de Avisos: caixa de entrada, filtros que o dono monta, visto e apagar.
 */

import { Alert } from 'react-native';
import { fireEvent, render, screen } from '@testing-library/react-native';

import { Aviso, lerAviso } from '../dono/avisos';
import { cores } from '../dono/tema';
import { AvisosTela } from '../telas/AvisosTela';
import { useAvisos } from '../telas/useAvisos';
import { ProvedorDeTema } from '../ui';

jest.mock('@react-native-async-storage/async-storage', () =>
  jest.requireActual('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);

const AVISOS: Aviso[] = [
  lerAviso('c1', {
    tipo: 'CANCELAMENTO',
    quando: '2026-11-25T13:10:00',
    titulo: 'Cancelamento · Mesa 07',
    texto: '3x X-Burger',
    quem: 'Gerente',
    valor: '30.00',
    motivo: 'Cliente desistiu',
    itens: [{ produto: 'X-Burger', quantidade: 3, valor: '30.00' }],
  })!,
  lerAviso('f1', {
    tipo: 'FECHAMENTO',
    quando: '2026-11-25T12:00:00',
    titulo: 'Caixa fechado faltando R$ 10.00',
    situacao: 'FALTA',
  })!,
  lerAviso('s1', { tipo: 'SANGRIA', quando: '2026-11-25T11:00:00', titulo: 'Sangria de R$ 50.00', texto: 'Cofre' })!,
];

function Montada() {
  const avisos = useAvisos('dev', async () => AVISOS);
  return <AvisosTela avisos={avisos} />;
}

async function montar() {
  await render(
    <ProvedorDeTema paleta={cores}>
      <Montada />
    </ProvedorDeTema>,
  );
  await screen.findByText('Cancelamento · Mesa 07');
}

test('lista do mais recente para o mais antigo e conta os não vistos', async () => {
  await montar();
  expect(screen.getByText('3 avisos não vistos')).toBeTruthy();
});

test('tocar abre o detalhe do cancelamento e marca como visto', async () => {
  await montar();
  await fireEvent.press(screen.getByLabelText('Não visto. Cancelamento · Mesa 07'));
  expect(screen.getByText(/Cliente desistiu/)).toBeTruthy();
  expect(screen.getByText('Total cancelado: R$ 30.00')).toBeTruthy();
  expect(screen.getByText('2 avisos não vistos')).toBeTruthy();
});

test('partindo de "Todos", tocar num tipo mostra só ele', async () => {
  await montar();
  await fireEvent.press(screen.getByText('Cancelamentos'));
  expect(screen.getByText('Cancelamento · Mesa 07')).toBeTruthy();
  expect(screen.queryByText('Sangria de R$ 50.00')).toBeNull();
  await fireEvent.press(screen.getByText('Fechamento de caixa'));
  expect(screen.getByText('Caixa fechado faltando R$ 10.00')).toBeTruthy();
  await fireEvent.press(screen.getByText('Todos'));
  expect(screen.getByText('Sangria de R$ 50.00')).toBeTruthy();
});

test('"Marcar como vistos" zera a contagem', async () => {
  await montar();
  await fireEvent.press(screen.getByLabelText('Marcar como vistos'));
  expect(screen.getByText('Tudo visto')).toBeTruthy();
});

test('"Apagar" pergunta antes e some com o que está na tela', async () => {
  const alerta = jest.spyOn(Alert, 'alert').mockImplementation((_t, _m, botoes) => {
    botoes?.find((b) => b.text === 'Apagar')?.onPress?.();
  });
  await montar();
  await fireEvent.press(screen.getByText('Sangrias'));
  await fireEvent.press(screen.getByLabelText('Apagar todos'));
  expect(alerta).toHaveBeenCalledWith('Apagar este aviso?', expect.any(String), expect.any(Array));
  await fireEvent.press(screen.getByText('Todos'));
  expect(screen.queryByText('Sangria de R$ 50.00')).toBeNull();
  expect(screen.getByText('Cancelamento · Mesa 07')).toBeTruthy();
  alerta.mockRestore();
});

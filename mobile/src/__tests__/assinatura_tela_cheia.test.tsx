/**
 * O papel da assinatura do consumo (`telas/AssinaturaTelaCheia.tsx`).
 *
 * Trava o pedido de 2026-11-26: abre deitado (num lado só, sem girar) e volta
 * em pé ao fechar; X no
 * canto superior esquerdo cancela, ✓ no direito confirma, e o repetir na ponta
 * da linha apaga o traço para tentar de novo.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import { AssinaturaTelaCheia } from '../telas/AssinaturaTelaCheia';

const mockLock = jest.fn((_o: unknown) => Promise.resolve());
jest.mock('expo-screen-orientation', () => ({
  lockAsync: (o: unknown) => mockLock(o),
  OrientationLock: {
    LANDSCAPE: 'LANDSCAPE',
    LANDSCAPE_RIGHT: 'LANDSCAPE_RIGHT',
    PORTRAIT_UP: 'PORTRAIT_UP',
  },
}));

jest.mock('react-native-safe-area-context', () => {
  const { View } = jest.requireActual('react-native');
  return { SafeAreaView: View };
});

async function montar(props: Partial<Parameters<typeof AssinaturaTelaCheia>[0]> = {}) {
  const aoConfirmar = jest.fn();
  const aoCancelar = jest.fn();
  const tela = await render(
    <AssinaturaTelaCheia
      visivel
      nome="Ana"
      aoConfirmar={aoConfirmar}
      aoCancelar={aoCancelar}
      {...props}
    />,
  );
  const papel = screen.getByTestId('papel-da-assinatura');
  await fireEvent(papel, 'layout', { nativeEvent: { layout: { width: 800, height: 360 } } });
  return { ...tela, papel, aoConfirmar, aoCancelar };
}

async function assinar(papel: ReturnType<typeof screen.getByTestId>) {
  const ponto = (x: number, y: number) => ({ nativeEvent: { locationX: x, locationY: y } });
  await fireEvent(papel, 'responderGrant', ponto(100, 200));
  for (let x = 110; x <= 400; x += 10) {
    await fireEvent(papel, 'responderMove', ponto(x, 200 + ((x / 10) % 3) * 15));
  }
}

beforeEach(() => mockLock.mockClear());

test('abre deitado travado num lado só e volta em pé ao fechar', async () => {
  const { unmount } = await montar();
  expect(mockLock).toHaveBeenLastCalledWith('LANDSCAPE_RIGHT');
  expect(mockLock).not.toHaveBeenCalledWith('LANDSCAPE');
  await unmount();
  expect(mockLock).toHaveBeenLastCalledWith('PORTRAIT_UP');
});

test('o X cancela sem confirmar nada', async () => {
  const { aoCancelar, aoConfirmar } = await montar();
  await fireEvent.press(screen.getByLabelText('Cancelar assinatura'));
  expect(aoCancelar).toHaveBeenCalledTimes(1);
  expect(aoConfirmar).not.toHaveBeenCalled();
});

test('o ✓ só confirma depois de assinar', async () => {
  const { papel, aoConfirmar } = await montar();
  await fireEvent.press(screen.getByLabelText('Confirmar assinatura'));
  expect(aoConfirmar).not.toHaveBeenCalled();

  await assinar(papel);
  await fireEvent.press(screen.getByLabelText('Confirmar assinatura'));
  expect(aoConfirmar).toHaveBeenCalledTimes(1);
});

test('o repetir apaga o traço e o ✓ apaga junto', async () => {
  const { papel, aoConfirmar } = await montar();
  await assinar(papel);

  await fireEvent.press(screen.getByLabelText('Repetir assinatura'));
  await fireEvent.press(screen.getByLabelText('Confirmar assinatura'));

  expect(aoConfirmar).not.toHaveBeenCalled();
  expect(screen.getByText('Assine em cima da linha')).toBeTruthy();
  expect(screen.queryByText('Limpar')).toBeNull();
});

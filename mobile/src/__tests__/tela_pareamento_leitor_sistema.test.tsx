/**
 * O leitor do sistema (Google code scanner) é a saída quando o leitor embutido
 * na tela abre a câmera e nunca decodifica: o QR lido por ele segue o mesmo
 * caminho do QR da câmera embutida.
 */

import { act, fireEvent, render, screen } from '@testing-library/react-native';

import { PareamentoTela } from '../telas/PareamentoTela';

const mockLancar = jest.fn().mockResolvedValue(undefined);
let mockCameraProps: { onBarcodeScanned?: (e: { data: string }) => void } | null = null;
let mockOuvinte: ((e: { data: string }) => void) | null = null;
const mockRemover = jest.fn();

jest.mock('expo-camera', () => {
  const CameraView = (props: { onBarcodeScanned?: (e: { data: string }) => void }) => {
    mockCameraProps = props;
    return null;
  };
  CameraView.launchScanner = (...a: unknown[]) => mockLancar(...a);
  CameraView.onModernBarcodeScanned = (f: (e: { data: string }) => void) => {
    mockOuvinte = f;
    return { remove: mockRemover };
  };
  return { CameraView, useCameraPermissions: () => [{ granted: true, canAskAgain: true }, jest.fn()] };
});

describe('leitor do sistema no pareamento', () => {
  it('abre o leitor do sistema só para QR', async () => {
    await render(<PareamentoTela aoParear={jest.fn()} />);
    await fireEvent.press(screen.getByText('Ler o QR do caixa'));
    expect(mockLancar).toHaveBeenCalledWith({ barcodeTypes: ['qr'] });
  });

  it('um QR que não é do caixa mostra o aviso, como na câmera embutida', async () => {
    await render(<PareamentoTela aoParear={jest.fn()} />);
    await act(async () => mockOuvinte?.({ data: 'https://exemplo.com' }));
    expect(screen.getByText(/não é o do caixa|não aponta para um caixa/)).toBeTruthy();
  });

  it('solta a assinatura ao sair da tela', async () => {
    const { unmount } = await render(<PareamentoTela aoParear={jest.fn()} />);
    await unmount();
    expect(mockRemover).toHaveBeenCalled();
  });

  it('se o leitor do sistema recusa, o mesmo botão passa a usar a câmera do app e mostra o motivo', async () => {
    mockLancar.mockRejectedValueOnce({ code: 'ERR_GOOGLE_PLAY_SERVICES_UNAVAILABLE', message: 'sem Google' });
    await render(<PareamentoTela aoParear={jest.fn()} />);
    await fireEvent.press(screen.getByText('Ler o QR do caixa'));
    expect(await screen.findByText(/ERR_GOOGLE_PLAY_SERVICES_UNAVAILABLE/)).toBeTruthy();
    expect(mockCameraProps?.onBarcodeScanned).toBeDefined();
  });

  it('voltar sem ler (cancelar) não é erro e não troca de leitor', async () => {
    mockLancar.mockRejectedValueOnce({ code: 'ERR_BARCODE_SCANNING_CANCELLED', message: 'Barcode scanning was cancelled' });
    mockCameraProps = null;
    await render(<PareamentoTela aoParear={jest.fn()} />);
    await fireEvent.press(screen.getByText('Ler o QR do caixa'));
    expect(screen.queryByText(/indisponível/)).toBeNull();
    expect(mockCameraProps).toBeNull();
  });
});

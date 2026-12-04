/**
 * Testes da tela de pareamento manual integrada ao App: na lanchonete só o
 * totem pareia pela rede da loja, então digitar à mão grava papel `'totem'`,
 * confere o token na vitrine do totem e abre o fluxo do totem.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';

import App from '../../App';

jest.mock('expo-camera', () => ({
  CameraView: () => null,
  useCameraPermissions: () => [{ granted: true, canAskAgain: true }, jest.fn()],
}));

jest.mock('expo-status-bar', () => ({
  StatusBar: () => null,
}));

jest.mock('react-native-safe-area-context', () => {
  const { View } = jest.requireActual('react-native');
  return {
    SafeAreaProvider: ({ children }: { children: React.ReactNode }) => <View>{children}</View>,
    SafeAreaView: ({ children }: { children: React.ReactNode }) => <View>{children}</View>,
  };
});

jest.mock('../dono/FluxoDoDono', () => ({
  FluxoDoDono: () => null,
}));

jest.mock('../totem/quiosque', () => ({
  ativarQuiosque: jest.fn().mockResolvedValue(undefined),
  desativarQuiosque: jest.fn().mockResolvedValue(undefined),
}));

const mockPapel = {
  papelGuardado: jest.fn(),
  guardarPapel: jest.fn(),
  esquecerPapel: jest.fn(),
};

jest.mock('../papel', () => ({
  papelGuardado: () => mockPapel.papelGuardado(),
  guardarPapel: (...a: unknown[]) => mockPapel.guardarPapel(...a),
  esquecerPapel: () => mockPapel.esquecerPapel(),
}));

const mockPareamento = {
  guardar: jest.fn(),
  recuperar: jest.fn(),
  esquecer: jest.fn(),
  atendenteGuardado: jest.fn(),
  guardarAtendente: jest.fn(),
};

jest.mock('../pareamento', () => ({
  ...jest.requireActual('../pareamento'),
  guardar: (...a: unknown[]) => mockPareamento.guardar(...a),
  recuperar: () => mockPareamento.recuperar(),
  esquecer: () => mockPareamento.esquecer(),
  atendenteGuardado: () => mockPareamento.atendenteGuardado(),
  guardarAtendente: (...a: unknown[]) => mockPareamento.guardarAtendente(...a),
}));

const mockNucleo = {
  saude: jest.fn(),
  mesas: jest.fn(),
  cardapio: jest.fn(),
  fotosDoCardapio: jest.fn(),
  funcionariosDoConsumo: jest.fn(),
};

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  saude: (...a: unknown[]) => mockNucleo.saude(...a),
  mesas: (...a: unknown[]) => mockNucleo.mesas(...a),
  cardapio: (...a: unknown[]) => mockNucleo.cardapio(...a),
  // Núcleo sem vitrine (404): o totem cai no cardápio por categorias.
  vitrineTotem: () => Promise.resolve(null),
  fonteDaFotoTotem: () => null,
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  funcionariosDoConsumo: (...a: unknown[]) => mockNucleo.funcionariosDoConsumo(...a),
}));

beforeEach(() => {
  jest.clearAllMocks();
  mockPapel.papelGuardado.mockResolvedValue('totem');
  mockPapel.guardarPapel.mockResolvedValue(undefined);
  mockPareamento.recuperar.mockResolvedValue(null);
  mockPareamento.guardar.mockResolvedValue(undefined);
  mockNucleo.saude.mockResolvedValue({
    versao_contrato: 1,
    loja: 'Lanchonete Exemplo',
    pareado: true,
    caixa_aberto: true,
  });
  mockNucleo.mesas.mockResolvedValue({
    versao_contrato: 1,
    mesas: [
      { id: 1, numero: 1, status: 'LIVRE', comanda_id: null, total: null },
    ],
  });
  mockNucleo.cardapio.mockResolvedValue({
    versao_contrato: 1,
    categorias: [{ id: 1, nome: 'Lanches', subcategorias: [] }],
    produtos: [],
  });
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  // B2.2: depois de parear como atendente vem "Quem está atendendo?".
  mockPareamento.atendenteGuardado.mockResolvedValue(null);
  mockPareamento.guardarAtendente.mockResolvedValue(undefined);
  mockNucleo.funcionariosDoConsumo.mockResolvedValue({
    versao_contrato: 1,
    funcionarios: [{ id: 7, nome: 'Zé', cargo: 'Garçom' }],
  });
});

describe('PareamentoTela — Digitar à mão', () => {
  it('pareia como totem, confere o token na vitrine e abre o fluxo do totem', async () => {
    await render(<App />);

    await fireEvent.press(await screen.findByLabelText('Digitar à mão'));
    await fireEvent.changeText(screen.getByPlaceholderText('192.168.0.12:8000'), '192.168.0.12:8000');
    await fireEvent.changeText(screen.getByPlaceholderText('Código do pareamento'), 'tok-totem');
    expect(screen.queryByText('Atendente')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Continuar'));

    expect(await screen.findByText('Onde você prefere comer?')).toBeTruthy();
    expect(mockPapel.guardarPapel).toHaveBeenCalledWith('totem');
    expect(mockPareamento.guardar).toHaveBeenCalledWith({
      conexao: { url: 'http://192.168.0.12:8000', token: 'tok-totem' },
      papel: 'totem',
    });
    expect(mockNucleo.mesas).not.toHaveBeenCalled();
  });
});

/**
 * O QR lido pela câmera do próprio celular (B2.1).
 *
 * O PDV diz "aponte a câmera do celular"; a câmera do Android abre o
 * `sistemalanchonete://parear?...` como link. Sem o esquema registrado no
 * `app.json` e sem o App tratar o link de entrada, nada abria. Aqui: o
 * esquema bate com o prefixo que `lerQr` entende, o link entra com o app
 * fechado (`getInitialURL`) e aberto (evento `url`) e vai pelo mesmo caminho
 * da câmera do app (`lerQr` + conferência do token), e trocar de papel pede
 * confirmação.
 */

import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Alert, AlertButton, Linking } from 'react-native';

import App from '../../App';
import appJson from '../../app.json';

/** O leitor do sistema: o teste dispara a leitura por `mockLerNaCamera`. */
let mockLerNaCamera: ((leitura: { data: string }) => void) | null = null;

jest.mock('expo-camera', () => {
  const CameraView = () => null;
  CameraView.launchScanner = jest.fn().mockResolvedValue(undefined);
  CameraView.onModernBarcodeScanned = (f: (leitura: { data: string }) => void) => {
    mockLerNaCamera = f;
    return { remove: jest.fn() };
  };
  return { CameraView, useCameraPermissions: () => [{ granted: true, canAskAgain: true }, jest.fn()] };
});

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
  vitrineTotem: jest.fn(),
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
  // A conferência do token no pareamento. `null` = caixa sem vitrine: o totem
  // cai no cardápio por categorias, que basta para a tela abrir.
  vitrineTotem: (...a: unknown[]) => mockNucleo.vitrineTotem(...a),
  fonteDaFotoTotem: () => null,
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  funcionariosDoConsumo: (...a: unknown[]) => mockNucleo.funcionariosDoConsumo(...a),
}));

const URL_DO_PDV = 'http://192.168.0.12:8000';
const LINK_TOTEM = `sistemalanchonete://parear?v=1&papel=totem&url=${URL_DO_PDV}&token=tok-totem`;
const LINK_OUTRO_CAIXA = 'sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.40:8001&token=tok-novo';
/** O QR do garçom do Sistema PDV (sem `papel`): não é deste sistema. */
const LINK_SEM_PAPEL = `sistemalanchonete://parear?v=1&url=${URL_DO_PDV}&token=tok-link`;
/** A tela de início do totem. */
const TOTEM_ABERTO = 'Onde você prefere comer?';

/** O ouvinte que o App pendurou em `Linking.addEventListener('url', ...)`. */
let ouvinteDoLink: ((evento: { url: string }) => void) | null = null;

function linkComOAppFechado(url: string | null) {
  jest.spyOn(Linking, 'getInitialURL').mockResolvedValue(url);
}

async function linkComOAppAberto(url: string) {
  await waitFor(() => expect(ouvinteDoLink).not.toBeNull());
  await act(async () => {
    ouvinteDoLink!({ url });
  });
}

/** Tablet que já está pareado e abre direto no totem. */
function jaPareadoComoTotem() {
  mockPapel.papelGuardado.mockResolvedValue('totem');
  mockPareamento.recuperar.mockResolvedValue({
    conexao: { url: URL_DO_PDV, token: 'tok-antigo' },
    papel: 'totem',
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  ouvinteDoLink = null;
  mockLerNaCamera = null;
  linkComOAppFechado(null);
  jest.spyOn(Linking, 'addEventListener').mockImplementation(((
    _evento: string,
    ouvinte: (evento: { url: string }) => void,
  ) => {
    ouvinteDoLink = ouvinte;
    return { remove: jest.fn() };
  }) as unknown as typeof Linking.addEventListener);
  jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);

  // Aparelho novo: nunca escolheu papel, nunca pareou.
  mockPapel.papelGuardado.mockResolvedValue(null);
  mockPapel.guardarPapel.mockResolvedValue(undefined);
  mockPapel.esquecerPapel.mockResolvedValue(undefined);
  mockPareamento.recuperar.mockResolvedValue(null);
  mockPareamento.guardar.mockResolvedValue(undefined);
  mockPareamento.esquecer.mockResolvedValue(undefined);
  mockNucleo.saude.mockResolvedValue({
    versao_contrato: 1,
    loja: 'Lanchonete Exemplo',
    pareado: true,
    caixa_aberto: true,
  });
  mockNucleo.mesas.mockResolvedValue({
    versao_contrato: 1,
    mesas: [{ id: 1, numero: 1, status: 'LIVRE', comanda_id: null, total: null }],
  });
  mockNucleo.cardapio.mockResolvedValue({
    versao_contrato: 1,
    categorias: [{ id: 1, nome: 'Lanches', subcategorias: [] }],
    produtos: [],
  });
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  mockNucleo.vitrineTotem.mockResolvedValue(null);
  // B2.2: depois de parear como atendente vem "Quem está atendendo?".
  mockPareamento.atendenteGuardado.mockResolvedValue(null);
  mockPareamento.guardarAtendente.mockResolvedValue(undefined);
  mockNucleo.funcionariosDoConsumo.mockResolvedValue({
    versao_contrato: 1,
    funcionarios: [{ id: 7, nome: 'Zé', cargo: 'Garçom' }],
  });
});

afterEach(() => {
  jest.restoreAllMocks();
});

/** Toca um botão do `Alert.alert` que o App abriu. */
async function tocarNoAlerta(rotulo: string) {
  const chamada = (Alert.alert as jest.Mock).mock.calls[0];
  const botoes = chamada[2] as AlertButton[];
  const botao = botoes.find((b) => b.text === rotulo);
  expect(botao).toBeDefined();
  await act(async () => {
    botao!.onPress?.();
  });
}

describe('app.json registra o esquema do QR', () => {
  it('o scheme é o mesmo prefixo que lerQr entende', () => {
    expect(appJson.expo).toHaveProperty('scheme', 'sistemalanchonete');
    expect(LINK_TOTEM.startsWith(`${(appJson.expo as { scheme?: string }).scheme}://parear`)).toBe(true);
  });
});

describe('link de pareamento com o app fechado (getInitialURL)', () => {
  it('aparelho novo pareia como totem pelo mesmo caminho da câmera', async () => {
    linkComOAppFechado(LINK_TOTEM);
    await render(<App />);

    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    expect(mockPareamento.guardar).toHaveBeenCalledWith({
      conexao: { url: URL_DO_PDV, token: 'tok-totem' },
      papel: 'totem',
    });
    expect(mockPapel.guardarPapel).toHaveBeenCalledWith('totem');
    // O token foi conferido na vitrine antes de ser gravado.
    expect(mockNucleo.vitrineTotem).toHaveBeenCalledWith({ url: URL_DO_PDV, token: 'tok-totem' });
    expect(Alert.alert).not.toHaveBeenCalled();
  });

  it('link do sistema apontando para fora da rede: avisa e não muda nada (ajuste de segurança)', async () => {
    jaPareadoComoTotem();
    linkComOAppFechado('sistemalanchonete://parear?v=1&papel=totem&url=http://203.0.113.9:8000&token=tok-falso');
    await render(<App />);

    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    expect((Alert.alert as jest.Mock).mock.calls[0][1]).toBe(
      'Este código não aponta para um caixa da rede da lanchonete.',
    );
    expect((Alert.alert as jest.Mock).mock.calls[0][2]).toBeUndefined();
    expect(mockPareamento.guardar).not.toHaveBeenCalled();
  });

  it('o QR do garçom (sem papel) e link que não é de pareamento são ignorados', async () => {
    linkComOAppFechado(LINK_SEM_PAPEL);
    await render(<App />);

    expect(await screen.findByText('Quem está usando este aparelho?')).toBeTruthy();
    expect(mockPareamento.guardar).not.toHaveBeenCalled();
    expect(Alert.alert).not.toHaveBeenCalled();
  });
});

describe('link de pareamento com o app aberto (evento url)', () => {
  it('aparelho novo pareia como totem', async () => {
    await render(<App />);
    expect(await screen.findByText('Quem está usando este aparelho?')).toBeTruthy();

    await linkComOAppAberto(LINK_TOTEM);

    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    expect(mockPapel.guardarPapel).toHaveBeenCalledWith('totem');
    expect(mockPareamento.guardar).toHaveBeenCalledWith({
      conexao: { url: URL_DO_PDV, token: 'tok-totem' },
      papel: 'totem',
    });
    expect(Alert.alert).not.toHaveBeenCalled();
  });

  it('tablet já pareado: pergunta mostrando o endereço novo e, em "Cancelar", nada muda', async () => {
    jaPareadoComoTotem();
    await render(<App />);
    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();

    await linkComOAppAberto(LINK_OUTRO_CAIXA);

    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    expect((Alert.alert as jest.Mock).mock.calls[0][0]).toBe(
      'Trocar o caixa deste aparelho para 192.168.0.40:8001?',
    );
    expect((Alert.alert as jest.Mock).mock.calls[0][1]).toBe(
      'Confirme só se o código foi lido na tela do caixa desta loja.',
    );
    await tocarNoAlerta('Cancelar');

    expect(screen.getByText(TOTEM_ABERTO)).toBeTruthy();
    expect(mockPareamento.guardar).not.toHaveBeenCalled();
    expect(mockNucleo.vitrineTotem).not.toHaveBeenCalledWith({ url: 'http://192.168.0.40:8001', token: 'tok-novo' });
  });

  it('tablet já pareado: em "Trocar", troca o caixa e o token', async () => {
    jaPareadoComoTotem();
    await render(<App />);
    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();

    await linkComOAppAberto(LINK_OUTRO_CAIXA);
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    await tocarNoAlerta('Trocar');

    await waitFor(() =>
      expect(mockPareamento.guardar).toHaveBeenCalledWith({
        conexao: { url: 'http://192.168.0.40:8001', token: 'tok-novo' },
        papel: 'totem',
      }),
    );
  });

  it('app da dona: pergunta antes de virar totem', async () => {
    mockPapel.papelGuardado.mockResolvedValue('dono');
    await render(<App />);
    await waitFor(() => expect(mockPapel.papelGuardado).toHaveBeenCalled());

    await linkComOAppAberto(LINK_TOTEM);

    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    expect((Alert.alert as jest.Mock).mock.calls[0][1]).toBe(
      'Este aparelho é o da dona e o código lido é o do totem.',
    );
    expect(mockPareamento.guardar).not.toHaveBeenCalled();
  });

  it('link com código antigo num tablet pareado: mostra o erro e deixa voltar sem trocar', async () => {
    jaPareadoComoTotem();
    await render(<App />);
    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    const { FalhaDoNucleo } = jest.requireActual('../nucleo');
    mockNucleo.vitrineTotem.mockRejectedValueOnce(
      new FalhaDoNucleo('TOKEN', 'Este aparelho não está pareado com o caixa.', 'NaoAutorizadoError'),
    );

    await linkComOAppAberto(LINK_OUTRO_CAIXA);
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    await tocarNoAlerta('Trocar');

    expect(await screen.findByText('Este código é antigo. Gere um novo no PDV e leia de novo.')).toBeTruthy();
    expect(mockPareamento.guardar).not.toHaveBeenCalled();
    expect(mockPareamento.esquecer).not.toHaveBeenCalled();

    await fireEvent.press(screen.getByLabelText('Voltar sem trocar'));

    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
  });

  it('a câmera de dentro do app ("Conectar ao caixa") continua sem confirmação extra', async () => {
    jaPareadoComoTotem();
    await render(<App />);
    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    const { FalhaDoNucleo } = jest.requireActual('../nucleo');
    mockNucleo.vitrineTotem.mockRejectedValueOnce(
      new FalhaDoNucleo('TOKEN', 'Este aparelho não está pareado com o caixa.', 'NaoAutorizadoError'),
    );
    await linkComOAppAberto(LINK_OUTRO_CAIXA);
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledTimes(1));
    await tocarNoAlerta('Trocar');
    expect(await screen.findByText('Este código é antigo. Gere um novo no PDV e leia de novo.')).toBeTruthy();

    await act(async () => {
      mockLerNaCamera!({ data: LINK_OUTRO_CAIXA });
    });

    expect(await screen.findByText(TOTEM_ABERTO)).toBeTruthy();
    expect(mockPareamento.guardar).toHaveBeenCalledWith({
      conexao: { url: 'http://192.168.0.40:8001', token: 'tok-novo' },
      papel: 'totem',
    });
    expect(Alert.alert).toHaveBeenCalledTimes(1);
  });
});

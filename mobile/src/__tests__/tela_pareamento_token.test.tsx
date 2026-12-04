/**
 * O pareamento só termina com o token conferido numa rota do papel lido (B2.1).
 *
 * `/saude` é a rota fora do token: responder 200 ali não diz nada sobre o
 * código lido. Antes, QR velho ou token gerado de novo "pareava" e a tela
 * seguinte caía no 401. Aqui o `fetch` é falso e o `nucleo.ts` é o de verdade,
 * para a tradução 401/403 → frase ser a mesma que o garçom vai ver.
 */

import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { VERSAO_CONTRATO } from '../contrato';
import { PareamentoTela } from '../telas/PareamentoTela';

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

const URL_DO_PDV = 'http://192.168.0.12:8000';

type RespostaDaRota = { status: number; corpo: unknown } | 'sem_rede';

function responder(status: number, corpo: unknown) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => corpo,
  } as Response);
}

const fetchOriginal = globalThis.fetch;

/** `/saude` sempre responde (o caixa foi achado); a rota protegida responde `rota`. */
function fingirNucleo(rota: RespostaDaRota) {
  const espiao = jest.fn<Promise<Response>, [string, RequestInit]>(async (url) => {
    if (url.endsWith('/api/v1/saude')) {
      return responder(200, {
        versao_contrato: VERSAO_CONTRATO,
        loja: 'Lanchonete Exemplo',
        pareado: true,
        caixa_aberto: true,
      });
    }
    if (rota === 'sem_rede') throw new TypeError('Network request failed');
    return responder(rota.status, rota.corpo);
  });
  (globalThis as { fetch: unknown }).fetch = espiao;
  return espiao;
}

const OK_VITRINE = { status: 200, corpo: { versao_contrato: VERSAO_CONTRATO, secoes: [], produtos: [] } };
const TOKEN_RECUSADO = {
  status: 401,
  corpo: {
    erro: 'NaoAutorizadoError',
    mensagem: 'Este aparelho não está pareado com o caixa. Leia o QR de pareamento.',
    codigo: 'NaoAutorizadoError',
  },
};
const PAPEL_RECUSADO = {
  status: 403,
  corpo: {
    erro: 'AcessoNegadoError',
    mensagem: 'Este aparelho não tem permissão para esta operação.',
    codigo: 'AcessoNegadoError',
  },
};

async function parearAMao() {
  await fireEvent.press(await screen.findByLabelText('Digitar à mão'));
  await fireEvent.changeText(screen.getByPlaceholderText('192.168.0.12:8000'), '192.168.0.12:8000');
  await fireEvent.changeText(screen.getByPlaceholderText('Código do pareamento'), 'tok-lido');
  await fireEvent.press(screen.getByLabelText('Continuar'));
}

function rotasChamadas(espiao: ReturnType<typeof fingirNucleo>) {
  return espiao.mock.calls.map(([url]) => url.replace(URL_DO_PDV, ''));
}

afterEach(() => {
  (globalThis as { fetch: unknown }).fetch = fetchOriginal;
  mockLerNaCamera = null;
});

describe('PareamentoTela — confere o token na vitrine do totem', () => {
  it('200 em GET /totem/vitrine com o token lido conclui o pareamento como totem', async () => {
    const espiao = fingirNucleo(OK_VITRINE);
    const aoParear = jest.fn();
    await render(<PareamentoTela aoParear={aoParear} />);

    await parearAMao();

    await waitFor(() =>
      expect(aoParear).toHaveBeenCalledWith(
        { conexao: { url: URL_DO_PDV, token: 'tok-lido' }, papel: 'totem' },
        'Lanchonete Exemplo',
      ),
    );
    expect(rotasChamadas(espiao)).toEqual(['/api/v1/saude', '/api/v1/totem/vitrine']);
    const [, opcoes] = espiao.mock.calls[1];
    expect(opcoes.headers).toMatchObject({ 'X-Token-Atendente': 'tok-lido' });
  });

  it('401 diz que o código é antigo e não pareia', async () => {
    fingirNucleo(TOKEN_RECUSADO);
    const aoParear = jest.fn();
    await render(<PareamentoTela aoParear={aoParear} />);

    await parearAMao();

    expect(await screen.findByText('Este código é antigo. Gere um novo no PDV e leia de novo.')).toBeTruthy();
    expect(aoParear).not.toHaveBeenCalled();
  });

  it('403 diz que o código é de outro papel e não pareia', async () => {
    fingirNucleo(PAPEL_RECUSADO);
    const aoParear = jest.fn();
    await render(<PareamentoTela aoParear={aoParear} />);

    await parearAMao();

    expect(await screen.findByText('Este código é de outro papel.')).toBeTruthy();
    expect(aoParear).not.toHaveBeenCalled();
  });

  it('sem rede na vitrine mostra a mensagem de rede e não pareia', async () => {
    fingirNucleo('sem_rede');
    const aoParear = jest.fn();
    await render(<PareamentoTela aoParear={aoParear} />);

    await parearAMao();

    expect(
      await screen.findByText(
        'Não foi possível falar com o caixa. Confira se o PDV está aberto e se o celular está na Wi-Fi da loja.',
      ),
    ).toBeTruthy();
    expect(aoParear).not.toHaveBeenCalled();
  });
});

describe('PareamentoTela — só caixa na rede da lanchonete (ajuste de segurança)', () => {
  it('câmera do app: QR do sistema com endereço de fora recusa sem falar com ninguém', async () => {
    const espiao = fingirNucleo(OK_VITRINE);
    const aoParear = jest.fn();
    await render(<PareamentoTela aoParear={aoParear} />);
    await waitFor(() => expect(mockLerNaCamera).not.toBeNull());

    await act(async () => {
      mockLerNaCamera!({ data: 'sistemalanchonete://parear?v=1&papel=totem&url=http://203.0.113.9:8000&token=tok' });
    });

    expect(
      await screen.findByText('Este código não aponta para um caixa da rede da lanchonete.'),
    ).toBeTruthy();
    expect(espiao).not.toHaveBeenCalled();
    expect(aoParear).not.toHaveBeenCalled();
  });

  it.each(['meu-caixa.com:8000', 'localhost:8000', '8.8.8.8'])(
    'digitado à mão: %s é recusado sem falar com ninguém',
    async (digitado) => {
      const espiao = fingirNucleo(OK_VITRINE);
      const aoParear = jest.fn();
      await render(<PareamentoTela aoParear={aoParear} />);

      await fireEvent.press(await screen.findByLabelText('Digitar à mão'));
      await fireEvent.changeText(screen.getByPlaceholderText('192.168.0.12:8000'), digitado);
      await fireEvent.changeText(screen.getByPlaceholderText('Código do pareamento'), 'tok');
      await fireEvent.press(screen.getByLabelText('Continuar'));

      expect(
        await screen.findByText('Este endereço não aponta para um caixa da rede da lanchonete.'),
      ).toBeTruthy();
      expect(espiao).not.toHaveBeenCalled();
      expect(aoParear).not.toHaveBeenCalled();
    },
  );
});

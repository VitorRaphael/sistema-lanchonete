/**
 * O painel "Totem · N aguardando" do Salão (B2.3, temporário até o totem ter
 * API de pagamento própria), MONTADO: abre pela direita, lê os pedidos só ao
 * abrir e ao voltar do pagamento (sem polling: máquina fraca), mostra o total
 * como veio do Núcleo e leva ao MESMO `PagamentoTela` da mesa, depois do
 * mesmo "Fechar conta".
 */

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react-native';

import { ComandaDoTotem, ContaParaPagamento } from '../contrato';
import { FalhaDoNucleo } from '../nucleo';
import { SalaoTela } from '../telas/SalaoTela';

jest.mock('expo-crypto', () => {
  let n = 0;
  return { randomUUID: () => `uuid-totem-${++n}` };
});

const mockNucleo = {
  mesas: jest.fn(),
  comandasDoTotem: jest.fn(),
  fecharConta: jest.fn(),
  contaParaPagamento: jest.fn(),
  registrarPagamento: jest.fn(),
  fotosDoCardapio: jest.fn(),
  funcionariosDoConsumo: jest.fn(),
};

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  mesas: (...a: unknown[]) => mockNucleo.mesas(...a),
  comandasDoTotem: (...a: unknown[]) => mockNucleo.comandasDoTotem(...a),
  fecharConta: (...a: unknown[]) => mockNucleo.fecharConta(...a),
  contaParaPagamento: (...a: unknown[]) => mockNucleo.contaParaPagamento(...a),
  registrarPagamento: (...a: unknown[]) => mockNucleo.registrarPagamento(...a),
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  funcionariosDoConsumo: (...a: unknown[]) => mockNucleo.funcionariosDoConsumo(...a),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };

const T017: ComandaDoTotem = {
  id: 412,
  numero: 'T-017',
  nome_cliente: 'Vitor',
  total: '38.00',
  aberta_em: '2026-11-22T19:03:12.345678',
  quantidade_itens: 3,
};
const T018: ComandaDoTotem = {
  id: 415,
  numero: 'T-018',
  nome_cliente: null,
  total: '7.50',
  aberta_em: '2026-11-22T19:10:00',
  quantidade_itens: 1,
};

const lista = (...comandas: ComandaDoTotem[]) => ({ versao_contrato: 1, comandas });

const CONTA: ContaParaPagamento = {
  versao_contrato: 1,
  comanda_id: 412,
  status: 'ABERTA',
  mesa_numero: null,
  atendente: null,
  itens: [{ produto_id: 7, quantidade: 2, descricao: 'X-Burger', valor: '38.00' }],
  total: '38.00',
  total_pago: '0.00',
  restante: '38.00',
  por_pessoa: ['38.00', '19.00', '12.67', '9.50', '7.60', '6.34'],
};

const FECHADA = (extra = {}) => ({
  ...CONTA,
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
  ...extra,
});

const QUITOU = (extra = {}) => ({
  versao_contrato: 1,
  comanda_id: 412,
  total_conta: '38.00',
  total_pago: '38.00',
  restante: '0.00',
  troco: null,
  comanda_fechada: true,
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
  ...extra,
});

async function montar() {
  const props = {
    conexao: CONEXAO,
    loja: 'Food Truck',
    aoEscolherMesa: jest.fn(),
    aoFalhar: jest.fn(),
    aoDesconectar: jest.fn(),
    atendente: 'Zé',
    aoTrocarAtendente: jest.fn(),
  };
  await render(<SalaoTela {...props} />);
  await screen.findByText('Salão');
  return props;
}

const abrirPainel = () => fireEvent.press(screen.getByLabelText('Abrir pedidos do totem'));

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.mesas.mockResolvedValue({
    versao_contrato: 1,
    mesas: [{ id: 1, numero: 1, status: 'LIVRE', comanda_id: null, total: '0.00' }],
  });
  mockNucleo.comandasDoTotem.mockResolvedValue(lista(T017, T018));
  mockNucleo.fecharConta.mockResolvedValue(FECHADA());
  mockNucleo.contaParaPagamento.mockResolvedValue(CONTA);
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  mockNucleo.funcionariosDoConsumo.mockResolvedValue({ versao_contrato: 1, funcionarios: [] });
});

describe('o painel abre pela direita, a partir do Salão', () => {
  it('o Salão não pergunta pelo totem enquanto o painel está fechado', async () => {
    await montar();

    expect(mockNucleo.mesas).toHaveBeenCalledTimes(1);
    expect(mockNucleo.comandasDoTotem).not.toHaveBeenCalled();
    expect(screen.queryByText(/aguardando/)).toBeNull();
  });

  it('abrir lê os pedidos uma vez e mostra "Totem · N aguardando" com o total como veio', async () => {
    await montar();

    await abrirPainel();

    expect(await screen.findByText('Totem · 2 aguardando')).toBeTruthy();
    expect(mockNucleo.comandasDoTotem).toHaveBeenCalledTimes(1);
    expect(mockNucleo.comandasDoTotem).toHaveBeenCalledWith(CONEXAO);
    const pedido = screen.getByLabelText('Pedido T-017, Vitor, 3 itens, total R$ 38.00');
    expect(within(pedido).getByText('T-017')).toBeTruthy();
    expect(within(pedido).getByText('Vitor')).toBeTruthy();
    expect(within(pedido).getByText('19:03 · 3 itens')).toBeTruthy();
    // Escrito como veio do Núcleo: o app não soma, não formata, não converte.
    expect(within(pedido).getByText('R$ 38.00')).toBeTruthy();
    expect(screen.getByLabelText('Pedido T-018, 1 item, total R$ 7.50')).toBeTruthy();
  });

  it('nada esperando: diz isso em vez de mostrar uma lista vazia', async () => {
    mockNucleo.comandasDoTotem.mockResolvedValue(lista());
    await montar();

    await abrirPainel();

    expect(await screen.findByText('Totem · 0 aguardando')).toBeTruthy();
    expect(screen.getByText('Nenhum pedido do totem aguardando pagamento.')).toBeTruthy();
  });

  it('fechar o painel volta ao salão sem ler nada de novo', async () => {
    await montar();
    await abrirPainel();
    await screen.findByText('Totem · 2 aguardando');

    await fireEvent.press(screen.getByLabelText('Fechar painel do totem'));

    await waitFor(() => expect(screen.queryByText('Totem · 2 aguardando')).toBeNull());
    expect(mockNucleo.comandasDoTotem).toHaveBeenCalledTimes(1);
  });

  it('sem polling: com o painel aberto, o tempo passa e ninguém pergunta de novo', async () => {
    jest.useFakeTimers();
    try {
      await montar();
      await abrirPainel();
      await screen.findByText('Totem · 2 aguardando');

      await act(async () => {
        jest.advanceTimersByTime(10 * 60 * 1000);
      });

      expect(mockNucleo.comandasDoTotem).toHaveBeenCalledTimes(1);
      expect(mockNucleo.mesas).toHaveBeenCalledTimes(1);
    } finally {
      jest.useRealTimers();
    }
  });
});

describe('tocar num pedido leva ao mesmo pagamento da mesa', () => {
  async function abrirPagamentoDoT017() {
    const props = await montar();
    await abrirPainel();
    await fireEvent.press(await screen.findByLabelText('Pedido T-017, Vitor, 3 itens, total R$ 38.00'));
    await screen.findByText('Total da conta');
    return props;
  }

  it('fecha a conta como a mesa faz e abre o PagamentoTela daquele pedido', async () => {
    await abrirPagamentoDoT017();

    expect(mockNucleo.fecharConta).toHaveBeenCalledWith(CONEXAO, 412);
    expect(mockNucleo.contaParaPagamento).toHaveBeenCalledWith(CONEXAO, 412);
    expect(screen.getByText('Receber pagamento · T-017')).toBeTruthy();
    expect(screen.queryByText(/Mesa/)).toBeNull();
    expect(screen.queryByText('Totem · 2 aguardando')).toBeNull();
  });

  it('a pré-conta que não saiu chega âmbar no pagamento, como na mesa', async () => {
    mockNucleo.fecharConta.mockResolvedValue(
      FECHADA({ impressao: { sucesso: false, enfileirado: true, mensagem: 'Impressora fora do ar.' } }),
    );

    await abrirPagamentoDoT017();

    expect(screen.getByText(/pré-conta não saiu/)).toBeTruthy();
  });

  it('voltar do pagamento reabre o painel e lê os pedidos de novo', async () => {
    await abrirPagamentoDoT017();

    await fireEvent.press(screen.getByLabelText('Voltar aos pedidos do totem'));

    expect(await screen.findByText('Totem · 2 aguardando')).toBeTruthy();
    expect(mockNucleo.comandasDoTotem).toHaveBeenCalledTimes(2);
  });

  it('quitou: diz que foi para a cozinha e volta ao painel relido, sem o pedido pago', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(QUITOU());
    await abrirPagamentoDoT017();
    mockNucleo.comandasDoTotem.mockResolvedValue(lista(T018));

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(screen.getByLabelText('Registrar pagamento'));

    expect(await screen.findByText('Pedido T-017 pago')).toBeTruthy();
    expect(screen.getByText(/liberado para a cozinha/)).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Voltar aos pedidos do totem'));

    expect(await screen.findByText('Totem · 1 aguardando')).toBeTruthy();
    expect(screen.queryByText('T-017')).toBeNull();
    expect(mockNucleo.comandasDoTotem).toHaveBeenCalledTimes(2);
  });

  it('quitou mas o papel falhou: âmbar, pede para avisar caixa e cozinha, sem tentar de novo', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(
      QUITOU({ impressao: { sucesso: false, enfileirado: true, mensagem: 'Chapa sem papel.' } }),
    );
    await abrirPagamentoDoT017();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(screen.getByLabelText('Registrar pagamento'));

    expect(await screen.findByText(/Avise o caixa e a cozinha/)).toBeTruthy();
    expect(screen.getByText(/Chapa sem papel/)).toBeTruthy();
    expect(screen.queryByText(/tentar de novo/i)).toBeNull();
  });

  it('pedido que o caixa já recebeu não abre o pagamento: avisa e relê o painel', async () => {
    mockNucleo.fecharConta.mockResolvedValue(FECHADA({ status: 'FECHADA', impressao: null }));
    await montar();
    await abrirPainel();
    mockNucleo.comandasDoTotem.mockResolvedValue(lista(T018));

    await fireEvent.press(await screen.findByLabelText('Pedido T-017, Vitor, 3 itens, total R$ 38.00'));

    expect(await screen.findByText('Este pedido já foi pago no caixa.')).toBeTruthy();
    expect(await screen.findByText('Totem · 1 aguardando')).toBeTruthy();
    expect(screen.queryByText('Total da conta')).toBeNull();
    expect(mockNucleo.contaParaPagamento).not.toHaveBeenCalled();
  });
});

describe('falhas', () => {
  it('token caído não é erro de tela: vai para o App', async () => {
    const falha = new FalhaDoNucleo('TOKEN', 'Este aparelho não está pareado com o caixa.');
    mockNucleo.comandasDoTotem.mockRejectedValue(falha);
    const props = await montar();

    await abrirPainel();

    await waitFor(() => expect(props.aoFalhar).toHaveBeenCalledWith(falha));
  });

  it('o caixa recusou: a frase do Núcleo aparece no painel', async () => {
    mockNucleo.comandasDoTotem.mockRejectedValue(
      new FalhaDoNucleo('SEM_REDE', 'Não foi possível falar com o caixa.'),
    );
    await montar();

    await abrirPainel();

    expect(await screen.findByText('Não foi possível falar com o caixa.')).toBeTruthy();
  });

  it('fechar a conta falhou: fica no painel com a frase do Núcleo', async () => {
    mockNucleo.fecharConta.mockRejectedValue(new FalhaDoNucleo('REGRA', 'Não há caixa aberto.'));
    await montar();
    await abrirPainel();

    await fireEvent.press(await screen.findByLabelText('Pedido T-017, Vitor, 3 itens, total R$ 38.00'));

    expect(await screen.findByText('Não há caixa aberto.')).toBeTruthy();
    expect(screen.getByText('Totem · 2 aguardando')).toBeTruthy();
    expect(mockNucleo.contaParaPagamento).not.toHaveBeenCalled();
  });
});

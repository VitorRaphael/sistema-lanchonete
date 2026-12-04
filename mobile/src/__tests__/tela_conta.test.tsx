/**
 * A tela da conta MONTADA de verdade (2026-11-03): ver os itens e cancelar com
 * senha. Cobre o que só se vê desenhando — o botão do cartão que só liga com
 * motivo E senha, a senha errada que não derruba o pareamento, e o aviso âmbar
 * quando o cupom de cancelamento não sai.
 *
 * As senhas daqui são valores de teste: o app nunca conhece a senha de verdade
 * da loja, quem a confere é o Núcleo.
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { ComandaDetalhada } from '../contrato';
import { apagarNoCampo, escreverNoCampo } from '../testes/teclado';
import { FalhaDoNucleo } from '../nucleo';
import { ContaTela } from '../telas/ContaTela';

const mockNucleo = {
  fotosDoCardapio: jest.fn(),
  fecharConta: jest.fn(),
  comanda: jest.fn(),
  cancelarItem: jest.fn(),
  cancelarPedido: jest.fn(),
};

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  fotosDoCardapio: (...args: unknown[]) => mockNucleo.fotosDoCardapio(...args),
  fecharConta: (...args: unknown[]) => mockNucleo.fecharConta(...args),
  comanda: (...args: unknown[]) => mockNucleo.comanda(...args),
  cancelarItem: (...args: unknown[]) => mockNucleo.cancelarItem(...args),
  cancelarPedido: (...args: unknown[]) => mockNucleo.cancelarPedido(...args),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };
const SENHA_DE_TESTE = '123456';

const CONTA: ComandaDetalhada = {
  versao_contrato: 1,
  comanda_id: 41,
  status: 'ABERTA',
  mesa_numero: 12,
  total: '60.00',
  itens: [
    { id: 305, produto_id: 7, produto: 'X-Burger', quantidade: 2, observacao: 'sem cebola', enviado: true, subtotal: '40.00' },
    { id: 306, produto_id: 9, produto: 'Coca 350', quantidade: 1, observacao: null, enviado: false, subtotal: '20.00' },
  ],
};

const ACEITO = (sucesso = true) => ({
  versao_contrato: 1,
  comanda_id: 41,
  total: '20.00',
  impressao: { sucesso, enfileirado: false, mensagem: sucesso ? null : 'Impressora fora do ar.' },
});

async function montar(extra: Partial<React.ComponentProps<typeof ContaTela>> = {}) {
  const props = {
    conexao: CONEXAO,
    comandaId: 41,
    numeroDaMesa: 12,
    aoVoltar: jest.fn(),
    aoAdicionarItens: jest.fn(),
    aoFecharConta: jest.fn(),
    aoCancelarConta: jest.fn(),
    aoMudar: jest.fn(),
    aoFalhar: jest.fn(),
    ...extra,
  };
  await render(<ContaTela {...props} />);
  return props;
}

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.comanda.mockResolvedValue(CONTA);
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
});

async function abrirCancelamentoDoPrimeiroItem() {
  await screen.findByText('2× X-Burger');
  await fireEvent.press(screen.getAllByLabelText('Cancelar item')[0]);
  await screen.findByLabelText('Senha do caixa');
}

/** O botão que confirma é o último com este rótulo: o do cartão vem depois dos das linhas. */
function confirmar() {
  const botoes = screen.getAllByLabelText('Cancelar item');
  return botoes[botoes.length - 1];
}

describe('a conta', () => {
  it('mostra os itens, o total como veio e quem já está na cozinha', async () => {
    await montar();

    expect(await screen.findByText('2× X-Burger')).toBeTruthy();
    expect(screen.getByText('R$ 40.00')).toBeTruthy();
    expect(screen.getByText('R$ 60.00')).toBeTruthy();
    expect(screen.getByText('Já na cozinha')).toBeTruthy();
    expect(screen.getByText('Ainda não enviado')).toBeTruthy();
  });

  it('não oferece cancelar numa conta que não está aberta', async () => {
    mockNucleo.comanda.mockResolvedValue({ ...CONTA, status: 'FECHADA' });
    await montar();

    await screen.findByText('2× X-Burger');
    expect(screen.queryByLabelText('Cancelar item')).toBeNull();
    expect(screen.queryByLabelText('Cancelar a conta inteira')).toBeNull();
  });
});

describe('fechar a conta (2026-11-07)', () => {
  const FECHADA = (impressao: unknown) => ({
    ...CONTA,
    status: 'ABERTA',
    restante: '60.00',
    total_pago: '0.00',
    por_pessoa: [],
    atendente: null,
    impressao,
  });

  it('"Adicionar itens" abre o cardápio da mesa', async () => {
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Adicionar itens'));

    expect(props.aoAdicionarItens).toHaveBeenCalled();
  });

  it('"Gerar conta" pede a pré-conta ao Núcleo e continua na conta', async () => {
    mockNucleo.fecharConta.mockResolvedValue(FECHADA({ sucesso: true, enfileirado: false, mensagem: null }));
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Gerar conta'));

    await waitFor(() => expect(mockNucleo.fecharConta).toHaveBeenCalledWith(CONEXAO, 41));
    expect(await screen.findByText('Conta impressa no caixa.')).toBeTruthy();
    expect(props.aoMudar).toHaveBeenCalledWith('60.00');
    expect(props.aoFecharConta).not.toHaveBeenCalled();
  });

  it('"Fechar conta" segue ao pagamento sem imprimir nada', async () => {
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Fechar conta'));

    expect(props.aoFecharConta).toHaveBeenCalledWith(null);
    expect(mockNucleo.fecharConta).not.toHaveBeenCalled();
  });

  it('pré-conta que não saiu é âmbar e fica na conta', async () => {
    mockNucleo.fecharConta.mockResolvedValue(
      FECHADA({ sucesso: false, enfileirado: true, mensagem: 'Impressora fora do ar.' }),
    );
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Gerar conta'));

    expect(await screen.findByText(/pré-conta não saiu[\s\S]*Impressora fora do ar/)).toBeTruthy();
    expect(screen.queryByText('Conta impressa no caixa.')).toBeNull();
    expect(props.aoFecharConta).not.toHaveBeenCalled();
  });

  it('o topo diz só "Mesa 12", sem o número da comanda', async () => {
    await montar();
    await screen.findByText('2× X-Burger');

    expect(screen.getByText('Mesa 12')).toBeTruthy();
    expect(screen.queryByText(/COMANDA #/)).toBeNull();
    expect(screen.queryByText(/Conta da mesa/)).toBeNull();
    expect(screen.getByLabelText('Voltar ao salão')).toBeTruthy();
  });

  it('a notinha não busca as fotos do cardápio', async () => {
    await montar();
    await screen.findByText('2× X-Burger');

    expect(mockNucleo.fotosDoCardapio).not.toHaveBeenCalled();
  });

  it('conta vazia não fecha', async () => {
    mockNucleo.comanda.mockResolvedValue({ ...CONTA, itens: [], total: '0.00' });
    await montar();

    await screen.findByText('Esta conta não tem itens.');

    expect(screen.getByLabelText('Fechar conta').props.accessibilityState.disabled).toBe(true);
    expect(screen.getByLabelText('Gerar conta').props.accessibilityState.disabled).toBe(true);
  });

  it('recusa do Núcleo (sem caixa aberto) aparece na tela e não segue', async () => {
    mockNucleo.fecharConta.mockRejectedValue(new FalhaDoNucleo('REGRA', 'Não há caixa aberto.'));
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Gerar conta'));

    expect(await screen.findByText('Não há caixa aberto.')).toBeTruthy();
    expect(props.aoFecharConta).not.toHaveBeenCalled();
  });

  it('conta já paga não aceita item novo e não tem o que cobrar: o botão some', async () => {
    mockNucleo.comanda.mockResolvedValue({ ...CONTA, status: 'FECHADA' });
    const props = await montar();
    await screen.findByText('2× X-Burger');

    expect(screen.queryByLabelText('Adicionar itens')).toBeNull();
    expect(screen.queryByLabelText('Fechar conta')).toBeNull();
    expect(screen.queryByLabelText('Gerar conta')).toBeNull();
    expect(screen.queryByLabelText('Receber pagamento')).toBeNull();
    expect(mockNucleo.fecharConta).not.toHaveBeenCalled();
    expect(props.aoFecharConta).not.toHaveBeenCalled();
  });

  it('gerar a conta de novo imprime outra pré-conta: o botão continua o mesmo', async () => {
    mockNucleo.fecharConta.mockResolvedValue(FECHADA({ sucesso: true, mensagem: null }));
    await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Gerar conta'));
    await screen.findByText('Conta impressa no caixa.');
    await fireEvent.press(screen.getByLabelText('Gerar conta'));

    await waitFor(() => expect(mockNucleo.fecharConta).toHaveBeenCalledTimes(2));
  });
});

describe('cancelar um item', () => {
  it('só liga o botão com motivo E senha, e manda os dois', async () => {
    mockNucleo.cancelarItem.mockResolvedValue(ACEITO());
    const props = await montar();
    await abrirCancelamentoDoPrimeiroItem();

    expect(confirmar().props.accessibilityState.disabled).toBe(true);
    // Só a senha, sem motivo: o cancelamento sem motivo é recusado pelo Núcleo
    // (409), então o botão nem liga.
    await escreverNoCampo('Senha do caixa', SENHA_DE_TESTE);
    expect(confirmar().props.accessibilityState.disabled).toBe(true);
    await apagarNoCampo('Senha do caixa', SENHA_DE_TESTE.length);
    // Só o motivo, sem senha.
    await escreverNoCampo('Motivo do cancelamento', 'Cliente desistiu');
    expect(confirmar().props.accessibilityState.disabled).toBe(true);
    await escreverNoCampo('Senha do caixa', SENHA_DE_TESTE);
    expect(confirmar().props.accessibilityState.disabled).toBe(false);

    await fireEvent.press(confirmar());

    await waitFor(() =>
      expect(mockNucleo.cancelarItem).toHaveBeenCalledWith(CONEXAO, 41, 305, {
        motivo: 'Cliente desistiu',
        senha: SENHA_DE_TESTE,
      }),
    );
    // O total novo vem do Núcleo e é repassado como veio.
    await waitFor(() => expect(props.aoMudar).toHaveBeenCalledWith('20.00'));
    expect(mockNucleo.comanda).toHaveBeenCalledTimes(2); // recarregou a conta
  });

  it('senha errada mostra o aviso, limpa a senha e NÃO derruba o pareamento', async () => {
    mockNucleo.cancelarItem.mockRejectedValue(new FalhaDoNucleo('SENHA', 'Senha inválida.'));
    const props = await montar();
    await abrirCancelamentoDoPrimeiroItem();

    await escreverNoCampo('Motivo do cancelamento', 'Erro de lançamento');
    await escreverNoCampo('Senha do caixa', '000000');
    await fireEvent.press(confirmar());

    expect(await screen.findByText('Senha inválida.')).toBeTruthy();
    // A senha é descartada: o botão volta a ficar desligado até digitar de novo.
    expect(confirmar().props.accessibilityState.disabled).toBe(true);
    expect(props.aoFalhar).not.toHaveBeenCalled();
    expect(props.aoMudar).not.toHaveBeenCalled();
  });

  it('token caído (aparelho despareado) vai para o App, não para a tela', async () => {
    mockNucleo.cancelarItem.mockRejectedValue(
      new FalhaDoNucleo('TOKEN', 'Este aparelho não está pareado com o caixa.'),
    );
    const props = await montar();
    await abrirCancelamentoDoPrimeiroItem();

    await escreverNoCampo('Motivo do cancelamento', 'x');
    await escreverNoCampo('Senha do caixa', SENHA_DE_TESTE);
    await fireEvent.press(confirmar());

    await waitFor(() => expect(props.aoFalhar).toHaveBeenCalled());
  });

  it('cupom que não saiu é âmbar: diz para avisar a cozinha e não oferece tentar de novo', async () => {
    mockNucleo.cancelarItem.mockResolvedValue(ACEITO(false));
    await montar();
    await abrirCancelamentoDoPrimeiroItem();

    await escreverNoCampo('Motivo do cancelamento', 'Cliente desistiu');
    await escreverNoCampo('Senha do caixa', SENHA_DE_TESTE);
    await fireEvent.press(confirmar());

    expect(await screen.findByText(/Avise a cozinha/)).toBeTruthy();
    expect(screen.queryByText(/tentar de novo/i)).toBeNull();
  });
});

describe('cancelar a conta inteira', () => {
  it('chama a rota da conta e devolve o gerente ao salão', async () => {
    mockNucleo.cancelarPedido.mockResolvedValue({ ...ACEITO(), total: '0.00' });
    const props = await montar();
    await screen.findByText('2× X-Burger');

    await fireEvent.press(screen.getByLabelText('Cancelar a conta inteira'));
    await screen.findByLabelText('Motivo do cancelamento');
    await escreverNoCampo('Motivo do cancelamento', 'Mesa foi embora');
    await escreverNoCampo('Senha do caixa', SENHA_DE_TESTE);
    await fireEvent.press(screen.getByLabelText('Cancelar conta'));

    await waitFor(() =>
      expect(mockNucleo.cancelarPedido).toHaveBeenCalledWith(CONEXAO, 41, {
        motivo: 'Mesa foi embora',
        senha: SENHA_DE_TESTE,
      }),
    );
    await waitFor(() => expect(props.aoCancelarConta).toHaveBeenCalled());
  });
});

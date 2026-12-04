/**
 * A tela "Receber pagamento" MONTADA (2026-11-07). Cobre o que só se vê
 * desenhando: nenhuma forma escolhida de saída, o botão que só liga com forma e
 * valor, o consumo que exige quem consumiu E assinatura, o pagamento parcial
 * que fica na tela sem papel, e o recibo que o garçom lê (ou o âmbar de quando
 * não saiu) ao quitar.
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { ContaParaPagamento } from '../contrato';
import { FalhaDoNucleo } from '../nucleo';
import { PagamentoTela, valorDosDigitos } from '../telas/PagamentoTela';

jest.mock('expo-crypto', () => {
  let n = 0;
  return {
    randomUUID: () => `uuid-pagamento-${++n}`,
  };
});

const mockNucleo = {
  fotosDoCardapio: jest.fn(),
  contaParaPagamento: jest.fn(),
  funcionariosDoConsumo: jest.fn(),
  registrarPagamento: jest.fn(),
};

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  contaParaPagamento: (...a: unknown[]) => mockNucleo.contaParaPagamento(...a),
  funcionariosDoConsumo: (...a: unknown[]) => mockNucleo.funcionariosDoConsumo(...a),
  registrarPagamento: (...a: unknown[]) => mockNucleo.registrarPagamento(...a),
}));

// A tela cheia de assinatura precisa de gesto e medida reais; aqui ela é
// substituída por dois botões: um entrega um traço pronto (a lógica do traço tem
// teste próprio), o outro é o X que desiste.
jest.mock('../telas/AssinaturaTelaCheia', () => {
  const { Pressable, Text, View } = jest.requireActual('react-native');
  return {
    AssinaturaTelaCheia: ({
      visivel,
      aoConfirmar,
      aoCancelar,
    }: {
      visivel: boolean;
      aoConfirmar: (json: string) => void;
      aoCancelar: () => void;
    }) =>
      visivel ? (
        <View>
          <Pressable accessibilityLabel="Assinar" onPress={() => aoConfirmar('{"v":1,"w":300,"h":150,"tracos":[]}')}>
            <Text>assinar</Text>
          </Pressable>
          <Pressable accessibilityLabel="Cancelar assinatura" onPress={aoCancelar}>
            <Text>x</Text>
          </Pressable>
        </View>
      ) : null,
  };
});

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };

const CONTA: ContaParaPagamento = {
  versao_contrato: 1,
  comanda_id: 48,
  status: 'ABERTA',
  mesa_numero: 48,
  atendente: null,
  itens: [
    { produto_id: 7, quantidade: 2, descricao: 'Aipim Frito', valor: '40.00' },
    { produto_id: 9, quantidade: 1, descricao: 'Adicional - Banana', valor: '4.00' },
  ],
  total: '44.00',
  total_pago: '0.00',
  restante: '44.00',
  por_pessoa: ['44.00', '22.00', '14.67', '11.00', '8.80', '7.34'],
};

const QUITOU = (extra = {}) => ({
  versao_contrato: 1,
  comanda_id: 48,
  total_conta: '44.00',
  total_pago: '44.00',
  restante: '0.00',
  troco: null,
  comanda_fechada: true,
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
  ...extra,
});

async function montar(extra = {}) {
  const props = {
    conexao: CONEXAO,
    comandaId: 48,
    numeroDaMesa: 48,
    avisoDaPreConta: null,
    aoVoltar: jest.fn(),
    aoConcluir: jest.fn(),
    aoMudar: jest.fn(),
    aoFalhar: jest.fn(),
    ...extra,
  };
  await render(<PagamentoTela {...props} />);
  await screen.findByText('Total da conta');
  return props;
}

const registrar = () => screen.getByLabelText('Registrar pagamento');

/** O valor que a tela mostra, no teclado próprio. */
const valorNaTela = () => screen.getByTestId('valor-digitado').props.children as string;

/** Digita no teclado próprio, tecla por tecla ("1000" → R$ 10,00). */
async function digitar(digitos: string) {
  for (const d of digitos) await fireEvent.press(screen.getByLabelText(`Tecla ${d}`));
}

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  mockNucleo.contaParaPagamento.mockResolvedValue(CONTA);
  mockNucleo.funcionariosDoConsumo.mockResolvedValue({
    versao_contrato: 1,
    funcionarios: [{ id: 3, nome: 'Ana' }],
  });
});

describe('a conta na tela', () => {
  it('mostra o consumo e o total como vieram, com o valor recebido já no que falta', async () => {
    await montar();

    expect(screen.getByText(/Aipim Frito/)).toBeTruthy();
    // O total e o "por pessoa (1)" mostram o mesmo valor, como veio do Núcleo.
    expect(screen.getAllByText('R$ 44.00')).toHaveLength(2);
    expect(valorNaTela()).toBe('44,00');
  });

  it('"dividir" só escolhe qual valor já calculado mostrar', async () => {
    await montar();
    expect(screen.getByText('Por pessoa (1)')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Dividir por 3'));

    expect(screen.getByText('Por pessoa (3)')).toBeTruthy();
    expect(screen.getByText('R$ 14.67')).toBeTruthy();
  });

  it('o aviso âmbar da pré-conta que não saiu aparece', async () => {
    await montar({ avisoDaPreConta: 'Conta fechada, mas a pré-conta não saiu.' });

    expect(screen.getByText(/pré-conta não saiu/)).toBeTruthy();
  });

  it('"Voltar à mesa" devolve a conta, que continua aberta', async () => {
    const props = await montar();

    await fireEvent.press(screen.getByLabelText('Voltar à mesa'));

    expect(props.aoVoltar).toHaveBeenCalled();
  });
});

describe('registrar o pagamento', () => {
  it('nenhuma forma vem escolhida: o botão só liga depois de escolher', async () => {
    await montar();
    expect(registrar().props.accessibilityState.disabled).toBe(true);

    await fireEvent.press(screen.getByLabelText('Pix'));

    expect(registrar().props.accessibilityState.disabled).toBe(false);
  });

  it('quitou: manda forma e valor em texto, mostra a mesa fechada e o recibo enviado', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(QUITOU());
    const props = await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());

    await waitFor(() =>
      expect(mockNucleo.registrarPagamento).toHaveBeenCalledWith(CONEXAO, 48, {
        forma: 'PIX',
        valor: '44,00',
        funcionario_id: null,
        assinatura: null,
        chave: expect.any(String),
      }),
    );
    expect(await screen.findByText('Mesa 48 fechada')).toBeTruthy();
    expect(screen.getByText(/Recibo de pagamento enviado/)).toBeTruthy();
    expect(props.aoMudar).toHaveBeenCalled();

    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));
    expect(props.aoConcluir).toHaveBeenCalled();
  });

  it('reenvio após falha usa a mesma chave de idempotência', async () => {
    mockNucleo.registrarPagamento
      .mockRejectedValueOnce(new FalhaDoNucleo('SEM_REDE', 'Sem conexão.'))
      .mockResolvedValueOnce(QUITOU());
    await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());
    await waitFor(() => expect(mockNucleo.registrarPagamento).toHaveBeenCalledTimes(1));

    await fireEvent.press(registrar());
    await waitFor(() => expect(mockNucleo.registrarPagamento).toHaveBeenCalledTimes(2));

    const chave1 = mockNucleo.registrarPagamento.mock.calls[0][2].chave;
    const chave2 = mockNucleo.registrarPagamento.mock.calls[1][2].chave;
    expect(typeof chave1).toBe('string');
    expect(chave2).toBe(chave1);
  });

  it('falha, troca de forma e reenvio usam a mesma chave de idempotência', async () => {
    mockNucleo.registrarPagamento
      .mockRejectedValueOnce(new FalhaDoNucleo('SEM_REDE', 'Sem conexão.'))
      .mockResolvedValueOnce(QUITOU());
    await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());
    await waitFor(() => expect(mockNucleo.registrarPagamento).toHaveBeenCalledTimes(1));

    await fireEvent.press(screen.getByLabelText('Débito'));
    await fireEvent.press(registrar());
    await waitFor(() => expect(mockNucleo.registrarPagamento).toHaveBeenCalledTimes(2));

    const chave1 = mockNucleo.registrarPagamento.mock.calls[0][2].chave;
    const chave2 = mockNucleo.registrarPagamento.mock.calls[1][2].chave;
    expect(chave2).toBe(chave1);
  });

  it('dinheiro acima da conta mostra o troco que o Núcleo calculou', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(QUITOU({ troco: '6.00' }));
    await montar();

    await fireEvent.press(screen.getByLabelText('Dinheiro'));
    await digitar('5000');
    await fireEvent.press(registrar());

    expect(await screen.findByText('R$ 6.00')).toBeTruthy();
    expect(mockNucleo.registrarPagamento.mock.calls[0][2].valor).toBe('50,00');
  });

  it('recibo que não saiu é âmbar: o dinheiro entrou, avisa o caixa e não oferece tentar de novo', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(
      QUITOU({ impressao: { sucesso: false, enfileirado: true, mensagem: 'Impressora fora do ar.' } }),
    );
    await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());

    expect(await screen.findByText(/recibo não saiu/)).toBeTruthy();
    expect(screen.getByText(/Impressora fora do ar/)).toBeTruthy();
    expect(screen.queryByText(/tentar de novo/i)).toBeNull();
    expect(screen.queryByText(/Recibo de pagamento enviado/)).toBeNull();
  });

  it('pagamento parcial fica na tela com o que falta, relê a conta e não imprime nada', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(
      QUITOU({ total_pago: '10.00', restante: '34.00', comanda_fechada: false, impressao: null }),
    );
    mockNucleo.contaParaPagamento
      .mockResolvedValueOnce(CONTA)
      .mockResolvedValueOnce({ ...CONTA, total_pago: '10.00', restante: '34.00' });
    await montar();

    await fireEvent.press(screen.getByLabelText('Dinheiro'));
    await digitar('1000');
    await fireEvent.press(registrar());

    expect(await screen.findByText('Recebido R$ 10.00. Falta R$ 34.00.')).toBeTruthy();
    expect(screen.queryByText('Mesa 48 fechada')).toBeNull();
    // O campo já volta com o que falta, e a forma volta a ficar sem escolha.
    await waitFor(() => expect(valorNaTela()).toBe('34,00'));
    expect(registrar().props.accessibilityState.disabled).toBe(true);
  });

  it('o segundo toque, com o primeiro ainda em voo, não manda um segundo pagamento', async () => {
    let terminar: (v: unknown) => void = () => undefined;
    mockNucleo.registrarPagamento.mockReturnValue(new Promise((r) => (terminar = r)));
    await montar();
    await fireEvent.press(screen.getByLabelText('Pix'));

    await fireEvent.press(registrar());
    await fireEvent.press(registrar());

    expect(mockNucleo.registrarPagamento).toHaveBeenCalledTimes(1);
    terminar(QUITOU());
    await screen.findByText('Mesa 48 fechada');
  });

  it('recusa do Núcleo aparece na tela e a conta não fecha', async () => {
    mockNucleo.registrarPagamento.mockRejectedValue(
      new FalhaDoNucleo('REGRA', 'O valor de R$ 50.00 passa do que falta receber.'),
    );
    const props = await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());

    expect(await screen.findByText(/passa do que falta receber/)).toBeTruthy();
    expect(screen.queryByText('Mesa 48 fechada')).toBeNull();
    expect(props.aoFalhar).not.toHaveBeenCalled();
  });

  it('token caído vai para o App, não para a tela', async () => {
    mockNucleo.registrarPagamento.mockRejectedValue(new FalhaDoNucleo('TOKEN', 'Aparelho não pareado.'));
    const props = await montar();

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(registrar());

    await waitFor(() => expect(props.aoFalhar).toHaveBeenCalled());
  });
});

describe('consumo de funcionário', () => {
  it('exige quem consumiu E a assinatura, e manda os dois', async () => {
    mockNucleo.registrarPagamento.mockResolvedValue(QUITOU());
    await montar();

    await fireEvent.press(screen.getByLabelText('Consumo'));
    expect(registrar().props.accessibilityState.disabled).toBe(true);

    await fireEvent.press(await screen.findByLabelText('Funcionário Ana'));
    expect(registrar().props.accessibilityState.disabled).toBe(true);

    await fireEvent.press(screen.getByLabelText('Fazer assinatura'));
    await fireEvent.press(screen.getByLabelText('Assinar'));
    expect(registrar().props.accessibilityState.disabled).toBe(false);

    await fireEvent.press(registrar());
    await waitFor(() =>
      expect(mockNucleo.registrarPagamento).toHaveBeenCalledWith(CONEXAO, 48, {
        forma: 'CONSUMO_INTERNO',
        valor: '44,00',
        funcionario_id: 3,
        assinatura: '{"v":1,"w":300,"h":150,"tracos":[]}',
        chave: expect.any(String),
      }),
    );
  });

  it('trocar de forma descarta o funcionário e a assinatura: ela é de UMA retirada', async () => {
    await montar();
    await fireEvent.press(screen.getByLabelText('Consumo'));
    await fireEvent.press(await screen.findByLabelText('Funcionário Ana'));
    await fireEvent.press(screen.getByLabelText('Fazer assinatura'));
    await fireEvent.press(screen.getByLabelText('Assinar'));

    await fireEvent.press(screen.getByLabelText('Pix'));
    await fireEvent.press(screen.getByLabelText('Consumo'));

    expect(registrar().props.accessibilityState.disabled).toBe(true);
  });

  it('o X da tela cheia desiste sem assinar', async () => {
    await montar();
    await fireEvent.press(screen.getByLabelText('Consumo'));
    await fireEvent.press(await screen.findByLabelText('Funcionário Ana'));
    await fireEvent.press(screen.getByLabelText('Fazer assinatura'));

    await fireEvent.press(screen.getByLabelText('Cancelar assinatura'));

    expect(screen.queryByLabelText('Assinar')).toBeNull();
    expect(registrar().props.accessibilityState.disabled).toBe(true);
  });

  it('o consumo do próprio dono (app do dono) vai sem assinatura', async () => {
    mockNucleo.funcionariosDoConsumo.mockResolvedValue({
      versao_contrato: 1,
      funcionarios: [
        { id: 9, nome: 'Dono', cargo: 'Dono', eh_dono: true },
        { id: 3, nome: 'Ana', cargo: null },
      ],
    });
    mockNucleo.registrarPagamento.mockResolvedValue(QUITOU());
    await montar();

    await fireEvent.press(screen.getByLabelText('Consumo'));
    await fireEvent.press(await screen.findByLabelText('Funcionário Dono'));

    expect(screen.queryByLabelText('Fazer assinatura')).toBeNull();
    expect(screen.getByText('Seu consumo: não precisa de assinatura.')).toBeTruthy();
    await fireEvent.press(registrar());
    await waitFor(() =>
      expect(mockNucleo.registrarPagamento).toHaveBeenCalledWith(CONEXAO, 48, {
        forma: 'CONSUMO_INTERNO',
        valor: '44,00',
        funcionario_id: 9,
        assinatura: null,
        chave: expect.any(String),
      }),
    );
  });

  it('com o `cargo` na resposta (B2.2), a lista continua a do Núcleo: mesma ordem, só o nome', async () => {
    // A escolha de quem atende agrupa por cargo; quem consome, não. O campo
    // novo não pode mexer nesta tela.
    mockNucleo.funcionariosDoConsumo.mockResolvedValue({
      versao_contrato: 1,
      funcionarios: [
        { id: 5, nome: 'Ana', cargo: null },
        { id: 3, nome: 'Bia', cargo: 'Caixa' },
        { id: 7, nome: 'Zé', cargo: 'Garçom' },
      ],
    });
    await montar();

    await fireEvent.press(screen.getByLabelText('Consumo'));
    await screen.findByLabelText('Funcionário Ana');

    expect(screen.getAllByLabelText(/^Funcionário /).map((p) => p.props.accessibilityLabel)).toEqual([
      'Funcionário Ana',
      'Funcionário Bia',
      'Funcionário Zé',
    ]);
    expect(screen.queryByText('Garçom')).toBeNull();
    expect(screen.queryByText('Caixa')).toBeNull();
  });
});

describe('o teclado próprio do valor', () => {
  it.each([
    ['1000', '10,00'],
    ['5', '0,05'],
    ['44', '0,44'],
    ['20600', '206,00'],
    ['0', '0,00'],
    ['', ''],
    ['abc12', '0,12'],
  ])('os dígitos "%s" viram "%s"', (digitos, esperado) => {
    expect(valorDosDigitos(digitos)).toBe(esperado);
  });

  it('o primeiro dígito, depois de o valor vir sugerido, começa um valor novo', async () => {
    await montar();
    expect(valorNaTela()).toBe('44,00');

    await digitar('7');

    expect(valorNaTela()).toBe('0,07');
  });

  it('apagar tira o último dígito, inclusive do valor sugerido', async () => {
    await montar();

    await fireEvent.press(screen.getByLabelText('Apagar'));
    expect(valorNaTela()).toBe('4,40');

    await digitar('5');
    expect(valorNaTela()).toBe('44,05');
  });

  it('o valor digitado fica à vista na tela, e só o teclado e o enviar estão no rodapé', async () => {
    await montar();
    await digitar('250');

    expect(valorNaTela()).toBe('2,50');
    expect(screen.queryByLabelText('Teclado do sistema')).toBeNull();
    expect(screen.getByLabelText('Apagar')).toBeTruthy();
    expect(registrar()).toBeTruthy();
  });

  it('não aceita mais que oito dígitos', async () => {
    await montar();
    await digitar('123456789');

    expect(valorNaTela()).toBe('123.456,78'.replace('.', ''));
  });

  it('o valor zerado não deixa registrar', async () => {
    await montar();
    await fireEvent.press(screen.getByLabelText('Pix'));
    await digitar('0');

    expect(registrar().props.accessibilityState.disabled).toBe(true);
  });
});

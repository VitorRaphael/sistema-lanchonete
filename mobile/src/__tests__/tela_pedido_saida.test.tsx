/**
 * Não se sai da mesa com pedido anotado e não enviado (2026-11-07) — a regra do
 * PDV (`MesaDetalheView.tentar_sair`) no celular. Toda saída passa pelo mesmo
 * ponto: sem pendência sai na hora; com pendência, o cartão "Itens pendentes"
 * oferece Enviar e sair, Descartar e sair ou Continuar editando.
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { BackHandler } from 'react-native';

import { Cardapio, MesaDoSalao } from '../contrato';
import { FalhaDoNucleo } from '../nucleo';
import { PedidoTela } from '../telas/PedidoTela';

// A chave de idempotência do envio (`idempotencia.ts`): sem isto o `randomUUID`
// simulado do jest-expo devolve `undefined` e o corpo sai sem `chave`.
jest.mock('expo-crypto', () => ({ randomUUID: () => 'uuid-do-pedido' }));

const mockNucleo = { cardapio: jest.fn(), fotosDoCardapio: jest.fn(), enviarPedido: jest.fn() };

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  cardapio: (...a: unknown[]) => mockNucleo.cardapio(...a),
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  enviarPedido: (...a: unknown[]) => mockNucleo.enviarPedido(...a),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };
const MESA: MesaDoSalao = { id: 1, numero: 48, status: 'OCUPADA', comanda_id: 48, total: '44.00' };
const CARDAPIO: Cardapio = {
  versao_contrato: 1,
  categorias: [{ id: 1, nome: 'Porções', subcategorias: [] }],
  produtos: [
    { id: 7, nome: 'Aipim Frito', preco: '20.00', descricao: null, categoria_id: 1, subcategoria_id: null, is_combo: false },
  ],
};
const ACEITO = {
  versao_contrato: 1,
  comanda_id: 48,
  origem: 'MESA',
  itens_lancados: 1,
  total: '64.00',
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
};

async function montar() {
  const props = {
    conexao: CONEXAO,
    mesa: MESA,
    aoVoltar: jest.fn(),
    aoEnviar: jest.fn(),
    aoFalhar: jest.fn(),
    aoVerConta: jest.fn(),
    funcionarioId: 7,
    aoAtendenteRecusado: jest.fn(),
  };
  await render(<PedidoTela {...props} />);
  await screen.findByText('Aipim Frito');
  return props;
}

const anotar = () => fireEvent.press(screen.getByLabelText(/^Adicionar Aipim Frito/));

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.cardapio.mockResolvedValue(CARDAPIO);
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
});

describe('sem pedido anotado', () => {
  it('a seta e "Ver conta" saem na hora, sem perguntar', async () => {
    const props = await montar();

    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));
    await fireEvent.press(screen.getByLabelText('Ver conta e cancelar itens'));

    expect(props.aoVoltar).toHaveBeenCalled();
    expect(props.aoVerConta).toHaveBeenCalled();
    expect(screen.queryByText('Itens pendentes')).toBeNull();
  });
});

describe('com pedido anotado e não enviado', () => {
  it('a seta NÃO sai: abre "Itens pendentes"', async () => {
    const props = await montar();
    await anotar();

    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));

    expect(props.aoVoltar).not.toHaveBeenCalled();
    expect(screen.getByText('Itens pendentes')).toBeTruthy();
    expect(screen.getByText(/1 item anotados que não foram enviados/)).toBeTruthy();
  });

  it('"Ver conta" também não sai', async () => {
    const props = await montar();
    await anotar();

    await fireEvent.press(screen.getByLabelText('Ver conta e cancelar itens'));

    expect(props.aoVerConta).not.toHaveBeenCalled();
    expect(screen.getByText('Itens pendentes')).toBeTruthy();
  });

  it('"Continuar editando" fica na mesa com o pedido intacto', async () => {
    const props = await montar();
    await anotar();
    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));

    await fireEvent.press(screen.getByLabelText('Continuar editando'));

    expect(props.aoVoltar).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Enviar 1 item para a produção')).toBeTruthy();
  });

  it('"Descartar e sair" joga o pedido fora e vai para onde o atendente ia', async () => {
    const props = await montar();
    await anotar();
    await fireEvent.press(screen.getByLabelText('Ver conta e cancelar itens'));

    await fireEvent.press(screen.getByLabelText('Descartar e sair'));

    expect(props.aoVerConta).toHaveBeenCalled();
    expect(mockNucleo.enviarPedido).not.toHaveBeenCalled();
  });

  it('"Enviar e sair" manda o pedido e só sai se o Núcleo aceitar', async () => {
    mockNucleo.enviarPedido.mockResolvedValue(ACEITO);
    const props = await montar();
    await anotar();
    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));

    await fireEvent.press(screen.getByLabelText('Enviar e sair'));

    await waitFor(() => expect(props.aoEnviar).toHaveBeenCalledWith(ACEITO));
    expect(mockNucleo.enviarPedido).toHaveBeenCalledTimes(1);
  });

  it('o pedido leva o funcionario_id de quem está atendendo (B2.2)', async () => {
    mockNucleo.enviarPedido.mockResolvedValue(ACEITO);
    await montar();
    await anotar();

    await fireEvent.press(screen.getByLabelText('Enviar 1 item para a produção'));

    await waitFor(() => expect(mockNucleo.enviarPedido).toHaveBeenCalledTimes(1));
    expect(mockNucleo.enviarPedido.mock.calls[0][1]).toEqual({
      comanda_id: 48,
      funcionario_id: 7,
      chave: expect.any(String),
      itens: [{ produto_id: 7, quantidade: 1, observacao: null }],
    });
  });

  it('"Enviar e sair" que falha fica na mesa, com o pedido e a mensagem do Núcleo', async () => {
    mockNucleo.enviarPedido.mockRejectedValue(new FalhaDoNucleo('REGRA', 'Não há caixa aberto.'));
    const props = await montar();
    await anotar();
    await fireEvent.press(screen.getByLabelText('Voltar ao salão'));

    await fireEvent.press(screen.getByLabelText('Enviar e sair'));

    expect(await screen.findByText('Não há caixa aberto.')).toBeTruthy();
    expect(props.aoEnviar).not.toHaveBeenCalled();
    expect(props.aoVoltar).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Enviar 1 item para a produção')).toBeTruthy();
  });

  it('o voltar do Android também pergunta, em vez de fechar o app com o pedido', async () => {
    const espiao = jest.spyOn(BackHandler, 'addEventListener');
    const props = await montar();
    await anotar();
    const ouvinte = espiao.mock.calls[espiao.mock.calls.length - 1][1] as () => boolean;

    let consumiu = false;
    await waitFor(() => {
      consumiu = ouvinte();
      expect(consumiu).toBe(true);
    });

    expect(await screen.findByText('Itens pendentes')).toBeTruthy();
    expect(props.aoVoltar).not.toHaveBeenCalled();
    espiao.mockRestore();
  });

  it('sem pedido, o voltar do Android segue o comportamento normal do sistema', async () => {
    const espiao = jest.spyOn(BackHandler, 'addEventListener');
    await montar();
    const ouvinte = espiao.mock.calls[espiao.mock.calls.length - 1][1] as () => boolean;

    expect(ouvinte()).toBe(false);
    espiao.mockRestore();
  });
});

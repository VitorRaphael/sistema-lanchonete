/**
 * O app respeita os limites que o Núcleo impõe ao pedido (B5 da auditoria):
 * `quantidade` de 1 a 99 por linha e `observacao` de até 200 caracteres. Sem
 * isto o garçom monta um pedido que o caixa recusa com 422 e não entende o porquê.
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { Cardapio, MesaDoSalao } from '../contrato';
import { PedidoTela } from '../telas/PedidoTela';

const mockNucleo = { cardapio: jest.fn(), fotosDoCardapio: jest.fn(), enviarPedido: jest.fn() };

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  cardapio: (...a: unknown[]) => mockNucleo.cardapio(...a),
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  enviarPedido: (...a: unknown[]) => mockNucleo.enviarPedido(...a),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };
const MESA: MesaDoSalao = { id: 1, numero: 7, status: 'LIVRE', comanda_id: null, total: '0.00' };
const CARDAPIO: Cardapio = {
  versao_contrato: 1,
  categorias: [{ id: 1, nome: 'Bebidas', subcategorias: [] }],
  produtos: [
    { id: 9, nome: 'Água', preco: '4.00', descricao: null, categoria_id: 1, subcategoria_id: null, is_combo: false },
  ],
};
const ACEITO = {
  versao_contrato: 1,
  comanda_id: 50,
  origem: 'MESA',
  itens_lancados: 1,
  total: '396.00',
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
};

async function montar() {
  await render(
    <PedidoTela
      conexao={CONEXAO}
      mesa={MESA}
      aoVoltar={jest.fn()}
      aoEnviar={jest.fn()}
      aoFalhar={jest.fn()}
      aoVerConta={jest.fn()}
      funcionarioId={7}
      aoAtendenteRecusado={jest.fn()}
    />,
  );
  await screen.findByText('Água');
}

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.cardapio.mockResolvedValue(CARDAPIO);
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  mockNucleo.enviarPedido.mockResolvedValue(ACEITO);
});

it('o "+" para em 99 unidades por linha, no cartão e no carrinho', async () => {
  await montar();
  for (let i = 0; i < 101; i += 1) {
    await fireEvent.press(screen.getByLabelText(/^Adicionar Água/));
  }
  await fireEvent.press(screen.getByLabelText('Abrir o pedido'));
  const aumentarNoCarrinho = screen.getAllByLabelText('Aumentar Água');
  for (let i = 0; i < 3; i += 1) {
    await fireEvent.press(aumentarNoCarrinho[aumentarNoCarrinho.length - 1]);
  }

  expect(screen.getByLabelText('Enviar 99 itens para a produção')).toBeTruthy();
  await fireEvent.press(screen.getByLabelText('Enviar 99 itens para a produção'));

  await waitFor(() => expect(mockNucleo.enviarPedido).toHaveBeenCalledTimes(1));
  expect(mockNucleo.enviarPedido.mock.calls[0][1].itens).toEqual([
    { produto_id: 9, quantidade: 99, observacao: null },
  ]);
});

it('a observação do item abre o teclado próprio de letras, e não o do sistema', async () => {
  await montar();
  await fireEvent.press(screen.getByLabelText(/^Adicionar Água/));
  await fireEvent.press(screen.getByLabelText('Abrir o pedido'));

  await fireEvent.press(screen.getByLabelText('Observação de Água'));
  for (const letra of 'sem gelo') {
    await fireEvent.press(
      screen.getByLabelText(letra === ' ' ? 'Espaço' : `Tecla ${letra}`),
    );
  }

  expect(screen.getByLabelText('Observação de Água, digitado')).toBeTruthy();
  expect(screen.getAllByText('sem gelo').length).toBeGreaterThan(0);
  await fireEvent.press(screen.getByLabelText('Pronto'));
});

/**
 * "Quem está atendendo?" (B2.2): depois de parear, o garçom toca no próprio
 * nome. A lista é a de `GET /funcionarios`; garçons primeiro, depois os demais
 * ativos (gerente e caixa também tiram pedido no food truck), por nome dentro
 * de cada grupo.
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { FuncionarioDoConsumo } from '../contrato';
import { FalhaDoNucleo } from '../nucleo';
import { QuemSouTela, ordenarQuemAtende } from '../telas/QuemSouTela';

const mockNucleo = { funcionariosDoConsumo: jest.fn() };

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  funcionariosDoConsumo: (...a: unknown[]) => mockNucleo.funcionariosDoConsumo(...a),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc' };

/** Fora de ordem de propósito: quem ordena para esta tela é o app. */
const EQUIPE: FuncionarioDoConsumo[] = [
  { id: 7, nome: 'Zé', cargo: 'Garçom' },
  { id: 5, nome: 'Ana', cargo: null },
  { id: 3, nome: 'Bia', cargo: 'Caixa' },
  { id: 9, nome: 'Érica', cargo: 'Garçom' },
  { id: 2, nome: 'Álvaro', cargo: 'Gerente' },
  { id: 8, nome: 'Caio', cargo: 'Garçom' },
];

async function montar(extra = {}) {
  const props = {
    conexao: CONEXAO,
    loja: 'Scooby Lanches',
    atual: null,
    aoEscolher: jest.fn(),
    aoFalhar: jest.fn(),
    ...extra,
  };
  await render(<QuemSouTela {...props} />);
  return props;
}

/** Os nomes na ordem em que aparecem (o rótulo é "Nome, Cargo" ou só "Nome"). */
function nomesNaTela(): string[] {
  return screen
    .getAllByRole('button')
    .map((b) => b.props.accessibilityLabel as string)
    .filter((rotulo) => rotulo !== 'Tentar de novo');
}

beforeEach(() => {
  jest.clearAllMocks();
  mockNucleo.funcionariosDoConsumo.mockResolvedValue({ versao_contrato: 1, funcionarios: EQUIPE });
});

describe('a ordem', () => {
  it('garçons primeiro, depois os demais ativos; por nome dentro de cada grupo', () => {
    expect(ordenarQuemAtende(EQUIPE).map((f) => f.nome)).toEqual([
      'Caio',
      'Érica',
      'Zé',
      'Álvaro',
      'Ana',
      'Bia',
    ]);
  });

  it('a tela mostra nessa ordem, com o cargo de quem tem', async () => {
    await montar();
    await screen.findByText('Zé');

    expect(nomesNaTela()).toEqual([
      'Caio, Garçom',
      'Érica, Garçom',
      'Zé, Garçom',
      'Álvaro, Gerente',
      'Ana',
      'Bia, Caixa',
    ]);
    expect(screen.getAllByText('Garçom')).toHaveLength(3);
    expect(mockNucleo.funcionariosDoConsumo).toHaveBeenCalledWith(CONEXAO);
  });
});

describe('escolher', () => {
  it('tocar no próprio nome devolve id e nome', async () => {
    const props = await montar();

    await fireEvent.press(await screen.findByLabelText('Zé, Garçom'));

    expect(props.aoEscolher).toHaveBeenCalledWith({ id: 7, nome: 'Zé' });
  });

  it('voltou por recusa do Núcleo: mostra a mensagem dele e diz que o pedido continua anotado', async () => {
    await montar({
      aviso: 'O funcionário Zé está desativado e não pode ser vinculado.',
      pedidoEsperando: true,
    });

    expect(await screen.findByText('O funcionário Zé está desativado e não pode ser vinculado.')).toBeTruthy();
    expect(
      screen.getByText('O pedido não foi enviado e continua anotado. Escolha quem está atendendo para enviá-lo.'),
    ).toBeTruthy();
  });

  it('quem já está escolhido aparece marcado (veio do "trocar")', async () => {
    await montar({ atual: { id: 3, nome: 'Bia' } });

    expect((await screen.findByLabelText('Bia, Caixa')).props.accessibilityState).toEqual({
      selected: true,
    });
    expect(screen.getByLabelText('Zé, Garçom').props.accessibilityState).toEqual({
      selected: false,
    });
  });
});

describe('o que pode dar errado', () => {
  it('nenhum funcionário ativo: diz o que fazer no PDV e deixa tentar de novo', async () => {
    mockNucleo.funcionariosDoConsumo.mockResolvedValueOnce({ versao_contrato: 1, funcionarios: [] });
    await montar();

    expect(
      await screen.findByText(
        'Nenhum funcionário ativo no caixa. Cadastre a equipe em Funcionários, no PDV, e toque em "Tentar de novo".',
      ),
    ).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Tentar de novo'));

    expect(await screen.findByText('Zé')).toBeTruthy();
    expect(mockNucleo.funcionariosDoConsumo).toHaveBeenCalledTimes(2);
  });

  it('sem rede: mostra a mensagem do app e "Tentar de novo" relê', async () => {
    mockNucleo.funcionariosDoConsumo.mockRejectedValueOnce(
      new FalhaDoNucleo('SEM_REDE', 'Não foi possível falar com o caixa.'),
    );
    await montar();

    expect(await screen.findByText('Não foi possível falar com o caixa.')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Tentar de novo'));

    expect(await screen.findByText('Zé')).toBeTruthy();
    expect(screen.queryByText('Não foi possível falar com o caixa.')).toBeNull();
  });

  it('token caído não é erro de tela: vai para o App', async () => {
    const falha = new FalhaDoNucleo('TOKEN', 'Este aparelho não está pareado.', 'NaoAutorizadoError');
    mockNucleo.funcionariosDoConsumo.mockRejectedValueOnce(falha);
    const props = await montar();

    await waitFor(() => expect(props.aoFalhar).toHaveBeenCalledWith(falha));
  });
});

/**
 * "Bater Pedidos" no app do dono: o salão do atendente, sem QR e sem "quem atende".
 */

import { readFileSync } from 'fs';
import { join } from 'path';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';

import { cores } from '../dono/tema';
import { MENSAGEM_FORA_DA_REDE } from '../dono/redeLocal';
import { FalhaDoNucleo } from '../nucleo';
import { BaterPedidosTela } from '../telas/BaterPedidosTela';
import { ProvedorDeTema } from '../ui';

jest.mock('firebase/firestore', () => ({ doc: jest.fn(), getDoc: jest.fn() }));

const mockNucleo = { mesas: jest.fn(), comandasDoTotem: jest.fn() };
jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  mesas: (...a: unknown[]) => mockNucleo.mesas(...a),
  comandasDoTotem: (...a: unknown[]) => mockNucleo.comandasDoTotem(...a),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'dono' };

beforeEach(() => {
  mockNucleo.mesas.mockResolvedValue({
    versao_contrato: 1,
    mesas: [{ id: 1, numero: 1, status: 'LIVRE', comanda_id: null, total: '0.00' }],
  });
  mockNucleo.comandasDoTotem.mockResolvedValue({ versao_contrato: 1, comandas: [] });
});

async function montar(conectar: jest.Mock) {
  await render(
    <ProvedorDeTema paleta={cores}>
      <BaterPedidosTela conectar={conectar} loja="Scooby" />
    </ProvedorDeTema>,
  );
}

test('conectado, abre o salão como "Dono (Caixa)", sem trocar atendente nem desconectar', async () => {
  await montar(jest.fn().mockResolvedValue({ ok: true, conexao: CONEXAO }));
  expect(await screen.findByText('Salão')).toBeTruthy();
  expect(screen.getByText('Dono (Caixa)')).toBeTruthy();
  expect(screen.queryByLabelText('Trocar quem está atendendo')).toBeNull();
  expect(screen.queryByLabelText('Desconectar deste caixa')).toBeNull();
});

test('fora da Wi-Fi da loja: diz por quê e deixa tentar de novo', async () => {
  const conectar = jest
    .fn()
    .mockResolvedValueOnce({ ok: false, motivo: 'fora_da_rede', mensagem: MENSAGEM_FORA_DA_REDE })
    .mockResolvedValueOnce({ ok: true, conexao: CONEXAO });
  await montar(conectar);
  expect(await screen.findByText(MENSAGEM_FORA_DA_REDE)).toBeTruthy();

  await fireEvent.press(screen.getByText('Tentar de novo'));
  expect(await screen.findByText('Salão')).toBeTruthy();
});

test('o caixa recusou a chave no meio do uso: reconecta sozinho', async () => {
  mockNucleo.mesas.mockRejectedValueOnce(new FalhaDoNucleo('TOKEN', 'Não pareado'));
  const conectar = jest.fn().mockResolvedValue({ ok: true, conexao: CONEXAO });
  await montar(conectar);
  await waitFor(() => expect(conectar).toHaveBeenCalledTimes(2));
  expect(await screen.findByText('Salão')).toBeTruthy();
});

test('a cerca: o fluxo do salão (celular do garçom) não importa Firebase', () => {
  for (const arquivo of ['FluxoDoSalao.tsx', 'SalaoTela.tsx', 'PedidoTela.tsx', 'PagamentoTela.tsx', 'AssinaturaTelaCheia.tsx']) {
    const fonte = readFileSync(join(__dirname, '..', 'telas', arquivo), 'utf8');
    expect(fonte).not.toMatch(/from ['"](firebase|\.\.\/dono\/(firebase|redeLocal|avisos))/);
  }
});

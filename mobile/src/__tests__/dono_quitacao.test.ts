/**
 * A quitação de consumo pelo app: o valor digitado, o pedido, o envio e o acompanhamento.
 * O que se prende: o valor nunca vira número, o pedido tem o formato que as regras do
 * Firestore e o PDV exigem, reenviar um pedido que já chegou não é erro, e o prazo sem
 * resposta NÃO é falha (o pedido segue na fila).
 */

import {
  MAXIMO_DE_DIGITOS,
  acompanharPedido,
  digitosParaTela,
  digitosParaValor,
  enviarPedido,
  lerResposta,
  mensagemDoErroDoPedido,
  montarPedido,
} from '../dono/quitacao';
import { lerConsumoEmAberto } from '../dono/consumo';

const mockSetDoc = jest.fn();
const mockGetDoc = jest.fn();
jest.mock('firebase/firestore', () => ({
  doc: (_b: unknown, ...partes: string[]) => ({ caminho: partes.join('/') }),
  setDoc: (...a: unknown[]) => mockSetDoc(...a),
  getDoc: (...a: unknown[]) => mockGetDoc(...a),
  collection: jest.fn(),
  getDocs: jest.fn(),
  query: jest.fn(),
  where: jest.fn(),
}));

const BANCO = {} as never;

beforeEach(() => {
  mockSetDoc.mockReset();
  mockGetDoc.mockReset();
});

describe('digitosParaValor: só texto, nunca número', () => {
  it.each([
    ['1250', '12.50'],
    ['5', '0.05'],
    ['50', '0.50'],
    ['100', '1.00'],
    ['00100', '1.00'],
    ['99999999', '999999.99'],
    ['1', '0.01'],
  ])('%s → %s', (digitos, valor) => expect(digitosParaValor(digitos)).toBe(valor));

  it.each(['', '0', '000', 'abc', '12a', '1.5', '-5', ' 5'])('%p não é valor', (d) =>
    expect(digitosParaValor(d)).toBeNull(),
  );

  it('a tela mostra em reais, e vazio é R$ 0,00', () => {
    expect(digitosParaTela('1250')).toBe('R$ 12,50');
    expect(digitosParaTela('')).toBe('R$ 0,00');
    expect(digitosParaTela('5')).toBe('R$ 0,05');
  });

  it('o teto cabe em R$ 999.999,99', () => {
    expect(MAXIMO_DE_DIGITOS).toBe(8);
    expect(digitosParaTela('9'.repeat(MAXIMO_DE_DIGITOS))).toBe('R$ 999.999,99');
  });
});

describe('montarPedido', () => {
  const agora = new Date('2026-10-31T15:00:00.000Z');
  const base = { funcionarioId: 7, funcionarioNome: 'Zé', email: 'dono@loja.com' };

  it('total: sem valor (o PDV usa o saldo da hora de aplicar)', () => {
    const r = montarPedido({ ...base, modo: 'TOTAL' }, agora);
    expect(r).toEqual({
      ok: true,
      pedido: {
        tipo: 'QUITACAO_CONSUMO',
        status: 'PENDENTE',
        funcionario_id: 7,
        funcionario_nome: 'Zé',
        modo: 'TOTAL',
        valor: null,
        criado_em: '2026-10-31T15:00:00.000Z',
        criado_por: 'dono@loja.com',
      },
    });
  });

  it('parcial: o valor vai como texto de dinheiro', () => {
    const r = montarPedido({ ...base, modo: 'PARCIAL', digitos: '1250' }, agora);
    expect(r.ok && r.pedido.valor).toBe('12.50');
    expect(r.ok && typeof r.pedido.valor).toBe('string');
  });

  it('parcial sem valor ou zerado não gera pedido', () => {
    for (const digitos of [undefined, '', '000']) {
      expect(montarPedido({ ...base, modo: 'PARCIAL', digitos }, agora)).toEqual({
        ok: false,
        mensagem: 'Digite o valor que quer quitar.',
      });
    }
  });

  it('tem exatamente o que as regras do Firestore exigem para criar', () => {
    // espelho de docs/nuvem/configurar-firebase.md §9.1
    for (const modo of ['TOTAL', 'PARCIAL'] as const) {
      const r = montarPedido({ ...base, modo, digitos: '500' }, agora);
      expect(r.ok).toBe(true);
      if (!r.ok) continue;
      const p = r.pedido;
      expect(p.status).toBe('PENDENTE');
      expect(p.tipo).toBe('QUITACAO_CONSUMO');
      expect(['TOTAL', 'PARCIAL']).toContain(p.modo);
      expect(Number.isInteger(p.funcionario_id)).toBe(true);
      if (p.modo === 'PARCIAL') expect(typeof p.valor).toBe('string');
    }
  });
});

describe('enviarPedido', () => {
  const montado = montarPedido({ funcionarioId: 7, funcionarioNome: 'Zé', modo: 'TOTAL', email: 'a@b.c' });
  if (!montado.ok) throw new Error('o pedido de teste deveria montar');
  const pedido = montado.pedido;

  it('grava no caminho dos pedidos com o id dado', async () => {
    mockSetDoc.mockResolvedValue(undefined);
    expect(await enviarPedido(BANCO, 'loja', pedido, 'abc-123')).toEqual({ ok: true, id: 'abc-123' });
    expect(mockSetDoc.mock.calls[0][0]).toEqual({ caminho: 'restaurantes/loja/pedidos/abc-123' });
    expect(mockSetDoc.mock.calls[0][1]).toBe(pedido);
  });

  it('se a gravação falha mas o pedido existe, ele CHEGOU: não é erro e não pede para reenviar', async () => {
    mockSetDoc.mockRejectedValue({ code: 'unavailable' });
    mockGetDoc.mockResolvedValue({ exists: () => true });
    expect(await enviarPedido(BANCO, 'loja', pedido, 'abc')).toEqual({ ok: true, id: 'abc' });
  });

  it('se falha e o pedido não existe, é erro com a frase certa e nada foi alterado', async () => {
    mockSetDoc.mockRejectedValue({ code: 'permission-denied' });
    mockGetDoc.mockResolvedValue({ exists: () => false });
    const r = await enviarPedido(BANCO, 'loja', pedido, 'abc');
    expect(r.ok).toBe(false);
    expect(!r.ok && r.mensagem).toMatch(/regras de pedidos foram publicadas/);
  });

  it('sem internet nem para conferir, vale o erro original', async () => {
    mockSetDoc.mockRejectedValue({ code: 'unavailable' });
    mockGetDoc.mockRejectedValue({ code: 'unavailable' });
    const r = await enviarPedido(BANCO, 'loja', pedido, 'abc');
    expect(!r.ok && r.mensagem).toMatch(/Sem conexão/);
  });

  it('as frases de erro nunca dizem que a loja parou', () => {
    for (const code of ['permission-denied', 'unavailable', 'unauthenticated', 'x']) {
      expect(mensagemDoErroDoPedido({ code })).not.toMatch(/parou/i);
    }
  });
});

describe('lerResposta', () => {
  it('aplicado traz o valor e o saldo que o PDV calculou', () => {
    expect(lerResposta({ status: 'APLICADO', valor_aplicado: '12.50', saldo_depois: '3.00', motivo: null })).toEqual({
      status: 'APLICADO', motivo: null, valorAplicado: '12.50', saldoDepois: '3.00',
    });
  });

  it('recusado traz o motivo', () => {
    expect(lerResposta({ status: 'RECUSADO', motivo: 'O valor passa do saldo.' })?.motivo).toBe('O valor passa do saldo.');
  });

  it.each([{ status: 'PENDENTE' }, { status: 'TALVEZ' }, {}, null, undefined])(
    'sem resposta do PDV (%p) é null: o app não inventa desfecho',
    (d) => expect(lerResposta(d)).toBeNull(),
  );
});

describe('acompanharPedido', () => {
  const doc = (dados: unknown) => ({ exists: () => dados !== undefined, data: () => dados });
  const sem_espera = { esperar: async () => undefined };

  it('devolve a resposta assim que o PDV responde', async () => {
    mockGetDoc
      .mockResolvedValueOnce(doc({ status: 'PENDENTE' }))
      .mockResolvedValueOnce(doc({ status: 'APLICADO', valor_aplicado: '10.00', saldo_depois: '0.00' }));
    const r = await acompanharPedido(BANCO, 'loja', 'abc', sem_espera);
    expect(r).toEqual({
      nome: 'RESPONDIDO',
      resposta: { status: 'APLICADO', motivo: null, valorAplicado: '10.00', saldoDepois: '0.00' },
    });
    expect(mockGetDoc).toHaveBeenCalledTimes(2);
  });

  it('o prazo sem resposta é SEM_RESPOSTA, e não erro', async () => {
    mockGetDoc.mockResolvedValue(doc({ status: 'PENDENTE' }));
    let relogio = 0;
    const r = await acompanharPedido(BANCO, 'loja', 'abc', {
      limiteMs: 9000,
      intervaloMs: 3000,
      esperar: async (ms) => void (relogio += ms),
      agora: () => relogio,
    });
    expect(r).toEqual({ nome: 'SEM_RESPOSTA' });
    expect(mockGetDoc.mock.calls.length).toBe(4); // 0 s, 3 s, 6 s, 9 s
  });

  it('uma consulta que falha não encerra: tenta na volta seguinte', async () => {
    mockGetDoc
      .mockRejectedValueOnce({ code: 'unavailable' })
      .mockResolvedValueOnce(doc({ status: 'RECUSADO', motivo: 'Sem saldo.' }));
    const r = await acompanharPedido(BANCO, 'loja', 'abc', sem_espera);
    expect(r).toMatchObject({ nome: 'RESPONDIDO', resposta: { status: 'RECUSADO', motivo: 'Sem saldo.' } });
  });

  it('sair da tela cancela e para de consultar', async () => {
    mockGetDoc.mockResolvedValue(doc({ status: 'PENDENTE' }));
    let voltas = 0;
    const r = await acompanharPedido(BANCO, 'loja', 'abc', {
      esperar: async () => void (voltas += 1),
      cancelado: () => voltas >= 2,
    });
    expect(r).toEqual({ nome: 'CANCELADO' });
    expect(mockGetDoc.mock.calls.length).toBe(2);
  });
});

describe('lerConsumoEmAberto', () => {
  const retirada = { id: 1, em: '2026-10-30T12:00:00', valor: '20.00', quitado: '5.00', pendente: '15.00' };
  const funcionario = { funcionario_id: 7, nome: 'Zé', ativo: true, saldo: '15.00', retiradas: [retirada], retiradas_omitidas: 0 };

  it('lê o saldo e as retiradas do PDV, dinheiro como texto', () => {
    const c = lerConsumoEmAberto({ gerado_em: '2026-10-31T14:00:00', total_em_aberto: '15.00', funcionarios: [funcionario] });
    expect(c?.totalEmAberto).toBe('15.00');
    expect(c?.funcionarios[0]).toMatchObject({ funcionarioId: 7, nome: 'Zé', saldo: '15.00', ativo: true });
    expect(c?.funcionarios[0].retiradas[0]).toEqual({ id: 1, em: '2026-10-30T12:00:00', valor: '20.00', quitado: '5.00', pendente: '15.00' });
  });

  it('o documento vazio (ninguém deve nada) é válido', () => {
    expect(lerConsumoEmAberto({ total_em_aberto: '0.00', funcionarios: [] })?.funcionarios).toEqual([]);
  });

  it('funcionário sem id não pode ser quitado: não entra na lista', () => {
    const c = lerConsumoEmAberto({
      total_em_aberto: '15.00',
      funcionarios: [{ ...funcionario, funcionario_id: undefined }, { ...funcionario, funcionario_id: '7' }, funcionario],
    });
    expect(c?.funcionarios).toHaveLength(1);
  });

  it('documento que não é do PDV é null', () => {
    expect(lerConsumoEmAberto(null)).toBeNull();
    expect(lerConsumoEmAberto({ funcionarios: [] })).toBeNull();
    expect(lerConsumoEmAberto({ total_em_aberto: '1.00' })).toBeNull();
  });

  it('desativado que ainda deve continua: a dívida não some com o cadastro', () => {
    const c = lerConsumoEmAberto({ total_em_aberto: '15.00', funcionarios: [{ ...funcionario, ativo: false }] });
    expect(c?.funcionarios[0].ativo).toBe(false);
  });
});

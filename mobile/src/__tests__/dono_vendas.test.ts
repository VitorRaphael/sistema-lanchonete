/**
 * A leitura das vendas espelhadas. O que se prende: caminho e faixa certos das
 * duas consultas (fechada_em e cancelada_em), ordem, o aviso de corte, e
 * documento torto nunca derrubando a lista.
 */

import {
  LIMITE_POR_CONSULTA,
  diaSeguinte,
  itemPrincipal,
  lerVenda,
  localDaVenda,
  unidadesDaVenda,
  vendasDoDia,
} from '../dono/vendas';

const mockPegarDocs = jest.fn();
const mockCondicoes: { campo: string; op: string; valor: string }[] = [];
const mockCaminhos: string[] = [];

jest.mock('firebase/firestore', () => ({
  collection: (_b: unknown, caminho: string) => {
    mockCaminhos.push(caminho);
    return { caminho };
  },
  where: (campo: string, op: string, valor: string) => {
    mockCondicoes.push({ campo, op, valor });
    return { campo };
  },
  orderBy: (campo: string, direcao: string) => ({ ordem: `${campo} ${direcao}` }),
  limit: (n: number) => ({ limite: n }),
  query: (...partes: unknown[]) => ({ partes }),
  getDocs: (consulta: unknown) => mockPegarDocs(consulta),
}));

const BANCO = {} as never;

const venda = (extra: Record<string, unknown> = {}) => ({
  status: 'FECHADA',
  mesa: 7,
  atendente: 'Ana',
  fechada_em: '2026-10-31T12:30:00',
  valor_total: '38.00',
  valor_bruto: '38.00',
  valor_desconto: '0.00',
  itens: [{ produto: 'Podrão', quantidade: 2, total: '38.00', cancelado: false }],
  pagamentos: [{ forma: 'PIX', valor: '38.00' }],
  ...extra,
});
const doc = (id: string, dados: unknown) => ({ id, data: () => dados });

beforeEach(() => {
  mockPegarDocs.mockReset();
  mockCondicoes.length = 0;
  mockCaminhos.length = 0;
});

describe('lerVenda', () => {
  it('lê a venda e mantém o dinheiro como texto', () => {
    const v = lerVenda('venda-1', venda());
    expect(v?.valorTotal).toBe('38.00');
    expect(v?.itens[0]).toMatchObject({ produto: 'Podrão', quantidade: 2, total: '38.00' });
    expect(v?.pagamentos[0].forma).toBe('PIX');
    expect(v?.cancelada).toBe(false);
  });

  it('venda cancelada usa cancelada_em como hora e traz o motivo', () => {
    const v = lerVenda(
      'venda-2',
      venda({ status: 'CANCELADA', fechada_em: null, cancelada_em: '2026-10-31T13:00:00', motivo_cancelamento: 'Cliente desistiu' }),
    );
    expect(v?.cancelada).toBe(true);
    expect(v?.quando).toBe('2026-10-31T13:00:00');
    expect(v?.motivoCancelamento).toBe('Cliente desistiu');
  });

  it('sem valor_total não é venda que se possa mostrar', () => {
    expect(lerVenda('x', venda({ valor_total: null }))).toBeNull();
    expect(lerVenda('x', null)).toBeNull();
  });

  it('item e pagamento tortos são descartados, sem derrubar a venda', () => {
    const v = lerVenda('x', venda({ itens: [null, 5, { produto: 'Ok', quantidade: 1 }], pagamentos: [{}, { forma: 'PIX' }] }));
    expect(v?.itens.map((i) => i.produto)).toEqual(['Ok']); // só objeto vira item
    expect(v?.pagamentos).toHaveLength(1);
  });

  it('local: mesa ou balcão', () => {
    expect(localDaVenda({ mesa: 12 })).toBe('Mesa 12');
    expect(localDaVenda({ mesa: null })).toBe('Balcão');
  });

  it('funciona com documentos antigos (com valor_desconto) e novos (sem valor_desconto)', () => {
    const antiga = lerVenda('venda-antiga', venda({ valor_desconto: '5.00', valor_total: '33.00' }));
    expect(antiga?.valorDesconto).toBe('5.00');
    expect(antiga?.valorTotal).toBe('33.00');

    const semCampo = venda();
    delete (semCampo as Record<string, unknown>).valor_desconto;
    const nova = lerVenda('venda-nova', semCampo);
    expect(nova?.valorDesconto).toBeNull();
    expect(nova?.valorTotal).toBe('38.00');
  });
});

describe('diaSeguinte', () => {
  it('atravessa fim de mês e de ano', () => {
    expect(diaSeguinte('2026-10-31')).toBe('2026-11-01');
    expect(diaSeguinte('2026-12-31')).toBe('2027-01-01');
    expect(diaSeguinte('2028-02-28')).toBe('2028-02-29');
  });
});

describe('vendasDoDia', () => {
  it('faz as duas consultas, cada uma com a faixa do dia no próprio campo', async () => {
    mockPegarDocs.mockResolvedValue({ docs: [] });
    await vendasDoDia(BANCO, 'loja', '2026-10-31');

    expect(mockCaminhos).toEqual(['restaurantes/loja/vendas', 'restaurantes/loja/vendas']);
    const porCampo = (campo: string) => mockCondicoes.filter((c) => c.campo === campo);
    expect(porCampo('fechada_em')).toEqual([
      { campo: 'fechada_em', op: '>=', valor: '2026-10-31T00:00:00' },
      { campo: 'fechada_em', op: '<', valor: '2026-11-01T00:00:00' },
    ]);
    expect(porCampo('cancelada_em')).toHaveLength(2);
  });

  it('junta fechadas e canceladas, da mais recente para a mais antiga', async () => {
    mockPegarDocs
      .mockResolvedValueOnce({
        docs: [doc('a', venda({ fechada_em: '2026-10-31T10:00:00' })), doc('b', venda({ fechada_em: '2026-10-31T14:00:00' }))],
      })
      .mockResolvedValueOnce({
        docs: [doc('c', venda({ status: 'CANCELADA', fechada_em: null, cancelada_em: '2026-10-31T12:00:00' }))],
      });
    const r = await vendasDoDia(BANCO, 'loja', '2026-10-31');
    expect(r.ok && r.vendas.map((v) => v.id)).toEqual(['b', 'c', 'a']);
    expect(r.ok && r.cortou).toBe(false);
  });

  it('avisa quando bateu no teto de uma das consultas', async () => {
    const muitos = Array.from({ length: LIMITE_POR_CONSULTA }, (_, i) => doc(`v${i}`, venda()));
    mockPegarDocs.mockResolvedValueOnce({ docs: muitos }).mockResolvedValueOnce({ docs: [] });
    const r = await vendasDoDia(BANCO, 'loja', '2026-10-31');
    expect(r.ok && r.cortou).toBe(true);
  });

  it('documento torto no meio não derruba a lista', async () => {
    mockPegarDocs
      .mockResolvedValueOnce({ docs: [doc('ruim', { status: 'FECHADA' }), doc('boa', venda())] })
      .mockResolvedValueOnce({ docs: [] });
    const r = await vendasDoDia(BANCO, 'loja', '2026-10-31');
    expect(r.ok && r.vendas.map((v) => v.id)).toEqual(['boa']);
  });

  it('erro do Firestore vira mensagem, e a de queda não diz que a loja parou', async () => {
    mockPegarDocs.mockRejectedValue({ code: 'unavailable' });
    const r = await vendasDoDia(BANCO, 'loja', '2026-10-31');
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(r.mensagem).toMatch(/segue vendendo/);
      expect(r.mensagem).not.toMatch(/parou/i);
    }
  });
});


describe('a linha da venda na lista (layout de 2026-11-01)', () => {
  const item = (produto: string, quantidade: number, cancelado = false) => ({
    produto,
    quantidade,
    precoUnitario: null,
    total: null,
    cancelado,
    observacao: null,
    motivoCancelamento: null,
  });

  it('o rosto da venda é o primeiro item que não foi cancelado', () => {
    expect(itemPrincipal({ itens: [item('Coca', 1, true), item('X-Bacon', 2)] })).toBe('X-Bacon');
    expect(itemPrincipal({ itens: [item('Coca', 1, true)] })).toBe('Coca');
    expect(itemPrincipal({ itens: [] })).toBeNull();
  });

  it('"N itens" conta as peças que ficaram; na venda cancelada, todas', () => {
    const itens = [item('X-Bacon', 2), item('Coca', 1, true), item('Batata', 1)];
    expect(unidadesDaVenda({ itens, cancelada: false })).toBe(3);
    expect(unidadesDaVenda({ itens, cancelada: true })).toBe(4);
  });
});

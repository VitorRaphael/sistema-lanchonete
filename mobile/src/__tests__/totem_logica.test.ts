import {
  adicionarAcompanhamentos,
  adicionarItem,
  alterarQuantidade,
  contarItens,
  definirObservacao,
  limparCarrinho,
  paraItensDoPedido,
  substituirLinha,
} from '../totem/carrinho';
import { VitrineTotem } from '../contrato';
import {
  complementoDaFolha,
  deveSugerir,
  indexarComplementos,
  indexarProdutos,
  nomeDoAdicional,
  temEscolhas,
  vitrineDoCardapio,
} from '../totem/vitrine';
import { colunasDaGrade, larguraDoCartao, leiauteDoCardapio } from '../totem/leiaute';
import { criarEnvioDoTotem } from '../totem/envio';
import { criarRelogioDeInatividade } from '../totem/inatividade';
import { criarPedido, previa, sair, saude } from '../totem/api';

jest.mock('expo-crypto', () => {
  let n = 0;
  return {
    randomUUID: () => `00000000-0000-4000-8000-00000000000${++n}`,
  };
});

describe('totem/carrinho', () => {
  it('soma, altera e remove quantidades sem jamais devolver campo monetário', () => {
    let carrinho = adicionarItem([], 10);
    carrinho = adicionarItem(carrinho, 10);
    carrinho = adicionarItem(carrinho, 20);

    expect(carrinho).toEqual([
      { produto_id: 10, quantidade: 2, observacao: '', adicionais: [] },
      { produto_id: 20, quantidade: 1, observacao: '', adicionais: [] },
    ]);
    expect(contarItens(carrinho)).toBe(3);

    carrinho = alterarQuantidade(carrinho, 0, -1);
    expect(carrinho[0].quantidade).toBe(1);

    carrinho = alterarQuantidade(carrinho, 0, -1);
    expect(carrinho).toHaveLength(1);
    expect(carrinho[0].produto_id).toBe(20);

    carrinho = definirObservacao(carrinho, 0, '  sem gelo  ');
    expect(paraItensDoPedido(carrinho)).toEqual([
      { produto_id: 20, quantidade: 1, observacao: 'sem gelo' },
    ]);

    // Garantia explícita: nenhum objeto do carrinho carrega valor monetário
    for (const item of carrinho) {
      expect(Object.keys(item).sort()).toEqual(['adicionais', 'observacao', 'produto_id', 'quantidade']);
    }
    expect(limparCarrinho()).toEqual([]);
  });

  it('respeita os limites do contrato (quantidade máx 20, observação máx 80)', () => {
    let carrinho = adicionarItem([], 1);
    for (let i = 0; i < 25; i++) {
      carrinho = adicionarItem(carrinho, 1);
    }
    expect(carrinho[0].quantidade).toBe(20);

    carrinho = definirObservacao(carrinho, 0, 'a'.repeat(120));
    expect(carrinho[0].observacao).toHaveLength(80);
  });
});

describe('totem/carrinho com adicionais', () => {
  it('junta só linhas iguais: mesmo produto e mesmos adicionais', () => {
    let carrinho = adicionarItem([], 10, [{ produto_id: 90, quantidade: 1 }]);
    carrinho = adicionarItem(carrinho, 10, [{ produto_id: 90, quantidade: 1 }]);
    carrinho = adicionarItem(carrinho, 10);
    carrinho = adicionarItem(carrinho, 10, [{ produto_id: 91, quantidade: 1 }]);
    expect(carrinho.map((l) => [l.produto_id, l.quantidade, l.adicionais.length])).toEqual([
      [10, 2, 1],
      [10, 1, 0],
      [10, 1, 1],
    ]);
  });

  it('com observação vira linha própria', () => {
    let carrinho = adicionarItem([], 10);
    carrinho = adicionarItem(carrinho, 10, [], 'sem cebola');
    expect(carrinho).toHaveLength(2);
    expect(carrinho[1].observacao).toBe('sem cebola');
  });

  it('limpa os adicionais para o contrato: sem zero, sem repetir, até 5 e no máximo 6', () => {
    const muitos = Array.from({ length: 8 }, (_, i) => ({ produto_id: 100 + i, quantidade: 9 }));
    const [linha] = adicionarItem([], 1, [
      { produto_id: 50, quantidade: 0 },
      { produto_id: 100, quantidade: 2 },
      ...muitos,
    ]);
    expect(linha.adicionais).toHaveLength(6);
    expect(linha.adicionais[0]).toEqual({ produto_id: 100, quantidade: 2 });
    expect(linha.adicionais.every((a) => a.quantidade <= 5)).toBe(true);
  });

  it('manda adicionais só quando há; item puro sai como antes', () => {
    let carrinho = adicionarItem([], 10, [{ produto_id: 90, quantidade: 2 }]);
    carrinho = adicionarItem(carrinho, 20);
    expect(paraItensDoPedido(carrinho)).toEqual([
      { produto_id: 10, quantidade: 1, observacao: null, adicionais: [{ produto_id: 90, quantidade: 2 }] },
      { produto_id: 20, quantidade: 1, observacao: null },
    ]);
  });

  it('a folha reaberta troca produto e adicionais e mantém a quantidade', () => {
    let carrinho = adicionarItem([], 10);
    carrinho = alterarQuantidade(carrinho, 0, 2);
    carrinho = substituirLinha(carrinho, 0, 30, [{ produto_id: 90, quantidade: 1 }], 'sem gelo');
    expect(carrinho).toEqual([
      { produto_id: 30, quantidade: 3, observacao: 'sem gelo', adicionais: [{ produto_id: 90, quantidade: 1 }] },
    ]);
  });
});

describe('totem/vitrine', () => {
  const vitrine: VitrineTotem = {
    versao_contrato: 1,
    secoes: [
      { id: '1', nome: 'Lanches', filtros: [], produto_ids: [10] },
      { id: '2', nome: 'Bebidas', filtros: [], produto_ids: [20, 21] },
    ],
    produtos: [],
    sugestoes: { secao_id: '2', produto_ids: [20] },
  };

  it('sugere só quando a sacola não tem nada da seção', () => {
    expect(deveSugerir(vitrine, adicionarItem([], 10))).toBe(true);
    expect(deveSugerir(vitrine, adicionarItem(adicionarItem([], 10), 21))).toBe(false);
    expect(deveSugerir(vitrine, [])).toBe(false);
    expect(deveSugerir({ ...vitrine, sugestoes: null }, adicionarItem([], 10))).toBe(false);
  });

  it('tira o prefixo do adicional', () => {
    expect(nomeDoAdicional('Adicional - Bacon')).toBe('Bacon');
    expect(nomeDoAdicional('Adiconal Cheddar')).toBe('Cheddar');
    expect(nomeDoAdicional('Adicional')).toBe('Adicional');
    expect(nomeDoAdicional('Coca KS')).toBe('Coca KS');
  });

  it('Núcleo sem vitrine: categorias viram seções, sem adicional nem combo', () => {
    const convertida = vitrineDoCardapio({
      versao_contrato: 1,
      categorias: [{ id: 1, nome: 'Lanches', subcategorias: [{ id: 7, nome: 'Podrão' }] }],
      produtos: [
        { id: 10, nome: 'X-Tudo', preco: '16.00', descricao: null, categoria_id: 1, subcategoria_id: 7, is_combo: false },
      ],
    });
    expect(convertida.secoes).toEqual([
      { id: 'categoria-1', nome: 'Lanches', filtros: [{ id: 7, nome: 'Podrão', produto_ids: [10] }], produto_ids: [10] },
    ]);
    expect(convertida.produtos[0]).toMatchObject({ adicionais: [], combos: [], foto: null });
    expect(convertida.sugestoes).toBeNull();
  });
});

describe('totem/vitrine: complementos da folha', () => {
  const produto = (id: number, extra: Partial<VitrineTotem['produtos'][number]> = {}) => ({
    id,
    nome: `P${id}`,
    preco: '1.00',
    descricao: null,
    is_combo: false,
    foto: null,
    adicionais: [],
    combos: [],
    ...extra,
  });
  const vitrine: VitrineTotem = {
    versao_contrato: 1,
    secoes: [],
    sugestoes: null,
    produtos: [produto(1, { complemento_id: 5, adicionais: [9] }), produto(2, { complemento_id: 5 }), produto(3), produto(9)],
    complementos: [
      {
        id: 5,
        titulo: 'Turbine seu Lanche',
        caixas: [
          // 77 não está na vitrine; 1 é o próprio lanche: nenhum dos dois aparece.
          { titulo: 'Bebidas', tipo: 'PRODUTOS', produto_ids: [3, 77, 1] },
          { titulo: 'Adicionais', tipo: 'ADICIONAIS', produto_ids: [] },
        ],
      },
    ],
  };
  const produtos = indexarProdutos(vitrine);
  const complementos = indexarComplementos(vitrine);

  it('resolve as caixas para o produto e some com a caixa vazia', () => {
    const doLanche = complementoDaFolha(produtos.get(1)!, complementos, produtos);
    expect(doLanche?.titulo).toBe('Turbine seu Lanche');
    expect(doLanche?.caixas.map((c) => [c.titulo, c.itens.map((i) => i.id)])).toEqual([
      ['Bebidas', [3]],
      ['Adicionais', [9]],
    ]);
    // Sem adicional próprio, a caixa "Adicionais" some.
    expect(complementoDaFolha(produtos.get(2)!, complementos, produtos)?.caixas.map((c) => c.titulo)).toEqual([
      'Bebidas',
    ]);
    expect(complementoDaFolha(produtos.get(3)!, complementos, produtos)).toBeNull();
  });

  it('complemento faz o toque abrir a folha mesmo sem adicional nem combo', () => {
    const p2 = produtos.get(2)!;
    expect(temEscolhas(p2)).toBe(false);
    expect(temEscolhas(p2, complementoDaFolha(p2, complementos, produtos))).toBe(true);
  });

  it('acompanhamentos entram como linhas próprias e juntam com a igual', () => {
    const carrinho = adicionarAcompanhamentos(adicionarItem([], 20), [
      { produto_id: 20, quantidade: 2 },
      { produto_id: 31, quantidade: 1 },
    ]);
    expect(carrinho).toEqual([
      { produto_id: 20, quantidade: 3, observacao: '', adicionais: [] },
      { produto_id: 31, quantidade: 1, observacao: '', adicionais: [] },
    ]);
  });
});

describe('totem/leiaute', () => {
  it('sacola fixa só em tela larga; trilho estreito em tela pequena', () => {
    expect(leiauteDoCardapio(1280)).toEqual({ sacolaFixa: true, larguraDoTrilho: 200 });
    expect(leiauteDoCardapio(546)).toEqual({ sacolaFixa: false, larguraDoTrilho: 136 });
  });

  it('colunas pelo espaço que sobra, de 1 a 4, sem cartão menor que o mínimo', () => {
    // Tablet deitado: 1280 - 200 de trilho - 330 de sacola - 32 de margem
    expect(colunasDaGrade(718)).toBe(3);
    // Aparelho em pé da foto do Vitor: 546 - 136 - 32
    expect(colunasDaGrade(378)).toBe(2);
    expect(colunasDaGrade(120)).toBe(1);
    expect(colunasDaGrade(3000)).toBe(4);
    expect(larguraDoCartao(378, 2)).toBe(182);
    expect(larguraDoCartao(718, 3)).toBe(230);
  });
});

describe('totem/envio', () => {
  it('reaproveita a mesma chave no reenvio e gera chave nova no pedido seguinte', () => {
    const envio = criarEnvioDoTotem();
    const k1 = envio.chaveDaTentativa();
    const k2 = envio.chaveDaTentativa();
    expect(k2).toBe(k1);

    envio.novoPedido();
    const k3 = envio.chaveDaTentativa();
    expect(k3).not.toBe(k1);
  });
});

describe('totem/inatividade', () => {
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => jest.useRealTimers());

  it('dispara após o tempo configurado e reinicia a cada toque', () => {
    const aoExpirar = jest.fn();
    const relogio = criarRelogioDeInatividade(90_000, aoExpirar);

    relogio.reiniciar();
    jest.advanceTimersByTime(60_000);
    expect(aoExpirar).not.toHaveBeenCalled();

    // Toque aos 60s reinicia o relógio
    relogio.reiniciar();
    jest.advanceTimersByTime(60_000);
    expect(aoExpirar).not.toHaveBeenCalled();

    jest.advanceTimersByTime(30_000);
    expect(aoExpirar).toHaveBeenCalledTimes(1);
  });

  it('não dispara depois de parar()', () => {
    const aoExpirar = jest.fn();
    const relogio = criarRelogioDeInatividade(20_000, aoExpirar);

    relogio.reiniciar();
    relogio.parar();
    jest.advanceTimersByTime(30_000);
    expect(aoExpirar).not.toHaveBeenCalled();
  });
});

describe('totem/api e tratamento de 204 no nucleo', () => {
  const CONEXAO = { url: 'http://192.168.0.10:8000', token: 'tok-totem' };
  const fetchOriginal = global.fetch;

  afterEach(() => {
    global.fetch = fetchOriginal;
  });

  it('sair() aceita 204 No Content sem tentar ler JSON', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 204,
      json: () => Promise.reject(new SyntaxError('Unexpected end of JSON input')),
    }) as unknown as typeof fetch;

    await expect(sair(CONEXAO, '26407200')).resolves.toBeUndefined();
  });

  it('previa(), criarPedido() e saude() falam com as rotas do contrato', async () => {
    global.fetch = jest
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ versao_contrato: 1, loja: 'Truck', pareado: true, caixa_aberto: true }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ versao_contrato: 1, linhas: [], total: '38.00' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 201,
        json: async () => ({
          versao_contrato: 1,
          comanda_id: 1,
          numero: 'T-001',
          total: '38.00',
          impressao: { sucesso: true, enfileirado: false, mensagem: null },
        }),
      }) as unknown as typeof fetch;

    const s = await saude(CONEXAO.url);
    expect(s.caixa_aberto).toBe(true);

    const p = await previa(CONEXAO, [{ produto_id: 1, quantidade: 2, observacao: null }]);
    expect(p.total).toBe('38.00');

    const c = await criarPedido(CONEXAO, '00000000-0000-4000-8000-000000000001', [
      { produto_id: 1, quantidade: 2, observacao: null },
    ]);
    expect(c.numero).toBe('T-001');
  });
});

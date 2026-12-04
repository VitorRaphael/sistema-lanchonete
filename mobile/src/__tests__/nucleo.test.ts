/**
 * A conversa com o Núcleo — V2 Fase 2.
 *
 * O que se tranca aqui é o comportamento do app diante de cada resposta que o
 * contrato prevê. A tabela de erros do contrato existe para o app "decidir
 * comportamento sem ler português"; estes testes são a prova de que ele decide
 * mesmo, e de que nenhuma resposta ruim vira exceção solta na mão do garçom no
 * meio do salão.
 */

import { VERSAO_CONTRATO } from '../contrato';
import {
  FalhaDoNucleo,
  cancelarItem,
  cancelarPedido,
  cardapio,
  comanda,
  comandasDoTotem,
  contaParaPagamento,
  enviarPedido,
  fecharConta,
  funcionariosDoConsumo,
  registrarPagamento,
  mesas,
  saude,
} from '../nucleo';

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'abc123' };

function responder(status: number, corpo: unknown) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => corpo,
  } as Response);
}

/** Substitui o `fetch` global e guarda com que argumentos ele foi chamado.
 *
 * O tipo da tupla é declarado à mão porque `jest.fn` infere `[]` a partir de
 * uma função sem parâmetros — e aí ler `mock.calls[0][1]` não compila. */
function fingirFetch(resposta: () => Promise<Response>) {
  const espiao = jest.fn<Promise<Response>, [string, RequestInit]>(resposta);
  (globalThis as { fetch: unknown }).fetch = espiao;
  return espiao;
}

afterEach(() => {
  jest.restoreAllMocks();
});

describe('o token vai em toda chamada protegida', () => {
  it('manda o header do contrato', async () => {
    const espiao = fingirFetch(() =>
      responder(200, { versao_contrato: VERSAO_CONTRATO, mesas: [] }),
    );

    await mesas(CONEXAO);

    const [, opcoes] = espiao.mock.calls[0];
    expect(opcoes.headers).toMatchObject({
      'X-Token-Atendente': 'abc123',
    });
  });

  it('não manda token no `saude`, que é a rota aberta', async () => {
    const espiao = fingirFetch(() =>
      responder(200, { versao_contrato: VERSAO_CONTRATO, loja: 'Food Truck', pareado: true }),
    );

    await saude(CONEXAO.url);

    const [, opcoes] = espiao.mock.calls[0];
    expect(opcoes.headers).not.toHaveProperty('X-Token-Atendente');
  });
});

describe('tradução dos erros do contrato', () => {
  const casos: [number, string, string][] = [
    [401, 'Este aparelho não está pareado com o caixa.', 'TOKEN'],
    [401, 'Senha inválida.', 'SENHA'],
    [403, 'Acesso negado.', 'REGRA'],
    [404, 'Mesa não encontrada.', 'SUMIU'],
    [409, 'Não há caixa aberto.', 'REGRA'],
    [422, 'corpo malformado', 'INESPERADO'],
    [500, 'erro inesperado', 'INESPERADO'],
  ];

  it.each(casos)('status %s vira código %s', async (status, mensagem, codigo) => {
    fingirFetch(() => responder(status, { erro: 'x', mensagem, codigo: 'AlgumaCoisaError' }));

    await expect(cardapio(CONEXAO)).rejects.toMatchObject({ codigo });
  });

  it('separa "não pareado" de "senha errada", que são 401 para o mesmo app', async () => {
    // São dois problemas diferentes para quem está no salão: um manda ler o QR
    // de novo, o outro manda pedir a senha nova ao dono.
    fingirFetch(() => responder(401, { erro: 'x', mensagem: 'Senha inválida.', codigo: 'NaoAutorizadoError' }));

    await expect(
      enviarPedido(CONEXAO, { mesa_id: 1, itens: [{ produto_id: 1, quantidade: 1 }] }),
    ).rejects.toMatchObject({ codigo: 'SENHA' });
  });

  it('erro sem corpo legível ainda vira falha tratada', async () => {
    // Resposta vazia, HTML de proxy, conexão cortada no meio do JSON: nada
    // disso pode virar exceção de parse dentro de uma tela.
    fingirFetch(() =>
      Promise.resolve({
        ok: false,
        status: 500,
        json: async () => {
          throw new Error('não é JSON');
        },
      } as unknown as Response),
    );

    await expect(mesas(CONEXAO)).rejects.toBeInstanceOf(FalhaDoNucleo);
  });
});

describe('a rede que não responde', () => {
  it('vira SEM_REDE, com frase que diz o que conferir', async () => {
    fingirFetch(() => Promise.reject(new TypeError('Network request failed')));

    await expect(mesas(CONEXAO)).rejects.toMatchObject({ codigo: 'SEM_REDE' });
  });
});

describe('a versão do contrato', () => {
  it('contrato mais novo que o app vira APP_VELHO', async () => {
    // O PDV foi atualizado e o celular não: melhor dizer "atualize" do que
    // quebrar de um jeito que ninguém entende no meio do atendimento.
    fingirFetch(() => responder(200, { versao_contrato: VERSAO_CONTRATO + 1, mesas: [] }));

    await expect(mesas(CONEXAO)).rejects.toMatchObject({ codigo: 'APP_VELHO' });
  });

  it('a versão que o app conhece passa', async () => {
    fingirFetch(() => responder(200, { versao_contrato: VERSAO_CONTRATO, mesas: [] }));

    await expect(mesas(CONEXAO)).resolves.toMatchObject({ mesas: [] });
  });
});

describe('o envio do pedido', () => {
  it('manda o corpo do contrato como JSON', async () => {
    const espiao = fingirFetch(() =>
      responder(201, {
        versao_contrato: VERSAO_CONTRATO,
        comanda_id: 41,
        origem: 'MESA',
        itens_lancados: 1,
        total: '38.00',
        impressao: { sucesso: true, enfileirado: false, mensagem: null },
      }),
    );

    const aceito = await enviarPedido(CONEXAO, {
      mesa_id: 12,
      itens: [{ produto_id: 88, quantidade: 2, observacao: 'sem cebola' }],
    });

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/pedidos');
    expect(opcoes.method).toBe('POST');
    expect(JSON.parse(opcoes.body as string)).toEqual({
      mesa_id: 12,
      itens: [{ produto_id: 88, quantidade: 2, observacao: 'sem cebola' }],
    });
    // O total chega pronto, como texto: o app nunca recalcula isso.
    expect(aceito.total).toBe('38.00');
  });

  it('falha de impressão NÃO é erro: o 201 passa com o aviso dentro', async () => {
    // A regra 2 do contrato. Se isto virar exceção, a tela mostra vermelho e o
    // garçom reenvia — duplicando a comanda de um cliente de verdade.
    fingirFetch(() =>
      responder(201, {
        versao_contrato: VERSAO_CONTRATO,
        comanda_id: 41,
        origem: 'MESA',
        itens_lancados: 1,
        total: '38.00',
        impressao: { sucesso: false, enfileirado: true, mensagem: 'Impressora sem papel' },
      }),
    );

    const aceito = await enviarPedido(CONEXAO, {
      mesa_id: 12,
      itens: [{ produto_id: 88, quantidade: 1 }],
    });

    expect(aceito.impressao.sucesso).toBe(false);
    expect(aceito.impressao.enfileirado).toBe(true);
  });
});

describe('conta e cancelamento (2026-11-03)', () => {
  const CANCELAMENTO = { motivo: 'Cliente desistiu', senha: '123456' };
  const ACEITO = {
    versao_contrato: VERSAO_CONTRATO,
    comanda_id: 41,
    total: '0.00',
    impressao: { sucesso: true, enfileirado: false, mensagem: null },
  };

  it('lê a conta pela rota certa, com o token', async () => {
    const espiao = fingirFetch(() =>
      responder(200, {
        versao_contrato: VERSAO_CONTRATO,
        comanda_id: 41,
        status: 'ABERTA',
        mesa_numero: 12,
        itens: [],
        total: '0.00',
      }),
    );

    await comanda(CONEXAO, 41);

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/comandas/41');
    expect(opcoes.headers).toHaveProperty('X-Token-Atendente', 'abc123');
  });

  it('cancela um item mandando motivo e senha no corpo', async () => {
    const espiao = fingirFetch(() => responder(200, ACEITO));

    await cancelarItem(CONEXAO, 41, 305, CANCELAMENTO);

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/comandas/41/itens/305/cancelar');
    expect(opcoes.method).toBe('POST');
    expect(JSON.parse(opcoes.body as string)).toEqual(CANCELAMENTO);
  });

  it('cancela a conta inteira pela rota da conta', async () => {
    const espiao = fingirFetch(() => responder(200, ACEITO));

    await cancelarPedido(CONEXAO, 41, CANCELAMENTO);

    expect(espiao.mock.calls[0][0]).toBe('http://192.168.0.12:8000/api/v1/comandas/41/cancelar');
  });

  it('senha errada vira SENHA, e não TOKEN: o aparelho continua pareado', async () => {
    fingirFetch(() =>
      responder(401, { erro: 'x', mensagem: 'Senha inválida.', codigo: 'NaoAutorizadoError' }),
    );

    await expect(cancelarItem(CONEXAO, 41, 305, CANCELAMENTO)).rejects.toMatchObject({
      codigo: 'SENHA',
    });
  });

  it('item que sumiu vira SUMIU, e motivo vazio (409) vira REGRA', async () => {
    fingirFetch(() => responder(404, { erro: 'x', mensagem: 'Item não encontrado.', codigo: 'R' }));
    await expect(cancelarItem(CONEXAO, 41, 1, CANCELAMENTO)).rejects.toMatchObject({
      codigo: 'SUMIU',
    });

    fingirFetch(() => responder(409, { erro: 'x', mensagem: 'Informe o motivo.', codigo: 'R' }));
    await expect(cancelarItem(CONEXAO, 41, 1, CANCELAMENTO)).rejects.toMatchObject({
      codigo: 'REGRA',
    });
  });
});

describe('fechar conta e receber pagamento (2026-11-07)', () => {
  it('"fechar conta" é um POST sem corpo na rota da conta, com o token', async () => {
    const espiao = fingirFetch(() =>
      responder(200, { versao_contrato: VERSAO_CONTRATO, comanda_id: 41, impressao: null }),
    );

    await fecharConta(CONEXAO, 41);

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/comandas/41/fechar-conta');
    expect(opcoes.method).toBe('POST');
    expect(opcoes.body).toBeUndefined();
    expect(opcoes.headers).toHaveProperty('X-Token-Atendente', 'abc123');
  });

  it('lê a conta do pagamento e a lista de funcionários pelas rotas certas', async () => {
    const espiao = fingirFetch(() => responder(200, { versao_contrato: VERSAO_CONTRATO }));

    await contaParaPagamento(CONEXAO, 41);
    await funcionariosDoConsumo(CONEXAO);

    expect(espiao.mock.calls[0][0]).toBe('http://192.168.0.12:8000/api/v1/comandas/41/pagamento');
    expect(espiao.mock.calls[1][0]).toBe('http://192.168.0.12:8000/api/v1/funcionarios');
  });

  it('o pagamento vai como veio: valor em TEXTO, forma e assinatura no corpo', async () => {
    const espiao = fingirFetch(() => responder(201, { versao_contrato: VERSAO_CONTRATO, comanda_fechada: true }));

    await registrarPagamento(CONEXAO, 41, {
      forma: 'CONSUMO_INTERNO',
      valor: '44,00',
      funcionario_id: 3,
      assinatura: '{"v":1}',
    });

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/comandas/41/pagamentos');
    expect(opcoes.method).toBe('POST');
    expect(JSON.parse(opcoes.body as string)).toEqual({
      forma: 'CONSUMO_INTERNO',
      valor: '44,00',
      funcionario_id: 3,
      assinatura: '{"v":1}',
    });
  });

  it('pagamento antes de fechar a conta (409) vira REGRA com a frase do Núcleo', async () => {
    fingirFetch(() =>
      responder(409, { erro: 'x', mensagem: 'Feche para conferência antes de receber.', codigo: 'RegraDeNegocioError' }),
    );

    await expect(registrarPagamento(CONEXAO, 41, { forma: 'PIX', valor: '10' })).rejects.toMatchObject({
      codigo: 'REGRA',
      message: 'Feche para conferência antes de receber.',
    });
  });
});

describe('pedidos do totem aguardando pagamento (B2.3, temporário)', () => {
  it('lê a lista pela rota do contrato, com o token do atendente, e devolve como veio', async () => {
    const corpo = {
      versao_contrato: VERSAO_CONTRATO,
      comandas: [
        {
          id: 412,
          numero: 'T-017',
          nome_cliente: 'Vitor',
          total: '38.00',
          aberta_em: '2026-11-22T19:03:12.345678',
          quantidade_itens: 3,
        },
      ],
    };
    const espiao = fingirFetch(() => responder(200, corpo));

    const lida = await comandasDoTotem(CONEXAO);

    const [url, opcoes] = espiao.mock.calls[0];
    expect(url).toBe('http://192.168.0.12:8000/api/v1/totem/comandas');
    expect(opcoes.method).toBe('GET');
    expect(opcoes.headers).toHaveProperty('X-Token-Atendente', 'abc123');
    // Dinheiro chega e sai como texto: o app não soma nem converte.
    expect(lida).toEqual(corpo);
  });

  it('token de totem (403) vira REGRA com a frase do Núcleo', async () => {
    fingirFetch(() =>
      responder(403, { erro: 'x', mensagem: 'Este aparelho não tem permissão para esta operação.', codigo: 'AcessoNegadoError' }),
    );

    await expect(comandasDoTotem(CONEXAO)).rejects.toMatchObject({ codigo: 'REGRA' });
  });
});

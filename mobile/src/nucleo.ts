/**
 * A conversa com o Núcleo. É o único arquivo do app que faz HTTP.
 *
 * Três coisas moram aqui porque nenhuma tela deveria repetí-las:
 *
 * **1. Toda falha vira `FalhaDoNucleo`, com um `codigo`.** As telas decidem o
 * que mostrar pelo código (`TOKEN`, `SEM_REDE`, `APP_VELHO`, …) e não lendo
 * português — é a razão de o contrato mandar `codigo` no corpo do erro. Uma
 * exceção solta do `fetch` no meio de uma tela viraria a tela branca do React
 * Native na mão do garçom, no meio do salão.
 *
 * **2. A versão do contrato é conferida em toda resposta.** Se o PDV for
 * atualizado e o celular não, o app diz "atualize o aplicativo" em vez de
 * quebrar de um jeito que ninguém entende no meio do atendimento.
 *
 * **3. Existe teto de espera.** O `fetch` do React Native espera para sempre;
 * num Wi-Fi que caiu, isso é um botão girando sem fim. Com `AbortController`,
 * vira "o caixa não respondeu" em alguns segundos.
 */

import {
  Cancelamento,
  CancelamentoAceito,
  Cardapio,
  ComandaDetalhada,
  ComandasDoTotem,
  ContaFechada,
  ContaParaPagamento,
  FotosDoCardapio,
  FuncionariosDoConsumo,
  ErroDoNucleo,
  HEADER_DO_TOKEN,
  Mesas,
  Pagamento,
  PagamentoAceito,
  Pedido,
  PedidoAceito,
  PedidoTotem,
  PedidoTotemAceito,
  PreviaTotem,
  RespostaOfertaTotem,
  Saude,
  VERSAO_CONTRATO,
  VitrineTotem,
} from './contrato';

/** Curto de propósito: o Núcleo está na mesma sala, na mesma Wi-Fi. */
const SEGUNDOS_ATE_DESISTIR = 8;

/** Mais folga só para o pedido: ele grava a venda e conversa com a impressora. */
const SEGUNDOS_ATE_DESISTIR_NO_PEDIDO = 20;

export type CodigoDeFalha =
  /** 401: o aparelho não está pareado, ou o dono gerou um QR novo. */
  | 'TOKEN'
  /** 401 ao cancelar: a senha digitada não confere. */
  | 'SENHA'
  /** 409: regra de negócio do Núcleo (sem caixa aberto, comanda fechada…). */
  | 'REGRA'
  /** 404: mesa, comanda ou produto que não existe mais. */
  | 'SUMIU'
  /** O PDV fala um contrato mais novo do que este app conhece. */
  | 'APP_VELHO'
  /** Não chegou lá: Wi-Fi caiu, PDV fechado, endereço errado. */
  | 'SEM_REDE'
  /** Qualquer outra coisa. */
  | 'INESPERADO';

export class FalhaDoNucleo extends Error {
  readonly codigo: CodigoDeFalha;
  /** O `codigo` do corpo do erro, quando houve corpo. Útil no log, não na tela. */
  readonly codigoDoNucleo?: string;

  constructor(codigo: CodigoDeFalha, mensagem: string, codigoDoNucleo?: string) {
    super(mensagem);
    this.name = 'FalhaDoNucleo';
    this.codigo = codigo;
    this.codigoDoNucleo = codigoDoNucleo;
  }
}

export type Conexao = {
  /** `http://192.168.0.12:8000`, como veio no QR. */
  url: string;
  token: string;
};

async function chamar<T>(
  url: string,
  opcoes: { metodo?: 'GET' | 'POST'; token?: string; corpo?: unknown; segundos?: number } = {},
): Promise<T> {
  const { metodo = 'GET', token, corpo, segundos = SEGUNDOS_ATE_DESISTIR } = opcoes;

  const desistir = new AbortController();
  const relogio = setTimeout(() => desistir.abort(), segundos * 1000);

  let resposta: Response;
  try {
    resposta = await fetch(url, {
      method: metodo,
      signal: desistir.signal,
      headers: {
        ...(token ? { [HEADER_DO_TOKEN]: token } : {}),
        ...(corpo ? { 'Content-Type': 'application/json' } : {}),
      },
      body: corpo ? JSON.stringify(corpo) : undefined,
    });
  } catch {
    // `fetch` só rejeita quando não houve resposta: DNS, rota, Wi-Fi, timeout.
    // Resposta com status de erro NÃO cai aqui — cai na tradução abaixo.
    throw new FalhaDoNucleo(
      'SEM_REDE',
      'Não foi possível falar com o caixa. Confira se o PDV está aberto e se o celular está na Wi-Fi da loja.',
    );
  } finally {
    clearTimeout(relogio);
  }

  if (!resposta.ok) {
    throw await traduzirErro(resposta);
  }

  if (resposta.status === 204) {
    return undefined as T;
  }

  const dados = (await resposta.json()) as T & { versao_contrato?: number };
  conferirVersao(dados.versao_contrato);
  return dados;
}

async function traduzirErro(resposta: Response): Promise<FalhaDoNucleo> {
  // O corpo pode não vir (proxy no meio, resposta vazia): a tradução não pode
  // depender dele, senão um erro de rede viraria um erro de JSON.
  let corpo: Partial<ErroDoNucleo> = {};
  try {
    corpo = (await resposta.json()) as ErroDoNucleo;
  } catch {
    corpo = {};
  }
  const mensagem = corpo.mensagem ?? 'O caixa recusou a operação.';

  switch (resposta.status) {
    case 401:
      // Os dois 401 do contrato são coisas diferentes para quem está no salão:
      // token é "este celular não está mais pareado, leia o QR de novo", senha
      // é "a senha da loja mudou, peça a nova". O Núcleo distingue os dois pela
      // mensagem do PIN; o código da exceção é o mesmo nos dois casos.
      return new FalhaDoNucleo(
        corpo.mensagem?.toLowerCase().includes('senha') ? 'SENHA' : 'TOKEN',
        mensagem,
        corpo.codigo,
      );
    case 403:
      return new FalhaDoNucleo('REGRA', mensagem, corpo.codigo);
    case 404:
      return new FalhaDoNucleo('SUMIU', mensagem, corpo.codigo);
    case 409:
      return new FalhaDoNucleo('REGRA', mensagem, corpo.codigo);
    case 422:
      // Corpo malformado é bug DESTE app, não erro do garçom. A frase evita que
      // ele fique tentando de novo achando que fez algo errado.
      return new FalhaDoNucleo(
        'INESPERADO',
        'O aplicativo mandou o pedido num formato que o caixa não entendeu.',
        corpo.codigo,
      );
    default:
      return new FalhaDoNucleo('INESPERADO', mensagem, corpo.codigo);
  }
}

function conferirVersao(versao: number | undefined): void {
  if (versao !== undefined && versao > VERSAO_CONTRATO) {
    throw new FalhaDoNucleo(
      'APP_VELHO',
      'O caixa foi atualizado e este aplicativo ficou para trás. Atualize o aplicativo.',
    );
  }
}

/** Ping. A única rota que não pede token — é como o app descobre se achou o caixa. */
export async function saude(url: string): Promise<Saude> {
  return chamar<Saude>(`${url}/api/v1/saude`);
}

export async function cardapio(conexao: Conexao): Promise<Cardapio> {
  return chamar<Cardapio>(`${conexao.url}/api/v1/cardapio`, { token: conexao.token });
}

/** As fotos que o dono já cadastrou no PDV. Enfeite: quem chama trata a falha como "sem foto". */
export async function fotosDoCardapio(conexao: Conexao): Promise<FotosDoCardapio> {
  return chamar<FotosDoCardapio>(`${conexao.url}/api/v1/cardapio/fotos`, { token: conexao.token, segundos: 30 });
}

export async function mesas(conexao: Conexao): Promise<Mesas> {
  return chamar<Mesas>(`${conexao.url}/api/v1/mesas`, { token: conexao.token });
}

/**
 * Lança o pedido. **Quem chama tem que impedir o segundo toque no botão.**
 *
 * O contrato v1 não tem idempotência por chave de requisição: dois envios são
 * dois pedidos, e o cliente recebe a comanda duplicada. Enquanto esta promessa
 * não resolve, o botão fica desligado — é a trava combinada no contrato.
 */
export async function enviarPedido(conexao: Conexao, pedido: Pedido): Promise<PedidoAceito> {
  return chamar<PedidoAceito>(`${conexao.url}/api/v1/pedidos`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: pedido,
    segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
  });
}

/** A conta como está agora: os itens (com `id`) que o garçom pode cancelar. */
export async function comanda(conexao: Conexao, comandaId: number): Promise<ComandaDetalhada> {
  return chamar<ComandaDetalhada>(`${conexao.url}/api/v1/comandas/${comandaId}`, {
    token: conexao.token,
  });
}

/**
 * Cancela UM item. É a única chamada do atendente que leva senha, e o motivo é
 * obrigatório. **Quem chama tem que impedir o segundo toque**: depois do
 * primeiro envio o item já está cancelado e o segundo vira 409.
 */
export async function cancelarItem(
  conexao: Conexao,
  comandaId: number,
  itemId: number,
  cancelamento: Cancelamento,
): Promise<CancelamentoAceito> {
  return chamar<CancelamentoAceito>(
    `${conexao.url}/api/v1/comandas/${comandaId}/itens/${itemId}/cancelar`,
    {
      metodo: 'POST',
      token: conexao.token,
      corpo: cancelamento,
      segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
    },
  );
}

/** Cancela a conta inteira. Mesmas regras de `cancelarItem`. */
export async function cancelarPedido(
  conexao: Conexao,
  comandaId: number,
  cancelamento: Cancelamento,
): Promise<CancelamentoAceito> {
  return chamar<CancelamentoAceito>(`${conexao.url}/api/v1/comandas/${comandaId}/cancelar`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: cancelamento,
    segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
  });
}

/** A tela "Receber pagamento": itens, total, o que já foi pago e o que falta. */
export async function contaParaPagamento(
  conexao: Conexao,
  comandaId: number,
): Promise<ContaParaPagamento> {
  return chamar<ContaParaPagamento>(`${conexao.url}/api/v1/comandas/${comandaId}/pagamento`, {
    token: conexao.token,
  });
}

/**
 * "Fechar conta": o Núcleo imprime a pré-conta e a conta continua aberta (não
 * há mais o estado "em conferência"). Não leva senha. **Quem chama tem que
 * impedir o segundo toque** — cada chamada imprime uma pré-conta, e o botão
 * girando é o que diz ao garçom que está em curso.
 */
export async function fecharConta(conexao: Conexao, comandaId: number): Promise<ContaFechada> {
  return chamar<ContaFechada>(`${conexao.url}/api/v1/comandas/${comandaId}/fechar-conta`, {
    metodo: 'POST',
    token: conexao.token,
    segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
  });
}

/** Quem pode consumir na conta (funcionários ativos). */
export async function funcionariosDoConsumo(conexao: Conexao): Promise<FuncionariosDoConsumo> {
  return chamar<FuncionariosDoConsumo>(`${conexao.url}/api/v1/funcionarios`, {
    token: conexao.token,
  });
}

/**
 * Registra um recebimento. Quitando a conta o Núcleo fecha a mesa e imprime o
 * recibo. **Quem chama tem que impedir o segundo toque**: sem idempotência por
 * chave, dois envios são dois pagamentos.
 */
export async function registrarPagamento(
  conexao: Conexao,
  comandaId: number,
  pagamento: Pagamento,
): Promise<PagamentoAceito> {
  return chamar<PagamentoAceito>(`${conexao.url}/api/v1/comandas/${comandaId}/pagamentos`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: pagamento,
    segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
  });
}

/**
 * Os pedidos do totem que esperam pagamento, para o garçom cobrar pelo
 * celular. **Temporário** (B2.3), até o totem ter API de pagamento própria. Só
 * leitura e só do atendente: o pagamento segue por `fecharConta` e
 * `registrarPagamento`, como na mesa.
 */
export async function comandasDoTotem(conexao: Conexao): Promise<ComandasDoTotem> {
  return chamar<ComandasDoTotem>(`${conexao.url}/api/v1/totem/comandas`, { token: conexao.token });
}

/**
 * A vitrine do totem. `null` = Núcleo anterior à vitrine (404): o totem volta
 * ao cardápio por categorias, sem oferecer adicional nem combo.
 */
export async function vitrineTotem(conexao: Conexao): Promise<VitrineTotem | null> {
  try {
    return await chamar<VitrineTotem>(`${conexao.url}/api/v1/totem/vitrine`, { token: conexao.token });
  } catch (falha) {
    if (falha instanceof FalhaDoNucleo && falha.codigo === 'SUMIU') return null;
    throw falha;
  }
}

/**
 * A foto de um produto para o `<Image>`, com o token no cabeçalho. A versão vai
 * na URL: foto nova no PDV = URL nova, e o cache de imagens do Android baixa
 * de novo; a mesma versão sai do cache, sem tráfego na Wi-Fi da loja.
 */
export function fonteDaFotoTotem(conexao: Conexao, produtoId: number, versao: string) {
  return {
    uri: `${conexao.url}/api/v1/totem/fotos/${produtoId}?v=${encodeURIComponent(versao)}`,
    headers: { [HEADER_DO_TOKEN]: conexao.token },
  };
}

export async function previaTotem(
  conexao: Conexao,
  itens: PedidoTotem['itens'],
): Promise<PreviaTotem> {
  return chamar<PreviaTotem>(`${conexao.url}/api/v1/totem/previa`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: { itens },
  });
}

/** A oferta do Finalizar para esta sacola. Não grava nada. */
export async function ofertaTotem(
  conexao: Conexao,
  itens: PedidoTotem['itens'],
): Promise<RespostaOfertaTotem> {
  return chamar<RespostaOfertaTotem>(`${conexao.url}/api/v1/totem/sugestoes`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: { itens },
  });
}

export async function criarPedidoTotem(
  conexao: Conexao,
  pedido: PedidoTotem,
): Promise<PedidoTotemAceito> {
  return chamar<PedidoTotemAceito>(`${conexao.url}/api/v1/totem/pedidos`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: pedido,
    segundos: SEGUNDOS_ATE_DESISTIR_NO_PEDIDO,
  });
}

export async function sairTotem(conexao: Conexao, senha: string): Promise<void> {
  return chamar<void>(`${conexao.url}/api/v1/totem/sair`, {
    metodo: 'POST',
    token: conexao.token,
    corpo: { senha },
  });
}

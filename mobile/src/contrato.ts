/**
 * O contrato v1 em TypeScript — o espelho de `docs/mobile/contrato-da-api.md`.
 *
 * Este arquivo não tem lógica de propósito: é só a forma do que o Núcleo
 * manda e do que ele aceita. Quando o contrato mudar, é aqui que o TypeScript
 * avisa quem mais precisa mudar.
 *
 * A regra 1 do contrato está escrita nos tipos: **todo dinheiro é `string`**.
 * Não é preguiça nem descuido — `number` em JavaScript é ponto flutuante, e
 * 0.1 + 0.2 dá 0.30000000000000004. O app exibe o que recebeu e nunca
 * multiplica, soma ou arredonda: quem faz conta é o Núcleo, em `Decimal`.
 */

/** A versão que ESTE app sabe falar. Número maior vindo do Núcleo = app velho. */
export const VERSAO_CONTRATO = 1;

/** O header do pareamento, em toda chamada protegida. */
export const HEADER_DO_TOKEN = 'X-Token-Atendente';

export type Saude = {
  versao_contrato: number;
  loja: string;
  /** `false` = este PDV não tem token nenhum: procure o QR, não é erro de senha. */
  pareado: boolean;
  caixa_aberto?: boolean;
};

export type SubcategoriaDoCardapio = {
  id: number;
  nome: string;
};

export type CategoriaDoCardapio = {
  id: number;
  nome: string;
  subcategorias: SubcategoriaDoCardapio[];
};

export type ProdutoDoCardapio = {
  id: number;
  nome: string;
  /** Dinheiro. String, sempre. Ver o cabeçalho. */
  preco: string;
  descricao: string | null;
  categoria_id: number;
  subcategoria_id: number | null;
  is_combo: boolean;
};

export type Cardapio = {
  versao_contrato: number;
  categorias: CategoriaDoCardapio[];
  produtos: ProdutoDoCardapio[];
};

/** `GET /api/v1/cardapio/fotos`: id do produto (texto) → JPEG 120x120 em base64. */
export type FotosDoCardapio = {
  versao_contrato: number;
  fotos: Record<string, string>;
};

export type StatusDaMesa = 'LIVRE' | 'OCUPADA' | string;

export type MesaDoSalao = {
  id: number;
  numero: number;
  status: StatusDaMesa;
  /** O que se devolve em `POST /pedidos` para acrescentar na conta que já está lá. */
  comanda_id: number | null;
  total: string;
};

export type Mesas = {
  versao_contrato: number;
  mesas: MesaDoSalao[];
};

export type AdicionalDoItem = {
  produto_id: number;
  /** Por unidade do item: 2x X-Tudo com 1 Bacon = 2 Bacons cobrados. */
  quantidade: number;
};

export type ItemDoPedido = {
  produto_id: number;
  quantidade: number;
  observacao?: string | null;
  /** Só o totem manda (contrato do totem §Vitrine e adicionais). */
  adicionais?: AdicionalDoItem[];
};

/** Limites de `ItemDoPedido` no Núcleo (acima deles, 422): o app não deixa passar. */
export const QUANTIDADE_MAXIMA_POR_ITEM = 99;
export const OBSERVACAO_MAXIMA = 200;

export type Pedido = {
  /** Mesa OU comanda, nunca as duas e nunca nenhuma — o Núcleo recusa com 409. */
  mesa_id?: number | null;
  comanda_id?: number | null;
  funcionario_id?: number | null;
  /** Chave UUID de idempotência: o mesmo valor devolve o pedido já gravado. */
  chave?: string;
  itens: ItemDoPedido[];
};

export type ResultadoDaImpressao = {
  sucesso: boolean;
  /** `true` = o cupom ficou guardado na fila e o PDV reimprime. */
  enfileirado: boolean;
  mensagem: string | null;
};

export type PedidoAceito = {
  versao_contrato: number;
  comanda_id: number;
  origem: 'MESA' | 'BALCAO';
  itens_lancados: number;
  total: string;
  impressao: ResultadoDaImpressao;
};

/** Uma linha da conta. `enviado`: a cozinha já recebeu — o cancelamento gera cupom lá. */
export type ItemDaComanda = {
  id: number;
  /** Casa com a foto do cardápio (`FotosDoCardapio.fotos`). */
  produto_id: number;
  produto: string;
  quantidade: number;
  observacao: string | null;
  enviado: boolean;
  /** Preço × quantidade, calculado no Núcleo. */
  subtotal: string;
};

export type ComandaDetalhada = {
  versao_contrato: number;
  comanda_id: number;
  status: string;
  mesa_numero: number | null;
  itens: ItemDaComanda[];
  total: string;
};

/** Cancelar é a única ação do atendente que pede senha (Login ou Operacional). */
export type Cancelamento = {
  motivo: string;
  senha: string;
};

export type CancelamentoAceito = {
  versao_contrato: number;
  comanda_id: number;
  /** O que sobrou a pagar. */
  total: string;
  impressao: ResultadoDaImpressao;
};

/** Uma linha da tela de pagamento. `valor` é preço × quantidade, do Núcleo. */
export type LinhaDaConta = {
  produto_id: number;
  quantidade: number;
  descricao: string;
  valor: string;
};

/** `GET /comandas/{id}/pagamento`: o instantâneo da tela "Receber pagamento". */
export type ContaParaPagamento = {
  versao_contrato: number;
  comanda_id: number;
  status: string;
  mesa_numero: number | null;
  atendente: string | null;
  itens: LinhaDaConta[];
  total: string;
  total_pago: string;
  /** O que falta. O app nunca subtrai. */
  restante: string;
  /** "Por pessoa" para 1..6 pessoas, nessa ordem (posição 0 = 1 pessoa). Vem do Núcleo. */
  por_pessoa: string[];
};

/** `POST /comandas/{id}/fechar-conta`. `impressao` é `null` se a conta já foi paga ou
 * cancelada, ou se é pedido do totem (que não tem pré-conta). */
export type ContaFechada = ContaParaPagamento & {
  impressao: ResultadoDaImpressao | null;
};

/**
 * Um funcionário ativo (`GET /funcionarios`): quem consome e quem atende.
 * `cargo` é o texto do cadastro ("Garçom", "Caixa"…) ou `null`; opcional porque
 * PDV anterior à B2.2 não o manda.
 */
export type FuncionarioDoConsumo = {
  id: number;
  nome: string;
  cargo?: string | null;
  /** Só na linha do próprio dono, que só o app do dono recebe (2026-11-25): consumo sem assinatura. */
  eh_dono?: boolean;
};

export type FuncionariosDoConsumo = {
  versao_contrato: number;
  funcionarios: FuncionarioDoConsumo[];
};

export type FormaDePagamento = 'DINHEIRO' | 'PIX' | 'DEBITO' | 'CREDITO' | 'CONSUMO_INTERNO';

export type Pagamento = {
  forma: FormaDePagamento;
  /** Texto, como digitado ("44,00" vale). Quem lê é o Núcleo. */
  valor: string;
  /** Só no consumo interno. */
  funcionario_id?: number | null;
  /** O JSON do traço (`{"v":1,"w","h","tracos"}`); só no consumo interno. */
  assinatura?: string | null;
  /** Chave UUID de idempotência: o mesmo valor devolve o pagamento já gravado. */
  chave?: string;
};

export type PagamentoAceito = {
  versao_contrato: number;
  comanda_id: number;
  total_conta: string;
  total_pago: string;
  restante: string;
  /** Só em dinheiro acima do que faltava. */
  troco: string | null;
  /** `true` = quitou: mesa livre, e `impressao` é o recibo. */
  comanda_fechada: boolean;
  impressao: ResultadoDaImpressao | null;
};

/**
 * Um pedido do totem esperando pagamento (`GET /totem/comandas`). **Temporário**
 * (B2.3): existe até o totem ter API de pagamento própria.
 */
export type ComandaDoTotem = {
  id: number;
  /** "T-017", como o totem e a via do cliente mostram. */
  numero: string;
  nome_cliente: string | null;
  /** Dinheiro em texto: o mesmo `total` de `GET /comandas/{id}/pagamento`. */
  total: string;
  /** Hora local da abertura, ISO 8601 sem fuso ("2026-11-22T19:03:12"). */
  aberta_em: string;
  /** Unidades dos itens não cancelados, contadas no Núcleo. */
  quantidade_itens: number;
};

/** Os pedidos do totem ainda não quitados, o mais antigo primeiro. */
export type ComandasDoTotem = {
  versao_contrato: number;
  comandas: ComandaDoTotem[];
};

/** O corpo de erro do contrato. `codigo` é o nome da classe lá no Núcleo. */
export type ErroDoNucleo = {
  erro: string;
  mensagem: string;
  codigo: string;
};

/**
 * O `codigo` do 409 de `POST /pedidos` quando o `funcionario_id` é de alguém
 * desativado ou excluído no PDV (B2.2): o app volta à escolha de quem atende.
 */
export const ATENDENTE_INDISPONIVEL = 'AtendenteIndisponivelError';

export type LinhaDoAdicionalDaPrevia = {
  produto_id: number;
  nome: string;
  /** Já é o total (por unidade × quantidade do item). */
  quantidade: number;
  unitario: string;
  subtotal: string;
};

export type LinhaDaPreviaTotem = {
  produto_id: number;
  nome: string;
  quantidade: number;
  /** Dinheiro em texto vindo do Núcleo. */
  unitario: string;
  /** Dinheiro em texto vindo do Núcleo. */
  subtotal: string;
  observacao: string | null;
  /** Ausente num Núcleo anterior à vitrine. */
  adicionais?: LinhaDoAdicionalDaPrevia[];
};

/** `GET /api/v1/totem/vitrine` — contrato do totem §Vitrine e adicionais. */
export type FiltroDaVitrine = { id: number; nome: string; produto_ids: number[] };

export type SecaoDaVitrine = {
  /** Texto: "outros" ("Mais opções") não tem linha no banco. */
  id: string;
  nome: string;
  filtros: FiltroDaVitrine[];
  produto_ids: number[];
};

export type ComboOferecido = {
  produto_id: number;
  /** Dinheiro em texto, calculado no Núcleo; `null` = sem economia. */
  economia: string | null;
};

export type ProdutoDaVitrine = {
  id: number;
  nome: string;
  preco: string;
  descricao: string | null;
  is_combo: boolean;
  /** Versão da foto (vai na URL da foto); `null` = sem foto. */
  foto: string | null;
  adicionais: number[];
  combos: ComboOferecido[];
  /** O complemento da folha ("Turbine seu Lanche"); ausente num Núcleo da 1ª rodada. */
  complemento_id?: number | null;
};

/**
 * Uma caixa da folha. `ADICIONAIS`: os do próprio produto (`adicionais`), que
 * viram filhos dele; `PRODUTOS`: itens que entram no pedido como linha própria.
 */
export type CaixaDoComplemento = {
  titulo: string;
  tipo: 'ADICIONAIS' | 'PRODUTOS';
  produto_ids: number[];
};

export type ComplementoDaVitrine = { id: number; titulo: string; caixas: CaixaDoComplemento[] };

export type VitrineTotem = {
  versao_contrato: number;
  secoes: SecaoDaVitrine[];
  produtos: ProdutoDaVitrine[];
  sugestoes: { secao_id: string; produto_ids: number[] } | null;
  /** Ausente num Núcleo da 1ª rodada da vitrine. */
  complementos?: ComplementoDaVitrine[];
};

/**
 * A oferta do Finalizar (contrato do totem §Oferta inteligente, 2026-12-01).
 * O Núcleo decide o que oferecer; o app só mostra o título e os produtos.
 */
export type OfertaDoTotem = {
  regra: string;
  titulo: string;
  subtitulo: string;
  produto_ids: number[];
};

export type RespostaOfertaTotem = {
  versao_contrato: number;
  oferta: OfertaDoTotem | null;
};

export type PreviaTotem = {
  versao_contrato: number;
  linhas: LinhaDaPreviaTotem[];
  /** Dinheiro em texto vindo do Núcleo. */
  total: string;
};

export type PedidoTotem = {
  chave: string;
  itens: ItemDoPedido[];
  nome_cliente?: string;
  tipo_consumo?: 'LOCAL' | 'VIAGEM';
};

export type PedidoTotemAceito = {
  versao_contrato: number;
  comanda_id: number;
  numero: string;
  /** Dinheiro em texto vindo do Núcleo. */
  total: string;
  impressao: ResultadoDaImpressao;
};

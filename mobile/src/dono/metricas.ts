/**
 * A leitura dos agregados do dia — V2 Fase 4.
 *
 * O PDV calcula (`src/gestor_comercial/nuvem/metricas.py`) e o app só exibe:
 * todo dinheiro aqui é `string`, do jeito que veio, e NADA neste módulo soma,
 * subtrai ou converte valor para número. Por isso não existe "total da semana"
 * no app — a soma de vários dias teria que ser feita aqui, e a regra proíbe.
 * Quando o dono precisar de semana e mês, o PDV publica esses documentos.
 */

import type { FuncionarioDaEquipe } from './equipe';
import { Firestore, doc, getDoc } from 'firebase/firestore';

import type { ConsumoEmAberto } from './consumo';
import type { PrevisaoDaLoja } from './previsao';

export type SituacaoDoTurno = 'EXATO' | 'FALTA' | 'SOBRA' | 'NAO_CONFERIDO';

/** Uma linha de "Itens vendidos no turno": o que sai na bobina de fechamento do PDV. */
export type ItemVendidoNoTurno = {
  produto: string;
  quantidade: number;
  /** Preço praticado (o mesmo produto a preços diferentes vira duas linhas). */
  valorUnitario: string;
  /** Preço × quantidade, calculado no PDV. */
  valor: string;
};

/** Um turno fechado, já conferido pelo PDV (esperado, contado e diferença prontos). */
export type TurnoConferido = {
  id: number;
  numero: number | null;
  abertoEm: string | null;
  fechadoEm: string | null;
  abertoPor: string | null;
  fechadoPor: string | null;
  valorAbertura: string | null;
  vendasDinheiro: string | null;
  vendasMaquininha: string | null;
  consumoInterno: string | null;
  reforcos: string | null;
  sangrias: string | null;
  despesas: string | null;
  esperadoDinheiro: string | null;
  contadoDinheiro: string | null;
  diferencaDinheiro: string | null;
  esperadoMaquininha: string | null;
  contadoMaquininha: string | null;
  diferencaMaquininha: string | null;
  diferencaTotal: string | null;
  situacao: SituacaoDoTurno;
  comandas: number;
  observacao: string | null;
  /** Tudo o que saiu no turno. Vazio nos turnos que o PDV ainda não republicou. */
  itens: ItemVendidoNoTurno[];
};

/** O resumo do caixa no período; faltas e sobras são positivas e separadas. */
export type ResumoDoCaixa = {
  turnos: number;
  conferidos: number;
  comDiferenca: number;
  faltas: string;
  sobras: string;
};

export type SituacaoDaMetrica = 'MELHOROU' | 'PIOROU' | 'IGUAL' | 'EM_ANDAMENTO' | 'SEM_BASE';

/** Uma métrica comparada com o período anterior — a comparação é do PDV. */
export type MetricaDoConsultor = {
  id: string;
  unidade: 'REAIS' | 'QTD' | 'PCT';
  /** Dinheiro e porcentagem vêm como texto; quantidade como número. */
  atual: string | number | null;
  anterior: string | number | null;
  /** `"+12.5"` / `"-3.0"`, ou `null` sem base. */
  variacaoPct: string | null;
  situacao: SituacaoDaMetrica;
};

export type ConsultorDoPeriodo = {
  veredito: 'BEM' | 'ATENCAO' | 'SEM_BASE';
  melhoraram: number;
  pioraram: number;
  metricas: MetricaDoConsultor[];
};

/** O essencial do período comparável (mesmo dia da semana passada, semana passada, mês passado). */
export type PeriodoAnterior = {
  inicio: string;
  fim: string;
  faturamento: string | null;
  vendasFechadas: number;
  vendasCanceladas: number;
  /** Perda por cancelamento; `null` em documento anterior a 2026-11-01. */
  valorCancelado: string | null;
  ticketMedio: string | null;
  lucroItens: string | null;
};

export type PontoDoPainel = { dia: string; valor: string | number | null; altura: number };
export type SerieDoPainel = {
  unidade: 'REAIS' | 'QTD';
  maximo: string | number | null;
  pontos: PontoDoPainel[];
  anteriores: PontoDoPainel[];
};
export type NomeDaSerie = 'faturamento' | 'itens' | 'lucro';
/** Pontos do gráfico dos 7 dias; a altura (0 a 100) já vem do PDV. */
export type PainelDosDias = {
  geradoEm: string | null;
  series: Record<NomeDaSerie, SerieDoPainel>;
  /** O nome da loja cadastrado no PDV (Configurações); `null` sem cadastro. */
  loja: string | null;
};

export type ClasseDoProduto = 'ESTRELA' | 'PUXA_VENDA' | 'OPORTUNIDADE' | 'REVER' | 'SEM_CUSTO';

/** Um produto no ranking do período. Posição, barra e margem vêm prontas do PDV. */
export type ProdutoDoRanking = {
  produto: string;
  categoria: string | null;
  quantidade: number;
  faturamento: string;
  /** `null` quando nenhum item vendido tinha custo cadastrado. */
  lucro: string | null;
  margemPct: string | null;
  participacaoPct: string | null;
  itensSemCusto: number;
  /** `null` quando há produtos de menos para ter média. */
  classe: ClasseDoProduto | null;
  posFaturamento: number;
  posQuantidade: number;
  posLucro: number | null;
  barraFaturamento: number;
  barraQuantidade: number;
  barraLucro: number;
};

export type CategoriaDoRanking = {
  categoria: string;
  produtos: number;
  quantidade: number;
  faturamento: string;
  lucro: string | null;
  margemPct: string | null;
  participacaoPct: string | null;
  barra: number;
};

export type ClasseDaHora = 'PICO' | 'FORTE' | 'NORMAL' | 'FRACA' | 'SEM_VENDA';
export type ClasseDoDiaDaSemana = 'MELHOR' | 'NORMAL' | 'FRACO';

/** Uma hora do relógio da loja, já classificada pelo PDV. */
export type HoraDoMovimento = {
  hora: string;
  vendas: number;
  faturamento: string;
  participacaoPct: string | null;
  barraFaturamento: number;
  barraVendas: number;
  posFaturamento: number | null;
  classe: ClasseDaHora;
};

/** Um dia da semana (segunda = 0), com a MÉDIA por dia calculada no PDV. */
export type DiaDaSemana = {
  dia: number;
  nome: string;
  dias: number;
  vendas: number;
  faturamento: string;
  faturamentoMedio: string;
  barra: number;
  pos: number;
  classe: ClasseDoDiaDaSemana;
};

export type SeloDoAtendente = 'DESTAQUE_VENDAS' | 'MELHOR_TICKET' | 'CANCELAMENTOS';

/** Um atendente no período, com posição, barra e selos decididos pelo PDV. */
export type AtendenteDoPeriodo = {
  nome: string;
  vendas: number;
  faturamento: string;
  ticketMedio: string | null;
  participacaoPct: string | null;
  barraFaturamento: number;
  barraTicket: number;
  posFaturamento: number;
  posTicket: number | null;
  canceladas: number;
  taxaCancelamentoPct: string | null;
  /** Menos vendas que o mínimo para o ticket médio valer como comparação. */
  poucasVendas: boolean;
  selos: SeloDoAtendente[];
};

export type OperadorDoPeriodo = {
  nome: string;
  vendas: number;
  faturamento: string;
  participacaoPct: string | null;
  barra: number;
  pos: number;
};

export type ConsumoDeFuncionario = {
  nome: string;
  pagamentos: number;
  valor: string;
  participacaoPct: string | null;
  barra: number;
  pos: number;
};

export type PessoasDoPeriodo = {
  atendentes: AtendenteDoPeriodo[];
  operadores: OperadorDoPeriodo[];
  consumo: ConsumoDeFuncionario[];
};

export type DirecaoDaTendencia = 'SUBINDO' | 'ESTAVEL' | 'CAINDO';

export type JanelaDaTendencia = {
  diasTrabalhados: number;
  vendas: number;
  faturamento: string;
  faturamentoPorDia: string | null;
  ticketMedio: string | null;
  taxaCancelamentoPct: string | null;
};

/** A pessoa agora contra ela mesma, no mesmo tempo — a comparação é do PDV. */
export type TendenciaDaPessoa = {
  nome: string;
  diasDeCasa: number;
  /** Tamanho de cada janela (dias); `null` quando ainda não há tempo de casa. */
  janelaDias: number | null;
  situacao: 'COM_BASE' | 'SEM_BASE';
  motivo: 'POUCO_TEMPO' | 'POUCOS_DIAS' | null;
  /** Dias de casa que faltam para ter base (só em `POUCO_TEMPO`). */
  faltamDias: number | null;
  direcao: DirecaoDaTendencia | null;
  atual: JanelaDaTendencia | null;
  anterior: JanelaDaTendencia | null;
  metricas: MetricaDoConsultor[];
};

export type TendenciasDoPeriodo = { geradoEm: string | null; ate: string | null; pessoas: TendenciaDaPessoa[] };

export type ComparacaoComMes = {
  /** `AAAA-MM` */
  mes: string;
  /** Vendas e Ticket: o valor do mês no mesmo recorte de dias. Projeção: o TOTAL do mês fechado. `null` sem venda. */
  valor: string | number | null;
  /** `"+12.5"` / `"-3.0"`; `null` sem base. Calculado pelo PDV. */
  variacaoPct: string | null;
  situacao: SituacaoDaMetrica;
};

export type MetricaDoComparativo = {
  id: 'faturamento' | 'projecao' | 'ticket_medio';
  /** Projeção: o total que o mês deve fechar no ritmo atual; `null` no dia 1 (sem dia completo). */
  atual: string | number | null;
  /** Só na projeção: o ritmo, em R$ por dia, dos dias completos do mês. */
  porDia?: string | number | null;
  anteriores: ComparacaoComMes[];
};

export type ComparativoDoMes = {
  geradoEm: string | null;
  /** `AAAA-MM` do mês corrente e até que dia ele vai. */
  mes: string;
  ateDia: number;
  /** Quantos dias o mês tem e o "X% do mês" (0 a 100), prontos do PDV; `null` em documento antigo. */
  diasDoMes: number | null;
  andamentoPct: number | null;
  metricas: MetricaDoComparativo[];
};


/** Lê o documento `comparativo`; sem mês ou sem a lista de métricas é `null`. */
export function lerComparativo(dados: unknown): ComparativoDoMes | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const mes = texto(t.mes);
  if (mes === null || !Array.isArray(t.metricas)) return null;
  const metricas = lista(t.metricas, (m): MetricaDoComparativo | null => {
    const b = m as Record<string, unknown>;
    if (b.id !== 'faturamento' && b.id !== 'projecao' && b.id !== 'ticket_medio') return null;
    return {
      id: b.id,
      atual: valorDaMetrica(b.atual),
      porDia: valorDaMetrica(b.por_dia),
      anteriores: lista(b.anteriores, (a): ComparacaoComMes | null => {
        const c = a as Record<string, unknown>;
        const anterior = texto(c.mes);
        if (anterior === null) return null;
        const situacao = (SITUACOES_DA_METRICA.includes(c.situacao as string) ? (c.situacao as SituacaoDaMetrica) : null) ?? 'SEM_BASE';
        return { mes: anterior, valor: valorDaMetrica(c.valor), variacaoPct: texto(c.variacao_pct), situacao };
      }),
    };
  });
  return {
    geradoEm: texto(t.gerado_em),
    mes,
    ateDia: inteiro(t.ate_dia),
    diasDoMes: typeof t.dias_do_mes === 'number' && Number.isFinite(t.dias_do_mes) ? t.dias_do_mes : null,
    andamentoPct: typeof t.andamento_pct === 'number' ? barra(t.andamento_pct) : null,
    metricas,
  };
}

export async function lerComparativoDaLoja(
  banco: Firestore,
  restauranteId: string,
): Promise<ComparativoDoMes | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', 'comparativo'));
  return instantaneo.exists() ? lerComparativo(instantaneo.data()) : null;
}

export type Periodo = 'hoje' | 'ontem' | 'semana' | 'mes';

export type EstadoDasMetricas =
  | { nome: 'carregando' }
  | { nome: 'erro'; mensagem: string }
  | {
      nome: 'pronto';
      /** Do mais novo (hoje) ao mais velho; cada um pode não ter documento. */
      dias: { dia: string; metricas: MetricasDoDia | null }[];
      /** A semana e o mês correntes, calculados pelo PDV (o app não soma dias). */
      semana: MetricasDoDia | null;
      mes: MetricasDoDia | null;
      /** Os pontos do gráfico dos 7 dias (`null` enquanto o PDV não publicou). */
      painel: PainelDosDias | null;
      /** O mês até hoje contra os meses anteriores, no mesmo recorte (`null` enquanto o PDV não publicou). */
      comparativo?: ComparativoDoMes | null;
      /** A lista de funcionários, ativos e demitidos (`null` enquanto o PDV não publicou). */
      equipe?: FuncionarioDaEquipe[] | null;
      /** A tendência de cada atendente (`null` enquanto o PDV não publicou). */
      tendencias: TendenciasDoPeriodo | null;
      /** O que cada funcionário deve do consumo (`null` enquanto o PDV não publicou). */
      consumo: ConsumoEmAberto | null;
      /** A previsão e os campeões da aba Desempenho (`metricas/previsao`; `null` enquanto o PDV não publicou). */
      previsao?: PrevisaoDaLoja | null;
      /** Funcionários com um pedido de quitação ainda esperando o PDV. */
      pedidosPendentes: number[];
    };

/** O documento do período escolhido; `null` quando o PDV não publicou. */
export function metricasDoPeriodo(
  estado: Extract<EstadoDasMetricas, { nome: 'pronto' }>,
  periodo: Periodo,
): { rotulo: string | undefined; metricas: MetricasDoDia | null } {
  switch (periodo) {
    case 'hoje':
      return { rotulo: estado.dias[0]?.dia, metricas: estado.dias[0]?.metricas ?? null };
    case 'ontem':
      return { rotulo: estado.dias[1]?.dia, metricas: estado.dias[1]?.metricas ?? null };
    case 'semana':
      return { rotulo: estado.semana?.dia, metricas: estado.semana };
    case 'mes':
      return { rotulo: estado.mes?.dia, metricas: estado.mes };
  }
}

export type MetricasDoDia = {
  /** O dia (`AAAA-MM-DD`) ou, em semana e mês, o primeiro dia do período. */
  dia: string;
  /** Último dia do período; igual a `dia` no documento de um dia. */
  fim: string;
  geradoEm: string | null;
  vendasFechadas: number;
  vendasCanceladas: number;
  /** Dias distintos com venda fechada no período, contados pelo PDV; `null` em documento anterior à Fase D. */
  diasComVenda: number | null;
  /** Vendas fechadas em mesa (balcão fora); 0 em documento anterior a 2026-11-01. */
  mesasAtendidas: number;
  faturamento: string;
  ticketMedio: string | null;
  lucroItens: string;
  itensComCusto: number;
  itensSemCusto: number;
  /** forma → valor (texto). Ordem do PDV. */
  pagamentos: Record<string, string>;
  /** forma → fatia do total recebido (0 a 100), calculada pelo PDV. */
  pagamentosBarra: Record<string, number>;
  /** Soma das vendas canceladas no período; `null` em documento antigo. */
  valorCancelado: string | null;
  /** tipo (SANGRIA, REFORCO, DESPESA, CONSUMO_FUNCIONARIO) → valor (texto). */
  movimentos: Record<string, string>;
  caixa: ResumoDoCaixa;
  /** Só no documento de um DIA; semana e mês trazem apenas o `caixa`. */
  turnos: TurnoConferido[];
  anterior: PeriodoAnterior | null;
  consultor: ConsultorDoPeriodo | null;
  produtos: ProdutoDoRanking[];
  categorias: CategoriaDoRanking[];
  horarios: HoraDoMovimento[];
  diasDaSemana: DiaDaSemana[];
  pessoas: PessoasDoPeriodo;
};

/** `Date` → `AAAA-MM-DD` na hora do aparelho (a loja e o dono usam o mesmo relógio). */
export function diaEmTexto(data: Date): string {
  const mes = String(data.getMonth() + 1).padStart(2, '0');
  const dia = String(data.getDate()).padStart(2, '0');
  return `${data.getFullYear()}-${mes}-${dia}`;
}

/** Os `quantos` últimos dias terminando em `hoje`, do mais novo para o mais velho. */
export function ultimosDias(hoje: Date, quantos: number): string[] {
  const dias: string[] = [];
  for (let i = 0; i < quantos; i += 1) {
    const d = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - i);
    dias.push(diaEmTexto(d));
  }
  return dias;
}

function texto(valor: unknown): string | null {
  return typeof valor === 'string' ? valor : null;
}

function inteiro(valor: unknown): number {
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : 0;
}

/** Lê o documento defensivamente: o que faltar vira ausência, nunca `NaN` na tela. */
export function lerMetricasDoDia(dados: unknown): MetricasDoDia | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const dia = texto(t.dia) ?? texto(t.inicio);
  const faturamento = texto(t.faturamento);
  if (dia === null || faturamento === null) return null;
  const pagamentos = mapaDeTextos(t.pagamentos);
  const movimentos = mapaDeTextos(t.movimentos);
  const caixaBruto = (t.caixa ?? {}) as Record<string, unknown>;
  return {
    dia,
    fim: texto(t.fim) ?? dia,
    geradoEm: texto(t.gerado_em),
    vendasFechadas: inteiro(t.vendas_fechadas),
    vendasCanceladas: inteiro(t.vendas_canceladas),
    diasComVenda: typeof t.dias_com_venda === 'number' && Number.isFinite(t.dias_com_venda) ? t.dias_com_venda : null,
    mesasAtendidas: inteiro(t.mesas_atendidas),
    faturamento,
    ticketMedio: texto(t.ticket_medio),
    lucroItens: texto(t.lucro_itens) ?? '0.00',
    itensComCusto: inteiro(t.itens_com_custo),
    itensSemCusto: inteiro(t.itens_sem_custo),
    pagamentos,
    pagamentosBarra: mapaDeBarras(t.pagamentos_barra),
    valorCancelado: texto(t.valor_cancelado),
    movimentos,
    caixa: {
      turnos: inteiro(caixaBruto.turnos),
      conferidos: inteiro(caixaBruto.conferidos),
      comDiferenca: inteiro(caixaBruto.com_diferenca),
      faltas: texto(caixaBruto.faltas) ?? '0.00',
      sobras: texto(caixaBruto.sobras) ?? '0.00',
    },
    turnos: Array.isArray(t.turnos)
      ? t.turnos.map(lerTurno).filter((x): x is TurnoConferido => x !== null)
      : [],
    anterior: lerAnterior(t.anterior),
    consultor: lerConsultor(t.consultor),
    produtos: lista(t.por_produto, lerProdutoDoRanking),
    categorias: lista(t.por_categoria, lerCategoriaDoRanking),
    horarios: lista(t.horarios, lerHora),
    diasDaSemana: lista(t.dias_da_semana, lerDiaDaSemana),
    pessoas: lerPessoas(t.pessoas),
  };
}

function lista<T>(bruto: unknown, ler: (x: Record<string, unknown>) => T | null): T[] {
  if (!Array.isArray(bruto)) return [];
  return (bruto as unknown[])
    .map((x) => (typeof x === 'object' && x !== null ? ler(x as Record<string, unknown>) : null))
    .filter((x): x is T => x !== null);
}

/** A barra é um inteiro de 0 a 100 que vem de fora: trava para o desenho nunca estourar. */
function barra(valor: unknown): number {
  return Math.min(100, Math.max(0, inteiro(valor)));
}

const CLASSES: readonly string[] = ['ESTRELA', 'PUXA_VENDA', 'OPORTUNIDADE', 'REVER', 'SEM_CUSTO'];

function lerProdutoDoRanking(p: Record<string, unknown>): ProdutoDoRanking | null {
  const produto = texto(p.produto);
  const faturamento = texto(p.faturamento);
  if (produto === null || faturamento === null) return null;
  return {
    produto,
    categoria: texto(p.categoria),
    quantidade: inteiro(p.quantidade),
    faturamento,
    lucro: texto(p.lucro),
    margemPct: texto(p.margem_pct),
    participacaoPct: texto(p.participacao_pct),
    itensSemCusto: inteiro(p.itens_sem_custo),
    // Classe desconhecida vira `null`: o app não rotula o que não reconhece.
    classe: CLASSES.includes(p.classe as string) ? (p.classe as ClasseDoProduto) : null,
    posFaturamento: inteiro(p.pos_faturamento),
    posQuantidade: inteiro(p.pos_quantidade),
    posLucro: typeof p.pos_lucro === 'number' ? p.pos_lucro : null,
    barraFaturamento: barra(p.barra_faturamento),
    barraQuantidade: barra(p.barra_quantidade),
    barraLucro: barra(p.barra_lucro),
  };
}

const SELOS: readonly string[] = ['DESTAQUE_VENDAS', 'MELHOR_TICKET', 'CANCELAMENTOS'];

function lerAtendente(a: Record<string, unknown>): AtendenteDoPeriodo | null {
  const nome = texto(a.nome);
  const faturamento = texto(a.faturamento);
  if (nome === null || faturamento === null) return null;
  return {
    nome,
    vendas: inteiro(a.vendas),
    faturamento,
    ticketMedio: texto(a.ticket_medio),
    participacaoPct: texto(a.participacao_pct),
    barraFaturamento: barra(a.barra_faturamento),
    barraTicket: barra(a.barra_ticket),
    posFaturamento: inteiro(a.pos_faturamento),
    posTicket: typeof a.pos_ticket === 'number' ? a.pos_ticket : null,
    canceladas: inteiro(a.canceladas),
    taxaCancelamentoPct: texto(a.taxa_cancelamento_pct),
    poucasVendas: a.poucas_vendas === true,
    // Selo desconhecido é ignorado: o app não rotula uma pessoa por um valor que não reconhece.
    selos: Array.isArray(a.selos)
      ? (a.selos.filter((x) => SELOS.includes(x as string)) as SeloDoAtendente[])
      : [],
  };
}

function lerOperador(o: Record<string, unknown>): OperadorDoPeriodo | null {
  const nome = texto(o.nome);
  const faturamento = texto(o.faturamento);
  if (nome === null || faturamento === null) return null;
  return {
    nome,
    vendas: inteiro(o.vendas),
    faturamento,
    participacaoPct: texto(o.participacao_pct),
    barra: barra(o.barra),
    pos: inteiro(o.pos),
  };
}

function lerConsumo(c: Record<string, unknown>): ConsumoDeFuncionario | null {
  const nome = texto(c.nome);
  const valor = texto(c.valor);
  if (nome === null || valor === null) return null;
  return {
    nome,
    pagamentos: inteiro(c.pagamentos),
    valor,
    participacaoPct: texto(c.participacao_pct),
    barra: barra(c.barra),
    pos: inteiro(c.pos),
  };
}

function lerPessoas(bruto: unknown): PessoasDoPeriodo {
  const p = (bruto ?? {}) as Record<string, unknown>;
  return {
    atendentes: lista(p.atendentes, lerAtendente),
    operadores: lista(p.operadores, lerOperador),
    consumo: lista(p.consumo, lerConsumo),
  };
}

const CLASSES_DA_HORA: readonly string[] = ['PICO', 'FORTE', 'NORMAL', 'FRACA', 'SEM_VENDA'];
const CLASSES_DO_DIA: readonly string[] = ['MELHOR', 'NORMAL', 'FRACO'];

function lerHora(h: Record<string, unknown>): HoraDoMovimento | null {
  const hora = texto(h.hora);
  const faturamento = texto(h.faturamento);
  if (hora === null || faturamento === null) return null;
  return {
    hora,
    vendas: inteiro(h.vendas),
    faturamento,
    participacaoPct: texto(h.participacao_pct),
    barraFaturamento: barra(h.barra_faturamento),
    barraVendas: barra(h.barra_vendas),
    posFaturamento: typeof h.pos_faturamento === 'number' ? h.pos_faturamento : null,
    // Classe desconhecida é tratada como NORMAL: nem destaque nem alerta inventado.
    classe: CLASSES_DA_HORA.includes(h.classe as string) ? (h.classe as ClasseDaHora) : 'NORMAL',
  };
}

function lerDiaDaSemana(d: Record<string, unknown>): DiaDaSemana | null {
  const nome = texto(d.nome);
  const faturamento = texto(d.faturamento);
  const medio = texto(d.faturamento_medio);
  if (nome === null || faturamento === null || medio === null) return null;
  return {
    dia: inteiro(d.dia),
    nome,
    dias: inteiro(d.dias),
    vendas: inteiro(d.vendas),
    faturamento,
    faturamentoMedio: medio,
    barra: barra(d.barra),
    pos: inteiro(d.pos),
    classe: CLASSES_DO_DIA.includes(d.classe as string) ? (d.classe as ClasseDoDiaDaSemana) : 'NORMAL',
  };
}

function lerCategoriaDoRanking(c: Record<string, unknown>): CategoriaDoRanking | null {
  const categoria = texto(c.categoria);
  const faturamento = texto(c.faturamento);
  if (categoria === null || faturamento === null) return null;
  return {
    categoria,
    produtos: inteiro(c.produtos),
    quantidade: inteiro(c.quantidade),
    faturamento,
    lucro: texto(c.lucro),
    margemPct: texto(c.margem_pct),
    participacaoPct: texto(c.participacao_pct),
    barra: barra(c.barra),
  };
}

function lerAnterior(bruto: unknown): PeriodoAnterior | null {
  const a = (bruto ?? null) as Record<string, unknown> | null;
  if (a === null || typeof a !== 'object') return null;
  const inicio = texto(a.inicio);
  const fim = texto(a.fim);
  if (inicio === null || fim === null) return null;
  return {
    inicio,
    fim,
    faturamento: texto(a.faturamento),
    vendasFechadas: inteiro(a.vendas_fechadas),
    vendasCanceladas: inteiro(a.vendas_canceladas),
    valorCancelado: texto(a.valor_cancelado),
    ticketMedio: texto(a.ticket_medio),
    lucroItens: texto(a.lucro_itens),
  };
}

const SITUACOES_DA_METRICA: readonly string[] = ['MELHOROU', 'PIOROU', 'IGUAL', 'EM_ANDAMENTO', 'SEM_BASE'];
const UNIDADES: readonly string[] = ['REAIS', 'QTD', 'PCT'];

function valorDaMetrica(valor: unknown): string | number | null {
  if (typeof valor === 'string') return valor;
  return typeof valor === 'number' && Number.isFinite(valor) ? valor : null;
}

function lerConsultor(bruto: unknown): ConsultorDoPeriodo | null {
  const c = (bruto ?? null) as Record<string, unknown> | null;
  if (c === null || typeof c !== 'object' || !Array.isArray(c.metricas)) return null;
  const metricas: MetricaDoConsultor[] = [];
  for (const m of c.metricas as Record<string, unknown>[]) {
    if (typeof m?.id !== 'string' || !UNIDADES.includes(m.unidade as string)) continue;
    metricas.push({
      id: m.id,
      unidade: m.unidade as MetricaDoConsultor['unidade'],
      atual: valorDaMetrica(m.atual),
      anterior: valorDaMetrica(m.anterior),
      variacaoPct: texto(m.variacao_pct),
      // Situação desconhecida vira SEM_BASE: o app nunca afirma melhora ou piora
      // por um valor que não reconhece.
      situacao: SITUACOES_DA_METRICA.includes(m.situacao as string)
        ? (m.situacao as SituacaoDaMetrica)
        : 'SEM_BASE',
    });
  }
  const veredito =
    c.veredito === 'BEM' || c.veredito === 'ATENCAO' ? c.veredito : ('SEM_BASE' as const);
  return { veredito, melhoraram: inteiro(c.melhoraram), pioraram: inteiro(c.pioraram), metricas };
}

const SERIES: NomeDaSerie[] = ['faturamento', 'itens', 'lucro'];

function lerPontos(bruto: unknown): PontoDoPainel[] {
  if (!Array.isArray(bruto)) return [];
  const pontos: PontoDoPainel[] = [];
  for (const p of bruto as Record<string, unknown>[]) {
    const dia = texto(p?.dia);
    if (dia === null) continue;
    // A altura é inteira de 0 a 100, mas vem de fora: trava para o desenho nunca estourar.
    const altura = Math.min(100, Math.max(0, inteiro(p.altura)));
    pontos.push({ dia, valor: valorDaMetrica(p.valor), altura });
  }
  return pontos;
}

/** Lê o documento `painel`. Faltando série, o painel inteiro é recusado. */
export function lerPainel(dados: unknown): PainelDosDias | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  const brutas = (t.series ?? {}) as Record<string, Record<string, unknown>>;
  const series = {} as Record<NomeDaSerie, SerieDoPainel>;
  for (const nome of SERIES) {
    const b = brutas[nome];
    if (typeof b !== 'object' || b === null) return null;
    series[nome] = {
      unidade: b.unidade === 'QTD' ? 'QTD' : 'REAIS',
      maximo: valorDaMetrica(b.maximo),
      pontos: lerPontos(b.pontos),
      anteriores: lerPontos(b.anteriores),
    };
  }
  const loja = texto(t.loja);
  return { geradoEm: texto(t.gerado_em), series, loja: loja && loja.trim() !== '' ? loja.trim() : null };
}

function lerJanela(bruto: unknown): JanelaDaTendencia | null {
  const j = (bruto ?? null) as Record<string, unknown> | null;
  if (j === null || typeof j !== 'object') return null;
  return {
    diasTrabalhados: inteiro(j.dias_trabalhados),
    vendas: inteiro(j.vendas),
    faturamento: texto(j.faturamento) ?? '0.00',
    faturamentoPorDia: texto(j.faturamento_por_dia),
    ticketMedio: texto(j.ticket_medio),
    taxaCancelamentoPct: texto(j.taxa_cancelamento_pct),
  };
}

function lerTendencia(p: Record<string, unknown>): TendenciaDaPessoa | null {
  const nome = texto(p.nome);
  if (nome === null) return null;
  const direcao = p.direcao === 'SUBINDO' || p.direcao === 'ESTAVEL' || p.direcao === 'CAINDO' ? p.direcao : null;
  const sobre = lerConsultor({ metricas: p.metricas });
  return {
    nome,
    diasDeCasa: inteiro(p.dias_de_casa),
    janelaDias: typeof p.janela_dias === 'number' ? p.janela_dias : null,
    // Sem a palavra COM_BASE do PDV o app assume que NÃO há base: nunca afirma tendência por conta própria.
    situacao: p.situacao === 'COM_BASE' ? 'COM_BASE' : 'SEM_BASE',
    motivo: p.motivo === 'POUCO_TEMPO' || p.motivo === 'POUCOS_DIAS' ? p.motivo : null,
    faltamDias: typeof p.faltam_dias === 'number' ? p.faltam_dias : null,
    direcao,
    atual: lerJanela(p.atual),
    anterior: lerJanela(p.anterior),
    metricas: sobre?.metricas ?? [],
  };
}

/** Lê o documento `tendencias`; ausente ou sem lista de pessoas é `null`. */
export function lerTendencias(dados: unknown): TendenciasDoPeriodo | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  if (!Array.isArray(t.pessoas)) return null;
  return {
    geradoEm: texto(t.gerado_em),
    ate: texto(t.ate),
    pessoas: lista(t.pessoas, lerTendencia),
  };
}

export async function lerTendenciasDaLoja(
  banco: Firestore,
  restauranteId: string,
): Promise<TendenciasDoPeriodo | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', 'tendencias'));
  return instantaneo.exists() ? lerTendencias(instantaneo.data()) : null;
}

export async function lerPainelDosDias(
  banco: Firestore,
  restauranteId: string,
): Promise<PainelDosDias | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', 'painel'));
  return instantaneo.exists() ? lerPainel(instantaneo.data()) : null;
}

/** O valor de uma métrica do consultor como texto de tela, sem criar número. */
export function mostrarMetrica(m: Pick<MetricaDoConsultor, 'unidade' | 'atual'>): string {
  if (m.atual === null) return '—';
  if (m.unidade === 'REAIS') return formatarReais(String(m.atual));
  if (m.unidade === 'PCT') return `${String(m.atual).replace('.', ',')}%`;
  return String(m.atual);
}

function mapaDeBarras(bruto: unknown): Record<string, number> {
  const mapa: Record<string, number> = {};
  if (typeof bruto === 'object' && bruto !== null) {
    for (const [chave, valor] of Object.entries(bruto)) mapa[chave] = barra(valor);
  }
  return mapa;
}

function mapaDeTextos(bruto: unknown): Record<string, string> {
  const mapa: Record<string, string> = {};
  if (typeof bruto === 'object' && bruto !== null) {
    for (const [chave, valor] of Object.entries(bruto)) {
      if (typeof valor === 'string') mapa[chave] = valor;
    }
  }
  return mapa;
}

const SITUACOES: readonly string[] = ['EXATO', 'FALTA', 'SOBRA', 'NAO_CONFERIDO'];

function lerTurno(dados: unknown): TurnoConferido | null {
  const t = (dados ?? {}) as Record<string, unknown>;
  if (typeof t.id !== 'number') return null;
  // Situação desconhecida vira "não conferido": o app nunca afirma que o caixa
  // bateu (ou não) por um valor que não reconhece.
  const situacao = SITUACOES.includes(t.situacao as string)
    ? (t.situacao as SituacaoDoTurno)
    : 'NAO_CONFERIDO';
  return {
    id: t.id,
    numero: typeof t.numero === 'number' ? t.numero : null,
    abertoEm: texto(t.aberto_em),
    fechadoEm: texto(t.fechado_em),
    abertoPor: texto(t.aberto_por),
    fechadoPor: texto(t.fechado_por),
    valorAbertura: texto(t.valor_abertura),
    vendasDinheiro: texto(t.vendas_dinheiro),
    vendasMaquininha: texto(t.vendas_maquininha),
    consumoInterno: texto(t.consumo_interno),
    reforcos: texto(t.reforcos),
    sangrias: texto(t.sangrias),
    despesas: texto(t.despesas),
    esperadoDinheiro: texto(t.esperado_dinheiro),
    contadoDinheiro: texto(t.contado_dinheiro),
    diferencaDinheiro: texto(t.diferenca_dinheiro),
    esperadoMaquininha: texto(t.esperado_maquininha),
    contadoMaquininha: texto(t.contado_maquininha),
    diferencaMaquininha: texto(t.diferenca_maquininha),
    diferencaTotal: texto(t.diferenca_total),
    situacao,
    comandas: inteiro(t.comandas),
    observacao: texto(t.observacao_fechamento),
    itens: lerItensDoTurno(t.itens),
  };
}

/** Linha malformada é descartada; nunca derruba o turno inteiro. */
function lerItensDoTurno(bruto: unknown): ItemVendidoNoTurno[] {
  if (!Array.isArray(bruto)) return [];
  const itens: ItemVendidoNoTurno[] = [];
  for (const b of bruto) {
    const i = (b ?? {}) as Record<string, unknown>;
    const produto = texto(i.produto);
    const valor = texto(i.valor);
    if (produto === null || valor === null || typeof i.quantidade !== 'number') continue;
    itens.push({ produto, quantidade: i.quantidade, valorUnitario: texto(i.valor_unitario) ?? valor, valor });
  }
  return itens;
}

/**
 * Semana ISO (segunda a domingo) e mês: os mesmos ids que o PDV grava
 * (`nuvem/metricas.py::id_da_semana`, `id_do_mes`). É conta de CALENDÁRIO, não
 * de dinheiro — o app continua sem somar nada.
 */
export function idDaSemana(data: Date): string {
  const alvo = new Date(Date.UTC(data.getFullYear(), data.getMonth(), data.getDate()));
  const diaDaSemana = (alvo.getUTCDay() + 6) % 7; // segunda = 0
  alvo.setUTCDate(alvo.getUTCDate() - diaDaSemana + 3); // a quinta da semana decide o ano
  const primeiraQuinta = new Date(Date.UTC(alvo.getUTCFullYear(), 0, 4));
  const semana =
    1 + Math.round(((alvo.getTime() - primeiraQuinta.getTime()) / 86400000 - 3 + ((primeiraQuinta.getUTCDay() + 6) % 7)) / 7);
  return `semana-${alvo.getUTCFullYear()}-W${String(semana).padStart(2, '0')}`;
}

export function idDoMes(data: Date): string {
  return `mes-${data.getFullYear()}-${String(data.getMonth() + 1).padStart(2, '0')}`;
}

/** Um documento qualquer da coleção `metricas`; ausente é `null`, nunca zero. */
export async function metricasPorId(
  banco: Firestore,
  restauranteId: string,
  id: string,
): Promise<MetricasDoDia | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', id));
  return instantaneo.exists() ? lerMetricasDoDia(instantaneo.data()) : null;
}

/**
 * Um documento por dia. Dia sem documento é `null` (loja fechada ou ainda não
 * espelhado) — diferente de "R$ 0,00", que seria um fato.
 */
export async function metricasDosDias(
  banco: Firestore,
  restauranteId: string,
  dias: string[],
): Promise<Record<string, MetricasDoDia | null>> {
  const lidos = await Promise.all(
    dias.map(async (dia) => {
      const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', `dia-${dia}`));
      return [dia, instantaneo.exists() ? lerMetricasDoDia(instantaneo.data()) : null] as const;
    }),
  );
  return Object.fromEntries(lidos);
}

/** `"2026-10-30T23:00:00"` → `"23:00"`. Sem relógio do aparelho: é a hora da loja. */
export function horaDoInstante(instante: string | null): string | null {
  if (instante === null) return null;
  const achada = /T(\d{2}:\d{2})/.exec(instante);
  return achada ? achada[1] : null;
}

const NOMES_DAS_FORMAS: Record<string, string> = {
  DINHEIRO: 'Dinheiro',
  PIX: 'Pix',
  CREDITO: 'Crédito',
  DEBITO: 'Débito',
  CONSUMO_INTERNO: 'Consumo interno',
};

export function nomeDaForma(forma: string): string {
  return NOMES_DAS_FORMAS[forma] ?? forma;
}

/** `"1234.50"` → `"R$ 1.234,50"` só por manipulação de texto: nenhum número é criado. */
export function formatarReais(valor: string | null): string {
  if (valor === null) return '—';
  const [inteira, centavos = '00'] = valor.split('.');
  const negativo = inteira.startsWith('-');
  const digitos = negativo ? inteira.slice(1) : inteira;
  const comMilhar = digitos.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return `${negativo ? '-' : ''}R$ ${comMilhar},${centavos.padEnd(2, '0').slice(0, 2)}`;
}

/**
 * `"30150.75"` → `"R$ 30,1 mil"` a partir de dez mil, só por manipulação de texto:
 * corta os três últimos dígitos inteiros e guarda o primeiro deles como a casa
 * depois da vírgula. Trunca, nunca arredonda — arredondar seria fazer conta, e o
 * app não faz conta de dinheiro. Abaixo de dez mil, é o mesmo que `formatarReais`.
 */
export function formatarReaisCompacto(valor: string | null): string {
  if (valor === null) return '—';
  const [inteira] = valor.split('.');
  const negativo = inteira.startsWith('-');
  const digitos = (negativo ? inteira.slice(1) : inteira).replace(/^0+(?=\d)/, '');
  if (!/^\d+$/.test(digitos) || digitos.length < 5) return formatarReais(valor);
  const milhares = digitos.slice(0, -3).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const decimo = digitos.charAt(digitos.length - 3);
  return `${negativo ? '-' : ''}R$ ${milhares},${decimo} mil`;
}

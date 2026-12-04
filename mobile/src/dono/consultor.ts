/**
 * O consultor: transforma os números que o PDV já entregou em uma leitura em
 * português. É o "consultor" do app do dono (visualizar E interpretar).
 *
 * **Nenhuma conta de dinheiro mora aqui.** Quem decide se o caixa bateu é o PDV
 * (`situacao`, `faltas`, `sobras`, em `Decimal`); este módulo só escolhe as
 * palavras e junta os textos. Só compara com o texto `"0.00"` e conta ocorrências.
 *
 * Duas regras de tom, presas em teste: nunca sugerir que a loja parou de
 * vender, e nunca afirmar que o caixa "bateu" sem turno conferido.
 */

import {
  ConsultorDoPeriodo,
  MetricaDoConsultor,
  MetricasDoDia,
  Periodo,
  formatarReais,
} from './metricas';

/** `"0.00"`, `"-0.00"`, `"0"` → zero. Comparação de texto, não aritmética. */
export function ehZero(valor: string | null | undefined): boolean {
  return valor === null || valor === undefined || /^-?0+(\.0+)?$/.test(valor.trim());
}

export type Leitura = {
  /** `ok` verde, `atencao` âmbar, `neutro` cinza. */
  tom: 'ok' | 'atencao' | 'neutro';
  titulo: string;
  detalhes: string[];
};

function plural(n: number, singular: string, pluralTexto: string): string {
  return `${n} ${n === 1 ? singular : pluralTexto}`;
}

export function leituraDoCaixa(m: MetricasDoDia): Leitura {
  const { turnos, conferidos, comDiferenca, faltas, sobras } = m.caixa;
  const detalhes: string[] = [];

  const saidas: string[] = [];
  if (!ehZero(m.movimentos.DESPESA)) saidas.push(`${formatarReais(m.movimentos.DESPESA)} em despesas`);
  if (!ehZero(m.movimentos.SANGRIA)) saidas.push(`${formatarReais(m.movimentos.SANGRIA)} em sangrias`);
  if (saidas.length > 0) detalhes.push(`Saíram ${saidas.join(' e ')} da gaveta.`);
  if (!ehZero(m.movimentos.REFORCO)) {
    detalhes.push(`Entraram ${formatarReais(m.movimentos.REFORCO)} de reforço.`);
  }

  if (turnos === 0) {
    return {
      tom: 'neutro',
      titulo: 'Nenhum turno fechado neste período',
      detalhes: [
        'O caixa só aparece aqui depois do fechamento do turno. Se a loja está aberta agora, é o esperado.',
        ...detalhes,
      ],
    };
  }

  if (conferidos < turnos) {
    detalhes.push(
      `${plural(turnos - conferidos, 'turno fechou', 'turnos fecharam')} sem conferência de valores.`,
    );
  }

  if (conferidos === 0) {
    return { tom: 'neutro', titulo: 'Turnos fechados, mas sem conferência', detalhes };
  }

  if (comDiferenca === 0) {
    return {
      tom: 'ok',
      titulo:
        conferidos === 1
          ? 'O caixa bateu no turno conferido'
          : `O caixa bateu em todos os ${conferidos} turnos conferidos`,
      detalhes,
    };
  }

  const partes: string[] = [];
  if (!ehZero(faltas)) partes.push(`faltaram ${formatarReais(faltas)}`);
  if (!ehZero(sobras)) partes.push(`sobraram ${formatarReais(sobras)}`);
  return {
    tom: 'atencao',
    titulo: `${partes.join(' e ')} no caixa`.replace(/^./, (c) => c.toUpperCase()),
    detalhes: [`A diferença apareceu em ${plural(comDiferenca, 'turno', 'turnos')}.`, ...detalhes],
  };
}

export function palavraDaSituacao(situacao: string): string {
  switch (situacao) {
    case 'EXATO':
      return 'Bateu';
    case 'FALTA':
      return 'Faltou';
    case 'SOBRA':
      return 'Sobrou';
    default:
      return 'Não conferido';
  }
}

// ---------------------------------------------------------------------------
// O consultor do Início: o que melhorou, o que pode melhorar
// ---------------------------------------------------------------------------


export const ROTULOS_DAS_METRICAS: Record<string, string> = {
  faturamento: 'Faturamento',
  vendas: 'Vendas',
  ticket_medio: 'Ticket médio',
  lucro: 'Lucro',
  cancelamentos: 'Taxa de cancelamento',
  falta_no_caixa: 'Falta no caixa',
  itens_sem_custo: 'Itens sem custo',
};

/** A dica de quando a métrica piorou. Texto fixo: o PDV decide SE piorou, o app só aconselha. */
const DICAS: Record<string, string> = {
  faturamento: 'Veja em Horários quando a loja enche e reforce a equipe nesses períodos.',
  vendas: 'Foram menos vendas que no período anterior. Confira em Produtos o que vendeu menos.',
  ticket_medio: 'Cada cliente gastou menos. Combos e adicionais ajudam a subir o valor da conta.',
  lucro: 'O lucro caiu. Confira a margem dos produtos que mais saem.',
  cancelamentos: 'Houve mais cancelamentos que antes. Veja o motivo nas vendas e evite faltar item.',
  falta_no_caixa: 'Apareceu falta no caixa. Confira os turnos na aba Caixa.',
  itens_sem_custo: 'Há itens vendidos sem custo cadastrado, e o lucro fica incompleto. Cadastre o custo no PDV.',
};

export function dicaDaMetrica(id: string): string {
  return DICAS[id] ?? 'Vale conferir esta métrica com atenção.';
}

export function rotuloDaMetrica(id: string): string {
  return ROTULOS_DAS_METRICAS[id] ?? id;
}

const DIAS_DA_SEMANA = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];

/** "Último sáb", "Semana passada", "Mês passado": o que a linha de baixo do cartão compara. */
export function rotuloDoAnterior(periodo: Periodo, inicioDoAnterior: string | null): string {
  if (periodo === 'semana') return 'Semana passada';
  if (periodo === 'mes') return 'Mês passado';
  const achada = /^(\d{4})-(\d{2})-(\d{2})$/.exec(inicioDoAnterior ?? '');
  if (achada === null) return 'Período anterior';
  const data = new Date(Number(achada[1]), Number(achada[2]) - 1, Number(achada[3]));
  return `Último ${DIAS_DA_SEMANA[data.getDay()]}`;
}

export type LeituraDoConsultor = {
  tom: 'ok' | 'atencao' | 'neutro';
  titulo: string;
  podeMelhorar: MetricaDoConsultor[];
  indoBem: MetricaDoConsultor[];
  /** Há métricas de volume esperando o período fechar para serem comparadas. */
  aguardandoFechar: boolean;
};

export function leituraDoConsultor(c: ConsultorDoPeriodo): LeituraDoConsultor {
  const podeMelhorar = c.metricas.filter((m) => m.situacao === 'PIOROU');
  const indoBem = c.metricas.filter((m) => m.situacao === 'MELHOROU' || m.situacao === 'IGUAL');
  const aguardandoFechar = c.metricas.some((m) => m.situacao === 'EM_ANDAMENTO');
  if (podeMelhorar.length > 0) {
    const n = podeMelhorar.length;
    return {
      tom: 'atencao',
      titulo: `${n} ${n === 1 ? 'métrica pode' : 'métricas podem'} melhorar`,
      podeMelhorar,
      indoBem,
      aguardandoFechar,
    };
  }
  if (indoBem.length > 0) {
    return { tom: 'ok', titulo: 'Você está indo bem. Continue assim!', podeMelhorar, indoBem, aguardandoFechar };
  }
  return {
    tom: 'neutro',
    titulo: aguardandoFechar
      ? 'A comparação completa aparece quando o período fechar'
      : 'Ainda não há base para comparar',
    podeMelhorar,
    indoBem,
    aguardandoFechar,
  };
}

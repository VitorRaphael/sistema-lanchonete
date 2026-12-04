/**
 * A leitura das pessoas — aba Pessoas do app do dono.
 *
 * Quem lidera, quem tem o melhor ticket e quem concentra cancelamentos é decidido
 * pelo PDV (`nuvem/pessoas.py`); aqui só se escolhem palavras. O tom importa
 * porque são números de gente: cancelamento é fato e pede conferência, nunca
 * acusação, e ticket de quem vendeu pouco não é comparado.
 */

import { capitalizar } from './horarios';
import {
  AtendenteDoPeriodo,
  DirecaoDaTendencia,
  MetricaDoConsultor,
  SeloDoAtendente,
  TendenciaDaPessoa,
  formatarReais,
  mostrarMetrica,
} from './metricas';
import { mostrarPorcentagem } from './produtos';

/** O PDV escreve `(sem nome)` quando a venda não tem a pessoa registrada. */
export function nomeDaPessoa(nome: string, papel: 'atendente' | 'operador' | 'funcionário'): string {
  return nome === '(sem nome)' ? `Sem ${papel} registrado` : nome;
}

export const NOME_DO_SELO: Record<SeloDoAtendente, string> = {
  DESTAQUE_VENDAS: 'Mais vendeu',
  MELHOR_TICKET: 'Melhor ticket',
  CANCELAMENTOS: 'Conferir cancelamentos',
};

export function leituraDosAtendentes(atendentes: AtendenteDoPeriodo[]): string[] {
  const frases: string[] = [];
  const com = (selo: SeloDoAtendente) => atendentes.find((a) => a.selos.includes(selo));

  const destaque = com('DESTAQUE_VENDAS');
  if (destaque) {
    frases.push(
      `${nomeDaPessoa(destaque.nome, 'atendente')} foi quem mais vendeu: ${formatarReais(destaque.faturamento)}` +
        (destaque.participacaoPct ? ` (${mostrarPorcentagem(destaque.participacaoPct)} do total).` : '.'),
    );
  }
  const ticket = com('MELHOR_TICKET');
  if (ticket) {
    frases.push(
      `${nomeDaPessoa(ticket.nome, 'atendente')} tem o maior ticket médio: ${formatarReais(ticket.ticketMedio)} por venda.`,
    );
  }
  const cancela = com('CANCELAMENTOS');
  if (cancela) {
    frases.push(
      `${nomeDaPessoa(cancela.nome, 'atendente')} concentra ${cancela.canceladas} dos cancelamentos do período. ` +
        'Vale conferir os motivos em Vendas: cancelar nem sempre é um problema.',
    );
  }
  if (atendentes.some((a) => a.poucasVendas && a.vendas > 0)) {
    frases.push('Quem vendeu menos de 3 vezes não entra na comparação de ticket médio.');
  }
  return frases;
}

export function resumoDoAtendente(a: AtendenteDoPeriodo): string {
  const partes = [`${a.vendas} ${a.vendas === 1 ? 'venda' : 'vendas'}`];
  if (a.ticketMedio !== null) partes.push(`ticket ${formatarReais(a.ticketMedio)}`);
  if (a.canceladas > 0) {
    const taxa = a.taxaCancelamentoPct ? ` (${mostrarPorcentagem(a.taxaCancelamentoPct)})` : '';
    partes.push(`${a.canceladas} ${a.canceladas === 1 ? 'cancelada' : 'canceladas'}${taxa}`);
  }
  return capitalizar(partes.join(' · '));
}

// ---------------------------------------------------------------------------
// Tendência: a pessoa contra ela mesma, no mesmo tempo
// ---------------------------------------------------------------------------


/** A direção em palavras de ritmo, sem julgar: é descrição, não nota. */
export const NOME_DA_DIRECAO: Record<DirecaoDaTendencia, string> = {
  SUBINDO: 'Ritmo maior',
  ESTAVEL: 'Ritmo parecido',
  CAINDO: 'Ritmo menor',
};

export const ROTULO_DA_METRICA_DA_TENDENCIA: Record<string, string> = {
  faturamento_por_dia: 'Faturamento por dia trabalhado',
  vendas_por_dia: 'Vendas por dia trabalhado',
  ticket_medio: 'Ticket médio',
  cancelamentos: 'Taxa de cancelamento',
};

/** `"+100.0"` → `"+100,0%"`. Texto, sem conta. */
export function textoDaVariacao(variacao: string | null): string | null {
  return variacao === null ? null : `${variacao.replace('.', ',')}%`;
}

/** Uma linha da tendência: "Ticket médio: R$ 50,00 (antes R$ 40,00, +25,0%)". */
export function linhaDaMetrica(m: MetricaDoConsultor): string {
  const rotulo = ROTULO_DA_METRICA_DA_TENDENCIA[m.id] ?? m.id;
  const antes = mostrarMetrica({ unidade: m.unidade, atual: m.anterior });
  const variacao = textoDaVariacao(m.variacaoPct);
  return `${rotulo}: ${mostrarMetrica(m)} (antes ${antes}${variacao ? `, ${variacao}` : ''})`;
}

export type LeituraDaTendencia = {
  /** `ok` com base e direção; `neutro` sem base. */
  tom: 'comBase' | 'semBase';
  titulo: string;
  frases: string[];
};

export function leituraDaTendencia(t: TendenciaDaPessoa): LeituraDaTendencia {
  if (t.situacao === 'SEM_BASE' && t.motivo === 'POUCO_TEMPO') {
    return {
      tom: 'semBase',
      titulo: 'Ainda sem base para comparar',
      frases: [
        `${t.diasDeCasa} ${t.diasDeCasa === 1 ? 'dia' : 'dias'} de casa. A comparação começa com 28` +
          (t.faltamDias !== null && t.faltamDias > 0 ? ` (faltam ${t.faltamDias}).` : '.'),
      ],
    };
  }
  if (t.situacao === 'SEM_BASE') {
    const a = t.atual?.diasTrabalhados ?? 0;
    const b = t.anterior?.diasTrabalhados ?? 0;
    return {
      tom: 'semBase',
      titulo: 'Poucos dias trabalhados para comparar',
      frases: [
        `Foram ${a} dias no período atual e ${b} no anterior. O mínimo para comparar é 5 em cada um.`,
      ],
    };
  }
  const janela = t.janelaDias ?? 0;
  return {
    tom: 'comBase',
    titulo: t.direcao !== null ? NOME_DA_DIRECAO[t.direcao] : 'Sem direção definida',
    frases: [
      `Últimos ${janela} dias contra os ${janela} anteriores, por dia trabalhado.`,
      ...t.metricas.filter((m) => m.situacao !== 'SEM_BASE').map(linhaDaMetrica),
    ],
  };
}

/**
 * A leitura de horários — aba Horários do app do dono.
 *
 * Quem decide o pico, as horas fortes e fracas e o melhor dia da semana é o PDV
 * (`nuvem/horarios.py`, em `Decimal`). Este módulo só junta nomes e escolhe as
 * palavras: nenhuma comparação de dinheiro.
 */

import { DiaDaSemana, HoraDoMovimento, formatarReais } from './metricas';

/** `"20"` → `"20h"`. */
export function horaEmTexto(hora: string): string {
  return `${Number(hora)}h`;
}

/** `"sáb"` → `"Sáb"`, para abrir frase. */
export function capitalizar(texto: string): string {
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

/** `["15", "16"]` → `"15h e 16h"`; três ou mais: `"14h, 15h e 16h"`. */
export function listarHoras(horas: string[]): string {
  const ts = horas.map(horaEmTexto);
  if (ts.length <= 1) return ts.join('');
  return `${ts.slice(0, -1).join(', ')} e ${ts[ts.length - 1]}`;
}

export type LeituraDosHorarios = {
  /** `null` quando não houve venda. */
  pico: HoraDoMovimento | null;
  fortes: string[];
  fracas: string[];
  /** Horas dentro da faixa em que a loja não vendeu nada. */
  paradas: string[];
  frases: string[];
};

export function leituraDosHorarios(horarios: HoraDoMovimento[]): LeituraDosHorarios {
  const pico = horarios.find((h) => h.classe === 'PICO') ?? null;
  const fortes = horarios.filter((h) => h.classe === 'FORTE').map((h) => h.hora);
  const fracas = horarios.filter((h) => h.classe === 'FRACA').map((h) => h.hora);
  const paradas = horarios.filter((h) => h.classe === 'SEM_VENDA').map((h) => h.hora);

  const frases: string[] = [];
  if (pico !== null) {
    const parte = pico.participacaoPct ? `, com ${pico.participacaoPct.replace('.', ',')}% do faturamento` : '';
    frases.push(`O pico é às ${horaEmTexto(pico.hora)}${parte}.`);
    frases.push(`Prepare os ingredientes e a equipe antes das ${horaEmTexto(pico.hora)}.`);
  }
  if (fortes.length > 0) {
    frases.push(`Também vendem bem: ${listarHoras(fortes)}.`);
  }
  if (fracas.length > 0) {
    frases.push(
      `Horas mais fracas: ${listarHoras(fracas)}. Vale uma promoção ou aproveitar para repor o estoque.`,
    );
  }
  if (paradas.length > 0) {
    frases.push(`Sem nenhuma venda às ${listarHoras(paradas)}.`);
  }
  return { pico, fortes, fracas, paradas, frases };
}

export function leituraDosDias(dias: DiaDaSemana[]): string[] {
  const melhor = dias.find((d) => d.classe === 'MELHOR');
  const fraco = dias.find((d) => d.classe === 'FRACO');
  const frases: string[] = [];
  if (melhor) {
    frases.push(
      `${capitalizar(melhor.nome)} é o dia mais forte: média de ${formatarReais(melhor.faturamentoMedio)} por dia.`,
    );
  }
  if (fraco) {
    frases.push(
      `${capitalizar(fraco.nome)} é o mais fraco, com média de ${formatarReais(fraco.faturamentoMedio)} por dia.`,
    );
  }
  return frases;
}

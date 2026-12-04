/**
 * O calendário das telas navegáveis (Caixa, Vendas, Produtos, Funcionários) — Fase D, 2026-11-22.
 *
 * **Só datas e rótulos.** "O PVD trata, o app colhe" (decisão do Vitor): cada escolha do dono —
 * um dia, uma semana ISO (segunda a domingo) ou um mês — é UM documento que o PDV já publica
 * pronto, em `Decimal` (`dia-AAAA-MM-DD`, `semana-AAAA-Www`, `mes-AAAA-MM`). A tela lê esse
 * documento e mostra. Não existe mais intervalo livre, que obrigava o app a somar dias.
 */

import { idDaSemana } from './metricas';

// ---------------------------------------------------------------------------
// Calendário (mês = "AAAA-MM", dia = "AAAA-MM-DD")
// ---------------------------------------------------------------------------

const NOMES_DOS_MESES = [
  'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
  'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
];
const MESES_CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const SEMANA = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];

export function mesDoDia(dia: string): string {
  return dia.slice(0, 7);
}

export function mesDeHoje(hoje: Date): string {
  return `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}`;
}

export function moverMes(mes: string, delta: number): string {
  const [a, m] = mes.split('-').map(Number);
  const indice = a * 12 + (m - 1) + delta;
  return `${Math.floor(indice / 12)}-${String((indice % 12) + 1).padStart(2, '0')}`;
}

export function rotuloDoMes(mes: string): string {
  const [a, m] = mes.split('-').map(Number);
  return `${NOMES_DOS_MESES[m - 1] ?? mes} ${a}`;
}

/** Todos os dias do mês, `AAAA-MM-DD`, em ordem. */
export function diasDoMes(mes: string): string[] {
  const [a, m] = mes.split('-').map(Number);
  const ultimo = new Date(a, m, 0).getDate();
  return Array.from({ length: ultimo }, (_, i) => `${mes}-${String(i + 1).padStart(2, '0')}`);
}

/** Dias do mês que já aconteceram (até `hoje` inclusive). */
export function diasAteHoje(mes: string, hoje: Date): string[] {
  const limite = diaEmTexto(hoje);
  return diasDoMes(mes).filter((d) => d <= limite);
}

export function diaEmTexto(data: Date): string {
  return `${mesDeHoje(data)}-${String(data.getDate()).padStart(2, '0')}`;
}

/** `AAAA-MM-DD` → a data local (meia-noite da loja). */
export function dataDoDia(dia: string): Date {
  const [a, m, d] = dia.split('-').map(Number);
  return new Date(a, m - 1, d);
}

export function diaDaSemana(dia: string): string {
  return SEMANA[dataDoDia(dia).getDay()];
}

export function numeroDoDia(dia: string): string {
  return String(Number(dia.slice(8, 10)));
}

// ---------------------------------------------------------------------------
// Semana ISO: segunda a domingo (a mesma do PDV, `nuvem/metricas.py::semana_de`)
// ---------------------------------------------------------------------------

/** A segunda-feira da semana que contém `dia`. */
export function segundaDaSemana(dia: string): string {
  const data = dataDoDia(dia);
  const desdeSegunda = (data.getDay() + 6) % 7; // segunda = 0 … domingo = 6
  return diaEmTexto(new Date(data.getFullYear(), data.getMonth(), data.getDate() - desdeSegunda));
}

export function moverSemana(segunda: string, delta: number): string {
  const data = dataDoDia(segunda);
  return diaEmTexto(new Date(data.getFullYear(), data.getMonth(), data.getDate() + 7 * delta));
}

/** `"16 a 22 nov 2026"`, `"26 out a 1 nov 2026"`, `"29 dez 2025 a 4 jan 2026"`. */
export function rotuloDaSemana(segunda: string): string {
  const ini = dataDoDia(segunda);
  const fim = new Date(ini.getFullYear(), ini.getMonth(), ini.getDate() + 6);
  const mesIni = MESES_CURTOS[ini.getMonth()];
  const mesFim = MESES_CURTOS[fim.getMonth()];
  if (ini.getFullYear() !== fim.getFullYear()) {
    return `${ini.getDate()} ${mesIni} ${ini.getFullYear()} a ${fim.getDate()} ${mesFim} ${fim.getFullYear()}`;
  }
  if (ini.getMonth() !== fim.getMonth()) {
    return `${ini.getDate()} ${mesIni} a ${fim.getDate()} ${mesFim} ${fim.getFullYear()}`;
  }
  return `${ini.getDate()} a ${fim.getDate()} ${mesFim} ${fim.getFullYear()}`;
}

// ---------------------------------------------------------------------------
// A escolha do dono: um dia, uma semana ou o mês inteiro
// ---------------------------------------------------------------------------

export type Selecao =
  | { tipo: 'dia'; dia: string }
  | { tipo: 'semana'; segunda: string }
  | { tipo: 'mes' };

/** O documento de `metricas` que responde à escolha (o mês vem da navegação da tela). */
export function idDoDocumento(selecao: Selecao, mes: string): string {
  switch (selecao.tipo) {
    case 'dia':
      return `dia-${selecao.dia}`;
    case 'semana':
      return idDaSemana(dataDoDia(selecao.segunda));
    case 'mes':
      return `mes-${mes}`;
  }
}

/**
 * Datas e iniciais escritas do jeito do layout de 2026-11-01.
 *
 * Só texto e calendário: nada aqui toca dinheiro. Puro, sem React, para o teste
 * conferir sem montar tela.
 */

const DIAS_CURTOS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];

/** `"2026-10-31"` → `"31/10/2026"`. Texto torto volta como veio. */
export function dataCurta(dia: string): string {
  const achada = /^(\d{4})-(\d{2})-(\d{2})/.exec(dia);
  return achada ? `${achada[3]}/${achada[2]}/${achada[1]}` : dia;
}

/** `"2026-10-31"` → `"31/10"`, o rótulo do eixo do gráfico. */
export function diaEMes(dia: string): string {
  const achada = /^\d{4}-(\d{2})-(\d{2})/.exec(dia);
  return achada ? `${achada[2]}/${achada[1]}` : dia;
}

/** `"2026-11-01T07:08:33"` → `"01/11/2026 07:08"`; sem hora, só a data. */
export function instanteCurto(instante: string | null): string | null {
  if (instante === null) return null;
  const achada = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(instante);
  if (!achada) return null;
  const data = `${achada[3]}/${achada[2]}/${achada[1]}`;
  return achada[4] ? `${data} ${achada[4]}` : data;
}

/** `"2026-11-01"` → `"Dom"`. O dia da semana é do calendário, não do relógio do aparelho. */
export function diaDaSemanaCurto(dia: string): string {
  const achada = /^(\d{4})-(\d{2})-(\d{2})/.exec(dia);
  if (!achada) return dia;
  const data = new Date(Number(achada[1]), Number(achada[2]) - 1, Number(achada[3]));
  return DIAS_CURTOS[data.getDay()];
}

/** As iniciais do avatar: `"Scooby Lanches"` → `"SL"`, `"Ana"` → `"A"`. */
export function iniciais(nome: string, maximo = 2): string {
  const palavras = nome
    .trim()
    .split(/\s+/)
    .filter((p) => /[\p{L}\p{N}]/u.test(p));
  if (palavras.length === 0) return '?';
  const escolhidas = palavras.length === 1 ? [palavras[0]] : [palavras[0], palavras[palavras.length - 1]];
  return escolhidas
    .slice(0, maximo)
    .map((p) => (p.match(/[\p{L}\p{N}]/u)?.[0] ?? '').toUpperCase())
    .join('');
}

/** `"venda-768"` → `"768"`: o número que o PDV deu à comanda. */
export function numeroDaVenda(id: string): string {
  const achada = /(\d+)$/.exec(id);
  return achada ? achada[1] : id;
}

const MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];

/** `"2026-10"` → `"Out"`; texto que não for mês volta como veio. */
export function mesCurto(mes: string): string {
  const m = /^\d{4}-(\d{2})$/.exec(mes);
  const nome = m ? MESES[Number(m[1]) - 1] : undefined;
  return nome ?? mes;
}

/** `"+12.5"` → `{ sinal: '▲', numero: '12,5' }`; sem base devolve `null`. */
export function variacaoEmTexto(pct: string | null): { sinal: '▲' | '▼'; numero: string } | null {
  if (pct === null) return null;
  return { sinal: pct.startsWith('-') ? '▼' : '▲', numero: pct.replace(/^[+-]/, '').replace('.', ',') };
}

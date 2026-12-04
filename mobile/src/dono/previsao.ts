/**
 * A leitura da previsão da aba Desempenho — `metricas/previsao` (Fase D, 2026-11-22).
 *
 * "O PVD trata, o app colhe": a previsão (média de cada dia da semana com as semanas recentes
 * pesando mais, desvio, fator de feriado) e os campeões dos últimos 30 dias são calculados no
 * PDV, em `Decimal` (`src/gestor_comercial/nuvem/previsao.py`, tradução fiel da versão 1 que
 * rodava aqui). Este módulo só LÊ: dinheiro e porcentagem como texto, do jeito que vieram;
 * barra é inteiro de 0 a 100 travado; o que faltar vira ausência, nunca `NaN`.
 */

import { Firestore, doc, getDoc } from 'firebase/firestore';

export type PrevisaoDoDia = {
  dia: string;
  diaDaSemana: string;
  feriado: string | null;
  /** A loja costuma fechar neste dia da semana. */
  fechado: boolean;
  /** Texto (`"300.00"`); `null` quando fechado ou sem histórico. */
  previsto: string | null;
  minimo: string | null;
  maximo: string | null;
  /** 0 a 100, relativa ao maior previsto dos dias, calculada no PDV. */
  barra: number;
};

export type PrevisaoDoMes = {
  realizado: string | null;
  previsto: string | null;
  minimo: string | null;
  maximo: string | null;
  diasRestantes: number;
};

export type DiaNoRanking = { dia: string; media: string; amostras: number; barra: number };

export type CampeoesDe30Dias = {
  faturamento: string | null;
  lucro: string | null;
  margemPct: string | null;
  maisVendido: { produto: string; quantidade: number; participacaoPct: string | null } | null;
  maisLucro: { produto: string; lucro: string | null } | null;
  algumSemCusto: boolean;
};

export type PrevisaoDaLoja = {
  modelo: { diasDeHistorico: number; feriadosVistos: number; fatorDeFeriado: string | null };
  proximosDias: PrevisaoDoDia[];
  mes: PrevisaoDoMes | null;
  rankingDaSemana: DiaNoRanking[];
  /** A fatia dos dois melhores dias na soma das médias (`"83.3"`); `null` com menos de dois. */
  melhoresDiasPct: string | null;
  ultimos30: CampeoesDe30Dias | null;
};

type Bruto = Record<string, unknown>;

const texto = (v: unknown): string | null => (typeof v === 'string' ? v : null);
const inteiro = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
const barra = (v: unknown): number => Math.min(100, Math.max(0, inteiro(v)));
const objeto = (v: unknown): Bruto | null => (typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Bruto) : null);

function lista<T>(bruto: unknown, ler: (x: Bruto) => T | null): T[] {
  if (!Array.isArray(bruto)) return [];
  return bruto.map((x) => (objeto(x) ? ler(x as Bruto) : null)).filter((x): x is T => x !== null);
}

function lerDia(d: Bruto): PrevisaoDoDia | null {
  const dia = texto(d.dia);
  const nome = texto(d.dia_da_semana);
  if (dia === null || nome === null) return null;
  return {
    dia,
    diaDaSemana: nome,
    feriado: texto(d.feriado),
    fechado: d.fechado === true,
    previsto: texto(d.previsto),
    minimo: texto(d.minimo),
    maximo: texto(d.maximo),
    barra: barra(d.barra),
  };
}

function lerDiaNoRanking(d: Bruto): DiaNoRanking | null {
  const dia = texto(d.dia);
  const media = texto(d.media);
  if (dia === null || media === null) return null;
  return { dia, media, amostras: inteiro(d.amostras), barra: barra(d.barra) };
}

function lerCampeoes(bruto: unknown): CampeoesDe30Dias | null {
  const c = objeto(bruto);
  if (c === null) return null;
  const vendido = objeto(c.mais_vendido);
  const lucro = objeto(c.mais_lucro);
  return {
    faturamento: texto(c.faturamento),
    lucro: texto(c.lucro),
    margemPct: texto(c.margem_pct),
    maisVendido:
      vendido && texto(vendido.produto) !== null
        ? { produto: vendido.produto as string, quantidade: inteiro(vendido.quantidade), participacaoPct: texto(vendido.participacao_pct) }
        : null,
    maisLucro: lucro && texto(lucro.produto) !== null ? { produto: lucro.produto as string, lucro: texto(lucro.lucro) } : null,
    algumSemCusto: c.algum_sem_custo === true,
  };
}

/** Lê o documento `previsao`; sem o `modelo` (ou ausente) é `null` e a tela diz "ainda sem histórico". */
export function lerPrevisao(dados: unknown): PrevisaoDaLoja | null {
  const t = objeto(dados);
  const modelo = objeto(t?.modelo);
  if (t === null || modelo === null) return null;
  const mes = objeto(t.mes);
  return {
    modelo: {
      diasDeHistorico: inteiro(modelo.dias_de_historico),
      feriadosVistos: inteiro(modelo.feriados_vistos),
      fatorDeFeriado: texto(modelo.fator_de_feriado),
    },
    proximosDias: lista(t.proximos_dias, lerDia),
    mes:
      mes === null
        ? null
        : {
            realizado: texto(mes.realizado),
            previsto: texto(mes.previsto),
            minimo: texto(mes.minimo),
            maximo: texto(mes.maximo),
            diasRestantes: inteiro(mes.dias_restantes),
          },
    rankingDaSemana: lista(t.ranking_da_semana, lerDiaNoRanking),
    melhoresDiasPct: texto(t.melhores_dias_pct),
    ultimos30: lerCampeoes(t.ultimos_30_dias),
  };
}

export async function lerPrevisaoDaLoja(banco: Firestore, restauranteId: string): Promise<PrevisaoDaLoja | null> {
  const instantaneo = await getDoc(doc(banco, 'restaurantes', restauranteId, 'metricas', 'previsao'));
  return instantaneo.exists() ? lerPrevisao(instantaneo.data()) : null;
}

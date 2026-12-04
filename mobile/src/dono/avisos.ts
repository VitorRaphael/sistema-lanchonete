/**
 * Os Avisos do dono (2026-11-25): o que aconteceu no caixa, como numa caixa de e-mail.
 *
 * O PDV publica um documento por fato em `restaurantes/{id}/avisos`
 * (`nuvem/avisos_do_dono.py`): caixa aberto, caixa fechado (certo, sobrando,
 * faltando), sangria, reforço, despesa e cada AÇÃO de cancelamento. Título,
 * texto e valores chegam prontos: o app só mostra (nunca calcula dinheiro).
 *
 * **Visto, apagado e o filtro ficam no celular**, e não na nuvem: o espelho é
 * escrito só pelo PDV, e só o dono lê estes avisos. Apagar esconde o aviso
 * neste aparelho.
 *
 * Tudo aqui é puro, menos `lerAvisos` (Firestore) e `lerEstado`/`gravarEstado`
 * (AsyncStorage).
 */

import AsyncStorage from '@react-native-async-storage/async-storage';
import { Firestore, collection, getDocs, limit, orderBy, query } from 'firebase/firestore';

export type TipoDeAviso = 'ABERTURA' | 'FECHAMENTO' | 'SANGRIA' | 'REFORCO' | 'DESPESA' | 'CANCELAMENTO';

export type ItemCancelado = { produto: string; quantidade: number; valor: string | null };

export type Aviso = {
  id: string;
  tipo: TipoDeAviso;
  /** ISO-8601 sem fuso, hora da loja. Ordena igual em texto e em tempo. */
  quando: string;
  titulo: string;
  texto: string;
  quem: string | null;
  valor: string | null;
  /** Só no fechamento: `EXATO`, `SOBRA`, `FALTA` ou `NAO_CONFERIDO`. */
  situacao: string | null;
  /** Só no cancelamento. */
  motivo: string | null;
  origem: string | null;
  escopo: 'CONTA' | 'ITENS' | null;
  itens: ItemCancelado[];
};

/** A ordem e o nome de cada tipo nos filtros. */
export const TIPOS_DE_AVISO: readonly { tipo: TipoDeAviso; rotulo: string }[] = [
  { tipo: 'ABERTURA', rotulo: 'Abertura de caixa' },
  { tipo: 'FECHAMENTO', rotulo: 'Fechamento de caixa' },
  { tipo: 'CANCELAMENTO', rotulo: 'Cancelamentos' },
  { tipo: 'SANGRIA', rotulo: 'Sangrias' },
  { tipo: 'REFORCO', rotulo: 'Reforços' },
  { tipo: 'DESPESA', rotulo: 'Despesas' },
];

const TIPOS = new Set<string>(TIPOS_DE_AVISO.map((t) => t.tipo));

/** Quantos avisos o app lê de cada vez: os mais recentes. */
export const AVISOS_LIDOS = 100;

/** Quantos ids apagados o celular lembra. Mais que isso já saiu da lista lida. */
const APAGADOS_GUARDADOS = 1000;

function texto(valor: unknown): string | null {
  return typeof valor === 'string' && valor.length > 0 ? valor : null;
}

/** Documento da nuvem → aviso, ou `null` se torto ou de um tipo que este app não conhece. */
export function lerAviso(id: string, dados: unknown): Aviso | null {
  if (typeof dados !== 'object' || dados === null) return null;
  const d = dados as Record<string, unknown>;
  const tipo = texto(d.tipo);
  const quando = texto(d.quando);
  const titulo = texto(d.titulo);
  if (tipo === null || !TIPOS.has(tipo) || quando === null || titulo === null) return null;
  const itens = Array.isArray(d.itens)
    ? d.itens.flatMap((i): ItemCancelado[] => {
        if (typeof i !== 'object' || i === null) return [];
        const linha = i as Record<string, unknown>;
        const produto = texto(linha.produto);
        return produto !== null && typeof linha.quantidade === 'number'
          ? [{ produto, quantidade: linha.quantidade, valor: texto(linha.valor) }]
          : [];
      })
    : [];
  return {
    id: texto(d.id) ?? id,
    tipo: tipo as TipoDeAviso,
    quando,
    titulo,
    texto: texto(d.texto) ?? '',
    quem: texto(d.quem),
    valor: texto(d.valor),
    situacao: texto(d.situacao),
    motivo: texto(d.motivo),
    origem: texto(d.origem),
    escopo: d.escopo === 'CONTA' || d.escopo === 'ITENS' ? d.escopo : null,
    itens,
  };
}

/** O mais recente primeiro; empate (mesmo segundo) pelo id, para a lista não pular. */
export function ordenar(avisos: Aviso[]): Aviso[] {
  return [...avisos].sort((a, b) =>
    a.quando === b.quando ? b.id.localeCompare(a.id) : b.quando.localeCompare(a.quando),
  );
}

export async function lerAvisos(banco: Firestore, restauranteId: string): Promise<Aviso[]> {
  const lidos = await getDocs(
    query(
      collection(banco, `restaurantes/${restauranteId}/avisos`),
      orderBy('quando', 'desc'),
      limit(AVISOS_LIDOS),
    ),
  );
  return ordenar(lidos.docs.flatMap((d) => lerAviso(d.id, d.data()) ?? []));
}

// ---------------------------------------------------------------------------
// O que fica no celular
// ---------------------------------------------------------------------------

export type FiltroDeAvisos = {
  /** Os tipos à vista. Todos marcados = sem filtro. */
  tipos: TipoDeAviso[];
  soNaoVistos: boolean;
};

export type EstadoDosAvisos = {
  vistos: string[];
  apagados: string[];
  filtro: FiltroDeAvisos;
};

export const FILTRO_COMPLETO: FiltroDeAvisos = {
  tipos: TIPOS_DE_AVISO.map((t) => t.tipo),
  soNaoVistos: false,
};

export const ESTADO_INICIAL: EstadoDosAvisos = { vistos: [], apagados: [], filtro: FILTRO_COMPLETO };

function chaveDoEstado(restauranteId: string): string {
  return `avisos_do_dono_${restauranteId}`;
}

/** Lê o que o celular lembra. Qualquer coisa torta volta ao estado inicial em vez de quebrar a tela. */
export function lerEstadoGuardado(bruto: string | null): EstadoDosAvisos {
  if (!bruto) return ESTADO_INICIAL;
  try {
    const lido = JSON.parse(bruto) as Partial<EstadoDosAvisos>;
    const ids = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);
    const tipos = ids(lido.filtro?.tipos).filter((t): t is TipoDeAviso => TIPOS.has(t));
    return {
      vistos: ids(lido.vistos),
      apagados: ids(lido.apagados),
      filtro: {
        tipos: lido.filtro ? tipos : FILTRO_COMPLETO.tipos,
        soNaoVistos: lido.filtro?.soNaoVistos === true,
      },
    };
  } catch {
    return ESTADO_INICIAL;
  }
}

export async function lerEstado(restauranteId: string): Promise<EstadoDosAvisos> {
  return lerEstadoGuardado(await AsyncStorage.getItem(chaveDoEstado(restauranteId)));
}

export async function gravarEstado(restauranteId: string, estado: EstadoDosAvisos): Promise<void> {
  await AsyncStorage.setItem(chaveDoEstado(restauranteId), JSON.stringify(estado));
}

// ---------------------------------------------------------------------------
// As regras da lista
// ---------------------------------------------------------------------------

/** Os avisos que ainda existem neste celular (não apagados). */
export function presentes(avisos: Aviso[], estado: EstadoDosAvisos): Aviso[] {
  const apagados = new Set(estado.apagados);
  return avisos.filter((a) => !apagados.has(a.id));
}

export function naoVistos(avisos: Aviso[], estado: EstadoDosAvisos): number {
  const vistos = new Set(estado.vistos);
  return presentes(avisos, estado).filter((a) => !vistos.has(a.id)).length;
}

/** O que aparece na tela com o filtro escolhido. */
export function filtrar(avisos: Aviso[], estado: EstadoDosAvisos): Aviso[] {
  const tipos = new Set(estado.filtro.tipos);
  const vistos = new Set(estado.vistos);
  return presentes(avisos, estado).filter(
    (a) => tipos.has(a.tipo) && (!estado.filtro.soNaoVistos || !vistos.has(a.id)),
  );
}

function unir(lista: string[], novos: string[], teto: number): string[] {
  const juntos = [...new Set([...novos, ...lista])];
  return juntos.slice(0, teto);
}

export function marcarVistos(estado: EstadoDosAvisos, ids: string[]): EstadoDosAvisos {
  return { ...estado, vistos: unir(estado.vistos, ids, APAGADOS_GUARDADOS) };
}

export function marcarNaoVisto(estado: EstadoDosAvisos, id: string): EstadoDosAvisos {
  return { ...estado, vistos: estado.vistos.filter((v) => v !== id) };
}

export function apagar(estado: EstadoDosAvisos, ids: string[]): EstadoDosAvisos {
  const apagadosAgora = new Set(ids);
  return {
    ...estado,
    apagados: unir(estado.apagados, ids, APAGADOS_GUARDADOS),
    vistos: estado.vistos.filter((v) => !apagadosAgora.has(v)),
  };
}

export function alternarTipo(estado: EstadoDosAvisos, tipo: TipoDeAviso): EstadoDosAvisos {
  const atuais = estado.filtro.tipos;
  const tipos = atuais.includes(tipo) ? atuais.filter((t) => t !== tipo) : [...atuais, tipo];
  return { ...estado, filtro: { ...estado.filtro, tipos } };
}

/** "Só este tipo": o atalho de ver, por exemplo, apenas os cancelamentos. */
export function somente(estado: EstadoDosAvisos, tipo: TipoDeAviso): EstadoDosAvisos {
  return { ...estado, filtro: { ...estado.filtro, tipos: [tipo] } };
}

export function verTodos(estado: EstadoDosAvisos): EstadoDosAvisos {
  return { ...estado, filtro: { ...estado.filtro, tipos: FILTRO_COMPLETO.tipos } };
}

export function alternarSoNaoVistos(estado: EstadoDosAvisos): EstadoDosAvisos {
  return { ...estado, filtro: { ...estado.filtro, soNaoVistos: !estado.filtro.soNaoVistos } };
}

/** "25/11 18:30" — a hora da loja, como veio. */
export function quandoCurto(quando: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(quando);
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : quando;
}

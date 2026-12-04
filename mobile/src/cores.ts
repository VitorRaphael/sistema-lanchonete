/**
 * A paleta clara creme/bege do app do Projeto Turing (redesign 2026-11-22),
 * alinhada ao tema claro do PDV e ao app do dono.
 *
 * Mantém EXATAMENTE as mesmas chaves de sempre porque `dono/tema.ts` valida
 * sua paleta com `satisfies Paleta` a partir deste objeto e `ui.tsx` constrói
 * o `ProvedorDeTema` sobre ele.
 */
export const cores = {
  /** Fundo creme quente de todo o aplicativo. */
  fundo: '#F4F6F9',
  /** Cartões principais elevados em branco limpo. */
  superficie: '#FFFFFF',
  /** Controles, pílulas inativas, campos e superfícies secundárias em pedra suave. */
  superficie2: '#E8EDF3',
  /** Contorno e divisórias suaves em tom areia. */
  borda: '#DDE3EA',

  /** Tipografia principal em preto carvão. */
  texto: '#151821',
  /** Tipografia secundária. */
  textoFraco: '#5C6270',
  /** Rótulos auxiliares e placeholders. */
  textoFraquissimo: '#8B91A0',

  /** Laranja da marca: botões primários, pílula ativa e foco. */
  acento: '#2563EB',
  /** Texto sobre o laranja primário. */
  acentoTexto: '#FFFFFF',
  /** Laranja queimado de alto contraste para links e textos sobre fundo claro. */
  destaque: '#1D4ED8',
  /** Fundo suave para pílulas selecionadas e destaques claros. */
  acentoSuave: '#DBEAFE',
  textoSobreSuave: '#1E40AF',

  /** Verde semântico: livre / positivo / tudo certo. */
  sucesso: '#16A34A',
  /** Vermelho semântico: ocupada / erro / em aberto. */
  perigo: '#DC2626',
  /** Âmbar de alto contraste para "deu, mas olha isso": falha de impressão (nunca vermelho). */
  aviso: '#B45309',

  /** Mesa ocupada: fundo vermelho suave, borda vibrante e tag forte para achar de longe. */
  mesaOcupadaFundo: '#FEF2F2',
  mesaOcupadaBorda: '#EF4444',
  mesaOcupadaTag: '#B91C1C',
  /** Mesa livre: cartão branco limpo. */
  mesaFundo: '#FFFFFF',
} as const;

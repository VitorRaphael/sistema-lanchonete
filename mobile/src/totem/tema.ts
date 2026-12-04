/**
 * Paleta clara e neutra do Totem, a mesma do caixa: fundo cinza-frio, cartões
 * brancos, azul como destaque principal e verde-água como secundário.
 *
 * As chaves `laranja*` e `roxo*` são nomes herdados do Sistema PDV e hoje
 * guardam o azul e o verde-água; trocar os nomes é uma limpeza para depois.
 */

export const temaTotem = {
  /** Fundo principal bege quente (alinhado ao Dono, Atendente e PDV). */
  fundo: '#F4F6F9',
  /** Cartões, caixas e teclas em branco puro. */
  superficie: '#FFFFFF',
  /** Bandejas, controles secundários e áreas de apoio em pedra quente. */
  superficieSuave: '#E8EDF3',
  /** Superfície secundária mais leve para campos e blocos internos. */
  superficiePedra: '#EEF2F6',
  /** Bordas suaves dos cartões e divisórias. */
  borda: '#DDE3EA',
  /** Bordas nítidas para teclas do teclado virtual. */
  bordaTecla: '#CBD5E1',

  /** Tipografia em preto carvão e cinzas legíveis. */
  texto: '#151821',
  textoSecundario: '#4B5563',
  textoFraco: '#6B7280',

  /** Cor PRINCIPAL de destaque (azul). */
  laranja: '#2563EB',
  laranjaEscuro: '#1D4ED8',
  laranjaTexto: '#1E40AF',
  laranjaSuave: '#DBEAFE',
  laranjaBorda: '#93C5FD',

  /** Cor SECUNDÁRIA de destaque (verde-água). */
  roxo: '#0F766E',
  roxoEscuro: '#115E59',
  roxoSuave: '#CCFBF1',
  roxoBorda: '#99F6E4',

  amarelo: '#FACC15',

  azul: '#2563EB',
  azulSuave: '#EFF6FF',

  /** Verde semântico: confirmação e sucesso. */
  verde: '#16A34A',
  verdeSuave: '#DCFCE7',

  /** Vermelho semântico: remoção e erro. */
  perigo: '#DC2626',
  perigoSuave: '#FEF2F2',

  /** Âmbar semântico: aviso de falha de impressão (nunca vermelho). */
  ambarFundo: '#FEF3C7',
  ambarBorda: '#F59E0B',
  ambarTexto: '#92400E',
} as const;

export type TipoConsumoTotem = 'LOCAL' | 'VIAGEM';

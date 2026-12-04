/**
 * Relógio de inatividade do totem: volta ao início e limpa o carrinho após
 * um período sem toque (90 s no cardápio/revisão, 20 s na confirmação).
 */

export const INATIVIDADE_CARDAPIO_MS = 40_000;
/**
 * Desde 2026-11-26 os 90 s se dividem em 75 s calados + 15 s de "Ainda está
 * aí?": quem só parou para pensar não perde o pedido montado sem aviso.
 */
export const INATIVIDADE_AVISO_MS = 30_000;
export const INATIVIDADE_CONTAGEM_MS = INATIVIDADE_CARDAPIO_MS - INATIVIDADE_AVISO_MS;
export const INATIVIDADE_CONFIRMADO_MS = 20_000;
export const INATIVIDADE_SAIDA_MS = 20_000;
export const POLL_SAUDE_FECHADO_MS = 15_000;

export type RelogioDeInatividade = {
  reiniciar(): void;
  parar(): void;
};

export function criarRelogioDeInatividade(
  tempoMs: number,
  aoExpirar: () => void,
): RelogioDeInatividade {
  let timer: ReturnType<typeof setTimeout> | null = null;

  function parar() {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  }

  function reiniciar() {
    parar();
    timer = setTimeout(() => {
      timer = null;
      aoExpirar();
    }, tempoMs);
  }

  return { reiniciar, parar };
}

/**
 * Controle de chave de idempotência para envios de pedido e pagamento.
 *
 * A chave nasce na primeira tentativa e é REAPROVEITADA em todo reenvio
 * enquanto a tentativa não for concluída ou alterada pelo usuário. Só muda
 * quando uma nova tentativa começa após `limpar()`.
 */

import { randomUUID } from 'expo-crypto';

export type ControleDeChave = {
  /** Devolve a chave da tentativa atual, gerando uma nova se ainda não houver. */
  obter(): string;
  /** Encerra a tentativa atual; o próximo `obter()` gera chave nova. */
  limpar(): void;
};

export function criarControleDeChave(gerar: () => string = randomUUID): ControleDeChave {
  let atual: string | null = null;
  return {
    obter() {
      if (atual === null) {
        atual = gerar();
      }
      return atual;
    },
    limpar() {
      atual = null;
    },
  };
}

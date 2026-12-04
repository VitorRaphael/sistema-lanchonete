/**
 * Chave UUID v4 por tentativa de pedido do totem.
 *
 * A chave nasce ao confirmar e é reaproveitada em todo reenvio da mesma
 * tentativa; só muda quando um novo pedido começa (`novoPedido()`).
 */

import { randomUUID } from 'expo-crypto';
import { criarControleDeChave } from '../idempotencia';

export type EnvioDoTotem = {
  chaveDaTentativa(): string;
  novoPedido(): void;
};

export function criarEnvioDoTotem(gerar: () => string = randomUUID): EnvioDoTotem {
  const controle = criarControleDeChave(gerar);
  return {
    chaveDaTentativa: () => controle.obter(),
    novoPedido: () => controle.limpar(),
  };
}

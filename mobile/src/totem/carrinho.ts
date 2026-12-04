/**
 * Estado puro do carrinho do totem: produto_id, quantidade, observacao e os
 * adicionais de cada linha.
 *
 * ZERO dinheiro aqui: nenhum preço, subtotal ou total é somado ou calculado
 * neste módulo. O valor exibido na revisão vem pronto de `POST /totem/previa`.
 */

import { AdicionalDoItem, ItemDoPedido } from '../contrato';

export const LIMITE_LINHAS_CARRINHO = 30;
export const LIMITE_QUANTIDADE_ITEM = 20;
export const LIMITE_OBSERVACAO_CHARS = 80;
/** Limites do contrato para os adicionais de um item (acima deles, 422). */
export const LIMITE_ADICIONAIS_POR_ITEM = 6;
export const LIMITE_QUANTIDADE_ADICIONAL = 5;

export type ItemDoCarrinho = {
  produto_id: number;
  quantidade: number;
  observacao: string;
  /** Por unidade do item, em ordem; vazio = item puro. */
  adicionais: AdicionalDoItem[];
};

function mesmosAdicionais(a: readonly AdicionalDoItem[], b: readonly AdicionalDoItem[]): boolean {
  if (a.length !== b.length) return false;
  const chave = (lista: readonly AdicionalDoItem[]) =>
    [...lista]
      .sort((x, y) => x.produto_id - y.produto_id)
      .map((x) => `${x.produto_id}:${x.quantidade}`)
      .join(',');
  return chave(a) === chave(b);
}

/** Só o que o contrato aceita: sem zeros, sem repetir, dentro dos limites. */
export function limparAdicionais(adicionais: readonly AdicionalDoItem[]): AdicionalDoItem[] {
  const vistos = new Set<number>();
  const limpos: AdicionalDoItem[] = [];
  for (const a of adicionais) {
    if (a.quantidade <= 0 || vistos.has(a.produto_id)) continue;
    vistos.add(a.produto_id);
    limpos.push({ produto_id: a.produto_id, quantidade: Math.min(a.quantidade, LIMITE_QUANTIDADE_ADICIONAL) });
  }
  return limpos.slice(0, LIMITE_ADICIONAIS_POR_ITEM);
}

/**
 * Põe uma unidade na sacola. Junta com a linha igual (mesmo produto, mesmos
 * adicionais, sem observação): dois "X-Tudo + Bacon" são uma linha de 2, mas
 * um X-Tudo puro e um com bacon são duas linhas — são dois preparos.
 */
export function adicionarItem(
  carrinho: readonly ItemDoCarrinho[],
  produtoId: number,
  adicionais: readonly AdicionalDoItem[] = [],
  observacao = '',
): ItemDoCarrinho[] {
  const extras = limparAdicionais(adicionais);
  const obs = observacao.slice(0, LIMITE_OBSERVACAO_CHARS);
  const indice = obs
    ? -1
    : carrinho.findIndex(
        (item) => item.produto_id === produtoId && !item.observacao && mesmosAdicionais(item.adicionais, extras),
      );
  if (indice >= 0) {
    const atual = carrinho[indice];
    const copia = [...carrinho];
    copia[indice] = { ...atual, quantidade: Math.min(atual.quantidade + 1, LIMITE_QUANTIDADE_ITEM) };
    return copia;
  }
  if (carrinho.length >= LIMITE_LINHAS_CARRINHO) {
    return [...carrinho];
  }
  return [...carrinho, { produto_id: produtoId, quantidade: 1, observacao: obs, adicionais: extras }];
}

/** Um item escolhido numa caixa da folha ("Coca Cola Lata" junto do lanche). */
export type Acompanhamento = { produto_id: number; quantidade: number };

/**
 * Os itens das caixas da folha entram como linhas próprias, cada um juntando
 * com a linha igual que já estiver na sacola.
 */
export function adicionarAcompanhamentos(
  carrinho: readonly ItemDoCarrinho[],
  acompanhamentos: readonly Acompanhamento[],
): ItemDoCarrinho[] {
  let atual = [...carrinho];
  for (const { produto_id, quantidade } of acompanhamentos) {
    for (let i = 0; i < Math.min(quantidade, LIMITE_QUANTIDADE_ITEM); i += 1) {
      atual = adicionarItem(atual, produto_id);
    }
  }
  return atual;
}

/** A folha reaberta para editar uma linha: troca produto, adicionais e observação, mantém a quantidade. */
export function substituirLinha(
  carrinho: readonly ItemDoCarrinho[],
  indice: number,
  produtoId: number,
  adicionais: readonly AdicionalDoItem[],
  observacao: string,
): ItemDoCarrinho[] {
  if (indice < 0 || indice >= carrinho.length) return [...carrinho];
  const copia = [...carrinho];
  copia[indice] = {
    ...copia[indice],
    produto_id: produtoId,
    adicionais: limparAdicionais(adicionais),
    observacao: observacao.slice(0, LIMITE_OBSERVACAO_CHARS),
  };
  return copia;
}

export function alterarQuantidade(
  carrinho: readonly ItemDoCarrinho[],
  indice: number,
  delta: number,
): ItemDoCarrinho[] {
  if (indice < 0 || indice >= carrinho.length) return [...carrinho];
  const nova = carrinho[indice].quantidade + delta;
  if (nova <= 0) {
    return carrinho.filter((_, i) => i !== indice);
  }
  const copia = [...carrinho];
  copia[indice] = {
    ...copia[indice],
    quantidade: Math.min(nova, LIMITE_QUANTIDADE_ITEM),
  };
  return copia;
}

export function definirObservacao(
  carrinho: readonly ItemDoCarrinho[],
  indice: number,
  observacao: string,
): ItemDoCarrinho[] {
  if (indice < 0 || indice >= carrinho.length) return [...carrinho];
  const copia = [...carrinho];
  copia[indice] = {
    ...copia[indice],
    observacao: observacao.slice(0, LIMITE_OBSERVACAO_CHARS),
  };
  return copia;
}

export function limparCarrinho(): ItemDoCarrinho[] {
  return [];
}

export function contarItens(carrinho: readonly ItemDoCarrinho[]): number {
  let totalUnidades = 0;
  for (const item of carrinho) {
    totalUnidades += item.quantidade;
  }
  return totalUnidades;
}

/**
 * O corpo do pedido. `adicionais` só vai quando há algum: o item puro sai
 * exatamente como antes da vitrine.
 */
export function paraItensDoPedido(carrinho: readonly ItemDoCarrinho[]): ItemDoPedido[] {
  return carrinho.map((item) => ({
    produto_id: item.produto_id,
    quantidade: item.quantidade,
    observacao: item.observacao.trim() || null,
    ...(item.adicionais.length > 0
      ? { adicionais: item.adicionais.map((a) => ({ produto_id: a.produto_id, quantidade: a.quantidade })) }
      : {}),
  }));
}

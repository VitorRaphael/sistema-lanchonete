/**
 * Porta do totem para o Núcleo, sobre `nucleo.ts`.
 */

import { ItemDoPedido, PedidoTotemAceito, PreviaTotem, RespostaOfertaTotem, Saude } from '../contrato';
import {
  Conexao,
  cardapio,
  criarPedidoTotem,
  fotosDoCardapio,
  ofertaTotem,
  previaTotem,
  sairTotem,
  saude as saudeDoNucleo,
  vitrineTotem,
} from '../nucleo';

export { cardapio, fotosDoCardapio, vitrineTotem };

export function saude(url: string): Promise<Saude> {
  return saudeDoNucleo(url);
}

export function previa(conexao: Conexao, itens: ItemDoPedido[]): Promise<PreviaTotem> {
  return previaTotem(conexao, itens);
}

/** A oferta do Finalizar (o Núcleo analisa a sacola e escolhe o complemento). */
export function oferta(conexao: Conexao, itens: ItemDoPedido[]): Promise<RespostaOfertaTotem> {
  return ofertaTotem(conexao, itens);
}

export function criarPedido(
  conexao: Conexao,
  chave: string,
  itens: ItemDoPedido[],
  extra?: { nome_cliente?: string; tipo_consumo?: 'LOCAL' | 'VIAGEM' },
): Promise<PedidoTotemAceito> {
  return criarPedidoTotem(conexao, {
    chave,
    itens,
    ...(extra?.nome_cliente ? { nome_cliente: extra.nome_cliente } : {}),
    ...(extra?.tipo_consumo ? { tipo_consumo: extra.tipo_consumo } : {}),
  });
}

export function sair(conexao: Conexao, senha: string): Promise<void> {
  return sairTotem(conexao, senha);
}

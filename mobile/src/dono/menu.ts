/**
 * O mapa do menu do dono (redesign 2026-11-22).
 *
 * Dado puro, sem React: a casca desenha a barra inferior e o hub Menu a partir
 * daqui, e o teste confere o mapa sem montar tela. Acrescentar uma ferramenta é
 * uma linha nova neste arquivo.
 *
 * A barra inferior tem quatro abas (decisão do Vitor, 2026-11-25):
 *   Visão Geral (`inicio`) · Bater Pedidos (`pedidos`) · Avisos (`avisos`) · Menu (`mais`).
 *
 * Tudo o que não está na barra (Vendas, Financeiro, Produtos, Funcionários,
 * Desempenho, Horários) fica a um toque pelo Menu e pelos atalhos da Visão
 * Geral, mantendo todas as telas da Fase 4 acessíveis.
 */

import type { NomeDoIcone } from '../telas/Icone';

export type IdDaFerramenta =
  | 'inicio'
  | 'estoque'
  | 'avisos'
  | 'caixa'
  | 'vendas'
  | 'produtos'
  | 'desempenho'
  | 'horarios';

export type Ferramenta = {
  id: IdDaFerramenta;
  rotulo: string;
  icone: NomeDoIcone;
  /** A linha de apoio nas listas de ferramentas. */
  descricao: string;
  /** Uma frase: a pergunta que a ferramenta responde. */
  pergunta: string;
  /** O que a tela mostra. */
  vaiMostrar: string[];
  /** De onde vêm os números (coleção do Firestore). */
  fonte: string;
};

export const FERRAMENTAS: readonly Ferramenta[] = [
  {
    id: 'inicio',
    rotulo: 'Visão Geral',
    icone: 'inicio',
    descricao: 'Como foi o dia e o mês',
    pergunta: 'Como foi o dia?',
    vaiMostrar: ['Faturamento, lucro, vendas, ticket médio e cancelamentos', 'Projeção mensal e insights'],
    fonte: 'metricas',
  },
  {
    id: 'estoque',
    rotulo: 'Estoque',
    icone: 'produtos',
    descricao: 'Saldo, mínimo e entrada de mercadoria',
    pergunta: 'O que está acabando?',
    vaiMostrar: ['Saldo de cada item vendido por unidade', 'O que está no mínimo ou esgotado', 'Entrada e ajuste como diferença (+24)'],
    fonte: 'demonstração neste celular (na loja, o caixa)',
  },
  {
    id: 'avisos',
    rotulo: 'Avisos',
    icone: 'alerta',
    descricao: 'Tudo o que aconteceu no caixa',
    pergunta: 'O que aconteceu no caixa?',
    vaiMostrar: [
      'Caixa aberto e fechado (certo, sobrando ou faltando)',
      'Sangrias, reforços e despesas',
      'Cada cancelamento: o quê, onde, quando, quem e por quê',
    ],
    fonte: 'avisos',
  },
  {
    id: 'caixa',
    rotulo: 'Financeiro',
    icone: 'financeiro',
    descricao: 'Confira se o dinheiro bateu',
    pergunta: 'O dinheiro bateu?',
    vaiMostrar: ['Turnos: esperado × contado, quebra e sobra', 'Sangrias, reforços e despesas'],
    fonte: 'turnos, movimentos',
  },
  {
    id: 'vendas',
    rotulo: 'Vendas',
    icone: 'tendencia',
    descricao: 'Todas as vendas do dia',
    pergunta: 'O que foi vendido?',
    vaiMostrar: ['Lista de vendas', 'Itens, pagamentos e cancelamentos com motivo'],
    fonte: 'vendas',
  },
  {
    id: 'produtos',
    rotulo: 'Produtos',
    icone: 'produtos',
    descricao: 'O que mais vende no período',
    pergunta: 'O que mais vende?',
    vaiMostrar: ['Ranking por quantidade vendida', 'Faturamento e fatia (%) de cada item'],
    fonte: 'metricas',
  },
  {
    id: 'desempenho',
    rotulo: 'Desempenho',
    icone: 'desempenho',
    descricao: 'Previsões e o que os números dizem',
    pergunta: 'O que fazer para vender mais?',
    vaiMostrar: ['Item mais vendido × mais lucrativo', 'Previsão da semana e do mês'],
    fonte: 'metricas',
  },
  {
    id: 'horarios',
    rotulo: 'Horários',
    icone: 'horarios',
    descricao: 'Quando a loja enche',
    pergunta: 'Quando a loja enche?',
    vaiMostrar: ['Pico por hora', 'Pico por dia da semana'],
    fonte: 'metricas',
  },
] as const;

/** As quatro abas da barra inferior: Visão Geral, Estoque, Avisos e Menu. */
export type IdDaAba = 'inicio' | 'estoque' | 'avisos' | 'mais';

export const ABAS_DA_BARRA: readonly { id: IdDaAba; rotulo: string; icone: NomeDoIcone }[] = [
  { id: 'inicio', rotulo: 'Visão Geral', icone: 'inicio' },
  { id: 'estoque', rotulo: 'Estoque', icone: 'produtos' },
  { id: 'avisos', rotulo: 'Avisos', icone: 'alerta' },
  { id: 'mais', rotulo: 'Menu', icone: 'menu' },
];

/** Qual aba da barra fica acesa quando a ferramenta `id` está aberta. */
export function abaDaFerramenta(id: IdDaFerramenta): IdDaAba {
  return ABAS_DA_BARRA.some((aba) => aba.id === id) ? (id as IdDaAba) : 'mais';
}

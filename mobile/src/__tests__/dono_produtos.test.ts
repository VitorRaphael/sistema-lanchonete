/**
 * O ranking de produtos no app. O que se prende: a ordem sai de um inteiro (o
 * app não compara dinheiro), produto sem custo fica fora do ranking de lucro,
 * e classe ou barra vindas tortas nunca rotulam nem estouram a tela.
 */

import { lerMetricasDoDia } from '../dono/metricas';
import {
  mostrarPorcentagem,
  ordenarPor,
} from '../dono/produtos';

const produto = (nome: string, extra: Record<string, unknown> = {}) => ({
  produto: nome,
  categoria: 'Lanches',
  quantidade: 1,
  faturamento: '10.00',
  lucro: '4.00',
  margem_pct: '40.0',
  participacao_pct: '10.0',
  itens_sem_custo: 0,
  classe: 'ESTRELA',
  pos_faturamento: 1,
  pos_quantidade: 1,
  pos_lucro: 1,
  barra_faturamento: 100,
  barra_quantidade: 100,
  barra_lucro: 100,
  ...extra,
});

const lido = (produtos: unknown[], extra = {}) =>
  lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00', por_produto: produtos, ...extra })!;

// Faturamento "999.00" de propósito na ÚLTIMA posição: se o app ordenasse pelo
// texto do dinheiro, a lista sairia diferente da posição que o PDV mandou.
const TRES = [
  produto('A', { pos_faturamento: 3, pos_quantidade: 2, pos_lucro: 2, faturamento: '999.00' }),
  produto('B', { pos_faturamento: 1, pos_quantidade: 3, pos_lucro: null, lucro: null, classe: 'SEM_CUSTO' }),
  produto('C', { pos_faturamento: 2, pos_quantidade: 1, pos_lucro: 1, faturamento: '5.00' }),
];

describe('lerMetricasDoDia: produtos e categorias', () => {
  it('lê o ranking com tudo o que o PDV calculou, dinheiro como texto', () => {
    const p = lido([produto('A')]).produtos[0];
    expect(p).toMatchObject({
      produto: 'A',
      faturamento: '10.00',
      lucro: '4.00',
      margemPct: '40.0',
      classe: 'ESTRELA',
      posFaturamento: 1,
      barraQuantidade: 100,
    });
  });

  it('classe desconhecida vira null, nunca um rótulo inventado', () => {
    expect(lido([produto('A', { classe: 'TALVEZ' })]).produtos[0].classe).toBeNull();
  });

  it('barra fora de 0–100 é travada', () => {
    const p = lido([produto('A', { barra_faturamento: 900, barra_lucro: -4 })]).produtos[0];
    expect([p.barraFaturamento, p.barraLucro]).toEqual([100, 0]);
  });

  it('produto sem nome ou faturamento é descartado; documento antigo não tem lista', () => {
    expect(lido([produto('A'), { quantidade: 3 }, null]).produtos).toHaveLength(1);
    expect(lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00' })!.produtos).toEqual([]);
  });

  it('lê categorias', () => {
    const m = lido([], {
      por_categoria: [
        { categoria: 'Lanches', produtos: 2, quantidade: 9, faturamento: '50.00', lucro: null, margem_pct: null, participacao_pct: '80.0', barra: 100 },
      ],
    });
    expect(m.categorias[0]).toMatchObject({ categoria: 'Lanches', lucro: null, barra: 100 });
  });
});

describe('ordenarPor', () => {
  const produtos = lido(TRES).produtos;

  it('ordena pela posição do PDV, não pelo valor em dinheiro', () => {
    expect(ordenarPor(produtos, 'faturamento').map((p) => p.produto)).toEqual(['B', 'C', 'A']);
    expect(ordenarPor(produtos, 'quantidade').map((p) => p.produto)).toEqual(['C', 'A', 'B']);
  });

  it('o ranking de lucro deixa de fora o produto sem custo', () => {
    expect(ordenarPor(produtos, 'lucro').map((p) => p.produto)).toEqual(['C', 'A']);
  });

  it('não altera a lista de entrada', () => {
    const antes = produtos.map((p) => p.produto);
    ordenarPor(produtos, 'lucro');
    expect(produtos.map((p) => p.produto)).toEqual(antes);
  });
});

describe('mostrarPorcentagem', () => {
  it('troca o ponto pela vírgula, só texto', () => {
    expect(mostrarPorcentagem('37.7')).toBe('37,7%');
    expect(mostrarPorcentagem(null)).toBe('—');
  });
});

/**
 * O pedido do app contra as regras do Firestore (`docs/nuvem/firestore.rules`).
 *
 * Não há emulador do Firestore aqui, e uma regra que recusa o pedido só aparece
 * quando o dono toca em "Quitar" — com o erro genérico de permissão. Então este
 * teste LÊ o arquivo de regras de verdade (a lista de campos e a expressão do
 * valor) e confere que o que o app envia passa nele, e que o adulterado não passa.
 * Se alguém mudar o pedido do app sem mudar as regras (ou o contrário), reprova aqui.
 */

import { readFileSync } from 'fs';
import { join } from 'path';

import { pedidoDeCadastro, pedidoDeDemissao } from '../dono/equipe';
import { MAXIMO_DE_DIGITOS, digitosParaValor, montarPedido } from '../dono/quitacao';

const REGRAS = readFileSync(join(__dirname, '..', '..', '..', 'docs', 'nuvem', 'firestore.rules'), 'utf-8');

function nomesDe(lista: string): string[] {
  const achado = new RegExp(`${lista}\\(\\[([\\s\\S]*?)\\]\\)`).exec(REGRAS);
  if (achado === null) throw new Error(`as regras não têm ${lista}([...])`);
  return [...achado[1].matchAll(/'([a-z_]+)'/g)].map((m) => m[1]);
}

const SO_ESTES = nomesDe('hasOnly');
const TODOS_ESTES = nomesDe('hasAll');
const FORMA_DO_VALOR = (() => {
  const achado = /matches\('([^']+)'\)/.exec(REGRAS);
  if (achado === null) throw new Error('as regras não conferem a forma do valor');
  return new RegExp(achado[1].replace(/\\\\/g, '\\')); // `\\.` na regra é `\.` na expressão
})();

/** O `allow create` de pedidos, traduzido linha a linha. Só o que as regras conferem. */
function passaNasRegras(p: Record<string, unknown>): boolean {
  const chaves = Object.keys(p);
  if (!chaves.every((c) => SO_ESTES.includes(c))) return false;
  if (!TODOS_ESTES.every((c) => chaves.includes(c))) return false;
  if (p.status !== 'PENDENTE' || p.tipo !== 'QUITACAO_CONSUMO') return false;
  if (!Number.isInteger(p.funcionario_id)) return false;
  if (typeof p.funcionario_nome !== 'string') return false;
  if (p.modo === 'TOTAL') return p.valor === null;
  if (p.modo === 'PARCIAL') return typeof p.valor === 'string' && FORMA_DO_VALOR.test(p.valor);
  return false;
}

const base = { funcionarioId: 7, funcionarioNome: 'Zé', email: 'dono@loja.com' };

function pedido(modo: 'TOTAL' | 'PARCIAL', digitos = '1250'): Record<string, unknown> {
  const r = montarPedido({ ...base, modo, digitos });
  if (!r.ok) throw new Error('pedido de teste inválido');
  return { ...r.pedido };
}

describe('o pedido que o app monta passa nas regras publicadas', () => {
  it('o arquivo de regras tem o que se espera', () => {
    expect(SO_ESTES).toEqual(
      expect.arrayContaining(['tipo', 'status', 'funcionario_id', 'funcionario_nome', 'modo', 'valor', 'criado_em', 'criado_por']),
    );
    expect(REGRAS).toMatch(/allow update, delete: if false;/);
    expect(REGRAS).toMatch(/request\.resource\.data\.status == 'PENDENTE'/);
  });

  it('total passa', () => expect(passaNasRegras(pedido('TOTAL'))).toBe(true));

  it('parcial passa', () => expect(passaNasRegras(pedido('PARCIAL', '1250'))).toBe(true));

  it('os campos do app são exatamente os que as regras listam: nem a mais, nem a menos', () => {
    expect(Object.keys(pedido('TOTAL')).sort()).toEqual([...SO_ESTES].sort());
  });

  it.each(['1', '5', '99', '100', '1250', '99999999', '00100'])('o valor parcial de %s dígitos passa', (d) => {
    expect(passaNasRegras(pedido('PARCIAL', d))).toBe(true);
  });

  it('o teto do teclado cabe na regra (R$ 999.999,99)', () => {
    const teto = digitosParaValor('9'.repeat(MAXIMO_DE_DIGITOS));
    expect(teto).toBe('999999.99');
    expect(FORMA_DO_VALOR.test(teto as string)).toBe(true);
  });
});

describe('o que as regras barram (e o app nunca monta)', () => {
  const quebra = (mudanca: Record<string, unknown>, modo: 'TOTAL' | 'PARCIAL' = 'PARCIAL') =>
    passaNasRegras({ ...pedido(modo), ...mudanca });

  it('um pedido que já nasce aplicado ou recusado', () => {
    expect(quebra({ status: 'APLICADO' })).toBe(false);
    expect(quebra({ status: 'RECUSADO' })).toBe(false);
  });

  it('um campo a mais, que o PDV reservou para a resposta', () => {
    expect(quebra({ valor_aplicado: '10.00' })).toBe(false);
    expect(quebra({ saldo_depois: '0.00' })).toBe(false);
    expect(quebra({ motivo: 'x' })).toBe(false);
  });

  it('outro tipo de pedido', () => expect(quebra({ tipo: 'APAGAR_VENDA' })).toBe(false));

  it('funcionário que não é um número inteiro', () => {
    expect(quebra({ funcionario_id: '7' })).toBe(false);
    expect(quebra({ funcionario_id: 7.5 })).toBe(false);
  });

  it.each([
    ['número em vez de texto', 12.5],
    ['vírgula', '12,50'],
    ['sem centavos', '12'],
    ['um centavo só', '12.5'],
    ['três casas', '12.505'],
    ['acima do teto de 6 dígitos', '1234567.00'],
    ['negativo', '-5.00'],
    ['com espaço', ' 12.50'],
    ['vazio', ''],
    ['nulo no parcial', null],
  ])('valor parcial: %s', (_nome, valor) => expect(quebra({ valor })).toBe(false));

  it('total com valor, ou modo desconhecido', () => {
    expect(quebra({ valor: '10.00' }, 'TOTAL')).toBe(false);
    expect(quebra({ modo: 'QUASE' })).toBe(false);
  });

  it('sem um campo obrigatório', () => {
    const { funcionario_nome: _omitido, ...semNome } = pedido('TOTAL');
    expect(passaNasRegras(semNome)).toBe(false);
  });

  it('B8 (A4-S7): firestore.rules exige nome não vazio em FUNCIONARIO_CRIAR e tipa criado_em/criado_por como string', () => {
    expect(REGRAS).toMatch(/request\.resource\.data\.tipo != 'FUNCIONARIO_CRIAR'\s*\|\|\s*\('nome' in request\.resource\.data/);
    expect(REGRAS).toMatch(/request\.resource\.data\.nome\.size\(\) > 0/);
    expect(REGRAS).toMatch(/request\.resource\.data\.criado_em is string/);
    expect(REGRAS).toMatch(/request\.resource\.data\.criado_por is string/);

    const criar = pedidoDeCadastro(
      { nome: 'Ana', cargo: 'Garçom', telefone: '', turno: '' },
      'dono@loja.com',
      null,
    );
    expect(criar.ok).toBe(true);
    if (criar.ok) {
      expect(typeof criar.pedido.criado_em).toBe('string');
      expect(typeof criar.pedido.criado_por).toBe('string');
      expect(criar.pedido.nome?.length).toBeGreaterThan(0);
    }

    const demitir = pedidoDeDemissao(5, 'dono@loja.com');
    expect(typeof demitir.criado_em).toBe('string');
    expect(typeof demitir.criado_por).toBe('string');
  });
});

/**
 * Os Avisos do dono: leitura do documento e as regras de visto, apagado e filtro.
 */

import {
  Aviso,
  ESTADO_INICIAL,
  alternarSoNaoVistos,
  alternarTipo,
  apagar,
  filtrar,
  lerAviso,
  lerEstadoGuardado,
  marcarNaoVisto,
  marcarVistos,
  naoVistos,
  ordenar,
  quandoCurto,
  somente,
  verTodos,
} from '../dono/avisos';

jest.mock('@react-native-async-storage/async-storage', () =>
  jest.requireActual('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);

function aviso(id: string, tipo: Aviso['tipo'], quando: string): Aviso {
  const lido = lerAviso(id, { id, tipo, quando, titulo: `${tipo} ${id}` });
  if (lido === null) throw new Error('aviso torto no teste');
  return lido;
}

const LISTA = ordenar([
  aviso('a1', 'ABERTURA', '2026-11-25T08:00:00'),
  aviso('s1', 'SANGRIA', '2026-11-25T12:00:00'),
  aviso('c1', 'CANCELAMENTO', '2026-11-25T13:10:00'),
  aviso('f1', 'FECHAMENTO', '2026-11-25T23:00:00'),
]);

describe('lerAviso', () => {
  test('lê o cancelamento completo, como o PDV publica', () => {
    const lido = lerAviso('aviso_cancelamento-9', {
      id: 'aviso_cancelamento-9',
      tipo: 'CANCELAMENTO',
      quando: '2026-11-25T13:10:00',
      titulo: 'Cancelamento · Mesa 07',
      texto: '3x X-Burger',
      quem: 'Gerente',
      valor: '30.00',
      motivo: 'Cliente desistiu',
      origem: 'Mesa 07',
      escopo: 'ITENS',
      itens: [{ produto: 'X-Burger', quantidade: 3, valor: '30.00' }],
    });
    expect(lido).toMatchObject({
      titulo: 'Cancelamento · Mesa 07',
      motivo: 'Cliente desistiu',
      escopo: 'ITENS',
      itens: [{ produto: 'X-Burger', quantidade: 3, valor: '30.00' }],
    });
  });

  test('tipo desconhecido ou campo faltando é ignorado, sem quebrar a lista', () => {
    expect(lerAviso('x', { tipo: 'NOVIDADE', quando: '2026-11-25T08:00:00', titulo: 't' })).toBeNull();
    expect(lerAviso('x', { tipo: 'SANGRIA', titulo: 't' })).toBeNull();
    expect(lerAviso('x', null)).toBeNull();
  });
});

describe('a caixa de entrada', () => {
  test('o mais recente vem primeiro', () => {
    expect(LISTA.map((a) => a.id)).toEqual(['f1', 'c1', 's1', 'a1']);
  });

  test('conta os não vistos e marca como visto e não visto', () => {
    expect(naoVistos(LISTA, ESTADO_INICIAL)).toBe(4);
    const visto = marcarVistos(ESTADO_INICIAL, ['f1', 'c1']);
    expect(naoVistos(LISTA, visto)).toBe(2);
    expect(naoVistos(LISTA, marcarNaoVisto(visto, 'c1'))).toBe(3);
  });

  test('apagar some com o aviso e ele não conta mais', () => {
    const estado = apagar(ESTADO_INICIAL, ['c1', 's1']);
    expect(filtrar(LISTA, estado).map((a) => a.id)).toEqual(['f1', 'a1']);
    expect(naoVistos(LISTA, estado)).toBe(2);
  });

  test('"só cancelamentos", depois acrescentar fechamento, depois ver todos', () => {
    let estado = somente(ESTADO_INICIAL, 'CANCELAMENTO');
    expect(filtrar(LISTA, estado).map((a) => a.id)).toEqual(['c1']);
    estado = alternarTipo(estado, 'FECHAMENTO');
    expect(filtrar(LISTA, estado).map((a) => a.id)).toEqual(['f1', 'c1']);
    estado = alternarTipo(estado, 'CANCELAMENTO');
    expect(filtrar(LISTA, estado).map((a) => a.id)).toEqual(['f1']);
    expect(filtrar(LISTA, verTodos(estado))).toHaveLength(4);
  });

  test('"só não vistos" esconde o que já foi lido', () => {
    const estado = alternarSoNaoVistos(marcarVistos(ESTADO_INICIAL, ['a1']));
    expect(filtrar(LISTA, estado).map((a) => a.id)).toEqual(['f1', 'c1', 's1']);
  });

  test('o que está guardado no celular volta igual, e lixo volta ao começo', () => {
    const estado = somente(apagar(marcarVistos(ESTADO_INICIAL, ['a1']), ['s1']), 'SANGRIA');
    expect(lerEstadoGuardado(JSON.stringify(estado))).toEqual(estado);
    expect(lerEstadoGuardado('{torto')).toEqual(ESTADO_INICIAL);
    expect(lerEstadoGuardado(null)).toEqual(ESTADO_INICIAL);
  });

  test('a hora sai curta, como a da loja', () => {
    expect(quandoCurto('2026-11-25T18:30:00')).toBe('25/11 18:30');
  });
});

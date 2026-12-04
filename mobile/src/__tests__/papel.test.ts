/**
 * O papel guardado do aparelho — V2 Fase 4.
 *
 * O que importa aqui é a abertura do app não piorar para o garçom: quem já
 * escolheu não é perguntado de novo, e o que está na gaveta nunca manda o app
 * para uma tela que ele não tem.
 */

import { esquecerPapel, guardarPapel, papelGuardado } from '../papel';

const mockGaveta = new Map<string, string>();

jest.mock('expo-secure-store', () => ({
  setItemAsync: (chave: string, valor: string) => {
    mockGaveta.set(chave, valor);
    return Promise.resolve();
  },
  getItemAsync: (chave: string) => Promise.resolve(mockGaveta.get(chave) ?? null),
  deleteItemAsync: (chave: string) => {
    mockGaveta.delete(chave);
    return Promise.resolve();
  },
}));

beforeEach(() => mockGaveta.clear());

it('aparelho novo não tem papel', async () => {
  await expect(papelGuardado()).resolves.toBeNull();
});

it('guarda e lê os três papéis (atendente, dono e totem)', async () => {
  await guardarPapel('atendente');
  await expect(papelGuardado()).resolves.toBe('atendente');

  await guardarPapel('dono');
  await expect(papelGuardado()).resolves.toBe('dono');

  await guardarPapel('totem');
  await expect(papelGuardado()).resolves.toBe('totem');
});

it('esquecer devolve o aparelho à pergunta', async () => {
  await guardarPapel('dono');
  await esquecerPapel();
  await expect(papelGuardado()).resolves.toBeNull();
});

it('papel desconhecido na gaveta vira null', async () => {
  // Um app futuro pode guardar um terceiro papel. Esta versão não tem tela
  // para ele, e confiar na palavra levaria o app a uma tela que não existe.
  mockGaveta.set('papel_do_aparelho', 'cozinheiro');
  await expect(papelGuardado()).resolves.toBeNull();
});

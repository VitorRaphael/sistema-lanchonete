/**
 * Quem está atendendo, guardado no aparelho (B2.2).
 *
 * A escolha mora na mesma gaveta do pareamento e vive o mesmo tempo que ele:
 * desparear apaga, parear de novo (outro caixa, outra equipe) apaga. O que
 * está na gaveta sem a forma certa nunca vira um atendente inventado.
 */

import {
  atendenteGuardado,
  esquecer,
  esquecerAtendente,
  guardar,
  guardarAtendente,
  recuperar,
} from '../pareamento';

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

const CAIXA_A = { conexao: { url: 'http://192.168.0.12:8000', token: 'tok-a' }, papel: 'atendente' as const };
const CAIXA_B = { conexao: { url: 'http://192.168.0.40:8001', token: 'tok-b' }, papel: 'atendente' as const };

beforeEach(() => mockGaveta.clear());

it('aparelho que nunca escolheu não tem atendente', async () => {
  await expect(atendenteGuardado()).resolves.toBeNull();
});

it('guarda e lê quem está atendendo (id e nome)', async () => {
  await guardarAtendente({ id: 7, nome: 'Zé' });
  await expect(atendenteGuardado()).resolves.toEqual({ id: 7, nome: 'Zé' });

  await guardarAtendente({ id: 3, nome: 'Bia' });
  await expect(atendenteGuardado()).resolves.toEqual({ id: 3, nome: 'Bia' });
});

it('desparear apaga a escolha junto com o pareamento', async () => {
  await guardar(CAIXA_A);
  await guardarAtendente({ id: 7, nome: 'Zé' });

  await esquecer();

  await expect(atendenteGuardado()).resolves.toBeNull();
  await expect(recuperar()).resolves.toBeNull();
});

it('parear de novo (trocar de caixa) apaga a escolha: a equipe pode ser outra', async () => {
  await guardar(CAIXA_A);
  await guardarAtendente({ id: 7, nome: 'Zé' });

  await guardar(CAIXA_B);

  await expect(atendenteGuardado()).resolves.toBeNull();
  await expect(recuperar()).resolves.toEqual({ conexao: CAIXA_B.conexao });
});

it('esquecer só o atendente mantém o pareamento', async () => {
  await guardar(CAIXA_A);
  await guardarAtendente({ id: 7, nome: 'Zé' });

  await esquecerAtendente();

  await expect(atendenteGuardado()).resolves.toBeNull();
  await expect(recuperar()).resolves.toEqual({ conexao: CAIXA_A.conexao });
});

it.each([
  ['texto que não é JSON', 'Zé'],
  ['id em texto', JSON.stringify({ id: '7', nome: 'Zé' })],
  ['sem nome', JSON.stringify({ id: 7 })],
  ['nome vazio', JSON.stringify({ id: 7, nome: '' })],
  ['nulo', 'null'],
])('o que está na gaveta sem a forma certa vira null (%s)', async (_caso, bruto) => {
  mockGaveta.set('atendente_escolhido', bruto);
  await expect(atendenteGuardado()).resolves.toBeNull();
});

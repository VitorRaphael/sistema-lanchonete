/**
 * A sessão do dono — V2 Fase 4.
 *
 * O `firebase/auth` é substituído por um dublê: o que interessa aqui é o que o
 * dono LÊ quando o login não passa, e o que o app manda para o Firebase. Subir
 * SDK de verdade exigiria rede e um projeto, e não cobriria nenhuma das duas
 * coisas melhor.
 */

import { entrar, mensagemDoErroDeLogin, donoDoUsuario } from '../dono/sessao';

const mockAssinar = jest.fn();

jest.mock('firebase/auth', () => ({
  signInWithEmailAndPassword: (...args: unknown[]) => mockAssinar(...args),
  signOut: jest.fn(),
  onAuthStateChanged: jest.fn(),
}));

const AUTH = {} as never;

beforeEach(() => mockAssinar.mockReset());

describe('mensagemDoErroDeLogin', () => {
  it('não diz qual dos dois estava errado', () => {
    // O Firebase unifica e-mail inexistente e senha errada de propósito —
    // separar os dois entrega a lista de quem tem conta. A frase respeita isso.
    const frase = mensagemDoErroDeLogin({ code: 'auth/invalid-credential' });
    expect(frase).toBe('E-mail ou senha não conferem.');
    expect(frase.toLowerCase()).not.toContain('não existe');
  });

  it('avisa que o bloqueio tem espera, em vez de convidar a tentar de novo', () => {
    expect(mensagemDoErroDeLogin({ code: 'auth/too-many-requests' })).toContain(
      'Espere alguns minutos',
    );
  });

  it('diz que a falta de internet é só do app do dono', () => {
    // A regra que não cai do projeto: o caixa nunca depende da internet. Quem
    // lê esta frase não pode concluir que a loja parou.
    expect(mensagemDoErroDeLogin({ code: 'auth/network-request-failed' })).toContain(
      'o caixa da loja não',
    );
  });

  it('aponta o projeto quando o provedor de e-mail está desligado', () => {
    expect(mensagemDoErroDeLogin({ code: 'auth/operation-not-allowed' })).toContain(
      'não está ligado',
    );
  });

  it('tem frase para o que não conhece, inclusive para o que não é erro do SDK', () => {
    expect(mensagemDoErroDeLogin({ code: 'auth/coisa-nova' })).toBe(
      'Não foi possível entrar. Tente de novo em instantes.',
    );
    expect(mensagemDoErroDeLogin(new Error('boom'))).toBe(
      'Não foi possível entrar. Tente de novo em instantes.',
    );
    expect(mensagemDoErroDeLogin(null)).toBe(
      'Não foi possível entrar. Tente de novo em instantes.',
    );
  });
});

describe('entrar', () => {
  it('normaliza o e-mail e não toca na senha', async () => {
    mockAssinar.mockResolvedValue({ user: { uid: 'u1', email: 'dono@loja.com' } });

    const resultado = await entrar(AUTH, '  Dono@Loja.COM ', '  senha com espaço  ');

    expect(mockAssinar).toHaveBeenCalledWith(AUTH, 'dono@loja.com', '  senha com espaço  ');
    expect(resultado).toEqual({ ok: true, dono: { uid: 'u1', email: 'dono@loja.com' } });
  });

  it('devolve a mensagem traduzida em vez de levantar', async () => {
    // A tela de login chama isto direto do toque no botão: uma exceção aqui
    // deixaria o botão girando para sempre.
    mockAssinar.mockRejectedValue({ code: 'auth/invalid-email' });

    await expect(entrar(AUTH, 'não-é-email', 'x')).resolves.toEqual({
      ok: false,
      mensagem: 'Este e-mail não é válido.',
    });
  });
});

describe('donoDoUsuario', () => {
  it('fecha o caso do e-mail nulo sem quebrar a tela', () => {
    // O tipo do SDK permite `email: null` (conta de telefone ou anônima). Não
    // acontece aqui, porque a única porta é e-mail e senha — mas um `null`
    // chegando ao `<Text>` do cabeçalho seria uma tela quebrada.
    expect(donoDoUsuario({ uid: 'u9', email: null } as never)).toEqual({
      uid: 'u9',
      email: '',
    });
  });
});

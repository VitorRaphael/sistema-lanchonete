/**
 * A senha de 4 ou 6 dígitos do app do dono. O que se prende: nunca guardar a
 * senha em claro, a trava por tentativas (4 dígitos são só 10 mil combinações),
 * e que registro corrompido não tranca o dono para fora.
 */

import {
  Dependencias,
  RODADAS,
  TENTATIVAS_ANTES_DA_TRAVA,
  cadastrar,
  conferir,
  esquecer,
  recusaDoFormato,
  segundosDeTrava,
  tamanhoCadastrado,
  textoDaTrava,
} from '../dono/senha';

jest.mock('expo-crypto', () => ({
  getRandomBytesAsync: jest.fn(),
  digestStringAsync: jest.fn(),
  CryptoDigestAlgorithm: { SHA256: 'SHA-256' },
}));
jest.mock('../cofre', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

/** Um resumo opaco e determinístico (não é SHA-256, e não precisa ser): o importante é NÃO
 * deixar o texto à vista, senão o teste de "nunca guarda a senha" não provaria nada. */
function resumoFalso(texto: string): string {
  let a = 2166136261;
  let b = 5381;
  for (const c of texto) {
    a = Math.imul(a ^ c.charCodeAt(0), 16777619) >>> 0;
    b = (Math.imul(b, 33) ^ c.charCodeAt(0)) >>> 0;
  }
  return a.toString(16).padStart(8, '0') + b.toString(16).padStart(8, '0');
}

/** Um cofre e um relógio de mentira. */
function ambiente() {
  const gaveta = new Map<string, string>();
  let relogio = 1_000_000;
  let sorteio = 0;
  const dep: Dependencias = {
    ler: async (c) => gaveta.get(c) ?? null,
    gravar: async (c, v) => void gaveta.set(c, v),
    apagar: async (c) => void gaveta.delete(c),
    sal: async () => `sal${++sorteio}`,
    sha256: async (t) => resumoFalso(t),
    agora: () => relogio,
  };
  return { dep, gaveta, avancar: (s: number) => void (relogio += s * 1000) };
}

const UID = 'dono123';

describe('recusaDoFormato', () => {
  it.each(['5937', '482915', '1357', '0852'])('aceita %s', (s) => expect(recusaDoFormato(s)).toBeNull());

  it.each(['', '123', '12345', '1234567', 'abcd', '12a4', '12 4', '٣٤٥٦', '12.4'])(
    'recusa o formato de %p',
    (s) => expect(recusaDoFormato(s)).toBe('Use 4 ou 6 dígitos, só números.'),
  );

  it.each(['1111', '0000', '999999'])('recusa o número repetido %s', (s) =>
    expect(recusaDoFormato(s)).toMatch(/repetido/),
  );

  it.each(['1234', '4321', '3456', '234567', '987654', '0123'])('recusa a sequência %s', (s) =>
    expect(recusaDoFormato(s)).toMatch(/sequência/),
  );
});

describe('trava por tentativas', () => {
  it('só trava depois de 5 erros seguidos, e dobra a cada erro, com teto', () => {
    expect([0, 1, 4].map(segundosDeTrava)).toEqual([0, 0, 0]);
    expect([5, 6, 7, 8].map(segundosDeTrava)).toEqual([30, 60, 120, 240]);
    expect(segundosDeTrava(30)).toBe(15 * 60);
  });

  it('o tempo vira palavras', () => {
    expect([30, 60, 270, 900].map(textoDaTrava)).toEqual(['30 s', '1 min', '4 min 30 s', '15 min']);
  });
});

describe('cadastrar', () => {
  it('guarda só o resumo com sal, nunca a senha', async () => {
    const { dep, gaveta } = ambiente();
    expect(await cadastrar(UID, '5937', dep)).toEqual({ ok: true });

    const guardado = [...gaveta.values()][0];
    expect(guardado).not.toContain('5937');
    const r = JSON.parse(guardado);
    expect(r).toMatchObject({ versao: 1, tamanho: 4, sal: 'sal1', falhas: 0, travadoAte: null });
    expect(r.resumo).toMatch(/^[0-9a-f]{16}$/);
    expect(await tamanhoCadastrado(UID, dep)).toBe(4);
  });

  it('recusa senha fraca ou torta sem guardar nada', async () => {
    const { dep, gaveta } = ambiente();
    const r = await cadastrar(UID, '1234', dep);
    expect(r.ok).toBe(false);
    expect(gaveta.size).toBe(0);
    expect(await tamanhoCadastrado(UID, dep)).toBeNull();
  });

  it('aceita 6 dígitos', async () => {
    const { dep } = ambiente();
    await cadastrar(UID, '482915', dep);
    expect(await tamanhoCadastrado(UID, dep)).toBe(6);
  });

  it('cada cadastro sorteia um sal novo', async () => {
    const { dep, gaveta } = ambiente();
    await cadastrar(UID, '5937', dep);
    const primeiro = JSON.parse([...gaveta.values()][0]);
    await cadastrar(UID, '5937', dep);
    const segundo = JSON.parse([...gaveta.values()][0]);
    expect(segundo.sal).not.toBe(primeiro.sal);
    expect(segundo.resumo).not.toBe(primeiro.resumo);
  });

  it('duas contas no mesmo aparelho não dividem senha', async () => {
    const { dep } = ambiente();
    await cadastrar('conta-a', '5937', dep);
    expect(await conferir('conta-b', '5937', dep)).toEqual({ ok: false, motivo: 'SEM_SENHA' });
  });

  it('o resumo é repetido RODADAS vezes', async () => {
    const { dep } = ambiente();
    let chamadas = 0;
    const contando = { ...dep, sha256: async (t: string) => (chamadas++, resumoFalso(t)) };
    await cadastrar(UID, '5937', contando);
    expect(chamadas).toBe(RODADAS);
  });
});

describe('conferir', () => {
  it('senha certa libera', async () => {
    const { dep } = ambiente();
    await cadastrar(UID, '5937', dep);
    expect(await conferir(UID, '5937', dep)).toEqual({ ok: true });
  });

  it('senha errada diz quantas tentativas restam', async () => {
    const { dep } = ambiente();
    await cadastrar(UID, '5937', dep);
    expect(await conferir(UID, '0000', dep)).toEqual({ ok: false, motivo: 'ERRADA', restantes: 4 });
    expect(await conferir(UID, '0000', dep)).toEqual({ ok: false, motivo: 'ERRADA', restantes: 3 });
  });

  it('o quinto erro seguido trava, e durante a trava nem a senha certa entra', async () => {
    const { dep, avancar } = ambiente();
    await cadastrar(UID, '5937', dep);
    for (let i = 1; i < TENTATIVAS_ANTES_DA_TRAVA; i += 1) await conferir(UID, '0000', dep);
    expect(await conferir(UID, '0000', dep)).toEqual({ ok: false, motivo: 'TRAVADA', segundos: 30 });

    avancar(10);
    expect(await conferir(UID, '5937', dep)).toEqual({ ok: false, motivo: 'TRAVADA', segundos: 20 });

    avancar(21);
    expect(await conferir(UID, '5937', dep)).toEqual({ ok: true }); // a trava acabou
  });

  it('errar de novo depois da trava trava por mais tempo', async () => {
    const { dep, avancar } = ambiente();
    await cadastrar(UID, '5937', dep);
    for (let i = 0; i < TENTATIVAS_ANTES_DA_TRAVA; i += 1) await conferir(UID, '0000', dep);
    avancar(31);
    expect(await conferir(UID, '0000', dep)).toEqual({ ok: false, motivo: 'TRAVADA', segundos: 60 });
  });

  it('acertar zera as falhas', async () => {
    const { dep } = ambiente();
    await cadastrar(UID, '5937', dep);
    await conferir(UID, '0000', dep);
    await conferir(UID, '0000', dep);
    await conferir(UID, '5937', dep);
    expect(await conferir(UID, '0000', dep)).toEqual({ ok: false, motivo: 'ERRADA', restantes: 4 });
  });

  it('as falhas sobrevivem a fechar o app (ficam no cofre, não na memória)', async () => {
    const { dep } = ambiente();
    await cadastrar(UID, '5937', dep);
    for (let i = 0; i < TENTATIVAS_ANTES_DA_TRAVA - 1; i += 1) await conferir(UID, '0000', dep);
    // "reabre" o app: nada em memória além do cofre
    expect(await conferir(UID, '0000', dep)).toMatchObject({ motivo: 'TRAVADA' });
  });

  it('sem senha cadastrada não confere nada', async () => {
    const { dep } = ambiente();
    expect(await conferir(UID, '5937', dep)).toEqual({ ok: false, motivo: 'SEM_SENHA' });
  });
});

describe('registro ruim e esquecer', () => {
  it.each(['não é json', '{}', '{"versao":2}', '{"versao":1,"tamanho":5,"sal":"s","resumo":"r"}', 'null'])(
    'registro corrompido (%s) vira "sem senha" e deixa cadastrar outra',
    async (lixo) => {
      const { dep, gaveta } = ambiente();
      gaveta.set(`senha_do_dono_${UID}`, lixo);
      expect(await tamanhoCadastrado(UID, dep)).toBeNull();
      expect(await conferir(UID, '5937', dep)).toEqual({ ok: false, motivo: 'SEM_SENHA' });
      expect((await cadastrar(UID, '5937', dep)).ok).toBe(true);
      expect(await conferir(UID, '5937', dep)).toEqual({ ok: true });
    },
  );

  it('esquecer apaga a senha', async () => {
    const { dep, gaveta } = ambiente();
    await cadastrar(UID, '5937', dep);
    await esquecer(UID, dep);
    expect(gaveta.size).toBe(0);
    expect(await tamanhoCadastrado(UID, dep)).toBeNull();
  });

  it('uid com caracteres que o cofre não aceita vira chave válida', async () => {
    const { dep, gaveta } = ambiente();
    await cadastrar('a/b c@d', '5937', dep);
    expect([...gaveta.keys()][0]).toMatch(/^senha_do_dono_[A-Za-z0-9._-]+$/);
  });
});

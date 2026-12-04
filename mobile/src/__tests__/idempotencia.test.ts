import { criarControleDeChave } from '../idempotencia';

jest.mock('expo-crypto', () => {
  let n = 0;
  return {
    randomUUID: () => `uuid-${++n}`,
  };
});

describe('criarControleDeChave', () => {
  it('reaproveita a mesma chave em todos os reenvios da mesma tentativa', () => {
    const controle = criarControleDeChave();

    const primeira = controle.obter();
    const reenvio1 = controle.obter();
    const reenvio2 = controle.obter();

    expect(reenvio1).toBe(primeira);
    expect(reenvio2).toBe(primeira);
  });

  it('gera chave nova quando uma nova tentativa começa após limpar()', () => {
    let contador = 0;
    const controle = criarControleDeChave(() => `chave-${++contador}`);

    const primeira = controle.obter();
    controle.limpar();
    const segunda = controle.obter();

    expect(primeira).toBe('chave-1');
    expect(segunda).toBe('chave-2');
    expect(segunda).not.toBe(primeira);
  });
});

/**
 * "Bater Pedidos": como o app do dono acha o caixa sem QR (contrato, "Papel dono").
 */

import { Conexao, FalhaDoNucleo } from '../nucleo';
import {
  MENSAGEM_FORA_DA_REDE,
  MENSAGEM_SEM_CHAVE,
  PecasDaConexao,
  conectarNaLoja,
  lerChaveDaRede,
} from '../dono/redeLocal';

jest.mock('firebase/firestore', () => ({ doc: jest.fn(), getDoc: jest.fn() }));

const VELHA: Conexao = { url: 'http://192.168.0.12:8000', token: 'velho' };
const NOVA: Conexao = { url: 'http://192.168.0.40:8000', token: 'novo' };

function pecas(opcoes: {
  guardada?: Conexao | null;
  nuvem?: Conexao | null | 'sem_internet';
  responde?: (c: Conexao) => 'ok' | 'TOKEN' | 'SEM_REDE' | 'APP_VELHO';
}): PecasDaConexao & { guardar: jest.Mock } {
  return {
    guardada: async () => opcoes.guardada ?? null,
    daNuvem: async () => {
      if (opcoes.nuvem === 'sem_internet') throw new Error('offline');
      return opcoes.nuvem ?? null;
    },
    guardar: jest.fn().mockResolvedValue(undefined),
    testar: async (c) => {
      const r = (opcoes.responde ?? (() => 'ok'))(c);
      if (r !== 'ok') throw new FalhaDoNucleo(r, r);
    },
  };
}

describe('lerChaveDaRede', () => {
  test('aceita só http com IP de rede privada, como o QR', () => {
    expect(lerChaveDaRede({ url: 'http://192.168.0.12:8000', token: 't' })).toEqual({
      url: 'http://192.168.0.12:8000',
      token: 't',
    });
    expect(lerChaveDaRede({ url: 'https://exemplo.com', token: 't' })).toBeNull();
    expect(lerChaveDaRede({ url: 'http://8.8.8.8:8000', token: 't' })).toBeNull();
    expect(lerChaveDaRede({ url: 'http://192.168.0.12:8000', token: '' })).toBeNull();
    expect(lerChaveDaRede(null)).toBeNull();
  });
});

describe('conectarNaLoja', () => {
  test('a chave guardada que funciona nem consulta a nuvem', async () => {
    const daNuvem = jest.fn();
    const p = { ...pecas({ guardada: VELHA }), daNuvem };
    expect(await conectarNaLoja(p)).toEqual({ ok: true, conexao: VELHA });
    expect(daNuvem).not.toHaveBeenCalled();
  });

  test('primeira vez: pega na nuvem, testa e guarda — pareamento uma vez só', async () => {
    const p = pecas({ guardada: null, nuvem: NOVA });
    expect(await conectarNaLoja(p)).toEqual({ ok: true, conexao: NOVA });
    expect(p.guardar).toHaveBeenCalledWith(NOVA);
  });

  test('o caixa trocou a chave: a guardada é recusada e a da nuvem entra no lugar', async () => {
    const p = pecas({ guardada: VELHA, nuvem: NOVA, responde: (c) => (c.token === 'velho' ? 'TOKEN' : 'ok') });
    expect(await conectarNaLoja(p)).toEqual({ ok: true, conexao: NOVA });
    expect(p.guardar).toHaveBeenCalledWith(NOVA);
  });

  test('o roteador trocou o IP: a guardada não responde e a da nuvem tem o endereço novo', async () => {
    const p = pecas({ guardada: VELHA, nuvem: NOVA, responde: (c) => (c.url === VELHA.url ? 'SEM_REDE' : 'ok') });
    expect(await conectarNaLoja(p)).toEqual({ ok: true, conexao: NOVA });
  });

  test('fora da Wi-Fi da loja: diz que não está na rede da loja', async () => {
    const p = pecas({ guardada: VELHA, nuvem: VELHA, responde: () => 'SEM_REDE' });
    expect(await conectarNaLoja(p)).toEqual({ ok: false, motivo: 'fora_da_rede', mensagem: MENSAGEM_FORA_DA_REDE });
  });

  test('sem internet e sem rede da loja: a mesma mensagem, sem quebrar', async () => {
    const p = pecas({ guardada: VELHA, nuvem: 'sem_internet', responde: () => 'SEM_REDE' });
    expect((await conectarNaLoja(p)).ok).toBe(false);
  });

  test('o PDV ainda não publicou a chave', async () => {
    const p = pecas({ guardada: null, nuvem: null });
    expect(await conectarNaLoja(p)).toEqual({ ok: false, motivo: 'sem_chave', mensagem: MENSAGEM_SEM_CHAVE });
  });

  test('erro de regra do caixa (ex.: 409) ainda prova que a chave serve', async () => {
    const p = pecas({ guardada: VELHA, responde: () => 'ok' });
    p.testar = async () => {
      throw new FalhaDoNucleo('REGRA', 'Não há caixa aberto');
    };
    expect(await conectarNaLoja(p)).toEqual({ ok: true, conexao: VELHA });
  });

  test('caixa numa versão mais nova pede para atualizar o app', async () => {
    const p = pecas({ guardada: VELHA, responde: () => 'APP_VELHO' });
    expect(await conectarNaLoja(p)).toMatchObject({ ok: false, motivo: 'app_velho' });
  });
});

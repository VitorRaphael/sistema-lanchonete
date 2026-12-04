/**
 * A leitura do espelho pelo app do dono — V2 Fase 4.
 *
 * O `firebase/firestore` é um dublê. O que esta suíte prende é o que não se vê
 * numa tela que funciona: qual caminho é consultado, o que acontece quando a
 * conta não está ligada a loja nenhuma, e o dinheiro continuar sendo texto.
 */

import {
  lerRestauranteId,
  mensagemDoErroDaNuvem,
  resumoDoEspelho,
  vinculoDoDono,
} from '../dono/nuvem';

const mockPegarDoc = jest.fn();
const mockContar = jest.fn();
const mockPegarDocs = jest.fn();
/** Os caminhos pedidos, na ordem — é o que prova a coleção certa. */
const mockCaminhos: string[] = [];

jest.mock('firebase/firestore', () => ({
  doc: (_banco: unknown, ...partes: string[]) => ({ caminho: partes.join('/') }),
  collection: (_banco: unknown, caminho: string) => {
    mockCaminhos.push(caminho);
    return { caminho };
  },
  getDoc: (referencia: unknown) => mockPegarDoc(referencia),
  getCountFromServer: (referencia: { caminho: string }) => mockContar(referencia),
  getDocs: (consulta: unknown) => mockPegarDocs(consulta),
  query: (base: unknown, ...clausulas: unknown[]) => ({ base, clausulas }),
  orderBy: (campo: string, direcao: string) => ({ ordem: `${campo} ${direcao}` }),
  limit: (quantos: number) => ({ limite: quantos }),
}));

const BANCO = {} as never;

beforeEach(() => {
  mockPegarDoc.mockReset();
  mockContar.mockReset();
  mockPegarDocs.mockReset();
  mockCaminhos.length = 0;
});

describe('lerRestauranteId', () => {
  it('lê o campo que as regras do Firestore também leem', () => {
    expect(lerRestauranteId({ restaurante_id: 'foodtruck' })).toBe('foodtruck');
  });

  it('recusa ausente, vazio e do tipo errado', () => {
    expect(lerRestauranteId({})).toBeNull();
    expect(lerRestauranteId({ restaurante_id: '   ' })).toBeNull();
    expect(lerRestauranteId({ restaurante_id: 7 })).toBeNull();
    expect(lerRestauranteId(undefined)).toBeNull();
  });
});

describe('vinculoDoDono', () => {
  it('lê donos/{uid}', async () => {
    mockPegarDoc.mockResolvedValue({ exists: () => true, data: () => ({ restaurante_id: 'dev' }) });

    await expect(vinculoDoDono(BANCO, 'uid-7')).resolves.toEqual({
      ok: true,
      restauranteId: 'dev',
    });
    expect(mockPegarDoc).toHaveBeenCalledWith({ caminho: 'donos/uid-7' });
  });

  it('conta recém-criada sem vínculo diz o que fazer, com o uid no meio', async () => {
    // Este é o caso que acontece de verdade: a conta é criada no console e o
    // `donos/{uid}` fica esquecido. O uid na frase é o dado que a pessoa vai
    // precisar copiar para lá.
    mockPegarDoc.mockResolvedValue({ exists: () => false, data: () => undefined });

    const vinculo = await vinculoDoDono(BANCO, 'uid-7');
    expect(vinculo.ok).toBe(false);
    expect(vinculo.ok === false && vinculo.mensagem).toContain('donos/uid-7');
  });

  it('traduz a recusa da regra em vez de levantar', async () => {
    mockPegarDoc.mockRejectedValue({ code: 'permission-denied' });

    const vinculo = await vinculoDoDono(BANCO, 'uid-7');
    expect(vinculo.ok).toBe(false);
    expect(vinculo.ok === false && vinculo.mensagem).toContain('regras de segurança');
  });
});

describe('resumoDoEspelho', () => {
  function prepararContagens() {
    mockContar.mockImplementation(({ caminho }: { caminho: string }) => {
      const numeros: Record<string, number> = {
        'restaurantes/dev/vendas': 18,
        'restaurantes/dev/turnos': 5,
        'restaurantes/dev/movimentos': 4,
      };
      return Promise.resolve({ data: () => ({ count: numeros[caminho] }) });
    });
  }

  it('conta as três coleções do restaurante e traz a última venda', async () => {
    prepararContagens();
    mockPegarDocs.mockResolvedValue({
      docs: [
        {
          id: 'venda-17',
          data: () => ({ fechada_em: '2026-09-26T19:12:00', valor_total: '146.00', mesa: 12 }),
        },
      ],
    });

    const resumo = await resumoDoEspelho(BANCO, 'dev');

    // Os mesmos 18/5/4 que a prova da ligação de 2026-09-26 leu do outro lado.
    expect(resumo).toEqual({
      vendas: 18,
      turnos: 5,
      movimentos: 4,
      ultimaVenda: {
        id: 'venda-17',
        fechadaEm: '2026-09-26T19:12:00',
        valorTotal: '146.00',
        mesa: 12,
      },
    });
    expect(mockCaminhos).toEqual([
      'restaurantes/dev/vendas',
      'restaurantes/dev/turnos',
      'restaurantes/dev/movimentos',
      'restaurantes/dev/vendas',
    ]);
  });

  it('mantém o valor como o texto que o espelho gravou', async () => {
    prepararContagens();
    mockPegarDocs.mockResolvedValue({
      docs: [{ id: 'venda-1', data: () => ({ valor_total: '0.10', fechada_em: null, mesa: null }) }],
    });

    const resumo = await resumoDoEspelho(BANCO, 'dev');
    // `string`, e não `0.1`: é a regra que o espelho segue para o centavo não
    // virar 0.30000000000000004 no caminho (`nuvem/documentos.py`).
    expect(resumo.ultimaVenda?.valorTotal).toBe('0.10');
    expect(typeof resumo.ultimaVenda?.valorTotal).toBe('string');
    expect(resumo.ultimaVenda?.fechadaEm).toBeNull();
    expect(resumo.ultimaVenda?.mesa).toBeNull();
  });

  it('loja sem venda espelhada não é erro', async () => {
    prepararContagens();
    mockPegarDocs.mockResolvedValue({ docs: [] });

    const resumo = await resumoDoEspelho(BANCO, 'dev');
    expect(resumo.ultimaVenda).toBeNull();
    expect(resumo.vendas).toBe(18);
  });
});

describe('mensagemDoErroDaNuvem', () => {
  it('separa regra recusada de falta de conexão', () => {
    expect(mensagemDoErroDaNuvem({ code: 'permission-denied' })).toContain('recusou a leitura');
    // De novo a regra que não cai: ler a frase não pode dar a entender que a
    // loja parou de vender.
    expect(mensagemDoErroDaNuvem({ code: 'unavailable' })).toContain('caixa da loja segue vendendo');
  });

  it('diz "índice" quando o Firestore pede índice', () => {
    expect(mensagemDoErroDaNuvem({ code: 'failed-precondition' })).toContain('índice');
  });

  it('tem frase para o desconhecido', () => {
    expect(mensagemDoErroDaNuvem(new Error('boom'))).toBe(
      'Não foi possível ler os dados da loja agora.',
    );
  });
});

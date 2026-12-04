/**
 * Testes das telas do totem (FluxoDoTotem montado), no fluxo de 2026-11-26:
 *
 *   início (local/levar) → cardápio → [sugestão] → revisão → nome → confirmado
 *
 * Cobre: seções da vitrine e filtros; toque que adiciona direto ou abre a
 * folha; adicionais e "virar combo" indo no pedido; editar a linha pela
 * sacola; tela de sugestão só sem bebida; revisão com os valores da prévia;
 * nome no fim; mesma chave no reenvio e chave nova após editar; 409 sem caixa;
 * quiosque; saída; aviso "Ainda está aí?"; observação pelo teclado próprio; e
 * o Núcleo antigo, sem `/totem/vitrine`.
 */

import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Dimensions, StyleSheet } from 'react-native';

import { Cardapio, PedidoTotemAceito, PreviaTotem, Saude, VitrineTotem } from '../contrato';
import { FalhaDoNucleo } from '../nucleo';
import { FluxoDoTotem } from '../telas/totem/FluxoDoTotem';
import { AVISO_SEM_NOME } from '../telas/totem/TotemNome';

jest.mock('expo-crypto', () => {
  let n = 0;
  return {
    randomUUID: () => `uuid-totem-${++n}`,
  };
});

const mockNucleo = {
  saude: jest.fn(),
  cardapio: jest.fn(),
  vitrineTotem: jest.fn(),
  fotosDoCardapio: jest.fn(),
  previaTotem: jest.fn(),
  ofertaTotem: jest.fn(),
  criarPedidoTotem: jest.fn(),
  sairTotem: jest.fn(),
};

jest.mock('../nucleo', () => ({
  ...jest.requireActual('../nucleo'),
  saude: (...a: unknown[]) => mockNucleo.saude(...a),
  cardapio: (...a: unknown[]) => mockNucleo.cardapio(...a),
  vitrineTotem: (...a: unknown[]) => mockNucleo.vitrineTotem(...a),
  fotosDoCardapio: (...a: unknown[]) => mockNucleo.fotosDoCardapio(...a),
  previaTotem: (...a: unknown[]) => mockNucleo.previaTotem(...a),
  ofertaTotem: (...a: unknown[]) => mockNucleo.ofertaTotem(...a),
  criarPedidoTotem: (...a: unknown[]) => mockNucleo.criarPedidoTotem(...a),
  sairTotem: (...a: unknown[]) => mockNucleo.sairTotem(...a),
}));

const mockQuiosque = {
  ativarQuiosque: jest.fn().mockResolvedValue(undefined),
  desativarQuiosque: jest.fn().mockResolvedValue(undefined),
};

jest.mock('../totem/quiosque', () => ({
  ativarQuiosque: () => mockQuiosque.ativarQuiosque(),
  desativarQuiosque: () => mockQuiosque.desativarQuiosque(),
}));

const CONEXAO = { url: 'http://192.168.0.12:8000', token: 'tok-totem' };

const SAUDE_ABERTA: Saude = {
  versao_contrato: 1,
  loja: 'Scooby Lanches',
  pareado: true,
  caixa_aberto: true,
};

const produto = (extra: Partial<VitrineTotem['produtos'][number]> & { id: number; nome: string; preco: string }) => ({
  descricao: null,
  is_combo: false,
  foto: null,
  adicionais: [],
  combos: [],
  ...extra,
});

const VITRINE: VitrineTotem = {
  versao_contrato: 1,
  secoes: [
    {
      id: '1',
      nome: 'Lanches',
      filtros: [
        { id: 7, nome: 'Podrão', produto_ids: [10] },
        { id: 9, nome: 'Artesanais', produto_ids: [12] },
      ],
      produto_ids: [10, 12],
    },
    { id: '2', nome: 'Bebidas', filtros: [{ id: 1, nome: 'Refrigerantes', produto_ids: [20] }], produto_ids: [20] },
    { id: '3', nome: 'Combos', filtros: [{ id: 23, nome: 'Combos e Promoções', produto_ids: [30] }], produto_ids: [30] },
  ],
  produtos: [
    produto({
      id: 10,
      nome: 'X-Tudo',
      preco: '16.00',
      descricao: 'Pão, Hamburguer, Ovo e Bacon',
      foto: 'abc123',
      adicionais: [90, 91],
      combos: [{ produto_id: 30, economia: '4.00' }],
    }),
    produto({ id: 12, nome: 'Artesanal Bacon', preco: '23.00' }),
    produto({ id: 20, nome: 'Coca Cola Lata', preco: '8.00' }),
    produto({ id: 30, nome: 'X-Tudo + Fritas + Coca', preco: '30.00', is_combo: true, adicionais: [90, 91] }),
    produto({ id: 90, nome: 'Adicional - Bacon', preco: '2.50' }),
    produto({ id: 91, nome: 'Adicional - Ovo Extra', preco: '3.50' }),
  ],
  sugestoes: { secao_id: '2', produto_ids: [20] },
};

/** A segunda rodada: o X-Tudo abre "Turbine seu Lanche"; a jantinha, "Escolha sua bebida". */
const VITRINE_COM_COMPLEMENTOS: VitrineTotem = {
  ...VITRINE,
  secoes: [
    ...VITRINE.secoes,
    { id: '4', nome: 'Churrasco', filtros: [{ id: 26, nome: 'Jantinhas', produto_ids: [40] }], produto_ids: [40] },
  ],
  produtos: [
    ...VITRINE.produtos.map((p) => (p.id === 10 ? { ...p, complemento_id: 1 } : p)),
    produto({ id: 31, nome: 'Combo Fritas + Coca KS', preco: '14.00', is_combo: true }),
    produto({ id: 40, nome: 'Jantinha Grill 1 Espeto', preco: '26.00', complemento_id: 2 }),
  ],
  complementos: [
    {
      id: 1,
      titulo: 'Turbine seu Lanche',
      caixas: [
        { titulo: 'Combos', tipo: 'PRODUTOS', produto_ids: [31] },
        { titulo: 'Bebidas', tipo: 'PRODUTOS', produto_ids: [20] },
        { titulo: 'Adicionais', tipo: 'ADICIONAIS', produto_ids: [] },
      ],
    },
    { id: 2, titulo: 'Escolha sua bebida', caixas: [{ titulo: 'Bebidas', tipo: 'PRODUTOS', produto_ids: [20] }] },
  ],
};

const PREVIA: PreviaTotem = {
  versao_contrato: 1,
  linhas: [
    {
      produto_id: 10,
      nome: 'X-Tudo',
      quantidade: 1,
      unitario: '16.00',
      subtotal: '16.00',
      observacao: null,
      adicionais: [{ produto_id: 90, nome: 'Adicional - Bacon', quantidade: 1, unitario: '2.50', subtotal: '2.50' }],
    },
  ],
  total: '18.50',
};

const ACEITO = (extra: Partial<PedidoTotemAceito> = {}): PedidoTotemAceito => ({
  versao_contrato: 1,
  comanda_id: 99,
  numero: '017',
  total: '18.50',
  impressao: { sucesso: true, enfileirado: false, mensagem: null },
  ...extra,
});

async function montar(extra = {}) {
  const props = {
    conexao: CONEXAO,
    lojaInicial: 'Scooby Lanches',
    aoFalhar: jest.fn(),
    aoSair: jest.fn(),
    ...extra,
  };
  const resultado = await render(<FluxoDoTotem {...props} />);
  return { ...props, unmount: resultado.unmount };
}

async function digitarNoTecladoDoTotem(texto: string) {
  for (const ch of texto) {
    if (ch === ' ') {
      await fireEvent.press(screen.getByLabelText('Espaço'));
    } else {
      await fireEvent.press(screen.getByLabelText(`Tecla ${ch.toUpperCase()}`));
    }
  }
}

async function irParaCardapio(tipo: 'Consumir no local' | 'Para levar' = 'Consumir no local') {
  await fireEvent.press(await screen.findByLabelText(tipo));
  await screen.findByLabelText('Adicionar X-Tudo');
}

/** Põe um X-Tudo com 1 Bacon na sacola, pela folha. */
async function xTudoComBacon() {
  await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
  await fireEvent.press(await screen.findByLabelText('Adicionar Bacon'));
  await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));
}

/** Do cardápio (com bebida já na sacola, ou pulando a sugestão) até a tela do nome. */
async function finalizarAteONome({ pularSugestao = true } = {}) {
  await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
  if (pularSugestao) {
    await fireEvent.press(await screen.findByLabelText('Continuar sem adicionar'));
  }
  await fireEvent.press(await screen.findByLabelText('Continuar para o nome'));
  await screen.findByLabelText('Digite seu nome');
}

async function confirmarComNome(nome = 'Vitor') {
  await fireEvent.press(screen.getByLabelText('Digite seu nome'));
  await digitarNoTecladoDoTotem(nome);
  await fireEvent.press(screen.getByLabelText('Confirmar pedido'));
}

function telaDe(width: number, height: number) {
  const tela = { width, height, scale: 2, fontScale: 1 };
  Dimensions.set({ window: tela, screen: tela });
}

beforeEach(() => {
  // Padrão: o tablet deitado da loja. A tela estreita tem testes próprios.
  telaDe(1280, 800);
  jest.clearAllMocks();
  // `mockReset`, e não só `clear`: um `...Once` que sobrou de um teste não
  // pode responder no seguinte.
  Object.values(mockNucleo).forEach((m) => m.mockReset());
  mockNucleo.saude.mockResolvedValue(SAUDE_ABERTA);
  mockNucleo.vitrineTotem.mockResolvedValue(VITRINE);
  mockNucleo.fotosDoCardapio.mockResolvedValue({ versao_contrato: 1, fotos: {} });
  mockNucleo.previaTotem.mockResolvedValue(PREVIA);
  mockNucleo.criarPedidoTotem.mockResolvedValue(ACEITO());
  // O caixa da lanchonete não tem a rota da oferta: se o app a chamasse, daria 404. O app usa a sugestão fixa
  // da vitrine, e é esse caminho que os testes mais antigos conferem.
  mockNucleo.ofertaTotem.mockRejectedValue(new FalhaDoNucleo('SUMIU', 'Rota não encontrada.'));
});

describe('FluxoDoTotem', () => {
  it('exibe FECHADO quando saude.caixa_aberto é false', async () => {
    mockNucleo.saude.mockResolvedValue({ ...SAUDE_ABERTA, caixa_aberto: false });

    await montar();

    expect(await screen.findByText('Totem fechado no momento')).toBeTruthy();
    expect(mockNucleo.vitrineTotem).not.toHaveBeenCalled();
  });

  it('começa por local/levar, com a logo, e vai direto ao cardápio', async () => {
    await montar();
    expect(await screen.findByText('Onde você prefere comer?')).toBeTruthy();
    expect(screen.getByLabelText('Logo Scooby Lanches')).toBeTruthy();
    expect(screen.queryByLabelText('Digite seu nome')).toBeNull();

    await irParaCardapio('Para levar');
    expect(screen.getByText('🛍️ Para levar')).toBeTruthy();
  });

  it('na tela do nome o teclado já abre, e confirmar sem nome avisa em vez de ficar mudo', async () => {
    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();

    // Teclado aberto sem precisar tocar no campo
    expect(screen.getByLabelText('Teclado do totem')).toBeTruthy();
    expect(screen.queryByText(AVISO_SEM_NOME)).toBeNull();

    // O botão responde sem nome: explica o que falta e não envia nada
    await fireEvent.press(screen.getByLabelText('Confirmar pedido'));
    expect(screen.getByText(AVISO_SEM_NOME)).toBeTruthy();
    expect(mockNucleo.criarPedidoTotem).not.toHaveBeenCalled();

    // Começou a digitar, o aviso sai; com nome, o pedido vai
    await digitarNoTecladoDoTotem('Ana');
    expect(screen.queryByText(AVISO_SEM_NOME)).toBeNull();
    await fireEvent.press(screen.getByLabelText('Confirmar pedido'));
    expect(await screen.findByText('017')).toBeTruthy();
    expect(mockNucleo.criarPedidoTotem.mock.calls[0][1].nome_cliente).toBe('Ana');
  });

  it('percorre o pedido inteiro: adicional pela folha, sugestão, revisão, nome e confirmado', async () => {
    await montar();
    await irParaCardapio('Para levar');

    // Filtro dentro da seção
    await fireEvent.press(screen.getByLabelText('Filtro Artesanais'));
    expect(screen.queryByLabelText('Adicionar X-Tudo')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Filtro Todos'));

    // Adicionais não aparecem como produto na grade
    expect(screen.queryByLabelText('Adicionar Adicional - Bacon')).toBeNull();

    // O lanche com escolhas abre a folha; nada vem marcado
    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    expect(await screen.findByText('Turbine seu pedido')).toBeTruthy();
    expect(screen.getByText('+ R$ 2,50')).toBeTruthy();
    expect(screen.getByText('Adicionar ao pedido ✓')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Adicionar Bacon'));
    await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));

    // Sacola lateral: o adicional aparece embaixo do lanche, sem total
    expect(screen.getByText(/\+ Bacon/)).toBeTruthy();
    expect(screen.queryByText(/TOTAL/)).toBeNull();

    // Sem bebida: aparece a sugestão; continuar sem adicionar
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    expect(await screen.findByText('Que tal uma bebida?')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Continuar sem adicionar'));

    // Revisão com os valores da prévia e o adicional
    expect(await screen.findByText('Confira seu pedido')).toBeTruthy();
    expect(screen.getByText('+ 1x Bacon')).toBeTruthy();
    expect(screen.getByText('R$ 18,50')).toBeTruthy();
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 10, quantidade: 1, observacao: null, adicionais: [{ produto_id: 90, quantidade: 1 }] },
    ]);

    // Nome no fim, e o botão já envia
    await fireEvent.press(screen.getByLabelText('Continuar para o nome'));
    await confirmarComNome('Vitor');

    expect(await screen.findByText('017')).toBeTruthy();
    expect(screen.getByText('Pague no caixa dizendo este número')).toBeTruthy();
    expect(mockNucleo.criarPedidoTotem).toHaveBeenCalledWith(
      CONEXAO,
      expect.objectContaining({
        nome_cliente: 'Vitor',
        tipo_consumo: 'VIAGEM',
        itens: [{ produto_id: 10, quantidade: 1, observacao: null, adicionais: [{ produto_id: 90, quantidade: 1 }] }],
      }),
    );
  });

  it('"Turbine seu Lanche": caixas fechadas; adicional vira filho, bebida vira linha própria', async () => {
    mockNucleo.vitrineTotem.mockResolvedValue(VITRINE_COM_COMPLEMENTOS);
    await montar();
    await irParaCardapio();

    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    expect(await screen.findByText('Turbine seu Lanche')).toBeTruthy();
    // A descrição inteira embaixo da foto; as caixas substituem "virar combo".
    // (o cartão da grade corta em 1 linha; a folha, não).
    const descricoes = screen.getAllByText('Pão, Hamburguer, Ovo e Bacon');
    expect(descricoes.some((t) => t.props.numberOfLines === undefined)).toBe(true);
    expect(screen.queryByText('Quer virar combo?')).toBeNull();
    expect(screen.queryByLabelText('Adicionar Bacon')).toBeNull();
    expect(screen.getByText('2 opções')).toBeTruthy();

    // A folha tem altura fixa (a tela de 800 menos 2 × 24): abrir caixa não a estica.
    const alturaDaFolha = () => StyleSheet.flatten(screen.getByTestId('folha-do-produto').props.style).height;
    expect(alturaDaFolha()).toBe(752);
    await fireEvent.press(screen.getByLabelText('Abrir Adicionais'));
    expect(alturaDaFolha()).toBe(752);
    await fireEvent.press(screen.getByLabelText('Adicionar Bacon'));
    expect(screen.getByText('1 escolhido')).toBeTruthy();
    // Abrir outra caixa fecha a anterior.
    await fireEvent.press(screen.getByLabelText('Abrir Bebidas'));
    expect(screen.queryByLabelText('Adicionar Bacon')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Adicionar Coca Cola Lata'));
    await fireEvent.press(screen.getByLabelText('Adicionar Coca Cola Lata'));
    await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));

    // Já tem bebida: sem tela de sugestão.
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 10, quantidade: 1, observacao: null, adicionais: [{ produto_id: 90, quantidade: 1 }] },
      { produto_id: 20, quantidade: 2, observacao: null },
    ]);
  });

  it('a jantinha abre "Escolha sua bebida" direto, sem caixa para abrir', async () => {
    mockNucleo.vitrineTotem.mockResolvedValue(VITRINE_COM_COMPLEMENTOS);
    await montar();
    await irParaCardapio();

    await fireEvent.press(screen.getByLabelText('Seção Churrasco'));
    await fireEvent.press(await screen.findByLabelText('Adicionar Jantinha Grill 1 Espeto'));
    expect(await screen.findByText('Escolha sua bebida')).toBeTruthy();
    expect(screen.queryByLabelText('Abrir Bebidas')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Adicionar Coca Cola Lata'));
    await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 40, quantidade: 1, observacao: null },
      { produto_id: 20, quantidade: 1, observacao: null },
    ]);
  });

  it('editar o lanche pela sacola mostra só os adicionais, não as outras caixas', async () => {
    mockNucleo.vitrineTotem.mockResolvedValue(VITRINE_COM_COMPLEMENTOS);
    await montar();
    await irParaCardapio();
    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    await fireEvent.press(await screen.findByLabelText('Adicionar ao pedido'));

    await fireEvent.press(screen.getByLabelText('Editar X-Tudo'));
    expect(await screen.findByText('Adicionais')).toBeTruthy();
    expect(screen.queryByLabelText('Abrir Bebidas')).toBeNull();
    expect(screen.getByLabelText('Adicionar Bacon')).toBeTruthy();
  });

  it('o Finalizar não consulta oferta no caixa: usa a sugestão fixa da vitrine', async () => {
    await montar();
    await irParaCardapio();
    await xTudoComBacon();

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));

    expect(await screen.findByText('Que tal uma bebida?')).toBeTruthy();
    expect(mockNucleo.ofertaTotem).not.toHaveBeenCalled();
  });

  it('item sem escolhas entra direto; com bebida na sacola não há sugestão', async () => {
    await montar();
    await irParaCardapio();

    await fireEvent.press(screen.getByLabelText('Seção Bebidas'));
    await fireEvent.press(await screen.findByLabelText('Adicionar Coca Cola Lata'));
    expect(screen.queryByText('Turbine seu pedido')).toBeNull();
    expect(screen.getByText('Finalizar pedido (1) →')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    expect(await screen.findByText('Confira seu pedido')).toBeTruthy();
    expect(screen.queryByText('Que tal uma bebida?')).toBeNull();
  });

  it('a sugestão põe a bebida no pedido com um toque', async () => {
    await montar();
    await irParaCardapio();
    await xTudoComBacon();

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await fireEvent.press(await screen.findByLabelText('Adicionar Coca Cola Lata'));
    await fireEvent.press(screen.getByLabelText('Continuar'));

    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenLastCalledWith(CONEXAO, [
      expect.objectContaining({ produto_id: 10 }),
      { produto_id: 20, quantidade: 1, observacao: null },
    ]);
  });

  it('"virar combo" troca o lanche pelo combo e mostra a economia do Núcleo', async () => {
    await montar();
    await irParaCardapio();

    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    expect(await screen.findByText(/economize R\$ 4,00/)).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Virar combo X-Tudo + Fritas + Coca'));
    await fireEvent.press(screen.getByLabelText('Adicionar Ovo Extra'));
    await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await fireEvent.press(await screen.findByLabelText('Continuar sem adicionar'));
    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 30, quantidade: 1, observacao: null, adicionais: [{ produto_id: 91, quantidade: 1 }] },
    ]);
  });

  it('tocar na linha da sacola reabre a folha e salva a mudança na mesma linha', async () => {
    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await fireEvent.press(screen.getByLabelText('Aumentar X-Tudo'));

    await fireEvent.press(screen.getByLabelText('Editar X-Tudo'));
    await fireEvent.press(await screen.findByLabelText('Tirar Bacon'));
    await fireEvent.press(screen.getByLabelText('Adicionar Ovo Extra'));
    await fireEvent.press(screen.getByLabelText('Salvar alterações'));

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await fireEvent.press(await screen.findByLabelText('Continuar sem adicionar'));
    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 10, quantidade: 2, observacao: null, adicionais: [{ produto_id: 91, quantidade: 1 }] },
    ]);
  });

  it('mostra aviso âmbar em CONFIRMADO quando a via do cliente não imprimiu', async () => {
    mockNucleo.criarPedidoTotem.mockResolvedValue(
      ACEITO({ impressao: { sucesso: false, enfileirado: true, mensagem: 'Sem papel' } }),
    );

    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();
    await confirmarComNome();

    expect(await screen.findByText('017')).toBeTruthy();
    expect(screen.getByText(/via impressa não saiu/i)).toBeTruthy();
  });

  it('reenvia com a MESMA chave UUID após erro de rede ao confirmar', async () => {
    mockNucleo.criarPedidoTotem
      .mockRejectedValueOnce(new FalhaDoNucleo('SEM_REDE', 'Sem conexão com o caixa.'))
      .mockResolvedValueOnce(ACEITO());

    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();
    await confirmarComNome();

    expect(await screen.findByText('Sem conexão com o caixa.')).toBeTruthy();
    expect(screen.getByText('Tentar novamente')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Confirmar pedido'));

    expect(await screen.findByText('017')).toBeTruthy();
    const chave1 = mockNucleo.criarPedidoTotem.mock.calls[0][1].chave;
    const chave2 = mockNucleo.criarPedidoTotem.mock.calls[1][1].chave;
    expect(chave1).toBeTruthy();
    expect(chave2).toBe(chave1);
  });

  it('gera chave UUID nova após falha se o cliente voltar e editar o carrinho', async () => {
    mockNucleo.criarPedidoTotem
      .mockRejectedValueOnce(new FalhaDoNucleo('SEM_REDE', 'Sem conexão com o caixa.'))
      .mockResolvedValueOnce(ACEITO());

    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();
    await confirmarComNome();
    expect(await screen.findByText('Sem conexão com o caixa.')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Fechar teclado'));
    await fireEvent.press(screen.getByLabelText('Voltar ao pedido'));
    await fireEvent.press(await screen.findByLabelText('Voltar ao cardápio'));
    await fireEvent.press(await screen.findByLabelText('Aumentar X-Tudo'));
    await finalizarAteONome();
    await fireEvent.press(screen.getByLabelText('Confirmar pedido'));

    expect(await screen.findByText('017')).toBeTruthy();
    const chave1 = mockNucleo.criarPedidoTotem.mock.calls[0][1].chave;
    const chave2 = mockNucleo.criarPedidoTotem.mock.calls[1][1].chave;
    expect(chave2).toBeTruthy();
    expect(chave2).not.toBe(chave1);
  });

  it('transita para FECHADO ao receber 409 "Não há caixa aberto" ao confirmar', async () => {
    mockNucleo.criarPedidoTotem.mockRejectedValueOnce(new FalhaDoNucleo('REGRA', 'Não há caixa aberto.'));

    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();
    await confirmarComNome();

    await waitFor(() => {
      expect(screen.getByText('Totem fechado no momento')).toBeTruthy();
    });
  });

  it('transita para FECHADO ao receber 409 "Não há caixa aberto" na prévia', async () => {
    mockNucleo.previaTotem.mockRejectedValueOnce(new FalhaDoNucleo('REGRA', 'Não há caixa aberto.'));

    await montar();
    await irParaCardapio();
    await fireEvent.press(screen.getByLabelText('Seção Bebidas'));
    await fireEvent.press(await screen.findByLabelText('Adicionar Coca Cola Lata'));
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));

    await waitFor(() => {
      expect(screen.getByText('Totem fechado no momento')).toBeTruthy();
    });
  });

  it('erro de regra na prévia (adicional recusado) fica na sacola, sem perder o pedido', async () => {
    mockNucleo.previaTotem.mockRejectedValueOnce(
      new FalhaDoNucleo('REGRA', 'Adicional - Bacon não pode ser adicionado a X-Tudo.'),
    );

    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await fireEvent.press(await screen.findByLabelText('Continuar sem adicionar'));

    expect(await screen.findByText('Adicional - Bacon não pode ser adicionado a X-Tudo.')).toBeTruthy();
    expect(screen.getByLabelText('Editar X-Tudo')).toBeTruthy();
  });

  it('ativa o modo quiosque ao montar e desativa ao desmontar', async () => {
    const { unmount } = await montar();
    await screen.findByText('Onde você prefere comer?');

    expect(mockQuiosque.ativarQuiosque).toHaveBeenCalledTimes(1);
    expect(mockQuiosque.desativarQuiosque).not.toHaveBeenCalled();

    await unmount();
    expect(mockQuiosque.desativarQuiosque).toHaveBeenCalledTimes(1);
  });

  it('saída só ocorre após 204 de POST /totem/sair — recusa 401 e erro de rede sem sair', async () => {
    mockNucleo.sairTotem
      .mockRejectedValueOnce(new FalhaDoNucleo('SENHA', 'Senha inválida.'))
      .mockRejectedValueOnce(new FalhaDoNucleo('SEM_REDE', 'Sem conexão com o caixa.'))
      .mockResolvedValueOnce(undefined);

    const { aoSair, aoFalhar } = await montar();
    await screen.findByText('Onde você prefere comer?');

    await fireEvent(screen.getByLabelText('Área administrativa'), 'longPress');
    expect(await screen.findByText('Sair do modo totem')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('1'));
    await fireEvent.press(screen.getByLabelText('2'));
    await fireEvent.press(screen.getByLabelText('9'));
    await fireEvent.press(screen.getByLabelText('Apagar'));
    await fireEvent.press(screen.getByLabelText('3'));
    await fireEvent.press(screen.getByLabelText('4'));

    await fireEvent.press(screen.getByLabelText('Confirmar saída'));
    expect(await screen.findByText('Senha inválida.')).toBeTruthy();
    expect(aoSair).not.toHaveBeenCalled();
    expect(aoFalhar).not.toHaveBeenCalled();

    await fireEvent.press(screen.getByLabelText('Confirmar saída'));
    expect(await screen.findByText('Sem conexão com o caixa.')).toBeTruthy();
    expect(aoSair).not.toHaveBeenCalled();

    await fireEvent.press(screen.getByLabelText('Confirmar saída'));
    await waitFor(() => {
      expect(aoSair).toHaveBeenCalledTimes(1);
    });
    expect(mockNucleo.sairTotem).toHaveBeenLastCalledWith(CONEXAO, '1234');
  });

  it('volta à tela anterior após 20 s de inatividade na tela de saída', async () => {
    jest.useFakeTimers();
    try {
      await montar();
      await screen.findByText('Onde você prefere comer?');

      await fireEvent(screen.getByLabelText('Área administrativa'), 'longPress');
      expect(await screen.findByText('Sair do modo totem')).toBeTruthy();

      await act(async () => {
        jest.advanceTimersByTime(20_000);
      });

      expect(await screen.findByText('Onde você prefere comer?')).toBeTruthy();
    } finally {
      jest.useRealTimers();
    }
  });

  it('avisa "Ainda está aí?" aos 30 s; um toque continua e, sem toque, recomeça aos 40 s', async () => {
    jest.useFakeTimers();
    try {
      await montar();
      await irParaCardapio();
      await fireEvent.press(screen.getByLabelText('Seção Bebidas'));
      await fireEvent.press(await screen.findByLabelText('Adicionar Coca Cola Lata'));

      await act(async () => {
        jest.advanceTimersByTime(30_000);
      });
      expect(screen.getByText('Ainda está aí?')).toBeTruthy();

      // Continuar: o aviso some e o pedido fica
      await fireEvent.press(screen.getByLabelText('Continuar meu pedido'));
      expect(screen.queryByText('Ainda está aí?')).toBeNull();
      expect(screen.getByText('Finalizar pedido (1) →')).toBeTruthy();

      // Sem toque nenhum: aviso e, 10 s depois, volta ao início com a sacola vazia
      await act(async () => {
        jest.advanceTimersByTime(30_000);
      });
      expect(screen.getByText('Ainda está aí?')).toBeTruthy();
      await act(async () => {
        jest.advanceTimersByTime(10_000);
      });
      expect(screen.getByText('Onde você prefere comer?')).toBeTruthy();
      await fireEvent.press(screen.getByLabelText('Consumir no local'));
      expect(screen.getByText('Sacola vazia')).toBeTruthy();
    } finally {
      jest.useRealTimers();
    }
  });

  it('o nome é digitado no teclado próprio, com apagar e limpar', async () => {
    await montar();
    await irParaCardapio();
    await xTudoComBacon();
    await finalizarAteONome();

    // Já chega aberto (2026-11-28); fechado, o toque no campo reabre
    expect(screen.getByLabelText('Teclado do totem')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Fechar teclado'));
    expect(screen.queryByLabelText('Teclado do totem')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Digite seu nome'));
    expect(screen.getByLabelText('Teclado do totem')).toBeTruthy();

    await digitarNoTecladoDoTotem('Maria');
    expect(screen.getByLabelText('Digite seu nome').props.accessibilityValue?.text).toBe('Maria');
    await fireEvent.press(screen.getByLabelText('Apagar letra'));
    expect(screen.getByLabelText('Digite seu nome').props.accessibilityValue?.text).toBe('Mari');
    await fireEvent.press(screen.getByLabelText('Limpar nome'));
    expect(screen.getByLabelText('Digite seu nome').props.accessibilityValue?.text).toBe('');
  });

  it('observação na folha pelo teclado próprio (letras e números), aberto por cima da folha, vai ao Núcleo', async () => {
    await montar();
    await irParaCardapio();

    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    await fireEvent.press(await screen.findByLabelText('Observação de X-Tudo'));
    expect(screen.getByLabelText('Teclado do totem')).toBeTruthy();
    // A folha continua na tela, atrás do teclado, e não há mais atalhos prontos.
    expect(screen.getByTestId('folha-do-produto')).toBeTruthy();
    expect(screen.getByTestId('teclado-sobre-a-folha')).toBeTruthy();
    expect(screen.queryByLabelText('Atalho Sem cebola')).toBeNull();

    await digitarNoTecladoDoTotem('Sem cebola');
    await fireEvent.press(screen.getByLabelText('Tecla ,'));
    await fireEvent.press(screen.getByLabelText('Espaço'));
    await fireEvent.press(screen.getByLabelText('Alternar para números'));
    await fireEvent.press(screen.getByLabelText('Tecla 2'));
    await fireEvent.press(screen.getByLabelText('Alternar para letras'));
    await digitarNoTecladoDoTotem(' molhos');
    expect(screen.getByLabelText('Campo de observação').props.accessibilityValue?.text).toBe('Sem cebola, 2 molhos');

    await fireEvent.press(screen.getByLabelText('Limpar observação'));
    await digitarNoTecladoDoTotem('Sem cebola');
    await fireEvent.press(screen.getByLabelText('Concluir observação'));
    expect(screen.queryByTestId('teclado-sobre-a-folha')).toBeNull();

    expect(screen.getByLabelText('Observação de X-Tudo').props.accessibilityValue?.text).toBe('Sem cebola');
    await fireEvent.press(screen.getByLabelText('Adicionar ao pedido'));
    expect(screen.getByText('Obs: Sem cebola')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    await fireEvent.press(await screen.findByLabelText('Continuar sem adicionar'));
    await screen.findByText('Confira seu pedido');
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [
      { produto_id: 10, quantidade: 1, observacao: 'Sem cebola' },
    ]);
  });

  it('a bebida também ganha observação, tocando na linha da sacola', async () => {
    await montar();
    await irParaCardapio();
    await fireEvent.press(screen.getByLabelText('Seção Bebidas'));
    await fireEvent.press(await screen.findByLabelText('Adicionar Coca Cola Lata'));

    await fireEvent.press(screen.getByLabelText('Editar Coca Cola Lata'));
    await fireEvent.press(await screen.findByLabelText('Observação de Coca Cola Lata'));
    await digitarNoTecladoDoTotem('Sem gelo');
    await fireEvent.press(screen.getByLabelText('Concluir observação'));
    await fireEvent.press(screen.getByLabelText('Salvar alterações'));

    expect(screen.getByText('Obs: Sem gelo')).toBeTruthy();
  });

  it('tela estreita (aparelho em pé): sacola vira barra embaixo e abre por cima', async () => {
    telaDe(546, 868);
    await montar();
    await irParaCardapio();

    expect(screen.queryByText('Seu pedido')).toBeNull();
    expect(screen.getByText('🛒 Ver pedido (0)')).toBeTruthy();

    await xTudoComBacon();
    expect(screen.getByText('🛒 Ver pedido (1)')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Ver meu pedido'));
    expect(await screen.findByText('Seu pedido')).toBeTruthy();
    expect(screen.getByText(/\+ Bacon/)).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Voltar ao cardápio'));
    expect(screen.queryByText('Seu pedido')).toBeNull();

    // Finalizar pela barra segue o mesmo caminho
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    expect(await screen.findByText('Que tal uma bebida?')).toBeTruthy();
  });

  it('Núcleo sem vitrine: categorias viram seções, tudo entra direto, fotos pelo caminho antigo', async () => {
    const cardapio: Cardapio = {
      versao_contrato: 1,
      categorias: [{ id: 1, nome: 'Lanches', subcategorias: [] }],
      produtos: [
        { id: 10, nome: 'X-Tudo', preco: '16.00', descricao: null, categoria_id: 1, subcategoria_id: null, is_combo: false },
      ],
    };
    mockNucleo.vitrineTotem.mockResolvedValue(null);
    mockNucleo.cardapio.mockResolvedValue(cardapio);

    await montar();
    await irParaCardapio();
    expect(mockNucleo.fotosDoCardapio).toHaveBeenCalledTimes(1);

    await fireEvent.press(screen.getByLabelText('Adicionar X-Tudo'));
    expect(screen.queryByText('Turbine seu pedido')).toBeNull();
    expect(screen.getByLabelText('Editar X-Tudo')).toBeTruthy();

    // Sem sugestão configurada: vai direto à revisão
    await fireEvent.press(screen.getByLabelText('Finalizar pedido'));
    expect(await screen.findByText('Confira seu pedido')).toBeTruthy();
    expect(mockNucleo.previaTotem).toHaveBeenCalledWith(CONEXAO, [{ produto_id: 10, quantidade: 1, observacao: null }]);
  });
});

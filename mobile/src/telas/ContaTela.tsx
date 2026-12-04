/**
 * A conta de uma mesa — a tela que abre ao tocar numa mesa ocupada (2026-11-07):
 * o que foi pedido, "Adicionar itens", "Gerar conta" e "Fechar conta".
 *
 * Redesenho de 2026-11-26 (pedido do Vitor): "Mesa 13" centralizado no topo, com
 * o "← Salão" num botão com borda; sem o "COMANDA #"; os itens numa notinha só
 * de texto (sem foto dos lanches), e no rodapé dois botões lado a lado:
 *  - **Gerar conta** (roxo) — o "Gerar conta" do PDV: o Núcleo imprime a
 *    pré-conta (quantas vezes pedirem — a conta não tranca nem muda de estado)
 *    e o garçom continua aqui;
 *  - **Fechar conta** (vermelho) — segue para o recebimento (`PagamentoTela`),
 *    sem imprimir nada.
 * Conta já paga ou cancelada não aceita item novo e não tem mais o que cobrar,
 * então os dois somem.
 *
 * O atendente lança e atende com liberdade total e **sem senha**. A única coisa
 * que pede senha é cancelar — um item ou a conta inteira — e esta é a tela onde
 * isso acontece (decisão de 2026-11-03). A senha vale se for a de Login ou a
 * Operacional da loja; quem confere é o Núcleo, o app só a repassa e a esquece
 * assim que a chamada termina (ela não é guardada em lugar nenhum).
 *
 * Duas regras que vêm do resto do app:
 *  - **Dinheiro é texto** e é escrito como veio (regra 1): subtotais e total
 *    são calculados no Núcleo, nada aqui soma.
 *  - **Falha de impressão é âmbar, nunca vermelho** (regra 2): o cancelamento já
 *    está gravado quando o aviso à cozinha falha, então a tela diz "avise a
 *    cozinha" e não oferece "tentar de novo".
 */

import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { cores } from '../cores';
import { CancelamentoAceito, ComandaDetalhada, ItemDaComanda } from '../contrato';
import {
  Conexao,
  FalhaDoNucleo,
  cancelarItem,
  cancelarPedido,
  comanda as buscarComanda,
  fecharConta,
} from '../nucleo';
import { Botao, Cartao, Toque, batida } from '../ui';
import { EntradaDeTexto } from './EntradaDeTexto';
import { IconeMais, IconeVoltar, numerosTabulares, visual } from './visualAtendente';

/** A letra da notinha: monoespaçada, como a da impressora. */
const LETRA_DE_NOTINHA = Platform.select({ ios: 'Menlo', default: 'monospace' });

type Props = {
  conexao: Conexao;
  comandaId: number;
  numeroDaMesa: number;
  /** Volta ao salão. */
  aoVoltar: () => void;
  /** "Adicionar itens": abre o cardápio nesta mesa. */
  aoAdicionarItens: () => void;
  /** "Fechar conta": segue ao recebimento. O aviso âmbar da pré-conta é
   * sempre `null` daqui: quem imprime é o "Gerar conta", que avisa nesta tela. */
  aoFecharConta: (avisoDaPreConta: string | null) => void;
  /** A conta inteira foi cancelada: a mesa está livre, o salão precisa reler. */
  aoCancelarConta: () => void;
  /** Cancelou um item: recebe o total novo, que o Núcleo devolveu pronto. */
  aoMudar: (totalNovo: string) => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
};

/** O que o cartão de senha está cancelando. */
export type AlvoDoCancelamento = { tipo: 'item'; item: ItemDaComanda } | { tipo: 'conta' };

export function ContaTela({
  conexao,
  comandaId,
  numeroDaMesa,
  aoVoltar,
  aoAdicionarItens,
  aoFecharConta,
  aoCancelarConta,
  aoMudar,
  aoFalhar,
}: Props) {
  const [gerando, setGerando] = useState(false);
  const [conta, setConta] = useState<ComandaDetalhada | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [alvo, setAlvo] = useState<AlvoDoCancelamento | null>(null);
  /** O que aconteceu no último cancelamento ou na última pré-conta — o aviso âmbar fica aqui. */
  const [aviso, setAviso] = useState<string | null>(null);
  /** A pré-conta saiu no papel: a confirmação verde, até o próximo gesto. */
  const [contaGerada, setContaGerada] = useState(false);

  const carregar = useCallback(async () => {
    try {
      setConta(await buscarComanda(conexao, comandaId));
      setErro(null);
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo) {
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        setErro(falha.message);
      } else {
        setErro('Não foi possível ler a conta.');
      }
    }
  }, [conexao, comandaId, aoFalhar]);

  useEffect(() => {
    void (async () => {
      await carregar();
    })();
  }, [carregar]);

  async function aoCancelado(resposta: CancelamentoAceito, foiAConta: boolean) {
    setAlvo(null);
    aoMudar(resposta.total);
    batida(resposta.impressao.sucesso ? 'sucesso' : 'aviso');
    if (foiAConta) {
      aoCancelarConta();
      return;
    }
    setAviso(
      resposta.impressao.sucesso
        ? null
        : `Item cancelado, mas o aviso à cozinha não saiu. Avise a cozinha.${
            resposta.impressao.mensagem ? `\n\n${resposta.impressao.mensagem}` : ''
          }`,
    );
    await carregar();
  }

  async function gerar() {
    // Segundo toque antes de a tela repintar: sairiam duas pré-contas. O botão
    // desligado já cobre; isto é o cinto.
    if (gerando) return;
    setGerando(true);
    setErro(null);
    setAviso(null);
    setContaGerada(false);
    try {
      // A rota se chama "fechar-conta" por história: ela só imprime a
      // pré-conta e devolve o total, a conta continua aberta.
      const gerada = await fecharConta(conexao, comandaId);
      const saiu = gerada.impressao === null || gerada.impressao.sucesso;
      batida(saiu ? 'sucesso' : 'aviso');
      aoMudar(gerada.total);
      if (saiu) {
        setContaGerada(true);
      } else {
        setAviso(
          `A pré-conta não saiu. Avise o caixa.${
            gerada.impressao?.mensagem ? `\n\n${gerada.impressao.mensagem}` : ''
          }`,
        );
      }
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo) {
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        setErro(falha.message);
      } else {
        setErro('Não foi possível gerar a conta.');
      }
      batida('aviso');
    } finally {
      setGerando(false);
    }
  }

  // "Mesa 13" no meio da faixa; o "← Salão" (um botão com borda) por cima, à
  // esquerda. O título ocupa a linha inteira para ficar centrado na TELA, e não
  // no que sobra ao lado do botão.
  const topo = (
    <View style={estilos.cabecalho}>
      <Text accessibilityRole="header" style={estilos.titulo} numberOfLines={1}>
        {`Mesa ${numeroDaMesa}`}
      </Text>
      <Toque
        accessibilityRole="button"
        accessibilityLabel="Voltar ao salão"
        onPress={aoVoltar}
        hitSlop={8}
        style={estilos.voltar}
      >
        <IconeVoltar cor={visual.acentoDestaque} tamanho={18} />
        <Text style={estilos.voltarTexto}>Salão</Text>
      </Toque>
    </View>
  );

  if (conta === null) {
    return (
      <View style={estilos.tela}>
        {topo}
        {erro ? (
          <Cartao tom="perigo" style={estilos.cartaoErro}>
            <Text style={estilos.erro}>{erro}</Text>
          </Cartao>
        ) : (
          <ActivityIndicator color={visual.acento} size="large" style={estilos.carregando} />
        )}
      </View>
    );
  }

  const aberta = conta.status === 'ABERTA';
  const temItens = conta.itens.length > 0;

  return (
    <View style={estilos.tela}>
      {topo}

      {aberta ? (
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Adicionar itens"
          onPress={aoAdicionarItens}
          style={estilos.adicionar}
        >
          <IconeMais cor={visual.acentoTexto} tamanho={18} />
          <Text style={estilos.adicionarTexto}>Adicionar itens</Text>
        </Toque>
      ) : null}

      <ScrollView style={estilos.lista} contentContainerStyle={estilos.conteudo}>
        {!aberta ? (
          <Cartao tom="aviso" style={estilos.cartaoAviso}>
            <Text style={estilos.avisoTexto}>
              Esta conta já foi encerrada (paga ou cancelada): não aceita item novo.
            </Text>
          </Cartao>
        ) : null}
        {aviso ? (
          <Cartao tom="aviso" style={estilos.cartaoAviso}>
            <Text style={estilos.avisoTexto}>{aviso}</Text>
          </Cartao>
        ) : null}
        {contaGerada ? (
          <Text accessibilityLiveRegion="polite" style={estilos.contaGerada}>
            Conta impressa no caixa.
          </Text>
        ) : null}
        {erro ? (
          <Cartao tom="perigo">
            <Text style={estilos.erro}>{erro}</Text>
          </Cartao>
        ) : null}

        {!temItens ? <Text style={estilos.vazio}>Esta conta não tem itens.</Text> : null}

        {/* A notinha: só texto, uma folha com as linhas separadas por traço. */}
        {temItens ? (
          <View style={estilos.notinha}>
            {conta.itens.map((item, indice) => (
              <View key={item.id} style={[estilos.item, indice > 0 && estilos.itemSeparado]}>
                <View style={estilos.itemTopo}>
                  <Text style={estilos.itemNome}>
                    {item.quantidade}× {item.produto}
                  </Text>
                  {/* Como veio do Núcleo. O app nunca soma nem formata dinheiro. */}
                  <Text style={[estilos.itemValor, numerosTabulares]}>R$ {item.subtotal}</Text>
                </View>
                {item.observacao ? <Text style={estilos.itemObs}>{item.observacao}</Text> : null}
                <View style={estilos.itemRodape}>
                  <Text style={item.enviado ? estilos.naCozinha : estilos.naoEnviado}>
                    {item.enviado ? 'Já na cozinha' : 'Ainda não enviado'}
                  </Text>
                  {aberta ? (
                    <Botao
                      rotulo="Cancelar item"
                      variante="link"
                      aoTocar={() => setAlvo({ tipo: 'item', item })}
                      style={estilos.cancelarItem}
                    />
                  ) : null}
                </View>
              </View>
            ))}
          </View>
        ) : null}
      </ScrollView>

      <View style={estilos.rodape}>
        <View style={estilos.totalLinha}>
          <Text style={estilos.totalRotulo}>TOTAL DA CONTA</Text>
          <Text style={[estilos.total, numerosTabulares]}>R$ {conta.total}</Text>
        </View>
        {aberta ? (
          <View style={estilos.botoes}>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Gerar conta"
              accessibilityState={{ disabled: !temItens || gerando, busy: gerando }}
              disabled={!temItens || gerando}
              onPress={() => void gerar()}
              style={[estilos.botaoDoPar, estilos.gerar, !temItens && estilos.desligado]}
            >
              {gerando ? (
                <ActivityIndicator color={visual.acentoTexto} />
              ) : (
                <Text style={estilos.botaoDoParTexto}>Gerar conta</Text>
              )}
            </Toque>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Fechar conta"
              accessibilityState={{ disabled: !temItens || gerando }}
              disabled={!temItens || gerando}
              onPress={() => aoFecharConta(null)}
              style={[estilos.botaoDoPar, estilos.fechar, !temItens && estilos.desligado]}
            >
              <Text style={estilos.botaoDoParTexto}>Fechar conta</Text>
            </Toque>
          </View>
        ) : null}
        {aberta && temItens ? (
          <Botao
            rotulo="Cancelar a conta inteira"
            variante="link"
            aoTocar={() => setAlvo({ tipo: 'conta' })}
          />
        ) : null}
      </View>

      <CartaoDeCancelamento
        alvo={alvo}
        conexao={conexao}
        comandaId={comandaId}
        aoDesistir={() => setAlvo(null)}
        aoCancelado={aoCancelado}
        aoFalhar={aoFalhar}
      />
    </View>
  );
}

type CartaoProps = {
  alvo: AlvoDoCancelamento | null;
  conexao: Conexao;
  comandaId: number;
  aoDesistir: () => void;
  aoCancelado: (resposta: CancelamentoAceito, foiAConta: boolean) => void | Promise<void>;
  aoFalhar: (falha: FalhaDoNucleo) => void;
};

/**
 * O cartão que pede motivo e senha. Fica montado sempre e é o `alvo` que o abre:
 * assim os campos nascem vazios a cada abertura (a senha digitada para um item
 * nunca sobra para o próximo).
 */
export function CartaoDeCancelamento({
  alvo,
  conexao,
  comandaId,
  aoDesistir,
  aoCancelado,
  aoFalhar,
}: CartaoProps) {
  return (
    <Modal visible={alvo !== null} transparent animationType="fade" onRequestClose={aoDesistir}>
      {alvo ? (
        <FormularioDeCancelamento
          alvo={alvo}
          conexao={conexao}
          comandaId={comandaId}
          aoDesistir={aoDesistir}
          aoCancelado={aoCancelado}
          aoFalhar={aoFalhar}
        />
      ) : null}
    </Modal>
  );
}

function FormularioDeCancelamento({
  alvo,
  conexao,
  comandaId,
  aoDesistir,
  aoCancelado,
  aoFalhar,
}: Omit<CartaoProps, 'alvo'> & { alvo: AlvoDoCancelamento }) {
  const [motivo, setMotivo] = useState('');
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const titulo =
    alvo.tipo === 'item' ? `Cancelar ${alvo.item.quantidade}× ${alvo.item.produto}?` : 'Cancelar a conta inteira?';
  const aviso =
    alvo.tipo === 'item'
      ? alvo.item.enviado
        ? 'A cozinha já recebeu este item: vai sair um cupom de cancelamento lá.'
        : 'Este item ainda não foi para a cozinha.'
      : 'Todos os itens serão cancelados e a mesa fica livre. Quem já foi para a cozinha gera cupom de cancelamento.';

  async function confirmar() {
    // O botão desligado já impede, mas o segundo toque pode chegar antes de a
    // tela repintar: o item cancelado duas vezes viraria 409 sem motivo.
    if (enviando || !motivo.trim() || !senha) return;
    setEnviando(true);
    setErro(null);
    try {
      const corpo = { motivo: motivo.trim(), senha };
      const resposta =
        alvo.tipo === 'item'
          ? await cancelarItem(conexao, comandaId, alvo.item.id, corpo)
          : await cancelarPedido(conexao, comandaId, corpo);
      await aoCancelado(resposta, alvo.tipo === 'conta');
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo) {
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        if (falha.codigo === 'SENHA') setSenha('');
        setErro(falha.message);
      } else {
        setErro('Não foi possível cancelar.');
      }
      batida('aviso');
    } finally {
      setEnviando(false);
    }
  }

  return (
    <KeyboardAvoidingView
      style={estilos.escurecedor}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={estilos.cartaoDeSenha}>
        <Text accessibilityRole="header" style={estilos.cartaoTitulo}>
          {titulo}
        </Text>
        <Text style={estilos.cartaoTexto}>{aviso}</Text>

        {/* Teclado próprio (ver `EntradaDeTexto`): letras para o motivo, números para a senha. */}
        <EntradaDeTexto
          valor={motivo}
          aoMudar={setMotivo}
          tipo="letras"
          rotulo="Motivo do cancelamento"
          placeholder="Motivo (obrigatório)"
          maxLength={200}
        />
        <EntradaDeTexto
          valor={senha}
          aoMudar={setSenha}
          tipo="numeros"
          rotulo="Senha do caixa"
          placeholder="Senha do caixa"
          maxLength={12}
          mascarar
        />

        {erro ? <Text style={estilos.erro}>{erro}</Text> : null}

        <Botao
          rotulo={alvo.tipo === 'item' ? 'Cancelar item' : 'Cancelar conta'}
          desligado={!motivo.trim() || !senha}
          ocupado={enviando}
          aoTocar={() => void confirmar()}
        />
        <Botao rotulo="Voltar" variante="link" aoTocar={aoDesistir} />
      </View>
    </KeyboardAvoidingView>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo },
  cabecalho: {
    height: 64,
    justifyContent: 'center',
    paddingHorizontal: 16,
  },
  voltar: {
    position: 'absolute',
    left: 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    height: 40,
    paddingHorizontal: 12,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: visual.acentoDestaque,
    backgroundColor: visual.cartao,
  },
  voltarTexto: { color: visual.acentoDestaque, fontSize: 16, fontWeight: '700' },
  // Margem dos dois lados do tamanho do botão: o nome longo não passa por baixo dele.
  titulo: { color: visual.texto, fontSize: 26, fontWeight: '800', textAlign: 'center', marginHorizontal: 96 },
  adicionar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    height: 52,
    marginHorizontal: 16,
    marginBottom: 14,
    borderRadius: 14,
    backgroundColor: visual.acento,
  },
  adicionarTexto: { color: visual.acentoTexto, fontSize: 17, fontWeight: '700' },
  lista: { flex: 1, borderTopWidth: 1, borderTopColor: visual.borda },
  conteudo: { padding: 16, gap: 10 },
  carregando: { marginTop: 40 },
  cartaoErro: { margin: 16 },
  cartaoAviso: { backgroundColor: visual.avisoFundo },
  erro: { color: cores.perigo, fontSize: 15, lineHeight: 21 },
  avisoTexto: { color: cores.aviso, fontSize: 14, lineHeight: 20 },
  vazio: { color: visual.textoFraco, fontSize: 15, textAlign: 'center', marginTop: 24 },
  contaGerada: { color: visual.livreTexto, fontSize: 15, fontWeight: '700', textAlign: 'center' },
  notinha: {
    paddingHorizontal: 14,
    paddingVertical: 4,
    borderRadius: 6,
    backgroundColor: visual.cartao,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  item: { paddingVertical: 10, gap: 2 },
  itemSeparado: { borderTopWidth: 1, borderStyle: 'dashed', borderTopColor: visual.borda },
  itemTopo: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 },
  itemNome: { color: visual.texto, fontSize: 16, fontFamily: LETRA_DE_NOTINHA, flexShrink: 1 },
  itemValor: { color: visual.texto, fontSize: 16, fontWeight: '700', fontFamily: LETRA_DE_NOTINHA },
  itemObs: { color: visual.textoFraco, fontSize: 13, fontFamily: LETRA_DE_NOTINHA },
  itemRodape: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  naCozinha: { color: visual.livreTexto, fontSize: 13, fontWeight: '600' },
  naoEnviado: { color: visual.textoFraco, fontSize: 13 },
  cancelarItem: { minHeight: 32, paddingVertical: 0 },
  rodape: { padding: 16, gap: 10, borderTopWidth: 1, borderTopColor: visual.borda, backgroundColor: visual.fundo },
  totalLinha: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  totalRotulo: { color: visual.textoFraco, fontSize: 13, fontWeight: '600', letterSpacing: 0.8 },
  total: { color: visual.acentoDestaque, fontSize: 30, fontWeight: '900' },
  botoes: { flexDirection: 'row', gap: 10 },
  botaoDoPar: {
    flex: 1,
    height: 54,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  gerar: { backgroundColor: visual.roxo },
  fechar: { backgroundColor: visual.ocupada },
  desligado: { opacity: 0.4 },
  botaoDoParTexto: { color: '#FFFFFF', fontSize: 17, fontWeight: '700' },
  escurecedor: {
    flex: 1,
    backgroundColor: 'rgba(21, 24, 33, 0.45)',
    justifyContent: 'center',
    padding: 20,
  },
  cartaoDeSenha: {
    backgroundColor: cores.superficie,
    borderColor: cores.borda,
    borderWidth: 1,
    borderRadius: 16,
    padding: 18,
    gap: 12,
  },
  cartaoTitulo: { color: cores.texto, fontSize: 20, fontWeight: '900' },
  cartaoTexto: { color: cores.textoFraco, fontSize: 14, lineHeight: 20 },
});

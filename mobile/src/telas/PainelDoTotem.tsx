/**
 * O painel "Totem · N aguardando" (B2.3, 2026-11-22) — **temporário**, até o
 * totem ter API de pagamento própria.
 *
 * Abre pela direita, por cima do Salão, com os pedidos que o totem gerou e
 * ninguém pagou ainda. Tocar num pedido faz o mesmo "Fechar conta" da mesa (o
 * Núcleo trava os itens; no pedido do totem, sem pré-conta) e entrega a conta ao MESMO
 * `PagamentoTela`: não existe tela de pagamento nova. Ao quitar, o Núcleo manda
 * a produção para a cozinha e o recibo ao papel, como no PDV.
 *
 * Regras:
 *  - **Pergunta só quando precisa**: ao abrir (o Salão reabre o painel ao
 *    voltar do pagamento) e no gesto de puxar para baixo. Nada de intervalo
 *    fixo: o PDV da loja é uma máquina fraca.
 *  - **O app não calcula**: total e unidades vêm prontos do Núcleo e são
 *    escritos como vieram. O "N" do título é contagem de pedidos, não dinheiro.
 */

import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Modal,
  Pressable,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { ComandaDoTotem } from '../contrato';
import { Conexao, FalhaDoNucleo, comandasDoTotem, fecharConta } from '../nucleo';
import { Cartao, Toque, batida } from '../ui';
import { numerosTabulares, visual } from './visualAtendente';

type Props = {
  conexao: Conexao;
  aberto: boolean;
  aoFechar: () => void;
  /** Siga ao pagamento do pedido. Recebe o aviso
   * âmbar quando a pré-conta não saiu, ou `null`. */
  aoPagar: (pedido: ComandaDoTotem, avisoDaPreConta: string | null) => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
};

/** O caixa resolveu o pedido entre a leitura do painel e o toque do garçom. */
const RESOLVIDO_NO_CAIXA: Record<string, string> = {
  FECHADA: 'Este pedido já foi pago no caixa.',
  CANCELADA: 'Este pedido foi cancelado no caixa.',
};

export function PainelDoTotem({ conexao, aberto, aoFechar, aoPagar, aoFalhar }: Props) {
  const [pedidos, setPedidos] = useState<ComandaDoTotem[] | null>(null);
  const [puxando, setPuxando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  /** A frase do último toque que não levou ao pagamento. */
  const [aviso, setAviso] = useState<string | null>(null);
  const [abrindo, setAbrindo] = useState<number | null>(null);

  /** Token caído ou app velho vão para o App; o resto vira frase na tela. */
  const frase = useCallback(
    (falha: unknown, padrao: string): string | null => {
      if (falha instanceof FalhaDoNucleo) {
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return null;
        }
        return falha.message;
      }
      return padrao;
    },
    [aoFalhar],
  );

  /** A leitura em si. Todo `setState` daqui acontece DEPOIS do `await`. */
  const ler = useCallback(async () => {
    try {
      const resposta = await comandasDoTotem(conexao);
      setPedidos(resposta.comandas);
      setErro(null);
    } catch (falha) {
      const mensagem = frase(falha, 'Não foi possível ler os pedidos do totem.');
      if (mensagem !== null) setErro(mensagem);
    } finally {
      setPuxando(false);
    }
  }, [conexao, frase]);

  useEffect(() => {
    if (!aberto) return;
    void (async () => {
      await ler();
    })();
  }, [aberto, ler]);

  function fechar() {
    setAviso(null);
    aoFechar();
  }

  async function pagar(pedido: ComandaDoTotem) {
    // O segundo toque pode chegar antes de a tela repintar: o Núcleo não
    // reimprime a pré-conta, mas o garçom veria duas navegações.
    if (abrindo !== null) return;
    setAbrindo(pedido.id);
    setAviso(null);
    try {
      const fechada = await fecharConta(conexao, pedido.id);
      const resolvido = RESOLVIDO_NO_CAIXA[fechada.status];
      if (resolvido) {
        batida('aviso');
        setAviso(resolvido);
        await ler();
        return;
      }
      batida(fechada.impressao === null || fechada.impressao.sucesso ? 'sucesso' : 'aviso');
      aoPagar(
        pedido,
        fechada.impressao !== null && !fechada.impressao.sucesso
          ? `Conta fechada, mas a pré-conta não saiu. Avise o caixa.${
              fechada.impressao.mensagem ? `\n\n${fechada.impressao.mensagem}` : ''
            }`
          : null,
      );
    } catch (falha) {
      const mensagem = frase(falha, 'Não foi possível fechar a conta.');
      if (mensagem !== null) {
        batida('aviso');
        setAviso(mensagem);
      }
    } finally {
      setAbrindo(null);
    }
  }

  return (
    <Modal visible={aberto} transparent animationType="fade" onRequestClose={fechar}>
      <View style={estilos.fundo}>
        {/* Tocar fora fecha, como em qualquer gaveta. */}
        <Pressable style={estilos.fora} onPress={fechar} />
        <View style={estilos.painel}>
          <View style={estilos.cabecalho}>
            <Text accessibilityRole="header" style={estilos.titulo}>
              {pedidos === null ? 'Totem' : `Totem · ${pedidos.length} aguardando`}
            </Text>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Fechar painel do totem"
              onPress={fechar}
              hitSlop={8}
              style={estilos.fechar}
            >
              <Text style={estilos.fecharTexto}>Fechar</Text>
            </Toque>
          </View>
          <Text style={estilos.apoio}>Pedidos feitos no totem que ainda não foram pagos.</Text>

          {erro ? (
            <Cartao tom="perigo" style={estilos.cartaoErro}>
              <Text style={estilos.erro}>{erro}</Text>
            </Cartao>
          ) : null}
          {aviso ? (
            <Cartao tom="aviso" style={estilos.cartaoAviso}>
              <Text style={estilos.avisoTexto}>{aviso}</Text>
            </Cartao>
          ) : null}

          <FlatList
            data={pedidos ?? []}
            keyExtractor={(pedido) => String(pedido.id)}
            contentContainerStyle={estilos.lista}
            refreshControl={
              <RefreshControl
                refreshing={puxando}
                onRefresh={() => {
                  setPuxando(true);
                  void ler();
                }}
                tintColor={visual.acento}
                colors={[visual.acento]}
              />
            }
            ListEmptyComponent={
              pedidos === null ? (
                erro ? undefined : <ActivityIndicator color={visual.acento} size="large" style={estilos.carregando} />
              ) : (
                <Text style={estilos.vazio}>Nenhum pedido do totem aguardando pagamento.</Text>
              )
            }
            renderItem={({ item }) => (
              <LinhaDoPedido
                pedido={item}
                ocupado={abrindo === item.id}
                desligado={abrindo !== null}
                aoTocar={() => void pagar(item)}
              />
            )}
          />
        </View>
      </View>
    </Modal>
  );
}

function LinhaDoPedido({
  pedido,
  ocupado,
  desligado,
  aoTocar,
}: {
  pedido: ComandaDoTotem;
  ocupado: boolean;
  desligado: boolean;
  aoTocar: () => void;
}) {
  const itens = `${pedido.quantidade_itens} ${pedido.quantidade_itens === 1 ? 'item' : 'itens'}`;
  // "2026-11-22T19:03:12" → "19:03": recorte do texto, sem fuso nem conta.
  const hora = pedido.aberta_em.slice(11, 16);
  const rotulo = [`Pedido ${pedido.numero}`, pedido.nome_cliente, itens, `total R$ ${pedido.total}`]
    .filter(Boolean)
    .join(', ');
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={rotulo}
      accessibilityState={{ disabled: desligado, busy: ocupado }}
      disabled={desligado}
      onPress={aoTocar}
      style={estilos.linha}
    >
      <View style={estilos.linhaTexto}>
        <Text style={[estilos.numero, numerosTabulares]}>{pedido.numero}</Text>
        {pedido.nome_cliente ? (
          <Text style={estilos.cliente} numberOfLines={1}>
            {pedido.nome_cliente}
          </Text>
        ) : null}
        <Text style={[estilos.detalhe, numerosTabulares]}>{`${hora} · ${itens}`}</Text>
      </View>
      {ocupado ? (
        <ActivityIndicator color={visual.acento} />
      ) : (
        // Escrito como veio do Núcleo. O app nunca soma nem formata dinheiro.
        <Text style={[estilos.total, numerosTabulares]}>R$ {pedido.total}</Text>
      )}
    </Toque>
  );
}

const estilos = StyleSheet.create({
  fundo: { flex: 1, flexDirection: 'row', backgroundColor: 'rgba(21, 24, 33, 0.45)' },
  fora: { flex: 1 },
  painel: {
    width: '86%',
    maxWidth: 380,
    backgroundColor: visual.fundo,
    borderLeftWidth: 1,
    borderLeftColor: visual.borda,
    paddingTop: 16,
  },
  cabecalho: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 16,
  },
  titulo: { flexShrink: 1, color: visual.texto, fontSize: 22, fontWeight: '800' },
  fechar: { height: 36, justifyContent: 'center', paddingHorizontal: 4 },
  fecharTexto: { color: visual.acentoDestaque, fontSize: 16, fontWeight: '700' },
  apoio: { color: visual.textoFraco, fontSize: 13, paddingHorizontal: 16, marginTop: 2, marginBottom: 10 },
  cartaoErro: { marginHorizontal: 16, marginBottom: 8 },
  erro: { color: visual.ocupada, fontSize: 14, lineHeight: 20 },
  cartaoAviso: { marginHorizontal: 16, marginBottom: 8, backgroundColor: visual.avisoFundo },
  avisoTexto: { color: visual.aviso, fontSize: 14, lineHeight: 20 },
  lista: { paddingHorizontal: 16, paddingBottom: 24, gap: 10 },
  carregando: { marginTop: 32 },
  vazio: { color: visual.textoFraco, fontSize: 15, lineHeight: 21, textAlign: 'center', marginTop: 32 },
  linha: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 64,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: visual.raio,
    borderWidth: 1,
    borderColor: visual.acentoBordaSuave,
    backgroundColor: visual.cartao,
  },
  linhaTexto: { flex: 1, gap: 1 },
  numero: { color: visual.acentoDestaque, fontSize: 18, fontWeight: '900' },
  cliente: { color: visual.texto, fontSize: 15, fontWeight: '600' },
  detalhe: { color: visual.textoFraco, fontSize: 13 },
  total: { color: visual.texto, fontSize: 17, fontWeight: '800' },
});

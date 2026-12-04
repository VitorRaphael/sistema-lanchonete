import { Pressable, ScrollView, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';

import { ProdutoDaVitrine } from '../../contrato';
import { ItemDoCarrinho, contarItens } from '../../totem/carrinho';
import { formatarReais } from '../../totem/formato';
import { temaTotem } from '../../totem/tema';
import { nomeDoAdicional, temEscolhas } from '../../totem/vitrine';

/**
 * A sacola sempre à vista, na coluna da direita (pesquisa de 2026-11-26:
 * esconder o carrinho aumenta tempo e erro de pedido).
 *
 * SEM total: o app nunca soma dinheiro. Cada linha mostra o preço unitário
 * como o Núcleo mandou; o total aparece na revisão, vindo de `/totem/previa`.
 */

type Props = {
  carrinho: ItemDoCarrinho[];
  produtos: Map<number, ProdutoDaVitrine>;
  rotuloConsumo: string;
  erro: string | null;
  carregando: boolean;
  aoAlterarQuantidade: (indice: number, delta: number) => void;
  aoEditar: (indice: number) => void;
  aoLimpar: () => void;
  aoFinalizar: () => void;
  aoInteragir: () => void;
  /** Em tela estreita a sacola abre por cima e ganha um "✕". */
  aoFechar?: () => void;
  estilo?: StyleProp<ViewStyle>;
};

export function SacolaLateral({
  carrinho,
  produtos,
  rotuloConsumo,
  erro,
  carregando,
  aoAlterarQuantidade,
  aoEditar,
  aoLimpar,
  aoFinalizar,
  aoInteragir,
  aoFechar,
  estilo,
}: Props) {
  const unidades = contarItens(carrinho);
  const vazia = carrinho.length === 0;

  return (
    <View style={[estilos.coluna, estilo]}>
      <View style={estilos.topo}>
        <View style={estilos.tituloBloco}>
          <Text style={estilos.titulo}>Seu pedido</Text>
          <Text style={estilos.subtitulo}>{rotuloConsumo}</Text>
        </View>
        {!vazia ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Limpar sacola"
            onPress={() => {
              aoInteragir();
              aoLimpar();
            }}
            style={estilos.botaoLimpar}
          >
            <Text style={estilos.textoLimpar}>Limpar</Text>
          </Pressable>
        ) : null}
        {aoFechar ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Voltar ao cardápio"
            onPress={() => {
              aoInteragir();
              aoFechar();
            }}
            style={estilos.botaoFechar}
          >
            <Text style={estilos.textoFechar}>✕</Text>
          </Pressable>
        ) : null}
      </View>

      {erro ? (
        <View style={estilos.erro}>
          <Text style={estilos.textoErro}>{erro}</Text>
        </View>
      ) : null}

      <ScrollView style={estilos.lista} contentContainerStyle={estilos.conteudoLista}>
        {vazia ? (
          <View style={estilos.vazia}>
            <Text style={estilos.iconeVazia}>🛒</Text>
            <Text style={estilos.textoVazia}>Toque num item do cardápio para começar.</Text>
          </View>
        ) : (
          carrinho.map((linha, indice) => {
            const produto = produtos.get(linha.produto_id);
            const nome = produto?.nome ?? `#${linha.produto_id}`;
            // Toda linha reabre a folha: é lá que fica a observação, até da
            // bebida ("sem gelo"), que não tem adicional nem combo.
            const editavel = produto !== undefined;
            const temOpcoes = produto ? temEscolhas(produto) : false;
            return (
              <View key={`${linha.produto_id}-${indice}`} style={estilos.item}>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={`Editar ${nome}`}
                  disabled={!editavel}
                  onPress={() => {
                    aoInteragir();
                    aoEditar(indice);
                  }}
                  style={estilos.textoItem}
                >
                  <Text style={estilos.nomeItem} numberOfLines={2}>
                    {nome}
                  </Text>
                  {produto ? <Text style={estilos.precoItem}>{`${formatarReais(produto.preco)} cada`}</Text> : null}
                  {linha.adicionais.map((extra) => {
                    const adicional = produtos.get(extra.produto_id);
                    const rotulo = adicional ? nomeDoAdicional(adicional.nome) : `#${extra.produto_id}`;
                    return (
                      <Text key={extra.produto_id} style={estilos.adicional}>
                        {`+ ${extra.quantidade > 1 ? `${extra.quantidade}x ` : ''}${rotulo}`}
                        {adicional ? <Text style={estilos.precoAdicional}>{`  ${formatarReais(adicional.preco)}`}</Text> : null}
                      </Text>
                    );
                  })}
                  {linha.observacao ? (
                    <Text style={estilos.obs} numberOfLines={2}>
                      {`Obs: ${linha.observacao}`}
                    </Text>
                  ) : null}
                  {editavel ? (
                    <Text style={estilos.editar}>{temOpcoes ? 'Toque para mudar' : 'Toque para observação'}</Text>
                  ) : null}
                </Pressable>
                <View style={estilos.stepper}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`Diminuir ${nome}`}
                    onPress={() => {
                      aoInteragir();
                      aoAlterarQuantidade(indice, -1);
                    }}
                    style={estilos.botaoQtd}
                  >
                    <Text style={estilos.textoQtd}>{linha.quantidade === 1 ? '🗑' : '−'}</Text>
                  </Pressable>
                  <Text style={estilos.numeroQtd}>{linha.quantidade}</Text>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`Aumentar ${nome}`}
                    onPress={() => {
                      aoInteragir();
                      aoAlterarQuantidade(indice, 1);
                    }}
                    style={estilos.botaoQtd}
                  >
                    <Text style={estilos.textoQtd}>+</Text>
                  </Pressable>
                </View>
              </View>
            );
          })
        )}
      </ScrollView>

      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Finalizar pedido"
        disabled={vazia || carregando}
        onPress={() => {
          aoInteragir();
          aoFinalizar();
        }}
        style={[estilos.finalizar, (vazia || carregando) && estilos.finalizarDesligado]}
      >
        <Text style={estilos.textoFinalizar}>
          {carregando ? 'Calculando...' : vazia ? 'Sacola vazia' : `Finalizar pedido (${unidades}) →`}
        </Text>
      </Pressable>
    </View>
  );
}

const estilos = StyleSheet.create({
  coluna: {
    width: 330,
    backgroundColor: temaTotem.superficie,
    borderLeftWidth: 1,
    borderLeftColor: temaTotem.borda,
    padding: 16,
    gap: 12,
  },
  topo: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  tituloBloco: { flex: 1 },
  titulo: { color: temaTotem.texto, fontSize: 24, fontWeight: '900' },
  subtitulo: { color: temaTotem.textoSecundario, fontSize: 15, fontWeight: '700' },
  botaoLimpar: {
    minHeight: 48,
    paddingHorizontal: 14,
    borderRadius: 14,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoLimpar: { color: temaTotem.perigo, fontSize: 15, fontWeight: '900' },
  botaoFechar: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: temaTotem.superficieSuave,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoFechar: { color: temaTotem.texto, fontSize: 22, fontWeight: '900' },
  erro: {
    backgroundColor: temaTotem.perigoSuave,
    borderRadius: 12,
    padding: 10,
    borderWidth: 1,
    borderColor: temaTotem.perigo,
  },
  textoErro: { color: temaTotem.perigo, fontSize: 15, fontWeight: '800' },
  lista: { flex: 1 },
  conteudoLista: { gap: 10, paddingBottom: 8 },
  vazia: { alignItems: 'center', gap: 10, paddingVertical: 48 },
  iconeVazia: { fontSize: 44 },
  textoVazia: { color: temaTotem.textoFraco, fontSize: 17, fontWeight: '700', textAlign: 'center' },
  item: {
    flexDirection: 'row',
    gap: 8,
    padding: 12,
    borderRadius: 16,
    backgroundColor: temaTotem.fundo,
    borderWidth: 1,
    borderColor: temaTotem.borda,
  },
  textoItem: { flex: 1, gap: 2 },
  nomeItem: { color: temaTotem.texto, fontSize: 17, fontWeight: '900' },
  precoItem: { color: temaTotem.textoSecundario, fontSize: 14, fontWeight: '700' },
  adicional: { color: temaTotem.laranjaTexto, fontSize: 15, fontWeight: '800' },
  precoAdicional: { color: temaTotem.textoFraco, fontSize: 13, fontWeight: '700' },
  obs: { color: temaTotem.roxoEscuro, fontSize: 14, fontWeight: '700', fontStyle: 'italic' },
  editar: { color: temaTotem.roxo, fontSize: 13, fontWeight: '800', marginTop: 2 },
  stepper: { alignItems: 'center', gap: 4 },
  botaoQtd: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: temaTotem.superficie,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoQtd: { color: temaTotem.texto, fontSize: 24, fontWeight: '900' },
  numeroQtd: { color: temaTotem.texto, fontSize: 20, fontWeight: '900' },
  finalizar: {
    minHeight: 76,
    borderRadius: 20,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 12,
  },
  finalizarDesligado: { backgroundColor: temaTotem.bordaTecla },
  textoFinalizar: { color: '#FFFFFF', fontSize: 21, fontWeight: '900', textAlign: 'center' },
});

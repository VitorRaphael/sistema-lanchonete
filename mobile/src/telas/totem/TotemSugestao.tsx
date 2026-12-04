import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ProdutoDaVitrine } from '../../contrato';
import { ItemDoCarrinho } from '../../totem/carrinho';
import { formatarReais } from '../../totem/formato';
import { temaTotem } from '../../totem/tema';
import { FonteDaFoto, FotoDoProduto } from './FotoDoProduto';

/**
 * A ÚNICA sugestão do fim do pedido (pesquisa de 2026-11-26): poucos itens,
 * pode escolher mais de um, e "Continuar sem" do mesmo tamanho que "Continuar".
 * Desde 2026-12-01 o título, o subtítulo e os itens vêm da oferta do Núcleo,
 * que analisa a sacola de cada cliente (combo, porção, bebida, açaí...).
 */

type Props = {
  titulo: string;
  subtitulo?: string;
  sugeridos: ProdutoDaVitrine[];
  carrinho: ItemDoCarrinho[];
  fonteDaFoto: FonteDaFoto;
  carregando: boolean;
  aoAdicionar: (produtoId: number) => void;
  aoContinuar: () => void;
  aoInteragir: () => void;
  aoPedirSaida: () => void;
};

export function TotemSugestao({
  titulo,
  subtitulo = 'Toque para colocar no pedido. Pode escolher mais de um.',
  sugeridos,
  carrinho,
  fonteDaFoto,
  carregando,
  aoAdicionar,
  aoContinuar,
  aoInteragir,
  aoPedirSaida,
}: Props) {
  const quantidade = (id: number) =>
    carrinho.filter((i) => i.produto_id === id).reduce((n, i) => n + i.quantidade, 0);
  const escolheuAlgum = sugeridos.some((p) => quantidade(p.id) > 0);

  return (
    <View style={estilos.tela} onTouchStart={aoInteragir}>
      <Pressable
        accessibilityLabel="Área administrativa"
        delayLongPress={5000}
        onLongPress={aoPedirSaida}
        style={estilos.cantoSecreto}
      />
      <Text style={estilos.titulo}>{titulo}</Text>
      <Text style={estilos.subtitulo}>{subtitulo}</Text>

      <View style={estilos.grade}>
        {sugeridos.map((produto) => {
          const n = quantidade(produto.id);
          return (
            <Pressable
              key={produto.id}
              accessibilityRole="button"
              accessibilityLabel={`Adicionar ${produto.nome}`}
              onPress={() => {
                aoInteragir();
                aoAdicionar(produto.id);
              }}
              style={({ pressed }) => [estilos.cartao, n > 0 && estilos.cartaoEscolhido, pressed && estilos.pressionado]}
            >
              <FotoDoProduto produto={produto} fonteDaFoto={fonteDaFoto} estilo={estilos.foto} />
              {n > 0 ? (
                <View style={estilos.selo}>
                  <Text style={estilos.textoSelo}>{n}</Text>
                </View>
              ) : null}
              <Text style={estilos.nome} numberOfLines={2}>
                {produto.nome}
              </Text>
              <Text style={estilos.preco}>{formatarReais(produto.preco)}</Text>
            </Pressable>
          );
        })}
      </View>

      <View style={estilos.rodape}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={escolheuAlgum ? 'Continuar' : 'Continuar sem adicionar'}
          disabled={carregando}
          onPress={() => {
            aoInteragir();
            aoContinuar();
          }}
          style={[estilos.botao, escolheuAlgum ? estilos.botaoPrincipal : estilos.botaoNeutro]}
        >
          <Text style={escolheuAlgum ? estilos.textoPrincipal : estilos.textoNeutro}>
            {carregando ? 'Calculando...' : escolheuAlgum ? 'Continuar →' : 'Continuar sem adicionar →'}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: temaTotem.fundo, padding: 32, alignItems: 'center', justifyContent: 'center', gap: 16 },
  cantoSecreto: { position: 'absolute', top: 0, left: 0, width: 96, height: 96 },
  titulo: { color: temaTotem.texto, fontSize: 40, fontWeight: '900', textAlign: 'center' },
  subtitulo: { color: temaTotem.textoSecundario, fontSize: 20, fontWeight: '700', textAlign: 'center' },
  grade: { flexDirection: 'row', gap: 20, marginTop: 16, flexWrap: 'wrap', justifyContent: 'center' },
  cartao: {
    width: 230,
    backgroundColor: temaTotem.superficie,
    borderRadius: 22,
    borderWidth: 2,
    borderColor: temaTotem.borda,
    overflow: 'hidden',
    paddingBottom: 14,
  },
  cartaoEscolhido: { borderColor: temaTotem.laranja, backgroundColor: temaTotem.laranjaSuave },
  pressionado: { transform: [{ scale: 0.98 }] },
  foto: { width: '100%', aspectRatio: 1 },
  selo: {
    position: 'absolute',
    top: 10,
    right: 10,
    minWidth: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: temaTotem.roxo,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoSelo: { color: '#FFFFFF', fontSize: 20, fontWeight: '900' },
  nome: { color: temaTotem.texto, fontSize: 19, fontWeight: '900', paddingHorizontal: 12, paddingTop: 10, minHeight: 56 },
  preco: { color: temaTotem.laranjaEscuro, fontSize: 22, fontWeight: '900', paddingHorizontal: 12 },
  rodape: { flexDirection: 'row', marginTop: 24, width: '100%', maxWidth: 720 },
  botao: { flex: 1, minHeight: 80, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  botaoPrincipal: { backgroundColor: temaTotem.laranja },
  botaoNeutro: { backgroundColor: temaTotem.superficie, borderWidth: 2, borderColor: temaTotem.borda },
  textoPrincipal: { color: '#FFFFFF', fontSize: 24, fontWeight: '900' },
  textoNeutro: { color: temaTotem.texto, fontSize: 24, fontWeight: '900' },
});

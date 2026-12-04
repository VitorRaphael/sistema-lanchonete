import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { TipoConsumoTotem, temaTotem } from '../../totem/tema';

const LOGO_DA_LOJA = require('../../../assets/logo.png');

/**
 * A primeira tela do totem desde 2026-11-26: "Comer aqui" ou "Para levar" com
 * um toque, e o cliente já está no cardápio. O nome ficou para o fim.
 *
 * Desde a segunda rodada (2026-11-26): só a logo, grande, e a pergunta; os dois
 * cartões sem borda de cor, destacados do fundo pela sombra.
 */
type Props = {
  loja: string;
  aoEscolher: (tipo: TipoConsumoTotem) => void;
  aoVoltar?: () => void;
  aoInteragir: () => void;
  aoPedirSaida: () => void;
};

export function TotemConsumo({
  loja,
  aoEscolher,
  aoVoltar,
  aoInteragir,
  aoPedirSaida,
}: Props) {
  return (
    <View style={estilos.tela} onTouchStart={aoInteragir}>
      <Pressable
        accessibilityLabel="Área administrativa"
        delayLongPress={5000}
        onLongPress={aoPedirSaida}
        style={estilos.cantoSecreto}
      />

      <View style={estilos.topo}>
        <Image
          source={LOGO_DA_LOJA}
          resizeMode="contain"
          accessibilityLabel={`Logo ${loja}`}
          style={estilos.logo}
        />
        <Text style={estilos.titulo}>Onde você prefere comer?</Text>
      </View>

      <View style={estilos.opcoes}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Consumir no local"
          onPress={() => {
            aoInteragir();
            aoEscolher('LOCAL');
          }}
          style={({ pressed }) => [estilos.cartaoOpcao, pressed && estilos.cartaoPressionado]}
        >
          <View style={estilos.circuloIcone}>
            <Text style={estilos.icone}>🍽️</Text>
          </View>
          <Text style={estilos.tituloOpcao}>Consumir no local</Text>
          <Text style={estilos.descricaoOpcao}>Servido na bandeja para aproveitar aqui</Text>
        </Pressable>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Para levar"
          onPress={() => {
            aoInteragir();
            aoEscolher('VIAGEM');
          }}
          style={({ pressed }) => [estilos.cartaoOpcao, pressed && estilos.cartaoPressionado]}
        >
          <View style={estilos.circuloIcone}>
            <EmbalagemParaViagem />
          </View>
          <Text style={estilos.tituloOpcao}>Para levar</Text>
          <Text style={estilos.descricaoOpcao}>Embalado para viagem</Text>
        </Pressable>
      </View>

      {aoVoltar ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Voltar"
          onPress={() => {
            aoInteragir();
            aoVoltar();
          }}
          style={estilos.botaoVoltar}
        >
          <Text style={estilos.textoVoltar}>← Voltar</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

/** Caixa de comida para viagem, em traço cinza: neutra, sem cor de loja. */
function EmbalagemParaViagem() {
  const traco = {
    stroke: temaTotem.textoSecundario,
    strokeWidth: 3,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    fill: 'none',
  };
  return (
    <Svg width={54} height={54} viewBox="0 0 64 64" accessibilityElementsHidden importantForAccessibility="no">
      <Path d="M26 15 C26 6 38 6 38 15" {...traco} />
      <Path d="M10 24 L20 15 H44 L54 24" {...traco} />
      <Path d="M20 15 L32 24 L44 15" {...traco} />
      <Path d="M10 24 H54 L48 56 H16 Z" {...traco} />
    </Svg>
  );
}

const estilos = StyleSheet.create({
  logo: { width: 260, height: 260, borderRadius: 36 },
  tela: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 32,
    gap: 26,
  },
  cantoSecreto: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: 96,
    height: 96,
  },
  topo: {
    alignItems: 'center',
    gap: 22,
  },
  titulo: {
    color: temaTotem.texto,
    fontSize: 38,
    fontWeight: '900',
    textAlign: 'center',
  },
  opcoes: {
    flexDirection: 'row',
    gap: 24,
    width: '100%',
    maxWidth: 840,
    justifyContent: 'center',
  },
  cartaoOpcao: {
    flex: 1,
    minHeight: 280,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 32,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 16,
    // Sem borda: a sombra larga e macia é que solta o cartão do fundo bege.
    shadowColor: '#0F172A',
    shadowOpacity: 0.18,
    shadowRadius: 28,
    shadowOffset: { width: 0, height: 14 },
    elevation: 12,
  },
  cartaoPressionado: {
    transform: [{ scale: 0.98 }],
    shadowOpacity: 0.1,
    elevation: 5,
  },
  circuloIcone: {
    width: 96,
    height: 96,
    borderRadius: 48,
    backgroundColor: temaTotem.superficiePedra,
    alignItems: 'center',
    justifyContent: 'center',
  },
  icone: {
    fontSize: 48,
  },
  tituloOpcao: {
    color: temaTotem.texto,
    fontSize: 28,
    fontWeight: '900',
    textAlign: 'center',
  },
  descricaoOpcao: {
    color: temaTotem.textoSecundario,
    fontSize: 17,
    textAlign: 'center',
    lineHeight: 23,
  },
  botaoVoltar: {
    minHeight: 54,
    paddingHorizontal: 26,
    borderRadius: 999,
    backgroundColor: temaTotem.superficieSuave,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    justifyContent: 'center',
    alignItems: 'center',
  },
  textoVoltar: {
    color: temaTotem.textoSecundario,
    fontSize: 18,
    fontWeight: '700',
  },
});

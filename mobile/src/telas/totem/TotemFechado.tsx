import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { temaTotem } from '../../totem/tema';

const LOGO_DA_LOJA = require('../../../assets/logo.png');

type Props = {
  loja: string;
  aoPedirSaida: () => void;
};

export function TotemFechado({ loja, aoPedirSaida }: Props) {
  return (
    <View style={estilos.tela}>
      <Pressable
        accessibilityLabel="Área administrativa"
        delayLongPress={5000}
        onLongPress={aoPedirSaida}
        style={estilos.cantoSecreto}
      />
      <View style={estilos.cartao}>
        <View style={estilos.caixaLogo}>
          <Image
            source={LOGO_DA_LOJA}
            resizeMode="contain"
            accessibilityLabel="Logo da loja"
            style={estilos.logo}
          />
        </View>
        <View style={estilos.selo}>
          <Text style={estilos.loja}>{loja}</Text>
        </View>
        <Text style={estilos.titulo}>Totem fechado no momento</Text>
        <Text style={estilos.subtitulo}>
          Aguardando a abertura do caixa. Assim que o atendimento começar, o cardápio aparecerá aqui.
        </Text>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  cantoSecreto: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: 96,
    height: 96,
  },
  cartao: {
    width: '100%',
    maxWidth: 680,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 40,
    alignItems: 'center',
    gap: 18,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 6 },
    elevation: 4,
  },
  caixaLogo: {
    width: 84,
    height: 84,
    borderRadius: 18,
    backgroundColor: temaTotem.superficie,
    shadowColor: '#000',
    shadowOpacity: 0.1,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 3,
    alignItems: 'center',
    justifyContent: 'center',
  },
  logo: {
    width: 84,
    height: 84,
    borderRadius: 18,
  },
  selo: {
    backgroundColor: temaTotem.roxoSuave,
    borderColor: temaTotem.roxoBorda,
    borderWidth: 1.5,
    paddingHorizontal: 20,
    paddingVertical: 7,
    borderRadius: 999,
  },
  loja: {
    color: temaTotem.roxoEscuro,
    fontSize: 18,
    fontWeight: '900',
    letterSpacing: 1,
    textTransform: 'uppercase',
  },
  titulo: {
    color: temaTotem.texto,
    fontSize: 36,
    fontWeight: '900',
    textAlign: 'center',
  },
  subtitulo: {
    color: temaTotem.textoSecundario,
    fontSize: 20,
    textAlign: 'center',
    lineHeight: 28,
  },
});

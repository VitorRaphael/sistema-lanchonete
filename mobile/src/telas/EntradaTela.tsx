/**
 * A porta de entrada: quem está usando este aparelho?
 *
 * Decisão do Vitor (V2 Fase 4): um app só, com dois papéis. A visão já dizia
 * que o app do dono "na loja, vira mais um atendente" — num projeto só isso
 * sai de graça, e em dois exigiria instalar dois aplicativos no mesmo celular.
 *
 * **Esta tela não é um menu que fica no caminho.** Ela aparece exatamente
 * quando o aparelho não sabe quem é: sem caixa pareado e sem sessão de dono.
 * O celular do garçom, que pareou uma vez, vai direto ao salão em toda
 * abertura — a pergunta não se repete (ver o `App.tsx`).
 */

import { Image, Platform, StyleSheet, Text, View, ViewStyle } from 'react-native';

import { cores } from '../cores';
import { Cartao, Insignia, Rotulo, Toque } from '../ui';

const sombraElevada: ViewStyle = Platform.select({
  ios: {
    shadowColor: '#151821',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.07,
    shadowRadius: 10,
  },
  android: {
    elevation: 2,
  },
  default: {
    shadowColor: '#151821',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.07,
    shadowRadius: 10,
  },
}) as ViewStyle;

type Props = {
  aoEscolherTotem: () => void;
  aoEscolherDono: () => void;
};

export function EntradaTela({ aoEscolherTotem, aoEscolherDono }: Props) {
  return (
    <View style={estilos.tela}>
      <View style={estilos.centro}>
        <View style={[estilos.logoMoldura, sombraElevada]}>
          <Image
            source={require('../../assets/logo.png')}
            resizeMode="contain"
            accessibilityLabel="Logo da loja"
            accessibilityIgnoresInvertColors
            style={estilos.logoImagem}
          />
        </View>
        <Rotulo style={estilos.sobre}>Lanchonete</Rotulo>
        <Text accessibilityRole="header" style={estilos.marca}>
          Sistema Lanchonete
        </Text>
        <Text style={estilos.subtitulo}>Quem está usando este aparelho?</Text>
      </View>

      <View style={estilos.escolhas}>
        <Escolha
          glifo="✎"
          titulo="Totem"
          texto="Tablet de autoatendimento do balcão. Precisa do código do caixa, lido na tela de Configurações. Funciona na rede da loja, sem internet."
          selo="REDE DA LOJA"
          aoTocar={aoEscolherTotem}
        />
        <Escolha
          glifo="▤"
          titulo="Dona da loja"
          texto="Acompanhar a loja de longe. Precisa de e-mail, senha e internet — e mostra o que o caixa já fechou, não o que está acontecendo agora."
          selo="INTERNET"
          aoTocar={aoEscolherDono}
        />
      </View>
    </View>
  );
}

function Escolha({
  glifo,
  titulo,
  texto,
  selo,
  aoTocar,
}: {
  glifo: string;
  titulo: string;
  texto: string;
  selo: string;
  aoTocar: () => void;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={`${titulo}. ${texto}`}
      onPress={aoTocar}
    >
      <Cartao style={[estilos.cartao, sombraElevada]}>
        <View style={estilos.cartaoTopo}>
          <Insignia glifo={glifo} />
          <View style={estilos.cartaoTitulos}>
            <Text style={estilos.cartaoTitulo}>{titulo}</Text>
            <Rotulo>{selo}</Rotulo>
          </View>
          <Text style={estilos.seta}>›</Text>
        </View>
        <Text style={estilos.cartaoTexto}>{texto}</Text>
      </Cartao>
    </Toque>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo, justifyContent: 'center' },
  centro: { alignItems: 'center', paddingHorizontal: 24, paddingBottom: 32, gap: 6 },
  logoMoldura: {
    width: 76,
    height: 76,
    borderRadius: 16,
    marginBottom: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  logoImagem: { width: 76, height: 76, borderRadius: 16 },
  sobre: { color: cores.textoFraquissimo },
  marca: { color: cores.acento, fontSize: 32, fontWeight: '900' },
  subtitulo: { color: cores.textoFraco, fontSize: 16, textAlign: 'center', marginTop: 4 },
  escolhas: { paddingHorizontal: 20, gap: 14 },
  cartao: {
    backgroundColor: cores.superficie,
    borderColor: cores.borda,
    borderRadius: 18,
    padding: 18,
    gap: 12,
  },
  cartaoTopo: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  cartaoTitulos: { flex: 1, gap: 2 },
  cartaoTitulo: { color: cores.texto, fontSize: 21, fontWeight: '800' },
  seta: { color: cores.textoFraquissimo, fontSize: 28 },
  cartaoTexto: { color: cores.textoFraco, fontSize: 14, lineHeight: 20 },
});

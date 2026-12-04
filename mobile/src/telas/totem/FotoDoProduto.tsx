import { Image, ImageSourcePropType, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';

import { ProdutoDaVitrine } from '../../contrato';
import { temaTotem } from '../../totem/tema';

/** Quem monta o fluxo sabe de onde vem a foto (rota nova ou base64 antigo). */
export type FonteDaFoto = (produto: ProdutoDaVitrine) => ImageSourcePropType | null;

type Props = {
  produto: ProdutoDaVitrine;
  fonteDaFoto: FonteDaFoto;
  estilo: StyleProp<ViewStyle>;
  tamanhoDaLetra?: number;
};

/** A foto do produto, ou a inicial do nome num quadro laranja claro. */
export function FotoDoProduto({ produto, fonteDaFoto, estilo, tamanhoDaLetra = 48 }: Props) {
  const fonte = fonteDaFoto(produto);
  return (
    <View style={[estilos.caixa, estilo]}>
      {fonte ? (
        <Image source={fonte} resizeMode="cover" style={estilos.imagem} accessibilityIgnoresInvertColors />
      ) : (
        <Text style={[estilos.inicial, { fontSize: tamanhoDaLetra }]}>
          {produto.nome.trim().charAt(0).toUpperCase()}
        </Text>
      )}
    </View>
  );
}

const estilos = StyleSheet.create({
  caixa: {
    backgroundColor: temaTotem.laranjaSuave,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  imagem: { width: '100%', height: '100%' },
  inicial: { color: temaTotem.laranjaTexto, fontWeight: '900' },
});

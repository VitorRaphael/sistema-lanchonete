/** A assinatura manuscrita do consumo, redesenhada do traço que o PDV guardou. */

import { StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { caminhoDoTraco, lerTraco } from '../dono/equipe';
import { cores } from '../dono/tema';

export function Assinatura({ json }: { json: string | null }) {
  const traco = lerTraco(json);
  if (traco === null) {
    return <Text style={estilos.sem}>Sem assinatura (consumo lançado antes da assinatura existir).</Text>;
  }
  return (
    <View style={estilos.quadro} accessible accessibilityLabel="Assinatura de quem retirou">
      <Svg width="100%" height={96} viewBox={`0 0 ${traco.largura} ${traco.altura}`} preserveAspectRatio="xMidYMid meet">
        {traco.tracos.map((linha, i) => (
          <Path
            key={i}
            d={caminhoDoTraco(linha)}
            stroke={cores.texto}
            strokeWidth={2.4}
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        ))}
      </Svg>
    </View>
  );
}

const estilos = StyleSheet.create({
  quadro: { backgroundColor: cores.superficie, borderRadius: 12, borderWidth: 1, borderColor: cores.borda, padding: 6 },
  sem: { color: cores.textoFraco, fontSize: 12, fontStyle: 'italic' },
});

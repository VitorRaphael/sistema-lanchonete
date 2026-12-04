/**
 * A assinatura do consumo em tela cheia (pedido do Vitor, 2026-11-25).
 *
 * O quadro pequeno dentro do pagamento era apertado para assinar com o dedo.
 * Aqui a tela inteira é o papel: uma linha preta reta embaixo, como numa folha
 * de assinatura, o **X** no canto superior esquerdo desiste (nada é guardado) e
 * o **✓** no canto superior direito confirma — só acende quando o traço já é
 * uma assinatura de verdade (`assinatura.ts`, a mesma regra de antes).
 *
 * O traço sai no espaço da tela em que foi feito (`w`, `h`): o PDV redesenha
 * escalando, então assinar num quadro grande não muda nada do outro lado.
 *
 * Ajuste de 2026-11-26 (pedido do Vitor): o papel abre **deitado e travado num
 * lado só** (não gira com o sensor), porque uma assinatura é larga e o celular
 * em pé dava pouca linha; ao sair, o app volta a ficar em pé. O "Limpar" do topo virou o botão **repetir** (↻) na ponta
 * direita da linha, onde o dedo já está quando a assinatura sai torta.
 */

import * as ScreenOrientation from 'expo-screen-orientation';
import { useEffect, useRef, useState } from 'react';
import { GestureResponderEvent, Modal, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';

import { Tracos, acrescentarPonto, assinaturaEmJson, novoTraco } from '../assinatura';
import { caminhoDoTraco } from '../dono/equipe';
import { Toque } from '../ui';
import { visual } from './visualAtendente';

type Props = {
  visivel: boolean;
  /** Quem está assinando, para o título. */
  nome: string | null;
  aoConfirmar: (json: string) => void;
  aoCancelar: () => void;
};

/** A linha da assinatura fica a esta fração da altura do papel. */
const ALTURA_DA_LINHA = 0.72;
/** O botão repetir, na ponta direita da linha. */
const TAMANHO_REPETIR = 48;
const MARGEM_DA_LINHA = 28;

export function AssinaturaTelaCheia({ visivel, nome, aoConfirmar, aoCancelar }: Props) {
  return (
    <Modal
      visible={visivel}
      animationType="slide"
      presentationStyle="fullScreen"
      onRequestClose={aoCancelar}
      statusBarTranslucent
    >
      {/* Remontado a cada abertura: o papel nasce em branco toda vez. */}
      {visivel ? <Papel nome={nome} aoConfirmar={aoConfirmar} aoCancelar={aoCancelar} /> : null}
    </Modal>
  );
}

function Papel({ nome, aoConfirmar, aoCancelar }: Omit<Props, 'visivel'>) {
  const [tracos, setTracos] = useState<Tracos>([]);
  const [tamanho, setTamanho] = useState({ largura: 0, altura: 0 });
  // Lidos e escritos só nos eventos de toque: o evento chega várias vezes antes
  // de a tela repintar, e o estado ainda estaria velho.
  const tracosAtuais = useRef<Tracos>([]);

  function mudar(novos: Tracos) {
    tracosAtuais.current = novos;
    setTracos(novos);
  }

  // Deitado enquanto o papel está aberto, num lado só: `LANDSCAPE` deixaria o
  // sensor virar a tela 180° no meio da assinatura. Em pé de novo ao fechar (o
  // app todo é retrato, `app.json`). Best-effort: sem o módulo nativo, assina
  // em pé.
  useEffect(() => {
    ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.LANDSCAPE_RIGHT).catch(() => {});
    return () => {
      ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.PORTRAIT_UP).catch(() => {});
    };
  }, []);

  const posicao = (e: GestureResponderEvent) => [e.nativeEvent.locationX, e.nativeEvent.locationY] as const;
  const json = assinaturaEmJson(tamanho.largura, tamanho.altura, tracos);

  return (
    <SafeAreaView style={estilos.tela} edges={['top', 'bottom', 'left', 'right']}>
      <View style={estilos.topo}>
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Cancelar assinatura"
          onPress={aoCancelar}
          hitSlop={12}
          style={estilos.botaoCanto}
        >
          <IconeX cor={visual.texto} />
        </Toque>
        <View style={estilos.titulos}>
          <Text style={estilos.titulo} numberOfLines={1}>
            {nome ? `Assinatura de ${nome}` : 'Assinatura'}
          </Text>
        </View>
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Confirmar assinatura"
          accessibilityState={{ disabled: json === null }}
          disabled={json === null}
          onPress={() => {
            if (json !== null) aoConfirmar(json);
          }}
          hitSlop={12}
          style={[estilos.botaoCanto, estilos.confirmar, json === null && estilos.confirmarDesligado]}
        >
          <IconeVisto cor={visual.acentoTexto} />
        </Toque>
      </View>

      <View
        testID="papel-da-assinatura"
        style={estilos.papel}
        onLayout={(e) => {
          const { width, height } = e.nativeEvent.layout;
          // O papel muda de tamanho quando a tela deita ao abrir: um traço
          // feito no tamanho antigo sairia deformado no PDV, então recomeça.
          if (width !== tamanho.largura || height !== tamanho.altura) mudar([]);
          setTamanho({ largura: width, altura: height });
        }}
        accessibilityLabel="Quadro de assinatura"
        onStartShouldSetResponder={() => true}
        onMoveShouldSetResponder={() => true}
        onResponderTerminationRequest={() => false}
        onResponderGrant={(e) => mudar(novoTraco(tracosAtuais.current, ...posicao(e)))}
        onResponderMove={(e) => mudar(acrescentarPonto(tracosAtuais.current, ...posicao(e)))}
      >
        <View
          pointerEvents="none"
          style={[estilos.linha, { top: tamanho.altura * ALTURA_DA_LINHA }]}
        />
        {tracos.length === 0 ? (
          <Text
            pointerEvents="none"
            style={[estilos.dica, { top: tamanho.altura * ALTURA_DA_LINHA - 40 }]}
          >
            Assine em cima da linha
          </Text>
        ) : null}
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Repetir assinatura"
          onPress={() => mudar([])}
          hitSlop={12}
          style={[estilos.repetir, { top: tamanho.altura * ALTURA_DA_LINHA - TAMANHO_REPETIR / 2 }]}
        >
          <IconeRepetir cor={visual.texto} />
        </Toque>
        <Svg width="100%" height="100%" pointerEvents="none" style={StyleSheet.absoluteFill}>
          {tracos.map((linha, i) => (
            <Path
              key={i}
              d={caminhoDoTraco(linha)}
              stroke="#000000"
              strokeWidth={3}
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="none"
            />
          ))}
        </Svg>
      </View>
    </SafeAreaView>
  );
}

function IconeX({ cor }: { cor: string }) {
  return (
    <Svg width={28} height={28} viewBox="0 0 24 24">
      <Path d="M6 6l12 12M18 6L6 18" stroke={cor} strokeWidth={2.4} strokeLinecap="round" />
    </Svg>
  );
}

function IconeRepetir({ cor }: { cor: string }) {
  return (
    <Svg width={26} height={26} viewBox="0 0 24 24">
      <Path
        d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4.5h4.5"
        stroke={cor}
        strokeWidth={2.2}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </Svg>
  );
}

function IconeVisto({ cor }: { cor: string }) {
  return (
    <Svg width={28} height={28} viewBox="0 0 24 24">
      <Path
        d="M5 12.5l4.5 4.5L19 7.5"
        stroke={cor}
        strokeWidth={2.6}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </Svg>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: '#FFFFFF' },
  topo: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 8,
    gap: 12,
    borderBottomWidth: 1,
    borderBottomColor: visual.borda,
  },
  botaoCanto: {
    width: 52,
    height: 52,
    borderRadius: 26,
    alignItems: 'center',
    justifyContent: 'center',
  },
  confirmar: { backgroundColor: visual.livre },
  confirmarDesligado: { backgroundColor: visual.controle },
  titulos: { flex: 1, alignItems: 'center', gap: 2 },
  titulo: { color: visual.texto, fontSize: 17, fontWeight: '700' },
  papel: { flex: 1, backgroundColor: '#FFFFFF', overflow: 'hidden' },
  linha: {
    position: 'absolute',
    left: MARGEM_DA_LINHA,
    // A linha termina antes do botão repetir, que fecha a ponta dela.
    right: MARGEM_DA_LINHA + TAMANHO_REPETIR + 8,
    height: 2,
    backgroundColor: '#000000',
  },
  repetir: {
    position: 'absolute',
    right: MARGEM_DA_LINHA,
    width: TAMANHO_REPETIR,
    height: TAMANHO_REPETIR,
    borderRadius: TAMANHO_REPETIR / 2,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: visual.borda,
    backgroundColor: '#FFFFFF',
  },
  dica: {
    position: 'absolute',
    alignSelf: 'center',
    color: visual.textoFraco,
    fontSize: 16,
  },
});

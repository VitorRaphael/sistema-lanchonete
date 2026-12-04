/**
 * As peças comuns das telas: o vocabulário do PDV (cartão, pílula, botão
 * âmbar, campo com anel de foco) traduzido para o toque.
 *
 * Existe porque as sete telas repetiam o mesmo botão, o mesmo campo e o mesmo
 * cartão com valores copiados — e uma peça que diverge entre telas é o que faz
 * um app parecer três. O que é só do toque mora aqui: área mínima de 48px,
 * resposta visível ao pressionar (sem ela o garçom toca duas vezes e, no
 * pedido, duplica a comanda) e uma batida de vibração curta.
 *
 * Nada aqui conhece dinheiro, rede ou regra do contrato.
 *
 * **Tema.** As peças seguem a paleta do `ProvedorDeTema` mais próximo. Sem
 * provedor usa a paleta clara creme/bege de `cores.ts`; o fluxo do dono
 * embrulha tudo em `dono/tema.ts`. Os estilos de cada paleta são criados uma
 * vez só e guardados (`estilosDa`), então trocar de tema não recria StyleSheet
 * a cada renderização.
 */

import * as Haptics from 'expo-haptics';
import { ReactNode, createContext, useContext, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  PressableProps,
  StyleProp,
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  TextStyle,
  View,
  ViewStyle,
} from 'react-native';

import { cores as coresPadrao } from './cores';

/** Uma paleta é qualquer objeto com as chaves de `cores.ts`. */
export type Paleta = { readonly [K in keyof typeof coresPadrao]: string };

const TemaDaUi = createContext<Paleta>(coresPadrao);

/** Embrulha um pedaço do app numa paleta (o fluxo do dono usa o tema claro). */
export function ProvedorDeTema({ paleta, children }: { paleta: Paleta; children: ReactNode }) {
  return <TemaDaUi.Provider value={paleta}>{children}</TemaDaUi.Provider>;
}

/** A paleta em uso. */
export function usePaleta(): Paleta {
  return useContext(TemaDaUi);
}

const cacheDeEstilos = new Map<Paleta, ReturnType<typeof criarEstilos>>();
function estilosDa(paleta: Paleta) {
  let achados = cacheDeEstilos.get(paleta);
  if (achados === undefined) {
    achados = criarEstilos(paleta);
    cacheDeEstilos.set(paleta, achados);
  }
  return achados;
}
function useEstilos() {
  return estilosDa(usePaleta());
}

/** A escala do PDV (cartões de 14px, pílulas redondas), uma só para o app. */
export const medidas = {
  raioCartao: 14,
  raioCampo: 12,
  alvoMinimo: 48,
} as const;

/**
 * Vibração curta. Falha em silêncio: aparelho sem motor não é erro de tela.
 *
 * A falha pode chegar de dois jeitos, e os dois são engolidos: síncrona (o
 * `catch`) ou como promise recusada (o `.catch` de cada chamada). Sem o segundo,
 * o `try` não pega nada — a recusa chega depois — e cada toque deixava um
 * "Uncaught (in promise)" no console; no Expo Go do SDK 58 o `impactAsync`
 * recusa com "suspend export … no async context" (relato de 2026-11-01).
 */
export function batida(tipo: 'leve' | 'sucesso' | 'aviso' = 'leve') {
  const ignorar = () => {
    // sem motor de vibração, ou o runtime recusou: o toque segue valendo
  };
  try {
    if (tipo === 'leve') Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(ignorar);
    else
      Haptics.notificationAsync(
        tipo === 'sucesso'
          ? Haptics.NotificationFeedbackType.Success
          : Haptics.NotificationFeedbackType.Warning,
      ).catch(ignorar);
  } catch {
    ignorar();
  }
}

// ---------------------------------------------------------------------------
// Toque
// ---------------------------------------------------------------------------

type ToqueProps = Omit<PressableProps, 'style'> & {
  style?: StyleProp<ViewStyle>;
  /** Estilo extra enquanto o dedo está em cima. */
  estiloPressionado?: StyleProp<ViewStyle>;
  /** `false` para telas em que a batida seria ruído (a lista de produtos usa). */
  vibrar?: boolean;
  children: ReactNode;
};

/** `Pressable` com resposta visível e vibração. É a base de todo toque do app. */
export function Toque({
  style,
  estiloPressionado,
  vibrar = true,
  onPress,
  children,
  ...resto
}: ToqueProps) {
  const estilos = useEstilos();
  return (
    <Pressable
      {...resto}
      onPress={(evento) => {
        if (vibrar) batida('leve');
        onPress?.(evento);
      }}
      style={({ pressed }) => [style, pressed && estilos.pressionado, pressed && estiloPressionado]}
    >
      {children}
    </Pressable>
  );
}

// ---------------------------------------------------------------------------
// Botão
// ---------------------------------------------------------------------------

type BotaoProps = {
  rotulo: string;
  aoTocar: () => void;
  /** `primario` é o âmbar cheio; `secundario` é o contorno; `link` é só texto. */
  variante?: 'primario' | 'secundario' | 'link';
  desligado?: boolean;
  ocupado?: boolean;
  style?: StyleProp<ViewStyle>;
};

export function Botao({
  rotulo,
  aoTocar,
  variante = 'primario',
  desligado = false,
  ocupado = false,
  style,
}: BotaoProps) {
  const inerte = desligado || ocupado;
  const estilos = useEstilos();
  const cores = usePaleta();
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={rotulo}
      accessibilityState={{ disabled: inerte, busy: ocupado }}
      disabled={inerte}
      onPress={aoTocar}
      style={[
        estilos.botao,
        variante === 'primario' && estilos.botaoPrimario,
        variante === 'secundario' && estilos.botaoSecundario,
        variante === 'link' && estilos.botaoLink,
        desligado && estilos.botaoDesligado,
        style,
      ]}
    >
      {ocupado ? (
        <ActivityIndicator color={variante === 'primario' ? cores.acentoTexto : cores.acento} />
      ) : (
        <Text
          style={[
            estilos.botaoTexto,
            variante === 'primario' ? estilos.botaoTextoPrimario : estilos.botaoTextoClaro,
          ]}
        >
          {rotulo}
        </Text>
      )}
    </Toque>
  );
}

// ---------------------------------------------------------------------------
// Cartão, pílula, insígnia, rótulo
// ---------------------------------------------------------------------------

type CartaoProps = {
  children: ReactNode;
  /** A cor da borda: `aviso` e `perigo` são decisão de cor do contrato. */
  tom?: 'neutro' | 'aviso' | 'perigo' | 'marca';
  style?: StyleProp<ViewStyle>;
};

export function Cartao({ children, tom = 'neutro', style }: CartaoProps) {
  const estilos = useEstilos();
  const cores = usePaleta();
  const borda = { neutro: cores.borda, aviso: cores.aviso, perigo: cores.perigo, marca: cores.acento }[tom];
  return <View style={[estilos.cartao, { borderColor: borda }, style]}>{children}</View>;
}

type PilulaProps = {
  rotulo: string;
  ativa: boolean;
  aoTocar: () => void;
};

/** A pílula de filtro do PDV: âmbar quando escolhida, apagada quando não. */
export function Pilula({ rotulo, ativa, aoTocar }: PilulaProps) {
  const estilos = useEstilos();
  return (
    <Toque
      accessibilityRole="button"
      accessibilityState={{ selected: ativa }}
      onPress={aoTocar}
      style={[estilos.pilula, ativa && estilos.pilulaAtiva]}
    >
      <Text style={[estilos.pilulaTexto, ativa && estilos.pilulaTextoAtiva]}>{rotulo}</Text>
    </Toque>
  );
}

/** A etiqueta miúda em caixa-alta que o PDV usa para dizer "o que é isto". */
export function Rotulo({ children, style }: { children: ReactNode; style?: StyleProp<TextStyle> }) {
  const estilos = useEstilos();
  return <Text style={[estilos.rotulo, style]}>{children}</Text>;
}

/** O círculo com glifo que abre os cartões do PDV. */
export function Insignia({ glifo, cor }: { glifo: string; cor?: string }) {
  const estilos = useEstilos();
  const paleta = usePaleta();
  cor = cor ?? paleta.destaque;
  return (
    <View style={[estilos.insignia, { borderColor: cor }]}>
      <Text style={[estilos.insigniaGlifo, { color: cor }]}>{glifo}</Text>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Campo
// ---------------------------------------------------------------------------

/** Campo com o anel âmbar no foco — o mesmo gesto da busca do PDV. */
export function Campo(props: TextInputProps) {
  const [focado, setFocado] = useState(false);
  const estilos = useEstilos();
  const cores = usePaleta();
  return (
    <TextInput
      placeholderTextColor={cores.textoFraquissimo}
      selectionColor={cores.acento}
      cursorColor={cores.acento}
      {...props}
      onFocus={(e) => {
        setFocado(true);
        props.onFocus?.(e);
      }}
      onBlur={(e) => {
        setFocado(false);
        props.onBlur?.(e);
      }}
      style={[estilos.campo, focado && estilos.campoFocado, props.style]}
    />
  );
}

function criarEstilos(cores: Paleta) {
  return StyleSheet.create({
  pressionado: { opacity: 0.72, transform: [{ scale: 0.985 }] },

  botao: {
    minHeight: medidas.alvoMinimo + 8,
    borderRadius: medidas.raioCampo,
    paddingHorizontal: 18,
    alignItems: 'center',
    justifyContent: 'center',
  },
  botaoPrimario: { backgroundColor: cores.acento },
  botaoSecundario: { borderWidth: 1, borderColor: cores.borda, backgroundColor: cores.superficie },
  botaoLink: { minHeight: medidas.alvoMinimo },
  botaoDesligado: { opacity: 0.4 },
  botaoTexto: { fontSize: 17, fontWeight: '800' },
  botaoTextoPrimario: { color: cores.acentoTexto },
  botaoTextoClaro: { color: cores.destaque, fontSize: 16, fontWeight: '700' },

  cartao: {
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderRadius: medidas.raioCartao,
    padding: 16,
    gap: 6,
  },

  pilula: {
    minHeight: 40,
    paddingHorizontal: 16,
    justifyContent: 'center',
    borderRadius: 999,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
  },
  pilulaAtiva: { backgroundColor: cores.acentoSuave, borderColor: cores.acento },
  pilulaTexto: { color: cores.textoFraco, fontSize: 14, fontWeight: '700' },
  pilulaTextoAtiva: { color: cores.textoSobreSuave },

  rotulo: {
    color: cores.textoFraquissimo,
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 1.5,
    textTransform: 'uppercase',
  },

  insignia: {
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: cores.superficie2,
  },
  insigniaGlifo: { fontSize: 20, fontWeight: '800' },

  campo: {
    minHeight: medidas.alvoMinimo + 6,
    backgroundColor: cores.superficie2,
    borderWidth: 1.5,
    borderColor: cores.borda,
    borderRadius: medidas.raioCampo,
    paddingHorizontal: 16,
    paddingVertical: 14,
    color: cores.texto,
    fontSize: 17,
  },
  campoFocado: { borderColor: cores.acento },

});
}

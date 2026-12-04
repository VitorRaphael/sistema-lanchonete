import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { temaTotem } from '../../totem/tema';

const LINHA_1 = ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'] as const;
const LINHA_2 = ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'] as const;
const LINHA_3 = ['Z', 'X', 'C', 'V', 'B', 'N', 'M'] as const;

const LINHA_NUM_1 = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'] as const;
const LINHA_NUM_2 = [',', '-', '.', '/', '+', '(', ')', ':'] as const;
const LINHA_NUM_3 = ['%', '#', '*', '?', '!'] as const;

type Props = {
  aoDigitar: (caractere: string) => void;
  aoApagar: () => void;
  aoLimpar: () => void;
  aoFechar: () => void;
  podeLimpar: boolean;
  /** Habilita modo 123/ABC com dígitos e pontuação simples para observações de pedido. */
  permitirNumeros?: boolean;
  /** Texto do botão principal de encerramento/confirmação do teclado. */
  textoFechar?: string;
  /** accessibilityLabel do botão principal de encerramento/confirmação. */
  labelFechar?: string;
  /** accessibilityLabel do botão de limpar o campo. */
  labelLimpar?: string;
  /** Ajuste de altura/espaçamento quando usado dentro de modais (ex.: observação). */
  compacto?: boolean;
};

/**
 * Teclado virtual próprio do totem (nome do cliente e observações do pedido):
 * - Impede a abertura do teclado nativo do Android (evitando saída do modo quiosque).
 * - Apenas caracteres ASCII compatíveis com impressoras térmicas (sem acentos/emojis).
 * - Teclas brancas amplas sobre bandeja bege quente, ocupando toda a largura útil do tablet.
 */
export function TecladoNomeTotem({
  aoDigitar,
  aoApagar,
  aoLimpar,
  aoFechar,
  podeLimpar,
  permitirNumeros = false,
  textoFechar = 'Fechar ⌄',
  labelFechar = 'Fechar teclado',
  labelLimpar = 'Limpar nome',
  compacto = false,
}: Props) {
  const [modoNumeros, setModoNumeros] = useState(false);

  function renderTecla(simbolo: string) {
    return (
      <Pressable
        key={simbolo}
        accessibilityRole="button"
        accessibilityLabel={`Tecla ${simbolo}`}
        onPress={() => aoDigitar(simbolo)}
        style={({ pressed }) => [
          estilos.tecla,
          compacto && estilos.teclaCompacta,
          pressed && estilos.teclaPressionada,
        ]}
      >
        {({ pressed }) => (
          <Text
            style={[
              estilos.textoTecla,
              compacto && estilos.textoTeclaCompacto,
              pressed && estilos.textoTeclaPressionada,
            ]}
          >
            {simbolo}
          </Text>
        )}
      </Pressable>
    );
  }

  const linha1 = modoNumeros ? LINHA_NUM_1 : LINHA_1;
  const linha2 = modoNumeros ? LINHA_NUM_2 : LINHA_2;
  const linha3 = modoNumeros ? LINHA_NUM_3 : LINHA_3;

  return (
    <View
      style={[estilos.container, compacto && estilos.containerCompacto]}
      accessibilityLabel="Teclado do totem"
    >
      <View style={[estilos.linha, compacto && estilos.linhaCompacta]}>
        {linha1.map(renderTecla)}
      </View>

      <View
        style={[
          estilos.linha,
          estilos.linhaRecuada,
          compacto && estilos.linhaCompacta,
        ]}
      >
        {linha2.map(renderTecla)}
      </View>

      <View style={[estilos.linha, compacto && estilos.linhaCompacta]}>
        {linha3.map(renderTecla)}
        {permitirNumeros && !modoNumeros ? renderTecla(',') : null}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Apagar letra"
          onPress={aoApagar}
          style={({ pressed }) => [
            estilos.tecla,
            compacto && estilos.teclaCompacta,
            estilos.teclaApagar,
            pressed && estilos.teclaApagarPressionada,
          ]}
        >
          {({ pressed }) => (
            <Text
              style={[
                estilos.textoApagar,
                compacto && estilos.textoTeclaCompacto,
                pressed && estilos.textoTeclaPressionada,
              ]}
            >
              ⌫
            </Text>
          )}
        </Pressable>
      </View>

      <View style={[estilos.linha, compacto && estilos.linhaCompacta]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={labelLimpar}
          disabled={!podeLimpar}
          onPress={aoLimpar}
          style={({ pressed }) => [
            estilos.teclaAcao,
            compacto && estilos.teclaAcaoCompacta,
            !podeLimpar && estilos.desligada,
            pressed && estilos.teclaAcaoPressionada,
          ]}
        >
          <Text style={[estilos.textoAcao, compacto && estilos.textoAcaoCompacto]}>Limpar</Text>
        </Pressable>

        {permitirNumeros ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={modoNumeros ? 'Alternar para letras' : 'Alternar para números'}
            onPress={() => setModoNumeros((atual) => !atual)}
            style={({ pressed }) => [
              estilos.teclaModo,
              compacto && estilos.teclaAcaoCompacta,
              modoNumeros && estilos.teclaModoAtiva,
              pressed && estilos.teclaAcaoPressionada,
            ]}
          >
            <Text
              style={[
                estilos.textoModo,
                compacto && estilos.textoAcaoCompacto,
                modoNumeros && estilos.textoModoAtivo,
              ]}
            >
              {modoNumeros ? 'ABC' : '123'}
            </Text>
          </Pressable>
        ) : null}

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Espaço"
          onPress={() => aoDigitar(' ')}
          style={({ pressed }) => [
            estilos.tecla,
            compacto && estilos.teclaCompacta,
            estilos.teclaEspaco,
            pressed && estilos.teclaPressionada,
          ]}
        >
          {({ pressed }) => (
            <Text
              style={[
                estilos.textoEspaco,
                compacto && estilos.textoEspacoCompacto,
                pressed && estilos.textoTeclaPressionada,
              ]}
            >
              ESPAÇO
            </Text>
          )}
        </Pressable>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel={labelFechar}
          onPress={aoFechar}
          style={({ pressed }) => [
            estilos.teclaConfirmar,
            compacto && estilos.teclaAcaoCompacta,
            pressed && estilos.teclaConfirmarPressionada,
          ]}
        >
          <Text style={[estilos.textoConfirmar, compacto && estilos.textoAcaoCompacto]}>
            {textoFechar}
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  container: {
    flex: 1,
    width: '100%',
    maxWidth: 1360,
    backgroundColor: temaTotem.superficieSuave,
    borderRadius: 24,
    paddingHorizontal: 12,
    paddingVertical: 14,
    gap: 10,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  containerCompacto: {
    flex: 0,
    borderRadius: 20,
    paddingHorizontal: 10,
    paddingVertical: 10,
    gap: 8,
  },
  linha: {
    flex: 1,
    flexDirection: 'row',
    gap: 8,
    justifyContent: 'center',
  },
  linhaCompacta: {
    flex: 0,
    gap: 7,
  },
  linhaRecuada: {
    paddingHorizontal: 18,
  },
  tecla: {
    flex: 1,
    minHeight: 60,
    borderRadius: 16,
    backgroundColor: temaTotem.superficie,
    borderWidth: 1.5,
    borderColor: temaTotem.bordaTecla,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#000',
    shadowOpacity: 0.04,
    shadowRadius: 2,
    shadowOffset: { width: 0, height: 2 },
    elevation: 1,
  },
  teclaCompacta: {
    minHeight: 54,
    borderRadius: 14,
  },
  teclaPressionada: {
    backgroundColor: temaTotem.laranja,
    borderColor: temaTotem.laranjaEscuro,
    transform: [{ scale: 0.97 }],
  },
  textoTecla: {
    color: temaTotem.texto,
    fontSize: 30,
    fontWeight: '900',
  },
  textoTeclaCompacto: {
    fontSize: 25,
  },
  textoTeclaPressionada: {
    color: '#FFFFFF',
  },
  teclaApagar: {
    flex: 1.65,
    backgroundColor: temaTotem.laranjaSuave,
    borderColor: temaTotem.laranjaBorda,
  },
  teclaApagarPressionada: {
    backgroundColor: temaTotem.laranja,
    borderColor: temaTotem.laranjaEscuro,
    transform: [{ scale: 0.97 }],
  },
  textoApagar: {
    color: temaTotem.laranjaEscuro,
    fontSize: 30,
    fontWeight: '900',
  },
  teclaEspaco: {
    flex: 4.4,
    backgroundColor: temaTotem.superficie,
  },
  textoEspaco: {
    color: temaTotem.textoSecundario,
    fontSize: 21,
    fontWeight: '800',
    letterSpacing: 2,
  },
  textoEspacoCompacto: {
    fontSize: 18,
  },
  teclaAcao: {
    flex: 1.35,
    minHeight: 60,
    borderRadius: 16,
    backgroundColor: temaTotem.superficiePedra,
    borderWidth: 1.5,
    borderColor: temaTotem.bordaTecla,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 12,
  },
  teclaAcaoCompacta: {
    minHeight: 54,
    borderRadius: 14,
  },
  teclaAcaoPressionada: {
    backgroundColor: temaTotem.laranjaSuave,
    borderColor: temaTotem.laranja,
    transform: [{ scale: 0.97 }],
  },
  textoAcao: {
    color: temaTotem.texto,
    fontSize: 20,
    fontWeight: '800',
  },
  textoAcaoCompacto: {
    fontSize: 18,
  },
  teclaModo: {
    flex: 1.15,
    minHeight: 60,
    borderRadius: 16,
    backgroundColor: temaTotem.roxoSuave,
    borderWidth: 1.5,
    borderColor: temaTotem.roxoBorda,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 10,
  },
  teclaModoAtiva: {
    backgroundColor: temaTotem.roxo,
    borderColor: temaTotem.roxoEscuro,
  },
  textoModo: {
    color: temaTotem.roxoEscuro,
    fontSize: 20,
    fontWeight: '900',
  },
  textoModoAtivo: {
    color: '#FFFFFF',
  },
  teclaConfirmar: {
    flex: 1.65,
    minHeight: 60,
    borderRadius: 16,
    backgroundColor: temaTotem.laranja,
    borderWidth: 1.5,
    borderColor: temaTotem.laranjaEscuro,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 14,
  },
  teclaConfirmarPressionada: {
    backgroundColor: temaTotem.laranjaEscuro,
    transform: [{ scale: 0.97 }],
  },
  textoConfirmar: {
    color: '#FFFFFF',
    fontSize: 20,
    fontWeight: '900',
  },
  desligada: {
    opacity: 0.35,
  },
});

import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { temaTotem } from '../../totem/tema';

const LINHAS_NUMERICAS = [
  ['1', '2', '3'],
  ['4', '5', '6'],
  ['7', '8', '9'],
] as const;

type Props = {
  erro: string | null;
  verificando: boolean;
  aoConfirmar: (senha: string) => void;
  aoCancelar: () => void;
  aoInteragir?: () => void;
};

export function TotemSaida({ erro, verificando, aoConfirmar, aoCancelar, aoInteragir }: Props) {
  const [senha, setSenha] = useState('');

  function digitar(d: string) {
    aoInteragir?.();
    setSenha((atual) => (atual.length < 12 ? atual + d : atual));
  }

  function apagar() {
    aoInteragir?.();
    setSenha((atual) => atual.slice(0, -1));
  }

  function limpar() {
    aoInteragir?.();
    setSenha('');
  }

  return (
    // Rola quando a tela é baixa: o cartão com o teclado tem uns 600 dp, e a
    // saída do totem nunca pode ficar fora do alcance do dedo.
    <ScrollView
      style={estilos.tela}
      contentContainerStyle={estilos.conteudo}
      onTouchStart={aoInteragir}
      keyboardShouldPersistTaps="handled"
    >
      <View style={estilos.cartao}>
        <View style={estilos.seloAdmin}>
          <Text style={estilos.textoSeloAdmin}>Área administrativa</Text>
        </View>
        <Text style={estilos.titulo}>Sair do modo totem</Text>
        <Text style={estilos.subtitulo}>Digite a Senha Operacional ou Master da loja</Text>

        <View style={estilos.caixaVisor}>
          <Text style={estilos.visor}>
            {senha.length > 0 ? '•'.repeat(senha.length) : '----'}
          </Text>
        </View>

        {erro ? <Text style={estilos.erro}>{erro}</Text> : null}

        <View style={estilos.tecladoContainer}>
          {LINHAS_NUMERICAS.map((linha) => (
            <View key={linha.join('')} style={estilos.linhaTeclado}>
              {linha.map((d) => (
                <Pressable
                  key={d}
                  accessibilityRole="button"
                  accessibilityLabel={d}
                  disabled={verificando}
                  onPress={() => digitar(d)}
                  style={({ pressed }) => [
                    estilos.tecla,
                    pressed && estilos.teclaPressionada,
                    verificando && estilos.desligado,
                  ]}
                >
                  {({ pressed }) => (
                    <Text
                      style={[estilos.textoTecla, pressed && estilos.textoTeclaPressionada]}
                    >
                      {d}
                    </Text>
                  )}
                </Pressable>
              ))}
            </View>
          ))}

          <View style={estilos.linhaTeclado}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Limpar senha"
              disabled={verificando || senha.length === 0}
              onPress={limpar}
              style={({ pressed }) => [
                estilos.tecla,
                estilos.teclaLimpar,
                pressed && estilos.teclaPressionada,
                (verificando || senha.length === 0) && estilos.desligado,
              ]}
            >
              {({ pressed }) => (
                <Text
                  style={[estilos.textoAcaoTecla, pressed && estilos.textoTeclaPressionada]}
                >
                  Limpar
                </Text>
              )}
            </Pressable>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="0"
              disabled={verificando}
              onPress={() => digitar('0')}
              style={({ pressed }) => [
                estilos.tecla,
                pressed && estilos.teclaPressionada,
                verificando && estilos.desligado,
              ]}
            >
              {({ pressed }) => (
                <Text style={[estilos.textoTecla, pressed && estilos.textoTeclaPressionada]}>
                  0
                </Text>
              )}
            </Pressable>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Apagar"
              disabled={verificando || senha.length === 0}
              onPress={apagar}
              style={({ pressed }) => [
                estilos.tecla,
                estilos.teclaApagar,
                pressed && estilos.teclaApagarPressionada,
                (verificando || senha.length === 0) && estilos.desligado,
              ]}
            >
              {({ pressed }) => (
                <Text
                  style={[estilos.textoApagar, pressed && estilos.textoTeclaPressionada]}
                >
                  ⌫ Apagar
                </Text>
              )}
            </Pressable>
          </View>
        </View>

        <View style={estilos.acoes}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Cancelar saída"
            disabled={verificando}
            onPress={aoCancelar}
            style={estilos.botaoCancelar}
          >
            <Text style={estilos.textoCancelar}>Cancelar</Text>
          </Pressable>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Confirmar saída"
            disabled={verificando || senha.length === 0}
            onPress={() => aoConfirmar(senha)}
            style={[
              estilos.botaoConfirmar,
              (verificando || senha.length === 0) && estilos.desligado,
            ]}
          >
            <Text style={estilos.textoConfirmar}>
              {verificando ? 'Verificando...' : 'Confirmar saída'}
            </Text>
          </Pressable>
        </View>
      </View>
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  tela: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
  },
  conteudo: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  cartao: {
    width: '100%',
    maxWidth: 520,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 26,
    alignItems: 'center',
    gap: 12,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 6 },
    elevation: 4,
  },
  seloAdmin: {
    backgroundColor: temaTotem.roxoSuave,
    borderColor: temaTotem.roxoBorda,
    borderWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 4,
    borderRadius: 999,
  },
  textoSeloAdmin: {
    color: temaTotem.roxoEscuro,
    fontSize: 13,
    fontWeight: '900',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  titulo: { color: temaTotem.texto, fontSize: 28, fontWeight: '900' },
  subtitulo: { color: temaTotem.textoSecundario, fontSize: 16, textAlign: 'center' },
  caixaVisor: {
    width: '100%',
    maxWidth: 400,
    backgroundColor: temaTotem.fundo,
    borderRadius: 16,
    borderWidth: 1.5,
    borderColor: temaTotem.laranjaBorda,
    paddingVertical: 8,
    alignItems: 'center',
  },
  visor: { color: temaTotem.laranja, fontSize: 34, fontWeight: '900', letterSpacing: 8, minHeight: 44 },
  erro: { color: temaTotem.perigo, fontSize: 17, fontWeight: '700', textAlign: 'center' },
  tecladoContainer: {
    width: '100%',
    maxWidth: 400,
    gap: 10,
    backgroundColor: temaTotem.superficieSuave,
    padding: 12,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: temaTotem.borda,
  },
  linhaTeclado: { flexDirection: 'row', gap: 10, justifyContent: 'center' },
  tecla: {
    flex: 1,
    height: 60,
    borderRadius: 14,
    backgroundColor: temaTotem.superficie,
    borderWidth: 1.5,
    borderColor: temaTotem.bordaTecla,
    alignItems: 'center',
    justifyContent: 'center',
  },
  teclaPressionada: {
    backgroundColor: temaTotem.laranja,
    borderColor: temaTotem.laranjaEscuro,
  },
  textoTecla: { color: temaTotem.texto, fontSize: 26, fontWeight: '800' },
  textoTeclaPressionada: { color: '#FFFFFF' },
  teclaLimpar: { backgroundColor: temaTotem.superficiePedra },
  textoAcaoTecla: { color: temaTotem.textoSecundario, fontSize: 16, fontWeight: '800' },
  teclaApagar: {
    backgroundColor: temaTotem.laranjaSuave,
    borderColor: temaTotem.laranjaBorda,
  },
  teclaApagarPressionada: {
    backgroundColor: temaTotem.laranja,
    borderColor: temaTotem.laranjaEscuro,
  },
  textoApagar: { color: temaTotem.laranjaEscuro, fontSize: 16, fontWeight: '900' },
  acoes: { flexDirection: 'row', gap: 14, width: '100%', marginTop: 6 },
  botaoCancelar: {
    flex: 1,
    minHeight: 58,
    borderRadius: 16,
    backgroundColor: temaTotem.superficieSuave,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoCancelar: { color: temaTotem.texto, fontSize: 18, fontWeight: '800' },
  botaoConfirmar: {
    flex: 1,
    minHeight: 58,
    borderRadius: 16,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoConfirmar: { color: '#FFFFFF', fontSize: 18, fontWeight: '900' },
  desligado: { opacity: 0.4 },
});

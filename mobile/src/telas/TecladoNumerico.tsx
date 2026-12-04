/**
 * O teclado de números do app do dono — usado na senha e no valor parcial da
 * quitação. Próprio, e não o teclado do sistema, por três razões: o do sistema
 * sobe por cima do que o dono está lendo, mostra a senha sendo digitada em alguns
 * aparelhos, e deixa passar vírgula e ponto onde só cabe dígito.
 *
 * Só dispara "digitou o 5" e "apagou": quem guarda os dígitos é quem usa.
 */

import { StyleSheet, Text, View } from 'react-native';

import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { sombraSuave } from './PecasDoDono';

const LINHAS = [
  ['1', '2', '3'],
  ['4', '5', '6'],
  ['7', '8', '9'],
] as const;

type Props = {
  aoDigitar: (digito: string) => void;
  aoApagar: () => void;
  desligado?: boolean;
};

export function TecladoNumerico({ aoDigitar, aoApagar, desligado = false }: Props) {
  return (
    <View style={estilos.teclado} accessibilityRole="keyboardkey">
      {LINHAS.map((linha) => (
        <View key={linha.join('')} style={estilos.linha}>
          {linha.map((d) => (
            <Tecla key={d} rotulo={d} aoTocar={() => aoDigitar(d)} desligada={desligado} />
          ))}
        </View>
      ))}
      <View style={estilos.linha}>
        <View style={estilos.vazio} />
        <Tecla rotulo="0" aoTocar={() => aoDigitar('0')} desligada={desligado} />
        <Tecla rotulo="⌫" nome="Apagar" aoTocar={aoApagar} desligada={desligado} discreta />
      </View>
    </View>
  );
}

function Tecla({
  rotulo,
  nome,
  aoTocar,
  desligada,
  discreta = false,
}: {
  rotulo: string;
  nome?: string;
  aoTocar: () => void;
  desligada: boolean;
  discreta?: boolean;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={nome ?? rotulo}
      accessibilityState={{ disabled: desligada }}
      disabled={desligada}
      onPress={aoTocar}
      style={[estilos.tecla, !discreta && sombraSuave, discreta && estilos.teclaDiscreta, desligada && estilos.teclaDesligada]}
    >
      <Text style={estilos.rotulo}>{rotulo}</Text>
    </Toque>
  );
}

const estilos = StyleSheet.create({
  teclado: { gap: 10, alignSelf: 'stretch' },
  linha: { flexDirection: 'row', gap: 10, justifyContent: 'center' },
  tecla: {
    flex: 1,
    maxWidth: 100,
    height: 64,
    borderRadius: 14,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  teclaDiscreta: { backgroundColor: 'transparent', borderColor: 'transparent' },
  teclaDesligada: { opacity: 0.4 },
  vazio: { flex: 1, maxWidth: 100 },
  rotulo: { color: cores.texto, fontSize: 26, fontWeight: '700' },
});

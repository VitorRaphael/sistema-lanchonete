/**
 * Um campo de texto que digita num teclado PRÓPRIO.
 *
 * Em vez de um `TextInput` (que chama o teclado do sistema e o deixa tapar o
 * que está sendo preenchido), o campo é um botão que mostra o valor. Tocar nele
 * abre uma folha embaixo com o texto sendo digitado — sempre à vista, por cima
 * do teclado — e o teclado próprio: o de números ou o de letras (ver
 * `TecladoProprio`).
 *
 * O texto vai para quem usa a cada toque (`aoMudar`), então a lista de trás
 * (a busca do cardápio, por exemplo) já acompanha. "Pronto" fecha a folha.
 */

import { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';

import { TecladoDeLetras, TecladoDeNumeros } from './TecladoProprio';
import { visual } from './visualAtendente';

type Props = {
  valor: string;
  aoMudar: (texto: string) => void;
  tipo: 'letras' | 'numeros';
  /** O nome do campo: rótulo de acessibilidade e título da folha. */
  rotulo: string;
  placeholder: string;
  maxLength?: number;
  /** Senha: o campo e a folha mostram bolinhas em vez dos dígitos. */
  mascarar?: boolean;
  style?: object;
  /** Algo à esquerda do texto (ex.: o ícone de busca). */
  icone?: React.ReactNode;
};

export function EntradaDeTexto({
  valor,
  aoMudar,
  tipo,
  rotulo,
  placeholder,
  maxLength = 200,
  mascarar = false,
  style,
  icone,
}: Props) {
  const [aberto, setAberto] = useState(false);
  const mostrado = mascarar ? '•'.repeat(valor.length) : valor;

  const digitar = (caractere: string) => {
    if (valor.length >= maxLength) return;
    aoMudar(valor + caractere);
  };
  const apagar = () => aoMudar(valor.slice(0, -1));

  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={rotulo}
        accessibilityHint="Abre o teclado"
        onPress={() => setAberto(true)}
        style={[estilos.campo, style]}
      >
        {icone}
        <Text style={[estilos.campoTexto, !valor && estilos.placeholder]} numberOfLines={1}>
          {valor ? mostrado : placeholder}
        </Text>
      </Pressable>

      <Modal visible={aberto} transparent animationType="slide" onRequestClose={() => setAberto(false)}>
        <Pressable
          accessibilityLabel="Fechar o teclado"
          accessibilityRole="button"
          style={estilos.fundo}
          onPress={() => setAberto(false)}
        />
        <View style={estilos.folha}>
          <Text style={estilos.titulo}>{rotulo}</Text>
          {/* O que já foi digitado, sempre visível acima do teclado. */}
          <View style={estilos.previa} accessibilityLabel={`${rotulo}, digitado`} accessibilityRole="text">
            <Text style={[estilos.previaTexto, !valor && estilos.placeholder]}>
              {valor ? mostrado : placeholder}
              {valor ? <Text style={estilos.cursor}>|</Text> : null}
            </Text>
          </View>
          {tipo === 'numeros' ? (
            <TecladoDeNumeros
              aoDigitar={(d) => digitar(d)}
              aoApagar={apagar}
              aoEnviar={() => setAberto(false)}
              rotuloEnviar="OK"
              nomeDoEnviar="Pronto"
            />
          ) : (
            <TecladoDeLetras
              aoDigitar={digitar}
              aoApagar={apagar}
              aoEnviar={() => setAberto(false)}
              rotuloEnviar="Pronto"
            />
          )}
        </View>
      </Modal>
    </>
  );
}

const estilos = StyleSheet.create({
  campo: {
    minHeight: 46,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 14,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: visual.borda,
    backgroundColor: visual.fundo,
  },
  campoTexto: { flex: 1, color: visual.texto, fontSize: 15 },
  placeholder: { color: visual.textoFraco, fontWeight: '400' },
  fundo: { flex: 1, backgroundColor: 'rgba(21, 24, 33, 0.35)' },
  folha: {
    padding: 16,
    paddingBottom: 24,
    gap: 12,
    backgroundColor: visual.fundo,
    borderTopLeftRadius: 22,
    borderTopRightRadius: 22,
    borderTopWidth: 1,
    borderColor: visual.borda,
  },
  titulo: { color: visual.textoFraco, fontSize: 12, fontWeight: '800', letterSpacing: 0.9, textTransform: 'uppercase' },
  previa: {
    minHeight: 56,
    justifyContent: 'center',
    paddingHorizontal: 16,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: visual.acento,
    backgroundColor: visual.superficie,
  },
  previaTexto: { color: visual.texto, fontSize: 22, fontWeight: '700' },
  cursor: { color: visual.acento },
});

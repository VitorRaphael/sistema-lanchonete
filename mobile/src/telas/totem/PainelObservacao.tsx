import { Pressable, StyleSheet, Text, View } from 'react-native';

import { LIMITE_OBSERVACAO_CHARS } from '../../totem/carrinho';
import { temaTotem } from '../../totem/tema';
import { TecladoNomeTotem } from './TecladoNomeTotem';

/**
 * A observação de um item ("sem cebola"), com o teclado próprio do totem. Nunca
 * abre o teclado do sistema: ele tira o tablet do modo quiosque. Os atalhos
 * prontos ("+ Sem cebola"…) saíram em 2026-12-01, a pedido do Vitor.
 */

export function acrescentarCaractereObservacao(atual: string, caractere: string): string {
  if (atual.length >= LIMITE_OBSERVACAO_CHARS) return atual;
  if (caractere === ' ') {
    if (atual.length === 0 || atual.endsWith(' ')) return atual;
    return `${atual} `;
  }
  if (/^[A-Za-z]$/.test(caractere)) {
    const letra = atual.length === 0 ? caractere.toUpperCase() : caractere.toLowerCase();
    return `${atual}${letra}`;
  }
  return `${atual}${caractere}`;
}

type Props = {
  nomeDoItem: string;
  observacao: string;
  aoMudar: (texto: string) => void;
  aoFechar: () => void;
  aoInteragir: () => void;
};

export function PainelObservacao({ nomeDoItem, observacao, aoMudar, aoFechar, aoInteragir }: Props) {
  function mudar(texto: string) {
    aoInteragir();
    aoMudar(texto);
  }

  return (
    <View style={estilos.painel} onTouchStart={aoInteragir}>
      <View style={estilos.topo}>
        <View style={estilos.tituloBloco}>
          <View style={estilos.selo}>
            <Text style={estilos.textoSelo}>Observação do item</Text>
          </View>
          <Text style={estilos.titulo} numberOfLines={1}>
            {nomeDoItem}
          </Text>
        </View>
        <View style={estilos.acoesTopo}>
          <Text style={estilos.contador}>{`${observacao.length}/${LIMITE_OBSERVACAO_CHARS}`}</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Voltar sem mudar a observação"
            onPress={() => {
              aoInteragir();
              aoFechar();
            }}
            style={estilos.botaoFechar}
          >
            <Text style={estilos.textoFechar}>✕</Text>
          </Pressable>
        </View>
      </View>

      <View
        accessibilityLabel="Campo de observação"
        accessibilityValue={{ text: observacao }}
        style={estilos.visor}
      >
        {observacao ? (
          <Text style={estilos.textoVisor} numberOfLines={2}>
            {observacao}
            <Text style={estilos.cursor}>|</Text>
          </Text>
        ) : (
          <Text style={estilos.placeholderVisor} numberOfLines={1}>
            Toque nas teclas abaixo (ex.: sem cebola)
          </Text>
        )}
      </View>

      <TecladoNomeTotem
        aoDigitar={(caractere) => mudar(acrescentarCaractereObservacao(observacao, caractere))}
        aoApagar={() => mudar(observacao.slice(0, -1))}
        aoLimpar={() => mudar('')}
        aoFechar={() => {
          aoInteragir();
          aoFechar();
        }}
        podeLimpar={observacao.length > 0}
        permitirNumeros
        textoFechar="Concluir ✓"
        labelFechar="Concluir observação"
        labelLimpar="Limpar observação"
        compacto
      />
    </View>
  );
}

const estilos = StyleSheet.create({
  painel: {
    width: '100%',
    maxWidth: 1220,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 18,
    gap: 12,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
  },
  topo: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  tituloBloco: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10 },
  selo: {
    backgroundColor: temaTotem.roxoSuave,
    borderColor: temaTotem.roxoBorda,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 4,
  },
  textoSelo: { color: temaTotem.roxoEscuro, fontSize: 13, fontWeight: '900', textTransform: 'uppercase' },
  titulo: { flex: 1, color: temaTotem.texto, fontSize: 22, fontWeight: '900' },
  acoesTopo: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  contador: { color: temaTotem.textoFraco, fontSize: 15, fontWeight: '700' },
  botaoFechar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: temaTotem.superficieSuave,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoFechar: { color: temaTotem.texto, fontSize: 22, fontWeight: '800' },
  visor: {
    minHeight: 62,
    borderRadius: 16,
    borderWidth: 2,
    borderColor: temaTotem.laranja,
    backgroundColor: temaTotem.laranjaSuave,
    paddingHorizontal: 20,
    paddingVertical: 12,
    justifyContent: 'center',
  },
  textoVisor: { color: temaTotem.texto, fontSize: 22, fontWeight: '800' },
  cursor: { color: temaTotem.laranja, fontWeight: '900' },
  placeholderVisor: { color: temaTotem.textoFraco, fontSize: 18, fontWeight: '600' },
});

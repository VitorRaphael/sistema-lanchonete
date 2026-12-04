import { useState } from 'react';
import { ActivityIndicator, Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { temaTotem } from '../../totem/tema';
import { TecladoNomeTotem } from './TecladoNomeTotem';

const MAX_NOME = 40;

/** Mostrado ao tocar em confirmar sem nome: o botão nunca fica "morto" sem explicar o porquê. */
export const AVISO_SEM_NOME = 'Digite seu nome para confirmar o pedido.';
const LOGO_DA_LOJA = require('../../../assets/logo.png');

type Props = {
  loja: string;
  nomeInicial: string;
  aoAvancar: (nome: string) => void;
  aoInteragir: () => void;
  aoPedirSaida: () => void;
  /** Desde 2026-11-26 o nome é o ÚLTIMO passo: o botão já envia o pedido. */
  textoBotao?: string;
  labelBotao?: string;
  aoVoltar?: () => void;
  enviando?: boolean;
  erro?: string | null;
};

function acrescentarCaractere(atual: string, caractere: string): string {
  if (atual.length >= MAX_NOME) return atual;
  if (caractere === ' ') {
    if (atual.length === 0 || atual.endsWith(' ')) return atual;
    return `${atual} `;
  }
  const inicioDePalavra = atual.length === 0 || atual.endsWith(' ');
  const letra = inicioDePalavra ? caractere.toUpperCase() : caractere.toLowerCase();
  return `${atual}${letra}`;
}

export function TotemNome({
  loja,
  nomeInicial,
  aoAvancar,
  aoInteragir,
  aoPedirSaida,
  textoBotao = 'Continuar →',
  labelBotao = 'Continuar',
  aoVoltar,
  enviando = false,
  erro = null,
}: Props) {
  const [nome, setNome] = useState(nomeInicial);
  // O teclado já abre: no ensaio de 2026-11-28 o botão desligado sem nome
  // passou por "pedido que não envia", sem nada na tela dizendo o que faltava.
  const [tecladoAberto, setTecladoAberto] = useState(true);
  const [faltaNome, setFaltaNome] = useState(false);
  const nomeLimpo = nome.trim();

  function continuar() {
    aoInteragir();
    if (enviando) return;
    if (!nomeLimpo) {
      setFaltaNome(true);
      setTecladoAberto(true);
      return;
    }
    aoAvancar(nomeLimpo);
  }

  function abrirTeclado() {
    aoInteragir();
    setTecladoAberto(true);
  }

  function digitar(caractere: string) {
    aoInteragir();
    setFaltaNome(false);
    setNome((atual) => acrescentarCaractere(atual, caractere));
  }

  function apagar() {
    aoInteragir();
    setNome((atual) => atual.slice(0, -1));
  }

  function limpar() {
    aoInteragir();
    setNome('');
  }

  return (
    <View style={estilos.tela} onTouchStart={aoInteragir}>
      <Pressable
        accessibilityLabel="Área administrativa"
        delayLongPress={5000}
        onLongPress={aoPedirSaida}
        style={estilos.cantoSecreto}
      />

      {/* Sem teclado o cartão fica centralizado; com teclado ele é o MESMO cartão, só sobe para o topo */}
      <View style={[estilos.zonaCartao, tecladoAberto && estilos.zonaCartaoComTeclado]}>
        <View style={estilos.cartao}>
          <View style={estilos.caixaLogo}>
            <Image
              source={LOGO_DA_LOJA}
              resizeMode="contain"
              accessibilityLabel="Logo da loja"
              style={estilos.logo}
            />
          </View>

          <View style={estilos.seloMarca}>
            <Text style={estilos.textoSelo}>{loja}</Text>
          </View>

          <Text style={estilos.titulo}>Qual é o seu nome?</Text>

          <Text style={estilos.subtitulo}>
            Vamos chamar você por ele quando o pedido ficar pronto.
          </Text>

          <View style={estilos.linhaEntrada}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Digite seu nome"
              accessibilityValue={{ text: nome }}
              onPress={abrirTeclado}
              style={[estilos.campo, tecladoAberto && estilos.campoAtivo]}
            >
              {nome ? (
                <Text style={estilos.textoCampo} numberOfLines={1}>
                  {nome}
                  {tecladoAberto ? <Text style={estilos.cursor}>|</Text> : null}
                </Text>
              ) : (
                <Text style={estilos.placeholderCampo} numberOfLines={1}>
                  {tecladoAberto ? 'Toque nas letras abaixo' : 'Toque aqui para digitar seu nome'}
                </Text>
              )}
            </Pressable>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel={labelBotao}
              disabled={enviando}
              onPress={continuar}
              style={[estilos.botao, enviando && estilos.botaoDesligado]}
            >
              {enviando ? (
                <ActivityIndicator color="#FFFFFF" />
              ) : (
                <Text style={estilos.textoBotao}>{erro ? 'Tentar novamente' : textoBotao}</Text>
              )}
            </Pressable>
          </View>

          {faltaNome && !nomeLimpo ? (
            <Text accessibilityRole="alert" style={estilos.erro}>
              {AVISO_SEM_NOME}
            </Text>
          ) : erro ? (
            <Text style={estilos.erro}>{erro}</Text>
          ) : null}

          {aoVoltar && !tecladoAberto ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Voltar ao pedido"
              disabled={enviando}
              onPress={() => {
                aoInteragir();
                aoVoltar();
              }}
              style={estilos.botaoVoltar}
            >
              <Text style={estilos.textoVoltar}>← Voltar ao pedido</Text>
            </Pressable>
          ) : null}
        </View>
      </View>

      {/* Metade inferior (~54% da tela): teclado próprio largo e confortável */}
      {tecladoAberto ? (
        <View style={estilos.zonaTeclado}>
          <TecladoNomeTotem
            aoDigitar={digitar}
            aoApagar={apagar}
            aoLimpar={limpar}
            aoFechar={() => {
              aoInteragir();
              setTecladoAberto(false);
            }}
            podeLimpar={nome.length > 0}
          />
        </View>
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  erro: { color: temaTotem.perigo, fontSize: 18, fontWeight: '800', textAlign: 'center' },
  botaoVoltar: {
    alignSelf: 'center',
    minHeight: 56,
    paddingHorizontal: 24,
    borderRadius: 16,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoVoltar: { color: temaTotem.textoSecundario, fontSize: 18, fontWeight: '800' },
  tela: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
    paddingHorizontal: 16,
    paddingTop: 18,
    paddingBottom: 14,
    gap: 12,
  },
  cantoSecreto: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: 96,
    height: 96,
    zIndex: 10,
  },
  zonaCartao: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 12,
  },
  zonaCartaoComTeclado: {
    flex: 44,
    justifyContent: 'flex-start',
  },
  zonaTeclado: {
    flex: 56,
    width: '100%',
    alignItems: 'center',
  },
  cartao: {
    width: '100%',
    maxWidth: 740,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    paddingVertical: 30,
    paddingHorizontal: 36,
    alignItems: 'center',
    gap: 14,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 20,
    shadowOffset: { width: 0, height: 8 },
    elevation: 4,
  },
  caixaLogo: {
    width: 92,
    height: 92,
    borderRadius: 20,
    backgroundColor: temaTotem.superficie,
    shadowColor: '#000',
    shadowOpacity: 0.12,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  logo: {
    width: 92,
    height: 92,
    borderRadius: 20,
  },
  seloMarca: {
    backgroundColor: temaTotem.roxoSuave,
    borderColor: temaTotem.roxoBorda,
    borderWidth: 1.5,
    paddingHorizontal: 20,
    paddingVertical: 6,
    borderRadius: 999,
  },
  textoSelo: {
    color: temaTotem.roxoEscuro,
    fontSize: 16,
    fontWeight: '900',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  titulo: {
    color: temaTotem.texto,
    fontSize: 36,
    fontWeight: '900',
    textAlign: 'center',
  },
  subtitulo: {
    color: temaTotem.textoSecundario,
    fontSize: 18,
    textAlign: 'center',
    lineHeight: 25,
  },
  linhaEntrada: {
    width: '100%',
    gap: 14,
    marginTop: 4,
  },
  campo: {
    width: '100%',
    minHeight: 72,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: temaTotem.laranjaBorda,
    backgroundColor: temaTotem.fundo,
    paddingHorizontal: 24,
    alignItems: 'center',
    justifyContent: 'center',
  },
  campoAtivo: {
    minHeight: 64,
    borderWidth: 2.5,
    borderColor: temaTotem.laranja,
    backgroundColor: temaTotem.laranjaSuave,
  },
  textoCampo: {
    fontSize: 28,
    fontWeight: '800',
    color: temaTotem.texto,
    textAlign: 'center',
  },
  cursor: {
    color: temaTotem.laranja,
    fontWeight: '900',
  },
  placeholderCampo: {
    fontSize: 21,
    fontWeight: '600',
    color: temaTotem.textoFraco,
    textAlign: 'center',
  },
  botao: {
    width: '100%',
    minHeight: 72,
    borderRadius: 18,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: temaTotem.laranjaEscuro,
    shadowOpacity: 0.22,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  botaoDesligado: {
    opacity: 0.35,
  },
  textoBotao: {
    color: '#FFFFFF',
    fontSize: 24,
    fontWeight: '900',
  },
});

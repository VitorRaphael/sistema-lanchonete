/**
 * A primeira tela da vida do aparelho: apontar para o QR do caixa.
 *
 * Duas portas, e a segunda é o ponto do desenho: câmera negada, lente
 * quebrada ou tela do PDV riscada não podem deixar um celular inútil no meio
 * do salão. Por isso "Digitar à mão" fica visível o tempo todo, e não escondido
 * atrás de um erro.
 *
 * Não há senha aqui nem no pedido (decisão de 2026-11-03): parear uma vez basta,
 * e o token é a autorização do aparelho. O pareamento só é dado por concluído
 * depois de o token lido abrir uma rota protegida do papel lido: gravar
 * credencial que nunca foi testada só adiaria a descoberta do erro para o
 * primeiro pedido. O `saude` sozinho não basta — é a rota fora do token, e um
 * QR velho passava por ele (B2.1).
 */

import { CameraView, useCameraPermissions } from 'expo-camera';
import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { cores } from '../cores';
import { FalhaDoNucleo, saude, vitrineTotem } from '../nucleo';
import {
  Credenciais,
  PapelDePareamento,
  apontaParaForaDaRede,
  lerEnderecoDigitado,
  lerQr,
} from '../pareamento';
import { Botao, Campo, Cartao, Rotulo, batida } from '../ui';

type Props = {
  aoParear: (credenciais: Credenciais, loja: string) => void;
  /** O QR lido pela câmera do celular, fora do app, que o `App.tsx` recebeu como link. */
  link?: { conteudo: string };
};

type Modo = 'camera' | 'digitar';

export function PareamentoTela({ aoParear, link }: Props) {
  const [modo, setModo] = useState<Modo>('camera');
  const [permissao, pedirPermissao] = useCameraPermissions();
  /** O leitor do sistema recusou: o mesmo botão passa a usar a câmera do app. */
  const [cameraDoApp, setCameraDoApp] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [conferindo, setConferindo] = useState(false);

  // Os campos da porta manual.
  const [urlDigitada, setUrlDigitada] = useState('');
  const [tokenDigitado, setTokenDigitado] = useState('');

  async function concluir(url: string, token: string, papel: PapelDePareamento = 'totem') {
    setErro(null);
    setConferindo(true);
    try {
      const resposta = await saude(url);
      if (!resposta.pareado) {
        // O contrato prevê exatamente este caso: PDV sem token nenhum gravado.
        // Dizer "senha inválida" aqui mandaria o garçom procurar o problema no
        // lugar errado.
        setErro('O caixa ainda não tem um código de pareamento. Peça para gerar um no PDV.');
        return;
      }
      // O token lido abre a porta do totem? A vitrine é a leitura do totem:
      // token errado volta 401 aqui, antes de o aparelho guardar qualquer coisa.
      const conexao = { url, token };
      await vitrineTotem(conexao);
      aoParear({ conexao, papel }, resposta.loja);
    } catch (falha) {
      setErro(mensagemDaFalha(falha));
    } finally {
      setConferindo(false);
    }
  }

  function aoLerCodigo(conteudo: string) {
    if (conferindo) return; // a câmera dispara muitas vezes por segundo
    const lido = lerQr(conteudo);
    if (!lido) {
      setErro(
        apontaParaForaDaRede(conteudo)
          ? 'Este código não aponta para um caixa da rede da lanchonete.'
          : 'Este código não é o do caixa. Aponte para o QR da tela de Configurações.',
      );
      return;
    }
    setErro(null);
    batida('sucesso');
    void concluir(lido.url, lido.token, lido.papel);
  }

  // O leitor é o do sistema (Google code scanner no Android), e entrega o que leu
  // por este evento. O leitor embutido na tela (`CameraView` com
  // `onBarcodeScanned`) foi tirado em 2026-11-24: abria a câmera e nunca
  // decodificava no aparelho do Vitor, enquanto este, o mesmo motor da câmera
  // nativa, leu o QR do PDV. É um leitor só, sem permissão de câmera própria.
  useEffect(() => {
    const assinatura = CameraView.onModernBarcodeScanned?.(({ data }) => aoLerCodigo(data));
    return () => assinatura?.remove();
    // `aoLerCodigo` é recriada a cada render; a assinatura vale pela tela.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function abrirLeitorDoSistema() {
    setErro(null);
    try {
      await CameraView.launchScanner({ barcodeTypes: ['qr'] });
    } catch (falha) {
      const { code, message } = falha as { code?: string; message?: string };
      // Voltar sem ler também rejeita a promessa: não é erro, é desistência.
      if (/cancel/i.test(`${code ?? ''} ${message ?? ''}`)) return;
      // O leitor do sistema (Google) não abriu neste aparelho: o mesmo botão passa
      // a usar a câmera do app, e o motivo real fica na tela para quem for ajudar.
      setCameraDoApp(true);
      setErro(
        `Leitor do sistema indisponível (${code ?? 'sem código'}${message ? `: ${message}` : ''}). Usando a câmera do app.`,
      );
    }
  }

  // O link segue pelo mesmo caminho do QR lido aqui dentro. Um objeto novo por
  // link: o mesmo QR lido duas vezes pela câmera do celular confere de novo.
  useEffect(() => {
    if (!link) return;
    // Dentro de uma função assíncrona, como no `SalaoTela`: o `setState` do
    // `aoLerCodigo` é o começo da conversa com o Núcleo, não estado derivado.
    void (async () => {
      aoLerCodigo(link.conteudo);
    })();
    // Só quando chega link novo: `aoLerCodigo` é recriada a cada render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [link]);

  function confirmarDigitado() {
    const url = lerEnderecoDigitado(urlDigitada);
    if (!url) {
      setErro(
        urlDigitada.trim()
          ? 'Este endereço não aponta para um caixa da rede da lanchonete.'
          : 'Digite o endereço que aparece embaixo do QR, no PDV.',
      );
      return;
    }
    if (!tokenDigitado.trim()) {
      setErro('Digite o código que aparece embaixo do endereço, no PDV.');
      return;
    }
    void concluir(url, tokenDigitado.trim());
  }

  // ------------------------------------------------------------------
  // Porta 2: digitar à mão
  // ------------------------------------------------------------------
  if (modo === 'digitar') {
    return (
      <KeyboardAvoidingView
        style={estilos.tela}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={estilos.conteudo}>
          <Text style={estilos.titulo}>Digitar à mão</Text>
          <Text style={estilos.ajuda}>
            No PDV, em Configurações → Atendimento pelo Celular, o endereço e o código
            aparecem escritos embaixo do QR.
          </Text>

          <Campo
            value={urlDigitada}
            onChangeText={setUrlDigitada}
            placeholder="192.168.0.12:8000"
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
          />
          <Campo
            style={estilos.campoLongo}
            value={tokenDigitado}
            onChangeText={setTokenDigitado}
            placeholder="Código do pareamento"
            autoCapitalize="none"
            autoCorrect={false}
            multiline
          />


          {erro ? (
            <Cartao tom="perigo">
              <Text style={estilos.erro}>{erro}</Text>
            </Cartao>
          ) : null}

          <Botao rotulo="Continuar" aoTocar={confirmarDigitado} />
          <Botao
            rotulo="Ler o QR"
            variante="link"
            aoTocar={() => {
              setModo('camera');
              setErro(null);
            }}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    );
  }

  // ------------------------------------------------------------------
  // Porta 1: a câmera
  // ------------------------------------------------------------------
  return (
    <View style={estilos.tela}>
      <View style={estilos.conteudo}>
        <Text style={estilos.titulo}>Conectar ao caixa</Text>
        <Text style={estilos.ajuda}>
          Aponte para o QR que está no PDV, em Configurações → Atendimento pelo Celular.
        </Text>
      </View>

      {cameraDoApp && permissao?.granted ? (
        <View style={estilos.visor}>
          <CameraView
            style={StyleSheet.absoluteFill}
            facing="back"
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={({ data }) => aoLerCodigo(data)}
          />
        </View>
      ) : (
        <View style={estilos.leitor}>
          {cameraDoApp ? (
            <Botao rotulo="Liberar câmera" aoTocar={() => void pedirPermissao()} />
          ) : (
            <Botao rotulo="Ler o QR do caixa" aoTocar={() => void abrirLeitorDoSistema()} />
          )}
        </View>
      )}

      <View style={estilos.conteudo}>
        {erro ? (
          <Cartao tom="perigo">
            <Text style={estilos.erro}>{erro}</Text>
          </Cartao>
        ) : null}
        <Botao
          rotulo="Digitar à mão"
          variante="secundario"
          aoTocar={() => {
            setModo('digitar');
            setErro(null);
          }}
        />
      </View>
    </View>
  );
}

/** A frase de quando o código lido não conclui o pareamento. */
function mensagemDaFalha(falha: unknown): string {
  if (!(falha instanceof FalhaDoNucleo)) return 'Não foi possível falar com o caixa.';
  // 401: o PDV não conhece mais este token (QR antigo, ou gerado de novo).
  if (falha.codigo === 'TOKEN' || falha.codigo === 'SENHA') {
    return 'Este código é antigo. Gere um novo no PDV e leia de novo.';
  }
  // 403: o `nucleo.ts` traduz para REGRA; o código do corpo diz que foi o papel.
  if (falha.codigoDoNucleo === 'AcessoNegadoError') return 'Este código é de outro papel.';
  return falha.message;
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { padding: 24, gap: 12 },
  titulo: { color: cores.texto, fontSize: 26, fontWeight: '900' },
  ajuda: { color: cores.textoFraco, fontSize: 15, lineHeight: 21 },
  endereco: { color: cores.acento, fontSize: 14 },
  leitor: { flex: 1, justifyContent: 'center', padding: 24 },
  visor: { flex: 1, margin: 24, borderRadius: 16, overflow: 'hidden', backgroundColor: cores.superficie },
  campoLongo: { minHeight: 90, textAlignVertical: 'top' },
  erro: { color: cores.perigo, fontSize: 15, lineHeight: 21 },
});

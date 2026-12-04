/**
 * O app do Sistema Lanchonete: o totem (tablet do balcão) e o app da dona.
 *
 * Veio do app do Sistema PDV, sem o papel do garçom: a lanchonete não tem mesas
 * nem atendente com celular. A navegação continua sendo um estado e não uma
 * biblioteca de rotas: são poucas telas, e cada peça a mais é superfície para
 * manter num aparelho que fica anos no balcão.
 *
 * A ordem da abertura: papel guardado → pareamento → pergunta. O tablet que já
 * pareou abre direto no totem; o celular da dona abre na sessão dela. A pergunta
 * aparece só no aparelho que não sabe quem é.
 *
 * O que este arquivo decide, e nenhuma tela decide sozinha:
 *
 * - **Token caído derruba o pareamento.** Gerar um QR novo no caixa é a
 *   ferramenta da dona quando um tablet some: quando o totem toma 401 de token,
 *   o segredo guardado é apagado e o app volta para o QR.
 * - **App velho não insiste.** `versao_contrato` maior que a conhecida vira uma
 *   tela que só diz para atualizar.
 * - **O QR lido pela câmera do aparelho entra como link.** O esquema
 *   `sistemalanchonete` está no `app.json`; o link chega pelo `getInitialURL`
 *   (app fechado) ou pelo evento `url` (app aberto) e vai para a tela do QR.
 *   Aparelho que já tem papel sempre pergunta antes, mostrando o endereço novo:
 *   um QR falso lido pela câmera não troca o caixa em silêncio.
 */

import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Linking, StyleSheet, Text, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { cores } from './src/cores';
// Só a paleta (objeto puro): o tema do dono não traz Firebase para o App.tsx.
import { cores as coresDoDono } from './src/dono/tema';
import { FluxoDoDono } from './src/dono/FluxoDoDono';
import { FalhaDoNucleo, saude } from './src/nucleo';
import { esquecerPapel, guardarPapel, papelGuardado } from './src/papel';
import { Credenciais, apontaParaForaDaRede, esquecer, guardar, lerQr, recuperar } from './src/pareamento';
import { EntradaTela } from './src/telas/EntradaTela';
import { PareamentoTela } from './src/telas/PareamentoTela';
import { FluxoDoTotem } from './src/telas/totem/FluxoDoTotem';
import { temaTotem } from './src/totem/tema';
import { Botao } from './src/ui';

type Tela =
  | { nome: 'abrindo' }
  | { nome: 'entrada' }
  | { nome: 'dono' }
  | { nome: 'parear'; link?: { conteudo: string } }
  | { nome: 'totem' }
  | { nome: 'app_velho'; mensagem: string };

export default function App() {
  const [tela, setTela] = useState<Tela>({ nome: 'abrindo' });
  const [credenciais, setCredenciais] = useState<Credenciais | null>(null);
  const [loja, setLoja] = useState('Lanchonete');
  /** Link de pareamento recebido e ainda não tratado (pode chegar durante a abertura). */
  const [linkPendente, setLinkPendente] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const papel = await papelGuardado();
      if (papel === 'dono') {
        setTela({ nome: 'dono' });
        return;
      }
      const guardadas = await recuperar();
      if (!guardadas || guardadas.papel === 'atendente') {
        // Nunca pareou: aparelho novo, a pergunta é a tela certa. Quem já
        // escolheu "Totem" e desapareou cai direto no QR.
        setTela({ nome: papel === 'totem' ? 'parear' : 'entrada' });
        return;
      }
      setCredenciais({ ...guardadas, papel: 'totem' });
      try {
        setLoja((await saude(guardadas.conexao.url)).loja);
      } catch {
        // Silêncio de propósito: o nome da loja é enfeite de cabeçalho, e o
        // totem mostra "fechado" sozinho se o caixa não responde.
      }
      setTela({ nome: 'totem' });
    })();
  }, []);

  useEffect(() => {
    Linking.getInitialURL()
      .then((url) => {
        if (url) setLinkPendente(url);
      })
      .catch(() => {
        // Sem link de entrada: abre como sempre.
      });
    const assinatura = Linking.addEventListener('url', ({ url }) => setLinkPendente(url));
    return () => assinatura.remove();
  }, []);

  // Só depois da abertura: é ela que diz se o aparelho já tem papel.
  useEffect(() => {
    if (!linkPendente || tela.nome === 'abrindo') return;
    setLinkPendente(null);
    const lido = lerQr(linkPendente);
    if (!lido) {
      if (apontaParaForaDaRede(linkPendente)) {
        Alert.alert('Código recusado', 'Este código não aponta para um caixa da rede da lanchonete.');
      }
      return;
    }
    const conteudo = linkPendente;
    const abrirPareamento = () => setTela({ nome: 'parear', link: { conteudo } });
    if (tela.nome !== 'dono' && credenciais === null) {
      abrirPareamento();
      return;
    }
    Alert.alert(
      `Trocar o caixa deste aparelho para ${lido.url.replace(/^http:\/\//i, '')}?`,
      tela.nome === 'dono'
        ? 'Este aparelho é o da dona e o código lido é o do totem.'
        : 'Confirme só se o código foi lido na tela do caixa desta loja.',
      [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Trocar', onPress: abrirPareamento },
      ],
    );
  }, [linkPendente, tela.nome, credenciais]);

  const aoFalhar = useCallback(async (falha: FalhaDoNucleo) => {
    if (falha.codigo === 'APP_VELHO') {
      setTela({ nome: 'app_velho', mensagem: falha.message });
      return;
    }
    // Token: o pareamento acabou. Guardar um token morto faria o totem tentar
    // de novo a cada abertura.
    await esquecer();
    setCredenciais(null);
    setTela({ nome: 'parear' });
  }, []);

  async function concluirPareamento(novas: Credenciais, nomeDaLoja: string) {
    await guardarPapel('totem');
    await guardar(novas);
    setCredenciais(novas);
    setLoja(nomeDaLoja);
    setTela({ nome: 'totem' });
  }

  return (
    <SafeAreaProvider>
      <SafeAreaView
        style={[
          estilos.raiz,
          tela.nome === 'dono' && estilos.raizDoDono,
          tela.nome === 'totem' && estilos.raizDoTotem,
        ]}
      >
        <StatusBar style="dark" hidden={tela.nome === 'totem'} />
        {tela.nome === 'abrindo' ? (
          <View style={estilos.centro}>
            <ActivityIndicator color={cores.acento} size="large" />
          </View>
        ) : null}

        {tela.nome === 'entrada' ? (
          <EntradaTela
            aoEscolherTotem={async () => {
              await guardarPapel('totem');
              setTela({ nome: 'parear' });
            }}
            aoEscolherDono={async () => {
              await guardarPapel('dono');
              setTela({ nome: 'dono' });
            }}
          />
        ) : null}

        {tela.nome === 'dono' ? (
          <FluxoDoDono
            aoVoltar={async () => {
              await esquecerPapel();
              setTela({ nome: 'entrada' });
            }}
          />
        ) : null}

        {tela.nome === 'parear' ? <PareamentoTela aoParear={concluirPareamento} link={tela.link} /> : null}

        {tela.nome === 'totem' && credenciais ? (
          <FluxoDoTotem
            conexao={credenciais.conexao}
            lojaInicial={loja}
            aoFalhar={aoFalhar}
            aoSair={async () => {
              await esquecer();
              await esquecerPapel();
              setCredenciais(null);
              setTela({ nome: 'entrada' });
            }}
          />
        ) : null}

        {tela.nome === 'app_velho' ? (
          <View style={estilos.centro}>
            <Text style={estilos.titulo}>Atualize o aplicativo</Text>
            <Text style={estilos.texto}>{tela.mensagem}</Text>
          </View>
        ) : null}

        {/* Link de pareamento que não concluiu num tablet já pareado: o
            pareamento antigo continua guardado e vale voltar para ele. */}
        {tela.nome === 'parear' && credenciais ? (
          <Botao rotulo="Voltar sem trocar" variante="link" style={estilos.desparear} aoTocar={() => setTela({ nome: 'totem' })} />
        ) : null}

        {/* O caminho de volta de quem escolheu o papel errado. */}
        {tela.nome === 'parear' && !credenciais ? (
          <Botao
            rotulo="Este aparelho não é um totem"
            variante="link"
            style={estilos.desparear}
            aoTocar={async () => {
              await esquecerPapel();
              setTela({ nome: 'entrada' });
            }}
          />
        ) : null}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const estilos = StyleSheet.create({
  raiz: { flex: 1, backgroundColor: cores.fundo },
  raizDoDono: { backgroundColor: coresDoDono.fundo },
  raizDoTotem: { backgroundColor: temaTotem.fundo },
  centro: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32, gap: 12 },
  titulo: { color: cores.texto, fontSize: 24, fontWeight: '900' },
  texto: { color: cores.textoFraco, fontSize: 16, textAlign: 'center', lineHeight: 22 },
  desparear: { minHeight: 40 },
});

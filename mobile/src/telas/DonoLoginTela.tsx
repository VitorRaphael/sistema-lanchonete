/**
 * O login do dono.
 *
 * Três coisas aqui não são enfeite:
 *
 * - **Sem "criar conta" e sem "esqueci a senha".** A conta nasce no console do
 *   Firebase (`docs/nuvem/configurar-firebase.md`). É isso que impede qualquer
 *   pessoa que instale o app de pedir acesso ao faturamento, e um botão de
 *   recuperação sem e-mail configurado no projeto falharia calado.
 * - **A configuração que falta é uma tela, não um erro.** Se o `app.json` deste
 *   build não tem a configuração do Firebase, não há login nenhum a tentar — e
 *   o que aparece diz qual campo falta, em vez de "não foi possível entrar".
 * - **O botão desliga enquanto entra.** Toque duplo num login lento manda duas
 *   requisições, e a segunda cai no limite de tentativas do Firebase.
 */

import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { cores } from '../dono/tema';
import { Botao, Campo, Cartao, Insignia } from '../ui';
import { EmblemaDaLoja } from './PecasDoDono';

type Props = {
  /** `null` quando o build está configurado; a lista do que falta quando não. */
  faltandoNaConfiguracao: string[] | null;
  /** Devolve a mensagem do erro, ou `null` quando entrou. */
  aoEntrar: (email: string, senha: string) => Promise<string | null>;
  aoVoltar: () => void;
};

export function DonoLoginTela({ faltandoNaConfiguracao, aoEntrar, aoVoltar }: Props) {
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [entrando, setEntrando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const podeEntrar =
    !entrando && email.trim().length > 0 && senha.length > 0 && !faltandoNaConfiguracao;

  async function tentar() {
    if (!podeEntrar) return;
    setEntrando(true);
    setErro(null);
    const mensagem = await aoEntrar(email, senha);
    // `setEntrando(false)` mesmo quando deu certo: a tela só sai daqui quando o
    // observador da sessão avisa, e até lá o botão tem que parar de girar.
    setEntrando(false);
    if (mensagem !== null) setErro(mensagem);
  }

  if (faltandoNaConfiguracao) {
    return (
      <View style={estilos.tela}>
        <View style={estilos.centro}>
          <Insignia glifo="!" cor={cores.aviso} />
          <Text accessibilityRole="header" style={estilos.titulo}>
            Falta configurar o Firebase
          </Text>
          <Text style={estilos.texto}>
            Este aplicativo foi montado sem a configuração do app Web do
            Firebase, então não há onde entrar. Preencha em{' '}
            <Text style={estilos.mono}>app.json</Text> →{' '}
            <Text style={estilos.mono}>expo.extra.firebase</Text>:
          </Text>
          <Cartao tom="aviso">
            <Text style={estilos.mono}>{faltandoNaConfiguracao.join(', ')}</Text>
          </Cartao>
          <Text style={estilos.texto}>
            O passo a passo está em docs/nuvem/configurar-firebase.md. O caixa da
            loja não depende disto.
          </Text>
        </View>
        <View style={estilos.rodape}>
          <Botao rotulo="Voltar" variante="link" aoTocar={aoVoltar} />
        </View>
      </View>
    );
  }

  return (
    <KeyboardAvoidingView
      style={estilos.tela}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={estilos.centro} keyboardShouldPersistTaps="handled">
        <View style={estilos.marcaTopo}>
          <EmblemaDaLoja nome="Lanchonete" tamanho={78} />
        </View>
        <Text accessibilityRole="header" style={estilos.titulo}>
          Entrar como dono
        </Text>
        <Text style={estilos.texto}>
          A conta é a que está cadastrada no Firebase da loja.
        </Text>

        <Campo
          value={email}
          onChangeText={setEmail}
          placeholder="e-mail"
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="email-address"
          inputMode="email"
          autoComplete="email"
          returnKeyType="next"
          editable={!entrando}
        />
        <Campo
          value={senha}
          onChangeText={setSenha}
          placeholder="senha"
          autoCapitalize="none"
          autoCorrect={false}
          secureTextEntry
          autoComplete="current-password"
          editable={!entrando}
          onSubmitEditing={tentar}
          returnKeyType="go"
        />

        {erro ? (
          <Cartao tom="perigo">
            <Text style={estilos.erro}>{erro}</Text>
          </Cartao>
        ) : null}
      </ScrollView>

      <View style={estilos.rodape}>
        <Botao rotulo="Entrar" aoTocar={tentar} desligado={!podeEntrar && !entrando} ocupado={entrando} />
        <Botao rotulo="Voltar" variante="link" aoTocar={aoVoltar} desligado={entrando} />
      </View>
    </KeyboardAvoidingView>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo, justifyContent: 'space-between' },
  centro: { flexGrow: 1, justifyContent: 'center', padding: 24, gap: 12 },
  marcaTopo: { marginBottom: 4 },
  titulo: { color: cores.texto, fontSize: 26, fontWeight: '900' },
  texto: { color: cores.textoFraco, fontSize: 15, lineHeight: 21 },
  mono: { color: cores.destaque, fontSize: 14, fontFamily: 'monospace' },
  erro: { color: cores.perigo, fontSize: 15, lineHeight: 21 },
  rodape: { padding: 20, gap: 2 },
});

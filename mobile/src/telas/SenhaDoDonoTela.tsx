/**
 * A senha do app do dono: cadastrar na primeira vez, entrar ao abrir, e confirmar
 * antes de uma quitação. Uma tela só, três modos (as regras estão em `dono/senha.ts`).
 *
 * - **cadastrar**: escolhe 4 ou 6 dígitos, digita, repete. Senha fraca (1234, 0000)
 *   é recusada na hora, com a frase do porquê.
 * - **entrar** / **confirmar**: digita; ao completar os dígitos confere sozinha.
 *   Errou: diz quantas tentativas restam. Errou demais: trava, com a contagem.
 *
 * Os dígitos vivem só nesta tela e são zerados a cada tentativa: nada de senha em
 * estado que sobreviva a uma navegação.
 */

import { useCallback, useEffect, useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';

import { cores } from '../dono/tema';
import {
  TAMANHOS_VALIDOS,
  cadastrar,
  conferir,
  recusaDoFormato,
  tamanhoCadastrado,
  textoDaTrava,
} from '../dono/senha';
import { Botao, Insignia, Pilula } from '../ui';
import { TecladoNumerico } from './TecladoNumerico';

type Modo = 'cadastrar' | 'entrar' | 'confirmar';

type Props = {
  modo: Modo;
  uid: string;
  /** A senha certa (ou recém-cadastrada). */
  aoLiberar: () => void;
  /** `confirmar`: desistir da quitação. */
  aoCancelar?: () => void;
  /** `entrar`: o dono não lembra. A tela confirma e chama isto; quem usa sai da conta. */
  aoEsquecer?: () => void;
};

export function SenhaDoDonoTela({ modo, uid, aoLiberar, aoCancelar, aoEsquecer }: Props) {
  const cadastro = modo === 'cadastrar';
  const [tamanhoEscolhido, setTamanhoEscolhido] = useState<4 | 6>(4);
  const [tamanhoGuardado, setTamanhoGuardado] = useState<4 | 6 | null>(null);
  const [digitos, setDigitos] = useState('');
  const [primeira, setPrimeira] = useState<string | null>(null);
  const [mensagem, setMensagem] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  /** Quando a trava acaba (ms desde 1970); `null` livre. */
  const [travadoAte, setTravadoAte] = useState<number | null>(null);
  const [agora, setAgora] = useState(() => Date.now());

  // Quantos pontos mostrar quando já existe senha: o tamanho que ela tem.
  useEffect(() => {
    if (cadastro) return;
    let ativo = true;
    void tamanhoCadastrado(uid).then((t) => {
      if (ativo) setTamanhoGuardado(t);
    });
    return () => {
      ativo = false;
    };
  }, [cadastro, uid]);

  // O relógio só anda enquanto há trava: a contagem regressiva na tela.
  useEffect(() => {
    if (travadoAte === null) return;
    const relogio = setInterval(() => {
      const t = Date.now();
      setAgora(t);
      if (t >= travadoAte) setTravadoAte(null);
    }, 500);
    return () => clearInterval(relogio);
  }, [travadoAte]);

  const tamanho = cadastro ? tamanhoEscolhido : tamanhoGuardado;
  const segundosDeTrava = travadoAte === null ? 0 : Math.max(0, Math.ceil((travadoAte - agora) / 1000));
  const travado = segundosDeTrava > 0;

  const concluir = useCallback(
    async (senha: string) => {
      setOcupado(true);
      try {
        if (cadastro) {
          if (primeira === null) {
            const recusa = recusaDoFormato(senha);
            if (recusa !== null) {
              setMensagem(recusa);
            } else {
              setPrimeira(senha);
              setMensagem(null);
            }
            return;
          }
          if (senha !== primeira) {
            setPrimeira(null);
            setMensagem('As senhas não conferem. Vamos de novo.');
            return;
          }
          const feito = await cadastrar(uid, senha);
          if (feito.ok) aoLiberar();
          else {
            setPrimeira(null);
            setMensagem(feito.motivo);
          }
          return;
        }

        const r = await conferir(uid, senha);
        if (r.ok) {
          aoLiberar();
        } else if (r.motivo === 'TRAVADA') {
          setAgora(Date.now());
          setTravadoAte(Date.now() + r.segundos * 1000);
          setMensagem(`Muitos erros. Tente de novo em ${textoDaTrava(r.segundos)}.`);
        } else if (r.motivo === 'ERRADA') {
          setMensagem(
            r.restantes === 1 ? 'Senha incorreta. Resta 1 tentativa.' : `Senha incorreta. Restam ${r.restantes} tentativas.`,
          );
        } else {
          setMensagem('Não há senha cadastrada neste aparelho.');
        }
      } finally {
        setDigitos('');
        setOcupado(false);
      }
    },
    [cadastro, primeira, uid, aoLiberar],
  );

  const digitar = (d: string) => {
    if (tamanho === null || ocupado || travado || digitos.length >= tamanho) return;
    const novo = digitos + d;
    setDigitos(novo);
    setMensagem(null);
    if (novo.length === tamanho) void concluir(novo);
  };

  const titulo = cadastro
    ? primeira === null
      ? 'Crie a sua senha'
      : 'Repita a senha'
    : modo === 'confirmar'
      ? 'Confirme com a sua senha'
      : 'Digite a sua senha';
  const subtitulo = cadastro
    ? primeira === null
      ? 'Ela protege o app e confirma as quitações. É só deste aparelho.'
      : 'Digite a mesma senha mais uma vez.'
    : modo === 'confirmar'
      ? 'A quitação só é enviada depois da senha.'
      : 'Para abrir o app do dono.';

  const aoEsquecerTocado = () => {
    if (aoEsquecer === undefined) return;
    Alert.alert(
      'Esqueceu a senha?',
      'Você vai sair da conta e entrar de novo com o e-mail e a senha do Firebase. Aí cadastra uma senha nova.',
      [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Sair da conta', style: 'destructive', onPress: aoEsquecer },
      ],
    );
  };

  return (
    <View style={estilos.tela}>
      <View style={estilos.topo}>
        <Insignia glifo="🔒" />
        <Text style={estilos.titulo}>{titulo}</Text>
        <Text style={estilos.fraco}>{subtitulo}</Text>

        {cadastro && primeira === null && digitos.length === 0 ? (
          <View style={estilos.pilulas}>
            {TAMANHOS_VALIDOS.map((t) => (
              <Pilula
                key={t}
                rotulo={`${t} dígitos`}
                ativa={tamanhoEscolhido === t}
                aoTocar={() => {
                  setTamanhoEscolhido(t);
                  setMensagem(null);
                }}
              />
            ))}
          </View>
        ) : null}

        <View style={estilos.pontos} accessibilityLabel={`${digitos.length} de ${tamanho ?? '?'} dígitos`}>
          {Array.from({ length: tamanho ?? 4 }, (_, i) => (
            <View key={i} style={[estilos.ponto, i < digitos.length && estilos.pontoCheio]} />
          ))}
        </View>

        <Text style={[estilos.mensagem, travado && estilos.mensagemTrava]} accessibilityLiveRegion="polite">
          {travado ? `Travado por ${textoDaTrava(segundosDeTrava)}.` : (mensagem ?? ' ')}
        </Text>
      </View>

      <View style={estilos.base}>
        <TecladoNumerico
          aoDigitar={digitar}
          aoApagar={() => setDigitos((d) => d.slice(0, -1))}
          desligado={ocupado || travado || tamanho === null}
        />
        {modo === 'entrar' && aoEsquecer !== undefined ? (
          <Botao rotulo="Esqueci a senha" variante="link" aoTocar={aoEsquecerTocado} />
        ) : null}
        {modo === 'confirmar' && aoCancelar !== undefined ? (
          <Botao rotulo="Cancelar" variante="link" aoTocar={aoCancelar} />
        ) : null}
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo, padding: 20, justifyContent: 'space-between' },
  topo: { alignItems: 'center', gap: 10, paddingTop: 24 },
  base: { gap: 6, paddingBottom: 8 },
  titulo: { color: cores.texto, fontSize: 24, fontWeight: '900', textAlign: 'center' },
  fraco: { color: cores.textoFraco, fontSize: 14, lineHeight: 20, textAlign: 'center' },
  pilulas: { flexDirection: 'row', gap: 8, marginTop: 6 },
  pontos: { flexDirection: 'row', gap: 14, marginTop: 18 },
  ponto: { width: 16, height: 16, borderRadius: 8, borderWidth: 2, borderColor: cores.textoFraquissimo },
  pontoCheio: { backgroundColor: cores.acento, borderColor: cores.acento },
  mensagem: { color: cores.perigo, fontSize: 14, minHeight: 20, textAlign: 'center' },
  mensagemTrava: { color: cores.aviso },
});

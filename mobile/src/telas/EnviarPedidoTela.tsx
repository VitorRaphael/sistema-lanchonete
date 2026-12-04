/**
 * Manda um pedido ao PDV e conta o desfecho (cadastrar, editar ou demitir funcionário).
 *
 * É o mesmo caminho da quitação, em miniatura: senha do app (quando o pedido pede),
 * envio, espera pelo PDV (que olha os pedidos a cada 30 s) e o resultado dito por
 * inteiro — aplicado, recusado com o motivo, ainda na fila (NÃO reenviar) ou falha.
 */

import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { randomUUID } from 'expo-crypto';

import { PedidoDoApp } from '../dono/quitacao';
import { cores } from '../dono/tema';
import { Botao, Cartao, Insignia } from '../ui';
import type { CanalDaQuitacao } from './QuitarTela';
import { SenhaDoDonoTela } from './SenhaDoDonoTela';

type Etapa = 'senha' | 'enviando' | 'aguardando' | 'resultado';
type Resultado =
  | { tipo: 'APLICADO' }
  | { tipo: 'RECUSADO'; motivo: string }
  | { tipo: 'SEM_RESPOSTA' }
  | { tipo: 'FALHA'; mensagem: string };

type Props = {
  titulo: string;
  pedido: PedidoDoApp;
  uid: string;
  canal: CanalDaQuitacao;
  /** Pedir a senha do app antes de enviar (demitir pede). */
  comSenha: boolean;
  /** Fechar. `mudou`: o PDV aplicou, então vale recarregar a lista. */
  aoFechar: (mudou: boolean) => void;
};

export function EnviarPedidoTela({ titulo, pedido, uid, canal, comSenha, aoFechar }: Props) {
  const [etapa, setEtapa] = useState<Etapa>(comSenha ? 'senha' : 'enviando');
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const saiu = useRef(false);
  const disparou = useRef(false);

  const enviar = async () => {
    const id = randomUUID();
    setEtapa('enviando');
    const envio = await canal.enviar(pedido, id);
    if (!envio.ok) {
      setResultado({ tipo: 'FALHA', mensagem: envio.mensagem });
      setEtapa('resultado');
      return;
    }
    setEtapa('aguardando');
    const desfecho = await canal.acompanhar(id, () => saiu.current);
    if (saiu.current || desfecho.nome === 'CANCELADO') return;
    if (desfecho.nome === 'SEM_RESPOSTA') setResultado({ tipo: 'SEM_RESPOSTA' });
    else if (desfecho.resposta.status === 'APLICADO') setResultado({ tipo: 'APLICADO' });
    else setResultado({ tipo: 'RECUSADO', motivo: desfecho.resposta.motivo ?? 'O PDV não aplicou o pedido.' });
    setEtapa('resultado');
  };

  useEffect(() => {
    // Sem senha, o envio começa ao abrir. `disparou` impede o segundo disparo do modo estrito.
    if (!comSenha && !disparou.current) {
      disparou.current = true;
      void enviar();
    }
    return () => {
      saiu.current = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (etapa === 'senha') {
    return (
      <SenhaDoDonoTela
        modo="confirmar"
        uid={uid}
        aoLiberar={() => {
          disparou.current = true;
          void enviar();
        }}
        aoCancelar={() => aoFechar(false)}
      />
    );
  }

  if (etapa === 'enviando' || etapa === 'aguardando') {
    return (
      <View style={estilos.centro}>
        <ActivityIndicator color={cores.destaque} size="large" />
        <Text style={estilos.titulo}>{etapa === 'enviando' ? 'Enviando o pedido…' : 'Aguardando o PDV aplicar'}</Text>
        <Text style={estilos.fraco}>
          {etapa === 'enviando'
            ? 'Um instante.'
            : 'O PDV olha os pedidos a cada 30 segundos. Se sair desta tela, o pedido continua na fila.'}
        </Text>
      </View>
    );
  }

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      {resultado?.tipo === 'APLICADO' ? (
        <>
          <Insignia glifo="✓" cor={cores.sucesso} />
          <Text style={[estilos.titulo, { color: cores.sucesso }]}>{titulo}: feito</Text>
          <Text style={estilos.fraco}>A lista se atualiza assim que o PDV publicar a mudança (até 2 minutos).</Text>
        </>
      ) : null}
      {resultado?.tipo === 'RECUSADO' ? (
        <>
          <Insignia glifo="!" cor={cores.aviso} />
          <Text style={[estilos.titulo, { color: cores.aviso }]}>O PDV não aplicou</Text>
          <Cartao tom="aviso">
            <Text style={estilos.texto}>{resultado.motivo}</Text>
          </Cartao>
          <Text style={estilos.fraco}>Nada foi alterado.</Text>
        </>
      ) : null}
      {resultado?.tipo === 'SEM_RESPOSTA' ? (
        <>
          <Insignia glifo="…" cor={cores.aviso} />
          <Text style={[estilos.titulo, { color: cores.aviso }]}>O PDV ainda não respondeu</Text>
          <Cartao tom="aviso">
            <Text style={estilos.fraco}>
              O pedido continua na fila e será aplicado quando o PDV estiver ligado e com internet.{' '}
              <Text style={estilos.negrito}>Não envie de novo.</Text>
            </Text>
          </Cartao>
        </>
      ) : null}
      {resultado?.tipo === 'FALHA' ? (
        <>
          <Insignia glifo="!" cor={cores.perigo} />
          <Text style={[estilos.titulo, { color: cores.perigo }]}>Não foi enviado</Text>
          <Cartao tom="perigo">
            <Text style={estilos.fraco}>{resultado.mensagem}</Text>
          </Cartao>
          <Text style={estilos.fraco}>Nada foi alterado.</Text>
        </>
      ) : null}
      <Botao rotulo="Fechar" aoTocar={() => aoFechar(resultado?.tipo === 'APLICADO')} />
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 12 },
  centro: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 28 },
  titulo: { color: cores.texto, fontSize: 24, fontWeight: '900', textAlign: 'center' },
  texto: { color: cores.texto, fontSize: 15, fontWeight: '700' },
  fraco: { color: cores.textoFraco, fontSize: 14, lineHeight: 20 },
  negrito: { color: cores.texto, fontWeight: '800' },
});

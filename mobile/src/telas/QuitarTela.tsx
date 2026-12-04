/**
 * Quitar o consumo de um funcionário — a primeira tela do app do dono que ESCREVE.
 *
 * O fluxo, e por que cada passo existe:
 *  1. **Escolher**: "Quitar tudo" (o padrão, em destaque) ou "Quitar um valor", com o
 *     teclado numérico. O app não compara o valor com o saldo: quem sabe o saldo é o
 *     PDV, que confere na hora de aplicar.
 *  2. **Senha**: a mesma senha numérica do app (`SenhaDoDonoTela`, modo "confirmar").
 *     Dinheiro sai da cobrança, então não basta o app estar aberto.
 *  3. **Enviar** o pedido e **aguardar** o PDV (ele olha os pedidos a cada 30 s).
 *  4. **Resultado**, sempre dito por inteiro: aplicado (e o saldo que ficou), recusado
 *     (e o motivo escrito pelo PDV), ainda sem resposta (o pedido SEGUE na fila: não
 *     enviar de novo) ou falha ao enviar (nada foi alterado).
 */

import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { randomUUID } from 'expo-crypto';

import { cores } from '../dono/tema';
import { FuncionarioEmAberto } from '../dono/consumo';
import { formatarReais } from '../dono/metricas';
import {
  DesfechoDoPedido,
  MAXIMO_DE_DIGITOS,
  ModoDaQuitacao,
  PedidoDoApp,
  ResultadoDoEnvio,
  digitosParaTela,
  digitosParaValor,
  montarPedido,
} from '../dono/quitacao';
import { Botao, Cartao, Insignia, Rotulo, Toque } from '../ui';
import { SenhaDoDonoTela } from './SenhaDoDonoTela';
import { TecladoNumerico } from './TecladoNumerico';

/** As duas pontas da nuvem que esta tela usa; quem a monta amarra o banco e a loja. */
export type CanalDaQuitacao = {
  enviar: (pedido: PedidoDoApp, id: string) => Promise<ResultadoDoEnvio>;
  acompanhar: (id: string, cancelado: () => boolean) => Promise<DesfechoDoPedido>;
};

type Props = {
  funcionario: FuncionarioEmAberto;
  uid: string;
  email: string;
  canal: CanalDaQuitacao;
  /** Fechar a tela. `mudou`: o PDV aplicou algo, então vale recarregar os números. */
  aoFechar: (mudou: boolean) => void;
};

type Etapa = 'escolher' | 'senha' | 'enviando' | 'aguardando' | 'resultado';

type Resultado =
  | { tipo: 'APLICADO'; valor: string | null; saldoDepois: string | null }
  | { tipo: 'RECUSADO'; motivo: string }
  | { tipo: 'SEM_RESPOSTA' }
  | { tipo: 'FALHA_AO_ENVIAR'; mensagem: string };

export function QuitarTela({ funcionario, uid, email, canal, aoFechar }: Props) {
  const [etapa, setEtapa] = useState<Etapa>('escolher');
  const [modo, setModo] = useState<ModoDaQuitacao>('TOTAL');
  const [digitos, setDigitos] = useState('');
  const [aviso, setAviso] = useState<string | null>(null);
  const [resultado, setResultado] = useState<Resultado | null>(null);

  // Sair da tela enquanto aguarda para de consultar o PDV (o pedido, esse, segue na fila).
  const saiu = useRef(false);
  useEffect(
    () => () => {
      saiu.current = true;
    },
    [],
  );

  const continuar = () => {
    if (modo === 'PARCIAL' && digitosParaValor(digitos) === null) {
      setAviso('Digite o valor que quer quitar.');
      return;
    }
    setAviso(null);
    setEtapa('senha');
  };

  const enviar = async () => {
    const montado = montarPedido({
      funcionarioId: funcionario.funcionarioId,
      funcionarioNome: funcionario.nome,
      modo,
      digitos,
      email,
    });
    if (!montado.ok) {
      setResultado({ tipo: 'FALHA_AO_ENVIAR', mensagem: montado.mensagem });
      setEtapa('resultado');
      return;
    }
    // Um id por confirmação: se o envio falhar e o dono tentar de novo, é o MESMO pedido.
    const id = randomUUID();
    setEtapa('enviando');
    const envio = await canal.enviar(montado.pedido, id);
    if (!envio.ok) {
      setResultado({ tipo: 'FALHA_AO_ENVIAR', mensagem: envio.mensagem });
      setEtapa('resultado');
      return;
    }
    setEtapa('aguardando');
    const desfecho = await canal.acompanhar(id, () => saiu.current);
    if (saiu.current || desfecho.nome === 'CANCELADO') return;
    if (desfecho.nome === 'SEM_RESPOSTA') {
      setResultado({ tipo: 'SEM_RESPOSTA' });
    } else if (desfecho.resposta.status === 'APLICADO') {
      setResultado({
        tipo: 'APLICADO',
        valor: desfecho.resposta.valorAplicado,
        saldoDepois: desfecho.resposta.saldoDepois,
      });
    } else {
      setResultado({ tipo: 'RECUSADO', motivo: desfecho.resposta.motivo ?? 'O PDV não aplicou o pedido.' });
    }
    setEtapa('resultado');
  };

  if (etapa === 'senha') {
    return (
      <SenhaDoDonoTela
        modo="confirmar"
        uid={uid}
        aoLiberar={() => void enviar()}
        aoCancelar={() => setEtapa('escolher')}
      />
    );
  }

  if (etapa === 'enviando' || etapa === 'aguardando') {
    return (
      <View style={estilos.centro}>
        <ActivityIndicator color={cores.destaque} size="large" />
        <Text style={estilos.titulo}>
          {etapa === 'enviando' ? 'Enviando o pedido…' : 'Aguardando o PDV aplicar'}
        </Text>
        <Text style={estilos.fraco}>
          {etapa === 'enviando'
            ? 'Um instante.'
            : 'O PDV olha os pedidos a cada 30 segundos. Pode demorar até 1 minuto. Se sair desta tela, o pedido continua na fila.'}
        </Text>
      </View>
    );
  }

  if (etapa === 'resultado' && resultado !== null) {
    return <Desfecho resultado={resultado} funcionario={funcionario} aoFechar={aoFechar} aoTentarDeNovo={() => setEtapa('escolher')} />;
  }

  const parcial = modo === 'PARCIAL';
  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <Insignia glifo="$" />
      <Text style={estilos.titulo}>Quitar o consumo de {funcionario.nome}</Text>
      <Text style={estilos.fraco}>Em aberto: {formatarReais(funcionario.saldo)}</Text>

      <Opcao
        titulo="Quitar tudo"
        detalhe={formatarReais(funcionario.saldo)}
        marcada={!parcial}
        aoTocar={() => {
          setModo('TOTAL');
          setAviso(null);
        }}
      />
      <Opcao
        titulo="Quitar um valor"
        detalhe="Você escolhe quanto"
        marcada={parcial}
        aoTocar={() => setModo('PARCIAL')}
      />

      {parcial ? (
        <View style={estilos.bloco}>
          <Rotulo>Valor a quitar</Rotulo>
          <Text style={estilos.valor} accessibilityLabel={`Valor ${digitosParaTela(digitos)}`}>
            {digitosParaTela(digitos)}
          </Text>
          <TecladoNumerico
            aoDigitar={(d) => {
              setAviso(null);
              setDigitos((atual) => (atual.length >= MAXIMO_DE_DIGITOS ? atual : atual + d));
            }}
            aoApagar={() => setDigitos((atual) => atual.slice(0, -1))}
          />
        </View>
      ) : null}

      <Text style={estilos.fraco}>
        O PDV confere o saldo na hora de aplicar. Se ele mudou, ou se o valor passar do que está em
        aberto, o pedido é recusado e você vê o motivo.
      </Text>
      {aviso !== null ? <Text style={estilos.erro}>{aviso}</Text> : null}

      <Botao rotulo="Continuar" aoTocar={continuar} />
      <Botao rotulo="Cancelar" variante="link" aoTocar={() => aoFechar(false)} />
    </ScrollView>
  );
}

function Opcao({
  titulo,
  detalhe,
  marcada,
  aoTocar,
}: {
  titulo: string;
  detalhe: string;
  marcada: boolean;
  aoTocar: () => void;
}) {
  return (
    <Toque
      accessibilityRole="radio"
      accessibilityState={{ selected: marcada }}
      onPress={aoTocar}
      style={[estilos.opcao, marcada && estilos.opcaoMarcada]}
    >
      <View style={[estilos.bolinha, marcada && estilos.bolinhaMarcada]} />
      <View style={estilos.opcaoTexto}>
        <Text style={estilos.opcaoTitulo}>{titulo}</Text>
        <Text style={estilos.fraco}>{detalhe}</Text>
      </View>
    </Toque>
  );
}

function Desfecho({
  resultado,
  funcionario,
  aoFechar,
  aoTentarDeNovo,
}: {
  resultado: Resultado;
  funcionario: FuncionarioEmAberto;
  aoFechar: (mudou: boolean) => void;
  aoTentarDeNovo: () => void;
}) {
  const aplicado = resultado.tipo === 'APLICADO';
  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      {resultado.tipo === 'APLICADO' ? (
        <>
          <Insignia glifo="✓" cor={cores.sucesso} />
          <Text style={[estilos.titulo, { color: cores.sucesso }]}>Quitado</Text>
          <Cartao>
            <Text style={estilos.opcaoTitulo}>{funcionario.nome}</Text>
            <Text style={estilos.valor}>{formatarReais(resultado.valor)}</Text>
            <Text style={estilos.fraco}>
              {resultado.saldoDepois !== null && /^0+(\.0+)?$/.test(resultado.saldoDepois)
                ? 'Não deve mais nada.'
                : `Ainda em aberto: ${formatarReais(resultado.saldoDepois)}`}
            </Text>
          </Cartao>
        </>
      ) : null}

      {resultado.tipo === 'RECUSADO' ? (
        <>
          <Insignia glifo="!" cor={cores.aviso} />
          <Text style={[estilos.titulo, { color: cores.aviso }]}>O PDV não aplicou</Text>
          <Cartao tom="aviso">
            <Text style={estilos.opcaoTitulo}>{resultado.motivo}</Text>
          </Cartao>
          <Text style={estilos.fraco}>Nada foi alterado. Você pode pedir de novo, com outro valor.</Text>
        </>
      ) : null}

      {resultado.tipo === 'SEM_RESPOSTA' ? (
        <>
          <Insignia glifo="…" cor={cores.aviso} />
          <Text style={[estilos.titulo, { color: cores.aviso }]}>O PDV ainda não respondeu</Text>
          <Cartao tom="aviso">
            <Text style={estilos.fraco}>
              O pedido foi enviado e continua na fila. Ele será aplicado quando o PDV estiver ligado e
              com internet. <Text style={estilos.negrito}>Não envie de novo</Text>: seriam duas quitações.
            </Text>
          </Cartao>
        </>
      ) : null}

      {resultado.tipo === 'FALHA_AO_ENVIAR' ? (
        <>
          <Insignia glifo="!" cor={cores.perigo} />
          <Text style={[estilos.titulo, { color: cores.perigo }]}>Não foi enviado</Text>
          <Cartao tom="perigo">
            <Text style={estilos.fraco}>{resultado.mensagem}</Text>
          </Cartao>
          <Text style={estilos.fraco}>Nada foi alterado.</Text>
        </>
      ) : null}

      {resultado.tipo === 'RECUSADO' || resultado.tipo === 'FALHA_AO_ENVIAR' ? (
        <Botao rotulo="Tentar de novo" variante="secundario" aoTocar={aoTentarDeNovo} />
      ) : null}
      <Botao rotulo="Fechar" aoTocar={() => aoFechar(aplicado)} />
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 12 },
  centro: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 28 },
  titulo: { color: cores.texto, fontSize: 24, fontWeight: '900', textAlign: 'center' },
  fraco: { color: cores.textoFraco, fontSize: 14, lineHeight: 20 },
  negrito: { color: cores.texto, fontWeight: '800' },
  erro: { color: cores.perigo, fontSize: 14 },
  bloco: { gap: 10, alignItems: 'center' },
  valor: { color: cores.texto, fontSize: 36, fontWeight: '800' },
  opcao: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 16,
    minHeight: 64,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 14,
  },
  opcaoMarcada: { borderColor: cores.acento },
  opcaoTexto: { flex: 1 },
  opcaoTitulo: { color: cores.texto, fontSize: 16, fontWeight: '800' },
  bolinha: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: cores.textoFraquissimo },
  bolinhaMarcada: { borderColor: cores.acento, backgroundColor: cores.acento },
});

/**
 * "Bater Pedidos" (2026-11-25): o app do atendente dentro do app do dono.
 *
 * Conecta sozinho no caixa da loja com a chave que o PDV publicou na nuvem
 * (`dono/redeLocal.ts`): nada de QR nem de "quem está atendendo". Os pedidos
 * saem como "Caixa", e no pagamento "Consumo" o dono aparece primeiro e lança o
 * próprio consumo sem assinatura. Só funciona na Wi-Fi da loja, de propósito.
 *
 * Token recusado no meio do uso (o caixa trocou a chave) não derruba nada: a
 * tela reconecta, buscando a chave nova.
 */

import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import type { Conectado } from '../dono/redeLocal';
import { cores } from '../dono/tema';
import { Conexao, FalhaDoNucleo } from '../nucleo';
import { Botao } from '../ui';
import { FluxoDoSalao } from './FluxoDoSalao';
import { Icone } from './Icone';

type Props = {
  /** Resolve a chave (guardada → nuvem) e testa no caixa. `null` enquanto a conta não está ligada a uma loja. */
  conectar: (() => Promise<Conectado>) | null;
  loja: string;
  /** Repassado ao `FluxoDoSalao`: dentro da mesa, a casca esconde a barra de abas. */
  aoEntrarNaMesa?: (dentro: boolean) => void;
};

type Estado =
  | { nome: 'conectando' }
  | { nome: 'pronto'; conexao: Conexao }
  | { nome: 'erro'; mensagem: string };

export function BaterPedidosTela({ conectar, loja, aoEntrarNaMesa }: Props) {
  const [estado, setEstado] = useState<Estado>({ nome: 'conectando' });
  /** Muda a cada reconexão: o salão nasce de novo com a conexão nova. */
  const [vez, setVez] = useState(0);

  const tentar = useCallback(async () => {
    if (conectar === null) {
      setEstado({ nome: 'erro', mensagem: 'A conta ainda não está ligada a uma loja.' });
      return;
    }
    setEstado({ nome: 'conectando' });
    const resultado = await conectar();
    setEstado(resultado.ok ? { nome: 'pronto', conexao: resultado.conexao } : { nome: 'erro', mensagem: resultado.mensagem });
    setVez((n) => n + 1);
  }, [conectar]);

  useEffect(() => {
    void (async () => {
      await tentar();
    })();
  }, [tentar]);

  const aoFalhar = useCallback(
    (falha: FalhaDoNucleo) => {
      if (falha.codigo === 'APP_VELHO') {
        setEstado({ nome: 'erro', mensagem: falha.message });
        return;
      }
      // Chave recusada: o caixa trocou o token. Reconecta buscando a nova.
      void tentar();
    },
    [tentar],
  );

  if (estado.nome === 'conectando') {
    return (
      <View style={estilos.centro}>
        <ActivityIndicator color={cores.acento} size="large" />
        <Text style={estilos.texto}>Conectando no caixa da loja…</Text>
      </View>
    );
  }

  if (estado.nome === 'erro') {
    return (
      <View style={estilos.centro}>
        <Icone nome="alerta" cor={cores.aviso} tamanho={40} />
        <Text accessibilityRole="header" style={estilos.titulo}>
          Bater Pedidos
        </Text>
        <Text style={estilos.texto}>{estado.mensagem}</Text>
        <Botao rotulo="Tentar de novo" aoTocar={() => void tentar()} />
      </View>
    );
  }

  return (
    <FluxoDoSalao
      key={vez}
      conexao={estado.conexao}
      loja={loja}
      atendente={{ id: null, nome: 'Dono (Caixa)' }}
      aoFalhar={aoFalhar}
      aoEntrarNaMesa={aoEntrarNaMesa}
    />
  );
}

const estilos = StyleSheet.create({
  centro: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 32, gap: 14 },
  titulo: { color: cores.texto, fontSize: 22, fontWeight: '800' },
  texto: { color: cores.textoFraco, fontSize: 15, textAlign: 'center', lineHeight: 22 },
});

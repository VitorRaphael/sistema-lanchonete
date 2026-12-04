/**
 * O fluxo do dono, inteiro: configuração → login → leitura.
 *
 * **Por que é um componente e não mais estados no `App.tsx`.** O `App.tsx`
 * manda no fluxo do atendente, que é uma linha reta de quatro telas e não
 * conhece Firebase nenhum. O que o dono precisa (ler configuração, subir SDK,
 * observar sessão, resolver vínculo, consultar) é um ciclo de vida próprio, com
 * dependência própria. Mantê-lo aqui conserva a cerca que a Fase 1 pôs no lado
 * do Python e que vale igual aqui: **quem lança pedido na mesa não atravessa o
 * código da nuvem.**
 *
 * **A sessão manda na tela, não o resultado do login.** O SDK restaura a
 * sessão guardada do AsyncStorage depois de a tela já estar montada; quem
 * decide entre login e início é o `observarSessao`.
 *
 * **Tema claro (2026-11-01).** Tudo o que o dono vê, do login à casca, passa
 * pelo `ProvedorDeTema` com a paleta de `dono/tema.ts`: as peças de `ui.tsx`
 * mudam de cor sem saber quem as chamou, e o atendente continua no escuro.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { cores } from './tema';
import { consumoPorId, lerEquipeDaLoja } from './equipe';
import { FotosDoCardapio, lerFotosDoCardapio } from './fotos';
import { DonoCasca } from '../telas/DonoCasca';
import { SenhaDoDonoTela } from '../telas/SenhaDoDonoTela';
import type { EstadoDoInicio } from '../telas/VisaoGeralTela';
import { ProvedorDeTema } from '../ui';
import {
  EstadoDasMetricas,
  idDaSemana,
  idDoMes,
  lerPainelDosDias,
  lerTendenciasDaLoja,
  lerComparativoDaLoja,
  metricasDosDias,
  metricasPorId,
  ultimosDias,
} from './metricas';
import { DonoLoginTela } from '../telas/DonoLoginTela';
import { configuracaoDoApp } from './configuracao';
import { Ligacao, ligar } from './firebase';
import { ResumoDoEspelho, resumoDoEspelho, vinculoDoDono, mensagemDoErroDaNuvem } from './nuvem';
import { funcionariosComPedidoPendente, lerConsumoDaLoja } from './consumo';
import { lerPrevisaoDaLoja } from './previsao';
import { acompanharPedido, enviarPedido } from './quitacao';
import { esquecer, tamanhoCadastrado } from './senha';
import { DonoLogado, entrar, observarSessao, sair } from './sessao';
import { vendasDoDia } from './vendas';
import { lerAvisos } from './avisos';
import { chaveDaNuvem, chaveGuardada, conectarNaLoja, esquecerChave, guardarChave } from './redeLocal';
import { mesas } from '../nucleo';

type Props = {
  /** Volta à porta de entrada — e esquece que este aparelho era do dono. */
  aoVoltar: () => void;
};

export function FluxoDoDono(props: Props) {
  return (
    <ProvedorDeTema paleta={cores}>
      <View style={estilos.fundo}>
        <FluxoSemTema {...props} />
      </View>
    </ProvedorDeTema>
  );
}

function FluxoSemTema({ aoVoltar }: Props) {
  const leitura = configuracaoDoApp();
  // Sobe o SDK na primeira renderização deste componente, e só aqui: é a
  // primeira coisa que o papel "dono" faz e a única que o papel "atendente"
  // nunca faz. O inicializador preguiçoso do `useState` e não um `useEffect`
  // porque efeito que chama `setState` em seguida renderiza duas vezes e
  // deixaria a tela de login piscar antes de haver o que mostrar.
  const [ligacao] = useState<Ligacao | null>(() =>
    leitura.ok ? ligar(leitura.configuracao) : null,
  );
  const [dono, setDono] = useState<DonoLogado | null>(null);
  /** `true` até o SDK dizer se havia sessão guardada. */
  const [restaurando, setRestaurando] = useState(leitura.ok);
  const [estado, setEstado] = useState<EstadoDoInicio>({ nome: 'carregando' });
  const [metricas, setMetricas] = useState<EstadoDasMetricas>({ nome: 'carregando' });
  const [fotos, setFotos] = useState<FotosDoCardapio>({});
  // A porta da senha do app (`dono/senha.ts`). Guarda de QUEM é a resposta: sair de uma
  // conta e entrar em outra no mesmo aparelho não pode herdar o "liberado" da anterior.
  const [porta, setPorta] = useState<{ uid: string; estado: 'cadastrar' | 'entrar' | 'liberado' } | null>(null);
  /** O dono acabou de digitar e-mail e senha do Firebase nesta abertura: já provou quem é. */
  const [recemEntrou, setRecemEntrou] = useState(false);

  // Não marca `carregando` aqui, de propósito: o estado já nasce assim, e quem
  // recarrega a pedido marca antes de chamar.
  const carregar = useCallback(
    async (banco: Ligacao['banco'], uid: string) => {
      const vinculo = await vinculoDoDono(banco, uid);
      if (!vinculo.ok) {
        setEstado({ nome: 'erro', mensagem: vinculo.mensagem });
        return;
      }
      try {
        const resumo: ResumoDoEspelho = await resumoDoEspelho(banco, vinculo.restauranteId);
        setEstado({ nome: 'pronto', restauranteId: vinculo.restauranteId, resumo });
      } catch (erro) {
        setEstado({ nome: 'erro', mensagem: mensagemDoErroDaNuvem(erro) });
      }
      // As fotos são enfeite: chegam depois e, se falharem, ficam as iniciais.
      void lerFotosDoCardapio(banco, vinculo.restauranteId).then(setFotos).catch(() => undefined);
      // As métricas falham sozinhas: o painel do dia dizendo "não deu para ler"
      // não pode derrubar a conferência da ligação, nem o contrário.
      try {
        const dias = ultimosDias(new Date(), 7);
        const hoje = new Date();
        const [lidas, semana, mes, painel, comparativo, equipe, tendencias, consumo, pedidosPendentes, previsao] = await Promise.all([
          metricasDosDias(banco, vinculo.restauranteId, dias),
          metricasPorId(banco, vinculo.restauranteId, idDaSemana(hoje)),
          metricasPorId(banco, vinculo.restauranteId, idDoMes(hoje)),
          lerPainelDosDias(banco, vinculo.restauranteId),
          lerComparativoDaLoja(banco, vinculo.restauranteId).catch(() => null),
          lerEquipeDaLoja(banco, vinculo.restauranteId).catch(() => null),
          lerTendenciasDaLoja(banco, vinculo.restauranteId),
          // O consumo e os pedidos têm a falha ISOLADA: se a regra dos pedidos ainda não foi
          // publicada, as métricas e as demais abas continuam carregando.
          lerConsumoDaLoja(banco, vinculo.restauranteId).catch(() => null),
          funcionariosComPedidoPendente(banco, vinculo.restauranteId).catch(() => [] as number[]),
          // A previsão do Desempenho (calculada no PDV) também falha sozinha: a aba diz "sem histórico".
          lerPrevisaoDaLoja(banco, vinculo.restauranteId).catch(() => null),
        ]);
        setMetricas({
          nome: 'pronto',
          dias: dias.map((dia) => ({ dia, metricas: lidas[dia] })),
          semana,
          mes,
          painel,
          comparativo,
          equipe,
          tendencias,
          consumo,
          pedidosPendentes,
          previsao,
        });
      } catch (erro) {
        setMetricas({ nome: 'erro', mensagem: mensagemDoErroDaNuvem(erro) });
      }
    },
    [],
  );

  // Um efeito só, e ele faz o que efeito serve para fazer: assina um sistema de
  // fora (o Auth) e reage no retorno de chamada. A carga da nuvem acontece
  // AQUI, quando a sessão fica conhecida, e não num segundo efeito que observa
  // o estado que este acabou de escrever — sessão nova é exatamente o momento
  // de ler, e ler em cascata depois de renderizar seria o mesmo trabalho uma
  // renderização mais tarde.
  useEffect(() => {
    if (ligacao === null) return;
    return observarSessao(ligacao.auth, (quem) => {
      setDono(quem);
      setRestaurando(false);
      if (quem !== null) void carregar(ligacao.banco, quem.uid);
      else {
        setEstado({ nome: 'carregando' });
        setMetricas({ nome: 'carregando' });
      }
    });
  }, [ligacao, carregar]);

  // Descobre se esta conta já tem senha cadastrada neste aparelho. O `setPorta` fica no
  // retorno da promessa, e não direto no efeito, porque é a resposta de um sistema de fora.
  const uidDoDono = dono?.uid ?? null;
  useEffect(() => {
    if (uidDoDono === null) return;
    let ativo = true;
    void tamanhoCadastrado(uidDoDono).then((tamanho) => {
      if (ativo) setPorta({ uid: uidDoDono, estado: tamanho === null ? 'cadastrar' : 'entrar' });
    });
    return () => {
      ativo = false;
    };
  }, [uidDoDono]);

  // Memorizada: a aba Vendas refaz a busca quando esta função muda de identidade,
  // e uma função nova a cada renderização faria a busca rodar sem parar.
  const restauranteId = estado.nome === 'pronto' ? estado.restauranteId : null;
  const carregarVendas = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : (dia: string) => vendasDoDia(ligacao.banco, restauranteId, dia),
    [ligacao, restauranteId],
  );

  // UM documento de métricas pelo id: o dia, a semana ou o mês que a tela escolheu (Fase D).
  const carregarMetrica = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : (id: string) => metricasPorId(ligacao.banco, restauranteId, id),
    [ligacao, restauranteId],
  );

  // Os documentos `dia-*` de qualquer conjunto de dias (Caixa, Vendas, Produtos, Funcionários).
  const carregarDias = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : (dias: string[]) => metricasDosDias(ligacao.banco, restauranteId, dias),
    [ligacao, restauranteId],
  );

  // O consumo de funcionário, por mês ou por semana (aba Funcionários → Consumo).
  const carregarConsumo = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : (id: string) => consumoPorId(ligacao.banco, restauranteId, id),
    [ligacao, restauranteId],
  );

  // O canal da quitação com a nuvem, memorizado pelo mesmo motivo do `carregarVendas`.
  const carregarAvisos = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : () => lerAvisos(ligacao.banco, restauranteId),
    [ligacao, restauranteId],
  );

  // "Bater Pedidos": chave guardada → chave da nuvem, testada no caixa com
  // `mesas` (rota que exige token). A venda vai pela Wi-Fi; a nuvem só entrega a chave.
  const conectar = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : () =>
            conectarNaLoja({
              guardada: chaveGuardada,
              daNuvem: () => chaveDaNuvem(ligacao.banco, restauranteId),
              guardar: guardarChave,
              testar: mesas,
            }),
    [ligacao, restauranteId],
  );

  const canalDaQuitacao = useMemo(
    () =>
      ligacao === null || restauranteId === null
        ? null
        : {
            enviar: (pedido: Parameters<typeof enviarPedido>[2], id: string) =>
              enviarPedido(ligacao.banco, restauranteId, pedido, id),
            acompanhar: (id: string, cancelado: () => boolean) =>
              acompanharPedido(ligacao.banco, restauranteId, id, { cancelado }),
          },
    [ligacao, restauranteId],
  );

  if (restaurando) {
    return (
      <View style={estilos.centro}>
        <ActivityIndicator color={cores.destaque} size="large" />
      </View>
    );
  }

  if (dono === null || ligacao === null) {
    return (
      <DonoLoginTela
        faltandoNaConfiguracao={leitura.ok ? null : leitura.faltando}
        aoEntrar={async (email, senha) => {
          if (ligacao === null) return 'A ligação com o Firebase não subiu.';
          const resultado = await entrar(ligacao.auth, email, senha);
          if (resultado.ok) setRecemEntrou(true);
          return resultado.ok ? null : resultado.mensagem;
        }}
        aoVoltar={aoVoltar}
      />
    );
  }

  const estadoDaPorta = porta !== null && porta.uid === dono.uid ? porta.estado : null;
  if (estadoDaPorta === null) {
    return (
      <View style={estilos.centro}>
        <ActivityIndicator color={cores.destaque} size="large" />
      </View>
    );
  }
  // Quem acabou de digitar a senha do Firebase só precisa da senha do app se ainda não tem uma.
  if (estadoDaPorta === 'cadastrar' || (estadoDaPorta === 'entrar' && !recemEntrou)) {
    const uid = dono.uid;
    return (
      <SenhaDoDonoTela
        modo={estadoDaPorta}
        uid={uid}
        aoLiberar={() => setPorta({ uid, estado: 'liberado' })}
        aoEsquecer={async () => {
          // Esqueceu: a senha some e a conta sai. O dono volta ao login do Firebase (sem passar
          // pela porta de entrada, porque o aparelho continua sendo do dono) e cadastra outra.
          await esquecer(uid);
          await sair(ligacao.auth);
        }}
      />
    );
  }

  return (
    <DonoCasca
      uid={dono.uid}
      email={dono.email}
      estado={estado}
      metricas={metricas}
      carregarVendas={carregarVendas}
      fotos={fotos}
      carregarDias={carregarDias}
      carregarMetrica={carregarMetrica}
      carregarConsumo={carregarConsumo}
      canalDaQuitacao={canalDaQuitacao}
      carregarAvisos={carregarAvisos}
      conectarNaLoja={conectar}
      aoRecarregar={() => {
        setEstado({ nome: 'carregando' });
        setMetricas({ nome: 'carregando' });
        void carregar(ligacao.banco, dono.uid);
      }}
      aoSair={async () => {
        await sair(ligacao.auth);
        // A chave do caixa é desta conta: outro dono neste celular busca a dele.
        await esquecerChave();
        // O `observarSessao` já derruba a tela para o login; voltar à porta de
        // entrada é o que faz o aparelho deixar de ser "do dono" — senão a
        // próxima abertura cairia num login que ninguém pediu.
        aoVoltar();
      }}
    />
  );
}

const estilos = StyleSheet.create({
  centro: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  fundo: { flex: 1, backgroundColor: cores.fundo },
});

/**
 * O atendimento no salão: salão → mesa (pedido) → conta → pagamento → salão.
 *
 * Saiu do `App.tsx` em 2026-11-25 para servir a dois donos de tela: o celular do
 * garçom (como sempre) e o "Bater pedidos" do app do dono, que é exatamente o
 * app do atendente dentro do app do dono. A navegação continua um estado, sem
 * biblioteca de rotas (ver o cabeçalho do `App.tsx`).
 *
 * O que muda entre os dois vem pelas props, e só isso:
 *  - `atendente.id` `null` = o dono: o pedido sai como "Caixa" (o Núcleo ignora
 *    o funcionário do token do dono de qualquer jeito);
 *  - sem `aoTrocarAtendente` não há "trocar"; sem `aoDesconectar` não há ícone
 *    de sair — o dono não troca de nome nem despareia.
 *
 * Este arquivo **não importa Firebase**: é a cerca do celular do garçom.
 */

import { useEffect, useState } from 'react';

import { MesaDoSalao, PedidoAceito } from '../contrato';
import { Conexao, FalhaDoNucleo } from '../nucleo';
import { ContaTela } from './ContaTela';
import { PagamentoTela } from './PagamentoTela';
import { LinhaDoCarrinho, PedidoTela } from './PedidoTela';
import { ResultadoTela } from './ResultadoTela';
import { SalaoTela } from './SalaoTela';

export type PedidoPendente = { mesa: MesaDoSalao; carrinho: LinhaDoCarrinho[] };

type Tela =
  | { nome: 'salao' }
  | { nome: 'pedido'; mesa: MesaDoSalao; carrinho?: LinhaDoCarrinho[] }
  | { nome: 'conta'; mesa: MesaDoSalao; comandaId: number }
  | { nome: 'pagamento'; mesa: MesaDoSalao; comandaId: number; avisoDaPreConta: string | null }
  | { nome: 'resultado'; mesa: MesaDoSalao; resultado: PedidoAceito };

type Props = {
  conexao: Conexao;
  loja: string;
  /** Quem atende. `id: null` é o dono, que bate pedido como "Caixa". */
  atendente: { id: number | null; nome: string };
  aoFalhar: (falha: FalhaDoNucleo) => void;
  aoTrocarAtendente?: () => void;
  aoDesconectar?: () => void;
  /** O Núcleo recusou quem atende (desativado no PDV): o pedido anotado sobe para quem pergunta de novo. */
  aoAtendenteRecusado?: (mensagem: string, pendente: PedidoPendente) => void;
  /** O pedido que volta à mesa depois de escolher de novo quem atende. */
  pendente?: PedidoPendente;
  /** Entrou numa mesa (pedido, conta, pagamento) ou voltou ao salão. A casca
   * do dono esconde a barra de abas dentro da mesa (2026-11-26). */
  aoEntrarNaMesa?: (dentro: boolean) => void;
};

export function FluxoDoSalao({
  conexao,
  loja,
  atendente,
  aoFalhar,
  aoTrocarAtendente,
  aoDesconectar,
  aoAtendenteRecusado,
  pendente,
  aoEntrarNaMesa,
}: Props) {
  const [tela, setTela] = useState<Tela>(() =>
    pendente ? { nome: 'pedido', mesa: pendente.mesa, carrinho: pendente.carrinho } : { nome: 'salao' },
  );
  /** Muda para pedir ao salão que releia — depois de enviar um pedido. */
  const [recarregarSalao, setRecarregarSalao] = useState(0);

  const dentroDaMesa = tela.nome !== 'salao';
  useEffect(() => {
    aoEntrarNaMesa?.(dentroDaMesa);
  }, [dentroDaMesa, aoEntrarNaMesa]);
  // Desmontou (reconexão, troca de aba que remonta): a barra volta.
  useEffect(() => () => aoEntrarNaMesa?.(false), [aoEntrarNaMesa]);

  const voltarAoSalao = () => {
    setRecarregarSalao((n) => n + 1);
    setTela({ nome: 'salao' });
  };

  switch (tela.nome) {
    case 'salao':
      return (
        <SalaoTela
          conexao={conexao}
          loja={loja}
          atendente={atendente.nome}
          aoTrocarAtendente={aoTrocarAtendente}
          recarregarEm={recarregarSalao}
          // Mesa com conta aberta abre a CONTA (itens, "Adicionar itens", "Fechar
          // conta"); mesa livre vai direto ao cardápio abrir a conta.
          aoEscolherMesa={(mesa) =>
            setTela(
              mesa.comanda_id !== null
                ? { nome: 'conta', mesa, comandaId: mesa.comanda_id }
                : { nome: 'pedido', mesa },
            )
          }
          aoFalhar={aoFalhar}
          aoDesconectar={aoDesconectar}
        />
      );

    case 'pedido':
      return (
        <PedidoTela
          conexao={conexao}
          mesa={tela.mesa}
          funcionarioId={atendente.id}
          carrinhoInicial={tela.carrinho}
          aoAtendenteRecusado={(mensagem, carrinho) => {
            if (aoAtendenteRecusado) aoAtendenteRecusado(mensagem, { mesa: tela.mesa, carrinho });
          }}
          // Quem veio da conta ("Adicionar itens") volta para ela; mesa sem
          // conta volta ao salão. Pedido anotado e não enviado nunca sai por
          // aqui em silêncio: o PedidoTela pergunta antes (regra do PDV).
          aoVoltar={() =>
            setTela(
              tela.mesa.comanda_id !== null
                ? { nome: 'conta', mesa: tela.mesa, comandaId: tela.mesa.comanda_id }
                : { nome: 'salao' },
            )
          }
          aoEnviar={(resultado) => setTela({ nome: 'resultado', mesa: tela.mesa, resultado })}
          aoFalhar={aoFalhar}
          aoVerConta={() =>
            setTela({ nome: 'conta', mesa: tela.mesa, comandaId: tela.mesa.comanda_id ?? 0 })
          }
        />
      );

    case 'conta':
      return (
        <ContaTela
          conexao={conexao}
          comandaId={tela.comandaId}
          numeroDaMesa={tela.mesa.numero}
          aoVoltar={voltarAoSalao}
          aoAdicionarItens={() => setTela({ nome: 'pedido', mesa: tela.mesa })}
          aoFecharConta={(avisoDaPreConta) =>
            setTela({ nome: 'pagamento', mesa: tela.mesa, comandaId: tela.comandaId, avisoDaPreConta })
          }
          aoMudar={(total) => {
            setRecarregarSalao((n) => n + 1);
            // O cabeçalho da mesa mostra o total: sem isto ele voltaria velho.
            setTela((atual) =>
              atual.nome === 'conta' ? { ...atual, mesa: { ...atual.mesa, total } } : atual,
            );
          }}
          aoCancelarConta={() => setTela({ nome: 'salao' })}
          aoFalhar={aoFalhar}
        />
      );

    case 'pagamento':
      return (
        <PagamentoTela
          conexao={conexao}
          comandaId={tela.comandaId}
          numeroDaMesa={tela.mesa.numero}
          avisoDaPreConta={tela.avisoDaPreConta}
          aoVoltar={() => setTela({ nome: 'conta', mesa: tela.mesa, comandaId: tela.comandaId })}
          aoMudar={() => setRecarregarSalao((n) => n + 1)}
          aoConcluir={voltarAoSalao}
          aoFalhar={aoFalhar}
        />
      );

    case 'resultado':
      return (
        <ResultadoTela
          resultado={tela.resultado}
          numeroDaMesa={tela.mesa.numero}
          aoVoltarAoSalao={voltarAoSalao}
          aoContinuarNaMesa={() =>
            // A mesa agora TEM conta aberta: o próximo pedido tem que ir pela
            // comanda, senão o Núcleo recusa com 409 (mesa e comanda juntas).
            setTela({
              nome: 'pedido',
              mesa: {
                ...tela.mesa,
                comanda_id: tela.resultado.comanda_id,
                status: 'OCUPADA',
                total: tela.resultado.total,
              },
            })
          }
        />
      );
  }
}

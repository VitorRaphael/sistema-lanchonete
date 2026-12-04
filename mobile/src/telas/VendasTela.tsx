/**
 * A aba Vendas: o que foi vendido, venda a venda (layout de 2026-11-01,
 * imagem `_vendas.png`).
 *
 * Consultor e visualizador — não opera nada. Uma lista num cartão só: cada
 * linha é uma venda que o PDV espelhou ("Venda #768 · Mesa 12", o produto
 * principal, a hora, quantos itens e a forma de pagamento). Tocar abre o
 * detalhe na própria linha (itens, pagamentos, motivo do cancelamento) — fora
 * da imagem, mantido por decisão do Vitor.
 *
 * Só Hoje e Ontem: uma lista de semanas inteiras seria rolagem sem fim num
 * celular. Para períodos longos, Início e Caixa mostram o resumo. Nenhum total
 * é calculado aqui; "2 itens" conta peças, não dinheiro.
 */

import { useEffect, useMemo, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { numeroDaVenda } from '../dono/formato';
import { formatarReais, horaDoInstante, nomeDaForma } from '../dono/metricas';
import {
  LIMITE_POR_CONSULTA,
  ResultadoDasVendas,
  VendaDoEspelho,
  itemPrincipal,
  localDaVenda,
  unidadesDaVenda,
} from '../dono/vendas';
import { cores } from '../dono/tema';
import { diasAteHoje, mesDeHoje } from '../dono/periodos';
import { EscolhaDePeriodo } from './EscolhaDePeriodo';
import { TabelaDosDias } from './TabelaDosDias';
import { CarregarDias, useDiasDoMes } from './useDiasDoMes';
import { CarregarMetrica, useMetricaDoPeriodo } from './useMetricaDoPeriodo';
import {

  AvatarDeProduto,
  Carregando,
  CartaoBranco,
  ErroDeLeitura,
  Filtro,
  LinhaDaLista,
  TituloDaTela,
  Vazio,
  textos,
} from './PecasDoDono';

type FiltroDaLista = 'todas' | 'canceladas';

type Props = {
  /** Dia (`AAAA-MM-DD`) → vendas. `null` enquanto a conta não está ligada a uma loja. */
  carregar: ((dia: string) => Promise<ResultadoDasVendas>) | null;
  /** Os documentos `dia-*` de vários dias; alimenta as linhas da tabela do mês. */
  carregarDias: CarregarDias | null;
  /** Um documento de métricas pelo id: o `mes-AAAA-MM` do rodapé da tabela. */
  carregarMetrica?: CarregarMetrica | null;
  hoje: Date;
};

type Estado =
  | { nome: 'carregando' }
  | { nome: 'erro'; mensagem: string }
  | { nome: 'pronto'; vendas: VendaDoEspelho[]; cortou: boolean };

export function VendasTela({ carregar, carregarDias, carregarMetrica = null, hoje }: Props) {
  const [mes, setMes] = useState(() => mesDeHoje(hoje));
  const [dia, setDia] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<FiltroDaLista>('todas');
  const [aberta, setAberta] = useState<string | null>(null);
  const [estado, setEstado] = useState<Estado>({ nome: 'carregando' });
  /** Sobe a cada "puxar para atualizar" e refaz a busca. */
  const [tentativa, setTentativa] = useState(0);

  // Não marca `carregando` aqui, de propósito (mesmo padrão do `FluxoDoDono`): o
  // estado já nasce assim, e quem troca de dia ou recarrega a pedido marca antes.
  // `ativo` descarta a resposta de um dia que já não está na tela.
  useEffect(() => {
    if (carregar === null || dia === null) return;
    let ativo = true;
    void carregar(dia).then((resultado) => {
      if (!ativo) return;
      setEstado(
        resultado.ok
          ? { nome: 'pronto', vendas: resultado.vendas, cortou: resultado.cortou }
          : { nome: 'erro', mensagem: resultado.mensagem },
      );
    });
    return () => {
      ativo = false;
    };
  }, [carregar, dia, tentativa]);

  // Trocar de dia fecha o detalhe aberto: o id da venda não existe no outro dia.
  const escolherDia = (novo: string) => {
    if (novo === dia) {
      setDia(null); // tocar de novo no dia escolhido fecha a lista
      return;
    }
    setAberta(null);
    setEstado({ nome: 'carregando' });
    setDia(novo);
  };

  const recarregar = () => {
    setEstado({ nome: 'carregando' });
    setTentativa((n) => n + 1);
  };

  const visivel: Estado =
    carregar === null ? { nome: 'erro', mensagem: 'Esta conta ainda não está ligada a uma loja.' } : estado;
  const vendas = visivel.nome === 'pronto' ? visivel.vendas : [];
  const canceladas = vendas.filter((v) => v.cancelada).length;
  const lista = filtro === 'canceladas' ? vendas.filter((v) => v.cancelada) : vendas;

  const doMes = useDiasDoMes(carregarDias, mes, hoje);
  const totalDoMes = useMetricaDoPeriodo(carregarMetrica, `mes-${mes}`);
  const diasDoMesAteHoje = useMemo(() => diasAteHoje(mes, hoje), [mes, hoje]);
  const comDados = useMemo(
    () => new Set(doMes.nome === 'pronto' ? Object.entries(doMes.docs).filter(([, v]) => v !== null).map(([k]) => k) : []),
    [doMes],
  );
  const mudarMes = (novo: string) => {
    setMes(novo);
    setDia(null);
    setAberta(null);
  };

  return (
    <ScrollView
      contentContainerStyle={estilos.rolagem}
      refreshControl={
        <RefreshControl refreshing={visivel.nome === 'carregando' && dia !== null} onRefresh={recarregar} tintColor={cores.acento} />
      }
    >
      <TituloDaTela titulo="Vendas" apoio="Dia a dia: valor, mesas, ticket, cancelamentos e consumo" />
      <EscolhaDePeriodo
        modos={['mes']}
        mes={mes}
        aoMudarMes={mudarMes}
        selecao={{ tipo: 'mes' }}
        aoSelecionar={() => undefined}
        hoje={hoje}
        diasComDados={comDados}
      />
      {doMes.nome === 'carregando' ? <Carregando texto="Carregando o mês…" /> : null}
      {doMes.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler o mês" mensagem={doMes.mensagem} /> : null}
      {doMes.nome === 'pronto' ? (
        <TabelaDosDias
          dias={diasDoMesAteHoje}
          docs={doMes.docs}
          totalDoMes={totalDoMes.nome === 'pronto' ? totalDoMes.doc : null}
          escolhido={dia}
          aoEscolher={escolherDia}
        />
      ) : null}

      {dia === null ? (
        <Text style={textos.fraco}>Toque num dia para ver as vendas dele, uma a uma.</Text>
      ) : (
        <Text style={estilos.diaEscolhido}>{`Vendas de ${dia.slice(8, 10)}/${dia.slice(5, 7)}`}</Text>
      )}
      {dia === null ? null : <View style={estilos.filtros}>
        <Filtro rotulo="Todas" ativo={filtro === 'todas'} aoTocar={() => setFiltro('todas')} />
        <Filtro
          rotulo={`Canceladas${visivel.nome === 'pronto' ? ` (${canceladas})` : ''}`}
          ativo={filtro === 'canceladas'}
          aoTocar={() => setFiltro('canceladas')}
        />
      </View>}

      {dia !== null && visivel.nome === 'carregando' ? <Carregando texto="Carregando as vendas…" /> : null}
      {dia !== null && visivel.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler as vendas" mensagem={visivel.mensagem} /> : null}
      {dia !== null && visivel.nome === 'pronto' && visivel.cortou ? (
        <Text style={textos.aviso}>Mostrando as {LIMITE_POR_CONSULTA} mais recentes de cada tipo.</Text>
      ) : null}

      {dia !== null && visivel.nome === 'pronto' && lista.length === 0 ? (
        <Vazio
          titulo={filtro === 'canceladas' ? 'Nenhuma venda cancelada' : 'Nenhuma venda espelhada'}
          texto={
            filtro === 'canceladas'
              ? 'Nada foi cancelado neste dia.'
              : 'Não há vendas neste dia, ou o espelho ainda não subiu. O caixa da loja segue vendendo normalmente.'
          }
        />
      ) : null}

      {dia !== null && lista.length > 0 ? (
        <CartaoBranco semRecheio>
          {lista.map((v, i) => (
            <LinhaDaVenda
              key={v.id}
              venda={v}
              ultima={i === lista.length - 1}
              aberta={aberta === v.id}
              aoTocar={() => setAberta(aberta === v.id ? null : v.id)}
            />
          ))}
        </CartaoBranco>
      ) : null}
    </ScrollView>
  );
}

function LinhaDaVenda({
  venda: v,
  ultima,
  aberta,
  aoTocar,
}: {
  venda: VendaDoEspelho;
  ultima: boolean;
  aberta: boolean;
  aoTocar: () => void;
}) {
  const principal = itemPrincipal(v);
  const unidades = unidadesDaVenda(v);
  const forma = v.pagamentos.length > 0 ? v.pagamentos.map((p) => nomeDaForma(p.forma)).join(' + ') : null;
  const apoio = [
    principal,
    horaDoInstante(v.quando),
    `${unidades} ${unidades === 1 ? 'item' : 'itens'}`,
    v.cancelada ? null : forma,
  ]
    .filter(Boolean)
    .join(' · ');
  const titulo = `Venda #${numeroDaVenda(v.id)} · ${localDaVenda(v)}`;
  return (
    <LinhaDaLista
      ultima={ultima}
      aoTocar={aoTocar}
      rotulo={`${titulo}, ${v.cancelada ? 'cancelada' : formatarReais(v.valorTotal)}`}
    >
      <View style={estilos.linha}>
        <AvatarDeProduto nome={principal ?? 'Venda'} tamanho={44} />
        <View style={estilos.meio}>
          <Text style={textos.nome} numberOfLines={1}>
            {titulo}
          </Text>
          <Text style={textos.fraquissimo} numberOfLines={1}>
            {apoio}
          </Text>
        </View>
        <View style={estilos.direita}>
          <Text style={[textos.valor, v.cancelada && estilos.riscado]}>{formatarReais(v.valorTotal)}</Text>
          {v.cancelada ? <Text style={estilos.cancelada}>Cancelada</Text> : null}
        </View>
      </View>
      {aberta ? <Detalhe venda={v} /> : null}
    </LinhaDaLista>
  );
}

function Detalhe({ venda: v }: { venda: VendaDoEspelho }) {
  return (
    <View style={estilos.detalhe}>
      {v.atendente || v.operador ? (
        <Text style={textos.fraco}>
          {v.atendente ? `Atendente: ${v.atendente}` : ''}
          {v.atendente && v.operador ? ' · ' : ''}
          {v.operador ? `Caixa: ${v.operador}` : ''}
        </Text>
      ) : null}
      {v.cancelada ? <Text style={textos.aviso}>Motivo: {v.motivoCancelamento ?? 'não informado'}</Text> : null}

      <Text style={estilos.subtitulo}>Itens</Text>
      {v.itens.length === 0 ? <Text style={textos.fraco}>Sem itens registrados.</Text> : null}
      {v.itens.map((i, n) => (
        <View key={`${n}-${i.produto}`} style={estilos.itemLinha}>
          <View style={estilos.meio}>
            <Text style={[estilos.itemNome, i.cancelado && estilos.riscado]}>
              {i.quantidade}× {i.produto}
            </Text>
            {i.observacao ? <Text style={textos.fraco}>“{i.observacao}”</Text> : null}
            {i.cancelado ? <Text style={textos.aviso}>Item cancelado: {i.motivoCancelamento ?? 'sem motivo'}</Text> : null}
          </View>
          <Text style={[estilos.itemNome, i.cancelado && estilos.riscado]}>{formatarReais(i.total)}</Text>
        </View>
      ))}

      {v.valorDesconto !== null && !/^0+(\.0+)?$/.test(v.valorDesconto) ? (
        <View style={estilos.itemLinha}>
          <Text style={textos.fraco}>Desconto</Text>
          <Text style={textos.fraco}>− {formatarReais(v.valorDesconto)}</Text>
        </View>
      ) : null}

      {v.pagamentos.length > 0 ? (
        <>
          <Text style={estilos.subtitulo}>Pagamentos</Text>
          {v.pagamentos.map((p, n) => (
            <View key={`${n}-${p.forma}`} style={estilos.itemLinha}>
              <Text style={estilos.itemNome}>
                {nomeDaForma(p.forma)}
                {p.funcionarioConsumo ? ` · ${p.funcionarioConsumo}` : ''}
              </Text>
              <Text style={estilos.itemNome}>{formatarReais(p.valor)}</Text>
            </View>
          ))}
        </>
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 16 },
  diaEscolhido: { color: cores.texto, fontSize: 16, fontWeight: '700' },
  filtros: { flexDirection: 'row', gap: 8 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  meio: { flex: 1, gap: 2 },
  direita: { alignItems: 'flex-end', gap: 2 },
  riscado: { color: cores.textoFraco, textDecorationLine: 'line-through' },
  cancelada: { color: cores.perigo, fontSize: 11, fontWeight: '600' },
  detalhe: { marginTop: 12, paddingTop: 12, gap: 6, borderTopWidth: 1, borderTopColor: cores.borda },
  subtitulo: { color: cores.texto, fontSize: 13, fontWeight: '700', marginTop: 4 },
  itemLinha: { flexDirection: 'row', justifyContent: 'space-between', gap: 10 },
  itemNome: { color: cores.texto, fontSize: 14 },
});

/**
 * A aba Produtos: o ranking do período escolhido, do mais vendido ao menos vendido. Cada linha
 * traz o nome, a quantidade, uma barra e a fatia (%) que o item representa nas vendas do período.
 *
 * O período é um Dia, uma Semana (segunda a domingo) ou um Mês, navegando para trás. Desde a
 * Fase D (2026-11-22) cada escolha lê UM documento do PDV (`dia-…`, `semana-…`, `mes-…`) e a
 * posição, a barra e a fatia vêm prontas dele (`pos_quantidade`, `barra_quantidade`,
 * `participacao_pct`, em `Decimal`): o app não soma dias nem divide dinheiro.
 *
 * A leitura de classes (estrela, rever…), as categorias e o ranking por lucro
 * ficam na aba Desempenho, que é onde o dono decide o que fazer com cada item.
 */

import { useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { formatarReais } from '../dono/metricas';
import { Selecao, diasAteHoje, idDoDocumento, mesDeHoje } from '../dono/periodos';
import { mostrarPorcentagem, ordenarPor } from '../dono/produtos';
import { cores } from '../dono/tema';
import { EscolhaDePeriodo } from './EscolhaDePeriodo';
import { AvatarDeProduto, Barra, Carregando, CartaoBranco, ErroDeLeitura, LinhaDaLista, SemDadosNoPeriodo, TituloDaTela, Vazio, textos } from './PecasDoDono';
import { CarregarDias, useDiasDoMes } from './useDiasDoMes';
import { CarregarMetrica, useMetricaDoPeriodo } from './useMetricaDoPeriodo';

const TAMANHO_DA_LISTA = 15;

type Props = {
  /** Os documentos `dia-*` do mês: só acendem o ponto dos dias com venda na fita do modo Dia. */
  carregarDias: CarregarDias | null;
  /** Um documento de `metricas` pelo id (`dia-…`, `semana-…`, `mes-…`). */
  carregarMetrica: CarregarMetrica | null;
  hoje: Date;
};

export function ProdutosTela({ carregarDias, carregarMetrica, hoje }: Props) {
  const [mes, setMes] = useState(() => mesDeHoje(hoje));
  const [selecao, setSelecao] = useState<Selecao>({ tipo: 'mes' });
  const [verTodos, setVerTodos] = useState(false);
  const doMes = useDiasDoMes(selecao.tipo === 'dia' ? carregarDias : null, mes, hoje);
  const periodo = useMetricaDoPeriodo(carregarMetrica, idDoDocumento(selecao, mes));

  const mudarMes = (novo: string) => {
    setMes(novo);
    setVerTodos(false);
    // O dia pertence ao mês antigo: volta para o último dia do novo.
    setSelecao((s) => {
      if (s.tipo !== 'dia') return s;
      const dias = diasAteHoje(novo, hoje);
      return { tipo: 'dia', dia: dias[dias.length - 1] ?? `${novo}-01` };
    });
  };

  const comDados = useMemo(
    () => new Set(doMes.nome === 'pronto' ? Object.entries(doMes.docs).filter(([, v]) => v !== null).map(([k]) => k) : []),
    [doMes],
  );
  const doc = periodo.nome === 'pronto' ? periodo.doc : null;
  // Ordena pela POSIÇÃO inteira que o PDV mandou (`pos_quantidade`), nunca por dinheiro.
  const produtos = doc ? ordenarPor(doc.produtos, 'quantidade') : [];
  const lista = verTodos ? produtos : produtos.slice(0, TAMANHO_DA_LISTA);

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <TituloDaTela titulo="Produtos" apoio="O que mais vende, do primeiro ao último" />
      <EscolhaDePeriodo
        modos={['dia', 'semana', 'mes']}
        mes={mes}
        aoMudarMes={mudarMes}
        selecao={selecao}
        aoSelecionar={(s) => {
          setSelecao(s);
          setVerTodos(false);
        }}
        hoje={hoje}
        diasComDados={comDados}
      />
      {periodo.nome === 'carregando' ? <Carregando /> : null}
      {periodo.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler os produtos" mensagem={periodo.mensagem} /> : null}
      {periodo.nome === 'pronto' && doc === null ? <SemDadosNoPeriodo /> : null}
      {doc !== null && produtos.length === 0 ? (
        <Vazio titulo="Nenhum produto vendido" texto="Não há itens vendidos no período escolhido." />
      ) : null}
      {lista.length > 0 ? (
        <CartaoBranco semRecheio>
          {lista.map((p, i) => (
            <LinhaDaLista key={p.produto} ultima={i === lista.length - 1 && (verTodos || produtos.length <= TAMANHO_DA_LISTA)}>
              <View style={estilos.linha} accessible accessibilityLabel={`${i + 1}º ${p.produto}, ${p.quantidade} unidades, ${mostrarPorcentagem(p.participacaoPct)} das vendas`}>
                <Text style={estilos.posicao}>{i + 1}</Text>
                <AvatarDeProduto nome={p.produto} tamanho={40} />
                <View style={estilos.meio}>
                  <View style={estilos.topo}>
                    <Text style={[textos.nome, estilos.flex]} numberOfLines={1}>
                      {p.produto}
                    </Text>
                    <Text style={textos.valor}>{p.quantidade} un</Text>
                  </View>
                  <View style={estilos.barraLinha}>
                    <View style={estilos.flex}>
                      <Barra largura={p.barraQuantidade} altura={6} />
                    </View>
                    <Text style={estilos.pct}>{mostrarPorcentagem(p.participacaoPct)}</Text>
                  </View>
                  <Text style={textos.fraquissimo}>{formatarReais(p.faturamento)}</Text>
                </View>
              </View>
            </LinhaDaLista>
          ))}
          {!verTodos && produtos.length > TAMANHO_DA_LISTA ? (
            <LinhaDaLista ultima aoTocar={() => setVerTodos(true)} rotulo="Ver todos os produtos">
              <Text style={estilos.verTodos}>{`Ver todos (${produtos.length})`}</Text>
            </LinhaDaLista>
          ) : null}
        </CartaoBranco>
      ) : null}
      {doc !== null && produtos.length > 0 ? (
        <Text style={textos.fraco}>
          {`${doc.diasComVenda !== null ? `${doc.diasComVenda} ${doc.diasComVenda === 1 ? 'dia' : 'dias'} com venda · ` : ''}a % é a fatia de cada item no faturamento dos itens do período.`}
        </Text>
      ) : null}
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 16 },
  flex: { flex: 1 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  posicao: { width: 20, color: cores.textoFraco, fontSize: 13, fontWeight: '700', textAlign: 'center' },
  meio: { flex: 1, gap: 4 },
  topo: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  barraLinha: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  pct: { width: 52, textAlign: 'right', color: cores.texto, fontSize: 13, fontWeight: '700' },
  verTodos: { color: cores.texto, fontSize: 14, fontWeight: '600', textAlign: 'center' },
});

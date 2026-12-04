/**
 * O Dashboard do dono (redesign 2026-11-22):
 *
 *  1. **Cabeçalho da loja**: emblema SVG roxo/dourado, nome da loja publicado
 *     pelo PDV, linha "Última atualização" e sino de alertas (leva a Contexto e Insights).
 *  2. **Vendas do mês**: valor em destaque, acompanhamento do realizado contra a
 *     projeção mensal calculada pelo PDV com barra de progresso laranja e os
 *     três meses anteriores em pílulas compactas (Out / Set / Ago).
 *  3. **Análise do período** (Hoje / Ontem / Semana / Mês): seletor segmentado
 *     lavanda, grade 2×2 de cartões brancos elevados (Pedidos, Faturamento,
 *     Lucro estimado, Ticket Médio) e faixa compacta de cancelamentos.
 *  4. **Contexto e Insights**: cartão âmbar quente que traduz os sinais reais
 *     do PDV (projeção mensal, métricas que pioraram com dica, pontos fortes).
 *  5. **Vendas (7 dias)**, **Mais vendidos**, **Serviço** e **Atalhos** logo abaixo.
 *
 * Só exibe. Comparação, variação, altura do gráfico, projeção, perda por
 * cancelamento e taxa vêm prontas do PDV; o app não soma, não compara e não
 * converte dinheiro. Dia sem documento diz "sem dados", nunca "R$ 0,00".
 */

import { ComponentRef, useRef, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { dicaDaMetrica, leituraDoConsultor, rotuloDaMetrica, rotuloDoAnterior } from '../dono/consultor';
import { rotuloDoMes } from '../dono/periodos';
import { dataCurta, instanteCurto, mesCurto, variacaoEmTexto } from '../dono/formato';
import { FERRAMENTAS, IdDaFerramenta } from '../dono/menu';
import {
  ComparativoDoMes,
  EstadoDasMetricas,
  MetricaDoConsultor,
  MetricasDoDia,
  NomeDaSerie,
  PainelDosDias,
  Periodo,
  formatarReais,
  formatarReaisCompacto,
  metricasDoPeriodo,
  mostrarMetrica,
} from '../dono/metricas';
import { ResumoDoEspelho } from '../dono/nuvem';
import { ordenarPor } from '../dono/produtos';
import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { GraficoDeLinha } from './GraficoDeLinha';
import { Icone } from './Icone';
import {
  AvatarDeProduto,
  CabecalhoDaLoja,
  Carregando,
  CartaoBranco,
  ErroDeLeitura,
  LinhaDaLista,
  Medalhao,
  Secao,
  SeloVariacao,
  TopoDoCartao,
  VerMais,
  sombraSuave,
  textos,
} from './PecasDoDono';
import { SeletorDePeriodo } from './SeletorDePeriodo';

/** O estado da leitura do espelho (contagens e última venda). */
export type EstadoDoInicio =
  | { nome: 'carregando' }
  | { nome: 'erro'; mensagem: string }
  | { nome: 'pronto'; restauranteId: string; resumo: ResumoDoEspelho };

type Props = {
  estado: EstadoDoInicio;
  metricas: EstadoDasMetricas;
  aoRecarregar: () => void;
  aoAbrir: (id: IdDaFerramenta) => void;
};

const TITULO_DO_PERIODO: Record<Periodo, string> = {
  hoje: 'Análise de Hoje',
  ontem: 'Análise de Ontem',
  semana: 'Análise da Semana',
  mes: 'Análise do Mês',
};

export function VisaoGeralTela({ estado, metricas, aoRecarregar, aoAbrir }: Props) {
  const [periodo, setPeriodo] = useState<Periodo>('hoje');
  const rolagemRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const insightsY = useRef<number>(0);

  const carregando = estado.nome === 'carregando' || metricas.nome === 'carregando';
  const pronto = metricas.nome === 'pronto' ? metricas : null;
  const atual = pronto ? metricasDoPeriodo(pronto, periodo).metricas : null;
  const ultima = instanteCurto(pronto?.dias[0]?.metricas?.geradoEm ?? pronto?.painel?.geradoEm ?? null);
  const textoAtualizacao = ultima
    ? `Última atualização: ${ultima}`
    : carregando
      ? 'Atualizando…'
      : 'Ainda sem atualização da loja';

  const leitura = atual?.consultor ? leituraDoConsultor(atual.consultor) : null;
  const temAlertas =
    (leitura?.podeMelhorar.length ?? 0) > 0 ||
    (atual?.itensSemCusto ?? 0) > 0 ||
    (atual?.caixa.comDiferenca ?? 0) > 0;

  /** O sino só existe quando o bloco Contexto e Insights está na tela: é para lá que ele rola. */
  const temInsights = Boolean(atual?.consultor || pronto?.comparativo);

  const irParaInsights = () => {
    rolagemRef.current?.scrollTo({ y: Math.max(0, insightsY.current - 12), animated: true });
  };

  return (
    <ScrollView
      ref={rolagemRef}
      contentContainerStyle={estilos.rolagem}
      refreshControl={<RefreshControl refreshing={carregando} onRefresh={aoRecarregar} tintColor={cores.acento} />}
    >
      <CabecalhoDaLoja atualizacao={textoAtualizacao} temAlertas={temAlertas} aoTocarSino={temInsights ? irParaInsights : undefined} />

      {estado.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler a loja" mensagem={estado.mensagem} /> : null}
      {metricas.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler o resumo" mensagem={metricas.mensagem} /> : null}

      {pronto?.comparativo ? <ResumoMensal c={pronto.comparativo} /> : null}

      <Secao
        titulo={TITULO_DO_PERIODO[periodo]}
        direita={
          <Toque
            accessibilityRole="button"
            accessibilityLabel="Atualizar"
            onPress={aoRecarregar}
            hitSlop={8}
            style={estilos.botaoRedondo}
          >
            <Icone nome="atualizar" cor={cores.textoFraco} tamanho={16} />
          </Toque>
        }
      >
        <SeletorDePeriodo periodo={periodo} aoEscolher={setPeriodo} />
        {metricas.nome === 'carregando' ? <Carregando texto="Carregando o resumo…" /> : null}
        {pronto && atual ? <Performance m={atual} periodo={periodo} /> : null}
        {pronto && !atual ? (
          <CartaoBranco>
            <Text style={textos.fraco}>
              Sem dados neste período. Pode não ter havido venda, ou o espelho ainda não subiu. O caixa da
              loja segue vendendo normalmente.
            </Text>
          </CartaoBranco>
        ) : null}
      </Secao>

      {temInsights ? (
        <View onLayout={(e) => { insightsY.current = e.nativeEvent.layout.y; }}>
          <ContextoEInsights m={atual} comparativo={pronto?.comparativo ?? null} />
        </View>
      ) : null}

      {pronto ? <IntervaloDoGrafico painel={pronto.painel} /> : null}
      {pronto ? <Grafico painel={pronto.painel} aoVerMais={() => aoAbrir('vendas')} /> : null}

      {atual && atual.produtos.length > 0 ? (
        <Secao titulo="Mais vendidos" aoVerMais={() => aoAbrir('produtos')}>
          <MaisVendidos m={atual} />
        </Secao>
      ) : null}

      <Servico estado={estado} m={atual} aoVerMais={() => aoAbrir('caixa')} />

      <Secao titulo="Ferramentas">
        <CartaoBranco semRecheio>
          {FERRAMENTAS.filter((f) => f.id !== 'inicio').map((f, i, todas) => (
            <LinhaDaLista key={f.id} ultima={i === todas.length - 1} aoTocar={() => aoAbrir(f.id)} rotulo={f.rotulo}>
              <View style={estilos.ferramenta}>
                <Medalhao tamanho={38} corFundo={cores.superficie2}>
                  <Icone nome={f.icone} cor={cores.destaque} tamanho={19} />
                </Medalhao>
                <View style={estilos.flex}>
                  <Text style={textos.nome}>{f.rotulo}</Text>
                  <Text style={textos.fraco}>{f.descricao}</Text>
                </View>
                <Icone nome="seta" cor={cores.textoFraquissimo} tamanho={18} />
              </View>
            </LinhaDaLista>
          ))}
        </CartaoBranco>
      </Secao>
    </ScrollView>
  );
}

// ---------------------------------------------------------------------------
// Hero mensal: Vendas do mês + barra de projeção + chips Out / Set / Ago
// ---------------------------------------------------------------------------

/** R$ compacto: a partir de dez mil vira "R$ 30,1 mil" — só texto, sem conta (`formatarReaisCompacto`). */
function reaisDoCard(valor: string | number | null): string {
  return formatarReaisCompacto(valor === null ? null : String(valor));
}

function ResumoMensal({ c }: { c: ComparativoDoMes }) {
  const [ano, mesNumero] = c.mes.split('-').map(Number);
  const diasDoMes = c.diasDoMes ?? new Date(ano, mesNumero, 0).getDate();
  // O "X% do mês" vem pronto do PDV (Fase D); documento antigo sem ele não mostra porcentagem.
  const pctMes = c.andamentoPct;
  const doMes = pctMes !== null ? ` (${pctMes}% do mês)` : '';
  const nomeDoMes = rotuloDoMes(c.mes).split(' ')[0];

  const vendas = c.metricas.find((m) => m.id === 'faturamento');
  const projecao = c.metricas.find((m) => m.id === 'projecao');
  const anteriores = vendas?.anteriores ?? [];

  return (
    <View style={estilos.heroMes}>
      <Text style={estilos.heroRotulo} accessibilityRole="header">
        {`Vendas (${nomeDoMes})`}
      </Text>
      <Text style={estilos.heroValor} numberOfLines={1} adjustsFontSizeToFit>
        {reaisDoCard(vendas?.atual ?? null)}
      </Text>

      <Text style={estilos.heroMeta}>
        {vendas?.atual !== null && vendas?.atual !== undefined && projecao?.atual !== null && projecao?.atual !== undefined ? (
          <>
            <Text style={estilos.heroMetaForte}>{reaisDoCard(vendas.atual)}</Text>
            {' alcançados de '}
            <Text style={estilos.heroMetaForte}>{reaisDoCard(projecao.atual)}</Text>
            {` projetados${doMes}`}
          </>
        ) : (
          `Dia ${c.ateDia} de ${diasDoMes}${doMes}`
        )}
      </Text>

      <View
        style={estilos.heroBarraTrilho}
        accessible
        accessibilityLabel={`${nomeDoMes}, dia ${c.ateDia} de ${diasDoMes}${pctMes !== null ? `, ${pctMes}% do mês` : ''}`}
      >
        <View style={[estilos.heroBarraPreenchimento, { width: `${pctMes ?? 0}%` }]} />
      </View>

      {anteriores.length > 0 ? (
        <View style={estilos.chipsMeses}>
          {anteriores.map((a) => {
            const v = variacaoEmTexto(a.variacaoPct);
            const cor = a.situacao === 'MELHOROU' ? cores.sucesso : a.situacao === 'PIOROU' ? cores.perigo : cores.textoFraco;
            return (
              <View key={a.mes} style={estilos.chipMes}>
                <Text style={estilos.chipMesNome}>{mesCurto(a.mes)}</Text>
                <Text style={[estilos.chipMesPct, { color: cor }]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8}>
                  {v ? `${v.sinal} ${v.numero}%` : '—'}
                </Text>
              </View>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

// ---------------------------------------------------------------------------
// Performance — Grade 2×2 elevada + faixa de cancelamentos
// ---------------------------------------------------------------------------

function Performance({ m, periodo }: { m: MetricasDoDia; periodo: Periodo }) {
  const a = m.anterior;
  const rotulo = rotuloDoAnterior(periodo, a?.inicio ?? null);
  const variacao = (id: string) => m.consultor?.metricas.find((x) => x.id === id) ?? null;

  // Para contagem inteira de pedidos (não dinheiro), calcula diferença direta para o selo "+4 vs. ..."
  const diffPedidos = a ? m.vendasFechadas - a.vendasFechadas : null;
  const seloPedidos: { texto: string; tom: 'sucesso' | 'perigo' | 'neutro' } | null =
    diffPedidos !== null && variacao('vendas')?.situacao !== 'EM_ANDAMENTO'
      ? {
          texto: `${diffPedidos > 0 ? `+${diffPedidos}` : String(diffPedidos)} vs. ${rotulo.toLowerCase()}`,
          tom: diffPedidos > 0 ? 'sucesso' : diffPedidos < 0 ? 'perigo' : 'neutro',
        }
      : null;

  return (
    <View style={estilos.grade}>
      <Kpi
        rotulo="Pedidos"
        valor={String(m.vendasFechadas)}
        selo={seloPedidos}
        variacao={seloPedidos ? null : variacao('vendas')}
        antes={a ? `${rotulo} ${a.vendasFechadas}` : null}
      />
      <Kpi
        rotulo="Faturamento"
        valor={formatarReais(m.faturamento)}
        variacao={variacao('faturamento')}
        antes={a && a.faturamento !== null ? `${rotulo} ${formatarReais(a.faturamento)}` : null}
        rotuloAnterior={rotulo}
      />
      <Kpi
        rotulo="Lucro estimado"
        valor={formatarReais(m.lucroItens)}
        variacao={variacao('lucro')}
        antes={a && a.lucroItens !== null ? `${rotulo} ${formatarReais(a.lucroItens)}` : null}
        rotuloAnterior={rotulo}
      />
      <Kpi
        rotulo="Ticket Médio"
        valor={formatarReais(m.ticketMedio)}
        variacao={variacao('ticket_medio')}
        antes={a && a.ticketMedio !== null ? `${rotulo} ${formatarReais(a.ticketMedio)}` : null}
        rotuloAnterior={rotulo}
      />
      <Kpi
        rotulo="Pedidos cancelados"
        valor={String(m.vendasCanceladas)}
        variacao={null}
        antes={a ? `${rotulo} ${a.vendasCanceladas}` : null}
        rosa
      />
      <Kpi
        rotulo="Perda por cancelamento"
        valor={formatarReais(m.valorCancelado)}
        variacao={null}
        antes={a?.valorCancelado ? `${rotulo} ${formatarReais(a.valorCancelado)}` : null}
        rosa
      />
      {m.itensSemCusto > 0 ? (
        <View style={estilos.avisoSemCusto}>
          <Icone nome="alerta" cor={cores.aviso} tamanho={15} />
          <Text style={[textos.aviso, estilos.flex]}>
            O lucro não conta {m.itensSemCusto} {m.itensSemCusto === 1 ? 'item' : 'itens'} sem custo cadastrado.
          </Text>
        </View>
      ) : null}
    </View>
  );
}

function Kpi({
  rotulo,
  valor,
  selo,
  variacao,
  antes,
  rotuloAnterior,
  rosa = false,
}: {
  rotulo: string;
  valor: string;
  selo?: { texto: string; tom: 'sucesso' | 'perigo' | 'neutro' } | null;
  variacao: MetricaDoConsultor | null;
  antes: string | null;
  rotuloAnterior?: string;
  rosa?: boolean;
}) {
  const temVariacaoValida =
    variacao !== null &&
    variacao.variacaoPct !== null &&
    variacao.situacao !== 'EM_ANDAMENTO' &&
    variacao.situacao !== 'SEM_BASE';

  const varFormatada = temVariacaoValida ? variacaoEmTexto(variacao.variacaoPct) : null;
  const tomVariacao: 'sucesso' | 'perigo' | 'neutro' =
    variacao?.situacao === 'MELHOROU' ? 'sucesso' : variacao?.situacao === 'PIOROU' ? 'perigo' : 'neutro';

  return (
    <View
      style={[estilos.kpi, sombraSuave, rosa && estilos.kpiRosa]}
      accessible
      accessibilityLabel={`${rotulo}: ${valor}`}
    >
      <Text style={[estilos.kpiRotulo, rosa && estilos.kpiRotuloRosa]} numberOfLines={2}>
        {rotulo}
      </Text>
      <Text style={[estilos.kpiValor, rosa && estilos.kpiValorRosa]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7}>
        {valor}
      </Text>
      {selo ? (
        <SeloVariacao texto={selo.texto} tom={selo.tom} />
      ) : varFormatada ? (
        <SeloVariacao
          texto={`${varFormatada.sinal} ${varFormatada.numero}%${rotuloAnterior ? ` vs. ${rotuloAnterior.toLowerCase()}` : ''}`}
          tom={tomVariacao}
        />
      ) : antes ? (
        <Text style={estilos.kpiAntes} numberOfLines={1}>
          {antes}
        </Text>
      ) : (
        <Text style={estilos.kpiAntes} numberOfLines={1}>
          Sem período anterior
        </Text>
      )}
    </View>
  );
}

// ---------------------------------------------------------------------------
// Contexto e Insights (Cartão âmbar quente com dados reais do PDV)
// ---------------------------------------------------------------------------

function ContextoEInsights({ m, comparativo }: { m: MetricasDoDia | null; comparativo: ComparativoDoMes | null }) {
  const leitura = m?.consultor ? leituraDoConsultor(m.consultor) : null;
  const projecao = comparativo?.metricas.find((x) => x.id === 'projecao');
  const vendas = comparativo?.metricas.find((x) => x.id === 'faturamento');
  const diasDoMes = comparativo
    ? new Date(Number(comparativo.mes.split('-')[0]), Number(comparativo.mes.split('-')[1]), 0).getDate()
    : 0;

  return (
    <Secao titulo="Contexto e Insights">
      <View style={estilos.cartaoInsights}>
        {comparativo && projecao?.atual !== null && projecao?.atual !== undefined ? (
          <View style={estilos.insightLinha}>
            <View style={estilos.insightIcone}>
              <Icone nome="alerta" cor={cores.acento} tamanho={18} espessura={2} />
            </View>
            <Text style={estilos.insightTexto}>
              <Text style={estilos.insightForte}>Projeção Mensal: </Text>
              {`Com ${reaisDoCard(vendas?.atual ?? null)} vendidos até o dia ${comparativo.ateDia}/${diasDoMes}, o ritmo atual`}
              {projecao.porDia != null ? ` (${formatarReais(String(projecao.porDia))}/dia)` : ''}
              {` projeta fechar o mês em ${reaisDoCard(projecao.atual)}.`}
            </Text>
          </View>
        ) : null}

        {leitura ? (
          <>
            {leitura.podeMelhorar.map((x) => (
              <View key={x.id} style={estilos.insightLinha}>
                <View style={estilos.insightIcone}>
                  <Icone nome="lampada" cor={cores.aviso} tamanho={18} espessura={2} />
                </View>
                <Text style={estilos.insightTexto}>
                  <Text style={estilos.insightForte}>{`${rotuloDaMetrica(x.id)}: `}</Text>
                  {`${mostrarMetrica(x)}. ${dicaDaMetrica(x.id)}`}
                </Text>
              </View>
            ))}

            {leitura.podeMelhorar.length === 0 && leitura.indoBem.length > 0 ? (
              <View style={estilos.insightLinha}>
                <View style={estilos.insightIcone}>
                  <Icone nome="conferido" cor={cores.sucesso} tamanho={18} espessura={2} />
                </View>
                <Text style={estilos.insightTexto}>
                  <Text style={[estilos.insightForte, { color: cores.sucesso }]}>{`${leitura.titulo} `}</Text>
                  {leitura.indoBem.map((x) => `${rotuloDaMetrica(x.id)} (${mostrarMetrica(x)})`).join(' · ')}
                </Text>
              </View>
            ) : null}

            {leitura.podeMelhorar.length === 0 && leitura.indoBem.length === 0 ? (
              <View style={estilos.insightLinha}>
                <View style={estilos.insightIcone}>
                  <Icone nome="lampada" cor={cores.aviso} tamanho={18} espessura={2} />
                </View>
                <Text style={estilos.insightTexto}>
                  <Text style={estilos.insightForte}>Consultor: </Text>
                  {leitura.titulo}
                  {leitura.aguardandoFechar
                    ? '. Faturamento, vendas e lucro só são comparados quando o período fecha.'
                    : '.'}
                </Text>
              </View>
            ) : null}
          </>
        ) : null}
      </View>
    </Secao>
  );
}

// ---------------------------------------------------------------------------
// Gráfico
// ---------------------------------------------------------------------------

function IntervaloDoGrafico({ painel }: { painel: PainelDosDias | null }) {
  const pontos = painel?.series.faturamento.pontos ?? [];
  if (pontos.length === 0) return null;
  const de = dataCurta(pontos[0].dia);
  const ate = dataCurta(pontos[pontos.length - 1].dia);
  return (
    <View style={[estilos.intervalo, sombraSuave]} accessible accessibilityLabel={`Gráfico de ${de} a ${ate}`}>
      <Text style={estilos.intervaloTexto}>{de}</Text>
      <Text style={estilos.intervaloTraco}>—</Text>
      <Text style={estilos.intervaloTexto}>{ate}</Text>
      <Icone nome="calendario" cor={cores.textoFraco} tamanho={18} />
    </View>
  );
}

const ABAS_DO_GRAFICO: { id: NomeDaSerie; rotulo: string }[] = [
  { id: 'faturamento', rotulo: 'Total de vendas' },
  { id: 'itens', rotulo: 'Itens' },
  { id: 'lucro', rotulo: 'Lucro' },
];

function Grafico({ painel, aoVerMais }: { painel: PainelDosDias | null; aoVerMais: () => void }) {
  const [serie, setSerie] = useState<NomeDaSerie>('faturamento');
  return (
    <CartaoBranco>
      <TopoDoCartao titulo="Vendas (7 dias)" direita={<VerMais aoTocar={aoVerMais} />} />
      {painel === null ? (
        <Text style={textos.fraco}>O gráfico aparece depois que a loja tiver vendas espelhadas.</Text>
      ) : (
        <>
          <View style={estilos.abasDoGrafico}>
            {ABAS_DO_GRAFICO.map((a) => {
              const ativa = a.id === serie;
              return (
                <Toque
                  key={a.id}
                  accessibilityRole="tab"
                  accessibilityState={{ selected: ativa }}
                  onPress={() => setSerie(a.id)}
                  style={[estilos.abaDoGrafico, ativa && estilos.abaDoGraficoAtiva]}
                >
                  <Text style={[estilos.abaDoGraficoTexto, ativa && estilos.abaDoGraficoTextoAtiva]}>{a.rotulo}</Text>
                </Toque>
              );
            })}
          </View>
          <GraficoDeLinha serie={painel.series[serie]} />
        </>
      )}
    </CartaoBranco>
  );
}

// ---------------------------------------------------------------------------
// Mais vendidos e Serviço
// ---------------------------------------------------------------------------

function MaisVendidos({ m }: { m: MetricasDoDia }) {
  const top = ordenarPor(m.produtos, 'faturamento').slice(0, 4);
  return (
    <View style={estilos.maisVendidos}>
      {top.map((p) => (
        <View
          key={p.produto}
          style={[estilos.produto, sombraSuave]}
          accessible
          accessibilityLabel={`${p.produto}, ${p.quantidade} unidades, ${formatarReais(p.faturamento)}`}
        >
          <AvatarDeProduto nome={p.produto} tamanho={52} forma="quadrado" />
          <Text style={estilos.produtoNome} numberOfLines={1}>
            {p.produto}
          </Text>
          <Text style={estilos.produtoApoio} numberOfLines={1}>
            {p.quantidade} un
          </Text>
          <Text style={estilos.produtoValor} numberOfLines={1}>
            {formatarReais(p.faturamento)}
          </Text>
        </View>
      ))}
    </View>
  );
}

function Servico({ estado, m, aoVerMais }: { estado: EstadoDoInicio; m: MetricasDoDia | null; aoVerMais: () => void }) {
  const taxa = m?.consultor?.metricas.find((x) => x.id === 'cancelamentos') ?? null;
  const resumo = estado.nome === 'pronto' ? estado.resumo : null;
  const ultima = resumo?.ultimaVenda;
  return (
    <CartaoBranco>
      <TopoDoCartao titulo="Serviço" direita={<VerMais aoTocar={aoVerMais} />} />
      <View style={estilos.servicoGrade}>
        <Bloco rotulo="Taxa de cancelamento" valor={taxa && taxa.atual !== null ? mostrarMetrica(taxa) : '—'} />
        <Bloco rotulo="Vendas sincronizadas" valor={resumo ? String(resumo.vendas) : '—'} />
        <Bloco rotulo="Turnos / movimentos" valor={resumo ? `${resumo.turnos} / ${resumo.movimentos}` : '—'} />
      </View>
      {ultima ? (
        <Text style={textos.fraco}>
          Última venda recebida: {formatarReais(ultima.valorTotal)}
          {ultima.fechadaEm ? ` em ${instanteCurto(ultima.fechadaEm)}` : ''}
        </Text>
      ) : resumo ? (
        <Text style={textos.fraco}>Nenhuma venda espelhada ainda. O caixa envia quando a conta fecha e houver internet.</Text>
      ) : null}
    </CartaoBranco>
  );
}

function Bloco({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <View style={estilos.bloco} accessible accessibilityLabel={`${rotulo}: ${valor}`}>
      <Text style={estilos.blocoRotulo}>{rotulo}</Text>
      <Text style={estilos.blocoValor}>{valor}</Text>
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 20 },
  flex: { flex: 1 },
  botaoRedondo: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },

  heroMes: { gap: 8, paddingTop: 2 },
  heroRotulo: { color: cores.texto, fontSize: 18, fontWeight: '700', letterSpacing: -0.2 },
  heroValor: { color: cores.texto, fontSize: 44, fontWeight: '900', letterSpacing: -1.3, lineHeight: 50 },
  heroMeta: { color: cores.textoFraco, fontSize: 13.5, lineHeight: 19 },
  heroMetaForte: { color: cores.texto, fontWeight: '700' },
  heroBarraTrilho: {
    height: 9,
    borderRadius: 5,
    backgroundColor: cores.trilho,
    overflow: 'hidden',
    marginTop: 2,
  },
  heroBarraPreenchimento: {
    height: 9,
    borderRadius: 5,
    backgroundColor: cores.acento,
  },
  chipsMeses: { flexDirection: 'row', gap: 8, marginTop: 4 },
  chipMes: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    backgroundColor: cores.superficie2,
    borderRadius: 10,
    paddingVertical: 7,
    paddingHorizontal: 6,
  },
  chipMesNome: { color: cores.texto, fontSize: 13, fontWeight: '600' },
  chipMesPct: { fontSize: 12.5, fontWeight: '800', flexShrink: 1 },

  grade: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  kpi: {
    flexBasis: '46%',
    flexGrow: 1,
    backgroundColor: cores.superficie,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: cores.borda,
    padding: 15,
    gap: 8,
  },
  kpiRosa: { backgroundColor: cores.perigoSuave, borderColor: cores.perigoBorda },
  kpiRotulo: { color: cores.textoFraco, fontSize: 13.5, fontWeight: '500' },
  kpiRotuloRosa: { color: cores.perigo },
  kpiValor: { color: cores.texto, fontSize: 23, fontWeight: '900', letterSpacing: -0.5 },
  kpiValorRosa: { color: cores.perigo },
  kpiAntes: { color: cores.textoFraquissimo, fontSize: 12, fontWeight: '500' },
  avisoSemCusto: {
    flexBasis: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: cores.avisoSuave,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: cores.avisoBorda,
    paddingHorizontal: 12,
    paddingVertical: 9,
  },

  cartaoInsights: {
    backgroundColor: cores.avisoSuave,
    borderWidth: 1,
    borderColor: cores.avisoBorda,
    borderRadius: 18,
    padding: 16,
    gap: 12,
  },
  insightLinha: { flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  insightIcone: { paddingTop: 2 },
  insightTexto: { flex: 1, color: cores.texto, fontSize: 13.5, lineHeight: 20 },
  insightForte: { color: cores.texto, fontWeight: '800' },

  intervalo: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 14,
    paddingHorizontal: 16,
    minHeight: 44,
  },
  intervaloTexto: { color: cores.texto, fontSize: 14.5, fontWeight: '600' },
  intervaloTraco: { color: cores.textoFraquissimo },

  abasDoGrafico: { flexDirection: 'row', gap: 6 },
  abaDoGrafico: { paddingHorizontal: 12, minHeight: 34, borderRadius: 17, justifyContent: 'center' },
  abaDoGraficoAtiva: { backgroundColor: cores.lavanda },
  abaDoGraficoTexto: { color: cores.textoFraco, fontSize: 13.5, fontWeight: '600' },
  abaDoGraficoTextoAtiva: { color: cores.lavandaTexto, fontWeight: '700' },

  maisVendidos: { flexDirection: 'row', gap: 8 },
  produto: {
    flex: 1,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 16,
    padding: 9,
    gap: 3,
    alignItems: 'center',
  },
  produtoNome: { color: cores.texto, fontSize: 12, fontWeight: '700', marginTop: 4, textAlign: 'center' },
  produtoApoio: { color: cores.textoFraco, fontSize: 11 },
  produtoValor: { color: cores.destaque, fontSize: 11.5, fontWeight: '700' },

  servicoGrade: { gap: 8 },
  bloco: { backgroundColor: cores.superficie2, borderRadius: 14, padding: 12, gap: 3 },
  blocoRotulo: { color: cores.textoFraco, fontSize: 12, fontWeight: '600' },
  blocoValor: { color: cores.texto, fontSize: 22, fontWeight: '800' },

  ferramenta: { flexDirection: 'row', alignItems: 'center', gap: 12 },
});

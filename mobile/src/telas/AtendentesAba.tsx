/**
 * Funcionários → Atendentes: quem vendeu quanto no período escolhido (Dia, Semana ou Mês, com os
 * meses e semanas passados), incluindo o caixa, e o ritmo de cada atendente.
 *
 * Desde a Fase D (2026-11-22) o período é UM documento do PDV e as pessoas vêm prontas dele
 * (`pessoas.atendentes` / `pessoas.operadores`: valor, vendas, fatia e barra em `Decimal`).
 * A tendência — cada atendente contra ele mesmo, SUBINDO/ESTAVEL/CAINDO — vem de
 * `metricas/tendencias` (`nuvem/tendencias.py`); aqui só se escolhem as palavras
 * (`leituraDaTendencia`). O app não compara nem calcula.
 */

import { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { TendenciasDoPeriodo, formatarReais } from '../dono/metricas';
import { Selecao, idDoDocumento, mesDeHoje } from '../dono/periodos';
import { leituraDaTendencia } from '../dono/pessoas';
import { mostrarPorcentagem } from '../dono/produtos';
import { cores } from '../dono/tema';
import { EscolhaDePeriodo, seleciona } from './EscolhaDePeriodo';
import { Avatar, Barra, Carregando, CartaoBranco, ErroDeLeitura, LinhaDaLista, Secao, SemDadosNoPeriodo, Vazio, textos } from './PecasDoDono';
import { CarregarDias, useDiasDoMes } from './useDiasDoMes';
import { CarregarMetrica, useMetricaDoPeriodo } from './useMetricaDoPeriodo';

type PessoaDaLista = { nome: string; faturamento: string; vendas: number; participacaoPct: string | null; barra: number };

type Props = {
  carregarDias: CarregarDias | null;
  carregarMetrica: CarregarMetrica | null;
  /** O documento `metricas/tendencias`; `null` enquanto o PDV não publicou. */
  tendencias: TendenciasDoPeriodo | null;
  hoje: Date;
  versao: number;
};

export function AtendentesAba({ carregarDias, carregarMetrica, tendencias, hoje, versao }: Props) {
  const [mes, setMes] = useState(() => mesDeHoje(hoje));
  const [selecao, setSelecao] = useState<Selecao>({ tipo: 'mes' });
  const doMes = useDiasDoMes(selecao.tipo === 'dia' ? carregarDias : null, mes, hoje, versao);
  const periodo = useMetricaDoPeriodo(carregarMetrica, idDoDocumento(selecao, mes), versao);

  const comDados = useMemo(
    () => new Set(doMes.nome === 'pronto' ? Object.entries(doMes.docs).filter(([, v]) => v !== null).map(([k]) => k) : []),
    [doMes],
  );
  const mudarMes = (novo: string) => {
    setMes(novo);
    setSelecao((s) => (s.tipo === 'dia' ? seleciona('dia', novo, hoje) : s));
  };

  const doc = periodo.nome === 'pronto' ? periodo.doc : null;
  const atendentes: PessoaDaLista[] = (doc?.pessoas.atendentes ?? []).map((a) => ({ ...a, barra: a.barraFaturamento }));
  const caixas: PessoaDaLista[] = doc?.pessoas.operadores ?? [];

  return (
    <>
      <EscolhaDePeriodo
        modos={['dia', 'semana', 'mes']}
        mes={mes}
        aoMudarMes={mudarMes}
        selecao={selecao}
        aoSelecionar={setSelecao}
        hoje={hoje}
        diasComDados={comDados}
      />
      {periodo.nome === 'carregando' ? <Carregando /> : null}
      {periodo.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler as vendas" mensagem={periodo.mensagem} /> : null}
      {periodo.nome === 'pronto' && doc === null ? <SemDadosNoPeriodo /> : null}
      {doc !== null && atendentes.length === 0 && caixas.length === 0 ? (
        <Vazio titulo="Sem vendas no período" texto="Ninguém vendeu nos dias escolhidos." />
      ) : null}
      {atendentes.length > 0 ? (
        <Secao titulo="Atendentes">
          <Lista pessoas={atendentes} papel="Atendente" />
        </Secao>
      ) : null}
      {caixas.length > 0 ? (
        <Secao titulo="Caixa">
          <Lista pessoas={caixas} papel="Caixa" />
        </Secao>
      ) : null}
      {doc !== null && (atendentes.length > 0 || caixas.length > 0) ? (
        <Text style={textos.fraco}>{`Total vendido no período: ${formatarReais(doc.faturamento)}. A % é a fatia desse total (atendente e caixa são vistas separadas, e cada uma soma 100%).`}</Text>
      ) : null}

      <Secao titulo="Ritmo de cada atendente">
        <Tendencias tendencias={tendencias} />
      </Secao>
    </>
  );
}

function Lista({ pessoas, papel }: { pessoas: PessoaDaLista[]; papel: string }) {
  return (
    <CartaoBranco semRecheio>
      {pessoas.map((p, i) => (
        <LinhaDaLista key={`${papel}-${p.nome}`} ultima={i === pessoas.length - 1}>
          <View style={estilos.linha} accessible accessibilityLabel={`${p.nome}, ${formatarReais(p.faturamento)}, ${mostrarPorcentagem(p.participacaoPct)} do total`}>
            <Avatar nome={p.nome} tamanho={40} />
            <View style={estilos.meio}>
              <View style={estilos.topo}>
                <Text style={[textos.nome, estilos.flex]} numberOfLines={1}>
                  {p.nome}
                </Text>
                <Text style={textos.valor}>{formatarReais(p.faturamento)}</Text>
              </View>
              <View style={estilos.topo}>
                <View style={estilos.flex}>
                  <Barra largura={p.barra} altura={6} />
                </View>
                <Text style={estilos.pct}>{mostrarPorcentagem(p.participacaoPct)}</Text>
              </View>
              <Text style={textos.fraquissimo}>{`${p.vendas} ${p.vendas === 1 ? 'venda' : 'vendas'}`}</Text>
            </View>
          </View>
        </LinhaDaLista>
      ))}
    </CartaoBranco>
  );
}

/** Um selo por atendente com a direção e o texto, tudo como o PDV mandou (`leituraDaTendencia` só escreve). */
function Tendencias({ tendencias }: { tendencias: TendenciasDoPeriodo | null }) {
  if (tendencias === null || tendencias.pessoas.length === 0) {
    return (
      <CartaoBranco>
        <Text style={textos.fraco}>
          O PDV ainda não publicou a tendência dos atendentes. Ela aparece depois de algumas semanas de vendas com o atendente registrado.
        </Text>
      </CartaoBranco>
    );
  }
  return (
    <>
      <CartaoBranco semRecheio>
        {tendencias.pessoas.map((t, i) => {
          const leitura = leituraDaTendencia(t);
          const comBase = leitura.tom === 'comBase';
          return (
            <LinhaDaLista key={t.nome} ultima={i === tendencias.pessoas.length - 1}>
              <View style={estilos.linha}>
                <Avatar nome={t.nome} tamanho={40} />
                <View style={estilos.meio}>
                  <View style={estilos.topo}>
                    <Text style={[textos.nome, estilos.flex]} numberOfLines={1}>
                      {t.nome}
                    </Text>
                    <View style={[estilos.selo, comBase ? estilos.seloComBase : estilos.seloSemBase]}>
                      <Text style={[estilos.seloTexto, comBase ? estilos.seloTextoComBase : estilos.seloTextoSemBase]}>{leitura.titulo}</Text>
                    </View>
                  </View>
                  {leitura.frases.map((f) => (
                    <Text key={f} style={textos.fraquissimo}>
                      {f}
                    </Text>
                  ))}
                </View>
              </View>
            </LinhaDaLista>
          );
        })}
      </CartaoBranco>
      <Text style={textos.fraco}>
        {`Cada atendente contra ele mesmo, por dia trabalhado, até ${tendencias.ate ? `${tendencias.ate.slice(8, 10)}/${tendencias.ate.slice(5, 7)}` : 'ontem'}. Não depende do período escolhido acima.`}
      </Text>
    </>
  );
}

const estilos = StyleSheet.create({
  flex: { flex: 1 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  meio: { flex: 1, gap: 4 },
  topo: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  pct: { width: 52, textAlign: 'right', color: cores.texto, fontSize: 13, fontWeight: '700' },
  selo: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 },
  seloComBase: { backgroundColor: cores.lavandaFundo },
  seloSemBase: { backgroundColor: cores.superficie2 },
  seloTexto: { fontSize: 11.5, fontWeight: '700' },
  seloTextoComBase: { color: cores.destaque },
  seloTextoSemBase: { color: cores.textoFraco },
});

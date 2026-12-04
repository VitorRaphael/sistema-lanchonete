/**
 * A aba Desempenho: a análise da loja a partir dos dados do PDV.
 *
 * Tudo aqui vem PRONTO de `metricas/previsao` (Fase D, 2026-11-22 — "o PVD trata, o app
 * colhe"); a tela só escreve:
 *  1. Os campeões dos últimos 30 dias — o item que mais vende e o que mais dá lucro
 *     (nem sempre são o mesmo, e é aí que está a decisão).
 *  2. A previsão dos próximos 7 dias e do mês, pelo histórico de cada dia da semana
 *     e pelos feriados. Sempre com faixa: é estimativa.
 *  3. Os dias da semana do melhor para o pior.
 *  4. Lucro e margem dos 30 dias, e o aviso dos itens sem custo.
 *
 * Fora desta versão, de propósito: clima e eventos locais (precisam de fonte externa).
 */

import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { EstadoDasMetricas, formatarReais } from '../dono/metricas';
import { mostrarPorcentagem } from '../dono/produtos';
import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { Icone } from './Icone';
import { AvatarDeProduto, Barra, Carregando, CartaoBranco, ErroDeLeitura, Secao, TituloDaTela, Vazio, sombraSuave, textos } from './PecasDoDono';

/** `"1.35"` → `"1,35"`: texto, sem conta. */
const fator = (valor: string | null) => (valor === null ? '—' : valor.replace('.', ','));

export function DesempenhoTela({
  metricas,
  aoAbrirHorarios,
}: {
  metricas: EstadoDasMetricas;
  aoAbrirHorarios: () => void;
}) {
  const p = metricas.nome === 'pronto' ? (metricas.previsao ?? null) : null;
  const comHistorico = p !== null && p.modelo.diasDeHistorico > 0;
  const c = p?.ultimos30 ?? null;
  const maisVendido = c?.maisVendido ?? null;
  const maisLucro = c?.maisLucro ?? null;

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <TituloDaTela titulo="Desempenho" apoio="O que os seus números dizem" />
      {metricas.nome === 'carregando' ? <Carregando texto="Analisando o histórico…" /> : null}
      {metricas.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler o histórico" mensagem={metricas.mensagem} /> : null}
      {metricas.nome === 'pronto' && !comHistorico ? (
        <Vazio titulo="Ainda sem histórico" texto="Quando o PDV espelhar algumas semanas de vendas, a análise aparece aqui." />
      ) : null}

      {p !== null && comHistorico ? (
        <>
          <Secao titulo="Os campeões · últimos 30 dias">
            <View style={estilos.duplas}>
              <Campeao rotulo="Mais vendido" nome={maisVendido?.produto ?? null} detalhe={maisVendido ? `${maisVendido.quantidade} un · ${mostrarPorcentagem(maisVendido.participacaoPct)} das vendas` : ''} />
              <Campeao rotulo="Mais lucro" nome={maisLucro?.produto ?? null} detalhe={maisLucro?.lucro ? `${formatarReais(maisLucro.lucro)} de lucro` : ''} />
            </View>
            {maisVendido && maisLucro && maisVendido.produto !== maisLucro.produto ? (
              <Text style={textos.fraco}>
                {`O que mais vende (${maisVendido.produto}) não é o que mais rende (${maisLucro.produto}). Vale destacar o segundo no cardápio.`}
              </Text>
            ) : null}
            {c?.algumSemCusto ? (
              <Text style={textos.aviso}>Alguns itens estão sem custo cadastrado e ficam fora do ranking de lucro.</Text>
            ) : null}
          </Secao>

          <Secao titulo="Previsão da semana">
            <CartaoBranco semRecheio>
              {p.proximosDias.map((d, i) => (
                <View key={d.dia} style={[estilos.diaLinha, i === p.proximosDias.length - 1 && estilos.semBorda]} accessible accessibilityLabel={`${d.diaDaSemana} ${d.dia.slice(8)}: ${d.fechado ? 'loja costuma fechar' : d.previsto === null ? 'sem histórico' : formatarReais(d.previsto)}`}>
                  <View style={estilos.diaNome}>
                    <Text style={textos.nome}>{`${d.diaDaSemana.slice(0, 3)} ${d.dia.slice(8)}`}</Text>
                    {d.feriado ? <Text style={estilos.feriado}>{d.feriado}</Text> : null}
                  </View>
                  <View style={estilos.flex}>
                    {d.previsto !== null ? <Barra largura={d.barra} altura={8} /> : <Text style={textos.fraquissimo}>{d.fechado ? 'costuma fechar' : 'sem histórico'}</Text>}
                  </View>
                  <View style={estilos.diaValor}>
                    <Text style={textos.valor}>{d.previsto !== null ? formatarReais(d.previsto) : '—'}</Text>
                    {d.minimo !== null && d.maximo !== null ? <Text style={textos.fraquissimo}>{`${formatarReais(d.minimo)}–${formatarReais(d.maximo)}`}</Text> : null}
                  </View>
                </View>
              ))}
            </CartaoBranco>
          </Secao>

          {p.mes !== null ? (
            <Secao titulo="Previsão do mês">
              <CartaoBranco>
                <Text style={textos.fraco}>Deve fechar o mês em</Text>
                <Text style={estilos.grande}>{formatarReais(p.mes.previsto)}</Text>
                <Text style={textos.fraco}>{`Entre ${formatarReais(p.mes.minimo)} e ${formatarReais(p.mes.maximo)}`}</Text>
                <Text style={textos.fraco}>{`Já vendido: ${formatarReais(p.mes.realizado)} · faltam ${p.mes.diasRestantes} dias`}</Text>
              </CartaoBranco>
              <Text style={textos.fraco}>
                {`Feita com ${p.modelo.diasDeHistorico} dias de vendas, o dia da semana e os feriados${p.modelo.feriadosVistos > 0 ? ` (feriados pesam ×${fator(p.modelo.fatorDeFeriado)}, aprendido com ${p.modelo.feriadosVistos} no seu histórico)` : ` (ainda sem feriado no histórico: usando ×${fator(p.modelo.fatorDeFeriado)})`}. Não considera clima nem eventos.`}
              </Text>
            </Secao>
          ) : null}

          <Secao titulo="Seus melhores dias da semana">
            <CartaoBranco semRecheio>
              {p.rankingDaSemana.map((d, i) => (
                <View key={d.dia} style={[estilos.diaLinha, i === p.rankingDaSemana.length - 1 && estilos.semBorda]}>
                  <Text style={[textos.nome, estilos.semana]}>{d.dia.slice(0, 3)}</Text>
                  <View style={estilos.flex}>
                    <Barra largura={d.barra} altura={8} />
                  </View>
                  <Text style={textos.valor}>{formatarReais(d.media)}</Text>
                </View>
              ))}
            </CartaoBranco>
            {p.rankingDaSemana.length >= 2 && p.melhoresDiasPct !== null ? (
              <Text style={textos.fraco}>
                {`${p.rankingDaSemana[0].dia} e ${p.rankingDaSemana[1].dia} são os dias que mais rendem: ${mostrarPorcentagem(p.melhoresDiasPct)} das médias da semana.`}
              </Text>
            ) : null}
          </Secao>

          {c !== null ? (
            <Secao titulo="Lucro · últimos 30 dias">
              <CartaoBranco>
                <Text style={estilos.grande}>{formatarReais(c.lucro)}</Text>
                <Text style={textos.fraco}>
                  {`de ${formatarReais(c.faturamento)} vendidos · margem ${mostrarPorcentagem(c.margemPct)} (só itens com custo)`}
                </Text>
              </CartaoBranco>
            </Secao>
          ) : null}

          <Toque accessibilityRole="button" accessibilityLabel="Ver horários de pico" onPress={aoAbrirHorarios} style={[estilos.botaoHorarios, sombraSuave]}>
            <Icone nome="horarios" cor={cores.destaque} />
            <Text style={estilos.botaoTexto}>Ver horários de pico</Text>
            <Icone nome="seta" cor={cores.textoFraquissimo} tamanho={18} />
          </Toque>
        </>
      ) : null}
    </ScrollView>
  );
}

function Campeao({ rotulo, nome, detalhe }: { rotulo: string; nome: string | null; detalhe: string }) {
  return (
    <View style={[estilos.campeao, sombraSuave]} accessible accessibilityLabel={`${rotulo}: ${nome ?? 'sem dados'}`}>
      <Text style={textos.fraco}>{rotulo}</Text>
      {nome ? <AvatarDeProduto nome={nome} tamanho={44} forma="quadrado" /> : null}
      <Text style={textos.nome} numberOfLines={2}>
        {nome ?? '—'}
      </Text>
      <Text style={textos.fraquissimo}>{detalhe}</Text>
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 18 },
  flex: { flex: 1 },
  duplas: { flexDirection: 'row', gap: 10 },
  campeao: { flex: 1, backgroundColor: cores.superficie, borderRadius: 16, borderWidth: 1, borderColor: cores.borda, padding: 12, gap: 6 },
  diaLinha: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, paddingHorizontal: 14, borderBottomWidth: 1, borderBottomColor: cores.borda },
  semBorda: { borderBottomWidth: 0 },
  diaNome: { width: 70 },
  diaValor: { alignItems: 'flex-end', minWidth: 96 },
  semana: { width: 36 },
  feriado: { color: cores.aviso, fontSize: 11, fontWeight: '700' },
  grande: { color: cores.texto, fontSize: 30, fontWeight: '800' },
  botaoHorarios: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 52,
    paddingHorizontal: 16,
    backgroundColor: cores.superficie,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  botaoTexto: { flex: 1, color: cores.texto, fontSize: 15, fontWeight: '600' },
});

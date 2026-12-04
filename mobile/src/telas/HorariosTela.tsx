/**
 * A aba Horários: quando a loja enche?
 *
 * Consultor e visualizador. O PDV entrega cada hora (e cada dia da semana) já
 * classificada — pico, forte, fraca, sem venda — com a barra pronta; o app
 * desenha e escreve a leitura. Nada aqui compara dinheiro.
 *
 * Hoje e Ontem mostram só as horas; "dia da semana" só faz sentido com mais de
 * um dia, então aparece em Semana e Mês.
 */

import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { cores } from '../dono/tema';
import { capitalizar, horaEmTexto, leituraDosDias, leituraDosHorarios } from '../dono/horarios';
import {
  ClasseDaHora,
  ClasseDoDiaDaSemana,
  DiaDaSemana,
  EstadoDasMetricas,
  HoraDoMovimento,
  MetricasDoDia,
  Periodo,
  formatarReais,
  metricasDoPeriodo,
} from '../dono/metricas';
import { mostrarPorcentagem } from '../dono/produtos';
import { Cartao, Pilula } from '../ui';
import { SeletorDePeriodo } from './SeletorDePeriodo';

type Visao = 'horas' | 'dias';

const COR_DA_HORA: Record<ClasseDaHora, string> = {
  PICO: cores.acento,
  FORTE: cores.sucesso,
  NORMAL: cores.azul,
  FRACA: cores.perigo,
  SEM_VENDA: cores.trilho,
};

const SELO_DA_HORA: Partial<Record<ClasseDaHora, string>> = {
  PICO: 'Pico',
  FORTE: 'Forte',
  FRACA: 'Fraca',
  SEM_VENDA: 'Sem venda',
};

const COR_DO_DIA: Record<ClasseDoDiaDaSemana, string> = {
  MELHOR: cores.acento,
  NORMAL: cores.azul,
  FRACO: cores.perigo,
};

export function HorariosTela({ metricas }: { metricas: EstadoDasMetricas }) {
  const [periodo, setPeriodo] = useState<Periodo>('hoje');
  const [visao, setVisao] = useState<Visao>('horas');

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <Text style={estilos.titulo}>Horários</Text>
      <Text style={estilos.fraco}>Quando a loja enche?</Text>
      <SeletorDePeriodo periodo={periodo} aoEscolher={setPeriodo} />

      {metricas.nome === 'carregando' ? <Text style={estilos.fraco}>Carregando…</Text> : null}
      {metricas.nome === 'erro' ? (
        <Cartao tom="perigo">
          <Text style={estilos.erroTitulo}>Não deu para ler os horários</Text>
          <Text style={estilos.fraco}>{metricas.mensagem}</Text>
        </Cartao>
      ) : null}
      {metricas.nome === 'pronto' ? (
        <Conteudo
          m={metricasDoPeriodo(metricas, periodo).metricas}
          visao={visao}
          aoEscolherVisao={setVisao}
        />
      ) : null}
    </ScrollView>
  );
}

function Conteudo({
  m,
  visao,
  aoEscolherVisao,
}: {
  m: MetricasDoDia | null;
  visao: Visao;
  aoEscolherVisao: (v: Visao) => void;
}) {
  if (m === null) {
    return (
      <Cartao>
        <Text style={estilos.subtitulo}>Sem dados neste período</Text>
        <Text style={estilos.fraco}>
          Nenhum resumo foi espelhado ainda. Pode não ter havido venda, ou o espelho ainda não
          subiu. O caixa da loja segue vendendo normalmente.
        </Text>
      </Cartao>
    );
  }
  if (m.horarios.length === 0) {
    return (
      <Cartao>
        <Text style={estilos.subtitulo}>Nenhuma venda neste período</Text>
        <Text style={estilos.fraco}>Os horários aparecem quando houver vendas fechadas.</Text>
      </Cartao>
    );
  }

  const temDias = m.diasDaSemana.length > 0;
  // Se o período não tem dias da semana, a visão volta para as horas.
  const visaoAtual: Visao = temDias ? visao : 'horas';
  const leitura = leituraDosHorarios(m.horarios);
  const frases = visaoAtual === 'dias' ? leituraDosDias(m.diasDaSemana) : leitura.frases;

  return (
    <View style={estilos.bloco}>
      <Cartao tom={leitura.pico ? 'marca' : 'neutro'}>
        <Text style={estilos.leituraTitulo}>
          {visaoAtual === 'dias' ? 'Melhores dias' : leitura.pico ? `Pico às ${horaEmTexto(leitura.pico.hora)}` : 'Horários'}
        </Text>
        {frases.map((f) => (
          <Text key={f} style={estilos.fraco}>
            {f}
          </Text>
        ))}
      </Cartao>

      {temDias ? (
        <View style={estilos.pilulas}>
          <Pilula rotulo="Por hora" ativa={visaoAtual === 'horas'} aoTocar={() => aoEscolherVisao('horas')} />
          <Pilula rotulo="Dia da semana" ativa={visaoAtual === 'dias'} aoTocar={() => aoEscolherVisao('dias')} />
        </View>
      ) : (
        <Text style={estilos.fraco}>O dia da semana aparece em Semana e Mês.</Text>
      )}

      {visaoAtual === 'horas' ? (
        <Cartao>
          {m.horarios.map((h) => (
            <LinhaDaHora key={h.hora} h={h} />
          ))}
        </Cartao>
      ) : (
        <Cartao>
          {m.diasDaSemana.map((d) => (
            <LinhaDoDia key={d.dia} d={d} />
          ))}
          <Text style={estilos.fraco}>
            Comparado pela média de cada dia, para quem aparece mais vezes no mês não ganhar
            vantagem.
          </Text>
        </Cartao>
      )}
    </View>
  );
}

function LinhaDaHora({ h }: { h: HoraDoMovimento }) {
  const cor = COR_DA_HORA[h.classe];
  const selo = SELO_DA_HORA[h.classe];
  return (
    <View style={estilos.linha} accessibilityLabel={`${horaEmTexto(h.hora)}: ${h.vendas} vendas`}>
      <Text style={estilos.hora}>{horaEmTexto(h.hora)}</Text>
      <View style={estilos.meio}>
        <View style={estilos.trilho}>
          <View style={[estilos.preenchimento, { width: `${h.barraFaturamento}%`, backgroundColor: cor }]} />
        </View>
        <Text style={estilos.detalhe}>
          {h.vendas === 0
            ? 'sem vendas'
            : `${h.vendas} ${h.vendas === 1 ? 'venda' : 'vendas'} · ${formatarReais(h.faturamento)} · ${mostrarPorcentagem(h.participacaoPct)}`}
        </Text>
      </View>
      <Text style={[estilos.selo, { color: cor }]}>{selo ?? ''}</Text>
    </View>
  );
}

function LinhaDoDia({ d }: { d: DiaDaSemana }) {
  const cor = COR_DO_DIA[d.classe];
  return (
    <View style={estilos.linha}>
      <Text style={estilos.hora}>{capitalizar(d.nome)}</Text>
      <View style={estilos.meio}>
        <View style={estilos.trilho}>
          <View style={[estilos.preenchimento, { width: `${d.barra}%`, backgroundColor: cor }]} />
        </View>
        <Text style={estilos.detalhe}>
          média {formatarReais(d.faturamentoMedio)} · {d.dias} {d.dias === 1 ? 'dia' : 'dias'} · {d.vendas}{' '}
          {d.vendas === 1 ? 'venda' : 'vendas'}
        </Text>
      </View>
      <Text style={[estilos.selo, { color: cor }]}>
        {d.classe === 'MELHOR' ? 'Melhor' : d.classe === 'FRACO' ? 'Fraco' : ''}
      </Text>
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 14 },
  bloco: { gap: 12 },
  titulo: { color: cores.texto, fontSize: 28, fontWeight: '800', letterSpacing: -0.6 },
  subtitulo: { color: cores.texto, fontSize: 16, fontWeight: '800' },
  fraco: { color: cores.textoFraco, fontSize: 13, lineHeight: 19 },
  erroTitulo: { color: cores.perigo, fontSize: 15, fontWeight: '800' },
  leituraTitulo: { color: cores.destaque, fontSize: 17, fontWeight: '800' },
  pilulas: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7 },
  hora: { color: cores.texto, fontSize: 14, fontWeight: '800', width: 38 },
  meio: { flex: 1, gap: 4 },
  trilho: { height: 8, borderRadius: 4, backgroundColor: cores.trilho, overflow: 'hidden' },
  preenchimento: { height: 8, borderRadius: 4 },
  detalhe: { color: cores.textoFraco, fontSize: 12 },
  selo: { fontSize: 11, fontWeight: '800', minWidth: 54, textAlign: 'right' },
});

/**
 * O gráfico de linha do Início (layout de 2026-11-01): estes 7 dias em azul,
 * com a área clara embaixo, e os 7 anteriores tracejados na mesma escala.
 *
 * **O app não faz conta de dinheiro nem aqui.** A altura de cada ponto (0 a 100)
 * já vem do PDV (`nuvem/consultor.py::montar_painel`), relativa ao maior valor
 * das duas janelas. Por isso o eixo só escreve DOIS números: o maior (`maximo`,
 * texto pronto do PDV) e o zero. As linhas do meio ficam sem rótulo de
 * propósito: escrever 285 ou 190 seria dividir o máximo aqui.
 *
 * Dia sem documento (`valor: null`) interrompe a linha em vez de desenhar zero:
 * ausência não é "não vendeu".
 */

import { useState } from 'react';
import { LayoutChangeEvent, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Defs, Line, LinearGradient, Path, Stop } from 'react-native-svg';

import { diaDaSemanaCurto } from '../dono/formato';
import { PontoDoPainel, SerieDoPainel, formatarReais } from '../dono/metricas';
import { cores } from '../dono/tema';

const ALTURA = 170;
const MARGEM_TOPO = 8;
const MARGEM_BASE = 8;
const LINHAS_DE_GRADE = 5;

type Props = { serie: SerieDoPainel };

export function GraficoDeLinha({ serie }: Props) {
  const [largura, setLargura] = useState(0);
  const util = ALTURA - MARGEM_TOPO - MARGEM_BASE;
  const n = serie.pontos.length;
  // 15px de cada lado: o centro de cada ponto cai no centro do rótulo do dia (30px de largura).
  const x = (i: number) => (n <= 1 ? largura / 2 : 15 + (i * (largura - 30)) / (n - 1));
  const y = (altura: number) => MARGEM_TOPO + util - (Math.min(100, Math.max(0, altura)) / 100) * util;

  const maximo =
    serie.maximo === null ? null : serie.unidade === 'REAIS' ? formatarReais(String(serie.maximo)) : String(serie.maximo);
  const mostrar = (p: PontoDoPainel | undefined) =>
    p === undefined || p.valor === null
      ? 'sem dados'
      : serie.unidade === 'REAIS'
        ? formatarReais(String(p.valor))
        : String(p.valor);

  const atuais = trechos(serie.pontos);
  const anteriores = trechos(serie.anteriores);

  return (
    <View style={estilos.bloco}>
      <View style={estilos.eixoTopo}>
        <Text style={estilos.eixoTexto}>{maximo ?? 'Sem vendas no período'}</Text>
      </View>
      <View
        style={estilos.area}
        onLayout={(e: LayoutChangeEvent) => setLargura(e.nativeEvent.layout.width)}
        accessibilityLabel={serie.pontos.map((p) => `${diaDaSemanaCurto(p.dia)}: ${mostrar(p)}`).join(', ')}
      >
        {largura > 0 ? (
          <Svg width={largura} height={ALTURA} style={estilos.svg}>
            <Defs>
              <LinearGradient id="area" x1="0" y1="0" x2="0" y2="1">
                <Stop offset="0" stopColor={cores.azul} stopOpacity={0.16} />
                <Stop offset="1" stopColor={cores.azul} stopOpacity={0} />
              </LinearGradient>
            </Defs>
            {Array.from({ length: LINHAS_DE_GRADE }, (_, i) => {
              const ly = MARGEM_TOPO + (i * util) / (LINHAS_DE_GRADE - 1);
              return <Line key={i} x1={0} x2={largura} y1={ly} y2={ly} stroke={cores.borda} strokeWidth={1} />;
            })}

            {anteriores.map((t, k) => (
              <Path
                key={`a${k}`}
                d={caminho(t, x, y)}
                stroke={cores.textoFraquissimo}
                strokeWidth={1.5}
                strokeDasharray="4 4"
                fill="none"
              />
            ))}

            {atuais.map((t, k) =>
              t.length > 1 ? (
                <Path
                  key={`f${k}`}
                  d={`${caminho(t, x, y)} L${x(t[t.length - 1].i)},${y(0)} L${x(t[0].i)},${y(0)} Z`}
                  fill="url(#area)"
                />
              ) : null,
            )}
            {atuais.map((t, k) =>
              t.length > 1 ? (
                <Path key={`l${k}`} d={caminho(t, x, y)} stroke={cores.azul} strokeWidth={2} fill="none" strokeLinejoin="round" />
              ) : (
                <Circle key={`p${k}`} cx={x(t[0].i)} cy={y(t[0].altura)} r={3} fill={cores.azul} />
              ),
            )}
          </Svg>
        ) : null}
      </View>
      <View style={estilos.eixoBase}>
        <Text style={estilos.eixoTexto}>0</Text>
      </View>
      <View style={estilos.dias}>
        {serie.pontos.map((p) => (
          <Text key={p.dia} style={estilos.dia}>
            {diaDaSemanaCurto(p.dia)}
          </Text>
        ))}
      </View>
      <View style={estilos.legenda}>
        <View style={estilos.legendaItem}>
          <View style={[estilos.amostra, { backgroundColor: cores.azul }]} />
          <Text style={estilos.legendaTexto}>Estes 7 dias</Text>
        </View>
        <View style={estilos.legendaItem}>
          <View style={estilos.amostraTracejada}>
            {[0, 1, 2].map((i) => (
              <View key={i} style={estilos.traco} />
            ))}
          </View>
          <Text style={estilos.legendaTexto}>7 dias antes</Text>
        </View>
      </View>
    </View>
  );
}

type Ponto = { i: number; altura: number };

/** Corta a série nos dias sem documento: cada trecho é uma linha contínua. */
export function trechos(pontos: PontoDoPainel[]): Ponto[][] {
  const saida: Ponto[][] = [];
  let atual: Ponto[] = [];
  pontos.forEach((p, i) => {
    if (p.valor === null) {
      if (atual.length) saida.push(atual);
      atual = [];
    } else {
      atual.push({ i, altura: p.altura });
    }
  });
  if (atual.length) saida.push(atual);
  return saida;
}

function caminho(t: Ponto[], x: (i: number) => number, y: (a: number) => number): string {
  return t.map((p, k) => `${k === 0 ? 'M' : 'L'}${x(p.i)},${y(p.altura)}`).join(' ');
}

const estilos = StyleSheet.create({
  bloco: { gap: 2 },
  // O SVG fica por cima, fora do fluxo: se ele contasse na largura do container, cada
  // medida o faria crescer um pouco mais e a linha vazaria do cartão.
  area: { height: ALTURA, alignSelf: 'stretch', overflow: 'hidden' },
  svg: { position: 'absolute', left: 0, top: 0 },
  eixoTopo: { marginBottom: -2 },
  eixoBase: { marginTop: -2 },
  eixoTexto: { color: cores.textoFraco, fontSize: 11 },
  dias: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 },
  dia: { color: cores.textoFraco, fontSize: 11, width: 30, textAlign: 'center' },
  legenda: { flexDirection: 'row', gap: 18, marginTop: 10, flexWrap: 'wrap' },
  legendaItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  legendaTexto: { color: cores.textoFraco, fontSize: 12 },
  amostra: { width: 14, height: 2, borderRadius: 1 },
  amostraTracejada: { flexDirection: 'row', gap: 2 },
  traco: { width: 3, height: 1.5, backgroundColor: cores.textoFraquissimo },
});

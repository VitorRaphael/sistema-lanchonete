/**
 * O seletor de período das telas navegáveis (Fase D, 2026-11-22): **Dia / Semana / Mês**.
 *
 * Dia e Mês navegam entre meses (◀ Novembro 2026 ▶) e Dia escolhe na fita de dias; Semana
 * navega de semana ISO em semana (◀ 26 out a 1 nov 2026 ▶). Cada escolha é UM documento que o
 * PDV publica pronto — só escolhe; quem lê é a tela. Futuro não existe para o dono: a seta de
 * avançar para no mês (ou na semana) corrente, e os dias que ainda não aconteceram ficam apagados.
 */

import { ScrollView, StyleSheet, Text, View } from 'react-native';

import {
  Selecao,
  diaDaSemana,
  diaEmTexto,
  diasDoMes,
  mesDeHoje,
  moverMes,
  moverSemana,
  numeroDoDia,
  rotuloDaSemana,
  rotuloDoMes,
  segundaDaSemana,
} from '../dono/periodos';
import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { Icone } from './Icone';
import { Segmentado, sombraSuave } from './PecasDoDono';

export type ModoDePeriodo = Selecao['tipo'];

const ROTULO_DO_MODO: Record<ModoDePeriodo, string> = { dia: 'Dia', semana: 'Semana', mes: 'Mês' };

type Props = {
  modos: readonly ModoDePeriodo[];
  mes: string;
  aoMudarMes: (mes: string) => void;
  selecao: Selecao;
  aoSelecionar: (s: Selecao) => void;
  hoje: Date;
  /** Dias que têm venda: ganham um ponto. Opcional. */
  diasComDados?: ReadonlySet<string>;
};

/** A escolha inicial de cada modo dentro do mês que está na tela (até hoje). */
export function seleciona(modo: ModoDePeriodo, mes: string, hoje: Date): Selecao {
  const ultimo = diasDoMes(mes).filter((d) => d <= diaEmTexto(hoje)).pop() ?? `${mes}-01`;
  if (modo === 'dia') return { tipo: 'dia', dia: ultimo };
  if (modo === 'semana') return { tipo: 'semana', segunda: segundaDaSemana(ultimo) };
  return { tipo: 'mes' };
}

export function EscolhaDePeriodo({ modos, mes, aoMudarMes, selecao, aoSelecionar, hoje, diasComDados }: Props) {
  const limite = diaEmTexto(hoje);
  const semana = selecao.tipo === 'semana' ? selecao.segunda : null;
  const noFim = semana !== null ? semana >= segundaDaSemana(limite) : mes >= mesDeHoje(hoje);
  const voltar = () =>
    semana !== null ? aoSelecionar({ tipo: 'semana', segunda: moverSemana(semana, -1) }) : aoMudarMes(moverMes(mes, -1));
  const avancar = () =>
    semana !== null ? aoSelecionar({ tipo: 'semana', segunda: moverSemana(semana, 1) }) : aoMudarMes(moverMes(mes, 1));

  return (
    <View style={estilos.bloco}>
      <View style={estilos.mes}>
        <Toque
          accessibilityRole="button"
          accessibilityLabel={semana !== null ? 'Semana anterior' : 'Mês anterior'}
          onPress={voltar}
          hitSlop={10}
          style={[estilos.seta, sombraSuave]}
        >
          <Icone nome="voltar" cor={cores.texto} tamanho={18} espessura={2} />
        </Toque>
        <Text style={estilos.mesTexto} accessibilityRole="header">
          {semana !== null ? rotuloDaSemana(semana) : rotuloDoMes(mes)}
        </Text>
        <Toque
          accessibilityRole="button"
          accessibilityLabel={semana !== null ? 'Próxima semana' : 'Próximo mês'}
          accessibilityState={{ disabled: noFim }}
          disabled={noFim}
          onPress={avancar}
          hitSlop={10}
          style={[estilos.seta, sombraSuave, noFim && estilos.apagado]}
        >
          <Icone nome="seta" cor={cores.texto} tamanho={18} espessura={2} />
        </Toque>
      </View>

      {modos.length > 1 ? (
        <Segmentado
          opcoes={modos.map((m) => ({ id: m, rotulo: ROTULO_DO_MODO[m] }))}
          valor={selecao.tipo}
          aoEscolher={(m) => aoSelecionar(seleciona(m, mes, hoje))}
        />
      ) : null}

      {selecao.tipo === 'dia' ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={estilos.dias}>
          {diasDoMes(mes).map((dia) => {
            const futuro = dia > limite;
            const ativo = !futuro && dia === selecao.dia;
            return (
              <Toque
                key={dia}
                accessibilityRole="button"
                accessibilityLabel={`Dia ${numeroDoDia(dia)}`}
                accessibilityState={{ selected: ativo, disabled: futuro }}
                disabled={futuro}
                onPress={() => aoSelecionar({ tipo: 'dia', dia })}
                style={[estilos.dia, ativo && estilos.diaAtivo, futuro && estilos.apagado]}
              >
                <Text style={[estilos.diaSemana, ativo && estilos.diaTextoAtivo]}>{diaDaSemana(dia)}</Text>
                <Text style={[estilos.diaNumero, ativo && estilos.diaTextoAtivo]}>{numeroDoDia(dia)}</Text>
                <View
                  style={[
                    estilos.ponto,
                    diasComDados?.has(dia) && (ativo ? estilos.pontoAcesoAtivo : estilos.pontoAceso),
                  ]}
                />
              </Toque>
            );
          })}
        </ScrollView>
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  bloco: { gap: 12 },
  mes: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  mesTexto: { color: cores.texto, fontSize: 17, fontWeight: '700' },
  seta: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  apagado: { opacity: 0.35 },
  dias: { gap: 8, paddingVertical: 2 },
  dia: {
    width: 48,
    paddingVertical: 8,
    borderRadius: 14,
    alignItems: 'center',
    gap: 2,
    backgroundColor: cores.superficie,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  diaAtivo: { backgroundColor: cores.acento, borderColor: cores.acento },
  diaSemana: { color: cores.textoFraco, fontSize: 11, fontWeight: '600' },
  diaNumero: { color: cores.texto, fontSize: 16, fontWeight: '800' },
  diaTextoAtivo: { color: cores.acentoTexto },
  ponto: { width: 5, height: 5, borderRadius: 3, backgroundColor: 'transparent' },
  pontoAceso: { backgroundColor: cores.acento },
  pontoAcesoAtivo: { backgroundColor: cores.acentoTexto },
});

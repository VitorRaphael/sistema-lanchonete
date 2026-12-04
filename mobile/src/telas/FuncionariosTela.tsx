/**
 * A aba Funcionários (2026-11-01), com três abas internas: Consumo, Funcionários e
 * Atendentes. Todas seguem o mesmo padrão: período escolhido (Dia, Semana ou Mês,
 * navegando para trás) e uma caixa central com o que importa, lida pronta do PDV.
 */

import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';

import type { FuncionarioEmAberto } from '../dono/consumo';
import type { EstadoDasMetricas } from '../dono/metricas';
import { AtendentesAba } from './AtendentesAba';
import { CarregarConsumo, ConsumoAba } from './ConsumoAba';
import { EquipeAba } from './EquipeAba';
import { Segmentado, TituloDaTela } from './PecasDoDono';
import { CanalDaQuitacao, QuitarTela } from './QuitarTela';
import type { CarregarDias } from './useDiasDoMes';
import type { CarregarMetrica } from './useMetricaDoPeriodo';

type Aba = 'consumo' | 'funcionarios' | 'atendentes';
const ABAS: readonly { id: Aba; rotulo: string }[] = [
  { id: 'consumo', rotulo: 'Consumo' },
  { id: 'funcionarios', rotulo: 'Funcionários' },
  { id: 'atendentes', rotulo: 'Atendentes' },
];

type Props = {
  metricas: EstadoDasMetricas;
  carregarDias: CarregarDias | null;
  carregarMetrica?: CarregarMetrica | null;
  carregarConsumo: CarregarConsumo | null;
  uid: string;
  email: string;
  canal: CanalDaQuitacao | null;
  aoAtualizar: () => void;
  hoje: Date;
  abaInicial?: Aba;
};

export function FuncionariosTela({ metricas, carregarDias, carregarMetrica = null, carregarConsumo, uid, email, canal, aoAtualizar, hoje, abaInicial = 'consumo' }: Props) {
  const [aba, setAba] = useState<Aba>(abaInicial);
  const [quitando, setQuitando] = useState<FuncionarioEmAberto | null>(null);
  const [versao, setVersao] = useState(0);
  const pronto = metricas.nome === 'pronto' ? metricas : null;

  if (quitando !== null && canal !== null) {
    return (
      <QuitarTela
        funcionario={quitando}
        uid={uid}
        email={email}
        canal={canal}
        aoFechar={(mudou) => {
          setQuitando(null);
          if (mudou) {
            setVersao((v) => v + 1);
            aoAtualizar();
          }
        }}
      />
    );
  }

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <TituloDaTela titulo="Funcionários" apoio="Consumo, equipe e quem vendeu quanto" />
      <Segmentado opcoes={ABAS} valor={aba} aoEscolher={setAba} />
      {aba === 'consumo' ? (
        <ConsumoAba
          carregar={carregarConsumo}
          emAberto={pronto?.consumo ?? null}
          pedidosPendentes={pronto?.pedidosPendentes ?? []}
          aoQuitar={canal !== null ? setQuitando : null}
          hoje={hoje}
          versao={versao}
        />
      ) : null}
      {aba === 'funcionarios' ? (
        <EquipeAba equipe={pronto?.equipe ?? null} uid={uid} email={email} canal={canal} aoAtualizar={aoAtualizar} />
      ) : null}
      {aba === 'atendentes' ? (
        <AtendentesAba
          carregarDias={carregarDias}
          carregarMetrica={carregarMetrica}
          tendencias={pronto?.tendencias ?? null}
          hoje={hoje}
          versao={versao}
        />
      ) : null}
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 16 },
});

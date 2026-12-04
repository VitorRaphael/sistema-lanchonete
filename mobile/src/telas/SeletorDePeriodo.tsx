/** As abas Hoje / Ontem / Semana / Mês, iguais em toda tela de métricas (layout de 2026-11-01). */

import { Periodo } from '../dono/metricas';
import { Segmentado } from './PecasDoDono';

export const OPCOES_DE_PERIODO: readonly { id: Periodo; rotulo: string }[] = [
  { id: 'hoje', rotulo: 'Hoje' },
  { id: 'ontem', rotulo: 'Ontem' },
  { id: 'semana', rotulo: 'Semana' },
  { id: 'mes', rotulo: 'Mês' },
];

export function SeletorDePeriodo({
  periodo,
  aoEscolher,
}: {
  periodo: Periodo;
  aoEscolher: (p: Periodo) => void;
}) {
  return <Segmentado opcoes={OPCOES_DE_PERIODO} valor={periodo} aoEscolher={aoEscolher} />;
}

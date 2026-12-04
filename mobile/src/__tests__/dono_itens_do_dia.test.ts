/**
 * Os itens que o PDV agora publica (2026-11-07): o que saiu em cada turno
 * fechado e o que cada funcionário levou em cada retirada. O que se prende:
 * dinheiro continua texto, documento antigo (sem `itens`) continua legível, e
 * linha torta é descartada sem derrubar o turno ou o mês.
 */

import { lerConsumoDoMes } from '../dono/equipe';
import { lerMetricasDoDia } from '../dono/metricas';

const TURNO = {
  id: 5,
  numero: 1,
  situacao: 'EXATO',
  fechado_em: '2026-11-06T23:00:00',
  comandas: 3,
};

const DIA = (turnos: unknown[]) => ({
  dia: '2026-11-06',
  faturamento: '90.00',
  turnos,
});

describe('itens vendidos no turno', () => {
  it('lê produto, quantidade, preço praticado e valor, tudo como texto', () => {
    const m = lerMetricasDoDia(
      DIA([
        {
          ...TURNO,
          itens: [
            { produto: 'Aipim Frito', quantidade: 3, valor_unitario: '20.00', valor: '60.00' },
            { produto: 'Aipim Frito', quantidade: 1, valor_unitario: '22.00', valor: '22.00' },
          ],
        },
      ]),
    );

    expect(m?.turnos[0].itens).toEqual([
      { produto: 'Aipim Frito', quantidade: 3, valorUnitario: '20.00', valor: '60.00' },
      { produto: 'Aipim Frito', quantidade: 1, valorUnitario: '22.00', valor: '22.00' },
    ]);
  });

  it('turno de antes da mudança (sem `itens`) continua legível, com lista vazia', () => {
    expect(lerMetricasDoDia(DIA([TURNO]))?.turnos[0].itens).toEqual([]);
  });

  it('linha torta é descartada e o resto do turno fica', () => {
    const m = lerMetricasDoDia(
      DIA([
        {
          ...TURNO,
          itens: [
            { produto: 'Coca', quantidade: '2', valor: '10.00' },
            { quantidade: 1, valor: '5.00' },
            null,
            { produto: 'Suco', quantidade: 1, valor: '8.00' },
          ],
        },
      ]),
    );

    expect(m?.turnos[0].itens).toEqual([
      { produto: 'Suco', quantidade: 1, valorUnitario: '8.00', valor: '8.00' },
    ]);
    expect(m?.turnos[0].id).toBe(5);
  });
});

const RETIRADA = {
  id: 1,
  funcionario_id: 3,
  nome: 'Ana',
  em: '2026-11-03T20:15:00',
  valor: '24.00',
  quitado: '0.00',
  pendente: '24.00',
  situacao: 'ABERTO',
  assinatura: null,
};

const MES = (retiradas: unknown[]) => ({ mes: '2026-11', total: '24.00', em_aberto: '24.00', retiradas });

describe('itens da retirada de consumo', () => {
  it('lê o que foi levado, com a data do item e o valor, tudo como texto', () => {
    const mes = lerConsumoDoMes(
      MES([
        {
          ...RETIRADA,
          itens: [
            { produto: 'X-Burger', quantidade: 2, valor_unitario: '12.00', valor: '24.00', em: '2026-11-03T20:10:00' },
          ],
        },
      ]),
    );

    expect(mes?.retiradas[0].itens).toEqual([
      { produto: 'X-Burger', quantidade: 2, valorUnitario: '12.00', valor: '24.00', em: '2026-11-03T20:10:00' },
    ]);
  });

  it('retirada de documento antigo (sem `itens`) continua legível, com lista vazia', () => {
    expect(lerConsumoDoMes(MES([RETIRADA]))?.retiradas[0].itens).toEqual([]);
  });

  it('item sem data ou sem valor é descartado, e a retirada continua', () => {
    const mes = lerConsumoDoMes(
      MES([
        {
          ...RETIRADA,
          itens: [
            { produto: 'Coca', quantidade: 1, valor: '6.00' },
            { produto: 'Suco', quantidade: 1, valor: '8.00', em: '2026-11-03T20:10:00' },
          ],
        },
      ]),
    );

    expect(mes?.retiradas).toHaveLength(1);
    expect(mes?.retiradas[0].itens.map((i) => i.produto)).toEqual(['Suco']);
  });
});

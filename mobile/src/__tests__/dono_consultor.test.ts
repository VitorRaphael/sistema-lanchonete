/**
 * O consultor do caixa. O que se prende: o app nunca afirma que o caixa bateu
 * sem turno conferido, falta e sobra não se misturam, e o texto nunca sugere
 * que a loja parou de vender.
 */

import { ehZero, leituraDoCaixa, palavraDaSituacao } from '../dono/consultor';
import { lerMetricasDoDia } from '../dono/metricas';

function metricas(caixa: Record<string, unknown>, movimentos: Record<string, string> = {}) {
  const m = lerMetricasDoDia({ dia: '2026-10-30', faturamento: '10.00', caixa, movimentos });
  if (m === null) throw new Error('documento de teste inválido');
  return m;
}

describe('ehZero', () => {
  it('reconhece zero por texto', () => {
    for (const z of ['0.00', '-0.00', '0', '000.0', null, undefined]) expect(ehZero(z)).toBe(true);
    for (const n of ['0.01', '-5.00', '10.00']) expect(ehZero(n)).toBe(false);
  });
});

describe('leituraDoCaixa', () => {
  it('sem turno fechado não afirma nada sobre o caixa', () => {
    const l = leituraDoCaixa(metricas({ turnos: 0, conferidos: 0, com_diferenca: 0 }));
    expect(l.tom).toBe('neutro');
    expect(l.titulo).not.toMatch(/bateu/i);
  });

  it('turno fechado sem conferência não vira "bateu"', () => {
    const l = leituraDoCaixa(metricas({ turnos: 2, conferidos: 0, com_diferenca: 0 }));
    expect(l.tom).toBe('neutro');
    expect(l.titulo).not.toMatch(/bateu/i);
  });

  it('todos conferidos e exatos: o caixa bateu', () => {
    const l = leituraDoCaixa(metricas({ turnos: 2, conferidos: 2, com_diferenca: 0 }));
    expect(l.tom).toBe('ok');
    expect(l.titulo).toBe('O caixa bateu em todos os 2 turnos conferidos');
  });

  it('um turno só usa o singular', () => {
    const l = leituraDoCaixa(metricas({ turnos: 1, conferidos: 1, com_diferenca: 0 }));
    expect(l.titulo).toBe('O caixa bateu no turno conferido');
  });

  it('falta e sobra aparecem separadas, com os valores do PDV', () => {
    const l = leituraDoCaixa(
      metricas({ turnos: 3, conferidos: 3, com_diferenca: 2, faltas: '50.00', sobras: '50.00' }),
    );
    expect(l.tom).toBe('atencao');
    expect(l.titulo).toBe('Faltaram R$ 50,00 e sobraram R$ 50,00 no caixa');
    expect(l.detalhes[0]).toBe('A diferença apareceu em 2 turnos.');
  });

  it('só falta: não menciona sobra', () => {
    const l = leituraDoCaixa(
      metricas({ turnos: 1, conferidos: 1, com_diferenca: 1, faltas: '7.50', sobras: '0.00' }),
    );
    expect(l.titulo).toBe('Faltaram R$ 7,50 no caixa');
  });

  it('turno sem conferência junto de um conferido é avisado', () => {
    const l = leituraDoCaixa(metricas({ turnos: 2, conferidos: 1, com_diferenca: 0 }));
    expect(l.detalhes.join(' ')).toMatch(/1 turno fechou sem conferência/);
  });

  it('movimentos viram frase; zero não vira frase', () => {
    const l = leituraDoCaixa(
      metricas(
        { turnos: 1, conferidos: 1, com_diferenca: 0 },
        { DESPESA: '30.00', SANGRIA: '100.00', REFORCO: '0.00' },
      ),
    );
    expect(l.detalhes).toContain('Saíram R$ 30,00 em despesas e R$ 100,00 em sangrias da gaveta.');
    expect(l.detalhes.join(' ')).not.toMatch(/reforço/);
  });

  it('nenhuma frase sugere que a loja parou de vender', () => {
    const textos = [
      leituraDoCaixa(metricas({ turnos: 0, conferidos: 0, com_diferenca: 0 })),
      leituraDoCaixa(metricas({ turnos: 1, conferidos: 1, com_diferenca: 1, faltas: '1.00' })),
    ].flatMap((l) => [l.titulo, ...l.detalhes]);
    for (const t of textos) expect(t).not.toMatch(/parou|fechou a loja|sem vender/i);
  });
});

describe('palavraDaSituacao', () => {
  it('traduz e trata o desconhecido como não conferido', () => {
    expect(palavraDaSituacao('EXATO')).toBe('Bateu');
    expect(palavraDaSituacao('FALTA')).toBe('Faltou');
    expect(palavraDaSituacao('SOBRA')).toBe('Sobrou');
    expect(palavraDaSituacao('XYZ')).toBe('Não conferido');
  });
});

describe('leitura do turno no documento', () => {
  it('situação desconhecida vira NAO_CONFERIDO, nunca "bateu"', () => {
    const m = lerMetricasDoDia({
      dia: '2026-10-30',
      faturamento: '1.00',
      turnos: [{ id: 1, situacao: 'TALVEZ' }, { sem: 'id' }],
    });
    expect(m?.turnos).toHaveLength(1);
    expect(m?.turnos[0].situacao).toBe('NAO_CONFERIDO');
  });
});

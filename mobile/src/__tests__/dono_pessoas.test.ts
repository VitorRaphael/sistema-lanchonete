/**
 * Pessoas no app. O que se prende: os selos vêm do PDV (o app não compara
 * dinheiro), selo desconhecido não rotula ninguém, e o tom sobre cancelamento
 * é de conferência — nunca de acusação.
 */

import { lerMetricasDoDia } from '../dono/metricas';
import { leituraDosAtendentes, nomeDaPessoa, resumoDoAtendente } from '../dono/pessoas';

const atendente = (nome: string, extra: Record<string, unknown> = {}) => ({
  nome,
  vendas: 5,
  faturamento: '250.00',
  ticket_medio: '50.00',
  participacao_pct: '60.0',
  barra_faturamento: 100,
  barra_ticket: 100,
  pos_faturamento: 1,
  pos_ticket: 1,
  canceladas: 0,
  taxa_cancelamento_pct: null,
  poucas_vendas: false,
  selos: [],
  ...extra,
});

const lido = (pessoas: Record<string, unknown>) =>
  lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00', pessoas })!;

describe('lerMetricasDoDia: pessoas', () => {
  it('lê atendentes com o que o PDV calculou, dinheiro como texto', () => {
    const a = lido({ atendentes: [atendente('Ana', { selos: ['DESTAQUE_VENDAS'] })] }).pessoas.atendentes[0];
    expect(a).toMatchObject({
      nome: 'Ana',
      faturamento: '250.00',
      ticketMedio: '50.00',
      posFaturamento: 1,
      selos: ['DESTAQUE_VENDAS'],
    });
  });

  it('selo desconhecido é ignorado, nunca vira rótulo numa pessoa', () => {
    const a = lido({ atendentes: [atendente('Ana', { selos: ['MAU_ATENDENTE', 'MELHOR_TICKET'] })] }).pessoas
      .atendentes[0];
    expect(a.selos).toEqual(['MELHOR_TICKET']);
  });

  it('barra fora de 0–100 é travada', () => {
    const a = lido({ atendentes: [atendente('Ana', { barra_faturamento: 900, barra_ticket: -3 })] }).pessoas
      .atendentes[0];
    expect([a.barraFaturamento, a.barraTicket]).toEqual([100, 0]);
  });

  it('lê operadores e consumo; documento antigo vem vazio', () => {
    const p = lido({
      operadores: [{ nome: 'Caixa 1', vendas: 3, faturamento: '90.00', participacao_pct: '100.0', barra: 100, pos: 1 }],
      consumo: [{ nome: 'Zé', pagamentos: 2, valor: '42.00', participacao_pct: '80.8', barra: 100, pos: 1 }],
    }).pessoas;
    expect(p.operadores[0]).toMatchObject({ nome: 'Caixa 1', faturamento: '90.00' });
    expect(p.consumo[0]).toMatchObject({ nome: 'Zé', valor: '42.00', pagamentos: 2 });
    const antigo = lerMetricasDoDia({ dia: '2026-10-31', faturamento: '1.00' })!.pessoas;
    expect(antigo).toEqual({ atendentes: [], operadores: [], consumo: [] });
  });

  it('linha sem nome ou sem valor é descartada', () => {
    expect(lido({ atendentes: [{ vendas: 2 }, null, atendente('Ana')] }).pessoas.atendentes).toHaveLength(1);
  });
});

describe('nomeDaPessoa', () => {
  it('troca "(sem nome)" por uma frase que diz o que falta', () => {
    expect(nomeDaPessoa('(sem nome)', 'atendente')).toBe('Sem atendente registrado');
    expect(nomeDaPessoa('(sem nome)', 'funcionário')).toBe('Sem funcionário registrado');
    expect(nomeDaPessoa('Ana', 'atendente')).toBe('Ana');
  });
});

describe('leituraDosAtendentes', () => {
  const ler = (...a: ReturnType<typeof atendente>[]) => lido({ atendentes: a }).pessoas.atendentes;

  it('destaque e melhor ticket vêm dos selos do PDV', () => {
    const frases = leituraDosAtendentes(
      ler(
        atendente('Ana', { selos: ['DESTAQUE_VENDAS'] }),
        atendente('Beto', { pos_faturamento: 2, faturamento: '100.00', ticket_medio: '60.00', selos: ['MELHOR_TICKET'] }),
      ),
    );
    expect(frases[0]).toBe('Ana foi quem mais vendeu: R$ 250,00 (60,0% do total).');
    expect(frases[1]).toBe('Beto tem o maior ticket médio: R$ 60,00 por venda.');
  });

  it('sem selos, o app não inventa destaque', () => {
    expect(leituraDosAtendentes(ler(atendente('Ana')))).toEqual([]);
  });

  it('cancelamento pede conferência, sem acusar e sem dizer que é problema', () => {
    const frases = leituraDosAtendentes(ler(atendente('Ana', { canceladas: 4, selos: ['CANCELAMENTOS'] })));
    expect(frases[0]).toMatch(/concentra 4 dos cancelamentos do período/);
    expect(frases[0]).toMatch(/Vale conferir os motivos/);
    expect(frases[0]).toMatch(/nem sempre é um problema/);
    expect(frases[0]).not.toMatch(/culpa|erro dela|suspeit|fraude|roub/i);
  });

  it('avisa que amostra pequena fica fora do ticket médio', () => {
    const frases = leituraDosAtendentes(ler(atendente('Beto', { vendas: 1, poucas_vendas: true })));
    expect(frases).toContain('Quem vendeu menos de 3 vezes não entra na comparação de ticket médio.');
  });

  it('quem só cancelou (0 vendas) não dispara o aviso de amostra pequena', () => {
    const frases = leituraDosAtendentes(ler(atendente('Fulano', { vendas: 0, poucas_vendas: true, ticket_medio: null })));
    expect(frases).toEqual([]);
  });
});

describe('resumoDoAtendente', () => {
  it('junta vendas, ticket e cancelamentos com a taxa do PDV', () => {
    const [a] = lido({
      atendentes: [atendente('Ana', { vendas: 8, canceladas: 3, taxa_cancelamento_pct: '27.3' })],
    }).pessoas.atendentes;
    expect(resumoDoAtendente(a)).toBe('8 vendas · ticket R$ 50,00 · 3 canceladas (27,3%)');
  });

  it('singular e sem cancelamento', () => {
    const [a] = lido({ atendentes: [atendente('Ana', { vendas: 1, canceladas: 0 })] }).pessoas.atendentes;
    expect(resumoDoAtendente(a)).toBe('1 venda · ticket R$ 50,00');
  });

  it('sem vendas, sem ticket', () => {
    const [a] = lido({
      atendentes: [atendente('Fulano', { vendas: 0, ticket_medio: null, canceladas: 1, taxa_cancelamento_pct: '100.0' })],
    }).pessoas.atendentes;
    expect(resumoDoAtendente(a)).toBe('0 vendas · 1 cancelada (100,0%)');
  });
});

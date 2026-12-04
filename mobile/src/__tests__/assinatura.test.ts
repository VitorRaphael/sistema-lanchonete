/**
 * A assinatura do consumo: o que conta como assinar e o JSON que o Núcleo lê.
 * O formato e o teto vêm de `services/assinatura.py`; se um deles mudar lá,
 * é aqui que o app avisa.
 */

import {
  LIMITE_PONTOS,
  PONTOS_MINIMOS,
  Tracos,
  acrescentarPonto,
  assinaturaEmJson,
  assinou,
  novoTraco,
  totalDePontos,
} from '../assinatura';

function riscar(pontos: number): Tracos {
  let tracos = novoTraco([], 0, 0);
  for (let i = 1; i < pontos; i += 1) tracos = acrescentarPonto(tracos, i * 5, (i % 3) * 7);
  return tracos;
}

describe('o que conta como assinatura', () => {
  it('um toque solto não é assinatura', () => {
    expect(assinou(novoTraco([], 10, 10))).toBe(false);
    expect(assinaturaEmJson(300, 150, novoTraco([], 10, 10))).toBeNull();
  });

  it('um risco de verdade é', () => {
    expect(assinou(riscar(PONTOS_MINIMOS))).toBe(true);
    expect(assinaturaEmJson(300, 150, riscar(PONTOS_MINIMOS))).not.toBeNull();
  });

  it('quadro sem tamanho (ainda não medido) não gera assinatura', () => {
    expect(assinaturaEmJson(0, 150, riscar(20))).toBeNull();
  });
});

describe('os pontos', () => {
  it('guarda inteiros e ignora o ponto que não mudou o desenho', () => {
    let tracos = novoTraco([], 10.4, 10.6);
    tracos = acrescentarPonto(tracos, 10.9, 10.2);
    tracos = acrescentarPonto(tracos, 30, 40);

    expect(tracos).toEqual([
      [
        [10, 11],
        [30, 40],
      ],
    ]);
  });

  it('levantar a caneta abre um traço novo', () => {
    const tracos = novoTraco(acrescentarPonto(novoTraco([], 0, 0), 20, 20), 50, 50);

    expect(tracos).toHaveLength(2);
  });

  it('para de acrescentar no teto do Núcleo, para ele nunca devolver "grande demais"', () => {
    let tracos = novoTraco([], 0, 0);
    for (let i = 1; i < LIMITE_PONTOS + 500; i += 1) tracos = acrescentarPonto(tracos, i * 3, (i % 2) * 9);

    expect(totalDePontos(tracos)).toBe(LIMITE_PONTOS);
    expect(totalDePontos(novoTraco(tracos, 1, 1))).toBe(LIMITE_PONTOS);
  });
});

describe('o JSON do Núcleo', () => {
  it('tem o formato de services/assinatura.py', () => {
    const json = assinaturaEmJson(320.4, 150, riscar(10));

    const lido = JSON.parse(json as string);
    expect(lido).toMatchObject({ v: 1, w: 320, h: 150 });
    expect(lido.tracos[0][0]).toEqual([0, 0]);
    expect(lido.tracos[0]).toHaveLength(10);
  });
});

/**
 * A assinatura do consumo interno, do toque ao JSON que o Núcleo guarda.
 *
 * Sem React de propósito: a regra de "o que conta como assinatura" fica
 * testável. O formato é o de `services/assinatura.py` no Núcleo:
 * `{"v":1,"w":520,"h":180,"tracos":[[[x,y],...],...]}`, pontos inteiros no
 * espaço (w, h) em que a pessoa assinou — quem redesenha escala dali.
 *
 * Dois números vêm de lá e não são enfeite: o Núcleo recusa mais de 5000
 * pontos, e o app para de acrescentar antes disso (o traço some do desenho, mas
 * a tela não pode mandar uma assinatura que o PDV vai devolver como "grande
 * demais" depois de o funcionário ter assinado).
 */

export type Ponto = [number, number];
export type Tracos = Ponto[][];

/** O teto do Núcleo (`LIMITE_PONTOS`). */
export const LIMITE_PONTOS = 5000;

/** Menos que isto é um toque, não uma assinatura: o botão continua desligado. */
export const PONTOS_MINIMOS = 8;

/** Pontos mais perto que isto do anterior não acrescentam nada ao desenho. */
const DISTANCIA_MINIMA_PX = 2;

export function totalDePontos(tracos: Tracos): number {
  return tracos.reduce((soma, traco) => soma + traco.length, 0);
}

export function assinou(tracos: Tracos): boolean {
  return totalDePontos(tracos) >= PONTOS_MINIMOS;
}

/** Acrescenta um ponto ao traço em curso, ignorando o que não muda o desenho e respeitando o teto. */
export function acrescentarPonto(tracos: Tracos, x: number, y: number): Tracos {
  const ponto: Ponto = [Math.round(x), Math.round(y)];
  if (tracos.length === 0) return [[ponto]];
  if (totalDePontos(tracos) >= LIMITE_PONTOS) return tracos;
  const ultimo = tracos[tracos.length - 1];
  const anterior = ultimo[ultimo.length - 1];
  if (
    anterior !== undefined &&
    Math.abs(anterior[0] - ponto[0]) < DISTANCIA_MINIMA_PX &&
    Math.abs(anterior[1] - ponto[1]) < DISTANCIA_MINIMA_PX
  ) {
    return tracos;
  }
  return [...tracos.slice(0, -1), [...ultimo, ponto]];
}

/** Levanta a caneta: o próximo ponto abre um traço novo. */
export function novoTraco(tracos: Tracos, x: number, y: number): Tracos {
  if (totalDePontos(tracos) >= LIMITE_PONTOS) return tracos;
  return [...tracos, [[Math.round(x), Math.round(y)]]];
}

/** O JSON para o Núcleo; `null` enquanto não for uma assinatura. */
export function assinaturaEmJson(largura: number, altura: number, tracos: Tracos): string | null {
  if (!assinou(tracos) || largura <= 0 || altura <= 0) return null;
  return JSON.stringify({ v: 1, w: Math.round(largura), h: Math.round(altura), tracos });
}

/**
 * Orientação do modo quiosque por aparelho (`totem/quiosque.ts`).
 *
 * O totem foi desenhado para o tablet deitado. Num celular deitado o teclado
 * da senha de saída não cabia na altura e o aparelho ficava preso no totem:
 * celular trava em pé, tablet segue deitado.
 */

import * as ScreenOrientation from 'expo-screen-orientation';

import { MENOR_LADO_DE_TABLET, orientacaoDoQuiosque } from '../totem/quiosque';

describe('orientacaoDoQuiosque', () => {
  it('tablet (menor lado >= 600 dp) fica deitado', () => {
    expect(orientacaoDoQuiosque(MENOR_LADO_DE_TABLET)).toBe(
      ScreenOrientation.OrientationLock.LANDSCAPE,
    );
    expect(orientacaoDoQuiosque(800)).toBe(ScreenOrientation.OrientationLock.LANDSCAPE);
  });

  it('celular (menor lado < 600 dp) fica em pé', () => {
    expect(orientacaoDoQuiosque(360)).toBe(ScreenOrientation.OrientationLock.PORTRAIT_UP);
    expect(orientacaoDoQuiosque(599)).toBe(ScreenOrientation.OrientationLock.PORTRAIT_UP);
  });
});

/**
 * Modo quiosque do totem: tela sempre acesa, barra de navegação oculta no
 * Android e orientação travada enquanto o fluxo do totem estiver montado.
 * Ao desmontar (saída autorizada pelo PDV), desfaz os três.
 *
 * A orientação depende do aparelho (`orientacaoDoQuiosque`): o totem foi
 * desenhado para o TABLET deitado, mas num celular deitado a tela tem uns
 * 360 dp de altura e o teclado da senha de saída não cabia — quem testava o
 * totem no próprio celular ficava preso nele. Celular fica em pé.
 *
 * Todas as chamadas são best-effort: em ambiente de teste ou aparelho sem
 * suporte a algum módulo nativo, o totem segue operando normalmente.
 */

import { activateKeepAwakeAsync, deactivateKeepAwake } from 'expo-keep-awake';
import * as NavigationBar from 'expo-navigation-bar';
import * as ScreenOrientation from 'expo-screen-orientation';
import { Dimensions, Platform } from 'react-native';

const TAG_KEEP_AWAKE = 'totem-quiosque';

/**
 * A partir daqui o aparelho é tablet: é o corte que o próprio Android usa
 * (`sw600dp`) para separar tablet de celular, medido no MENOR lado da tela,
 * que não muda quando o aparelho gira.
 */
export const MENOR_LADO_DE_TABLET = 600;

export function orientacaoDoQuiosque(
  menorLado: number,
): ScreenOrientation.OrientationLock {
  return menorLado >= MENOR_LADO_DE_TABLET
    ? ScreenOrientation.OrientationLock.LANDSCAPE
    : ScreenOrientation.OrientationLock.PORTRAIT_UP;
}

function menorLadoDaTela(): number {
  const { width, height } = Dimensions.get('screen');
  return Math.min(width, height);
}

export async function ativarQuiosque(): Promise<void> {
  try {
    await activateKeepAwakeAsync(TAG_KEEP_AWAKE);
  } catch {
    // Sem suporte no ambiente atual.
  }

  try {
    await ScreenOrientation.lockAsync(orientacaoDoQuiosque(menorLadoDaTela()));
  } catch {
    // Sem suporte no ambiente atual.
  }

  if (Platform.OS === 'android') {
    try {
      await NavigationBar.setVisibilityAsync('hidden');
    } catch {
      // Sem suporte no ambiente atual.
    }
  }
}

export async function desativarQuiosque(): Promise<void> {
  try {
    await deactivateKeepAwake(TAG_KEEP_AWAKE);
  } catch {
    // Sem suporte no ambiente atual.
  }

  try {
    await ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.PORTRAIT_UP);
  } catch {
    // Sem suporte no ambiente atual.
  }

  if (Platform.OS === 'android') {
    try {
      await NavigationBar.setVisibilityAsync('visible');
    } catch {
      // Sem suporte no ambiente atual.
    }
  }
}

/**
 * A vibração do toque falha em silêncio. Relato de 2026-11-01: no Expo Go o
 * `impactAsync` recusava a promise e cada toque deixava um "Uncaught (in
 * promise)" no console, porque o `try` não pega recusa assíncrona.
 */

import * as Haptics from 'expo-haptics';

import { batida } from '../ui';

jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(),
  notificationAsync: jest.fn(),
  ImpactFeedbackStyle: { Light: 'light' },
  NotificationFeedbackType: { Success: 'success', Warning: 'warning' },
}));

const impacto = Haptics.impactAsync as jest.Mock;
const aviso = Haptics.notificationAsync as jest.Mock;

describe('batida', () => {
  it('promise recusada não escapa (nem no toque leve, nem no aviso)', async () => {
    const soltas: unknown[] = [];
    const ouvir = (motivo: unknown) => soltas.push(motivo);
    process.on('unhandledRejection', ouvir);
    impacto.mockReturnValue(Promise.reject(new Error('impactAsync is a suspend export')));
    aviso.mockReturnValue(Promise.reject(new Error('sem motor')));

    batida('leve');
    batida('sucesso');
    await new Promise((r) => setTimeout(r, 0));

    process.off('unhandledRejection', ouvir);
    expect(soltas).toEqual([]);
  });

  it('falha síncrona também não derruba o toque', () => {
    impacto.mockImplementation(() => {
      throw new Error('módulo nativo ausente');
    });
    expect(() => batida('leve')).not.toThrow();
  });
});

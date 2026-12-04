/**
 * Auxiliar dos testes: digita num teclado próprio, tecla por tecla.
 * Fica fora de `__tests__/` porque o jest trata todo arquivo de lá como teste.
 */

import { fireEvent, screen } from '@testing-library/react-native';

const ACENTUADAS = 'áàâãäéèêëíìîïóòôõöúùûüç';

/** Aperta as teclas que escrevem `texto` (letras, acentos, espaço e dígitos). */
export async function digitarNasTeclas(texto: string): Promise<void> {
  for (const caractere of texto) {
    if (caractere === ' ') {
      await fireEvent.press(screen.getByLabelText('Espaço'));
    } else if (ACENTUADAS.includes(caractere.toLowerCase())) {
      await fireEvent.press(screen.getByLabelText('Acentos'));
      await fireEvent.press(screen.getByLabelText(`Tecla ${caractere.toLowerCase()}`));
      await fireEvent.press(screen.getByLabelText('Letras'));
    } else if (caractere !== caractere.toLowerCase()) {
      await fireEvent.press(screen.getByLabelText('Maiúscula'));
      await fireEvent.press(screen.getByLabelText(`Tecla ${caractere.toLowerCase()}`));
    } else {
      await fireEvent.press(screen.getByLabelText(`Tecla ${caractere}`));
    }
  }
}

/** Abre o campo `rotulo`, escreve `texto` e fecha o teclado em "Pronto". */
export async function escreverNoCampo(rotulo: string, texto: string): Promise<void> {
  await fireEvent.press(screen.getByLabelText(rotulo));
  await digitarNasTeclas(texto);
  await fireEvent.press(screen.getByLabelText('Pronto'));
}

/** Abre o campo `rotulo`, aperta "Apagar" `vezes` vezes e fecha em "Pronto". */
export async function apagarNoCampo(rotulo: string, vezes: number): Promise<void> {
  await fireEvent.press(screen.getByLabelText(rotulo));
  for (let i = 0; i < vezes; i++) await fireEvent.press(screen.getByLabelText('Apagar'));
  await fireEvent.press(screen.getByLabelText('Pronto'));
}

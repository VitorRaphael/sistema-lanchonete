/**
 * Os teclados próprios do atendente (2026-11-24): o de números e o de letras,
 * no lugar do teclado do sistema, e o campo que os abre mostrando sempre o que
 * está sendo digitado.
 */

import { fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import { EntradaDeTexto } from '../telas/EntradaDeTexto';
import { TecladoDeLetras, TecladoDeNumeros } from '../telas/TecladoProprio';

function Campo({ tipo, mascarar = false, maxLength }: { tipo: 'letras' | 'numeros'; mascarar?: boolean; maxLength?: number }) {
  const [valor, setValor] = useState('');
  return (
    <EntradaDeTexto
      valor={valor}
      aoMudar={setValor}
      tipo={tipo}
      rotulo="Campo de teste"
      placeholder="vazio"
      mascarar={mascarar}
      maxLength={maxLength}
    />
  );
}

async function abrir() {
  await fireEvent.press(screen.getByLabelText('Campo de teste'));
}

describe('o teclado de números', () => {
  it('só tem dígitos, apagar e UM botão de enviar', async () => {
    const aoEnviar = jest.fn();
    await render(
      <TecladoDeNumeros aoDigitar={jest.fn()} aoApagar={jest.fn()} aoEnviar={aoEnviar} rotuloEnviar="Registrar" />,
    );

    for (const d of '0123456789') expect(screen.getByLabelText(`Tecla ${d}`)).toBeTruthy();
    expect(screen.getByLabelText('Apagar')).toBeTruthy();
    // 10 dígitos + apagar + enviar: nada de vírgula, ponto ou letra.
    expect(screen.getAllByRole('button')).toHaveLength(12);
    await fireEvent.press(screen.getByLabelText('Registrar'));
    expect(aoEnviar).toHaveBeenCalledTimes(1);
  });

  it('o enviar desligado não dispara', async () => {
    const aoEnviar = jest.fn();
    await render(
      <TecladoDeNumeros aoDigitar={jest.fn()} aoApagar={jest.fn()} aoEnviar={aoEnviar} rotuloEnviar="OK" enviarDesligado />,
    );

    await fireEvent.press(screen.getByLabelText('OK'));

    expect(aoEnviar).not.toHaveBeenCalled();
  });
});

describe('o teclado de letras', () => {
  it('tem as 26 letras, espaço e apagar — e nenhum dígito', async () => {
    await render(
      <TecladoDeLetras aoDigitar={jest.fn()} aoApagar={jest.fn()} aoEnviar={jest.fn()} rotuloEnviar="Pronto" />,
    );

    for (const letra of 'abcdefghijklmnopqrstuvwxyz') expect(screen.getByLabelText(`Tecla ${letra}`)).toBeTruthy();
    expect(screen.getByLabelText('Espaço')).toBeTruthy();
    expect(screen.getByLabelText('Apagar')).toBeTruthy();
    expect(screen.queryByLabelText('Tecla 1')).toBeNull();
  });

  it('a tecla de acentos troca para á, ã, ç… e volta', async () => {
    const aoDigitar = jest.fn();
    await render(
      <TecladoDeLetras aoDigitar={aoDigitar} aoApagar={jest.fn()} aoEnviar={jest.fn()} rotuloEnviar="Pronto" />,
    );

    await fireEvent.press(screen.getByLabelText('Acentos'));
    await fireEvent.press(screen.getByLabelText('Tecla ã'));
    await fireEvent.press(screen.getByLabelText('Tecla ç'));
    await fireEvent.press(screen.getByLabelText('Letras'));

    expect(aoDigitar.mock.calls.map((c) => c[0])).toEqual(['ã', 'ç']);
    expect(screen.getByLabelText('Tecla q')).toBeTruthy();
  });

  it('a maiúscula vale para UMA letra só', async () => {
    const aoDigitar = jest.fn();
    await render(
      <TecladoDeLetras aoDigitar={aoDigitar} aoApagar={jest.fn()} aoEnviar={jest.fn()} rotuloEnviar="Pronto" />,
    );

    await fireEvent.press(screen.getByLabelText('Maiúscula'));
    await fireEvent.press(screen.getByLabelText('Tecla s'));
    await fireEvent.press(screen.getByLabelText('Tecla e'));

    expect(aoDigitar.mock.calls.map((c) => c[0])).toEqual(['S', 'e']);
  });
});

describe('o campo que abre o teclado', () => {
  it('mostra o que está sendo digitado por cima do teclado', async () => {
    await render(<Campo tipo="letras" />);
    await abrir();

    await fireEvent.press(screen.getByLabelText('Tecla o'));
    await fireEvent.press(screen.getByLabelText('Tecla i'));

    expect(screen.getByLabelText('Campo de teste, digitado')).toBeTruthy();
    expect(screen.getAllByText('oi').length).toBeGreaterThan(0);
  });

  it('apagar tira a última letra', async () => {
    await render(<Campo tipo="letras" />);
    await abrir();
    await fireEvent.press(screen.getByLabelText('Tecla o'));
    await fireEvent.press(screen.getByLabelText('Tecla i'));

    await fireEvent.press(screen.getByLabelText('Apagar'));

    expect(screen.getAllByText('o').length).toBeGreaterThan(0);
  });

  it('a senha aparece em bolinhas, no campo e na folha', async () => {
    await render(<Campo tipo="numeros" mascarar />);
    await abrir();

    await fireEvent.press(screen.getByLabelText('Tecla 1'));
    await fireEvent.press(screen.getByLabelText('Tecla 2'));
    await fireEvent.press(screen.getByLabelText('Tecla 3'));

    expect(screen.queryByText('123')).toBeNull();
    expect(screen.getAllByText('•••').length).toBeGreaterThan(0);
  });

  it('respeita o tamanho máximo', async () => {
    await render(<Campo tipo="numeros" maxLength={3} />);
    await abrir();

    for (const d of '12345') await fireEvent.press(screen.getByLabelText(`Tecla ${d}`));

    expect(screen.getAllByText('123').length).toBeGreaterThan(0);
    expect(screen.queryByText('12345')).toBeNull();
  });

  it('"Pronto" fecha a folha e o valor fica no campo', async () => {
    await render(<Campo tipo="letras" />);
    await abrir();
    await fireEvent.press(screen.getByLabelText('Tecla a'));

    await fireEvent.press(screen.getByLabelText('Pronto'));

    expect(screen.queryByLabelText('Tecla a')).toBeNull();
    expect(screen.getByText('a')).toBeTruthy();
  });
});

/**
 * Formatação puramente textual de valores em reais vindos do Núcleo.
 *
 * ZERO matemática e ZERO Firebase: recebe a string decimal exata do servidor
 * (ex.: `"38.00"`, `"1234.50"`) e devolve em formato brasileiro (`"R$ 38,00"`,
 * `"R$ 1.234,50"`).
 */

export function formatarReais(valor: string): string {
  const limpo = valor.trim();
  const negativo = limpo.startsWith('-');
  const semSinal = negativo ? limpo.slice(1) : limpo;
  const [inteiroBruto = '0', centavosBruto = '00'] = semSinal.split(/[.,]/);
  const inteiro = inteiroBruto.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const centavos = centavosBruto.padEnd(2, '0').slice(0, 2);
  return `${negativo ? '- ' : ''}R$ ${inteiro},${centavos}`;
}

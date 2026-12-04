/**
 * Os ícones de traço do app do dono.
 *
 * Desenhados aqui, em SVG, e não um pacote de ícones: formas simples na grade
 * 24×24 com traço limpo, sem inflar dependências (`mobile/README.md`).
 *
 * Só o lado do dono importa este arquivo: o celular do garçom não carrega o
 * `react-native-svg`.
 */

import Svg, { Circle, Path, Rect } from 'react-native-svg';

export type NomeDoIcone =
  | 'inicio'
  | 'tendencia'
  | 'financeiro'
  | 'menu'
  | 'sino'
  | 'lampada'
  | 'produtos'
  | 'pessoas'
  | 'horarios'
  | 'atualizar'
  | 'calendario'
  | 'seta'
  | 'voltar'
  | 'pix'
  | 'cartao'
  | 'dinheiro'
  | 'email'
  | 'sair'
  | 'conferido'
  | 'alerta'
  | 'consumo'
  | 'pedido'
  | 'desempenho';

type Props = { nome: NomeDoIcone; cor: string; tamanho?: number; espessura?: number };

export function Icone({ nome, cor, tamanho = 22, espessura = 1.8 }: Props) {
  const traco = {
    stroke: cor,
    strokeWidth: espessura,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    fill: 'none',
  };
  return (
    <Svg width={tamanho} height={tamanho} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {desenho(nome, traco)}
    </Svg>
  );
}

type Traco = {
  stroke: string;
  strokeWidth: number;
  strokeLinecap: 'round';
  strokeLinejoin: 'round';
  fill: string;
};

function desenho(nome: NomeDoIcone, t: Traco) {
  switch (nome) {
    case 'inicio':
      return (
        <>
          <Path {...t} d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z" />
          <Path {...t} d="M9.5 20.5V14h5v6.5" />
        </>
      );
    case 'tendencia':
      return (
        <>
          <Path {...t} d="M3.5 16.5 9.5 10.5l4 4 7-7" />
          <Path {...t} d="M15.5 7.5h5v5" />
        </>
      );
    case 'financeiro':
      return (
        <>
          <Circle {...t} cx="12" cy="12" r="8.5" />
          <Path {...t} d="M12 7v10" />
          <Path {...t} d="M14.8 9.4c-.5-.8-1.5-1.3-2.8-1.3-1.5 0-2.6.8-2.6 1.9 0 1.2 1 1.7 2.6 2 1.7.3 2.8.8 2.8 2.1 0 1.2-1.1 2-2.8 2-1.4 0-2.5-.6-3-1.5" />
        </>
      );
    case 'menu':
      return (
        <>
          <Path {...t} d="M4.5 7h15" />
          <Path {...t} d="M4.5 12h15" />
          <Path {...t} d="M4.5 17h15" />
        </>
      );
    case 'sino':
      return (
        <>
          <Path {...t} d="M18 15.5V10a6 6 0 1 0-12 0v5.5L4.5 17.5h15z" />
          <Path {...t} d="M10 19.5a2 2 0 0 0 4 0" />
        </>
      );
    case 'lampada':
      return (
        <>
          <Path {...t} d="M9 18h6M10 21h4" />
          <Path {...t} d="M9.5 15c0-1.6-2.5-2.6-2.5-5.5a5 5 0 1 1 10 0c0 2.9-2.5 3.9-2.5 5.5z" />
        </>
      );
    case 'produtos':
      return (
        <>
          <Path {...t} d="M12 3.5 19.5 7.5v9L12 20.5 4.5 16.5v-9z" />
          <Path {...t} d="M4.5 7.5 12 11.5l7.5-4M12 11.5v9" />
        </>
      );
    case 'pessoas':
      return (
        <>
          <Circle {...t} cx="9" cy="8.5" r="3.5" />
          <Path {...t} d="M3 19.5c.6-3.2 3-5 6-5s5.4 1.8 6 5" />
          <Path {...t} d="M15.5 5.3a3.5 3.5 0 0 1 0 6.4M18 14.8c1.6.8 2.7 2.5 3 4.7" />
        </>
      );
    case 'desempenho':
      return (
        <>
          <Path {...t} d="M4 20V4" />
          <Path {...t} d="M4 20h16" />
          <Path {...t} d="M8 16v-4M12 16V8M16 16v-6" />
          <Path {...t} d="m7 8 4-3 3 2 5-4" />
        </>
      );
    case 'horarios':
      return (
        <>
          <Circle {...t} cx="12" cy="12" r="8.5" />
          <Path {...t} d="M12 7.5V12l3 2" />
        </>
      );
    case 'atualizar':
      return (
        <>
          <Path {...t} d="M19.5 12a7.5 7.5 0 0 1-13 5.1M4.5 12a7.5 7.5 0 0 1 13-5.1" />
          <Path {...t} d="M17.5 3.5v3.4h-3.4M6.5 20.5v-3.4h3.4" />
        </>
      );
    case 'calendario':
      return (
        <>
          <Rect {...t} x="4" y="5.5" width="16" height="14.5" rx="2" />
          <Path {...t} d="M4 10h16M8.5 3.5v4M15.5 3.5v4" />
          <Path {...t} d="M8 13.5h.01M12 13.5h.01M16 13.5h.01M8 16.5h.01M12 16.5h.01" />
        </>
      );
    case 'seta':
      return <Path {...t} d="m9.5 6 6 6-6 6" />;
    case 'voltar':
      return <Path {...t} d="m14.5 6-6 6 6 6" />;
    case 'pix':
      return (
        <>
          <Rect {...t} x="4" y="4" width="6" height="6" rx="1" />
          <Rect {...t} x="14" y="4" width="6" height="6" rx="1" />
          <Rect {...t} x="4" y="14" width="6" height="6" rx="1" />
          <Path {...t} d="M14 14h2.5v2.5M20 14v.01M14 20h.01M17 20h3v-3" />
        </>
      );
    case 'cartao':
      return (
        <>
          <Rect {...t} x="3.5" y="6" width="17" height="12" rx="2" />
          <Path {...t} d="M3.5 10h17M7 14.5h3" />
        </>
      );
    case 'dinheiro':
      return (
        <>
          <Rect {...t} x="3" y="7" width="18" height="10" rx="1.5" />
          <Circle {...t} cx="12" cy="12" r="2" />
          <Path {...t} d="M6.5 12h.01M17.5 12h.01" />
        </>
      );
    case 'email':
      return (
        <>
          <Rect {...t} x="3.5" y="5.5" width="17" height="13" rx="2" />
          <Path {...t} d="m4 7 8 6 8-6" />
        </>
      );
    case 'sair':
      return (
        <>
          <Path {...t} d="M10 4.5H6A1.5 1.5 0 0 0 4.5 6v12A1.5 1.5 0 0 0 6 19.5h4" />
          <Path {...t} d="M14 8l4 4-4 4M18 12H9.5" />
        </>
      );
    case 'conferido':
      return (
        <>
          <Circle {...t} cx="12" cy="12" r="8.5" />
          <Path {...t} d="m8.5 12.2 2.4 2.3 4.6-4.8" />
        </>
      );
    case 'alerta':
      return (
        <>
          <Path {...t} d="M12 4 21 19.5H3z" />
          <Path {...t} d="M12 10v4M12 17h.01" />
        </>
      );
    case 'pedido':
      // Prancheta com linhas: a comanda do garçom.
      return (
        <>
          <Rect {...t} x="5.5" y="4.5" width="13" height="16" rx="2" />
          <Path {...t} d="M9.5 3.5h5v2.5h-5zM9 11h6M9 14.5h6M9 18h3.5" />
        </>
      );
    case 'consumo':
      return (
        <>
          <Path {...t} d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z" />
          <Path {...t} d="M16 10.5h1.5a2.5 2.5 0 0 1 0 5H15.6M8 3.5v2.5M11 3.5v2.5" />
        </>
      );
  }
}

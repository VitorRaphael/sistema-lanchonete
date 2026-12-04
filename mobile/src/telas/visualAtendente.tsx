/**
 * O visual das telas do atendente (Salão, Mesa, Conta, Pagamento, Confirmação)
 * no tema claro creme/bege (redesign 2026-11-22).
 *
 * Só estrutura e estilo: nada aqui conhece rede, dinheiro ou regra do contrato.
 * Os ícones são SVG desenhados à mão (grade 24x24, traço 1,8), sem dependências
 * extras de biblioteca de ícones.
 */

import { Image, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Path } from 'react-native-svg';

import { Toque } from '../ui';

export const visual = {
  fundo: '#F4F6F9',
  superficie: '#FFFFFF',
  cartao: '#FFFFFF',
  cartaoNoPedido: '#DBEAFE',
  controle: '#E8EDF3',
  borda: '#DDE3EA',
  texto: '#151821',
  textoFraco: '#5C6270',
  acento: '#2563EB',
  acentoTexto: '#FFFFFF',
  acentoDestaque: '#1D4ED8',
  acentoBordaSuave: 'rgba(37, 99, 235, 0.45)',
  livre: '#16A34A',
  livreFundo: '#DCFCE7',
  livreTexto: '#15803D',
  livreBorda: '#93D9B1',
  ocupada: '#DC2626',
  ocupadaFundo: '#FEF2F2',
  ocupadaPilula: '#FDE8E8',
  ocupadaBorda: '#EF4444',
  ocupadaTexto: '#991B1B',
  ocupadaTag: '#B91C1C',
  aviso: '#B45309',
  avisoFundo: '#FEF9E7',
  roxo: '#0F766E',
  azul: '#2563EB',
  raio: 16,
} as const;

/** Números de mesa, quantidades e valores não podem "dançar" de largura. */
export const numerosTabulares = { fontVariant: ['tabular-nums' as const] };

type IconeProps = { cor: string; tamanho?: number };

function Tela({ tamanho = 20, children }: { tamanho?: number; children: React.ReactNode }) {
  return (
    <Svg width={tamanho} height={tamanho} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {children}
    </Svg>
  );
}

const traco = (cor: string) => ({
  stroke: cor,
  strokeWidth: 1.8,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  fill: 'none',
});

export function IconeBusca({ cor, tamanho = 16 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Circle cx={11} cy={11} r={7} {...traco(cor)} />
      <Path d="M20 20l-3.5-3.5" {...traco(cor)} />
    </Tela>
  );
}

/** Porta com seta saindo para a direita. */
export function IconeSair({ cor, tamanho = 22 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Path d="M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4" {...traco(cor)} />
      <Path d="M16 8l4 4-4 4" {...traco(cor)} />
      <Path d="M20 12H9" {...traco(cor)} />
    </Tela>
  );
}

export function IconeVoltar({ cor, tamanho = 24 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Path d="M19 12H5" {...traco(cor)} />
      <Path d="M11 6l-6 6 6 6" {...traco(cor)} />
    </Tela>
  );
}

export function IconeMais({ cor, tamanho = 20 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Path d="M12 5v14M5 12h14" {...traco(cor)} />
    </Tela>
  );
}

export function IconeMenos({ cor, tamanho = 20 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Path d="M5 12h14" {...traco(cor)} />
    </Tela>
  );
}

export function IconeSetaCima({ cor, tamanho = 18 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Path d="M6 15l6-6 6 6" {...traco(cor)} />
    </Tela>
  );
}

/** Visto dentro de um círculo: a forma de pagamento escolhida. */
export function IconeCheck({ cor, tamanho = 18 }: IconeProps) {
  return (
    <Tela tamanho={tamanho}>
      <Circle cx={12} cy={12} r={9} {...traco(cor)} />
      <Path d="M8 12.5l2.7 2.7L16 9.8" {...traco(cor)} />
    </Tela>
  );
}

/** A foto que o dono cadastrou no PDV; sem ela, o quadrado liso. */
export function MiniaturaDoProduto({ base64, tamanho = 56 }: { base64?: string; tamanho?: number }) {
  const caixa = { width: tamanho, height: tamanho, borderRadius: tamanho > 40 ? 12 : 8 };
  if (base64) {
    return (
      <Image
        source={{ uri: `data:image/jpeg;base64,${base64}` }}
        accessibilityIgnoresInvertColors
        style={[caixa, estilos.miniatura]}
      />
    );
  }
  return <View style={[caixa, estilos.miniatura]} />;
}

/** A pílula de filtro/categoria: compacta, nunca quebra linha, nunca encolhe. */
export function PilulaNova({
  rotulo,
  ativa,
  aoTocar,
}: {
  rotulo: string;
  ativa: boolean;
  aoTocar: () => void;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityState={{ selected: ativa }}
      vibrar={false}
      onPress={aoTocar}
      style={[estilos.pilula, ativa && estilos.pilulaAtiva]}
    >
      <Text numberOfLines={1} style={[estilos.pilulaTexto, ativa && estilos.pilulaTextoAtiva]}>
        {rotulo}
      </Text>
    </Toque>
  );
}

const estilos = StyleSheet.create({
  miniatura: {
    backgroundColor: visual.controle,
    borderWidth: 1,
    borderColor: visual.borda,
    flexShrink: 0,
  },
  pilula: {
    height: 36,
    paddingHorizontal: 15,
    justifyContent: 'center',
    borderRadius: 999,
    borderWidth: 1,
    borderColor: visual.borda,
    backgroundColor: visual.controle,
    flexShrink: 0,
  },
  pilulaAtiva: { backgroundColor: visual.acento, borderColor: visual.acento },
  pilulaTexto: { color: visual.textoFraco, fontSize: 14, fontWeight: '600' },
  pilulaTextoAtiva: { color: visual.acentoTexto, fontWeight: '700' },
});

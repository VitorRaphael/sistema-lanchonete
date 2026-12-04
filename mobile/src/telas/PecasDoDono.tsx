/**
 * As peças do design system do app do dono (redesign 2026-11-22):
 * cabeçalho da loja com emblema oficial da marca, seletor segmentado lavanda,
 * cartões brancos elevados com sombra sutil, selos de variação, avatar, barra e linha de lista.
 * Todas as telas do dono montam com elas para manter unidade visual absoluta.
 *
 * Nada aqui conhece dinheiro: valores chegam prontos, como texto.
 */

import { ReactNode, createContext, useContext } from 'react';
import { ActivityIndicator, Image, Platform, StyleProp, StyleSheet, Text, View, ViewStyle } from 'react-native';

import { cores } from '../dono/tema';
import { iniciais } from '../dono/formato';
import { FotosDoCardapio, chaveDoNome } from '../dono/fotos';
import { Toque } from '../ui';
import { Icone } from './Icone';

export const RAIO = 18;

/** Sombra suave e uniforme para cartões brancos sobre o fundo creme quente. */
export const sombraSuave: ViewStyle = Platform.select({
  ios: {
    shadowColor: cores.sombra,
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.06,
    shadowRadius: 10,
  },
  android: {
    elevation: 2,
  },
  default: {
    shadowColor: cores.sombra,
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.06,
    shadowRadius: 10,
  },
}) as ViewStyle;

/** O nome da loja, publicado pelo PDV; a casca entrega, o cabeçalho lê. */
export const LojaContexto = createContext<string>('');

/**
 * Emblema oficial da marca Scooby Lanches.
 */
export function EmblemaDaLoja({ nome = 'Lanchonete', tamanho = 48 }: { nome?: string; tamanho?: number }) {
  const raio = Math.round(tamanho * 0.2);
  return (
    <View
      style={[estilos.emblemaBox, sombraSuave, { width: tamanho, height: tamanho, borderRadius: raio }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <Image
        source={require('../../assets/logo.png')}
        resizeMode="contain"
        accessibilityLabel={nome}
        accessibilityIgnoresInvertColors
        style={{ width: tamanho, height: tamanho, borderRadius: raio }}
      />
    </View>
  );
}

/**
 * Cabeçalho principal do Dashboard: emblema da marca à esquerda, nome da loja
 * em dourado com a linha "Última atualização" logo abaixo, e sino de alertas
 * com indicador laranja à direita.
 */
export function CabecalhoDaLoja({
  atualizacao,
  temAlertas = false,
  aoTocarSino,
}: {
  atualizacao: string;
  temAlertas?: boolean;
  aoTocarSino?: () => void;
}) {
  const loja = useContext(LojaContexto);
  const nome = loja || 'Sua loja';
  return (
    <View style={estilos.cabecalhoLoja}>
      <EmblemaDaLoja nome={nome} tamanho={48} />
      <View style={estilos.cabecalhoMeio}>
        <Text accessibilityRole="header" numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.75} style={estilos.lojaTitulo}>
          {nome}
        </Text>
        <Text style={estilos.cabecalhoSub} numberOfLines={1} accessibilityLiveRegion="polite">
          {atualizacao}
        </Text>
      </View>
      {aoTocarSino ? (
        <Toque
          accessibilityRole="button"
          accessibilityLabel={temAlertas ? 'Ver alertas e insights' : 'Insights da loja'}
          onPress={aoTocarSino}
          hitSlop={10}
          style={estilos.botaoSino}
        >
          <Icone nome="sino" cor={cores.textoFraco} tamanho={22} espessura={1.9} />
          {temAlertas ? <View style={estilos.sinoPonto} /> : null}
        </Toque>
      ) : null}
    </View>
  );
}

export function TituloDaTela({ titulo, apoio }: { titulo: string; apoio?: string | null }) {
  return (
    <View style={estilos.tituloBloco}>
      <Text accessibilityRole="header" style={estilos.titulo}>
        {titulo}
      </Text>
      {apoio ? <Text style={estilos.apoio}>{apoio}</Text> : null}
    </View>
  );
}

/**
 * Seletor segmentado em pílula lavanda (Hoje · Ontem · Semana · Mês),
 * seguindo o padrão visual da tela de Dashboard.
 */
export function Segmentado<T extends string>({
  opcoes,
  valor,
  aoEscolher,
}: {
  opcoes: readonly { id: T; rotulo: string }[];
  valor: T;
  aoEscolher: (id: T) => void;
}) {
  return (
    <View style={estilos.segmentado} accessibilityRole="tablist">
      {opcoes.map((o) => {
        const ativa = o.id === valor;
        return (
          <Toque
            key={o.id}
            accessibilityRole="tab"
            accessibilityState={{ selected: ativa }}
            accessibilityLabel={o.rotulo}
            onPress={() => aoEscolher(o.id)}
            style={[estilos.segmento, ativa && estilos.segmentoAtivo]}
          >
            <Text style={[estilos.segmentoTexto, ativa && estilos.segmentoTextoAtivo]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8}>
              {o.rotulo}
            </Text>
          </Toque>
        );
      })}
    </View>
  );
}

/** A pílula de filtro (Todas · Canceladas · cargos): lavanda/laranja suave quando escolhida. */
export function Filtro({ rotulo, ativo, aoTocar }: { rotulo: string; ativo: boolean; aoTocar: () => void }) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityState={{ selected: ativo }}
      onPress={aoTocar}
      style={[estilos.filtro, ativo && estilos.filtroAtivo]}
    >
      <Text style={[estilos.filtroTexto, ativo && estilos.filtroTextoAtivo]}>{rotulo}</Text>
    </Toque>
  );
}

export function VerMais({ aoTocar, rotulo = 'Ver mais' }: { aoTocar: () => void; rotulo?: string }) {
  return (
    <Toque accessibilityRole="link" accessibilityLabel={rotulo} onPress={aoTocar} hitSlop={10} style={estilos.verMais}>
      <Text style={estilos.verMaisTexto}>{rotulo}</Text>
      <Icone nome="seta" cor={cores.destaque} tamanho={15} espessura={2.1} />
    </Toque>
  );
}

/** Título de seção fora de cartão ("Análise de Hoje", "Contexto e Insights", "Mais vendidos"). */
export function Secao({ titulo, aoVerMais, direita, children }: { titulo: string; aoVerMais?: () => void; direita?: ReactNode; children: ReactNode }) {
  return (
    <View style={estilos.secao}>
      <View style={estilos.secaoTopo}>
        <Text style={estilos.secaoTitulo}>{titulo}</Text>
        {direita ?? (aoVerMais ? <VerMais aoTocar={aoVerMais} /> : null)}
      </View>
      {children}
    </View>
  );
}

export function CartaoBranco({
  children,
  style,
  semRecheio = false,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  /** `true` para listas: as linhas cuidam do próprio espaço e do divisor. */
  semRecheio?: boolean;
}) {
  return <View style={[estilos.cartao, sombraSuave, !semRecheio && estilos.cartaoRecheio, style]}>{children}</View>;
}

/** Cabeçalho dentro do cartão: "Vendas ............ Ver mais >". */
export function TopoDoCartao({ titulo, direita }: { titulo: ReactNode; direita?: ReactNode }) {
  return (
    <View style={estilos.topoDoCartao}>
      {typeof titulo === 'string' ? <Text style={estilos.cartaoTitulo}>{titulo}</Text> : titulo}
      {direita}
    </View>
  );
}

/** Pílula compacta de variação (verde para alta, vermelha para queda, pedra para neutro). */
export function SeloVariacao({
  texto,
  tom = 'neutro',
}: {
  texto: string;
  tom?: 'sucesso' | 'perigo' | 'neutro';
}) {
  const fundo = tom === 'sucesso' ? cores.sucessoSuave : tom === 'perigo' ? cores.perigoSuave : cores.superficie2;
  const corTexto = tom === 'sucesso' ? cores.sucesso : tom === 'perigo' ? cores.perigo : cores.textoFraco;
  return (
    <View style={[estilos.seloVariacao, { backgroundColor: fundo }]}>
      <Text style={[estilos.seloVariacaoTexto, { color: corTexto }]} numberOfLines={1}>
        {texto}
      </Text>
    </View>
  );
}

/** O círculo suave com a inicial. Com `posicao`, o selo do ranking. */
export function Avatar({
  nome,
  tamanho = 40,
  posicao,
  forma = 'circulo',
}: {
  nome: string;
  tamanho?: number;
  posicao?: number;
  forma?: 'circulo' | 'quadrado';
}) {
  return (
    <View style={{ width: tamanho, height: tamanho }}>
      <View
        style={[
          estilos.avatar,
          { width: tamanho, height: tamanho, borderRadius: forma === 'circulo' ? tamanho / 2 : tamanho * 0.28 },
        ]}
      >
        <Text style={[estilos.avatarTexto, { fontSize: Math.round(tamanho * 0.38) }]}>{iniciais(nome, 1)}</Text>
      </View>
      {posicao !== undefined ? (
        <View style={estilos.posicao}>
          <Text style={estilos.posicaoTexto}>{posicao}</Text>
        </View>
      ) : null}
    </View>
  );
}

/** As fotos do cardápio que o PDV publicou (nome normalizado → imagem). Vazio até chegarem. */
export const FotosContexto = createContext<FotosDoCardapio>({});

/**
 * O avatar de um PRODUTO: a foto que o dono cadastrou no PDV, quando existe, e a inicial
 * quando não. Mesma forma e tamanho do `Avatar`, então a linha não muda de altura.
 */
export function AvatarDeProduto({
  nome,
  tamanho = 40,
  posicao,
  forma = 'circulo',
}: {
  nome: string;
  tamanho?: number;
  posicao?: number;
  forma?: 'circulo' | 'quadrado';
}) {
  const foto = useContext(FotosContexto)[chaveDoNome(nome)];
  if (!foto) return <Avatar nome={nome} tamanho={tamanho} posicao={posicao} forma={forma} />;
  return (
    <View style={{ width: tamanho, height: tamanho }}>
      <Image
        source={{ uri: foto }}
        accessibilityIgnoresInvertColors
        style={{
          width: tamanho,
          height: tamanho,
          borderRadius: forma === 'circulo' ? tamanho / 2 : tamanho * 0.28,
          backgroundColor: cores.superficie2,
        }}
      />
      {posicao !== undefined ? (
        <View style={estilos.posicao}>
          <Text style={estilos.posicaoTexto}>{posicao}</Text>
        </View>
      ) : null}
    </View>
  );
}

/** Barra de 0 a 100, com a largura que o PDV mandou. */
export function Barra({ largura, cor = cores.acento, altura = 6 }: { largura: number; cor?: string; altura?: number }) {
  const segura = Math.min(100, Math.max(0, largura));
  return (
    <View style={[estilos.trilho, { height: altura, borderRadius: altura / 2 }]}>
      <View style={{ width: `${segura}%`, height: altura, borderRadius: altura / 2, backgroundColor: cor }} />
    </View>
  );
}

/** Uma linha de lista dentro de cartão, com divisor embaixo (menos na última). */
export function LinhaDaLista({
  children,
  ultima = false,
  aoTocar,
  rotulo,
  style,
}: {
  children: ReactNode;
  ultima?: boolean;
  aoTocar?: () => void;
  rotulo?: string;
  style?: StyleProp<ViewStyle>;
}) {
  const estilo = [estilos.linha, !ultima && estilos.linhaDivisor, style];
  if (aoTocar === undefined) return <View style={estilo}>{children}</View>;
  return (
    <Toque accessibilityRole="button" accessibilityLabel={rotulo} onPress={aoTocar} vibrar={false} style={estilo}>
      {children}
    </Toque>
  );
}

/** O círculo suave com ícone (formas de pagamento, ferramentas). */
export function Medalhao({
  children,
  tamanho = 40,
  corFundo = cores.acentoSuave,
}: {
  children: ReactNode;
  tamanho?: number;
  corFundo?: string;
}) {
  return (
    <View style={[estilos.medalhao, { width: tamanho, height: tamanho, borderRadius: tamanho / 2, backgroundColor: corFundo }]}>
      {children}
    </View>
  );
}

export function Vazio({ titulo, texto }: { titulo: string; texto: string }) {
  return (
    <CartaoBranco>
      <Text style={estilos.vazioTitulo}>{titulo}</Text>
      <Text style={estilos.fraco}>{texto}</Text>
    </CartaoBranco>
  );
}

/** "Sem dados" do período: nunca sugere que a loja parou de vender. */
export function SemDadosNoPeriodo() {
  return (
    <Vazio
      titulo="Sem dados neste período"
      texto="Nenhum resumo foi espelhado ainda. Pode não ter havido venda, ou o espelho ainda não subiu. O caixa da loja segue vendendo normalmente."
    />
  );
}

export function Carregando({ texto = 'Carregando…' }: { texto?: string }) {
  return (
    <View style={estilos.carregando}>
      <ActivityIndicator color={cores.acento} />
      <Text style={estilos.fraco}>{texto}</Text>
    </View>
  );
}

export function ErroDeLeitura({ titulo, mensagem }: { titulo: string; mensagem: string }) {
  return (
    <CartaoBranco style={estilos.erro}>
      <View style={estilos.erroTopo}>
        <Icone nome="alerta" cor={cores.perigo} tamanho={18} />
        <Text style={estilos.erroTitulo}>{titulo}</Text>
      </View>
      <Text style={estilos.fraco}>{mensagem}</Text>
    </CartaoBranco>
  );
}

export const textos = StyleSheet.create({
  fraco: { color: cores.textoFraco, fontSize: 13, lineHeight: 19 },
  fraquissimo: { color: cores.textoFraquissimo, fontSize: 12 },
  nome: { color: cores.texto, fontSize: 15, fontWeight: '600' },
  valor: { color: cores.texto, fontSize: 15, fontWeight: '700' },
  aviso: { color: cores.aviso, fontSize: 13, lineHeight: 19 },
});

const estilos = StyleSheet.create({
  emblemaBox: { alignItems: 'center', justifyContent: 'center' },
  cabecalhoLoja: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingTop: 2,
    paddingBottom: 2,
  },
  cabecalhoMeio: { flex: 1, gap: 2, minWidth: 0 },
  lojaTitulo: {
    color: cores.douradoMarca,
    fontSize: 18,
    fontWeight: '900',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
    textShadowColor: cores.douradoBorda,
    textShadowOffset: { width: 0.8, height: 1 },
    textShadowRadius: 1,
  },
  cabecalhoSub: { color: cores.textoFraco, fontSize: 11.5, fontWeight: '500' },
  botaoSino: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sinoPonto: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: cores.acento,
    borderWidth: 1.5,
    borderColor: cores.fundo,
  },

  tituloBloco: { gap: 3 },
  titulo: { color: cores.texto, fontSize: 28, fontWeight: '800', letterSpacing: -0.6 },
  apoio: { color: cores.textoFraco, fontSize: 14, lineHeight: 20 },

  segmentado: {
    flexDirection: 'row',
    backgroundColor: cores.lavandaFundo,
    borderRadius: 999,
    padding: 4,
    gap: 2,
  },
  segmento: {
    flex: 1,
    minHeight: 38,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 6,
  },
  segmentoAtivo: {
    backgroundColor: cores.lavanda,
  },
  segmentoTexto: { color: cores.textoFraco, fontSize: 13.5, fontWeight: '600' },
  segmentoTextoAtivo: { color: cores.lavandaTexto, fontWeight: '700' },

  filtro: {
    minHeight: 36,
    paddingHorizontal: 16,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: cores.borda,
    backgroundColor: cores.superficie,
    justifyContent: 'center',
  },
  filtroAtivo: { backgroundColor: cores.lavanda, borderColor: cores.lavanda },
  filtroTexto: { color: cores.textoFraco, fontSize: 14, fontWeight: '600' },
  filtroTextoAtivo: { color: cores.lavandaTexto, fontWeight: '700' },

  verMais: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  verMaisTexto: { color: cores.destaque, fontSize: 13.5, fontWeight: '600' },

  secao: { gap: 12 },
  secaoTopo: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  secaoTitulo: { color: cores.texto, fontSize: 19, fontWeight: '800', letterSpacing: -0.3 },

  cartao: {
    backgroundColor: cores.superficie,
    borderRadius: RAIO,
    borderWidth: 1,
    borderColor: cores.borda,
    overflow: 'hidden',
  },
  cartaoRecheio: { padding: 16, gap: 10 },
  topoDoCartao: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  cartaoTitulo: { color: cores.texto, fontSize: 17, fontWeight: '700' },

  seloVariacao: {
    alignSelf: 'flex-start',
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  seloVariacaoTexto: { fontSize: 12, fontWeight: '700' },

  avatar: { backgroundColor: cores.acentoSuave, alignItems: 'center', justifyContent: 'center' },
  avatarTexto: { color: cores.destaque, fontWeight: '800' },
  posicao: {
    position: 'absolute',
    top: -4,
    left: -4,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    paddingHorizontal: 4,
    backgroundColor: cores.acento,
    alignItems: 'center',
    justifyContent: 'center',
  },
  posicaoTexto: { color: cores.acentoTexto, fontSize: 10, fontWeight: '800' },

  trilho: { flex: 1, backgroundColor: cores.trilho, overflow: 'hidden' },

  linha: { paddingHorizontal: 16, paddingVertical: 14 },
  linhaDivisor: { borderBottomWidth: 1, borderBottomColor: cores.borda },

  medalhao: { alignItems: 'center', justifyContent: 'center' },

  vazioTitulo: { color: cores.texto, fontSize: 16, fontWeight: '700' },
  fraco: { color: cores.textoFraco, fontSize: 13, lineHeight: 19 },
  carregando: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12 },
  erro: { borderColor: cores.perigoBorda, backgroundColor: cores.perigoSuave },
  erroTopo: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  erroTitulo: { color: cores.perigo, fontSize: 15, fontWeight: '700' },

});

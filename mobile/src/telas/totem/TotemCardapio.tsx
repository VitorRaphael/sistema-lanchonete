import { useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';

import { AdicionalDoItem, ProdutoDaVitrine, VitrineTotem } from '../../contrato';
import { Acompanhamento, ItemDoCarrinho, contarItens } from '../../totem/carrinho';
import { formatarReais } from '../../totem/formato';
import { TipoConsumoTotem, temaTotem } from '../../totem/tema';
import { ESPACO_ENTRE_CARTOES, colunasDaGrade, larguraDoCartao, leiauteDoCardapio } from '../../totem/leiaute';
import { complementoDaFolha, indexarComplementos, temEscolhas } from '../../totem/vitrine';
import { FolhaDoProduto } from './FolhaDoProduto';
import { FonteDaFoto, FotoDoProduto } from './FotoDoProduto';
import { SacolaLateral } from './SacolaLateral';

/**
 * O cardápio do totem: as seções da vitrine à esquerda, a grade no meio e a
 * sacola sempre à vista à direita (tablet deitado). Em tela estreita (aparelho
 * em pé) a sacola vira uma barra fixa embaixo que abre por cima, e a grade
 * ganha as colunas que couberem (`totem/leiaute.ts`).
 *
 * Um toque no cartão: se o item tem caixas ("Turbine seu Lanche"), adicional
 * ou combo, abre a folha; se não, já entra na sacola. É o caminho mais curto até o pedido (pesquisa e plano
 * em `docs/app-totem/vitrine-do-totem.md`).
 */

type Props = {
  tipoConsumo: TipoConsumoTotem;
  vitrine: VitrineTotem;
  produtos: Map<number, ProdutoDaVitrine>;
  fonteDaFoto: FonteDaFoto;
  carrinho: ItemDoCarrinho[];
  erro: string | null;
  carregandoPrevia: boolean;
  aoAdicionar: (
    produtoId: number,
    adicionais: AdicionalDoItem[],
    observacao: string,
    acompanhamentos: Acompanhamento[],
  ) => void;
  aoSubstituir: (indice: number, produtoId: number, adicionais: AdicionalDoItem[], observacao: string) => void;
  aoAlterarQuantidade: (indice: number, delta: number) => void;
  aoLimpar: () => void;
  aoFinalizar: () => void;
  aoInteragir: () => void;
  aoPedirSaida: () => void;
};

type Folha = { produto: ProdutoDaVitrine; indice?: number };

export function TotemCardapio({
  tipoConsumo,
  vitrine,
  produtos,
  fonteDaFoto,
  carrinho,
  erro,
  carregandoPrevia,
  aoAdicionar,
  aoSubstituir,
  aoAlterarQuantidade,
  aoLimpar,
  aoFinalizar,
  aoInteragir,
  aoPedirSaida,
}: Props) {
  const [secaoId, setSecaoId] = useState<string | null>(vitrine.secoes[0]?.id ?? null);
  const [filtroId, setFiltroId] = useState<number | null>(null);
  const [folha, setFolha] = useState<Folha | null>(null);
  const [sacolaAberta, setSacolaAberta] = useState(false);
  const [larguraDaGrade, setLarguraDaGrade] = useState(0);
  const { width } = useWindowDimensions();
  const { sacolaFixa, larguraDoTrilho } = leiauteDoCardapio(width);
  const colunas = colunasDaGrade(larguraDaGrade);
  const larguraCartao = larguraDaGrade > 0 ? larguraDoCartao(larguraDaGrade, colunas) : undefined;
  const unidades = contarItens(carrinho);
  const complementos = useMemo(() => indexarComplementos(vitrine), [vitrine]);
  const complementoDe = (produto: ProdutoDaVitrine) => complementoDaFolha(produto, complementos, produtos);

  const secao = vitrine.secoes.find((s) => s.id === secaoId) ?? vitrine.secoes[0] ?? null;
  const filtro = secao?.filtros.find((f) => f.id === filtroId) ?? null;
  const visiveis = useMemo(
    () =>
      (filtro ? filtro.produto_ids : (secao?.produto_ids ?? []))
        .map((id) => produtos.get(id))
        .filter((p): p is ProdutoDaVitrine => p !== undefined),
    [filtro, secao, produtos],
  );

  const quantidadePorProduto = useMemo(() => {
    const mapa = new Map<number, number>();
    for (const item of carrinho) mapa.set(item.produto_id, (mapa.get(item.produto_id) ?? 0) + item.quantidade);
    return mapa;
  }, [carrinho]);

  const rotuloConsumo = tipoConsumo === 'LOCAL' ? '🍽️ No local' : '🛍️ Para levar';

  function tocarProduto(produto: ProdutoDaVitrine) {
    aoInteragir();
    if (temEscolhas(produto, complementoDe(produto))) {
      setFolha({ produto });
    } else {
      aoAdicionar(produto.id, [], '', []);
    }
  }

  function editarLinha(indice: number) {
    const linha = carrinho[indice];
    const produto = linha ? produtos.get(linha.produto_id) : undefined;
    if (produto) setFolha({ produto, indice });
  }

  const linhaEditada = folha?.indice !== undefined ? carrinho[folha.indice] : undefined;

  return (
    <View style={estilos.tela} onTouchStart={aoInteragir}>
      <View style={[estilos.trilho, { width: larguraDoTrilho }]}>
        <ScrollView contentContainerStyle={estilos.listaSecoes} showsVerticalScrollIndicator={false}>
          {vitrine.secoes.map((s) => {
            const ativa = s.id === secao?.id;
            return (
              <Pressable
                key={s.id}
                accessibilityRole="button"
                accessibilityState={{ selected: ativa }}
                accessibilityLabel={`Seção ${s.nome}`}
                onPress={() => {
                  aoInteragir();
                  setSecaoId(s.id);
                  setFiltroId(null);
                }}
                style={[estilos.botaoSecao, ativa && estilos.botaoSecaoAtivo]}
              >
                <Text
                  style={[estilos.textoSecao, larguraDoTrilho < 200 && estilos.textoSecaoEstreito, ativa && estilos.textoSecaoAtivo]}
                  numberOfLines={2}
                >
                  {s.nome}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      <View style={estilos.centro}>
        {/* A saída do quiosque: 5 s pressionando o título da seção. */}
        <Pressable accessibilityLabel="Área administrativa" delayLongPress={5000} onLongPress={aoPedirSaida}>
          <Text style={estilos.tituloSecao}>{secao?.nome ?? 'Cardápio'}</Text>
        </Pressable>
        {secao && secao.filtros.length > 1 ? (
          // Os filtros ficam numa linha só e rolam de lado (pedido do Vitor,
          // 2026-12-01): quebrar linha empurrava a grade para baixo e
          // desalinhava o topo da tela.
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            style={estilos.faixaFiltros}
            contentContainerStyle={estilos.filtros}
          >
            {[{ id: null, nome: 'Todos' }, ...secao.filtros].map((f) => {
              const ativo = f.id === (filtro?.id ?? null);
              return (
                <Pressable
                  key={f.id ?? 'todos'}
                  accessibilityRole="button"
                  accessibilityState={{ selected: ativo }}
                  accessibilityLabel={`Filtro ${f.nome}`}
                  onPress={() => {
                    aoInteragir();
                    setFiltroId(f.id);
                  }}
                  style={[estilos.chip, ativo && estilos.chipAtivo]}
                >
                  <Text style={[estilos.textoChip, ativo && estilos.textoChipAtivo]}>{f.nome}</Text>
                </Pressable>
              );
            })}
          </ScrollView>
        ) : null}

        <FlatList
          key={`${secao?.id}-${filtro?.id ?? 'todos'}-${colunas}`}
          data={visiveis}
          keyExtractor={(p) => String(p.id)}
          numColumns={colunas}
          onLayout={(e) => setLarguraDaGrade(Math.floor(e.nativeEvent.layout.width))}
          columnWrapperStyle={colunas > 1 ? estilos.linhaGrade : undefined}
          contentContainerStyle={estilos.grade}
          renderItem={({ item }) => {
            const naSacola = quantidadePorProduto.get(item.id) ?? 0;
            const escolhas = temEscolhas(item, complementoDe(item));
            return (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Adicionar ${item.nome}`}
                onPress={() => tocarProduto(item)}
                style={({ pressed }) => [
                  estilos.cartao,
                  larguraCartao !== undefined ? { width: larguraCartao } : estilos.cartaoSemMedida,
                  pressed && estilos.cartaoPressionado,
                ]}
              >
                <FotoDoProduto produto={item} fonteDaFoto={fonteDaFoto} estilo={estilos.foto} />
                {naSacola > 0 ? (
                  <View style={estilos.selo}>
                    <Text style={estilos.textoSelo}>{naSacola}</Text>
                  </View>
                ) : null}
                {item.combos.length > 0 ? (
                  <View style={estilos.seloCombo}>
                    <Text style={estilos.textoSeloCombo}>Tem combo</Text>
                  </View>
                ) : null}
                <View style={estilos.textoCartao}>
                  <Text style={estilos.nome} numberOfLines={2}>
                    {item.nome}
                  </Text>
                  {item.descricao ? (
                    <Text style={estilos.descricao} numberOfLines={1}>
                      {item.descricao}
                    </Text>
                  ) : null}
                  <View style={estilos.rodapeCartao}>
                    <Text style={estilos.preco} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.7}>
                      {formatarReais(item.preco)}
                    </Text>
                    <View style={estilos.mais}>
                      <Text style={estilos.textoMais}>{escolhas ? '›' : '+'}</Text>
                    </View>
                  </View>
                </View>
              </Pressable>
            );
          }}
        />

        {!sacolaFixa ? (
          <View style={estilos.barraDoPedido}>
            {erro ? (
              <Text style={estilos.erroDaBarra} numberOfLines={2}>
                {erro}
              </Text>
            ) : null}
            <View style={estilos.linhaDaBarra}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Ver meu pedido"
                onPress={() => {
                  aoInteragir();
                  setSacolaAberta(true);
                }}
                style={estilos.botaoVerPedido}
              >
                <Text style={estilos.textoVerPedido}>{`🛒 Ver pedido (${unidades})`}</Text>
              </Pressable>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Finalizar pedido"
                disabled={carrinho.length === 0 || carregandoPrevia}
                onPress={() => {
                  aoInteragir();
                  aoFinalizar();
                }}
                style={[estilos.botaoFinalizarBarra, (carrinho.length === 0 || carregandoPrevia) && estilos.desligado]}
              >
                <Text style={estilos.textoFinalizarBarra}>
                  {carregandoPrevia ? 'Calculando...' : 'Finalizar →'}
                </Text>
              </Pressable>
            </View>
          </View>
        ) : null}
      </View>

      {sacolaFixa ? (
        <SacolaLateral
          carrinho={carrinho}
          produtos={produtos}
          rotuloConsumo={rotuloConsumo}
          erro={erro}
          carregando={carregandoPrevia}
          aoAlterarQuantidade={aoAlterarQuantidade}
          aoEditar={editarLinha}
          aoLimpar={aoLimpar}
          aoFinalizar={aoFinalizar}
          aoInteragir={aoInteragir}
        />
      ) : null}

      {!sacolaFixa && sacolaAberta && !folha ? (
        <Modal visible transparent animationType="slide" onRequestClose={() => setSacolaAberta(false)}>
          <View style={estilos.fundoSacola} onTouchStart={aoInteragir}>
            <Pressable
              accessibilityLabel="Fechar sacola"
              style={estilos.areaFecharSacola}
              onPress={() => setSacolaAberta(false)}
            />
            <SacolaLateral
              estilo={estilos.sacolaSobreposta}
              carrinho={carrinho}
              produtos={produtos}
              rotuloConsumo={rotuloConsumo}
              erro={erro}
              carregando={carregandoPrevia}
              aoAlterarQuantidade={aoAlterarQuantidade}
              aoEditar={editarLinha}
              aoLimpar={aoLimpar}
              aoFinalizar={() => {
                setSacolaAberta(false);
                aoFinalizar();
              }}
              aoInteragir={aoInteragir}
              aoFechar={() => setSacolaAberta(false)}
            />
          </View>
        </Modal>
      ) : null}

      {folha ? (
        <FolhaDoProduto
          key={`${folha.produto.id}-${folha.indice ?? 'novo'}`}
          produto={folha.produto}
          produtos={produtos}
          complemento={complementoDe(folha.produto)}
          fonteDaFoto={fonteDaFoto}
          inicial={linhaEditada ? { adicionais: linhaEditada.adicionais, observacao: linhaEditada.observacao } : undefined}
          aoConfirmar={(produtoId, adicionais, observacao, acompanhamentos) => {
            if (folha.indice !== undefined) {
              aoSubstituir(folha.indice, produtoId, adicionais, observacao);
            } else {
              aoAdicionar(produtoId, adicionais, observacao, acompanhamentos);
            }
            setFolha(null);
          }}
          aoCancelar={() => setFolha(null)}
          aoInteragir={aoInteragir}
        />
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, flexDirection: 'row', backgroundColor: temaTotem.fundo },
  trilho: {
    backgroundColor: temaTotem.superficie,
    borderRightWidth: 1,
    borderRightColor: temaTotem.borda,
    paddingVertical: 16,
    paddingHorizontal: 12,
    gap: 12,
  },
  listaSecoes: { gap: 8, paddingBottom: 12 },
  botaoSecao: {
    minHeight: 68,
    borderRadius: 16,
    paddingHorizontal: 14,
    justifyContent: 'center',
    backgroundColor: temaTotem.superficie,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
  },
  botaoSecaoAtivo: { backgroundColor: temaTotem.laranja, borderColor: temaTotem.laranja },
  textoSecao: { color: temaTotem.texto, fontSize: 19, fontWeight: '800' },
  textoSecaoAtivo: { color: '#FFFFFF', fontWeight: '900' },
  textoSecaoEstreito: { fontSize: 16 },
  centro: { flex: 1, paddingTop: 16, paddingHorizontal: 16 },
  tituloSecao: { color: temaTotem.texto, fontSize: 32, fontWeight: '900', marginBottom: 8 },
  faixaFiltros: { flexGrow: 0, flexShrink: 0, marginBottom: 12 },
  filtros: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingRight: 16 },
  chip: {
    minHeight: 52,
    paddingHorizontal: 18,
    borderRadius: 999,
    borderWidth: 1.5,
    borderColor: temaTotem.roxoBorda,
    backgroundColor: temaTotem.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chipAtivo: { backgroundColor: temaTotem.roxo, borderColor: temaTotem.roxo },
  textoChip: { color: temaTotem.roxoEscuro, fontSize: 17, fontWeight: '800' },
  textoChipAtivo: { color: '#FFFFFF' },
  grade: { paddingBottom: 24, gap: ESPACO_ENTRE_CARTOES },
  linhaGrade: { gap: ESPACO_ENTRE_CARTOES },
  cartaoSemMedida: { flex: 1 },
  cartao: {
    backgroundColor: temaTotem.superficie,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    overflow: 'hidden',
  },
  cartaoPressionado: { borderColor: temaTotem.laranja, transform: [{ scale: 0.98 }] },
  foto: { width: '100%', aspectRatio: 4 / 3 },
  selo: {
    position: 'absolute',
    top: 10,
    right: 10,
    minWidth: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: temaTotem.roxo,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 8,
  },
  textoSelo: { color: '#FFFFFF', fontSize: 18, fontWeight: '900' },
  seloCombo: {
    position: 'absolute',
    top: 10,
    left: 10,
    borderRadius: 999,
    backgroundColor: temaTotem.verdeSuave,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  textoSeloCombo: { color: temaTotem.verde, fontSize: 13, fontWeight: '900' },
  textoCartao: { padding: 12, gap: 4 },
  nome: { color: temaTotem.texto, fontSize: 19, fontWeight: '900', minHeight: 46 },
  descricao: { color: temaTotem.textoFraco, fontSize: 14 },
  rodapeCartao: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginTop: 4 },
  preco: { flex: 1, color: temaTotem.laranjaEscuro, fontSize: 22, fontWeight: '900' },
  mais: {
    width: 48,
    height: 48,
    borderRadius: 16,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoMais: { color: '#FFFFFF', fontSize: 30, fontWeight: '900', marginTop: -2 },
  barraDoPedido: {
    marginHorizontal: -16,
    paddingHorizontal: 16,
    paddingVertical: 12,
    gap: 8,
    backgroundColor: temaTotem.superficie,
    borderTopWidth: 1,
    borderTopColor: temaTotem.borda,
  },
  erroDaBarra: { color: temaTotem.perigo, fontSize: 15, fontWeight: '800' },
  linhaDaBarra: { flexDirection: 'row', gap: 12 },
  botaoVerPedido: {
    flex: 1,
    minHeight: 68,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: temaTotem.roxo,
    backgroundColor: temaTotem.roxoSuave,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoVerPedido: { color: temaTotem.roxoEscuro, fontSize: 19, fontWeight: '900' },
  botaoFinalizarBarra: {
    flex: 1,
    minHeight: 68,
    borderRadius: 18,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoFinalizarBarra: { color: '#FFFFFF', fontSize: 20, fontWeight: '900' },
  desligado: { backgroundColor: temaTotem.bordaTecla },
  fundoSacola: { flex: 1, flexDirection: 'row', backgroundColor: 'rgba(21, 24, 33, 0.5)' },
  areaFecharSacola: { flex: 1 },
  sacolaSobreposta: { width: '88%', maxWidth: 440 },
});

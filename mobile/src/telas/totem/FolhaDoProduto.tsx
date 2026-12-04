import { ReactNode, useMemo, useRef, useState } from 'react';
import {
  Modal,
  Pressable,
  ScrollView,
  ScrollViewInstance,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native';

import { AdicionalDoItem, ProdutoDaVitrine } from '../../contrato';
import {
  Acompanhamento,
  LIMITE_ADICIONAIS_POR_ITEM,
  LIMITE_QUANTIDADE_ADICIONAL,
  LIMITE_QUANTIDADE_ITEM,
} from '../../totem/carrinho';
import { formatarReais } from '../../totem/formato';
import { LARGURA_PARA_FOLHA_LADO_A_LADO } from '../../totem/leiaute';
import { temaTotem } from '../../totem/tema';
import { CaixaDaFolha, ComplementoDaFolha, nomeDoAdicional } from '../../totem/vitrine';
import { FonteDaFoto, FotoDoProduto } from './FotoDoProduto';
import { PainelObservacao } from './PainelObservacao';

/**
 * A folha que abre ao tocar num item: foto, descrição INTEIRA, as caixas do
 * complemento ("Turbine seu Lanche") ou, sem complemento, "Quer virar combo?"
 * e os adicionais; e a observação.
 *
 * Regras (`docs/app-totem/vitrine-do-totem.md`):
 * - nada vem marcado; o cliente escolhe;
 * - com várias caixas, todas começam fechadas e abre uma de cada vez: o
 *   cliente vê as opções de uma vez e só desce na que quiser;
 * - a folha tem altura FIXA (a tela menos a margem): abrir uma caixa não
 *   estica nem encolhe a folha, só o conteúdo rola, e a caixa aberta sobe
 *   para o topo da rolagem;
 * - o adicional vira filho do item; o que vem das outras caixas entra no
 *   pedido como linha própria;
 * - "Voltar" e "Adicionar" têm o mesmo tamanho, sem frase que constranja.
 *
 * ZERO dinheiro: cada preço é o texto do Núcleo. Não há total nesta folha.
 */

type Props = {
  /** O produto tocado (ou o da linha que está sendo editada). */
  produto: ProdutoDaVitrine;
  produtos: Map<number, ProdutoDaVitrine>;
  /** As caixas desta folha, já resolvidas para o produto (`complementoDaFolha`). */
  complemento?: ComplementoDaFolha | null;
  fonteDaFoto: FonteDaFoto;
  /** Editando uma linha da sacola: o que ela já tem. */
  inicial?: { adicionais: AdicionalDoItem[]; observacao: string };
  aoConfirmar: (
    produtoId: number,
    adicionais: AdicionalDoItem[],
    observacao: string,
    acompanhamentos: Acompanhamento[],
  ) => void;
  aoCancelar: () => void;
  aoInteragir: () => void;
};

export function FolhaDoProduto({
  produto,
  produtos,
  complemento = null,
  fonteDaFoto,
  inicial,
  aoConfirmar,
  aoCancelar,
  aoInteragir,
}: Props) {
  const editando = inicial !== undefined;
  const [escolhidoId, setEscolhidoId] = useState(produto.id);
  const [quantidades, setQuantidades] = useState<Map<number, number>>(
    () => new Map((inicial?.adicionais ?? []).map((a) => [a.produto_id, a.quantidade])),
  );
  const [acompanhamentos, setAcompanhamentos] = useState<Map<number, number>>(() => new Map());
  const [caixaAberta, setCaixaAberta] = useState<number | null>(null);
  const [observacao, setObservacao] = useState(inicial?.observacao ?? '');
  const [editandoObs, setEditandoObs] = useState(false);
  const { width, height } = useWindowDimensions();
  // Em tela estreita (aparelho em pé) a foto vai em cima e as opções embaixo.
  const empilhada = width < LARGURA_PARA_FOLHA_LADO_A_LADO;
  const compacta = width < LARGURA_PARA_STEPPER_GRANDE;
  const alturaDaFolha = Math.max(320, height - 2 * MARGEM_DA_FOLHA);
  // Onde cada caixa está dentro da rolagem, para levar a caixa aberta ao topo.
  const rolagem = useRef<ScrollViewInstance>(null);
  const yDasOpcoes = useRef(0);
  const yDoBlocoDeCaixas = useRef(0);
  const rolarParaCaixa = useRef<number | null>(null);
  // A foto não engole a coluna: nome, descrição inteira e preço cabem embaixo.
  const ladoDaFoto = Math.round(Math.min(empilhada ? width * 0.5 : 332, height * 0.36));

  const escolhido = produtos.get(escolhidoId) ?? produto;
  // Com complemento, as caixas substituem o "virar combo"; editando uma linha,
  // só os adicionais (o que veio das outras caixas já é linha própria).
  const caixas: CaixaDaFolha[] = useMemo(() => {
    if (!complemento) return [];
    return editando ? complemento.caixas.filter((c) => c.tipo === 'ADICIONAIS') : complemento.caixas;
  }, [complemento, editando]);
  const combos = complemento ? [] : produto.combos.filter((c) => produtos.has(c.produto_id));
  const adicionais = useMemo(
    () =>
      escolhido.adicionais
        .map((id) => produtos.get(id))
        .filter((p): p is ProdutoDaVitrine => p !== undefined),
    [escolhido, produtos],
  );

  function mudarAdicional(id: number, delta: number) {
    aoInteragir();
    setQuantidades((atual) => {
      const proxima = new Map(atual);
      const valor = Math.max(0, Math.min((atual.get(id) ?? 0) + delta, LIMITE_QUANTIDADE_ADICIONAL));
      const tipos = [...atual.entries()].filter(([outro, q]) => q > 0 && outro !== id).length;
      if (valor > 0 && (atual.get(id) ?? 0) === 0 && tipos >= LIMITE_ADICIONAIS_POR_ITEM) return atual;
      proxima.set(id, valor);
      return proxima;
    });
  }

  function mudarAcompanhamento(id: number, delta: number) {
    aoInteragir();
    setAcompanhamentos((atual) => {
      const proxima = new Map(atual);
      proxima.set(id, Math.max(0, Math.min((atual.get(id) ?? 0) + delta, LIMITE_QUANTIDADE_ITEM)));
      return proxima;
    });
  }

  function confirmar() {
    aoInteragir();
    aoConfirmar(
      escolhido.id,
      adicionais
        .filter((a) => (quantidades.get(a.id) ?? 0) > 0)
        .map((a) => ({ produto_id: a.id, quantidade: quantidades.get(a.id) ?? 0 })),
      observacao,
      [...acompanhamentos.entries()]
        .filter(([, quantidade]) => quantidade > 0)
        .map(([produto_id, quantidade]) => ({ produto_id, quantidade })),
    );
  }

  function linhasDaCaixa(caixa: CaixaDaFolha): ReactNode {
    return caixa.itens.map((item) => {
      if (caixa.tipo === 'ADICIONAIS') {
        return (
          <LinhaComStepper
            key={item.id}
            compacta={compacta}
            nome={nomeDoAdicional(item.nome)}
            preco={`+ ${formatarReais(item.preco)}`}
            quantidade={quantidades.get(item.id) ?? 0}
            limite={LIMITE_QUANTIDADE_ADICIONAL}
            aoMudar={(delta) => mudarAdicional(item.id, delta)}
          />
        );
      }
      return (
        <LinhaComStepper
          key={item.id}
          compacta={compacta}
          nome={item.nome}
          preco={formatarReais(item.preco)}
          foto={<FotoDoProduto produto={item} fonteDaFoto={fonteDaFoto} estilo={estilos.fotoLinha} tamanhoDaLetra={24} />}
          quantidade={acompanhamentos.get(item.id) ?? 0}
          limite={LIMITE_QUANTIDADE_ITEM}
          aoMudar={(delta) => mudarAcompanhamento(item.id, delta)}
        />
      );
    });
  }

  function escolhidosNaCaixa(caixa: CaixaDaFolha): number {
    const mapa = caixa.tipo === 'ADICIONAIS' ? quantidades : acompanhamentos;
    return caixa.itens.filter((item) => (mapa.get(item.id) ?? 0) > 0).length;
  }

  let blocoDoComplemento: ReactNode = null;
  if (complemento && caixas.length === 1) {
    // Uma caixa só ("Escolha sua bebida"): a lista direto, sem caixa para abrir.
    blocoDoComplemento = (
      <View style={estilos.bloco}>
        <Text style={estilos.tituloBloco}>{editando ? caixas[0].titulo : complemento.titulo}</Text>
        {linhasDaCaixa(caixas[0])}
      </View>
    );
  } else if (complemento && caixas.length > 1) {
    blocoDoComplemento = (
      <View style={estilos.bloco} onLayout={(e) => (yDoBlocoDeCaixas.current = e.nativeEvent.layout.y)}>
        <Text style={estilos.tituloBloco}>{complemento.titulo}</Text>
        {caixas.map((caixa, indice) => {
          const aberta = caixaAberta === indice;
          const escolhidos = escolhidosNaCaixa(caixa);
          return (
            <View
              key={caixa.titulo}
              style={[estilos.caixa, aberta && estilos.caixaAberta]}
              onLayout={(e) => {
                if (rolarParaCaixa.current !== indice) return;
                rolarParaCaixa.current = null;
                rolagem.current?.scrollTo({
                  y: Math.max(0, yDasOpcoes.current + yDoBlocoDeCaixas.current + e.nativeEvent.layout.y - 12),
                  animated: true,
                });
              }}
            >
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ expanded: aberta }}
                accessibilityLabel={`${aberta ? 'Fechar' : 'Abrir'} ${caixa.titulo}`}
                onPress={() => {
                  aoInteragir();
                  rolarParaCaixa.current = aberta ? null : indice;
                  setCaixaAberta(aberta ? null : indice);
                }}
                style={estilos.cabecaCaixa}
              >
                <View style={estilos.textoCabeca}>
                  <Text style={estilos.tituloCaixa}>{caixa.titulo}</Text>
                  <Text style={[estilos.resumoCaixa, escolhidos > 0 && estilos.resumoCaixaEscolhido]}>
                    {escolhidos > 0
                      ? `${escolhidos} ${escolhidos === 1 ? 'escolhido' : 'escolhidos'}`
                      : `${caixa.itens.length} ${caixa.itens.length === 1 ? 'opção' : 'opções'}`}
                  </Text>
                </View>
                <Text style={estilos.seta}>{aberta ? '▲' : '▼'}</Text>
              </Pressable>
              {aberta ? <View style={estilos.conteudoCaixa}>{linhasDaCaixa(caixa)}</View> : null}
            </View>
          );
        })}
      </View>
    );
  }

  const blocoDoCombo =
    combos.length > 0 ? (
      <View style={estilos.bloco}>
        <Text style={estilos.tituloBloco}>Quer virar combo?</Text>
        {combos.map((oferta) => {
          const combo = produtos.get(oferta.produto_id)!;
          const ativo = escolhidoId === combo.id;
          return (
            <Pressable
              key={combo.id}
              accessibilityRole="button"
              accessibilityState={{ selected: ativo }}
              accessibilityLabel={`Virar combo ${combo.nome}`}
              onPress={() => {
                aoInteragir();
                setEscolhidoId(ativo ? produto.id : combo.id);
              }}
              style={[estilos.cartaoCombo, ativo && estilos.cartaoComboAtivo]}
            >
              <FotoDoProduto produto={combo} fonteDaFoto={fonteDaFoto} estilo={estilos.fotoCombo} tamanhoDaLetra={28} />
              <View style={estilos.textoCombo}>
                <Text style={estilos.nomeCombo}>{combo.nome}</Text>
                <Text style={estilos.precoCombo}>
                  {formatarReais(combo.preco)}
                  {oferta.economia ? (
                    <Text style={estilos.economia}>{`  ·  economize ${formatarReais(oferta.economia)}`}</Text>
                  ) : null}
                </Text>
              </View>
              <View style={[estilos.marca, ativo && estilos.marcaAtiva]}>
                <Text style={estilos.textoMarca}>{ativo ? '✓' : ''}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>
    ) : null;

  // Sem complemento: os adicionais do item como antes ("Turbine seu pedido").
  const blocoDosAdicionais =
    !complemento && adicionais.length > 0 ? (
      <View style={estilos.bloco}>
        <Text style={estilos.tituloBloco}>Turbine seu pedido</Text>
        {linhasDaCaixa({ titulo: 'Adicionais', tipo: 'ADICIONAIS', itens: adicionais })}
      </View>
    ) : null;

  const colunaDaFoto = (
    <>
      <FotoDoProduto
        produto={escolhido}
        fonteDaFoto={fonteDaFoto}
        estilo={[estilos.foto, { width: ladoDaFoto, height: ladoDaFoto }]}
        tamanhoDaLetra={96}
      />
      <Text style={estilos.nome}>{escolhido.nome}</Text>
      {escolhido.descricao ? <Text style={estilos.descricao}>{escolhido.descricao}</Text> : null}
      <Text style={estilos.preco}>{formatarReais(escolhido.preco)}</Text>
    </>
  );

  const opcoes = (
    <>
      {blocoDoComplemento}
      {blocoDoCombo}
      {blocoDosAdicionais}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Observação de ${escolhido.nome}`}
        accessibilityValue={{ text: observacao }}
        onPress={() => {
          aoInteragir();
          setEditandoObs(true);
        }}
        style={estilos.campoObs}
      >
        <Text style={observacao ? estilos.textoObs : estilos.placeholderObs} numberOfLines={1}>
          {observacao || 'Alguma observação? (ex.: sem cebola)'}
        </Text>
        <Text style={estilos.acaoObs}>{observacao ? 'Editar' : '+ Obs'}</Text>
      </Pressable>
    </>
  );

  return (
    <Modal visible transparent animationType="fade" onRequestClose={aoCancelar}>
      <View style={estilos.fundo} onTouchStart={aoInteragir}>
        <View testID="folha-do-produto" style={[estilos.folha, { height: alturaDaFolha }]}>
          {empilhada ? (
            <ScrollView ref={rolagem} style={estilos.corpo}>
              <View style={[estilos.colunaFoto, estilos.colunaFotoEmpilhada]}>{colunaDaFoto}</View>
              <View style={estilos.conteudoOpcoes} onLayout={(e) => (yDasOpcoes.current = e.nativeEvent.layout.y)}>
                {opcoes}
              </View>
            </ScrollView>
          ) : (
            // Cada coluna rola sozinha: a descrição longa nunca é cortada
            // pela altura da folha.
            <View style={[estilos.corpo, estilos.corpoLadoALado]}>
              <ScrollView style={estilos.colunaFotoLado} contentContainerStyle={estilos.colunaFoto}>
                {colunaDaFoto}
              </ScrollView>
              <ScrollView ref={rolagem} style={estilos.colunaOpcoes} contentContainerStyle={estilos.conteudoOpcoes}>
                {opcoes}
              </ScrollView>
            </View>
          )}

          <View style={estilos.rodape}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Voltar ao cardápio"
              onPress={() => {
                aoInteragir();
                aoCancelar();
              }}
              style={[estilos.botaoRodape, estilos.botaoVoltar]}
            >
              <Text style={estilos.textoVoltar}>← Voltar</Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={editando ? 'Salvar alterações' : 'Adicionar ao pedido'}
              onPress={confirmar}
              style={[estilos.botaoRodape, estilos.botaoAdicionar]}
            >
              <Text style={estilos.textoAdicionar}>{editando ? 'Salvar alterações ✓' : 'Adicionar ao pedido ✓'}</Text>
            </Pressable>
          </View>

          {/* O teclado abre POR CIMA da folha (2026-12-01): o cliente continua
              vendo o lanche e o que escolheu, e volta para o mesmo lugar. */}
          {editandoObs ? (
            <View testID="teclado-sobre-a-folha" style={estilos.veuDoTeclado}>
              <PainelObservacao
                nomeDoItem={escolhido.nome}
                observacao={observacao}
                aoMudar={setObservacao}
                aoFechar={() => setEditandoObs(false)}
                aoInteragir={aoInteragir}
              />
            </View>
          ) : null}
        </View>
      </View>
    </Modal>
  );
}

function LinhaComStepper({
  compacta,
  nome,
  preco,
  foto,
  quantidade,
  limite,
  aoMudar,
}: {
  compacta: boolean;
  nome: string;
  preco: string;
  foto?: ReactNode;
  quantidade: number;
  limite: number;
  aoMudar: (delta: number) => void;
}) {
  return (
    <View style={[estilos.linha, quantidade > 0 && estilos.linhaAtiva]}>
      {foto}
      <View style={estilos.textoLinha}>
        <Text style={estilos.nomeLinha}>{nome}</Text>
        <Text style={estilos.precoLinha}>{preco}</Text>
      </View>
      <View style={[estilos.stepper, compacta && estilos.stepperCompacto]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Tirar ${nome}`}
          disabled={quantidade === 0}
          onPress={() => aoMudar(-1)}
          style={[
            estilos.botaoStepper,
            compacta && estilos.botaoStepperCompacto,
            quantidade === 0 && estilos.botaoStepperDesligado,
          ]}
        >
          <Text style={estilos.textoStepper}>−</Text>
        </Pressable>
        <Text style={estilos.numeroStepper}>{quantidade}</Text>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Adicionar ${nome}`}
          disabled={quantidade >= limite}
          onPress={() => aoMudar(1)}
          style={[estilos.botaoStepper, compacta && estilos.botaoStepperCompacto, estilos.botaoStepperMais]}
        >
          <Text style={[estilos.textoStepper, estilos.textoStepperMais]}>+</Text>
        </Pressable>
      </View>
    </View>
  );
}

/** A folha ocupa a tela menos esta margem em cima e embaixo. */
const MARGEM_DA_FOLHA = 24;
/** Abaixo disto (aparelho em pé) os botões − e + encolhem para o nome caber. */
const LARGURA_PARA_STEPPER_GRANDE = 600;

const estilos = StyleSheet.create({
  fundo: {
    flex: 1,
    backgroundColor: 'rgba(21, 24, 33, 0.55)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: MARGEM_DA_FOLHA,
  },
  folha: {
    width: '100%',
    maxWidth: 1100,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    overflow: 'hidden',
  },
  // O véu cobre a folha inteira e o teclado assenta no pé dela.
  veuDoTeclado: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: 'rgba(21, 24, 33, 0.45)',
    justifyContent: 'flex-end',
    alignItems: 'center',
    padding: 14,
  },
  corpo: { flex: 1 },
  corpoLadoALado: { flexDirection: 'row' },
  colunaFotoLado: {
    width: 380,
    flexGrow: 0,
    backgroundColor: temaTotem.superficiePedra,
    borderRightWidth: 1,
    borderRightColor: temaTotem.borda,
  },
  colunaFoto: { padding: 24, gap: 10 },
  colunaFotoEmpilhada: {
    backgroundColor: temaTotem.superficiePedra,
    borderBottomWidth: 1,
    borderBottomColor: temaTotem.borda,
  },
  foto: { borderRadius: 22, alignSelf: 'center' },
  nome: { color: temaTotem.texto, fontSize: 28, fontWeight: '900' },
  descricao: { color: temaTotem.textoSecundario, fontSize: 18, lineHeight: 26 },
  preco: { color: temaTotem.laranjaEscuro, fontSize: 28, fontWeight: '900' },
  colunaOpcoes: { flex: 1 },
  conteudoOpcoes: { padding: 24, gap: 20 },
  bloco: { gap: 10 },
  tituloBloco: { color: temaTotem.texto, fontSize: 24, fontWeight: '900' },
  caixa: {
    borderRadius: 18,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    backgroundColor: temaTotem.superficie,
    overflow: 'hidden',
  },
  caixaAberta: { borderColor: temaTotem.laranjaBorda },
  cabecaCaixa: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 76,
    paddingHorizontal: 18,
    gap: 12,
    backgroundColor: temaTotem.superficiePedra,
  },
  textoCabeca: { flex: 1, gap: 2 },
  tituloCaixa: { color: temaTotem.texto, fontSize: 22, fontWeight: '900' },
  resumoCaixa: { color: temaTotem.textoFraco, fontSize: 16, fontWeight: '700' },
  resumoCaixaEscolhido: { color: temaTotem.laranjaTexto, fontWeight: '900' },
  seta: { color: temaTotem.textoSecundario, fontSize: 20, fontWeight: '900' },
  conteudoCaixa: { padding: 12, gap: 10 },
  cartaoCombo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    minHeight: 80,
    padding: 12,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: temaTotem.borda,
    backgroundColor: temaTotem.superficie,
  },
  cartaoComboAtivo: { borderColor: temaTotem.roxo, backgroundColor: temaTotem.roxoSuave },
  fotoCombo: { width: 64, height: 64, borderRadius: 14 },
  textoCombo: { flex: 1, gap: 4 },
  nomeCombo: { color: temaTotem.texto, fontSize: 18, fontWeight: '800' },
  precoCombo: { color: temaTotem.roxoEscuro, fontSize: 18, fontWeight: '900' },
  economia: { color: temaTotem.verde, fontSize: 16, fontWeight: '800' },
  marca: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: temaTotem.bordaTecla,
    alignItems: 'center',
    justifyContent: 'center',
  },
  marcaAtiva: { backgroundColor: temaTotem.roxo, borderColor: temaTotem.roxo },
  textoMarca: { color: '#FFFFFF', fontSize: 20, fontWeight: '900' },
  linha: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 72,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1.5,
    borderColor: temaTotem.borda,
    backgroundColor: temaTotem.superficie,
    gap: 12,
  },
  linhaAtiva: { borderColor: temaTotem.laranja, backgroundColor: temaTotem.laranjaSuave },
  fotoLinha: { width: 52, height: 52, borderRadius: 12 },
  textoLinha: { flex: 1, gap: 2 },
  nomeLinha: { color: temaTotem.texto, fontSize: 19, fontWeight: '800' },
  precoLinha: { color: temaTotem.laranjaTexto, fontSize: 17, fontWeight: '800' },
  stepper: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  stepperCompacto: { gap: 6 },
  botaoStepperCompacto: { width: 46, height: 46, borderRadius: 23 },
  botaoStepper: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: temaTotem.superficieSuave,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  botaoStepperDesligado: { opacity: 0.4 },
  botaoStepperMais: { backgroundColor: temaTotem.laranja, borderColor: temaTotem.laranja },
  textoStepper: { color: temaTotem.texto, fontSize: 28, fontWeight: '900' },
  textoStepperMais: { color: '#FFFFFF' },
  numeroStepper: { minWidth: 28, textAlign: 'center', color: temaTotem.texto, fontSize: 22, fontWeight: '900' },
  campoObs: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 64,
    paddingHorizontal: 18,
    borderRadius: 16,
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: temaTotem.roxoBorda,
    backgroundColor: temaTotem.fundo,
    gap: 12,
  },
  textoObs: { flex: 1, color: temaTotem.texto, fontSize: 18, fontWeight: '700' },
  placeholderObs: { flex: 1, color: temaTotem.textoFraco, fontSize: 18, fontWeight: '600' },
  acaoObs: { color: temaTotem.roxoEscuro, fontSize: 16, fontWeight: '900' },
  rodape: {
    flexDirection: 'row',
    gap: 16,
    padding: 20,
    borderTopWidth: 1,
    borderTopColor: temaTotem.borda,
  },
  botaoRodape: { flex: 1, minHeight: 76, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  botaoVoltar: { backgroundColor: temaTotem.superficieSuave, borderWidth: 1.5, borderColor: temaTotem.borda },
  textoVoltar: { color: temaTotem.texto, fontSize: 22, fontWeight: '900' },
  botaoAdicionar: { backgroundColor: temaTotem.laranja },
  textoAdicionar: { color: '#FFFFFF', fontSize: 22, fontWeight: '900' },
});

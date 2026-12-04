/**
 * Gestor de estoque do app da dona — versão de DEMONSTRAÇÃO (`dono/estoqueDemo.ts`).
 *
 * Mostra o saldo de cada item vendido por unidade, o que está abaixo do mínimo
 * ou esgotado, e deixa registrar entrada ("+24") ou ajuste ("−2"). Os números
 * são de exemplo e ficam só neste celular: o aviso no topo diz isso, para
 * ninguém confundir com o estoque da loja.
 */

import { useEffect, useMemo, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import {
  EstoqueDemo,
  ItemDoEstoque,
  Movimento,
  Situacao,
  carregarEstoque,
  guardarEstoque,
  recomecarEstoque,
  registrar,
  resumo,
  situacao,
  textoDoDelta,
} from '../dono/estoqueDemo';
import { cores } from '../dono/tema';
import { Toque, batida } from '../ui';
import { CartaoBranco, Carregando, LinhaDaLista, Secao, TituloDaTela, textos } from './PecasDoDono';

const PASSOS = [1, 6, 12, 24] as const;

const COR_DA_SITUACAO: Record<Situacao, { fundo: string; texto: string; rotulo: string }> = {
  OK: { fundo: cores.sucessoSuave, texto: cores.sucesso, rotulo: 'OK' },
  BAIXO: { fundo: cores.avisoSuave, texto: cores.aviso, rotulo: 'No mínimo' },
  ESGOTADO: { fundo: cores.perigoSuave, texto: cores.perigo, rotulo: 'Esgotado' },
};

type Props = {
  /** Só os testes passam: o estoque inicial, sem ler o AsyncStorage. */
  estoqueInicial?: EstoqueDemo;
};

export function EstoqueTela({ estoqueInicial }: Props) {
  const [estoque, setEstoque] = useState<EstoqueDemo | null>(estoqueInicial ?? null);
  const [aberto, setAberto] = useState<string | null>(null);
  const [delta, setDelta] = useState(0);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    if (estoqueInicial) return;
    let ativo = true;
    void carregarEstoque().then((lido) => {
      if (ativo) setEstoque(lido);
    });
    return () => {
      ativo = false;
    };
  }, [estoqueInicial]);

  const porCategoria = useMemo(() => {
    const grupos = new Map<string, ItemDoEstoque[]>();
    for (const item of estoque?.itens ?? []) {
      grupos.set(item.categoria, [...(grupos.get(item.categoria) ?? []), item]);
    }
    return [...grupos.entries()];
  }, [estoque]);

  if (!estoque) return <Carregando texto="Lendo o estoque…" />;
  const { baixos, esgotados } = resumo(estoque);

  function abrir(nome: string) {
    setAberto((atual) => (atual === nome ? null : nome));
    setDelta(0);
    setErro(null);
  }

  function confirmar(nome: string) {
    if (!estoque) return;
    const resultado = registrar(estoque, nome, delta, delta > 0 ? 'ENTRADA' : 'AJUSTE');
    if (!resultado.ok) {
      setErro(resultado.motivo);
      batida('aviso');
      return;
    }
    batida('sucesso');
    setEstoque(resultado.estoque);
    void guardarEstoque(resultado.estoque);
    setAberto(null);
    setDelta(0);
    setErro(null);
  }

  return (
    <ScrollView contentContainerStyle={estilos.rolagem} keyboardShouldPersistTaps="handled">
      <TituloDaTela titulo="Estoque" apoio="Saldo dos itens vendidos por unidade" />

      <View style={estilos.avisoDemo} accessibilityRole="text">
        <Text style={estilos.avisoDemoTitulo}>Demonstração</Text>
        <Text style={textos.fraco}>
          Números de exemplo, guardados só neste celular. Na loja, o saldo vem do caixa: cada venda dá baixa sozinha e o
          item sai do totem ao chegar no mínimo.
        </Text>
      </View>

      <View style={estilos.resumo}>
        <Contador valor={esgotados} rotulo={esgotados === 1 ? 'esgotado' : 'esgotados'} cor={cores.perigo} />
        <Contador valor={baixos} rotulo="no mínimo" cor={cores.aviso} />
        <Contador valor={estoque.itens.length - baixos - esgotados} rotulo="em ordem" cor={cores.sucesso} />
      </View>

      {porCategoria.map(([categoria, itens]) => (
        <Secao key={categoria} titulo={categoria}>
          <CartaoBranco semRecheio>
            {itens.map((item, i) => {
              const s = COR_DA_SITUACAO[situacao(item)];
              const estaAberto = aberto === item.nome;
              return (
                <View key={item.nome}>
                  <LinhaDaLista
                    ultima={i === itens.length - 1 && !estaAberto}
                    aoTocar={() => abrir(item.nome)}
                    rotulo={`${item.nome}, ${item.saldo} unidades, mínimo ${item.minimo}, ${s.rotulo}`}
                  >
                    <View style={estilos.linha}>
                      <View style={estilos.meio}>
                        <Text style={textos.nome}>{item.nome}</Text>
                        <Text style={textos.fraquissimo}>{`mínimo ${item.minimo}`}</Text>
                      </View>
                      <View style={[estilos.selo, { backgroundColor: s.fundo }]}>
                        <Text style={[estilos.seloTexto, { color: s.texto }]}>{s.rotulo}</Text>
                      </View>
                      <Text style={estilos.saldo}>{item.saldo}</Text>
                    </View>
                  </LinhaDaLista>
                  {estaAberto ? (
                    <View style={[estilos.editor, i < itens.length - 1 && estilos.editorDivisor]}>
                      <Text style={textos.fraco}>Entrada ou ajuste, sempre como diferença:</Text>
                      <View style={estilos.passos}>
                        {PASSOS.map((p) => (
                          <Passo key={`-${p}`} rotulo={`−${p}`} aoTocar={() => setDelta((d) => d - p)} />
                        ))}
                      </View>
                      <View style={estilos.passos}>
                        {PASSOS.map((p) => (
                          <Passo key={`+${p}`} rotulo={`+${p}`} aoTocar={() => setDelta((d) => d + p)} />
                        ))}
                      </View>
                      <View style={estilos.rodapeEditor}>
                        <Text style={estilos.delta} accessibilityLabel={`Diferença ${textoDoDelta(delta)}`}>
                          {delta === 0 ? '0' : textoDoDelta(delta)}
                        </Text>
                        <Text style={textos.fraco}>{delta === 0 ? '' : `fica ${item.saldo + delta}`}</Text>
                        <View style={estilos.espaco} />
                        <Toque
                          accessibilityRole="button"
                          accessibilityLabel={delta > 0 ? 'Registrar entrada' : 'Registrar ajuste'}
                          onPress={() => confirmar(item.nome)}
                          style={[estilos.botao, delta === 0 && estilos.botaoApagado]}
                        >
                          <Text style={estilos.botaoTexto}>{delta >= 0 ? 'Registrar entrada' : 'Registrar ajuste'}</Text>
                        </Toque>
                      </View>
                      {erro ? <Text style={textos.aviso}>{erro}</Text> : null}
                    </View>
                  ) : null}
                </View>
              );
            })}
          </CartaoBranco>
        </Secao>
      ))}

      <Secao titulo="Últimos movimentos">
        <CartaoBranco semRecheio>
          {estoque.movimentos.length === 0 ? (
            <LinhaDaLista ultima>
              <Text style={textos.fraco}>Nenhum movimento ainda. Toque num item para registrar uma entrada.</Text>
            </LinhaDaLista>
          ) : (
            estoque.movimentos.slice(0, 10).map((m, i, lista) => <LinhaDoMovimento key={`${m.em}-${i}`} movimento={m} ultima={i === lista.length - 1} />)
          )}
        </CartaoBranco>
      </Secao>

      <Toque
        accessibilityRole="button"
        accessibilityLabel="Voltar aos números de exemplo"
        onPress={() => {
          void recomecarEstoque().then(setEstoque);
          setAberto(null);
        }}
        style={estilos.recomecar}
      >
        <Text style={textos.fraquissimo}>Voltar aos números de exemplo</Text>
      </Toque>
    </ScrollView>
  );
}

function Contador({ valor, rotulo, cor }: { valor: number; rotulo: string; cor: string }) {
  return (
    <CartaoBranco style={estilos.contador}>
      <Text style={[estilos.contadorValor, { color: cor }]}>{valor}</Text>
      <Text style={textos.fraquissimo}>{rotulo}</Text>
    </CartaoBranco>
  );
}

function Passo({ rotulo, aoTocar }: { rotulo: string; aoTocar: () => void }) {
  return (
    <Toque accessibilityRole="button" accessibilityLabel={rotulo} onPress={aoTocar} style={estilos.passo}>
      <Text style={estilos.passoTexto}>{rotulo}</Text>
    </Toque>
  );
}

function LinhaDoMovimento({ movimento, ultima }: { movimento: Movimento; ultima: boolean }) {
  const quando = new Date(movimento.em);
  const hora = `${String(quando.getDate()).padStart(2, '0')}/${String(quando.getMonth() + 1).padStart(2, '0')} ${String(
    quando.getHours(),
  ).padStart(2, '0')}:${String(quando.getMinutes()).padStart(2, '0')}`;
  return (
    <LinhaDaLista ultima={ultima}>
      <View style={estilos.linha}>
        <View style={estilos.meio}>
          <Text style={textos.nome}>{movimento.nome}</Text>
          <Text style={textos.fraquissimo}>{`${movimento.tipo === 'ENTRADA' ? 'Entrada' : 'Ajuste'} · ${hora}`}</Text>
        </View>
        <Text style={[textos.valor, { color: movimento.delta > 0 ? cores.sucesso : cores.perigo }]}>
          {textoDoDelta(movimento.delta)}
        </Text>
      </View>
    </LinhaDaLista>
  );
}

const estilos = StyleSheet.create({
  rolagem: { padding: 20, paddingBottom: 40, gap: 18 },
  avisoDemo: {
    backgroundColor: cores.avisoSuave,
    borderColor: cores.avisoBorda,
    borderWidth: 1,
    borderRadius: 14,
    padding: 14,
    gap: 4,
  },
  avisoDemoTitulo: { color: cores.texto, fontSize: 14, fontWeight: '700' },
  resumo: { flexDirection: 'row', gap: 10 },
  contador: { flex: 1, alignItems: 'center', gap: 2 },
  contadorValor: { fontSize: 26, fontWeight: '800' },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  meio: { flex: 1, gap: 2 },
  selo: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  seloTexto: { fontSize: 12, fontWeight: '700' },
  saldo: { color: cores.texto, fontSize: 20, fontWeight: '800', minWidth: 40, textAlign: 'right' },
  editor: { paddingHorizontal: 16, paddingBottom: 16, gap: 10 },
  editorDivisor: { borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: cores.borda },
  passos: { flexDirection: 'row', gap: 8 },
  passo: {
    flex: 1,
    minHeight: 44,
    borderRadius: 12,
    backgroundColor: cores.superficie2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  passoTexto: { color: cores.texto, fontSize: 16, fontWeight: '700' },
  rodapeEditor: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  delta: { color: cores.texto, fontSize: 24, fontWeight: '800', minWidth: 48 },
  espaco: { flex: 1 },
  botao: { backgroundColor: cores.acento, borderRadius: 12, paddingHorizontal: 16, minHeight: 44, justifyContent: 'center' },
  botaoApagado: { opacity: 0.4 },
  botaoTexto: { color: cores.acentoTexto, fontSize: 15, fontWeight: '700' },
  recomecar: { alignSelf: 'center', padding: 8 },
});

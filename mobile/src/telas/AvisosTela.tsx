/**
 * Avisos (2026-11-25): tudo o que aconteceu no caixa, como uma caixa de e-mail.
 *
 * - O mais recente em cima. Não visto = negrito e bolinha laranja.
 * - Tocar abre o detalhe (motivo e itens do cancelamento) e marca como visto.
 * - Filtros que o dono monta: tocar num tipo partindo de "Todos" mostra SÓ
 *   aquele (ex.: só cancelamentos); tocar em outro acrescenta; tocar num
 *   escolhido tira. "Não vistos" esconde o que já foi lido. O filtro fica
 *   guardado no celular.
 * - "Marcar como vistos" e "Apagar" agem no que está na tela (com o filtro).
 *   Apagar esconde neste celular; o caixa não perde nada.
 *
 * O texto vem pronto do PDV: a tela não calcula dinheiro.
 */

import { useState } from 'react';
import { Alert, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import {
  Aviso,
  FILTRO_COMPLETO,
  TIPOS_DE_AVISO,
  TipoDeAviso,
  alternarSoNaoVistos,
  alternarTipo,
  apagar,
  filtrar,
  marcarNaoVisto,
  marcarVistos,
  quandoCurto,
  somente,
  verTodos,
} from '../dono/avisos';
import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { Icone, NomeDoIcone } from './Icone';
import {
  CartaoBranco,
  Carregando,
  ErroDeLeitura,
  Filtro,
  Medalhao,
  TituloDaTela,
  Vazio,
  textos,
} from './PecasDoDono';
import type { EstadoDaTelaDeAvisos } from './useAvisos';

const ASPECTO: Record<TipoDeAviso, { icone: NomeDoIcone; cor: string; fundo: string }> = {
  ABERTURA: { icone: 'financeiro', cor: cores.azul, fundo: cores.azulFundo },
  FECHAMENTO: { icone: 'conferido', cor: cores.roxoMarca, fundo: cores.roxoSuave },
  CANCELAMENTO: { icone: 'alerta', cor: cores.perigo, fundo: cores.perigoSuave },
  SANGRIA: { icone: 'dinheiro', cor: cores.destaque, fundo: cores.acentoSuave },
  REFORCO: { icone: 'dinheiro', cor: cores.sucesso, fundo: cores.sucessoSuave },
  DESPESA: { icone: 'cartao', cor: cores.aviso, fundo: cores.avisoSuave },
};

/** A cor do fechamento diz o resultado: certo verde, faltando vermelho, sobrando âmbar. */
function corDoFechamento(situacao: string | null): string {
  if (situacao === 'EXATO') return cores.sucesso;
  if (situacao === 'FALTA') return cores.perigo;
  if (situacao === 'SOBRA') return cores.aviso;
  return cores.textoFraco;
}

export function AvisosTela({ avisos: tela }: { avisos: EstadoDaTelaDeAvisos }) {
  const { avisos, estado, erro, carregando, naoVistos, recarregar, mudar } = tela;
  const [aberto, setAberto] = useState<string | null>(null);
  const vistos = new Set(estado.vistos);
  const lista = avisos ? filtrar(avisos, estado) : [];
  const todosOsTipos = estado.filtro.tipos.length === FILTRO_COMPLETO.tipos.length;

  function tocarTipo(tipo: TipoDeAviso) {
    mudar((atual) =>
      atual.filtro.tipos.length === FILTRO_COMPLETO.tipos.length ? somente(atual, tipo) : alternarTipo(atual, tipo),
    );
  }

  function abrir(aviso: Aviso) {
    setAberto((atual) => (atual === aviso.id ? null : aviso.id));
    if (!vistos.has(aviso.id)) mudar((atual) => marcarVistos(atual, [aviso.id]));
  }

  function apagarDaTela() {
    const ids = lista.map((a) => a.id);
    if (ids.length === 0) return;
    Alert.alert(
      ids.length === 1 ? 'Apagar este aviso?' : `Apagar ${ids.length} avisos?`,
      'Eles somem deste celular. Nada muda no caixa da loja.',
      [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Apagar', style: 'destructive', onPress: () => mudar((atual) => apagar(atual, ids)) },
      ],
    );
  }

  return (
    <ScrollView
      contentContainerStyle={estilos.rolagem}
      refreshControl={<RefreshControl refreshing={carregando && avisos !== null} onRefresh={() => void recarregar()} />}
    >
      <TituloDaTela
        titulo="Avisos"
        apoio={naoVistos === 0 ? 'Tudo visto' : naoVistos === 1 ? '1 aviso não visto' : `${naoVistos} avisos não vistos`}
      />

      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={estilos.filtros}>
        <Filtro rotulo="Todos" ativo={todosOsTipos} aoTocar={() => mudar(verTodos)} />
        {TIPOS_DE_AVISO.map(({ tipo, rotulo }) => (
          <Filtro
            key={tipo}
            rotulo={rotulo}
            ativo={!todosOsTipos && estado.filtro.tipos.includes(tipo)}
            aoTocar={() => tocarTipo(tipo)}
          />
        ))}
      </ScrollView>
      <View style={estilos.acoes}>
        <Filtro rotulo="Só não vistos" ativo={estado.filtro.soNaoVistos} aoTocar={() => mudar(alternarSoNaoVistos)} />
        <View style={estilos.flex} />
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Marcar como vistos"
          onPress={() => mudar((atual) => marcarVistos(atual, lista.map((a) => a.id)))}
          hitSlop={8}
        >
          <Text style={estilos.acao}>Marcar como vistos</Text>
        </Toque>
        <Toque accessibilityRole="button" accessibilityLabel="Apagar todos" onPress={apagarDaTela} hitSlop={8}>
          <Text style={[estilos.acao, estilos.acaoPerigo]}>Apagar</Text>
        </Toque>
      </View>

      {erro ? <ErroDeLeitura titulo="Não deu para ler os avisos" mensagem={erro} /> : null}
      {avisos === null && carregando ? <Carregando texto="Lendo os avisos…" /> : null}
      {avisos !== null && lista.length === 0 ? (
        <Vazio
          titulo={estado.filtro.tipos.length === 0 ? 'Nenhum tipo escolhido' : 'Nenhum aviso aqui'}
          texto={
            estado.filtro.tipos.length === 0
              ? 'Toque em "Todos" ou escolha um tipo de aviso acima.'
              : 'Quando o caixa abrir, fechar, tiver sangria, reforço, despesa ou cancelamento, aparece aqui.'
          }
        />
      ) : null}

      {lista.length > 0 ? (
        <CartaoBranco semRecheio>
          {lista.map((aviso, i) => (
            <LinhaDoAviso
              key={aviso.id}
              aviso={aviso}
              visto={vistos.has(aviso.id)}
              aberto={aberto === aviso.id}
              ultima={i === lista.length - 1}
              aoTocar={() => abrir(aviso)}
              aoMarcarNaoVisto={() => {
                setAberto(null);
                mudar((atual) => marcarNaoVisto(atual, aviso.id));
              }}
              aoApagar={() => mudar((atual) => apagar(atual, [aviso.id]))}
            />
          ))}
        </CartaoBranco>
      ) : null}
    </ScrollView>
  );
}

function LinhaDoAviso({
  aviso,
  visto,
  aberto,
  ultima,
  aoTocar,
  aoMarcarNaoVisto,
  aoApagar,
}: {
  aviso: Aviso;
  visto: boolean;
  aberto: boolean;
  ultima: boolean;
  aoTocar: () => void;
  aoMarcarNaoVisto: () => void;
  aoApagar: () => void;
}) {
  const aspecto = ASPECTO[aviso.tipo];
  const corDoTitulo = aviso.tipo === 'FECHAMENTO' ? corDoFechamento(aviso.situacao) : cores.texto;
  return (
    <View style={[estilos.linha, !ultima && estilos.divisor]}>
      <Toque
        accessibilityRole="button"
        accessibilityLabel={`${visto ? '' : 'Não visto. '}${aviso.titulo}`}
        accessibilityState={{ expanded: aberto }}
        onPress={aoTocar}
        vibrar={false}
        style={estilos.linhaTopo}
      >
        <Medalhao tamanho={40} corFundo={aspecto.fundo}>
          <Icone nome={aspecto.icone} cor={aspecto.cor} tamanho={19} />
        </Medalhao>
        <View style={estilos.flex}>
          <View style={estilos.tituloLinha}>
            <Text style={[estilos.titulo, !visto && estilos.tituloNaoVisto, { color: corDoTitulo }]} numberOfLines={aberto ? undefined : 1}>
              {aviso.titulo}
            </Text>
            {!visto ? <View style={estilos.ponto} accessibilityElementsHidden /> : null}
          </View>
          {aviso.texto ? (
            <Text style={textos.fraco} numberOfLines={aberto ? undefined : 2}>
              {aviso.texto}
            </Text>
          ) : null}
          <Text style={textos.fraquissimo}>
            {[aviso.quem, quandoCurto(aviso.quando)].filter(Boolean).join(' · ')}
          </Text>
        </View>
      </Toque>

      {aberto ? (
        <View style={estilos.detalhe}>
          {aviso.motivo ? (
            <Text style={textos.fraco}>
              <Text style={estilos.rotulo}>Motivo: </Text>
              {aviso.motivo}
            </Text>
          ) : null}
          {aviso.itens.map((item) => (
            <View key={item.produto} style={estilos.item}>
              <Text style={[textos.fraco, estilos.flex]}>
                {item.quantidade}x {item.produto}
              </Text>
              {item.valor ? <Text style={textos.fraco}>R$ {item.valor}</Text> : null}
            </View>
          ))}
          {aviso.tipo === 'CANCELAMENTO' && aviso.valor ? (
            <Text style={estilos.rotulo}>Total cancelado: R$ {aviso.valor}</Text>
          ) : null}
          <View style={estilos.detalheAcoes}>
            <Toque accessibilityRole="button" accessibilityLabel="Marcar como não visto" onPress={aoMarcarNaoVisto} hitSlop={8}>
              <Text style={estilos.acao}>Marcar como não visto</Text>
            </Toque>
            <Toque accessibilityRole="button" accessibilityLabel="Apagar aviso" onPress={aoApagar} hitSlop={8}>
              <Text style={[estilos.acao, estilos.acaoPerigo]}>Apagar</Text>
            </Toque>
          </View>
        </View>
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { padding: 16, paddingBottom: 32, gap: 12 },
  filtros: { gap: 8, paddingRight: 16 },
  acoes: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  acao: { color: cores.destaque, fontSize: 13.5, fontWeight: '700' },
  acaoPerigo: { color: cores.perigo },
  flex: { flex: 1 },
  linha: { paddingHorizontal: 14, paddingVertical: 12 },
  divisor: { borderBottomWidth: 1, borderBottomColor: cores.borda },
  linhaTopo: { flexDirection: 'row', gap: 12, alignItems: 'flex-start' },
  tituloLinha: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  titulo: { flex: 1, fontSize: 15, fontWeight: '500' },
  tituloNaoVisto: { fontWeight: '800' },
  ponto: { width: 9, height: 9, borderRadius: 5, backgroundColor: cores.acento },
  detalhe: { marginTop: 10, marginLeft: 52, gap: 6 },
  rotulo: { color: cores.texto, fontWeight: '700', fontSize: 13 },
  item: { flexDirection: 'row', gap: 8 },
  detalheAcoes: { flexDirection: 'row', gap: 18, marginTop: 6 },
});

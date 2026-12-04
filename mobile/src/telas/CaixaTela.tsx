/**
 * A aba Caixa: o dinheiro bateu? (layout de 2026-11-01, imagem `_caixa.png`).
 *
 * Consultor e visualizador — não opera nada. De cima para baixo:
 *
 *  1. O cartão do resultado: a leitura de `consultor.ts` ("O caixa bateu…",
 *     "Faltaram R$ X…"), o total recebido e a diferença — falta e sobra
 *     separadas, como o PDV manda, sem nunca serem somadas aqui.
 *  2. Por forma de pagamento, com a barra que o PDV já calculou
 *     (`pagamentos_barra`): o app não divide dinheiro para saber a fatia.
 *  3. Mais vendidos no período.
 *  4. Turnos e movimentos da gaveta, atrás de "Ver turnos e movimentos" (fora
 *     da imagem, mantidos por decisão do Vitor). Turno a turno só em Hoje e
 *     Ontem; Semana e Mês trazem o resumo.
 */

import { ReactNode, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { ehZero, leituraDoCaixa, palavraDaSituacao } from '../dono/consultor';
import {
  MetricasDoDia,
  TurnoConferido,
  formatarReais,
  horaDoInstante,
  nomeDaForma,
} from '../dono/metricas';
import { diaEmTexto, diasAteHoje, mesDeHoje } from '../dono/periodos';
import { ordenarPor } from '../dono/produtos';
import { cores } from '../dono/tema';
import { Icone, NomeDoIcone } from './Icone';
import {

  AvatarDeProduto,
  Barra,
  Carregando,
  CartaoBranco,
  ErroDeLeitura,
  LinhaDaLista,
  Medalhao,
  SemDadosNoPeriodo,
  Secao,
  TituloDaTela,
  textos,
} from './PecasDoDono';
import { EscolhaDePeriodo } from './EscolhaDePeriodo';
import { CarregarDias, useDiasDoMes } from './useDiasDoMes';

const NOMES_DOS_MOVIMENTOS: [string, string][] = [
  ['REFORCO', 'Reforços'],
  ['SANGRIA', 'Sangrias'],
  ['DESPESA', 'Despesas'],
  ['CONSUMO_FUNCIONARIO', 'Consumo de funcionário'],
];

const ICONE_DA_FORMA: Record<string, NomeDoIcone> = {
  PIX: 'pix',
  CREDITO: 'cartao',
  DEBITO: 'cartao',
  DINHEIRO: 'dinheiro',
  CONSUMO_INTERNO: 'consumo',
};

export function CaixaTela({
  carregarDias,
  hoje,
}: {
  carregarDias: CarregarDias | null;
  hoje: Date;
}) {
  const [mes, setMes] = useState(() => mesDeHoje(hoje));
  const [dia, setDia] = useState(() => diaEmTexto(hoje));
  const doMes = useDiasDoMes(carregarDias, mes, hoje);
  const comDados = new Set(
    doMes.nome === 'pronto' ? Object.entries(doMes.docs).filter(([, v]) => v !== null).map(([k]) => k) : [],
  );
  const mudarMes = (novo: string) => {
    setMes(novo);
    const dias = diasAteHoje(novo, hoje);
    setDia(dias[dias.length - 1] ?? `${novo}-01`);
  };
  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <TituloDaTela titulo="Financeiro" apoio="O dinheiro bateu?" />
      <EscolhaDePeriodo
        modos={['dia']}
        mes={mes}
        aoMudarMes={mudarMes}
        selecao={{ tipo: 'dia', dia }}
        aoSelecionar={(s) => s.tipo === 'dia' && setDia(s.dia)}
        hoje={hoje}
        diasComDados={comDados}
      />
      {doMes.nome === 'carregando' ? <Carregando /> : null}
      {doMes.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler o caixa" mensagem={doMes.mensagem} /> : null}
      {doMes.nome === 'pronto' ? <Conteudo m={doMes.docs[dia] ?? null} /> : null}
    </ScrollView>
  );
}

function Conteudo({ m }: { m: MetricasDoDia | null }) {
  if (m === null) return <SemDadosNoPeriodo />;
  const formas = Object.entries(m.pagamentos);
  const top = ordenarPor(m.produtos, 'faturamento').slice(0, 3);
  return (
    <>
      <Resultado m={m} />

      <Secao titulo="Por forma de pagamento">
        {formas.length === 0 ? (
          <CartaoBranco>
            <Text style={textos.fraco}>Nenhum pagamento neste período.</Text>
          </CartaoBranco>
        ) : (
          <CartaoBranco semRecheio>
            {formas.map(([forma, valor], i) => (
              <LinhaDaLista key={forma} ultima={i === formas.length - 1}>
                <View style={estilos.linha}>
                  <Medalhao>
                    <Icone nome={ICONE_DA_FORMA[forma] ?? 'dinheiro'} cor={cores.destaque} tamanho={20} />
                  </Medalhao>
                  <View style={estilos.formaMeio}>
                    <Text style={textos.nome}>{nomeDaForma(forma)}</Text>
                    <View style={estilos.barraLinha}>
                      <Barra largura={m.pagamentosBarra[forma] ?? 0} altura={5} />
                    </View>
                  </View>
                  <Text style={textos.valor}>{formatarReais(valor)}</Text>
                </View>
              </LinhaDaLista>
            ))}
          </CartaoBranco>
        )}
      </Secao>

      {top.length > 0 ? (
        <Secao titulo="Mais vendidos no período">
          <CartaoBranco semRecheio>
            {top.map((p, i) => (
              <LinhaDaLista key={p.produto} ultima={i === top.length - 1}>
                <View style={estilos.linha}>
                  <AvatarDeProduto nome={p.produto} />
                  <Text style={[textos.nome, estilos.flex]} numberOfLines={1}>
                    {p.produto}
                  </Text>
                  <Text style={textos.valor}>{formatarReais(p.faturamento)}</Text>
                </View>
              </LinhaDaLista>
            ))}
          </CartaoBranco>
        </Secao>
      ) : null}

      <Secao titulo="Fechamento do caixa">
        {m.turnos.length === 0 ? (
          <Text style={textos.fraco}>Nenhum turno fechado neste dia.</Text>
        ) : (
          m.turnos.map((t) => <CartaoDoTurno key={t.id} turno={t} />)
        )}
      </Secao>

      <Secao titulo="Movimentos da gaveta">
        <CartaoBranco>
          {NOMES_DOS_MOVIMENTOS.map(([chave, nome]) => (
            <Linha key={chave} nome={nome} valor={formatarReais(m.movimentos[chave] ?? '0.00')} />
          ))}
        </CartaoBranco>
      </Secao>
    </>
  );
}

/** O cartão de cima: a leitura, o total recebido e a diferença. */
function Resultado({ m }: { m: MetricasDoDia }) {
  const leitura = leituraDoCaixa(m);
  const cor = leitura.tom === 'ok' ? cores.sucesso : leitura.tom === 'atencao' ? cores.aviso : cores.textoFraco;
  const { faltas, sobras } = m.caixa;
  const diferenca =
    ehZero(faltas) && ehZero(sobras)
      ? m.caixa.conferidos > 0
        ? 'Diferença: R$ 0,00'
        : null
      : [!ehZero(faltas) ? `Falta: ${formatarReais(faltas)}` : null, !ehZero(sobras) ? `Sobra: ${formatarReais(sobras)}` : null]
          .filter(Boolean)
          .join(' · ');
  const fundoDestaque =
    leitura.tom === 'ok' ? cores.sucessoSuave : leitura.tom === 'atencao' ? cores.avisoSuave : cores.superficie2;
  return (
    <CartaoBranco style={estilos.resultado}>
      <View style={estilos.status}>
        <Icone nome={leitura.tom === 'atencao' ? 'alerta' : 'conferido'} cor={cor} tamanho={18} />
        <Text style={[estilos.statusTexto, { color: cor }]}>{leitura.titulo}</Text>
      </View>
      {diferenca ? (
        <View style={[estilos.destaque, { backgroundColor: fundoDestaque, borderColor: cor }]} accessible accessibilityLabel={diferenca}>
          <Text style={[estilos.destaqueTexto, { color: cor }]}>{diferenca}</Text>
        </View>
      ) : null}
      <View>
        <Text style={textos.fraco}>Total recebido</Text>
        <Text style={estilos.total} adjustsFontSizeToFit numberOfLines={1}>
          {formatarReais(m.faturamento)}
        </Text>
      </View>
      {leitura.detalhes.map((d) => (
        <Text key={d} style={textos.fraco}>
          {d}
        </Text>
      ))}
    </CartaoBranco>
  );
}

function CartaoDoTurno({ turno: t }: { turno: TurnoConferido }) {
  const cor =
    t.situacao === 'EXATO'
      ? cores.sucesso
      : t.situacao === 'NAO_CONFERIDO'
        ? cores.textoFraco
        : t.situacao === 'FALTA'
          ? cores.perigo
          : cores.aviso;
  const conferido = t.situacao !== 'NAO_CONFERIDO';
  return (
    <CartaoBranco>
      <View style={estilos.cabecalhoTurno}>
        <Text style={estilos.turnoTitulo}>Turno {t.numero ?? t.id}</Text>
        <Text style={[estilos.selo, { color: cor, borderColor: cor }]}>{palavraDaSituacao(t.situacao)}</Text>
      </View>
      <Text style={textos.fraco}>
        {t.abertoPor ?? '—'} abriu · {t.fechadoPor ?? '—'} fechou
        {horaDoInstante(t.fechadoEm) ? ` às ${horaDoInstante(t.fechadoEm)}` : ''}
      </Text>
      {conferido ? (
        <>
          <Bloco titulo="Dinheiro">
            <Linha nome="Esperado" valor={formatarReais(t.esperadoDinheiro)} />
            <Linha nome="Contado" valor={formatarReais(t.contadoDinheiro)} />
            <Linha nome="Diferença" valor={formatarReais(t.diferencaDinheiro)} cor={cor} />
          </Bloco>
          <Bloco titulo="Maquininha">
            <Linha nome="Esperado" valor={formatarReais(t.esperadoMaquininha)} />
            <Linha nome="Contado" valor={formatarReais(t.contadoMaquininha)} />
            <Linha nome="Diferença" valor={formatarReais(t.diferencaMaquininha)} cor={cor} />
          </Bloco>
        </>
      ) : (
        <Text style={textos.fraco}>Este turno fechou sem contagem de valores.</Text>
      )}
      <Bloco titulo="Movimentos do turno">
        <Linha nome="Abertura" valor={formatarReais(t.valorAbertura)} />
        <Linha nome="Reforços" valor={formatarReais(t.reforcos)} />
        <Linha nome="Sangrias" valor={formatarReais(t.sangrias)} />
        <Linha nome="Despesas" valor={formatarReais(t.despesas)} />
      </Bloco>
      <Bloco titulo="Itens vendidos no turno">
        {t.itens.length === 0 ? (
          <Text style={textos.fraco}>O PDV ainda não enviou os itens deste turno.</Text>
        ) : (
          t.itens.map((item, i) => (
            <View key={`${item.produto}-${item.valorUnitario}-${i}`} style={estilos.itemVendido}>
              <View style={estilos.flex}>
                <Text style={textos.nome}>{`${item.quantidade}× ${item.produto}`}</Text>
                <Text style={textos.fraquissimo}>{`${formatarReais(item.valorUnitario)} cada`}</Text>
              </View>
              <Text style={textos.valor}>{formatarReais(item.valor)}</Text>
            </View>
          ))
        )}
      </Bloco>
      {t.observacao ? <Text style={estilos.observacao}>“{t.observacao}”</Text> : null}
    </CartaoBranco>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <View style={estilos.subbloco}>
      <Text style={estilos.subblocoTitulo}>{titulo}</Text>
      {children}
    </View>
  );
}

function Linha({ nome, valor, cor }: { nome: string; valor: string; cor?: string }) {
  return (
    <View style={estilos.linhaValor}>
      <Text style={textos.fraco}>{nome}</Text>
      <Text style={[textos.valor, cor ? { color: cor } : null]}>{valor}</Text>
    </View>
  );
}

const estilos = StyleSheet.create({
  itemVendido: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6 },
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 18 },
  flex: { flex: 1 },
  resultado: { gap: 12, paddingVertical: 20 },
  status: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  statusTexto: { fontSize: 14, fontWeight: '700', flexShrink: 1 },
  total: { color: cores.texto, fontSize: 36, fontWeight: '900', letterSpacing: -0.8 },
  destaque: { borderWidth: 1, borderRadius: 14, paddingVertical: 11, paddingHorizontal: 14 },
  destaqueTexto: { fontSize: 18, fontWeight: '800' },

  linha: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  formaMeio: { flex: 1, gap: 6 },
  barraLinha: { flexDirection: 'row', paddingRight: 24 },

  cabecalhoTurno: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  turnoTitulo: { color: cores.texto, fontSize: 16, fontWeight: '700' },
  selo: { fontSize: 12, fontWeight: '700', borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  subbloco: { marginTop: 6, gap: 2 },
  subblocoTitulo: { color: cores.textoFraquissimo, fontSize: 11, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase' },
  linhaValor: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 3 },
  observacao: { color: cores.textoFraco, fontSize: 13, fontStyle: 'italic', marginTop: 4 },
});

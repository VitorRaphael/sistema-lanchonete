/**
 * "Receber pagamento" (2026-11-07): o mesmo recebimento do PDV, no celular.
 *
 * Cada botão faz o que o PDV faz, pelo mesmo `PagamentoService` do Núcleo:
 *  - **Registrar pagamento** grava o recebimento. Se quitou a conta, a mesa
 *    fecha e o Núcleo imprime o **recibo de pagamento**; se foi parcial, a tela
 *    continua com o que falta e **nenhum papel sai** (o recibo é da conta
 *    fechada).
 *  - **Consumo** pede quem consumiu e a assinatura dele — é ela que prova a
 *    retirada, no lugar do PIN do gerente. A assinatura é feita em tela cheia
 *    (`AssinaturaTelaCheia`, 2026-11-25). O consumo do **próprio dono**, que só
 *    o app do dono vê (`eh_dono`), dispensa a assinatura: só ele lança.
 *
 * Regras que vêm do resto do app:
 *  - O app **não calcula dinheiro**: total, restante, "por pessoa" e troco
 *    chegam prontos. "Dividir" só escolhe qual dos seis valores já calculados
 *    mostrar (no PDV também é só exibição).
 *  - **Falha de impressão é âmbar**: o dinheiro já entrou quando o recibo falha,
 *    então não há "tentar de novo" (reenviar seria cobrar duas vezes).
 *  - O botão fica desligado durante o envio: sem idempotência por chave, dois
 *    toques são dois pagamentos.
 *  - **Nenhuma forma vem escolhida.** Um padrão passaria despercebido e o
 *    recebimento sairia na forma errada no fechamento do caixa.
 *
 * A mesma tela recebe os pedidos do totem (B2.3, temporário): com
 * `numeroDoTotem`, só os textos trocam "Mesa N" pelo número do pedido — o
 * recebimento e as regras são os mesmos.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import {
  ContaParaPagamento,
  FormaDePagamento,
  FuncionarioDoConsumo,
  PagamentoAceito,
} from '../contrato';
import { criarControleDeChave } from '../idempotencia';
import {
  Conexao,
  FalhaDoNucleo,
  contaParaPagamento,
  funcionariosDoConsumo,
  registrarPagamento,
} from '../nucleo';
import { Cartao, Toque, batida } from '../ui';
import { AssinaturaTelaCheia } from './AssinaturaTelaCheia';
import { TecladoDeNumeros } from './TecladoProprio';
import { useFotosDoCardapio } from './useFotosDoCardapio';
import { IconeCheck, IconeVoltar, MiniaturaDoProduto, numerosTabulares, visual } from './visualAtendente';

type Props = {
  conexao: Conexao;
  comandaId: number;
  /** A mesa da conta; `null` no pedido do totem, que vem com `numeroDoTotem`. */
  numeroDaMesa: number | null;
  /** "T-017": a conta é um pedido do totem (B2.3, temporário). */
  numeroDoTotem?: string | null;
  /** O aviso âmbar da pré-conta que não saiu (vem do "Fechar conta"), ou `null`. */
  avisoDaPreConta: string | null;
  /** "Voltar à mesa": a conta continua aberta, com o que já foi recebido. */
  aoVoltar: () => void;
  /** A conta quitada e o aviso lido: de volta ao salão. */
  aoConcluir: () => void;
  /** Algo mudou na conta (um pagamento parcial): o salão precisa reler. */
  aoMudar: () => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
};

/** Na ordem do mockup. */
const FORMAS: { forma: FormaDePagamento; rotulo: string }[] = [
  { forma: 'DINHEIRO', rotulo: 'Dinheiro' },
  { forma: 'PIX', rotulo: 'Pix' },
  { forma: 'DEBITO', rotulo: 'Débito' },
  { forma: 'CREDITO', rotulo: 'Crédito' },
  { forma: 'CONSUMO_INTERNO', rotulo: 'Consumo' },
];

type TextosDaConta = ReturnType<typeof textosDaConta>;

/** O que a tela diz sobre a origem da conta: a mesa, ou o pedido do totem (B2.3). */
function textosDaConta(numeroDaMesa: number | null, numeroDoTotem: string | null | undefined) {
  if (numeroDoTotem) {
    return {
      voltar: 'Voltar',
      voltarRotulo: 'Voltar aos pedidos do totem',
      sobretitulo: 'PEDIDO DO TOTEM',
      titulo: `Receber pagamento · ${numeroDoTotem}`,
      consumo: 'CONSUMO DO PEDIDO',
      concluido: `Pedido ${numeroDoTotem} pago`,
      concluidoTexto: 'Pagamento registrado. O pedido foi liberado para a cozinha.',
      papelSaiu: 'Pedido enviado à cozinha e recibo à impressora.',
      // Ao quitar saem dois papéis (cozinha e recibo): a falha pode ser de qualquer um.
      papelFalhou: 'O pagamento foi registrado, mas a impressão falhou. Avise o caixa e a cozinha.',
      concluir: 'Voltar aos pedidos do totem',
    };
  }
  return {
    voltar: 'Voltar à mesa',
    voltarRotulo: 'Voltar à mesa',
    sobretitulo: 'FECHAMENTO DE MESA',
    titulo: `Receber pagamento · Mesa ${numeroDaMesa}`,
    consumo: 'CONSUMO DA MESA',
    concluido: `Mesa ${numeroDaMesa} fechada`,
    concluidoTexto: 'Pagamento registrado. A mesa está livre.',
    papelSaiu: 'Recibo de pagamento enviado à impressora.',
    papelFalhou: 'O pagamento foi registrado, mas o recibo não saiu. Avise o caixa.',
    concluir: 'Voltar ao salão',
  };
}

/** "44.00" → "44,00": só troca o separador para o campo; não é conta. */
function paraOCampo(valor: string): string {
  return valor.replace('.', ',');
}

/** Quantos dígitos o valor aceita: até R$ 999.999,99. */
const MAXIMO_DE_DIGITOS = 8;

/**
 * "1000" → "10,00": o valor é digitado em centavos, como no numpad do PDV (a
 * vírgula entra sozinha). É só a forma de mostrar o que o garçom digitou, não
 * é conta. Sem dígito nenhum, devolve vazio.
 */
export function valorDosDigitos(digitos: string): string {
  const limpos = digitos.replace(/\D/g, '').replace(/^0+(?=\d)/, '');
  if (limpos === '') return '';
  const cheio = limpos.padStart(3, '0');
  return `${cheio.slice(0, -2).replace(/^0+(?=\d)/, '')},${cheio.slice(-2)}`;
}

/** "206,00" → "20600": o valor que a conta sugere, de volta para o teclado. */
function digitosDoValor(valor: string): string {
  return valor.replace(/\D/g, '').replace(/^0+(?=\d)/, '');
}

export function PagamentoTela({
  conexao,
  comandaId,
  numeroDaMesa,
  numeroDoTotem,
  avisoDaPreConta,
  aoVoltar,
  aoConcluir,
  aoMudar,
  aoFalhar,
}: Props) {
  const fotos = useFotosDoCardapio(conexao);
  const textos = textosDaConta(numeroDaMesa, numeroDoTotem);
  const [conta, setConta] = useState<ContaParaPagamento | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [pessoas, setPessoas] = useState(1);
  const [forma, setForma] = useState<FormaDePagamento | null>(null);
  /** O valor recebido, em centavos digitados no teclado próprio (ver `valorDosDigitos`). */
  const [digitos, setDigitos] = useState('');
  /** Logo depois de a tela sugerir o restante, o primeiro dígito começa um valor novo. */
  const [sugerido, setSugerido] = useState(false);
  const valor = valorDosDigitos(digitos);
  const [enviando, setEnviando] = useState(false);
  /** O que o último recebimento parcial deixou, para a tela dizer. */
  const [parcial, setParcial] = useState<string | null>(null);
  const [concluido, setConcluido] = useState<PagamentoAceito | null>(null);

  const [funcionarios, setFuncionarios] = useState<FuncionarioDoConsumo[]>([]);
  const [funcionarioId, setFuncionarioId] = useState<number | null>(null);
  const [assinatura, setAssinatura] = useState<string | null>(null);
  const [assinando, setAssinando] = useState(false);

  const tratar = useCallback(
    (falha: unknown, padrao: string): boolean => {
      if (falha instanceof FalhaDoNucleo) {
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return true;
        }
        setErro(falha.message);
      } else {
        setErro(padrao);
      }
      return false;
    },
    [aoFalhar],
  );

  const carregar = useCallback(async () => {
    try {
      const lida = await contaParaPagamento(conexao, comandaId);
      setConta(lida);
      setDigitos(digitosDoValor(paraOCampo(lida.restante)));
      setSugerido(true);
      setErro(null);
    } catch (falha) {
      tratar(falha, 'Não foi possível ler a conta.');
    }
  }, [conexao, comandaId, tratar]);

  useEffect(() => {
    void (async () => {
      await carregar();
    })();
  }, [carregar]);

  // A lista de quem pode consumir só é pedida quando "Consumo" é escolhido.
  useEffect(() => {
    if (forma !== 'CONSUMO_INTERNO' || funcionarios.length > 0) return;
    funcionariosDoConsumo(conexao)
      .then((r) => setFuncionarios(r.funcionarios))
      .catch((falha) => void tratar(falha, 'Não foi possível ler os funcionários.'));
  }, [forma, funcionarios.length, conexao, tratar]);

  const chaveDoPagamento = useRef(criarControleDeChave());

  function digitar(digito: string) {
    setDigitos((atual) => {
      const base = sugerido ? '' : atual;
      return base.length >= MAXIMO_DE_DIGITOS ? base : base + digito;
    });
    setSugerido(false);
  }

  function apagarDigito() {
    setDigitos((atual) => atual.slice(0, -1));
    setSugerido(false);
  }

  function escolher(nova: FormaDePagamento) {
    setForma(nova);
    setErro(null);
    // Trocar de forma descarta quem consumia e o traço: a assinatura é de UMA retirada.
    setFuncionarioId(null);
    setAssinatura(null);
  }

  const consumo = forma === 'CONSUMO_INTERNO';
  const consumidor = funcionarios.find((f) => f.id === funcionarioId) ?? null;
  const consumoDoDono = consumidor?.eh_dono === true;
  const podeRegistrar =
    forma !== null &&
    /[1-9]/.test(digitos) &&
    !enviando &&
    (!consumo || (funcionarioId !== null && (consumoDoDono || assinatura !== null)));

  async function registrar() {
    // O botão desligado já impede, mas o segundo toque pode chegar antes de a
    // tela repintar: dois envios seriam dois pagamentos.
    if (!podeRegistrar || forma === null) return;
    setEnviando(true);
    setErro(null);
    setParcial(null);
    const chave = chaveDoPagamento.current.obter();
    try {
      const aceito = await registrarPagamento(conexao, comandaId, {
        forma,
        valor,
        funcionario_id: consumo ? funcionarioId : null,
        assinatura: consumo && !consumoDoDono ? assinatura : null,
        chave,
      });
      chaveDoPagamento.current.limpar();
      aoMudar();
      if (aceito.comanda_fechada) {
        batida(aceito.impressao?.sucesso === false ? 'aviso' : 'sucesso');
        setConcluido(aceito);
        return;
      }
      batida('sucesso');
      setParcial(`Recebido R$ ${aceito.total_pago}. Falta R$ ${aceito.restante}.`);
      setForma(null);
      setFuncionarioId(null);
      setAssinatura(null);
      await carregar();
    } catch (falha) {
      if (tratar(falha, 'Não foi possível registrar o pagamento.')) return;
      batida('aviso');
    } finally {
      setEnviando(false);
    }
  }

  if (concluido !== null) {
    return <Concluido textos={textos} aceito={concluido} aoConcluir={aoConcluir} />;
  }

  const topo = (
    <View style={estilos.cabecalho}>
      <Toque
        accessibilityRole="button"
        accessibilityLabel={textos.voltarRotulo}
        onPress={aoVoltar}
        hitSlop={12}
        style={estilos.voltar}
      >
        <IconeVoltar cor={visual.acento} tamanho={20} />
        <Text style={estilos.voltarTexto}>{textos.voltar}</Text>
      </Toque>
      <Text style={estilos.sobretitulo}>{textos.sobretitulo}</Text>
      <Text accessibilityRole="header" style={estilos.titulo}>
        {textos.titulo}
      </Text>
      <Text style={estilos.comanda}>{`Comanda #${comandaId}`}</Text>
    </View>
  );

  if (conta === null) {
    return (
      <View style={estilos.tela}>
        {topo}
        {erro ? (
          <Cartao tom="perigo" style={estilos.cartaoErro}>
            <Text style={estilos.erro}>{erro}</Text>
          </Cartao>
        ) : (
          <ActivityIndicator color={visual.acento} size="large" style={estilos.carregando} />
        )}
      </View>
    );
  }

  const jaRecebido = conta.total_pago !== '0.00';

  return (
    <KeyboardAvoidingView style={estilos.tela} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      {topo}
      <ScrollView
        style={estilos.lista}
        contentContainerStyle={estilos.conteudo}
        keyboardShouldPersistTaps="handled"
        scrollEnabled
      >
        {avisoDaPreConta ? (
          <Cartao tom="aviso" style={estilos.cartaoAviso}>
            <Text style={estilos.avisoTexto}>{avisoDaPreConta}</Text>
          </Cartao>
        ) : null}

        <View style={estilos.cartao}>
          <Text style={estilos.secao}>{textos.consumo}</Text>
          {conta.itens.map((item, i) => (
            <View key={`${item.produto_id}-${i}`} style={[estilos.linha, i > 0 && estilos.linhaComDivisor]}>
              <MiniaturaDoProduto base64={fotos[String(item.produto_id)]} tamanho={32} />
              <Text style={estilos.linhaNome} numberOfLines={1}>
                <Text style={estilos.linhaQtd}>{item.quantidade}× </Text>
                {item.descricao}
              </Text>
              <Text style={[estilos.linhaValor, numerosTabulares]}>R$ {item.valor}</Text>
            </View>
          ))}

          <View style={estilos.total}>
            <Text style={estilos.totalRotulo}>Total da conta</Text>
            <Text style={[estilos.totalValor, numerosTabulares]}>R$ {conta.total}</Text>
          </View>

          {jaRecebido ? (
            <View style={estilos.porPessoa}>
              <Text style={estilos.porPessoaRotulo}>Já recebido</Text>
              <Text style={[estilos.porPessoaValor, numerosTabulares]}>R$ {conta.total_pago}</Text>
            </View>
          ) : null}
          {jaRecebido ? (
            <View style={estilos.porPessoa}>
              <Text style={estilos.porPessoaRotulo}>Falta receber</Text>
              <Text style={[estilos.restante, numerosTabulares]}>R$ {conta.restante}</Text>
            </View>
          ) : null}

          <View style={estilos.porPessoa}>
            <Text style={estilos.porPessoaRotulo}>{`Por pessoa (${pessoas})`}</Text>
            <Text style={[estilos.porPessoaValor, numerosTabulares]}>
              R$ {conta.por_pessoa[pessoas - 1]}
            </Text>
          </View>
          <View style={estilos.dividir}>
            <Text style={estilos.dividirRotulo}>DIVIDIR</Text>
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <Toque
                key={n}
                accessibilityRole="button"
                accessibilityLabel={`Dividir por ${n}`}
                accessibilityState={{ selected: pessoas === n }}
                vibrar={false}
                onPress={() => setPessoas(n)}
                style={[estilos.bolinha, pessoas === n && estilos.bolinhaAtiva]}
              >
                <Text style={[estilos.bolinhaTexto, pessoas === n && estilos.bolinhaTextoAtiva]}>{n}</Text>
              </Toque>
            ))}
          </View>
        </View>

        <View style={estilos.cartao}>
          <Text style={estilos.pagTitulo}>Registrar pagamento</Text>
          <Text style={estilos.pagSub}>Informe a forma e o valor recebido.</Text>

          <View style={estilos.formas}>
            {FORMAS.map(({ forma: f, rotulo }) => {
              const ativa = forma === f;
              return (
                <Toque
                  key={f}
                  accessibilityRole="button"
                  accessibilityLabel={rotulo}
                  accessibilityState={{ selected: ativa }}
                  vibrar={false}
                  onPress={() => escolher(f)}
                  style={[estilos.forma, ativa && estilos.formaAtiva]}
                >
                  <Text style={[estilos.formaTexto, ativa && estilos.formaTextoAtiva]}>{rotulo}</Text>
                  {ativa ? <IconeCheck cor={visual.acento} tamanho={20} /> : null}
                </Toque>
              );
            })}
          </View>

          {consumo ? (
            <View style={estilos.consumo}>
              <Text style={estilos.secao}>QUEM CONSUMIU</Text>
              <View style={estilos.quem}>
                {funcionarios.length === 0 ? (
                  <Text style={estilos.pagSub}>Carregando funcionários…</Text>
                ) : null}
                {funcionarios.map((f) => (
                  <Toque
                    key={f.id}
                    accessibilityRole="button"
                    accessibilityLabel={`Funcionário ${f.nome}`}
                    accessibilityState={{ selected: funcionarioId === f.id }}
                    vibrar={false}
                    onPress={() => {
                      // A assinatura é de UMA pessoa: trocar quem consumiu pede outra.
                      if (f.id !== funcionarioId) setAssinatura(null);
                      setFuncionarioId(f.id);
                    }}
                    style={[estilos.quemPilula, funcionarioId === f.id && estilos.quemPilulaAtiva]}
                  >
                    <Text
                      style={[estilos.quemTexto, funcionarioId === f.id && estilos.quemTextoAtivo]}
                      numberOfLines={1}
                    >
                      {f.nome}
                    </Text>
                  </Toque>
                ))}
              </View>
              {consumidor === null ? null : consumoDoDono ? (
                <Text style={[estilos.pagSub, estilos.valorRotulo]}>
                  Seu consumo: não precisa de assinatura.
                </Text>
              ) : (
                <>
                  <Text style={[estilos.secao, estilos.valorRotulo]}>ASSINATURA</Text>
                  <Toque
                    accessibilityRole="button"
                    accessibilityLabel={assinatura ? 'Assinar de novo' : 'Fazer assinatura'}
                    onPress={() => setAssinando(true)}
                    style={[estilos.assinar, assinatura !== null && estilos.assinado]}
                  >
                    {assinatura !== null ? <IconeCheck cor={visual.livre} tamanho={20} /> : null}
                    <Text style={[estilos.assinarTexto, assinatura !== null && estilos.assinadoTexto]}>
                      {assinatura !== null ? `Assinado por ${consumidor.nome} · assinar de novo` : 'Fazer assinatura'}
                    </Text>
                  </Toque>
                </>
              )}
              <AssinaturaTelaCheia
                visivel={assinando}
                nome={consumidor?.nome ?? null}
                aoConfirmar={(json) => {
                  setAssinatura(json);
                  setAssinando(false);
                }}
                aoCancelar={() => setAssinando(false)}
              />
            </View>
          ) : null}

          {parcial ? <Text style={estilos.parcial}>{parcial}</Text> : null}
          {erro ? <Text style={estilos.erro}>{erro}</Text> : null}
        </View>
      </ScrollView>

      <View style={estilos.rodape}>
        {/* O valor sendo digitado, sempre à vista acima do teclado. */}
        <View style={estilos.valorCampo} accessibilityLabel="Valor recebido" accessibilityRole="text">
          <Text style={estilos.valorRotuloFixo}>VALOR RECEBIDO</Text>
          <View style={estilos.valorLinha}>
            <Text style={estilos.valorMoeda}>R$</Text>
            <Text testID="valor-digitado" style={[estilos.valorTexto, !valor && estilos.valorVazio, numerosTabulares]}>
              {valor || '0,00'}
            </Text>
          </View>
        </View>
        <TecladoDeNumeros
          aoDigitar={digitar}
          aoApagar={apagarDigito}
          aoEnviar={() => void registrar()}
          rotuloEnviar="Registrar"
          nomeDoEnviar="Registrar pagamento"
          enviarDesligado={!podeRegistrar}
          enviarOcupado={enviando}
        />
      </View>
    </KeyboardAvoidingView>
  );
}

/** A conta quitada: o troco, se houve, e o que aconteceu com o recibo. */
function Concluido({
  textos,
  aceito,
  aoConcluir,
}: {
  textos: TextosDaConta;
  aceito: PagamentoAceito;
  aoConcluir: () => void;
}) {
  const reciboFalhou = aceito.impressao !== null && !aceito.impressao.sucesso;
  return (
    <View style={[estilos.tela, estilos.concluido]}>
      <IconeCheck cor={visual.livre} tamanho={64} />
      <Text accessibilityRole="header" style={estilos.concluidoTitulo}>{textos.concluido}</Text>
      <Text style={estilos.concluidoTexto}>{textos.concluidoTexto}</Text>
      {aceito.troco !== null ? (
        <Cartao tom="marca" style={estilos.troco}>
          <Text style={estilos.trocoRotulo}>TROCO</Text>
          <Text style={[estilos.trocoValor, numerosTabulares]}>R$ {aceito.troco}</Text>
        </Cartao>
      ) : null}
      {reciboFalhou ? (
        <Cartao tom="aviso" style={[estilos.troco, estilos.cartaoAviso]}>
          <Text style={estilos.avisoTexto}>
            {textos.papelFalhou}
            {aceito.impressao?.mensagem ? `\n\n${aceito.impressao.mensagem}` : ''}
          </Text>
        </Cartao>
      ) : (
        <Text style={estilos.concluidoTexto}>{textos.papelSaiu}</Text>
      )}
      <Toque
        accessibilityRole="button"
        accessibilityLabel={textos.concluir}
        onPress={aoConcluir}
        style={[estilos.registrar, estilos.botaoConcluido]}
      >
        <Text style={estilos.registrarTexto}>{textos.concluir}</Text>
      </Toque>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo },
  cabecalho: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, gap: 2 },
  voltar: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', height: 36, marginLeft: -2 },
  voltarTexto: { color: visual.acentoDestaque, fontSize: 17, fontWeight: '600' },
  sobretitulo: { color: visual.acentoDestaque, fontSize: 13, fontWeight: '700', letterSpacing: 0.8, marginTop: 6 },
  titulo: { color: visual.texto, fontSize: 26, fontWeight: '800' },
  comanda: { color: visual.textoFraco, fontSize: 13 },
  lista: { flex: 1, borderTopWidth: 1, borderTopColor: visual.borda },
  conteudo: { padding: 16, gap: 14 },
  carregando: { marginTop: 40 },
  cartaoErro: { margin: 16 },
  cartaoAviso: { backgroundColor: visual.avisoFundo },
  erro: { color: visual.ocupada, fontSize: 15, lineHeight: 21, marginTop: 10 },
  avisoTexto: { color: visual.aviso, fontSize: 14, lineHeight: 20 },
  parcial: { color: visual.acentoDestaque, fontSize: 14, fontWeight: '600', marginTop: 10 },

  cartao: {
    padding: 16,
    borderRadius: visual.raio,
    backgroundColor: visual.cartao,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  secao: { color: visual.textoFraco, fontSize: 12, fontWeight: '700', letterSpacing: 0.9 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10 },
  linhaComDivisor: { borderTopWidth: 1, borderTopColor: visual.borda },
  linhaNome: { flex: 1, color: visual.texto, fontSize: 15 },
  linhaQtd: { color: visual.textoFraco },
  linhaValor: { color: visual.texto, fontSize: 15, fontWeight: '600' },
  total: {
    marginTop: 8,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: visual.acentoBordaSuave,
    backgroundColor: visual.cartaoNoPedido,
  },
  totalRotulo: { color: visual.texto, fontSize: 17, fontWeight: '700' },
  totalValor: { color: visual.acentoDestaque, fontSize: 26, fontWeight: '900' },
  porPessoa: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 12 },
  porPessoaRotulo: { color: visual.textoFraco, fontSize: 15 },
  porPessoaValor: { color: visual.texto, fontSize: 15, fontWeight: '600' },
  restante: { color: visual.acentoDestaque, fontSize: 15, fontWeight: '800' },
  dividir: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 12 },
  dividirRotulo: { color: visual.textoFraco, fontSize: 12, fontWeight: '700', letterSpacing: 0.9, marginRight: 4 },
  bolinha: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: visual.controle,
  },
  bolinhaAtiva: { backgroundColor: visual.acento },
  bolinhaTexto: { color: visual.textoFraco, fontSize: 16, fontWeight: '700' },
  bolinhaTextoAtiva: { color: visual.acentoTexto },

  pagTitulo: { color: visual.texto, fontSize: 18, fontWeight: '700' },
  pagSub: { color: visual.textoFraco, fontSize: 13, marginTop: 2, marginBottom: 14 },
  formas: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  forma: {
    width: '48%',
    flexGrow: 1,
    height: 52,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: visual.borda,
    backgroundColor: visual.fundo,
  },
  formaAtiva: { borderColor: visual.acento, backgroundColor: visual.cartaoNoPedido },
  formaTexto: { color: visual.textoFraco, fontSize: 16, fontWeight: '600' },
  formaTextoAtiva: { color: visual.texto },
  valorRotulo: { marginTop: 18, marginBottom: 8 },
  valorCampo: {
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: visual.acento,
    backgroundColor: visual.superficie,
  },
  valorRotuloFixo: { color: visual.textoFraco, fontSize: 11, fontWeight: '800', letterSpacing: 0.9 },
  valorLinha: { flexDirection: 'row', alignItems: 'baseline', gap: 8 },
  valorMoeda: { color: visual.textoFraco, fontSize: 20 },
  valorTexto: { flex: 1, color: visual.texto, fontSize: 32, fontWeight: '800' },
  valorVazio: { color: visual.textoFraco },
  consumo: { marginTop: 18 },
  assinar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    minHeight: 52,
    borderRadius: 14,
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: visual.acento,
    backgroundColor: visual.cartaoNoPedido,
    paddingHorizontal: 14,
  },
  assinado: { borderStyle: 'solid', borderColor: visual.livreBorda, backgroundColor: visual.livreFundo },
  assinarTexto: { color: visual.acentoDestaque, fontSize: 15, fontWeight: '700' },
  assinadoTexto: { color: visual.livreTexto },
  quem: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 },
  quemPilula: {
    height: 38,
    paddingHorizontal: 14,
    justifyContent: 'center',
    borderRadius: 999,
    borderWidth: 1,
    borderColor: visual.borda,
    backgroundColor: visual.controle,
  },
  quemPilulaAtiva: { backgroundColor: visual.acento, borderColor: visual.acento },
  quemTexto: { color: visual.textoFraco, fontSize: 14, fontWeight: '600' },
  quemTextoAtivo: { color: visual.acentoTexto },

  rodape: { padding: 12, gap: 10, borderTopWidth: 1, borderTopColor: visual.borda, backgroundColor: visual.fundo },
  registrar: {
    height: 54,
    flexDirection: 'row',
    gap: 10,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: visual.acento,
  },
  botaoConcluido: { alignSelf: 'stretch' },
  registrarTexto: { color: visual.acentoTexto, fontSize: 17, fontWeight: '700' },

  concluido: { alignItems: 'center', justifyContent: 'center', padding: 24, gap: 14 },
  concluidoTitulo: { color: visual.texto, fontSize: 26, fontWeight: '800' },
  concluidoTexto: { color: visual.textoFraco, fontSize: 15, textAlign: 'center' },
  troco: { alignSelf: 'stretch', alignItems: 'center', gap: 4 },
  trocoRotulo: { color: visual.textoFraco, fontSize: 12, fontWeight: '700', letterSpacing: 0.9 },
  trocoValor: { color: visual.acentoDestaque, fontSize: 34, fontWeight: '900' },
});

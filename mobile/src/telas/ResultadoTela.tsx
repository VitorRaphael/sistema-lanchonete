/**
 * O que aconteceu com o pedido que acabou de sair.
 *
 * Esta tela existe por causa da regra 2 do contrato, e ela é toda sobre a cor:
 * **falha de impressão não é erro**. A venda está gravada, o cliente já pediu,
 * e o que faltou foi papel. Por isso o aviso é ÂMBAR e diz o que fazer ("avise
 * a cozinha") — vermelho faria o garçom achar que o pedido não entrou, e
 * "tentar de novo" duplicaria a comanda de um cliente de verdade. Não existe
 * botão de reenviar aqui, de propósito.
 *
 * O total vem pronto do Núcleo e é escrito como veio.
 */

import { useEffect, useState } from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';

import { cores } from '../cores';
import { PedidoAceito } from '../contrato';
import { Botao, Cartao, Rotulo, Toque, batida } from '../ui';
import { numerosTabulares, visual } from './visualAtendente';

type Props = {
  resultado: PedidoAceito;
  numeroDaMesa: number;
  aoVoltarAoSalao: () => void;
  aoContinuarNaMesa: () => void;
};

export function ResultadoTela({
  resultado,
  numeroDaMesa,
  aoVoltarAoSalao,
  aoContinuarNaMesa,
}: Props) {
  const impressao = resultado.impressao;
  const [detalhesAbertos, setDetalhesAbertos] = useState(false);

  // A batida distingue o que a cor também distingue: pedido e cupom ok é uma
  // pancada de sucesso; pedido gravado com cupom que não saiu é o aviso.
  useEffect(() => {
    batida(impressao.sucesso ? 'sucesso' : 'aviso');
  }, [impressao.sucesso]);

  return (
    <View style={estilos.tela}>
      <View style={estilos.centro}>
        <View style={estilos.selo}>
          <Text style={estilos.seloGlifo}>✓</Text>
        </View>
        <Text accessibilityRole="header" style={estilos.titulo}>
          Pedido enviado
        </Text>
        <Text style={estilos.linha}>
          Mesa {numeroDaMesa} · comanda #{resultado.comanda_id}
        </Text>
        <Text style={estilos.linha}>
          {resultado.itens_lancados}{' '}
          {resultado.itens_lancados === 1 ? 'item lançado' : 'itens lançados'}
        </Text>

        <Cartao style={estilos.totalCartao}>
          <Rotulo>Total da conta</Rotulo>
          {/* Como veio do Núcleo. O app nunca soma nem formata dinheiro. */}
          <Text style={[estilos.total, numerosTabulares]}>R$ {resultado.total}</Text>
        </Cartao>

        {!impressao.sucesso ? (
          <Cartao tom="aviso" style={estilos.aviso}>
            <Text style={estilos.avisoTitulo}>
              {impressao.enfileirado
                ? 'O cupom ficou guardado para reimprimir'
                : 'O cupom não saiu'}
            </Text>
            {/* O aviso para o garçom: curto e dito em português. */}
            <Text style={estilos.avisoTexto}>O pedido está registrado. Avise a cozinha.</Text>
            {/* O log técnico (socket/IP) fica recolhido: não é para o garçom. */}
            {impressao.mensagem ? (
              <>
                <Toque
                  accessibilityRole="button"
                  accessibilityState={{ expanded: detalhesAbertos }}
                  vibrar={false}
                  onPress={() => setDetalhesAbertos((aberto) => !aberto)}
                  style={estilos.detalhesBotao}
                >
                  <Text style={estilos.detalhesRotulo}>
                    {detalhesAbertos ? 'Ocultar detalhes técnicos' : 'Ver detalhes técnicos'}
                  </Text>
                </Toque>
                {detalhesAbertos ? (
                  <Text selectable style={estilos.detalhesTexto}>
                    {impressao.mensagem}
                  </Text>
                ) : null}
              </>
            ) : null}
          </Cartao>
        ) : null}
      </View>

      <View style={estilos.rodape}>
        <Botao rotulo="Voltar ao salão" aoTocar={aoVoltarAoSalao} />
        <Botao rotulo="Lançar mais nesta mesa" variante="link" aoTocar={aoContinuarNaMesa} />
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo, justifyContent: 'space-between' },
  centro: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 24, gap: 6 },
  selo: {
    width: 84,
    height: 84,
    borderRadius: 42,
    borderWidth: 2,
    borderColor: cores.sucesso,
    backgroundColor: visual.livreFundo,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 10,
  },
  seloGlifo: { color: visual.livreTexto, fontSize: 44, fontWeight: '800' },
  titulo: { color: visual.texto, fontSize: 26, fontWeight: '800', marginBottom: 4 },
  linha: { color: visual.textoFraco, fontSize: 15 },
  totalCartao: {
    marginTop: 22,
    alignItems: 'center',
    alignSelf: 'stretch',
    paddingVertical: 18,
    borderRadius: visual.raio,
    backgroundColor: visual.cartao,
  },
  total: { color: visual.acentoDestaque, fontSize: 40, fontWeight: '800' },
  // Âmbar, nunca vermelho. Ver o cabeçalho.
  aviso: { marginTop: 14, alignSelf: 'stretch', borderRadius: visual.raio, backgroundColor: visual.avisoFundo },
  avisoTitulo: { color: cores.aviso, fontSize: 16, fontWeight: '700' },
  avisoTexto: { color: visual.textoFraco, fontSize: 14, lineHeight: 20 },
  detalhesBotao: { alignSelf: 'flex-start', minHeight: 36, justifyContent: 'center' },
  detalhesRotulo: { color: visual.textoFraco, fontSize: 12, fontWeight: '600', textDecorationLine: 'underline' },
  detalhesTexto: {
    color: visual.textoFraco,
    fontSize: 12,
    lineHeight: 17,
    fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }),
    padding: 10,
    borderRadius: 12,
    backgroundColor: visual.superficie,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  rodape: { padding: 20, gap: 2 },
});

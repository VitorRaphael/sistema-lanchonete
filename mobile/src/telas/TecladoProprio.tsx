/**
 * Os teclados do atendente: próprios, e não os do sistema.
 *
 * O teclado do sistema sobe por cima do que o garçom está preenchendo (no
 * pagamento, o valor ficava escondido atrás dele), deixa passar vírgula e ponto
 * onde só cabe dígito e muda de um aparelho para outro. Aqui são dois, e cada
 * um só tem o que a tarefa pede:
 *
 *  - `TecladoDeNumeros`: 0–9, apagar e UM botão de enviar. É o do valor
 *    recebido, da senha do caixa e de qualquer número.
 *  - `TecladoDeLetras`: letras, espaço, apagar e "Pronto". É o da observação do
 *    item, do motivo de um cancelamento e da busca no cardápio. Um modo extra
 *    traz as letras acentuadas (á, ã, ç…) que o português precisa.
 *
 * Nenhum dos dois guarda texto: só avisa "digitou o 5", "apagou", "enviou". Quem
 * os usa guarda o valor e o mostra — é o que mantém o que está sendo digitado
 * sempre à vista (ver `EntradaDeTexto` e o valor recebido em `PagamentoTela`).
 */

import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Toque } from '../ui';
import { IconeCheck, visual } from './visualAtendente';

type Comuns = {
  aoDigitar: (caractere: string) => void;
  aoApagar: () => void;
  aoEnviar: () => void;
  /** O texto do botão de enviar. */
  rotuloEnviar: string;
  /** A rotulagem de acessibilidade do enviar (padrão: o próprio texto). */
  nomeDoEnviar?: string;
  enviarDesligado?: boolean;
  enviarOcupado?: boolean;
};

// ---------------------------------------------------------------------------
// Números
// ---------------------------------------------------------------------------

const LINHAS_NUMEROS = [
  ['1', '2', '3'],
  ['4', '5', '6'],
  ['7', '8', '9'],
] as const;

export function TecladoDeNumeros({
  aoDigitar,
  aoApagar,
  aoEnviar,
  rotuloEnviar,
  nomeDoEnviar,
  enviarDesligado = false,
  enviarOcupado = false,
}: Comuns) {
  return (
    <View style={estilos.teclado}>
      {LINHAS_NUMEROS.map((linha) => (
        <View key={linha.join('')} style={estilos.linha}>
          {linha.map((digito) => (
            <Tecla key={digito} rotulo={digito} nome={`Tecla ${digito}`} aoTocar={() => aoDigitar(digito)} grande />
          ))}
        </View>
      ))}
      <View style={estilos.linha}>
        <Tecla rotulo="⌫" nome="Apagar" aoTocar={aoApagar} grande discreta />
        <Tecla rotulo="0" nome="Tecla 0" aoTocar={() => aoDigitar('0')} grande />
        <TeclaEnviar
          rotulo={rotuloEnviar}
          nome={nomeDoEnviar ?? rotuloEnviar}
          aoTocar={aoEnviar}
          desligada={enviarDesligado || enviarOcupado}
          ocupada={enviarOcupado}
        />
      </View>
    </View>
  );
}

// ---------------------------------------------------------------------------
// Letras
// ---------------------------------------------------------------------------

const LINHAS_LETRAS = [
  ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
  ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l'],
  ['z', 'x', 'c', 'v', 'b', 'n', 'm'],
] as const;

const LINHAS_ACENTOS = [
  ['á', 'à', 'â', 'ã', 'ä'],
  ['é', 'è', 'ê', 'ë'],
  ['í', 'ì', 'î', 'ï'],
  ['ó', 'ò', 'ô', 'õ', 'ö'],
  ['ú', 'ù', 'û', 'ü', 'ç'],
] as const;

export function TecladoDeLetras({
  aoDigitar,
  aoApagar,
  aoEnviar,
  rotuloEnviar,
  nomeDoEnviar,
  enviarDesligado = false,
  enviarOcupado = false,
}: Comuns) {
  const [acentos, setAcentos] = useState(false);
  const [maiuscula, setMaiuscula] = useState(false);
  const linhas = acentos ? LINHAS_ACENTOS : LINHAS_LETRAS;
  const escrever = (letra: string) => {
    aoDigitar(maiuscula ? letra.toUpperCase() : letra);
    // Uma maiúscula por toque: é como se escreve "Sem cebola".
    if (maiuscula) setMaiuscula(false);
  };

  return (
    <View style={estilos.teclado}>
      {linhas.map((linha) => (
        <View key={linha.join('')} style={estilos.linha}>
          {linha.map((letra) => (
            <Tecla
              key={letra}
              rotulo={maiuscula ? letra.toUpperCase() : letra}
              nome={`Tecla ${letra}`}
              aoTocar={() => escrever(letra)}
            />
          ))}
        </View>
      ))}
      <View style={estilos.linha}>
        <Tecla
          rotulo="⇧"
          nome="Maiúscula"
          aoTocar={() => setMaiuscula((ligada) => !ligada)}
          discreta
          ativa={maiuscula}
          larga
        />
        <Tecla
          rotulo={acentos ? 'abc' : 'áé'}
          nome={acentos ? 'Letras' : 'Acentos'}
          aoTocar={() => setAcentos((ligado) => !ligado)}
          discreta
          larga
        />
        <Tecla rotulo="espaço" nome="Espaço" aoTocar={() => aoDigitar(' ')} espaco />
        <Tecla rotulo="⌫" nome="Apagar" aoTocar={aoApagar} discreta larga />
      </View>
      <TeclaEnviar
        rotulo={rotuloEnviar}
        nome={nomeDoEnviar ?? rotuloEnviar}
        aoTocar={aoEnviar}
        desligada={enviarDesligado || enviarOcupado}
        ocupada={enviarOcupado}
        larga
      />
    </View>
  );
}

// ---------------------------------------------------------------------------
// Teclas
// ---------------------------------------------------------------------------

function Tecla({
  rotulo,
  nome,
  aoTocar,
  grande = false,
  discreta = false,
  ativa = false,
  larga = false,
  espaco = false,
}: {
  rotulo: string;
  nome: string;
  aoTocar: () => void;
  grande?: boolean;
  discreta?: boolean;
  ativa?: boolean;
  larga?: boolean;
  espaco?: boolean;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={nome}
      accessibilityState={ativa ? { selected: true } : undefined}
      onPress={aoTocar}
      style={[
        estilos.tecla,
        grande && estilos.teclaGrande,
        discreta && estilos.teclaDiscreta,
        ativa && estilos.teclaAtiva,
        larga && estilos.teclaLarga,
        espaco && estilos.teclaEspaco,
      ]}
    >
      <Text style={[estilos.rotulo, grande && estilos.rotuloGrande, espaco && estilos.rotuloMenor]}>{rotulo}</Text>
    </Toque>
  );
}

function TeclaEnviar({
  rotulo,
  nome,
  aoTocar,
  desligada,
  ocupada,
  larga = false,
}: {
  rotulo: string;
  nome: string;
  aoTocar: () => void;
  desligada: boolean;
  ocupada: boolean;
  larga?: boolean;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={nome}
      accessibilityState={{ disabled: desligada, busy: ocupada }}
      disabled={desligada}
      onPress={aoTocar}
      style={[estilos.enviar, larga ? estilos.enviarLargo : estilos.teclaGrande, desligada && estilos.enviarDesligado]}
    >
      {larga ? <IconeCheck cor={visual.acentoTexto} tamanho={20} /> : null}
      <Text style={estilos.enviarTexto}>{rotulo}</Text>
    </Toque>
  );
}

const estilos = StyleSheet.create({
  teclado: { gap: 8, alignSelf: 'stretch' },
  linha: { flexDirection: 'row', gap: 6, justifyContent: 'center' },
  tecla: {
    flex: 1,
    height: 46,
    borderRadius: 10,
    backgroundColor: visual.superficie,
    borderWidth: 1,
    borderColor: visual.borda,
    alignItems: 'center',
    justifyContent: 'center',
  },
  teclaGrande: { height: 52, borderRadius: 14, flex: 1 },
  teclaDiscreta: { backgroundColor: visual.controle },
  teclaAtiva: { backgroundColor: visual.acento, borderColor: visual.acento },
  teclaLarga: { flex: 1.3 },
  teclaEspaco: { flex: 4 },
  rotulo: { color: visual.texto, fontSize: 19, fontWeight: '700' },
  rotuloGrande: { fontSize: 26 },
  rotuloMenor: { fontSize: 14, color: visual.textoFraco, fontWeight: '600' },
  enviar: {
    flexDirection: 'row',
    gap: 8,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: visual.acento,
    borderRadius: 14,
  },
  enviarLargo: { height: 52, alignSelf: 'stretch' },
  enviarDesligado: { opacity: 0.4 },
  enviarTexto: { color: visual.acentoTexto, fontSize: 17, fontWeight: '800' },
});

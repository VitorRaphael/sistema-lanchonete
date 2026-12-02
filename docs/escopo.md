# Escopo funcional (V1)

> Fechado em 2026-12-02 a partir da observação da loja e de conversas com a
> dona. O que ainda depende dela está marcado como **a confirmar**. O porquê de
> cada regra está em [`decisoes.md`](decisoes.md).

## 1. A operação

- Lanchonete pequena (cerca de 4 m × 2 m), 3 a 4 pessoas no balcão, **um caixa só**.
- Funciona de manhã à tarde (o horário fica configurável).
- Os produtos são **comprados prontos** e aquecidos na loja; o que se faz na hora
  são preparos simples na chapa (ovo mexido, pão na chapa, lanches).
- Pagamento em dinheiro, Pix, crédito e débito. A maquininha de cartão é avulsa,
  sem integração. **Não existe fiado nem desconto.**
- A emissão fiscal continua no sistema que a dona já usa, onde ela lança **o total
  do dia**. Este sistema não emite nota.

## 2. Totem de autoatendimento

- Três tablets na rede local da loja, em modo quiosque, sem depender de internet.
- O cliente monta o pedido, informa o nome e finaliza. A tela final mostra o
  **número do pedido em destaque** ("Seu pedido: 42 — pague no caixa").
- O pedido **não é venda**: nasce `AGUARDANDO_PAGAMENTO` e aparece na fila do caixa.
- Item **pausado** ou **esgotado** sai do cardápio do totem em poucos segundos.
  Se ele sair enquanto está no carrinho, o totem recusa o pedido dizendo qual item.
- **Inatividade:** depois de 30 s sem toque, um aviso de 10 s pergunta se o cliente
  quer continuar; sem resposta, o carrinho é descartado e o totem volta ao início.
- Quando o caixa está fechado, o totem mostra "fechado" e não aceita pedidos.

## 3. Caixa (desktop)

### 3.1 Fila em cartões (tela principal)
- Grade com os pedidos do totem, do mais antigo para o mais novo: número, nome,
  valor e hora.
- Botão **`+ Pedido Balcão`** para venda direta no caixa (pico ou totem fora do ar).
  O pedido de balcão usa a **mesma sequência de números** do totem.
- Sem mesas, salão ou app de garçom.
- A tela deve funcionar inteira por **teclado e mouse** (a máquina não tem toque).

### 3.2 Receber um pedido
Cada produto tem um tipo de atendimento: **`PRONTO`** (expositor, bebida, doce e o
que só é aquecido) ou **`PREPARO_LOCAL`** (feito na chapa).

- **Só itens `PRONTO`:** registra o pagamento, dá baixa no estoque e o cartão sai
  da tela. Não imprime nada de preparo.
- **Pelo menos um item `PREPARO_LOCAL`:**
  1. Registra o pagamento e dá baixa no estoque.
  2. Imprime a **comanda de preparo** (só os itens de preparo) e a **via do cliente
     com a senha** (o mesmo número do pedido). Uma impressora, dois cortes.
  3. Os itens prontos são entregues na hora; o cartão fica na tela em
     **"Em preparo"**, com outra cor.
  4. Tocar no corpo do cartão abre o detalhe; o botão **"Marcar como entregue"**
     conclui e tira o cartão da tela, com **"Desfazer"** por alguns segundos e uma
     lista de **"Entregues recentes"** para reabrir.

> **Regra da cozinha:** só se prepara o que tem comanda impressa. A comanda só
> existe depois do pagamento, então não há preparo sem venda.

### 3.3 Pedido que não foi pago
- O pedido **nunca some sozinho** da tela do caixa.
- A funcionária cancela com um motivo pronto ou escrito:
  *Cliente desistiu / não veio pagar · Pedido duplicado · Pedido errado (o cliente
  vai refazer) · Item em falta · Teste ou engano · Outro (escrever)*.
- O caixa **não edita** pedido: se o cliente quiser mudar, cancela e ele refaz.
- Para fechar o caixa, todo pedido aguardando precisa ser recebido ou cancelado.

### 3.4 Cancelar uma venda já paga
- Exige a senha de gerente e um motivo.
- Para cada item: **volta ao estoque** (item pronto devolvido) ou **perda** (já
  preparado ou estragado).

### 3.5 Caixa
- Abertura com troco, sangria, reforço, despesa e fechamento com conferência cega.
- No fechamento, a funcionária informa às cegas o **dinheiro contado** e os
  **totais da maquininha** (crédito e débito, do relatório da própria máquina);
  o sistema calcula as diferenças. O Pix é conferido pela dona no extrato.
- **Resumo do dia para o lançamento fiscal:** total, e quanto em dinheiro, Pix,
  crédito e débito.

## 4. Estoque (no caixa)

- Todo produto vendido como unidade pode ter **`controla_estoque`**. Na V1 isso
  vale para os itens `PRONTO`; insumos de preparo (ovo, pão) ficam para a ficha
  técnica de uma fase posterior.
- **Nunca negativo.** Cada produto tem um **estoque mínimo**: ao chegar nele, o item
  **sai do ar sozinho** (estado `ESGOTADO`) até uma nova entrada.
- **Reserva:** o pedido aguardando pagamento reserva as unidades. O que o totem
  pode vender é *saldo − reservado*, então dois totens não vendem a mesma última
  unidade.
- **Pausa manual** (`PAUSADO`) é independente: a dona ou o caixa pausam e reativam
  sem mexer no saldo.
- **Entradas** (com custo opcional), **perdas e avarias** (com motivo) e **ajustes**.
- **Conferência cega diária**, no fechamento: a funcionária digita só o que contou,
  sem ver o esperado. O contado vira o saldo e a divergência vai para a dona.
- O perfil de operadora **nunca vê o saldo** em nenhuma tela, para a conferência
  continuar cega.

## 5. App da Dona

A dona acompanha quase sempre de longe, então o app fala com a nuvem.

1. **Cardápio:** pausar e reativar itens.
2. **Estoque:** entrada e ajuste (sempre como diferença, "+24"), saldo atual e itens
   esgotados ou perto do mínimo.
3. **Avisos:** divergências da conferência, faltas de caixa, cancelamentos e perdas.
4. **Números:** faturamento, ticket médio, formas de pagamento, mais vendidos e um
   comparativo simples. O caixa calcula; o app só exibe.

### Avisos, por prioridade

| Quando | Aviso |
|---|---|
| **Na hora** | Fechamento com **falta** de dinheiro ou de cartão |
| | **Divergência** na conferência de estoque (faltou item) |
| | **Cancelamento de venda já paga** (quem, o quê, motivo) |
| | Item **esgotado** (precisa repor) |
| | Caixa **sem sinal** há mais de 30 min durante o expediente |
| | Cancelamentos de pedido não pago **acima do normal** no dia |
| **Resumo do dia** | Total e por forma de pagamento, número de vendas, ticket médio, pedidos cancelados antes do pagamento (com os motivos), perdas, entradas e itens abaixo do mínimo |
| **Quando ela abrir** | Estoque atual, histórico de 90 dias de avisos, métricas do dia, semana e mês |

## 6. Fora da V1 (pendências registradas)

- **Desconto ou combo de estudante.** Um botão no caixa para dar desconto num
  pedido do totem abriria brecha para desvio, por isso a V1 não tem desconto. Se a
  dona pedir, o caminho é um combo com preço próprio, cadastrado por ela.
- **Consumo de funcionário:** a confirmar com a dona.
- **Ficha técnica de insumos** (estoque de ovo, pão etc.).
- **Painel de senhas** numa TV.
- **Pagamento no próprio totem** (Pix ou maquininha integrada).
- **Identidade visual da loja** (a V1 usa um tema neutro; a marca dela entra no fim).

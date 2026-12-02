# Arquitetura

> Base: a arquitetura do [Sistema PDV](https://github.com/VitorRaphael/sistema-pdv),
> em produção num food truck. Este documento descreve o que muda para a lanchonete.

## 0. A regra que manda em todas as outras

**O sistema é um produto, não um protótipo.** Depois de instalado, ele precisa
funcionar **3 a 4 anos sem visita técnica**. Na dúvida entre uma função a mais e
uma falha a menos, fica a falha a menos. Por isso, todo componente responde a
três perguntas antes de entrar:

1. **Se isto quebrar, a loja continua vendendo?** Se não, ou ele sai do escopo ou ganha um plano B automático.
2. **Isto se mantém sozinho?** Log, fila, backup e banco não podem crescer sem limite nem pedir limpeza manual.
3. **A dona ou a funcionária conseguem resolver sem mim?** Toda falha esperada tem mensagem clara na tela e uma página no manual.

## 1. Componentes

```mermaid
flowchart LR
    T["Totem × 3<br/>React Native, quiosque"] -->|"HTTP na rede local"| C["Caixa<br/>Python + PySide6 + SQLite<br/>API local FastAPI"]
    C --> I["Impressora térmica<br/>comanda + senha"]
    C -->|"espelho de mão única:<br/>agregados, estado, avisos"| N[("Nuvem gratuita<br/>Firestore")]
    D["App da Dona<br/>React Native"] -->|"lê"| N
    D -->|"comandos"| N
    N -->|"o caixa busca, valida,<br/>aplica e responde"| C
```

- **Caixa:** a única fonte da verdade (SQLite). Vende, imprime, controla o estoque e serve a API local dos totens.
- **Totem:** só fala com o caixa pela rede local. Sem caixa, mostra "fechado".
- **Nuvem:** espelho. Pode ficar dias fora do ar sem que uma venda deixe de acontecer.
- **App da Dona:** lê da nuvem e envia comandos. Nunca escreve no banco.

## 2. Máquina de estados do pedido

```mermaid
stateDiagram-v2
    [*] --> AGUARDANDO_PAGAMENTO: totem finaliza
    [*] --> PAGO: pedido de balcão
    AGUARDANDO_PAGAMENTO --> PAGO: caixa recebe
    AGUARDANDO_PAGAMENTO --> CANCELADO_SEM_PAGAMENTO: motivo obrigatório
    PAGO --> CONCLUIDO: só itens PRONTO
    PAGO --> EM_PREPARO: tem item de preparo
    EM_PREPARO --> PRONTO: reservado para o painel de senhas
    EM_PREPARO --> CONCLUIDO: marcar como entregue
    PRONTO --> CONCLUIDO
    CONCLUIDO --> EM_PREPARO: desfazer / reabrir
    PAGO --> CANCELADO: senha de gerente, motivo
    EM_PREPARO --> CANCELADO
    CONCLUIDO --> CANCELADO
```

- **Número único do dia:** nasce com o pedido (totem ou balcão) e é também a
  senha de chamada. Buracos na sequência não atrapalham.
- **Sem expiração automática.** Pedido aguardando só sai por pagamento ou
  cancelamento com motivo.
- `PRONTO` existe no modelo desde o início para o painel de senhas não exigir
  migração depois.

## 3. Estoque

- **Livro-razão:** a tabela `movimentos_estoque` só recebe linhas novas (`ENTRADA`,
  `VENDA`, `ESTORNO`, `PERDA`, `AJUSTE_CONFERENCIA`, `AJUSTE_MANUAL`). O saldo em
  cache é atualizado na mesma transação, e um teste confere que ele é sempre a
  soma dos movimentos.
- **Reservado** é calculado (itens de pedidos `AGUARDANDO_PAGAMENTO`), não gravado.
- **Disponível no totem** = saldo − reservado − mínimo. Chegou a zero: `ESGOTADO`.
- **No balcão** a venda pode ir até saldo − reservado = 0 (a funcionária vê o
  produto físico). Nunca abaixo de zero. *(A confirmar com a dona.)*
- `PAUSADO` (manual) e `ESGOTADO` (calculado) são estados separados. Reativar um
  item esgotado só acontece com uma entrada.
- A conferência cega roda no fechamento, com o caixa sem vendas, então o
  esperado não muda durante a contagem.

**Ordem do fechamento:** (1) resolver pedidos aguardando → (2) conferência cega
de estoque → (3) conferência cega do caixa (dinheiro e maquininha) → (4) resumo
do dia impresso e enviado à dona.

## 4. Concorrência

| Situação | Tratamento |
|---|---|
| Dois totens pedem a última unidade | A reserva acontece na criação do pedido, dentro de uma transação. O segundo pedido é recusado com o nome do item. |
| Item pausado com o carrinho aberto | O totem consulta `GET /totem/versao-cardapio` (um número) a cada poucos segundos e recarrega o cardápio quando ele muda. Na finalização, o caixa recusa e diz qual item. |
| Totem reenvia o mesmo pedido (Wi-Fi caiu na resposta) | Chave de idempotência por pedido: o reenvio devolve o mesmo pedido. |
| Comando da dona chega duplicado | Id do comando é a chave: aplicado uma vez só. |
| Comando antigo (o caixa estava desligado) | O comando leva `valido_ate`; vencido, a resposta é `RECUSADO (expirado)`. |
| Ajuste de estoque pelo app durante vendas | Sempre como diferença (+24, −2), nunca como valor absoluto. |
| Acesso ao SQLite por várias threads | Uma `Session` por thread e escrita serializada; o SQLite em modo WAL. |

## 5. Funcionar sozinho por anos

| Risco | O que o sistema faz sozinho |
|---|---|
| Banco crescendo | Histórico eterno no SQLite. Medido no banco de teste do Sistema PDV (cerca de 840 bytes por venda com itens e pagamentos), mais os movimentos de estoque: **cerca de 150 MB por ano** para 400 vendas/dia, ou seja, cerca de 600 MB em 4 anos, para mais de 50 GB livres. `VACUUM` e verificação de integridade semanais, fora do expediente. |
| Fila da nuvem crescendo | Linhas enviadas há mais de 90 dias são apagadas; a varredura usa uma **marca d'água** para nunca reenviar o que já subiu. |
| Logs | Rotação por tamanho, com teto fixo em disco. |
| Backup | Diário e automático, com cópias rotativas no disco e uma cópia fora da máquina (ver §6). Falha de backup vira aviso para a dona. |
| Disco cheio | Verificação na abertura do caixa; abaixo de um limite, aviso na tela e para a dona. |
| Relógio errado (bateria da placa-mãe fraca) | Na abertura, o caixa compara a hora com a dos totens e a da nuvem; se divergir, avisa antes de vender. Sequência do dia e relatórios dependem disso. |
| Impressora desligada ou sem papel | A venda é concluída; a impressão vai para uma fila de contingência com botão "reimprimir". |
| Queda de energia no meio da venda | Transação atômica; ao religar, o caixa sobe sozinho com o Windows e retoma a fila. |
| Totem travado ou fechado | App fixado na tela (quiosque), volta sozinho ao abrir e reconecta ao Wi-Fi sem toque. |
| Nuvem fora do ar ou cota esgotada | Nada na venda espera a nuvem. O espelho tenta de novo depois, e o caixa mede o próprio consumo e diminui o ritmo antes da cota. |
| Mudança na nuvem gratuita ao longo dos anos | A nuvem fica atrás de uma interface (`ClienteDaNuvem`); trocar de provedor não mexe no caixa. Sem nuvem, a loja perde só o app da dona. |

**Versões congeladas:** todas as dependências com versão fixa, instalador
offline e nenhuma atualização automática do sistema. O que funciona no dia da
instalação é o que roda pelos próximos anos.

## 6. Recuperação sem o desenvolvedor

- **Tela de diagnóstico** no caixa: impressora, rede, totens conectados, último
  backup, espaço em disco, última sincronização e hora do sistema, em verde ou
  vermelho, com o que fazer em cada caso.
- **Manual embutido:** botão "Ajuda" em cada tela, com passo a passo e "o que
  fazer se…". O mesmo conteúdo vai impresso e em PDF para a dona.
- **Reinstalação em menos de 30 minutos:** um instalador único e "restaurar o
  último backup", documentados para que qualquer técnico, num PC novo, coloque a
  loja de volta no ar.
- **Backup fora da máquina:** a forma (pendrive fixo, conta de nuvem da dona ou
  as duas) é decidida com ela, e precisa ser automática.

## 7. Requisitos da máquina do caixa

A máquina da loja é um desktop de 2013: dual-core de 3,7 GHz, **4 GB DDR3 (3,2 GB
utilizáveis)**, SSD de 120 GB, Windows 10 Pro 22H2, sem tela de toque.

- **Meta de memória do caixa:** até 300 MB com a API local e o espelho ligados,
  medidos na própria máquina antes da entrega.
- Interface sem animações pesadas e operável por teclado.
- O Windows 10 não recebe mais atualizações de segurança. A mitigação está em
  [`decisoes.md`](decisoes.md) (D13).

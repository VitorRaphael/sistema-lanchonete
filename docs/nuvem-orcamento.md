# Orçamento da nuvem (Firestore, plano gratuito)

## Limites do plano gratuito

| Recurso | Cota gratuita |
|---|---|
| Leituras de documento | 50.000 por dia |
| Escritas de documento | 20.000 por dia |
| Exclusões de documento | 20.000 por dia |
| Armazenamento | 1 GiB |
| Saída de dados | 10 GiB por mês |

As cotas zeram à meia-noite do horário do Pacífico (umas 4h–5h em Brasília). No
plano gratuito, estourar **bloqueia** até a cota zerar; não gera cobrança.
**Não há TTL** no plano gratuito: a exclusão de dados antigos é feita pelo
próprio caixa.

## Premissas

- 400 vendas por dia, expediente de 10 h.
- Métricas sobem a cada 5 min, **só quando mudam**.
- Nenhum documento por venda: sobem agregados, o estado atual (cardápio e
  estoque, um documento cada) e os avisos.

## Conta diária

| Operação | Conta | Por dia |
|---|---|---|
| **Escritas** | | |
| Métricas (dia, semana, mês, comparativo) | 120 ciclos × 4 documentos | 480 |
| Estoque atual (um documento com todos os produtos) | 120 ciclos | 120 |
| Saúde do caixa (sinal de vida, último backup, disco) | a cada 10 min no expediente | 60 |
| Cardápio atual (pausas e esgotados) | por mudança | ~20 |
| Avisos | | ~40 |
| Comandos da dona (criação + resposta) | | ~40 |
| **Total** | | **~760 (3,8% da cota)** |
| **Leituras** | | |
| Caixa buscando comandos (uma consulta vazia conta 1 leitura) | a cada 10 s no expediente + a cada 5 min fora dele | ~3.800 |
| App da dona (aberturas, avisos, atualizações em tempo real) | | ~400 |
| Limpeza diária (busca do que venceu) | | ~50 |
| **Total** | | **~4.250 (8,5% da cota)** |
| **Exclusões** (avisos com mais de 90 dias) | | **~40 (0,2%)** |

**Princípio:** as escritas dependem do **relógio** (ciclos), não do **movimento**.
Um dia com 1.000 vendas custa praticamente o mesmo que um com 400.

## Armazenamento

| Conteúdo | Por ano | Em 4 anos |
|---|---|---|
| Métricas (≈ 8 KB/dia, ~3× com índices) | ~10 MB | ~40 MB |
| Avisos (90 dias × 40 × 1 KB, fixo) | ~4 MB | ~4 MB |
| Estado atual e comandos | < 1 MB | < 1 MB |
| **Total** | | **< 50 MB (5% de 1 GiB)** |

Para comparar, um documento por venda guardado para sempre ocuparia cerca de
290 MB por ano (600 MB ou mais com índices) e **estouraria em cerca de 2 anos**.

## Proteções

- O caixa conta as próprias operações do dia. Acima de 40% da cota, ele alonga os
  intervalos sozinho.
- Um disjuntor para o envio se um erro tentar gravar em laço, e avisa.
- Os campos que ninguém consulta ficam sem índice automático.
- Se a nuvem sumir (fim do plano gratuito, mudança de regra), a loja continua
  vendendo; só o app da dona para. A troca de provedor fica atrás da interface
  `ClienteDaNuvem`.

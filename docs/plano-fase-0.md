# Plano da Fase 0 e da demo

> Ponto de partida: commit `1b0ad01` (base do Sistema PDV com nome próprio).
> Cada passo termina com a suíte verde e um commit.

## Modelo do pedido: dois eixos

O pedido (no código, ainda `Comanda`) tem **dois estados independentes**:

| Eixo | Valores | Quem muda |
|---|---|---|
| **Dinheiro** (`status`) | `ABERTA` (= aguardando pagamento) → `FECHADA` (paga) ou `CANCELADA` | pagamento e cancelamento |
| **Entrega** (`preparo`) | `SEM_PREPARO` · `EM_PREPARO` → `ENTREGUE` | "Marcar como entregue" e "Desfazer" |

`FECHADA` e `CANCELADA` continuam terminais: o espelho da nuvem depende disso.
Desfazer uma entrega mexe só no eixo da entrega, nunca no dinheiro.

## Passos

- [x] **P0** Importar a base, trocar o nome do pacote, do comando e das pastas de dados.
- [x] **P1** Tirar as mesas (domínio, serviços, telas, API, sementes, testes), a API do garçom e a oferta inteligente; ícone neutro.
- [ ] **P2** Tirar o garçom, o funcionário e o consumo interno (assinatura, quitação, saldo devedor). *Parcial:* saíram da tela (Funcionários e a forma "Consumo"); o código sai depois da demo, antes da loja.
- [x] **P3** Tema neutro (azul e cinza-frio), sem a logo e as cores de outra loja; nome da loja vindo de Configurações e logo de `<pasta de dados>/marca/logo.png`.
- [x] **P4** Produto com `tipo_atendimento` (`PRONTO`/`PREPARO_LOCAL`); pedido com o eixo da entrega (`preparo`, `entregue_em`), marcar como entregue, Desfazer, fila e pedido de balcão na mesma sequência do totem.
- [x] **P5** Tela de fila em cartões (totem + balcão), receber, comanda de preparo + via com senha, marcar como entregue, Desfazer, Entregues recentes, cancelar com motivo pronto. O totem não imprime mais ao criar; tudo sai depois do pagamento, e só se houver item da chapa.
- [x] **P6** Base de migração nova: `0001_inicial`, gerada dos modelos e conferida contra o schema antigo (restrições e valores padrão do banco mantidos). Um teste acusa modelo sem migração.
- [ ] **P7** App mobile: totem e app da dona. *Feito para a demo:* cópia do app do Sistema PDV em `mobile/`, sem o garçom; tema neutro e ícone próprio; pacote `com.sistemalanchonete.app` e esquema `sistemalanchonete://`; o totem mostra a senha ("017"), inatividade de 30 s + 10 s, e só usa rotas que o caixa tem; o app da dona sem "Bater Pedidos" e Funcionários, com a aba Estoque de demonstração. *Falta:* chave de assinatura própria (o APK da demo é assinado com a de depuração), projeto EAS e tirar do código as telas do garçom.
- [x] **P8** Banco de demonstração: cardápio fictício de lanchonete de faculdade na semente (com o que vai para a chapa), opção "Vai para a chapa" no cadastro de produto e `tools/ambiente_de_teste.py` refeito (30 dias de manhã e tarde, totem e balcão, `--com-fila`). Nomes do projeto antigo trocados no título, no log, nos backups e no instalador (com `AppId` próprio).

## Pendências anotadas no caminho
- Depois da demo: o pedido de balcão não tem adicional nem observação (V1); a
  dona diz se faz falta. `imprimir_comanda` (mecânica herdada, imprime todos os
  itens) sai junto com o código da mesa, no fim do P2.
- `tools/resetar_banco.py` ainda fala de mesas; refazer ou apagar.
- P7: recriar o teste que compara os textos de pareamento do caixa e do app (o esquema já é `sistemalanchonete://` dos dois lados).
- O banco da demo agora tem 180 dias, só da manhã (7h–12h); `--publicar` sobe a base ao Firebase de teste.
- Python fixado (o CI usa 3.12; o venv local é 3.14): decidir e congelar a versão do `.exe`.

## Fora da demo
Estoque (Fase 2), nuvem e app da dona (Fase 3), troca do nome `Comanda` → `Pedido`
no código.

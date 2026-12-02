# Registro de decisões

> Cada decisão tem o contexto, a escolha e o porquê. Uma decisão só muda com
> uma nova entrada que cite a antiga.

## D00 — Produto para durar, não protótipo *(regra absoluta)*
**Contexto:** a cliente é real e o desenvolvedor não tem como dar manutenção
presencial.
**Decisão:** o que for entregue precisa funcionar de 3 a 4 anos sem visita. Se
preciso, entrega-se menos, desde que funcione 100%. Cada fase só começa depois que
a anterior roda na loja sem incidentes.
**Porquê:** um bug que exige visita custa mais à relação com a cliente do que uma
função que chega depois.

## D01 — Novo repositório a partir do Sistema PDV, com schema novo
**Decisão:** copiar o código do Sistema PDV para um repositório próprio e começar
com uma base nova de migrações.
**Porquê:** várias migrações do Sistema PDV semeiam ou corrigem o cardápio de
outra loja pelo nome. Uma biblioteca comum aos dois projetos seria cedo demais e
amarraria um ao outro.

## D02 — Um número só por pedido, que também é a senha
**Porquê:** número de pedido e senha de chamada diferentes confundem o cliente.
Os buracos na sequência (cancelados, pedidos só com item pronto) não atrapalham.

## D03 — Pedido aguardando pagamento nunca expira sozinho
**Contexto:** um tempo de 45 a 90 s faria sumir o pedido de quem está na fila.
**Decisão:** sai só por pagamento ou por cancelamento com motivo (lista pronta e
texto livre). No totem, a inatividade é tratada à parte: 30 s sem toque, aviso de
10 s, e o carrinho é descartado.
**Porquê:** um pedido que some sozinho gera discussão no balcão e esconde
desvios. O cancelamento com motivo deixa rastro.

## D04 — O caixa não edita pedido
**Decisão:** se o cliente quiser mudar, cancela e ele refaz no totem ou no balcão.
**Porquê:** menos telas, menos regras e nenhuma brecha para cobrar uma coisa e
registrar outra.

## D05 — Sem desconto na V1
**Porquê:** um desconto aplicado no caixa a um pedido do totem é a brecha clássica
de desvio (cobra cheio, registra com desconto). Se a dona quiser um preço de
estudante, ele vira um combo com preço próprio, cadastrado por ela.

## D06 — Estoque nunca negativo, com reserva e estoque mínimo
**Decisão:** o pedido aguardando reserva as unidades; o item sai do ar sozinho
ao chegar no mínimo e só volta com uma entrada.
**Porquê:** é o pedido da dona ("acabou, sai do ar"). A reserva resolve a disputa
entre os totens sem travar a venda no caixa.

## D07 — Estoque só de produtos vendidos como unidade na V1
**Porquê:** sem ficha técnica, vender "pão na chapa" não baixa pão, e toda
conferência de insumo acusaria divergência. Alerta que sempre dispara é alerta que
ninguém lê.

## D08 — Conferência cega diária no fechamento
**Porquê:** com o caixa sem vendas, o esperado não muda durante a contagem. O
contado vira o saldo (o físico é a verdade) e a divergência vai para a dona.

## D09 — Fechamento confere dinheiro e maquininha às cegas
**Porquê:** a maquininha não é integrada. Os totais de crédito e débito do
relatório dela, digitados às cegas, pegam erro de forma de pagamento e desvio.

## D10 — Resumo fiscal = total do dia por forma de pagamento
**Porquê:** é como a dona lança no sistema fiscal hoje. Sem integração, e sem
emitir nota.

## D11 — Nuvem: Firestore gratuito, só agregados, estado e avisos
**Decisão:** projeto exclusivo da cliente; nada de documento por venda; avisos com
retenção de 90 dias, apagados pelo próprio caixa.
**Porquê:** o plano gratuito não tem TTL e um documento por venda estouraria o
1 GiB em cerca de 2 anos. A conta está em [`nuvem-orcamento.md`](nuvem-orcamento.md).
O nome do cliente do totem nunca sobe.

## D12 — Comandos da dona só pela nuvem
**Contexto:** a dona acompanha quase sempre de longe.
**Decisão:** um único caminho (nuvem). O caixa busca comandos a cada 10 s no
expediente; o efeito leva de 10 a 20 s.
**Porquê:** dois caminhos (rede local e nuvem) dobram os testes e os modos de
falha, e o ganho é pequeno.

## D13 — O sistema cabe na máquina que já existe
**Contexto:** desktop de 2013, 4 GB de RAM (3,2 GB utilizáveis), Windows 10 22H2
sem atualizações de segurança e um processador que não roda Windows 11.
**Decisão:** não propor compra nem ampliação de hardware. O caixa é que precisa
caber: meta de **até 300 MB** de memória com a API local e o espelho ligados,
medida na própria máquina. Na apresentação, medir quanto o Windows e o que ela
já usa (navegador, sistema fiscal) ocupam com o PC parado. O PC fica dedicado
ao caixa e ao fiscal, com firewall ativo e a API escutando só na rede privada.
A cópia do backup fora da máquina e o roteiro de reinstalação são o seguro
contra a perda do PC.
**Porquê:** travamento num pico é a pior falha possível, e a margem de memória é
pequena. Um PC de 13 anos pode morrer nos próximos 4, e a loja precisa voltar ao
ar em outra máquina sem o desenvolvedor.

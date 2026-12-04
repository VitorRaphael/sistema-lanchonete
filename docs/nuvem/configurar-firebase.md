# Configurar o Firebase da lanchonete

O caixa funciona sem internet; a nuvem só serve ao app da dona (D11). O projeto
é **exclusivo da loja**: nunca o de outro cliente. A ferramenta de teste recusa
o projeto do Sistema PDV pelo id.

Há dois projetos, com os mesmos passos:

| Projeto | Para quê | Pasta de dados do caixa |
|---|---|---|
| `sistema-lanchonete-teste` | apresentação e testes, com a base de demonstração | `~/.sistema_lanchonete_teste/` |
| o da loja (a criar na instalação) | a loja de verdade | a do caixa instalado |

## 1. Projeto e Firestore

1. <https://console.firebase.google.com> → **Adicionar projeto**. Google
   Analytics **desligado**.
2. **Firestore Database** → Criar banco de dados → **Edição Standard** → local
   `southamerica-east1` (não muda depois) → modo de produção.
3. **Firestore → Regras:** colar o arquivo inteiro
   [`firestore.rules`](firestore.rules) e **Publicar**.

## 2. A chave do caixa (service account)

**Configurações do projeto → Contas de serviço → Gerar nova chave privada.** O
arquivo vai para `<pasta de dados>/nuvem/credencial.json` e **nunca** entra no
repositório, no `.exe` ou numa conversa: ele dá escrita no banco. Ao lado dele,
`<pasta de dados>/nuvem/nuvem.json`:

```json
{
  "projeto_id": "<id do projeto>",
  "restaurante_id": "lanchonete-teste",
  "credencial": "credencial.json"
}
```

**Por que a chave fica fora da pasta do projeto (de propósito):** a pasta de
dados do caixa (`~/.sistema_lanchonete_teste/` no teste, a do caixa instalado
na loja) não é o repositório. Um arquivo que nunca está dentro do repositório
não sobe nem com um `git add .` distraído. São três proteções em camadas:

1. **Fora do repositório:** a chave mora só na pasta de dados, nunca na pasta
   do código.
2. **`.gitignore`:** bloqueia `credencial*.json`, se alguém copiar a chave para
   dentro por engano.
3. **Permissões:** pasta `nuvem/` com `700` e `credencial.json` com `600`
   (só o usuário do caixa lê).

Para mover o arquivo baixado sem abri-lo:

```bash
mkdir -p <pasta de dados>/nuvem && chmod 700 <pasta de dados>/nuvem
mv ~/Downloads/<id do projeto>-firebase-adminsdk-*.json <pasta de dados>/nuvem/credencial.json
chmod 600 <pasta de dados>/nuvem/credencial.json
```

Nunca abra, copie para a conversa ou tire print da chave. Se ela vazar:
**Contas de serviço → Gerenciar permissões da conta de serviço**, apague a
chave vazada e gere outra nesta mesma tela.

## 3. O app da dona

1. **Authentication** → E-mail/senha ativado. **Users → Adicionar usuário**
   (e-mail e senha da dona). Não há cadastro dentro do app, de propósito.
   Anote o **UID**.
2. **Configurações do projeto → Geral → Seus apps → Web (`</>`)**, sem Hosting.
   Os quatro campos `apiKey`, `authDomain`, `projectId` e `appId` vão para
   `mobile/.env` (modelo em `mobile/.env.example`). Não são segredo: quem
   protege os dados são as regras e a conta.
3. O vínculo `donos/{UID} → restaurante_id` diz qual loja a conta lê. Na base de
   teste ele é criado pela ferramenta (abaixo).

## 4. Subir a base de teste

```bash
.venv/bin/python tools/ambiente_de_teste.py --publicar --vincular-dona <UID>
```

Usa o mesmo espelho do caixa (`nuvem/worker.py`): agregados por dia, semana e
mês, as últimas vendas, turnos e avisos.

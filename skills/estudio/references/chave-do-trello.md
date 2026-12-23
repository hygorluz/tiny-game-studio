# Ligar a leitura dos boards por código

Para o dono do estúdio. Leva uns dez minutos e se faz uma vez. Com isto o estúdio lê os boards sozinho, sem gastar com
agentes quando nada mudou. É opcional: sem a chave, tudo funciona como antes.

O acesso é **só de leitura**: com ele ninguém cria, move, comenta nem apaga nada no Trello. Ele alcança tudo o que a sua conta
vê, então trate o token como uma senha: não mande a ninguém, nem cole no chat. Quem cola é você, no arquivo do passo 1.

## Criar e colar

1. Abra o Terminal, vá à pasta do estúdio e rode estes dois comandos. O primeiro cria um arquivo só seu, fora do git; o
   segundo o abre (é do Mac; noutro sistema, abra o arquivo no editor de texto):

   ```bash
   bin/estudio boards --preparar
   open -e ~/.config/estudio/trello-leitura.txt
   ```

2. No navegador, já na sua conta do Trello, abra <https://trello.com/apps/admin> e clique em **New** (Novo).
3. Preencha: nome `Leitura do estúdio`, o workspace dos seus boards, e o seu e-mail e nome onde pedir. Se perguntar sobre
   Power-Up, escolha que o app **não** usa Power-Up. Clique em **Create** (Criar).
4. O Trello pode abrir o app na página **OAuth 2.0** (tipo de segurança do cliente, ID do cliente, URL de retorno, lista de
   permissões). **Não é ela:** não preencha nem mude nada ali, e o "ID do cliente" não é a chave. No menu da esquerda, clique
   em **Trello Auth** e, nessa outra página, em **Generate a new API Key** (gerar chave).
5. Copie a **API Key** e cole no arquivo, depois de `chave =`. Não use o "Secret", nem o link "Token" dessa página: o acesso
   que ele pede pode incluir escrita.
6. Copie o endereço abaixo para a barra do navegador, troque `SUA_CHAVE` pela mesma API Key e tecle Enter:

   ```text
   https://trello.com/1/authorize?expiration=never&scope=read&response_type=token&key=SUA_CHAVE
   ```

7. Confira o que a página pede: só **ler** os seus dados. Se ela falar em criar, alterar ou escrever, feche e volte ao passo 6.
   Está certo: clique em **Allow** (Permitir).
8. Copie o token que aparece e cole no arquivo, depois de `token =`. Salve e feche.
9. Confira no Terminal. Tem de aparecer "a chave lê este board" para cada board:

   ```bash
   bin/estudio boards --conferir
   ```

O token não vence. Quer que vença: no passo 6, troque `never` por `30days` e refaça os passos 6 a 9 todo mês.

## Desligar

1. Abra <https://trello.com/u/my/account> e desça até **Applications** (Aplicativos).
2. Ao lado de `Leitura do estúdio`, clique em **Revoke** (Revogar). A chave para de funcionar.
3. Apague o arquivo: `rm ~/.config/estudio/trello-leitura.txt`. O estúdio volta a ler como antes.

Achou que alguém viu o token? Faça só o passo 2 e depois refaça os passos 6 a 9 de "Criar e colar".

## Para quem instala o estúdio

- Outro lugar para o arquivo: a variável `ESTUDIO_TRELLO_CHAVE`, com o caminho inteiro. Serve a dois estúdios na mesma máquina.
- O comando recusa o arquivo que outros usuários podem abrir e o que está dentro de uma pasta com git.
- De onde vieram os passos, na documentação do Trello: [chave](https://developer.atlassian.com/cloud/trello/guides/rest-api/api-introduction/),
  [autorização](https://developer.atlassian.com/cloud/trello/guides/rest-api/authorization/),
  [app novo](https://developer.atlassian.com/cloud/trello/guides/power-ups/managing-apps/) e
  [revogar](https://support.atlassian.com/trello/docs/revoking-a-trello-token/).

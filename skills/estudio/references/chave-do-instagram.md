# Ligar o Instagram de um jogo, pela API da Meta

Para o dono do estúdio. Leva de 30 a 45 minutos (estimativa) e se faz uma vez por conta. Só pela Meta, sem aplicativo de terceiros e
sem Página do Facebook. É opcional: sem a chave, o resto do estúdio funciona igual.

A conta do Instagram tem de ser **profissional** (Empresa ou Criador). O @ dela fica no jogo, em `estudio/estudio.toml`:
`instagram = "conta"`. Aqui ele aparece como **@conta**, e o nome do estúdio, como **Estúdio**.

Trate a chave como uma senha: quem a tem publica na sua conta e alcança as mensagens dela. A Meta obriga essa permissão; o código do
estúdio não tem caminho que leia ou mande mensagem.

Os nomes dos botões estão em português e em inglês, como a documentação os escreve. **[não confirmado]** marca o que ela não diz.
Tela diferente da descrita: pare, não clique, e mostre a tela a quem cuida do estúdio, sem senha, sem chave secreta e sem token.

## Antes de começar

- A sua conta pessoal do Facebook (a do Instagram não precisa ter Facebook), aberta no navegador do computador.
- O celular e o e-mail, para receber os códigos.
- A senha do Instagram da @conta. Você a digita só em página da Meta ou do Instagram.

## Passo 1. Virar desenvolvedor

1. Abra <https://developers.facebook.com/async/registration>. **Tela certa:** o cadastro de desenvolvedor da Meta.
2. Leia os dois textos ligados na tela e clique em **Avançar (Next)**. Esse clique aceita os Termos da Plataforma e as Políticas do
   Desenvolvedor (resumo no fim).
3. Digite o código que chega no celular e no e-mail.
4. Escolha a profissão que mais parece com a sua.

**Deu certo quando:** abre o Painel de Apps (App Dashboard).

## Passo 2. Criar o aplicativo

1. Abra <https://developers.facebook.com/apps/creation/>. **Tela certa:** pede o nome do app e um e-mail.
2. Nome: o do estúdio e "Posts", como `Estúdio Posts`. A Meta recusa nome com "Instagram", "Facebook" ou "FB". Ponha o seu
   e-mail e clique em **Avançar (Next)**.
3. Em **Casos de uso (Use cases)**, marque só **Gerenciar mensagens e conteúdo no Instagram (Manage messaging & content on
   Instagram)** e clique em **Avançar**. **Não marque outro:** caso de uso não pode ser tirado depois.
4. **Tela certa:** "A qual portfólio empresarial você quer conectar o app?". Se ela disser "Nenhuma empresa disponível", clique no
   link **crie um novo**, no fim desse aviso. Se já houver portfólios na lista, o botão é **Criar um portfólio empresarial (Create a
   business portfolio)**. Preencha com o nome do estúdio, o seu nome e o seu e-mail. Se oferecer verificar a empresa, deixe para
   depois.
   **O seu Facebook pessoal é o certo aqui.** Ele só diz quem é o dono do aplicativo. A @conta não precisa ter Facebook: ela
   entra no passo 5, pelo próprio Instagram.
   **Não marque "Ainda não quero me conectar a um portfólio empresarial."**: sem portfólio, a tela do passo 3 não aparece.
   **Não ponha a @conta dentro desse portfólio:** a Meta pede que o do aplicativo e o da conta sejam separados, e diz que
   toda conta profissional do Instagram já tem o seu.
5. De volta à criação, selecione o portfólio novo e clique em **Avançar**. Em **Requisitos (Requirements)**, **Avançar** de novo.
6. Em **Visão geral (Overview)**, confira e clique em **Ir para o painel (Go to dashboard)**.

**Deu certo quando:** o painel mostra o nome do aplicativo e o caso de uso do Instagram.

## Passo 3. Abrir a tela do Instagram

1. No painel: **Casos de uso (Use cases)** > **Gerenciar mensagens e conteúdo no Instagram** > **Personalizar (Customize)**.
2. Abra **Configuração da API com login unificado (API setup with Unified login)**.

**Tela certa:** o título diz "login unificado" e há "Configure your app" e "Gerar tokens de acesso". **Não use** "com o Login do
Instagram" nem "com o Login do Facebook". A do login unificado não apareceu: o aplicativo está sem portfólio; pare e avise.

## Passo 4. Escolher o que a chave pode fazer

1. Abra **Configure your app** e clique em **Criar nova configuração (Create new configuration)**.
2. Abra a prévia da configuração e clique em **Editar permissões (Edit permissions)**. Deixe assim:

   | Permissão | O que fazer | Para quê |
   |---|---|---|
   | `instagram_basic` | fica (obrigatória) | ler a conta |
   | `instagram_manage_messages` | fica (obrigatória) | não vamos usar |
   | `instagram_content_publish` | fica | publicar |
   | `instagram_manage_insights` | **acrescente** | ler os números |
   | `instagram_manage_comments` | pode ficar | não vamos usar |
   | `ads_management` e `ads_read` | **tire as duas** | mexem com anúncios |

   **É aqui que a chave ganha ou perde uma permissão.** A tela "Permissões e recursos" do caso de uso é outra: estar lá, com "Pronto
   para teste", não basta. Salve, abra a prévia de novo e confira a lista antes de seguir.

3. Na mesma prévia, anote o prazo do token (expiration). O normal é **nunca vencer**. Se disser 60 dias, também serve: avise o
   estúdio.
4. Clique em **Use esta configuração (Use this configuration)**.
5. Deixe **URL de redirecionamento (Redirect URL)** em branco. **[não confirmado]** A Meta a lista entre o que é preciso ter, mas o passo
   de gerar a chave não a usa. Se a tela exigir, pare e avise: um endereço seu, na internet, resolve.

**Não mexa** em webhooks nem em "Concluir a análise do app (Complete App Review)". Para a sua própria conta, a Meta não pede análise.

## Passo 5. Convidar a @conta

1. Na mesma tela, abra **Gerar tokens de acesso (Generate access tokens)** e clique em **Add account** (adicionar conta).
2. Convide a **@conta** como **Instagram Tester** (testador). **Ainda não clique em "Gerar token".**

## Passo 6. Aceitar o convite

1. No computador, abra <https://www.instagram.com> com a **@conta**.
2. Vá a **Configurações (Settings)** > **Permissões do site (Website permissions)** > **Apps e sites (Apps and websites)** >
   **Convites para testar (Tester Invites)**.
3. Confira que o nome é o do seu aplicativo e aceite. Outro nome: não aceite.

**Deu certo quando:** a @conta aparece na tabela do passo 5.

## Passo 7. Gerar a chave e colar

1. No Terminal, na pasta do estúdio, rode o comando abaixo. Ele cria um arquivo vazio, só seu e fora do git, e mostra o comando que o
   abre. Rode esse também: a chave aparece uma vez só, então o arquivo abre antes.

   ```bash
   bin/estudio instagram --preparar
   ```

2. Na tabela do passo 5, clique em **Gerar token (Generate token)** e entre com o **Instagram** da @conta. Se a janela já abrir
   com o seu Facebook, procure **Add another account** no seletor de contas.
3. Escolha o portfólio que mostra a @conta, só essa conta e nenhuma conta de anúncios. Se pedir **Allow access to
   messages** (acesso às mensagens), deixe desligado. **[não confirmado]** A Meta só diz que, desligado, as mensagens não funcionam.
4. Leia as permissões: as três que o estúdio usa (`basic`, `content_publish` e `insights`) têm de estar na lista. Estão: confirme. Falta
   uma: feche a janela sem confirmar e volte ao passo 4. Sobrar alguma não estraga a chave.
5. Copie a chave, cole no arquivo depois de `token =`, na mesma linha, salve e feche. Nunca no chat, num card, num e-mail ou numa
   foto. Perdeu a chave: gere outra.
6. Confira. Tem de aparecer a @conta e as três permissões. O que faltar e o que sobrar sai na mesma rodada, para você gerar a chave
   de novo uma vez só. O prazo o comando não vê: é o da prévia, no passo da configuração.

   ```bash
   bin/estudio instagram --conferir
   ```

**Nunca copie a "chave secreta do app (App secret)".** O estúdio não precisa dela, e o comando a recusa.

Chave pronta: os vídeos seguem [lote-do-instagram.md](lote-do-instagram.md).

## O post vai aparecer para o público?

Aplicativo novo nasce em **modo de desenvolvimento**. A Meta diz que o post feito assim só é visto por quem tem função no aplicativo,
e fica visível quando ele vai ao ar. **[não confirmado]** Outra página diz que quem só mexe na própria conta não precisa pôr o
aplicativo no ar. As duas não combinam; só o primeiro post de verdade, que você liberar, mostra.

Se for preciso pôr no ar: **Publicar (Publish)** no menu da esquerda e de novo **Publicar** embaixo, à direita. **Não clique agora.**
A documentação exige antes:

- nome, e-mail, categoria, ícone e finalidade do aplicativo;
- o endereço público dos termos de serviço;
- o endereço público da **política de privacidade**. A lista da tela não a marca como obrigatória, mas os Termos da Plataforma
  (seção 4) a exigem.

O estúdio escreve os dois textos. Onde eles ficam na internet é decisão sua.

## O que você aceita ao clicar em "Avançar" no passo 1

Resumo, não é conselho jurídico. O texto inteiro: <https://developers.facebook.com/terms> e <https://developers.facebook.com/devpolicy>.

- Usar os dados da Meta só para o que é permitido, sem vender, e apagar quando não precisar mais.
- Guardar as chaves com segurança e avisar a Meta se vazarem.
- Ter uma política de privacidade pública.
- A Meta pode cortar o acesso que o aplicativo não usar por 28 dias.
- A Meta pode auditar o aplicativo (em regra, uma vez por ano), pedir informações, suspender o acesso ou encerrar a conta de desenvolvedor.

## Quando a chave vence

O `--conferir` diz "não vence" ou a data. Com data: antes do dia, refaça só o passo 7, colando a nova no lugar da antiga.

## Desligar tudo

No Gerenciador de Negócios (<https://business.facebook.com>): **Settings > Business Settings > Integrations > Connected apps**, e
remova o aplicativo. Sem o aplicativo ali, a chave não vale mais. **[não confirmado]** A documentação só dá esses nomes em inglês.

Depois apague o arquivo da chave, no caminho que o `--preparar` mostrou. Achou que alguém viu a chave? Remova o aplicativo ali
primeiro, e só então gere outra.

## Para quem instala o estúdio

- Mais de um jogo com @: ponha a sigla depois do comando. Cada um tem o próprio arquivo.
- Outra pasta para os arquivos: a variável `ESTUDIO_INSTAGRAM_PASTA`. O comando recusa a que está dentro de uma pasta com git e o
  arquivo que outros usuários podem abrir.

## De onde veio

Em developers.facebook.com/documentation:
[começar com o login unificado](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started) (passos 3 a 7),
[aplicativo novo não usa o Login do Instagram](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/migration-guide),
[registro](https://developers.facebook.com/documentation/development/register) (passo 1),
[criar o aplicativo](https://developers.facebook.com/documentation/development/create-an-app) (passo 2),
[portfólios separados, prazo da chave e desligar](https://developers.facebook.com/documentation/facebook-login/facebook-login-for-business),
[modos do aplicativo](https://developers.facebook.com/documentation/development/build-and-test/app-modes),
[publicar o aplicativo](https://developers.facebook.com/documentation/development/create-an-app/instagram-use-case),
[ajustes exigidos](https://developers.facebook.com/documentation/development/create-an-app/app-dashboard/basic-settings).

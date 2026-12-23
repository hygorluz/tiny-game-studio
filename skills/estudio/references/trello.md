# Trello: ler, sincronizar, escrever

O rastreador do estúdio é o Trello, pelo conector do app (`trelloReadBoard`, `trelloReadList`, `trelloReadCard`,
`trelloSearch`, `trelloWriteCard`, `trelloWriteList`, `trelloWriteBoard`; carregue os esquemas com a busca de
ferramentas antes de chamar). Um board por jogo e o board do estúdio. Os ids do board, das listas e das etiquetas
saem de `$E config board.<CHAVE>`, e o do workspace, de `$E config workspace`; o ARI se monta com eles como diz o alto de
`$CASA/estudio/trello.toml`. Leia de lá, não adivinhe.

**Que boards há:** `$E config chaves` lista as chaves, a do estúdio (`$E config estudio.sigla`) e a de cada jogo, e
`$E config board.<CHAVE>.url` dá o endereço.

**Listas dos boards de jogo**, na ordem: Recursos · Caixa de entrada · A fazer (marco) · Em produção · Portões e
crítico · Bloqueado · Perguntas para você · Na main · para você ver · Concluído.

**Listas do board do estúdio:** Portfólio · Recursos · Perguntas para você · Incubadora · Serviços compartilhados
· Em produção · Portões e crítico · Bloqueado · Concluído.

**Etiquetas:** uma de setor (`Setor: <nome>`) e uma de tipo (`Tipo: Feature`, `Bug`, `Polimento`, `Pesquisa`,
`Dívida técnica`) em todo card de trabalho.

## A chave do card

`PREFIXO-n`: o prefixo do board e o número do card no Trello (`<JOGO>-nn`). O conector **não devolve o número** como
campo: ele está no endereço do card, `https://trello.com/c/<shortLink>/<n>-<slug>`. Todo trabalho do próprio
estúdio, pequeno ou macro, é card no board do estúdio (`<CASA>-nn`, em "Em produção", com a etiqueta do setor e a de
tipo), e o card do estúdio nunca é associado a jogo. Em exemplo, brief ou mockup a chave se escreve com `nn`: com número,
o painel a lê como card de verdade.

**A chave está no título.** Todo card de todo board, aberto ou concluído, tem o título `<PREFIXO>-nn · <título>`: a chave, um
espaço, o ponto do meio (`·`), um espaço e o título. A busca do Trello pela chave acha o card. O painel e o CLI
tiram a chave do começo do título (o rótulo já sai depois dela). Vale sempre o número do endereço: título com
outra chave do mesmo board é erro, o `$E trello` imprime `aviso: …` na leitura e quem lê corrige o título. Quem
muda o título de um card (o produtor no card do "Portfólio") mantém a chave no começo. Para achar um card pela
chave, `trelloSearch` `search_cards` com a chave **sem aspas** (`<CASA>-nn`, de preferência com `boardIds`): sem aspas ela
traz o card em primeiro; entre aspas, num card de número de um dígito, volta vazia. Um card que cita a chave no próprio
título (uma pergunta "Sobre" outro card) pode vir antes dele.

**Da chave ao card:** o endereço do card `n` está na última leitura do board
(`$CASA/estudio/dados/trello-<CHAVE>.json`). Com o endereço, `trelloReadCard` `get` (`cardIdOrUrl` aceita o
endereço) devolve o card inteiro e o `id` (ARI), que é o que as escritas pedem. O `get` traz até 25 comentários;
com `commentsHasMore` verdadeiro, o resto vem do `list_comments`
([Ler os comentários de um card](#ler-os-comentários-de-um-card)). Card que não está na leitura: sincronize o board
antes.

## O que o conector devolve

- `trelloReadCard` `list_by_board` (`boardIdOrUrl`, `filter` aberto por padrão, `limit` = **listas** por página,
  1 a 50): `{"cards":{"totalCount":N,"nodes":[…],"pageInfo":{"hasNextPage":…,"endCursor":…}}}`. A descrição da
  ferramenta fala em `lists:[…]`; o retorno real é a lista plana de `nodes`. Com `limit: 50` o board vem numa chamada.
- Cada card (`node`): `id` (ARI), `name`, `desc` (inteira), `url` e `webUrl` (com o número), `list{id,name}`,
  `board{id,name}`, `labels[{id,name,color}]`, `labelsHasMore`, `due`, `dueComplete`, `lastActivityAt`,
  `startedAt`, `closed`, `complete`, `members`, `comments`, `commentsHasMore`, `checklists`. **Na leitura por lista
  os comentários vêm vazios** (`comments: []`, `commentsHasMore: false`), mesmo no card comentado, no `list_by_list` e no
  `list_by_board`. Comentário se lê pela atividade do board ou card a
  card: [Ler os comentários de um card](#ler-os-comentários-de-um-card).
- `list_by_list` (`listId`): os mesmos campos, também com `comments: []`; `limit` conta cards (até 50). **O
  `totalCount` é o da página, não o da lista.** O fim da lista se sabe pelo `hasNextPage` falso.
- **Resposta grande vai para um arquivo.** A partir de uns 50 mil caracteres ela não entra na conversa: o app a salva e
  devolve o caminho, com "Output too large" ou, acima de 100 mil, "Error: result (… characters) exceeds maximum
  allowed tokens". Não é falha do conector: o arquivo tem a resposta inteira. Quem precisa ler o conteúdo pede
  uma página menor; quem só o entrega ao CLI entrega esse arquivo.
- `trelloSearch` `search_cards` (`query`, `boardIds`): cards mais leves (sem `comments`, `checklists`,
  `members`), ainda com `desc`. Arquivados só com `is:archived` na busca.
- `trelloReadBoard` `get`: responde de duas formas. A antiga trazia `lastActivityAt` do board e as 25 primeiras listas. **A
  de hoje (com ARI ou com endereço) é a forma de busca**: `{"cards":{"nodes":[{…,"iconType":"board",
  "due":"…"}],"totalCount":1}}`, sem `lastActivityAt` e sem listas. A atividade do board está no `due` desse nó: é o mesmo
  instante do `lastActivityAt` do card mais novo. Quem interpreta é o
  CLI (`$E trello --chave <CHAVE> --checar <F>`), nas duas formas; a rotina não lê o campo de cabeça.
- `trelloReadCard` `list_by_board` traz `lastActivityAt` em cada card: é a leitura confiável, e a do board todo.
- `trelloReadList` `get`: os cards da lista só com `id` e `name`. Sem endereço, não dá a chave: não serve para
  sincronizar.
- As escritas de card devolvem o card com `url` (visto ao arquivar).
- Datas vêm em UTC. Ao mostrar a ele, converta para o fuso dele e diga o fuso.

**Board cheio:** o `list_by_board` de um board com mais de cem cards vem inteiro numa chamada, com `hasNextPage: false`, no
arquivo que o app salvou. O conector também funciona dentro de um subagente de tipo geral.

**Não conferido:** se há um tamanho em que o conector corta ou recusa o board inteiro (o CLI recusa a leitura pela metade);
se toda mudança de card (comentário, etiqueta) atualiza a atividade do board.

## Ler por código

`$E boards [CHAVE...] [--rotina R]` lê os boards pela API do Trello, só leitura e sem modelo, entrega ao painel pelo mesmo
`$E trello` da receita abaixo e diz o que mudou e o que pede uma pessoa. Precisa da chave do dono
([chave-do-trello.md](chave-do-trello.md)); ninguém do estúdio a pede, lê nem mostra.

- **Saída 0**, sem achado: nenhum agente é preciso. **1**, há achado: abra a rotina nomeada, com as linhas dela no pedido. **2**,
  a leitura falhou (o motivo sai na linha; o board não foi tocado) e **3**, sem chave: leia pelo conector, como abaixo.
- **O achado repete em toda leitura** até alguém tratar e marcar: `$E boards --feito <id>...`. Quem marca é quem tratou.
- **`--vigiar <min>`** lê de tempos em tempos, calado, e termina no primeiro achado novo ou na terceira falha seguida. Rode-o
  em segundo plano e suba-o de novo depois de abrir as rotinas. O achado sem `--feito` volta a acordar depois de 1 hora.
  Se ele cair calado, `pgrep -f 'boards.py --vigiar'` não acha nada; sem ninguém olhar, o painel acusa pelo alarme de "Operação
  parada" ou de board sem leitura. Suba-o de novo: o que mudou no intervalo aparece na primeira leitura.
- Comentário sem assinatura de setor pode ser dele ou de um setor que esqueceu de assinar: as regras estão em
  [Ler os comentários de um card](#ler-os-comentários-de-um-card). A primeira leitura traz os das últimas 24 h.
- Escrever continua pelo conector: o comando não escreve no Trello.

## Sincronizar um board

Quem faz é o subagente da Entrada (`$E delegacao entrada`), para o dump não entrar no contexto do Gerente.

**Falha fechada.** O único motivo para pular um board é o CLI responder que a atividade dele é a mesma da última
leitura. Não há pulo por idade da leitura: "lido há menos de 4 h" não é motivo (o aviso de 4 h do painel é um
alarme, não uma regra da Entrada). Resposta estranha, campo que falta, erro do conector, board sem leitura gravada:
leia o board. Na dúvida, leia.

1. **Mudou?** `trelloReadBoard` `get` do board (ARI ou endereço). Grave a resposta inteira, como veio, num arquivo
   e pergunte ao CLI: `$E trello --chave <CHAVE> --checar <arquivo>`.
   - saída 0, "sem mudança … Pule o board": pule. O CLI anota a hora da conferência daquele board em
     `trello-sync.json` e conta ao painel que ele está em dia. Só ele: cada board tem a própria hora, e o alarme de 4 h
     toca pelo board que ficou para trás, mesmo com os outros em dia;
   - saída 1, "leia o board (<motivo>)": siga para o passo 2 e guarde a `--atividade` que a linha sugere. Esta saída não
     renova hora nenhuma: até a leitura do passo 4, o board segue com a hora de antes. Se o motivo é "a resposta é de
     outro board" ou "não diz de que board é", o arquivo está trocado ou foi escrito à mão: grave de novo a resposta do
     conector, inteira, e confira outra vez.
   Ao abrir e ao fechar o estúdio, leia sempre, sem conferir: os boards de jogo a Direção e a Produção, o do estúdio a
   `operacao-estudio`.
2. **Leia** os cards abertos: `trelloReadCard` `list_by_board`, `limit: 50`. Se `hasNextPage`, continue com o
   `cursor` até acabar.
3. **Grave o JSON** em `$CASA/estudio/dados/entrada-trello-<CHAVE>.json`. O mais seguro é a resposta inteira do
   conector, como veio (`{"cards":{"totalCount":N,"nodes":[…],"pageInfo":{…}}}`): ela traz o `board.id`, que o CLI
   confere, e o `lastActivityAt` de cada card. O board do estúdio já passa do que cabe na conversa: a resposta vem num
   arquivo salvo pelo app, inteira. Copie esse arquivo, sem abri-lo na conversa. Board que veio em mais de uma página:
   junte os `nodes` de todas em
   `{"cards":[…]}`. O formato compacto também serve, um item por card aberto, de **todas** as listas (o CLI deixa
   as listas de recursos fora do quadro e as conta no retrato), com o `desc` inteiro de cada card de "Perguntas
   para você" (é dele que o painel lê a pergunta; sem ele o `--checar` manda ler o board de novo):

   ```json
   {"cards":[{"numero":12,"titulo":"Ponte levadiça: corrente some ao baixar","lista":"Em produção",
              "etiquetas":["Setor: Arte","Tipo: Bug"],"url":"https://trello.com/c/AbCdEfGh/12-ponte-levadica"},
             {"numero":3,"titulo":"Qual é o escopo do marco?","lista":"Perguntas para você","etiquetas":[],
              "url":"https://trello.com/c/IjKlMnOp/3-escopo","desc":"Sobre: ...\nOpção A: ...\nRecomendação: ..."}]}
   ```

   `numero` sai do endereço. O CLI recusa, sem gravar nada, a página pela metade (`hasNextPage`, ou menos `nodes`
   que o `totalCount`), o JSON em que não acha `cards`, e os cards de outro board (confere o `board.id` contra o
   `estudio.toml`).
4. **Entregue ao painel:** `$E trello --chave <CHAVE> --arquivo <arquivo> --reconciliar --atividade <a do passo 1>`.
   O `--reconciliar` tira do quadro os cards daquele prefixo que não vieram: use só com a leitura completa (todas
   as páginas). Confira a linha que o CLI imprime ("<CHAVE>: n cards enviados ao quadro, n em listas de recursos")
   contra o `totalCount` da leitura; se não bate, diga no relatório. O CLI grava o retrato em
   `$CASA/estudio/dados/trello-<CHAVE>.json` (de onde sai a barra do jogo), a linha do board em `trello-sync.json`
   (atividade, hora da leitura, cards; sem `--atividade`, a do card mais novo) e marca sozinho como bloqueio os
   cards de "Bloqueado" e como espera os de "Perguntas para você". O motivo que alguém anotou à mão
   (`$E card <CHAVE> --bloqueio`, `--aguardando`) fica no lugar do texto genérico e sai quando o card sai da lista: não
   é preciso repor depois da leitura. O card cuja lista alguém anotou (`$E card <CHAVE> --status`), ou que foi
   arquivado no painel, depois da `--atividade` fica como foi anotado: a leitura é mais velha que a mudança. A leitura
   seguinte volta a valer para ele. Sem `--atividade`, conta a do card mais novo da leitura; se nenhum card traz a hora, a
   leitura vale para todos. Ninguém edita o `trello-sync.json` à mão.
5. Devolva: quantos cards, o que entrou, o que saiu, o que mudou de lista, e de cada board pulado o motivo que o
   CLI deu.

**O que se diz de um board sai da leitura desta rodada.** Contagem, lista ou "não há cards" de um board que a
rodada não leu se diz com a hora do retrato, nunca como o estado de agora. O `$E jogos` mostra "lido há n min" ou, no
board conferido depois da leitura, "conferido há n min, lido há n h": conferido é o Trello ter respondido que a atividade
do board é a mesma; as contagens são as da leitura. As abas Jogos e Perguntas dizem as mesmas duas horas. Os arquivos
`entrada-trello-*.json` e `trello-*.json` são a última leitura, não o board.

Conferir uma lista só (por exemplo "Perguntas para você"): `list_by_list` com o ARI da lista. Ela diz que cards
há e em que lista estão; o que foi comentado neles vem da atividade do board (`list_activity`) ou do
`list_comments` de cada card ([Ler os comentários de um card](#ler-os-comentários-de-um-card)).

## Ler os comentários de um card

A leitura por lista (`list_by_list`, `list_by_board`) traz `comments: []` em todo card, comentado ou não.
Quem procura um comentário (a resposta dele a uma pergunta, uma reprovação em "Na main ·
para você ver", um "ok" em "Concluído") lê assim:

1. **Os comentários do board:** `trelloReadBoard` `list_activity` com o ARI do board e `type: ["COMMENT"]`. Vêm do
   mais novo para o mais velho, cada um com o texto e o card de onde veio, em qualquer lista. Peça `limit: 10`: a
   página aceita até 100, mas com 20 às vezes vai para um arquivo, e com 25, quase sempre. Pare na primeira página que chega a um
   comentário anterior à hora da última rodada; com `hasMore` verdadeiro e nenhum anterior ainda, siga com o
   `nextCursor`. Período longo, como o da abertura: peça a página de 100, que vai para um arquivo, e tire dele por
   programa a hora, o card e a última linha de cada comentário. Comentário velho que foi editado fica na data em que
   nasceu, com `commentLastEditedAt`: a leitura por período não o traz de volta.
2. **Em que lista está o card:** o `list_activity` não diz. Lista curta (os boards dos jogos): leia-a com `list_by_list`
   (o ARI no `trello.toml`) e case os comentários com os cards dela pelo endereço (`card.url` do comentário, `url` do
   card). No board do estúdio, não: a "Concluído" não cabe na conversa. Ali se abre com o `get` só o card que interessa,
   e ele diz a lista.
3. **Um card só:** `trelloReadCard` `list_comments` (`cardIdOrUrl`: o `url` ou o `id` do card), também do mais novo
   para o mais velho; com `hasNextPage` verdadeiro, siga com o `cursor` (25 por página, até 50 com `limit`). O
   `get` também serve: traz o card inteiro e até 25 comentários; com `commentsHasMore` verdadeiro, o resto vem do
   `list_comments`.

Os nomes dos campos mudam com a leitura:

| Leitura | Os comentários | A hora | Quem | O card |
|---|---|---|---|---|
| `trelloReadBoard` `list_activity` | `activities[].commentText` | `date` | `creator.fullName` | `card.url` |
| `list_comments` | `comments[]` | `createdAt` | `creator.fullName` | o que foi lido |
| `get` | `cards.nodes[0].comments[]` | `date` | `author.fullName` | o que foi lido |
| `list_by_list`, `list_by_board` | `comments: []`, sempre | nenhuma | nenhum | nenhum |

**De quem é o comentário.** O conector só tem a conta do dono: todo comentário aparece com o nome da conta dele,
inclusive os que os setores escrevem. Quem escreveu se lê na última linha ([Escrever](#escrever)):

- termina com a assinatura `— <funcionário>, <setor>` (com ou sem `(rotina <rotina>)`): é de um setor;
- sem essa assinatura: é dele, **menos** o comentário de setor escrito antes de a assinatura valer ou por um modelo que não a
  tinha. Esse se reconhece pela forma: começa por um cabeçalho em negrito com
  ` · ` (`**Brief · …**`, `**Na main · …**`, `**Travado · …**`, `**Medição · …**`, `**Escopo ampliado · …**`), traz o
  nome de um funcionário e do setor no topo, ou fala dele na terceira pessoa ("Resposta do dono", "Decisão do
  dono", "<dono>, <data>");
- assinado, ou sem assinatura e na terceira pessoa, com as palavras dele citadas ("Resposta do dono (<data>):
  '…'"): é a resposta que ele deu no chat ou no painel, registrada no card por um setor. Conta como resposta dele;
  quem a registrou já a recebeu do Gerente.

## Escrever

| Ação | Como |
|---|---|
| criar card | `trelloWriteCard` `create`: `listId` (ARI da lista), `name` (o título, ainda sem a chave), `desc`; a chave vem do `url` devolvido. Na mesma rodada, `update` com o `cardId` devolvido e `name` = `<PREFIXO>-nn · <título>` (o `nn` é o número do `url`), e `trelloReadCard` `get` confere que o título começa pela chave certa |
| etiquetar | `attach_label`: `cardId` e `labelId` (ARIs do `trello.toml`) |
| mover de lista | `move`: `cardId` e o `listId` de destino; depois `$E card <CHAVE> --status "<lista>"` |
| comentar | `add_comment`: `cardId`, `text` |
| ordenar | `move` com `pos` (número menor fica acima) |

Depois de toda escrita que muda a lista de um card, conte ao painel com `$E card`: assim o quadro não espera a
próxima sincronia.

**O card nasce com a chave**: o número só existe depois do `create`, então todo card se cria e se renomeia
em seguida, na mesma rodada, por quem o criou (o líder, a `tarefa`, a `registro`, a `registro-estudio`, toda rotina que
cria card). Card criado e não renomeado fica sem chave no Trello: a próxima leitura o mostra no painel com o título
sem a chave, e quem o criou renomeia. Ninguém tira a chave de um título.

**Quem escreve o quê:**

- o **líder do setor** cria os cards do seu pedaço do marco;
- o **produtor do jogo** ordena "A fazer (marco)" e mantém o card do jogo em "Portfólio" (estágio, marco, link do
  board), quando o `estudio.toml` muda;
- o **worker** comenta o brief, move o seu card e comenta o resultado;
- **qualquer um** cria a pergunta em "Perguntas para você" quando a decisão é dele;
- o **Gerente não escreve**: o que nasce de uma decisão dele ou do dono vai, com o texto exato, para a rotina
  `registro-estudio` (board do estúdio, Engenharia Interna) ou `registro` (boards dos jogos, Recepção do Trello), que
  escreve e confere ([rotinas.md 5.21](rotinas.md#521-registro-e-registro-estudio-a-escrita-que-o-gerente-manda)). O
  gancho `bin/estudio hook escrita` recusa `trelloWriteCard`, `trelloWriteList`, `trelloWriteBoard` e
  `trelloWriteChecklist` vindos da sessão do Gerente;
- o **Gerente não lê card**: a pergunta vai para a rotina `consulta-estudio` (board do estúdio) ou `consulta` (boards
  dos jogos), que devolve a resposta pronta ([rotinas.md 5.24](rotinas.md#524-consulta-e-consulta-estudio-a-leitura-que-o-gerente-pede)).
  O mesmo gancho recusa `trelloReadCard`, `trelloReadList`, `trelloReadBoard`, `trelloReadChecklist` e `trelloSearch`
  vindos da sessão dele;
- ninguém apaga card nem reescreve o texto dele. Arquivar é do produtor.
- **toda escrita de setor diz quem escreveu:** a descrição e o comentário terminam com `— <funcionário>, <setor>`
  (a rotina de escrita acrescenta `(rotina <rotina>)`). O conector só tem a conta do dono, então o autor que o
  Trello mostra é sempre ele: a assinatura é o que diz qual setor escreveu.

## Descrição do card

O título diz o que se vê ou acontece ("Ponte levadiça: corrente some ao baixar"), não como se faz. A descrição:

```text
<o pedido, com as palavras de quem pediu>

Marco: <marco>
Depende de: <CHAVE-n, CHAVE-n | nada>
Entrega para: <setor que recebe e o contrato de passagem | ninguém>
Pronto quando: <uma linha que se confere olhando ou medindo>
```

O brief completo vai como comentário, pela `tarefa`. Dependência é campo do card: o destravador a confere a cada
ronda.

## Card de bug

Card de `Tipo: Bug` leva, abaixo do pedido:

```text
Severidade: <S1 trava ou perde dados | S2 quebra uma função central | S3 atrapalha, com contorno | S4 cosmético>
Frequência: <sempre | às vezes (n em n tentativas) | uma vez>
Regressão: <sim, desde <versão ou card> | não | não sei>
Build: <versão e commit> · <plataforma>
Passos:
1. <…>
2. <…>
Esperado: <o que deveria acontecer>
Obtido: <o que aconteceu, com a captura ou o log>
```

O que quem relatou não disse fica "não informado". Bug visual ou de UI só fecha com os passos jogados numa build
nomeada. Bug contra um card já concluído é regressão: diz de qual card, e o produtor o põe acima dos cards novos
do marco.

## Pergunta para ele

Card em "Perguntas para você" do board do jogo (ou do estúdio, se atravessa jogos):

```text
Título: <PREFIXO>-nn · <a decisão, em uma pergunta curta>

Sobre: <CHAVE · rótulo do card que espera, com o link>
Opção A: <o resultado exato, na tela ou no jogo>
Opção B: <o resultado exato>
Recomendação: <a opção, e o que pesa contra ela>
Enquanto isso: <o que segue sem a resposta>
Depois da resposta: <o que acontece>
Onde ver: <o que ele tem de ver ou ouvir para responder: estudio/mockups/<pasta>/<arquivo>>
```

**Pergunta sobre algo que se vê ou se ouve leva o "Onde ver:"**, e ele julga na própria tela: a imagem aparece na pergunta (o
clique amplia), o áudio e o vídeo tocam ali, e a página HTML abre em outra aba. Vários arquivos: um por linha, sem linha em
branco no meio; nome com espaço vai entre crases. Prefira a imagem ou o áudio à página que os junta. Só abre o que está em
`estudio/mockups/` da pasta principal, nos tipos png, jpg, gif, webp, mp3, m4a, wav, ogg, mp4, webm, mov e html; o resto aparece
como "arquivo não encontrado". A página HTML abre isolada: as imagens e os sons dela carregam, e um `.css` ou `.js` à parte, não (ponha-os dentro dela).

Só vira pergunta o que é dele: rumo do jogo (escopo do marco, feature nova, visual novo), versão no ar em
público, gasto novo, o que só ele pode fazer (login, chave, compra), e a palavra do pedido que se lê de dois
jeitos. O resto segue e é relatado depois.

**No painel**: a aba "Perguntas para você", acima da cena, mostra cada pergunta inteira, lida da
descrição do card na última sincronia (um rótulo por linha: `Sobre:`, `Opção A:`, `Recomendação:`, `Enquanto
isso:`, `Depois da resposta:`, `Onde ver:`; o negrito do Trello vale), e o que a resposta destrava: os cards citados no `Sobre:`
e os que trazem a chave da pergunta no `Depende de:`. Para isso a leitura do board leva o `desc` de cada card (a
resposta inteira do conector já traz; no formato compacto, o campo `desc`); sem ele o CLI avisa e a tela mostra só
o título e o link. "Aguardando você" conta esses cards. A resposta dada ali chega ao Gerente como
recado, "Resposta digitada no painel à sua pergunta "<CHAVE> · <título>"", que não vale como a palavra dele: o Gerente a
mostra no chat e pede que ele confirme ali. Confirmada, o Gerente não escreve no board: manda a resposta,
nas palavras dele, à rotina `registro` (boards dos jogos) ou `registro-estudio` (board do estúdio), que a comenta no card
e o tira de "Perguntas para você" (5.21 de [rotinas.md](rotinas.md)), e despacha o que o "Depois da resposta" diz.
Sem o hook de resposta ligado na sessão do Gerente, ninguém recebe a resposta: o painel a guarda, diz isso na tela e a
pergunta continua esperando por ele, que responde no chat ou no card.

**A pergunta entra e sai da tela na hora da anotação**: `$E card <CHAVE> --status "<lista>"`, logo depois de criar
ou mover o card, basta; sem ela, só na leitura seguinte. Vale para a aba, o "Para você", a contagem de cada jogo e o `$E jogos`.
A entrega em "Na main · para você ver" também. A barra do jogo não: ela conta os cards do Trello e anda com a leitura do board.
A pergunta nova aparece com o título anotado (`--titulo`); o texto inteiro e, no card que nenhuma leitura viu, o link vêm com a
leitura seguinte. Se a leitura, ou o `--checar` sem mudança, a acha na lista depois de anotada fora dela, ela volta, e a que ele
já respondeu volta respondida. O nome da lista vai como está no board: outro texto não tira nem põe a pergunta. Outra pergunta
no mesmo card: anote a saída e, ao voltar, a lista com o `--titulo` novo; ela aparece sem a resposta da anterior.

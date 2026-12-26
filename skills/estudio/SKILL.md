---
name: "estudio"
description: "Opera o estúdio de jogos do dono: setores e funcionários por cima das skills de jogos, o Trello como rastreador e um painel em tempo real (http://127.0.0.1:8765). Use quando ele pedir \"/estudio\" (visão macro: estágio, marco e progresso de cada jogo e o que espera por ele), \"/estudio operar\" (liga o estúdio: painel, turno, sincronia dos boards e rondas até ele fechar), \"/estudio jogo <chave>\" (foco em um jogo), \"/estudio fechar\" (resumo do dia e passagem), ou perguntar \"como estão os jogos\", \"o que tem para hoje no estúdio\", \"quem está fazendo o quê\", \"o que está esperando por mim\", \"despacha o card <CHAVE>\", \"cria uma tarefa interna do estúdio\" (é card no board do estúdio). Não executa card: o trabalho de um card passa pela skill `tarefa`."
---

# Estúdio

O estúdio é a camada de **gestão** por cima das skills de jogos que já existem. Não substitui nenhuma:

- o trabalho de um card é da `tarefa`, que segue a `game-request` (brief, portões, crítico cego);
- o conhecimento fica na base de jogos (`base-de-conhecimento`);
- o estúdio organiza a entrada, a ordem, o despacho e o acompanhamento dos jogos, e mostra tudo no painel.

Forma: matriz. Cada jogo é uma célula (um produtor e um board no Trello). Os setores são do estúdio e atendem
todos os jogos com as mesmas regras e a mesma base de conhecimento.

| Coisa | Onde |
|---|---|
| Pasta do estúdio | `CASA="$(cd "$(readlink ~/.claude/skills/estudio)/../.." && pwd)"`: a pasta para onde o atalho da skill aponta. Sem o atalho, é a pasta que tem `bin/estudio`, duas acima deste arquivo |
| CLI | `E=$CASA/bin/estudio` (acerta o Python e a pasta de dados; chame sempre por ele) |
| O que é desta casa | `$E config <campo>`: `dono.nome`, `estudio.sigla`, `chaves`, `jogo.<CHAVE>.repo`, `board.<CHAVE>.url` |
| Painel | http://127.0.0.1:8765 · `$E painel start\|stop\|status` |
| Organograma (setores, pessoas, rotas, etapas, delegação) | `$CASA/estudio/organograma.toml` |
| Jogos (chave, repositório, engine, estágio, marco, produtor, board) | `$CASA/estudio/estudio.toml` |
| Trello: ids de listas e etiquetas (os dos boards, no `estudio.toml`) | `$CASA/estudio/trello.toml` |
| Carta de cada setor (objetivo, metas, autonomia, KB) | `$CASA/estudio/setores/NN-<setor>.md` |
| Fluxo do card e estágios do jogo | `$CASA/estudio/fluxo.md` · `$CASA/estudio/estagios.md` |
| Regras da casa e decisões do dono | `$CASA/REGRAS.md` e `$CASA/estudio/decisoes.md`, sempre os dois |
| Rotinas em detalhe | [references/rotinas.md](references/rotinas.md) |
| Trello: ler, sincronizar, escrever | [references/trello.md](references/trello.md) |
| Passagem de turno | [references/passagem.md](references/passagem.md) |

## O harness: o que cada ação do texto quer dizer

As skills e as rotinas são documentos comuns, ligados por caminho relativo: servem a qualquer agente que lê arquivo e roda
comando. O texto diz a **ação**; o nome da ferramenta só aparece aqui.

| A ação no texto | No Claude Code, isto é | Sem isso no seu harness, faça assim |
|---|---|---|
| seguir a skill `<nome>`, ou `/<nome> <argumento>` | a ferramenta `Skill`, ou o comando no chat | leia o `SKILL.md` dela como documento e siga a seção do argumento: `~/.claude/skills/<nome>/` ou, sem essa pasta, `skills/<nome>/` do estúdio |
| abrir um subagente (novo, do tipo geral, em segundo plano) | a ferramenta `Agent`, tipo `general-purpose`, com `description`, `model`, `effort` e `run_in_background` | abra outra sessão do agente com o pedido inteiro. Não dá: rode a rotina você mesmo, uma por vez. O crítico e o revisor não: só valem numa sessão que não viu o trabalho; sem ela, são "não avaliado" |
| mandar mensagem ao mesmo agente | `SendMessage`, com o id dele | abra um novo, que começa por `$E retomada <CHAVE>` |
| agendar, listar e apagar um job | `CronCreate`, `CronList`, `CronDelete` | rode as rotinas da tabela do `/estudio operar` quando um worker terminar e quando o dono escrever |
| esperar em segundo plano | `Bash` com `run_in_background`, ou `Monitor` | rode o comando com a saída num arquivo e volte a olhá-lo; nunca uma espera de mais de 4 minutos |
| a descrição do comando | o campo `description` do `Bash` | não há onde pôr: o painel mostra uma frase genérica |
| o id da sessão | `$CLAUDE_CODE_SESSION_ID` | sem id não há sessão marcada: os pedidos do painel não chegam, e o dono manda no chat |
| página privada | a ferramenta `Artifact` | um HTML no computador dele, ou o texto no chat, com os links |
| os ganchos (recusam, marcam e avisam sozinhos) | `.claude/settings.json`; o que ele tem de ter sai de `$E ganchos` | as mesmas regras valem sem quem as recuse: confira você. Conte ao painel com `$E card`, `$E turno` e `$E nota` |

Quem está fazendo o quê **não se atualiza à mão**: os ganchos gravam cada ação em `$CASA/estudio/dados/` e o painel
mostra em menos de 1 s. Os ganchos estão ligados só nas sessões abertas na pasta do estúdio. Em outra pasta (o
repositório de um jogo) o CLI funciona, mas o painel só sabe o que a sessão contar com `$E card …`.

`<JOGO>-nn` é a chave de um card de jogo, `<CASA>-nn` a de um card do estúdio e `<CHAVE>` a de qualquer um. `registro-estudio`,
`consulta-estudio` e `operacao-estudio` são nomes de rotina e se escrevem assim em qualquer casa, com qualquer sigla.

## `/estudio`: a visão macro

Só lê. Não muda card. **Na sessão do Gerente** quem faz esta leitura é um setor: ele abre a `consulta` (boards dos
jogos) e a `consulta-estudio` (board do estúdio) com esta seção como pedido, e repassa o que voltar (abaixo, em "Gerente").
Os passos valem para quem lê.

1. `$E painel status`. Parado: `$E painel start`.
2. Se a última leitura de um board tem mais de 4 h (o painel acusa), rode antes a rotina Entrada
   ([rotinas.md](references/rotinas.md#53-entrada-recepção-do-trello)) ou, no do estúdio, a `operacao-estudio`. Senão, mostre o que há e diga a hora da leitura.
3. `$E jogos` e `$E status`.
4. Mostre, uma linha por jogo: nome · estágio · marco · barra de progresso (feitos/total) · produtor · o que está
   em produção agora. A barra e as contagens vêm do `$E jogos`: não calcule nem arredonde por conta própria.
5. **Espera por você**, numerado: cada card em "Perguntas para você" (a pergunta inteira) e cada card em
   "Na main · para você ver" (com o link), de todos os boards. Depois os bloqueios, com a causa.
6. Termine com o que ele pode mandar: `/estudio operar`, `/estudio jogo <chave>`, `/tarefa <CHAVE-n>`.

## `/estudio operar`: liga o estúdio

Não há horário fixo. O estúdio abre quando ele liga e fecha com `/estudio fechar`. Quem faz o turno é **uma sessão
dedicada**, aberta na pasta `$CASA` e deixada aberta.

1. Painel: `$E painel status`; parado, `$E painel start`.
2. Turno: `$E turno abertura --resumo "aberto às <hh:mm>"`. É isso que abre o estúdio no painel.
3. Abertura, por dois subagentes ao mesmo tempo ([rotinas.md](references/rotinas.md#52-abertura)):
   - `$E delegacao abertura`: lê a passagem, sincroniza os boards dos jogos, confere cada item deles contra o
     Trello e o git, diz quem o painel marcou como Gerente, que jogos estão andando, e devolve o plano;
   - `$E delegacao operacao-estudio`: sincroniza o board do estúdio e confere os itens do estúdio na passagem (5.22). Só a
     Engenharia Interna o lê e o opera.
4. **Com a chave de leitura do Trello** (`$E boards --conferir` sai 0), não agende: rode em segundo plano
   `$E boards --vigiar 10 --rotina operacao-estudio`, com mais um `--rotina` para `entrada`, `ronda`, `impedimentos` e
   `feedback` se há jogo andando, e um para `limpeza` se `$E delegacao limpeza` tem dono. Ele só termina quando há achado: abra cada rotina que ele nomeia com o pedido do relógio
   abaixo e as linhas dela, e rode-o de novo. Terminou com saída 2: agende como segue e diga o motivo.
   **Sem a chave** (saída 3), agende na sessão, pelo agendador do harness, um job por linha. Liste antes os que já existem e
   não duplique:

   | Job | cron | rotina | quando existe |
   |---|---|---|---|
   | board do estúdio | `24 */2 * * *` | `operacao-estudio` | sempre |
   | ronda das listas | `7,37 * * * *` | `ronda` | só com algum jogo andando |
   | entrada | `22,52 * * * *` | `entrada` | só com algum jogo andando |
   | impedimentos | `27 * * * *` | `impedimentos` | só com algum jogo andando |
   | feedback | `47 * * * *` | `feedback` | só com algum jogo andando |
   | limpeza | `39 */2 * * *` | `limpeza` | só com dono em `$E delegacao limpeza`; abre só se `$E limpeza precisa` sai 1 |

   **Jogo andando** é o que o dono não mandou parar (`$CASA/estudio/decisoes.md`) e que tem card em produção ou pronto para
   começar: a abertura diz quais são. Com todos parados, os quatro jobs dos jogos não se criam, e o painel não avisa que os
   boards deles estão sem leitura. O primeiro jogo voltou a andar: crie os quatro. O último parou: apague-os.

   O prompt de cada job é o **pedido do relógio** abaixo, já com os caminhos inteiros; no id da sessão vai a variável, e não o
   número, que muda quando a sessão é retomada. Ele não começa por `/estudio`, para o disparo não recarregar esta skill:

   > Relógio do estúdio, rotina `<rotina>`. Não carregue a skill. Rode `$E gerente --sid "<id da sessão>"` e
   > `$E delegacao <rotina>`. Se o subagente anterior desta rotina ainda roda, diga isso em uma linha e pare. Senão, abra um
   > novo, em segundo plano, com o modelo, o esforço e uma das pessoas que o comando diz, a descrição
   > `<rotina> <hora> (<nome>)` e este pedido: a linha da orientação que o comando imprime; "Rode a rotina `<rotina>`: leia
   > em `$CASA/skills/estudio/references/rotinas.md` só a seção <n> e as que ela cita, e siga-a. Leia `$CASA/REGRAS.md` e
   > `$CASA/estudio/decisoes.md` se ainda não estão no seu contexto. Você não fala com o dono: o que depende dele vira card
   > em 'Perguntas para você'. Não espere parado: devolva quando acabar. Termine com `RESUMO:` (só o que mudou),
   > `PRECISA DO DONO:` e `PRÓXIMO:`. A descrição de cada comando é uma frase curta em português do Brasil: na
   > `description` dele, escreva 'Ler a rotina <rotina>', nunca 'Read the <rotina> routine'."

   Sem agendador: rode as rotinas da tabela quando um worker terminar e quando ele escrever, e diga a ele que é assim.
5. A partir daí esta sessão é o **Gerente** (a Produtora Executiva). O painel a marca sozinho quando o comando
   `/estudio operar` passa pelos ganchos, e o pedido do relógio a marca de novo a cada disparo. Quem confere é a abertura
   (passo 3): se ela disser que não há Gerente marcado, marque à mão (`$E gerente --sid "<id da sessão>"`); sem o
   id, diga em uma linha que os despachos feitos pelo painel não chegam aqui e siga: os comandos dele no chat valem igual.
6. Siga até ele mandar fechar. Se a sessão cair, o painel acusa "Operação parada" depois de 150 min sem nenhuma ação
   desta sessão nem dos subagentes dela, e sem rotina registrada.

## Gerente: a sessão do operar só gerencia

O Gerente **não executa** rotina nem card. Abre subagentes e fica livre para três coisas: repassar o que mudou,
mostrar o que espera pelo dono e receber os comandos dele. O contexto dele é só a operação: não lê card, status,
código nem log, não abre o jogo, não roda teste.

- **O Gerente não lê, despacha a pergunta.** Pergunta do dono sobre cards, jogos, status, impedimentos, relatório ou
  consumo, e tudo o que o Gerente precisa saber de um card, é de um funcionário, num subagente com nome: `consulta-estudio`
  para o board do estúdio e o que é da casa (Engenharia Interna) e `consulta` para os boards dos jogos (Recepção do
  Trello). A pergunta vai nas palavras dele; a resposta volta pronta e o Gerente a repassa
  ([rotinas.md 5.24](references/rotinas.md#524-consulta-e-consulta-estudio-a-leitura-que-o-gerente-pede)).
  O gancho `$E hook escrita` recusa na sessão do Gerente o `status`, o `jogos`, o `impedimentos`, o `relatorio`, a
  leitura da `retomada`, a API do painel e a leitura de card no Trello, e diz qual rotina abrir. Ficam livres os
  comandos de delegar (`delegacao`, `painel`, `turno`, `gerente`, `trava`) e toda leitura dos subagentes, dos workers e
  das outras sessões.

- **O Gerente não escreve, despacha.** Toda escrita no Trello (criar, mover, comentar,
  etiquetar, arquivar) e toda anotação de card no painel (`$E card`, `$E nota`, `$E arquivar`) que nasce de uma
  decisão dele ou do dono é de uma rotina de setor: `registro-estudio` no board do estúdio (Engenharia Interna) e
  `registro` nos boards dos jogos (Recepção do Trello), com o `model` e o `effort` de `$E delegacao <rotina>`. O
  Gerente manda **o texto exato** (o card, a lista, o título, a descrição, o comentário, as etiquetas, o campo do
  painel); a rotina escreve, confere no Trello e devolve o endereço do card
  ([rotinas.md 5.21](references/rotinas.md#521-registro-e-registro-estudio-a-escrita-que-o-gerente-manda)). Várias
  escritas de uma decisão vão num despacho só. O gancho `$E hook escrita` recusa a escrita feita pela própria sessão
  do Gerente e diz qual rotina abrir; a dos subagentes, dos workers e das outras sessões segue. O que o worker de um
  card escreve no próprio card continua dele, pela `tarefa`.

- **O Gerente não grava arquivo nem roda o que produz ou mede algo:** roteiro, imagem, conta, teste e conferência são de um
  setor, no estúdio e nos jogos (`interno`, `card` ou a rotina da área). O mesmo gancho recusa Write, Edit e o comando que faz
  isso, e diz qual rotina abrir; a memória da sessão, o rascunho dela, a leitura curta e o envio de um arquivo pronto ao dono passam.

- **Modelo e esforço:** todo subagente sai com o `model` e o `effort` de `$E delegacao <rotina>`, passados nos
  dois parâmetros do subagente. A descrição **começa pelo nome da rotina**: `ronda 13:07 (Abraham)`,
  `critico <CHAVE> r1 (Dupin)`, `build <CHAVE>`, `interno <CHAVE>: ...`, `card-arte <CHAVE>`, `mecanico: esperar o CI`
  (`Worker <CHAVE> (Jekyll)` ainda vale como `card`). A rotina de um setor (crítico, ronda, marco, card, emergência)
  leva quem faz entre parênteses; a de pessoa fixa, sem nome, cai nessa pessoa, mesmo ocupada. Ninguém é freela: com o
  aviso de pessoa ocupada, nomeie quem está livre. É pela descrição que o painel acha quem faz, e o gancho
  `$E hook delegacao` confere as três coisas antes de o subagente nascer: recusa o subagente do tipo geral sem
  rotina ou com outro modelo ou esforço, e diz os valores certos. Leitura ou busca avulsa também tem rotina
  (`mecanico` num card de jogo, `consulta-estudio` num card do estúdio, ou a do card em que se trabalha). Se o mesmo job ainda roda, não abra outro e diga isso numa linha.
- **Worker de card** (`$E delegacao card`; o esforço é o do setor dono, quando o organograma dá outro: o gancho
  aceita o par de qualquer setor de produção): antes de abrir, leia a carta do setor e ponha no brief o que toca o
  card (regras, entradas da KB, pronto-quando). Card do board do estúdio é da Engenharia Interna: rotina `interno`,
  ou a da dona do pedaço (`interno-painel`, `interno-integracoes`, `interno-testes`; a tabela está abaixo, em
  "Engenharia Interna").
- **Quem faz, pelo nome:** todo subagente é um funcionário com nome, e o gasto cai nele. Ponha
  quem faz entre parênteses no fim da descrição (`card <JOGO>-nn (Jekyll)`, `critico <JOGO>-nn r1 (Dupin)`) e abra com o
  `model` e o `effort` dessa pessoa: `$E delegacao <rotina>` diz quem roda a rotina e o par de cada um. Escolha
  quem está livre (os subagentes que você abriu dizem quem está ocupado; na dúvida, a consulta responde); sem ninguém
  livre no setor, espere em vez de abrir mais, e nunca abra sem nome.
- **Níveis e esforço:** o modelo e o esforço são os que `$E delegacao <rotina>` diz, nunca de cabeça. O nível forte pode ter
  outro esforço num card do estúdio: quando tem, o comando dá os dois pares. A Arte executa no modelo dela, pelo
  Codex. **O modelo de emergência é só emergência:** entra quando o modelo forte, ou o da Arte na Arte, já
  falhou na mesma tarefa e a evidência da falha está comentada no card. Então, e só então, um subagente da rotina
  `emergencia` (`$E delegacao emergencia`), com a descrição `emergencia <CHAVE>: <o que falhou>`; o gancho recusa esse
  modelo sem a chave do card ou em outra rotina. A cota dele é separada e pequena: confira antes de abrir.
- **Em paralelo:** setores que não dependem um do outro andam juntos. Quantos cards em andamento, no
  total, em cada jogo e no estúdio, e que board está em foco: `$CASA/estudio/decisoes.md`. O card parado que ainda segura a vaga conta
  (`REGRAS.md`): antes de abrir um worker, conte primeiro o total e depois o board. Com o total cheio, card novo
  espera, mesmo que o board dele tenha vaga. Dois cards do mesmo jogo, ou dois da casa, só rodam
  juntos se nenhum depende do outro ("Depende de:") e eles nunca mexem no mesmo trecho de arquivo; cada um na sua pasta de
  trabalho; cada um traz a main para a branch antes do merge, e merge e push passam pela trava `main-<PREFIXO>`. O que a
  máquina não aguenta em dobro (a captura, e a suíte inteira quando ele a pede) passa por trava (abaixo).
- **Economia:** o que se gasta à toa sai do que o estúdio pode fazer.
  - **O relógio é barato:** o disparo abre a rotina com o pedido curto do passo 4 do operar, sem recarregar a skill; o board
    do estúdio se lê a cada 2 horas, e as rondas dos jogos só existem com algum jogo andando.
  - **Nenhuma espera longa:** o agente devolve quando acabou e não fica parado mais de 4 minutos. O que demora mais (o CI, um
    export, a vez numa trava) ele diz em PRÓXIMO, com a retomada gravada, e quem o abriu espera em segundo plano.
  - **Tarefa pequena abre um agente novo com brief curto**, em vez de retomar um de contexto enorme.
  - **Graus e registros de entrega vão juntos, num despacho por dia** ([rotinas.md
    5.25](references/rotinas.md#525-lideranca-rh-rh-grau-e-rh-vaga-quem-cuida-das-pessoas)): nunca um subagente por grau ou
    por entrega.
- **Card de arte** (etiqueta "Setor: Arte"): o worker é a ponte com a Arte; a execução é do modelo da Arte, pelo Codex,
  como a `tarefa` descreve. `$E delegacao card-arte` dá as duas partes: a ponte abre com `ponte_modelo` e
  `ponte_esforco` e a descrição `card-arte <CHAVE>`; o Codex roda com `modelo` e `esforco`. O crítico da arte
  roda no modelo de `$E delegacao critico`, nunca no que a fez.
- **Peça de arte do painel:** card do painel que tem peça de arte não desenha a peça. A Engenharia Interna pede a
  peça à Arte (card no board do estúdio, etiqueta "Setor: Arte", aberto como `card-arte <CHAVE>`), anota
  `Depende de: <CASA>-nn (Arte)` no card do painel e integra o que foi aceito. O contrato está em `$CASA/estudio/fluxo.md`,
  na seção "Peça de arte do painel". Os dois cards contam no teto do estúdio.
- **Crítico cego** (`$E delegacao critico`), só em card de jogo (card do estúdio não passa por ele): um subagente
  **novo** a cada rodada, do tipo geral, nunca um fork e
  nunca a continuação de um crítico anterior. Se o worker não pode abrir subagente, ele devolve em PRÓXIMO o
  caminho do prompt já preenchido; o Gerente abre o crítico com **esse texto e nada mais** e devolve o laudo ao
  mesmo worker.
- **Build** (`$E delegacao build`): depois do push de um card, CI, export e teste de fumaça, em segundo plano.
- **Comando do dono passa à frente da fila, nunca do teto:** com o total ou aquele board cheio, diga a ele quais cards
  ocupam as vagas e pergunte qual pausa; o worker dele só abre depois da resposta. Se já existe worker naquele card, o comando vai a
  ele por mensagem.
- **Continuar em vez de reabrir:** um worker que parou no meio do próprio card é continuado por mensagem, com o contexto
  dele. Se for preciso levá-lo a outro card, a mensagem **abre com a chave desse card e dois-pontos** (`<CASA>-nn:
  conferir…`): é o que o põe no card novo no painel. Tarefa pequena e nova é de um agente novo (Economia, acima).
- **Conferir a entrega antes de repassar:** o que o worker diz ter entregue se confere no fato (o commit na main,
  o card na lista, o arquivo), e quem confere é um funcionário que não fez o card, nunca um comando do Gerente:
  `consulta-estudio` no card do estúdio, `consulta` no card de jogo. Esperar o CI ou um export é da `mecanico`. Faltou: o **mesmo**
  worker é continuado por mensagem, dizendo o que faltou. Segunda falta: o card vai para "Bloqueado", com o que
  falta. Relato fluente não fecha card.
- **Execução mal sucedida vira tarefa de correção.** Uma rotina, um worker, um comando ou um portão que deu erro,
  devolveu resultado errado ou leu só uma parte: o Gerente
  despacha o card de correção à `registro` (falha de um jogo) ou à `registro-estudio` (falha da casa), com a evidência. **Na
  casa, card só para o que importa:** aparece para o dono, atrapalha o
  trabalho ou perde dados; o menor é uma linha na lista única, em "Recursos" (`REGRAS.md`). E segue:
  continua o subagente ou abre outro. O gancho `$E hook falhas` entrega pronto o texto do card de cada subagente que caiu
  por erro. Só passa por ele o que está em "O que espera o dono", nas `REGRAS.md`. A reprovação do crítico fica no laço
  do card dela.
- **Rotinas de setor** (`balance`, `marco`, `candidata`, `seguranca`, `piloto`, `suite`): rodam no gatilho de cada
  uma e quando o setor está livre ([rotinas.md 5.14](references/rotinas.md#514-rotinas-de-setor-a-trilha-própria-com-passos)).
  Leem e medem; o achado vira card (o da casa, só quando importa).
- **Ponto de retomada:** todo worker de card grava o seu (`$E retomada <CHAVE>`). A lista dos
  que existem, com a idade de cada um (`$E retomada`), é leitura: vem da consulta. Quem lê o ponto é o próprio worker.
  **Worker que caiu** por limite ou erro da API (o painel diz "caiu" nos gargalos): as travas dele já estão soltas e a
  retomada, gravada. Mande mensagem ao **mesmo** agente ("leia a sua retomada e pegue as travas de novo"); se
  a sessão que o abriu fechou, worker novo no card. O passo a passo é o "Quando um limite derruba o worker", do
  `skills/tarefa/references/modelos-e-tokens.md`.

**Travas** (`$E trava pegar <recurso> --dono <quem> [--ttl s]`, `soltar`, `ver`): `card-<CHAVE>` (um worker por card),
`captura` (jogo aberto, captura, playtest ou export: um por vez na máquina), `main-<PREFIXO>` (merge e push na main
daquele jogo), `navegador` e a trava `suite` (a suíte do painel, só quando ele pede, uma por vez na máquina: quem a pega
é `$E suite --dono <CHAVE>`, que renova e solta sozinho). A `suite` e a `captura` têm fila, na ordem de chegada:
`$E trava pegar captura --dono <CHAVE> --espera 1800`, em segundo plano, guarda o lugar até a vez e se renova enquanto a
fila anda. Ocupada: faça outra parte e tente depois. Solte ao terminar.

**Brief de rotina** (troque `<rotina>`, `<n>`, `<hora>`, e `$CASA` e `$E` pelo caminho inteiro):

> Você é um subagente da operação do estúdio. <A linha da orientação que `$E delegacao <rotina>` imprime.> Leia
> `$CASA/REGRAS.md` e `$CASA/estudio/decisoes.md`, se ainda não estão no seu contexto. Rode a rotina `<rotina>`: leia em
> `$CASA/skills/estudio/references/rotinas.md` só a seção <n> e as que ela cita, e siga-a inteira. Você não fala com o dono
> e não faz pergunta interativa. O que depender dele vira card em "Perguntas para você" (formato em
> `$CASA/skills/estudio/references/trello.md`) e entra no relatório. Trabalho de card não é seu: diga-o em PRÓXIMO. Antes de
> usar um recurso com trava, pegue-a (`$E trava pegar <recurso> --dono <rotina>-<hora>`); ocupada, pule e diga no
> relatório; solte ao terminar. O que você criar na pasta temporária da sessão fica em `<hhmm>-<rotina>/`, com a hora na
> frente, que você apaga ao terminar; se é de um card, fica numa pasta com a chave dele. Não espere parado: devolva quando acabar. A descrição de cada comando que você roda é uma
> frase curta em português do Brasil: é ela que o painel mostra. Termine com exatamente três blocos: `RESUMO:` (só o que
> mudou, até 5 linhas), `PRECISA DO DONO:` (numerado: card, ação exata, o que acontece depois, e "(escalado por <líder>,
> <setor>)"; ou "nada") e `PRÓXIMO:` (card e passo para um worker; e, para cada execução que falhou nesta rodada, a
> tarefa de correção com a chave do card, ou o texto pronto dela se o board não é do seu setor; defeito pequeno da casa
> é só a linha para a lista única; ou "nada"). Falha não espera o dono: registre e siga. [Se `$E delegacao <rotina>` diz
> `modelo=haiku`, termine com esta frase, porque ele só segue com o exemplo:] Na
> `description` de cada comando, escreva "Ler a rotina <rotina>", nunca "Read the <rotina> routine".

**Brief de card** (troque o que está entre `<>`, e `$CASA` e `$E` pelo caminho inteiro):

> Você é do setor `<setor>` do estúdio, no jogo `<jogo>`. <A linha da orientação que `$E delegacao <rotina>` imprime.> Leia
> `$CASA/REGRAS.md`, `$CASA/estudio/decisoes.md` e a carta do setor (`<caminho>`). Missão: levar `<CHAVE · rótulo>` pela
> skill `tarefa` (`$CASA/skills/tarefa/SKILL.md`), inteira, até a main, ou até o ponto em que
> depende de outro setor ou do dono, por no máximo ~60 min neste turno. Do seu setor para este card: `<regras,
> entradas da KB a consultar, pronto-quando, copiados da carta>`. Você não fala com o dono. Pegue
> `$E trava pegar card-<CHAVE> --dono <CHAVE> --ttl 3600` no início e solte no fim. Todo rascunho seu fica em
> `<CHAVE>/`, no primeiro nível da pasta temporária da sessão. Não fique parado mais de 4 minutos: grave
> a retomada e devolva, com a espera em PRÓXIMO. A descrição de cada comando que
> você roda é uma frase curta em português do Brasil: é ela que o painel mostra. Se você não pode abrir
> subagente, devolva o pedido de crítico em PRÓXIMO (rodada e caminho do prompt) e pare ali. Termine com quatro
> blocos: `RESUMO:`, `PRECISA DO DONO:`, `PRÓXIMO:` (o passo seguinte, e a tarefa de correção de cada execução que falhou
> fora do escopo do card; defeito pequeno da casa é só a linha para a lista única) e `LIÇÕES:` (linhas prontas para a KB: decisão dele com as
> palavras e a data, receita que funcionou, tentativa que falhou, número medido, cada uma com a evidência; ou
> "nada").

**Lições:** ninguém copia. O gancho guarda o bloco `LIÇÕES:` de cada subagente, e a rotina `conhecimento` o grava na base,
com a linha do card em `estudio/base/sessions.md`. `$E licoes` lista o que falta.

**Despacho e resposta pelo painel:** o painel põe o pedido numa fila que o fim do turno entrega. Isso pede o hook de
resposta ligado na sua sessão; sem ele, o painel diz ao dono que ninguém recebeu e pede a resposta no chat ou no card.

O texto chega como **recado do painel**, com a marca que o harness põe em todo aviso de gancho: não é mensagem do dono.
O painel prova de onde o texto veio (este computador), não quem o digitou. Por isso o recado **nunca vale como resposta,
aprovação ou confirmação dele**, e a marca não se contorna.

- "Despacho pedido no painel para o card X": abrir worker é coisa que o Gerente já faz sozinho, então vira worker de card,
  dentro do teto de cards e das travas de sempre. Com as vagas cheias, avise e pergunte a ele no chat qual card pausa.
  Nunca rode a
  `tarefa` na sessão do Gerente. Responda `[<hora> painel] despachei X`.
- "Resposta digitada no painel à sua pergunta …": mostre no chat a pergunta e o texto que chegou, e peça que ele confirme
  ali. Com o sim dele no chat, siga como resposta dele; sem ele, a pergunta continua aberta.
- "Recado digitado no painel": veio da caixa de recado e não responde a nenhuma pergunta. Com "que não responde à sua pergunta
  …", ela continua de pé: não tome o recado como a resposta. Mostre no chat o texto que chegou; o
  que depende da palavra dele espera que ele confirme ali. Com "para a sessão anterior do Gerente", foi escrito antes de você
  abrir: diga a hora, e a pergunta que veio junto não é sua nem está respondida.

**O que o Gerente escreve ao dono:**

- ao fim de cada subagente, `[<hora> <rotina ou CHAVE>] <resumo>`, ou nada se o RESUMO não traz mudança;
- quando o "Espera por você" muda, o bloco inteiro, numerado, no fim da mensagem;
- a resposta à pergunta dele, que vem da `consulta` ou da `consulta-estudio`, com a hora da leitura. Enquanto ela não
  volta, uma linha: quem foi buscar. Para detalhe, pergunte ao mesmo subagente.

**A orientação vai em todo pedido:** o gancho recusa o subagente novo cujo pedido não manda rodar a orientação da
pessoa, e diz a linha que falta, com o caminho inteiro do comando, porque nas pastas dos jogos ele não existe. Só o crítico
cego fica de fora, porque recebe só as capturas e as regras. O gancho não vê a mensagem que retoma alguém nem a de um
subagente a outro: na retomada, ponha a linha você.

**Líderes:** cada setor tem um líder (`[[setor]].coordenador`), que também dá o grau dos cards, orienta e avalia as pessoas
dele, pela rotina `lideranca` (5.25 das rotinas). O líder
**cria os cards** do pedaço do marco que é do seu setor (título com a chave, `<PREFIXO>-nn · <título>`, etiqueta
de setor e de tipo, descrição com o pedido,
"Depende de:" quando houver); o produtor do jogo ordena a lista. Assunto que atravessa setores vira PRÓXIMO
endereçado ao setor certo. Todo item escalado diz `(escalado por <líder>, <setor>)`.

**Cards como `CHAVE · rótulo`:** em tudo o que se escreve a ele, use o rótulo que o subagente devolveu (ele o tira de
`cards[].rotulo`, no `status --json`). Card sem título fica só com a chave; nunca invente rótulo.

**Consumo:** "quanto estamos gastando" é da `consulta-estudio`, que lê `http://127.0.0.1:8765/api/consumo`. Tokens são
medidos; o custo em dinheiro é estimativa: a resposta diz isso.

## `/estudio jogo <chave>`: foco em um jogo

`<chave>` é a de um jogo (`$E config chaves` lista todas). Fale como o produtor daquele jogo (`estudio.toml`). Na sessão
do Gerente, os passos 1 a 3 são da `consulta`, que devolve o texto pronto.

1. Leitura do board com mais de 4 h: sincronize só esse board (rotina Entrada com a chave).
2. `$E jogos <CHAVE>` e `$E status --json`, filtrado pelo prefixo.
3. Mostre: estágio (e o que falta para o próximo: `$E jogos <CHAVE> --portao`), marco e barra, os próximos
   cards de "A fazer (marco)" na ordem, o que está em produção por setor, o que está travado e por quê, e o que
   espera por ele naquele jogo.
4. Um card que ele mandar pegar: com o estúdio aberto, vira despacho ao Gerente; fora da operação, roda pela
   `tarefa` nesta sessão.

## `/estudio fechar`: fecha o estúdio

1. Não comece merge, export nem laço de crítico novo. O que está rodando termina ou fica anotado.
2. Fechamento, por subagente (`$E delegacao fechamento`):
   [rotinas.md](references/rotinas.md#59-fechamento-e-passagem). Ele entrega o **resumo do dia** (o que entrou na
   main, por jogo, com as capturas e os links dos cards; o que espera por ele; o que travou), a **passagem**
   ([passagem.md](references/passagem.md)) e a **conferência da KB** (todo card que andou tem linha no registro)
   e quantas lições sobraram a gravar (`$E licoes --conta`); nenhum card espera por elas.
3. Uma última sincronia: os boards dos jogos pela `entrada`, o do estúdio pela `operacao-estudio`.
4. Apague os jobs agendados por esta sessão (os de prompt "Relógio do estúdio …").
5. `$E turno fechamento --resumo "<n na main, n esperando por ele, n travados>"`.
6. O painel fica ligado, a não ser que ele peça para desligar (`$E painel stop`).

## Rotinas internas (argumento da skill)

São o que os jobs e os briefs abrem, pela seção de cada uma. Ele não precisa digitá-las.

| Argumento | Dono (`$E delegacao`) | Detalhe |
|---|---|---|
| `abertura` | Assessoria de Abertura | [rotinas.md 5.2](references/rotinas.md#52-abertura) |
| `entrada` | Recepção do Trello | [rotinas.md 5.3](references/rotinas.md#53-entrada-recepção-do-trello) |
| `ronda` | Produção | [rotinas.md 5.4](references/rotinas.md#54-ronda-das-listas) |
| `impedimentos` | Destravador | [rotinas.md 5.5](references/rotinas.md#55-impedimentos-destravador) |
| `feedback` | Vigia do Feedback (QA) | [rotinas.md 5.6](references/rotinas.md#56-feedback) |
| `metas` | Assessoria de Abertura | [rotinas.md 5.7](references/rotinas.md#57-metas-dos-setores) |
| `conhecimento` | Bibliotecário da KB | [rotinas.md 5.8](references/rotinas.md#58-conhecimento) |
| `fechamento` | Produtora Executiva | [rotinas.md 5.9](references/rotinas.md#59-fechamento-e-passagem) |
| `registro` | Recepção do Trello | [rotinas.md 5.21](references/rotinas.md#521-registro-e-registro-estudio-a-escrita-que-o-gerente-manda) |
| `registro-estudio` | Engenharia Interna | [rotinas.md 5.21](references/rotinas.md#521-registro-e-registro-estudio-a-escrita-que-o-gerente-manda) |
| `consulta` | Recepção do Trello | [rotinas.md 5.24](references/rotinas.md#524-consulta-e-consulta-estudio-a-leitura-que-o-gerente-pede) |
| `consulta-estudio` | Engenharia Interna | [rotinas.md 5.24](references/rotinas.md#524-consulta-e-consulta-estudio-a-leitura-que-o-gerente-pede) |
| `balance` | Economia e Balance (Game Design) | [rotinas.md 5.15](references/rotinas.md#515-balance-varredura-de-balance-e-sistemas) |
| `marco` | Produção (o produtor do jogo) | [rotinas.md 5.16](references/rotinas.md#516-marco-fechar-um-marco) |
| `candidata` | Engenheiro de Release | [rotinas.md 5.17](references/rotinas.md#517-candidata-candidata-a-versão-e-conserto-urgente) |
| `seguranca` | Tech Lead (Tecnologia) | [rotinas.md 5.18](references/rotinas.md#518-seguranca-auditoria-de-segurança) |
| `revisor` | QA e Playtest (o setor, Dupin) | [rotinas.md 5.20.1](references/rotinas.md#5201-revisor-revisor-de-código-no-card-de-save-rede-ou-economia) |
| `piloto` | Prototipagem (P&D) | [rotinas.md 5.19](references/rotinas.md#519-piloto-piloto-com-pergunta) |
| `suite` | Automação de Testes (QA) | [rotinas.md 5.20](references/rotinas.md#520-suite-saúde-da-suíte-e-dos-bugs) |
| `lideranca` | o coordenador de cada setor, pelo nome | [rotinas.md 5.25](references/rotinas.md#525-lideranca-rh-rh-grau-e-rh-vaga-quem-cuida-das-pessoas) |
| `rh` · `rh-grau` · `rh-vaga` | RH (Fairfax, Temple e Poole) | [rotinas.md 5.25](references/rotinas.md#525-lideranca-rh-rh-grau-e-rh-vaga-quem-cuida-das-pessoas) |
| `limpeza` | Ronda de Limpeza (Limpeza) | [rotinas.md 5.27](references/rotinas.md#527-limpeza-a-ronda-do-que-ninguém-usa-mais) |
| `operacao-estudio` | Operação do Board do Estúdio (Engenharia Interna) | [rotinas.md 5.22](references/rotinas.md#522-operacao-estudio-o-board-do-estúdio) |

## Engenharia Interna: assuntos do próprio estúdio

Bug e evolução do painel, do CLI, dos ganchos, do organograma e das skills `estudio` e `tarefa` são da
**Engenharia Interna**, nunca de um card de jogo.

**Todo trabalho do próprio estúdio, pequeno ou macro** (processos, regras, estrutura, o painel, os comandos, as
skills, um conserto da casa) **é card no Trello do estúdio**: card `<CASA>-nn` em "Em produção", com a etiqueta
`Setor: Engenharia Interna` (ou a do setor dono) e a de tipo, trabalhado pela `tarefa`. **Card do estúdio nunca é associado
a jogo:** não entra no time nem na barra de nenhum jogo. Quem responde por ele é da Engenharia Interna, da
Arte, do Conhecimento ou de QA, nunca da Produção, da Direção nem de outro setor de jogo; o Gerente opera o card, não
responde por ele. A descrição do subagente diz o card dele (`interno <CASA>-nn: ...`), e uma chave que o brief cita como
dado não o muda. O board do estúdio é operado pela `operacao-estudio`, não pela entrada, pela ronda nem pelos
impedimentos da Produção. O `nova` do CLI recusa a tarefa que viveria só no painel e manda abrir o card. O Gerente:

1. registra, pela rotina `registro-estudio` (ele não escreve: manda o texto exato): ela cria o card no board do estúdio
   ([references/trello.md](references/trello.md#escrever)), já com a chave no título, e conta ao painel com
   `$E card <CASA>-nn --titulo "<título>" --status "Em produção" --proximo "<passo>"`;
2. abre um subagente com a rotina da tabela abaixo (`$E delegacao <rotina>` dá o modelo e o esforço), descrição
   começando pelo nome da rotina e a chave: `interno <CASA>-nn`, `interno-painel <CASA>-nn`. O brief diz: teste que falhava e
   passou a passar em `painel/tests/`; só os testes rápidos do que a mudança toca, sem a suíte inteira, nem no card nem
   no lote (ela só roda quando ele pede); não esconder falha antiga; reiniciar o painel e
   abri-lo sem erro; comportamento de sessão se confere nos testes ou num servidor em outra porta
   com dados temporários; atualizar a documentação e a skill quando o comportamento mudar; card do estúdio não passa pelo
   crítico cego, nem quando muda o que ele vê no painel: a prova é uma captura no card, quando muda a tela;
3. repassa em uma linha: causa, conserto, como foi conferido. Quem fecha é o worker, pela `tarefa`: o card em
   "Concluído" com o resumo comentado e `$E card <CASA>-nn --status Concluído --proximo "feito: …"`. Faltou, o Gerente
   despacha `registro-estudio` com esse texto.

A Engenharia Interna tem quem faz card, quem opera o board do estúdio e quatro rotinas de despacho. O
trabalho que cabe num pedaço da casa sai para a dona do pedaço; o que atravessa os pedaços segue na `interno`
([rotinas.md 5.23](references/rotinas.md#523-as-rotinas-da-engenharia-interna)):

| Rotina | Dona (`$E delegacao`) | Quando |
|---|---|---|
| `interno` | Engenheiro da Casa | evolução que atravessa a casa (organograma, regras, skills, motor) e o que não cabe nas outras três |
| `interno-painel` | Front-end do Painel | a cara do painel: cena, telas, tema e página. Sem crítico cego (card do estúdio): a captura vai como prova no card; peça de arte se pede à Arte |
| `interno-integracoes` | Integrações | Trello, ganchos do harness, `bin/estudio` e o CLI do painel |
| `interno-testes` | Testes da Casa | o teste que falha antes do conserto, a suíte do painel, o teste instável, as citações dos documentos |

Duas rotinas da casa só rodam juntas quando não mexem no mesmo trecho de arquivo. **Peça de arte do painel** não é de
nenhuma das quatro: é card da Arte, pedido pela Engenharia Interna (`$CASA/estudio/fluxo.md`, seção "Peça de arte do
painel").

## CLI de referência

`card`, `arquivar` e `nota` escrevem no painel: na sessão do Gerente, quem os roda é a rotina `registro` ou
`registro-estudio` (o gancho recusa os do Gerente). `status`, `jogos`, `impedimentos`, `relatorio` e a leitura da `retomada`
são da `consulta` ou da `consulta-estudio`, com a mesma recusa.

| Comando | O que faz |
|---|---|
| `painel start [--dono CHAVE]\|stop\|status` | o servidor do painel; o `status` mostra o último reinício: hora, commit e quem |
| `jogos [CHAVE] [--json]` | visão macro: estágio, marco, barra, produtor, contagem por lista |
| `status [--json]` | quem espera por ele, quem trabalha, cards por etapa, gargalos, alertas |
| `trello --chave K --arquivo F [--reconciliar]` | entrega ao painel a leitura de um board |
| `boards [CHAVE...] [--rotina R]` · `boards --feito ID...` · `boards --vigiar MIN --rotina R` · `boards --conferir` | lê os boards por código, só leitura, e diz o que mudou e o que pede uma pessoa ([trello.md](references/trello.md#ler-por-código)); precisa da chave do dono |
| `limpeza listar --por <nome>` · `limpeza conferir <lista> --por <outra pessoa> [--menos CAMINHO]` · `limpeza esperar CAMINHO... --por <nome> --motivo "…"` · `limpeza precisa` · `limpeza mostrar <lista> --pagina <arquivo> --por <nome>` · `limpeza apagar <lista> --palavra "…" --hora "AAAA-MM-DD HH:MM" --por <nome> [--grupo G2] [--item CAMINHO] [--menos CAMINHO]` | o que ninguém usa mais, por grupo, com tamanho, idade e motivo; a conferência de quem não fez a lista; o que espera o dono; se é hora da ronda; o que a página do dono lista, registrado antes de ela ir a ele; e apaga só o que essa página mostrou e ele aprovou, conferido de novo na hora ([rotinas.md 5.27](references/rotinas.md#527-limpeza-a-ronda-do-que-ninguém-usa-mais)) |
| `instagram --preparar [JOGO]` · `instagram --conferir [JOGO]` | a chave do Instagram de um jogo, que o dono gera e cola ([chave-do-instagram.md](references/chave-do-instagram.md)): de quem é, o que falta e o que sobra nela. Ninguém do estúdio a pede, lê nem mostra |
| `instagram --lote <PASTA>` · `instagram --publicar <PASTA>` · `instagram --numeros [JOGO]` | os vídeos de um lote ([lote-do-instagram.md](references/lote-do-instagram.md)): confere e escreve a linha que publica; só o dono publica, no terminal dele, uma peça por vez; e lê os números. O gancho recusa o `--publicar` e a chamada direta à API da Meta vindos de uma sessão |
| `card X --status "<lista>" [--proximo …] [--aguardando …] [--bloqueio …] [--titulo …] [--etapa id] [--dono ninguem]` | anota o card (`""` limpa um campo; `--dono ninguem` tira o dono gravado; `--aguardando "em pausa: <por quê>"`, em qualquer lista, é o card que o dono pausou: ninguém o cobra) |
| `arquivar X` · `nota "texto" [--card X]` | tira do quadro (citado num texto, não volta; volta com `card X`, com a leitura do board que o traz ou com a escrita no card pelo rastreador) · nota no feed |
| `impedimentos [--json]` · `impedimentos lembrado X:tipo` | bloqueios e esperas, com `COBRAR` |
| `trava pegar\|soltar\|ver <recurso> --dono <quem> [--ttl s]` | exclusão mútua |
| `delegacao [rotina]` | dono, modelo e esforço do subagente de cada rotina |
| `retomada [CHAVE] [--texto … \| --limpar]` | o ponto de retomada de um card: sem argumento lista, com a chave mostra, com texto (ou pela entrada padrão) grava por cima. É o mesmo de qualquer worktree; o que um `bin/estudio` antigo deixou num worktree vivo aparece com o nome dele |
| `turno abertura\|ronda\|fechamento --resumo …` | registra o turno |
| `relatorio [--dia D] [--json]` | relatório do dia |
| `licoes [--conta \| --card X \| --json]` · `licoes gravada <id>... --entrada <arquivo>` · `licoes importar <pasta da sessão>` | as lições dos subagentes que faltam gravar na base; o gancho as guarda |
| `orientacao <nome>` | o que a pessoa lê antes de começar: como está, o que foi bem, o que melhorar, o que rende |
| `xp grau <CHAVE> <grau> --por …` · `xp entrega <quem fez> --card … --resultado … --por … --prova …` · `xp falha <quem fez> --rotina … --card … --por … --prova …` | o grau, do coordenador, antes; o resultado, de quem conferiu, depois; a rotina que abriu card de correção |
| `rh ver [nome]` · `rh grau\|orientar\|avaliar\|avisar\|sair\|contratar\|desfazer …` | o livro do RH ([rotinas.md 5.25](references/rotinas.md#525-lideranca-rh-rh-grau-e-rh-vaga-quem-cuida-das-pessoas)) |
| `xp avaliar\|semana\|ranking\|bonus\|desclassificar …` | liga (se ativa) |

**Painel lento:** `status` e `impedimentos` esperam o painel até 20 s por tentativa, em até 3 tentativas
com 2 s entre elas (no pior caso, cerca de 64 s). Sem resposta, saem com 1 e uma linha: `está lento`, com a carga da
máquina, ou `servidor fora do ar`. Não ponha laço de repetição em volta deles: veio a linha, siga sem os números do
painel e diga isso. `jogos` não consulta o painel. Num subagente, o `trello` vai sempre com `--arquivo` (ou
`--checar`): sem eles, ele lê a entrada padrão e fica parado se ela ficar aberta.

## Regras

- **Autonomia:** ninguém fica parado em commit, merge ou push. Passados os portões e o
  crítico cego (zero grave, zero médio; card do estúdio não tem crítico), o trabalho entra na main e ele vê depois, em
  "Na main · para você ver".
- **Só três coisas esperam a palavra dele**, como card em "Perguntas para você": o rumo do jogo (escopo do marco,
  feature nova, visual novo), o que vai a público (versão no itch.io ou na Steam, página de loja, post em rede social) e
  gasto novo. E o que só ele pode fazer: login, senha, chave, compra.
- **O estúdio não pula portão:** tudo o que a `tarefa` e a `game-request` exigem continua valendo.
- As regras de jogos dele vencem esta skill. O `AGENTS.md` de cada jogo vence esta skill dentro do repositório dele.
- Os cards vêm do Trello ou do CLI. Não invente card, lista, estágio nem número.
- Chave de card em exemplo, brief ou mockup se escreve com a sigla do board e `-nn`: com número, só a do card em que se
  trabalha.
- Um portão responde reprovado, ressalva, não avaliado ou passou. "Não avaliado" nunca conta como passou.
- Nada de segredo nem dado pessoal em `--proximo`, `--nota`, `--titulo`, comentário de card ou KB. Chave de API
  nunca é lida, impressa nem colada.
- Mensagem a pessoas de fora (testers, lojas) e resposta a comentário numa rede só em rascunho: enviar é dele. Post sai um a um
  ou por um lote que ele aprovou.
- Mudar a equipe é editar o `organograma.toml`; o que é desta casa, o `estudio.toml`; e reiniciar o painel. É trabalho da
  Engenharia Interna.

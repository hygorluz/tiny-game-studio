# Rotinas da operação

Cada rotina tem um dono (`$E delegacao`), um ritmo e um processo fixo. O Gerente agenda as do relógio ao ligar o
estúdio e abre um subagente para cada disparo. Execução que falha numa rodada vira tarefa de correção (a da casa, só
quando importa; a menor é uma linha na lista única), com a chave em PRÓXIMO, e a rotina segue (`REGRAS.md`,
"Execução mal sucedida vira tarefa de correção"). `CASA="$(cd "$(readlink ~/.claude/skills/estudio)/../.." && pwd)"` é a
pasta do estúdio e `E=$CASA/bin/estudio`, o CLI. Como ler e escrever no Trello: [trello.md](trello.md).

`registro-estudio`, `consulta-estudio` e `operacao-estudio` são nomes de rotina: ficam assim em qualquer casa, com qualquer sigla.

## 5.1 Agenda (enquanto o estúdio está aberto)

| Job | Cron | Rotina | Quando existe |
|---|---|---|---|
| board do estúdio | `24 */2 * * *` | `operacao-estudio` (5.22) | sempre |
| ronda das listas | `7,37 * * * *` | `ronda` (5.4) | só com algum jogo andando |
| entrada | `22,52 * * * *` | `entrada` (5.3) | só com algum jogo andando |
| impedimentos | `27 * * * *` | `impedimentos` (5.5) | só com algum jogo andando |
| feedback | `47 * * * *` | `feedback` (5.6) | só com algum jogo andando |
| limpeza | `39 */2 * * *` | `limpeza` (5.27) | só com dono no organograma, e abre só se `$E limpeza precisa` sai 1 |

- Não há horário de expediente: os jobs existem do `/estudio operar` ao `/estudio fechar`, que os apaga.
- **Jogo andando** é o que o dono não mandou parar (`$CASA/estudio/decisoes.md`) e que tem card em produção ou pronto para
  começar. Com todos parados, as quatro rotinas dos jogos ficam desligadas; o primeiro que voltar as liga.
- **O disparo não recarrega a skill:** é o pedido do relógio (passo 4 do `/estudio operar`), que abre a rotina com um pedido
  curto. O subagente lê só a seção dele.
- **Nenhuma espera longa:** quem roda a rotina devolve quando acabou e não fica parado mais de 4 minutos.
- **Com a chave de leitura do Trello**, um comando só faz a vez dos jobs, sem agente: `$E boards --vigiar 10`, com um
  `--rotina` para cada rotina da tabela que existe agora. Ele termina quando há achado, e só então se abre a rotina que ele
  nomeia ([trello.md](trello.md#ler-por-código)). Cada seção diz o que o código já resolveu. Sem a chave, vale a tabela.
- Os minutos são desencontrados para duas rotinas não disputarem o Gerente.
- Abertura, metas, conhecimento e fechamento não são agendados: rodam ao ligar e ao fechar.
- Com o estúdio aberto, 150 min sem ação da sessão do Gerente nem dos subagentes dela, e sem rotina registrada, e o painel
  acusa **Operação parada**. A `operacao-estudio` registra o turno mesmo sem mudança.
- O servidor faz ainda uma ronda automática, sem tokens, a cada 10 min: anuncia só o que é novo (gargalo, card
  parado, board sem leitura nem conferência há mais de 4 h, um aviso por board, com a chave dele). As 4 h são o alarme do
  painel, não um prazo em que a Entrada pode deixar de ler: ela confere todo board a cada disparo (5.3). O aviso
  vale sempre para o board do estúdio, e para o de um jogo só com alguém trabalhando nele ou card dele em produção. Em `$E status --json`, `ronda.itens` traz só os avisos que continuam ativos.

## 5.2 Abertura

O board do estúdio não é lido aqui: a `operacao-estudio` (5.22) roda ao mesmo tempo, com os itens do estúdio na passagem.

1. Lê a **passagem** (`$CASA/estudio/passagem/ULTIMA.md`). Ela descreve o fim da sessão anterior: confirme cada
   item dos jogos contra o Trello e o git antes de agir. Se houver uma passagem do painel mais nova (`<dia>-painel.md`), o
   fechamento daquele dia não rodou: confira tudo.
2. Sincroniza os boards dos jogos (rotina Entrada, leitura completa, com `--reconciliar`).
   Diz também quem o painel marcou como Gerente (`$E status --json` → `gerente`: a sessão, ou nenhuma), que pontos de
   retomada existem (`$E retomada`) e que jogos estão andando (5.1): o Gerente não lê isso (5.24).
3. Diz o que é **novo** desde a passagem: cards criados, movidos por ele, comentados por ele. O comentário dele
   se lê pela atividade do board (`list_activity` com `type: ["COMMENT"]`), até a hora da passagem: a leitura dos
   cards vem sem comentários ([trello.md](trello.md#ler-os-comentários-de-um-card)).
4. Roda as **metas** (5.7), uma vez por abertura.
5. Monta o plano, por jogo, nesta ordem:
   1. respostas dele a perguntas abertas (soltam o que estava esperando);
   2. reprovações dele em "Na main · para você ver" e relatos de testers;
   3. cards em "Portões e crítico" (o que está mais perto da main);
   4. cards em "Em produção";
   5. o próximo card pronto de "A fazer (marco)" de cada setor livre.
6. Registra: `$E nota "abertura: <n novos, n esperando por ele, n travados>"`.

## 5.3 Entrada (recepção do Trello)

Duas partes: sincronizar e triar. Vale para os boards dos jogos; o board do estúdio é da rotina
`operacao-estudio` (5.22), da Engenharia Interna.

**Por código** (`$E boards --rotina entrada`): lê, compara, entrega ao painel e aponta cada card da "Caixa de entrada" ainda
não triado. **Pede uma pessoa:** a triagem abaixo. Relato de quem jogou, na Caixa, a Entrada devolve em PRÓXIMO para o
`feedback`. Triado o card, `$E boards --feito <id>`. Saída 2 ou 3 do comando: sincronize pelo conector, assim:

**Sincronizar** (receita em [trello.md](trello.md#sincronizar-um-board)):

1. Para cada board de jogo, `trelloReadBoard` `get`, a resposta num arquivo, e `$E trello --chave <K> --checar <F>`.
   Saída 0: pule. Saída 1 (mudou, ou não dá para saber): leia. **Falha fechada:** só se pula o board que o CLI
   disse sem mudança; idade da leitura ("dentro das 4 h") nunca é motivo, e na dúvida se lê.
2. Mudou (ou é abertura ou fechamento): leia os cards abertos (`trelloReadCard` `list_by_board`, `limit: 50`,
   todas as páginas), grave a resposta e rode `$E trello --chave <K> --arquivo <F> --reconciliar --atividade <A>`,
   com a atividade que o `--checar` sugeriu.
3. Devolva só as contagens, o que mudou e o motivo de cada board pulado. O dump fica com o subagente. O que se
   diz de um board que não foi lido nesta rodada leva a hora da última leitura.

**Triar** a "Caixa de entrada" de cada board de jogo. Para cada card novo:

| O card é… | Vai para |
|---|---|
| repetido | comentário com o link do original; arquiva-se o repetido só se for idêntico |
| bug do que já está no jogo | "A fazer (marco)", etiquetas `Tipo: Bug` e do setor |
| trabalho que cabe no escopo do marco atual | "A fazer (marco)", etiquetas de setor e de tipo |
| feature nova, visual novo, ou fora do escopo do marco | fica na Caixa de entrada, e nasce uma pergunta em "Perguntas para você": "entra no marco <x>?", com o que muda em cada resposta |
| ideia de jogo novo | board do estúdio, "Incubadora" |
| serviço que atende mais de um jogo (engine, ferramenta, KB, loja) | board do estúdio, "Serviços compartilhados" |

- O texto dele no card não se reescreve: o que a triagem acrescenta vai abaixo, no formato de
  [trello.md](trello.md#descrição-do-card).
- **A Entrada não escreve no board do estúdio.** Nos dois últimos casos ela devolve o card pronto em PRÓXIMO (a lista, o
  título e a descrição, com o endereço do original), e a `registro-estudio` o cria (5.21).
- A posição em "A fazer (marco)" é do produtor do jogo.
- Avise em uma linha por card novo (`CHAVE · rótulo`, para onde foi).
- Sem card novo e sem mudança, não escreva nada e não registre turno.

## 5.4 Ronda das listas

Nos boards dos jogos. As listas do board do estúdio são da `operacao-estudio` (5.22).

**Por código** (`$E boards --rotina ronda`): aponta o card parado há 2 dias úteis, o que está em produção com dependência
aberta, o de "A fazer (marco)" cujas dependências terminaram, a etiqueta que falta, o prazo vencido, a lista fora do
`trello.toml` e o comentário sem assinatura fora das listas do `feedback`. **Pede uma pessoa:** decidir cada achado, aplicar a
resposta dele, conferir o brief e o PRÓXIMO. Comece pelos achados; tratado cada um, `$E boards --feito <id>`.

Percorre as listas **da direita para a esquerda**, começando pelo que está mais perto da main:

| Lista | Faz sem perguntar | Vira pergunta para ele |
|---|---|---|
| Na main · para você ver | confere se ele comentou, pela atividade do board ([trello.md](trello.md#ler-os-comentários-de-um-card): a leitura por lista vem sem comentários); comentário de reprovação vai para o Feedback (5.6); card que ele disse ter visto vai para "Concluído" | nada: ele vê quando quiser. A ronda só conta quantos esperam |
| Perguntas para você | respondida (no card, lido como em [trello.md](trello.md#ler-os-comentários-de-um-card); no chat ou no painel): aplica a resposta, solta o card que esperava, entrega a decisão ao Gerente para a KB (com as palavras dele e a data), move a pergunta para "Concluído" | a pergunta, enquanto aberta, numerada no "Espera por você" |
| Portões e crítico | confere que há worker vivo ou PRÓXIMO; build depois do push falhou → `--bloqueio` com o log | grave que sobrevive a 3 consertos diferentes, ou conserto que pede decisão dele |
| Bloqueado | é da rotina de impedimentos (5.5) | — |
| Em produção | todo card tem o brief comentado, etiqueta de setor e de tipo e próximo passo; parado há 2 dias úteis ou mais → PRÓXIMO | palavra do pedido que se lê de dois jeitos |
| A fazer (marco) | por jogo e por setor, o próximo card **pronto** (dependências feitas), na ordem do produtor; setor livre com card pronto → PRÓXIMO | — |
| Caixa de entrada | é da Entrada (5.3) | — |

1. Lê `$E status --json`: `prontos`, `gargalos` e `ronda.itens` dizem por onde começar. Diga ao Gerente o
   `ultimo_reinicio` do painel (hora, commit e quem) em uma linha: é o que evita um segundo reinício à toa.
2. Anota cada card ativo: `$E card X --proximo "<passo>"`, `--aguardando "<quem, o quê>"`,
   `--bloqueio "<o que falta>"`. Um texto novo, ou uma `--nota`, tira o card do aviso de parado; repetir o mesmo
   texto não tira.
3. **Não executa card.** Indica em PRÓXIMO o card e o passo; o Gerente abre o worker.
4. Setores que não dependem um do outro seguem ao mesmo tempo: indique só os cards que cabem no teto total e no
   de cada jogo (`$CASA/estudio/decisoes.md`), de áreas diferentes. Quem
   espera outro setor puxa o próximo card da sua própria trilha. Setor livre sem card pronto: indique em PRÓXIMO a
   rotina de setor dele cujo gatilho vale (5.14).
5. Registra: `$E turno ronda --resumo "<o que mudou>"`.

## 5.5 Impedimentos (destravador)

Nos boards dos jogos. Os bloqueios dos cards do estúdio são da `operacao-estudio` (5.22).

**Por código** (`$E boards --rotina impedimentos`): aponta o bloqueio cujas dependências terminaram e o prazo vencido e, uma
vez por dia, cada card que segue em "Bloqueado". **Pede uma pessoa:** conferir a causa que não é um card (CI, ferramenta,
resposta), atacá-la e cobrar. Tratado, `$E boards --feito <id>`.

1. `$E impedimentos` lista cada bloqueio e espera com a idade, e marca `COBRAR` quando é hora de cobrar de novo.
   Some os cards da lista "Bloqueado" de cada board.
2. Para cada um, **confira se ainda vale**: a dependência entrou na main? o build passou? ele respondeu? a
   ferramenta voltou? Se não vale mais, limpe o campo, devolva o card a "Em produção" e indique o PRÓXIMO.
3. Ainda vale: **ataque a causa**. Leia o log, ache o motivo real, reescreva o campo com o motivo e com o que
   destrava. Faça tudo o que não depende de outra pessoa. Só resta esperar, e quem resolve já está dito (uma decisão
   registrada do dono, outro card): anote a espera, `$E card <CHAVE> --aguardando "<o quê, de quem>"`. O card de
   "Bloqueado" com a espera anotada sai dos gargalos do painel, que pedem para destravar ou retomar. Ele
   segue no card, no relatório e aqui, no `impedimentos`: é esta rotina que confere se a espera ainda vale.
   **O dono mandou o jogo ou o card esperar:** a espera, ou o próximo passo, começa por "em pausa"
   (`--aguardando "em pausa: <por quê>"`), com o card na lista em que estiver. Ele sai dos parados, dos gargalos, daqui, do
   relatório e dos achados do `boards`, e a aba Cards o mostra em "Em pausa". Ninguém o cobra até o dono mandar voltar; aí,
   limpe o campo. Um `--bloqueio` escrito à mão volta a cobrar, e mudar o card para uma lista em que se trabalha encerra a
   pausa.
4. Quem destrava:
   - **outro setor** (o card de que este depende): PRÓXIMO endereçado ao líder daquele setor, com a chave do card
     que destrava. Card dependente sem dono há mais de uma ronda sobe de posição com o produtor;
   - **o dono** (decisão de rumo, versão no ar, gasto, login, chave): card em "Perguntas para você" e item
     numerado no "Espera por você", com a ação exata, desde quando e o que acontece depois;
   - **ferramenta ou serviço fora** (PixelLab, Tripo, Codex, CI, loja): diagnóstico no campo; o worker segue com
     outro card.
5. Registre as cobranças: `$E impedimentos lembrado <CARD:tipo>`.

## 5.6 Feedback

Reprovação dele e relato de tester viram três coisas: um card, uma regra datada e um item do crítico.

**Por código** (`$E boards --rotina feedback`): traz, com as palavras, o comentário sem assinatura de setor em "Caixa de
entrada", "Na main · para você ver" e "Concluído", e faz as vezes da leitura do passo 1. O texto vem cortado em 160 letras:
abra o card. **Pede uma pessoa:** dizer se o comentário é dele e os passos 2 a 5. Tratado, `$E boards --feito <id>`.

1. Junte o que é novo: comentários dele em cards de "Na main · para você ver" e de "Concluído"; relatos de
   testers pelos canais que a carta de QA e Playtest lista em "Canais de relato" (a entrada
   `design-alpha-tester-feedback` da KB diz como triar). Tudo sai do Trello nesta rodada, não do retrato em
   `$CASA/estudio/dados/`: o retrato só serve com a hora dele dita. A **hora da última rodada** é a em que ela começou a
   ler, e o pedido do Gerente a diz; sem ela, leia até a hora da passagem.
   - **Boards dos jogos:** os cards saem do `list_by_list` de "Na main · para você ver", de "Concluído" e da
     "Caixa de entrada" de cada board. Na "Caixa de entrada", canal de relato da carta de QA, as palavras de quem jogou estão
     na descrição do card, que essa leitura já traz. A leitura por lista traz `comments: []`: os comentários saem da
     atividade do board (`trelloReadBoard` `list_activity` com `type: ["COMMENT"]`), do mais novo para o mais velho, até a
     hora da última rodada, e se casam com os cards daquelas listas pelo endereço.
   - **Board do estúdio:** só a atividade, com `limit: 10`, página a página, até a hora da última rodada. Nenhuma lista
     se lê: a "Concluído" passa do tamanho que cabe na conversa e só cresce. Abra (`trelloReadCard` `get`) só o
     card que tem comentário sem assinatura de setor: o `get` diz a lista dele. Está em "Concluído": siga os passos 3
     a 5 e devolva em PRÓXIMO o texto pronto para a `registro-estudio`, porque nesse board quem escreve é a Engenharia
     Interna. Está em outra lista: diga em PRÓXIMO o card, a hora e as palavras dele, para a `operacao-estudio`.
   - **De quem é:** o que não termina com a assinatura `— <funcionário>, <setor>` é dele, com as exceções de
     [trello.md](trello.md#ler-os-comentários-de-um-card). Na dúvida, abra o card.
   - **No relatório:** quantos comentários leu de cada board, e desde que hora.
2. **Ficha da sessão**, para cada relato de quem jogou: a build (versão e commit), a plataforma, quanto tempo
   jogou, até onde chegou, onde parou ou se confundiu, e as palavras do tester sem resumo. O que o relato não diz
   fica "não informado": não se completa de cabeça.
3. Cada ponto do relato tem um de quatro destinos:
   - **mudança de design** (regra, sistema, escopo, visual novo): é rumo do jogo, vira pergunta para ele;
   - **balance** (um número): card do Game Design, com o valor de hoje e a medição que o relato sugere;
   - **bug:** card `Tipo: Bug`, no formato de [trello.md](trello.md#card-de-bug), com severidade e frequência;
   - **polimento:** card `Tipo: Polimento`.
4. Para cada reprovação dele ou relato:
   - **card novo** em "A fazer (marco)" do jogo (`Tipo: Bug` ou `Tipo: Polimento`, etiqueta do setor), com as
     palavras de quem relatou e o link do card de origem;
   - **regra datada:** as palavras dele e a data, no bloco `LIÇÕES:` (a rotina `conhecimento` grava na KB);
   - **item do crítico:** a linha entra nas regras da casa do jogo (a seção do `AGENTS.md` do jogo que o crítico
     recebe), por um card do setor dono;
   - PRÓXIMO com o card novo. Reprovação dele tem prioridade sobre card novo do marco.
5. Elogio ou "ok" dele: o card vai para "Concluído".
6. Sem nada novo, não escreva.

## 5.7 Metas dos setores

Uma vez por abertura. Leia as metas medidas de cada carta (`$CASA/estudio/setores/`) e confira cada uma **nos
fatos**: Trello (contagens, idade dos cards), git (o que entrou na main), testes e medições gravadas. Devolva uma
linha por setor: meta, valor de hoje, de onde veio o número, e se piorou desde a última leitura. Meta sem número
disponível é dita como "sem medição", nunca estimada. O que piorou vira PRÓXIMO para o líder do setor.

**O próximo portão de cada jogo**, item por item. A lista sai de `$E jogos --portao` (lida de `estagios.md`, nunca de
memória) e vem com todo item "não avaliado". Para cada item:

1. procure o fato que o responde: o Trello (cards, listas, etiquetas), o git e o CI do jogo, a pasta do jogo, as
   medições gravadas;
2. responda **passou**, **ressalva**, **reprovado** ou **não avaliado**, com a fonte (o card, o commit, o arquivo,
   o número). Sem fato que responda, fica "não avaliado": nunca conta como passou, nunca se estima. Ressalva só com
   o risco aceito por decisão datada dele;
3. devolva, por jogo: o estágio de `estudio.toml`, o portão (`<n> · <de> → <para>`), cada item com a resposta e a
   fonte, e a conta "<n> de <total> itens em passou". O portão é o de saída do estágio de hoje: um jogo em Alpha responde
   "Alpha → Beta".

`$E jogos --portao` que sai com erro (o `estagios.md` perdeu um portão ou uma lista): a rotina não responde
item nenhum de cabeça, diz o erro e ele vira tarefa de correção da Engenharia Interna. Quando um fato desmente o
portão que o jogo já passou (o do estágio anterior), diga qual item. A rotina não muda o estágio: isso é dele. O
portão com todos os itens em "passou" vira o laudo para ele, como card em "Perguntas para você".

## 5.8 Conhecimento

Esvazia a lista das lições e confere o registro:

1. `$E licoes` lista o que os subagentes entregaram e falta gravar. Grave cada uma na entrada da base que a recebe
   (`base-de-conhecimento save`) e marque: `$E licoes gravada <id>... --entrada <arquivo>`. A que já está na
   base se marca com a entrada em que está; a que não serve, com `--entrada "nenhuma: <motivo>"`.
   O que veio colado no fim da lição não vai para a base: frase de rodapé ("nada foi enviado", "travas soltas") ou o subtítulo
   em negrito das lições seguintes ("**Kling**").
   Se ela disser que "entraram agora na lista" lições de um gancho que não terminou, são de verdade: grave-as como as outras.
2. `$E relatorio --json`: os cards que andaram hoje.
3. Para cada um, há linha de hoje em `estudio/base/sessions.md` que o cita?
4. Card que entrou na main sem linha: escreva a linha.
5. Entrada da KB que cita arquivo, função ou flag que não existe mais: card para o setor dono, no board do
   estúdio.

## 5.9 Fechamento e passagem

1. Próximo passo anotado em cada card ativo (`$E card X --proximo`).
2. **Resumo do dia** para ele, por jogo: os cards que entraram na main (título, o que mudou em uma linha, uma ou
   duas capturas tiradas da página de revisão do card, link do card), o que espera por ele, o que travou e por
   quê. Uma página só, privada dele; sem como criar a página, o resumo vai no chat com os links das
   páginas de revisão.
3. Relatório do dia: `$E relatorio`.
4. Conhecimento (5.8), e quantas lições sobraram (`$E licoes --conta`), no resumo e na passagem. Card nenhum espera por isso.
5. Se a liga está ligada, o RH (5.25) e a conta do dia (5.13).
6. **Passagem** em `$CASA/estudio/passagem/AAAA-MM-DD.md`, copiada para `ULTIMA.md`, no modelo de
   [passagem.md](passagem.md). Escreva para quem chega sem contexto.

O fechamento não começa merge, export nem laço de crítico novo: o que está rodando fica anotado na passagem.
O registro do turno (`$E turno fechamento`) é do Gerente, depois da última sincronia.

## 5.10 Planejar um marco (os líderes criam os cards)

Quando ele aprova o escopo de um marco (isso é rumo do jogo: é dele):

1. O produtor do jogo escreve o marco no `estudio.toml` (por um card `<CASA>-nn` da Engenharia Interna) e um card de
   recurso no board com o escopo, em linhas observáveis.
2. O Gerente abre um subagente por setor envolvido, com o modelo do líder e a carta do setor. Cada líder quebra
   **o seu pedaço** em cards em "A fazer (marco)": título com a chave (`<PREFIXO>-nn · <título>`: cria e renomeia,
   [trello.md](trello.md#escrever)), etiqueta do setor e do tipo, descrição no formato de
   [trello.md](trello.md#descrição-do-card), "Depende de:" com as chaves dos cards de outros setores, e o
   contrato de passagem quando entrega para outro setor.
3. **Lacuna:** antes de ordenar, o produtor lê cada linha do escopo do marco contra os cards criados. Linha que
   nenhum card constrói é dita ao líder do setor dono, que cria o card. O produtor aponta a lacuna, não a resolve.
4. O produtor ordena a lista: o que destrava outros setores sobe.
5. A barra de progresso do jogo passa a contar esses cards. O produtor anota no card "Marco atual" quantos são: é
   a linha de base do inchaço (`estagios.md`).

## 5.11 Despachar e tarefa interna

- **Despachar** ("pega o <JOGO>-nn"):
  1. worker de card com o brief de card (a skill `tarefa`, inteira);
  2. o worker anota o próprio card a cada mudança de lista (`$E card <JOGO>-nn --status`, `--proximo`, `--aguardando`,
     `--bloqueio`). O Gerente não anota: o que nasce de uma decisão dele (criar, mover, bloquear, comentar) vai
     para a rotina `registro` ou `registro-estudio` (5.21).
- **Trabalho do próprio estúdio, pequeno ou macro** (processos, regras, estrutura, o painel, um conserto da casa):
  card no board do estúdio, `<CASA>-nn`, em "Em produção", com a etiqueta do setor dono e a de tipo. Card do estúdio nunca é
  associado a jogo. O `nova` do CLI recusa a tarefa que viveria só no painel e manda abrir o card. Quando a decisão é do
  Gerente, quem abre o card é a rotina `registro-estudio` (5.21).
- **Emergência:** só depois que o worker do card, no modelo dele (ou o da Arte, na Arte), falhou na mesma tarefa e
  a evidência está comentada no card. `$E delegacao emergencia` dá o par; a descrição é `emergencia <CHAVE>: <o que
  falhou> (<quem>)`, com quem fazia o card. Sem a chave, ou em outra rotina, o gancho recusa o modelo de emergência.
- **Chave em exemplo:** em brief, exemplo ou mockup escreva `<JOGO>-nn`. Uma chave com número num texto que passa
  pelos ganchos é lida como card de verdade.
- **O que o painel aceita como card:** o que está numa lista de trabalho da última leitura do board, o que foi
  declarado com `$E card`, e o que foi despachado. Chave que só aparece num texto e não é nada disso
  não cria card nem muda o card de quem a escreveu. Card de "Recursos" e de "Portfólio" existe, mas fica fora do
  quadro.
- **Card recém-criado**, que a última leitura do board ainda não tem: `$E card <JOGO>-nn --titulo "<título>"`. A
  sessão que o citou e o declarou passa a aparecer nele; quem só o citou continua onde estava.

## 5.12 Como citar um card

Nunca só a chave. Sempre `CHAVE · rótulo`, no chat, no painel, no relatório e na passagem. O rótulo vem só do
título no Trello, em até 60 caracteres, cortado em palavra inteira. Exemplo:
`<JOGO>-nn · Ponte levadiça: corrente some ao baixar`. Card sem título fica só com a chave.

## 5.13 Liga (se `[liga] ativa`): a conta do dia no fechamento

A conta por entrega está na carta do RH: o XP sai do que entrou na main e outra
pessoa conferiu, com o grau que o coordenador deu. Os níveis e o bônus da semana são os do painel.

1. **RH** (5.25), nesta ordem: a `lideranca` de cada setor com entrega nova, card a começar ou alguém a orientar; o despacho
   do dia, que grava os graus e as entregas; e a `rh-grau`, que confere os graus.
2. `$E xp avaliar`: o código soma o dia de cada funcionário e grava `dados/xp/<dia>.json`. Rodar de novo recalcula. O
   ajuste à mão (`$E xp ajustar`) não existe mais nos dias da conta por entrega: o que mudaria o XP é o grau, o resultado
   conferido ou o desfazer do RH, com motivo escrito.
3. Na sexta (fora dela, `--forcar`), depois da revisão dos graus: `$E xp semana` elege o funcionário da semana e entrega o
   bônus (idempotente). A corrida é de sábado a sexta; o que se registra depois vale na seguinte. Quem teve portão pulado ou
   resultado inflado desde o último bônus já fica de fora pelo livro; o que não é de card se registra com `$E xp desclassificar <func> --nota "…"`. As linhas que ele imprime vão para a passagem.
4. Dia sem atividade: `xp avaliar` grava só quem trabalhou; ninguém perde XP.

## 5.14 Rotinas de setor: a trilha própria, com passos

Seis rotinas são de setor, não do relógio. Rodam no **gatilho** de cada uma e quando o setor está livre, sem card
pronto. O Gerente abre o subagente com `$E delegacao <rotina>` e o brief de rotina; a ronda (5.4) aponta em
PRÓXIMO quando um gatilho vale.

| Rotina | Setor e dono | Gatilho |
|---|---|---|
| `balance` | Game Design e Balance · Clerval | fechar um marco; entrar em Beta; card que muda uma fonte de renda (ouro, XP, loot) ou uma curva de dificuldade |
| `marco` | Produção · o produtor do jogo | todos os cards do marco em "Na main · para você ver" ou "Concluído"; ele pede; a ronda mede inchaço acima de 10% |
| `candidata` | Build e Release · Seward | antes de todo card "posso publicar?"; conserto urgente numa versão que já está no ar |
| `seguranca` | Tecnologia · Moreau | antes de toda candidata a versão pública; card que mexe em save, rede ou dependência |
| `piloto` | P&D e Incubação · Herbert | os portões de Conceito, Protótipo e Fatia vertical; ideia que sai da "Incubadora" |
| `suite` | QA e Playtest · Ichabod | setor livre; depois de um CI vermelho; antes de uma candidata; ao fechar um marco |

Regras das seis:

- **Lê e mede, não conserta.** Cada achado vira card na "Caixa de entrada" do jogo (no board do estúdio, em
  "Serviços compartilhados", e só quando importa: `REGRAS.md`), com a etiqueta do setor dono e a de tipo, o que foi
  visto e onde. O conserto é de um card, pela `tarefa`.
- **Nenhum relatório em arquivo.** O laudo é um comentário no card que disparou a rotina (o do marco, o da
  candidata, o do piloto) e o RESUMO do subagente.
- **Laudo pelo pior achado**, com as quatro respostas dos portões: reprovado, ressalva, não avaliado, passou. Sem
  o que ler ou medir, o laudo é "não avaliado" e diz o que faltou. Nunca "limpo" por falta de material.
- **Toda contagem com o total lido** ("3 achados em 212 arquivos").
- O que é dele (rumo do jogo, versão no ar, gasto, risco aceito) vira card em "Perguntas para você", com as opções
  e a recomendação. Nenhuma rotina publica, gasta ou muda o rumo.
- Rodada pesada (jogo aberto, captura, playtest, export) pega a trava `captura`.
- Jogo sem git: o que depende de commit ou de tag é "não avaliado", dito com esse motivo.

## 5.15 `balance`: varredura de balance e sistemas

Dono: Clerval (Economia e Balance). Mede o jogo contra os alvos que o próprio jogo declarou.

1. **Alvos:** leia os números declarados (a spec e o GDD do jogo, onde o `AGENTS.md` dele mandar; as entradas
   `balance-numbers-and-economy` e `design-*` da KB). Valor sem alvo declarado em lugar nenhum entra na lista como
   "sem faixa declarada, não julgado". Nunca se julga no gosto.
2. **Quatro frentes**, medidas com as ferramentas do jogo (o bot de playtest, semente fixa):
   - desafio (combate, onde houver): quanto tempo leva e quanto custa ao jogador vencer cada trecho; as opções
     lado a lado no mesmo ponto do jogo;
   - economia: cada fonte e cada sumidouro de cada recurso, por hora de jogo;
   - progressão: o avanço por tempo de jogo, e onde a curva para ou não se completa;
   - recompensas: a taxa medida contra a declarada, e o item que ninguém usa.
3. **Estratégia dominante:** uma escolha que vence todas as outras em toda situação, ou que torna outra inútil.
4. **Seis condições de economia**, por recurso: fonte sem sumidouro; sumidouro sem fonte; fonte muito maior que o
   sumidouro; sumidouro muito maior que a fonte; quem tem mais ganha mais rápido; quem fica para trás não alcança.
5. **Três a cinco cenários que cruzam sistemas** ("compra a arma mais cara no começo e ignora a loja depois"),
   escritos como sondas com roteiro. Cenário que não cabe num roteiro fica "não avaliado".
6. **Laudo pelo pior achado:** crítico (estratégia dominante, progressão que trava ou não se completa, laço de
   economia sem sumidouro); ressalva (valor fora do alvo que um ajuste resolve); não avaliado; saudável.
7. Cada achado vira card do setor. Ajuste dentro da spec é do setor, com a medição antes e depois. Mudar um pilar
   ou o escopo é pergunta para ele.

## 5.16 `marco`: fechar um marco

Dono: o produtor do jogo. O fechamento é uma conta sobre os cards e uma pergunta para ele. Nada aqui muda o escopo.

1. **Quatro grupos**, cada um com a contagem sobre o total do marco: feito ("Na main · para você ver" e
   "Concluído"); pela metade (com o que falta); bloqueado (com o dono do próximo passo); não começado (com "pode
   cortar?"). Card adiado continua no denominador.
2. **Inchaço:** os cards do marco hoje contra a linha de base anotada no card "Marco atual" (`estagios.md`). Até
   10% segue; de 10% a 25% é ressalva no resumo; acima de 25% vira pergunta, com os cortes na ordem do
   `estagios.md`. Sem linha de base anotada, o inchaço é "não avaliado": anote a de hoje e diga isso.
3. **Bugs abertos** por severidade (S1 a S4). S1 ou S2 aberto entra na pergunta para ele.
4. Peça a `balance` (5.15) e a `suite` (5.20) do jogo e junte os laudos. A conferência dos pilares, do Game
   Design, vai junto.
5. **Pergunta para ele**, em um card: o que se protege, o que está em risco e o que é candidato a corte (nunca o
   que ele mandou manter), com a recomendação.
6. **Retrospectiva curta**, no card "Marco atual": cada bloqueio com quanto durou e o que o evitaria; as ações do
   marco anterior, uma a uma, foram feitas?; três a cinco ações novas, cada uma com dono, criadas como cards.
7. O marco seguinte só entra no `estudio.toml` depois da resposta dele (5.10).

## 5.17 `candidata`: candidata a versão e conserto urgente

Dono: Seward (Engenheiro de Release). Roda antes do card "posso publicar?" e deixa o laudo nele. Publicar continua
sendo dele: a rotina prepara a candidata e para. A trava (`bin/estudio hook publicar`) recusa `butler push`,
`gh release create`, `steamcmd` e os scripts de publicar dos jogos até ele liberar aquela versão no terminal dele
(`bin/estudio liberar <JOGO> <versão>`, que nenhuma sessão roda). O laudo diz a versão exata que ele vai liberar.

1. **A candidata tem nome:** versão, commit e a tag proposta. Cada versão que vai a público leva **uma tag** no
   repositório do jogo, criada depois do sim dele. Versão já publicada sem tag é dita no laudo.
2. **Lista de mudanças** desde a última tag (sem tag: desde o commit da última versão publicada, dito qual): só o
   que o jogador nota, nas três línguas. Diga quantos commits leu e quantos usou ("usei 14 de 61").
3. **Fumaça nos caminhos críticos**, na build exportada: abre do zero (partida fria), chega ao jogo, joga o laço
   central, salva, fecha, **carrega um save de uma versão anterior**, troca de língua, sai. Zero caminhos rodados
   não é passar.
4. **Assets:** arquivo sem referência e referência a arquivo que não existe, com o total lido.
5. **Sessão longa**, com a duração dita: a memória cresce mais de 20% contra o início depois dos primeiros 15
   minutos, ou os nós órfãos não voltam ao número do início: é achado.
6. **Lista do canal** (itch.io ou Steam): cada item marcado feito, falta ou `[?]` quando não dá para conferir
   daqui. O que só ele confirma (conta, página, preço, classificação etária) vai numa lista numerada "só você
   confirma".
7. O laudo da `seguranca` (5.18) da mesma candidata vai junto, e a contagem dos bugs abertos por severidade. Bug
   S1 aberto deixa a candidata "não pronta".
8. **Plano de volta**, escrito antes de publicar: qual versão volta ao ar e como.
9. **Estado**, pelo pior item: não pronta, não avaliada, condicional, pronta. Só "pronta" ou "condicional" (com as
   condições ditas) vira o card "posso publicar?".

**Conserto urgente** numa versão que já está no ar:

1. Parte da tag da versão no ar, numa branch própria. O plano de volta é escrito antes do código.
2. Só o conserto: nenhuma feature, nenhuma limpeza, nenhuma refatoração de carona.
3. O teste de regressão falhava antes e passa depois. O conserto entra também na main, conferido lá.
4. Publicar o conserto é dele, como toda versão: card em "Perguntas para você".
5. Em até 48 horas, a revisão do que aconteceu, no card: a causa, por que os portões não pegaram, o portão novo.

## 5.18 `seguranca`: auditoria de segurança

Dono: Moreau (Tech Lead). Um subagente **novo**, com o brief fixo abaixo e nada mais: nenhuma opinião de quem
escreveu o código, nenhuma severidade esperada, nenhuma palavra sobre o tipo do jogo.

1. **Quatro frentes:**
   - save: o que acontece com um arquivo adulterado, truncado ou de outra versão; valores lidos sem validar;
   - rede (se o jogo tem): o que o cliente decide sozinho, o que o servidor aceita sem conferir;
   - segredos e dados expostos: chave, token, endereço interno ou dado pessoal em código, asset ou build.
     O achado diz o arquivo e a linha, **nunca o valor**;
   - dependências: o que está em `addons/` e nas bibliotecas nativas, de onde veio e em que versão.
2. **Quatro níveis:** crítico, alto, médio, baixo. O tipo do jogo nunca baixa um nível. Jogo com multijogador, ou
   sem essa resposta escrita: alto conta como crítico.
3. Frente sem o que ler é "não avaliada", com o motivo. Uma frente não avaliada impede o laudo "liberada".
4. Cada achado: frente, arquivo e linha, o que um atacante faz com isso, o conserto e o tamanho dele.
5. Crítico ou alto aberto: a candidata fica "não pronta". **Risco aceito** só por decisão datada dele, num card
   em "Perguntas para você".

## 5.19 `piloto`: piloto com pergunta

Dono: Herbert (P&D). Vale para os portões de Conceito, Protótipo e Fatia vertical. O piloto responde uma pergunta
e termina numa decisão dele.

1. **Página de conceito**, com campos fixos: a pergunta que a primeira versão jogável responde; o laço em 2 a 4
   passos; no máximo 7 features (mais que isso: proponha o corte do que o laço dispensa); o que fica de fora; a
   parte mais arriscada, que se constrói primeiro; a condição de matar; os pilares, cada um com um teste, e os
   antipilares. Campo que ele não deu é marcado "suposto".
2. **A pergunta se responde com não.** "Um jogador novo completa o laço sozinho em N minutos?" serve. "É
   divertido?" não serve.
3. **O piloto:** 3 a 5 minutos de jogo contínuo. Passou disso, corta-se conteúdo, não qualidade. Em pasta própria,
   fora da main do jogo. Arte e texto provisórios continuam proibidos (REGRAS): o que não está pronto fica de fora.
4. **Sem crítico cego** enquanto é piloto para ele escolher direção. Os portões que não
   custam tokens rodam.
5. **Quem joga responde seis perguntas**, uma por vez: completou o laço sozinho, sem ajuda?; quanto tempo até a
   primeira ação que pareceu jogar?; sentiu o que o jogo promete, e em que momento?; o que travou ou confundiu?;
   dá para fazer o jogo inteiro nessa qualidade, e o que demorou mais que o previsto?; segue, pivota ou mata, e
   por quê? Resposta vaga pede o momento exato.
6. **Ninguém jogou o laço inteiro do zero:** "não avaliado". Nunca se registra como "segue".
7. Um "não" nas quatro primeiras perguntas tira o "segue" da mesa: sobra pivotar ou matar. Três pivôs no mesmo
   conceito levam à pergunta "mata?".
8. **Seguir, pivotar ou matar é sempre dele:** card em "Perguntas para você", com as respostas, os números
   medidos, a recomendação e o que pesa contra ela.

## 5.20 `suite`: saúde da suíte e dos bugs

Dono: Ichabod (Automação de Testes). É a trilha própria do QA, com passos.

1. **A suíte na main** de cada jogo: quantos testes rodaram, quantos passaram, quanto tempo. Zero testes achados é
   "não avaliado", não é passar.
2. **Teste instável**, contado sobre as execuções lidas (CI e locais): falha em mais de 25% vai para a quarentena
   agora; de 5% a 25%, card para consertar logo; de 1% a 5%, fica em observação. Com menos de 3 execuções, todo
   achado é "suspeito", e não se põe em quarentena por ele.
3. **Quarentena** (a lista está em `$CASA/estudio/decisoes/setores.md`, seção `qa`): arquivo, função, motivo, desde quando e o
   card do conserto. Quarentena não é apagar: o teste continua no repositório e a lista não cresce calada.
4. **Bugs abertos**, por severidade e frequência. Três bugs abertos no mesmo sistema abrem um card de causa para o
   setor dono, com os três ligados.
5. **Bug consertado sem teste de regressão:** apontado, com o card. O comentário "Na main" de um card de bug diz o
   arquivo e a função do teste, ou "nenhum" com o motivo.
6. Cada achado vira card. O número de hoje entra na linha das metas do QA (5.7).

## 5.20.1 `revisor`: revisor de código no card de save, rede ou economia

Dono: o QA e Playtest (Dupin), com o modelo e o esforço de `$E delegacao revisor`. Não é trilha do setor: é um portão da
`tarefa` (passo 6.5), aberto pelo worker do card, como o crítico.

1. **Só no card que mexe em save, rede ou economia**; na dúvida, entra. O brief diz a área no VERIFICATION.
2. Um subagente **novo** a cada rodada (`revisor <CHAVE> r<N> (Dupin)`), que recebe só o diff e as regras do
   motor, com o prompt fixo de [revisor.md](../../tarefa/references/revisor.md). Nunca o card, o brief nem quem
   escreveu.
3. Grave ou médio volta para conserto, com um teste que falhava. Sem teto de rodadas; travou, o card vai para
   "Bloqueado".
4. **Piloto em 3 cards.** Cada um fecha com a linha `PILOTO DO REVISOR:` no RESUMO do worker (tokens, achados
   por gravidade, confirmados por teste, refutados). O Gerente a manda à `registro-estudio`, que a comenta no card
   "Piloto do revisor de código", em "Serviços compartilhados". No terceiro, a pergunta vai para "Perguntas para
   você": fica, cresce para todo card que não muda pixel, ou sai.

## 5.21 `registro` e `registro-estudio`: a escrita que o Gerente manda

O Gerente não escreve no Trello nem anota card no painel. Quando uma decisão dele ou do dono
pede escrita (criar o card de uma pergunta respondida, mover, comentar, etiquetar, arquivar, bloquear, anotar),
ele abre uma destas rotinas com o texto exato. Quem escreve, por board (`[escrita]` do organograma):

| Board | Rotina | Setor e dono |
|---|---|---|
| o do estúdio e as notas do painel sem jogo | `registro-estudio` | Engenharia Interna · o dono de `$E delegacao registro-estudio` |
| os dos jogos | `registro` | Produção · Recepção do Trello |

No board do estúdio escreve a Engenharia Interna: setor de jogo não trabalha em tarefa interna.

**O despacho** (descrição `registro-estudio <CASA>-nn: <o que>` ou `registro <JOGO>-nn: <o que>`; o `model` e o `effort` de
`$E delegacao <rotina>`) leva, numerado, cada escrita com tudo o que ela precisa:

- criar: o board, a lista, o título e a descrição inteiros, as etiquetas pelo nome do `trello.toml`. O título vem
  sem a chave (o número ainda não existe): a rotina cria, lê o número no `url` devolvido e renomeia na mesma rodada
  para `<PREFIXO>-nn · <título>` ([trello.md](trello.md#escrever));
- mover, comentar, etiquetar, arquivar: a chave do card, a lista de destino, o texto do comentário, a etiqueta;
- anotar no painel: o comando inteiro (`$E card <CHAVE> --status "<lista>" --bloqueio "<motivo>"`, `$E nota …`).
- gravar o laudo do crítico de um card de jogo: o `$E critico registrar …` inteiro, com o commit, a rodada, os graves, os
  médios e os três nomes (quem julgou, quem fez e quem registra).

**A rotina:**

1. Acha cada card pela chave ([trello.md](trello.md#a-chave-do-card)); card que não está na última leitura:
   leia o board antes. Não acha: não cria outro, diz no relatório.
2. Escreve **só o que veio**, com o texto como veio. Não reescreve, não resume, não acrescenta, não decide lista
   nem etiqueta. Texto que falta ou que não cabe (lista que não existe, etiqueta de outro board): não escreve
   aquele item e diz qual e por quê.
3. Card que mudou de lista: `$E card <CHAVE> --status "<lista>"` (com o `--titulo` do card novo). Pergunta nova em
   "Perguntas para você" segue o formato de [trello.md](trello.md#pergunta-para-ele).
4. **Confere no Trello:** lê de volta cada card escrito (`trelloReadCard` `get`) e confirma lista, título (com a
   chave certa no começo: a do board e o número do `url`), etiquetas e o comentário. O que não bateu se refaz uma vez; na segunda, vai para o relatório.
5. **Assina** toda descrição e todo comentário que escreve, na última linha: `— <funcionário>, <setor> (rotina
   <rotina>)`, com o dono de `$E delegacao <rotina>` (no Trello toda escrita sai com a conta do dono, a única do
   conector: sem a assinatura, quem lê não sabe qual setor escreveu). Mover, etiquetar e arquivar, que não têm
   texto, ganham um comentário de uma linha com o que foi feito e a assinatura.
6. Devolve, uma linha por escrita: a chave, o que foi feito, o endereço do card e "conferido" ou o que faltou.
   Nada de segredo nem dado pessoal no texto.

## 5.22 `operacao-estudio`: o board do estúdio

Dona: Margaret (Engenharia Interna). Qualquer pessoa do setor a roda, e também a `registro-estudio`, com o nome
entre parênteses e o par dela. A Produção opera os boards dos jogos; o do estúdio é operado aqui, a cada 2 horas, ande algum
jogo ou não.

**Por código** (`$E boards --rotina operacao-estudio`): faz a leitura do passo 1 e aponta, no board do estúdio, o mesmo que
nos dos jogos (5.4 e 5.5), o comentário sem assinatura e a etiqueta de setor que não é dono de card da casa. O de "Concluído"
vai ao `feedback` quando os dois rodam juntos. **Pede uma pessoa:** decidir cada achado, e os passos 2 a 6. Sem achado, esta
rotina não se abre: o `--vigiar` registra o turno do passo 7.

1. **Sincroniza** o board do estúdio como a entrada sincroniza um board de jogo (5.3, passos 1 a 3, com a sigla do estúdio,
   `$E config estudio.sigla`), com a mesma falha fechada: só se pula o board que o CLI disse sem mudança. **Ao abrir e ao
   fechar o estúdio**, leitura completa, sem conferir antes. Ao abrir, confere também os itens do estúdio na passagem contra
   o Trello e o git e diz o que é novo desde ela, como a abertura faz com os jogos (5.2).
   **Antes de abrir ou escrever num card**, leia o board e copie dele o endereço do card: nunca escreva um de cabeça.
2. **Ronda** das listas do board do estúdio, da direita para a esquerda, com a tabela da 5.4. Card em "Em produção" sem
   worker vivo nem PRÓXIMO: PRÓXIMO para o Gerente, com a rotina `interno` ou a do setor dono. Indique só os que
   cabem no teto total e no do estúdio: eles e o foco estão em `$CASA/estudio/decisoes.md`. A fila do estúdio
   zerou e era o que segurava os jogos: diga.
3. **Impedimentos** dos cards do estúdio, com os passos da 5.5.
4. **Dono de card do estúdio** só da Engenharia Interna, da Arte, do Conhecimento ou de QA. Card do estúdio com
   etiqueta de outro setor: troca a etiqueta pela do setor certo e avisa em uma linha.
5. Card do estúdio nunca entra em time de jogo nem na barra de progresso de um jogo.
6. Diz ao Gerente o último reinício do painel, como na 5.4.
7. Registra, a cada rodada: `$E turno ronda --resumo "board do estúdio: <o que mudou, ou sem mudança>"`. É o que diz ao
   painel que a operação está viva. Sem mudança, só isso: não escreve mais nada.

## 5.23 As rotinas da Engenharia Interna

A Engenharia Interna tem quem faz card e quatro rotinas de despacho, que qualquer uma dessas pessoas roda com o nome entre
parênteses. Quem opera o board do estúdio (5.22) não pega card. Não são rotinas de gatilho como as de 5.14: são o nome com
que o Gerente abre o worker de um card da casa (`<CASA>-nn`), para o trabalho sair para a dona do pedaço e aparecer na
pessoa certa no painel.

| Rotina | Dona | O pedaço da casa | Arquivos em que costuma mexer |
|---|---|---|---|
| `interno` | Engenheiro da Casa | evolução que atravessa a casa, e o que não cabe nas outras três | `estudio/organograma.toml`, `estudio/estudio.toml`, `REGRAS.md`, as skills, `painel/motor.py` |
| `interno-painel` | Front-end do Painel | a cara do painel: cena, telas, tema e página | `estudio/tema/`, `painel/dashboard/index.html` |
| `interno-integracoes` | Integrações | Trello, ganchos do harness e CLI | `bin/estudio`, `painel/hooks/`, `painel/empresa.py`, `estudio/trello.toml` |
| `interno-testes` | Testes da Casa | o teste que falha antes do conserto, a suíte, o teste instável, as citações | `painel/tests/` |

1. **Escolha pela área do card**, não pelo título: a rotina é a do pedaço em que estão os arquivos do brief. Card que
   mexe em dois pedaços fica na `interno`, ou vira dois cards com "Depende de:".
2. **Abra o subagente** com o `model` e o `effort` de `$E delegacao <rotina>` e a descrição começando pelo nome da
   rotina e a chave (`interno-painel <CHAVE>: ...`). O gancho `$E hook delegacao` recusa o que não bate,
   e também a `mecanico`, a `entrada`, a `consulta` e a `registro` num card do estúdio: ali a leitura é da `consulta-estudio`
   e a escrita, da `registro-estudio`.
3. **Dois workers da casa ao mesmo tempo** só quando não mexem no mesmo trecho de arquivo. Cada um na sua pasta de
   trabalho e na sua branch; cada um traz a main antes do merge e roda de novo os testes do que mudou; merge e push
   passam pela trava `main-<CASA>`.
4. **O brief é o de sempre** (o da seção "Engenharia Interna" da skill): teste que falhava e passou a passar, os testes
   rápidos do que a mudança toca, o painel reiniciado e aberto sem erro, e uma captura quando muda a tela. A suíte
   inteira, só quando ele pede. Quem reinicia diz quem é: `$E painel stop`, depois `$E painel start --dono <CHAVE>`.
   Antes, `$E painel status` mostra o último reinício e o commit dele: se já é o da main, não reinicie de novo. Card do estúdio
   não passa pelo crítico cego.
5. **Peça de arte:** a `interno-painel` integra, não desenha. A peça se pede à Arte, num card do board do estúdio
   aberto como `card-arte <CHAVE>`, e o card do painel espera com `Depende de: <CASA>-nn (Arte)`. O que vai no pedido,
   como a peça volta e o que se confere antes de aceitar: `$CASA/estudio/fluxo.md`, seção "Peça de arte do painel".
6. **A `interno-testes` também é quem o setor chama** antes de um conserto difícil de reproduzir (escreve o teste que
   falha e o entrega a quem conserta) e quando a suíte do painel passa a falhar ou a oscilar.

## 5.24 `consulta` e `consulta-estudio`: a leitura que o Gerente pede

O Gerente não lê card nem status: só delega. Quando o dono pergunta por
cards, jogos, status, impedimentos, relatório ou consumo, ou quando o Gerente precisa conferir uma entrega, ele abre uma
destas rotinas e repassa a resposta. Quem lê, por board (`[leitura]` do organograma):

| O que se lê | Rotina | Setor e dono |
|---|---|---|
| o board do estúdio e o que é da casa: consumo, relatório do dia, pontos de retomada | `consulta-estudio` | Engenharia Interna · o dono de `$E delegacao consulta-estudio` |
| os boards dos jogos | `consulta` | Produção · Recepção do Trello |

Pergunta que pega os dois lados ("como está tudo") sai em dois despachos ao mesmo tempo, um de cada.

**O despacho** (descrição `consulta-estudio: <a pergunta em poucas palavras>` ou `consulta-estudio <CASA>-nn: <o que conferir>`; o
`model` e o `effort` de `$E delegacao <rotina>`) leva a pergunta dele nas palavras dele, ou a entrega a conferir (o
commit, a lista, o arquivo). Mais de uma pergunta de uma vez vai num despacho só.

**A rotina:**

1. Lê o painel: `$E status --json`, `$E jogos`, `$E impedimentos`, `$E relatorio`, `$E retomada`, e o consumo em
   `http://127.0.0.1:8765/api/consumo`.
2. O card que a pergunta nomeia se lê no Trello, não só no painel. Leitura do board com mais de 4 h, ou uma pergunta
   sobre o board inteiro: sincronize antes (5.3 nos jogos, 5.22 no board do estúdio).
3. **Conferência de entrega:** o fato, não a resposta do worker: o commit na main (`git merge-base --is-ancestor`), o
   card na lista, o arquivo. Devolve cada item como "conferido" ou o que falta. Quem fez o card não confere o próprio:
   se o dono da rotina o fez, outra pessoa do setor roda.
   Conferida, só a entrega registrada rende XP (5.25). Quem a conferiu devolve a linha pronta, e o despacho do dia a grava com
   as outras: `$E xp entrega <quem fez> --card <CHAVE> --resultado limpa --por <quem confere> --prova "<o commit e o que olhou>"`.
   O comando recusa o card que não está na main, quem fez e quem coordena o setor de quem fez: a entrega da Engenharia
   Interna não é registrada por Fritz. Voltou porque a casa falhou (a suíte, a máquina, o teste de outro setor):
   `--resultado casa`. Defeito que outra pessoa achou depois da main e antes do primeiro registro: a entrega entra direto
   como `defeito`, e a prova diz quem achou e a que horas (`--resultado defeito --achado-em "AAAA-MM-DD HH:MM"`; o comando
   recusa a hora de antes de a conta entrar no ar). O portão pulado (`--resultado pulado`) pede a mesma hora. O que voltou antes de
   entrar na main é `devolvida`, e só conta se voltou depois de a conta começar: siga os avisos do comando. Quem teve falha na última semana (contada, defeito ou portão pulado) pede
   `--conserta <CARD>` ou `--conserta nao`. Ao registrar uma falha, diga se ela já foi consertada noutro card da mesma pessoa:
   `--consertado-em <CARD>` ou `--consertado-em nao`; a contada que foi consertada no próprio card leva a chave dele. O card
   está na main quando um commit é dele: a chave no começo do assunto, entre parênteses no fim ou na branch do merge.
   Rotina que saiu com falha e abriu card de correção, também uma linha pronta para o despacho do dia:
   `$E xp falha <quem fez> --rotina <rotina> --card <o card de correção> --por <quem viu> --prova "<o erro>"`.
   Defeito pequeno, o que vira linha na lista única e não tem card, não tira a rotina da média: não se registra.
4. **Só lê**, fora o despacho do dia (5.25). Não move, não comenta, não anota, não despacha. O que pede ação vai
   em PRÓXIMO. A leitura avulsa de um card do estúdio (contar, esperar um processo, tirar o erro de um log) também é da
   `consulta-estudio`, nunca da `mecanico`, que é da Produção.
5. Devolve a resposta pronta para o Gerente repassar: em português, só o que foi perguntado, cada card como
   `CHAVE · rótulo` com a lista em que está, os números como saíram, e a hora da leitura. O que não deu para ler é
   dito assim, nunca estimado.

## 5.25 `lideranca`, `rh`, `rh-grau` e `rh-vaga`: quem cuida das pessoas

A conta, o caminho da orientação à saída e o tom estão na carta do RH
(`$CASA/estudio/setores/15-rh.md`): leia-a antes de rodar qualquer uma das quatro. Tudo se grava com o nome de quem decidiu
(`--por`), pelo id ou pelo nome, e o comando recusa o que a regra não permite: a recusa se lê e se segue, não se contorna.

**O despacho do dia: graus e entregas juntos, uma vez por dia.** No fechamento, depois da `lideranca` e antes da `rh-grau`, o
Gerente abre um só `consulta-estudio: graus e entregas do dia (<nome>)`, com as linhas prontas dos coordenadores (os graus) e as de
quem conferiu (5.24). Ele grava primeiro os graus, porque depois da entrega registrada o comando recusa o grau; depois as
entregas e as falhas, cada uma com o `--por` e a prova de quem decidiu ou conferiu, sem mudar uma palavra. Nunca um subagente
por grau ou por entrega. O estúdio fechou sem ele: roda na abertura seguinte.

**`lideranca <setor> (<coordenador>)`**, pelo coordenador do setor. Roda uma vez por dia, no fechamento, só no setor que teve
entrega, que tem card a começar ou que tem alguém a orientar:

1. **Grau** dos cards que vão começar e dos de hoje que nasceram sem ele. Devolve a linha pronta de cada um:
   `$E xp grau <CHAVE> simples|medio|dificil --por <coordenador> --motivo "<por quê>"`.
   Simples é o que se resolve num lugar só; médio atravessa partes da casa ou do jogo; difícil muda a estrutura ou tem
   risco para o que já funciona. Sem grau, o card conta como simples até o RH rever. O card que o próprio coordenador vai
   fazer recebe o grau da Direção (`--por carmilla`): o que a pessoa dá ao próprio card não vale.
2. `$E rh ver <pessoa>` de cada pessoa com entrega nova: as entregas, a situação e se cabe avaliação ruim.
3. **Orientação** para quem teve entrega devolvida ou com defeito, e reconhecimento para quem foi bem, com o card de
   exemplo: `$E rh orientar <pessoa> --por <coordenador> --bem "<fato>" --melhorar "<o que fazer diferente>"`. Ela chega à
   pessoa no próximo trabalho.
4. **Avaliação** a cada 5 entregas novas da pessoa, ou antes se houve portão pulado:
   `$E rh avaliar <pessoa> boa|ruim --por <coordenador> --motivo "<fato>" --bem "…" --melhorar "…"`. Entre duas ruins passa
   um dia inteiro: o comando recusa antes.
5. Devolve, no RESUMO, quem precisa de ajuda e o que vai ser feito. Pessoa sobrecarregada, card mal descrito ou falta de
   ferramenta não é falha dela: vira pedido em PRÓXIMO.

**`rh-grau (Temple)`**, no fechamento e antes do `$E xp semana`:

1. `$E rh ver`: a linha "esperam a revisão do grau". Para cada card, leia o que ele mudou (o `git show --stat` do merge, o
   comentário de fechamento) e compare com o grau: `$E rh grau <CHAVE> <grau> --por <quem> --motivo "<o que o card mudou>"`.
   Confirmar também é registrar. Quem registrou falha da pessoa não baixa o grau de uma entrega dela: o comando recusa e diz
   quem pode, e a revisão vai em PRÓXIMO para a rotina `rh`, com essa pessoa.
   Card com mais de um dono: a prova de cada entrega diz o que a pessoa fez. Quem responde pelo card, ou o dividiu inteiro, leva o grau do
   card; quem fez só uma peça (uma figura, um documento, um teste) leva o dela, dado depois do grau do card e nunca acima dele:
   `$E rh grau <CHAVE> <grau> --de <pessoa> --por <quem> --motivo "<o que a peça é>"`. A peça não sobe quando o card
   sobe: reveja também a dela. Quem registrou falha da pessoa não a marca como peça, e quem fez parte do card não dá nem desfaz grau
   nele. A entrega registrada antes desta regra segue com o grau do card, e o comando diz isso.
2. Card que entrou na main hoje sem entrega registrada (`$E relatorio --json` contra `$E rh ver`): PRÓXIMO para o Gerente,
   com quem fez e quem deve conferir (5.24). A `rh-grau` não registra a entrega que não conferiu. Card com mais de um autor:
   quem confere devolve uma linha para cada pessoa que entregou parte do card, e diz na prova o que ela fez. A parte que
   ficou sem registro também vai em PRÓXIMO.

**`rh (Fairfax)`**, só quando o `$E rh ver` mostra duas avaliações ruins valendo, uma saída possível ou um registro
contestado, ou quando a `rh-grau` manda uma revisão de grau recusada.
A decisão é da Fairfax. Quem registrou falha da pessoa não decide o aviso nem a saída dela, nem desfaz nada que a deixe
pior (o comando recusa e diz quem pode): com duas avaliações ruins ou saída possível, `$E rh ver <pessoa>` diz quem pode
decidir. Só se a Fairfax não pode, porque registrou falha da pessoa ou está fora da casa, a rotina se abre com quem pode,
`rh: … (Temple)` ou `rh: … (Poole)`. Se só pode a Direção, que também decide sobre gente do RH, os passos rodam na `lideranca`
dela, `lideranca: … (Carmilla)`:

1. Leia as provas uma a uma. Peça em PRÓXIMO que alguém de fora do setor da pessoa e de fora do RH as confira, que não deu
   avaliação ruim nem registrou falha dela (o comando recusa), e só então
   `$E rh avisar <pessoa> --por <quem decide> --conferiu <quem conferiu> --motivo "<fatos>"` ou, na etapa final,
   `$E rh sair` com os mesmos campos (`--interino <colega>` quando sai quem coordena).
2. Prova que não se sustenta: `$E rh desfazer <registro> --por <quem> --motivo "<por quê>"`.
3. Toda decisão vai no RESUMO, com o número do registro: o dono a vê no relatório e pode mandar desfazer.

**`rh-vaga (Poole)`**, quando o `$E rh ver` mostra uma vaga aberta:

1. Escolha o id e o nome, que ninguém usou (o comando confere): o nome é um primeiro nome comum no Brasil, que combine com a
   figura e não se pareça com o de outro nem com uma chave. Escreva a orientação da vaga: o que
   derrubou a pessoa anterior e como evitar, sem citar o nome dela.
2. Peça a figura à Arte por card (`$CASA/estudio/fluxo.md`, seção "Peça de arte do painel"): o `<id>.png` parado e a folha de
   quadros. Até ela chegar, o trabalho da vaga é do coordenador ou do interino.
3. Com a figura no tema: `$E rh contratar <quem saiu> --id <id> --nome "<nome>" --por <quem> --orientacao "<texto>"`.

## 5.27 `limpeza`: a ronda do que ninguém usa mais

Dono: Ronda de Limpeza (Limpeza). A conferência é da Coordenação da Limpeza, pela mesma rotina: quem fez a lista não a aprova. Uma
vez por dia com o estúdio aberto, e antes se o disco livre cai abaixo de `disco_livre_gb` (`[limpeza]` do `estudio.toml`; o padrão,
20 GB, é o que nove pastas de trabalho de um jogo de 2 GB ocupam). Com o disco baixo, a lista de que nada foi apagado ainda espera o dono: outra só
depois de 12 horas. **O `$E boards --feito` do aviso vale por esta vez:** sem lista nova em 4 horas, ele volta.

1. **Lista:** `$E limpeza listar --por <nome>`, em segundo plano. Só lê. Sai por grupo (G1, G2…), em três baldes: "pode apagar", "só com a palavra
   do dono" e "fica". A lista inteira, com caminho, tamanho, data e motivo de cada item, fica em `<dados>/limpeza/`.
   **Sem a chave do Trello**, leia antes os boards pelo conector e grave um `<CHAVE>.json` por board numa pasta sua:
   `{"cards": [{"card": "<CHAVE>", "lista": "…", "textos": ["descrição", "comentários"]}]}`; passe-a em `--cards`. Vale por 4 horas. Board
   que falta: nada fica em "pode apagar".
   O que tem imagem nunca fica em "pode apagar": o programa não distingue a captura de teste do original pago. Item com nome de senha ou
   chave fica inteiro em "fica", com esse motivo e o tamanho, e ninguém o abre; só não conta a cópia de um documento do git da casa.
   **O que só a própria limpeza cita** (o card que fez o comando, os arquivos com a chave dele, o texto que diz "lista da limpeza") não
   está em uso por isso: vai para "só com a palavra do dono". Ninguém marca nada: o comando acha o card pelos commits dele.
   **Rascunho sem a chave do card no nome fica**, mesmo parado: não se sabe de qual trabalho é, e o card dele pode estar aberto.
2. **Conferência:** a Coordenação abre a lista e olha uma amostra de cada grupo dos dois primeiros baldes, os maiores primeiro. Registra com
   `$E limpeza conferir <lista> --por <nome>`, com um `--menos CAMINHO` para cada item que não deve sair: ele não sai com esta
   lista, só se o dono o citar com `--item`, e nas próximas está em "fica" enquanto não mudar. Não é preciso tirá-lo de novo. Sem a conferência, `apagar` recusa tudo, também o item citado com `--item`. O erro da regra é card da casa ou linha na lista.
   O que se achou fora do comando e espera o dono entra com `$E limpeza esperar CAMINHO... --por <nome> --motivo "…"`.
3. **A regra aprovada:** com `regra_aprovada` escrita, `$E limpeza apagar <lista> --sozinha --por <nome>` tira só o balde "pode
   apagar". Vazia, a ronda não apaga nada. Quem a escreve é o dono, ou alguém com as palavras dele e a data.
4. **O resto é dele:** o grupo, o que é, quanto ocupa e o que se perde vão em "PRECISA DO DONO", numa página com cada item: o nome fácil à
   vista e o caminho inteiro no `data-caminho="…"` do mesmo elemento (ou à vista). O item escondido ou sem texto não conta. A página não usa script,
   folha de estilo de fora nem truque de cor, posição ou tamanho que esconda item: o `mostrar` não vê isso. **Antes de ela ir a ele**, registre-a:
   `$E limpeza mostrar <lista> --pagina <arquivo> --por <nome>`. Ele diz, por grupo, quantos dos itens a página mostra: confira com o que ela
   promete. O arquivo fica onde está, sem mudança, até o `apagar`: ele recusa se a página sumiu ou mudou, então ela não mora na pasta temporária. **Só o que a página mostra sai com aquele sim**, nem citado por grupo ou por item sai o resto. Mudou a página, registre de novo e
   peça outro sim: vale a última registrada até a hora da resposta. Com o sim:
   `$E limpeza apagar <lista> --palavra "<as palavras dele>" --hora "AAAA-MM-DD HH:MM" --por <nome>`, com um `--grupo` ou `--item` para cada um
   que ele citou; sem nenhum, sai o balde "pode apagar" daquela lista. A hora é a da resposta dele, depois da lista. O item que ele poupou vai em `--menos`. **O sim vale só para a lista que ele viu.**
5. O comando confere tudo de novo e recusa o que mudou, passou a ser citado, foi aberto ou voltou a um card aberto. Do que está aberto ele diz
   quem segura: o nome do programa e o número do processo, nunca a linha do comando, que pode ter senha. Se é um comando nosso que só cita o caminho, espere-o acabar e rode de novo. **O que está em
   "fica" nunca sai, nem com um motivo escrito:** se a citação que o segura é velha, corrija a citação, e ele muda de grupo na lista
   seguinte. **Item recusado não se apaga à mão:** entra na próxima lista. Worktree sai pelo git, sem `--force`, e a branch fica.
6. Devolve em até cinco linhas: o que saiu, quanto liberou, o que foi recusado, a idade do mais velho que pode sair e o que espera o dono.

Onde o sistema não diz que arquivos estão abertos, o `apagar` recusa tudo: é sempre assim no Windows, e no macOS sem o `lsof`.
O que protege cada item, e por quê, está no começo de `painel/limpeza.py`.

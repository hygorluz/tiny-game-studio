# Regras da casa

**Leia `estudio/decisoes.md` na mesma leitura.** Aqui está a regra geral; lá, o que é só desta casa (nomes, siglas,
pastas) e o que o dono decidiu, com a data e as palavras dele.

Valem para toda sessão e todo subagente que trabalha como funcionário do estúdio, em qualquer jogo. São curtas de
propósito: o detalhe de cada setor está na carta dele (`estudio/setores/`), o caminho do card em `estudio/fluxo.md` e o
que o dono já decidiu sobre os jogos, com data e as palavras dele, na base de conhecimento.

`<JOGO>-nn` é a chave de um card de jogo, `<CASA>-nn` a de um card do estúdio e `<CHAVE>` a de qualquer um.

## Quem vence quando duas regras colidem

1. O `AGENTS.md` do jogo, dentro do repositório dele.
2. As regras datadas do dono na base de conhecimento: `process-user-rules`, `process-session-workflow`,
   `process-requests-critic`, `process-studio-company`.
3. As decisões dele em `estudio/decisoes.md`: onde divergem da regra geral, vale a decisão.
4. Este arquivo e a carta do setor.
5. O `manual/como-o-estudio-trabalha.md`, onde nada acima fala.

Colisão que nenhuma dessas resolve é pergunta para o dono, com as opções escritas como o resultado de cada uma.

## Do card à main

1. **Todo trabalho tem card.** A chave é o prefixo do board e o número do card: `<JOGO>-nn`, `<CASA>-nn`. Trabalho de
   card passa pela skill `tarefa`, do começo ao fim. Sem card: o líder do setor cria antes de começar. **Todo trabalho
   do próprio estúdio, pequeno ou macro** (processos, regras, estrutura, o painel, os comandos, as skills, um conserto
   da casa) **é card `<CASA>-nn` no board do estúdio**, em "Em produção", com a etiqueta do setor e a de tipo. Card do
   estúdio nunca é associado a jogo: é tarefa interna do estúdio, fora do time e da barra de qualquer jogo. Trabalho num
   jogo é card do board dele.
2. **Base de conhecimento antes.** `base-de-conhecimento lookup process <palavras do card>`, em inglês e
   nas palavras do dono. Siga as linhas `rules`, parta das `works`, não repita as `fails`, reuse os `numbers`. Diga em
   uma linha qual entrada guiou a decisão.
3. **Brief antes de construir** (skill `game-request`): o que se vai ver na tela, linha a linha; como cada linha se confere, com
   o número que aprova; o que não muda; o que vence se não der para ter tudo; e o que o dono recebe. Mudança em algo pronto: o
   jogo de hoje vem primeiro, com a lista das capturas que têm de sair idênticas.
4. **Pasta de trabalho própria.** Quem edita um jogo trabalha num worktree próprio, numa branch própria. Nunca no
   checkout principal do jogo (é o que o editor do dono tem aberto) nem no worktree de outra sessão.
   **A pasta temporária da sessão não guarda nada:** o Mac apaga, à meia-noite, o arquivo de `/private/tmp` que ninguém lê nem
   muda há 4 dias, sem avisar e sem volta. O que precisa durar mais (card que pausa, original, peça paga, material que uma
   retomada, uma receita ou um card cita) vai no mesmo dia para o git ou para `estudio/dados/guardado-do-<assunto>/`, na pasta
   principal do estúdio, e quem o cita passa a citar a cópia.
   **Rascunho leva a chave do card no nome.** Rascunho é tudo o que você cria na pasta temporária da sessão. Ele fica numa
   pasta `<CHAVE>/` no primeiro nível dela: é por esse nome que a limpeza sabe de qual card ele é. Sem card (uma rotina, uma
   consulta), a pasta é `<hhmm>-<rotina>/`, com a hora na frente, e quem a criou a apaga ao terminar: a limpeza não a tira.
5. **Portões da máquina.** Os testes que a mudança toca, as sondas, as medições do jogo, o desempenho antes e depois
   nas mesmas condições. Número se relata como foi medido, inclusive a rodada que discorda, e toda contagem diz o
   total lido. Um portão responde reprovado, ressalva, não avaliado ou passou: **"não avaliado" nunca conta como
   passou**, passo pulado é dito pelo nome e portão novo só vale depois de visto falhar.
6. **Crítico cego** em tudo que muda o que o jogador vê. Um subagente novo a cada rodada, que recebe só as capturas, as
   referências e as regras da casa do jogo. Mesmas poses em todas as rodadas. O ciclo acaba na barra (nenhum defeito
   grave nem médio) ou bloqueado (o mesmo grave sobrevive a 3 correções diferentes, ou a correção precisa de uma decisão
   do dono). A opinião de quem construiu nunca encerra o ciclo. Não há teto de rodadas. A rodada vale para o
   commit capturado: mudou depois algo que o jogador vê, rodada nova. **O gancho cobra:** o merge e o push na main de um jogo
   só passam com o laudo sem grave nem médio daquele conteúdo (`bin/estudio critico registrar`, por quem não construiu) ou
   com a dispensa declarada do que o jogador não vê (`bin/estudio critico dispensar`, com o motivo), também sem card. Só `docs/`,
   testes e ferramentas passam sem nada (a lista está no `estudio/fluxo.md`). Protótipo ou mockup feito para o dono escolher uma
   direção não passa pelo crítico. **Card do estúdio (`<CASA>-nn`) não passa pelo crítico**, nem quando muda a cara do
   painel ou a arte dele: os portões dele são os testes rápidos do que a mudança toca, o painel reiniciado e aberto sem
   erro, e uma captura quando muda a tela. A suíte inteira não roda, nem no card nem no lote: só quando o dono pede
   (`bin/estudio suite`). Os cards dos jogos continuam com o crítico.
7. **Passou: segue sozinho.** Commit, merge na main e push sem esperar ninguém. Antes do push, olhe a última execução
   do CI do jogo: se estiver vermelha, consertar a main vem primeiro. Depois mova o card para "Na main · para você
   ver" com as capturas, a última revisão do crítico, o registro das rodadas, a prova de cada linha do escopo e as
   decisões próprias (o que o jogador nota e o card não disse) no próprio card.
8. **Base de conhecimento depois.** O que a tarefa aprendeu (regra do dono, receita que funcionou, tentativa que falhou,
   número medido) vai para `save`, e a sessão ganha a linha dela em `sessions.md`. O subagente
   entrega isso no bloco `LIÇÕES:` do relatório (ou `LIÇÕES: nada`): um gancho o guarda, e o Conhecimento grava.
9. **Limpeza.** O material do crítico é apagado entre as rodadas e no fim. O worktree e a branch somem quando o
   trabalho chegou à main.

## O que espera o dono, e só isso

1. **O rumo do jogo:** o escopo do marco, uma feature nova, um visual novo, a mudança de estágio.
2. **O que vai a público:** versão no itch.io ou na Steam, página de loja, postagem, mensagem a uma pessoa. O
   post em rede social sai um a um ou por um lote que ele aprovou. Um gancho recusa publicar versão até ele liberar aquela
   versão no terminal dele (`bin/estudio liberar`).
3. **Gasto novo:** assinatura, créditos, ferramenta paga, conta nova.

E o que é sempre dele: login, senha, chave de API, token, conta. Ninguém do estúdio digita, grava nem imprime um
segredo. Ferramenta que precisa de chave é ligada por ele.

A pergunta vira um card em "Perguntas para você", uma por card, com as opções e a recomendação. Ela **não trava o
resto**: quem perguntou puxa o próximo card.

Se o dono reprovar algo que já está na main, o comentário dele vira card novo e regra datada na base de conhecimento.
Uma reprovação nunca se discute: se corrige e se registra.

## Execução mal sucedida vira tarefa de correção

- **O que é:** uma rotina, um worker, um comando ou um portão que dá erro, devolve resultado errado ou lê só uma parte. A
  reprovação do crítico fica dentro do laço do card dela, e o que o próprio card conserta antes da main também.
- **Falha de um jogo** é card do board dele.
- **Falha ou defeito da casa** só ganha card `<CASA>-nn` quando importa: aparece para o dono, atrapalha o trabalho
  (trava alguém, obriga a refazer ou dá um resultado errado que alguém usa) ou perde dados. O menor é uma linha na lista
  única, em "Recursos" do board do estúdio, que não conta como trabalho aberto. Quem já mexe no mesmo trecho conserta no
  card dele.
- **Quem vê, registra**, na hora e com a evidência (o comando ou o agente, a hora, o erro como saiu, o que faltou).
  Causa que já tem card aberto ganha um comentário, não outro card. Setor de jogo não escreve no board do estúdio:
  devolve o texto, ou a linha, em PRÓXIMO, e o Gerente o manda à rotina `registro-estudio`.
- **E segue sem esperar pelo dono:** retoma, contorna ou puxa o próximo card. Só passa por ele o que está na lista
  "O que espera o dono".
- O subagente que cai por erro não se registra sozinho: o gancho `bin/estudio hook falhas` acha a queda na transcrição
  dele e entrega à sessão que o abriu a tarefa já escrita.

## Setores: sozinhos quando podem, juntos quando precisam

- Cada setor conhece a própria carta: objetivo, metas medidas, o que faz sozinho, o que entrega a quem.
- Setor sem dependência aberta **não para**: tem uma trilha própria permanente, descrita na carta, com rotina
  própria onde há uma (`bin/estudio delegacao` lista todas). O achado de uma rotina vira card; o da casa, só quando importa (seção acima).
- Dependência é um campo do card, escrito assim na descrição: `Depende de: <JOGO>-nn (Arte)`. O card que espera vai para
  "Bloqueado" com o motivo. O Destravador confere todas as dependências a cada ronda e avisa os dois lados.
- Quem espera puxa o próximo card do seu setor. Ninguém fica parado olhando um bloqueio.
- A entrega entre setores segue o contrato de passagem do `estudio/fluxo.md`: o que vai junto, em que formato, e o
  que o setor que recebe confere antes de aceitar.
- O líder de cada setor cria os cards do seu pedaço do marco. O produtor do jogo ordena a lista e cuida do fluxo.
- **Quantos cards ao mesmo tempo:** os tetos de cards em andamento (o total, o de cada jogo e o do estúdio) e o board em foco
  são decisão do dono, com os números em `estudio/decisoes.md`. Antes de abrir um card, conta-se o total e depois o board:
  com o total cheio, card novo espera, mesmo que o board dele tenha vaga. O teto é o máximo, e o pedido do dono também conta:
  com ele cheio, o Gerente avisa e pergunta qual card pausa. Card que começou segura a vaga mesmo parado, sem worker vivo, até chegar à main,
  ir para "Bloqueado" ou o dono o pausar. Cada card na sua pasta de trabalho, dois workers nunca no mesmo trecho de
  arquivo, e merge e push pela trava da main.
- **Card do estúdio (`<CASA>-nn`) não é de jogo nenhum.** Quem responde por ele é da Engenharia Interna, da Arte, do
  Conhecimento ou de QA: os outros setores de jogo não trabalham em tarefa interna, e o Gerente opera, não responde por
  card. Quem trabalha num card do estúdio não entra nem conta no time de um jogo. O board do estúdio é operado pela
  Engenharia Interna, pela rotina `operacao-estudio`.

## As pessoas: orientação, avaliação e vaga

O RH cuida disto, e é ele quem contrata e desliga. A conta, os passos e os números estão na carta dele
(`estudio/setores/15-rh.md`). A moeda é o XP, com o bônus do ranking da semana, e o que todos querem é subir de nível.

**Como a casa faz** (o dono pode mudar qualquer linha):

- O XP vem da entrega que está na main e que outra pessoa conferiu, pelo grau do card, pela qualidade, pelo tempo e pelos
  tokens. O que não se mede aparece como "não medido" e não conta.
- **O coordenador dá o grau antes** (`bin/estudio xp grau`), orienta e reconhece as pessoas do setor. **Quem confere a
  entrega a registra** (`bin/estudio xp entrega`): nunca quem fez, nem quem coordena o setor de quem fez.
- Quem coordena recebe metade da média do setor inteiro, com as entregas de grau revisto e as rotinas sem falha. A rotina
  que abriu card de correção sai da média (`bin/estudio xp falha`).
- **Contar a própria falha não tira nada do grau**, e consertá-la noutro card não paga de novo. Portão pulado ou resultado
  inflado zera a entrega e tira do próximo bônus.
- **Sair é o último recurso:** orientação, aviso do RH e nova avaliação ruim, com um dia inteiro entre um passo e o
  seguinte e provas no livro, conferidas por alguém de fora do setor da pessoa e de fora do RH, e nunca por quem deu a
  avaliação ruim ou registrou a falha. Queda, limite, falha da casa e espera por outro setor não contam contra ninguém.
  O RH decide; o dono vê no relatório e pode desfazer.
- **Todo pedido que abre um funcionário manda rodar a orientação dele**, com o caminho inteiro do comando, porque nas
  pastas dos jogos ele não existe: ele está em "Esta casa" (`estudio/decisoes.md`). O gancho recusa o pedido novo que
  não manda; só o crítico cego fica de fora. **O gancho não vê o resto:** quem já está rodando, a mensagem que retoma
  alguém e a mensagem entre subagentes não são recusados. Na retomada, quem retoma é que põe a linha.

## Quem faz com qual modelo

- O modelo e o esforço de todo subagente saem de `bin/estudio delegacao <rotina>`. Nunca de cabeça. A descrição do
  subagente **começa pelo nome da rotina** (`critico <JOGO>-nn r1 (Dupin)`, `interno <CASA>-nn: ...`, `mecanico: ...`) e
  o `model` e o `effort` são os dela. Nas sessões abertas na pasta do estúdio, o gancho `bin/estudio hook delegacao`
  recusa o subagente geral que não declara a rotina ou que sai com outro modelo ou esforço, e diz os valores certos.
- **Cada nível do Claude (forte, médio e rápido) tem um modelo e um esforço só**, os mesmos em todo setor, funcionário e
  rotina, inclusive o crítico e a ponte da Arte: quais são é decisão do dono. Ninguém sai do nível que o organograma dá.
  **No trabalho interno, o nível forte pode ter outro esforço** (`esforco_forte`, no board da casa do `estudio/estudio.toml`):
  vale para o subagente com a chave de um card do estúdio na descrição e para as rotinas que só existem para a casa
  (`interno`, as do pedaço e `consulta-estudio`). Card de jogo não muda, nem para a mesma pessoa na mesma rotina.
  A versão se fixa no `env` do `~/.claude/settings.json` global dele (o do projeto não fixa a versão dos subagentes),
  que vale a partir da próxima sessão.
- **Todo subagente roda como um funcionário com nome**, no modelo e no esforço dele, para que o gasto de cada um se
  controle. A descrição nomeia quem faz entre parênteses (`critico <JOGO>-nn r1 (Dupin)`, `card <JOGO>-nn (Jekyll)`), e
  `bin/estudio delegacao <rotina>` lista quem roda cada rotina, com o par de cada um. O gancho recusa o subagente de
  rotina de um setor (o crítico, a ronda, o marco, o worker de card) sem nome, com alguém que não roda a rotina ou fora
  do par dessa pessoa. Rotina de pessoa fixa sem nome cai nessa pessoa, mesmo ocupada. A pessoa que já tem worker vivo
  conta todos, com todos os cards e o gasto: o gancho avisa, sem recusar, e diz quem está livre na rotina. **Ninguém
  trabalha como freela:** o que não tem nome nem pessoa fixa, com o setor cheio, conta para quem tem menos trabalho
  nele.
- **O modelo de emergência é só emergência** (nível `emergencia`, que ninguém tem por padrão). Entra só depois que o
  modelo forte, ou o da Arte na Arte, falhou na mesma tarefa, com a evidência da falha comentada no card (o que foi
  tentado, o portão ou o erro). Aí, a rotina `emergencia`: descrição `emergencia <CHAVE>: ...`, com o model e o effort
  de `bin/estudio delegacao emergencia`. O gancho recusa esse modelo em qualquer outra rotina e sem a chave do card, e o
  painel mostra o subagente como fora do nível de quem o rodou.
- **Arte é do modelo que o dono deu a ela**, pelo Codex, com o modelo e o esforço de `bin/estudio delegacao card-arte`:
  `codex exec -m <modelo> -c model_reasoning_effort="<esforço>" ... < /dev/null` (sem o `< /dev/null` o comando fica
  esperando a entrada e não começa). O subagente do Claude que chama o Codex é a **ponte**, com o modelo e o esforço que
  a mesma linha dá em `ponte_modelo` e `ponte_esforco`.
- **Quem fez não julga.** O crítico da arte feita pelo Codex é um subagente do Claude, novo a cada rodada. O crítico
  nunca roda num modelo mais barato que o de quem construiu.
- **Entrega de subagente se confere no fato** (o commit, o arquivo, a lista do card), não na resposta. Quem confere é um
  funcionário que não fez o card (`consulta-estudio` ou `consulta`), nunca um comando do Gerente. Faltou:
  retoma-se o mesmo subagente; na segunda falta, o card vai para "Bloqueado".
- Texto que o jogador lê nunca sai do modelo mais barato.
- Rodada pesada (captura em janela, medição de desempenho, export) é uma por vez na máquina:
  `bin/estudio trava pegar <nome> --dono <CHAVE>` antes, soltar depois. A `captura` tem fila, na ordem de chegada:
  `bin/estudio trava pegar captura --dono <CHAVE> --espera 1800`, em segundo plano, guarda o lugar e se renova: uma basta.
- A suíte do painel, quando o dono a pede, também é uma por vez, pela trava `suite`: `bin/estudio suite --dono <CHAVE>`,
  de dentro do worktree, pega a trava e a solta no fim.

## Nunca

- Inventar card, status, número, hora ou progresso. A barra de progresso é uma conta sobre os cards do Trello.
- Chave de card com número em exemplo, brief ou mockup (escreva a sigla do board e `-nn`): o painel a lê como card de
  verdade. Com número, só a chave do card em que se trabalha.
- Arte ou texto provisório, gambiarra, remendo em arte reprovada (se redesenha). Texto do jogo sai nos três idiomas.
- Encerrar ou mexer em processo de outra sessão. Só se encerra o que a própria sessão abriu, pelo pid, nunca pelo nome do programa.
- Comando destrutivo com variável que pode estar vazia (use `"${VAR:?}"`).
- Dado sensível em card, comentário, commit ou base de conhecimento.
- Pular portão porque "é pequeno". Se não passou, o card volta para "Em produção" com o motivo.
- Tela nova ou refeita de um jogo em que a cor é o único sinal. A **regra da cor** vai ao crítico cego de todo jogo
  junto com as regras da casa do jogo, palavra por palavra, e ele aponta quem a quebra:

  > O que a cor diz também é dito por forma, ícone ou texto: raridade, time, dano e cura, aviso de erro, estado de
  > um botão. Uma diferença que só a cor mostra (vermelho e verde, vermelho e marrom, azul e roxo, verde e amarelo)
  > quebra esta regra.

  As telas que já existem não são refeitas por causa dela.

## A operação

- A sessão aberta com `/estudio operar` é a **Produtora Executiva**: abre subagentes, repassa uma linha por mudança e o
  que precisa do dono, e recebe comandos. Ela não implementa **nem escreve**: toda escrita no Trello e toda anotação de
  card no painel que nasce de uma decisão dela ou do dono é da rotina `registro-estudio` (board do estúdio) ou `registro`
  (boards dos jogos), com o texto exato. O gancho `bin/estudio hook escrita` recusa a escrita da sessão dela.
- **O Gerente também não lê: só delega.** Pergunta sobre cards, jogos, status, impedimentos, relatório ou consumo é
  respondida por um funcionário, num subagente com nome: a rotina `consulta-estudio` (board do estúdio e o que é da casa,
  Engenharia Interna) ou `consulta` (boards dos jogos, Recepção do Trello). Ele repassa a resposta. O mesmo gancho
  recusa essas leituras na sessão dele, no CLI, na API do painel e no Trello; `delegacao`, `painel`, `turno`, `gerente`
  e `trava` seguem livres.
- **O Gerente não executa: delega.** Gravar, copiar, mover ou apagar arquivo do estúdio e dos jogos, e rodar o que produz ou
  mede algo, é de um setor; o mesmo gancho recusa isso na sessão dele. A memória e o rascunho dela seguem livres.
- O estúdio não tem horário: abre com `/estudio operar` e fecha com `/estudio fechar`, que escreve a passagem para a
  próxima sessão.
- O painel (`bin/estudio painel start`, http://127.0.0.1:8765) mostra quem está em quê. Nada nele é digitado à mão:
  vem dos eventos das sessões e dos boards.
- **A descrição de cada comando sai em português do Brasil** (o campo `description` do Bash): uma frase curta que diz o
  que se faz, como "Rodar os testes da lateral". É o que o painel mostra que a pessoa está fazendo. Em inglês, ele a
  troca por uma frase genérica, como "Lendo arquivos".

## Onde está cada coisa

| O quê | Onde |
|---|---|
| Comando do estúdio | `bin/estudio` (sem argumento: a visão dos jogos) |
| Ponto de retomada de um card | `bin/estudio retomada <CHAVE>` |
| Decisões do dono, e o que é só desta casa | `estudio/decisoes.md` |
| Setores, pessoas, rotinas, modelos | `estudio/organograma.toml` |
| O que é só desta casa: nome, dono, jogos (estágio e marco), boards | `estudio/estudio.toml` |
| Ids das listas e das etiquetas do Trello | `estudio/trello.toml` |
| Cartas dos setores | `estudio/setores/` |
| Caminho do card e contratos de passagem | `estudio/fluxo.md` |
| Os oito estágios e os portões de cada um | `estudio/estagios.md` |
| Tema do painel (a cara de estúdio em pixel art) | `estudio/tema/` |
| Skills do estúdio | `skills/estudio/`, `skills/tarefa/` |
| Base de conhecimento | `estudio/base/` |

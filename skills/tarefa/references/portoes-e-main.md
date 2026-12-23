# Portões de máquina e o caminho até a main

Cada passo tem uma checagem que se responde com sim, não ou um número. O `AGENTS.md` do jogo vence este roteiro
dentro do repositório dele: se ele dá o comando, use o dele.

> **Versão no ar não é deste roteiro.** itch.io, Steam, página de loja e post em rede social só com a palavra dele. Daqui sai uma
> build testável da main, não uma publicação.

## Portões de máquina (antes do crítico)

| Portão | Passa quando |
|---|---|
| Testes que a mudança toca | todos verdes; teste novo falhava antes da mudança e passa depois |
| Suíte do jogo | o mesmo resultado do commit base, ou melhor; falha antiga não se esconde: prove que já falhava na base |
| Sondas e capturas funcionais | cada linha do escopo que é comportamento tem a sua prova |
| Medições do jogo | as ferramentas que o `AGENTS.md` do jogo lista dão o número que passa |
| Regressão visual | as poses fora da mudança saem idênticas às do commit base (diferença de pixels zero); o que diferir tem a causa achada e dita |
| Desempenho | base e mudança medidas em seguida, na mesma máquina e pela mesma rota gravada; a diferença cabe no que duas medições da base variam entre si; relate média, p95 ou p99, máximo e n |
| Línguas | todo texto novo existe em en, pt-BR e es, e cabe na menor janela do alvo |

- Rodada pesada (jogo aberto, captura, playtest, export) é uma por vez na máquina: trava `captura`, com fila
 . `bin/estudio trava pegar captura --dono <CHAVE> --espera 1800`, em segundo plano, espera a vez num
  processo só; só capture depois do `ok:`. A espera se renova sozinha a cada vez que a fila anda e só desiste depois de
  1800 s com ela parada: uma por card basta. Sem `--espera` é uma tentativa: ocupada, a resposta diz quantos
  estão na frente, e o lugar vale 30 s sem nova tentativa. Solte assim que terminar.
- **Captura do painel**: `bin/estudio captura <trabalhos.json> <pasta>`, que aguenta a máquina carregada e só
  aceita a foto que saiu igual duas vezes. Saída 1 é foto reprovada: não a ponha no card. Antes e depois, pixel a
  pixel: `bin/estudio captura comparar <antes> <agora>`. O uso está em `estudio/tema/LEIA-ME.md`.
- **Card do estúdio não roda a suíte inteira**, nem no card nem no lote. Rode só os arquivos de teste que a mudança toca, sem trava
  (`... -I -m unittest discover -s painel/tests -p 'test_<arquivo>.py'`); de um arquivo demorado, só as classes dela.
- **Quando ele pede a suíte do painel**, ela é uma por vez na máquina, pela trava `suite`:
  `bin/estudio suite --dono <CHAVE>`, de dentro do seu worktree e em segundo plano. O comando pega a trava (ocupada,
  tenta de novo a cada 2 s e, depois de 3600 s sem a fila andar, desiste dizendo quem a tem), roda as duas suítes do
  `AGENTS.md`, renova a trava a cada 60 s enquanto roda e a solta no fim, também quando a suíte falha ou o processo é
  parado. Sem renovação a trava vence em 600 s: a de um worker que morreu não segura a suíte. A última linha diz o tempo
  de cada suíte e a carga no começo e no fim; o código de saída é o da suíte.
  - Quem espera entra na fila da trava: quem pediu primeiro pega primeiro, e quem solta e pede de novo vai para o
    fim. O card que o dono marcou como prioridade passa à frente com `--prioridade 1`, só quando o Gerente manda.
  - Não pegue `bin/estudio trava pegar suite` à mão para rodar a suíte: o comando pega, renova e solta. Quem pega
    à mão entra na mesma fila e espera a vez; e aí não há renovação, então o ttl tem de cobrir a rodada inteira.
  - Teste de tempo que falha sob carga: rode-o sozinho e relate os dois resultados. Nunca o tire da conta calado. O
    conserto é medir o que o programa faz (a CPU dele, as chamadas que esperam), não o relógio.
- Relate os números como medidos, inclusive a rodada que discorda. Nunca descarte um ponto fora da curva calado.
- **O verificador também erra.** Antes de concluir "falhou", confira por outro caminho.
- Receitas e armadilhas: `testing-headless-probes`, `tooling-playtest-bot-measurement`, `perf-*` na base.

## O que um portão responde

Quatro respostas, nesta ordem de gravidade: **reprovado**, **ressalva**, **não avaliado**, **passou**.

- **Não avaliado** é quando o portão não rodou, não havia o que ler, o comando achou zero testes ou ninguém
  jogou. Nunca conta como passou: diga qual portão e por quê. Saída 0 sobre zero testes é "não avaliado".
- **Ressalva** só segue adiante com o risco aceito por decisão datada dele. Sem ela, é reprovado.
- Toda contagem leva o total lido: "43 de 43", "0 achados em 212 arquivos". Um zero sem denominador não diz nada.
- Passo pulado é dito pelo nome, com o motivo. Rodada rápida (um subconjunto) leva esse rótulo.
- Portão novo (um teste, uma sonda, uma medição) só vale depois de visto falhar.

Antes de escrever "passou", cinco perguntas contra a própria conclusão. Pelo menos duas se respondem com
ferramenta, não de memória:

1. O portão rodou mesmo? Quantos testes, quantas poses, quantos arquivos?
2. Rodou no commit que vai entrar na main?
3. O que eu não rodei, e por quê?
4. O que mudou fora da área do card?
5. O que faria isto falhar e eu não testei?

## Integrar na main

Só com os portões passados e a última rodada do crítico sem grave nem médio.

| Checagem | Como |
|---|---|
| O jogo tem git? | sem git, não há merge: a mudança já está na pasta do jogo; siga o `AGENTS.md` dele e pule para "Depois" |
| A branch é só deste card? | `git log --oneline main..HEAD`: só commits seus |
| Nada do crítico no commit | `git status --short`: nenhuma captura, recorte ou script do laço |
| Outro worker está na main agora? | `bin/estudio trava pegar main-<PREFIXO> --dono <CHAVE>`; ocupada, espere e tente de novo |
| O CI do jogo está verde? (card de jogo) | `bin/estudio ci <PREFIXO>`: passou, siga; reprovado, consertar a main vem primeiro; **não avaliado não é verde**: leia o motivo e diga no card que o CI não foi lido |
| A main andou? | traga a main para a branch; **rode de novo** os testes que a mudança toca |
| A captura é do commit que entra? | o commit da última rodada do crítico (no registro das rodadas) contra `git diff --stat <commit>..HEAD`: mudou arquivo que o jogador vê, rodada nova com as mesmas poses |
| Conflito na área de outro card | não sobrescreva: combine com o setor dono (PRÓXIMO) |

1. Commit na branch, com a mensagem que o jogo usa e as linhas de atribuição que o harness pede.
2. Merge na main, do jeito que o `AGENTS.md` do jogo manda, num comando só dele, como o push. O gancho confere o laudo do
   crítico ou a dispensa ([critico.md](critico.md), "O laudo no livro").
3. Push. Nunca `--force`, nunca reescrever a main. Push recusado por login ou permissão: não contorne; vira
   `--bloqueio "O dono: <o que falta>"`.
4. Solte a trava `main-<PREFIXO>`.
5. Feche a pasta de trabalho pelas regras do jogo, depois de conferir que nada seu ficou sem commit.

## Depois do push (Build e Release, em segundo plano)

1. CI: uma espera só, em segundo plano: `bin/estudio ci <PREFIXO>` a cada 60 s, até a linha trazer o **seu** commit com
   passou ou reprovado (logo depois do push ela ainda traz a execução anterior). Não saiu em 4 minutos: diga em PRÓXIMO, com a
   retomada gravada, e devolva. O `gh` puro responde 404 quando a conta ativa
   não é a dona dos repositórios. Vermelho: leia só as linhas do erro. `testing-ci-github-actions` na base.
2. Export da build de teste, pelas receitas de `tooling-export-builds`.
3. Teste de fumaça: a build abre, chega ao jogo e a tela mudada aparece. Na candidata a versão, a lista inteira
   de caminhos críticos é a da rotina `candidata` ([rotinas.md](../../estudio/references/rotinas.md)).
4. Falhou: `bin/estudio card <CHAVE> --bloqueio "<causa, com a linha do log>"` e card de volta a "Em produção".
   Não tente de novo às cegas.

## O que nunca se faz sem ele

| Ação | O que fazer |
|---|---|
| Publicar versão (itch.io, Steam), mudar página de loja | card em "Perguntas para você"; a candidata fica pronta e parada, com o laudo da rotina `candidata` e o da `seguranca` no card. A trava `bin/estudio hook publicar` recusa o comando de publicar até ele rodar `bin/estudio liberar <JOGO> <versão>` no terminal dele; ninguém do estúdio roda esse comando |
| Gasto novo (plano, assinatura, crédito além do contratado) | card em "Perguntas para você" |
| Entrar com senha, ler ou colar chave | nunca; ele loga e cadastra |
| Mudar configuração do harness ou de outro repositório | só com pedido dele |
| Apagar ou reescrever histórico | nunca |

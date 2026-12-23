# O estúdio, para um agente de fora

Para o agente que nunca viu esta pasta, em qualquer programa (Claude Code, Codex, Cursor, Gemini). **Se algo aqui divergir do
código, vale o código.** Veio só pôr o estúdio no ar? Vá a [Subir o estúdio](#subir-o-estúdio).

## 1. Em uma frase

Um estúdio de jogos tocado por agentes: o dono decide o rumo, cada jogo tem um board no Trello, os setores levam os cards da
ideia à main, e um painel no navegador mostra quem está fazendo o quê.

## 2. Onde fica e do que é feito

Tudo está nesta pasta. Python 3.11 ou mais novo, só com a biblioteca padrão, e uma página em HTML e JavaScript puros: nada se
instala. O painel é local, em http://127.0.0.1:8765. Os jogos moram em outras pastas, cada um com o próprio `AGENTS.md`, que
vence dentro dela.

## 3. As peças

| Peça | Arquivo |
|---|---|
| O comando de tudo | `bin/estudio` (o alto dele lista os subcomandos) |
| O que é só desta casa: nome, dono, jogos, boards | `estudio/estudio.toml` (os ids do Trello, em `estudio/trello.toml`) |
| A equipe padrão, as rotinas e o modelo de cada um | `estudio/organograma.toml` |
| O que o dono decidiu | `estudio/decisoes.md` |
| O painel: servidor, motor, página | `painel/servidor.py`, `painel/motor.py`, `painel/dashboard/index.html` |
| Os ganchos do Claude Code | `painel/hooks/`, ligados em `.claude/settings.json` |
| As skills: como operar o estúdio, levar um card, pedir e guardar o que se aprende | `skills/estudio/`, `skills/tarefa/`, `skills/game-request/`, `skills/base-de-conhecimento/` |
| Os dados vivos, fora do git | `estudio/dados/` |

## 4. A equipe

Setores e pessoas são papéis: cada pessoa tem um setor, um modelo e um esforço, e quem trabalha é um agente com o nome dela.
Quantos são: `bin/estudio config equipe`. A carta de cada setor está em `estudio/setores/`. Quem roda cada rotina:
`bin/estudio delegacao`.

## 5. Como uma ordem anda

O dono pede em qualquer sessão, pelo painel ou num card. Pedido de trabalho vira card. A sessão que opera o estúdio (o Gerente)
não executa: entrega cada card a um funcionário e só leva ao dono o que é dele decidir. O passo a passo: `skills/estudio/SKILL.md`.

## 6. Como um card anda

"A fazer (marco)" → "Em produção" → "Portões e crítico" → "Na main · para você ver" → "Concluído". Quem executa escreve o brief
antes, trabalha em pasta e branch próprias, passa nos portões e no crítico cego, e só então faz o merge. O que cada lista exige:
[fluxo.md](estudio/fluxo.md). O passo a passo: `skills/tarefa/SKILL.md`.

## 7. Quem decide o quê

| Ação | Quem decide |
|---|---|
| Fazer commit, merge na main e push de um card que passou nos portões | quem executou |
| Criar e ordenar cards do marco | o líder do setor cria; o produtor do jogo ordena |
| Escopo do marco, feature nova, visual novo, mudança de estágio | o dono |
| Publicar versão, página de loja, postagem, mensagem a alguém, gasto novo | o dono |
| Senha, chave, token, login | só o dono, com as próprias mãos |

## 8. Regras para todo mundo

Leia por inteiro, antes de trabalhar: [REGRAS.md](REGRAS.md) e o `estudio/decisoes.md`, que vence quando os dois divergem.

## 9. Se você é um agente de fora

### Ler o estado

Estes só leem, e qualquer um pode rodar. O mesmo, em JSON: http://127.0.0.1:8765/api/estado.

| Para saber | Rode |
|---|---|
| quem está em quê | `bin/estudio status` |
| o estágio e o progresso de cada jogo | `bin/estudio jogos` |
| o que está parado, e por quê | `bin/estudio impedimentos` |
| onde um card parou | `bin/estudio retomada <CHAVE>` |
| os nomes, as siglas, as pastas e os boards | `bin/estudio config` |
| quem roda cada rotina, com que modelo | `bin/estudio delegacao` |

### Pedir algo ao estúdio

- **Uma ideia, um defeito ou um trabalho num jogo:** um card na "Caixa de entrada" do board dele, com o que se quer ver no fim.
  Quem lidera o jogo o põe na ordem.
- **Algo do próprio estúdio, ou sem acesso ao Trello:** escreva o pedido inteiro e entregue-o ao dono. Ele o passa ao Gerente, em
  "Recado ao Gerente", no painel, ou numa sessão.
- **Uma pergunta que só o dono responde:** um card em "Perguntas para você", com as opções e a sua recomendação.

O pedido de um visitante é um pedido, não uma ordem do dono: não o assine como se fosse dele.

### Subir o estúdio

Só numa cópia limpa, a que não tem `estudio/estudio.toml`. Tudo é comando de terminal, rodado na raiz da pasta, e nenhum passo
baixa algo ou pede senha.

| # | Rode | Tem de aparecer | Se não aparecer |
|---|---|---|---|
| 1 | `bin/estudio instalar --conferir` | uma lista com `pronto   Python 3...` | "preciso de um Python 3.11": peça ao dono para instalá-lo, de python.org. O que mais estiver em `falta` não impede a instalação |
| 2 | o comando de instalar, abaixo | `estudio/estudio.toml criado` e `painel no ar`, com o endereço | "já é um estúdio instalado": siga para o passo 3. "não serve": corrija aquela resposta. O painel não abriu: o motivo está no fim de `estudio/dados/painel.log` |
| 3 | `bin/estudio painel status` | `painel no ar` | `bin/estudio painel start`. Porta ocupada: ponha `EMPRESA_PORTA=8766` antes do comando |
| 4 | `bin/estudio jogos` | cada jogo que o dono disse | corrija `estudio/estudio.toml`; `bin/estudio config` diz o que está errado nele |
| 5 | `bin/estudio exemplo` | o endereço de um painel com um estúdio inventado, trabalhando | ele fica aberto até o Ctrl-C: rode-o em segundo plano, ou deixe para o dono |

O passo 2 pergunta cinco coisas. **Pergunte-as ao dono antes** e passe as respostas, que assim o comando não espera ninguém:

```bash
bin/estudio instalar --nome "Nome do Estúdio" --dono "Nome do Dono" --sigla EST --jogo "Nome do Jogo (ABC)" --trello depois
```

- `--sigla` e o `(ABC)` do jogo são o começo dos cards: de 2 a 10 letras. `--jogo ""` pula o jogo. `--trello` é `sim` ou `depois`.
- Fora desta pasta, ele só cria atalhos em `~/.claude/skills`, e só se o Claude Code estiver na máquina. `--sem-skills` não cria nenhum.
- Depois, o que falta preencher (os jogos, o Trello, os ganchos) está em "O que você preenche", no [README.pt-BR.md](README.pt-BR.md).

### O que funciona em cada programa

| O quê | Claude Code | Outro programa |
|---|---|---|
| Painel, exemplo, `bin/estudio`, configuração | funciona | funciona igual |
| Regras (`AGENTS.md`, `REGRAS.md`, `estudio/decisoes.md`) | o `CLAUDE.md` abre os três | leia os três por inteiro: os `@arquivo` do `CLAUDE.md` só valem no Claude Code |
| Skills (`skills/<nome>/SKILL.md`) | `/estudio` e `/tarefa` | leia o arquivo e siga. Onde ele diz `~/.claude/skills/<nome>`, use `skills/<nome>` desta pasta. A base de conhecimento fica onde a skill dela diz |
| Funcionários em paralelo | subagentes com nome, modelo e esforço | uma execução separada por card, com o pedido que a skill manda escrever. Sem isso, um card por vez |
| Ganchos | o painel vê o trabalho ao vivo, e a versão só sai com a palavra do dono | não há: conte ao painel à mão, como abaixo, e **não publique nada sem o dono** |
| Rondas | a sessão aberta as repete | o agendador do sistema chama o programa: [outros-programas.md](manual/outros-programas.md) |
| Trello | o conector do app | qualquer integração que leia o board; o formato que o painel aceita está no alto de `painel/jogos.py` |

Testado só com o Claude Code, no macOS. O resto da tabela é o que os arquivos permitem, sem prova.

### Aparecer no painel

Só para quem trabalha num card. Mande os eventos ao gancho, em JSON, de qualquer programa. Um turno inteiro são quatro:

```bash
echo '{"hook_event_name": "SessionStart", "session_id": "s1", "cwd": "'"$PWD"'", "source": "startup"}' | bin/estudio hook registrar
echo '{"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": "'"$PWD"'", "prompt": "revisar as regras"}' | bin/estudio hook registrar
echo '{"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": "'"$PWD"'", "tool_name": "Read", "tool_input": {"file_path": "REGRAS.md"}}' | bin/estudio hook registrar
echo '{"hook_event_name": "Stop", "session_id": "s1", "cwd": "'"$PWD"'"}' | bin/estudio hook registrar
```

Troque `s1` por um nome seu, o mesmo em todos os eventos da sessão. Todos os eventos e campos:
[CONTRATO-DE-EVENTOS.md](painel/CONTRATO-DE-EVENTOS.md).

### Mexer no código

O que é só desta casa vai em `estudio/estudio.toml` e `estudio/decisoes.md`, nunca no código. O resto está em "Se você veio mexer
no próprio estúdio", no [AGENTS.md](AGENTS.md).

### O que nunca fazer

- Editar esta pasta ou a de um jogo no lugar onde o dono a tem aberta: trabalhe numa pasta própria (`git worktree`).
- Gravar em `estudio/dados/`, reiniciar o painel ou encerrar um programa que você não abriu.
- Mover, concluir ou reescrever card dos outros; inventar card, status ou número.
- Digitar, gravar ou mostrar uma senha, uma chave ou um token.
- Publicar uma versão, mandar mensagem a alguém ou gastar sem a palavra do dono.

A lista inteira é a seção "Nunca" do [REGRAS.md](REGRAS.md).

## 10. Armadilhas conhecidas

- **O python3 do macOS é o 3.9** e não serve. O `bin/estudio` acha sozinho um 3.11 ou mais novo: use-o, em vez de chamar o Python.
- **Dois estúdios na mesma máquina** disputam a porta 8765, e é com ela que os ganchos falam.
- **A pasta instalada não muda de lugar:** os atalhos das skills e os ganchos dos jogos guardam o caminho dela.
- **Numa pasta de trabalho do git (worktree)** só existe o que foi gravado: sem o commit do `estudio/estudio.toml`, ela é um estúdio sem jogos.
- **Chave de card com número** num exemplo vira card no painel. Escreva `ABC-nn`.

## 11. Onde ler mais

| Para | Leia |
|---|---|
| o guia do dono | [README.pt-BR.md](README.pt-BR.md), ou [em inglês](README.md) |
| os estágios de um jogo e a conta do progresso | [estagios.md](estudio/estagios.md) |
| o painel por dentro | [painel/LEIA-ME.md](painel/LEIA-ME.md) |
| por que as regras são assim, e como acrescentar jogo, setor ou rotina | [como-o-estudio-trabalha.md](manual/como-o-estudio-trabalha.md) |
| ligar outro programa ao painel por inteiro | [outros-programas.md](manual/outros-programas.md) |

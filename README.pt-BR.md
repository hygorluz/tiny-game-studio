# Um estúdio de jogos tocado por agentes

[![CI](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#o-que-precisa)

Você decide o rumo dos seus jogos. Agentes de IA, cada um com nome, função e setor, levam os cards de um board do Trello até a
main do jogo, e um painel em pixel art mostra ao vivo quem está fazendo o quê.

Para quem já faz jogos com o Claude Code e quer várias tarefas ao mesmo tempo. Ele não faz um jogo sozinho, gasta o seu plano ou os
seus créditos do Claude, e os agentes sobem para a main do jogo sem perguntar ([limites](#limites)).

[English](README.md)

![O painel: um prédio em pixel art visto em corte, uma sala por setor, com as pessoas nas mesas, o card em que cada uma trabalha e, ao lado, a lista do que espera por você](docs/painel.webp)

*A demonstração, com um estúdio inventado.*

Veja funcionando, com um estúdio inventado e sem conta nenhuma (Python 3.11 ou mais novo; no Windows, escreva `bin\estudio`):

```bash
git clone https://github.com/hygorluz/tiny-game-studio.git studio
cd studio
bin/estudio exemplo
```

Ele mostra um endereço. Abra-o no navegador. Ctrl-C fecha a demonstração e apaga tudo o que ela criou.

**O painel, os comandos e os documentos do estúdio estão em português do Brasil.** O README em inglês é para quem chega de fora.

## O que é

Uma pasta com três coisas:

- **O estúdio:** setores como Game Design, Arte, Áudio, QA e Release, cada um com a sua carta escrita, e as pessoas que trabalham
  neles. Uma pessoa é um papel: um nome, um setor, um modelo e um nível de esforço com que um agente roda.
- **O jeito de trabalhar:** skills do [Claude Code](https://claude.com/claude-code) que levam um card da ideia à main, com brief
  escrito, testes e um crítico cego.
- **O painel:** uma página local que desenha o estúdio como um prédio e move as pessoas conforme as sessões de verdade trabalham.

Os seus jogos moram nas pastas deles, com as regras deles.

## Por que existe

Um agente numa conversa resolve uma tarefa. Com vários jogos e muitas tarefas ao mesmo tempo, três coisas se perdem: quem está
fazendo o quê, o que quer dizer "pronto" e o que está esperando por você. Aqui, trabalho é card, "pronto" é uma lista de
conferências, e as perguntas para você têm lugar próprio.

## Como funciona

```mermaid
flowchart TD
    voce["Você: rumo, lançamentos, gastos"] --> board["Trello: um board por jogo"]
    board --> gerente["Sessão do Gerente: distribui os cards, não escreve código"]
    gerente --> pessoa["Agente com nome, setor e modelo"]
    pessoa -->|"brief, branch própria"| portoes{"Portões da máquina: testes, medições"}
    portoes -->|"não passou"| pessoa
    portoes -->|"passou"| critico{"Crítico cego"}
    critico -->|"defeito grave ou médio"| pessoa
    critico -->|"limpo"| main["A main do jogo"]
    main -->|"você vê depois"| voce
    pessoa -.->|"eventos"| painel["Painel ao vivo na sua máquina"]
```

- **Cards.** Toda tarefa é um card. O agente escreve antes um brief: o objetivo, o escopo linha a linha e como cada linha se
  confere.
- **Crítico cego.** Quando a mudança altera o que o jogador vê, um agente novo julga as capturas. Ele nunca vê o código nem os
  motivos. Cada rodada tem um crítico novo, e a opinião de quem construiu nunca encerra o laço.
- **O que espera você.** O rumo de um jogo, tudo o que é público e gasto novo. Senha, chave e login são sempre seus.

O caminho inteiro de um card está em [estudio/fluxo.md](estudio/fluxo.md), e as regras da casa, em [REGRAS.md](REGRAS.md).

## O que precisa

| | Para quê | Obrigatório? |
|---|---|---|
| Python 3.11 ou mais novo | tudo; não há pacote para instalar | sim |
| Git | baixar o código e trabalhar em branches | sim |
| [Claude Code](https://claude.com/claude-code), com a sua conta | os agentes | sim para trabalhar, não para a demonstração |
| Trello, com o conector dele no Claude | os boards que os agentes leem e escrevem | não para a demonstração e o painel; o caminho do card é escrito em torno dele |
| Codex, com a sua conta | o setor de Arte | não; sem ele, a Arte não roda |

| Sistema | Situação |
|---|---|
| macOS | em uso todo dia; a suíte completa de testes passa |
| Linux | a suíte completa de testes passa |
| Windows | conferidos a instalação, o painel, os ganchos e a demonstração, mais os testes da camada de sistema; a suíte completa não roda nele. O comando é `bin\estudio` |

A [verificação automática](https://github.com/hygorluz/tiny-game-studio/actions/workflows/ci.yml) roda nos três sistemas, com o Python 3.11 e o 3.15. O trabalho com o Claude Code em si só foi testado no
macOS, e o `bin/estudio captura`, que fotografa o painel, só existe nele.

## Monte o seu estúdio

Ponha a pasta no lugar onde ela vai ficar: os atalhos e os ganchos guardam o caminho, e depois ela não muda de lugar nem de nome.
Então:

```bash
bin/estudio instalar
```

Ele diz o que vai mudar, faz cinco perguntas (o nome do estúdio, o seu nome, a sigla da casa, o primeiro jogo e o Trello) e abre o
painel no seu navegador, em <http://127.0.0.1:8765>. Fora desta pasta, só cria atalhos em `~/.claude/skills`. Nunca pede senha, chave ou token.

Enter aceita a sugestão. No jogo, escreva `Nome (SIGLA)`; no Trello, `sim`, ou Enter para depois.

Para ver o que está pronto e o que falta na sua máquina:

```bash
bin/estudio instalar --conferir
```

### O que você preenche

**Os jogos**, em `estudio/estudio.toml`. Cada jogo é um bloco `[[jogo]]`, e só a chave (o começo dos cards dele) e o nome são
obrigatórios. Para os ganchos, preencha também o `repo`, com o caminho inteiro da pasta do jogo. O resto
ajuda o painel: em que ponto ele está (`estagio`), o que você quer pronto agora (`marco`), quem o lidera (`produtor`) e a cor do time (`cor`). A capa é opcional.

**O Trello.** No app do Claude, ligue o conector do Trello com a sua conta. Depois abra uma sessão do Claude nesta pasta e cole:

> Monte os boards do estúdio no Trello: um para a casa e um para cada jogo do estudio/estudio.toml, com as listas e as
> etiquetas de skills/estudio/references/trello.md. Depois preencha os endereços em estudio/estudio.toml e os ids em
> estudio/trello.toml.

**Os ganchos de cada jogo.** Com eles, quem trabalha na pasta do jogo usa o modelo que o estúdio definiu, e nenhuma versão é
publicada sem você liberar. Na mesma sessão, cole:

> Ponha no .claude/settings.json de cada jogo os ganchos que bin/estudio ganchos <CHAVE> mostra, sem tirar o que já houver lá.

**No fim, guarde.** Os agentes partem do que está gravado no git. A configuração tem o seu nome, os seus jogos e as suas pastas, e o
seu clone ainda aponta para este repositório público. Por isso, antes de gravar, garanta que nada possa subir para lá:

```bash
git remote rename origin upstream
git remote set-url --push upstream no-push
git add -A && git commit -m "O meu estúdio"
```

Se quiser uma cópia de segurança, ponha como `origin` um repositório **privado** seu e rode `git push -u origin main`.

### Como ver que deu certo

- [ ] O painel abre em <http://127.0.0.1:8765> com o nome do seu estúdio e o seu nome no trono.
- [ ] `bin/estudio instalar --conferir` não mostra nenhum "falta" de que você precise.
- [ ] `bin/estudio jogos` mostra os seus jogos.
- [ ] Numa sessão nova do Claude, `/estudio` responde com os seus jogos.

## O dia a dia

| Para | Use |
|---|---|
| abrir ou fechar o painel | `bin/estudio painel start`, `bin/estudio painel stop` |
| ver o estágio e o progresso de cada jogo | `bin/estudio jogos` |
| ligar o estúdio, numa sessão do Claude nesta pasta | `/estudio operar` |
| levar um card até o fim | `/tarefa <CHAVE>-nn` |
| fechar o turno | `/estudio fechar` |
| ver as sobras que ocupam o disco | `bin/estudio limpeza listar --por <seu nome>` |

## Configuração

| Arquivo | O que guarda |
|---|---|
| `estudio/estudio.toml` | o seu estúdio, o seu nome, os jogos e os boards (o instalador cria) |
| `estudio/decisoes.md` | o que você decidiu; vale mais que as regras gerais (o instalador cria) |
| [estudio/organograma.toml](estudio/organograma.toml) | setores, pessoas, rotinas, e o modelo e o esforço de cada um |
| [estudio/setores/](estudio/setores/) | a carta de cada setor |

## Limites

- **Os agentes sobem sem perguntar.** O card que passa nas conferências vira commit, merge e push na main daquele jogo. Se você não
  quer isso, mude em `estudio/decisoes.md` antes de começar e proteja a branch no seu serviço de git.
- **Custa o que os agentes custam.** O código é grátis. Os agentes gastam o seu plano ou os seus créditos do Claude, e vários ao
  mesmo tempo gastam depressa. Comece com um jogo e um card.
- **Um comando apaga arquivos.** Sem a sua palavra, o `bin/estudio limpeza` só lista. Com ela, o `apagar` ainda exige que uma segunda
  pessoa tenha conferido a lista. No Windows, ele só lista.
- **O crítico também é um agente.** Ele pode deixar passar defeito. Jogar o jogo continua com você.
- **Os ganchos são uma rede, não um muro.** Só agem nas sessões do Claude Code que os carregam. Veja [SECURITY.md](SECURITY.md).
- **Só o Claude Code foi testado.** Os arquivos são texto e o formato dos eventos está documentado, então outros agentes podem
  funcionar; [AGENTE-DE-FORA.md](AGENTE-DE-FORA.md) diz o que esperar.
- **Um estúdio por máquina.** Dois disputariam a mesma porta.
- **O painel não tem tradução.** Só existe em português.

## Perguntas comuns

**Ele faz um jogo sozinho?** Não. Ele organiza agentes em volta de jogos que você dirige.

**O painel manda os meus dados para algum lugar?** Não. Ele só escuta na sua própria máquina. Quatro comandos opcionais falam com
fora, e só quando você ou um agente os roda. Com uma chave que você mesmo põe, o `bin/estudio boards` lê o Trello e o
`bin/estudio instagram` usa o Instagram, pela API oficial da Meta. Com a sua conta do `gh`, o `bin/estudio ci` lê no GitHub o resultado
dos testes dos seus jogos, e o `bin/estudio revisao-time` lê os pull requests. Os agentes em si rodam no Claude, e o setor de Arte, no
Codex, nos termos das suas contas.

**Serve para outra engine?** Sim. A engine é um campo de texto, e cada jogo traz as próprias regras e testes. Os exemplos puxam para
a Godot.

**Posso mudar a equipe?** Sim, em `estudio/organograma.toml`. O prédio tem lugar para 15 setores.

**Como atualizo?** Com a configuração gravada e o repositório público com o nome `upstream`, como em "O que você preenche", rode
`git pull --no-rebase --no-edit upstream main`. Depois, `bin/estudio painel stop` e `bin/estudio painel start`. Se você mudou um arquivo que
também mudou aqui, o git pede que você resolva o conflito.

**Como tiro?** Rode `bin/estudio painel stop`, apague de `~/.claude/skills` os atalhos que apontam para esta pasta, tire os
ganchos que você pôs nos jogos e apague a pasta.

## Se algo der errado

| O que aparece | O que fazer |
|---|---|
| "preciso de um Python 3.11" | instale o 3.11 ou mais novo, de python.org, e rode de novo |
| "a porta 8765 já responde" | outro programa usa a porta. Na instalação, ele usa a próxima livre e diz qual. Depois, ponha `EMPRESA_PORTA=8766` (a porta que ele escolheu) antes de `bin/estudio painel start`, toda vez |
| "já existe e não é um atalho deste estúdio" | já havia uma skill com o mesmo nome, e ela ficou como estava; tire-a de `~/.claude/skills` e rode `bin/estudio skills instalar` |
| o painel não abre | o motivo está no fim de `estudio/dados/painel.log` |
| errou uma resposta | corrija em `estudio/estudio.toml` e em "Esta casa", no `estudio/decisoes.md` |

## Como contribuir

Relato de defeito, conserto e pergunta são bem-vindos, em português ou inglês. Comece pelo [CONTRIBUTING.md](CONTRIBUTING.md). Vale
para todos o [código de conduta](CODE_OF_CONDUCT.md). Problema de segurança se conta [em particular](SECURITY.md).

## Licença e créditos

[MIT](LICENSE), por hygorluz.

- A letra de pixel do painel é a Pixel Operator, de Jayvee Enaguas, em CC0. A licença dela está em [estudio/tema/fontes/](estudio/tema/fontes/).
- A ideia de juntar um brief escrito e um crítico cego teve como inspiração o
  [uno-com-escada](https://github.com/viktorkav/uno-com-escada), que por sua vez parte do
  [abyssal-garden](https://github.com/Noniv/abyssal-garden).
- Algumas ideias de processo vieram do [Claude-Code-Game-Studios](https://github.com/Donchitos/Claude-Code-Game-Studios) (MIT).

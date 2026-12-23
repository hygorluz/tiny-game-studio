# O estúdio

Esta pasta é o estúdio: a estrutura (setores, pessoas, rotinas), o painel e as skills que fazem os jogos do dono andarem
como uma equipe. Os jogos não moram aqui. Cada um tem a própria pasta e o próprio `AGENTS.md`, que vence dentro dela. O
nome do estúdio, o do dono e cada jogo, com a sigla e a pasta, estão em "Esta casa", no `estudio/decisoes.md`.

Este arquivo vale para qualquer programa de agentes (Claude Code, Codex, Cursor, Gemini). As regras estão em outros dois,
que você lê por inteiro antes de trabalhar: [REGRAS.md](REGRAS.md) e [estudio/decisoes.md](estudio/decisoes.md). Nunca viu
o estúdio, ou só quer ler o estado dele ou pedir algo? Comece por [AGENTE-DE-FORA.md](AGENTE-DE-FORA.md), que cabe numa leitura.

## Se o estúdio ainda não está instalado

Sem o `estudio/estudio.toml`, esta pasta é uma cópia limpa. O que ela é e como se usa está no [README.pt-BR.md](README.pt-BR.md) ([em inglês](README.md)). Para subir, siga "Subir o estúdio", em [AGENTE-DE-FORA.md](AGENTE-DE-FORA.md).

## Se você veio trabalhar num jogo

Leia [REGRAS.md](REGRAS.md) e [as decisões do dono](estudio/decisoes.md), e siga pela skill `tarefa` (trabalho de um
card) ou `estudio` (operar o estúdio, ver os jogos, fechar o turno). A conversa com o dono é em português do Brasil.

## Se você veio mexer no próprio estúdio

É trabalho da Engenharia Interna (`estudio/setores/14-engenharia-interna.md`). Todo trabalho do próprio estúdio, pequeno
ou macro (processos, regras, estrutura, o painel, um conserto da casa), é card `<CASA>-nn` no board do estúdio, em
"Em produção", com a etiqueta do setor e a de tipo. Card do estúdio nunca é associado a jogo: é tarefa interna do
estúdio. O `nova` do `bin/estudio` recusa a tarefa interna fora do Trello e diz isso.

- **Os documentos servem a qualquer estúdio** e falam em "o dono". O que é só desta casa entra em
  `estudio/decisoes.md`, ou em `estudio/decisoes/`, se é de uma área só.
- **O painel** (`painel/`) usa só a biblioteca padrão do Python 3.11 ou mais novo. O que é do estúdio fica em `estudio/`.
- **A cara do painel é o tema do estúdio** (`estudio/tema/`): a cena em pixel art, as faixas dos times e a aba Jogos. O
  servidor só o liga quando a pasta existe; a página do painel tem só os ganchos. As regras da casa do painel, como a cena
  escala e de onde veio cada peça de arte estão em `estudio/tema/LEIA-ME.md`. Card do estúdio não passa pelo crítico
  cego, nem quando muda a cara do painel: os portões são os testes rápidos do que a mudança toca, o painel reiniciado e
  aberto sem erro, e uma captura quando muda a tela, nas poses da seção "Para capturar a tela" de
  `estudio/tema/LEIA-ME.md`.
- **Testes, antes do commit:** só os rápidos do que a mudança toca, com o Python 3.11 ou mais novo:
  `python3 -I -m unittest discover -s painel/tests -p "test_<arquivo>.py"`. Vieram nesta cópia só os que servem a qualquer estúdio:
  para o que nenhum deles cobre, confira abrindo o painel e usando o que mudou.
- **Teste que lê a hora** (ou importa o painel) começa com `import relogio`: `painel/tests/relogio.py` põe a hora local do teste ao
  meio-dia, para ele passar também depois da meia-noite.
- **Os ganchos dos jogos:** o `.claude/settings.json` de cada jogo chama a delegação e a trava de publicar do estúdio
  pelo caminho dele; o que ele tem de ter sai de `bin/estudio ganchos <JOGO>` (`--conferir <arquivo>` confere).
- **Organograma, jogos ou Trello mudaram:** `bin/estudio delegacao` tem de listar as rotinas sem erro. Lista ou etiqueta nova no
  Trello entra em `estudio/trello.toml`.
- **Documento mudou** (regras, fluxo, cartas, skills): todo comando, caminho, rotina, lista e etiqueta citados têm de existir. Chave
  de card em exemplo se escreve com `-nn` no lugar do número.
- **Rotina de setor nova:** `[[delegacao]]` no organograma, a seção em `skills/estudio/references/rotinas.md`, a linha
  na tabela da skill `estudio` e a linha na carta do setor. **Rotina que troca de pessoa:** também o `[[dono_anterior]]`
  no organograma, com a hora do reinício; sem ele, o trabalho antigo sem nome passa para a ficha da pessoa nova.
- **Comando ou gancho novo do `bin/estudio`:** a pasta de dados sai de `casa.pasta_de_dados` (de qualquer worktree, a da pasta
  principal).
- **Skills:** `~/.claude/skills/estudio` e `~/.claude/skills/tarefa` são atalhos para `skills/` desta pasta
  (`bin/estudio skills status` confere, `instalar` liga). O que muda aqui vale na próxima sessão.
- **Nunca no git:** `estudio/dados/` e `estudio/passagem/` (eventos, retratos dos boards, passagens de turno).
- O porquê das regras, e como acrescentar um jogo, um setor ou uma rotina: `manual/como-o-estudio-trabalha.md`.

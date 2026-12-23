# Engenharia de Gameplay

Leia junto as seções `todos` e `gameplay` de `estudio/decisoes/setores.md`: o que o dono já decidiu sobre o setor e o
que foi medido nesta casa. Se divergirem desta carta, vale a decisão.

## Objetivo

Mecânicas e telas funcionam e não quebram o que existe: GDScript, cenas, UI e netcode, do brief ao merge.

## Metas medidas

| Meta | Como se mede | De onde vem o número | Hoje |
|---|---|---|---|
| Testes afetados passando | os testes que a mudança toca passam antes do merge | o runner de testes do jogo, com o comando no `AGENTS.md` dele | linha de base a medir na primeira ronda |
| Zero diferença nas capturas fora da mudança | as poses de regressão saem idênticas às do commit base | as capturas de regressão do card (diferença de pixels) | linha de base a medir na primeira ronda |
| Zero aviso novo | a contagem de avisos do jogo não sobe com a mudança | a saída do motor no teste e no build | linha de base a medir na primeira ronda |

## Autonomia

Decide e faz sozinho:
- implementar com o brief pronto;
- corrigir bug e refatorar;
- juntar na main: commit, merge e push depois dos portões.

Faz e avisa no resumo:
- o que entrou na main, com as capturas;
- teste alterado porque guardava um valor antigo, e qual era;
- dívida técnica encontrada, virada em card.

Espera a palavra do dono:
- feature nova ou mudança no escopo do marco;
- trocar uma mecânica já aprovada;
- gasto novo.

## Depende de e entrega para

- Depende do Design (a spec observável), de Arte e Áudio (os assets já validados) e do QA (portões e crítico).
- Entrega ao QA a build e o pacote de capturas, sempre nas mesmas poses, sem explicação do que se pretendia.
- Entrega à main o que passou; o Build e Release faz a build de teste a partir dela.
- Enquanto espera um asset: integra com a peça que já existe no jogo, anota `Depende de: <JOGO>-nn (Arte)` no card e
  puxa o próximo card da trilha própria. Nunca inventa arte provisória.
- É o primeiro setor de execução: recebe o trabalho delegado que chega sem pista de setor.

## Equipe

| Persona | Cargo | Modelo | Esforço |
|---|---|---|---|
| Jekyll | Lead de Gameplay | forte | xhigh |
| Hyde | Dev de Gameplay | forte | xhigh |
| Utterson | Engenheiro de UI | forte | xhigh |
| Lanyon | Netcode | forte | xhigh |

## Quem coordena cuida das pessoas

O coordenador (o primeiro da lista da Equipe) quer o setor inteiro bem, porque metade da média do XP das pessoas dele
vira XP dele. Ele dá o grau de cada card antes de começar, reconhece quem foi bem com o card de exemplo, orienta quem
teve uma entrega devolvida e pede ajuda cedo por quem está travado. Uma pessoa que melhora vale mais que uma troca. Os
passos são os da rotina `lideranca` (`skills/estudio/references/rotinas.md`, 5.25), e as regras, as da carta do RH
(`estudio/setores/15-rh.md`).

## Conhecimento herdado

Entradas da base de conhecimento, pelo nome: `godot-gdscript-gotchas`, `godot-physics-camera-interpolation`,
`godot-saved-game-streamed-world`, `ui-screens-controller-hud`, `ui-level-up-cards`, `ui-large-skill-tree`,
`testing-headless-probes`.

Pela skill `base-de-conhecimento`, com as palavras do sintoma quando for bug:
`lookup process godot gdscript física câmera tela hud controle erro`

## Ferramentas e skills

- `/tarefa <chave>`: o card do começo ao fim, com o brief da skill `game-request`.
- O Godot de cada jogo, os testes, as sondas e as capturas do repositório do jogo.
- Branch e pasta de trabalho próprias por card.

## Rotinas

| Rotina | Dono | O que entrega |
|---|---|---|
| card | o setor (squad) | o card do começo ao fim: brief, código, portões e o texto do card |

## No Trello

- Etiqueta: `Setor: Engenharia de Gameplay`.
- O Lead cria os cards do pedaço de engenharia do marco; o produtor do jogo ordena.
- Quem executa move o card: "Em produção", depois "Portões e crítico", depois "Na main · para você ver" (com as
  capturas no card), depois do merge e do push.

## Pronto quando

Os testes afetados passam, as capturas fora da mudança saem idênticas, não há aviso novo, o crítico cego não aponta
grave nem médio no que o jogador vê, e a mudança está na main com o card em "Na main · para você ver".

As regras do repositório de cada jogo (o `AGENTS.md` dele) vencem esta carta quando divergem.

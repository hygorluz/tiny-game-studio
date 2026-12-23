# O brief de um card

Antes de executar, todo card vira um **brief**, no molde da skill `game-request`: leia-o lá, não há cópia aqui. Os nomes das
partes são os dela. O que vale no estúdio é o que o brief responde, na tabela abaixo. Ele serve a três leitores: o card (vira
comentário), quem executa (um subagente, ou o modelo da Arte na arte) e quem monta o pacote do crítico (as poses).

O conserto de um defeito costuma trazer outro de volta. Por isso toda rodada do crítico julga tudo de novo, e quem fez não
decide sozinho que acabou.

## O que o brief responde no estúdio

| O que o brief diz | No estúdio |
|---|---|
| de que card é | `<CHAVE> · <título do card>` · jogo · setor dono · marco |
| o que se quer | o pedido do card, com as palavras de quem pediu, e a barra |
| o que se vê na tela | uma linha por elemento, comportamento, estado e tela: o que aparece ou acontece, nunca como se constrói |
| como se confere | os portões e o que cada um tem de dar; as **poses** do crítico escritas aqui, para voltarem iguais depois que a pasta dele for apagada; as janelas, as línguas e o orçamento de quadro |
| o que não muda | as capturas que têm de sair idênticas, os testes, as ferramentas de captura; as regras do `REGRAS.md`, da carta do setor e do `AGENTS.md` do jogo que valem aqui; as linhas de `rules` da base que o lookup trouxe (entrada e linha); o que só pode ser referência, nunca cópia |
| o que vence se não der para ter tudo | a lista "O que vem primeiro", abaixo, quando o card não diz outra |
| com o que se entrega | os arquivos, a página de revisão, o último laudo do crítico, o registro das rodadas, os números antes e depois; card em "Na main · para você ver"; nada do crítico em disco |
| onde se trabalha | repositório, pasta de trabalho e branch; ferramentas e caminhos; onde ficam capturas e scripts; os processos de outras sessões, em que não se toca |
| **dependências** (do estúdio) | "Depende de:" (cards de outros setores, com a chave e o estado) e "Entrega para:" (o setor que recebe e o contrato de passagem de `estudio/fluxo.md`) |
| **área** (do estúdio) | as pastas e os arquivos que o card pode mudar; o que sair disso no `git diff --stat` sai do commit ou ganha uma linha de por quê |
| **rodadas** (do estúdio) | a tabela que cresce: rodada, commit capturado, graves, médios, menores, o que mudou desde a anterior |

## Regras de escrita

- Cada linha do que se vê e de como se confere se responde com sim, não ou um número. Linha que ninguém confere não
  entra.
- Escreva também o que o card não faz.
- Palavra que se lê de dois jeitos: escreva cada leitura como o resultado exato na tela (`"Ouro: +57"` ou
  `"Ouro: +81 -24"`) e leve a pergunta a ele.
- Ajuste de número: o valor de hoje e o novo, com a unidade ("vida do chefe de 900 para 720"), a correção dos testes
  que prendiam o de hoje, e a medição dos dois.
- Desempenho: meça a base e a mudança em seguida, na mesma máquina e pela mesma rota gravada, e repita a base para saber quanto
  ela varia sozinha. Passa se a diferença couber nessa variação. Com a máquina dividida, o que vale é a comparação, não o valor.
- Número novo: diga o que acontece no mínimo, no máximo e em zero.
- Card de tela ou de HUD: estado vazio, de erro e de carregamento, e a duração de todo aviso que some sozinho.
- Caso de borda se escreve assim: "se <condição>: <resultado exato>".

## A prova de cada linha

Toda linha do que se vê na tela diz de que tipo é. O tipo decide a prova que a fecha. Sem a prova, a linha está "não
avaliada", e não avaliado nunca conta como passou.

| Tipo da linha | Exemplo | Prova que fecha |
|---|---|---|
| Lógica | regra, fórmula, estado | teste automático que falhava antes e passa depois |
| Integração | dois sistemas juntos, save, rede | teste de integração ou sonda com roteiro e semente fixos |
| Visual | arte, cenário, VFX, animação, câmera | capturas nas poses do brief e crítico cego na barra |
| UI | tela, HUD, foco, controle | capturas na menor e na maior janela, na língua mais longa, crítico cego e a sonda de foco sem mouse |
| Dados e números | balance, preço, tabela | o valor exato, o teste que o segura e a medição antes e depois |

## Pronto para começar

Antes de mover o card para "Em produção", cada item se responde com sim:

1. O pedido está nas palavras de quem pediu, e o card tem etiqueta de setor e de tipo.
2. Cada linha do escopo se confere com sim, não ou um número, e diz o tipo de prova.
3. Critério vago ("mais fluido", "fica melhor") ganhou duas ou três reescritas que se conferem. Escolher entre
   elas, quando muda o que o jogador vê, é pergunta para ele.
4. O que fica de fora está dito, e a área do card está escrita.
5. Os arquivos, funções e flags que o card ou o brief citam existem.
6. Desempenho: o orçamento de quadro que a mudança tem de respeitar, ou "sem impacto" com o motivo.
7. Todo card de "Depende de:" está em "Na main · para você ver" ou em "Concluído".
8. Nenhuma pergunta aberta muda o primeiro passo, e nada no escopo está "a definir".

Faltou um item: resolva antes de mover. O que só ele resolve vira card em "Perguntas para você", e você puxa o
próximo card.

## O que vem primeiro

Quando o card não diz outra coisa e não dá para ter tudo, vale de cima para baixo:

1. O jogo de hoje sai inteiro: nada que o jogador já tinha piora.
2. O pedido do card, provado no jogo de verdade, na câmera e no tamanho de janela do alvo.
3. As regras da casa e as do jogo vencem a pressa.
4. Mudança pequena.

## Delegar com o brief

Ao abrir um subagente, ou ao chamar o modelo da Arte, passe as partes do brief **copiadas**, sem paráfrase: o que se quer, o que se vê,
o que não muda, o que vem primeiro e com o que se entrega, e as linhas da base que tocam a parte dele (as regras, o que falhou, a receita).
O crítico não recebe o brief: recebe só o que a `game-request` manda ([critico.md](critico.md)).

## Onde o brief fica

- Sempre: comentário no card ([comentarios.md](comentarios.md)).
- Pedido grande (arte, feature, cenário): também no repositório do jogo, onde o `AGENTS.md` dele mandar, com o
  registro das rodadas e o último laudo do crítico acrescentados no fim.
- Nada de segredo, chave ou dado pessoal no brief.

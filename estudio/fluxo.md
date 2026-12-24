# Fluxo: do card à main

Como um trabalho anda no estúdio, quem move o card em cada passo e o que um setor entrega ao outro. As cartas dos
setores estão em `setores/`; os estágios dos jogos, em `estagios.md`; o que o dono decidiu, com a data e as palavras
dele, em `decisoes.md` e nos arquivos que ele aponta.

## O caminho do card

Board de um jogo (chave `<JOGO>-nn`). Cada lista diz quem move o card para ela e o que precisa valer ali.

| Lista | Quem move para cá | O que precisa valer |
|---|---|---|
| Recursos | o produtor do jogo | links fixos: GDD, bíblia visual, briefs, última build. Não é trabalho: fica fora da conta do marco |
| Caixa de entrada | o dono, testers (pelo Vigia do Feedback), qualquer setor | nada: é onde a ideia cai |
| A fazer (marco) | o líder do setor cria; o produtor do jogo ordena | etiqueta de setor e de tipo; o brief escrito antes de sair daqui |
| Em produção | quem executa | o brief passou no "pronto para começar" da skill `tarefa`; branch e pasta de trabalho próprias; dependências anotadas no card |
| Portões e crítico | quem executa | testes e medições rodando; crítico cego em rodadas |
| Na main · para você ver | quem executa, depois do merge e do push | zero grave e zero médio; capturas, prova de cada linha do escopo e decisões próprias no card. Já conta como feito na barra de progresso |
| Concluído | o dono, quando viu | se ele reprovar, comenta no card: o comentário vira card novo e regra datada |

Duas listas são esperas, não passos:

| Lista | Quem move para cá | O que precisa valer |
|---|---|---|
| Bloqueado | o Destravador | o motivo e quem destrava, escritos no card |
| Perguntas para você | qualquer líder | uma pergunta por card, com as opções e a recomendação. Não trava o resto |

Board do estúdio (chave `<CASA>-nn`): "Portfólio" (um card por jogo, com estágio, marco e link do board), "Recursos",
"Perguntas para você", "Incubadora" (ideias e pilotos), "Serviços compartilhados" (o que serve a todos os jogos),
"Em produção", "Portões e crítico", "Bloqueado" e "Concluído".

Regras do card:
- A chave é o prefixo do board e o número do card no Trello: `<JOGO>-nn`. Sempre citada com o título. Em exemplo, brief
  ou mockup a chave se escreve com `nn`: com número, só a do card em que se trabalha.
- Todo trabalho do próprio estúdio, pequeno ou macro, é card no board do estúdio, `<CASA>-nn`, em "Em produção", com a
  etiqueta do setor e a de tipo. Card do estúdio nunca é associado a jogo: não entra no time nem na barra de nenhum
  jogo.
- Etiquetas: uma de setor (`Setor: Arte`) e uma de tipo (`Tipo: Feature`, `Tipo: Bug`, `Tipo: Polimento`,
  `Tipo: Pesquisa`, `Tipo: Dívida técnica`).
- Card de `Tipo: Bug` leva na descrição a severidade (S1 a S4), a frequência, os passos numerados e o esperado
  contra o obtido. O formato está no `trello.md` da skill `estudio`.
- Quem fecha o card apaga o próprio rascunho (skill `tarefa`, seção 8). O que sobra é da ronda `limpeza`, que só apaga com
  a palavra do dono.
- O líder de cada setor cria os cards do seu pedaço do marco. O produtor do jogo ordena. O dono joga ideias na
  "Caixa de entrada".

## Os portões

Um card só sai de "Portões e crítico" para a main quando tudo abaixo passa. É a rotina do card (`/tarefa <chave>`),
com o brief e o crítico da skill `game-request`.

1. Os testes que a mudança toca.
2. As medições do jogo (perspectiva, paleta, tradução, volume: as que a mudança toca).
3. Regressão: as capturas fora da mudança saem idênticas às do commit base.
4. Desempenho: antes e depois, na mesma máquina e na mesma rota; queda maior que a variação da medição reprova.
5. Crítico cego, para tudo o que o jogador vê: um subagente novo a cada rodada, só com capturas e referências, até não
   restar grave nem médio. Som não passa pelo crítico visual: vai para a página de escuta. Card do estúdio (`<CASA>-nn`)
   não passa pelo crítico, nem quando muda a cara do painel ou a arte dele: os portões dele são os testes rápidos do que
   a mudança toca, o painel reiniciado e aberto sem erro, e uma captura quando muda a tela. A suíte inteira só roda
   quando o dono a pede.

Cada portão responde reprovado, ressalva, não avaliado ou passou. "Não avaliado" (não rodou, zero testes achados,
ninguém jogou) nunca conta como passou. Ressalva só segue com o risco aceito por decisão datada do dono. A rodada do
crítico vale para o commit capturado.

No merge e no push na main de um jogo, o gancho confere o crítico de cada card dos commits que entram: um laudo sem grave nem
médio (`bin/estudio critico registrar`) ou uma dispensa com o motivo (`bin/estudio critico dispensar`), do mesmo conteúdo.
O que só mexe fora do jogo sobe sem laudo e sem dispensa, com ou sem card, e não gasta o laudo que já existe: `docs/`, `tests/`, `tools/`, `.github/`, `.claude/`, os
`.md` dos agentes e o `.gitignore`. Qualquer outra mudança, inclusive a que a main trouxe, pede rodada nova ou dispensa.
Numa sessão aberta direto na pasta do jogo, sem card, a sigla do jogo vai no lugar da chave: `bin/estudio critico dispensar <JOGO>`.

Passou: commit, merge na main e push, na hora, sem esperar ninguém. O card vai para "Na main · para você ver", com as
capturas. O Build e Release tira a build de teste. O dono vê depois, no resumo.

Não passou: volta para quem fez. O laço só termina na barra ou bloqueado (o mesmo grave sobrevive a 3 correções
diferentes, ou a correção pede uma decisão do dono). Bloqueado vira card em "Perguntas para você", com o que restou e o
registro de rodadas.

Só três coisas esperam a palavra do dono: o rumo do jogo (escopo do marco, feature nova, mudança de estágio), o que vai
a público (versão no itch.io ou na Steam, página de loja, post em rede social) e gasto novo.

## Quem entrega o quê a quem

O caminho de uma mudança que o jogador vê:

```
Produção ── card ──> Game Design ── spec observável ──┬──> Arte
                                                      ├──> Áudio
                                                      └──> Narrativa e Localização
                                                               │ peças validadas
                                                               v
                                                      Engenharia de Gameplay ── integra no jogo
                                                               │ build e pacote de capturas, nas mesmas poses
                                                               v
                                                      QA e Playtest ── portões e crítico cego
                                                               │ zero grave, zero médio
                                                               v
                                                      Main ── merge e push na hora
                                                               v
                                                      Build e Release ── build de teste e resumo
                                                               v
                                                      O dono ── vê depois; libera o que vai a público
```

Arte, Áudio e Narrativa trabalham ao mesmo tempo, a partir da mesma spec.

Contratos de passagem:

| De | Para | O que passa |
|---|---|---|
| Game Design | Arte | o brief do asset: tamanho, câmera, estados, quadros e as referências já aprovadas |
| Arte | Engenharia de Gameplay | a peça no manifesto do jogo, com validação e medição passando |
| Game Design | Áudio | a lista de eventos, com momento e prioridade |
| Narrativa | Localização | o texto-fonte com contexto |
| Localização | UI (Engenharia de Gameplay) | as larguras por língua |
| Qualquer setor | QA e Playtest | o pacote de capturas e referências, sem explicação do que se pretendia |
| QA e Playtest | Build e Release | o sinal de que pode juntar: os portões passados e a última rodada do crítico, com o commit em que valeram |
| Build e Release | Marketing e Redes Sociais | a build nomeada (versão, commit e tag) e a lista de mudanças só com o que o jogador nota |
| Marketing e Redes Sociais | QA e Playtest | o relato de fora (tester ou comentário numa rede), nas palavras de quem relatou, com a versão que usou, a plataforma e os passos |
| Marketing e Redes Sociais | Arte | o pedido da peça de divulgação: a rede e o formato, o tamanho em pixels, a captura ou a arte aprovada de onde parte e o texto que vai nela |
| Marketing e Redes Sociais | O dono | o post, ou o lote, pronto para aprovar: a prévia de cada um, a legenda, a rede, o dia e a hora, e de onde veio a imagem |
| Engenharia Interna | Arte | o pedido da peça do painel: o que é e onde aparece, tamanho em pixels e escala, câmera, estados e quadros, paleta, referências (a captura da tela de hoje), formato e caminho de entrega |
| Arte | Engenharia Interna | a peça em `estudio/tema/arte/`, num commit da branch da Arte, com a linha de origem dela; sem integrar na tela |

Quem recebe confere o contrato na entrada. Faltou um item (o brief sem câmera, a peça fora do manifesto, o pacote com
explicação): devolve a quem mandou, com o que falta, e anota no card. Artefato nomeado que não existe (um arquivo,
um commit, um card na lista) é entrega que não aconteceu, por melhor que seja o relato.

## Peça de arte do painel

O painel é do estúdio e tem arte. Quando um card do painel (`<CASA>-nn`, da Engenharia Interna) tem uma peça de arte, a
Engenharia Interna **pede a peça à Arte e integra**: não desenha. Peça de arte é tudo o que se desenha: pintura,
cenário, boneco, sprite, ícone, figura, animação, capa, mesmo quando o desenho vira código (a tabela de pixels de um
boneco no tema). Posição, tamanho na tela, camada, movimento, texto e dados são da Engenharia Interna.

Como se pede:

1. Quem trabalha no card do painel escreve o pedido (a linha Engenharia Interna → Arte da tabela acima) num card novo no
   board do estúdio, em "Em produção", com as etiquetas `Setor: Arte` e a de tipo. O card da Arte diz
   `Entrega para: <CASA>-nn (Engenharia Interna)`; o card do painel ganha a linha `Depende de: <CASA>-nn (Arte)`.
2. O pedido leva: o que é a peça e em que tela e sala ela aparece; o tamanho em pixels da pintura e a escala em que é
   mostrada (a cena é desenhada a 755x425 e mostrada em passos inteiros); a câmera da cena; os estados e os quadros, com
   o nome de cada arquivo; a paleta (as cores da pintura e do tema); as referências, pelo caminho (a captura da tela de
   hoje nas poses da seção "Para capturar a tela" de `estudio/tema/LEIA-ME.md` e os vizinhos com que a peça tem de ler
   como um conjunto); o formato (PNG, fundo transparente, um tamanho de pixel por peça) e o caminho de entrega; as
   regras da casa do painel e as linhas da base de conhecimento que valem; se arte de terceiros pode entrar (no painel,
   é decisão do dono, e a origem sempre se anota).
3. A Arte executa pela rotina `card-arte`: `bin/estudio delegacao card-arte` dá a execução (o modelo da Arte, pelo
   Codex) e a ponte (o subagente do Claude que chama o Codex). Pixel art e animação são da pessoa de Pixel Art; ícone,
   moldura e figura de tela, da Arte de UI. Quando a peça precisa de um passo de pipeline que não existe (reduzir cores,
   recortar camadas, montar a folha de quadros), o card da Tecnologia é do Tech Artist, com a etiqueta
   `Setor: Tecnologia` e a mesma linha de dependência.
4. Enquanto a peça não chega, o card do painel anda em tudo o que não depende dela. Nada entra na main com arte
   provisória. Quando só a peça falta, o card vai para "Bloqueado", com o motivo e quem destrava.

Como a peça volta (a linha Arte → Engenharia Interna): os arquivos em `estudio/tema/arte/`, num commit da branch da
Arte no repositório do estúdio; a linha de origem para a tabela "De onde veio cada peça" de `estudio/tema/LEIA-ME.md`
(quem desenhou, com que ferramenta, de onde veio o que é de terceiros); e um comentário no card do painel com o
commit e os caminhos. Candidato descartado não vem junto. A Arte não mexe na tela: integrar é da Engenharia Interna.

O que a Engenharia Interna confere antes de aceitar:

1. Cada arquivo nomeado existe no caminho pedido, no commit citado.
2. O tamanho em pixels, o fundo transparente e a grade de pixels são os do pedido: um tamanho de pixel por peça, sem
   borrão nem cor intermediária na borda.
3. Todos os estados e quadros pedidos vieram, com os nomes pedidos.
4. As cores são as da paleta pedida.
5. A linha de origem veio, e o que é de terceiros diz de onde.
6. Nada é provisório.

Faltou um item: a peça volta à Arte com o que falta, anotado nos dois cards. Aceita a peça, a Engenharia Interna
integra, roda os testes do que mudou, reinicia o painel e põe no card a captura da tela, nas poses da seção
"Para capturar a tela" de `estudio/tema/LEIA-ME.md`. Não há crítico cego: card do estúdio não passa por ele. Defeito na
peça volta à Arte, que redesenha (nunca remenda); defeito de posição, tamanho, camada ou texto é da Engenharia Interna.
Look novo e gasto novo seguem esperando a palavra do dono.

## A dependência é um campo do card

- Quem espera outro setor escreve na descrição do card: `Depende de: <JOGO>-nn (Arte)`. Uma linha por dependência, com a
  chave do card de que depende e o setor dono.
- Enquanto a dependência não resolve, o card segue em "Em produção" com a linha anotada, ou vai para "Bloqueado"
  quando nada mais pode andar nele: aí o card diz o motivo e quem destrava.
- Resolveu: a linha sai do card e quem esperava é avisado no próprio card.

## O que o Destravador confere a cada ronda

Em todo card de "Bloqueado" e em todo card com `Depende de:`:

1. O bloqueio ainda vale? O card de que ele depende já chegou em "Na main · para você ver" ou "Concluído"?
2. A causa está escrita, e é a causa mesmo? Lê o card de que depende, não só o que espera.
3. Quem destrava está nomeado? Se é um setor, cobra o líder no card dono. Se é o dono do estúdio, a pergunta existe como
   card em "Perguntas para você", uma por card, com as opções?
4. O card está parado há 2 dias úteis sem motivo anotado? Aponta ao produtor do jogo.
5. Bloqueio que não vale mais: devolve o card para "Em produção" e avisa quem executa.

O Destravador não faz o trabalho do setor dono e não decide pelo dono do estúdio.

## Quem espera não fica parado

- Quem está esperando puxa o próximo card da trilha própria do setor. Um bloqueio nunca é motivo para a sessão parar.
- Setores que não dependem um do outro seguem sozinhos, cada um nas suas metas.
- Têm trilha própria permanente e seguem mesmo com os outros travados: Tecnologia, QA (a suíte), Build e Release,
  Conhecimento, P&D e Incubação e Engenharia Interna.
- A trilha própria tem passos: as rotinas de setor (`balance`, `marco`, `candidata`, `seguranca`, `piloto` e
  `suite`) estão nas rotinas da skill `estudio`. O achado de cada uma vira card (o da casa,
  só quando importa: `REGRAS.md`, "Execução mal sucedida vira tarefa de correção"); nenhuma escreve relatório em arquivo.
- Uma pergunta ao dono não trava o resto: vira card, e o trabalho que não depende da resposta continua.

## Onde isto está no painel

`organograma.toml` liga cada lista a uma etapa: "Caixa de entrada" e "A fazer (marco)" são a Entrada; "Em produção",
"Bloqueado" e "Perguntas para você" ficam em Em produção (com o motivo da espera anotado); "Portões e crítico" é a
etapa do QA; "Na main · para você ver" e "Concluído" são as duas últimas. "Recursos" e "Portfólio" não entram.

As regras do repositório de cada jogo (o `AGENTS.md` dele) vencem este arquivo quando divergem.

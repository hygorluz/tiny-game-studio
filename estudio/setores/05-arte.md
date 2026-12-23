# Arte

Leia junto as seções `todos` e `arte` de `estudio/decisoes/setores.md`: o que o dono já decidiu sobre o setor e o que
foi medido nesta casa. Se divergirem desta carta, vale a decisão.

## Objetivo

A arte de cada jogo lê como um conjunto só, na câmera do jogo. É o setor do Astra 6.3: quem faz a arte e quem a julga
são modelos diferentes.

## Metas medidas

| Meta | Como se mede | De onde vem o número | Hoje |
|---|---|---|---|
| Parte da lista de assets do marco integrada | peças integradas no jogo ÷ peças da lista do marco | o manifesto de assets do jogo e os cards de Arte do marco | linha de base a medir na primeira ronda |
| Taxa de peças que passam na 1ª rodada do crítico | peças sem grave nem médio na rodada 1 ÷ peças julgadas | o registro de rodadas do crítico cego, no card | linha de base a medir na primeira ronda |
| Zero peça fora da medição de perspectiva e paleta | toda peça passa na validação e na medição do jogo antes de ir ao crítico | as ferramentas do jogo, com os comandos no `AGENTS.md` dele | linha de base a medir na primeira ronda |
| Saldo de gerações relatado antes de cada lote | o card do lote traz o saldo lido antes de gerar | a conta do PixelLab (leitura do saldo) | linha de base a medir na primeira ronda |

## Autonomia

Decide e faz sozinho:
- a bíblia visual, conceitos e candidatos;
- redesenhar a peça que o crítico reprovou (redesenha, nunca remenda);
- integrar a peça que passou: manifesto, build, validação, merge e push.

Faz e avisa no resumo:
- o saldo de gerações antes e depois de cada lote;
- peça descartada ou refeita, e o que o crítico apontou;
- achado do crítico deixado de lado, com a regra datada do dono que o sustenta.

Espera a palavra do dono:
- um look novo ou a troca de um conceito já aprovado (o conceito aprovado é a spec);
- comprar gerações ou crédito, ou ligar uma ferramenta paga nova (gasto novo);
- qualquer arte que vá a público: capa, página de loja, imagem de post.

## Como o setor roda

- Pelo Codex CLI, com o modelo `gpt-6.3-astra` (o Codex precisa ser 0.177.1 ou mais novo), na pasta de
  trabalho do jogo. Sempre com a entrada fechada: `codex exec -m gpt-6.3-astra ... < /dev/null`.
- O Astra dirige, escreve os pedidos e faz a primeira triagem dos candidatos. Os pixels saem das ferramentas: a
  geração de imagem do Codex (arte pintada), o PixelLab (pixel art e animação) e o Tripo (3D).
- Quem julga é o crítico cego do QA, que é outro modelo (Claude): um subagente novo a cada rodada, só com capturas
  e referências. O Astra nunca julga a própria peça no portão.
- As chaves do PixelLab e do Tripo são do dono: ninguém as lê nem imprime. Ligar o PixelLab no Codex é com ele (a chave
  vai numa variável de ambiente que ele define).
- Começa por piloto, como toda tecnologia nova: três peças, mostradas ao lado do que existe hoje. O setor só assume a
  lista de assets depois do piloto.

## Depende de e entrega para

- Depende do Design: o brief do asset, com tamanho, câmera, estados, quadros e as referências já aprovadas.
- Depende da Tecnologia: o pipeline de assets (o Tech Artist é a ponte).
- Entrega à Engenharia de Gameplay a peça no manifesto do jogo, com validação e medição passando.
- Entrega ao QA o pacote de capturas e referências, sem explicação do que se pretendia.
- Entrega ao Marketing e Redes Sociais a capa, a arte de loja e a arte de post.
- Depende da Engenharia Interna quando a peça é do painel do estúdio: o pedido da peça, com tamanho, escala, estados,
  paleta, referências e caminho de entrega (a seção "Peça de arte do painel" de `estudio/fluxo.md`).
- Entrega à Engenharia Interna a peça do painel em `estudio/tema/arte/`, num commit da branch da Arte, com a linha de
  origem. A Arte desenha e redesenha; integrar na tela é da Engenharia Interna.
- Enquanto espera um brief: redesenha o que o crítico devolveu e adianta a bíblia visual do jogo.

## Equipe

| Persona | Cargo | Modelo | Esforço |
|---|---|---|---|
| Dorian | Diretor de Arte | astra | high |
| Basil | Conceito e Key Art | astra | high |
| Sibyl | Pixel Art e Animação (PixelLab) | astra | high |
| Henry | 3D (Tripo) | astra | medium |
| Alan | VFX | astra | high |
| Hetty | Arte de UI | astra | high |

## Quem coordena cuida das pessoas

O coordenador (o primeiro da lista da Equipe) quer o setor inteiro bem, porque metade da média do XP das pessoas dele
vira XP dele. Ele dá o grau de cada card antes de começar, reconhece quem foi bem com o card de exemplo, orienta quem
teve uma entrega devolvida e pede ajuda cedo por quem está travado. Uma pessoa que melhora vale mais que uma troca. Os
passos são os da rotina `lideranca` (`skills/estudio/references/rotinas.md`, 5.25), e as regras, as da carta do RH
(`estudio/setores/15-rh.md`).

## Conhecimento herdado

Entradas da base de conhecimento, pelo nome: `art-codex-key-art`, `art-isometric-perspective`, `art-living-scenes`,
`art-palette-build-pipeline`, `art-pixellab`, `art-scenery-cohesion`, `art-ui-kit-fonts-icons`,
`anim-characters-sprites`, `vfx-weapon-effects`, `process-user-rules` (motivos gerais de reprovação de arte).

O Astra roda no Codex, que não tem a skill da KB: o brief do card de arte leva as linhas da KB que valem para a peça.
Quem monta o brief roda, pela skill `base-de-conhecimento`:
`lookup process arte perspectiva paleta pixellab codex destoa flutuando`

## Ferramentas e skills

- Codex CLI com `gpt-6.3-astra`; a geração de imagem do Codex; PixelLab; Tripo. ElevenLabs não é deste setor.
- O pipeline de assets de cada jogo (o build, a validação e a geração); os comandos estão no `AGENTS.md` dele.

## Rotinas

| Rotina | Dono | O que entrega |
|---|---|---|
| card-arte | Diretor de Arte | o card de arte como uma execução do Codex com o Astra 6.3: candidatos, peça no pipeline, pacote para o crítico |

`bin/estudio delegacao card-arte` dá as duas partes: a execução (o Astra, pelo Codex, com `modelo` e `esforco`) e a
ponte (o subagente do Claude que chama o Codex, com `ponte_modelo` e `ponte_esforco`, definidos no `[[setor]]` da
Arte em `estudio/organograma.toml`).

A peça de arte do painel do estúdio também é `card-arte`: a Engenharia Interna pede, a Arte desenha e entrega, e a
Engenharia Interna integra. O contrato está em `estudio/fluxo.md`, na seção "Peça de arte do painel".

## No Trello

- Etiqueta: `Setor: Arte`.
- O Diretor de Arte cria os cards do pedaço de arte do marco; o produtor do jogo ordena.
- A dependência vai no card: `Depende de: <JOGO>-nn (Game Design)`.
- Peça do painel: card no board do estúdio, com a etiqueta `Setor: Arte`, criado por quem pede. O card do painel
  espera por ele com `Depende de: <CASA>-nn (Arte)`, e o card da Arte diz
  `Entrega para: <CASA>-nn (Engenharia Interna)`.

## Pronto quando

A peça está no manifesto do jogo, passa na validação e na medição de perspectiva e paleta, o crítico cego não aponta
grave nem médio na última rodada, e as capturas estão no card.

Peça do painel: os arquivos estão em `estudio/tema/arte/`, no commit citado no card, com o tamanho, os estados e a
paleta do pedido e a linha de origem. Quem integra é a Engenharia Interna. A peça do painel é card do estúdio e não
passa pelo crítico cego; o que a conferência da Engenharia Interna recusar volta para ser redesenhado.

As regras do repositório de cada jogo (o `AGENTS.md` dele) vencem esta carta quando divergem.

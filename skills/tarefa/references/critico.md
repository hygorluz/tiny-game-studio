# Crítico cego no estúdio

Quem fez sabe o que quis fazer e enxerga essa intenção no resultado. O crítico não sabe: vê só as capturas e as
referências, como o jogador. O protocolo é o da skill `game-request`, e o texto que o crítico recebe é o
`critic.md` dela, **palavra por palavra**. Este arquivo diz só o que o estúdio fixa por cima.

## Quando

- Em todo card que muda o que o jogador vê: arte, mapa, cenário, VFX, UI, animação, câmera.
- **Não** em protótipo, mockup ou conceito feito para ele escolher uma direção: o
  crítico começa quando a direção está definida, na construção. Os portões que não custam tokens continuam.
- Depois dos portões de máquina e antes da main. Na resposta a uma reprovação dele, no mesmo ponto, com as
  mesmas poses.
- Não roda em mudança que não altera pixel (lógica, números, dados). Som não tem crítico visual: ele julga de
  ouvido numa página de escuta.
- **Não** em card do estúdio (`<CASA>-nn`), nem quando muda a cara do painel ou a arte dele: os portões dele são os testes
  rápidos do que a mudança toca, o painel reiniciado e aberto sem erro, e uma captura quando muda a tela. Os cards dos jogos
  continuam com o crítico.

## Quem

- Um subagente **novo** a cada rodada, do tipo geral. Nunca um fork (herda o código e o raciocínio), nunca a
  continuação de um crítico anterior (lembra da rodada dele).
- Modelo e esforço de `bin/estudio delegacao critico`, nos parâmetros `model` e `effort`, com a descrição
  começando por `critico` e terminando em quem julga, entre parênteses (`critico <CHAVE> r<N> (Dupin)`): o gancho
  recusa o crítico sem nome e o crítico em card do estúdio. Nunca mais barato que o de quem fez.
- **Nunca o modelo da Arte.** Quem desenhou não julga: modelo diferente de quem fez é o que dá valor ao
  laudo.
- Se você é um subagente e não pode abrir outro: monte o pacote, preencha o prompt, e devolva em
  PRÓXIMO "crítico <CHAVE> rodada <N>: <caminho do prompt.md>". O Gerente abre o crítico com o texto daquele
  arquivo e **nada mais**, e devolve o laudo a você por mensagem.

## O que ele recebe, e só isto

O `critic.md` da `game-request` com todos os campos que ele tem preenchidos: as capturas, as referências (caminho absoluto
e, se ele pedir, o papel de cada uma em uma linha), as **regras da casa** do jogo coladas palavra por palavra e, se ele tiver
o campo, a pasta de trabalho dele (`work/` da rodada).

- Regras da casa: a seção do `AGENTS.md` do jogo sobre o que o jogador vê. Jogo sem essa seção: cole as linhas de `rules`
  sobre o que se vê que o lookup da base trouxe, e deixe em PRÓXIMO um card para o jogo ganhar a seção.
- **A regra da cor**, de todo jogo (`REGRAS.md`): no fim do bloco das regras da
  casa, cole também esta linha, palavra por palavra, sempre que as regras do jogo ou o próprio `critic.md` ainda não a trazem:

  > O que a cor diz também é dito por forma, ícone ou texto: raridade, time, dano e cura, aviso de erro, estado de
  > um botão. Uma diferença que só a cor mostra (vermelho e verde, vermelho e marrom, azul e roxo, verde e amarelo)
  > quebra esta regra.

  Apontamento dela numa tela que já existia e que o card não tocou fica posto de lado, listado: as telas que já
  existem não são refeitas por causa dela (`$CASA/estudio/decisoes.md`). Na tela nova ou refeita, segura o card
  como qualquer outro.
- Nunca: o que é a mudança, por quê, o que se pretende, o que foi consertado, laudos anteriores, caminhos de
  código, a sua opinião sobre as imagens, o brief do card.

## O pacote

O da `game-request`, tirado do jogo de verdade no tamanho do alvo: 4 a 6 poses, cada uma com o recorte 2x do que mudou;
para o que se move, os quadros em sequência que ela pede; UI na menor e na maior
janela e na língua de textos mais longos; as referências (o conceito aprovado, o que havia no commit base, os
vizinhos aprovados). **Uma rodada do jogo dá o pacote inteiro.** As mesmas poses em toda rodada, e a lista delas
escrita no brief. Tudo numa pasta só, `<CHAVE>/critic/`, no scratchpad da sessão, nunca no repositório do jogo. Mantenha
a rodada em 12 a 16 imagens.

Captura é rodada pesada: `bin/estudio trava pegar captura --dono <CHAVE>` antes, soltar depois.

## O laço

- Toda rodada julga tudo de novo. Defeito que volta conta de novo: ache o que o trouxe antes de seguir.
- **Sem teto de rodadas.** O laço acaba em um de dois lugares:
  - **na barra:** a última rodada não tem grave nem médio;
  - **travado:** o mesmo grave sobrevive a 3 rodadas de consertos diferentes, ou o conserto pede uma decisão
    dele (uma regra, um orçamento, uma ferramenta que não consegue). Aí ele recebe a lista do que resta e o
    registro das rodadas, dito com todas as letras que não está pronto e por quê.
- A opinião de quem fez **nunca** encerra o laço.
- Apontamento que parece errado: confira na captura por outro caminho. Se o crítico errou, anote com a prova;
  não descarte calado.
- Um apontamento só é posto de lado por **decisão datada dele** ou pela referência aprovada ("mantido: ele
  decidiu <o quê>, <data>"). A intenção de quem fez não é motivo. Todo apontamento posto de lado
  vai listado na página de revisão.
- **O laudo se grava no minuto em que chega**, antes de qualquer conserto e de responder a quem quer que seja. Na conversa
  ele se perde se você cair, e quem vier depois refaz a rodada. Dois lugares, nesta ordem:
  1. `bin/estudio retomada <CHAVE> --texto "…"`: a rodada, o commit capturado, o veredito, cada grave e cada médio em uma linha, e
     onde está o laudo inteiro;
  2. o brief: a linha da rodada na tabela RODADAS e o laudo inteiro embaixo, como veio.
- Registre cada rodada: `| rodada | commit | graves | médios | menores | o que mudou desde a anterior |`. O
  registro vai para a página de revisão e para o brief.
- **A rodada vale para o commit capturado.** Mudou depois algo que o jogador vê (um conserto, ou a main que você
  trouxe), a última rodada não vale mais: rodada nova, com as mesmas poses.
- Passar no crítico não é a aprovação dele. No estúdio, é o que libera a main; ele vê depois e o que ele
  reprovar vira card, regra datada e item das regras da casa.

## O laudo no livro

É o que o gancho confere no merge e no push na main do jogo. Um dos dois, por card, no commit que entra:

- **Laudo:** `bin/estudio critico registrar <CHAVE> --commit <sha capturado> --rodada N --graves N --medios N --critico <quem julgou> --fez
  <quem construiu> --por <quem registra>`, em toda rodada, também na reprovada. Quem construiu não registra: devolve o laudo em
  PRÓXIMO, e a rotina `registro` o grava. O apontamento posto de lado por decisão datada dele não entra na conta.
- **Dispensa**, para o que o jogador não vê (lógica, números, dados): `bin/estudio critico dispensar
  <CHAVE> --commit <sha> --motivo "<o que mudou e por que não se vê>" --por <você>`. Também quando a main trouxe mudança de outro card fora
  do que as poses mostram. O motivo fica no livro e na nota do card. Card com o último laudo reprovado não se dispensa.

O que só mexe fora do jogo (a lista está no `estudio/fluxo.md`) não pede nada, com ou sem card. Trabalho sem card: a sigla do
jogo no lugar da chave, e o `--por` da dispensa é opcional. A recusa diz o que falta e o comando.
`bin/estudio critico listar <CHAVE>` mostra os registros.

## Limpeza

A da `game-request`, inteira: entre as rodadas, apague `raw/`, `work/` e o `prompt.md` da rodada, e a
rodada anterior quando a nova estiver montada; no fim, a pasta `<CHAVE>/critic/` toda, a pasta de trabalho do commit
base e a branch dela. Só o que este laço criou, pelo caminho exato. Confira e diga no relato.

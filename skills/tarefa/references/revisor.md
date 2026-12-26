# Revisor de código no estúdio

Quem escreveu o código sabe o que quis fazer e lê essa intenção no diff. O revisor não sabe: lê só o diff e as
regras do motor, como o crítico cego vê só as capturas. O revisor
entra **só no card que mexe em save, rede ou economia**, onde um erro custa mais (save perdido, trapaça, economia
quebrada), e começa como **piloto em 3 cards**, medindo os tokens e o que ele achou que os testes não acharam.
Depois do piloto, o dono decide se fica, se cresce para todo card que não muda pixel ou se sai.

## Quando

- No card cujo diff ou cujo brief mexe em uma destas áreas:
  - **save**: gravar, carregar, migrar ou validar o arquivo do jogador (no Godot: `FileAccess`, `ConfigFile`,
    `ResourceSaver`, `ResourceLoader` sobre `user://`, `var_to_bytes` e `bytes_to_var`, `JSON.parse_string` de um
    arquivo);
  - **rede**: o que vai ou vem de outra máquina (`multiplayer`, `@rpc`, `ENetMultiplayerPeer`, `WebSocketPeer`,
    `HTTPRequest`, `PacketPeer`, `StreamPeer`, lobby, sincronia de estado);
  - **economia**: o que o jogador ganha, gasta ou troca (ouro, preço, custo, loot, XP, recompensa, loja, item que
    se vende) e a fórmula ou a tabela desses números.
- **Na dúvida, entra.** Quem decide é o brief: a linha do revisor vai no VERIFICATION, com a área e os arquivos.
- Depois dos portões de máquina, que já passaram, e antes da main. No card que também muda pixel, roda ao lado do
  crítico cego, cada um com o seu pacote.
- Não entra: no card que não toca nenhuma das três áreas, no card do board do estúdio, no protótipo ou mockup
  feito para ele escolher uma direção.

## Quem

- Um subagente **novo** a cada rodada, do tipo geral. Nunca um fork (herda o raciocínio de quem escreveu), nunca a
  continuação de um revisor anterior, nunca quem escreveu.
- Modelo e esforço de `bin/estudio delegacao revisor`, nos parâmetros `model` e
  `effort`, com a descrição começando por `revisor` e terminando em quem revisa, entre parênteses
  (`revisor <CHAVE> r<N> (Dupin)`): o gancho recusa o revisor sem nome. Nunca o modelo de emergência, que é só da rotina
  `emergencia`; nunca um modelo mais barato que o de quem escreveu.
- Se você é um subagente e não pode abrir outro: monte a pasta e o prompt e devolva em PRÓXIMO
  "revisor <CHAVE> rodada <N>: <caminho do prompt.md>". O Gerente abre o revisor com o texto daquele arquivo e
  **nada mais**, e devolve o laudo a você por mensagem.

## O que ele recebe, e só isto

Uma pasta `<CHAVE>/revisor/` no scratchpad da sessão, nunca no repositório do jogo:

- `diff.patch`: `git diff -W <commit base>...HEAD -- <arquivos de código e de teste>` da branch do card. O `-W`
  traz a função inteira em volta de cada mudança. Sem assets binários e sem a mensagem do commit (`git diff`, não
  `git log -p` nem `git format-patch`).
- `regras.md`: as linhas `rules` da entrada do motor na base de conhecimento (`godot-gdscript-gotchas` no Godot),
  coladas palavra por palavra, e a seção de regras de código do `AGENTS.md` do jogo, se ele tiver uma.
- O prompt abaixo, com os caminhos preenchidos, e a pasta de trabalho dele (`work/` da rodada).

Nunca: o card, o brief, o que se pretendia, por quê, o que já foi consertado, laudos anteriores, a mensagem do
commit, o resultado dos testes, a sua opinião sobre o código.

## O prompt, palavra por palavra

> Você é um revisor de código. Você não escreveu este código e não sabe por que ele mudou: julgue só o que está
> escrito. Leia `<caminho do diff.patch>` (a mudança, com as funções inteiras em volta) e `<caminho do regras.md>`
> (as regras do motor e da casa). Não leia nenhum outro arquivo, não rode o jogo, não abra outro subagente.
> Trabalhe só em `<caminho de work/>`.
>
> Procure os defeitos que um teste que passou deixaria passar: caminho de erro sem tratamento; valor lido sem
> validar; arquivo truncado, adulterado ou de outra versão; ordem de gravação que perde dados se o jogo fechar no
> meio; o que um lado da rede decide sozinho e o outro aceita sem conferir; mensagem fora de ordem, repetida ou
> perdida; número sem teto, negativo ou dividido por zero; arredondamento que cria ou some com valor; item ou moeda
> duplicados; regra do motor violada.
>
> Para cada defeito: a gravidade, o arquivo e a linha (do lado novo do diff), o caminho que leva a ele (a entrada,
> os passos e o que acontece) e um teste que o mostraria (o que chamar, com que valor, o que esperar).
>
> Gravidade:
> - grave: perde ou corrompe o save do jogador, deixa trapacear ou dessincronizar na rede, quebra a economia
>   (moeda ou item criado do nada, preço negativo, valor sem teto) ou derruba o jogo;
> - médio: defeito real num caso que acontece (fechar o jogo no meio, arquivo de outra versão, conexão que cai,
>   valor no limite) ou regra do motor violada com efeito no jogo;
> - menor: o resto (nome, estilo, legibilidade, um caso que não acontece).
>
> Não invente defeito para ter o que dizer: "nenhum grave nem médio" é uma resposta válida. Não proponha
> refatoração sem defeito.
>
> Responda nesta ordem: uma linha de veredito (`grave: n · médio: n · menor: n`); os defeitos, do mais grave ao
> menos grave, um por bloco; e, uma linha cada, o que você não conseguiu julgar só com o diff.

## O laço

- **Grave ou médio volta para conserto**, como no crítico. Cada grave e cada médio aceito ganha um **teste que
  falhava** antes do conserto e passa depois: é a prova de que o defeito existia e de que os testes que já
  passavam não o pegavam.
- Apontamento que você acha errado só fica de lado com prova (um teste que percorre o caminho descrito e mostra
  que o defeito não acontece, citado no card) ou com decisão datada dele, e fica listado. Quem escreveu nunca
  descarta um apontamento pelo próprio julgamento.
- Rodada nova, com revisor novo, sobre o diff novo. **Sem teto de rodadas.** O laço acaba na barra (nenhum grave
  nem médio) ou travado: o mesmo grave sobrevive a 3 consertos diferentes, ou o conserto pede uma decisão dele.
  Travou: o card vai para "Bloqueado" (ou nasce a pergunta em "Perguntas para você"), dito com todas as letras
  que não está pronto.
- **O laudo se grava no minuto em que chega**, antes de qualquer conserto e de responder a quem quer que seja. Na conversa
  ele se perde se você cair. Dois lugares, nesta ordem:
  1. `bin/estudio retomada <CHAVE> --texto "…"`: a rodada, o commit revisado, o veredito, cada grave e cada médio em uma linha, e
     onde está o laudo inteiro;
  2. o brief: a linha da rodada na tabela RODADAS e o laudo inteiro embaixo, como veio.
- **A rodada vale para o commit revisado.** Anote o commit na linha da rodada. Mudou depois o código de save, rede
  ou economia (inclusive ao trazer a main), rodada nova.

## O piloto: 3 cards

Cada card do piloto fecha com uma linha só, medida:

`Piloto do revisor · <CHAVE> · commit <hash> · rodadas: <n> · tokens: <soma das rodadas> · achados: <g> grave, <m> médio, <k> menor · confirmados por teste que falhava: <c> · refutados com prova: <f> · não julgados: <x>`

- **Tokens:** o total que o resultado de cada subagente revisor informa, ou a linha dele na aba Consumo do painel,
  somado sobre as rodadas. Faltou o número: "não medido", nunca de cabeça.
- **Confirmados** são o que o revisor achou e os testes não acharam: os portões de máquina já tinham passado
  quando ele leu o diff.
- A linha vai no comentário "Na main" do card e no RESUMO do worker, como `PILOTO DO REVISOR: <linha>`. O Gerente
  a manda à rotina `registro-estudio`, que a comenta no card do piloto ("Piloto do revisor de código", na lista
  "Serviços compartilhados" do board do estúdio). Setor de jogo não escreve no board do estúdio.
- **No terceiro card**, o Gerente abre a pergunta em "Perguntas para você", pela `registro-estudio`: fica (só save,
  rede e economia), cresce (todo card que não muda pixel) ou sai. Vão juntas as três linhas, a soma dos tokens e a
  dos confirmados, e a recomendação. Até a resposta, o portão continua valendo.

## Limpeza

Entre as rodadas, apague `work/` e o `prompt.md` da rodada; no fim, a pasta `revisor/` inteira, sempre pelo
caminho exato, só o que este laço criou. Confira e diga: a pasta `revisor/` não existe mais e o `git status` da
sua pasta não tem nada do revisor.

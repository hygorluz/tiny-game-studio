# Tema do painel: o estúdio em pixel art

A cara do painel: um prédio em pixel art, com os times de cada jogo à vista. O painel em si é o de `painel/`:
esta pasta só troca a aparência e acrescenta o que é de um estúdio de jogos. Vale com qualquer número de jogos, com ou sem
capa, e com qualquer equipe, com ou sem figura.

## Como o painel liga o tema

- O servidor (`painel/servidor.py`) olha se existe `<EMPRESA_HOME>/tema/tema.js`. Se existe, entrega esta pasta em
  `/tema/...` e acrescenta à página, na hora de servir, a folha de estilo e o script daqui. Sem a pasta, a página é a
  simples.
- `/api/estado` ganha `jogos` (estágio, marco, progresso, o que espera o dono e o **time** de cada jogo) e `tema`.
- A página do painel tem só os ganchos: `instalarTema({cena, estado, rosto, avatar, mini, focar})`. O tema desenha a
  cena no lugar do escritório simples da página e reaproveita o resto (lateral, gavetas, avisos, passagem de turno).
- O nome que a casa dá a uma parte do painel também é gancho: `fora` ("Fora do estúdio", no consumo) e `kb` ("Base de
  conhecimento", no indicador do topo e no título da aba Empresa). Sem o gancho, a página diz o nome de fábrica.
- Só são entregues arquivos de tipo conhecido (js, css, json, png, jpg, ttf, woff2, txt). Este texto e o brief não saem.

## O que há aqui

| Arquivo | O que é |
|---|---|
| `tema.js` | a cena (salas, mesas, bonecos que andam, rótulos, câmera), as faixas dos times, a lente do time e da sala, a aba Jogos |
| `ambiente.js` | a vida das salas: as luzes, as telas e o fogo que se mexem por cima da pintura |
| `tema.css` | a pele: paleta, letra, bordas, a lateral, as gavetas, a folha de passagem |
| `cara.css` | a cara nova: a base de estilo e as telas que já passaram para ela. As peças prontas (cartão, botão, etiqueta, barra, seletor, retrato) e como ligar outra tela estão no alto do arquivo |
| `cara-lateral.css` | a coluna da direita na cara nova: Agora, Cards, Feed, Relatório, Consumo, Empresa, a lista da sala ou do time, as fichas, a folha da mesa, os avisos do canto e as dicas. Usa as medidas e as cores do `cara.css` |
| `cara-tela.css` | a mesma cara em volta da cena: a barra de cima, as faixas dos times, os quadros ao lado do prédio, as abas Jogos, Perguntas e Gerente, e o rodapé. Nada dela entra na cena, que segue com a fonte de pixel |
| `arte/estudio.png` | a pintura do prédio (755x443, mostrada a 2x) |
| `arte/frente.png` | os móveis que passam na frente dos bonecos: o balcão da recepção, as quatro plantas do corredor do meio, o balcão e o estar do café (mesmo tamanho da pintura, o resto transparente) |
| `arte/paredes.png` | as paredes que passam na frente dos bonecos: as muretas da frente das salas, com o batente da porta, e as vergas das portas do fundo (mesmo tamanho da pintura, o resto transparente) |
| `arte/porta-entrada.png` | a folha da porta de entrada em três quadros de 26x36, lado a lado: fechada, meio aberta, aberta |
| `arte/vidro.png` | a frente de vidro da Direção, a parte fixa (caixilho, montantes, vidros dos lados e trilho), na frente de quem está na sala (mesmo tamanho da pintura; o vidro é translúcido, o resto transparente) |
| `arte/porta.png` | as duas folhas da porta de vidro da Direção, que o `tema.js` recorta (`VIDRO.folhas`) e corre para os lados |
| `arte/ala.png` | a ala nova à direita com a sala do CEO (150x443, mostrada a 2x): trono, estrado, mesa grande, passadeira |
| `arte/ala-frente.png` | a mesa do CEO e o que está nela, recortados da `ala.png` (mesmo tamanho, o resto transparente) |
| `arte/passagem-ala.png` | a passagem do corredor do Café à ala do CEO: um remendo de 64x68 na emenda das duas pinturas (canto em x 744, y 182), que só aparece com a ala |
| `arte/passagem-ala-frente.png` | o candelabro e o vaso dessa peça, que ficam na frente de quem passa (mesmo tamanho, o resto transparente) |
| `arte/rei.png` | a figura padrão do CEO, sentado (20x30, do tamanho dos outros bonecos): a mesa da Direção, quando a sala dele não aparece, o retrato e as listas |
| `arte/rei-trono.png` | a mesma figura no trono, de corpo inteiro (60x72), com o mesmo rosto do `rei.png` |
| `arte/jogos/*.png` | a capa de cada jogo (180x144), em pixels: a faixa do time e a luz atrás do quadro |
| `arte/jogos/*-grande.webp` | a mesma capa em alta (900x720), que o `capa_grande` do jogo aponta: a aba Jogos e os quadros ao lado do prédio. Sem ela, vale a de 180x144 |
| `arte/retratos/` | os retratos em 3D, um por pessoa: `<chave>.webp`, 256x256, de fundo transparente, e o `manifesto.json` com a chave de quem tem. Como se põem: "Os retratos em 3D" |
| `fontes/` | Pixel Operator Bold e a licença dela |

## Quem aparece com que nome

Cada boneco tem um primeiro nome comum no Brasil, que combina com a figura. Antes deles, por algumas horas do
mesmo dia, valeram nomes tirados da figura. O nome vem de `personagem`, no `estudio/organograma.toml`, e só
dali: trocar um é trocar essa linha, até 12 letras, sem repetir, sem parecer com outro e sem ser igual a uma chave. A
chave (`carmilla`, `fritz`...) e o nome interno ficam: são eles que as cartas, as regras, a delegação, o XP e os eventos
escrevem. O painel escreve o nome na hora de mostrar, então o que já aconteceu também sai com o nome novo; ficam com o
nome da época os relatórios de dias passados, que são gravados prontos, e os títulos e comentários do Trello.

Quem tem figura própria em `arte/personagens/<chave>.png` aparece com ela no lugar do boneco: pixel a pixel, no meio do
quadro de 20x30 do boneco, com os pés na linha dos pés dele, e o rosto das listas sai do alto do sprite. É um quadro só,
quase sempre de frente: andando, ele dá o passo do EST-nn (abaixo, em "Como os bonecos andam"); sentado, o alto da cabeça
fica a 2 px do topo, para o rosto passar do monitor. O sprite cabe sem escala até 20x28, e desde o EST-nn nenhum passa
disso (o teste que não veio nesta cópia confere).

Não há lista de quem tem figura: a página pede o arquivo pela chave de cada pessoa que o painel mostra
(`pedirFigura` no `tema.js`). Quem não tem arquivo fica com o boneco desenhado pelo código, só ela, e a página avisa no
console; os freelas nem pedem. Até a primeira leva responder todos são o boneco, para a troca na tela ser uma só (`ELENCO`).
Nesta casa todos têm a sua, e o teste que não veio nesta cópia recusa funcionário sem figura.

## Quem é do time de um jogo

O produtor do jogo, mais quem é dono ou responsável por um card aberto dele, mais quem está num card dele agora
(`painel/jogos.py`, `times`). Uma pessoa pode estar em dois times. Quem não tem card de jogo nenhum aparece em
"sem jogo agora".

A faixa fica acesa com alguém trabalhando num card do jogo (`ativos`) **ou com um teste dele na máquina** (`testes`): o
programa de segundo plano que segue depois que quem o abriu encerrou o turno. O servidor lê a cada 5 s (20 s no Windows) as travas de uso da
máquina e a fila delas (`painel/rodando.py`) e só conta programa vivo: a trava com prazo longo e sem programa não acende nada, e
as de card (`card-...`) e da main (`main-...`) não entram. Os testes têm conta própria ("1 teste rodando · 2 na fila") e não somam em
"trabalhando": quem encerrou o turno não está trabalhando, e quem segue vivo já foi contado. O triângulo é quem roda; a ampulheta e
a borda tracejada, quem espera a vez. Onde a faixa não tem lugar para o nome e a frase, eles estão na dica, na aba Jogos e no time aberto.

## Como os bonecos andam

- O chão em que se pode pisar é o mapa `PISOS` do `tema.js` (os corredores e o piso de cada sala), ligado pelas
  `PORTAS`. Um teste que não veio nesta cópia anda toda rota entre os lugares da cena, de 4 em 4 px, e reprova
  o passo fora desse chão, na mesa de outra pessoa, na folha da porta de entrada ou abaixo do pé do prédio.
- **As paredes**: toda sala tem parede
  em volta e uma porta. Na frente das salas de cima e das do meio há uma mureta de 9 px da pintura (`MURETA`) com uma
  abertura de porta; no fundo das do meio e das de baixo, um vão com verga e batente (`PASSAGEM`). A mureta e a verga estão na
  `arte/paredes.png` e passam na frente de quem está atrás delas. No Áudio e no QA a porta fica na divisória do corredor
  ao lado (`LIGACAO`). `PAREDES` é onde cada parede pisa: um teste que não veio nesta cópia confere cada uma com a pintura e
  reprova qualquer rota que pise numa delas. Parede que muda na pintura muda também ali.
- Corredor de cima: a pista de trás (`Y.B`), rente às salas, vai da divisória da recepção à do café; a da frente (`Y.C`)
  passa na frente dos balcões, de ponta a ponta. A Direção dá na recepção: por trás do balcão (`Y.R`) e pelo vão ao lado
  dele (`VAO_REC`). O Conhecimento dá no café, entre o balcão e o sofá. Corredor do meio: `Y.M`.
- Do corredor de cima ao do meio, e de volta, só se passa pelos dois corredores de ligação, ao lado do Áudio e ao lado do
  QA. Ninguém corta a sala de outro setor.
- Quem chega depois que o painel abriu, e quem vai embora, passa pela porta de entrada (`ENTRADA`, `arte/porta-entrada.png`):
  sai de trás da folha fechada, que abre em 0,3 s, e some só quando ela fecha. Quem passa na frente não a abre. A
  borda de baixo do prédio não é saída.
- A porta de vidro da Direção abre só para quem vai passar por ela: a 52 px do trilho as duas folhas correm 23 px
  da pintura para os lados (0,3 s) e fecham 0,25 s depois que a pessoa passou (`precisaDaPorta` e `moverPorta` no
  `tema.js`). Quem anda por perto, dentro ou fora, não a abre. O vidro e as folhas ficam na frente de quem está na sala e
  atrás de quem está no corredor. Um teste que não veio nesta cópia anda cada entrada e cada saída, quadro a quadro.
- Do prédio à ala do CEO se vai pela passagem no fim do corredor do Café, pela pista da frente, até a
  passadeira. A peça da passagem só aparece com a ala; sem ela, a parede do prédio fica inteira. Ninguém some no
  caminho, e a borda de baixo da ala não é entrada. Se a janela encolhe e a ala some, quem estava nela continua do
  fim do corredor do Café.
- As mesas começam depois do corredor da porta, que fica livre de ponta a ponta. Da mesa ao corredor, o
  boneco sai por trás da cadeira até o vão ao lado da mesa e anda pela linha da sala, sem atravessar a mesa do vizinho.
- Quem anda ou para na frente das mesas fica a 32 px delas (`DIANTE`): a cabeça de quem está de pé não cobre o rosto
  de quem está sentado. Com duas filas, anda-se entre elas. Na sala de baixo de uma fila só, a fila fica no fundo, para sobrar esse chão na frente.
- Quando alguém entra numa sala ou sai dela, as mesas se rearrumam sem embaralhar (`manter`): cada um fica com o lugar
  novo mais perto do dele, na mesma fila e na mesma ordem, e a mesa desliza até lá em 0,6 s (`MESA_DESLIZA`), com quem
  está sentado nela. A mesa de quem chega aparece no lugar dela quando as outras acabam de deslizar; só quem está de
  pé anda.
- Até 8 pessoas por sala (4 por fila) há vão entre as mesas; acima disso elas se encostam.
- Na fila de salas de baixo, a frente da sala é a borda da cena, e não um corredor. Com cinco ou mais, as duas filas ficam
  mais no alto que nas outras salas: os nomes da fila da frente vão até a parede de fora, e a bandeira do card,
  rente a eles, fica abaixo do queixo de quem senta ali. Um teste que não veio nesta cópia mede isso nas cinco salas.
- Um setor pode ter um anexo (`anexo = [linha, coluna]` no organograma): a sala vaga passa a ser dele, com a placa
  "anexo". A Engenharia Interna é a primeira. As mesas se dividem pelo sub-setor de cada pessoa
  (`subsetores` do setor diz a sala de cada um); os freelas vão para a sala mais vazia. Na fila de baixo cabem quatro
  mesas numa fila por sala: a Engenharia Interna tem quatro no anexo e cinco na sala, em duas filas; a
  mesa de um sub-setor ainda sem pessoa fica vazia, com a plaquinha, só onde sobra lugar.
  Na sala de uma fila, as mesas com plaquinha se espalham pela fila, com as dos freelas entre elas: a plaquinha é mais
  larga que o passo das mesas e, encostada na vizinha, já não diz de quem é.
- A plaquinha do sub-setor fica na parede, sobre a mesa de quem é dele, acima da bandeira do card, com a letra da
  cena em âmbar (`.placa-sub`). Sala com duas filas não tem plaquinha: a parede é das bandeiras e dos nomes da fila
  do fundo. Em qualquer sala, a lista da lateral diz o sub-setor de cada pessoa.
- A bandeira do card fica entre as paredes da sala. Quatro pessoas com chave de três dígitos e "+2" pedem 372 px, e
  a sala tem 286 (o anexo, 278): `caberNaSala` tira, nesta ordem, palavras da frase já cortada de quem está sem card (ficam duas enquanto der, depois uma), 2 px de
  cada borda, palavras da frase que cabia inteira, o "+N" da bandeira, que desce para a frente da mesa da pessoa, e só então a última palavra de quem está sem
  card, que vira "…". A chave nunca é cortada. Na fila do fundo de uma
  sala de duas filas o "+N" não desce: ali passam as bandeiras da fila da frente.
  Se nem assim cabem, como quatro chaves de três dígitos no QA (284 px para 220), uma sim, uma não sobe 26 px
  (`emDuasAlturas`): fica na parede livre, abaixo da placa da sala, e a ponta vira um fio que desce até a pessoa
  entre as bandeiras de baixo. Só na sala sem plaquinha e de uma fila: nas outras, esse lugar é da plaquinha ou do rosto de quem está atrás.
- O balão de quem está sem card diz algo que se entende sozinho: `fraseCurta` para numa palavra que diz algo, nunca em
  artigo, preposição ou número sem o nome do que conta. Quando não cabe, nesta ordem: a forma curta de uma frase fixa do painel (`CURTAS`),
  o arquivo só pelo nome, sem a pasta, e a frase sem os artigos. O texto tem até 138 px; vai a 160 (`LARGURA_MAXIMA`), só
  numa sala, quando sobraria uma palavra só. Frase fixa nova em `painel/textos.py` que fique só com o verbo ganha a forma curta
  aqui: um teste que não veio nesta cópia acusa. Nenhuma começa com "Vendo", que solto se lê como quem vende, e um código
  ("d03a…", "EST…") nunca é cortado no meio. Na sala cheia, a frase que cabia inteira é a última a perder palavras, e o lugar
  que sobra volta para quem perdeu mais: nenhum balão cresce à custa de uma frase inteira. A frase inteira está na lista da sala e na ficha.
- Os nomes também ficam entre as paredes da sala, pela mesma `entreAsParedes` das bandeiras: `linhasDaSala` os põe
  numa linha, ou em duas quando não cabem, na divisão que menos tira cada nome de baixo do próprio boneco. Se uma linha ainda
  não couber, os crachás dela apertam as bordas (`.justo`) e, por último, perdem o ponto do estado (`.minimo`). A fila do fundo só tem lugar para uma linha.
- Na parede da frente os nomes também param: o bloco fica abaixo dos pés e, se passaria do alto da parede
  (`frenteDaSala`), sobe sobre o tampo da mesa (`topoDaFrente`). A fila rente à parede, nas salas de duas filas, tem lugar para uma linha só
  (`soUmaNaFrente`). O "+N" que está na mesa fica logo acima dos nomes. Na recepção, a placa e o nome de quem atende cabem entre
  a porta da rua e a divisória (`placaENome`, `VAO_DO_BALCAO`).
- Na fila da frente de uma sala de duas filas (Game Design, Arte, Tecnologia), a bandeira do card não vai acima da cabeça, onde cobriria
  quem senta atrás: ela fica logo abaixo do nome do dono, na faixa da parede da frente, com o "+N" junto (`naFrenteDaMesa`), e some enquanto alguém passa por ali, como o nome. A segunda altura do QA não serve: a parede livre já é das
  bandeiras e dos nomes da fila do fundo.
  Um teste que não veio nesta cópia mede os nomes de todo o organograma e o do CEO, todos à mostra: pessoa nova, ou nome mais
  comprido, que não caiba faz o teste falhar com a sala e o nome.
- No estúdio nenhum freela nasce (`[empresa] freela = false`): a pessoa com vários trabalhos fica na mesa dela, e
  a sala não passa das mesas do organograma. As regras do freela, aqui e acima, valem num organograma sem essa chave.
- O freela que chega senta na sala (ou no anexo) mais vazia e fica nela enquanto trabalha: ninguém troca de sala
  porque outro saiu. Só quando uma passa a ter duas pessoas a mais que a outra, o último freela dela muda de sala.
- Entre a sala e o anexo, na fila de baixo, vai-se pela passagem do fundo de uma, o corredor do meio e a passagem
  da outra (antes saía-se pela borda de baixo do desenho).
- O freela em pausa está no café e não guarda mesa na sala do setor.
- Quem espera o dono fica de pé na Direção, entre as mesas da equipe e a mesa dele, com a bandeira "aguarda você".
  Enquanto ainda anda até lá, o aviso vai no próprio crachá ("Katrina · aguarda você"). Chegando, o crachá diz de que
  setor a pessoa é ("<nome> · Marketing"), para não parecer alguém da Direção; com mais de duas linhas de nomes
  ficam só os nomes (`filaNaDirecao`). Na sala do CEO não precisa: ali só espera quem está de visita.
- Do segundo da fila em diante, para-se na frente das mesas, rente ao vidro, e não sobra chão para os nomes: os de todos na
  Direção vão para a parede, entre a placa da sala e as bandeiras (`filaNaParede`). Antes o bloco deles cobria quem
  estava na frente (1440x900 e 1920x1080). O setor só entra se couber sem apertar, e são duas linhas, ou três com nomes muito
  compridos. O "+N" de uma mesa some enquanto há alguém na frente dela. Um teste que não veio nesta cópia confere.
- Quem dá uma volta pela sala para num lugar livre (`lugarDePe`): na frente das mesas, a 46 px de lado (`CORPO`)
  de cada colega, ou, na sala de duas filas, no corredor da porta. O caminho até lá também não passa por cima de ninguém.
  Quem não tem por onde sair fica sentado e tenta mais tarde: com a sala cheia, saem as pontas da fila. Por isso dois em
  três passeiam (antes um em três), e quem fica na frente de um colega quando a sala se rearruma volta já para a mesa.
- Quem espera o CEO também não tapa ninguém (`lugarNaFila`): dois a dois na sala dele, uma fileira a 64 px da outra. Na
  Direção (janela sem a ala), o primeiro no lugar guardado e os outros na frente das mesas; com 5 mesas ou mais nela só há
  um lugar, e a fila se junta a ele.
- Quem está no café fica de pé dentro dele, na frente do balcão e do sofá (`CAFE`). Na frente do balcão da recepção e do
  canto do café há 36 px de piso: por ora ninguém para ali, e quem pisa nele passa na frente dos dois.
- Cada peça da tabela `FRENTE` tem a linha do chão dela: o boneco que está acima dessa linha passa por trás da peça.
- O boneco anda de perfil ou de costas conforme o rumo, com passo de quatro tempos; parado, olha para a frente.
- O passo, sem arte nova, nos quatro tempos de sempre (pisa um pé, passa, pisa o outro, passa):
  - a fase sai do chão que cada um andou (`MEIO_PASSO`, 10,4 px: os 0,13 s de antes a 80 px/s), não do relógio da
    cena. Quem passeia a 36 px/s dá passos do mesmo tamanho, mais lentos, e ninguém pisa junto com os outros;
  - o sprite de jogo, ao pisar, desce 1 px do joelho para cima, e a canela e o pé ficam na linha do chão; ao passar,
    fica igual ao de quem está parado. A linha que some é a mais parecida com a vizinha entre a metade da figura e a
    canela (`linhaDoJoelho`), então só se vê o corpo descer. Nunca sai do chão: um ciclo que afundava e voltava já foi
    lido como pulo (base de conhecimento, `anim-characters-sprites`);
  - antes, a subida de 1 px no desenho (nas passadas) e a do CSS (nos meios) se somavam: o sprite andava 1 px acima do
    chão, parado. O boneco antigo (os freelas) continua com as pernas desenhadas e a subida de 1 px no "passa"
    (`ergueCss`);
  - a sombra acompanha o passo: no tempo em que um pé pisa, ela se estende 1 px do desenho para o lado dele;
  - os sprites de perfil, de três quartos ou que miram para um lado (`OLHA`: `hyde`, `jekyll`, `hetty`, `sibyl`,
    `utterson`, `madeline` e `prendick`) viram para o lado em que andam e, subindo ou descendo, continuam virados para o último lado. Os de
    frente não viram: espelhar só trocaria de mão o que seguram. Sem inclinar: 1 px de cisalhamento rasgava os
    sprites redondos (`sibyl`, `hetty`, `herbert`, as nuvens);
  - quem está sentado ou parado não balança.
- Quem tem folha de quadros (abaixo) anda e respira pelos quadros desenhados, sem o passo acima nem a sombra que se
  estende; de costas e de frente mostra a vista certa, e só a esquerda é espelhada.
- O nome de quem anda vai junto: abaixo dos pés, acima da cabeça ou ao lado, no primeiro lugar em que não cobre uma
  placa, outro nome nem outro boneco, e só muda de lugar quando o de agora deixa de caber. Sem lugar, ele some até haver: o
  nome fica sempre mais perto do dono que de outro (`ladoDoNome`), e longe dos outros textos: 8 px dos lados, 6 em cima e embaixo. O nome de quem está sentado também some enquanto
  alguém passa na frente dele (`.coberto`), senão pareceria o nome de quem passa.
- Os nomes de quem está no café vão em até duas linhas, uma sob os pés e outra acima das cabeças (`linhasDoCafe`), e os
  de quem espera o CEO na sala dele num bloco abaixo da fila (`linhasDaFila`): nenhum cobre outro.
- A placa da recepção e o nome de quem atende ficam numa linha só, na frente do balcão, entre o tampo e a cabeça de
  quem passa (`PLACA_REC`). A do café fica no alto da parede dele.
- A Lucy, a Recepção do Trello, fica de pé atrás do balcão da recepção, ao lado do monitor
  (`BALCAO`), com o rosto e os ombros acima do tampo: o balcão passa na frente do resto do corpo. Nada cobre o rosto nem
  os ombros: só a cabeça à vista, contra a parede da Direção, parecia alguém atravessando a parede. É o lugar
  dela em todo estado menos a pausa (o café) e a espera (a Direção); rodando uma rotina dela (entrada, registro), ela
  trabalha ali. A bandeira do card vai ao lado do rosto: acima da
  cabeça ela cairia nos nomes da Direção. Quem não tem mesa continua esperando ao lado do balcão (`RECEPCAO`).

## A recepção e o café

- São salas sem setor, no corredor de cima (`CANTOS` no `tema.js`), com o clique, o destaque ao passar o mouse e a
  câmera das salas dos setores. A área
  de cada uma cobre o corredor na frente dela, do fim das salas de cima à parede das do meio, por cima da borda de
  baixo da área das salas de cima, que entra 42 px no corredor.
- A placa deixa o clique passar: clicar nela é clicar na área. Clicar de novo, ou em "afastar", volta ao estúdio
  inteiro.
- De perto, a lateral lista quem está ali: na recepção, a Lucy no balcão e quem espera lugar ao lado dele; no café,
  quem está em pausa.
- Para quem anda, o corredor continua corredor: os dois não têm piso nem porta próprios.

## A sala do RH, no corredor

- Fica no corredor de cima, ao lado da Recepção, e não está na pintura do prédio: o `tema.js` a abre quando o setor `rh`
  do `estudio/organograma.toml` tem `sala = "corredor"`, e a fecha quando não tem (`abrirSalaDoCorredor`). Sem ela o
  corredor é o de antes, com os mesmos pisos, portas e paredes.
- **Duas peças de 121x36** (1 px = 2 px da cena), com o canto em x 184, y 174 da pintura: o fundo (parede baixa, piso e
  tapete), atrás dos bonecos, e a frente (a mureta), que passa na frente deles. A porta é o vão da lateral esquerda, das
  linhas 12 a 29. As peças só aparecem depois de carregadas.
- **Setor sem sala não entra na cena:** a gente dele fica só nas listas (Agora, Cards, Liga, Empresa). A sala e as três
  figuras vão ao ar juntas (o Gerente, 2026-12-22); o teste que não veio nesta cópia recusa uma sem a outra.
- **Quem anda pelo corredor desvia pela frente dela:** entre x 346 e 632 da cena ninguém troca de pista (`DESVIO`). A sonda
  das passagens anda todas as rotas com ela aberta (`COM_RH=1`), e sem o desvio ela acusa as travessias.
- Três mesas numa fila só, com o corredor da porta livre à esquerda; a placa fica sobre a porta. Ninguém passeia ali.
- **Quem o RH contrata** entra com a figura do `arte/personagens` e a folha do `arte/folhas`, pelo id: o comando recusa a
  contratação sem as duas. A página pede a figura quando a pessoa aparece no painel, e ela só entra na cena quando a figura
  responde: até lá está só nas listas. Se o arquivo faltar, entra com o boneco desenhado.

## As folhas de quadros

O formato combinado com a Arte. Quem tem a linha dele em `arte/folhas/manifesto.json` e a folha em
`arte/folhas/<chave>.png` anda e respira por ela; quem não tem segue como antes. Folha nova não pede código: entram o
PNG e a linha. Um teste que não veio nesta cópia confere cada uma.

- PNG RGBA de 8 bits, fundo transparente, alfa só 0 ou 255, 1 px da folha = 1 px da pintura. Quadros de 32x32, sem
  margem: 192x128, 6 colunas por 4 linhas.
- Linha 0 `andar_baixo` (de frente), 1 `andar_cima` (de costas), 2 `andar_dir` (de perfil, olhando para a direita), com
  6 quadros cada; linha 3 `parado_baixo` (de frente, respirando), com 4 quadros, a coluna 4 para o parado de costas e a
  5 vazia. A esquerda é a linha 2 espelhada pelo painel.
- O parado de costas: `parado_cima`, na linha 3, coluna 4, um quadro só, com a sola na linha do `pe`. É de quem
  espera o CEO na passadeira, de frente para o trono; na fila da Direção, sem a ala, todos seguem de frente. A chave fica
  em `padrao` e vale para todas as folhas: com ela no manifesto, folha sem a célula pintada reprova no teste (a pessoa
  sumiria da fila). Sem ela, a fila aparece de frente e a coluna 4 fica vazia.
- O pé: `[16, 29]`. A linha 29 do quadro (de 0) é a última da sola do pé que apoia, em todos os quadros; as linhas 30 e
  31 são folga para o pé que vem à frente ao andar. O eixo do corpo fica entre as colunas 15 e 16. Quem flutua leva
  `"flutua": true` na linha dele, e o chão continua na 29.
- O ciclo são dois passos, em laço, e dura 20,8 px de chão da pintura (`ciclo`): 0,52 s a 80 px/s da cena. O parado
  toca a 4 quadros por segundo, cada boneco numa fase.
- `padrao` guarda esses números; a linha do boneco pode trocar qualquer um (`quadro`, `pe`, `ciclo`, `anim`) e diz a
  `origem`, com a data.
- `arte/personagens/<chave>.png` continua: sentado e o rosto das listas saem dele. É o quadro 0 do parado, cortado rente
  à figura, até 20x28. A miniatura das listas e da ficha leva as 12 linhas de cima da figura. Quem tem o rosto
  mais abaixo, por causa de coque ou chapéu alto, desce as linhas anotadas no `DESCE` do `tema.js` (dez pessoas). O teste que não veio nesta cópia mede os olhos e a boca do elenco inteiro e diz quem sai cortado.
- As cores saem como estão no PNG, de pé e sentado: a cena marca quem tem folha com a classe `com-folha`, e o filtro
  sépia do boneco antigo não passa por ele. O véu da noite cobre todos.
- Folha fora do formato não entra na cena: o motivo sai no console do navegador, e o boneco segue com o sprite parado.

## A sala do CEO

- É uma ala nova colada à direita do prédio: a cena passa de 1510 para
  1810 px de largura. A ala só aparece quando a cena com ela cabe na mesma escala inteira da cena sem ela (2560x1440 e
  3440x1440 a 2x, e 1440x900 numa tela 2x); onde não cabe (1920x1080) ela some, e o CEO e quem espera por ele ficam na
  Direção, como antes. Nada do prédio muda de lugar: com a ala, só a mesa do CEO sai da Direção.
- **A figura do CEO vem da configuração**: `figura_ceo` é o nome de dois arquivos de `arte/`, e sem o campo é
  `rei`. O `<nome>-trono.png` (60x72, o `quadro` do `NO_TRONO`) é o de corpo inteiro no trono, atrás da mesa pintada,
  com a sola em (73, 134) da `ala.png` e o crachá logo abaixo da mesa. O `<nome>.png` (20x30, sentado) é o da
  mesa da Direção, do retrato e das listas. O rosto é o mesmo nos dois, pixel a pixel: quem mudar um muda o outro.
  Faltando os arquivos, o CEO é o boneco de coroa que o código desenha. Quem espera por ele fica de pé na passadeira, ao
  pé dos degraus, com a bandeira "aguarda você" sobre os degraus. Entra-se na ala pela passagem do corredor do Café ("Como
  os bonecos andam").
- A placa "Sala do CEO" fica na altura das placas da fila de cima (`topoDaPlaca`); a ponta do trono passa por
  trás dela. Clicar na sala aproxima a câmera, e a lateral lista quem espera nela; com o time de um jogo aberto, a placa
  conta quem do time está ali.
  De perto, a placa corre para a esquerda do botão "afastar" sem sair da sala; sem lugar na sala, ela não aparece
  (`placaDoCeo`).
- Os papéis em cima da mesa (o livro e as folhas, `PAPEIS` no `tema.js`) são o relatório: clicar neles, de longe ou de
  perto, abre a passagem de turno, a mesma folha do botão "Na sua mesa" do rodapé. Sem passagem gravada, os dois somem
  e o clique ali é o da câmera.
- O CEO não anda: quando a ala aparece ou some, ele aparece direto no lugar novo.
- A ficha do CEO diz o cargo e o nome da casa ("CEO · o estúdio": ele não é de setor nenhum) e, quando alguém
  espera por ele, "com gente esperando você". O estado de toda pessoa, na ficha, na lista do setor, na lateral e na dica,
  sai de `nomeEstado`, na página do painel: estado novo ganha o texto ali, e o id nunca vai à tela.
- O retrato do CEO, na ficha e no rodapé, tem 16 linhas do desenho, e não as 14 dos outros: a cabeça dele tem 15, da
  coroa ao queixo. `janelaDoRetrato` acha o alto da cabeça no próprio desenho e deixa 1 px de folga.

## Os retratos em 3D

A cena é de pixel, e só ela. Fora dela, o rosto é a peça `retratoF`: o 3D, sobre a cor da pessoa. Para pôr outros:

1. A Arte entrega uma pasta com `<chave>.webp`: 256x256, fundo transparente, até 60 kB. A chave é o `id` do organograma; a do
   CEO é o nome da figura dele (`figura_ceo`). Quem está entrando ainda não está no organograma, porque a contratação espera a arte: ponha
   antes a figura de pixel dele no tema, e o `por.py` aceita a chave.
2. `python3 estudio/ferramentas/retratos/por.py <pasta> --card <CHAVE>`, com o Python 3.11 ou mais novo: confere, copia, refaz o
   `manifesto.json`, escreve o `origem.toml` e diz quem ainda não tem. Com um defeito, diz qual é e não muda nada.
3. Abra o painel. O servidor não reinicia por causa deles.

Para fazer ou refazer um, a Arte usa o `estudio/ferramentas/retratos/fazer.py` (precisa do Pillow), numa pasta de rascunho:

1. `fazer.py montar <pasta> --figura estudio/tema/arte/personagens/<chave>.png --estilo estudio/tema/arte/retratos/<outra>.webp`:
   grava o boneco ampliado, a folha de estilo e o `pedido.txt`. Repita `--estilo`, até seis, com gente diferente entre si e alguém
   de pele parecida: é por ela que o Astra acerta o tom.
2. Preencha no `pedido.txt` o que está entre `<<` e `>>`, em inglês: em pixel o modelo adivinha, então diga em palavras o que o
   desenho mostra.
3. Chame o Astra dentro da pasta, como manda `bin/estudio delegacao card-arte`, com `-i estilo.png -i ref.png --` antes do texto do
   pedido. Leva uns 3 minutos e devolve a `folha.png`. Olhe-a ao lado do boneco e do `estilo.png`: saiu errado, refaça a pessoa.
4. `fazer.py cortar <pasta>/folha.png` grava a `folha-regua.png`. Leia nela o meio entre os olhos e a distância entre eles.
5. `fazer.py cortar <pasta>/folha.png --olhos X,Y --distancia D --saida <entrega>/<chave>.webp`: os olhos ficam a 43% da altura, no
   tamanho dos outros. Criatura, ou objeto que ficou cortado: `--janela`, de 385 a 465, no lugar da distância. Depois, o `por.py`.

O que já deu errado, e como se pede:

- **A pele clareia.** Só "brown skin" sai clara: escreva "DARK BROWN", o hex lido do desenho e que não é bronzeado.
- **Homem mais velho de óculos sai feminino.** Só "older man" não basta: "unmistakably MALE", com queixo, nariz e sobrancelha.
- **A idade some.** Diga os anos e as rugas.
- **O objeto pega a cor da roupa ao lado.** Dê o hex dele e diga que é diferente da roupa.
- **O Astra vê um brilho em volta e refaz à toa.** É cor escondida onde o alfa é zero, e o `cortar` a tira: o `pedido.txt` já avisa.
- **Duas chamadas ao mesmo tempo.** A trava `codex` não segura quem já é o dono dela: espere uma sair antes de pedir a outra.

- O lugar decide, e não a pessoa: a partir de 24 px, todos em 3D; na linha curta do Gerente (22 px), todos em pixel. Até 50 px o
  estilo aproxima o rosto em 25%, porque o busto inteiro não se lê.
- Na etiqueta dos jogos (36x30) o corte é pelo alto. Quem tem o rosto mais baixo no desenho perderia os olhos ou o queixo: a chave
  dele entra em `ROSTO_BAIXO`, no `tema.js`, e o corte dele desce. A imagem não se remenda.
- A caixa tem o mesmo tamanho com o 3D ou com o pixel, e a troca é uma só, quando o último arquivo responde: nada se move. Quem
  não tem arquivo, ou tem um que não abre, fica de pixel.
- O retrato do CEO desta casa não vai na cópia que se exporta: sai o arquivo, e a chave sai do `manifesto.json`.

## A vida das salas

- A pintura não balança: só luz, tela, fogo, vapor e poeira se mexem. O `ambiente.js` desenha por cima dela, numa
  camada na resolução da arte, abaixo das mesas e dos bonecos. O que ele não pinta fica transparente.
- Cada efeito é uma linha da tabela `EFEITOS`: o id, a sala, o tipo e a caixa, em pixels da pintura (`arte/estudio.png`
  ou `arte/ala.png`). Toda sala tem ao menos um. Os tipos: `luz`, `brilho`, `codigo`, `grafico`, `barras`, `rolar`,
  `estrelas`, `leds`, `cidade`, `caneta`, `som`, `bico`, `bolhas`, `vapor`, `poeira` e `fogo`.
- **Quem mexe na pintura confere as caixas:** olhe cada caixa da tabela na pintura nova, e mude ou tire a linha da que não serve mais.
- O efeito em cima de uma peça da frente (o balcão, a mesa do CEO, o candelabro da passagem) tem `z`, a linha do chão
  da peça. Na camada da frente só entram os pixels da própria peça; o brilho na parede fica na camada da parede, para
  não passar na frente de quem anda por trás. Com `solto`, o efeito inteiro fica na altura do `z`, até fora da peça (o
  vapor do café, na frente da mureta). Com `peca`, os pixels vêm de uma peça à parte (a folha da porta de entrada), e
  `ambiente.mostrar(id, sim)` o esconde e o mostra: o brilho da porta só existe com ela fechada.
- A luz pulsa devagar (2 a 6 s, até 10% mais clara), cada uma na sua fase; pisca uma lâmpada por vez, nunca duas.
- Cada chama descansa 0,25 a 0,92 s e muda por 0,08 a 0,25 s, no seu tempo: baixa, sobe um pixel ou pende. O brilho
  na parede acompanha a soma das chamas. Antes todas mudavam a cada 1/12 s, e o fogo tremia.
- Tudo anda no relógio da cena, em quadros de 1/12 s, e a mesma hora dá o mesmo quadro: `?passo=1` e `temaAvancar`
  valem para ele. Só se redesenha a caixa que mudou.
- Com "reduzir movimento" ligado no sistema, a cena fica parada, como a pintura; com a aba escondida nada é desenhado.
  `temaAmbiente.stats` conta os desenhos.

## Em janela menor ou maior que 1920x1080

- A cena só é ampliada por um número inteiro de pixels da tela (regra 5). Janela maior que o prédio: ele fica do
  tamanho inteiro que couber, centrado, e sobra parede em volta. Em 1920x1080, 2560x1440 e 3440x1440 cada pixel da
  pintura ocupa 2x2 da tela; o 3x3 pede 2265x1329 livres para a cena.
- Numa tela 2x a cena também cabe inteira na metade do desenho: 1440x900 sai com 2x2 pixels da tela por pixel da
  pintura e 1 por pixel da letra, tudo nítido, e a sala do CEO entra (antes, 0,68 e suavizada). A letra tem ali
  8 px da página: para ler de perto, a câmera de uma sala.
- Só quando nem a letra dos nomes (16 px) sairia com um pixel inteiro da tela por pixel dela (a cena com menos de
  1510 px de largura numa tela 1x, ou menos de 755 numa 2x) ela encolhe suavizada, junto com as placas e as faixas
  (`escalaDaCena`, `letraInteira` e `nitidez` no `tema.js`). É o que resta de 1440x900 numa tela 1x: a metade daria letra
  de 8 px, ilegível.
- **No palco largo, as laterais são da parede dos jogos**. Numa tela de 3440 px o prédio e a ala ocupam
  1810 dos 3030 px do palco, e o 3x não cabe na altura. De cada lado ficam dois quadros (com três jogos), da barra dos times ao pé do
  prédio: um por jogo (a capa, o estágio, o marco, o progresso, a produção) e o "Para você" (quem está parado à espera
  dele e as perguntas abertas dos boards). É o mesmo dado das abas, pelas mesmas linhas (`linhasDoJogo`). Clicar num jogo
  abre a aba Jogos; numa pergunta, a pergunta. O que não cabe sai
  inteiro (a frase da nota, a pergunta), e o quadro diz onde está o resto ("Mais na aba Jogos.", "mais N na aba Perguntas"). Eles só
  aparecem com 518 px livres de cada lado (`ladoDoPalco`): em 2560x1440 sobram 170, e nada muda.
- Com a câmera perto de uma sala, a ampliação também é em passo inteiro, e as placas crescem em passos inteiros.
- As faixas dos times ficam numa barra própria, acima do prédio, sem encostar nele (elas cobriam o topo da
  pintura). A barra é fina (40 px, mais 8 px de vão; 58 px quando há folga em cima, e aí ela cresce só para cima: `SOBE_FAIXA`) e nunca cobre nem encolhe a pintura: o prédio
  aparece inteiro, do teto ao chão, em qualquer janela. Na página, `#times` fica solta no `#mapa-wrap`, fora da cena
  (`#cena` e `#quadro`).
- Com folga no palco (2560x1440, 3440x1300, 3440x1440, 1440x900), a barra tem a largura do prédio e forma um bloco só
  com ele, centrado: o prédio desce o quanto a barra ocupa. Sem folga (em 1920x1080 o palco tem 902 px e o prédio 886),
  a barra sobe para o espaço livre da linha das abas, à direita delas, que ali também fica logo acima do prédio.
- **A faixa diz quantas pessoas trabalham no jogo agora** ("1 trabalhando", com o rosto delas) e só acende, na cor do
  jogo, enquanto alguém trabalha. Trabalhando é ter um subagente ou uma sessão viva num card do jogo: alocado no
  time e parado não conta, e card do estúdio não conta para jogo nenhum (`ativos` em `painel/jogos.py`). Sem ninguém, a
  capa, a faixa de cor, o nome e a moldura ficam cinza e o texto diz "Ninguém trabalhando". As perguntas do board ficam na
  aba Perguntas.
- Em cada faixa cabe o que couber, nesta ordem: a capa, o nome e quantos trabalham; o aviso "N aguarda você" (quem
  parou num card do jogo à espera do dono, aceso mesmo na faixa cinza); os rostos de quem trabalha agora (até cinco)
  e "+N" pelos que não couberam (`caberNasFaixas` no `tema.js`). Na barra estreita (linha das abas) a caixa "N sem
  jogo agora" perde a dica, que continua ao passar o mouse.
- A barra é medida pelos textos já desenhados, na letra que a tela usa (a conta de `larg` é só dos rótulos da cena), e a fonte de pixel pode chegar depois do painel: quando chega, tudo é medido de novo.
  Sem isso a capa do primeiro jogo sumia às vezes em 1920x1080.
- Com um time aberto, as salas sem ninguém dele escurecem. O escurecido é da sala com as paredes dela (o `escuro` de
  cada uma, no `tema.js`): acaba no pé da parede da frente, e o corredor, quem passa nele, as plantas, o balcão e o café ficam com a
  luz de sempre.
- Abaixo de 1920 px de largura, os nove números da barra de cima ocupam duas linhas: nenhum some. Com "Base de conhecimento" no nono, a linha vai até x 1661, e o "ao vivo" mais largo ("há 59min", 238 px)
  encostava nela de 1900 a 1912 px.
- Na aba Jogos, os painéis de uma fila têm a altura do mais comprido, em qualquer largura do palco, e o que sobra num
  painel fica embaixo da nota.

## Com qualquer número de jogos

Os três lugares em que os jogos aparecem se arrumam pela conta de quantos são. Até três, tudo é como sempre foi.

| Onde | 0 | 1 ou 2 | 4 ou mais |
|---|---|---|---|
| Barra dos times (`repartirFaixas`) | não aparece | a faixa tem a largura que tem com três, ou 520 px se a barra tem esse lugar, e o "N sem jogo agora" fica na outra ponta | uma fila enquanto cada faixa tem 300 px; senão duas filas de meia altura, sem capa nem rosto. O que não couber vira o botão "mais N na aba Jogos" |
| Quadros ao lado do prédio (`repartirQuadros`) | como criar o primeiro, e o "Para você" | um de cada lado, ou dois e um | três por coluna em 1440 px de altura, com a capa pela metade; o "Para você" tem sempre a vaga dele, e o resto vira um botão |
| Aba Jogos (`estandesPorFila`, `ampliarCapa`) | como criar o primeiro | com um só, o estande fica deitado, com a capa em 4x a 6x | uma fila enquanto os estandes cabem inteiros; senão, filas do mesmo tamanho |

- A capa da aba só cresce em passos inteiros: 2x em 1920x1080, 3x em 2560x1440 e 4x em 3440x1440, com três jogos.
- **O painel do jogo** diz, nesta ordem: o que espera pelo dono, o estágio, o marco e a porcentagem em destaque, a produção, quem
  trabalha nele agora (a linha some quando não há ninguém) e a nota, apagada. O título do card sai sem a sigla que a chave já
  diz (`semSigla`, da página), e a contagem que é zero não aparece (`contar`). Como a porcentagem é contada está na dica da barra.
- **O texto da casa sem jogo** (`SEM_JOGO` e `COMO_CRIAR`) é o mesmo na aba e no quadro. O guia de instalação o repete: mudou
  num, muda no outro.
- **A capa** é um PNG de 180x144 em `arte/jogos/`. O jogo sem capa, ou com o arquivo faltando, ganha uma desenhada pelo código,
  com a cor e a sigla dele (`capaNeutra`): na faixa ela já nasce em 45x36, pixel a pixel. `capa_foco` ("-133px -20px"), no
  jogo, faz a faixa mostrar esse canto da capa no tamanho da arte, para a capa cheia de figuras não virar ruído a um quarto do
  tamanho; sem ele, a faixa mostra a capa inteira, reduzida.

## A lateral, quando a lista não cabe

A lista rola. No pé da lateral fica a tira "mais N abaixo", que rola a lista ao ser clicada. Acima dela nada aparece
pela metade: a linha de texto, a figura ou o cartão pequeno (até 112 px) que cruzaria a tira fica escondido inteiro.
Cartão maior é cortado entre duas linhas, nunca no meio de uma.

No alto da aba Agora fica o recado ao Gerente (`#recado-gerente`), antes de toda lista e em qualquer estado dele. O que
o painel diz do recado (na fila, recebido, não saiu) vai embaixo do campo, que assim não muda de lugar. Com o foco nele,
a aba se refaz em volta (`refazerEmVolta`, na página): o campo guarda o texto, o cursor, a altura e o Cmd+Z.
A pergunta do Gerente tem a caixa dela, a primeira de "Aguardando você". O texto fica na caixa em que começou: se a pergunta
passa com uma resposta pela metade, ela continua ali, só para copiar ou apagar.

## O teclado

- As setas para os lados vão de uma faixa de jogo à outra e, na aba Jogos, de um estande ao outro, sem dar a volta; o estande
  que recebe o foco rola até aparecer.
- Tudo o que abre com um clique ao lado do prédio, na cena e na lateral recebe o Tab e abre com Enter e Espaço, com o mesmo
  contorno (`[data-foco]:focus-visible`, na folha). O que não é `<button>` passa por `teclar(elemento, chave)`; os itens das
  listas (`data-func`, `data-card`, `data-setor`...) são marcados sozinhos por `darTeclado`. O item que tem um link dentro não vira
  botão inteiro: o botão é o nome da pessoa ou o título do card.
- A chave (`data-foco`) é o que devolve o foco quando o painel se redesenha. Elemento novo que abre algo leva uma.
- O boneco não é parada do Tab: chega-se à pessoa pelo nome dela na cena ou pela lista da sala. Com a câmera numa sala, só ela
  recebe o foco, para o Tab não rolar a cena.
- Um teste que não veio nesta cópia roda as funções de verdade num DOM mínimo.

## O que o painel sabe mostrar e o estúdio não usa

- "Revisão do Time · PRs de colegas": é de um setor opcional (`revisao-time`). O servidor só manda essa fila
  quando o organograma tem o setor; o do estúdio não tem, porque aqui o card vai direto à main.
- A barra do tempo do card em cada etapa, na aba Cards, quando o card só passou por uma etapa (não diz nada).
- As palavras de fábrica que o tema troca na tela estão na tabela `PALAVRAS` do `tema.js`.
- O selo do rodapé diz "Operação aberta desde HH:MM" (com o dia, se não é de hoje) ou "Operação fechada · abre com
  /estudio operar". O que abre e fecha é a operação (o `turno abertura` e o `turno fechamento`), nunca a falta de ronda.
  Pode haver sessão trabalhando com ela fechada. Ao lado, a hora do último sinal de vida: a última ação da sessão do
  Gerente ou de um subagente dela, ou a última ronda.

## De onde veio cada peça

A lista completa é o [arte/origem.toml](arte/origem.toml): um bloco para cada imagem e cada fonte do repositório, com quem
fez, quando, como, a licença do que é de terceiros e se a peça vai na cópia do estúdio que se exporta. O teste que não veio nesta cópia reprova a imagem sem bloco e a peça trocada sem rever a origem. Esta tabela conta
como cada pintura foi feita: peça nova ou redesenhada entra nos dois.

| Peça | Origem |
|---|---|
| `arte/estudio.png` | pintada pelo Astra 6.3 (Codex) no protótipo da direção C, reduzida a 755x425 e 96 cores para virar pixel art a 2x |
| `arte/frente.png` | recortada da própria `estudio.png`, pixel por pixel (nada foi desenhado de novo): as peças da tabela `FRENTE` do `tema.js`, separadas do piso pela cor |
| o piso na frente da recepção e do café (2026-12-21) | 18 linhas a mais na `estudio.png` (de 755x425 para 755x443), entre o pé do balcão e a parede das salas do meio. Nada foi desenhado nem gerado: são as linhas 179 a 196 do próprio corredor (colunas 158 a 552), postas de baixo para cima para a luz e as frestas das tábuas continuarem, e espelhadas para os lados sob a recepção e o café. Nenhuma cor nova. As salas do meio e de baixo desceram 18 linhas, iguais pixel a pixel; a `frente.png` acompanhou |
| as passagens do fundo das salas do meio e de baixo (2026-12-21) | pintadas pelo Astra 6.3 (Codex), pela ponte da Arte: uma porta aberta na parede do fundo de cada uma das 10 salas, com batente de madeira e o assoalho do corredor de trás. Coladas só por caixa: tiraram-se o cavalete (Arte), a planta e a caixa de som da esquerda (Áudio), a planta, o monitor e o gaveteiro da esquerda (Gameplay, com a mesa encurtada), o rack (Tecnologia), a planta e a TV da esquerda redesenhada mais estreita (QA), o rack de build (DevOps), a câmera e a luz de anel (Publishing), a estantezinha (P&D), a planta, a ponta da parede de ferramentas e o tecladinho (Engenharia Interna); as caixas de papelão da sala vaga andaram 31 px para a direita. Nenhuma cor nova, 0 pixel sob a `frente.png`. O que foi pedido e medido está no card EST-nn |
| o batente das passagens Arte/Áudio, Áudio/Gameplay e Gameplay/Tecnologia | as colunas entre o pilar e a passagem (737 pixels, linhas 221 a 271) copiadas do batente da passagem de baixo entre Build e Release e Publishing, pixel por pixel: nada desenhado, nenhuma cor nova |
| as salas construídas: `arte/paredes.png`, `arte/estudio.png` e `arte/frente.png` (2026-12-21) | desenhadas pelo Astra 6.3 (Codex), pela ponte da Arte, pixel a pixel num script que parte da própria `estudio.png` e só mexe nas caixas pedidas, no mapa da EST-nn: a parede baixa na frente de 9 salas, com o vão da porta; a verga, os batentes e o corredor escuro atrás nas 8 portas do fundo; os dois corredores com a divisória e a porta de lado da Áudio e da QA; a parede da porta de entrada, com a rua à noite atrás da folha; o balcão da recepção encurtado; o café em dois blocos com a passagem no meio; três plantas do corredor do meio 8 px para a esquerda; o sofá verde da QA e as plantas da direita da recepção e do café saíram. Nenhuma cor nova, nada de terceiros. A `paredes.png` (paredes baixas e vergas) e a `frente.png` são recortadas da `estudio.png` nova, pixel por pixel |
| `arte/porta-entrada.png` (2026-12-21) | a porta de entrada em três quadros de 26x36, fechada, meio aberta e aberta, para x 8 a 33 e y 163 a 198. A fechada é a da pintura, sem mudar um pixel; as outras duas, desenhadas pelo Astra 6.3 (Codex) a partir dela, só com cores da `estudio.png` |
| a parede de baixo e o fim da passadeira na `arte/ala.png` (2026-12-21) | desenhados pelo Astra 6.3 (Codex) em cima da própria `ala.png`, em y 424 a 442, com as cores dela; acima disso nada mudou |
| o que se vê pelos dois vitrais na `arte/ala.png` (2026-12-22) | desenhado pelo Astra 6.3 (Codex), pela ponte da Arte, pixel a pixel num script com uma grade por vitral, em cima da própria `ala.png` e só com cores dela: a mesma cidade à noite da faixa de janelas de cima, em dois trechos diferentes, na mesma escala, sem lua. Mudou só o vidro, 1.498 pixels em x 11 a 29 e x 115 a 134, y 57 a 108; a moldura, o chumbo e o resto da pintura ficaram iguais. Nada de terceiros |
| `arte/vidro.png` e `arte/porta.png` (2026-12-21) | a própria frente de vidro da `estudio.png`, separada em camadas pelo Astra 6.3 (Codex), pela ponte da Arte, com um script que confere cada portão: nada redesenhado. O vidro ficou com um tom só (`#864c85`, alfa 90) e o brilho em `#d5a8c7`, também translúcido, para não cortar quem está atrás. A `estudio.png` perdeu o vidro dentro da caixa x 2 a 153, y 43 a 157 e ficou idêntica fora dela; as camadas juntas dão a pintura de antes (diferença média de 2 a 3 níveis por canal, no máximo 58) |
| a vida das salas (`ambiente.js`, EST-nn, 2026-12-21) | nenhuma arte nova: cada efeito lê os pixels da própria `estudio.png` ou `ala.png` e os desenha por código, nas cores da pintura ou um degrau mais claras ou mais escuras |
| `arte/ala.png` (2026-12-21) | pintada pelo Astra 6.3 (Codex) com uma referência 16:9 feita das 637 colunas da direita da `estudio.png` e do modelo em blocos da ala; o terço da direita cortado, reduzido a 150x443 e quantizado sem pontilhado nas 96 cores da `estudio.png` mais 8 novas (sete carmins e um creme, para o veludo e a passadeira) |
| `arte/ala-frente.png` | recortada da própria `ala.png`, pixel por pixel: a mesa, os candelabros, o livro, a pena e os papéis |
| `arte/passagem-ala.png` e `arte/passagem-ala-frente.png` (2026-12-21) | a passagem do corredor do Café para a ala do CEO, 64x68, em x 744 a 807 e y 182 a 249 da cena composta (prédio e ala). Desenhada pelo Astra 6.3 (Codex) pixel a pixel num script, a partir da própria `estudio.png` e da `ala.png`, só com cores da `ala.png`: o vão, a soleira, os batentes e o piso onde ficava a coluna. A da frente é o candelabro e o vaso, recortados sem redesenhar. Nada de terceiros |
| `arte/sala-rh.png` e `arte/sala-rh-frente.png` (2026-12-22) | a sala do RH no corredor, 121x36 cada, com o canto em (184, 174) da `estudio.png`. Desenhadas pelo Astra 6.3 (Codex) pixel a pixel num script, com a madeira, a parede e a trama do tapete tiradas da própria `estudio.png` e da `paredes.png`: a de trás leva a parede do fundo com o quadro de avisos e o relógio, o vão da porta à esquerda e o tapete verde; a da frente, a mureta e o pé da parede da porta. A caixa é a do EST-nn |
| `arte/rei.png` (2026-12-22) | Desenho do estúdio, feito pelo Astra 6.3 (Codex) pixel a pixel numa grade de 20x30, de uma descrição escrita aqui, sentado e sem caminhada: o CEO nunca sai do trono. Um rei de barba ruiva, coroa de ouro com pedras azuis e armadura marfim com friso de ouro. É a figura padrão, a de quem não escolhe outra em `figura_ceo` |
| `arte/rei-trono.png` (2026-12-22) | Desenho do estúdio, feito pelo Astra 6.3 (Codex) pixel a pixel numa grade de 60x72: o mesmo rei, de corpo inteiro, sentado no trono, com a armadura completa, a capa azul e a espada em pé na mão, os pés no chão. O rosto é o do `arte/rei.png`, sem mudar um pixel |
| as capas de `arte/jogos/` (2026-12-21) | arte dos jogos desta casa, reduzida a 180x144 e 48 cores. Não vão na cópia: lá a aba Jogos usa as três do exemplo |
| `estudio/exemplo/arte/jogos/far.png`, `tre.png` e `hor.png` (2026-12-22) | as capas dos três jogos inventados do estúdio de exemplo, pintadas pelo Astra 6.3 (Codex), pela ponte da Arte, cada uma de um pedido escrito aqui e sem imagem de fora: um farol de papel dobrado num mar de recortes, a frente de um trem antigo na neblina e uma horta dentro de uma redoma, na Lua. Cortadas em 5:4, reduzidas a 180x144 e 48 cores por um script, sem retoque |
| `fontes/PixelOperator-Bold.ttf` | Pixel Operator, de Jayvee Enaguas, domínio público (CC0 1.0, texto em `fontes/PixelOperator-LICENSE.txt`) |
| bonecos, mesas, rostos | desenhados pelo próprio `tema.js`, pixel a pixel; o boneco e o rosto de quem tem figura própria saem dela |
| `arte/personagens/mina.png` (19x23) e `arte/folhas/mina.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: menina de tranças, boné mostarda, capa de chuva oliva e mochilão |
| `arte/personagens/jonathan.png` (19x24) e `arte/folhas/jonathan.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: rabo de cavalo preto, cachecol bordô, uma pega na luva de falcoeiro |
| `arte/personagens/quincey.png` (20x23) e `arte/folhas/quincey.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: jardineira damasco, dois coques, rede de borboletas e pote |
| `arte/personagens/lucy.png` (19x22) e `arte/folhas/lucy.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: avó rechonchuda de cardigã menta, sineta de latão e livro |
| `arte/personagens/abraham.png` (19x26) e `arte/folhas/abraham.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: barba preta e branca, paletó de tweed, galochas e lupa |
| `arte/personagens/jekyll.png` (19x23) e `arte/folhas/jekyll.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: caldeireiro careca de barba curta grisalha, macacão grafite, caldeira nas costas |
| `arte/personagens/utterson.png` (19x20) e `arte/folhas/utterson.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: arauto de tricórnio marrom, casaco creme e sino de mão |
| `arte/personagens/victor.png` (19x26) e `arte/folhas/victor.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: rainha estudiosa, diadema dourado, tranças grisalhas, manto açafrão, coruja no braço |
| `arte/personagens/elizabeth.png` (19x25) e `arte/folhas/elizabeth.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: moça de cachos pretos, jaqueta ameixa, escudo de tábuas com aldrava de porta |
| `arte/personagens/justine.png` (19x25) e `arte/folhas/justine.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: velha magra de óculos enormes, casaco feito de mapas, compasso |
| `arte/personagens/sibyl.png` (19x20) e `arte/folhas/sibyl.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um hamster de bochechas cheias, avental verde-mar, colher de pau |
| `arte/personagens/hetty.png` (17x18) e `arte/folhas/hetty.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: uma toupeira de colete lilás com bandeja |
| `arte/personagens/carmilla.png` (19x26) e `arte/folhas/carmilla.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: chapéu de palha largo, sobretudo mostarda, lampião e foice de mão |
| `arte/personagens/laura.png` (19x22) e `arte/folhas/laura.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: sacristã velhinha, hábito azul-petróleo, castiçal de três velas |
| `arte/personagens/hyde.png` (19x26) e `arte/folhas/hyde.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: suíças ruivas, macacão ferrugem, guarda-chuva fechado ao lado do corpo |
| `arte/personagens/lanyon.png` (19x24) e `arte/folhas/lanyon.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: acendedora de lampiões, vara com gancho e lanterna |
| `arte/personagens/clerval.png` (19x24) e `arte/folhas/clerval.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: cartola remendada, casaco berinjela, armário de gavetas |
| `arte/personagens/walton.png` (19x20) e `arte/folhas/walton.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: uma mochila viva, bigode de fivelas, placa de caminho |
| `arte/personagens/lenore.png` (19x25) e `arte/folhas/lenore.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabelo preto curto, casaco calêndula, relógio de bolso gigante nas costas |
| `arte/personagens/annabel.png` (19x21) e `arte/folhas/annabel.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um tritão de barriga laranja, gola rufo, pena de escrever como florete |
| `arte/personagens/ligeia.png` (19x26) e `arte/folhas/ligeia.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um gramofone de madeira que anda, a corneta é a cabeça |
| `arte/personagens/dorian.png` (19x21) e `arte/folhas/dorian.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um gato cinza de casaca de esgrima, florete com ponta de pincel |
| `arte/personagens/basil.png` (19x25) e `arte/folhas/basil.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: pintor barbudo de lenço, bata amarela, paleta do tamanho de um escudo |
| `arte/personagens/henry.png` (19x25) e `arte/folhas/henry.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um texugo escultor, avental de barro, malho de madeira |
| `arte/personagens/alan.png` (19x20) e `arte/folhas/alan.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um guaxinim de capa amarela, balde de tinta e bastão de giz |
| `arte/personagens/erik.png` (19x26) e `arte/folhas/erik.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: afinador de pianos vendado, chapéu de feltro liso, diapasão |
| `arte/personagens/christine.png` (17x24) e `arte/folhas/christine.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabelo curto descolorido, cachecol coral, banjo nas costas |
| `arte/personagens/raoul.png` (19x26) e `arte/folhas/raoul.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: grandalhão careca, poncho cor de trigo, concertina |
| `arte/personagens/moreau.png` (19x23) e `arte/folhas/moreau.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: inventora de cabelo branco em nuvem, guarda-pó âmbar, rolos de planta |
| `arte/personagens/prendick.png` (19x22) e `arte/folhas/prendick.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabeça de lampião de cobre, vidro âmbar e olhos deitados, placas de verdete, almotolia de latão na mão |
| `arte/personagens/cavor.png` (19x18) e `arte/folhas/cavor.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um bassê caixa de ferramentas, rabo de mola |
| `arte/personagens/griffin.png` (15x25) e `arte/folhas/griffin.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: corredora de touca de aviador, camisa mostarda, sapatos de mola |
| `arte/personagens/montgomery.png` (19x23) e `arte/folhas/montgomery.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: aprendiz de franja preta, macacão cinza-claro, chave que é também pincel |
| `arte/personagens/dupin.png` (19x26) e `arte/folhas/dupin.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabelo grisalho em cuia, capa de chuva cor de osso, lupa na bengala |
| `arte/personagens/ichabod.png` (19x25) e `arte/folhas/ichabod.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: apicultor de véu, macacão creme, fumigador |
| `arte/personagens/usher.png` (19x25) e `arte/folhas/usher.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: trança cobre, casaco de tweed, argola de gazuas e prancheta |
| `arte/personagens/madeline.png` (19x26) e `arte/folhas/madeline.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabelo branco curto, casaco esmeralda, chapéu creme e binóculo de ópera |
| `arte/personagens/seward.png` (19x25) e `arte/folhas/seward.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: chefe de caravana barbudo, casaco de escamas de bronze, dragãozinho verde |
| `arte/personagens/holmwood.png` (19x26) e `arte/folhas/holmwood.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: porteira de cabeça raspada, casaco branco e ferrugem, alabarda com cadeado |
| `arte/personagens/katrina.png` (19x24) e `arte/folhas/katrina.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: ruiva de cachos curtos, avental azul, girassóis na cesta das costas |
| `arte/personagens/brom.png` (19x21) e `arte/folhas/brom.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um galo de colete listrado |
| `arte/personagens/baltus.png` (19x25) e `arte/folhas/baltus.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: cabelo grisalho curto, camisa verde de manga dobrada, bandeja de canecas |
| `arte/personagens/knickerbocker.png` (19x26) e `arte/folhas/knickerbocker.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: meirinho idoso, risca de giz marrom, chapéu-coco, carimbo gigante |
| `arte/personagens/armitage.png` (19x23) e `arte/folhas/armitage.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: gorro verde justo com uma vela em cima, torre de livros nas costas |
| `arte/personagens/pickman.png` (19x25) e `arte/folhas/pickman.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: barrigudo de barba ruiva, viseira aberta, giz na vara e placa |
| `arte/personagens/herbert.png` (19x18) e `arte/folhas/herbert.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: salamandra lilás de guelras verdes, sentada na metade da casca |
| `arte/personagens/carter.png` (19x26) e `arte/folhas/carter.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: um íbis velho de poncho índigo, com luneta |
| `arte/personagens/ward.png` (19x25) e `arte/folhas/ward.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: mergulhadora de lona, capacete de cobre embaixo do braço |
| `arte/personagens/fritz.png` (19x21) e `arte/folhas/fritz.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: barba ruiva quadrada, um olho fechado, avental preto |
| `arte/personagens/waldman.png` (19x21) e `arte/folhas/waldman.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: ferrador de cabelo curto castanho-escuro, barba em duas pontas, túnica verde, tenaz com ferradura |
| `arte/personagens/krempe.png` (19x23) e `arte/folhas/krempe.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: gorro ferrugem, poncho azul-petróleo, arminho no ombro |
| `arte/personagens/safie.png` (19x24) e `arte/folhas/safie.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: barba até o joelho, manto azul-água, chifre de beber |
| `arte/personagens/kirwin.png` (19x26) e `arte/folhas/kirwin.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: rosto aberto, trança negra, asas de cisne, vestido carmim |
| `arte/personagens/felix.png` (19x26) e `arte/folhas/felix.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: cabelo grisalho curto, manto vinho, punho enfaixado sem a mão |
| `arte/personagens/agatha.png` (19x25) e `arte/folhas/agatha.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: manto de penas de falcão, vestido musgo, colar de âmbar |
| `arte/personagens/ernest.png` (19x26) e `arte/folhas/ernest.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-21, de uma descrição escrita aqui: barba branca, casaco creme, faixa de arco-íris, trompa |
| `arte/personagens/fairfax.png` (19x26) e `arte/folhas/fairfax.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: governanta alta de coque grisalho e vestido verde-musgo, molho de chaves e prumo de latão |
| `arte/personagens/temple.png` (19x21) e `arte/folhas/temple.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: contador baixinho de colete tijolo e pala verde de guarda-livros, peneira redonda debaixo do braço |
| `arte/personagens/poole.png` (19x25) e `arte/folhas/poole.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: alfaiate magricela de bigode fino e casaco azul-claro, fita métrica no pescoço, cabide com uniforme vazio no ombro |
| `arte/personagens/nelly.png` (19x26) e `arte/folhas/nelly.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-24, de uma descrição escrita aqui: uma urubu-fêmea governanta de avental listrado azul e branco, prancheta com a lista e lápis |
| `arte/personagens/joseph.png` (19x23) e `arte/folhas/joseph.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-24, de uma descrição escrita aqui: um besouro rola-bosta gari, de casco verde-garrafa e macacão laranja, vassoura de piaçava e uma bola de papel amassado que ele rola |
| `arte/personagens/margaret.png` (20x26) e `arte/folhas/margaret.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: guarda-livros jovem de casaco mostarda, coque atravessado por um giz, lousa de moldura clara com três colunas de giz (o coque e os traços foram acertados à mão pela Arte) |
| `arte/personagens/martling.png` (19x23) e `arte/folhas/martling.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: moça miúda de black power grande com faixa turquesa, jaqueta jeans turquesa sobre camiseta amarela, celular num aro de luz |
| `arte/personagens/brouwer.png` (20x26) e `arte/folhas/brouwer.png` | Desenho do estúdio, pintado e animado pelo Astra 6.3 (Codex) em 2026-12-22, de uma descrição escrita aqui: mulher alta e esguia de cabelo preto bem curto com franja de lado, colete azul-petróleo sobre camisa mostarda de mangas dobradas, saia grafite, ábaco de madeira |

Peça de terceiros leva o autor e a licença no `origem.toml`; sem licença, não vai na cópia. Das que o painel mostra, hoje
é só a letra. Todas as figuras de `arte/personagens` e de `arte/folhas` e o CEO são desenho do estúdio: as
descrições partiram de traços gerais (o ofício, o porte, o temperamento) de personagens de jogos, sem usar arte deles, e o
rosto, o traje e as cores são nossos.

**Contorno do elenco: `#1b1420`**, fechado, um pixel, igual em todas as folhas, até 12 cores por figura. O #2b1f2e
(`CONTORNO` do `tema.js`) segue nos bonecos desenhados pelo código.

## Regras da casa do painel

Valem para toda mudança na cara do painel. Até 2026-12-21 17:43 eram as que o crítico cego recebia, palavra por
palavra; desde então card do estúdio não passa pelo crítico: quem fez confere a tela contra estas regras e põe a captura no card como
prova.

1. O painel é em português do Brasil.
2. Nada na tela é inventado: card, status, número, hora e progresso vêm dos eventos das sessões e dos boards. A barra
   de progresso é uma conta sobre os cards.
3. O estúdio é um prédio só: as salas são dos setores e os times dos jogos as dividem. Cada pessoa tem a sua mesa, e
   os bonecos andam pelo prédio.
4. Na tela do estúdio dá para ver quem é do time de cada jogo e quem está trabalhando agora.
5. Tudo em pixel art: pixels nítidos, sem borrão, um tamanho de pixel por peça. A letra é uma só, em pixel.
6. Nenhum texto cortado no meio de uma palavra, saindo da caixa ou por cima de outro texto.
7. Nenhuma arte ou texto provisório, nenhum emoji colorido no meio da pixel art.
8. Cabe sem barra de rolagem na cena em 1440x900, 1920x1080 e 2560x1440.
9. As faixas dos times não cobrem a cena: ficam numa barra própria, fina, logo acima do prédio, sem encostar nele, e o
   prédio aparece inteiro, do teto ao chão.
10. Portas e corredores se encontram e fazem sentido: os bonecos andam pelas passagens, sem atravessar parede, móvel
    nem a mesa de outra pessoa, e sem sumir num lugar e aparecer noutro.

## Para capturar a tela (portões e prova no card)

As poses de um card do painel são estas, sempre com os mesmos números. Fotografe as que a mudança toca, antes e depois, e
compare; o que o card não disse que muda tem de sair idêntico, pixel a pixel. Elas estão prontas em
`estudio/ferramentas/captura/poses.json`, com a cena parada e todos os nomes à vista (`?parado=1&passo=1&semente=7&nomes=todos`):

| Pose | O que mostra | Janela |
|---|---|---|
| 1 | o estúdio, e o recorte 2x do alto à esquerda | 1920x1080 |
| 2 | o time do primeiro jogo aceso, e o recorte 2x da lateral | 1920x1080 |
| 3 | a câmera na Engenharia de Gameplay | 1920x1080 |
| 4 | a aba Jogos | 1920x1080 |
| 5 | o estúdio | 1440x900, tela 2x |
| 6, 7 e 8 | o estúdio | 2560x1440, 3440x1300 e 3440x1440 |
| 9 | o estúdio com os dados do momento | 3440x1440 |
| 10 | o time do segundo jogo aceso | 3440x1440 |
| 11, 12 e 13 | a câmera no Conhecimento (e o recorte 2x da lateral), no Áudio e na Produção | 1920x1080 |
| 14 e 18 | a ficha de uma pessoa: quem produz o primeiro jogo, e quem coordena a Arte | 1920x1080 |
| 15 | a aba Liga, e o recorte 2x da lateral | 1920x1080 |
| 16 e 17 | a câmera no Design e na Arte | 1920x1080 |
| 19 e 20 | sob medida: a rajada de 8 quadros a 0,25 s com gente andando, e o recorte 2x da Produção. Não estão no arquivo | 1920x1080 |
| 21, 22 e 23 | a câmera na sala do CEO, na Direção e no RH | 3440x1440 |
| 24 | a aba Jogos | 3440x1440 |
| 25 | a aba Perguntas | 1920x1080 |
| 26 | a ficha do CEO | 3440x1440 |

O que se vê com 0, 1, 3 e 5 jogos, na cena e na aba Jogos, em 3440x1440 e 1920x1080, está em
`estudio/ferramentas/captura/poses-jogos.json`. `?jogos=n` (0 a 5) põe no estado de exemplo os jogos da casa e completa com
inventados, sem capa.

Parâmetros do endereço que o tema entende: `?tela=jogos`, `?time=FAR`, `?sala=arte`, `?parado=1` (ninguém passeia),
`?semente=n`, `?passo=1` (o relógio da cena só anda com `temaAvancar(segundos)`, para tirar quadros a passo fixo).

A ferramenta é `bin/estudio captura <trabalhos.json> <pasta de saída>`, sob a trava `captura`:

```json
[{"nome": "estudio", "url": "http://127.0.0.1:8765/?parado=1&passo=1&semente=7", "exemplo": false}]
```

- A `url` que começa com `/` vale no painel da porta `EMPRESA_PORTA` (8765 sem ela): o mesmo arquivo de poses serve para o
  painel da casa e para o de teste.
- Sem `w` e `h` a janela é de 3440x1440 a 1x. Os outros campos (recorte, clique, quadros, JS antes da foto)
  estão no alto de `estudio/ferramentas/captura/captura.mjs`; o JSON do `cap.mjs` antigo serve como está.
- Sem `"exemplo": false` ela mostra o estado de exemplo, com o aviso na tela: tudo inventado e fixo, até a hora
  (15/01/2026, 14:30), então duas fotos da mesma pose saem iguais com a casa em qualquer estado. Do servidor só
  passa o cadastro (pessoas, salas, etapas, nome e cor dos jogos), e a página não pede nem manda nada a ele. Campo novo no
  estado se inventa em `estudio/ferramentas/captura/exemplo.js`: um teste que não veio nesta cópia o acusa pelo
  nome. As abas Relatório, Consumo e Liga não têm dado inventado: fotografe-as com `"exemplo": false`.
- Com `"exemplo": false` a passagem de turno abre sozinha por cima da cena (o Chrome é novo a cada rodada). Para fechá-la:
  `"antes": "document.getElementById('mesa-fechar').click()"`.
- Ela espera o Chrome (3 tentativas, de 60, 120 e 180 s), as fontes, as imagens, a rede e o primeiro estado do painel,
  segura o relógio e os dados ao vivo e só aceita a foto quando duas seguidas saem iguais. Cena que não para em 3 s
  (as luzes, com `?parado=1` sem `?passo=1`) é congelada num instante só, e a linha da foto diz isso.
- Saída 0: todas as fotos paradas. Saída 1: alguma foi reprovada, com o motivo na linha dela, e o que havia na tela fica em
  `<nome>.instavel.png`. Texto cortado, erro de página e rede vêm no `sonda.json` e nas linhas `ERROS`, sem reprovar.
- Saída 2: nada foi fotografado. Entre os motivos está o nome repetido: cada trabalho, quadro e recorte da lista grava
  um arquivo com o nome dele, então dois iguais são recusados antes de o Chrome abrir, com os nomes na mensagem.
- Ao sair, por fim normal, desistência ou interrupção, ela fecha todos os processos do Chrome que abriu, achados pela
  pasta de perfil dela, e apaga a pasta. Se ela mesma for morta à força (SIGKILL), um processo à parte faz isso.
- `bin/estudio captura comparar <antes> <agora>` compara dois PNG, ou duas pastas pelo nome do arquivo, pixel a pixel:
  quantos mudaram e em que caixa. Saída 0 só com tudo igual e nenhuma foto sem par.

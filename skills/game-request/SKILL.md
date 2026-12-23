---
name: game-request
description: "Transforma o pedido de um jogo, nas palavras do dono, num brief que se confere na tela, e submete a um crítico cego tudo o que o jogador vê antes de mostrar o resultado ao dono. Use no começo de qualquer pedido de jogo (feature, arte, mapa, interface, animação, efeito, câmera), num ajuste do que já está pronto, numa troca de número e antes de dizer que uma mudança visual está pronta."
---

# Do pedido ao pronto

O brief evita construir outra coisa que não a pedida. O crítico cego evita mostrar como pronto o que só parece pronto para
quem construiu. Vale para qualquer jogo e qualquer programa de agentes, e as regras do repositório do jogo vencem.

## 1. Entender o pedido

1. Copie o pedido como o dono o escreveu. Ele fica no alto do brief e não se reescreve.
2. Leia as regras do jogo, o que já foi decidido sobre o assunto e o estado atual da parte que vai mudar. Rode o jogo e
   olhe: o pedido fala do que está na tela, não do que está no código.
3. Procure as palavras com duas leituras. "Deixe a sala mais escura" pode ser menos luz ou paredes de outra cor. Se as
   leituras dão telas diferentes, pergunte antes de construir e descreva o que o dono veria em cada uma:

   > "Mais escura" pode ser:
   > A. a mesma sala com a luz reduzida: os cantos somem e a tocha vira o ponto mais claro da tela;
   > B. a mesma luz com pedra mais escura: tudo continua visível, em tons mais fechados.
   > Recomendo a A, porque o resto da fase já usa a tocha como guia.

   Se as leituras dão a mesma tela, escolha uma, anote a escolha no brief e siga.

## 2. Escrever o brief

Uma página que responde a seis perguntas. A que não se aplica fica com o motivo, para se ver que não foi esquecida.

| Parte | A pergunta |
|---|---|
| **Pedido** | O que o dono disse, copiado, e como ficou cada palavra de duas leituras |
| **Na tela** | O que alguém vê ou faz no jogo depois da mudança, uma linha por coisa, sem abrir o código |
| **Fica de fora** | O que esta tarefa não faz, e o que ela encontra no caminho e deixa igual: telas, saves, controles, estilo |
| **Como se confere** | Para cada linha de **Na tela**: o teste, a medição ou a captura, o comando, o aparelho e a resolução, e o valor que aprova ("60 quadros por segundo na cena com 40 inimigos") |
| **Se apertar** | O que se corta primeiro quando o tempo, a memória ou a tela não dão para tudo, e o que não se corta nunca |
| **O que o dono recebe** | As capturas, os arquivos e os registros que chegam a ele no fim |

A parte **Na tela** é a que mais falha. Uma linha serve quando duas pessoas olhando a mesma captura dão a mesma resposta:

- Não serve: "O baú fica mais interessante."
- Serve: "Abrir o baú leva 0,4 s, e o item aparece acima da tampa, nunca atrás dela."

Lembre dos estados que ninguém pede e todo mundo encontra: vazio, cheio, desligado, selecionado, texto mais comprido,
menor tela aceita.

Mostre o brief ao dono e espere a palavra dele quando houver leitura em aberto, feature nova, visual novo ou horas de
trabalho. Nos outros casos, registre o brief junto da tarefa e comece.

## 3. Mexer no que já existe

Quem joga hoje não pode perder nada com a mudança. Por isso, nunca se corta para caber: o que já funciona.

1. Antes de mudar, capture as telas vizinhas e liste-as em **Fica de fora**, pelo nome.
2. Depois, repita cada captura (cena, semente, câmera, resolução, instante) e compare os arquivos.
3. As da lista têm de sair iguais. A que saiu diferente é defeito, mesmo que tenha ficado mais bonita.
4. Cena que varia sozinha (partícula, relógio, sorteio) se congela para a captura. Se não der, diga a variação que duas
   capturas sem mudança nenhuma já têm e compare com ela.

**Ajuste de número:** traduza o pedido para número antes de tocar nele. "Um pouco mais rápido" vira "de 120 para 138
pixels por segundo (+15%)". Meça no jogo rodando, antes e depois, do mesmo jeito, e relate as duas medidas. O valor
escrito no arquivo não é medida.

## 4. Passar pelo crítico cego

Obrigatório para toda mudança que o jogador vê, antes de o dono ver. Primeiro passam as conferências do brief: não se gasta
uma rodada com o que um teste já reprova. Som não se julga por captura. Esboço para o dono escolher uma direção não
passa por aqui.

**As cenas.** Escolha-as antes da primeira rodada e não as troque: a tela em jogo, os estados do brief e a situação mais
cheia que o jogador encontra. Para cada uma:

- a tela inteira, na resolução do jogo;
- o recorte da parte que mudou, ampliado 2 vezes ou mais por número inteiro, sem suavizar;
- se algo se mexe, uma sequência de quadros seguidos, numerados, que cubra o movimento do começo ao fim.

Defeito achado fora dessas cenas acrescenta uma cena, nunca substitui outra.

**A rodada.**

1. Crie uma pasta só para ela, com as capturas, as referências aprovadas e as regras visuais do jogo. Os nomes dos
   arquivos dizem a cena ("caverna-inteira.png"), nunca a intenção nem a versão ("sombra-corrigida.png").
2. Abra um agente novo, sem histórico, num modelo no mínimo tão capaz quanto o de quem construiu. Quem construiu, a
   continuação dele e um crítico de rodada anterior não servem.
3. Entregue o [critic.md](critic.md) tal como está, com os campos preenchidos, e nada mais. Ele não recebe o código, o
   pedido, o brief, o que mudou, os defeitos anteriores nem o número da rodada. Explicar a intenção estraga a rodada: o
   jogador também não vai recebê-la.
4. Guarde o laudo no registro e apague a pasta da rodada. Confira o caminho antes de apagar: só a pasta que você criou.

O laudo vale para a versão capturada. Mudou depois algo que o jogador vê, a rodada é outra.

## 5. Saber quando acabou

O crítico dá a cada defeito um nível: **grave**, **médio** ou **menor**. Os critérios estão no `critic.md`.

- **Pronto:** a última rodada, com todas as cenas, não tem grave nem médio. Menor pode sobrar, e vai listado.
- **Travado:** o mesmo defeito grave ou médio continua depois de três consertos de ideias diferentes (o mesmo valor
  mexido três vezes é uma ideia só), ou o conserto depende de uma escolha do dono. Diga "não está pronto", com o que
  sobrou, o que já foi tentado e a decisão que falta.
- **Nenhum dos dois:** conserte e abra outra rodada. Não há número máximo.

Só o laudo encerra, nunca a opinião de quem construiu. "O crítico exagerou" e "ninguém vai notar" não fecham defeito.

**Pôr de lado** um defeito só com uma de duas provas: a decisão do dono, com a data e as palavras dele, ou a referência
aprovada que mostra a mesma coisa. Ele fica na lista, com a prova ao lado, e deixa de contar se outro crítico o achar.

## 6. Entregar

1. As capturas finais, ao lado das de antes quando a mudança é em algo pronto.
2. Cada linha de **Na tela**, com a conferência dela e o resultado: passou, não passou ou não avaliado. Não avaliado não é
   passou.
3. As medidas de antes e depois, inclusive a que contrariou o esperado.
4. O registro das rodadas, uma linha por rodada (versão, graves, médios, menores, o que se consertou), e o último laudo.
5. Os menores que sobraram, os defeitos postos de lado e as escolhas que você fez e o pedido não dizia.

Depois apague o que restou do material do crítico: ficam os laudos e as capturas da entrega. O crítico limpo não é a
aprovação do dono. Se ele reprovar, vale o que ele disse, e a reprovação vira linha do próximo brief.

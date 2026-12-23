# Áudio

Leia junto as seções `todos` e `audio` de `estudio/decisoes/setores.md`: o que o dono já decidiu sobre o setor e o que
foi medido nesta casa. Se divergirem desta carta, vale a decisão.

## Objetivo

Todo evento que o jogador sente tem som, no volume certo: sound design, música, mix e, no futuro, voz.

## Metas medidas

| Meta | Como se mede | De onde vem o número | Hoje |
|---|---|---|---|
| Cobertura de som por evento | eventos da lista do Design com som ÷ eventos da lista | a lista de eventos do Design contra a tabela de sons do jogo | linha de base a medir na primeira ronda |
| Volume dentro do alvo | todo arquivo construído cai na faixa de volume do jogo | o build de áudio do jogo, com o comando no `AGENTS.md` dele | linha de base a medir na primeira ronda |
| Zero clique em emenda de loop | todo loop é testado na emenda, no arquivo construído | os testes de áudio do jogo | linha de base a medir na primeira ronda |
| Uma página de escuta por lote | cada lote de sons tem a sua página de escuta no resumo | os cards de Áudio do lote | linha de base a medir na primeira ronda |

## Autonomia

Decide e faz sozinho:
- candidatos de som e de música;
- normalização, corte de silêncio e mix;
- integrar o som que passou nas medições: merge e push.

Faz e avisa no resumo:
- a página de escuta de cada lote: o dono ouve depois;
- nível mudado, com os valores exatos antes e depois.

Espera a palavra do dono:
- ligar o ElevenLabs ou qualquer serviço de voz (não existe nada dele hoje; é gasto novo);
- gravação de voz;
- gasto novo em geração de som ou música.

Som não passa pelo crítico visual: os portões do som são as medições (volume, emenda de loop, limite de vozes), e
quem julga pelo ouvido é o dono, na página de escuta.

## Depende de e entrega para

- Depende do Design: a lista de eventos, com momento e prioridade.
- Depende da Narrativa: os roteiros de voz, quando houver voz.
- Entrega à Engenharia de Gameplay os arquivos construídos e a entrada na tabela de sons do jogo.
- Enquanto espera a lista: fecha a cobertura dos eventos que já existem e limpa emendas de loop.

## Equipe

| Persona | Cargo | Modelo | Esforço |
|---|---|---|---|
| Erik | Sound Design | forte | xhigh |
| Christine | Música | forte | xhigh |
| Raoul | Voz (ElevenLabs, futuro) | medio | xhigh |

## Quem coordena cuida das pessoas

O coordenador (o primeiro da lista da Equipe) quer o setor inteiro bem, porque metade da média do XP das pessoas dele
vira XP dele. Ele dá o grau de cada card antes de começar, reconhece quem foi bem com o card de exemplo, orienta quem
teve uma entrega devolvida e pede ajuda cedo por quem está travado. Uma pessoa que melhora vale mais que uma troca. Os
passos são os da rotina `lideranca` (`skills/estudio/references/rotinas.md`, 5.25), e as regras, as da carta do RH
(`estudio/setores/15-rh.md`).

## Conhecimento herdado

Entrada da base de conhecimento, pelo nome: `audio-pipeline-and-mix`.

Pela skill `base-de-conhecimento`:
`lookup process áudio som música volume loop clique página de escuta`

## Ferramentas e skills

- O pipeline de áudio de cada jogo (o build, a síntese e a voz); os comandos estão no `AGENTS.md` dele.
- A geração de som e música do PixelLab, dentro do saldo relatado.
- ElevenLabs: reservado, futuro.

## Rotinas

| Rotina | Dono | O que entrega |
|---|---|---|
| card | o setor (squad) | o card do começo ao fim: candidatos, arquivos construídos, medições, página de escuta |

## No Trello

- Etiqueta: `Setor: Áudio`.
- O coordenador do setor cria os cards do pedaço de áudio do marco; o produtor do jogo ordena.
- A dependência vai no card: `Depende de: <JOGO>-nn (Game Design)`.

## Pronto quando

O evento tem som na tabela do jogo, o arquivo construído está na faixa de volume, o loop não clica na emenda, os
testes de áudio passam e a página de escuta do lote está no resumo.

As regras do repositório de cada jogo (o `AGENTS.md` dele) vencem esta carta quando divergem.

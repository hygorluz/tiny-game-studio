# Estágios dos jogos e a conta do progresso

Todo jogo do estúdio está em um de oito estágios. Cada estágio tem um portão: o que o jogo tem de mostrar para sair dele
e entrar no seguinte. Mudar um jogo de estágio é rumo do jogo: espera a palavra do dono. O que o dono
decidiu sobre os portões está em `estudio/decisoes.md` e nos arquivos que ele aponta.

## Os oito estágios

| Nº | Estágio | O portão, em uma linha |
|---|---|---|
| 1 | Conceito | Uma página, pilares e referências |
| 2 | Protótipo | O núcleo jogável responde à pergunta do protótipo |
| 3 | Fatia vertical | Um trecho com qualidade final e pipeline provado |
| 4 | Produção | Conteúdo sendo construído por marcos |
| 5 | Alpha | Jogável de ponta a ponta, com testers de fora |
| 6 | Beta | Conteúdo fechado: polimento, balance, tradução |
| 7 | Lançamento | Build final e loja no ar |
| 8 | Pós-lançamento | Correções e atualizações |

Um jogo entra no Conceito por uma ideia da "Incubadora" que o dono mandou seguir. Daí em diante, o que o deixa passar de
um estágio ao seguinte é o portão daquele estágio, abaixo.

## Os portões

O texto é o que o dono aprovou. Cada portão é o que um jogo tem de mostrar para sair do estágio e entrar no seguinte, em
duas listas: **tem de existir** se confere olhando; **tem de funcionar** só se confere jogando ou medindo. Item que
ninguém mediu é "não avaliado" e não conta como passou. `bin/estudio jogos <chave> --portao` lista os itens do próximo
portão de um jogo, lidos deste arquivo.

### 1 · Conceito → Protótipo

- **Tem de existir:**
  - a página de conceito (a pergunta que a primeira versão jogável responde, o laço em 2 a 4 passos, no máximo 7
    features, o que fica de fora, a parte mais arriscada, a condição de matar, os pilares com um teste cada) e as
    referências.
- **Tem de funcionar:**
  - a pergunta do protótipo se responde com "não" (não é "é divertido?").

### 2 · Protótipo → Fatia vertical

- **Tem de existir:**
  - o núcleo jogável, em pasta própria;
  - a resposta à pergunta, escrita.
- **Tem de funcionar:**
  - alguém jogou o laço inteiro do zero, sem ajuda;
  - as seis respostas de quem jogou estão no card;
  - a resposta vem com a medição ou a sessão de jogo.

### 3 · Fatia vertical → Produção

- **Tem de existir:**
  - um trecho de 3 a 5 minutos com qualidade final;
  - o pipeline de assets, testes e build usado nesse trecho.
- **Tem de funcionar:**
  - crítico cego sem grave nem médio no trecho;
  - um jogador novo completa o laço sozinho;
  - a build exportada passa na fumaça;
  - a suíte passa.

### 4 · Produção → Alpha

- **Tem de existir:**
  - o jogo de ponta a ponta, do começo ao fim;
  - uma build exportada.
- **Tem de funcionar:**
  - uma partida inteira na build exportada, sem travar;
  - o save de uma sessão carrega na seguinte.

### 5 · Alpha → Beta

- **Tem de existir:**
  - a build nas mãos de testers de fora;
  - a lista do conteúdo, fechada.
- **Tem de funcionar:**
  - todo relato de tester virou card;
  - nenhum bug S1 aberto;
  - a varredura de balance sem achado crítico.

### 6 · Beta → Lançamento

- **Tem de existir:**
  - a candidata a versão, com nome (versão, commit, tag proposta), a lista de mudanças e o plano de volta;
  - a página de loja em rascunho.
- **Tem de funcionar:**
  - a rotina `candidata` dá "pronta";
  - a auditoria de segurança sem crítico nem alto;
  - as três línguas vistas no jogo;
  - a sessão longa sem vazamento.

### 7 · Lançamento → Pós-lançamento

- **Tem de existir:**
  - a build final e a loja no ar;
  - a tag da versão.
- **Tem de funcionar:**
  - a build baixada da loja abre e joga.

### 8 · Pós-lançamento

Não tem saída: segue por marcos de correção e atualização.

## Como um portão de estágio se julga

- O portão é de quem **entra**: julga-se o que o próximo estágio exige, não o que o atual já fez.
- Cada item do portão é de um de dois tipos: **tem de existir** (um arquivo, uma build, uma página) ou **tem de
  funcionar** (alguém jogou, o teste passou, a medição deu o número). Existir não prova funcionar.
- Cada item responde reprovado, ressalva, não avaliado ou passou, com de onde veio a resposta. "Não avaliado" (ninguém
  jogou, não há medição) nunca conta como passou. Ressalva só avança com o risco aceito por decisão datada do dono. O
  portão passa só com todos os itens das duas listas em "passou".
- O laudo do portão é um card em "Perguntas para você", com os itens e a resposta de cada um: mudar de estágio é
  rumo do jogo.
- A rotina `metas` lê, a cada abertura, os itens do próximo portão de cada jogo (`bin/estudio jogos --portao`) e diz a
  resposta de cada um, com a fonte. Aponta também quando um fato desmente o portão que o jogo já passou. Ela não muda o
  estágio: um jogo em Alpha é medido contra "Alpha → Beta".
- Os portões 1 a 3 (Conceito, Protótipo e Fatia vertical) seguem a rotina `piloto`: página de conceito com campos fixos,
  pergunta que se pode responder com não, sessão de jogo, e seguir, pivotar ou matar decidido pelo dono.

## Onde cada jogo está hoje

O que sustenta o estágio de cada um, com a data em que se leu, está nas decisões (`estudio/decisoes.md` e os arquivos que
ele aponta).

O estágio e o marco de cada jogo ficam em `estudio.toml` e no card do jogo na lista "Portfólio" do board do estúdio. O
produtor do jogo mantém os dois iguais.

## Progresso

A barra de progresso é uma conta, não uma opinião:

```
progresso do marco = cards feitos ÷ cards do marco
```

Tudo lido do Trello, do board do jogo. Nada é digitado à mão.

| Lista do board | Conta como |
|---|---|
| Na main · para você ver | feito |
| Concluído | feito |
| A fazer (marco) | do marco, ainda não feito |
| Em produção | do marco, ainda não feito |
| Portões e crítico | do marco, ainda não feito |
| Bloqueado | do marco, ainda não feito |
| Perguntas para você | fora do marco: é uma decisão do dono, não é trabalho |
| Caixa de entrada | fora do marco: é ideia, ainda não é trabalho |
| Recursos | fora do marco: são links |
| Portfólio (board do estúdio) | fora do marco: é o card de cada jogo |

- "Na main · para você ver" já conta como feito: o trabalho passou nos portões e está na main. O dono ver depois não
  segura a barra.
- A pergunta respondida vai para "Concluído" e continua fora da conta, no total e nos feitos. Se ela virou trabalho, com
  o mesmo card numa lista de trabalho ou em "Na main · para você ver", conta como qualquer card do marco.
- Um card que o dono reprova não volta atrás na conta: o comentário vira card novo, que entra no total.
- Board sem card de marco: a barra fica vazia. Ela só se enche com dados do Trello.
- O board guarda só o marco corrente. Quando o marco fecha, o produtor do jogo escreve o resumo no card "Marco atual"
  da lista Recursos (o que entrou, o que ficou, os números medidos), arquiva os cards de "Concluído" e troca o marco em
  `estudio/estudio.toml`. Assim a conta nunca mistura dois marcos. O fechamento segue a rotina `marco`.
- **Linha de base do marco:** quando o marco começa, o produtor anota no card "Marco atual" quantos cards ele tem.
  Card que entra depois é inchaço, medido contra essa linha: até 10% segue; de 10% a 25% é ressalva, dita no
  resumo; acima de 25% vira pergunta para o dono, com os cortes propostos nesta ordem: o que o escopo do marco já
  deixava de fora, o que foi construído e não passa no portão (cortar ou polir), o que nenhuma linha do escopo
  nomeia. Nunca se propõe cortar o que ele mandou manter.
- A conta se confere à mão: contar as listas do board, tirar as perguntas respondidas que estão em "Concluído" e
  comparar com o que `bin/estudio jogos` mostra.

## Em aberto

- A aba Jogos do painel mostra o progresso de cada jogo; `bin/estudio jogos` dá a mesma conta em texto. A resposta
  de cada item do portão ainda não aparece no painel: sai da rotina `metas`, no texto da abertura.

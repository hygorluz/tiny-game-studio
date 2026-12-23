# Como o estúdio trabalha

O porquê das regras, numa leitura. A regra em si está no [REGRAS.md](../REGRAS.md), o caminho do card em
[fluxo.md](../estudio/fluxo.md) e o que o dono decidiu em `estudio/decisoes.md`. Onde este texto e um deles discordam, vale o
outro.

## A forma: uma matriz

Cada **jogo** é uma célula pequena: um produtor e um board. Cada **setor** é do estúdio e atende todos os jogos com as mesmas
regras, as mesmas ferramentas e uma base de conhecimento só. Um jogo novo custa um bloco de configuração, um board e um
produtor. A equipe é a mesma.

## As ideias que sustentam as regras

- **Gerir e fazer são sessões diferentes.** A sessão que opera o estúdio abre gente, repassa o que mudou e ouve o dono. Se ela
  também executa, ninguém está ouvindo quando ele fala.
- **O fim se escreve no começo.** O brief diz o que tem de ser verdade para o card acabar. Quem termina confere essa lista, e não a
  própria impressão.
- **Quem julga chega sem saber.** O crítico vê a captura e a referência. Se soubesse o que se tentou fazer, veria a intenção, e
  não a tela.
- **O que já funciona vem primeiro.** Numa mudança, a primeira prioridade é o que não pode sair diferente, com a captura ou o
  número que prova.
- **"Não avaliado" é uma resposta.** Um portão que não rodou não passou. Dizer isso custa uma linha; descobrir depois custa a
  versão.
- **Ninguém digita o progresso.** O painel lê os eventos das sessões e os boards. A barra de um jogo é uma conta sobre os cards.
- **Cada trabalho no seu modelo.** O nível de cada pessoa está no organograma, num lugar só, e o gasto aparece no nome dela.
- **O que se aprende fica escrito.** Antes de começar, a base de conhecimento; no fim, o que deu certo, o que falhou e por quê.

## Quem decide o quê

| Segue sem perguntar | Espera o dono | Só ele faz |
|---|---|---|
| tudo entre o card e a main, com os portões passados | o rumo de um jogo, o que vai a público, um gasto novo | login, senha, chave, compra |

Uma pergunta é um card com as opções e a recomendação. Enquanto ela espera, o resto anda.

## Trabalhar ao lado de outros

A máquina é uma e as sessões são várias.

- Cada card tem a própria pasta de trabalho do git. A pasta principal é a que o dono tem aberta.
- O que só cabe um por vez (a captura de tela, a main de um jogo) tem trava: `bin/estudio trava`.
- Cada um fecha o que abriu, pelo número do processo. Pelo nome, fecha o do vizinho.
- Uma limpeza com variável vazia apaga a pasta errada: use `"${VAR:?}"`.
- O ponto de retomada (`bin/estudio retomada`) se grava a cada passo. Sessão cai, e o que só estava na conversa se perde.

## O que o painel guarda, e o que não guarda

- Ele só atende nesta máquina, em `127.0.0.1`. Para fora, só lê os boards do Trello, e só se você ligar a chave dessa leitura.
- Os ganchos gravam resumos: a ferramenta, a pasta, a chave do card. Do pedido que você digita a uma sessão fica o tamanho, não o
  texto. A exceção é a conversa com o Gerente, que o painel mostra e guarda em `estudio/dados/`, só nesta máquina.
- Responder pelo painel não aprova permissão de ferramenta: isso se faz no terminal.
- `estudio/dados/` fica fora do git.

## Como acrescentar

- **Um jogo:** em `estudio/estudio.toml`, um bloco `[[jogo]]` (a chave, o nome e o `produtor`) e um `[[board]]` com a mesma
  chave; em `estudio/trello.toml`, os ids das listas e das etiquetas dele.
- **Um setor:** em `estudio/organograma.toml`, um `[[setor]]` com `carta`, as pessoas e as rotas; a carta em `estudio/setores/`; e
  a etiqueta `Setor:` nos boards. O prédio tem 15 salas, e o painel mostra as vagas.
- **Uma ferramenta:** uma pessoa no setor dono, uma `[[rota_ferramenta]]` para o painel saber quem a usa, a receita na carta do
  setor e a chave ligada pelo dono.
- **Uma rotina:** `[[delegacao]]` no organograma, os passos em `skills/estudio/references/rotinas.md`, a linha na tabela da skill
  `estudio` e a linha na carta do setor. Os quatro dizem a mesma coisa.

Depois de qualquer uma, `bin/estudio delegacao` tem de listar as rotinas sem erro.

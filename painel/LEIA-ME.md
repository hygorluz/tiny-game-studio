# O painel por dentro

Um servidor em Python, só com a biblioteca padrão, e uma página em HTML e JavaScript puros. Ele lê os eventos das sessões e os boards,
decide quem está fazendo o quê e mostra. Nada nele é digitado à mão.

```bash
bin/estudio painel start      # sobe em http://127.0.0.1:8765
bin/estudio painel status
bin/estudio painel stop
bin/estudio exemplo           # um estúdio inventado, trabalhando; Ctrl-C fecha e apaga tudo
```

## As peças

| Arquivo | O que faz |
|---|---|
| `painel/servidor.py` | as rotas, a página e o aviso ao navegador a cada mudança |
| `painel/motor.py` | lê os eventos e decide a pessoa, o setor, o card e o estado de cada sessão |
| `painel/config.py` | junta a equipe padrão com o que é desta casa, e recusa a configuração errada dizendo o motivo |
| `painel/empresa.py` | o comando: tudo o que o `bin/estudio` não resolve sozinho |
| `painel/jogos.py`, `painel/boards.py` | os boards do Trello, o progresso de cada jogo e o que espera o dono |
| `painel/consumo.py` | os tokens e o custo estimado por pessoa, dia, modelo e card |
| `painel/liga.py`, `painel/rh.py` | o XP, os níveis, o ranking da semana e o livro das pessoas |
| `painel/hooks/` | os ganchos do Claude Code |
| `painel/dashboard/index.html` | a página; a cara dela é o tema, em `estudio/tema/` |

Os eventos ficam em `estudio/dados/`, um arquivo por dia. O formato, para quem quer escrevê-los de outro programa:
[CONTRATO-DE-EVENTOS.md](CONTRATO-DE-EVENTOS.md).

## Variáveis de ambiente

| Variável | Padrão | Para quê |
|---|---|---|
| `EMPRESA_PORTA` | `8765` | a porta do painel; os ganchos usam a mesma |
| `EMPRESA_DADOS` | `estudio/dados` | outra pasta de dados, para um ensaio |
| `EMPRESA_TRANSCRIPTS` | `~/.claude/projects` | de onde sai o consumo |
| `EMPRESA_SEM_GH` | `1` | o painel não chama o `gh` para acompanhar PRs |

O `EMPRESA_HOME`, a pasta do estúdio, é o `bin/estudio` que diz.

## A configuração

Dois arquivos, em `estudio/`. O `estudio.toml` tem o que é só desta casa: o nome, o dono, os jogos e os boards. O `organograma.toml` tem
a equipe, igual para todos. Cada seção dele está comentada no próprio arquivo:

| Seção | O que diz |
|---|---|
| `[empresa]` | o lema, o comando que abre a operação, se todo subagente tem nome |
| `[rastreador]` | as listas do board que são espera, pergunta ou não são trabalho |
| `[progresso]` | que listas contam como feito na barra de um jogo |
| `[modelos]` | o id do modelo de cada nível |
| `[[setor]]` | a sala, a cor, o coordenador, o modelo, o esforço e a carta |
| `[[funcionario]]` | o nome, o cargo, o setor e as skills de cada pessoa |
| `[[rota_descricao]]`, `[[rota_ferramenta]]` | quem assume um trabalho, pelo texto do pedido ou pela ferramenta usada |
| `[[etapa]]` | o caminho do card no quadro, e as listas do Trello de cada passo |
| `[[delegacao]]` | quem roda cada rotina, e por quê |
| `[ronda]`, `[expediente]` | de quanto em quanto tempo o painel confere o que parou |
| `[liga]` | os níveis e o bônus da semana |

Configuração errada não sobe. Confira com `bin/estudio delegacao`, que lista as rotinas, e `bin/estudio config`, que mostra os valores.

## Segurança

- O servidor só atende em `127.0.0.1`. Ação pela página exige a mesma origem e um token que ela recebe ao abrir.
- O que se responde pelo painel chega à sessão como recado, não como a palavra do dono. Permissão de ferramenta se aprova no
  terminal.
- Os ganchos cortam os textos e trocam por `***` o que parece um segredo.
- `estudio/dados/` só é lida pelo dono do computador, e fica fora do git.

## Limites

- Os ganchos prontos e a conta do consumo são do Claude Code. Outro programa: `manual/outros-programas.md`.
- O prédio tem três andares de cinco salas: no máximo 15 setores.
- Um estúdio por porta. Dois na mesma máquina disputam a 8765.

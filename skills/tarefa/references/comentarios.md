# Comentários no card

Três comentários por card, em markdown, pelo conector do Trello (`trelloWriteCard`, `add_comment`). Regras para
todos:

- Sem segredo, chave nem dado pessoal.
- Números medidos, não adjetivos. Links para a página de revisão, a branch, o commit, o CI.
- Curto: quem lê é ele e o próximo setor. Não é diário de investigação.
- O texto dele no card não se edita. O que você acrescenta vai em comentário.
- Cards sempre como `CHAVE · rótulo` quando um comentário cita outro card.
- A última linha é a assinatura, `— <funcionário>, <setor> (rotina <rotina>)`: o conector só tem a conta dele, e
  comentário sem assinatura se lê como dele
  ([trello.md](../../estudio/references/trello.md#ler-os-comentários-de-um-card)).

## 1. Brief (antes de executar)

```markdown
**Brief · <setor> · <data>**

**O que se quer:** <o que o card entrega e a barra>
**Na tela:**
- <uma linha por coisa que se vê>
**Como se confere:** <cada portão e o que ele tem de dar; poses do crítico; janelas, línguas, orçamento de quadro>
**Não muda:** <capturas que têm de sair idênticas; regras da casa e do jogo que valem aqui; linhas da base (entrada e linha)>
**Vem primeiro:** <o que vence se não der para ter tudo | a ordem de sempre>
**Entrega:** <arquivos e registros, pelo nome>
**Depende de:** <CHAVE-n (estado) | nada> · **Entrega para:** <setor e contrato | ninguém>

— <funcionário>, <setor> (rotina <rotina>)
```

Brief grande: o comentário leva o que se quer, o que se vê na tela e a entrega, e o link do arquivo no repositório do jogo.

## 2. Na main (só quando os portões e o crítico passaram)

```markdown
**Na main · <data> · <commit curto>**

**Entregue:** <o que mudou, em uma ou duas linhas, como se vê no jogo>
**Página de revisão:** <link> (capturas ao lado das referências e do que havia)
**Crítico cego:** <n> rodadas; última no commit <commit curto>: graves 0 | médios 0 | menores <n>
**Portões:** <testes: n/n> · <medições e o número que passa> · desempenho <antes → depois, média e p95>
**Prova por linha do escopo:**
| linha do escopo | prova (teste, sonda, captura, medição) | resultado |
|---|---|---|
| <a linha> | <o arquivo e a função, a pose, o número> | passou |

**Decisões próprias:** <cada escolha que o card não disse e o jogador nota, com onde está | nenhuma>
**Não avaliado:** <portão ou linha que não rodou, e por quê | nada>
**Posto de lado:** <apontamento → a decisão datada dele que o cobre | nada>
**Não feito:** <o que ficou de fora e por quê | nada>
**Entrega para:** <setor que recebe, com o que ele precisa saber | ninguém>

— <funcionário>, <setor> (rotina <rotina>)
```

Se os portões ou o crítico **não** passaram, este comentário não existe: use o terceiro.

O que está em "Não avaliado" não conta como passou. Se é portão do card, o card não vai para a main. Se é algo que
só ele avalia (o som, de ouvido), fica dito ali para ele ver primeiro.

Card de bug leva mais uma linha: `**Teste de regressão:** <arquivo e função | nenhum, com o motivo>`.

## 3. Travado ou esperando

```markdown
**Travado · <data>**

**O que trava:** <a causa real, com o número ou a linha do log>
**Quem destrava:** <setor e card | o dono: a ação exata | ferramenta fora do ar>
**O que resta:** <lista do crítico que sobrou, com a severidade | passos que faltam>
**Rodadas:** <tabela ou "nenhuma">
**Enquanto isso:** <o que segue em outro card>

— <funcionário>, <setor> (rotina <rotina>)
```

Não está pronto: diga assim, sem suavizar.

## Pergunta para ele

Não é comentário: é um card em "Perguntas para você", no formato do [trello.md](../../estudio/references/trello.md#pergunta-para-ele). No card que
espera, uma linha com o link da pergunta.

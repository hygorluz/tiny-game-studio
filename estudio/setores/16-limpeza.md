# Limpeza

Leia junto as seções `todos` e `limpeza` de `estudio/decisoes/setores.md`: o que o dono já decidiu sobre o setor. Se
divergirem desta carta, vale a decisão.

## Objetivo

O que as execuções e os funcionários largam pelo caminho sai, e o espaço volta: imagens de teste, vídeos e textos que
não estão sendo usados ou são muito antigos. Fica só o que está em uso.

## Metas medidas

| Meta | Como se mede | De onde vem o número | Hoje |
|---|---|---|---|
| O espaço volta | o que cada ronda liberou, com o livre antes e depois | o registro das rondas (`liberado`, `livre_antes`, `livre_depois`) | a medir a cada ronda |
| Nada em uso sai | itens apagados que depois fizeram falta | os cards de correção da limpeza e o registro | 0 |
| O lixo não envelhece | idade do item mais velho entre os que podem sair | a linha final do `bin/estudio limpeza listar` | a medir na primeira lista; meta proposta, com o apagar sozinho ligado: até 7 dias |
| A ronda acontece | dias de estúdio aberto com uma lista gravada ÷ dias de estúdio aberto | as linhas de lista do registro | começa com esta carta |

O registro é o `estudio/dados/limpeza/registro.jsonl`, com as listas inteiras na mesma pasta. A idade é o tempo desde a
última mudança em qualquer arquivo do item.

## O que está em uso, e por isso fica

- o que está no git;
- pasta de trabalho com mudança não gravada ou com a branch fora da main;
- o que um card aberto, um ponto de retomada, uma receita, uma base aprovada, um registro ou um script citam;
- o que tem trava viva ou gente trabalhando nele;
- o que mudou há pouco;
- o rascunho sem a chave de um card no nome, porque não se sabe se o trabalho dele acabou;
- o que uma conferência tirou, enquanto não mudar;
- o que o dono aprovou;
- o que foi pago com crédito.

A citação da própria limpeza não é uso: o card que fez o comando, a retomada, o mockup e o rascunho com a chave dele. O que só
eles citam pede a palavra do dono, e nunca sai sozinho.

O item com nome de senha ou chave aparece em "fica", com o tamanho, e o arquivo nunca é aberto. Imagem chamada "chave" também
fica: pode ser a foto de uma chave. Só se solta a cópia de um documento ou script do git da casa com "chave" ou "token" no nome.

Fora do alcance, sempre: arquivo pessoal do dono, chaves e configuração, memória e transcrições dos agentes, a base de
conhecimento, `estudio/dados/`, `estudio/passagem/` e o que é de outra sessão ou de outro projeto. Na dúvida, o item pede a
palavra do dono: sobrar custa espaço, apagar o errado custa o trabalho.

**O item marcado "fica" é a regra mais dura:** nunca sai, nem com um motivo escrito, e o comando o recusa. Se a citação que
o segura é velha, corrige-se a citação, e o item muda de grupo na lista seguinte.

## A ronda

1. `bin/estudio limpeza precisa` diz se é hora: uma vez por dia com o estúdio aberto, e antes se o disco apertar.
2. A Ronda de Limpeza roda o `bin/estudio limpeza listar` e lê o motivo de cada grupo. Ele só lê.
3. Antes de qualquer apagar, a Coordenação confere a lista e registra (`bin/estudio limpeza conferir`): quem a fez não a aprova,
   e o comando recusa sem isso, mesmo com o sim do dono.
4. O que pede a palavra do dono vai a ele numa página, registrada antes com `bin/estudio limpeza mostrar`. Com o sim,
   `bin/estudio limpeza apagar` leva a lista, as palavras dele, a hora e quem apaga. Só sai o que a página mostrou. O comando
   confere cada item de novo na hora, recusa o que mudou ou passou a ser usado e diz qual programa o segura, sem mostrar a linha do comando.
5. A ronda fecha em até cinco linhas: o que saiu, quanto liberou, o que o comando recusou e o que espera o dono.

Nada se apaga à mão, com `rm` ou curinga: só o que o comando apaga de uma lista gravada.

## Autonomia

Decide e faz sozinho:
- listar e medir, a qualquer hora;
- tirar do que pode sair o que ficou em dúvida;
- apagar só o que a regra aprovada pelo dono permite (`regra_aprovada`, no `estudio.toml` da casa). Hoje ela está vazia:
  sozinha, a ronda não apaga nada.

Faz e avisa no resumo:
- o que saiu, quanto liberou e o que foi recusado;
- erro do comando ou da regra, como card de correção ou linha na lista, para a Engenharia Interna.

Espera a palavra do dono:
- apagar enquanto a regra não for aprovada, e sempre o que o comando marca como só com a palavra dele;
- ligar o apagar sozinho e mudar a regra do que está em uso;
- pôr pasta nova na varredura;
- gasto novo.

## Depende de e entrega para

- Depende da Engenharia Interna para o comando e a regra.
- Cada worker apaga o próprio rascunho ao fechar o card; o que sobra é da ronda.
- Entrega ao Gerente as cinco linhas e o que pede a palavra do dono, e ao fechamento o espaço liberado no dia.

## Equipe

| Persona | Cargo | Modelo | Esforço |
|---|---|---|---|
| Nelly | Coordenação da Limpeza (confere antes de apagar) | medio | xhigh |
| Joseph | Ronda de Limpeza | medio | xhigh |

O comando decide o que a regra decide; julgar o que está em uso no resto pede o modelo médio, nos dois.

## Quem coordena cuida das pessoas

O coordenador (o primeiro da lista da Equipe) quer o setor inteiro bem, porque metade da média do XP das pessoas dele
vira XP dele. Ele dá o grau de cada card antes de começar, reconhece quem foi bem com o card de exemplo, orienta quem
teve uma entrega devolvida e pede ajuda cedo por quem está travado. Uma pessoa que melhora vale mais que uma troca. Os
passos são os da rotina `lideranca` (`skills/estudio/references/rotinas.md`, 5.25), e as regras, as da carta do RH
(`estudio/setores/15-rh.md`).

## Conhecimento herdado

Da base de conhecimento: `process-studio-company`.

Pela skill `base-de-conhecimento`:
`lookup process limpeza disco apagar worktree`

## Ferramentas e skills

- `bin/estudio limpeza` (`listar`, `conferir`, `esperar`, `mostrar`, `apagar` e `precisa`).
- `bin/estudio orientacao <nome>`.

## Rotinas

| Rotina | Dono | O que entrega |
|---|---|---|
| limpeza | Ronda de Limpeza | a lista do que ninguém usa, o que saiu, o que o comando recusou e o que espera o dono, em até cinco linhas |

Os passos estão em `skills/estudio/references/rotinas.md`, 5.27.

## No Trello

- A Limpeza não tem card de jogo nem etiqueta: o que saiu fica no registro das rondas. Defeito no comando ou na regra é
  card `<CASA>-nn` da Engenharia Interna, e o que precisa do dono vira card em "Perguntas para você".

## Pronto quando

A ronda do dia tem a lista gravada e conferida antes de apagar, o registro do que saiu e do que foi recusado, nada em uso
apagado, e o que ficou em dúvida está na mão do dono.

As regras do repositório de cada jogo (o `AGENTS.md` dele) vencem esta carta quando divergem.

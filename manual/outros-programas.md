# Usar o estúdio com outro programa de agentes

O estúdio foi feito e testado com o Claude Code. As regras, as skills e o painel são texto e Python: outro programa os usa, e o que
falta nele se resolve à mão. **Nada desta página foi testado com outro programa.** Confira na documentação do seu.

## O que ele precisa oferecer

| O quê | Para quê | Se não tiver |
|---|---|---|
| ler um arquivo de instruções | `AGENTS.md`, `REGRAS.md` e `estudio/decisoes.md` em toda sessão | peça a leitura dos três no começo |
| skills (`SKILL.md`) | operar o estúdio e levar um card | peça: "leia `skills/tarefa/SKILL.md` e siga" |
| subagentes, cada um com o seu modelo | vários cards ao mesmo tempo, e o crítico que não viu o trabalho | uma execução separada para cada um |
| ganchos | o painel ao vivo, e as recusas (modelo errado, publicar sem o dono) | mande os eventos à mão, e **não publique nada sem o dono** |
| conector do Trello | ler e escrever os cards | qualquer integração que leia o board |

## Aparecer no painel

O painel lê um arquivo de eventos, uma linha por evento. O gancho `bin/estudio hook registrar` escreve essa linha a partir de um JSON
na entrada. Um adaptador só precisa chamá-lo quando:

1. a sessão começa e termina;
2. a pessoa manda um pedido;
3. uma ferramenta começa e acaba;
4. um subagente começa e acaba;
5. o turno termina.

Os exemplos prontos estão em "Aparecer no painel", no [AGENTE-DE-FORA.md](../AGENTE-DE-FORA.md); todos os campos, no
[contrato de eventos](../painel/CONTRATO-DE-EVENTOS.md). O adaptador roda em segundo plano e nunca faz a ferramenta falhar.

## As rondas

No Claude Code, a sessão aberta com `/estudio operar` repete as rondas. Sem isso, o agendador do sistema chama o seu programa no modo
não interativo, com um pedido curto:

> Leia o AGENTS.md. Rode a rotina `ronda` como a skill `skills/estudio/SKILL.md` descreve. Não fale com o dono: termine com RESUMO,
> o que precisa dele e o próximo passo.

Uma execução por rotina, com a trava dela, para duas não se cruzarem.

## Os modelos

Os níveis e os ids estão em `[modelos]`, no `estudio/organograma.toml`. Troque os ids pelos do seu programa. O gasto por pessoa sai das
transcrições do Claude Code: em outro programa, a aba do consumo fica vazia.

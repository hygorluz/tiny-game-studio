# Modelos e tokens

## Quem faz o quê

A sessão principal decide e escreve. Trabalho mecânico com saída grande vai para um subagente que devolve só a
conclusão: o dump fica no contexto dele. Os níveis (forte, médio, rápido, o da Arte e o de emergência) viram ids de modelo pelo
`[modelos]` do organograma: `bin/estudio delegacao <rotina>` dá o modelo e o esforço de cada rotina. Todo
subagente leva os dois nos parâmetros `model` e `effort`, e a descrição dele começa pelo nome da rotina
(`mecanico: esperar o CI`, `critico <CHAVE> r1 (Dupin)`): o gancho `bin/estudio hook delegacao` confere e recusa o
que não bate. Rotina de um setor (o crítico, a ronda, o marco, o worker de card) nomeia quem faz entre parênteses, e
o par é o dessa pessoa: `bin/estudio delegacao <rotina>` lista quem roda e o par de cada um.

| Trabalho | Rotina (`delegacao`) | Brief curto, com o formato da resposta |
|---|---|---|
| Esperar CI ou export e tirar as linhas que importam | `mecanico` | "Rode `bin/estudio ci <PREFIXO>` a cada 60 s, por no máximo 4 minutos, até a linha trazer o commit <sha> com passou ou reprovado; devolva a saída inteira, ou que ainda não saiu. Export: a conclusão e as linhas de erro, no máximo 10." |
| Ler log e achar o erro | `mecanico` | "Do log em <caminho>, devolva as 5 últimas exceções com a mensagem, sem a pilha." |
| Contar, listar, comparar arquivos | `mecanico` | alvo e padrão explícitos; resposta em tabela |
| Sincronizar um board do Trello | `entrada` | a receita do [trello.md](../../estudio/references/trello.md#sincronizar-um-board); devolve contagens e o que mudou |
| Causa raiz, desenho, decidir entre opções | `card` (sessão principal ou subagente) | o brief do card |
| Código, cenas, testes | `card` | o brief do card |
| Arte | `card-arte` (o modelo da Arte, pelo Codex) | [arte-astra.md](arte-astra.md) |
| Crítico cego | `critico`, subagente **novo a cada rodada** | o `critic.md` da `game-request`, e nada mais |
| Merge, push, CI, export, teste de fumaça | `build` | [portoes-e-main.md](portoes-e-main.md) |
| Comentário do card, texto para ele, linhas da base | sessão principal | — |

- **O crítico nunca é mais barato que quem fez, e nunca é o modelo da Arte.**
- Subagente mecânico nunca escreve no Trello, nunca faz merge e nunca publica: só lê e mede.
- Num card do estúdio (`<CASA>-nn`) a leitura avulsa não é da `mecanico`, que é da Produção: rode você mesmo o comando ou, se a
  saída não cabe no seu contexto, abra uma `consulta-estudio <CASA>-nn: <o que ler>`, com o par de `$E delegacao`.
- Não delegue o que cabe num comando com saída filtrada (um `gh … --jq`, um `grep -c`): o brief custa mais que o
  comando.
- Ao abrir um subagente, ponha no brief as linhas da base que tocam a parte dele, ou mande-o rodar o lookup. As
  lições dele vão no bloco `LIÇÕES:`, que o gancho guarda para a rotina `conhecimento` gravar.
- **Entrega de subagente se confere no fato, não na resposta:** o commit existe, o arquivo está em disco, o card
  está na lista. Artefato nomeado que não existe é passo falhado, por mais fluente que seja o relato. Faltou:
  retome o **mesmo** subagente dizendo o que faltou (o contexto dele ainda está lá). Segunda falta: card em
  "Bloqueado", com o que falta. Subagente que pulou um passo nunca fecha como completo.
- **Tarefa pequena e nova abre um agente novo com brief curto**, em vez de retomar um de contexto enorme.
- **Ninguém espera parado mais de 4 minutos:** quem depende de um CI, de um export ou de uma trava grava a retomada e devolve;
  a espera fica com quem o abriu, em segundo plano.
- **Texto que o jogador lê nunca sai do nível rápido:** nomes, falas, descrições, texto de interface e as três
  línguas pedem pelo menos o nível médio.
- As rotinas de setor (`balance`, `marco`, `candidata`, `seguranca`, `piloto`, `suite`) estão em
  [rotinas.md](../../estudio/references/rotinas.md#514-rotinas-de-setor-a-trilha-própria-com-passos), cada uma com o dono e o
  modelo em `bin/estudio delegacao`.

## Quando um limite derruba o worker

O erro da API (o limite de uso, uma falha do servidor) encerra o subagente no meio, sem aviso a ele. O gancho
`bin/estudio hook queda` faz na hora o que ele não pôde: solta as travas dele, menos as de quem segue vivo;
põe no topo do ponto de retomada do card as linhas `>> CAIU` (a hora, o motivo, a pasta e a branch com o que ficou sem
commit, as travas soltas, as últimas ações), com a nota dele inteira embaixo; e o painel mostra "caiu" nos gargalos até
alguém voltar ao card.

**Retomar, nesta ordem:**
1. **A sessão que o abriu ainda está aberta:** mande mensagem ao mesmo agente, pelo id que está no ponto. O mesmo worker volta com o
   contexto inteiro. Diga a ele para ler `$E retomada <CHAVE>` e pegar as travas.
2. **Ela fechou:** worker novo no mesmo card, pela rotina dele, que começa por `$E retomada <CHAVE>` e trabalha na pasta e
   na branch que o ponto diz. Trabalho sem commit se confere e se commita antes de seguir.
3. **Nos dois casos:** as travas do caído foram soltas: pegue de novo antes de seguir. `card-<CHAVE>` com outro worker
   nela quer dizer que ele já assumiu o card: pare e diga a quem o abriu.

**Reserva de modelo:** as regras de modelo (`REGRAS.md`, "Quem faz com qual modelo") valem também quando uma cota acaba.
Ninguém sai do nível dele por causa disso, e onde elas não dão outro caminho o card espera:
- **O modelo de emergência acabou:** a `emergencia` para. O card volta ao modelo dele, com o que já se aprendeu; se ele já
  falhou no card, vai para "Bloqueado" com a hora em que a cota volta.
- **O modelo da Arte acabou:** o card de arte vai para "Bloqueado" com a hora em que a cota volta. Outro modelo não desenha no
  lugar.
- **O forte, o médio, o rápido ou a cota geral acabou:** quem é daquele nível para, e o card espera com a retomada
  gravada. Trocar de modelo aí é decisão dele.
- **A casa não freia** o despacho por cota: a sessão que opera avisa em 90, 95 e 98%, e o dono decide.

## Hábitos que economizam

- **Saída filtrada sempre:** `--jq`, `grep -E '<padrão>'`, `| head`, `cut -c1-200`. Nunca `cat` de log ou JSON
  inteiro. Imagem não se despeja no contexto: abra só a que vai julgar.
- **Esperas em segundo plano:** uma espera com uma notificação só, sem perguntar de novo a cada minuto.
- **Uma rodada do jogo por vez:** rodada pesada em paralelo distorce a medição das duas.
- **Capturas no tamanho do alvo, recortes 2x só do que mudou:** uma rodada do crítico com 22 imagens já custou
  441 mil tokens. Mantenha em 12 a 16.
- **Edição por script com âncora:** confira que o trecho aparece uma vez antes de trocar.
- **Não reler** arquivo que você acabou de editar, entrada da base já lida, saída já vista.
- **Trello:** leia um card pelo endereço em vez do board inteiro; a leitura do board é da rotina de entrada.
- **Codex:** `codex exec … < /dev/null`, com o stdin fechado. Aberto, ele fica esperando entrada e não começa.
- **Uma pergunta por vez**, com a opção recomendada primeiro.

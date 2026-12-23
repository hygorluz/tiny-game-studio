# Contrato de eventos

O painel não conversa com o harness. Ele **lê um arquivo**. Quem trabalha (uma sessão de agente, um subagente, uma
ferramenta) grava uma linha JSON por evento em:

```
<EMPRESA_DADOS>/eventos-AAAA-MM-DD.jsonl        # padrão: <EMPRESA_HOME>/dados/eventos-<dia local>.jsonl
```

O servidor (`servidor.py`) acompanha esse arquivo em tempo real (relê a cada ~0,5 s a partir do último byte lido) e passa
cada linha ao motor (`motor.py`), que decide quem está fazendo o quê no escritório.

No Claude Code, quem escreve o arquivo é o hook `hooks/empresa-registrar.py` (ligado em `.claude/settings.json`).
**Em outro harness, basta escrever as mesmas linhas.** Pode ser um plugin, um wrapper do CLI, um callback do SDK ou um
script que lê o log do harness. O hook do Claude Code é só um adaptador.

## Regras do arquivo

- Uma linha = um objeto JSON, em UTF-8, terminado em `\n`. Sem vírgula entre as linhas e sem array em volta.
- O arquivo só recebe linhas novas no fim (append). Nunca reescreva o arquivo. Com mais de um processo gravando, use
  lock: o hook usa `fcntl.flock`.
- Há um arquivo por dia, pelo fuso local da máquina. Na virada do dia o servidor passa sozinho para o arquivo novo.
- Permissões: a pasta fica com `0700` e o arquivo com `0600`. Os eventos citam pastas, comandos e chaves de card.
- **Não grave conteúdo sensível.** Grave resumos curtos, com segredo mascarado. O hook corta textos em 120 a 320
  caracteres e troca `TOKEN=…`, `--password …`, `Authorization: Bearer …`, sequências longas de base64 e números com 7
  ou mais dígitos por `***`. Não grave o texto do prompt: o hook grava só o tamanho (`tam`), as chaves de card que achou
  e o comando, quando o prompt começa com `/`. A conversa com o Gerente tem arquivo próprio (seção abaixo).
- Linha inválida (JSON quebrado) é ignorada. Campo desconhecido é ignorado. Evento desconhecido não faz nada.

## Campos comuns a todos os eventos

| campo  | tipo | obrigatório | o que é |
|--------|------|-------------|---------|
| `ev`   | string | sim | o tipo do evento (tabela abaixo) |
| `ts`   | string ISO 8601 (com fuso) **ou** número (epoch em segundos) | sim | quando aconteceu. Ex.: `"2026-12-18T14:03:21.512+00:00"` |
| `sid`  | string | sim | id da sessão do agente principal. É ela que vira "uma pessoa" no escritório |
| `cwd`  | string | recomendado | pasta de trabalho. O nome da pasta pode trazer o card (`api-proj1234` vira `PROJ-1234`) e o repo |
| `aid`  | string | em subagente | id do subagente. Com `aid`, o evento é do subagente, não da sessão |
| `atype`| string | em subagente | tipo do subagente (ex.: `general-purpose`, `code-review`). Ajuda a rotear pela skill |
| `tuid` | string | opcional | id da chamada de ferramenta. Liga o `PreToolUse` do `Agent` ao `SubagentStart` |
| `cards`| lista de strings | opcional | chaves de card citadas no evento (`["PROJ-12"]`), em maiúsculas, na ordem em que aparecem. No máximo 5; 20 quando `[rastreador] tipo = "trello"` |

As chaves de card seguem `[rastreador].chaves` do organograma. `INT-n` é sempre a tarefa interna. Sem chaves
configuradas, vale o padrão `[A-Z][A-Z0-9]+-\d+`.

`cards` é o que o texto **cita**, não o que existe: quem decide se uma chave citada vira card é o motor. Com
`[rastreador] tipo = "trello"` ele só aceita a de card conhecido (veja o `LEIA-ME.md`, seção `[rastreador]`), e por
isso o gancho manda até 20: a chave de verdade pode vir depois de várias de exemplo.

## O mínimo para o painel funcionar

Cinco coisas. Com elas o mapa anda, os balões aparecem e a fila de decisões funciona:

| o quê | eventos | o que acende no painel |
|---|---|---|
| **sessão** | `SessionStart`, `SessionEnd` | a pessoa entra no escritório e senta na mesa do setor. No fim, levanta e sai |
| **turno** | `UserPromptSubmit`, `Stop` | "trabalhando" ao receber pedido. No `Stop`, ou entrega e vai ao café, ou para na fila do CEO se terminou com pergunta |
| **ferramenta** | `PreToolUse` (e, se der, `PostToolUse`) | o balão com a atividade ("Editar api/views.py"), o contador de ações, o gráfico por hora, os atendimentos rápidos de outros setores (rastreador, chat, deploy) |
| **subagente** | `PreToolUse` com `tool: "Agent"` + `SubagentStart` + `SubagentStop` | um funcionário de outro setor (ou um freela) assume a tarefa. O setor vem da skill, do `atype` ou da descrição (`[[rota_descricao]]`) |
| **pergunta** | `PreToolUse` com `tool: "AskUserQuestion"` **ou** `Stop` com `pergunta: true` **ou** `Notification` | a pessoa vai para a fila "aguarda você", com alerta e notificação |

O resto é bônus. `PostToolUse` com dados do rastreador alimenta o quadro de cards. Com `gh`/PR alimenta "PR aberto".
`PostToolUseFailure` vira erro no feed.

## Eventos, um por um

Os exemplos usam o formato exato que o hook grava (JSON compacto numa linha só). Aqui eles aparecem quebrados para
leitura.

### `SessionStart`: abriu uma sessão
Campos: `origem` (`startup`, `resume`, `clear` ou `compact`).
```json
{"ts":"2026-12-18T11:00:00.000+00:00","ev":"SessionStart","sid":"s-7f3a","cwd":"/home/dev/workspace","origem":"startup"}
```
No painel: uma pessoa da sala base (o Gerente) senta. Com `origem: "startup"`, o expediente conta a sessão.

### `SessionEnd`: fechou a sessão
Campos: `motivo` (texto livre do harness, ex.: `"exit"`).
```json
{"ts":"2026-12-18T18:02:10.000+00:00","ev":"SessionEnd","sid":"s-7f3a","cwd":"/home/dev/workspace","motivo":"exit"}
```

### `UserPromptSubmit`: o usuário mandou um pedido
Campos: `cards`, `tam` (tamanho do prompt) e, quando o prompt começa com `/`, `comando` (até 40 caracteres) e, só para
`/empresa <sub>`, `arg` (uma palavra). `auto: true` marca o que ninguém digitou (notificação ou mensagem de
subagente, ronda que o agendador da sessão disparou), que não conta como resposta à pergunta pendente.
```json
{"ts":"2026-12-18T11:00:05.000+00:00","ev":"UserPromptSubmit","sid":"s-7f3a","cwd":"/home/dev/workspace","cards":["PROJ-101"],"comando":"/tarefa","tam":15}
```
No painel: a sessão vai para "trabalhando" e o card entra no quadro. `/tarefa PROJ-101` põe a pessoa do PMO no card.
`/empresa operar` marca esta sessão como a do Gerente.

### `PreToolUse`: vai usar uma ferramenta
Campos: `tool` (nome da ferramenta), `resumo` (texto curto do que vai fazer, já mascarado), `cmd` (texto extra só para
roteamento, ex.: comando Bash mascarado ou `canal C0123`), `cards`, e conforme a ferramenta:

- `Agent`/`Task`: `desc` (descrição da tarefa), `subtipo` (tipo do subagente) e `modelo` (modelo pedido, se houver)
- `Skill`: `skill` (nome da skill)
- MCP com `name`/`inputs` (estilo execute): `op` (operação)
- `Bash` e edição de arquivo, quando dizem em que card se **trabalha** (não o que o texto cita):
  - `travas`: `[["pegar", chave, segundos]]` e `[["soltar", chave]]`, das travas `card-<CHAVE>` do comando
  - `trabalha_em`: a chave do último `--dono <CHAVE>` de um comando do estúdio, ou a do worktree em que ele grava (`git add`,
    `commit`, `merge`…, ou o arquivo editado), pela branch ou pelo nome da pasta

  O gancho as tira do comando inteiro (`card_de_agora.py`), que não vai para o evento. Texto entre aspas, heredoc,
  comentário e `echo` não contam.
- `SendMessage` (a mensagem que continua um subagente): `para` (o id de quem a recebe) e, se a mensagem **abre** com a chave e
  dois-pontos (`PROJ-101: conferir…`), `retoma_em` (essa chave). Chave no meio do texto, ou sem os dois-pontos, é citação e não
  sai; a linha "Antes de tudo, rode … orientacao …" é pulada. O texto nunca é gravado.

```json
{"ts":"2026-12-18T11:00:09.000+00:00","ev":"PreToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace/api","tool":"Bash","resumo":"Rodar suíte de testes","cmd":"pytest -q","cards":[]}
```
```json
{"ts":"2026-12-18T11:01:00.000+00:00","ev":"PreToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace","tuid":"toolu_01","tool":"Agent","resumo":"Delegar: Root cause PROJ-101 loja-web","desc":"Root cause PROJ-101 loja-web","subtipo":"general-purpose","modelo":"opus","cards":["PROJ-101"]}
```
```json
{"ts":"2026-12-18T11:01:30.000+00:00","ev":"PreToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace","tuid":"toolu_02","tool":"SendMessage","resumo":"SendMessage","cards":[],"para":"a-91","retoma_em":"PROJ-102"}
```
```json
{"ts":"2026-12-18T11:02:00.000+00:00","ev":"PreToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace","tool":"AskUserQuestion","resumo":"Pergunta: Lanço 35m na PROJ-101 e movo para Code Review?","cards":["PROJ-101"]}
```
No painel: o balão mostra o `resumo`. Ferramentas que casam com `[[rota_ferramenta]]` viram atendimento rápido de outro
setor: transição no rastreador vai ao PMO, worklog ao Financeiro, `gh pr create` ao DevOps. `Agent` prepara a vaga do
subagente. `AskUserQuestion` põe a pessoa na fila "aguarda você".

### `PostToolUse`: a ferramenta terminou
Mesmos campos do `PreToolUse` (menos `trabalha_em`; `travas` só traz `[["negada", chave]]`, a trava que estava com outro), mais:

- `Agent`/`Task`: `aid_lancado` (id do subagente criado) e `async` (true/false)
- `Bash` com `gh pr`/`gh api`/`git push`: `gh: true` e `pr_url` (link do PR, se aparecer na saída)
- ferramenta do rastreador (nome com `jira`): `jira`, objeto com o que a resposta diz sobre cards:
  - `issues`: `[{"card","titulo","status","prioridade","tipo","horas_min"?}]` (título mascarado, até 60 itens)
  - `transicao`: `{"card","status"}`
  - `worklog`: `{"card","tempo","id"?,"started"?,"acao"?}`, onde `acao` é `add` ou `update`
  - `criado`: a chave do card criado

```json
{"ts":"2026-12-18T11:00:07.000+00:00","ev":"PostToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace","tool":"mcp__plugin_kit_jira__getJiraIssue","resumo":"jira: getJiraIssue PROJ-101","cards":["PROJ-101"],"jira":{"issues":[{"card":"PROJ-101","titulo":"Checkout — cupom aplicado duas vezes","status":"In Progress","prioridade":"High","tipo":"Bug"}]}}
```
```json
{"ts":"2026-12-18T15:20:00.000+00:00","ev":"PostToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace","tool":"mcp__plugin_kit_jira__transitionJiraIssue","resumo":"jira: transitionJiraIssue PROJ-101","cards":["PROJ-101"],"jira":{"transicao":{"card":"PROJ-101","status":"Code Review"}}}
```
```json
{"ts":"2026-12-18T15:25:00.000+00:00","ev":"PostToolUse","sid":"s-7f3a","cwd":"/home/dev/workspace/loja-web","tool":"Bash","resumo":"Abrir PR","cmd":"gh pr create --fill","gh":true,"pr_url":"https://github.com/exemplo/loja-web/pull/42","cards":[]}
```
No painel: o quadro de cards (título, status, etapa, horas), o feed ("PR aberto", "worklog 35m") e o avanço de etapa.
**Outro rastreador** (Linear, GitHub Issues…): grave `jira` com a mesma forma (`issues`/`transicao`/`worklog`). Ou grave
um evento `empresa`/`card` (abaixo). O nome do campo ficou `jira` por compatibilidade.

### `PostToolUseFailure`: a ferramenta falhou
Campos: os do `PreToolUse` mais `erro` (até 160 caracteres, mascarado).
```json
{"ts":"2026-12-18T11:03:00.000+00:00","ev":"PostToolUseFailure","sid":"s-7f3a","aid":"a-91","atype":"general-purpose","cwd":"/home/dev/workspace/api","tool":"Bash","resumo":"Rodar suíte","cmd":"pytest","erro":"exit code 1: 2 failed","cards":[]}
```
No painel: um "! erro" no feed e no balão. Conta para a métrica `erros` da Liga.

### `SubagentStart` e `SubagentStop`: subagente começou ou terminou
Campos: `aid` e `atype` (obrigatórios aqui). No `SubagentStop`, `resultado` (começo da resposta final, até 220
caracteres).
```json
{"ts":"2026-12-18T11:01:01.000+00:00","ev":"SubagentStart","sid":"s-7f3a","cwd":"/home/dev/workspace","aid":"a-91","atype":"general-purpose"}
```
```json
{"ts":"2026-12-18T11:20:40.000+00:00","ev":"SubagentStop","sid":"s-7f3a","cwd":"/home/dev/workspace","aid":"a-91","atype":"general-purpose","resultado":"Causa: o cupom é reaplicado no recálculo do frete."}
```
O `SubagentStop` só conta como tarefa concluída, e só rende XP, se o subagente tem **início registrado** (o
`SubagentStart`, ou o `PostToolUse` do `Agent` que diz o `aid_lancado` dele) e **trabalhou** desde o fim anterior: usou uma
ferramenta ou deixou `resultado`. O fim de quem não tem início aparece no histórico como "terminou sem início registrado",
sem XP. O Claude Code dispara o mesmo gancho quando termina uma execução interna dele (a sugestão da próxima mensagem, a
compactação, a pergunta lateral), com o tipo vazio e sem transcrição: o gancho marca `sem_transcricao: true`, e o painel
não mostra nem conta esse fim.

Os eventos de ferramenta **dentro** do subagente levam o mesmo `aid`/`atype`. Assim o balão é do funcionário que
executa a tarefa, não da sessão.

No painel: o subagente vira um funcionário (o dono da skill, ou o setor da descrição, ou um freela se o setor estiver
lotado). Se a descrição nomeia a pessoa entre parênteses, numa rotina de `[[delegacao]]`, o subagente é dela mesmo que
ela já tenha outro: ela conta todos (`trabalhos`, `outros` e `cards` em `/api/estado`) e nenhum freela nasce. Com
`[empresa] subagente_nomeado = true`, a rotina de dono fixo sem nome também é do dono, ocupado ou não; com `[empresa]
freela = false`, o que não é de ninguém, com o setor lotado, conta para quem tem menos trabalho nele. Ele trabalha na
mesa e, no `SubagentStop`, entrega ("✓ feito") e vai ao café.

O **card** do subagente é o do trabalho de agora, e não o da descrição com que nasceu (o mesmo subagente continua em outro
card por mensagem). Na ordem: a trava `card-<CHAVE>` que pegou por último e ainda segura (das pegas no mesmo comando, a do
card em que grava); o `trabalha_em`; a chave da descrição. Card concluído só vale se não houver outro (o que conta é se ele
já estava concluído na hora do evento, também na releitura do dia), e chave só citada não muda nada. A mensagem da sessão
que o **retoma** (a que chega com ele parado, ou que ele não leu antes de parar) com `retoma_em` o põe naquele card já no
`SubagentStart`: vence o que ele fez antes dela e perde para a trava, o `--dono` ou o worktree de depois. Vale mesmo que o
card já esteja concluído quando ela chega. A que ele lê no meio do turno e a de outro subagente não mudam o card. A troca
muda a conta por card daí em diante; a pessoa e o gasto dela não mudam.

### `StopFailure`: um erro da API encerrou o turno
Campos: `erro` (o tipo: `rate_limit`, `server_error`…) e `texto` (o erro como saiu, até 160 caracteres). Com `aid`, o
subagente caiu, e nenhum `SubagentStop` vem depois.
```json
{"ts":"2026-12-18T11:20:40.000+00:00","ev":"StopFailure","sid":"s-7f3a","cwd":"/home/dev/workspace","aid":"a-91","atype":"general-purpose","erro":"rate_limit","texto":"You've hit your limit"}
```
No painel: "caiu: …" no feed e um gargalo "caiu", crítico, com o motivo. Ele some quando o subagente volta (outro
`SubagentStart` com o mesmo `aid`), quando outro trabalha no mesmo card ou quando o card é concluído. A pessoa fica livre,
sem contar entrega. Sem `aid`, é a sessão: fica ociosa.

### `Stop`: a sessão terminou o turno
Campos: `texto` (fim da última resposta, até 320 caracteres) e `pergunta` (true se há `?` nos últimos 260 caracteres).
```json
{"ts":"2026-12-18T11:30:00.000+00:00","ev":"Stop","sid":"s-7f3a","cwd":"/home/dev/workspace","texto":"PR aberto e CI verde. Lanço 35m na PROJ-101 e movo para Code Review?","pergunta":true}
```
No painel: com `pergunta: true`, a pessoa vai para a fila do CEO com a pergunta no balão, e entram um alerta e uma
notificação. Com `false`, ela entrega e fica disponível.

### `Notification`: o harness pede atenção
Campos: `msg` (mascarado) e `tipo` (ex.: `permission_prompt`, `idle_prompt`).
```json
{"ts":"2026-12-18T11:05:00.000+00:00","ev":"Notification","sid":"s-7f3a","cwd":"/home/dev/workspace","msg":"Claude needs your permission to use Bash","tipo":"permission_prompt"}
```
No painel: pedido de permissão vira "aguarda você (responda no terminal)". O painel nunca aprova permissão.

### `empresa`: comandos da própria empresa (CLI e painel)
Quem grava esses eventos é o `empresa.py`, não o harness. Eles seguem o mesmo arquivo e os mesmos campos comuns, mais
`op`. Os mais úteis para integrar outro rastreador:

```json
{"ev":"empresa","op":"card","ts":1734530000.0,"card":"PROJ-104","titulo":"App — login social falha no iOS","status":"In Progress","proximo":"reproduzir no simulador","bloqueio":"","aguardando":""}
```
```json
{"ev":"empresa","op":"arquivar","ts":1734530100.0,"card":"PROJ-104"}
```
O `arquivar` tira o card do quadro. Com `tipo = "trello"`, o motor grava no card `arquivado` (o `ts`) e só o reabre
por um `card`, um `despacho` ou um `resposta` com card, um `jira` que o traz, ou uma escrita no card pela ferramenta do
rastreador, de `ts` igual ou maior; a chave citada num prompt ou numa ferramenta não o reabre.
O `card` leva também `sid`, opcional: a sessão que rodou o comando (o CLI o lê de `CLAUDE_CODE_SESSION_ID`). Com
`tipo = "trello"`, a sessão que citou um card que o painel ainda não conhecia e depois o declara fica presa a ele. Sem
`sid`, ou com o `sid` de outra sessão, o card é anotado e ninguém muda de card. `"dono": "ninguem"`, opcional, tira o dono
gravado do card; não há outro valor, porque o dono é quem trabalha nele.
Outros `op` (gravados pelo CLI e pelo painel): `reinicio` (o painel subiu: `inicio`, `pid`, `commit`, `dono` e `sid`; só registro,
o motor não muda nada com ele), `jira` (lote de issues), `conferido` (um board conferido sem mudança
desde a última leitura: conta como sincronia, sem tocar em card; com `tipo = "trello"`, o `prefixo` do `jira` e do
`conferido` diz qual board está em dia, e só a hora dele anda), `nota`, `ronda`, `turno`, `gerente`,
`revisao_time`, `despacho`, `resposta`, `resposta_fila`, `alerta_resolvido`. Veja `empresa.py --help`.
`resposta_fila` e `despacho` com `ninguem: true` dizem que não havia quem os levasse ao Gerente: nada conta como
decidido. A chegada é o `resposta` com `entrega: true` (`respostas`, quantas foram; `decisoes`, quantas delas estavam
guardadas). O texto não vai em nenhum deles.

## A conversa com o Gerente (outro arquivo)

A aba Gerente do painel mostra o que o Gerente escreveu ao dono. O texto não vai nos eventos: vai em
`<dados>/conversa/AAAA-MM-DD.jsonl`, um arquivo por dia, com as mesmas regras (uma linha por mensagem, só append com
`flock`, pasta `0700`, arquivo `0600`, segredo mascarado). O painel guarda 14 dias.

```json
{"ts":"2026-12-18T11:30:00.000+00:00","de":"gerente","via":"chat","sid":"s-7f3a","texto":"A ponte está **pronta**.\n\n- item um"}
```
- `ts`: ISO com fuso, ou segundos desde 1970. `texto`: a mensagem inteira, em Markdown. O painel nunca o trata como HTML.
- `de`: `gerente` ou `dono`. `via`: `chat`, ou `painel` para o recado escrito no painel (quem o grava é o servidor).
- **Só a sessão do Gerente:** o painel escreve o id dela em `<dados>/gerente-agora`. Arquivo vazio ou ausente: não grave.
- **Do Gerente, só a mensagem com que o turno acaba:** nunca a de um subagente, o texto entre duas ferramentas nem a saída
  de uma.
- **Do dono, só o que se prova que ele digitou:** aviso do sistema, mensagem de agente e rotina agendada não entram. Na
  dúvida, não grave.

No Claude Code, o hook `empresa-registrar.py` faz isso no `Stop` e no `UserPromptSubmit`. `python3 painel/conversa.py
importar <transcrição.jsonl>` traz as mensagens de hoje de uma sessão que já estava aberta.

## Como testar um adaptador novo

```bash
export EMPRESA_DADOS=$(mktemp -d)                    # pasta de teste, longe dos dados reais
python3 empresa.py servir --porta 8799 &              # painel em http://127.0.0.1:8799
D=$EMPRESA_DADOS/eventos-$(date +%F).jsonl
echo '{"ev":"SessionStart","ts":'"$(date +%s)"',"sid":"s-demo","cwd":"/tmp","origem":"startup"}' >> "$D"
echo '{"ev":"PreToolUse","ts":'"$(date +%s)"',"sid":"s-demo","cwd":"/tmp","tool":"Bash","resumo":"Rodar testes","cards":[]}' >> "$D"
echo '{"ev":"Stop","ts":'"$(date +%s)"',"sid":"s-demo","cwd":"/tmp","texto":"Posso seguir?","pergunta":true}' >> "$D"
```
Ou use o próprio hook, que faz a tradução: `echo '<payload do hook>' | EMPRESA_DADOS=… python3 hooks/empresa-registrar.py`.
Atenção: `servir` esconde de propósito as sessões cujo `sid` começa com `teste-` (servem para testes automáticos que
não podem aparecer para o CEO). Para ver o seu teste no painel, use outro `sid`, como no exemplo.

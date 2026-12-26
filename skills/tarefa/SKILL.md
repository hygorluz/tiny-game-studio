---
name: "tarefa"
description: "Rotina de trabalho num card do estúdio (<CHAVE>: a sigla do board e o número), do card à main, por cima das skills de jogos: acha o jogo pelo prefixo, lê o card no Trello, consulta a base de conhecimento, escreve o brief pela `game-request` e o comenta no card, trabalha em branch e pasta próprias, passa pelos portões de máquina e pelo crítico cego (sem teto de rodadas), faz commit, merge na main e push sem esperar, move o card para \"Na main · para você ver\" e grava o que aprendeu na base. Use quando o dono pedir \"/tarefa <CHAVE>\", \"trabalha no card X\", \"pega o <CHAVE>\", \"retoma o <CHAVE>\", e em qualquer pedido ligado a um card do estúdio, inclusive no meio do fluxo: rodar os portões, abrir o crítico, integrar na main, responder a uma reprovação dele. Card de arte é executado pelo setor de Arte, pelo Codex."
---

# Tarefa

Leva **um card** do Trello até a main. A forma do trabalho é a da skill `game-request` (brief, portões, crítico
cego); esta skill cuida do que é do estúdio: achar o jogo, ler e escrever no card, a dependência entre setores, a
autonomia de integrar e o registro. Siga a ordem. Não re-derive o que a base de conhecimento já responde.

Pronto é quando os portões passam, não quando o resultado parece certo.

## Configuração do estúdio

O texto diz a ação ("abra um subagente", "mande mensagem ao mesmo agente"). Como cada uma se faz no seu harness, e o que fazer
quando ele não a tem: a tabela "O harness", no começo de [skills/estudio/SKILL.md](../estudio/SKILL.md). Skill citada pelo nome
se lê como documento, se o harness não a carrega.

| Item | Valor |
|---|---|
| Pasta do estúdio e CLI | `CASA="$(cd "$(readlink ~/.claude/skills/estudio)/../.." && pwd)"` (sem o atalho, a pasta que tem `bin/estudio`) · `E=$CASA/bin/estudio` |
| Rastreador | Trello, pelo conector. Como ler e escrever: [trello.md](../estudio/references/trello.md); ids em `$E config board.<CHAVE>` |
| Prefixos | `$E config chaves`: a sigla do estúdio (`$E config estudio.sigla`: todo trabalho do próprio estúdio, de nenhum jogo) e a de cada jogo. `<JOGO>-nn` é card de jogo, `<CASA>-nn`, do estúdio, e `<CHAVE>`, qualquer um |
| Jogo → repositório | `$E jogos <PREFIXO>` (lido de `$CASA/estudio/estudio.toml`) |
| Listas | Caixa de entrada → A fazer (marco) → Em produção → Portões e crítico → Na main · para você ver → Concluído; desvios: Bloqueado, Perguntas para você |
| Regras | `$CASA/REGRAS.md` e `$CASA/estudio/decisoes.md` (os dois, sempre), a carta do setor (`$CASA/estudio/setores/`), e o `AGENTS.md` do jogo, que **vence** dentro do repositório dele |
| Brief | comentário no card; pedido grande também no repositório do jogo, onde o `AGENTS.md` dele mandar |
| Base de conhecimento | `base-de-conhecimento` |

## 1. Achar o jogo e ler o card

1. `$E jogos <PREFIXO>`: repositório, engine, estágio, marco e board. Todo trabalho do próprio estúdio, pequeno ou
   macro, é card `<CASA>-nn` no board do estúdio, e o card do estúdio nunca é associado a jogo: é
   tarefa interna do estúdio, no repositório do estúdio, fora do time e da barra de qualquer jogo. Trabalho num jogo
   é card do board daquele jogo.
2. Ache o card pela chave (o número está no endereço; a última leitura do board tem o endereço) e leia-o
   inteiro: descrição, etiquetas, comentários, checklists.
3. Tire dele: o pedido com as palavras de quem pediu, o **setor dono** (etiqueta `Setor:`), o tipo, o marco, o
   "Depende de:", o "Entrega para:" e o "Pronto quando:".
4. **Dependência:** se um card de "Depende de:" ainda não está em "Na main · para você ver" nem em "Concluído",
   este card não começa. `$E card <CHAVE> --aguardando "<CHAVE-dep> (<setor>)"`, mova-o para "Bloqueado" com um
   comentário de uma linha e pare aqui: diga em PRÓXIMO o próximo card da trilha do seu setor.
5. **Orientação:** `$E orientacao <seu nome>`, no começo e a cada retomada: como você está, o que foi bem, o que melhorar e a
   quem pedir ajuda. O XP vem da entrega limpa que entra na main, no grau que o coordenador deu ao card, e outra pessoa a
   confere e registra. Falha que você mesmo conta não tira nada do grau; portão pulado ou resultado inflado zera a entrega.
   Card sem grau conta como simples até o RH rever: peça-o ao coordenador em PRÓXIMO, sem esperar por ele.
6. **Ponto de retomada:** `$E retomada <CHAVE>`. Se existe, leia antes de tudo: é onde a última sessão parou (o
   que já passou, o próximo passo, a branch e a pasta, o que não refazer).

## 2. Consultar a base de conhecimento e as regras

- `base-de-conhecimento lookup process <palavras do card>`, em inglês e nas palavras dele em
  pt-BR. Leia as entradas que ele nomear antes de mexer na área delas.
- Siga as linhas de `rules`, parta das receitas de `works`, não repita uma linha de `fails` sem dizer o que
  mudou, reaproveite os `numbers`. Confira que arquivo, função ou flag citados ainda existem.
- Leia a carta do setor dono e o `AGENTS.md` do jogo. As regras que valem para este card viram as CONSTRAINTS do
  brief.
- Procure de novo, com as palavras da área, antes de: escolher um caminho, gerar arte ou som, mexer em número,
  depurar um erro, escrever teste ou medição, e ao escrever o brief de um subagente.
- Quando uma linha da base decide algo, diga em uma linha qual (entrada e linha).
- **A descrição de cada comando** que você roda, daqui ao fim do card, é uma frase curta em português do Brasil ("Rodar
  os testes da lateral"): é ela que o painel mostra. O brief de um subagente pede o mesmo a ele.

## 3. Escrever o brief

Siga a skill `game-request` e escreva o brief no molde dela, com os nomes que ela der às partes. O que ele tem de responder no
estúdio, e o que o estúdio acrescenta, está em [references/brief.md](references/brief.md). Depois:

1. confira o **pronto para começar** (a lista está no `brief.md`): escopo que se confere, o tipo de prova de cada
   linha, a área do card, dependências na main, nenhuma pergunta aberta que mude o primeiro passo;
2. comente o brief no card ([references/comentarios.md](references/comentarios.md));
3. mova o card para "Em produção" e conte ao painel:
   `$E card <CHAVE> --status "Em produção" --proximo "<primeiro passo>"`.

**O que vira pergunta para ele**, como card em "Perguntas para você" (o formato está no
[trello.md](../estudio/references/trello.md#pergunta-para-ele)), enquanto você segue com o que não depende da resposta:

- uma palavra do pedido que se lê de dois jeitos (cada leitura dita como o resultado exato na tela);
- o card pede feature nova, visual novo ou algo fora do escopo do marco: isso é rumo do jogo;
- uma prioridade do pedido bate de frente com uma regra da casa.

Tamanho do trabalho, sozinho, não é motivo para esperar.

## 4. Preparar o lugar de trabalho

- **Branch e pasta de trabalho próprias**, pelas regras do `AGENTS.md` do jogo. Nunca trabalhe na pasta principal de um jogo
  que tem git.
- **Jogo sem git:** não há branch nem merge. Siga o `AGENTS.md` do jogo; "na main" ali quer
  dizer "na pasta do jogo, com os portões passados". Pôr o jogo no git é decisão dele.
- Travas: `$E trava pegar card-<CHAVE> --dono <CHAVE> --ttl 3600` no início. Para rodada pesada (jogo aberto,
  captura, playtest, export), `captura`, uma por vez na máquina. Solte ao terminar.
- **Card do estúdio roda só os testes rápidos do que a mudança toca**, sem trava. A suíte inteira só roda quando ele
  pede, pela trava `suite`: `$E suite --dono <CHAVE>`, de dentro do worktree
  ([references/portoes-e-main.md](references/portoes-e-main.md)).
- **Todo rascunho deste card fica em `<CHAVE>/`**, no primeiro nível da pasta temporária da sessão, o do crítico também: é por
  esse nome que a limpeza sabe de quem ele é.
- **Antes de deixar algo na pasta temporária da sessão:** o Mac apaga, à meia-noite, o arquivo de `/private/tmp` parado há 4
  dias. Ali só vai o que se refaz. O que precisa durar mais (original, peça paga, o que a retomada ou o card cita, tudo o que
  um card pausado usa) se copia no mesmo dia: `cp -cpR <pasta> $CASA/estudio/dados/guardado-do-<assunto>/` (no Mac, o clone não
  gasta disco enquanto o original existe). Um leia-me ali diz de onde veio, e a retomada cita a cópia.
- **Não fique parado mais de 4 minutos** à espera de um comando, de um CI ou de uma trava: grave a retomada e devolva, com a
  espera em PRÓXIMO.
- Só encerre processo seu, pelo pid.

## 5. Executar

Quem executa é o setor dono do card. As entradas da base estão citadas pelo nome; o lookup as traz.

| O card é de… | Como |
|---|---|
| Engenharia de Gameplay (código, cenas, UI, netcode) | no repositório do jogo, com teste que falhava e passou a passar; `godot-gdscript-gotchas`, `testing-headless-probes`, `ui-screens-controller-hud` |
| Game Design e Balance | a spec em linhas observáveis; número novo dito exato e medido antes e depois; `balance-numbers-and-economy`, `design-*` |
| Narrativa e Localização | todo texto nas três línguas (en, pt-BR, es); `i18n-localization`, `narrative-lore-intro-dialogue` |
| **Arte** | o modelo da Arte, pelo Codex: [references/arte-astra.md](references/arte-astra.md). Você é a ponte: escreve o brief do asset, chama o modelo da Arte, roda o pipeline do jogo e monta o pacote do crítico |
| Áudio | `audio-pipeline-and-mix`; som não tem crítico visual: os níveis são medidos e ele julga de ouvido numa página de escuta |
| Tecnologia (engine, ferramentas, desempenho) | medição antes e depois na mesma máquina e na mesma rodada; `perf-*`, `tooling-*` |
| Build e Release | `tooling-export-builds`, `testing-ci-github-actions`; versão no ar só com a palavra dele |
| Marketing e Redes Sociais | página, post e mídia fiéis ao jogo real: a imagem sai de captura do jogo ou de arte aprovada; `tooling-store-page-media`; o card acaba no rascunho ou no lote pronto, em "Perguntas para você": nada público sai sem a palavra dele |
| P&D e Incubação | o protótipo pequeno, lado a lado com o que existe; o resultado é uma decisão para ele, não um merge |
| Engenharia Interna (painel, CLI, ganchos, organograma, skills) | no repositório do estúdio, com teste que falhava e passou a passar em `painel/tests/`. Card com peça de arte: você integra, não desenha. A peça se pede à Arte (`$CASA/estudio/fluxo.md`, seção "Peça de arte do painel") |

- **Entrega entre setores** segue o contrato de `$CASA/estudio/fluxo.md` (o brief do asset, a peça no manifesto,
  a lista de eventos de som, o pacote de capturas sem explicação). Quem entrega comenta no card de quem recebe.
- **Achado fora do escopo:** card novo na "Caixa de entrada" do jogo, com o que você viu e a chave no título (cria e
  renomeia: [trello.md](../estudio/references/trello.md#escrever)). Não conserte de carona. Em card da casa, o que está no
  trecho em que você já mexe se conserta no próprio card; o resto segue a regra abaixo.
- **Execução mal sucedida vira tarefa de correção.** Um comando,
  uma ferramenta, um subagente ou um portão que deu erro, devolveu resultado errado ou leu só uma parte, por causa que
  este card não conserta: card novo com a evidência no board do jogo (causa que já tem card aberto ganha um comentário),
  a chave em PRÓXIMO, e siga. **Na casa, card `<CASA>-nn` só para o que importa:** aparece para ele, atrapalha o trabalho ou
  perde dados; o menor é uma linha na lista única, em "Recursos"
  (`REGRAS.md`). Só passa por ele o que está em "O que espera o dono", nas `REGRAS.md`. A
  reprovação do crítico e o teste que este card faz passar ficam neste card.
- **Ajuste numérico** ("baixa 80%"): reescreva como números exatos, mude os testes que seguravam o valor antigo
  e relate o medido antes e depois.
- Mantenha as ferramentas de captura e de teste do jogo funcionando: o crítico depende delas.
- **Número novo** roda no mínimo, no máximo e em zero antes do teste: divisão por zero, custo ou dano negativo,
  resultado sem teto, saída que torna outro número inútil.
- **Card de tela ou de HUD:** o escopo do brief ganha as linhas de estado vazio, de erro e de carregamento, e a duração de
  todo aviso que some sozinho. Tela nova ou refeita segue a regra da cor (`REGRAS.md`): o que a cor diz também é
  dito por forma, ícone ou texto, e o escopo diz qual.
- **Decisões próprias:** anote, enquanto executa, cada escolha que o card e o brief não disseram e que o jogador
  nota (um valor, um tempo, uma cor, um caso que ninguém nomeou, uma palavra na tela), uma linha cada, com onde
  está. Vão no comentário "Na main": é a lista do que ele olha primeiro.
- **Área do card:** antes do commit, compare `git diff --stat` com a área dita no brief. Arquivo fora dela sai do
  commit e vira card novo (no estúdio, só quando importa), ou ganha uma linha dizendo por que entrou.
- **Ponto de retomada:** ao fim de cada passo, `$E retomada <CHAVE> --texto "…"` com até 25 linhas (onde parou, o que já
  passou, o próximo passo, a branch e a pasta, o que não refazer). Sobrescreve o anterior, nunca acrescenta. Se um
  erro da API derrubar você, o gancho anota a queda no topo dele e solta as suas travas; o que só estava na conversa
  não se salva. De qualquer worktree, ele vai para a pasta principal, como as travas.

## 6. Portões

1. **Portões de máquina:** os testes que a mudança toca, as sondas, as medições do jogo e o desempenho antes e
   depois ([references/portoes-e-main.md](references/portoes-e-main.md)). Relate os números como medidos,
   inclusive a rodada que discorda. Cada portão responde **reprovado, ressalva, não avaliado ou passou**: "não
   avaliado" (não rodou, zero testes achados, ninguém jogou) nunca conta como passou.
2. Mova o card para "Portões e crítico": `$E card <CHAVE> --status "Portões e crítico"`.
3. **Crítico cego**, para tudo o que o jogador vê (arte, mapa, cenário, VFX, UI, animação, câmera): o da
   `game-request`, com o `critic.md` dela, palavra por palavra, e a regra da cor do estúdio no fim do
   bloco das regras da casa. O que o estúdio fixa está em [references/critico.md](references/critico.md):
   - um subagente **novo** a cada rodada, do tipo geral, com o modelo de `$E delegacao critico`; nunca um fork,
     nunca o modelo da Arte, nunca um modelo mais barato que o de quem fez;
   - **sem teto de rodadas.** O laço acaba na barra (nem grave nem médio na última rodada) ou travado: o mesmo grave sobrevive a
     3 consertos diferentes, ou o conserto pede uma decisão dele;
   - a opinião de quem fez nunca encerra o laço. Um apontamento só é posto de lado por decisão datada
     dele ou pela referência aprovada, e fica listado.
   - **a rodada vale para o commit capturado.** Anote o commit na linha da rodada. Mudou depois algo que o
     jogador vê (inclusive ao trazer a main), rodada nova, com as mesmas poses.
   - **o laudo se grava no minuto em que chega**, antes de qualquer conserto: o resumo em
     `$E retomada <CHAVE> --texto "…"` e o laudo inteiro no brief ([references/critico.md](references/critico.md), "O laço"). Vale também para o laudo do
     revisor (item 5). Na conversa ele se perde se você cair.
   - **card do estúdio (`<CASA>-nn`) não passa pelo crítico**, nem quando muda a cara do painel ou a arte dele: os portões
     dele são os testes rápidos do que a mudança toca, o painel reiniciado e aberto sem erro, e uma captura quando muda a
     tela. Os cards dos jogos continuam com o crítico.
4. Mudança que não altera pixel (lógica, números, dados) não passa pelo crítico visual: os portões de máquina
   decidem, com o revisor de código do item 5 quando ela mexe em save, rede ou economia.
5. **Revisor de código**, só no card que mexe em save, rede ou economia (piloto
   em 3 cards): um subagente **novo** a cada rodada, com o modelo de `$E delegacao revisor`, que lê só o diff e as
   regras do motor, nunca o card nem quem escreveu. Grave ou médio volta para conserto, com um teste que falhava;
   sem teto de rodadas, como no crítico. Quando entra, o pacote, o prompt fixo e a linha do piloto estão em
   [references/revisor.md](references/revisor.md).
6. **Travou:** não está pronto, e diga isso com todas as letras. O card vai para "Bloqueado" (ou nasce a pergunta
   em "Perguntas para você", se a saída é dele), com a lista do que resta e o registro das rodadas.

## 7. Integrar na main (sem esperar)

Ninguém fica preso em commit, merge e push: quem trabalha no card tem autonomia para seguir até a main.

**Esta é a exceção do estúdio à `game-request`.** Onde ela manda esperar a aprovação dele para entregar ou integrar, quem
trabalha num card do estúdio não espera: ele vê depois. Vale só com tudo isto:

- os portões de máquina passaram;
- a última rodada do crítico não tem grave nem médio (o que foi posto de lado tem decisão datada e está listado);
  card do estúdio não tem crítico: no lugar dele, a captura no card, quando muda a tela;
- no card que mexe em save, rede ou economia, a última rodada do revisor de código não tem grave nem médio, e a
  linha do piloto está no comentário "Na main";
- as regras de merge do `AGENTS.md` do jogo foram cumpridas.

Então, na mesma rodada ([references/portoes-e-main.md](references/portoes-e-main.md)):

1. commit na branch do card, com a chave dele no começo do assunto ou entre parênteses no fim (`feat(ui): … (<JOGO>-nn)`):
   é por ela que a entrega conta;
2. `$E trava pegar main-<PREFIXO> --dono <CHAVE>`; traga a main, rode de novo os testes que a mudança toca; se a
   main trouxe mudança no que as poses mostram, a última rodada do crítico não vale mais;
3. o laudo (ou a dispensa) no livro, para o commit que entra: sem ele o gancho recusa o merge e o push
   ([references/critico.md](references/critico.md), "O laudo no livro");
4. merge na main e push, cada um num comando só dele; solte a trava. Nunca force o push nem reescreva a main;
5. **página de revisão** (a entrega que a `game-request` descreve): as capturas grandes ao lado das referências e do que
   havia, o último laudo do crítico, o registro das rodadas, os resultados dos portões, os números antes e
   depois e o que não foi feito. As imagens vão publicadas com a página;
6. comentário no card com o link da página, a prova de cada linha do escopo e as decisões próprias
   ([references/comentarios.md](references/comentarios.md)), card em "Na main · para você ver",
   `$E card <CHAVE> --status "Na main · para você ver" --proximo "na main: <commit>"` e
   `$E retomada <CHAVE> --limpar`;
7. o que vem depois do push (CI, export, teste de fumaça) é do Build e Release, em segundo plano. Falhou: vira
   `--bloqueio` com o log, não nova tentativa às cegas.

**Continua esperando a palavra dele**, como card em "Perguntas para você": o rumo do jogo (escopo do marco,
feature nova, visual novo), **o que vai a público** (versão no itch.io ou na Steam, página de loja, post em rede social) e
**gasto novo**. E o que só ele pode fazer: login, senha, chave, compra.

Fora do estúdio (uma sessão que não está trabalhando num card do estúdio), a regra antiga continua: commit,
merge e push só com a palavra dele.

## 8. Registrar e limpar

1. **Base de conhecimento:** `base-de-conhecimento save <assunto> [palavras]` para cada decisão
   dele (com as palavras e a data), receita que funcionou, tentativa que falhou ou que ele recusou, e número
   medido; e a linha do card em `estudio/base/sessions.md`. Como subagente do Gerente, entregue isso no bloco
   `LIÇÕES:`, uma por linha, ou `LIÇÕES: nada`: o gancho o guarda e a rotina `conhecimento` grava. Sem o bloco, o
   relatório volta uma vez.
2. **Material do crítico:** apague como manda a `game-request` (entre as rodadas e tudo no fim), só o
   que este laço criou, pelo caminho exato. Confira e diga: a pasta `<CHAVE>/critic/` não existe mais, não sobrou pasta
   de trabalho `base-`, o `git status` da sua pasta não tem nada do crítico.
3. **O seu rascunho:** apague pelo caminho exato, um a um, o que você criou na pasta temporária e nenhum arquivo cita, e a sua pasta
   de trabalho com `git worktree remove`, sem `--force`, depois da main. O que foi pago com crédito e a peça aprovada não se
   apagam.
4. Solte as travas. Diga o que ficou ligado e as pastas de trabalho que ficaram.
5. Diga no fim quais entradas da base foram gravadas.

## Retomar um card em andamento

Leia primeiro o ponto de retomada (`$E retomada <CHAVE>`), depois o brief (o comentário no card), os comentários
seguintes, o estado da branch e a base. Entre direto no passo que o pedido toca, sem refazer o brief. Card sem
brief: escreva um curto antes do próximo portão. O ponto começa por `>> CAIU`: o worker anterior caiu; siga "Quando um
limite derruba o worker", em [references/modelos-e-tokens.md](references/modelos-e-tokens.md).

| O pedido é… | Faça |
|---|---|
| ele reprovou algo em "Na main · para você ver" | o brief novo começa pelo que não pode mudar, com as capturas que provam. A palavra dele vira regra datada na base e item das regras da casa do jogo; reproduza, conserte, portões e crítico de novo, com as mesmas poses |
| relato de tester | reproduza na build que o tester usou; passos 3 a 8. Mudança de design pedida por tester é rumo do jogo: vira pergunta |
| card de bug | severidade e frequência na descrição; conserto com teste de regressão que falhava antes; bug visual ou de UI só fecha com os passos jogados numa build nomeada (mudar o código não fecha); bug contra card já concluído é regressão: diga de qual card |
| ajuste numérico | números exatos, testes do valor antigo, medido antes e depois |
| card voltou de "Bloqueado" | confira que a causa caiu; retome do passo em que parou |
| rodar só os portões ou só o crítico | passo 6, com as poses que o brief lista |
| integrar o que já passou | passo 7 |

## Regras

- **O estúdio não pula portão.** A autonomia é de integrar depois dos portões, não de dispensá-los.
- **Relato honesto:** "não está pronto" é resposta válida. Anomalia sem causa achada é relatada como tal, com o
  número.
- **Antes de dizer "passou":** cinco perguntas contra a própria conclusão, pelo menos duas respondidas por
  ferramenta e não de memória (estão no `portoes-e-main.md`).
- **Painel:** os ganchos só estão ligados nas sessões abertas na pasta do estúdio. No repositório de um jogo,
  conte cada mudança de lista com `$E card …`.
- **Máquina compartilhada:** outras sessões rodam ao lado. Pare, apague ou sobrescreva só o que você criou.
- **Segredo:** nunca leia, imprima nem cole chave de API, senha ou token. O que precisa de login é dele.
- Nada de segredo nem dado pessoal em comentário, commit, página ou base.
- Uma pergunta por vez, só quando a decisão é dele e muda o próximo passo.
- **Modelos e tokens:** [references/modelos-e-tokens.md](references/modelos-e-tokens.md).

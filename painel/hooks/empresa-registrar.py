#!/usr/bin/env python3
"""Hook da empresa virtual: grava cada evento do Claude Code numa linha de <EMPRESA_HOME>/dados/eventos-<dia>.jsonl.

Roda como hook assíncrono (não bloqueia a ferramenta) em SessionStart, UserPromptSubmit, PreToolUse,
PostToolUse, PostToolUseFailure, SubagentStart, SubagentStop, Stop, StopFailure, Notification e SessionEnd.
O servidor da empresa (servidor.py) lê o arquivo em tempo real e empurra para o dashboard. O formato da linha está em
CONTRATO-DE-EVENTOS.md: outro harness pode escrever o mesmo arquivo sem este hook.

Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/), EMPRESA_DADOS (padrão: <EMPRESA_HOME>/dados) e
EMPRESA_CONFIG (padrão: <EMPRESA_HOME>/organograma.toml, com o estudio.toml dela, de onde saem as chaves dos cards).

Privacidade: o texto do prompt NUNCA vai para o arquivo de eventos (só a chave do card e o /comando); comandos Bash vão
com valores de segredo mascarados. A conversa com o Gerente, e só ela, vai para <dados>/conversa/ (conversa.py). Sempre sai com 0 e não escreve nada na saída.
"""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone

HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME')
                                          or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PAINEL not in sys.path:
    sys.path.insert(0, PAINEL)
import casa  # noqa: E402
import sistema  # noqa: E402

DADOS = casa.pasta_de_dados(HOME, os.path.dirname(PAINEL))      # num worktree, a da pasta principal
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')


def chaves_config(caminho=None):
    """[rastreador].chaves do organograma (lista vazia se não der para ler: vale o padrão genérico)."""
    try:
        import config
        return [str(k).strip().upper() for k in (config.ler(caminho or CONFIG).get('rastreador') or {}).get('chaves') or []
                if str(k).strip()]
    except Exception:  # noqa: BLE001 — sem config, o hook segue com o padrão genérico
        return []


LIMITE_PADRAO = 5            # o kit: toda chave citada vira card, então poucas por evento
LIMITE_SO_CONHECIDO = 20     # casa que só aceita card conhecido: o painel descarta as que não são de card


def limite_config(caminho=None):
    """Quantas chaves de card cabem em `cards`, na ordem do texto. 5 no kit. 20 na casa que só aceita card conhecido
    (`[rastreador] tipo = "trello"`, o mesmo critério do motor.Org.card_so_conhecido): lá a chave de verdade pode vir
    depois de várias de exemplo, e cortar em 5 a perderia antes de o painel ver."""
    try:
        import config
        tipo = (config.ler(caminho or CONFIG).get('rastreador') or {}).get('tipo')
        return LIMITE_SO_CONHECIDO if str(tipo or '').strip().lower() == 'trello' else LIMITE_PADRAO
    except Exception:  # noqa: BLE001 — sem config, o hook segue com o padrão genérico
        return LIMITE_PADRAO


def regex_card(chaves):
    """(CARD, CARD_PASTA): o mesmo critério do motor.regex_card (INT- é sempre a tarefa interna)."""
    ks = [k for k in chaves if k != 'INT']
    if ks:
        alt = '|'.join(re.escape(k) for k in ks)
        return (re.compile(rf'\b({alt}|INT)-(\d+)\b', re.IGNORECASE),
                re.compile(rf'(?<![a-z])({alt})-?(\d{{3,5}})\b', re.IGNORECASE))
    return (re.compile(r'\b([A-Z][A-Z0-9]+)-(\d+)\b'),
            re.compile(r'(?<![A-Za-z0-9])([a-z][a-z0-9]{1,9})-(\d{3,5})\b'))


CHAVES = chaves_config()
CARD, CARD_PASTA = regex_card(CHAVES)
LIMITE = limite_config()
SEGREDO = [
    (re.compile(r'(?i)\b([A-Z0-9_]*(TOKEN|SECRET|PASS|SENHA|PWD|KEY|AUTH|CREDENTIAL)[A-Z0-9_]*)=("[^"]*"|\'[^\']*\'|\S+)'), r'\1=***'),
    (re.compile(r'(?i)(--?(password|senha|token|pass|p)\s*[= ]\s*)\S+'), r'\1***'),
    (re.compile(r'(?i)(authorization:\s*(bearer|basic)\s+)\S+'), r'\1***'),
    (re.compile(r'\b[A-Za-z0-9+/_\-]{32,}={0,2}\b'), '***'),
    (re.compile(r'\b\d{7,}\b'), '***'),
]


def mascarar(txt, limite=160):
    txt = ' '.join(str(txt or '').split())[:limite * 2]
    for rx, sub in SEGREDO:
        txt = rx.sub(sub, txt)
    return txt[:limite]


def em_caminho(t, m):
    """A chave achada em minúsculas (ou mista) está colada a um nome de branch ou de caminho: `est-wt-<chave>`,
    `<chave>-slug-da-branch`, `/<chave>/`, `<chave>.png`. Aí não é card (a branch citada num comando Bash
    punha a sessão no card). A chave em maiúsculas vale em qualquer lugar; a minúscula solta ("retoma o far-nn")
    também."""
    if m.group(1).isupper():
        return False
    antes = t[m.start() - 1] if m.start() else ' '
    depois = t[m.end():m.end() + 2]
    if antes.isalnum() or antes in '/\\.-_':
        return True
    return bool(depois) and (depois[0] in '/\\_' or (depois[0] in '-.' and depois[1:2].isalpha()))


def cards_em(*textos):
    achados = []
    for t in textos:
        if not t:
            continue
        t = str(t)[:4000]
        for m in CARD.finditer(t):
            if em_caminho(t, m):
                continue
            k = f'{m.group(1).upper()}-{m.group(2)}'
            if k not in achados:
                achados.append(k)
        for m in CARD_PASTA.finditer(t):
            k = f'{m.group(1).upper()}-{m.group(2)}'
            if k not in achados:
                achados.append(k)
    return achados[:LIMITE]


def base(caminho, n=2):
    partes = [p for p in str(caminho or '').split('/') if p]
    return '/'.join(partes[-n:])


# começo do nome do servidor MCP (ou da operação, quando o servidor é um código) -> o nome que se lê no painel
SERVICOS = (('trello', 'Trello'), ('slack', 'Slack'), ('pixellab', 'PixelLab'), ('claude_browser', 'Navegador'),
            ('claude-in-chrome', 'Chrome'), ('claude-artifacts', 'Artefatos'), ('ccd_', 'App do Claude'))


def nome_do_servico(servidor, op):
    """O conector ligado pela conta chega com um código no lugar do nome: a operação diz de quem ele é."""
    codigo = re.fullmatch(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', servidor, re.I)
    procura = (op if codigo else servidor).lower()
    return next((nome for comeco, nome in SERVICOS if procura.startswith(comeco)), 'Conector' if codigo else servidor)


def resumo_ferramenta(nome, inp):
    """Texto curto e legível do que a ferramenta vai fazer + texto extra só para roteamento."""
    inp = inp if isinstance(inp, dict) else {}
    if nome == 'Bash':
        cmd = mascarar(inp.get('command', ''), 200)
        desc = mascarar(inp.get('description', ''), 120)
        return (desc or cmd[:80]), cmd
    if nome in ('Edit', 'Write', 'NotebookEdit', 'MultiEdit'):
        return f'Editar {base(inp.get("file_path") or inp.get("notebook_path"))}', ''
    if nome == 'Read':
        return f'Ler {base(inp.get("file_path"))}', ''
    if nome == 'Grep':
        return f'Buscar "{mascarar(inp.get("pattern", ""), 40)}"', ''
    if nome == 'Glob':
        return f'Listar {mascarar(inp.get("pattern", ""), 50)}', ''
    if nome == 'WebFetch':
        url = str(inp.get('url', ''))
        dom = url.split('/')[2] if url.count('/') >= 2 else url
        return f'Ler página {dom}', ''
    if nome == 'WebSearch':
        return f'Pesquisar "{mascarar(inp.get("query", ""), 60)}"', ''
    if nome == 'Skill':
        return f'Skill {inp.get("skill", "")} {mascarar(inp.get("args", ""), 60)}'.strip(), ''
    if nome in ('Agent', 'Task'):
        return f'Delegar: {mascarar(inp.get("description", ""), 80)}', ''
    if nome == 'AskUserQuestion':
        qs = inp.get('questions') or []
        q = qs[0].get('question', '') if qs and isinstance(qs[0], dict) else ''
        return f'Pergunta: {mascarar(q, 200)}', ''
    if nome == 'ExitPlanMode':
        return 'Plano pronto para aprovação', ''
    if nome.startswith('mcp__'):
        partes = nome.split('__')
        servidor = partes[1] if len(partes) > 1 else ''
        servidor = re.sub(r'^plugin_[^_]+_', '', servidor).replace('claude_ai_', '')
        op = partes[-1]
        servidor = nome_do_servico(servidor, op)
        chave = inp.get('issueIdOrKey') or inp.get('name') or ''
        if inp.get('name') and isinstance(inp.get('inputs'), dict):
            chave = f'{inp["name"]} {inp["inputs"].get("issueIdOrKey", "")}'.strip()
        # o canal do Slack (só o id, nunca o texto) vai para o roteamento: o DM do CEO é da Mensageira
        canal = str(inp.get('channel_id') or '')
        extra = f'canal {canal}' if re.fullmatch(r'[A-Z0-9]{6,20}', canal) else ''
        return f'{servidor}: {op} {mascarar(chave, 60)}'.strip(), extra
    return nome, ''


def card_de_agora(ev_nome, tool, inp, h):
    """O card em que o subagente trabalha, pelo que a ferramenta faz: `travas` e `trabalha_em`, tirados do comando
    inteiro, que não vai para o evento. Da mensagem, `para` e `retoma_em`: quem a recebe e o card que ela declara.
    Depois de rodar, só as travas `card-` que a saída diz estarem com outro."""
    try:
        if ev_nome != 'PreToolUse':
            saida = h.get('error') if ev_nome == 'PostToolUseFailure' else h.get('tool_response')
            saida = saida if isinstance(saida, str) else json.dumps(saida, ensure_ascii=False)
            if tool != 'Bash' or 'OCUPADO: card-' not in saida:
                return {}
        pasta = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if pasta not in sys.path:
            sys.path.append(pasta)               # no fim: nada da pasta do painel esconde um módulo do Python
        import card_de_agora as leitor
        fatos = leitor.fatos(tool or '', inp, h.get('cwd') or '', CHAVES)
        if ev_nome == 'PreToolUse':
            return fatos
        negadas = leitor.negadas(saida, fatos.get('travas') or [])
        return {'travas': negadas} if negadas else {}
    except Exception:  # noqa: BLE001 — sem o fato, o evento vai como sempre foi
        return {}


def eh_rastreador(tool, op=None):
    """Ferramenta do rastreador de cards (Jira por MCP): pelo nome da ferramenta ou da operação (mesmo critério do
    motor.ferramenta_rastreador)."""
    return bool(re.search(r'jira|trello', f'{tool or ""} {op or ""}', re.I))


def textos_resposta(resp):
    """Extrai blocos de texto de uma resposta de ferramenta MCP (lista, dict ou string)."""
    if isinstance(resp, str):
        return [resp]
    if isinstance(resp, list):
        out = []
        for b in resp:
            out += textos_resposta(b)
        return out
    if isinstance(resp, dict):
        if isinstance(resp.get('text'), str):
            return [resp['text']]
        out = []
        for k in ('content', 'result', 'output'):
            if k in resp:
                out += textos_resposta(resp[k])
        return out
    return []


def dados_jira(nome, inp, resp, limite=60):
    """Resumo do que a resposta do Jira diz sobre cards (título, status, horas). O `limite` segura o tamanho do evento de
    um gancho; o CLI, que troca o quadro pela resposta, lê todos (limite=None)."""
    out = {}
    issues = []
    for t in textos_resposta(resp):
        try:
            d = json.loads(t)
        except (ValueError, TypeError):
            continue
        d = d.get('data', d) if isinstance(d, dict) else {}
        if not isinstance(d, dict):
            continue
        if 'key' in d and isinstance(d.get('fields'), dict):
            issues.append(d)
        for i in d.get('issues') or []:
            if isinstance(i, dict):
                issues.append(i)
        if d.get('statusName'):
            out['transicao'] = {'card': str(inp.get('issueIdOrKey', '')).upper(), 'status': d['statusName']}
        if d.get('timeSpent') and 'orklog' in f"{d.get('message', '')} {nome} {inp.get('name', '')}":
            # add ("Worklog added to X") e update/edit ("Worklog N on X updated"): o id deixa o painel ficar com o
            # último valor de cada worklog em vez de somar de novo
            m = CARD.search(str(d.get('message', ''))) or CARD.search(str(inp.get('issueIdOrKey', '')))
            wl = {'card': m.group(0).upper() if m else '', 'tempo': d['timeSpent']}
            wid = d.get('id') or inp.get('worklogId')
            if wid:
                wl['id'] = str(wid)
            if d.get('started'):
                wl['started'] = str(d['started'])
            if wid:
                wl['acao'] = 'update' if inp.get('worklogId') or 'updated' in str(d.get('message', '')).lower() else 'add'
            out['worklog'] = wl
        if nome.endswith('createJiraIssue') and d.get('key'):
            out.setdefault('criado', d['key'])
    lista = []
    for i in issues[:limite]:
        f = i.get('fields') or {}
        item = {
            'card': i.get('key'),
            'titulo': mascarar(f.get('summary', ''), 140),
            'status': (f.get('status') or {}).get('name'),
            'prioridade': (f.get('priority') or {}).get('name'),
            'tipo': (f.get('issuetype') or {}).get('name'),
        }
        # tempo gasto da issue (fonte das horas do card). Só vem com o campo pedido (e view "full" no MCP)
        seg = None
        if isinstance(f.get('timetracking'), dict):
            seg = f['timetracking'].get('timeSpentSeconds') or 0
        elif 'timespent' in f:
            seg = f.get('timespent') or 0
        if seg is not None:
            try:
                item['horas_min'] = round(int(seg) / 60)
            except (TypeError, ValueError):
                pass
        lista.append(item)
    if lista:
        out['issues'] = lista
    return out


CAMINHO = re.compile(r'(?<![\w/:.])~?(?:/[\w.@+-]+){3,}/?')


def relato(mensagem):
    """O relatório para o painel: caminho comprido fica com as duas últimas partes (inteiro, a máscara o trocaria por
    asteriscos) e os segredos saem mascarados."""
    texto = CAMINHO.sub(lambda m: base(m.group(0)), str(mensagem or ''))
    return mascarar(texto, len(texto))


def ultimo_texto_assistente(caminho, limite=280, do_fim=True):
    """Último texto do assistente no transcript (para saber se terminou com pergunta). O subagente entrega o relatório pelo
    SubagentHandback, numa ferramenta e não em texto: quando ele é o último, vale a mensagem dele, com os segredos
    mascarados. O pedido que abriu o subagente é mensagem de usuário e nunca entra aqui."""
    try:
        with open(caminho, 'rb') as fh:
            fh.seek(0, 2)
            tam = fh.tell()
            fh.seek(max(0, tam - 400_000))
            linhas = fh.read().decode('utf-8', 'replace').splitlines()
    except OSError:
        return ''
    for linha in reversed(linhas):
        if '"assistant"' not in linha:
            continue
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        if d.get('type') != 'assistant':
            continue
        conteudo = (d.get('message') or {}).get('content')
        if not isinstance(conteudo, list):
            continue
        blocos = [b for b in conteudo if isinstance(b, dict)]
        relatos = [relato((b.get('input') or {}).get('message')) for b in blocos
                   if b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback']
        textos = relatos if any(relatos) else [b.get('text', '') for b in blocos if b.get('type') == 'text']
        texto = ' '.join(' '.join(textos).split())
        if texto:
            return texto[-limite:] if do_fim else texto[:limite]
    return ''


# O que o Claude Code entrega como prompt sem ninguém ter digitado. Medido em 2026-12-21: a mensagem de um
# subagente chega como `<agent-message from="…">…</agent-message>`, sem o cabeçalho "Another Claude session…", que só
# entra depois, na transcrição; a frase do usuário chega no mesmo prompt dos avisos, numa linha própria.
ENVELOPE = re.compile(r'<(task-notification|agent-message|cross-session-message|system-reminder|side-sessions-event)\b[^>]*>'
                      r'.*?(?:</\1\b[^>]*>|\Z)', re.S)
MOLDURA = re.compile(r'^(?:Another Claude session sent a message\b.*|That "other Claude session" is .*|'
                     r'This came from another Claude session\b.*|\[SYSTEM NOTIFICATION - NOT USER INPUT\].*(?:\n.*\S.*)*)$', re.M)


def sem_envelopes(prompt):
    """O que sobra do prompt sem os avisos e as mensagens de outros agentes: o que o usuário digitou."""
    return MOLDURA.sub('', ENVELOPE.sub('', prompt))


def so_de_maquina(prompt):
    """O prompt é só aviso ou mensagem de outro agente? Sobrou uma frase fora dos envelopes: é do usuário."""
    return bool(prompt.strip()) and not sem_envelopes(prompt).strip()


# A ronda que o agendador da sessão dispara chega ao gancho igual à digitada: mesmo texto, mesmos campos. Quem as separa
# é a linha da transcrição, que entra até uns 0,5 s depois (medido em 2026-12-21 no Claude Code 2.1.354).
ESPERA_ORIGEM = 2.0


def _de_pessoa(d):
    """A marca do Claude Code de que uma pessoa mandou. Sem ela não se sabe: um programa manda sem marca nenhuma."""
    origem = d.get('origin')
    return isinstance(origem, dict) and origem.get('kind') == 'human'


def do_agendador(linha):
    """A linha da transcrição é de um prompt que o agendador da sessão disparou, e não de alguém que o digitou?"""
    return not _de_pessoa(linha) and (linha.get('turnOrigin') == 'scheduled' or bool(linha.get('wakeupSource')))


def _enviado(conteudo):
    """O texto como foi enviado: na transcrição, `/comando arg` vira etiquetas."""
    if isinstance(conteudo, list):
        conteudo = '\n'.join(b.get('text') or '' for b in conteudo if isinstance(b, dict) and b.get('type') == 'text')
    texto = conteudo if isinstance(conteudo, str) else ''
    nome = re.search(r'<command-name>(.*?)</command-name>', texto, re.S)
    if nome:
        args = re.search(r'<command-args>(.*?)</command-args>', texto, re.S)
        texto = nome.group(1) + ' ' + (args.group(1) if args else '')
    return ' '.join(texto.split())


def _na_fila(d):
    """A mensagem digitada no meio de um turno, que a transcrição guarda como anexo com a hora em que foi digitada."""
    anexo = d.get('attachment')
    return anexo if isinstance(anexo, dict) and anexo.get('type') == 'queued_command' else None


def _ja_estava(depois, inicio):
    """O anexo entrou antes deste prompt? Sim, se a primeira linha com hora depois dele é de antes: o de agora entra
    depois do gancho (0,03 a 1 s, medido em 8 mensagens de 2026-12-21 e 22). Os 3 s são o atraso do gancho em começar."""
    for bruta in depois:
        try:
            d = json.loads(bruta)
            if not _na_fila(d):
                return datetime.fromisoformat(d['timestamp'].replace('Z', '+00:00')).timestamp() < inicio - 3
        except (ValueError, KeyError, AttributeError):
            continue
    return False


def quem_mandou(h, prompt):
    """De quem é este prompt: 'agendador', 'usuario' ou None, quando a transcrição não prova uma coisa nem outra.

    Espera a linha dele, com a mesma `promptId` e o mesmo texto. O que o usuário digita no meio de um turno não ganha linha
    com `promptId`: a transcrição o guarda como anexo (`queued_command`), e achá-lo encerra a espera."""
    pid, caminho = h.get('prompt_id'), h.get('transcript_path')
    if not pid or not caminho:
        return None
    texto, inicio, ate = ' '.join(prompt.split()), time.time(), time.monotonic() + ESPERA_ORIGEM
    while True:
        try:
            with open(caminho, 'rb') as fh:
                fh.seek(max(0, os.path.getsize(caminho) - 400_000))
                linhas = fh.read().decode('utf-8', 'replace').splitlines()
        except OSError:
            return None
        for i in range(len(linhas) - 1, -1, -1):
            if pid not in linhas[i] and '"queued_command"' not in linhas[i]:
                continue
            try:
                d = json.loads(linhas[i])
            except ValueError:
                continue                 # a primeira linha do trecho vem cortada
            anexo = _na_fila(d)
            if anexo and _enviado(anexo.get('prompt')) == texto and not _ja_estava(linhas[i + 1:], inicio):
                return 'usuario' if _de_pessoa(anexo) else None
            if d.get('type') == 'user' and d.get('promptId') == pid and _enviado((d.get('message') or {}).get('content')) == texto:
                return 'agendador' if do_agendador(d) else 'usuario' if _de_pessoa(d) else None
        if time.monotonic() >= ate:
            return None
        time.sleep(0.05)


def montar(h):
    ev_nome = h.get('hook_event_name', '')
    ev = {
        'ts': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
        'ev': ev_nome,
        'sid': h.get('session_id', ''),
        'cwd': h.get('cwd', ''),
    }
    if h.get('agent_id'):
        ev['aid'] = h['agent_id']
    if h.get('agent_type'):
        ev['atype'] = h['agent_type']
    if h.get('tool_use_id'):
        ev['tuid'] = h['tool_use_id']
    tool = h.get('tool_name')
    inp = h.get('tool_input') or {}

    if ev_nome == 'UserPromptSubmit':
        p = str(h.get('prompt', ''))
        ev['cards'] = cards_em(p)
        quem = 'maquina' if so_de_maquina(p) else quem_mandou(h, p) or 'incerto'
        if quem in ('maquina', 'agendador'):
            ev['auto'] = True        # aviso, mensagem de subagente ou ronda agendada, não é o usuário: a pergunta pendente continua de pé
        else:
            ev['quem'] = quem        # 'usuario' é prova; 'incerto' conta como dele, mas o painel não diz que foi ele
        if p.lstrip().startswith('/'):
            partes = p.split()
            ev['comando'] = partes[0][:40]
            # subcomando da /empresa (ex. operar): marca a sessão do Gerente. Só uma palavra simples, nunca texto livre.
            # (/estudio é o mesmo comando numa casa que trocou [empresa].comando_operar)
            if ev['comando'] in ('/empresa', '/estudio') and len(partes) > 1 and re.fullmatch(r'[a-z][a-z-]{0,19}', partes[1]):
                ev['arg'] = partes[1]
        ev['tam'] = len(p)
    elif ev_nome in ('PreToolUse', 'PostToolUse', 'PostToolUseFailure'):
        ev['tool'] = tool
        resumo, extra = resumo_ferramenta(tool or '', inp)
        ev['resumo'] = resumo
        if extra:
            ev['cmd'] = extra
        alvo = [resumo, extra, inp.get('args'), inp.get('issueIdOrKey'), inp.get('file_path'), h.get('cwd')]
        if tool in ('Agent', 'Task'):
            ev['desc'] = mascarar(inp.get('description', ''), 120)
            ev['subtipo'] = inp.get('subagent_type') or 'general-purpose'
            # o modelo pedido ao subagente (ex. sonnet) ajuda o motor a pôr o trabalho em quem tem esse modelo
            if re.fullmatch(r'[a-z0-9.\-]{2,40}', str(inp.get('model') or '')):
                ev['modelo'] = inp['model']
            alvo.append(inp.get('prompt', '')[:3000])
        if tool == 'Skill':
            ev['skill'] = inp.get('skill', '')
        if isinstance(inp.get('inputs'), dict):
            alvo.append(inp['inputs'].get('issueIdOrKey'))
            ev['op'] = inp.get('name')
        ev['cards'] = cards_em(*alvo)
        ev.update(card_de_agora(ev_nome, tool, inp, h))
        if ev_nome == 'PostToolUse':
            resp = h.get('tool_response')
            if tool in ('Agent', 'Task') and isinstance(resp, dict):
                if resp.get('agentId'):
                    ev['aid_lancado'] = resp['agentId']
                ev['async'] = bool(resp.get('isAsync'))
            elif tool and eh_rastreador(tool, inp.get('name')):
                ev['jira'] = dados_jira(tool, inp if not isinstance(inp.get('inputs'), dict) else inp['inputs'], resp)
            elif tool == 'Bash':
                cmd = str(inp.get('command', ''))
                if re.search(r'\bgh (pr|api)\b|\bgit push\b', cmd):
                    ev['gh'] = True
                    saida = json.dumps(resp)[:20000] if not isinstance(resp, str) else resp[:20000]
                    m = re.search(r'https://github\.com/[\w.-]+/[\w.-]+/pull/\d+', saida)
                    if m:
                        ev['pr_url'] = m.group(0)
        if ev_nome == 'PostToolUseFailure':
            ev['erro'] = mascarar(h.get('error', ''), 160)
    elif ev_nome == 'SubagentStop':
        ev['resultado'] = ultimo_texto_assistente(h.get('agent_transcript_path', ''), 220, do_fim=False)
        # as execuções internas do Claude Code (a sugestão da próxima mensagem) também disparam este gancho, sem
        # transcrição no disco: o painel não as conta como trabalho de ninguém
        if h.get('agent_transcript_path') and not os.path.exists(os.path.expanduser(h['agent_transcript_path'])):
            ev['sem_transcricao'] = True
    elif ev_nome == 'StopFailure':       # um erro da API encerrou o turno; com `aid`, derrubou o subagente
        ev['erro'] = mascarar(h.get('error', ''), 40)
        ev['texto'] = mascarar(h.get('last_assistant_message', ''), 160)
    elif ev_nome == 'Stop':
        texto = ultimo_texto_assistente(h.get('transcript_path', ''), 320)
        ev['texto'] = texto
        ev['pergunta'] = '?' in texto[-260:]
    elif ev_nome == 'Notification':
        ev['msg'] = mascarar(h.get('message', ''), 160)
        ev['tipo'] = h.get('notification_type', '')
    elif ev_nome == 'SessionStart':
        ev['origem'] = h.get('source', '')
    elif ev_nome == 'SessionEnd':
        ev['motivo'] = h.get('reason', '')
    return ev


def gravar(ev):
    os.makedirs(DADOS, mode=0o700, exist_ok=True)
    dia = datetime.now().strftime('%Y-%m-%d')
    caminho = os.path.join(DADOS, f'eventos-{dia}.jsonl')
    linha = json.dumps(ev, ensure_ascii=False, separators=(',', ':')) + '\n'
    fd = os.open(caminho, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        sistema.trancar(fd)
        os.write(fd, linha.encode('utf-8'))
    finally:
        sistema.destrancar(fd)
        os.close(fd)


def main():
    try:
        h = json.loads(sys.stdin.read() or '{}')
        if isinstance(h, dict) and h.get('hook_event_name'):
            ev = montar(h)
            gravar(ev)
            if ev['ev'] in ('Stop', 'UserPromptSubmit'):
                import conversa
                conversa.do_gancho(DADOS, h, ev.get('quem'), sem_envelopes)
    except Exception:  # noqa: BLE001 — o hook nunca pode atrapalhar a sessão
        pass
    sys.exit(0)


if __name__ == '__main__':
    main()

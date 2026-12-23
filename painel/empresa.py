#!/usr/bin/env python3
"""CLI da empresa virtual.

  empresa.py servir [--porta 8765]            sobe o dashboard (tempo real)
  empresa.py status [--json]                  quem está fazendo o quê, por setor
  empresa.py card PROJ-1 [--status S] [--proximo T] [--bloqueio T] [--aguardando T] [--titulo T] [--nota T]
  empresa.py nova "título" [--setor S] [--proximo T]   cria tarefa interna INT-n (fora do rastreador)
  empresa.py arquivar PROJ-1                  tira o card do quadro
  empresa.py jira [--arquivo F] [--reconciliar]  sincroniza cards a partir da resposta do Jira (stdin)
  empresa.py nota "texto" [--card K] [--func F]  registra um fato no feed
  empresa.py importar [--dias 1]              reconstrói o histórico a partir dos transcripts
  empresa.py demo [--porta 8766] [--velocidade 1]  simulação num diretório separado (não toca nos dados reais)
  empresa.py xp avaliar|ajustar|semana|ranking  Liga: XP do dia pelos coordenadores, funcionário da semana
  empresa.py xp bonus | xp desclassificar F --nota T  bônus da semana: prévia do top N; tirar do bônus quem trapaceou
  empresa.py delegacao [rotina]               modelo (id do harness, pelo nível de [modelos]) e esforço da rotina
  empresa.py retomada [PROJ-1] ["texto" | --texto T | texto pela entrada padrão] [--limpar]
                                              ponto de retomada do card (até 25 linhas, sobrescreve); sem chave, lista
  empresa.py mensageira [--json|--prompt] [--visto TS…] [--enviado TS…] [--pergunta T --ts TS] [--respondida TS…]
                                              DM do CEO no Slack ([mensageira], se ativa): canal/dono + estado

Configuração: organograma.toml da pasta do painel (ou o arquivo de EMPRESA_CONFIG). Dados em EMPRESA_DADOS (padrão:
<EMPRESA_HOME>/dados; EMPRESA_HOME padrão: a pasta do painel).

Os comandos que mudam estado gravam um evento no mesmo arquivo dos hooks; o servidor aplica na hora.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import os
import random
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.abspath(__file__))
HOME_EMPRESA = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or RAIZ))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
import casa  # noqa: E402
import rodando  # noqa: E402
import sistema  # noqa: E402

DADOS = casa.pasta_de_dados(HOME_EMPRESA, os.path.dirname(RAIZ))      # de qualquer worktree, a da pasta principal
ORGANOGRAMA = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME_EMPRESA, 'organograma.toml')
if not os.environ.get('EMPRESA_CONFIG') and not os.path.exists(ORGANOGRAMA):
    ORGANOGRAMA = os.path.join(RAIZ, 'organograma.toml')
HOOK = os.environ.get('EMPRESA_HOOK') or os.path.join(RAIZ, 'hooks', 'empresa-registrar.py')
PORTA = int(os.environ.get('EMPRESA_PORTA', '8765'))


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def gravar(ev: dict, dados: str = DADOS, prefixo: str = 'eventos', dia: str | None = None):
    os.makedirs(dados, mode=0o700, exist_ok=True)
    dia = dia or datetime.now().strftime('%Y-%m-%d')
    caminho = os.path.join(dados, f'{prefixo}-{dia}.jsonl')
    fd = os.open(caminho, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        sistema.trancar(fd)
        os.write(fd, (json.dumps(ev, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    finally:
        sistema.destrancar(fd)
        os.close(fd)


def hook_mod():
    spec = importlib.util.spec_from_file_location('empresa_registrar', HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def etapa_cli(texto: str) -> str:
    """`card --etapa`: devolve o id da etapa (aceita o id, o nome da etapa ou um status do Jira do organograma)
    ou "" para voltar à etapa do status. Texto livre sai com erro, sem gravar nada."""
    if not texto.strip():
        return ''
    sys.path.insert(0, RAIZ)
    from motor import Org
    org = Org(ORGANOGRAMA, DADOS)
    eid = org.etapa_id(texto)
    if eid is None:
        ids = ', '.join(e['id'] for e in org.etapas)
        print(f'etapa inválida: {texto!r}. Use um id de etapa ({ids}), o nome da etapa ou um status do Jira '
              f'equivalente; --etapa "" volta à etapa do status do Jira. Texto descritivo vai em --proximo. '
              f'Nada foi gravado.', file=sys.stderr)
        sys.exit(2)
    return eid


def chave_cli(texto: str) -> str:
    """`card CHAVE`: a chave em maiúsculas, se é de um board da casa ([rastreador].chaves) ou uma tarefa interna (INT).
    Outra coisa sai com erro, sem gravar nada: `card ZZZ-1` punha no quadro um card que não existe."""
    sys.path.insert(0, RAIZ)
    from motor import CHAVE_INTERNA, Org
    org, chave = Org(ORGANOGRAMA), texto.strip().upper()
    if not org.eh_card(chave):
        siglas = f'com uma destas siglas: {", ".join(org.chaves)} (ou {CHAVE_INTERNA})' if org.chaves else 'como PROJ-12'
        print(f'{texto!r} não é chave de card desta casa. Use SIGLA-número, {siglas}. Nada foi gravado.', file=sys.stderr)
        sys.exit(2)
    return chave


def dono_cli(texto: str) -> str:
    """`card --dono`: só `ninguem`, que tira o dono gravado. Quem é o dono o painel vê do trabalho no card, e ninguém o
    escreve à mão: outro valor sai com erro, sem gravar nada."""
    if texto.strip().lower().replace('é', 'e') != 'ninguem':
        print(f'dono inválido: {texto!r}. Só vale --dono ninguem, que tira o dono gravado; o dono novo é quem trabalhar no '
              f'card. Nada foi gravado.', file=sys.stderr)
        sys.exit(2)
    return 'ninguem'


def sessao_do_harness() -> str | None:
    """O id da sessão do agente que roda este comando, quando o harness o informa (o Claude Code exporta
    CLAUDE_CODE_SESSION_ID no shell das ferramentas). Vai no evento `card`: é assim que o painel sabe qual sessão
    declarou o card."""
    sid = (os.environ.get('CLAUDE_CODE_SESSION_ID') or '').strip()
    return sid if re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', sid) else None


def cmd_evento(op: str, **campos):
    ev = {'ts': agora_iso(), 'ev': 'empresa', 'op': op}
    ev.update({k: v for k, v in campos.items() if v is not None})
    gravar(ev)
    return ev


# ---------------------------------------------------------------- o JSON que um comando recebe
# Segundos de silêncio na entrada padrão até desistir. É de silêncio, não do total: um pipe lento que continua
# mandando não é cortado. Num subagente a entrada fica aberta sem ninguém escrever, e a leitura sem prazo travava. Os
# testes encurtam pelo ambiente.
ESPERA_ENTRADA = float(os.environ.get('EMPRESA_ESPERA_ENTRADA') or 20)


def texto_recebido(arquivo: str | None) -> str:
    """O texto de `--arquivo` ou, sem ele, da entrada padrão. Entrada calada, que para no meio ou vazia vira uma linha e
    saída 2, antes de gravar: `jira --reconciliar` com a entrada vazia tirava todos os cards do quadro."""
    if arquivo:
        with open(arquivo, encoding='utf-8') as fh:
            return fh.read()
    if sys.stdin is not None and sys.stdin.isatty():
        return sys.stdin.read()                  # uma pessoa colando o texto: termina com Ctrl-D
    import select
    partes, motivo = [], ''
    while sys.stdin is not None:
        if not select.select([sys.stdin], [], [], ESPERA_ENTRADA)[0]:
            lidos = sum(map(len, partes))
            motivo = (f'a entrada padrão parou no meio ({lidos} bytes e {ESPERA_ENTRADA:g} s de silêncio, sem fechar)'
                      if lidos else f'nada chegou pela entrada padrão em {ESPERA_ENTRADA:g} s')
            break
        parte = os.read(sys.stdin.fileno(), 65536)
        if not parte:
            break
        partes.append(parte)
    texto = b''.join(partes).decode('utf-8') if not motivo else ''
    if not motivo and not texto.strip():
        motivo = 'a entrada padrão veio vazia'
    if motivo:
        print(f'{motivo}: mande o JSON com --arquivo F ou por um pipe. Nada foi gravado.', file=sys.stderr)
        raise SystemExit(2)
    return texto


def cards_recebidos(arquivo: str | None) -> list[dict]:
    """Os cards da resposta do rastreador (`jira` e `revisao-time fila`). Uma lista vazia vale; a resposta em que não se
    acha lista nenhuma (um erro, um formato novo) é recusada com saída 2, antes de gravar: lida como zero cards, ela
    esvaziava o quadro e a fila."""
    texto = texto_recebido(arquivo)
    try:
        bruto = json.loads(texto)
    except ValueError:
        bruto = texto
    reg = hook_mod()
    resposta = [{'type': 'text', 'text': json.dumps(bruto)}] if isinstance(bruto, dict) else bruto
    listas = []
    for t in reg.textos_resposta(resposta):
        try:
            d = json.loads(t)
        except ValueError:
            continue
        d = d.get('data', d) if isinstance(d, dict) else None
        if isinstance(d, dict) and isinstance(d.get('issues'), list):
            listas.append(d['issues'])
        elif isinstance(d, dict) and 'key' in d and isinstance(d.get('fields'), dict):
            listas.append([d])
    cards = []
    if any(listas):
        dados = reg.dados_jira('searchJiraIssuesUsingJql', {}, resposta, limite=None)
        cards = [i for i in dados.get('issues') or [] if i.get('card')]
    if not listas or (any(listas) and not cards):
        print('não reconheci os cards na resposta: esperava o JSON do rastreador, com a lista "issues" e a "key" de cada '
              'uma. Nada foi gravado.', file=sys.stderr)
        raise SystemExit(2)
    return cards


# ---------------------------------------------------------------- status
# Com a máquina carregada o /api/estado já levou 4,5 s, e 5 s fixos davam TimeoutError. Cada tentativa espera
# 20 s; a espera estourada ou a conexão caída tenta de novo, até 3 vezes, com 2 s entre elas (no pior caso, 64 s, abaixo
# dos 120 s de uma ferramenta Bash). Conexão recusada (painel fora do ar) não se repete. Os testes encurtam pelo ambiente.
ESPERA_PAINEL = float(os.environ.get('EMPRESA_ESPERA_PAINEL') or 20)
PAUSA_PAINEL = float(os.environ.get('EMPRESA_PAUSA_PAINEL') or 2)
TENTATIVAS_PAINEL = 3


class PainelSemResposta(Exception):
    """O painel não deu o estado. A mensagem é a linha que o CLI imprime, sem traceback, antes de sair com 1."""


def _carga() -> str:
    c = sistema.carga()
    return '?' if c is None else f'{c:.0f}'


def obter_estado(porta: int, espera: float | None = None, tentativas: int | None = None,
                 pausa: float | None = None) -> dict:
    import http.client
    espera = ESPERA_PAINEL if espera is None else espera
    tentativas = TENTATIVAS_PAINEL if tentativas is None else max(1, tentativas)
    pausa = PAUSA_PAINEL if pausa is None else pausa
    sem_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url = f'http://127.0.0.1:{porta}/api/estado'
    for n in range(1, tentativas + 1):
        try:
            with sem_proxy.open(url, timeout=espera) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:          # respondeu, com erro: repetir não muda nada
            raise PainelSemResposta(f'o painel em 127.0.0.1:{porta} respondeu HTTP {exc.code} ao /api/estado; '
                                    f'veja o log do painel') from None
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if isinstance(getattr(exc, 'reason', exc), ConnectionRefusedError):
                raise PainelSemResposta(f'servidor fora do ar em 127.0.0.1:{porta} ({exc}); suba com: '
                                        + (os.environ.get('EMPRESA_INICIAR') or 'systemctl --user start empresa')) from None
            if n == tentativas:
                raise PainelSemResposta(
                    f'o painel em 127.0.0.1:{porta} está lento: não respondeu em {tentativas} tentativas de {espera:g} s '
                    f'(carga da máquina {_carga()}; último erro: {exc.__class__.__name__}); tente de novo daqui a pouco'
                ) from None
            time.sleep(pausa)
    raise AssertionError('inalcançável')


def fmt_dur(seg: float) -> str:
    seg = max(0, int(seg))
    if seg < 60:
        return f'{seg}s'
    if seg < 3600:
        return f'{seg // 60}min'
    return f'{seg // 3600}h{(seg % 3600) // 60:02d}'


# O último reinício do painel: quem sobe o servidor o registra (`bin/estudio painel start`), e quem pensa em
# reiniciar de novo vê antes a hora, o commit e quem foi. Fica no CLI, não no servidor: um painel lento ou fora do ar é
# justamente quando a pergunta aparece.
REINICIO = os.path.join(DADOS, 'ultimo-reinicio.json')


def ultimo_reinicio() -> dict | None:
    """{ts, pid, commit, dono, sid, no_ar} do último reinício registrado; None sem nenhum."""
    try:
        with open(REINICIO, encoding='utf-8') as fh:
            r = json.load(fh)
        ts, pid = float(r['ts']), int(r['pid'])
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return {'ts': ts, 'pid': pid, 'commit': r.get('commit') or None, 'dono': r.get('dono') or None,
            'sid': r.get('sid') or None, 'no_ar': sistema.vivo(pid)}


def linha_reinicio(r: dict | None) -> str:
    if not r:
        return 'último reinício: nenhum registrado'
    onde = f'sessão {r["sid"][:8]}' if r['sid'] else 'terminal'
    quem = f'por {r["dono"]} ({onde})' if r['dono'] else f'quem: não informado ({onde})'
    return (f'último reinício: {datetime.fromtimestamp(r["ts"]):%d/%m %H:%M:%S} · pid {r["pid"]} · '
            f'commit {r["commit"] or "não informado"} · {quem}'
            + ('' if r['no_ar'] else ' · esse processo não está mais no ar'))


def reinicio_cmd(a) -> int:
    """`reinicio`: mostra o último; com --pid, registra um (é o `bin/estudio painel start` que chama)."""
    if a.pid is None:
        print(linha_reinicio(ultimo_reinicio()))
        return 0
    campos = {'pid': a.pid, 'commit': a.commit or None, 'dono': a.dono or None, 'sid': sessao_do_harness()}
    inicio = a.hora or time.time()       # quando o processo foi lançado: a subida pode levar um minuto
    cmd_evento('reinicio', inicio=inicio, **campos)
    tmp = f'{REINICIO}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'ts': inicio, **campos}, fh, ensure_ascii=False)
    sistema.trocar(tmp, REINICIO)
    print(linha_reinicio(ultimo_reinicio()))
    return 0


def imprimir_status(e: dict):
    from motor import card_com_rotulo, rotulo_card
    agora = time.time()
    k = e['kpis']
    rotulos = {c['card']: c.get('rotulo') or rotulo_card(c) for c in e.get('cards') or []}
    ref = lambda chave: card_com_rotulo(chave, rotulos.get(chave))
    print(f"{e['empresa'].get('nome', 'Empresa')} — {datetime.now():%d/%m %H:%M}")
    print(f"  cards ativos {k['cards_ativos']} · trabalhando {k['trabalhando']} · aguardando você {k['aguardando']}"
          f" · PRs {k['prs_abertos']} ({k['prs_aprovados']} aprovados) · horas hoje {k['horas_hoje_min'] // 60}h{k['horas_hoje_min'] % 60:02d}"
          f" · ativo hoje {k['ativo_hoje_min'] // 60}h{k['ativo_hoje_min'] % 60:02d} · KB {k['kb_total']} (+{k['kb_hoje']})")
    print(f"  painel: {linha_reinicio(e.get('ultimo_reinicio'))}")
    funcs = {f['id']: f for f in e['funcionarios']}
    esperando = [f for f in e['funcionarios'] if f['estado'] == 'aguardando']
    if esperando:
        print('\nAGUARDANDO VOCÊ')
        for f in esperando:
            print(f"  - {f['nome']} ({f['cargo']}) · {ref(f['card']) or 'sem card'} · há {fmt_dur(agora - (f['desde'] or agora))}: {f['pergunta']}")
    print('\nSETORES')
    for s in e['setores']:
        ativos = [funcs[i] for i in s['funcionarios'] if funcs[i]['estado'] in ('trabalhando', 'aguardando')]
        if not ativos:
            continue
        print(f"  {s['nome']}")
        for f in ativos:
            print(f"    · {f['nome']}: {ref(f['card']) or '—'} · {f['atividade'][:80]} ({fmt_dur(agora - (f['desde'] or agora))})")
            for x in f.get('outros') or []:          # os outros workers vivos da mesma pessoa
                print(f"      e {ref(x['card']) or '—'} · {x['atividade'][:80]} ({fmt_dur(agora - (x['desde'] or agora))})")
    print('\nCARDS')
    nomes = {x['id']: x['nome'] for x in e['etapas']}
    for c in e['cards']:
        prs = ', '.join(f"{p['repo']}#{p['numero']}{'✓' if p['review'] == 'APPROVED' else ''}" for p in c.get('prs', []))
        extra = ' · '.join(x for x in (
            f"próximo: {c['proximo']}" if c.get('proximo') else '',
            f"BLOQUEIO: {c['bloqueio']}" if c.get('bloqueio') else '',
            f"aguarda: {c['aguardando']}" if c.get('aguardando') else '',
            f"PRs: {prs}" if prs else '') if x)
        print(f"  [{nomes.get(c['etapa'], c['etapa'])}] {ref(c['card'])}" + (f"\n      {extra}" if extra else ''))


# ---------------------------------------------------------------- importar
def importar(dias: int):
    sys.path.insert(0, RAIZ)
    from motor import ferramenta_rastreador
    reg = hook_mod()
    limite = time.time() - dias * 86400
    corte = {}
    for f in os.listdir(DADOS) if os.path.isdir(DADOS) else []:
        if f.startswith('eventos-'):
            primeiro = next(iter(open(os.path.join(DADOS, f), encoding='utf-8')), None)
            if primeiro:
                corte[f[8:18]] = json.loads(primeiro).get('ts', '')
    saida: dict[str, list] = {}
    base = os.path.expanduser(os.environ.get('EMPRESA_TRANSCRIPTS') or '~/.claude/projects')
    arquivos = []
    for raiz, _, nomes in os.walk(base):
        if '/subagents' in raiz:
            continue
        for n in nomes:
            p = os.path.join(raiz, n)
            if n.endswith('.jsonl') and os.path.getmtime(p) >= limite:
                arquivos.append(p)
    for p in arquivos:
        usos = {}
        for linha in open(p, encoding='utf-8', errors='replace'):
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            ts = d.get('timestamp')
            if not ts or reg_ts(ts) < limite:
                continue
            dia = datetime.fromtimestamp(reg_ts(ts)).strftime('%Y-%m-%d')
            if corte.get(dia) and ts >= corte[dia]:
                continue
            base_ev = {'ts': ts, 'sid': d.get('sessionId', ''), 'cwd': d.get('cwd', ''), 'imp': 1}
            msg = d.get('message') or {}
            conteudo = msg.get('content')
            evs = []
            if d.get('type') == 'user' and not d.get('isMeta') and not d.get('isSidechain'):
                texto = conteudo
                if isinstance(conteudo, list) and not any(b.get('type') == 'tool_result' for b in conteudo):
                    # a frase que vem com um lembrete ou uma imagem está em blocos; o gancho recebe os textos juntos, um por linha
                    texto = '\n'.join(b.get('text') or '' for b in conteudo if b.get('type') == 'text')
                if isinstance(texto, str):
                    # `isVisibleInTranscriptOnly`: o aplicativo escreveu (resumo da sessão continuada, artefato de outra pessoa)
                    if d.get('isVisibleInTranscriptOnly') or reg.do_agendador(d) or reg.so_de_maquina(texto) \
                            or texto.lstrip().startswith(('<local-command', '[Request interrupted by user')):
                        continue
                    ev = dict(base_ev, ev='UserPromptSubmit', cards=reg.cards_em(texto))
                    if '<command-name>' in texto:
                        ev['comando'] = texto.split('<command-name>')[1].split('<')[0][:40]
                    evs.append(ev)
                elif isinstance(conteudo, list):
                    for b in conteudo:
                        if b.get('type') != 'tool_result' or b.get('tool_use_id') not in usos:
                            continue
                        nome, inp = usos.pop(b['tool_use_id'])
                        res = d.get('toolUseResult')
                        ev = dict(base_ev, ev='PostToolUse', tool=nome, tuid=b['tool_use_id'])
                        if nome in ('Agent', 'Task') and isinstance(res, dict) and res.get('agentId'):
                            ev.update(aid_lancado=res['agentId'], **{'async': bool(res.get('isAsync'))})
                        elif ferramenta_rastreador(nome, inp.get('name')):
                            ev['jira'] = reg.dados_jira(nome, inp.get('inputs') if isinstance(inp.get('inputs'), dict) else inp, res)
                        else:
                            continue
                        evs.append(ev)
            elif d.get('type') == 'assistant' and isinstance(conteudo, list) and not d.get('isSidechain'):
                for b in conteudo:
                    if b.get('type') != 'tool_use':
                        continue
                    nome, inp = b.get('name', ''), b.get('input') or {}
                    usos[b.get('id')] = (nome, inp)
                    h = {'hook_event_name': 'PreToolUse', 'session_id': base_ev['sid'], 'cwd': base_ev['cwd'],
                         'tool_name': nome, 'tool_input': inp, 'tool_use_id': b.get('id')}
                    ev = reg.montar(h)
                    ev.update(ts=ts, imp=1)
                    evs.append(ev)
            for ev in evs:
                saida.setdefault(dia, []).append(ev)
    total = 0
    for dia, evs in saida.items():
        evs.sort(key=lambda e: e['ts'])
        caminho = os.path.join(DADOS, f'importado-{dia}.jsonl')
        os.makedirs(DADOS, mode=0o700, exist_ok=True)
        with open(caminho, 'w', encoding='utf-8') as fh:
            for ev in evs:
                fh.write(json.dumps(ev, ensure_ascii=False, separators=(',', ':')) + '\n')
        os.chmod(caminho, 0o600)
        total += len(evs)
        print(f'{dia}: {len(evs)} eventos → {caminho}')
    print(f'{total} eventos importados de {len(arquivos)} transcripts. Reinicie o servidor para reconstruir.')


def reg_ts(ts: str) -> float:
    try:
        return datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp()
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- demo
def demo(porta: int, velocidade: float):
    """Simulação: sobe o servidor num diretório temporário e alimenta o hook com eventos de mentira (nada real)."""
    dados = tempfile.mkdtemp(prefix='empresa-demo-', dir=os.environ.get('TMPDIR'))
    # a demo não lê os transcripts de verdade (o consumo de tokens fica vazio) nem grava passagem fora da pasta dela
    # nem PRs do GitHub, nem a knowledge-base de verdade: a demo só mostra o que ela mesma inventa
    env = dict(os.environ, EMPRESA_DADOS=dados, EMPRESA_TRANSCRIPTS=os.path.join(dados, 'transcripts'),
               EMPRESA_PASSAGEM=os.path.join(dados, 'passagem'), EMPRESA_CONFIG=ORGANOGRAMA, EMPRESA_SEM_GH='1',
               KB_DIR=os.path.join(dados, 'kb'))
    srv = subprocess.Popen([sys.executable, __file__, 'servir', '--porta', str(porta)], env=env)
    print(f'demo em http://127.0.0.1:{porta} (dados em {dados}); Ctrl-C encerra', flush=True)
    try:
        sys.path.insert(0, RAIZ)
        from motor import Org
        chave = (Org(ORGANOGRAMA, DADOS).chaves or ['PROJ'])[0]
    except (OSError, ValueError):
        chave = 'PROJ'
    jira = 'mcp__plugin_demo-mcp_jira__'          # ferramentas de um MCP de rastreador (nomes no padrão do Jira)

    def _sair(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _sair)           # `kill <pid>` da demo também derruba o servidor filho

    def h(evento: str, sid: str = 'demo-s1', **kw):
        payload = {'hook_event_name': evento, 'session_id': sid, 'cwd': kw.pop('cwd', '/home/demo/workspace')}
        payload.update(kw)
        subprocess.run([sys.executable, HOOK], input=json.dumps(payload), text=True, env=env, check=False, encoding='utf-8')

    def jira_resp(k, titulo, status, tipo='Bug'):
        return [{'type': 'text', 'text': json.dumps({'data': {'key': k, 'fields': {
            'summary': titulo, 'status': {'name': status}, 'priority': {'name': 'High'},
            'issuetype': {'name': tipo}}}})}]

    def espera(s):
        time.sleep(s / velocidade)

    k1, k2, k3, k4, k5, k6 = (f'{chave}-{n}' for n in range(101, 107))
    cards = {
        k1: ('Checkout — cupom aplicado duas vezes', 'In Progress', 'loja-web'),
        k2: ('Integração ERP — pedido sem nota fiscal', 'In Progress', 'integracoes'),
        k3: ('API pública — paginação quebrada', 'Code Review', 'api'),
        k4: ('App — login social falha no iOS', 'To Do', 'loja-web'),
        k5: ('Relatórios — exportação CSV com aspas', 'Teste', 'api'),
        k6: ('Notificações — e-mail duplicado', 'Hml', 'integracoes'),
    }
    passos_sub = ['Ler checkout.py', 'Buscar "cupom"', 'Rodar suíte de testes', 'Editar serializers.py',
                  'Subir docker compose', 'Ler log do container', 'Conferir o CSV exportado',
                  'Comparar main × branch', 'Editar tests/test_cupom.py', 'Rodar o linter']
    try:
        espera(2)
        h('SessionStart', source='startup')
        espera(1)
        h('UserPromptSubmit', prompt='/empresa expediente')
        for k, (titulo, status, _) in cards.items():
            h('PostToolUse', tool_name=jira + 'getJiraIssue', tool_input={'issueIdOrKey': k}, tool_response=jira_resp(k, titulo, status))
        espera(2)
        h('UserPromptSubmit', prompt=f'/tarefa {k1}')
        h('PreToolUse', tool_name='Skill', tool_input={'skill': 'tarefa', 'args': k1})
        espera(2)
        h('PreToolUse', tool_name='Bash', tool_input={'command': 'python3 kb.py search "cupom duplicado"', 'description': 'Consultar a knowledge-base'})
        espera(2)
        n = 0
        agentes = []
        for k, (titulo, status, repo) in list(cards.items())[:5]:
            for desc in (f'Root cause {k} {repo}', f'Validação local {k} {repo}'):
                n += 1
                aid = f'demo-a{n}'
                h('PreToolUse', tool_name='Agent', tool_input={'description': desc, 'prompt': f'trabalhe em {k}', 'subagent_type': 'general-purpose'}, tool_use_id=f'tu{n}')
                h('SubagentStart', agent_id=aid, agent_type='general-purpose')
                h('PostToolUse', tool_name='Agent', tool_input={'description': desc}, tool_response={'agentId': aid, 'isAsync': True}, tool_use_id=f'tu{n}')
                agentes.append((aid, k, repo))
                espera(0.8)
        h('PreToolUse', tool_name='Agent', tool_input={'description': f'Crítico r1 {k1}', 'prompt': 'revisão cega', 'subagent_type': 'general-purpose'}, tool_use_id='tuc')
        h('SubagentStart', agent_id='demo-crit', agent_type='general-purpose')
        h('PreToolUse', tool_name='Agent', tool_input={'description': 'Revisar PR api#9999', 'prompt': 'pr-check', 'subagent_type': 'code-review'}, tool_use_id='tur')
        h('SubagentStart', agent_id='demo-rev', agent_type='code-review')
        agentes += [('demo-crit', k1, 'loja-web'), ('demo-rev', k3, 'api')]
        rodada = 0
        while True:
            rodada += 1
            for aid, k, repo in random.sample(agentes, k=min(5, len(agentes))):
                h('PreToolUse', agent_id=aid, agent_type='general-purpose', tool_name='Bash',
                  tool_input={'command': 'x', 'description': random.choice(passos_sub)}, cwd=f'/home/demo/workspace/{repo}')
                espera(0.6)
            if rodada == 2:
                h('Stop', transcript_path='/nao/existe')
                h('PreToolUse', tool_name='AskUserQuestion', tool_input={'questions': [{'question': f'Lanço 35m na {k1} e movo para Code Review?'}]})
            if rodada == 4:
                h('PostToolUse', tool_name='AskUserQuestion', tool_input={})
                h('PreToolUse', tool_name=jira + 'executeWrite',
                  tool_input={'name': 'addOrEditJiraIssueWorklog', 'inputs': {'issueIdOrKey': k1, 'timeSpent': '35m'}})
                h('PostToolUse', tool_name=jira + 'executeWrite',
                  tool_input={'name': 'addOrEditJiraIssueWorklog', 'inputs': {'issueIdOrKey': k1}},
                  tool_response=[{'type': 'text', 'text': json.dumps({'data': {'timeSpent': '35m', 'message': f'Worklog added to {k1}'}})}])
            if rodada == 5:
                h('PreToolUse', tool_name=jira + 'transitionJiraIssue', tool_input={'issueIdOrKey': k1, 'transition': {'id': '2'}})
                h('PostToolUse', tool_name=jira + 'transitionJiraIssue', tool_input={'issueIdOrKey': k1},
                  tool_response=[{'type': 'text', 'text': json.dumps({'data': {'statusName': 'Code Review', 'transitionId': 2}})}])
                h('PreToolUse', tool_name='mcp__claude_ai_Slack__slack_send_message', tool_input={'channel_id': 'C0'})
            if rodada == 6:
                aid, k, _ = agentes.pop(0)
                h('SubagentStop', agent_id=aid, agent_type='general-purpose', agent_transcript_path='/nao/existe')
            if rodada == 7:
                h('PostToolUseFailure', agent_id='demo-a3', agent_type='general-purpose', tool_name='Bash', tool_input={'command': 'x', 'description': 'Rodar suíte'}, error='exit code 1: 2 failed')
                h('Notification', message='Claude needs your permission to use Bash', notification_type='permission_prompt')
            if rodada == 9:
                h('PostToolUse', tool_name='Bash', tool_input={'command': 'gh pr create', 'description': 'Abrir PR'}, tool_response={'stdout': 'https://github.com/demo/loja-web/pull/42'})
            if rodada % 8 == 0 and len(agentes) > 3:
                aid, k, _ = agentes.pop(random.randrange(len(agentes)))
                h('SubagentStop', agent_id=aid, agent_type='general-purpose', agent_transcript_path='/nao/existe')
            espera(1.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.terminate()


# ---------------------------------------------------------------- main
def rx_card_cfg():
    """Regex de chave de card do organograma ([rastreador].chaves); sem config legível, o padrão genérico."""
    sys.path.insert(0, RAIZ)
    from motor import CARD
    try:
        return _org_motor().rx_card
    except (OSError, ValueError):
        return CARD


def filtro_org() -> str:
    """`org:<x> ` para a busca do gh, de [git].org; vazio = sem filtro de org."""
    try:
        org = str(_org_motor().git.get('org') or '').strip()
    except (OSError, ValueError):
        org = ''
    return f'org:{org} ' if org else ''


REREVISAO = os.path.join(DADOS, 'rerevisao.json')
GQL_REREVISAO = """query($q:String!){search(query:$q,type:ISSUE,first:50){nodes{... on PullRequest{
number title url isDraft headRefName headRefOid author{login} repository{name}
reviews(last:40){nodes{author{login} state submittedAt commit{oid}}}
commits(last:1){nodes{commit{statusCheckRollup{state}}}}}}}}"""


def fila_rerevisao(nos: list, eu: str, revisados: dict | None = None, rx_card=None) -> list[dict]:
    """
    PRs de colegas cuja última revisão decisiva do usuário pede mudanças (re-revisão do setor Revisão do Time).

    É candidato quando chegou commit depois do pedido, nem o usuário nem a revisora olharam esse commit ainda
    (nenhuma revisão do usuário nele e nada em `revisados`, {url: head já re-revisado}) e o CI não está vermelho.
    """
    eu, revisados, out = eu.lower(), revisados or {}, []
    rx_card = rx_card or rx_card_cfg()
    for n in nos:
        if not n or n.get('isDraft') or (n.get('author') or {}).get('login', '').lower() == eu:
            continue
        meus = [r for r in (n.get('reviews') or {}).get('nodes') or []
                if (r.get('author') or {}).get('login', '').lower() == eu]
        decisivas = [r for r in meus if r.get('state') in ('APPROVED', 'CHANGES_REQUESTED', 'DISMISSED')]
        if not decisivas:
            continue
        pedido = max(decisivas, key=lambda r: r.get('submittedAt') or '')
        if pedido.get('state') != 'CHANGES_REQUESTED':
            continue
        head = n.get('headRefOid')
        olhados = {(r.get('commit') or {}).get('oid') for r in meus} | {revisados.get(n.get('url'))}
        commit_novo = bool(head) and head != (pedido.get('commit') or {}).get('oid')
        ci = ((((n.get('commits') or {}).get('nodes') or [{}])[0].get('commit') or {}).get('statusCheckRollup') or {}).get('state')
        m = rx_card.search(f"{n.get('title', '')} {n.get('headRefName', '')}")
        out.append({'repo': n['repository']['name'], 'numero': n['number'], 'titulo': n.get('title'), 'url': n.get('url'),
                    'autor': (n.get('author') or {}).get('login', ''), 'card': m.group(0).upper() if m else None,
                    'head': head, 'pedido_em': pedido.get('submittedAt'), 'commit_novo': commit_novo, 'ci': ci,
                    'candidato': commit_novo and head not in olhados and ci not in ('FAILURE', 'ERROR')})
    out.sort(key=lambda p: (not p['candidato'], p.get('pedido_em') or ''))
    return out


def _rerevisados() -> dict:
    try:
        with open(REREVISAO, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gh_login() -> str:
    return subprocess.run(['gh', 'api', 'user', '--jq', '.login'], capture_output=True, text=True, timeout=30, encoding='utf-8').stdout.strip()


DELEGACAO_PADRAO = {'funcionario': '-', 'nivel': 'medio', 'esforco': 'medium', 'motivo': 'rotina sem linha no organograma'}
MODELOS_PADRAO = {'forte': 'opus', 'medio': 'sonnet', 'rapido': 'haiku'}
FORTE = 'forte'


def modelo_do_dono(org: dict, dono: str | None) -> tuple[str, str] | None:
    """Nível do modelo e esforço do funcionário (ou, sem eles, do setor dele); dono que é setor usa o padrão do setor;
    "squads" é o 1º setor com `squad = true` e "coordenadores", o 1º setor, o da Direção (cada um roda no par dele)."""
    funcs = {f.get('id'): f for f in org.get('funcionario') or []}
    setores = {s.get('id'): s for s in org.get('setor') or []}
    if dono == 'coordenadores':
        dono = next(iter(setores), None)
    if dono in funcs:
        f = funcs[dono]
        s = setores.get(f.get('setor'), {})
        return f.get('modelo') or s.get('modelo'), f.get('esforco') or s.get('esforco')
    if dono == 'squads':
        s = next((x for x in org.get('setor') or [] if x.get('squad')), None)
    else:
        s = setores.get(dono)
    return (s.get('modelo'), s.get('esforco')) if s else None


def delegacao_de(org: dict, rotina: str, desc: str = '') -> dict:
    """Modelo e esforço do subagente de uma rotina. A linha [[delegacao]] diz o dono; o nível do modelo é o do dono no
    organograma (fonte única) e `modelo` é o id concreto desse nível em [modelos]. Uma linha que traga
    modelo/esforco próprios ainda vale (nível de [modelos] ou id direto). Sem linha, o nível "medio" e medium.
    `desc`: a descrição do subagente. No trabalho da casa, o esforço do nível forte pode ser outro (config.esforco_da_casa)."""
    import config
    modelos = dict(MODELOS_PADRAO, **(org.get('modelos') or {}))
    out = dict(DELEGACAO_PADRAO, rotina=rotina)
    for d in org.get('delegacao') or []:
        if d.get('rotina', '').lower() == rotina.lower():
            out = dict(DELEGACAO_PADRAO, **d)
            out['nivel_proprio'] = 'modelo' in d            # a linha diz o nível (ex.: a emergência), não o dono
            if 'modelo' in d:
                out['nivel'] = d['modelo']
            dono = modelo_do_dono(org, d.get('funcionario'))
            if dono and dono[0] and 'modelo' not in d:
                out['nivel'] = dono[0]
            if dono and dono[1] and 'esforco' not in d:
                out['esforco'] = dono[1]
            break
    out['modelo'] = modelos.get(out['nivel'], out['nivel'])
    # setor de outro harness (`harness = "codex"`: a Arte): a rotina tem duas partes. `modelo`/`esforco` são da
    # execução (o Astra, pelo Codex) e `ponte_modelo`/`ponte_esforco` os do subagente do Claude que a chama.
    s = setor_do_dono(org, out.get('funcionario'))
    if s and s.get('harness') and str(s['harness']).lower() != 'claude' and s.get('ponte_modelo'):
        out['harness'] = s['harness']
        out['ponte_nivel'] = s['ponte_modelo']
        out['ponte_modelo'] = modelos.get(s['ponte_modelo'], s['ponte_modelo'])
        out['ponte_esforco'] = s.get('ponte_esforco') or out['esforco']
    da_casa = config.esforco_da_casa(org, rotina, desc)
    for nivel, esforco in (('nivel', 'esforco'), ('ponte_nivel', 'ponte_esforco')):
        if da_casa and out.get(nivel) == FORTE:
            out[esforco] = da_casa
    return out


def setor_do_dono(org: dict, dono: str | None) -> dict | None:
    """O [[setor]] do dono de uma rotina: o do funcionário, o próprio setor, ou o 1º squad para "squads"."""
    funcs = {f.get('id'): f for f in org.get('funcionario') or []}
    setores = {s.get('id'): s for s in org.get('setor') or []}
    if dono in funcs:
        return setores.get(funcs[dono].get('setor'))
    if dono == 'squads':
        return next((x for x in org.get('setor') or [] if x.get('squad')), None)
    return setores.get(dono)


def pessoas_da_rotina(org: dict, rotina: str, card: str | None = None) -> list[str]:
    """Quem pode rodar a rotina como funcionário com nome: no worker de card e na emergência ("squads"), quem
    é de um setor de produção, e num card do estúdio quem é de `[rastreador].setores_do_estudio` (a Engenharia Interna sempre tem alguém para isso); nas outras, quem é do setor do dono e do mesmo nível da rotina
    (o crítico da QA no forte, a ronda no médio). A de "coordenadores" é de quem coordena cada setor. Com
    `setor_inteiro = true` na linha, o setor do dono todo a roda, cada um no par dele (`par_da_pessoa`): a operação do
    board do estúdio, que é de uma pessoa do médio num setor do forte."""
    d = delegacao_de(org, rotina)
    setores = {s.get('id'): s for s in org.get('setor') or []}
    nivel = lambda f: f.get('modelo') or setores.get(f.get('setor'), {}).get('modelo')
    funcs = no_quadro(org)
    if d.get('funcionario') == 'squads':
        rast = org.get('rastreador') or {}
        do_estudio = rast.get('setores_do_estudio') or []
        chaves = {str(k).upper() for k in rast.get('chaves_do_estudio') or []}
        if do_estudio and str(card or '').upper().split('-')[0] in chaves:
            return [f['id'] for f in funcs if f.get('setor') in do_estudio]
        return [f['id'] for f in funcs if setores.get(f.get('setor'), {}).get('squad')]
    if d.get('funcionario') == 'coordenadores':          # a liderança: quem coordena cada setor
        chefes = {s.get('coordenador') for s in setores.values()}
        return [f['id'] for f in funcs if f['id'] in chefes]
    s = setor_do_dono(org, d.get('funcionario'))
    if not s:
        return []
    return [f['id'] for f in funcs if f.get('setor') == s.get('id') and (d.get('setor_inteiro') or nivel(f) == d.get('nivel'))]


def no_quadro(org: dict) -> list[dict]:
    """Os funcionários que recebem trabalho: quem saiu (rh.aplicar) fica no organograma só pelo nome."""
    return [f for f in org.get('funcionario') or [] if not f.get('saiu')]


def par_da_pessoa(org: dict, rotina: str, pessoa: str, desc: str = '') -> tuple[str, str]:
    """(model, effort) do subagente da rotina rodado pela pessoa: os dela (ou os da ponte, num setor de outro harness);
    numa rotina que diz o próprio nível (a emergência), os da rotina."""
    import config
    d = delegacao_de(org, rotina, desc)
    if d.get('nivel_proprio'):
        return agente_de(d)
    modelos = dict(MODELOS_PADRAO, **(org.get('modelos') or {}))
    nivel, esforco = modelo_do_dono(org, pessoa) or (d['nivel'], d['esforco'])
    da_casa = config.esforco_da_casa(org, rotina, desc)
    s = setor_do_dono(org, pessoa)
    if s and s.get('harness') and str(s['harness']).lower() != 'claude' and s.get('ponte_modelo'):
        nivel, esforco = s['ponte_modelo'], s.get('ponte_esforco') or esforco
    return modelos.get(nivel, nivel), (da_casa if da_casa and nivel == FORTE else esforco)


def agente_de(d: dict) -> tuple[str, str]:
    """(model, effort) que a ferramenta de subagente do Claude recebe para a rotina: os da ponte quando a execução é
    de outro harness, senão os da própria rotina."""
    return (d.get('ponte_modelo') or d['modelo']), (d.get('ponte_esforco') or d['esforco'])


def comando_codex(d: dict) -> str:
    """O começo do comando do Codex para a rotina, com o modelo e o esforço da delegação."""
    return f'codex exec -m {d["modelo"]} -c model_reasoning_effort="{d["esforco"]}"'


def pares_do_agente(org: dict, rotina: str, desc: str = '') -> list[tuple[str, str, str]]:
    """Os (model, effort, de quem) que valem para o subagente do Claude de uma rotina. Uma rotina de dono fixo tem um
    par só. A de "squads" (o worker de card) aceita o par de cada setor com `squad = true`, porque o esforço é o do
    setor dono do card; num squad de outro harness, o par é o da ponte. Rotina que diz o próprio nível (`modelo` na
    linha, ex.: a emergência) tem só o par dela."""
    import config
    d, da_casa = delegacao_de(org, rotina, desc), config.esforco_da_casa(org, rotina, desc)
    pares = [(*agente_de(d), str(d.get('funcionario') or rotina))]
    if d.get('funcionario') == 'squads' and not d.get('nivel_proprio'):
        modelos = dict(MODELOS_PADRAO, **(org.get('modelos') or {}))
        for s in org.get('setor') or []:
            if not s.get('squad') or not s.get('modelo'):
                continue
            if s.get('harness') and str(s['harness']).lower() != 'claude':
                if not s.get('ponte_modelo'):
                    continue
                nivel, esforco = s['ponte_modelo'], s.get('ponte_esforco') or s.get('esforco')
            else:
                nivel, esforco = s['modelo'], s.get('esforco')
            par = (modelos.get(nivel, nivel), da_casa if da_casa and nivel == FORTE else esforco)
            if par[1] and par not in [p[:2] for p in pares]:
                pares.append((*par, str(s.get('id'))))
    return pares


def pedido_da_orientacao(nome: str) -> str:
    """A linha que todo pedido a um funcionário leva: ele começa sabendo como está. Com o caminho inteiro, porque nas pastas
    dos jogos não há `bin/estudio`."""
    return f'Antes de tudo, rode `{casa.comando()} orientacao {nome}` e siga o que ela diz.'


def _no_card_da_casa(org: dict, rotina: str, d: dict) -> str:
    """A linha do trabalho interno, na rotina que serve ao jogo e à casa e em que o nível forte tem outro esforço nela."""
    import config
    sigla = next((b['chave'] for b in org.get('boards') or [] if b.get('tipo') == 'estudio'), None)
    card, funcs = f'{sigla}-1', {f.get('id'): f for f in org.get('funcionario') or []}
    esforco = config.esforco_da_casa(org, rotina, card) if sigla and not d.get('fora_do_estudio') else None
    if not esforco or config.esforco_da_casa(org, rotina):       # a rotina que só existe para a casa já saiu com ele
        return ''
    quem = [f'{funcs[p].get("nome") or p} ({"/".join(par_da_pessoa(org, rotina, p, card))})' for p in pessoas_da_rotina(org, rotina, card)
            if par_da_pessoa(org, rotina, p, card) != par_da_pessoa(org, rotina, p)]
    return f'\nnum card do estúdio ({sigla}-nn na descrição), o nível forte sai em {esforco}: {", ".join(quem)}' if quem else ''


def delegacao(a) -> int:
    import config
    import rh_fora
    rh = rh_fora.modulo()
    org = rh.do_organograma(config.ler(ORGANOGRAMA), DADOS)
    for aviso in org.get('avisos_do_rh') or []:
        print(f'aviso: {aviso}', file=sys.stderr)
    if a.rotina:
        d = delegacao_de(org, a.rotina)
        if d.get('subagente') is False:
            print(f"sem subagente: roda no próprio Gerente · funcionario={d['funcionario']}")
            return 0
        linha = f"modelo={d['modelo']} esforco={d['esforco']} funcionario={d['funcionario']} nivel={d['nivel']}"
        if d.get('harness'):
            linha += (f" harness={d['harness']} ponte_modelo={d['ponte_modelo']} ponte_esforco={d['ponte_esforco']}"
                      f"\nexecução: {comando_codex(d)} ... < /dev/null"
                      f"\nponte (subagente do Claude): model={d['ponte_modelo']} effort={d['ponte_esforco']}")
        if (org.get('empresa') or {}).get('subagente_nomeado'):
            funcs = {f.get('id'): f for f in org.get('funcionario') or []}
            quem = [f"{funcs[p].get('nome') or p} ({'/'.join(par_da_pessoa(org, a.rotina, p))})"
                    for p in pessoas_da_rotina(org, a.rotina)]
            linha += f"\nquem roda (nomeie entre parênteses na descrição): {', '.join(quem) or 'ninguém'}"
        linha += _no_card_da_casa(org, a.rotina, d)
        if rh.ligada(org) and d.get('orientacao') is not False:
            linha += f"\nponha no pedido: {pedido_da_orientacao('<nome>')}"
        print(linha)
        return 0
    linhas = [delegacao_de(org, linha['rotina']) for linha in org.get('delegacao') or []]
    larg = max([13] + [len(str(d['rotina'])) for d in linhas])      # as colunas crescem com o nome mais longo
    dono = max([8] + [len(str(d['funcionario'])) for d in linhas])
    for d in linhas:
        modelo, esforco = ('nenhum', '-') if d.get('subagente') is False else (f"{d['modelo']} ({d['nivel']})", d['esforco'])
        print(f"{d['rotina']:<{larg}} {modelo:<16} {esforco:<7} {d['funcionario']:<{dono}} {d.get('motivo', '')}")
    return 0


# ---------------------------------------------------------------- Mensageira
MENSAGEIRA_VISTOS_MAX = 300
MENSAGEIRA_PROMPT = (
    'Mensageira — ouvir o DM do CEO no Slack (padrão da operação). Gerente, direto, sem subagente: '
    f'`python3 {os.path.join(casa.pasta_principal(os.path.dirname(RAIZ)), os.path.basename(RAIZ), "empresa.py")} '
    'mensageira --json` dá canal, dono, prefixo, ignorar, ultimo_ts, vistos e '
    'perguntas_abertas (canal e dono vêm do organograma). slack_read_channel <canal> oldest=<ultimo_ts> (detailed, '
    'para ter os ts). Ignore o que está em vistos e as mensagens nossas (começam com o prefixo ou trazem um texto de '
    'ignorar). Cada mensagem nova do dono é comando ou resposta do usuário, com o mesmo peso do chat: aja como Gerente '
    '(worker, INT, resposta a pergunta aberta → `mensageira --respondida <ts da pergunta>`) e confirme no DM com '
    '"<prefixo> recebido: … → …" (depois `mensageira --enviado <ts da confirmação>`). Grave cada mensagem lida com '
    '`mensageira --visto <ts>`. Sem mensagem nova: nada no chat nem no DM.'
)


def _ts_slack(ts) -> float:
    try:
        return float(ts)
    except (TypeError, ValueError):
        return 0.0


def mensageira_cfg() -> dict:
    """[mensageira] do organograma, validado pelo Org (canal, dono, prefixo, ignorar, estado, cron)."""
    sys.path.insert(0, RAIZ)
    from motor import Org
    cfg = Org(ORGANOGRAMA, DADOS).mensageira
    if not cfg:
        sys.exit('mensageira desativada: no organograma, [mensageira] com ativa = true, canal e dono')
    return cfg


def mensageira_aplicar(estado: dict, cfg: dict, vistos=(), enviados=(), pergunta: str | None = None,
                       ts_pergunta: str | None = None, respondidas=(), o_que: str | None = None) -> dict:
    """Aplica leituras, envios e perguntas ao estado do DM. Canal e dono sempre do organograma."""
    e = dict(estado)
    e['canal'], e['dono'], e['prefixo_saida'] = cfg['canal'], cfg['dono'], cfg['prefixo']
    lidos = [str(x) for x in e.get('vistos') or []]
    meus = [x if isinstance(x, dict) else {'ts': str(x)} for x in e.get('enviados') or []]
    for ts in list(vistos) + list(enviados):
        if str(ts) not in lidos:
            lidos.append(str(ts))
    for ts in enviados:
        if str(ts) not in {str(m.get('ts')) for m in meus}:
            meus.append({'ts': str(ts), 'o_que': o_que or ''})
    e['vistos'], e['enviados'] = lidos[-MENSAGEIRA_VISTOS_MAX:], meus[-MENSAGEIRA_VISTOS_MAX:]
    todos = [e.get('ultimo_ts')] + list(vistos) + list(enviados)
    maior = max((str(x) for x in todos if x), key=_ts_slack, default=None)
    if maior:
        e['ultimo_ts'] = maior
    abertas = [p for p in e.get('perguntas_abertas') or [] if str(p.get('ts')) not in {str(r) for r in respondidas}]
    if pergunta:
        abertas.append({'ts': str(ts_pergunta or ''), 'pergunta': pergunta, 'desde': agora_iso()})
    e['perguntas_abertas'] = abertas
    return e


def mensageira(a) -> int:
    """Gerente: estado do DM do CEO (a mensageira). Sem opção de escrita, só mostra; --prompt dá o texto do job."""
    if a.prompt:
        print(MENSAGEIRA_PROMPT)
        return 0
    cfg = mensageira_cfg()
    os.makedirs(DADOS, mode=0o700, exist_ok=True)
    arq = os.path.join(DADOS, cfg['estado'])
    with open(arq + '.lock', 'w', encoding='utf-8') as lk:
        sistema.trancar(lk)
        try:
            with open(arq, encoding='utf-8') as f:
                estado = json.load(f)
        except (OSError, ValueError):
            estado = {}
        if a.pergunta and not a.ts:
            sys.exit('--pergunta precisa do --ts da mensagem enviada')
        novo = mensageira_aplicar(estado, cfg, a.visto or [], a.enviado or [], a.pergunta, a.ts, a.respondida or [],
                                  a.o_que)
        if novo != estado:
            tmp = arq + '.tmp'
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(novo, f, ensure_ascii=False, indent=1)
            sistema.trocar(tmp, arq)
        os.chmod(arq, 0o600)
    saida = dict(novo, funcionario=cfg['funcionario'], prefixo=cfg['prefixo'], ignorar=cfg['ignorar'],
                 cron=cfg['cron'], arquivo=arq)
    if a.json:
        print(json.dumps(saida, ensure_ascii=False, indent=1))
    else:
        print(f"canal {saida['canal']} · dono {saida['dono']} · prefixo {saida['prefixo']} · último ts {saida.get('ultimo_ts') or '-'}")
        print(f"{len(saida['vistos'])} vistas · {len(saida['enviados'])} enviadas · {len(saida['perguntas_abertas'])} pergunta(s) aberta(s)")
        for p in saida['perguntas_abertas']:
            print(f"  ? {p.get('ts')}: {p.get('pergunta')}")
    return 0


TRAVAS = os.path.join(DADOS, 'travas.json')


def pegar_trava(travas: dict, recurso: str, dono: str, agora: float, ttl: float, programa: dict | None = None) -> tuple[bool, dict]:
    """Dá o recurso ao dono se está livre, vencido ou já é dele (renova). Devolve (conseguiu, registro atual). `programa` é quem
    fica com ela (`rodando.programa`): é por ele que o painel sabe se a máquina segue em uso."""
    t = travas.get(recurso)
    if t and t['dono'] != dono and t['ate'] > agora:
        return False, t
    travas[recurso] = {'dono': dono, 'desde': t['desde'] if t and t['dono'] == dono else agora, 'ate': agora + ttl}
    if os.environ.get('CLAUDE_CODE_SESSION_ID'):      # de que sessão é: o worker que cai só solta as da sessão dele
        travas[recurso]['sid'] = os.environ['CLAUDE_CODE_SESSION_ID']
    antes = t.get('programa') if t and t['dono'] == dono else None
    if programa or antes:
        travas[recurso]['programa'] = rodando.quem_fica(antes, programa)
    return True, travas[recurso]


def soltar_trava(travas: dict, recurso: str, dono: str) -> bool:
    if (travas.get(recurso) or {}).get('dono') != dono:
        return False
    del travas[recurso]
    return True


def trava(a) -> int:
    """Gerente: um subagente por vez no navegador, no ambiente ou no deploy. Saída 4 = ocupado (diz quem tem)."""
    os.makedirs(DADOS, exist_ok=True)
    programa = rodando.quem_chamou() if a.acao == 'pegar' and not a.recurso.startswith(rodando.FORA) else None
    with open(TRAVAS + '.lock', 'w', encoding='utf-8') as lk:
        sistema.trancar(lk)
        try:
            with open(TRAVAS, encoding='utf-8') as f:
                travas = json.load(f)
        except (OSError, ValueError):
            travas = {}
        agora = time.time()
        travas = {k: v for k, v in travas.items() if v.get('ate', 0) > agora}
        cod = 0
        if a.acao == 'pegar':
            ok, t = pegar_trava(travas, a.recurso, a.dono, agora, a.ttl, programa)
            print(f"ok: {a.recurso} com {a.dono} até {datetime.fromtimestamp(t['ate']).strftime('%H:%M')}" if ok else
                  f"OCUPADO: {a.recurso} com {t['dono']} desde {datetime.fromtimestamp(t['desde']).strftime('%H:%M')}")
            cod = 0 if ok else 4
        elif a.acao == 'soltar':
            cod = 0 if soltar_trava(travas, a.recurso, a.dono) else 4
            print('ok: solto' if cod == 0 else f'{a.recurso} não está com {a.dono}')
        else:
            for k, v in sorted(travas.items()):
                print(f"{k}: {v['dono']} desde {datetime.fromtimestamp(v['desde']).strftime('%H:%M')}, "
                      f"até {datetime.fromtimestamp(v['ate']).strftime('%H:%M')}")
            print(f'{len(travas)} trava(s)')
        with open(TRAVAS, 'w', encoding='utf-8') as f:
            json.dump(travas, f, indent=1)
    return cod


IMPEDIMENTOS = os.path.join(DADOS, 'impedimentos.json')
LEMBRAR_A_CADA = 2 * 3600


def impedimentos_atuais(cards: list, memoria: dict, agora: float) -> tuple[list[dict], dict]:
    """
    Bloqueios e esperas dos cards do quadro (Davi, PMO), com a idade e se é hora de cobrar de novo.

    A memória ({"CARD:tipo": {texto, desde, lembrado}}) guarda desde quando o impedimento existe e quando o usuário foi
    cobrado. Texto novo no mesmo campo é impedimento novo. O que sumiu do quadro sai da memória.
    """
    from motor import rotulo_card
    itens, nova = [], {}
    for c in cards:
        if c.get('em_pausa'):                              # o dono mandou esperar: não há o que cobrar
            continue
        for tipo in ('bloqueio', 'aguardando'):
            texto = (c.get(tipo) or '').strip()
            if not texto:
                continue
            chave = f"{c['card']}:{tipo}"
            ant = memoria.get(chave) or {}
            mesmo = ant.get('texto') == texto
            reg = {'texto': texto, 'desde': ant.get('desde', agora) if mesmo else agora,
                   'lembrado': ant.get('lembrado') if mesmo else None}
            nova[chave] = reg
            itens.append({'chave': chave, 'card': c['card'], 'rotulo': rotulo_card(c), 'tipo': tipo, 'texto': texto,
                          'idade_min': int((agora - reg['desde']) // 60),
                          'lembrar': not reg['lembrado'] or agora - reg['lembrado'] >= LEMBRAR_A_CADA})
    itens.sort(key=lambda i: -i['idade_min'])
    return itens, nova


def linha_impedimento(i: dict) -> str:
    """Uma linha do `impedimentos`: CARD:tipo (o que o `lembrado` recebe) · rótulo, idade, COBRAR e o texto."""
    from motor import card_com_rotulo
    return (f"{card_com_rotulo(i['chave'], i.get('rotulo'))} há {fmt_dur(i['idade_min'] * 60)}"
            f"{' · COBRAR' if i['lembrar'] else ''}: {i['texto']}")


def marcar_lembrados(memoria: dict, chaves: list, agora: float) -> dict:
    for chave in chaves:
        if chave in memoria:
            memoria[chave]['lembrado'] = agora
    return memoria


def impedimentos(a) -> int:
    """Lista os impedimentos do quadro (`impedimentos`) ou registra que o usuário foi cobrado (`impedimentos lembrado`)."""
    try:
        with open(IMPEDIMENTOS, encoding='utf-8') as f:
            memoria = json.load(f)
    except (OSError, ValueError):
        memoria = {}
    agora = time.time()
    if a.acao == 'lembrado':
        desconhecidas = [k for k in a.chaves if k not in memoria]
        marcadas = len({k for k in a.chaves if k in memoria})
        if desconhecidas:
            print(f'não está nos impedimentos: {", ".join(desconhecidas)}. A chave é CARD:tipo, como o `impedimentos` lista.',
                  file=sys.stderr)
        if not marcadas:
            return 1
        memoria = marcar_lembrados(memoria, a.chaves, agora)
    else:
        try:
            estado = obter_estado(a.porta)
        except PainelSemResposta as exc:               # sem o quadro, a memória dos impedimentos fica como estava
            print(exc, file=sys.stderr)
            return 1
        cards = [c for c in estado.get('cards') or [] if c.get('quadro', True)]
        itens, memoria = impedimentos_atuais(cards, memoria, agora)
        if a.json:
            print(json.dumps(itens, ensure_ascii=False, indent=1))
        else:
            for i in itens:
                print(linha_impedimento(i))
            print(f"{len(itens)} impedimento(s); {sum(i['lembrar'] for i in itens)} para cobrar agora")
    os.makedirs(DADOS, mode=0o700, exist_ok=True)          # o painel consultado pode ser o de outra pasta
    with open(IMPEDIMENTOS, 'w', encoding='utf-8') as f:
        json.dump(memoria, f, ensure_ascii=False, indent=1)
    if a.acao == 'lembrado':
        print(f'ok: {marcadas} impedimento(s) marcados como cobrados')
        return 1 if desconhecidas else 0
    return 0


def revisao_time(a) -> int:
    """Rotina do setor Revisão do Time. Só PRs de outras pessoas: sem nenhuma revisão, ou re-revisão do pedido de mudanças."""
    if a.acao == 'rerevisao':
        eu = _gh_login()
        r = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={GQL_REREVISAO}', '-f',
                            f'q=is:pr is:open draft:false {filtro_org()}-author:@me reviewed-by:@me archived:false'],
                           capture_output=True, text=True, timeout=40, encoding='utf-8')
        if r.returncode != 0 or not eu:
            print('não consegui consultar o GitHub', file=sys.stderr)
            return 1
        fila = fila_rerevisao(json.loads(r.stdout)['data']['search']['nodes'], eu, _rerevisados())
        if a.json:
            print(json.dumps(fila, ensure_ascii=False, indent=1))
        else:
            for p in fila:
                situacao = ('CANDIDATO' if p['candidato'] else 'já re-revisado neste commit' if p['commit_novo'] and p['ci'] not in ('FAILURE', 'ERROR')
                            else 'CI vermelho' if p['commit_novo'] else 'aguardando o autor (sem commit novo)')
                print(f"{p['repo']}#{p['numero']} {p['card'] or '-'} ({p['autor']}) pedido {p['pedido_em']}: {situacao}  {p['url']}")
            print(f"{sum(p['candidato'] for p in fila)} candidato(s) de {len(fila)} PR(s) com mudanças pedidas por você")
        return 0
    if a.acao == 'fila':
        cards = [i['card'] for i in cards_recebidos(a.arquivo)]
        cmd_evento('revisao_time', acao='fila', cards=cards)
        print(f'{len(cards)} cards de colegas na raia Code Review')
        return 0
    if not a.pr:
        print('informe --pr <URL do PR>', file=sys.stderr)
        return 2
    m = re.match(r'https://github\.com/([^/]+/[^/]+)/pull/(\d+)', a.pr)
    if not m:
        print('--pr precisa ser a URL do PR no GitHub', file=sys.stderr)
        return 2
    ref = f'{m.group(1).split("/")[1]}#{m.group(2)}'
    if a.acao == 'inicio':
        eu = _gh_login()
        r = subprocess.run(['gh', 'pr', 'view', m.group(2), '-R', m.group(1), '--json', 'author,reviews,isDraft,state,headRefOid'],
                           capture_output=True, text=True, timeout=30, encoding='utf-8')
        if r.returncode != 0 or not eu:
            print('não consegui consultar o PR no GitHub', file=sys.stderr)
            return 1
        pr = json.loads(r.stdout)
        if (pr.get('author') or {}).get('login', '').lower() == eu.lower():
            print(f'RECUSADO: {ref} é do próprio usuário. O setor Revisão do Time só revisa PRs de outras pessoas.', file=sys.stderr)
            return 3
        if a.rerevisao:
            decisivas = [r for r in pr.get('reviews') or [] if (r.get('author') or {}).get('login', '').lower() == eu.lower()
                         and r.get('state') in ('APPROVED', 'CHANGES_REQUESTED', 'DISMISSED')]
            if not decisivas or max(decisivas, key=lambda r: r.get('submittedAt') or '')['state'] != 'CHANGES_REQUESTED':
                print(f'RECUSADO: {ref} não tem pedido de mudanças seu em aberto; re-revisão só desses PRs.', file=sys.stderr)
                return 3
        elif pr.get('reviews'):
            print(f'RECUSADO: {ref} já tem revisão; o setor só pega PR sem nenhuma validação.', file=sys.stderr)
            return 3
        if pr.get('isDraft') or pr.get('state') != 'OPEN':
            print(f'RECUSADO: {ref} é rascunho ou não está aberto.', file=sys.stderr)
            return 3
        cmd_evento('revisao_time', acao='inicio', pr=a.pr, ref=ref, card=(a.card or '').upper() or None,
                   tipo='rerevisao' if a.rerevisao else 'nova')
        print(f'ok: Revisão do Time pegou {ref} (autor {pr["author"]["login"]}){" para re-revisar" if a.rerevisao else ""}')
        return 0
    if a.rerevisao:
        r = subprocess.run(['gh', 'pr', 'view', m.group(2), '-R', m.group(1), '--json', 'headRefOid'],
                           capture_output=True, text=True, timeout=30, encoding='utf-8')
        head = json.loads(r.stdout).get('headRefOid') if r.returncode == 0 else None
        if head:
            feitos = _rerevisados()
            feitos[a.pr] = head
            with open(REREVISAO, 'w', encoding='utf-8') as f:
                json.dump(feitos, f, indent=1)
    cmd_evento('revisao_time', acao='fim', pr=a.pr, ref=ref, card=(a.card or '').upper() or None, veredito=a.veredito or 'comentario',
               tipo='rerevisao' if a.rerevisao else 'nova')
    print(f'ok: revisão de {ref} registrada ({a.veredito or "comentario"})')
    return 0


# ---------------------------------------------------------------- Liga (gamificação, opcional)
def _ler_do_painel(caminho: str, porta: int = PORTA, timeout: int = 60) -> bytes:
    """A resposta inteira do painel. A que ele corta no meio (caiu enquanto respondia) chega como OSError, o erro do painel fora do ar: quem
    chama já sabe o que fazer com ele."""
    import http.client
    sem_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with sem_proxy.open(f'http://127.0.0.1:{porta}{caminho}', timeout=timeout) as r:
            return r.read()
    except http.client.HTTPException as exc:
        raise OSError(f'a resposta veio cortada: {type(exc).__name__}') from exc


def _get_json(caminho: str, timeout: int = 60) -> dict:
    try:
        return json.loads(_ler_do_painel(caminho, timeout=timeout))
    except ValueError as exc:
        raise OSError(f'a resposta veio cortada: {type(exc).__name__}') from exc


def _dias_da_liga(org, livro) -> dict:
    """Os dias da liga com as rotinas de hoje, que só o painel conhece até o `xp avaliar` as gravar: sem elas, o comando e a orientação
    diriam um XP mais velho que o da tela. Com o painel fora do ar, vale o que está gravado, com aviso."""
    import liga
    hoje, metricas = datetime.now().strftime('%Y-%m-%d'), None
    if livro is not None and livro.inicio:
        try:
            metricas = _get_json(f'/api/xp/base?dia={hoje}', timeout=5).get('metricas')
        except OSError:
            print('aviso: o painel não respondeu; as rotinas de hoje que ainda não foram avaliadas ficam de fora', file=sys.stderr)
    return liga.completar(liga.carregar(DADOS), org, livro, hoje, metricas)


def _org_motor():
    sys.path.insert(0, RAIZ)
    from motor import Org
    return Org(ORGANOGRAMA, DADOS)


def xp(a) -> int:
    """avaliar: base objetiva do dia (servidor: /api/xp/base) → dados/xp/<dia>.json, mantendo os ajustes já dados.
    ajustar: ajuste do coordenador (±teto, com nota). semana: elege o funcionário da semana (sexta) e entrega o bônus
    da semana ao top N (idempotente). bonus: prévia do bônus. desclassificar: tira do bônus da semana (com nota).
    ranking: mostra. Com [liga].ativa = false, nada roda (a empresa funciona sem gamificação)."""
    sys.path.insert(0, RAIZ)
    import liga
    rh = liga.rh
    org = _org_motor()
    cfg = org.liga
    if not cfg['ativa']:
        print('liga desativada ([liga].ativa = false no organograma): sem XP, ranking nem bônus')
        return 0
    dia = a.dia or datetime.now().strftime('%Y-%m-%d')
    if a.acao in ('grau', 'entrega', 'falha'):
        return rh_registrar(a, org)
    livro = rh.ler(DADOS) if rh.ligada(org) else None
    parado = rh.FORA if cfg['conta'] else ''
    parado = parado or (livro.fechado if livro is not None else '')
    if parado and a.acao not in ('ranking', 'bonus'):          # sem o livro, o dia sairia pela conta antiga, por cima do que já está gravado
        print(f'recusado: {parado}. Nada foi gravado', file=sys.stderr)
        return 1
    if parado:
        print(f'aviso: {parado}; o que segue é só o que já estava gravado', file=sys.stderr)
    docs = _dias_da_liga(org, livro)
    nova = livro is not None and bool(livro.inicio) and dia >= rh.dia_de(livro.inicio)      # a conta por entrega vale neste dia
    if a.acao == 'avaliar':
        try:
            base = _get_json(f'/api/xp/base?dia={dia}')
        except OSError as exc:
            print(f'servidor fora do ar em 127.0.0.1:{PORTA} ({exc}); rode systemctl --user start empresa', file=sys.stderr)
            return 2
        if not base.get('consumo_ok'):
            print('aviso: o consumo de tokens ainda não carregou; a eficiência de tokens fica de fora', file=sys.stderr)
        met = base.get('metricas') or {}
        doc = (liga.montar_dia_por_entrega(dia, met, org, livro, origem=a.origem, anterior=liga.carregar(DADOS).get(dia), docs=docs,
                                           hoje=dia == datetime.now().strftime('%Y-%m-%d')) if nova
               else liga.montar_dia(dia, met, org, origem=a.origem, anterior=docs.get(dia)))
        liga.salvar_dia(DADOS, doc)
        if a.json:
            print(json.dumps(doc, ensure_ascii=False, indent=1))
            return 0
        print(f'XP de {dia} ({len(doc["funcionarios"])} funcionários; '
              + ('conta por entrega)' if nova else f'mediana de tokens por entrega: {round(doc["mediana_tok_entrega"] or 0):,})'.replace(',', '.')))
        for sid, s in org.setores.items():
            itens = [(fid, it) for fid, it in doc['funcionarios'].items() if it['setor'] == sid]
            if not itens:
                continue
            coord = org.coordenador(sid)
            print(f'\n{s["nome"]} — coordenador(a): {org.funcionarios.get(coord, {}).get("nome", coord)}')
            for fid, it in sorted(itens, key=lambda x: -x[1]['total']):
                det = '; '.join(f'{r} → {v:+d}' for r, v in it['detalhe']) or 'sem atividade'
                aj = f' ajuste {it["ajuste"]:+d} ({it["nota"]})' if it['ajuste'] else ''
                teto = '' if nova else f'· teto ±{it["teto_ajuste"]} '
                print(f'  {org.funcionarios[fid]["nome"]:<9} base {it["base"]:>4}{aj} = {it["total"]:>4} {teto}'
                      f'· avalia: {it["avaliador"]} · {det}')
        return 0
    if a.acao == 'ajustar':
        doc = docs.get(dia)
        if doc is None:
            print(f'{dia} ainda não foi avaliado: rode `xp avaliar` antes', file=sys.stderr)
            return 1
        try:
            liga.ajustar(doc, a.funcionario, int(a.delta), a.nota or '', org)
        except (ValueError, TypeError) as exc:
            print(f'recusado: {exc}', file=sys.stderr)
            return 1
        liga.salvar_dia(DADOS, doc)
        it = doc['funcionarios'][a.funcionario]
        print(f'{a.funcionario}: base {it["base"]} {it["ajuste"]:+d} = {it["total"]} (avaliador: {it["avaliador"]}; {it["nota"]})')
        return 0
    if a.acao == 'desclassificar':
        bonus = liga.carregar_bonus(DADOS)
        try:
            item = liga.desclassificar(bonus, a.funcionario, dia, a.nota or '', org, por=a.por)
        except ValueError as exc:
            print(f'recusado: {exc}', file=sys.stderr)
            return 1
        liga.salvar_bonus(DADOS, bonus)
        rev = liga.semana_entregue(bonus, item['de'])
        print(f'{a.funcionario} fora do bônus ({cfg["bonus_nome"]}) da semana de {item["de"]} (por {item["por"]}: {item["nota"]})'
              + ('; a semana já tinha sido entregue: bônus dele revogado' if rev else ''))
        return 0
    if a.acao == 'bonus':
        bonus = liga.carregar_bonus(DADOS)
        if a.json:
            print(json.dumps(liga.previa_bonus(list(docs.values()), dia, bonus, org, livro), ensure_ascii=False, indent=1))
            return 0
        pv = liga.previa_bonus(list(docs.values()), dia, bonus, org, livro)
        if pv['entregue']:
            print(f'{liga.linha_passagem(pv["entregue"], org)} — já entregue nesta semana')
            return 0
        print(f'{cfg["bonus_icone"]} {cfg["bonus_nome"]} da semana {pv["de"]} a {dia} (prévia; entrega no `xp semana` de sexta):')
        for g in pv['top']:
            print(f'  {g["posicao"]}. {g["nome"]:<9} {g["xp"]:>5} XP → +{g["bonus"]} ({"nível" if g["bonus"] == 1 else "níveis"})')
        if pv['proximo']:
            print(f'  {cfg["bonus_top"] + 1}º: {pv["proximo"]["nome"]} ({pv["proximo"]["xp"]} XP), faltam {pv["falta_proximo"]} XP para entrar')
        for d in pv['desclassificados']:
            print(f'  fora: {d["nome"]} ({d["nota"]})')
        return 0
    if a.acao == 'semana':
        if datetime.fromisoformat(dia).weekday() != 4 and not a.forcar:
            print('o funcionário da semana sai no fechamento de sexta (use --forcar para eleger outro dia)')
            return 0
        bonus = liga.carregar_bonus(DADOS)
        de, ini, _ = liga.semana_da_corrida(dia, liga.da_conta_nova(docs.values(), dia))
        fora = liga.fora_do_bonus(bonus, de, livro)
        r = liga.eleger_semana(list(docs.values()), dia, fora, bonus)
        if r is None:
            print('ninguém fez XP nesta semana: sem eleição')
            return 0
        # o bônus da semana sai junto (top N em XP da semana, o 1º com mais); idempotente na mesma semana
        esperando = sorted({c for sid in org.setores for c in livro.parte_do_setor(org, sid, ini, dia, docs)['esperando']}) if nova else []
        if esperando:
            print(f'esperam a revisão do grau pelo RH, e não entram na parte do coordenador: {", ".join(esperando)}')
        rec, novo = liga.entregar_bonus(bonus, list(docs.values()), dia, org, livro=livro)
        if novo:
            liga.salvar_bonus(DADOS, bonus)
        bpf = liga.bonus_por_func(bonus)
        f = org.funcionarios.get(r['funcionario'], {})
        xp_tot = sum(d['funcionarios'].get(r['funcionario'], {}).get('total', 0) for d in docs.values())
        nv = liga.nivel_total(xp_tot, bpf.get(r['funcionario'], 0))
        r.update(nome=f.get('nome', r['funcionario']), eleito_em=time.time(), destaque_ate=liga.destaque_ate(dia),
                 patente=liga.patente(nv, cfg['patentes'])['nome'], nivel=nv,
                 motivo=a.motivo or f'mais XP da semana ({r["xp"]}), ajustes dos coordenadores {r["ajustes"]:+d}')
        liga.salvar_semana(DADOS, r)
        print(f'Funcionário da semana ({r["de"]} a {r["ate"]}): {r["nome"]} ({r["patente"]}, nível {nv}) com {r["xp"]} XP. '
              f'Destaque até {datetime.fromtimestamp(r["destaque_ate"]).strftime("%d/%m %H:%M")}.')
        print(liga.linha_passagem(rec, org) + ('' if novo else ' — já entregue nesta semana, nada novo'))
        for g in (rec or {}).get('ganhadores') or []:
            sub = f', nova patente: {g["patente_depois"]}' if g.get('subiu_patente') else ''
            print(f'  {g["posicao"]}. {g["nome"]}: +{g["bonus"]} → nível {g["nivel_antes"]} → {g["nivel_depois"]}{sub}')
        for d in (rec or {}).get('desclassificados') or []:
            print(f'  fora do bônus: {d["funcionario"]} ({d["nota"]})')
        return 0
    # ranking
    rk = liga.rankings(list(docs.values()), org, dia, liga.carregar_semanas(DADOS), bonus=liga.carregar_bonus(DADOS),
                       livro=livro)
    if a.json:
        print(json.dumps(rk, ensure_ascii=False, indent=1))
        return 0
    print(f'Semana {rk["semana"]["de"]} a {rk["semana"]["ate"]}')
    for i, f in enumerate(rk['funcionarios_semana'][:10], 1):
        print(f'  {i:>2}. {f["nome"]:<9} {f["xp"]:>5} XP (nível {f["nivel"]}, {f["patente"]})')
    print('Setores (XP da semana):')
    for s in rk['setores'][:8]:
        print(f'  {s["nome"]:<28} {s["xp_semana"]:>5} XP · nível médio {s["nivel_medio"]}')
    atual = rk['semana']['atual']
    print(f'Funcionário da semana: {atual["nome"]} ({atual["xp"]} XP)' if atual else 'Funcionário da semana: ainda não eleito')
    return 0


def rh_registrar(a, org) -> int:
    """O que se grava no livro do RH (dados/rh.jsonl): `xp grau`, `xp entrega` e `xp falha`, do coordenador e de quem confere, e o
    `rh` do setor. Cada regra mora em rh.py; aqui só se lê o comando e se mostra o que ficou."""
    import liga
    rh = liga.rh
    livro = rh.ler(DADOS)
    if rh.FORA or livro.fechado:
        print(f'recusado: {rh.FORA or livro.fechado}. Nada foi gravado', file=sys.stderr)
        return 1
    if not rh.ligada(org):
        print('a conta por entrega está desligada nesta casa ([liga] conta no organograma)', file=sys.stderr)
        return 1
    acao, alvo = a.acao, a.funcionario if a.cmd == 'xp' else a.alvo
    try:
        if acao == 'entrega':
            import jogos
            pessoa = rh.achar(org, alvo) or alvo
            medida, card = {}, str(a.card or '').upper()
            # só a primeira vez: a entrega que já está no livro só muda de resultado
            antes = livro.entregas.get((pessoa, card))
            na_main = jogos.na_main(HOME_EMPRESA, DADOS, card) if org.eh_card(card) and not antes else ''
            if a.card:
                try:
                    medida = _get_json(f'/api/xp/medida?pessoa={urllib.parse.quote(str(pessoa))}&card={urllib.parse.quote(a.card)}')
                except OSError:
                    print('aviso: o painel não respondeu; tempo e tokens ficam "não medido" e não pagam nem tiram', file=sys.stderr)
            montar = lambda l: rh.entregar(org, l, pessoa, a.card or '', a.resultado or '', a.por or '', a.prova or '', medida, a.conserta, na_main,
                                           a.consertado_em, a.achado_em)
        elif acao == 'falha':
            import jogos
            if org.eh_card(a.card):
                correcao = jogos.no_board(DADOS, a.card)              # o card de correção tem de existir
            montar = lambda l: rh.falha_de_rotina(org, l, alvo, a.rotina or '', a.card or '', a.por or '', a.prova or '')
        elif acao == 'grau':
            montar = ((lambda l: rh.dar_grau(org, l, alvo or '', a.delta or '', a.por or '', a.motivo or '')) if a.cmd == 'xp' else
                      (lambda l: rh.rever_grau(org, l, alvo or '', a.valor or '', a.por or '', a.motivo or '', a.de)))
        elif acao == 'orientar':
            montar = lambda l: rh.orientar(org, l, alvo, a.por, a.bem, a.melhorar)
        elif acao == 'avaliar':
            montar = lambda l: rh.avaliar(org, l, alvo, a.valor or '', a.por, a.motivo, a.bem or '', a.melhorar or '')
        elif acao == 'avisar':
            montar = lambda l: rh.avisar(org, l, alvo, a.por, a.conferiu, a.motivo)
        elif acao == 'sair':
            montar = lambda l: rh.desligar(org, l, alvo, a.por, a.conferiu, a.motivo, a.interino)
        elif acao == 'contratar':
            figura = figura_no_tema(a.id)
            montar = lambda l: rh.contratar(org, l, alvo, a.id, a.nome, a.por, a.orientacao, figura)
        else:
            if not str(alvo or '').isdigit():
                raise ValueError('desfazer pede o número do registro (`rh ver` mostra)')
            montar = lambda l: rh.desfazer(org, l, int(alvo), a.por, a.motivo)
        ev = rh.registrar(DADOS, montar)
    except OSError as exc:
        print(f'recusado: {rh.nao_abriu(exc, "escrita")}. Nada foi gravado', file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f'recusado: {exc}', file=sys.stderr)
        return 1
    nome = lambda f: (org.funcionarios.get(f) or {}).get('nome', f)
    if ev['tipo'] == 'entrega':
        livro = rh.ler(DADOS)
        resultado = rh.o_que_vale(livro.resultados(ev['pessoa'], ev['card']))[1]
        print(f'registro {ev["id"]}: {ev["card"]} de {nome(ev["pessoa"])}, {resultado}, {ev["xp"]} XP')
        for rot, v in ev['conta']:
            print(f'  {rot}' + (f': {v:g}' if v is not None else ''))
        if not ev.get('conserta') and not livro.grau_do_card(ev['card'], ev['pessoa'])[1]:
            print('  ninguém deu o grau antes: conta como simples até o RH rever')
        if ev.get('achado_em'):
            print(f'  achado em {rh._hora(ev["achado_em"])}')
            entrou = jogos.entrou_na_main(HOME_EMPRESA, ev['card']) if ev['resultado'] == 'defeito' else None
            if entrou and ev['achado_em'] < entrou // 60 * 60:          # a hora do achado vem sem segundos
                pct = lambda r: f'{rh.RESULTADOS[r][1]:.0%}'
                desfaz = ', '.join(f'`rh desfazer {i}`' for i, _ in reversed(livro.pilha[(ev['pessoa'], ev['card'])]))
                print(f'  aviso: a falha foi achada em {rh._hora(ev["achado_em"])}, antes de {ev["card"]} entrar na main ({rh._hora(entrou)}). O que volta '
                      f'antes da main é "devolvida", que paga {pct("devolvida")} do grau, e não "defeito", que paga {pct("defeito")}: o RH desfaz '
                      f'({desfaz}), e a entrega entra outra vez com --resultado devolvida')
        elif ev['resultado'] in rh.ACHADA:
            print(f'  aviso: só conta a falha achada depois de a conta começar ({rh._hora(livro.inicio)}). Se esta é de antes, o RH desfaz: '
                  f'`rh desfazer {ev["id"]}`')
        elif ev['resultado'] == 'devolvida':
            print(f'  aviso: só conta o que voltou depois de a conta começar ({rh._hora(livro.inicio)}). Se esta voltou antes, o RH desfaz '
                  f'(`rh desfazer {ev["id"]}`), e a entrega entra outra vez com --resultado limpa')
        if ev.get('consertado_em') == ev['card']:
            print('  a falha foi consertada no próprio card: as próximas entregas não perguntam por ela')
        elif ev['resultado'] == 'contada' and not a.consertado_em:
            print(f'  aviso: a falha fica aberta, e as entregas da próxima semana perguntam por ela. Se ela já foi consertada neste card, o RH desfaz '
                  f'(`rh desfazer {ev["id"]}`) e a entrega entra outra vez com --consertado-em {ev["card"]}')
        elif ev.get('consertado_em'):
            print(f'  {ev["consertado_em"]} era o conserto desta falha: o que ele pagou sai hoje')
        if antes and ev['xp'] < antes['xp']:
            print(f'  eram {antes["xp"]} XP: a diferença sai hoje, e o nível pode descer com ela')
        for falha, card, registro in livro.outro_conserto(ev['pessoa'], ev['card']) if a.conserta is None else []:
            print(f'  aviso: {falha} já tem um conserto dito. Se {card} também a conserta, não paga de novo: o RH desfaz o registro {registro}, e ele '
                  f'entra outra vez com --conserta {falha}')
        if len(livro.no_grau_do_card(ev['card'])) > 1:
            print(f'  aviso: o card tem mais de um dono, e cada um leva o grau do card: {", ".join(map(nome, livro.no_grau_do_card(ev["card"])))}. '
                  f'Se alguém fez só uma peça, o RH dá o grau dela na revisão: `rh grau {ev["card"]} <grau> --de <pessoa>`')
    elif ev['tipo'] == 'peca':
        print(f'registro {ev["id"]}: a peça de {nome(ev["pessoa"])} em {ev["card"]} é {rh.NOME_GRAU[ev["grau"]]}: {ev["refeitas"][0]["xp"]} XP')
    elif ev['tipo'] in ('grau', 'conferencia'):
        print(f'registro {ev["id"]}: {ev["card"]} é {rh.NOME_GRAU[ev["grau"]]}'
              + ''.join(f'; {nome(r["pessoa"])}: {r["xp"]} XP' for r in ev.get('refeitas') or []))
    else:
        print(f'registro {ev["id"]}: {rh.frase(_org_motor(), ev)}')
        if ev['tipo'] == 'falha' and correcao.get('etiquetas') and 'Tipo: Bug' not in correcao['etiquetas']:
            print(f'  aviso: {ev["card"]} ("{correcao.get("titulo") or "sem título"}") não tem a etiqueta "Tipo: Bug". Se não é o card de correção '
                  f'que a falha abriu, o RH desfaz: `rh desfazer {ev["id"]}`')
    return 0


def figura_no_tema(fid: str | None) -> bool:
    """A figura da pessoa já está no tema da casa, parada (`personagens`, a que põe a pessoa na sala) e andando (`folhas`)?
    Casa sem tema não tem figura para esperar."""
    arte, nome = os.path.join(HOME_EMPRESA, 'tema', 'arte'), f'{os.path.basename(str(fid or ""))}.png'
    pastas = [p for p in (os.path.join(arte, n) for n in ('personagens', 'folhas')) if os.path.isdir(p)]
    return not pastas or bool(fid) and all(os.path.isfile(os.path.join(p, nome)) for p in pastas)


def rh_cmd(a) -> int:
    """`rh ver [pessoa]`: a situação, as entregas e as decisões. O resto grava (`rh_registrar`)."""
    import liga
    rh = liga.rh
    org = _org_motor()
    if a.acao != 'ver' or rh.FORA:
        return rh_registrar(a, org)
    livro = rh.ler(DADOS)
    if a.alvo:
        fid = rh.achar(org, a.alvo)
        if not fid:
            print(f'{a.alvo!r} não é funcionário do estúdio', file=sys.stderr)
            return 1
        f = org.funcionarios[fid]
        pode, porque = livro.pode_avaliar_ruim(fid)
        print(f'{f["nome"]} ({fid}): {livro.situacao(fid)["texto"]}\n  avaliação ruim agora: {"sim" if pode else "não"}, {porque}')
        if livro.situacao(fid)['id'] in ('aviso_pendente', 'decisao'):
            print('  pode decidir: ' + ' ou '.join(org.funcionarios[p]['nome'] for p in rh.quem_decide(org, livro, fid)))
        for e in rh.ficha(livro, fid)['entregas']:
            print(f'  registro {e["id"]} · {e["card"]} · {e["grau_nome"]}{"" if e["revisto"] else " (sem revisão do RH)"} · '
                  f'{e["resultado_nome"]} · {e["xp"]} XP · {e["prova"]}')
        return 0
    r = rh.resumo(org, livro)
    print('conta por entrega: ' + (f'desde {rh._hora(r["inicio"])}' if r['inicio'] else 'ainda não começou'))
    if r['avisos']:
        print(f'aviso: há o que consertar em {rh.caminho(DADOS)}: {"; ".join(r["avisos"])}', file=sys.stderr)
    for x in r['situacoes']:
        print(f'{x["nome"]}: {x["texto"]}')
    for v in r['vagas']:
        print(f'vaga aberta em {v["setor"]}: a de {v["nome"]} ({v["motivo"]})')
    faltam = sorted({c for _, c in livro.entregas if c not in livro.revistos})
    print(f'esperam a revisão do grau: {", ".join(faltam) or "nenhum"}')
    nome = lambda f: (org.funcionarios.get(f) or {}).get('nome', f)
    varios = [f'{c} ({", ".join(map(nome, livro.no_grau_do_card(c)))})' for c in sorted({c for _, c in livro.entregas}) if len(livro.no_grau_do_card(c)) > 1]
    if varios:
        print(f'cards com mais de um dono, que pagam o grau a cada um: {"; ".join(varios)}')
    for x in r['decisoes']:
        print(f'registro {x["id"]} · {rh._hora(x["em"])} · {x["texto"]}' + (' · desfeito' if x['desfeito'] else ''))
    return 0


def orientacao_cmd(a) -> int:
    """`orientacao <pessoa>`: o que ela lê antes de começar um trabalho."""
    import liga
    rh = liga.rh
    if rh.FORA:
        print(f'Sem orientação agora: {rh.FORA}. Diga isso ao Gerente e siga com o trabalho.')
        return 0
    org = _org_motor()
    fid = rh.achar(org, a.pessoa)
    if not fid or org.funcionarios[fid].get('saiu'):
        print(f'{a.pessoa!r} ' + ('saiu do quadro' if fid else 'não é funcionário do estúdio'), file=sys.stderr)
        return 1
    if not org.liga['ativa']:
        print('liga desativada: sem orientação')
        return 0
    livro, dia = rh.ler(DADOS), datetime.now().strftime('%Y-%m-%d')
    docs = _dias_da_liga(org, livro)
    print(rh.orientacao(org, livro, list(docs.values()), fid, dia, liga.carregar_bonus(DADOS)))
    return 0


def trello(a) -> int:
    """`trello --chave FAR`: os cards de um board viram cards do quadro (FAR-<número do card>) e um retrato do board
    fica em dados/trello-FAR.json, de onde sai a barra de progresso do jogo."""
    sys.path.insert(0, RAIZ)
    import jogos
    from motor import Org
    org = Org(ORGANOGRAMA, DADOS)
    chave = a.chave.upper()
    if chave not in org.chaves:
        print(f'chave {chave!r} não está em [rastreador].chaves ({", ".join(org.chaves) or "nenhuma"}). Nada foi gravado.',
              file=sys.stderr)
        return 2
    if a.checar:
        return trello_checar(a, chave, jogos, org.rastreador.get('listas_pergunta') or [])
    texto = texto_recebido(a.arquivo)
    try:
        bruto = json.loads(texto)
    except ValueError as exc:
        print(f'o arquivo não é JSON ({exc}). Nada foi gravado.', file=sys.stderr)
        return 2
    try:
        retrato = jogos.cards_do_trello(bruto, chave, org.rastreador, jogos.ler_retrato(DADOS, chave),
                                        jogos.listas_concluidas(HOME_EMPRESA))
        de_fora = jogos.boards_dos_cards(bruto) - {jogos.board_da_chave(HOME_EMPRESA, chave) or None}
    except ValueError as exc:
        print(f'não entendi o JSON do board ({exc}). Nada foi gravado.', file=sys.stderr)
        return 2
    if de_fora and jogos.board_da_chave(HOME_EMPRESA, chave):
        print(f'os cards são de outro board: {jogos.esperado_e_lidos(HOME_EMPRESA, chave, de_fora)}. Nada foi gravado.',
              file=sys.stderr)
        return 2
    if not retrato['cards'] and retrato['sem_numero']:
        print(f'{retrato["sem_numero"]} cards sem número (sem a URL do card não há chave). Nada foi gravado.', file=sys.stderr)
        return 2
    pergunta = {str(x).lower() for x in org.rastreador.get('listas_pergunta') or []}
    sem_desc = [c['card'] for c in retrato['cards'] if c['lista'].lower() in pergunta and 'desc' not in c]
    if sem_desc:     # o painel mostra a pergunta inteira a partir da descrição: sem ela, só o título e o link
        print(f'{chave}: {len(sem_desc)} pergunta(s) sem a descrição na leitura ({", ".join(sem_desc)}): '
              'mande o "desc" de cada card (a resposta inteira do conector já traz)', file=sys.stderr)
    # a atividade é a que o --checar leu do board; sem ela, a do card mais novo; sem nenhuma, nada (e a próxima conferência
    # manda ler de novo). É até onde a leitura sabe do board: o painel não desfaz com ela o que foi anotado depois
    atividade = a.atividade if jogos._instante(a.atividade) else jogos.atividade_dos_cards(bruto)
    cmd_evento('jira', issues=retrato['issues'], reconciliar=a.reconciliar or None, prefixo=chave, lido_ate=atividade)
    jogos.gravar_retrato(DADOS, retrato)
    jogos.gravar_sync(DADOS, chave, atividade=atividade, lido_em=_agora_utc(), cards=len(retrato['cards']))
    fora = len(retrato['cards']) - len(retrato['issues'])
    print(f'{chave}: {len(retrato["issues"])} cards enviados ao quadro'
          + (f', {fora} em listas de recursos (fora do quadro)' if fora else '')
          + (f', {retrato["sem_numero"]} sem número (ignorados)' if retrato['sem_numero'] else ''))
    for aviso in retrato.get('avisos') or []:
        print(f'aviso: {aviso}', file=sys.stderr)
    if a.atividade and not jogos._instante(a.atividade):
        print(f'{chave}: --atividade {a.atividade!r} não é uma data; gravei {atividade or "nenhuma"}', file=sys.stderr)
    return 0


def _agora_utc() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def trello_checar(a, chave: str, jogos, listas_pergunta=()) -> int:
    """`trello --chave FAR --checar F`: o board mudou desde a última leitura? Falha fechada: tudo o que não é uma
    atividade igual à gravada (resposta ilegível, de outro board, campo ausente, nada gravado) responde "leia" (saída 1)
    e não renova a hora da conferência."""
    try:
        with open(a.checar, encoding='utf-8') as fh:
            resposta = json.load(fh)
    except (OSError, ValueError) as exc:
        resposta, erro = None, f'não li a resposta ({exc.__class__.__name__})'
    else:
        erro = jogos.board_trocado(HOME_EMPRESA, chave, resposta)
    if erro:
        igual, motivo, atividade = False, erro, None
    else:
        igual, motivo, atividade = jogos.conferir_board(DADOS, chave, resposta, jogos.board_da_chave(HOME_EMPRESA, chave),
                                                        listas_pergunta)
    if igual:
        linha = jogos.gravar_sync(DADOS, chave, conferido_em=_agora_utc())
        cmd_evento('conferido', prefixo=chave)
        print(f'{chave}: sem mudança: {motivo}; última leitura {linha.get("lido_em") or "?"}. Pule o board.')
        return 0
    depois = f' --atividade {atividade}' if atividade else ''
    print(f'{chave}: leia o board ({motivo}). Depois: trello --chave {chave} --arquivo <F> --reconciliar{depois}')
    return 1


def _texto_da_entrada(espera: float = 2.0) -> str:
    """O que veio pela entrada padrão; '' quando ela é o terminal ou quando nada chega (um harness pode deixar a
    entrada aberta sem escrever nela: sem a espera curta, mostrar um ponto ficaria travado para sempre)."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return ''
        import select
        pronto, _, _ = select.select([sys.stdin], [], [], espera)
        return sys.stdin.read() if pronto else ''
    except (OSError, ValueError):
        return ''


def retomada_cmd(a) -> int:
    """`retomada`: sem chave, lista os pontos gravados e a idade de cada um; com chave e texto (--texto, um texto entre
    aspas logo depois da chave ou a entrada padrão), grava por cima; com chave e sem texto, mostra; com --limpar, apaga
    só o arquivo daquele card."""
    sys.path.insert(0, RAIZ)
    import retomada
    from motor import Org
    agora = time.time()
    if not a.chave:
        if a.texto is not None or a.limpar:
            print('diga o card: retomada <chave> --texto "…" | --limpar. Nada foi gravado.', file=sys.stderr)
            return 2
        pontos = retomada.listar(DADOS)
        print('\n'.join(retomada.linha_da_lista(p, agora) for p in pontos) if pontos
              else 'nenhum ponto de retomada gravado (grave com: retomada <chave> --texto "…")')
        return 0
    chave = a.chave.strip().upper()
    if not Org(ORGANOGRAMA, DADOS).eh_card(chave):
        print(f'{a.chave!r} não é chave de card desta casa (PREFIXO-número, com um prefixo de [rastreador].chaves ou '
              f'INT). Nada foi gravado.', file=sys.stderr)
        return 2
    if a.solto:
        # gravar sobrescreve: só vale como texto o que tem cara de texto, nunca uma palavra ou outra chave
        if len(a.solto) > 1 or not re.search(r'\s', a.solto[0].strip()) or a.texto is not None or a.limpar:
            print(f'não entendi {" ".join(a.solto)[:60]!r} depois de {chave}: para gravar, retomada {chave} --texto "…". '
                  f'Nada foi gravado.', file=sys.stderr)
            return 2
        a.texto = a.solto[0]
    if a.limpar:
        print(f'{chave}: ponto de retomada apagado' if retomada.limpar(DADOS, chave)
              else f'{chave}: não havia ponto de retomada')
        for p in retomada.presos(DADOS, chave):
            print(f'{chave}: segue um ponto no worktree {p["preso"]}, que não se apaga daqui e some com o worktree')
        return 0
    texto = a.texto if a.texto is not None else _texto_da_entrada()
    if texto.strip():
        try:
            retomada.gravar(DADOS, chave, texto, agora)
        except ValueError as exc:
            print(f'{exc}. Nada foi gravado.', file=sys.stderr)
            return 2
        print(f'{chave}: ponto de retomada gravado ({len(retomada.linhas_de(texto))} linhas)')
        return 0
    p = retomada.ler(DADOS, chave)
    if p is None:
        print(f'{chave}: sem ponto de retomada (grave com: retomada {chave} --texto "…")', file=sys.stderr)
        return 1
    print(f'{p["carimbo"] or "Ponto de retomada de " + chave} ({retomada.idade(agora - p["ts"])})')
    if p['preso']:
        print(f'(está no worktree {p["preso"]}; o próximo que você gravar vai para a pasta principal)')
    print('\n'.join(p['linhas']))
    return 0


def jogos_cmd(a) -> int:
    """`jogos [chave] [--portao]`: estágio, marco, produtor e barra de progresso de cada jogo; com `--portao`, os
    itens do próximo portão de cada um (estagios.md), cada um "não avaliado" até a rotina metas responder."""
    sys.path.insert(0, RAIZ)
    import jogos
    from motor import Org
    try:
        org = Org(ORGANOGRAMA, DADOS)
        linhas = jogos.visao(HOME_EMPRESA, DADOS, org.rastreador, org.funcionarios, jogos.anotadas_gravadas(DADOS))
    except ValueError as exc:
        print(f'config inválida: {exc}', file=sys.stderr)
        return 2
    if a.chave:
        linhas = [j for j in linhas if j['chave'] == a.chave.upper()]
        if not linhas:
            print(f'jogo {a.chave.upper()!r} não está em estudio.toml', file=sys.stderr)
            return 2
    if getattr(a, 'portao', False):
        try:
            lista = jogos.carregar_portoes(HOME_EMPRESA, jogos.carregar(HOME_EMPRESA)['estagios'])
        except ValueError as exc:
            print(f'estagios.md sem os portões completos: {exc}', file=sys.stderr)
            return 2
        for j in linhas:
            j['portao'] = jogos.portao_seguinte(j.get('estagio'), lista)
        print(json.dumps(linhas, ensure_ascii=False, indent=1) if a.json else jogos.texto_dos_portoes(linhas, org.empresa.get('ceo') or 'CEO'))
        return 0
    print(json.dumps(linhas, ensure_ascii=False, indent=1) if a.json else jogos.texto(linhas))
    return 0


def montar_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description='Empresa virtual')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('servir')
    p.add_argument('--porta', type=int, default=PORTA)
    p = sub.add_parser('status')
    p.add_argument('--json', action='store_true')
    p.add_argument('--porta', type=int, default=PORTA)
    p = sub.add_parser('card')
    p.add_argument('chave')
    for k in ('status', 'proximo', 'bloqueio', 'aguardando', 'titulo', 'nota', 'etapa', 'prioridade'):
        p.add_argument(f'--{k}')
    p.add_argument('--dono', metavar='ninguem', help='ninguem: tira o dono gravado de quem não trabalhou no card')
    p = sub.add_parser('nova')
    p.add_argument('titulo')
    p.add_argument('--setor')
    p.add_argument('--proximo')
    p = sub.add_parser('arquivar')
    p.add_argument('chave')
    p = sub.add_parser('jira')
    p.add_argument('--arquivo')
    p.add_argument('--reconciliar', action='store_true')
    p = sub.add_parser('trello', help='sincroniza os cards de UM board do Trello (a chave do card é PREFIXO-número do card)')
    p.add_argument('--chave', required=True, help='prefixo do board, uma das [rastreador].chaves')
    p.add_argument('--arquivo', help='JSON com os cards do board (padrão: stdin); formatos em jogos.py')
    p.add_argument('--reconciliar', action='store_true', help='tira do quadro os cards desse prefixo que não vieram')
    p.add_argument('--atividade', help='a atividade do board que o --checar devolveu: grava-se em dados/trello-sync.json, e o '
                                        'card anotado no painel depois dela fica como foi anotado')
    p.add_argument('--checar', metavar='ARQUIVO',
                   help='só confere: a resposta de trelloReadBoard get. Sai 0 quando o board não mudou (pule-o) e 1 '
                        'quando é para ler o board, inclusive quando não dá para saber. Não grava cards')
    p = sub.add_parser('jogos', help='visão macro por jogo: estágio, marco, barra de progresso (estudio.toml + boards)')
    p.add_argument('chave', nargs='?', default='', help='só um jogo, pela chave')
    p.add_argument('--json', action='store_true')
    p.add_argument('--portao', action='store_true', help='os itens do próximo portão de cada jogo (estagios.md)')
    p = sub.add_parser('nota')
    p.add_argument('texto')
    p.add_argument('--card')
    p.add_argument('--func')
    p = sub.add_parser('gerente', help='marca a sessão do Gerente (recebe despachos e respostas do painel pela fila)')
    p.add_argument('--sid', required=True, help='session_id do /empresa operar (o hook já marca sozinho)')
    p = sub.add_parser('turno', help='registra abertura, ronda ou fechamento do expediente')
    p.add_argument('tipo', choices=['abertura', 'ronda', 'fechamento'])
    p.add_argument('--resumo', default='')
    p = sub.add_parser('revisao-time', help='setor Revisão do Time: PRs de OUTRAS pessoas (nunca os do usuário)')
    p.add_argument('acao', choices=['fila', 'rerevisao', 'inicio', 'fim'])
    p.add_argument('--rerevisao', action='store_true', help='inicio/fim: re-revisão de PR em que o usuário pediu mudanças')
    p.add_argument('--json', action='store_true', help='rerevisao: saída em JSON')
    p.add_argument('--arquivo', help='fila: resposta do MCP do Jira (cards de colegas em Code Review)')
    p.add_argument('--pr', help='inicio/fim: URL do PR')
    p.add_argument('--card')
    p.add_argument('--veredito', choices=['aprovado', 'mudancas', 'comentario'])
    p = sub.add_parser('impedimentos', help='PMO: bloqueios e esperas, idade e quando cobrar o usuário de novo')
    p.add_argument('acao', nargs='?', choices=['listar', 'lembrado'], default='listar')
    p.add_argument('chaves', nargs='*', help='lembrado: chaves CARD:tipo cobradas agora')
    p.add_argument('--json', action='store_true')
    p.add_argument('--porta', type=int, default=PORTA)
    p = sub.add_parser('reinicio', help='o último reinício do painel; com --pid, registra um (o `bin/estudio painel start` chama)')
    p.add_argument('--pid', type=int)
    p.add_argument('--commit', default='', help='o commit de onde o painel subiu')
    p.add_argument('--hora', type=float, help='quando o processo foi lançado, em segundos desde 1970 (sem ela, agora)')
    p.add_argument('--dono', default='', help='quem reiniciou: a chave do card')
    p = sub.add_parser('delegacao', help='Gerente: modelo (id do harness) e esforço do subagente de cada rotina (o do dono)')
    p.add_argument('rotina', nargs='?', default='')
    p = sub.add_parser('mensageira', help='Gerente: DM do CEO no Slack ([mensageira] ativa): canal, dono e estado; --prompt dá o texto do job')
    p.add_argument('--json', action='store_true')
    p.add_argument('--prompt', action='store_true', help='texto do job mensageira (texto, não slash command)')
    p.add_argument('--visto', nargs='+', help='ts das mensagens lidas')
    p.add_argument('--enviado', nargs='+', help='ts das mensagens que o Gerente postou (prefixo)')
    p.add_argument('--o-que', dest='o_que', help='--enviado: do que se tratava (ex. "confirmação", "precisa de você")')
    p.add_argument('--pergunta', help='pergunta ao usuário postada no DM (com --ts)')
    p.add_argument('--ts', help='ts da pergunta')
    p.add_argument('--respondida', nargs='+', help='ts das perguntas que o usuário respondeu')
    p = sub.add_parser('trava', help='Gerente: um subagente por vez em navegador, ambiente-<nome> ou deploy-<repo>')
    p.add_argument('acao', choices=['pegar', 'soltar', 'ver'])
    p.add_argument('recurso', nargs='?', default='')
    p.add_argument('--dono', default='')
    p.add_argument('--ttl', type=float, default=1800, help='segundos até vencer sozinha (padrão 30 min)')
    p = sub.add_parser('xp', help='Liga: avaliar o dia, ajuste do coordenador, funcionário da semana, bônus, ranking')
    p.add_argument('acao', choices=['avaliar', 'ajustar', 'semana', 'ranking', 'desclassificar', 'bonus', 'grau', 'entrega', 'falha'])
    p.add_argument('funcionario', nargs='?', help='a pessoa; em `grau`, o card')
    p.add_argument('delta', nargs='?', help='ajuste do coordenador, ex. +10 ou -5 (até ±25%% da base, mínimo 15); em `grau`: '
                                            'simples, medio ou dificil')
    p.add_argument('--card', help='entrega: o card que entrou na main; falha: o card de correção que ela abriu')
    p.add_argument('--rotina', help='falha: a rotina sem card que saiu com erro, foi recusada ou leu só uma parte')
    p.add_argument('--resultado', help='entrega: limpa | contada (falha contada por quem fez) | casa (voltou por falha da casa: não '
                                       'desconta nem pesa) | devolvida | defeito (achado por outro depois da main) | pulado (portão '
                                       'pulado ou resultado inflado)')
    p.add_argument('--prova', help='entrega e falha: o que mostra o resultado (commit, teste, comentário do card)')
    p.add_argument('--conserta', help='entrega: o card da própria pessoa que este conserta (não paga de novo), ou `nao`')
    p.add_argument('--consertado-em', dest='consertado_em', help='entrega com falha (contada, defeito, pulado): o card da própria pessoa que já '
                                                                 'a tinha consertado (devolve o que pagou), ou `nao`; na falha contada, o '
                                                                 'próprio card, quando o conserto entrou nele')
    p.add_argument('--achado-em', dest='achado_em', help='entrega com defeito ou portão pulado: quando outra pessoa o achou, "AAAA-MM-DD '
                                                         'HH:MM". Obrigatório quando ele é o primeiro registro do card')
    p.add_argument('--nota', help='justificativa curta do ajuste (obrigatória)')
    p.add_argument('--dia', help='AAAA-MM-DD (padrão: hoje)')
    p.add_argument('--origem', default='fechamento', help='fechamento | retroativo | teste')
    p.add_argument('--motivo', help='texto do destaque do funcionário da semana; em `grau`, por que é esse')
    p.add_argument('--forcar', action='store_true', help='semana: eleger (e entregar o bônus) mesmo fora da sexta')
    p.add_argument('--por', help='desclassificar: quem registra (padrão: o avaliador do funcionário); grau: o coordenador; '
                                 'entrega: quem conferiu, nunca quem fez; falha: quem a viu')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('rh', help='RH: a situação de cada um, a revisão do grau, orientação, avaliação, aviso, saída e contratação')
    p.add_argument('acao', choices=['ver', 'grau', 'orientar', 'avaliar', 'avisar', 'sair', 'contratar', 'desfazer'])
    p.add_argument('alvo', nargs='?', help='a pessoa; em `grau`, o card; em `contratar`, quem deixou a vaga; em `desfazer`, o registro')
    p.add_argument('valor', nargs='?', help='grau: simples, medio ou dificil; avaliar: boa ou ruim')
    p.add_argument('--por', help='quem decide ou registra')
    p.add_argument('--motivo', help='o porquê, em uma frase')
    p.add_argument('--de', help='grau: quem fez só uma peça do card; o grau é o da peça, nunca acima do grau do card')
    p.add_argument('--conferiu', help='avisar e sair: quem conferiu as provas, de fora do setor da pessoa e do RH, que não a acusou de '
                                      'nada (nem deu avaliação ruim, nem registrou falha)')
    p.add_argument('--bem', help='orientar e avaliar: o que foi bem')
    p.add_argument('--melhorar', help='orientar e avaliar: o que melhorar')
    p.add_argument('--interino', help='sair: quem coordena o setor até a vaga ter dono (só quando sai quem coordena)')
    p.add_argument('--id', help='contratar: o id novo, em minúsculas (é o nome do arquivo da figura)')
    p.add_argument('--nome', help='contratar: o nome novo, que ninguém usou')
    p.add_argument('--orientacao', help='contratar: o que derrubou quem saiu e como evitar')
    p = sub.add_parser('orientacao', help='o que a pessoa lê antes de começar: como está, o que foi bem, o que melhorar e o que rende')
    p.add_argument('pessoa')
    p = sub.add_parser('relatorio')
    p.add_argument('--dia', help='AAAA-MM-DD (padrão: hoje)')
    p.add_argument('--json', action='store_true')
    p.add_argument('--porta', type=int, default=PORTA)
    p = sub.add_parser('importar')
    p.add_argument('--dias', type=int, default=1)
    p = sub.add_parser('retomada', help='ponto de retomada de um card: onde o trabalho parou, em até 25 linhas')
    p.add_argument('chave', nargs='?', default='', help='o card (ex.: PROJ-1); sem ela, lista os pontos gravados')
    p.add_argument('solto', nargs='*', metavar='texto', help='o mesmo que --texto, numa frase entre aspas')
    p.add_argument('--texto', help='o ponto de retomada (ou mande pela entrada padrão); sempre sobrescreve')
    p.add_argument('--limpar', action='store_true', help='apaga o ponto de retomada desse card')
    p = sub.add_parser('demo')
    p.add_argument('--porta', type=int, default=8766)
    p.add_argument('--velocidade', type=float, default=1.0)
    return ap


def subcomandos() -> list[str]:
    """Os subcomandos que este CLI aceita (para quem confere a documentação sem rodar nada)."""
    for acao in montar_parser()._actions:
        if isinstance(acao, argparse._SubParsersAction):
            return sorted(acao.choices)
    return []


def main():
    a = montar_parser().parse_args()

    if a.cmd == 'servir':
        sys.path.insert(0, RAIZ)
        from servidor import servir
        servir(a.porta, casa.dados_proprios(HOME_EMPRESA), ORGANOGRAMA)      # o painel de um worktree é de teste: os dados dele
    elif a.cmd == 'status':
        try:
            e = obter_estado(a.porta)
        except PainelSemResposta as exc:
            sys.exit(str(exc))
        e['ultimo_reinicio'] = ultimo_reinicio()
        print(json.dumps(e, ensure_ascii=False, indent=1) if a.json else '', end='')
        if not a.json:
            imprimir_status(e)
    elif a.cmd == 'card':
        chave = chave_cli(a.chave)
        if a.etapa is not None:
            a.etapa = etapa_cli(a.etapa)
        if a.dono is not None:
            a.dono = dono_cli(a.dono)
        campos = {k: getattr(a, k) for k in ('status', 'proximo', 'bloqueio', 'aguardando', 'titulo', 'nota', 'etapa', 'prioridade', 'dono')}
        print(json.dumps(cmd_evento('card', card=chave, sid=sessao_do_harness(), **campos), ensure_ascii=False))
    elif a.cmd == 'nova':
        os.makedirs(DADOS, mode=0o700, exist_ok=True)
        contador = os.path.join(DADOS, 'interno.txt')
        fd = os.open(contador, os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(fd, 'r+', encoding='utf-8') as fh:
            sistema.trancar(fh)
            n = int(fh.read().strip() or 0) + 1
            fh.seek(0)
            fh.truncate()
            fh.write(str(n))
        chave = f'INT-{n}'
        cmd_evento('card', card=chave, titulo=a.titulo, status='To Do', proximo=a.proximo, setor=a.setor,
                   nota='tarefa interna criada')
        print(chave)
    elif a.cmd == 'turno':
        print(json.dumps(cmd_evento('turno', tipo=a.tipo, resumo=a.resumo), ensure_ascii=False))
    elif a.cmd == 'delegacao':
        sys.exit(delegacao(a))
    elif a.cmd == 'trava':
        sys.exit(trava(a))
    elif a.cmd == 'mensageira':
        sys.exit(mensageira(a))
    elif a.cmd == 'impedimentos':
        sys.exit(impedimentos(a))
    elif a.cmd == 'revisao-time':
        sys.exit(revisao_time(a))
    elif a.cmd == 'xp':
        if a.acao == 'ajustar' and (not a.funcionario or a.delta is None):
            print('uso: xp ajustar <funcionario> <+n|-n> --nota "…"', file=sys.stderr)
            sys.exit(2)
        if a.acao == 'desclassificar' and not a.funcionario:
            print('uso: xp desclassificar <funcionario> --nota "…" [--dia AAAA-MM-DD] [--por <coordenador>]', file=sys.stderr)
            sys.exit(2)
        sys.exit(xp(a))
    elif a.cmd == 'rh':
        sys.exit(rh_cmd(a))
    elif a.cmd == 'orientacao':
        sys.exit(orientacao_cmd(a))
    elif a.cmd == 'relatorio':
        q = f'?dia={a.dia}' if a.dia else ''
        try:
            print(_ler_do_painel(f'/api/relatorio{"" if a.json else ".md"}{q}', a.porta, 10).decode(), end='')
        except OSError:
            sys.path.insert(0, RAIZ)
            from motor import relatorio_md
            caminho = os.path.join(DADOS, f'relatorio-{a.dia or datetime.now().strftime("%Y-%m-%d")}.json')
            if not os.path.exists(caminho):
                sys.exit('servidor fora do ar e sem relatório salvo para esse dia')
            r = json.load(open(caminho, encoding='utf-8'))
            print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else relatorio_md(r), end='')
    elif a.cmd == 'arquivar':
        cmd_evento('arquivar', card=a.chave.upper())
    elif a.cmd == 'jira':
        issues = cards_recebidos(a.arquivo)
        cmd_evento('jira', issues=issues, reconciliar=a.reconciliar or None)
        print(f'{len(issues)} cards enviados ao quadro')
    elif a.cmd == 'trello':
        sys.exit(trello(a))
    elif a.cmd == 'jogos':
        sys.exit(jogos_cmd(a))
    elif a.cmd == 'reinicio':
        sys.exit(reinicio_cmd(a))
    elif a.cmd == 'retomada':
        sys.exit(retomada_cmd(a))
    elif a.cmd == 'gerente':
        cmd_evento('gerente', sid=a.sid)
        print(f'Gerente: {a.sid}')
    elif a.cmd == 'nota':
        cmd_evento('nota', texto=a.texto, card=a.card, func=a.func)
    elif a.cmd == 'importar':
        importar(a.dias)
    elif a.cmd == 'demo':
        demo(a.porta, a.velocidade)


if __name__ == '__main__':
    import config
    try:
        main()
    except config.Invalida as exc:             # um erro de digitação no estudio.toml sai com o motivo, sem o rastro do Python
        print(f'config inválida: {exc}', file=sys.stderr)
        sys.exit(2)

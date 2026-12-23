"""O worker que cai no meio do card: solta as travas dele e deixa escrito onde ele parou.

O subagente que um erro da API derruba (o limite de uso, um 5xx) não dispara SubagentStop: dispara StopFailure, com o
`agent_id` e o erro (medido em 2026-12-21, Claude Code 2.1.353, nos 7 que caíram às 13:27 e num cliente isolado contra um
servidor falso). O gancho hooks/worker-caiu.py chama `processar`, que:

- solta as travas do caído. São dele a que a transcrição dele mostra ("ok: X com Y até HH:MM", com a hora que ela ainda
  tem) e, das tomadas nesta sessão, as de um dono que é dele: a chave que a descrição declara ou o dono de uma das
  mostradas. Fica de pé a que outro agente vivo da sessão declara ou mostra (o crítico que cai não solta a trava do
  worker que o abriu) e a `suite` cujo processo ainda roda, que ele mesmo solta no fim;
- põe o bloco ">> CAIU" no topo do ponto de retomada de cada card dele, sem apagar a nota que ele tinha gravado.

Vivo é o agente sem `"finished": true` no `agent-<id>.meta.json`: o Claude Code o grava quando o agente termina ou cai e
o tira quando ele volta por SendMessage. Só a biblioteca padrão.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime

import empresa
import jogos
import retomada
import sistema
import suite
from motor import Org, motivo_da_queda

PARADO_MAX = 3 * 3600       # s sem uma linha nova na transcrição: morreu junto com a sessão que o abriu
CAUDA = 256 * 1024
RX_META = re.compile(r'agent-([A-Za-z0-9_-]{1,80})\.meta\.json')
RX_PEGOU = re.compile(r'\bok: (\S+) com (\S+) até (\d{2}:\d{2})')


# ---------------------------------------------------------------- os agentes da sessão, pelo disco
def agentes(pasta: str) -> dict[str, dict]:
    """{id: agente} de uma pasta `<sessão>/subagents`."""
    out = {}
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return out
    for n in nomes:
        m = RX_META.fullmatch(n)
        if not m:
            continue
        arquivo = os.path.join(pasta, f'agent-{m.group(1)}.jsonl')
        try:
            with open(os.path.join(pasta, n), encoding='utf-8') as fh:
                d = json.load(fh)
            mexeu = os.path.getmtime(arquivo if os.path.exists(arquivo) else os.path.join(pasta, n))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            out[m.group(1)] = {'id': m.group(1), 'desc': str(d.get('description') or ''), 'arquivo': arquivo,
                               'pai': d.get('parentAgentId') or '', 'espera': d.get('requestShape') == 'foreground',
                               'terminou': d.get('finished') is True, 'mexeu': mexeu}
    return out


def caiu_em_erro(arquivo: str) -> bool:
    """A última fala da transcrição é o erro da API? (quem caiu agora ainda pode estar sem o `finished`)"""
    try:
        with open(arquivo, 'rb') as fh:
            fh.seek(max(0, os.path.getsize(arquivo) - CAUDA))
            linhas = fh.read().splitlines()
    except OSError:
        return False
    for linha in reversed(linhas):
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get('type') in ('assistant', 'user'):
            return bool(d.get('isApiErrorMessage'))
    return False


def vivos(todos: dict[str, dict], caido: str, agora: float) -> list[dict]:
    """Os outros agentes da sessão que seguem trabalhando. O filho que o caído esperava (em primeiro plano) morreu com
    ele; o que ele abriu em segundo plano segue."""
    def esperado_pelo_caido(a: dict | None) -> bool:
        vistos = set()
        while a and a['espera'] and a['pai'] and a['id'] not in vistos:
            if a['pai'] == caido:
                return True
            vistos.add(a['id'])
            a = todos.get(a['pai'])
        return False
    return [a for a in todos.values() if a['id'] != caido and not a['terminou'] and agora - a['mexeu'] <= PARADO_MAX
            and not esperado_pelo_caido(a) and not caiu_em_erro(a['arquivo'])]


# ---------------------------------------------------------------- o que a transcrição do caído diz
def _textos(conteudo) -> list[str]:
    if isinstance(conteudo, str):
        return [conteudo]
    return [str(b.get('text') or '') for b in conteudo or [] if isinstance(b, dict)] if isinstance(conteudo, list) else []


def ler_transcricao(arquivo: str) -> tuple[dict[tuple[str, str], str], list[tuple[str, dict]]]:
    """(travas que ele pegou: {(recurso, dono): 'HH:MM'} da última vez, as 3 últimas ferramentas que chamou)."""
    pegou, usos = {}, []
    try:
        fh = open(arquivo, encoding='utf-8', errors='replace')
    except OSError:
        return pegou, usos
    with fh:
        for linha in fh:
            if '"tool_use"' not in linha and 'ok: ' not in linha:
                continue
            try:
                conteudo = (json.loads(linha).get('message') or {}).get('content')
            except (ValueError, AttributeError):
                continue
            for b in conteudo if isinstance(conteudo, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'tool_use':
                    usos = (usos + [(str(b.get('name') or ''), b.get('input') or {})])[-3:]
                elif b.get('type') == 'tool_result':
                    for texto in _textos(b.get('content')):
                        for recurso, dono, hora in RX_PEGOU.findall(texto):
                            pegou[(recurso, dono)] = hora
    return pegou, usos


# ---------------------------------------------------------------- travas
def do_caido(travas: dict, chave: str | None, pegou: dict, sid: str) -> list[str]:
    """Os recursos que o caído tinha. A trava tomada em outra sessão nunca é dele; a sem sessão (de antes do),
    só com a prova da transcrição."""
    dela = {r: t for r, t in travas.items() if not t.get('sid') or t['sid'] == sid}
    mostradas = {r for r, t in dela.items()
                 if pegou.get((r, t['dono'])) == datetime.fromtimestamp(t['ate']).strftime('%H:%M')}
    donos = {dela[r]['dono'] for r in mostradas} | ({chave} if chave else set())
    return [r for r, t in dela.items() if r in mostradas or (t.get('sid') and t['dono'] in donos)]


def cita(a: dict, chave: str) -> bool:
    return bool(re.search(rf'(?<![A-Za-z0-9-]){re.escape(chave)}(?![A-Za-z0-9-])', a['desc'], re.I))


def com_outro(outros: list[dict], recurso: str, dono: str) -> dict | None:
    """O agente vivo que cita o dono na descrição ou que mostra, na transcrição, que pegou esta trava. Na dúvida ela
    fica: trava presa vence sozinha, trava solta de quem está vivo põe dois workers na mesma coisa."""
    marca = f'ok: {recurso} com {dono} at'.encode()
    for a in outros:
        if cita(a, dono):
            return a
        try:
            with open(a['arquivo'], 'rb') as fh:
                if any(marca in linha for linha in fh):
                    return a
        except OSError:
            continue
    return None


def suite_rodando(dono: str) -> bool:
    """O processo da suíte deste dono segue vivo? Sem resposta do sistema, sim: a trava dela vence sozinha em 10 min."""
    linhas = sistema.comandos()
    rx = re.compile(rf'suite\.py\b.*--dono[ =]{re.escape(dono)}(?!\S)', re.I)
    return linhas is None or any(rx.search(linha) for linha in linhas)


def soltar_as_do_caido(arquivo: str, chave: str | None, pegou: dict, outros: list[dict], sid: str
                       ) -> tuple[list[str], list[str]]:
    """(soltas, mantidas). Decide sem segurar o arquivo e só solta a que continua igual: quem renovou a trava no meio
    tempo fica com ela."""
    try:
        with open(arquivo, encoding='utf-8') as fh:
            antes = {k: v for k, v in json.load(fh).items() if isinstance(v, dict) and v.get('ate', 0) > time.time()}
    except (OSError, ValueError):
        return [], []
    dele = do_caido(antes, chave, pegou, sid)
    mantidas = [r for r in dele if com_outro(outros, r, antes[r]['dono'])
                or (r == suite.RECURSO and suite_rodando(antes[r]['dono']))]
    soltas = []
    if len(mantidas) < len(dele):
        with suite.travas_abertas(arquivo) as (travas, _):
            for r in dele:
                if r not in mantidas and travas.get(r) == antes[r] and empresa.soltar_trava(travas, r, antes[r]['dono']):
                    soltas.append(r)
    return soltas, mantidas


# ---------------------------------------------------------------- o ponto de retomada
def _git(pasta: str, *args: str) -> str:
    try:
        r = subprocess.run(['git', '-C', pasta, *args], capture_output=True, text=True, timeout=6, stdin=subprocess.DEVNULL, encoding='utf-8')
        return r.stdout if r.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def onde_estava(home: str, chaves: list[str]) -> str:
    """A pasta de trabalho cuja branch começa pela chave do card, com o que ficou sem commit ('' se não há)."""
    for chave in chaves:
        repos = [os.path.dirname(home)]
        try:
            repos = [j['repo'] for j in jogos.carregar(home)['jogos'] if j.get('repo') and chave.startswith(j['chave'] + '-')] or repos
        except (OSError, ValueError):
            pass
        pasta = ''
        for linha in _git(repos[0], 'worktree', 'list', '--porcelain').splitlines():
            if linha.startswith('worktree '):
                pasta = linha[len('worktree '):]
            elif re.fullmatch(rf'branch refs/heads/(?:.*/)?{re.escape(chave)}(?:-.*)?', linha, re.I):
                sujos = len(_git(pasta, 'status', '--porcelain').splitlines())
                ultimo = _git(pasta, 'log', '-1', '--format=%h %s').strip()[:90]
                return (f'Pasta {pasta}, branch {linha[len("branch refs/heads/"):]}: {sujos} arquivo(s) sem commit; '
                        f'último commit {ultimo or "não lido"}')
    return ''


def bloco(caido: dict, motivo: str, erro: str, soltas: list[str], mantidas: list[str], fazia: str, onde: str,
          agora: float) -> list[str]:
    linhas = [f'CAIU {datetime.fromtimestamp(agora):%Y-%m-%d %H:%M:%S} · {motivo} · {caido["desc"][:120] or "subagente"}',
              f'Erro: {erro or "não dito"}',
              onde or 'Pasta e branch: nenhuma pasta de trabalho com a chave do card na branch.',
              'Travas soltas: ' + (', '.join(soltas) + ' (pegue de novo antes de seguir)' if soltas else 'nenhuma')
              + (f'; mantidas, em uso por quem segue vivo: {", ".join(mantidas)}' if mantidas else '')]
    if fazia:
        linhas.append(f'Últimas ações: {fazia}')
    linhas.append(f'Retomar: a sessão que o abriu manda SendMessage ao agente {caido["id"]}, que volta com o contexto. '
                  'Sem ela, worker novo a partir daqui.')
    return linhas


def processar(h: dict, dados: str, home: str, config: str, agora: float | None = None) -> dict | None:
    """O evento StopFailure de um subagente. None quando não é de um; senão, o que foi feito."""
    aid, sid = str(h.get('agent_id') or ''), str(h.get('session_id') or '')
    if h.get('hook_event_name') != 'StopFailure' or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', aid):
        return None
    agora = time.time() if agora is None else agora
    pasta = os.path.join(os.path.splitext(str(h.get('transcript_path') or ''))[0], 'subagents')
    todos = agentes(pasta)
    caido = todos.get(aid) or {'id': aid, 'desc': '', 'arquivo': os.path.join(pasta, f'agent-{aid}.jsonl')}
    org = Org(config, dados)
    chave = org.chave_declarada(caido['desc'])
    pegou, usos = ler_transcricao(caido['arquivo'])
    outros = vivos(todos, aid, agora)
    travas = os.path.join(dados, 'travas.json')
    soltas, mantidas = soltar_as_do_caido(travas, chave, pegou, outros, sid)
    # os cards dele: o que a descrição declara e os das travas card-<CHAVE> que ele tinha; o que segue com outro, não
    cards = [chave] if chave else []
    cards += [k for k in (r[len('card-'):].upper() for r in soltas if r.startswith('card-'))
              if k not in cards and org.eh_card(k)]
    cards = [k for k in cards if f'card-{k}' not in mantidas and not any(cita(a, k) for a in outros)]
    if cards:
        reg = empresa.hook_mod()
        erro = reg.mascarar(h.get('last_assistant_message') or h.get('error_details'), 200)
        fazia = '; '.join(reg.resumo_ferramenta(nome, inp)[0][:90] for nome, inp in reversed(usos))
        for onde in ('', onde_estava(home, cards)):      # o git pode demorar: a nota já está gravada quando ele responde
            linhas = bloco(caido, motivo_da_queda(h.get('error')), erro, soltas, mantidas, fazia, onde, agora)
            for k in cards:
                retomada.anotar_queda(dados, k, linhas, agora)
    return {'chave': chave, 'cards': cards, 'soltas': soltas, 'mantidas': mantidas}

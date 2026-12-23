"""Ponto de retomada de um card: onde o trabalho parou, em até 25 linhas, para a sessão que volta ao card depois de
compactar o contexto (ou uma sessão nova) não ter de reler tudo.

Um arquivo por card em <dados>/retomada/<CHAVE>.md: a primeira linha é o carimbo (card, data e hora), o resto é o
texto. Gravar sempre sobrescreve. `empresa.py retomada` grava, mostra, lista e limpa; o gancho de SessionStart
(hooks/retomada-inicio.py) devolve o ponto do card da sessão, ou a lista dos mais recentes. Só a biblioteca padrão.

A pasta é uma por máquina, a mesma das travas, de qualquer worktree (`casa.pasta_de_dados`). Um `bin/estudio`
de antes disso grava na pasta do próprio worktree: esses pontos presos aparecem na leitura, com a pasta em que estão, e
vale o mais novo de cada card. Aqui ninguém escreve nem apaga num worktree: quem grava de novo grava na principal, e o
preso some com o worktree.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime

import casa
import sistema

MAX_LINHAS = 25          # acima disso o ponto vira um diário: a gravação é recusada, nunca cortada
TETO_GANCHO = 2000       # caracteres que o gancho põe no contexto da sessão
LISTA_GANCHO = 5         # pontos que o gancho lista quando não sabe o card da sessão
PRAZO_PAINEL = 2.5       # s que o gancho espera o painel; ele tem 5 s ao todo e, sob carga, até 2,3 vão no arranque
RX_CHAVE = re.compile(r'[A-Z][A-Z0-9]*-\d+')
RX_CARIMBO = re.compile(r'gravado em (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})')
MARCA_QUEDA = '>> '      # as linhas que o gancho do worker que caiu põe no topo do ponto
RX_QUEDA = re.compile(r'>> CAIU (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})')
COPIA_APOS = 60          # s entre o carimbo e o arquivo nascer na pasta: acima disso o ponto do worktree é cópia, não gravação


def pasta(dados: str) -> str:
    return os.path.join(dados, 'retomada')


def caminho(dados: str, chave: str) -> str:
    """O arquivo do card. A chave tem de ser PREFIXO-número: nada de barra, ponto ou espaço chega ao disco."""
    chave = str(chave or '').strip().upper()
    if not RX_CHAVE.fullmatch(chave):
        raise ValueError(f'chave de card inválida: {chave!r}')
    return os.path.join(pasta(dados), f'{chave}.md')


def linhas_de(texto: str) -> list[str]:
    """O texto como linhas, sem as linhas em branco do começo e do fim."""
    linhas = [l.rstrip() for l in str(texto or '').replace('\r\n', '\n').replace('\r', '\n').split('\n')]
    while linhas and not linhas[0].strip():
        linhas.pop(0)
    while linhas and not linhas[-1].strip():
        linhas.pop()
    return linhas


def gravar(dados: str, chave: str, texto: str, agora: float | None = None) -> str:
    """Grava (sobrescreve) o ponto de retomada do card e devolve o caminho. ValueError, sem gravar nada, para chave
    inválida, texto vazio ou texto com mais de MAX_LINHAS linhas."""
    destino = caminho(dados, chave)
    linhas = linhas_de(texto)
    if not linhas:
        raise ValueError('o ponto de retomada está vazio')
    if len(linhas) > MAX_LINHAS:
        raise ValueError(f'o ponto de retomada tem {len(linhas)} linhas; o máximo é {MAX_LINHAS}. Resuma: o que está '
                         f'feito, o que falta e onde estão as coisas')
    _escrever(dados, destino, linhas, agora if agora is not None else time.time())
    return destino


def anotar_queda(dados: str, chave: str, bloco: list[str], agora: float) -> str:
    """Põe no topo do ponto do card as linhas de quem caiu, no lugar das de uma queda anterior. A nota do worker fica
    inteira embaixo, com a hora dela; o próximo `gravar` leva o bloco embora."""
    destino = caminho(dados, chave)
    p = ler(dados, chave)
    nota = [l for l in p['linhas'] if not l.startswith(MARCA_QUEDA)] if p else []
    if nota:
        fim = (f'A nota abaixo é de {datetime.fromtimestamp(p["ts"]):%Y-%m-%d %H:%M}, '
               f'{max(0, int(agora - p["ts"])) // 60} min antes da queda: veja no git o que veio depois.')
    else:
        fim = 'Não havia nota gravada: parta do card, do git e destas linhas.'
    linhas = [MARCA_QUEDA + ' '.join(l.split()) for l in [*bloco, fim]]
    _escrever(dados, destino, linhas + nota, p['ts'] if nota else agora)
    return destino


def _escrever(dados: str, destino: str, linhas: list[str], ts: float):
    chave = os.path.basename(destino)[:-3]
    quando = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
    os.makedirs(dados, mode=0o700, exist_ok=True)
    os.makedirs(pasta(dados), mode=0o700, exist_ok=True)
    tmp = destino + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write(f'Ponto de retomada de {chave} · gravado em {quando}\n' + '\n'.join(linhas) + '\n')
    sistema.trocar(tmp, destino)


def _ler_em(dados: str, chave: str) -> tuple[dict, float] | None:
    """O ponto desta pasta e a hora em que o arquivo nasceu nela (a cópia não a preserva); None sem arquivo."""
    arq = caminho(dados, chave)
    try:
        with open(arq, encoding='utf-8', errors='replace') as fh:
            bruto = fh.read()
        st = os.stat(arq)
        ts, gravado = st.st_mtime, st.st_ctime
    except OSError:
        return None
    carimbo, _, corpo = bruto.partition('\n')
    m = RX_CARIMBO.search(carimbo)
    if m:
        try:
            ts = datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S').timestamp()
        except ValueError:
            pass
    else:                       # arquivo escrito à mão, sem carimbo: tudo é texto
        carimbo, corpo = '', bruto
    linhas = linhas_de(corpo)
    q = RX_QUEDA.match(linhas[0]) if linhas else None
    return {'chave': os.path.basename(arq)[:-3], 'ts': ts, 'carimbo': carimbo.strip(), 'linhas': linhas,
            'queda': datetime.strptime(q.group(1), '%Y-%m-%d %H:%M:%S').timestamp() if q else None, 'preso': ''}, gravado


def _hora(p: dict) -> float:
    return p['queda'] or p['ts']


def _chaves_em(dados: str) -> list[str]:
    try:
        nomes = os.listdir(pasta(dados))
    except OSError:
        return []
    return [n[:-3] for n in nomes if n.endswith('.md') and RX_CHAVE.fullmatch(n[:-3])]


def presos(dados: str, chave: str = '') -> list[dict]:
    """Os pontos (os do card, com `chave`) que ficaram na pasta de um worktree vivo, com `preso` dizendo qual. A pasta de
    dados copiada da principal para um painel de teste traz os pontos de todos, e os já limpos voltariam: na cópia, o
    arquivo nasceu na pasta bem depois do carimbo."""
    out = []
    for d in casa.dados_dos_worktrees(dados):
        for k in ([chave] if chave else _chaves_em(d)):
            lido = _ler_em(d, k)
            if lido and lido[1] - _hora(lido[0]) <= COPIA_APOS:
                out.append({**lido[0], 'preso': os.path.dirname(os.path.dirname(d))})
    return out


def ler(dados: str, chave: str) -> dict | None:
    """{chave, ts, carimbo, linhas, queda, preso} do ponto mais novo do card; None sem nenhum. `ts` vem do carimbo (ou da
    data do arquivo); `queda` é a hora em que o worker do card caiu, ou None; `preso` é o worktree em que ele ficou, ou ''
    para o da própria pasta."""
    lido = _ler_em(dados, chave)
    return max(([lido[0]] if lido else []) + presos(dados, chave), key=_hora, default=None)


def listar(dados: str) -> list[dict]:
    """O ponto mais novo de cada card, do mais recente para o mais antigo."""
    novos: dict[str, dict] = {}
    lidos = [_ler_em(dados, k) for k in _chaves_em(dados)]
    for p in [x[0] for x in lidos if x] + presos(dados):
        if p['chave'] not in novos or _hora(p) > _hora(novos[p['chave']]):
            novos[p['chave']] = p
    return sorted(novos.values(), key=lambda p: (-_hora(p), p['chave']))


def limpar(dados: str, chave: str) -> bool:
    """Apaga só o arquivo daquele card nesta pasta, pelo caminho exato (o preso num worktree fica). False se não havia."""
    try:
        os.remove(caminho(dados, chave))
        return True
    except FileNotFoundError:
        return False


def idade(seg: float) -> str:
    seg = max(0, int(seg))
    if seg < 60:
        return 'agora há pouco'
    if seg < 3600:
        return f'há {seg // 60} min'
    if seg < 48 * 3600:
        return f'há {seg // 3600} h'
    return f'há {seg // 86400} dias'


def linha_da_lista(p: dict, agora: float) -> str:
    primeira = p['linhas'][0] if p['linhas'] else '(vazio)'
    onde = f'no worktree {os.path.basename(p["preso"])} · ' if p.get('preso') else ''
    return f'{p["chave"]} · {idade(agora - (p.get("queda") or p["ts"]))} · {onde}{primeira[:160]}'


# ---------------------------------------------------------------- gancho de SessionStart
def card_da_sessao(sid: str, porta, prazo: float = PRAZO_PAINEL) -> str:
    """O card em que o painel tem essa sessão ('' se o painel não sabe, não responde em `prazo` segundos ou está fora do
    ar). O prazo é da consulta inteira: o do soquete recomeça a cada leitura e, somado, passaria do tempo do gancho."""
    if not sid:
        return ''
    achado: list[str] = []
    t = threading.Thread(target=lambda: achado.append(_perguntar_card(sid, porta, prazo)), daemon=True)
    t.start()
    t.join(prazo)
    return achado[0] if achado else ''


def _perguntar_card(sid: str, porta, timeout: float) -> str:
    try:
        import http.client                      # direto em 127.0.0.1 (nunca por proxy) e mais leve que o urllib
        from urllib.parse import quote
        con = http.client.HTTPConnection('127.0.0.1', int(porta), timeout=timeout)
        try:
            con.request('GET', f'/api/sessao?sid={quote(str(sid), safe="")}')
            r = con.getresponse()
            card = str(json.loads(r.read()).get('card') or '').upper() if r.status == 200 else ''
        finally:
            con.close()
        return card if RX_CHAVE.fullmatch(card) else ''
    except Exception:  # noqa: BLE001 — sem painel, o gancho segue para a lista
        return ''


def _com_teto(texto: str, rodape: str, teto: int) -> str:
    if len(texto) + len(rodape) <= teto:
        return texto + rodape
    aviso = '\n[…cortado pelo teto do gancho]'
    return texto[:max(0, teto - len(rodape) - len(aviso))].rstrip() + aviso + rodape


def contexto(dados: str, card: str = '', agora: float | None = None, teto: int = TETO_GANCHO) -> str:
    """O texto que a sessão recebe ao começar: o ponto do card dela; sem ele, a lista dos pontos mais recentes; sem
    nenhum ponto gravado, ''."""
    agora = time.time() if agora is None else agora
    p = None
    if card:
        try:
            p = ler(dados, card)
        except ValueError:
            p = None
    if p:
        quando = datetime.fromtimestamp(p['ts']).strftime('%Y-%m-%d %H:%M')
        cab = (f'Ponto de retomada do card {p["chave"]} (o painel tem esta sessão nele), gravado {idade(agora - p["ts"])} '
               f'({quando}){", no worktree " + p["preso"] if p["preso"] else ""}. É a nota de onde o trabalho parou: '
               f'confira com o estado real (git, Trello) antes de agir.\n')
        rodape = (f'\nLer inteiro: bin/estudio retomada {p["chave"]}. Atualizar ao avançar (sobrescreve, até '
                  f'{MAX_LINHAS} linhas): bin/estudio retomada {p["chave"]} --texto "..."')
        return _com_teto(cab + '\n'.join(p['linhas']), rodape, teto)
    pontos = listar(dados)
    if not pontos:
        return ''
    cab = ('Pontos de retomada gravados (os mais recentes). Se esta sessão vai retomar um destes cards, leia o ponto '
           'antes de reler tudo: bin/estudio retomada <chave>\n')
    return _com_teto(cab + '\n'.join('- ' + linha_da_lista(x, agora) for x in pontos[:LISTA_GANCHO]), '', teto)


def saida_do_gancho(texto: str) -> str:
    """O JSON que o Claude Code espera de um gancho de SessionStart; '' quando não há o que dizer."""
    if not texto:
        return ''
    return json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': texto}},
                      ensure_ascii=False)

"""A conversa com o Gerente, para a aba dele no painel.

Um arquivo por dia em `<dados>/conversa/AAAA-MM-DD.jsonl`, uma linha JSON por mensagem (o formato está em
CONTRATO-DE-EVENTOS.md). Entram só três coisas: a mensagem final de cada turno da sessão do Gerente, o que o dono digitou no
chat dela (quando a transcrição prova que foi ele) e o recado do painel que chegou a ela. Quem grava: o gancho
`empresa-registrar.py` e, o recado, o servidor. O Gerente não roda nada.

O painel diz ao gancho qual sessão é a do Gerente pelo arquivo `<dados>/gerente-agora`: sem ele, nada se grava. O texto nunca
vai para o arquivo de eventos nem para o git; segredo sai mascarado, e o dia mais velho que DIAS é apagado.

  python3 painel/conversa.py importar <transcrição.jsonl>     traz as mensagens de hoje de uma sessão (rodar de novo não repete)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timedelta

import sistema

DIAS = 14
LIMITE = 40_000                 # caracteres de uma mensagem
PASTA = 'conversa'
AGORA = 'gerente-agora'
QUEM = ('gerente', 'dono')
RX_DIA = re.compile(r'(\d{4}-\d{2}-\d{2})\.jsonl')
# o texto é para ler: diferente do evento, o caminho e o link ficam inteiros, e só o que é segredo sai
SEGREDO = [
    (re.compile(r'(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASS|SENHA|PWD|KEY|AUTH|CREDENTIAL)[A-Z0-9_]*)=("[^"\n]*"|\'[^\'\n]*\'|\S+)'), r'\1=***'),
    (re.compile(r'(?i)(?<!\S)(--?(?:password|senha|token|pass)[ \t]*[= ][ \t]*)\S+'), r'\1***'),
    (re.compile(r'(?i)(authorization:[ \t]*(?:bearer|basic)[ \t]+)\S+'), r'\1***'),
    (re.compile(r'\b(?:gh[pousr]_|github_pat_|sk-|xox[a-z]-|AKIA|glpat-|ATTA)[\w-]{12,}'), '***'),
    (re.compile(r'(?<![\w/+-])(?=[\w+-]*[a-z])(?=[\w+-]*[A-Z])(?=[\w+-]*\d)[\w+-]{40,}={0,2}'), '***'),
]


def limpar(texto) -> str:
    texto = str(texto or '').replace('\r\n', '\n').strip()[:LIMITE]
    for rx, por in SEGREDO:
        texto = rx.sub(por, texto)
    return texto


def _epoch(v) -> float:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()


def gravar(dados: str, de: str, texto, sid: str = '', ts: float | None = None, via: str = 'chat', sobre: str = '') -> bool:
    texto, ts = limpar(texto), time.time() if ts is None else ts
    if not texto:
        return False
    pasta = os.path.join(dados, PASTA)
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    caminho = os.path.join(pasta, f'{datetime.fromtimestamp(ts):%Y-%m-%d}.jsonl')
    if not os.path.exists(caminho):
        apagar_velhas(dados)
    linha = {'ts': round(ts, 3), 'de': de, 'via': via, 'sid': sid, 'texto': texto, **({'sobre': limpar(sobre)[:300]} if sobre else {})}
    fd = os.open(caminho, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        sistema.trancar(fd)
        os.write(fd, (json.dumps(linha, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
    finally:
        os.close(fd)
    return True


def apagar_velhas(dados: str):
    """Os dias que passaram do limite. Só apaga arquivo com nome de dia, dentro da pasta da conversa."""
    corte = f'{datetime.now() - timedelta(days=DIAS - 1):%Y-%m-%d}'
    for caminho, dia in _arquivos(dados):
        if dia < corte:
            try:
                os.unlink(caminho)
            except OSError:
                pass


def _arquivos(dados: str) -> list[tuple[str, str]]:
    pasta = os.path.join(dados, PASTA)
    try:
        nomes = sorted(os.listdir(pasta))
    except OSError:
        return []
    return [(os.path.join(pasta, n), m.group(1)) for n in nomes if (m := RX_DIA.fullmatch(n))]


# ------------------------------------------------------------ qual sessão é a do Gerente
def dizer_gerente(dados: str, sid: str | None):
    """O painel, que sabe quem é o Gerente, o diz aos ganchos. Vale com o painel fora do ar, até ele voltar."""
    tmp = os.path.join(dados, AGORA + '.tmp')
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as fh:
        fh.write(sid or '')
    sistema.trocar(tmp, os.path.join(dados, AGORA))


def gerente_agora(dados: str) -> str:
    try:
        with open(os.path.join(dados, AGORA), encoding='utf-8') as fh:
            return fh.read().strip()
    except OSError:
        return ''


# ------------------------------------------------------------ do gancho
def final_do_turno(transcricao: str) -> str:
    """O texto com que o turno acabou, com as linhas dele. '' se a última coisa do turno não foi texto."""
    try:
        with open(transcricao, 'rb') as fh:
            fh.seek(max(0, os.path.getsize(transcricao) - 400_000))
            linhas = fh.read().decode('utf-8', 'replace').splitlines()
    except (OSError, TypeError):
        return ''
    for linha in reversed(linhas):
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get('type') not in ('assistant', 'user') or d.get('isSidechain'):
            continue
        return _texto(d) if d['type'] == 'assistant' else ''
    return ''


def _texto(d: dict) -> str:
    c = (d.get('message') or {}).get('content')
    return '\n\n'.join(b.get('text') or '' for b in c if isinstance(b, dict) and b.get('type') == 'text').strip() if isinstance(c, list) else ''


def do_gancho(dados: str, h: dict, quem: str | None, digitado) -> bool:
    """O que este evento do harness acrescenta à conversa. `quem` é de quem é o prompt, e `digitado(prompt)`, o prompt sem os
    avisos. Subagente, outra sessão e mensagem sem prova de que é do dono: nada."""
    sid = h.get('session_id') or ''
    if not sid or h.get('agent_id') or sid != gerente_agora(dados):
        return False
    if h.get('hook_event_name') == 'Stop':
        final = h.get('last_assistant_message')
        return gravar(dados, 'gerente', final if isinstance(final, str) else final_do_turno(h.get('transcript_path') or ''), sid)
    if h.get('hook_event_name') == 'UserPromptSubmit' and quem == 'usuario':
        return gravar(dados, 'dono', digitado(str(h.get('prompt') or '')), sid)
    return False


# ------------------------------------------------------------ do servidor
class Conversa:
    """As mensagens guardadas, relidas só quando um arquivo muda. A linha que não se lê é pulada."""

    def __init__(self, dados: str):
        self.dados, self.marca, self.lista = dados, None, []
        self.mudou()

    def mudou(self) -> bool:
        marca = []
        for caminho, dia in _arquivos(self.dados):
            try:
                marca.append((caminho, dia, os.path.getsize(caminho)))
            except OSError:
                pass
        if marca == self.marca:
            return False
        self.marca, self.lista = marca, sorted((m for c, dia, _ in marca for m in self._ler(c, dia)), key=lambda m: m['ts'])
        return True

    @property
    def versao(self) -> int:
        return sum(tam for _, _, tam in self.marca)

    @staticmethod
    def _ler(caminho: str, dia: str):
        try:
            with open(caminho, encoding='utf-8', errors='replace') as fh:
                linhas = fh.readlines()
        except OSError:
            return
        for n, linha in enumerate(linhas):
            try:
                d = json.loads(linha)
                if d['de'] in QUEM and isinstance(d['texto'], str) and d['texto'].strip():
                    yield {'id': f'{dia}:{n}', 'ts': _epoch(d['ts']), 'de': d['de'], 'via': 'painel' if d.get('via') == 'painel' else 'chat',
                           'texto': d['texto'][:LIMITE], 'sobre': str(d.get('sobre') or '')}
            except (ValueError, KeyError, TypeError):
                continue

    def pagina(self, antes: str = '', n: int = 200) -> dict:
        """As `n` mais novas, da mais nova para a mais velha; com `antes`, as que vêm depois dessa mensagem na lista."""
        lista = self.lista
        fim = next((i for i, m in enumerate(lista) if m['id'] == antes), 0) if antes else len(lista)
        return {'mensagens': lista[max(0, fim - n):fim][::-1], 'mais': fim > n}


# ------------------------------------------------------------ trazer o que já foi dito hoje
def importar(dados: str, transcricao: str, desde: float) -> int:
    import importlib.util
    espec = importlib.util.spec_from_file_location('registrar', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hooks', 'empresa-registrar.py'))
    r = importlib.util.module_from_spec(espec)
    espec.loader.exec_module(r)
    ja = [(m['de'], m['texto'], m['ts']) for m in Conversa(dados).lista]
    novas = 0
    with open(transcricao, encoding='utf-8', errors='replace') as fh:
        for linha in fh:
            try:
                d = json.loads(linha)
                ts = _epoch(d['timestamp'])
            except (ValueError, KeyError, TypeError):
                continue
            if ts < desde or d.get('isSidechain'):
                continue
            de, texto, fila = 'dono', '', r._na_fila(d)
            if d.get('type') == 'assistant' and (d.get('message') or {}).get('stop_reason') == 'end_turn':
                de, texto = 'gerente', _texto(d)
            elif fila and r._de_pessoa(fila):
                texto = fila.get('prompt')
            elif d.get('type') == 'user' and r._de_pessoa(d):
                texto = (d.get('message') or {}).get('content')
            if isinstance(texto, list):
                texto = '\n'.join(b.get('text') or '' for b in texto if isinstance(b, dict) and b.get('type') == 'text')
            if de == 'dono':
                texto = r.sem_envelopes(r._enviado(texto) if '<command-name>' in str(texto) else str(texto or ''))
            texto = limpar(texto)
            if not texto or any(a == de and b == texto and abs(c - ts) < 120 for a, b, c in ja):
                continue
            novas += gravar(dados, de, texto, d.get('sessionId') or '', ts)
            ja.append((de, texto, ts))
    return novas


def main(args: list[str]) -> int:
    if len(args) != 2 or args[0] != 'importar' or not os.path.isfile(args[1]):
        print('uso: python3 painel/conversa.py importar <transcrição.jsonl>', file=sys.stderr)
        return 2
    import casa
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dados = casa.pasta_de_dados(os.environ.get('EMPRESA_HOME') or os.path.join(raiz, 'estudio'), raiz)
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    print(f'{importar(dados, args[1], hoje)} mensagens de hoje trazidas para {os.path.join(dados, PASTA)}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

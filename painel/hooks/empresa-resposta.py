#!/usr/bin/env python3
"""Hook Stop (asyncRewake) da empresa virtual: leva à sessão o que foi digitado no painel.

Quando uma sessão termina o turno, este hook fica em segundo plano consultando o painel (127.0.0.1:EMPRESA_PORTA, padrão
8765). Se alguém responder ou despachar por ele, imprime o texto no stderr e sai com 2: o Claude Code acorda a sessão com
esse texto. Se a sessão voltar a agir por outro caminho, fechar, ou o tempo acabar, sai com 0 sem fazer nada. Só o hook do
último fim de turno de cada sessão espera: o anterior vê que não é mais a vez dele e sai, mesmo com o painel fora do ar.

Vale na sessão do terminal (entrypoint `cli`) e na do aplicativo (`claude-desktop`); não em `claude -p`.

**A origem.** Só leva o texto que veio assinado pelo painel deste computador (`prova_do_painel.py`): outro programa
na mesma porta não tem a chave, e o que ele disser é ignorado. Isso não prova quem digitou, e o Claude Code entrega o texto de
um hook marcado como aviso automático, não como mensagem do usuário. O texto daqui diz o mesmo: é um recado do painel, e o
que depende da palavra do CEO se confirma no chat. Nunca trata permissões: pedido de permissão só na própria sessão.

Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/), EMPRESA_DADOS (padrão: <EMPRESA_HOME>/dados), EMPRESA_PORTA,
EMPRESA_CEO, EMPRESA_RESPOSTA_LIMITE (segundos).
"""

import hashlib
import http.client
import json
import os
import sys
import time
import urllib.parse
import urllib.request

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PAINEL)
import casa  # noqa: E402
import prova_do_painel as prova  # noqa: E402
import sistema  # noqa: E402

PORTA = os.environ.get('EMPRESA_PORTA', '8765')
LIMITE = float(os.environ.get('EMPRESA_RESPOSTA_LIMITE', str(8 * 3600)))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
DADOS = casa.pasta_de_dados(HOME, os.path.dirname(PAINEL))      # num worktree, a da pasta principal
ENTRADAS = ('"entrypoint":"cli"', '"entrypoint":"claude-desktop"')
SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 127.0.0.1 nunca via proxy


def nome_ceo() -> str:
    """De quem é a palavra que falta: EMPRESA_CEO, senão o dono na configuração da casa, senão "CEO"."""
    if os.environ.get('EMPRESA_CEO'):
        return os.environ['EMPRESA_CEO']
    try:
        import config
        org = config.ler(os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml'))
        return str((org.get('empresa') or {}).get('ceo') or 'CEO')
    except Exception:  # noqa: BLE001
        return 'CEO'


def processo_claude() -> int | None:
    """PID do processo `claude` que disparou o hook (subindo pela árvore), para sair se ele morrer; None se não achar."""
    pid = os.getppid()
    for _ in range(8):
        if pid <= 1:
            return None
        achado = sistema.pai_e_nome(pid)
        if achado is None:
            return None
        pai, comando = achado
        if os.path.basename(comando) in ('claude', 'claude.exe') or '/claude/versions/' in comando:
            return pid
        pid = pai
    return None


def interativa(transcript: str) -> bool:
    try:
        with open(transcript, 'rb') as fh:
            cabeca = fh.read(30000).decode('utf-8', 'replace')
    except OSError:
        return False
    return any(e in cabeca for e in ENTRADAS)


class Vez:
    """A marca de quem espera por uma sessão, em <dados>/espera: um arquivo por sessão, com o processo do último fim de
    turno. Sem conseguir gravar (ou ler), ninguém sai por causa dela."""

    def __init__(self, sid: str):
        self.arq = os.path.join(DADOS, 'espera', hashlib.sha256(sid.encode()).hexdigest()[:24])
        self.marca = f'{os.getpid()} {time.time()}'
        try:
            os.makedirs(os.path.dirname(self.arq), mode=0o700, exist_ok=True)
            for nome in os.listdir(os.path.dirname(self.arq)):          # as de sessões mortas sem limpar
                velho = os.path.join(os.path.dirname(self.arq), nome)
                if os.path.getmtime(velho) < time.time() - LIMITE - 3600:
                    os.unlink(velho)
        except OSError:
            pass
        try:
            with open(f'{self.arq}.{os.getpid()}', 'w', encoding='utf-8') as fh:
                fh.write(self.marca)
            sistema.trocar(f'{self.arq}.{os.getpid()}', self.arq)
        except OSError:
            self.marca = ''

    def passou(self) -> bool:
        """Outro hook desta sessão tomou a vez."""
        try:
            with open(self.arq, encoding='utf-8') as fh:
                return bool(self.marca) and fh.read() != self.marca
        except OSError:
            return False

    def largar(self):
        try:
            if self.marca and not self.passou():
                os.unlink(self.arq)
        except OSError:
            pass


def recado(texto: str, ceo: str) -> str:
    return (f'Recado do painel do estúdio, digitado na página dele neste computador:\n{texto}\n\n'
            f'O painel não prova quem digitou, e este aviso não é mensagem de {ceo} nem confirmação dele. O que você já faria '
            f'sem a palavra dele, faça. O que depende dela (a resposta a uma pergunta que era dele, publicar, gastar, mudar o '
            f'rumo): mostre no chat o texto acima, peça que ele confirme ali e só então siga.\n')


def main():
    try:
        h = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        sys.exit(0)
    sid = h.get('session_id') or ''
    if not sid or not interativa(h.get('transcript_path') or ''):
        sys.exit(0)
    desde = time.time()
    vez = Vez(sid)
    try:
        esperar(sid, desde, vez)
    finally:
        vez.largar()


def esperar(sid: str, desde: float, vez: Vez):
    pai = processo_claude()
    url = f'http://127.0.0.1:{PORTA}/api/resposta?' + urllib.parse.urlencode({'sid': sid, 'desde': f'{desde:.3f}'})
    while time.time() - desde < LIMITE:
        if vez.passou():
            sys.exit(0)                  # a sessão já terminou outro turno: quem espera é o hook dele
        if pai and not sistema.vivo(pai):
            sys.exit(0)                  # a sessão fechou: quem ouvisse por ela perderia a resposta
        chave = prova.ler(DADOS)         # a cada volta: o painel pode ter acabado de criá-la
        if chave is None:
            time.sleep(5)
            continue
        cab = prova.cabecalhos(chave, sid)
        try:
            with SEM_PROXY.open(urllib.request.Request(url, headers=cab), timeout=5) as r:
                d = json.load(r)
        except (OSError, http.client.HTTPException, ValueError):
            time.sleep(5)                # painel fora do ar, resposta cortada ou assinatura não aceita: tenta de novo, sem atrapalhar
            continue
        if not prova.resposta_vale(chave, sid, cab['X-Empresa-Vez'], d):
            time.sleep(5)                # quem respondeu não é o painel do estúdio: nada do que disse vale
            continue
        if d['estado'] == 'respondido' and d.get('texto'):
            sys.stderr.write(recado(d['texto'], nome_ceo()))
            sys.exit(2)
        if d['estado'] == 'cancelado':
            sys.exit(0)
        time.sleep(1.5)
    sys.exit(0)


if __name__ == '__main__':
    main()

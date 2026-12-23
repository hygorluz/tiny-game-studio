#!/usr/bin/env python3
"""Publicar é do dono: a trava que recusa publicar uma versão sem a liberação dele.

Três peças, só com a biblioteca padrão:

1. **O gancho** (`bin/estudio hook publicar [CHAVE]`, PreToolUse de Bash e do terminal do app). Recusa, com saída 2
   e o motivo começando por "publicar é do <dono>", o comando que publica uma versão sem a liberação dele para aquele
   jogo e aquela versão:
   - `butler push` (a versão é a do `--userversion`, ou o conteúdo do `--userversion-file`);
   - `gh release create <tag>` e `gh release edit <tag> --draft=false` (a versão é a tag);
   - `steamcmd` (a versão sai do campo "desc" do .vdf do `+run_app_build`; sem ela, recusa);
   - os scripts de publicar dos jogos, `publish_builds.sh` e `publish_steam.sh` (a versão é o `config/version` do
     `project.godot` acima da pasta do script, como o próprio script lê).
   Com `--dry-run`, o butler e os scripts passam: não sai nada. Texto citado (mensagem de commit, `grep`, `echo`)
   não conta: só vale a palavra na posição de comando, também dentro de `bash -c`, `$(...)` e depois de `env`,
   `sudo`, `timeout`...
   Recusa também o próprio `liberar` e todo comando que cite o arquivo das liberações: o agente nunca libera.
   O jogo é o da pasta onde o comando roda (a de um jogo do `estudio.toml` ou um worktree dele) ou, sem ela, o do
   argumento (o `settings.json` de cada jogo o passa). Sem jogo certo, recusa.
   O mesmo gancho cobra o laudo do crítico no merge e no push na main de um jogo: `painel/critico.py`.
2. **O comando dele**, `bin/estudio liberar <JOGO> <versão> [--horas N]`: grava a liberação de uma versão só, com
   validade (padrão 12 h, no máximo 72 h). Só roda num terminal de verdade (entrada e saída num tty), fora de uma
   sessão do Claude (sem CLAUDECODE no ambiente), e pede a versão digitada de novo. `--listar` mostra as que valem;
   `--revogar <JOGO> <versão>` apaga uma. O post do Instagram não tem liberação guardada: o dono confirma e publica no mesmo
   comando (`instagram --publicar`), e o gancho recusa esse comando e toda chamada direta à API da Meta vindos de uma sessão.
3. **Os ganchos de um jogo** (`bin/estudio ganchos <JOGO>`): o `.claude/settings.json` que o repositório do jogo
   leva (a delegação e esta trava), pelo caminho do estúdio; `--conferir <arquivo>` diz se um
   `settings.json` os tem.

Contra um agente que erra, as três camadas (o gancho, o tty, o ambiente) bastam. Contra um que burla de propósito
(um tty de mentira com o ambiente limpo, um comando codificado), não: isso só uma senha ou a digital dele resolve.

Ambiente: EMPRESA_HOME (padrão: <raiz>/estudio) e EMPRESA_DADOS (padrão: <EMPRESA_HOME>/dados).
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.join(RAIZ, 'estudio')))
sys.path.insert(0, os.path.join(RAIZ, 'painel'))
import casa  # noqa: E402
import config  # noqa: E402
import sistema  # noqa: E402

DADOS = casa.pasta_de_dados(HOME, RAIZ)      # de qualquer worktree, a da pasta principal: a liberação dele vale na máquina
ARQUIVO = 'liberacoes-publicar.json'
HORAS_PADRAO, HORAS_MAX = 12, 72

SCRIPTS = ('publish_builds.sh', 'publish_steam.sh')
SHELLS = ('bash', 'sh', 'zsh', 'dash', 'ksh', 'fish')
EMBRULHOS = ('env', 'sudo', 'doas', 'command', 'builtin', 'exec', 'time', 'nohup', 'nice', 'xargs', 'caffeinate',
             'script', 'timeout', 'gtimeout', 'taskpolicy', 'arch', 'perl', 'stdbuf', 'unbuffer', 'then', 'do', 'else',
             'if', 'while', 'until', '!', '{', 'noglob')
SEPARADORES = {';', '&&', '||', '|', '&', '|&', ';;', '(', ')', '((', '))', '$', '$(', '{', '}'}
GH_COM_VALOR = {'-R', '--repo', '-t', '--title', '-n', '--notes', '-F', '--notes-file', '--target',
                '--discussion-category', '--notes-start-tag'}
RX_VERSAO = re.compile(r'^[vV]?[0-9A-Za-z][0-9A-Za-z._+-]{0,40}$')
# rede de segurança quando o comando não se deixa ler (aspas sem par): a palavra de publicar em qualquer lugar
RX_BRUTO = re.compile(r'(?:^|[\s;&|(`/])(?:butler(?:\.exe)?\s[^;&|]*\bpush\b|gh\s[^;&|]*\brelease\s+(?:create|edit)\b|'
                      r'steamcmd|publish_(?:builds|steam)\.sh)')
# a API da Meta: só o `bin/estudio instagram` fala com ela, porque só ele confere a liberação, o registro e a lista fechada
RX_META = re.compile(r'\b(?:graph|graph-video|rupload)\.(?:facebook|instagram)\.com', re.I)
RX_REDE = re.compile(r'(?:curl|wget|https?|xh|nc|ncat|openssl|python[\d.]*|node|deno|bun|ruby|perl|php|osascript|swift|go)$')
RX_LIBERAR = re.compile(r'(?:estudio|empresa\.py|liberacao\.py)\W+liberar\b')


def aviso(home: str = HOME) -> str:
    """O começo de toda recusa. A configuração que não se lê não cala a trava: a recusa sai sem o nome."""
    try:
        return f'publicar é do {config.da_casa(home)["dono"]["nome"]}'
    except (OSError, ValueError):
        return 'publicar é do dono do estúdio'


# ------------------------------------------------------------------ as liberações
def normalizar(versao: str) -> str:
    v = str(versao or '').strip()
    return v[1:] if v[:1] in ('v', 'V') else v


def caminho(dados: str = DADOS) -> str:
    return os.path.join(dados, ARQUIVO)


def ler(dados: str = DADOS, agora: float | None = None) -> list[dict]:
    """As liberações que ainda valem (as vencidas ficam de fora)."""
    agora = time.time() if agora is None else agora
    try:
        with open(caminho(dados), encoding='utf-8') as fh:
            lista = json.load(fh).get('liberacoes') or []
    except (OSError, ValueError, AttributeError):
        return []
    return [x for x in lista if isinstance(x, dict) and float(x.get('expira') or 0) > agora]


def _escrever(dados: str, lista: list[dict]) -> None:
    os.makedirs(dados, mode=0o700, exist_ok=True)
    destino = caminho(dados)
    tmp = f'{destino}.{os.getpid()}.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        json.dump({'liberacoes': lista}, fh, ensure_ascii=False, indent=1)
    sistema.trocar(tmp, destino)


def gravar(dados: str, jogo: str, versao: str, horas: float = HORAS_PADRAO, agora: float | None = None) -> dict:
    """Grava a liberação de uma versão de um jogo (a mesma versão liberada de novo só renova a validade)."""
    agora = time.time() if agora is None else agora
    jogo = jogo.upper()
    nova = {'jogo': jogo, 'versao': normalizar(versao), 'criada': agora, 'expira': agora + horas * 3600,
            'ate': datetime.fromtimestamp(agora + horas * 3600).astimezone().isoformat(timespec='minutes')}
    resto = [x for x in ler(dados, agora) if not (x.get('jogo') == jogo and x.get('versao') == nova['versao'])]
    _escrever(dados, resto + [nova])
    return nova


def revogar(dados: str, jogo: str, versao: str, agora: float | None = None) -> bool:
    vale = ler(dados, agora)
    resto = [x for x in vale if not (x.get('jogo') == jogo.upper() and x.get('versao') == normalizar(versao))]
    _escrever(dados, resto)
    return len(resto) != len(vale)


def liberada(dados: str, jogo: str, versao: str, agora: float | None = None) -> bool:
    v = normalizar(versao)
    return bool(v) and any(x.get('jogo') == jogo.upper() and x.get('versao') == v for x in ler(dados, agora))


def jogos(home: str = HOME) -> dict[str, str]:
    """{chave: pasta do repositório} dos jogos do estudio.toml."""
    try:
        lista = config.da_casa(home)['jogo']
    except (OSError, ValueError):
        return {}
    return {j['chave']: os.path.realpath(os.path.expanduser(j['repo'])) for j in lista if j['repo']}


def porque_nao(chave: str, home: str = HOME) -> str:
    """Por que `jogos` não traz esta chave: o jogo não existe, ou existe e está sem a pasta."""
    try:
        sem_pasta = any(j['chave'] == chave for j in config.da_casa(home)['jogo'])
    except (OSError, ValueError):
        sem_pasta = False
    return (f'o jogo {chave} está sem a pasta: preencha o repo dele em estudio/estudio.toml, com o caminho inteiro, e rode de novo'
            if sem_pasta else f'jogo "{chave}" não está em estudio.toml')


# ------------------------------------------------------------------ ler o comando
def _tokens(cmd: str) -> list[str]:
    lx = shlex.shlex(cmd.replace('\n', ' ; ').replace('`', ' ; '), posix=True, punctuation_chars=True)
    lx.whitespace_split = True
    lx.commenters = ''
    return list(lx)


def _segmentos(cmd: str) -> list[list[str]]:
    segs, atual = [], []
    for t in _tokens(cmd):
        if t in SEPARADORES or (t and set(t) <= set(';&|()')):
            if atual:
                segs.append(atual)
            atual = []
        else:
            atual.append(t)
    if atual:
        segs.append(atual)
    return segs


def _base(tok: str) -> str:
    return os.path.basename(tok.rstrip('/'))


def _palavra_de_comando(seg: list[str], tambem: tuple = ()) -> int | None:
    """Índice da palavra que roda de fato num segmento, depois de atribuições e embrulhos (env, sudo, timeout...)."""
    i = 0
    while i < len(seg) and re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', seg[i]):
        i += 1
    if i >= len(seg):
        return None
    if _base(seg[i]) not in EMBRULHOS:
        return i
    for j in range(i + 1, len(seg)):                         # dentro de um embrulho: a primeira ferramenta que publica
        b = _base(seg[j])
        if b in ('butler', 'butler.exe', 'gh') or b.startswith('steamcmd') or b in SCRIPTS or b in SHELLS or b in tambem:
            return j
    return None


def _caminho(cwd: str, p: str) -> str:
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(p)))


def _valor(seg: list[str], flag: str) -> str | None:
    for k, t in enumerate(seg):
        if t == flag and k + 1 < len(seg):
            return seg[k + 1]
        if t.startswith(flag + '='):
            return t.split('=', 1)[1]
    return None


def _versao_do_godot(script: str) -> str | None:
    arq = os.path.join(os.path.dirname(os.path.dirname(script)), 'project.godot')
    try:
        with open(arq, encoding='utf-8') as fh:
            m = re.search(r'^config/version="([^"]*)"', fh.read(), re.M)
    except OSError:
        return None
    return m.group(1) if m and m.group(1) else None


def _versao_do_vdf(arq: str) -> list[str]:
    try:
        with open(arq, encoding='utf-8', errors='replace') as fh:
            m = re.search(r'"desc"\s+"([^"]*)"', fh.read(), re.I)
    except OSError:
        return []
    return [w for w in re.findall(r'[0-9A-Za-z][0-9A-Za-z._+-]*', m.group(1)) if re.search(r'\d', w)] if m else []


def publicacoes(cmd: str, cwd: str, _fundo: int = 0) -> list[dict]:
    """Cada publicação que o comando faria: {'o_que', 'versoes', 'cwd', 'texto', 'dica'}. `versoes` vazia = não diz."""
    achou, cwd = [], cwd or os.getcwd()
    for seg in _segmentos(cmd):
        i = _palavra_de_comando(seg)
        if i is None:
            continue
        b, resto = _base(seg[i]), seg[i + 1:]
        texto = ' '.join(seg)[:100]
        if b == 'cd':
            cwd = _caminho(cwd, resto[0]) if resto and not resto[0].startswith('-') else os.path.expanduser('~')
            continue
        if b == 'eval' and _fundo < 3:
            achou += publicacoes(' '.join(resto), cwd, _fundo + 1)
            continue
        if b in SHELLS:
            flags = [t for t in resto if t.startswith('-') and not t.startswith('--')]
            if any('c' in f for f in flags) and _fundo < 3:
                corpo = next((t for t in resto if not t.startswith('-')), '')
                achou += publicacoes(corpo, cwd, _fundo + 1)
                continue
            script = next((t for t in resto if not t.startswith('-')), '')
            if not script:
                continue
            b, resto, seg, i = _base(script), resto[resto.index(script) + 1:], [script] + resto[resto.index(script) + 1:], 0
        if b in ('butler', 'butler.exe') and 'push' in resto:
            if '--dry-run' in resto:
                continue
            v = _valor(resto, '--userversion')
            if v is None and _valor(resto, '--userversion-file'):
                try:
                    with open(_caminho(cwd, _valor(resto, '--userversion-file')), encoding='utf-8') as fh:
                        v = fh.read().strip()
                except OSError:
                    v = None
            achou.append({'o_que': 'butler push', 'versoes': [v] if v else [], 'cwd': cwd, 'texto': texto,
                          'dica': 'ponha --userversion <versão>'})
        elif b == 'gh':
            pos, k = [], 0
            while k < len(resto):
                t = resto[k]
                if t in GH_COM_VALOR:
                    k += 2
                    continue
                if not t.startswith('-'):
                    pos.append(t)
                k += 1
            edita = pos[:2] == ['release', 'edit'] and any(t in ('--draft=false', '--draft=0') for t in resto)
            if pos[:2] == ['release', 'create'] or edita:
                achou.append({'o_que': f'gh release {pos[1]}', 'versoes': pos[2:3], 'cwd': cwd, 'texto': texto,
                              'dica': 'diga a tag da versão'})
        elif b.startswith('steamcmd'):
            vdf = _valor(resto, '+run_app_build') or _valor(resto, '+run_app_build_http')
            achou.append({'o_que': 'steamcmd', 'versoes': _versao_do_vdf(_caminho(cwd, vdf)) if vdf else [],
                          'cwd': cwd, 'texto': texto, 'dica': 'a versão vai no "desc" do .vdf do +run_app_build'})
        elif b in SCRIPTS:
            if '--dry-run' in resto:
                continue
            script = _caminho(cwd, seg[i])
            v = _versao_do_godot(script)
            achou.append({'o_que': b, 'versoes': [v] if v else [], 'cwd': os.path.dirname(script), 'texto': texto,
                          'dica': 'o project.godot acima do script tem de dizer config/version'})
    return achou


def cita_liberar(cmd: str) -> bool:
    """O comando roda o `liberar` (sem --listar nem --revogar) ou mexe no arquivo das liberações."""
    if re.search(r'liberacoes-publicar|instagram-publicado', cmd):
        return True
    if 'liberar' not in cmd:
        return False
    try:
        segs = _segmentos(cmd)
    except ValueError:
        return bool(RX_LIBERAR.search(cmd))
    for seg in segs:
        bases = [_base(t) for t in seg]
        for k, b in enumerate(bases):
            # bin/estudio liberar, empresa.py ... liberar, e o atalho das skills: $E liberar
            cli = b in ('estudio', 'empresa.py', 'liberacao.py') or (seg[k].startswith('$') and k + 1 < len(seg)
                                                                      and seg[k + 1] == 'liberar')
            if cli and 'liberar' in seg[k + 1:] and not ({'--listar', '--revogar'} & set(seg)):
                return True
        for k, b in enumerate(bases):                                  # bash -c "bin/estudio liberar ...", eval
            if (b in SHELLS or b == 'eval') and k + 1 < len(seg) and any(cita_liberar(t) for t in seg[k + 1:] if ' ' in t):
                return True
    return False


def do_instagram(cmd: str, home: str) -> str | None:
    """A recusa do post: o `instagram --publicar`, que é um gesto do dono, e a chamada direta à API da Meta."""
    if not re.search(r'instagram|facebook', cmd, re.I):
        return None
    direto = f'{aviso(home)}: só o `bin/estudio instagram` fala com a API da Meta. Chamada direta não passa.'
    dele = (f'{aviso(home)}: o post sai do terminal dele, com o código que o comando mostra a ele. Confira o lote com '
            f'`bin/estudio instagram --lote <PASTA>`, que escreve a linha pronta, e mande a linha a ele.')
    try:
        segs = _segmentos(cmd)
    except ValueError:                                                  # aspas sem par: falha fechada
        if RX_META.search(cmd) and re.search(r'\b(?:curl|wget|python|node|ruby|perl|php)', cmd):
            return direto
        return dele if re.search(r'instagram\b[^;&|]*--publicar', cmd) else None
    redes = ('estudio', 'instagram.py', 'curl', 'wget', 'http', 'https', 'xh', 'nc', 'openssl', 'python3', 'python', 'node', 'ruby', 'php')
    for seg in segs:
        i = _palavra_de_comando(seg, redes)
        if i is None:
            continue
        b = _base(seg[i])
        if b in SHELLS or b == 'eval':
            motivo = next((m for t in seg[i + 1:] if ' ' in t and (m := do_instagram(t, home))), None)
            if motivo:
                return motivo
        # no heredoc o endereço cai noutro segmento: aí vale o comando inteiro
        if RX_REDE.match(b) and RX_META.search(cmd if '<<' in cmd else ' '.join(seg)):
            return direto
        roda = b in ('estudio', 'instagram.py') or b in SHELLS or b.startswith(('python', '$'))
        if roda and any(t.split('=')[0] == '--publicar' for t in seg) and re.search(r'instagram', ' '.join(seg[i:])):
            return dele
    return None


def jogo_da_pasta(cwd: str, conhecidos: dict[str, str]) -> set[str]:
    achados = set()
    real = os.path.realpath(cwd) if cwd else ''
    for chave, repo in conhecidos.items():
        if real == repo or real.startswith(repo + os.sep):
            achados.add(chave)
    if not achados and real and os.path.isdir(real):                    # um worktree fora da pasta do jogo
        try:
            r = subprocess.run(['git', '-C', real, 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                               capture_output=True, text=True, timeout=3, encoding='utf-8')
            comum = os.path.dirname(os.path.realpath(r.stdout.strip())) if r.returncode == 0 else ''
        except (OSError, subprocess.SubprocessError):
            comum = ''
        achados |= {c for c, repo in conhecidos.items() if comum and comum == repo}
    return achados


def comando_do_evento(h: dict) -> tuple[str, str] | None:
    """(o comando, a pasta) de um PreToolUse do Bash ou do terminal do app; None para o resto."""
    if h.get('hook_event_name') not in (None, '', 'PreToolUse'):
        return None
    tool, inp = str(h.get('tool_name') or ''), h.get('tool_input')
    if not isinstance(inp, dict) or not (tool == 'Bash' or tool.startswith('mcp__terminal__')):
        return None
    cmd = str(inp.get('command') or '') if tool == 'Bash' else \
        ' ; '.join(str(v) for k, v in inp.items() if isinstance(v, str) and k not in ('tab_id', 'cwd'))
    return cmd, str(inp.get('cwd') or h.get('cwd') or os.getcwd())


def decidir(h: dict, jogo: str | None = None, *, dados: str = DADOS, home: str = HOME,
            agora: float | None = None) -> str | None:
    """None se o comando segue; senão o texto da recusa."""
    lido = comando_do_evento(h)
    if not lido:
        return None
    cmd, cwd = lido
    if cita_liberar(cmd):
        return (f'{aviso(home)}: a liberação é dele, digitada por ele num terminal dele. Nenhuma sessão nem subagente roda '
                f'`bin/estudio liberar` nem mexe no arquivo das liberações ou no registro dos posts. Peça a ele.')
    motivo = do_instagram(cmd, home)
    if motivo:
        return motivo
    if not re.search(r'butler|gh|steamcmd|publish_', cmd):
        return None
    try:
        achou = publicacoes(cmd, cwd)
    except ValueError:                                                  # aspas sem par: falha fechada
        if not RX_BRUTO.search(cmd):
            return None
        achou = [{'o_que': 'publicar', 'versoes': [], 'cwd': cwd, 'texto': cmd[:100], 'dica': 'o comando não se lê'}]
    conhecidos = jogos(home)
    for p in achou:
        da_pasta = jogo_da_pasta(p['cwd'], conhecidos)
        alvo = next(iter(da_pasta)) if len(da_pasta) == 1 else (jogo.upper() if jogo else None)
        if not alvo:
            return (f'{aviso(home)}: `{p["texto"]}` publica e não sei de que jogo é (rode da pasta do jogo ou de um worktree '
                    f'dele). Sem jogo certo, não passa.')
        if not p['versoes']:
            return (f'{aviso(home)}: `{p["texto"]}` publica {alvo} e não diz a versão ({p["dica"]}). A liberação vale para '
                    f'uma versão só: diga a versão e peça a ele `bin/estudio liberar {alvo} <versão>`, no terminal dele.')
        if not any(liberada(dados, alvo, v, agora) for v in p['versoes']):
            v = p['versoes'][0] if len(p['versoes']) == 1 else ' / '.join(p['versoes'][:4])
            return (f'{aviso(home)}: `{p["texto"]}` publica {alvo} {v} e não há liberação dele para essa versão. Só ele '
                    f'libera, no terminal dele: `bin/estudio liberar {alvo} {normalizar(p["versoes"][0])}`. Peça a ele; '
                    f'não rode esse comando.')
    return None


def main_gancho(argv: list[str], h: dict) -> int:
    jogo = argv[0] if argv else None
    try:
        motivo = decidir(h, jogo)
    except Exception:  # noqa: BLE001  (erro no meio: só recusa se o comando parece publicar)
        cmd = json.dumps(h.get('tool_input') or '')
        parece = RX_BRUTO.search(cmd) or RX_META.search(cmd) or 'instagram' in cmd and '--publicar' in cmd
        motivo = f'{aviso()}: não consegui conferir a liberação deste comando.' if parece else None
    if motivo:
        print(motivo, file=sys.stderr)
        return 2
    return 0


# ------------------------------------------------------------------ o comando dele
def por_que_nao_e_ele(entrada, saida, env) -> str | None:
    if any(k in env for k in ('CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT')):
        return ('este terminal é de uma sessão do Claude (CLAUDECODE no ambiente). Rode no Terminal do macOS, '
                'digitando você.')
    if not (entrada.isatty() and saida.isatty()):
        return 'a liberação só sai de um terminal de verdade, digitada por você.'
    return None


def liberar_cli(argv: list[str], *, entrada=None, saida=None, erro=None, env=None, dados: str = DADOS,
                home: str = HOME, agora: float | None = None) -> int:
    entrada, saida, erro = entrada or sys.stdin, saida or sys.stdout, erro or sys.stderr
    env = os.environ if env is None else env
    p = argparse.ArgumentParser(prog='bin/estudio liberar', description='Libera uma versão de um jogo para publicar.')
    p.add_argument('jogo', nargs='?')
    p.add_argument('versao', nargs='?')
    p.add_argument('--horas', type=float, default=HORAS_PADRAO, help=f'validade (padrão {HORAS_PADRAO}, até {HORAS_MAX})')
    p.add_argument('--listar', action='store_true', help='as liberações que valem agora')
    p.add_argument('--revogar', action='store_true', help='apaga a liberação de <jogo> <versão>')
    a = p.parse_args(argv)
    if a.listar:
        vale = ler(dados, agora)
        for x in vale:
            print(f'{x["jogo"]} {x["versao"]}: até {x.get("ate") or x["expira"]}', file=saida)
        if not vale:
            print('nenhuma liberação valendo', file=saida)
        return 0
    if not a.jogo or not a.versao:
        p.print_usage(erro)
        return 2
    jogo = a.jogo.upper()
    conhecidos = jogos(home)
    if jogo not in conhecidos:
        print(f'jogo "{a.jogo}" não está em estudio.toml ({", ".join(sorted(conhecidos))})', file=erro)
        return 2
    if not RX_VERSAO.match(a.versao):
        print(f'versão "{a.versao}" não parece uma versão (ex.: 0.4.0)', file=erro)
        return 2
    if a.revogar:
        print(f'{jogo} {normalizar(a.versao)}: ' + ('revogada' if revogar(dados, jogo, a.versao, agora)
                                                     else 'não havia liberação'), file=saida)
        return 0
    if not 0 < a.horas <= HORAS_MAX:
        print(f'--horas vai de mais de 0 até {HORAS_MAX}: a liberação nunca vale para sempre', file=erro)
        return 2
    motivo = por_que_nao_e_ele(entrada, saida, env)
    if motivo:
        print(f'{aviso(home)}: {motivo} Nada foi liberado.', file=erro)
        return 3
    print(f'Liberar {jogo} {normalizar(a.versao)} para publicar, por {a.horas:g} h. Digite a versão de novo: ',
          end='', file=saida, flush=True)
    if normalizar(entrada.readline()) != normalizar(a.versao):
        print('não confere; nada foi liberado', file=erro)
        return 1
    nova = gravar(dados, jogo, a.versao, a.horas, agora)
    print(f'liberado: {jogo} {nova["versao"]} até {nova["ate"]}. Desfazer: bin/estudio liberar --revogar '
          f'{jogo} {nova["versao"]}', file=saida)
    return 0


# ------------------------------------------------------------------ os ganchos de um jogo
PRINCIPAL = casa.pasta_principal(RAIZ)       # o caminho que o jogo grava: o de um worktree some com o card


def _cmd(sub: str, raiz: str) -> str:
    e = shlex.quote(os.path.join(raiz, 'bin', 'estudio'))
    return f'E={e}; [ ! -x "$E" ] || exec "$E" hook {sub}'      # sem o estúdio nesta máquina, não atrapalha


def ganchos_do_jogo(chave: str, raiz: str = PRINCIPAL) -> dict:
    """O `.claude/settings.json` que o repositório de um jogo leva: a delegação, a trava de publicar e as lições
    dos subagentes, pelo caminho do estúdio, para valerem com a pasta de trabalho no jogo."""
    licoes = {'hooks': [{'type': 'command', 'command': _cmd('licoes', raiz), 'timeout': 10}]}
    return {'hooks': {'PreToolUse': [
        {'matcher': 'Agent|Task|Bash|mcp__terminal__run_in_terminal',
         'hooks': [{'type': 'command', 'command': _cmd('delegacao', raiz), 'timeout': 10}]},
        {'matcher': 'Bash|mcp__terminal__.*',
         'hooks': [{'type': 'command', 'command': _cmd(f'publicar {chave.upper()}', raiz), 'timeout': 10}]},
        {'matcher': 'SubagentHandback', **licoes}], 'SubagentStop': [licoes]}}


def faltam(settings: dict, chave: str, raiz: str = PRINCIPAL) -> list[str]:
    def todos(hooks):
        return [(str(g.get('matcher') or evento), str(h.get('command'))) for evento, grupos in (hooks or {}).items()
                for g in grupos or [] for h in g.get('hooks') or []]
    tem = set(todos(settings.get('hooks')))
    return [f'{onde}: {comando}' for onde, comando in todos(ganchos_do_jogo(chave, raiz)['hooks']) if (onde, comando) not in tem]


def ganchos_cli(argv: list[str], home: str = HOME, raiz: str = PRINCIPAL) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio ganchos', description='O .claude/settings.json de um jogo.')
    p.add_argument('jogo')
    p.add_argument('--conferir', metavar='ARQUIVO', help='diz se este settings.json tem os ganchos do jogo')
    a = p.parse_args(argv)
    chave = a.jogo.upper()
    if chave not in jogos(home):
        print(porque_nao(chave, home), file=sys.stderr)
        return 2
    if not a.conferir:
        print(json.dumps(ganchos_do_jogo(chave, raiz), ensure_ascii=False, indent=2))
        return 0
    try:
        with open(a.conferir, encoding='utf-8') as fh:
            falta = faltam(json.load(fh), chave, raiz)
    except (OSError, ValueError) as e:
        print(f'{a.conferir}: {e}', file=sys.stderr)
        return 1
    for f in falta:
        print(f'falta: {f}', file=sys.stderr)
    print(f'{a.conferir}: ' + ('tem os ganchos do jogo' if not falta else f'faltam {len(falta)} ganchos'))
    return 1 if falta else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['liberar']:
        sys.exit(liberar_cli(sys.argv[2:]))
    if sys.argv[1:2] == ['ganchos']:
        sys.exit(ganchos_cli(sys.argv[2:]))
    print('uso: liberacao.py liberar|ganchos ...', file=sys.stderr)
    sys.exit(2)

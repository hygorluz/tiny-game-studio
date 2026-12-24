"""O que é executar, para o gancho do Gerente (`painel/hooks/escrita-gate.py`): a gravação de arquivo nas pastas do
estúdio e dos jogos e o programa que produz ou mede algo.

`motivo(tool, inp, cwd, raiz, jogos)` diz o que a chamada faz, ou None. Só acusa o que consegue ler: caminho que depende de
uma variável de fora, comando que não se entende, programa que não está na lista, tudo isso passa. Travar a delegação
seria pior que deixar escapar um comando.

Protegidas: a pasta do estúdio, a de cada jogo e os worktrees deles, onde estiverem. Livres: a passagem de turno, a pasta
temporária da máquina (é lá que fica o rascunho da sessão) e o que está fora dessas pastas, como a memória da sessão.
"""

import ast
import os
import re
import shlex
import tempfile

FERRAMENTAS = {'Write': 'file_path', 'Edit': 'file_path', 'MultiEdit': 'file_path', 'NotebookEdit': 'notebook_path'}
LIMITE = 60_000                 # letras: comando maior que isto passa sem leitura, para caber no tempo do gancho

RX_HEREDOC = re.compile(r'(?<!<)<<(?!<)-?[ \t]*(["\']?)(\w+)\1([^\n]*)\n(.*?)(?:^[ \t]*\2[ \t]*$|\Z)', re.S | re.M)
RX_ASPAS = re.compile(r'\'[^\']*\'|"(?:\\.|[^"\\])*"', re.S)
RX_COMENTARIO = re.compile(r'(?m)^[ \t]*#.*$')
RX_VALOR = re.compile(r'([A-Za-z_]\w*)=(.*)', re.S)
RX_VAR = re.compile(r'\$(?:\{(\w+)\}|(\w+))')
OPERADORES = ';&|()<>\n'
ESCONDE = {ord(c): chr(0xE000 + i) for i, c in enumerate(OPERADORES)}          # o operador entre aspas é texto
MOSTRA = {0xE000 + i: c for i, c in enumerate(OPERADORES)}

ANTES = {'do', 'then', 'else', 'if', 'elif', 'while', 'until', '!', '{', 'time', 'env', 'nohup', 'exec', 'command', 'nice', 'sudo',
         'timeout', 'gtimeout'}
GIT_GRAVA = {'add', 'am', 'apply', 'checkout', 'cherry-pick', 'clean', 'commit', 'merge', 'mv', 'pull', 'push', 'rebase', 'reset',
             'restore', 'revert', 'rm', 'switch'}
TODOS_OS_ALVOS = {'mv', 'rm', 'rmdir', 'touch', 'mkdir', 'tee', 'truncate', 'unlink'}
SO_O_ULTIMO = {'cp', 'ln', 'install', 'rsync', 'ditto'}
PRODUZEM = {'ffmpeg', 'ffprobe', 'magick', 'convert', 'montage', 'afconvert', 'godot', 'blender', 'pytest', 'xcodebuild'}
SIPS_GRAVA = {'-o', '--out', '-s', '--setProperty', '-z', '-Z', '-c', '-r', '--resampleHeightWidth', '--resampleHeightWidthMax',
              '--cropToHeightWidth', '--rotate'}
CASA_LE = ('bin/estudio', 'bin/estudio.cmd', 'painel/empresa.py', 'painel/boards.py')      # o CLI tem as recusas dele
CLI_PRODUZ = {'suite', 'captura', 'exportar', 'limpeza'}


def _repo(caminho: str) -> str:
    """A pasta principal do repositório em que `caminho` está ('' se nenhum); de um worktree, a do repositório dele."""
    p = caminho
    while True:
        g = os.path.join(p, '.git')
        if os.path.isdir(g):
            return p
        if os.path.isfile(g):
            with open(g, encoding='utf-8') as fh:
                dono, achou, _ = fh.read().partition('gitdir:')[2].strip().replace('\\', '/').partition('/.git/worktrees/')
            return os.path.realpath(dono) if achou else ''
        acima = os.path.dirname(p)
        if acima == p:
            return ''
        p = acima


class Pastas:
    def __init__(self, raiz: str, jogos: list[str]):
        raiz = os.path.realpath(raiz)
        self.casa = _repo(raiz) or raiz
        self.todas = [self.casa, *(os.path.realpath(os.path.expanduser(j)) for j in jogos if j)]
        temporarias = [os.path.realpath(t) for t in ('/tmp', tempfile.gettempdir())]
        self.temporarias = [t for t in temporarias if not self.casa.startswith(t + os.sep)]

    def protege(self, caminho: str) -> bool:
        c = os.path.realpath(caminho)
        dentro = lambda pasta: c == pasta or c.startswith(pasta.rstrip(os.sep) + os.sep)
        if dentro(os.path.join(self.casa, 'estudio', 'passagem')):
            return False
        if any(dentro(p) for p in self.todas):
            return True
        return not any(dentro(t) for t in self.temporarias) and _repo(c) in self.todas


class _Comando:
    """Um comando do shell, lido trecho a trecho, com a pasta e as variáveis que ele mesmo define."""

    def __init__(self, cmd: str, cwd: str, pastas: Pastas):
        self.corpos = []
        cmd = RX_HEREDOC.sub(lambda m: self.corpos.append(m.group(4)) or ' ' + m.group(3) + '\n', cmd)
        cmd = RX_ASPAS.sub(lambda m: m.group(0).translate(ESCONDE), RX_COMENTARIO.sub('', cmd.replace('\\\n', ' ')))
        lx = shlex.shlex(cmd, posix=True, punctuation_chars=OPERADORES)
        lx.whitespace, lx.whitespace_split, lx.commenters = ' \t\r', True, ''
        self.partes, self.cwd, self.pastas = list(lx), cwd, pastas
        self.vars = {'HOME': os.path.expanduser('~'), 'PWD': cwd}

    def caminho(self, texto: str | None) -> str | None:
        """O caminho inteiro, até onde se sabe: com uma variável de fora no meio, a pasta antes dela; None se não dá."""
        if not texto:
            return None
        t = RX_VAR.sub(lambda m: self.vars.get(m.group(1) or m.group(2)) or '\0', texto)
        corte = re.search(r'[\0$`*?]', t)
        if corte:
            antes, barra, _ = t[:corte.start()].rpartition('/')
            t = antes or ('.' if not barra and corte.group() in '*?' else '')
            if not t:
                return None
        t = os.path.expanduser(t)
        if os.path.isabs(t):
            return t
        return os.path.join(self.cwd, t) if self.cwd else None

    def grava(self, alvos) -> str | None:
        for a in alvos:
            c = self.caminho(a)
            if c and self.pastas.protege(c):
                return f'gravar, mover ou apagar em `{a}`'
        return None

    def ler(self) -> str | None:
        trecho, i = [], 0
        while i <= len(self.partes):
            p = self.partes[i] if i < len(self.partes) else '\n'
            i += 1
            if not p or p[0] not in OPERADORES:
                trecho.append(p.translate(MOSTRA))
                continue
            if '>' in p or '<' in p:                       # >, >>, &>, >| gravam; <, <<<, >& e <( não
                alvo = self.partes[i].translate(MOSTRA) if i < len(self.partes) else ''
                if '(' in p or p == '\n':
                    continue
                i += 1
                if trecho and trecho[-1].isdigit():
                    trecho.pop()
                if p in ('>', '>>', '&>', '&>>', '>|'):
                    achado = self.grava([alvo])
                    if achado:
                        return achado
                continue
            achado = self.programa(trecho)
            if achado:
                return achado
            trecho = []
        return None

    def programa(self, t: list[str]) -> str | None:
        embrulho = False                                   # depois de `nice`, `timeout`..., as opções e o tempo deles
        while t:
            m = RX_VALOR.fullmatch(t[0])
            if m:
                valor = RX_VAR.sub(lambda v: self.vars.get(v.group(1) or v.group(2)) or '\0', m.group(2))
                self.vars[m.group(1)] = '' if re.search(r'[\0$`]', valor) else os.path.expanduser(valor)
            elif t[0] in ANTES:
                embrulho = True
            elif not (embrulho and re.match(r'-|\d+[smh]?$', t[0])):
                break
            t = t[1:]
        if not t:
            return None
        inteiro = RX_VAR.sub(lambda v: self.vars.get(v.group(1) or v.group(2)) or v.group(0), t[0])
        nome, args = os.path.basename(inteiro), t[1:]
        soltos = [a for a in args if a and not a.startswith('-')]
        if nome == 'cd':
            self.cwd = self.caminho(soltos[0]) if soltos else self.vars['HOME']
            return None
        if nome in TODOS_OS_ALVOS:
            return self.grava(soltos)
        if nome in SO_O_ULTIMO:
            return self.grava(soltos[-1:]) if len(soltos) > 1 else None
        if nome in ('sed', 'gsed', 'perl') and any(re.match(r'-[a-zA-Z0-9]*i|--in-place', a) for a in args):
            return self.grava(soltos[-1:])
        if nome == 'find' and '-delete' in args:
            return self.grava(soltos[:1])
        if nome == 'curl' and '-o' in args[:-1]:
            return self.grava([args[args.index('-o') + 1]])
        if nome == 'git':
            return self.git(args)
        return self.produz(inteiro, nome, args, soltos)

    def git(self, args: list[str]) -> str | None:
        onde = self.cwd
        while args and args[0].startswith('-'):
            if args[0] in ('-C', '-c') and len(args) > 1:
                onde = self.caminho(args[1]) if args[0] == '-C' else onde
                args = args[1:]
            args = args[1:]
        if not args or not onde:
            return None
        sub, resto = args[0], args[1:]
        if {'--check', '--dry-run'} & set(resto):
            return None
        grava = sub in GIT_GRAVA or sub == 'worktree' and resto[:1] != ['list'] or sub == 'stash' and resto[:1] not in (['list'], ['show'])
        return f'`git {sub}`' if grava and self.pastas.protege(onde) else None

    def produz(self, inteiro: str, nome: str, args: list[str], soltos: list[str]) -> str | None:
        if (nome in PRODUZEM or nome == 'sips' and SIPS_GRAVA & set(args) or nome == 'codex' and soltos[:1] in (['exec'], ['e'])
                or nome == 'claude' and {'-p', '--print'} & set(args) or nome == 'docker' and soltos[:1] in (['run'], ['build'])):
            return f'rodar o `{nome}`'
        if re.fullmatch(r'python[\d.]*(?:\.exe)?', nome):
            return self.python(args)
        if nome in ('bash', 'sh', 'zsh', 'node') and '-c' not in args and '-e' not in args:
            inteiro = soltos[0] if soltos else ''
            args = args[args.index(inteiro) + 1:] if soltos else []
        elif '/' not in inteiro:
            return None
        return self.script(inteiro, args)

    def script(self, texto: str, args: list[str]) -> str | None:
        """Um programa de dentro das pastas protegidas; o CLI da casa passa, menos o que produz ou mede."""
        c = self.caminho(texto)
        if not c or c.endswith(os.sep) or not os.path.isfile(c) or not self.pastas.protege(c):
            return None
        if c.replace(os.sep, '/').endswith(CASA_LE):
            sub = next((a for a in args if not a.startswith('-')), '')
            return f'`bin/estudio {sub}`' if sub in CLI_PRODUZ else None
        return f'rodar `{texto}`'

    def python(self, args: list[str]) -> str | None:
        while args and args[0].startswith('-') and args[0] not in ('-c', '-m', '-'):
            args = args[2:] if args[0] in ('-X', '-W') else args[1:]
        if args[:1] == ['-m']:
            return f'rodar `python -m {args[1]}`' if args[1:2] and args[1] in ('unittest', 'pytest') else None
        if args and args[0] not in ('-c', '-'):
            return self.script(args[0], args[1:])
        dado = args[:1] == ['-c'] and len(args) > 1
        argv = ['', *(self.caminho(a) for a in args[2 if dado else 1:])]
        for codigo in ([args[1]] if dado else self.corpos):
            achado = _python_que_grava(codigo, argv, self.grava)
            if achado:
                return achado
        return None


def _python_que_grava(codigo: str, argv: list, grava) -> str | None:
    """O código dado na linha de comando que grava num caminho que ele mesmo escreve, ou que desenha com o Pillow."""
    try:
        arvore = ast.parse(codigo)
    except (SyntaxError, ValueError):
        return None
    nomes, desenha = {}, False

    def valor(n) -> str | None:
        if isinstance(n, ast.Constant):
            return n.value if isinstance(n.value, str) else None
        if isinstance(n, ast.Name):
            return nomes.get(n.id)
        if isinstance(n, ast.Subscript) and ast.unparse(n.value) == 'sys.argv' and isinstance(n.slice, ast.Constant):
            return argv[n.slice.value] if isinstance(n.slice.value, int) and 0 < n.slice.value < len(argv) else None
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Div)):
            a, b = valor(n.left), valor(n.right)
            if a is None:
                return None
            sep = '/' if isinstance(n.op, ast.Div) else ''
            return a + sep + ('$' if b is None else b)              # `$`: o que não se sabe, como no shell
        if isinstance(n, ast.Call) and n.args and getattr(n.func, 'id', getattr(n.func, 'attr', '')) in ('Path', 'join', 'expanduser'):
            partes = [valor(a) for a in n.args]
            return None if partes[0] is None else '/'.join('$' if p is None else p for p in partes)
        return None

    for n in ast.walk(arvore):                                      # em largura: os nomes de fora vêm antes
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            nome, v = n.targets[0].id, valor(n.value)
            nomes[nome] = v if nomes.get(nome, v) == v else None    # o nome com dois valores não diz qual se grava
        elif isinstance(n, ast.ImportFrom) and n.module == 'PIL' or isinstance(n, ast.Import) and any(a.name == 'PIL' for a in n.names):
            desenha = True
    for n in ast.walk(arvore):
        if not isinstance(n, ast.Call):
            continue
        f, alvos = n.func, []
        if isinstance(f, ast.Name) and f.id == 'open' and n.args:
            modo = n.args[1] if len(n.args) > 1 else next((k.value for k in n.keywords if k.arg == 'mode'), None)
            if isinstance(modo, ast.Constant) and re.search('[wax+]', str(modo.value)):
                alvos = [n.args[0]]
        elif isinstance(f, ast.Attribute):
            if f.attr in ('write_text', 'write_bytes'):
                alvos = [f.value]
            elif f.attr == 'save' and desenha:
                return 'montar uma imagem com o Pillow'
            elif getattr(f.value, 'id', '') == 'shutil' and f.attr in ('copy', 'copy2', 'copyfile', 'copytree'):
                alvos = n.args[1:2]
            elif getattr(f.value, 'id', '') in ('os', 'shutil') and f.attr in ('rename', 'replace', 'remove', 'unlink', 'move', 'rmtree'):
                alvos = n.args[:2]
        achado = grava([v for v in map(valor, alvos) if v])
        if achado:
            return achado
    return None


def motivo(tool: str, inp: dict, cwd: str, raiz: str, jogos: list[str]) -> str | None:
    """O que a chamada executa, para a recusa dizer; None se ela pode seguir."""
    if tool in FERRAMENTAS:
        alvo = str(inp.get(FERRAMENTAS[tool]) or '')
        if not alvo or not os.path.isabs(alvo) and not cwd:
            return None
        return f'`{tool}` em `{alvo}`' if Pastas(raiz, jogos).protege(os.path.join(cwd, os.path.expanduser(alvo))) else None
    cmd = str(inp.get('command') or '')
    if not cmd or len(cmd) > LIMITE:
        return None
    try:
        return _Comando(cmd, cwd, Pastas(raiz, jogos)).ler()
    except (ValueError, OSError):                                   # aspas que não fecham, pasta que não se lê: passa
        return None

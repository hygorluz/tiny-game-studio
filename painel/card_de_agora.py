"""Em que card uma ferramenta trabalha, pelo que ela faz e não pelo que cita.

O subagente que o Gerente continua num card novo guarda a descrição com que nasceu. O que diz o card de agora é o que ele
faz: a trava `card-<CHAVE>` que pega e solta, o `--dono <CHAVE>` das outras travas e da suíte, e o worktree (a branch, ou o
nome da pasta) em que grava. Só vale o que o shell executaria: a chave dentro de um texto entre aspas, de um heredoc, de um
comentário ou de um `echo` é citação e não sai daqui.

Quem só confere não faz nada disso: quem diz o card dele é a mensagem que o retoma, se abre com a chave (`declarada`).

O gancho `hooks/empresa-registrar.py` chama `fatos` com o comando inteiro, que não vai para o evento. Só biblioteca padrão.
"""

import os
import re

TTL = 1800.0                 # o do `trava pegar` sem `--ttl`
EDITA = ('Edit', 'Write', 'MultiEdit', 'NotebookEdit')
GRAVA = ('add', 'am', 'apply', 'cherry-pick', 'commit', 'merge', 'mv', 'rebase', 'rm')      # git que escreve no worktree
ANTES = ('!', '{', 'command', 'do', 'elif', 'else', 'env', 'exec', 'export', 'if', 'nohup', 'then', 'time', 'until', 'while')
VOLTAS = 40                  # valores de um `for` que valem a pena abrir

HEREDOC = re.compile(r'(?<!<)<<-?[ \t]*(["\']?)([A-Za-z_]\w*)\1([^\n]*)\n.*?(?:^[ \t]*\2[ \t]*$|\Z)', re.S | re.M)
PEDACO = re.compile(r'(?P<sep>[;&|()\n]+)|(?P<nada>[ \t\r]+|\\\n|\#[^\n]*)'
                    r'|(?P<palavra>(?:"(?:\\.|[^"\\])*"|\'[^\']*\'|\\.|[^\s;&|()"\'\\])+)', re.S)
ASPAS = re.compile(r'"((?:\\.|[^"\\])*)"|\'([^\']*)\'|\\(.)', re.S)
VARIAVEL = re.compile(r'\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))')
ATRIBUI = re.compile(r'([A-Za-z_]\w*)=(.*)', re.S)
ORIENTACAO = re.compile(r'Antes de tudo, rode\b.*\borientacao\b')         # a linha que a casa põe em todo pedido


def comandos(texto: str):
    """Os comandos do texto, cada um numa lista de palavras sem as aspas. Para no que não entende (aspas sem fim)."""
    texto, i, cmd = HEREDOC.sub(r'\3\n', texto), 0, []
    while i < len(texto) and (m := PEDACO.match(texto, i)):
        i = m.end()
        if m['palavra']:
            cmd.append(ASPAS.sub(lambda a: a[1] if a[1] is not None else a[2] if a[2] is not None else a[3], m['palavra']))
        elif m['sep'] and cmd:
            yield cmd
            cmd = []
    if cmd:
        yield cmd


class Leitor:
    """Lê os fatos de uma ferramenta. `chaves`: as dos boards da casa (`[rastreador].chaves`)."""

    def __init__(self, chaves, cwd: str = ''):
        alt = '|'.join(re.escape(k) for k in chaves)
        self.rx_chave = re.compile(rf'(?:{alt})-\d+')
        self.rx_branch = re.compile(rf'(?:[\w.-]+/)*({alt})-?(\d+)(?!\d)', re.I)
        self.rx_pasta = re.compile(rf'-wt-({alt})-(\d+)(?!\d)', re.I)
        self.pasta = cwd or '/'
        self.var = {'PWD': [self.pasta]}
        self.travas: list[list] = []
        self.card: str | None = None

    def abrir(self, palavra: str) -> list[str]:
        """A palavra com as variáveis que o próprio comando definiu; num laço, uma por volta."""
        out = [palavra]
        for nome in dict.fromkeys(a or b for a, b in VARIAVEL.findall(palavra)):
            if nome in self.var:
                out = [VARIAVEL.sub(lambda m: v if (m[1] or m[2]) == nome else m[0], x) for x in out for v in self.var[nome]]
        return out[:VOLTAS]

    def caminho(self, palavra: str) -> str:
        return os.path.normpath(os.path.join(self.pasta, os.path.expanduser(self.abrir(palavra)[0])))

    def da_branch(self, branch: str) -> str | None:
        m = self.rx_branch.match(branch)
        return f'{m[1].upper()}-{m[2]}' if m else None

    def da_pasta(self, pasta: str) -> str | None:
        """O card do worktree em que a pasta está: pela branch dele agora ou, sem ela, pelo nome da pasta. O checkout
        principal não é de card nenhum."""
        p = pasta
        while True:
            git = os.path.join(p, '.git')
            if os.path.isdir(git):
                return None
            if os.path.isfile(git):
                try:
                    with open(git, encoding='utf-8') as fh:
                        dados = os.path.join(p, fh.read().partition('gitdir:')[2].strip())
                    with open(os.path.join(dados, 'HEAD'), encoding='utf-8') as fh:
                        achado = self.da_branch(fh.read().strip().removeprefix('ref: refs/heads/'))
                    if achado:
                        return achado
                except OSError:
                    pass
                break
            if os.path.dirname(p) == p:
                break
            p = os.path.dirname(p)
        m = self.rx_pasta.search(pasta)
        return f'{m[1].upper()}-{m[2]}' if m else None

    def bash(self, texto: str):
        for cmd in comandos(texto):
            while cmd and (cmd[0] in ANTES or ATRIBUI.fullmatch(cmd[0])):
                if m := ATRIBUI.fullmatch(cmd[0]):
                    self.var[m[1]] = self.abrir(m[2])
                cmd = cmd[1:]
            if not cmd:
                continue
            if cmd[0] == 'for' and cmd[2:3] == ['in']:
                self.var[cmd[1]] = [v for p in cmd[3:] for v in self.abrir(p)][:VOLTAS]
            elif cmd[0] == 'cd' and len(cmd) > 1:
                self.pasta = self.caminho(cmd[1])
            elif cmd[0] == 'git':
                self.card = self.git(cmd[1:]) or self.card
            else:
                self.estudio(cmd)

    def git(self, args: list[str]) -> str | None:
        pasta = self.pasta
        while args and args[0].startswith('-'):
            if args[0] == '-C' and len(args) > 1:
                pasta = self.caminho(args[1])
            args = args[2 if args[0] in ('-C', '-c') else 1:]
        if not args:
            return None
        nova = next((self.abrir(b)[0] for a, b in zip(args, args[1:]) if a in ('-b', '-B', '-c', '-C')), None)
        if args[:2] == ['worktree', 'add']:
            if '--detach' in args or '-d' in args:           # pasta de passagem, para comparar ou medir
                return None
            soltos = [self.abrir(a)[0] for i, a in enumerate(args) if i > 1 and a[0] != '-' and args[i - 1] not in ('-b', '-B')]
            m = self.rx_pasta.search(soltos[0]) if soltos else None
            return next((k for b in (nova, *soltos[1:]) if b and (k := self.da_branch(b))), None) \
                or (f'{m[1].upper()}-{m[2]}' if m else None)
        if args[0] in ('checkout', 'switch'):
            return self.da_branch(nova) if nova else None
        return self.da_pasta(pasta) if args[0] in GRAVA else None

    def estudio(self, cmd: list[str]):
        """`bin/estudio trava …` e `bin/estudio suite …`, direto, por variável (`$E`) ou pelo Python."""
        for i, palavra in enumerate(cmd[:4]):
            exe = self.abrir(palavra)[0]
            if os.path.basename(exe) in ('estudio', 'empresa.py', 'suite.py') or (i == 0 and exe.startswith('$')):
                break
            if i == 0 and not os.path.basename(exe).startswith('python'):
                return
        else:
            return
        resto = cmd[i + 1:]
        opcao = dict(zip(resto, resto[1:])) | dict(p.split('=', 1) for p in resto if p.startswith('--') and '=' in p)
        dono = opcao.get('--dono', '')
        if resto[:1] in (['trava'], ['--trava']) and resto[1:2] in (['pegar'], ['soltar']) and len(resto) > 2:
            for recurso in self.abrir(resto[2]):
                chave = recurso.removeprefix('card-')
                if chave != recurso and self.rx_chave.fullmatch(chave):
                    self.travas.append(['pegar', chave, self.segundos(opcao.get('--ttl'))] if resto[1] == 'pegar' else ['soltar', chave])
            if resto[1] == 'soltar':
                return                                       # soltar o que ficou para trás não é trabalhar nele
        for d in self.abrir(dono):
            if self.rx_chave.fullmatch(d):
                self.card = d

    def segundos(self, ttl) -> float:
        try:
            return float(self.abrir(ttl)[0])
        except (TypeError, ValueError):
            return TTL


def declarada(texto: str, chaves) -> str | None:
    """A chave que a mensagem declara: a que abre a primeira linha dela, com os dois-pontos logo depois ("EST-nn: conferir…"),
    como na descrição de um subagente. Sem os dois-pontos é assunto ou citação ("EST-nn recebido, siga com…") e não declara
    nada. A linha da orientação, que a casa põe antes do pedido, não conta como a primeira."""
    for linha in texto.splitlines():
        linha = linha.strip(' \t*_`#>')
        if linha and not ORIENTACAO.match(linha):
            m = re.match(rf'((?:{"|".join(re.escape(k) for k in chaves)})-\d+)[*_`]*:', linha)
            return m[1] if m else None
    return None


def fatos(tool: str, inp: dict, cwd: str, chaves) -> dict:
    """{'travas': [['pegar', chave, segundos] ou ['soltar', chave]], 'trabalha_em': chave}; só o que há. De uma mensagem,
    {'para': o id de quem a recebe, 'retoma_em': a chave que ela declara}, e nada do texto."""
    if not chaves:
        return {}
    if tool == 'SendMessage':
        para, chave = str(inp.get('to') or ''), declarada(str(inp.get('message') or ''), chaves)
        return {**({'para': para} if re.fullmatch(r'[\w-]{1,64}', para) else {}), **({'retoma_em': chave} if chave else {})}
    x = Leitor(chaves, cwd)
    if tool in EDITA:
        arquivo = inp.get('file_path') or inp.get('notebook_path')
        x.card = x.da_pasta(os.path.dirname(x.caminho(str(arquivo)))) if arquivo else None
    elif tool == 'Bash':
        x.bash(str(inp.get('command') or ''))
    return {**({'travas': x.travas} if x.travas else {}), **({'trabalha_em': x.card} if x.card else {})}


def negadas(saida: str, travas: list) -> list[list]:
    """Das travas que o comando pediu, as que a saída dele diz estarem com outro: esse subagente não as tem."""
    return [['negada', t[1]] for t in travas if t[0] == 'pegar' and f'OCUPADO: card-{t[1]} ' in saida]

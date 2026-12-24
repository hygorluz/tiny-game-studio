"""`bin/estudio exportar <pasta>`: a cópia limpa do estúdio, para instalar noutro lugar.

Copia o que está no git e na lista VAI, tira o que é desta casa, troca nos comentários e nos documentos o que é só nome
(o do dono, as siglas, os números de card) e confere a cópia inteira. Sobrou algo da casa: diz o arquivo e a linha e não
cria a pasta. A pasta nasce pronta, com MANIFESTO.txt e um commit, sem histórico nem endereço daqui. Ao lado dela fica
`<pasta>-ficou-de-fora.txt`: o que não foi e por quê (essa lista é da casa, não da cópia).

Nome, sigla, jogo, pasta, endereço e id saem da configuração lida do mesmo commit. O que só esta casa sabe (outras
palavras que não podem sair, nomes e trechos que mudam na cópia) está em estudio/ferramentas/exportar/casa.toml.

O que muda sozinho é só prosa: comentário e docstring do programa, e os documentos. Fala do dono não se troca: aparece
na lista do que sobrou, para uma pessoa tirar. Nada é baixado nem publicado, e o `~/.claude` de ninguém é lido.
"""

import argparse
import ast
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tokenize
import tomllib
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FERRAMENTA = 'estudio/ferramentas/exportar/'
ORIGEM = 'estudio/tema/arte/origem.toml'
RETRATOS = 'estudio/tema/arte/retratos/'       # o manifesto.json de lá diz quem tem retrato em 3D
NO_LUGAR = {'templates/painel-da-copia.md': 'painel/LEIA-ME.md'}      # o texto escrito para a cópia -> o lugar dele nela
# o que só a cópia tem (README, licença, CI): vai para a raiz dela, no mesmo caminho. Uma imagem daqui fica por cima da do estúdio
PUBLICO = FERRAMENTA + 'publico/'
TESTES = FERRAMENTA + 'testes-da-copia.txt'    # os arquivos de painel/tests que servem a qualquer estúdio
A_TROCAR = FERRAMENTA + 'arte-a-trocar.txt'    # as peças que só vão pela versão nova, de publico/

# o que veio de publico/: quem exporta de uma cópia já o tem na raiz
DA_COPIA = ('.editorconfig', '.github/', 'CHANGELOG.md', 'CODE_OF_CONDUCT.md', 'CONTRIBUTING.md', 'LICENSE', 'README.md', 'README.pt-BR.md',
            'SECURITY.md', 'docs/')

# O que pode ir (a pasta termina em "/"). Coisa nova fora daqui não vai até alguém a pôr na lista.
VAI = ('.claude/settings.json', '.gitattributes', '.gitignore', 'AGENTE-DE-FORA.md', 'AGENTS.md', 'AVISOS.md', 'CLAUDE.md', 'REGRAS.md', 'bin/',
       'estudio/estagios.md', 'estudio/exemplo/', 'estudio/ferramentas/captura/', 'estudio/ferramentas/retratos/',
       'estudio/fluxo.md', 'estudio/organograma.toml',
       'estudio/setores/', 'estudio/tema/', 'manual/como-o-estudio-trabalha.md', 'manual/outros-programas.md', 'painel/', 'skills/',
       'templates/base/', 'templates/decisoes.md', *NO_LUGAR, *DA_COPIA)
# O que não vai, mesmo dentro de uma pasta da lista de cima, com o motivo
FICA = [(c, 'é desta casa') for c in config.DA_CASA] + [
    ('painel/tests/', f'só vão os testes de {TESTES}'),
    ('skills/knowledge-base/scripts/test_kb.py', 'os testes não vão na cópia'),
    (FERRAMENTA, 'serve só para exportar daqui'),
    ('estudio/tema/brief.md', 'é o pedido desta casa para o painel'),
    ('LEIA-ME.md', f'no lugar dele vão os READMEs de {PUBLICO}'),
    ('skills/game-request/', f'tem trecho de um projeto sem licença para isso; no lugar dela vai a de {PUBLICO}'),
    *((alvo, f'no lugar dele vai o {de}') for de, alvo in NO_LUGAR.items()),
    *((c, 'descreve uma empresa de software, não um estúdio de jogos') for c in (
        'painel/organograma.toml', 'painel/instalar-claude-code.sh', 'painel/systemd/', 'skills/knowledge-base/')),
]
# O que os documentos citam e só existe depois do `instalar` ou do uso. A pasta dos testes nasce com o primeiro teste da casa nova
# e só pode ser citada como pasta: um teste citado pelo nome é um que não foi.
NASCE = ('estudio/estudio.toml', 'estudio/trello.toml', 'estudio/decisoes.md', 'estudio/base/', 'estudio/dados/', 'estudio/mockups/', 'estudio/passagem/',
         'painel/dados/', 'painel/passagem/')
IMAGENS = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.ttf', '.otf', '.woff', '.woff2')
SEGREDO = re.compile(r'\b(?:sk-[\w-]{20,}|gh[pousr]_\w{30,}|github_pat_\w{20,}|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}'
                     r'|ATTA\w{30,}|eyJ[\w-]{20,}\.[\w-]{20,}\.)|-----BEGIN [A-Z ]*PRIVATE KEY')
# o código que o Claude dá ao conector de cada pessoa; o de exemplo começa por 01234567
CONECTOR = re.compile(r'(?<![0-9a-f])(?!01234567-)[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?![0-9a-f])')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', re.I)


class Recusa(Exception):
    """O exportar não pode seguir; a mensagem diz por quê."""


# ------------------------------------------------------------------ o que está no git
def git(raiz: str, *args: str) -> bytes:
    r = subprocess.run(['git', '-C', raiz, *args], capture_output=True)
    if r.returncode:
        raise Recusa(f'git {args[0]}: {r.stderr.decode(errors="replace").strip()}')
    return r.stdout


def do_git(raiz: str, commit: str) -> dict[str, tuple[bytes, bool]]:
    """caminho -> (conteúdo, executável), do commit. O que está na pasta e não no git não aparece."""
    out = {}
    with tarfile.open(fileobj=io.BytesIO(git(raiz, 'archive', '--format=tar', commit))) as tar:
        for m in tar:
            if m.isfile():
                out[m.name] = (tar.extractfile(m).read(), bool(m.mode & 0o100))
            elif not m.isdir():
                raise Recusa(f'{m.name} é um atalho: a cópia só leva arquivos')
    return out


def na_lista(caminho: str, lista) -> bool:
    return any(caminho == x or x.endswith('/') and caminho.startswith(x) for x in lista)


# ------------------------------------------------------------------ o que é desta casa
class Casa:
    """O que identifica esta casa, da configuração do commit, e os nomes do estúdio inventado que entram no lugar."""

    def __init__(self, arquivos: dict, autores: str = '', pasta_pessoal: str = ''):
        ler = lambda c: tomllib.loads(arquivos[c][0].decode()) if c in arquivos else {}
        cfg, exemplo, extra = ler('estudio/estudio.toml'), ler('estudio/exemplo/estudio.toml'), ler(FERRAMENTA + 'casa.toml')
        if not (cfg.get('dono') or {}).get('nome') or not (cfg.get('estudio') or {}).get('sigla'):
            raise Recusa('sem o nome do dono e a sigla em estudio/estudio.toml não sei o que procurar na cópia')
        self.dono, self.estudio, self.sigla = cfg['dono']['nome'], cfg['estudio'].get('nome', ''), cfg['estudio']['sigla']
        jogos, inventados = cfg.get('jogo') or [], [j['chave'] for j in exemplo.get('jogo') or []]
        self.siglas = {self.sigla: (exemplo.get('estudio') or {}).get('sigla') or config.CAMPOS['estudio']['sigla'][0]}
        self.siglas |= {j['chave']: inventados[i] if i < len(inventados) else 'JOGO' for i, j in enumerate(jogos)}
        self.nomes, self.trocas, self.itens, self.tirar, self.fica = (extra.get(k) or [] for k in ('nome', 'troca', 'item', 'tirar', 'fica'))
        self.autor = extra.get('autor') or {}
        lista = arquivos.get(TESTES, (b'', False))[0].decode().splitlines()
        self.testes = {'painel/tests/' + x.strip() for x in lista if x.strip() and not x.startswith('#')}
        if 'README.md' in arquivos and TESTES not in arquivos:                     # quem exporta já é uma cópia: vão os que ela tem
            self.testes = {c for c in arquivos if c.startswith('painel/tests/')}
        if self.testes - set(arquivos):
            raise Recusa(f'{TESTES} pede um teste que não existe: {", ".join(sorted(self.testes - set(arquivos)))}')
        self.pode = {(x['arquivo'], x['termo'].lower()) for x in extra.get('pode') or []}
        # cada termo com o nome do que ele é
        termos = [(self.dono, 'o nome do dono'), (self.estudio, 'o nome do estúdio'), (pasta_pessoal, 'um caminho desta máquina'),
                  (os.path.dirname(pasta_pessoal) + '/', 'um caminho desta máquina'), (os.path.basename(pasta_pessoal), 'o usuário desta máquina')]
        termos += [(p, 'palavra desta casa') for p in extra.get('palavras') or []]
        for linha in autores.splitlines():        # quem assina os commits: o nome inteiro, os sobrenomes e o e-mail
            if '@' in linha:
                termos += [(linha, 'o e-mail do dono'), (linha.split('@')[0], 'o e-mail do dono')]
            else:
                termos += [(p, 'o nome do dono') for p in [linha, *linha.split()] if len(p) > 3]
        for j in jogos:
            termos += [(j['chave'], 'a sigla de um jogo'), (j['nome'], 'um jogo da casa'), (j.get('repo') or '', 'a pasta de um jogo'),
                       (os.path.basename(j.get('repo') or ''), 'a pasta de um jogo')]
        termos.append((self.sigla, 'a sigla da casa'))
        for b in cfg.get('board') or []:
            partes = b.get('url', '').rstrip('/').split('/')
            termos += [(b.get('url', ''), 'um board da casa'), (b.get('id', ''), 'um id do Trello')]
            termos += [(p, 'um board da casa') for p in partes[4:]]
        termos += [(x, 'um id do Trello') for x in _textos(ler('estudio/trello.toml')) if re.fullmatch(r'[0-9a-f]{24}', x)]
        self.termos = {t.lower(): que for t, que in reversed(termos) if t.strip('/')}
        self.falas = sorted({f for c, (b, _) in arquivos.items() if na_lista(c, ('estudio/decisoes.md', 'estudio/decisoes/'))
                             for f in _falas(b.decode())})
        chaves = '|'.join(map(re.escape, [*self.siglas, config.INTERNA]))
        b = r'(?:[ \t]*\n[ \t]*(?:#|//|\*)?[ \t]*|[ \t]+)'        # o espaço entre duas palavras, também na quebra de linha
        k = rf'(?:{chaves})-\d+'
        ks = rf'{k}(?:(?:,?{b}e{b}|[,;]{b}|/|\+|{b}·{b}){k})*'
        self.sem_chave = [(re.compile(rx, re.M), por) for rx, por in (
            (rf'{b}?\({ks}\)', ''),                                              # "(CHAVE-1, CHAVE-2)" some inteiro
            (rf'\({ks}[,;:]{b}', '('),
            (rf'[,;:]?{b}{ks}\)', ')'),
            (rf',{b}(?:no|pelo){b}{ks}(?=[,.;)])', ''),
            (rf'^([ \t]*(?:#|//|/\*+|\*)?[ \t]*){ks}:{b}(?=\w)', r'\1'),         # a frase que começa pela chave
        )]
        self.rx_chave = re.compile(rf'\b({chaves})-\d+')
        self.rx_sigla = re.compile(rf'\b({"|".join(map(re.escape, self.siglas))})\b')
        self.rx_minuscula = re.compile(rf'\b({"|".join(re.escape(s.lower()) for s in self.siglas)})-(?=nn\b|<|[a-z])|'
                                       rf'\b({"|".join(re.escape(s.lower()) for s in self.siglas)})-\d+')
        nome, est = re.escape(self.dono), re.escape(self.estudio or self.dono)
        self.rx_estudio = re.compile(rf'(\b(?:o|do|ao|pelo|no|O|Do|Ao|Pelo|No) )?(?<!\w){est}(?!\w)')
        self.rx_regra = re.compile(rf'\b([Rr]egras?|[Dd]ecis(?:ão|ões)) d[oe] {nome}(?:,? (?:de |em )?\d{{4}}-\d\d-\d\d(?: [\d:]+)?)?(?!\w)')
        self.rx_com_artigo = re.compile(rf'\b(o|do|ao|pelo|no|O|Do|Ao|Pelo) {nome}\b')
        self.rx_nome = re.compile(rf'(^|[.!?:] )?\b{nome}\b')
        # o nome e, depois de dois-pontos ou vírgula, aspas; ou as aspas e, logo depois, o nome entre parênteses: é fala
        self.rx_fala = re.compile(rf'{nome}[^"“.;)]{{0,60}}[:,(][\s#/*>]*["“]|["”][\s#/*>]*\(?{nome}, \d{{4}}-')


    def sobras(self, caminho: str, t: str) -> list[tuple[int, str]]:
        """(a posição, o que é) de cada termo da casa em `t`, a palavra inteira: a sigla de três letras não acha uma palavra que
        começa por ela."""
        baixo, out = t.lower(), []
        for termo, que in self.termos.items():
            if termo in baixo and (caminho, termo) not in self.pode:
                fim = r'(?![^\W_])' if termo[-1].isalnum() else ''
                out += [(m.start(), que) for m in re.finditer(rf'(?<![^\W_]){re.escape(termo)}{fim}', t, re.I)]
        return out


def _textos(v) -> list[str]:
    if isinstance(v, dict):
        return [t for x in v.values() for t in _textos(x)]
    if isinstance(v, list):
        return [t for x in v for t in _textos(x)]
    return [str(v)]


def _corrido(t: str) -> str:
    """O texto numa linha só, sem a marca de comentário no começo de cada uma: fala quebrada em duas também se acha."""
    return re.sub(r'\s+', ' ', re.sub(r'\n[ \t]*(?:#|//|\*|>)?[ \t]*', ' ', t))


def _falas(decisoes: str) -> list[str]:
    """As falas do dono: o que está entre aspas na primeira linha de cada decisão datada."""
    return [f for linha in decisoes.splitlines() if re.match(r'- \*\*\d{4}-\d\d-\d\d\*\*', linha)
            for f in re.findall(r'"([^"]{12,})"', linha)]


# ------------------------------------------------------------------ a troca: só a prosa
def prosa(t: str, casa: Casa) -> str:
    """Um comentário ou um documento sem os números de card, as siglas e o nome solto do dono."""
    for rx, por in casa.sem_chave:
        t = rx.sub(por, t)
    t = casa.rx_chave.sub(lambda m: casa.siglas.get(m[1], m[1]) + '-nn', t)
    t = casa.rx_sigla.sub(lambda m: casa.siglas[m[1]], t)
    t = casa.rx_minuscula.sub(lambda m: casa.siglas[(m[1] or m[2]).upper()].lower() + ('-nn' if m[2] else '-'), t)
    if casa.estudio:
        t = casa.rx_estudio.sub(lambda m: f'{m[1]}estúdio' if m[1] else 'Estúdio' if re.fullmatch(r'\W*', t[:m.start()]) else 'o estúdio', t)
    partes, fim = [], 0                          # o parágrafo que traz uma fala fica como está: uma pessoa decide
    for m in re.finditer(r'(?:[^\n]*\S[^\n]*(?:\n|$))+', t):
        p = m[0]
        if not casa.rx_fala.search(p):
            p = casa.rx_regra.sub(lambda x: x[1] + ' da casa', p)
            p = casa.rx_com_artigo.sub(r'\1 dono', p)
            p = casa.rx_nome.sub(lambda x: f'{x[1]}O dono' if x[1] is not None else 'o dono', p)
        partes += [t[fim:m.start()], p]
        fim = m.end()
    return ''.join(partes) + t[fim:]


def _com_docstring(arvore) -> list:
    return [no for no in ast.walk(arvore) if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and ast.get_docstring(no, clean=False) is not None]


def _py(t: str) -> list[tuple[int, int]]:
    """Onde estão os comentários e as docstrings."""
    linhas = [0]
    for linha in t.splitlines(keepends=True):
        linhas.append(linhas[-1] + len(linha))
    out = [(linhas[k.start[0] - 1] + k.start[1], linhas[k.end[0] - 1] + k.end[1])
           for k in tokenize.generate_tokens(io.StringIO(t).readline) if k.type == tokenize.COMMENT]
    onde = lambda lin, col: linhas[lin - 1] + len(t[linhas[lin - 1]:linhas[lin]].encode()[:col].decode())      # o ast conta em bytes
    for no in _com_docstring(ast.parse(t)):
        d = no.body[0]
        a, b = onde(d.lineno, d.col_offset), onde(d.end_lineno, d.end_col_offset)
        n = 3 if t[b - 3:b] in ('\"\"\"', "\'\'\'") else 1      # sem as aspas da docstring
        out.append((t.index(t[b - 1], a) + n, b - n))
    return sorted(out)


def _sh(t: str) -> list[tuple[int, int]]:
    return [m.span(1) for m in re.finditer(r'(?m)(?:^[ \t]*|[ \t]{2,})(#(?!!)[^\n]*)$', t)]


def _toml(t: str) -> list[tuple[int, int]]:
    rx = re.compile(r'"""(?:\\.|[^\\])*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'|(#[^\n]*)', re.S)
    return [m.span(1) for m in rx.finditer(t) if m[1]]


def _css(t: str) -> list[tuple[int, int]]:
    return [m.span(1) for m in re.finditer(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|(/\*.*?\*/)', t, re.S) if m[1]]


RX_JS = re.compile(r'(//[^\n]*|/\*.*?\*/)|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|([\w$]+|\s+|.)', re.S)
RX_REGEX = re.compile(r'/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*')


def _js(t: str) -> list[tuple[int, int]]:
    """Os comentários de um JavaScript, sem se enganar com `//` dentro de texto, de expressão regular ou de crase."""
    out, i, pilha, antes = [], 0, [], ''          # pilha: '`' dentro de uma crase, '{' uma chave aberta
    while i < len(t):
        if pilha and pilha[-1] == '`':
            if t[i] == '\\':
                i += 2
            elif t[i] == '`':
                pilha.pop()
                antes, i = ')', i + 1
            elif t.startswith('${', i):
                pilha.append('{')
                antes, i = '{', i + 2
            else:
                i += 1
            continue
        # uma barra começa uma expressão regular quando não vem depois de um valor
        if t[i] == '/' and t[i + 1:i + 2] not in ('/', '*') and (not antes or antes in '(,=:[!&|?{};+-*%~^<>'
                                                                 or antes in ('return', 'typeof', 'case', 'in', 'of', 'void', 'await')):
            m = RX_REGEX.match(t, i)
            if m:
                i, antes = m.end(), ')'
                continue
        m = RX_JS.match(t, i)
        i = m.end()
        if m[1]:
            out.append(m.span(1))
        elif m[2] is None:
            antes = ')'                            # um texto entre aspas é um valor
        elif not m[2].isspace():
            antes = m[2]
            if antes in ('`', '{'):
                pilha.append(antes)
            elif antes == '}' and pilha:
                pilha.pop()
    if pilha:
        raise Recusa('um JavaScript com crase ou chave que não fecha: não sei separar os comentários dele')
    return out


def _html(t: str) -> list[tuple[int, int]]:
    out = [m.span() for m in re.finditer(r'<!--.*?-->', t, re.S)]
    for tag, le in (('script', _js), ('style', _css)):
        for m in re.finditer(rf'<{tag}\b[^>]*>(.*?)</{tag}>', t, re.S):
            out += [(m.start(1) + a, m.start(1) + b) for a, b in le(m[1])]
    return sorted(out)


COMENTARIOS = {'.py': _py, '.sh': _sh, '.service': _sh, '.toml': _toml, '.css': _css, '.js': _js, '.mjs': _js, '.html': _html}
PROSA = ('.md', '.txt')


def _tipo(caminho: str, t: str) -> str:
    return os.path.splitext(caminho)[1] or ('.sh' if t.startswith('#!') and 'sh' in t.split('\n', 1)[0] else '')


def programa(caminho: str, t: str):
    """O que o arquivo faz, sem os comentários: tem de ser igual antes e depois da troca."""
    ext = _tipo(caminho, t)
    if ext == '.py':
        arvore = ast.parse(t)
        for no in _com_docstring(arvore):
            no.body[0].value.value = ''
        return ast.dump(arvore)
    if ext == '.toml':
        return tomllib.loads(t)
    if ext == '.json':
        return re.sub(r'"(?:\\.|[^"\\])*"', '""', t)
    fora, fim = [], 0
    for a, b in COMENTARIOS[ext](t):
        fora.append(t[fim:a])
        fim = b
    return [linha.rstrip() for linha in (''.join(fora) + t[fim:]).split('\n') if linha.strip()]      # linha só de comentário pode sumir


def _juntos(t: str, trechos) -> list[tuple[int, int]]:
    """Comentários de linha seguidos viram um trecho só: a frase quebrada em duas linhas se troca inteira."""
    out = []
    for a, b in trechos:
        if out and re.fullmatch(r'\n[ \t]*', t[out[-1][1]:a]) and t[out[-1][0]] == t[a] and t[a] in '#/':
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def limpar(caminho: str, t: str, casa: Casa) -> str:
    """O texto de um arquivo com a prosa trocada; o programa não muda."""
    ext = _tipo(caminho, t)
    if ext in PROSA:
        return sem_testes(prosa(t, casa), casa.testes) if ext == '.md' else prosa(t, casa)
    if caminho == ORIGEM:
        return origem_da_copia(t, casa)
    if ext == '.json':
        novo = prosa(t, casa)
    elif ext in COMENTARIOS:
        partes, fim = [], 0
        for a, b in _juntos(t, COMENTARIOS[ext](t)):
            partes += [t[fim:a], prosa(t[a:b], casa)]
            fim = b
        novo = ''.join(partes) + t[fim:]
    else:
        return t
    if programa(caminho, novo) != programa(caminho, t):
        raise Recusa(f'{caminho}: a troca nos comentários mudou o programa')
    return novo


def trocar_trechos(copia: dict, casa: Casa) -> list[str]:
    """As trocas escritas em casa.toml, também no programa: [[nome]] em todo arquivo, [[troca]] um trecho de um arquivo, [[item]]
    um item de lista de um documento, [[tirar]] cada linha, parágrafo ou seção que tem um texto. Devolve as que não acharam o trecho: o texto mudou, e o `conferir` diz se sobrou algo dele."""
    perdidas = []
    for x in casa.tirar:
        c, tem = x['arquivo'], re.escape(x['tem'])
        rx = {'linha': rf'(?m)^.*{tem}.*\n', 'paragrafo': rf'(?m)^(?:.+\n)*?.*{tem}.*\n(?:.+\n)*\n?',
              'secao': rf'(?ms)^## [^\n]*{tem}.*?(?=^## |\Z)'}[x['o_que']]
        t, n = re.subn(rx, '', copia[c][0].decode()) if c in copia else ('', 0)
        if n:
            copia[c] = (t.rstrip('\n').encode() + b'\n' if x['o_que'] == 'secao' else t.encode(), copia[c][1])
        else:
            perdidas.append(f'{c}: "{x["tem"]}"')
    for c, (dados, x) in copia.items():
        if b'\0' not in dados:
            for n in casa.nomes:
                dados = dados.replace(n['de'].encode(), n['para'].encode())
            copia[c] = (dados, x)
    for x in casa.trocas + casa.itens:
        c, de = x['arquivo'], x.get('de') or x['comeca']
        t = copia[c][0].decode() if c in copia else ''
        if t.count(de) > 1:
            raise Recusa(f'casa.toml: em {c}, "{de[:60]}" aparece {t.count(de)} vezes, e devia ser uma: acerte a troca')
        if de not in t:
            perdidas.append(f'{c}: "{" ".join(de.split())[:80]}"')
            continue
        i = t.index(de)
        fim = i + len(de) if 'de' in x else re.compile(r'\n(?=\S|\n)|\Z').search(t, i).end()
        para = x['para'] if 'de' in x or not x['para'] else x['para'].strip('\n') + '\n'
        copia[c] = ((t[:i] + para + t[fim:]).encode(), copia[c][1])
    return perdidas


def origem_da_copia(t: str, casa: Casa) -> str:
    """O origem.toml sem as peças que não vão e sem as linhas `card`."""
    antes = {p['arquivo'].removeprefix(PUBLICO): p for p in sorted(tomllib.loads(t).get('peca') or [], key=lambda p: p['arquivo'].startswith(PUBLICO))}
    cabeca, *blocos = re.split(r'(?m)^(?=\[\[peca\]\])', t)
    lidos = [(tomllib.loads(b)['peca'][0], b) for b in blocos]
    trocadas = {p['arquivo'].removeprefix(PUBLICO) for p, _ in lidos if p['arquivo'].startswith(PUBLICO) and p.get('vai')}
    vao = [b.replace(f'arquivo = "{PUBLICO}', 'arquivo = "', 1) for p, b in lidos if p.get('vai') and p['arquivo'] not in trocadas
           and not na_lista(p['arquivo'], [f['arquivo'] for f in casa.fica])]
    cabeca = re.sub(r'(?m)^#   card .*\n', '', cabeca)
    novo = prosa(cabeca + ''.join(re.sub(r'(?m)^card = .*\n', '', b) for b in vao), casa)
    for p in tomllib.loads(novo).get('peca') or []:
        if any(p[k] != antes[p['arquivo']][k] for k in ('sha256', 'origem', 'vai')):
            raise Recusa(f'{ORIGEM}: a limpeza mudou o bloco de {p["arquivo"]}')
    return novo


def setores_em_branco(setores: list[str]) -> str:
    """O estudio/decisoes/setores.md de uma casa nova: as seções que as cartas citam, sem decisão nenhuma."""
    linhas = ['# Decisões do dono, por setor', '',
              'As cartas de `estudio/setores/` dizem a regra geral. Aqui fica o que é só desta casa: o que o dono decidiu sobre cada',
              'setor, com a data, as palavras dele e o card. O título de cada seção é o `id` do setor em `estudio/organograma.toml`; a',
              '`todos` vale para todos. Se a carta e a decisão divergem, vale a decisão. Uma decisão por item:', '',
              '    - **AAAA-MM-DD** · "as palavras do dono, letra por letra" · CHAVE-nn', '      O que ela muda na regra geral, numa frase.', '']
    for s in ['todos', *setores]:
        linhas += [f'## {s}', '']
        if s == 'qa':
            linhas += ['A quarentena dos testes instáveis (a regra está na carta, em "Quarentena de testes"):', '',
                       '| Jogo | Arquivo e função | Motivo | Desde | Card do conserto |', '|---|---|---|---|---|',
                       '| nenhum teste em quarentena | | | | |', '']
    return '\n'.join(linhas)


# ------------------------------------------------------------------ a conferência
def conferir(copia: dict, casa: Casa, proibidas: dict) -> list[str]:
    """O que sobrou da casa na cópia, uma linha cada: "arquivo:linha: o que é: o trecho". Lista vazia: pode sair."""
    sobra = []
    for c, (dados, _) in sorted(copia.items()):
        sobra += [f'{c}: {que}, no nome do arquivo' for _, que in casa.sobras(c, c)]
        sha = hashlib.sha256(dados).hexdigest()
        if sha in proibidas:
            sobra.append(f'{c}: é a peça proibida {proibidas[sha]}')
        try:
            t, binario = dados.decode(), b'\0' in dados
        except UnicodeDecodeError:
            t, binario = dados.decode('latin-1'), True
        if binario:                                  # termo curto aparece por acaso num binário
            sobra += [f'{c}: {que}, dentro do arquivo' for i, que in casa.sobras(c, t) if not que.startswith('a sigla')]
            continue
        achados = {}
        segredos = {t.count('\n', 0, m.start()) for m in SEGREDO.finditer(t)}
        for i, que in casa.sobras(c, t) + [(m.start(), 'um e-mail') for m in EMAIL.finditer(t)] + [
                (m.start(), 'o código de um conector') for m in CONECTOR.finditer(t)] + [(m.start(), 'parece uma chave secreta') for m in SEGREDO.finditer(t)]:
            achados.setdefault(t.count('\n', 0, i), set()).add(que)
        linhas = t.split('\n')
        for n, ques in sorted(achados.items()):
            sobra.append(f'{c}:{n + 1}: {", ".join(sorted(ques))}: {"(não mostro)" if n in segredos else linhas[n].strip()[:140]}')
        corrido = _corrido(t)
        # a fala curta pode ser uma frase comum: só conta entre aspas
        sobra += [f'{c}: uma fala do dono: "{f[:100]}"' for f in casa.falas if (f if len(f) > 40 else f'"{f}"') in corrido]
    pecas = {p['arquivo']: p for p in tomllib.loads(copia[ORIGEM][0].decode()).get('peca') or []} if ORIGEM in copia else {}
    for c, (dados, _) in sorted(copia.items()):
        if c.lower().endswith(IMAGENS):
            p = pecas.pop(c, None)
            if p is None:
                sobra.append(f'{c}: sem origem em {ORIGEM}')
            elif p['sha256'] != hashlib.sha256(dados).hexdigest():
                sobra.append(f'{c}: mudou e a origem dela não foi revista')
    return sobra + [f'{ORIGEM}: diz a origem de {c}, que não está na cópia' for c in pecas]


PENDENTE = re.compile(r'\x5bPENDENTE\b[^\]\n]*|<TITULAR[>]')      # escrito assim para não achar esta própria linha


def pendentes(copia: dict) -> list[str]:
    """O que alguém ainda tem de preencher antes de a cópia ir a público."""
    return [f'{c}:{n}: falta preencher: {m[0]}' for c, (dados, _) in sorted(copia.items()) if b'\0' not in dados
            for n, linha in enumerate(dados.decode(errors='replace').split('\n'), 1) for m in PENDENTE.finditer(linha)]


def arte_antiga(copia: dict, arquivos: dict) -> list[str]:
    """As peças de A_TROCAR que ainda iriam com o desenho antigo: falta a nova em publico/, ou o antigo está na cópia com outro nome."""
    linhas = arquivos.get(A_TROCAR, (b'', False))[0].decode().splitlines()
    antigas = dict(x.split()[:2] for x in linhas if x.strip() and not x.startswith('#'))
    out = [f'{c}: a versão nova ainda não está em {PUBLICO}' for c in antigas.values() if PUBLICO + c not in arquivos]
    faltam = {c for c in antigas.values() if PUBLICO + c not in arquivos}
    for c, (dados, _) in sorted(copia.items()):
        velha = antigas.get(hashlib.sha256(dados).hexdigest())
        if velha and c not in faltam:
            out.append(f'{c}: é o desenho antigo de {velha}')
    return out


# do README para a página do projeto no GitHub (o CI, os avisos de segurança): não é arquivo
RX_GITHUB = re.compile(r'(?:\.\./)+(?:actions|issues|pulls|releases|security)/')
RX_LINK = re.compile(r'\]\(([^)\s#]+)(?:#[^)]*)?\)')
RX_TESTE = re.compile(r'(?:\b([Oo]s?|[Uu]m)\s(?:teste\s+)?)?`(?:painel/tests/)?(test_\w+)(?:\.py)?`')


def sem_testes(t: str, vao=()) -> str:
    """Um documento que cita um teste do painel pelo arquivo: se ele não vai na cópia, a frase diz isso."""
    def frase(m):
        if f'painel/tests/{m[2]}.py' in vao:
            return m[0]
        abre = re.search(r'(?:^|[.!?]|\n[ \t]*[-*]|\n[ \t]*\n)\s*$', t[:m.start()])
        return (m[1] or ('Um' if abre else 'um')) + ' teste que não veio nesta cópia'
    return RX_TESTE.sub(frase, t)


def quebrados(copia: dict, fora=()) -> list[str]:
    """Os links e os caminhos que um documento cita e a cópia não tem. `fora`: o que ficou de fora, para achar também a pasta e o
    arquivo da raiz que não foram."""
    pastas = {c[:i + 1] for c in copia for i, letra in enumerate(c) if letra == '/'}
    raizes = '|'.join(sorted(re.escape(p) for p in {*(p for p in pastas if p.count('/') == 1), *(re.match(r'[^/]+/?', c)[0] for c in fora)} - set(copia)))
    rx = re.compile(rf'(?<![\w/.~>-])(?:\$\w+/)?((?:{raizes})[\w./-]*+)(?![<*{{])')
    tem = lambda c: c in copia or c.rstrip('/') + '/' in pastas or na_lista(c, NASCE) or c.rstrip('/') + '/' in (*NASCE, 'painel/tests/')
    out = []
    for c, (dados, _) in sorted(copia.items()):
        if c.endswith('.md'):
            for n, linha in enumerate(dados.decode().split('\n'), 1):
                citados = {os.path.normpath(os.path.join(os.path.dirname(c), m[1])) for m in RX_LINK.finditer(linha)
                           if ':' not in m[1] and not RX_GITHUB.match(m[1])}
                ditos = {m[1].rstrip('.-') for m in rx.finditer(RX_LINK.sub('', linha))}
                citados |= {d for d in ditos if os.path.join(os.path.dirname(c), d) not in copia}      # `LEIA-ME.md` é o da pasta do documento
                out += [f'{c}:{n}: cita {x}, que não está na cópia' for x in sorted(citados) if not tem(x)]
    return out


# ------------------------------------------------------------------ montar e gravar
def montar(arquivos: dict, casa: Casa) -> tuple[dict, list[tuple[str, str]]]:
    """(a cópia, o que ficou de fora com o motivo)."""
    pecas = {p['arquivo']: p for p in tomllib.loads(arquivos[ORIGEM][0].decode()).get('peca') or []} if ORIGEM in arquivos else {}
    copia, fora = {}, []
    for c, v in sorted(arquivos.items()):
        porque = next((m for x, m in [*FICA, *((f['arquivo'], f['porque']) for f in casa.fica)] if na_lista(c, (x,))), '')
        if (c in NO_LUGAR.values() or c.startswith('skills/game-request/')) and not {*NO_LUGAR, FERRAMENTA + 'casa.toml'} & set(arquivos):      # quem exporta já é uma cópia: o texto é este
            porque = ''
        if c.startswith(PUBLICO) or c in casa.testes:
            porque = ''
        if not porque and not na_lista(c, (*VAI, PUBLICO)):
            porque = 'não está na lista do que pode ir (VAI, em painel/exportar.py)'
        if not porque and c.lower().endswith(IMAGENS) and not (pecas.get(c) or {}).get('vai'):
            porque = (pecas.get(c) or {}).get('porque') or f'sem origem em {ORIGEM}'
        if porque:
            fora.append((c, porque))
        else:
            copia[c] = v
    for de, alvo in NO_LUGAR.items():
        if de in copia:
            copia[alvo] = copia.pop(de)
    for c in [c for c in copia if c.startswith(PUBLICO)]:
        alvo = c.removeprefix(PUBLICO)
        if alvo in copia and alvo.lower().endswith(IMAGENS):
            fora.append((alvo, f'no lugar dela vai a de {PUBLICO}'))
        elif alvo in copia:
            raise Recusa(f'{c} e um arquivo do estúdio disputam o mesmo lugar na cópia: {alvo}')
        copia[alvo] = copia.pop(c)
    casa.perdidas = trocar_trechos(copia, casa)
    for c, (dados, x) in copia.items():
        if b'\0' not in dados and not c.lower().endswith(IMAGENS):
            copia[c] = (limpar(c, dados.decode(), casa).encode(), x)
    lista = RETRATOS + 'manifesto.json'
    if lista in copia:                               # quem ficou de fora (o CEO desta casa) sai também da lista
        com = [k for k in json.loads(copia[lista][0])['retratos'] if f'{RETRATOS}{k}.webp' in copia]
        copia[lista] = ((json.dumps({'retratos': com}) + '\n').encode(), copia[lista][1])
    equipe = tomllib.loads(arquivos['estudio/organograma.toml'][0].decode())
    copia['estudio/decisoes/setores.md'] = (setores_em_branco([s['id'] for s in equipe['setor']]).encode(), False)
    return copia, fora


def manifesto(copia: dict) -> str:
    linhas = ['# Estúdio de jogos, para instalar.',
              f'# Exportada em {date.today().isoformat()}: {len(copia)} arquivos. Cada linha: o SHA-256, o tamanho em bytes e o caminho.', '']
    return '\n'.join(linhas + [f'{hashlib.sha256(d).hexdigest()}  {len(d):>8}  {c}' for c, (d, _) in sorted(copia.items())]) + '\n'


def gravar(copia: dict, pasta: str, autor: dict):
    """A pasta com os arquivos e um commit. O git não lê a configuração de ninguém: nem nome, nem e-mail, nem ganchos. O autor é o do
    casa.toml, e fica na configuração da pasta: o commit seguinte, feito nela, também não sai com o nome que a máquina põe."""
    nome, email = autor.get('nome') or 'Estúdio', autor.get('email') or 'estudio@localhost'
    for c, (dados, executavel) in copia.items():
        alvo = os.path.join(pasta, c)
        os.makedirs(os.path.dirname(alvo), exist_ok=True)
        with open(alvo, 'wb') as f:
            f.write(dados)
        os.chmod(alvo, 0o755 if executavel else 0o644)
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env |= {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
    env |= {f'GIT_{q}_{k}': v for q in ('AUTHOR', 'COMMITTER') for k, v in (('NAME', nome), ('EMAIL', email))}
    fixa = [['config', 'user.name', nome], ['config', 'user.email', email]] if autor else []
    for args in (['init', '-q', '-b', 'main', '--template='], *fixa, ['add', '-A', '-f'], ['commit', '-q', '-m', 'O estúdio, pronto para instalar']):
        r = subprocess.run(['git', '-C', pasta, *args], capture_output=True, text=True, env=env)
        if r.returncode:
            raise Recusa(f'git {args[0]} na cópia: {r.stderr.strip()}')


def exportar(raiz: str, destino: str, commit: str = 'HEAD', rascunho: bool = False) -> tuple[dict, list, list[str]]:
    """(a cópia, o que ficou de fora, o que falta acertar). Só cria `destino` quando não falta nada. No rascunho, o que ainda se vai
    preencher só é avisado; o que é da casa recusa sempre."""
    if os.path.lexists(destino) and (os.path.islink(destino) or not os.path.isdir(destino) or os.listdir(destino)):
        raise Recusa(f'{destino} já existe e não está vazia: o exportar só escreve em pasta nova')
    if os.path.realpath(destino).startswith(os.path.realpath(raiz) + os.sep):
        raise Recusa('a cópia não pode ficar dentro da pasta do estúdio')
    arquivos = do_git(raiz, commit)
    casa = Casa(arquivos, git(raiz, 'log', '--format=%an%n%ae', commit).decode(), os.path.expanduser('~'))
    copia, fora = montar(arquivos, casa)
    for x in casa.perdidas:
        print(f'aviso: uma troca do casa.toml não achou o trecho dela, que mudou ou saiu. {x}', file=sys.stderr)
    lista = arquivos.get(FERRAMENTA + 'proibidas.txt', (b'', False))[0].decode().splitlines()
    proibidas = dict(x.split()[:2] for x in lista if x.strip() and not x.startswith('#'))
    sobra = conferir(copia, casa, proibidas)
    sobra += quebrados(copia, [c for c, _ in fora])
    if 'README.md' not in copia:
        sobra.append(f'README.md: falta o README da cópia ({PUBLICO})')
    if rascunho:
        for p in pendentes(copia) + arte_antiga(copia, arquivos):
            print(f'aviso: rascunho, não publique. {p}', file=sys.stderr)
    else:
        sobra += pendentes(copia) + arte_antiga(copia, arquivos)
    if sobra:
        return copia, fora, sobra
    copia['MANIFESTO.txt'] = (manifesto(copia).encode(), False)
    mae = os.path.dirname(os.path.abspath(destino))
    os.makedirs(mae, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.exportar-', dir=mae) as tmp:      # ou sai inteira, ou não sai
        pronta = os.path.join(tmp, 'copia')
        os.mkdir(pronta)
        gravar(copia, pronta, casa.autor)
        if os.path.isdir(destino):
            os.rmdir(destino)
        shutil.move(pronta, destino)
    versao = git(raiz, 'rev-parse', '--short', commit).decode().strip()
    with open(destino + '-ficou-de-fora.txt', 'w', encoding='utf-8') as f:
        f.write(f'O que ficou de fora da cópia {destino}, feita do commit {versao}. Esta lista é desta casa: não vai com a cópia.\n\n')
        f.writelines(f'{c}: {porque}\n' for c, porque in fora)
    return copia, fora, []


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio exportar', description='Gera a cópia limpa do estúdio, para instalar noutro lugar.')
    p.add_argument('pasta', help='a pasta nova, fora desta')
    p.add_argument('--de', default='HEAD', metavar='COMMIT', help='o commit que se copia (padrão: o atual); o que não está no git não vai')
    p.add_argument('--rascunho', action='store_true', help='para conferir antes da hora: aceita o que ainda falta preencher, e avisa')
    a = p.parse_args(argv)
    destino = os.path.abspath(os.path.expanduser(a.pasta))
    try:
        copia, fora, sobra = exportar(RAIZ, destino, a.de, a.rascunho)
    except (Recusa, OSError, ValueError, SyntaxError) as exc:
        print(f'exportar: {exc}. Nenhuma pasta foi criada.', file=sys.stderr)
        return 2
    if sobra:
        print('\n'.join(sobra))
        print(f'exportar: recusado, {len(sobra)} coisas a acertar na cópia (a lista está acima). Nenhuma pasta foi criada.', file=sys.stderr)
        return 1
    mb = sum(len(d) for d, _ in copia.values()) / 1e6
    print(f'cópia pronta em {destino}: {len(copia)} arquivos, {mb:.1f} MB, com um commit e sem histórico. Nada desta casa foi achado nela.')
    print(f'ficaram de fora {len(fora)} arquivos: a lista e o motivo estão em {destino}-ficou-de-fora.txt')
    print('para usar noutro lugar: leve a pasta e rode nela bin/estudio instalar')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

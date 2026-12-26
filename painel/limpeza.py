"""`bin/estudio limpeza`: acha o que o estúdio produziu e ninguém usa mais, e apaga só o que o dono aprovou.

    limpeza listar --por <quem> [--cards PASTA]   só lê: mede cada item, diz o balde e o motivo, e grava a lista inteira
    limpeza conferir <lista> --por <outra pessoa> [--menos CAMINHO ...]   quem não fez a lista a conferiu; o --menos não sai,
                                     nem entra nas próximas, enquanto não mudar
    limpeza esperar CAMINHO... --por <quem> --motivo "..."   o item passa a esperar a palavra do dono, em toda lista daqui em diante
    limpeza mostrar <lista> --pagina ARQUIVO --por <quem>   registra o que a página que o dono vai ver lista: só isso sai com o sim dele
    limpeza apagar <lista> --palavra "..." --hora "AAAA-MM-DD HH:MM" --por <quem> [--grupo G2 ...] [--item CAMINHO ...]
                                     [--menos CAMINHO ...]
    limpeza apagar <lista> --sozinha --por <quem>   só com a `regra_aprovada` da casa escrita (vazia: recusa)
    limpeza precisa                  já é hora da ronda? 0 não, 1 sim, com o motivo

**Onde olha.** Só no que o estúdio produz: o rascunho das sessões dele (o dono de cada pasta é provado pela transcrição da sessão;
sem prova, não entra), `estudio/mockups`, os worktrees da casa e dos jogos e as pastas de `[[limpeza_pasta]]`. O item é sempre um
filho direto de uma dessas pastas, nunca a própria pasta.

**Os baldes.** "fica": está em uso, e nada o apaga. "palavra": só sai citado pelo dono, pelo grupo ou pelo caminho. "pode": sem uso
provado. Na dúvida, "palavra". O que não se conseguiu conferir nunca é "pode", nem o que tem imagem: o programa não distingue a
captura de teste do original pago.

**O nome de senha ou chave** prende o item inteiro em "fica", com esse motivo e o tamanho, e o arquivo nunca é aberto: nem para medir, nem
para ver o que ele cita. A imagem chamada "chave" também fica: pode ser a foto de uma chave, e saber pediria abri-la. Só se solta a cópia
de um .md ou .py que está no git da casa, pelo caminho inteiro dele lá (`skills/x/modelos-e-tokens.md`), e só com "chave" ou "token" no nome.

**O rascunho sem card no nome fica.** Ninguém sabe dizer se o trabalho dele acabou: pode ser de um card ainda aberto. Também fica o item
que uma conferência tirou, de qualquer tipo, enquanto a impressão dele for a mesma: um sim por grupo na lista seguinte o levaria.

**A própria limpeza não é uso.** O card da casa que assina um commit do `painel/limpeza.py` é da limpeza, e com ele a retomada, o mockup e o
rascunho com a chave dele: o caminho que só eles citam, ou só um texto que diz "lista da limpeza", não fica preso em "fica". Também não
cai em "pode": espera a palavra do dono, porque o card podia estar citando de verdade. Quem mais citar o item o segura, como sempre.

**A página** que o dono vê traz o caminho inteiro de cada item, à vista ou no `data-caminho="..."` de um elemento com texto. O escondido não
conta: comentário, `hidden`, o `display:none` da própria página, elemento sem texto. O que um script ou uma folha de estilo de fora faz não se
vê daqui: a página não usa nenhum dos dois para esconder item. O `mostrar` a lê e registra o que ela lista, antes de ela ir a ele, e o
`apagar` recusa se o arquivo sumiu ou mudou desde então. O sim vale para a última página registrada até a hora dele: o que está na lista e não na página, ou entrou
nela depois, não sai com aquele sim, nem citado. Só a regra aprovada da casa (`--sozinha`) dispensa a página.

**Apagar** refaz a conta inteira na hora: o item tem de estar entre os que a varredura acha agora, igual ao da lista (nomes,
tamanhos e datas de tudo que há nele), e continuar fora de uso. A lista tem de ser a que o `listar` gravou, sem mudança, e
conferida por outra pessoa, também quando o dono cita cada item. Worktree sai
pelo `git worktree remove`, sem --force. Tudo fica em `<dados>/limpeza/`. Só a biblioteca padrão.

**O que está aberto** vem do `lsof` no macOS e do `/proc` no Linux, só dos programas deste usuário. Sem essa resposta nada se apaga: é
sempre assim no Windows, onde só o `listar` serve. A recusa diz quem segura o item: o programa que o tem aberto ou o comando que cita o
caminho, com o número do processo. A linha do comando nunca aparece nem se grava, nem em parte: pode ter senha ou chave.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from contextlib import contextmanager
from datetime import datetime
from functools import cached_property
from html.parser import HTMLParser

import boards
import casa
import config
import jogos
import sistema

PAINEL = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(PAINEL)
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.join(RAIZ, 'estudio')))
DIA = 86400
CARDS_VALEM = 4 * 3600          # s: leitura de cards mais velha que isto não prova que um card acabou
ENTRE_RONDAS = 23 * 3600        # s: uma vez por dia
COM_DISCO_CHEIO = 4 * 3600      # s: disco abaixo do limite adianta a ronda, sem repeti-la a cada pergunta
SEM_RESPOSTA = 12 * 3600        # s: o mesmo, enquanto nada da última lista foi apagado: ela ainda espera o dono
PROGRAMAS_VALEM = 20            # s: o retrato dos programas abertos, durante uma apagada
INVENTARIO = 25                 # uma tabela (.tsv, .csv, .txt) que cita mais itens que isto é um levantamento deles, não um uso
TEXTO_MAX = 2_000_000           # bytes
CABECA = 8_000_000              # bytes da transcrição em que se procura a pasta de rascunho
COPIA_DA_LISTA = '"impressao":'  # o texto que tem isto é a lista gravada, ou uma cópia dela: não cita nada
MARCA_DA_LISTA = 'lista da limpeza'     # o texto que tem isto fala do que vai sair: vale como o card da limpeza

CHAVE = 'tem nome de senha ou chave'
TEM_IMAGEM = 'tem imagem: pode ser original de arte ou paga'
SO_A_LIMPEZA = 'só a própria limpeza o cita'
ESPERA = 'já esperava a palavra do dono'
SEM_CARD = 'sem card no nome: não sei de qual trabalho é'
TIRADO = 'uma conferência o tirou, e ele não mudou'
SEM_CARDS = 'não li os cards: não sei se um deles o usa'
FORA_DA_PAGINA = 'não estava na página que o dono viu'
ABERTO = 'aberto por um programa'
SEM_PROGRAMAS = 'não vi que programas estão abertos'
PODE, PALAVRA, FICA = 'pode', 'palavra', 'fica'
NOME_DO_BALDE = {PODE: 'pode apagar', PALAVRA: 'só com a palavra do dono', FICA: 'fica'}
MIDIA = {'.mp4', '.mov', '.webm', '.mkv', '.avi', '.wav', '.mp3', '.m4a', '.ogg', '.flac', '.aif', '.aiff',
         '.glb', '.gltf', '.fbx', '.blend', '.psd', '.aseprite'}
SOM_E_VIDEO = {'.mp4', '.mov', '.webm', '.wav', '.mp3', '.m4a'}
IMAGEM = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff', '.tga', '.avif', '.heic', '.svg'}
PACOTE = {'.zip', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.zst', '.7z', '.rar'}
IMAGEM_EM_TEXTO = (b'iVBORw0KGgo', b'data:image/', b'/9j/4AAQ')            # a resposta do gerador guarda a imagem no próprio .json
TEXTO = {'.md', '.txt', '.toml', '.json', '.jsonl', '.yml', '.yaml', '.cfg', '.ini', '.py', '.sh', '.js', '.mjs', '.ts', '.html',
         '.css', '.gd', '.tscn', '.tres', '.csv', '.tsv', '.ps1', '.cmd'}
GERADO = (b'c2pa', b'aigc', b'elevenlabs', b'higgsfield')                 # a marca que o gerador deixa no arquivo
RX_SEGREDO = re.compile(r'(^|[ ._-])(id_rsa|id_ed25519|credentials?|secrets?|passwords?|passwd|tokens?|(api|private)[ _-]?keys?'
                        r'|chaves?|senhas?|segredos?|credencia(l|is))([ ._-]|$)|^\.env|\.(pem|key|p12|pfx|keystore)$', re.I)
RX_AMBIGUO = re.compile(r'chaves?|tokens?', re.I)            # as palavras do RX_SEGREDO que também dão nome a documento
# o que a engine e o Python refazem sozinhos: ignorado pelo git, e perder não custa nada
RX_CACHE = re.compile(r'(^|/)(\.godot|__pycache__|\.cache|node_modules|\.pytest_cache|\.import)(/|$)|\.(import|uid|pyc)$|(^|/)\.DS_Store$')
RX_TOKEN = re.compile(r'''[^\s"'`<>()\[\]{}|,;:=*]+''')
RX_DO_APP = re.compile(r'[a-z]+-[a-z]+-[0-9a-f]{6}')         # o nome que o aplicativo de agentes dá ao worktree que ele criou


class Recusa(ValueError):
    """O que não se faz, com o motivo para quem chamou."""


# ---------------------------------------------------------------- a casa
class Casa:
    """Tudo o que depende de onde o estúdio está. Os testes trocam os campos; a varredura não conhece outro caminho."""

    def __init__(self, home: str = HOME, claude: str | None = None, temporaria: str | None = None):
        raiz = os.path.dirname(home)
        self.principal = os.path.realpath(casa.pasta_principal(raiz))
        self.home = os.path.join(self.principal, 'estudio') if os.path.basename(home) == 'estudio' else home
        self.dados = casa.pasta_de_dados(home, raiz)
        self.pasta = os.path.join(self.dados, 'limpeza')
        c = config.da_casa(self.home)
        self.org = config.carregar(self.home)
        self.sigla = c['estudio']['sigla']
        self.regra = c['limpeza']['regra_aprovada'].strip()
        self.dias, self.disco_gb = (_numero(c['limpeza'], k) for k in ('dias_parado', 'disco_livre_gb'))
        self.repos = {self.sigla: self.principal}
        for j in c['jogo']:
            p = os.path.realpath(os.path.expanduser(j['repo'])) if j['repo'] else ''
            if p and os.path.exists(os.path.join(p, '.git')):
                self.repos[j['chave']] = p
        self.chaves = [self.sigla, *(j['chave'] for j in c['jogo'])]
        self.extras = c['limpeza_pasta']
        lev = os.path.expanduser(c['limpeza']['levantamentos'])
        self.levantamentos = os.path.realpath(os.path.join(self.principal, lev)) if lev else ''
        self.gente = {str(f[k]).strip().casefold(): f['id'] for f in self.org.get('funcionario') or [] for k in ('personagem', 'nome', 'id') if f.get(k)}
        self.claude = claude or os.path.expanduser('~/.claude')
        self.temporaria = temporaria or c['limpeza']['rascunhos'] or pasta_dos_rascunhos()
        self.base = os.environ.get('KB_ENTRADAS') or ''
        self.concluidas = {x.lower() for x in jogos.listas_concluidas(self.home)}
        self.rx_card = re.compile(rf'(?<![a-z0-9])({"|".join(map(re.escape, self.chaves))})[-_]?0*(\d+)(?!\d)', re.I)

    @cached_property
    def cards_da_limpeza(self) -> set[str]:
        """Os cards da casa que assinam um commit deste comando, em qualquer branch: a chave no começo do assunto ou entre parênteses
        no fim. A que o assunto só menciona não conta."""
        r = _git(self.principal, 'log', '--all', '--no-merges', '--format=%s', '--', 'painel/limpeza.py')
        out = set()
        for s in r.stdout.splitlines() if not r.returncode else ():
            m = re.search(r'\(([^()]*)\)\s*$', s) or re.match(r'\s*([\w-]+)', s)
            out |= self.cards_em(m[1]) if m else set()
        return {k for k in out if k.startswith(f'{self.sigla}-')}

    def da_limpeza(self, nome: str) -> bool:
        """O nome é só de card da limpeza: o que ela divide com outro card não é."""
        donos = self.cards_em(nome)
        return bool(donos) and donos <= self.cards_da_limpeza

    @cached_property
    def documentos(self) -> set[str]:
        """Os .md e .py do git da casa com "chave" ou "token" no nome, pelo caminho no repositório, com pasta: a cópia deles não é chave."""
        out = set()
        for repo in self.repos.values():
            r = _git(repo, 'ls-files', '-z')
            for f in r.stdout.split('\0') if not r.returncode else ():
                nome = os.path.basename(f)
                if '/' in f and f.endswith(('.md', '.py')) and RX_SEGREDO.search(nome) and not RX_SEGREDO.search(RX_AMBIGUO.sub('x', nome)):
                    out.add(f)
        return out

    def segredo(self, rel: str) -> bool:
        """Alguma parte do caminho tem nome de senha ou chave, e não é a cópia de um documento do git."""
        partes = [p for p in re.split(r'[/\\]', rel) if p]
        if any(RX_SEGREDO.search(p) for p in partes[:-1]):
            return True
        if not partes or not RX_SEGREDO.search(partes[-1]):
            return False
        return not any('/'.join(partes[i:]) in self.documentos for i in range(len(partes) - 1))

    def proibidas(self) -> list[str]:
        """O que nenhuma lista alcança, mesmo que a configuração aponte para lá."""
        fora = [self.dados, os.path.join(self.home, 'passagem'), self.claude, self.base,
                *(os.path.join(os.path.expanduser('~'), x) for x in ('.ssh', '.config', '.codex', 'Library'))]
        return [os.path.realpath(x) for x in fora if x]

    def pessoa(self, nome: str) -> str:
        n = nome.strip().casefold()
        return self.gente.get(n, n)

    def cards_em(self, *textos: str) -> set[str]:
        return {f'{k.upper()}-{n}' for t in textos for k, n in self.rx_card.findall(t)}


def _numero(secao: dict, campo: str) -> float:
    try:
        v = float(secao[campo])
    except ValueError:
        v = -1
    if not 0 < v < 10_000:
        raise config.Invalida(f'estudio.toml: [limpeza] {campo} "{secao[campo]}" não é um número acima de zero')
    return v


def pasta_dos_rascunhos() -> str:
    """Onde o Claude Code põe o rascunho das sessões neste sistema; '' se não há."""
    if sistema.WINDOWS:
        return next((p for p in (os.path.join(tempfile.gettempdir(), 'claude'),) if os.path.isdir(p)), '')
    return next((p for p in (f'/tmp/claude-{sistema.usuario()}',) if os.path.isdir(p)), '')


def dentro(caminho: str, pasta: str) -> bool:
    c, p = os.path.normcase(caminho), os.path.normcase(pasta)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def raiz_permitida(c: Casa, pasta: str) -> str:
    """A pasta real cujos filhos podem entrar na lista. Recusa a raiz do disco, a pasta pessoal ou uma acima dela, a de um repositório
    e as proibidas."""
    if not pasta or '$' in pasta or not os.path.isabs(pasta):
        raise Recusa(f'pasta "{pasta}": use o caminho inteiro, sem variável')
    real = os.path.realpath(pasta)
    if os.path.dirname(real) == real or dentro(os.path.realpath(os.path.expanduser('~')), real):
        raise Recusa(f'{real} é a raiz do disco ou está acima da pasta pessoal')
    for r in c.repos.values():
        if dentro(r, real):
            raise Recusa(f'{real} é um repositório da casa, ou está acima de um')
    for p in c.proibidas():
        if dentro(real, p) or dentro(p, real):
            raise Recusa(f'{real} encosta em {p}, que a limpeza não toca')
    return real


# ---------------------------------------------------------------- as pastas e os itens
def _slug(caminho: str) -> str:
    return re.sub(r'[^A-Za-z0-9]', '-', caminho)


def rascunhos_da_casa(c: Casa, wts: list[dict]) -> list[str]:
    """As pastas de rascunho das sessões abertas no estúdio, nos jogos e nos worktrees deles. A transcrição diz qual é a de cada
    sessão; pasta sem essa prova pode ser de outro projeto e fica de fora."""
    projetos = os.path.join(c.claude, 'projects')
    if not c.temporaria or not os.path.isdir(projetos):
        return []
    temp = os.path.realpath(c.temporaria)
    lugares = {*c.repos.values(), *(w['caminho'] for w in wts)}
    slugs = {_slug(x) for x in lugares}
    antigos = tuple(_slug(r) + '--claude-worktrees-' for r in c.repos.values())
    rx, achadas = re.compile(rb'"scratchpadDirectory":("(?:[^"\\]|\\.)*")'), set()
    for nome in os.listdir(projetos):
        if nome not in slugs and not nome.startswith(antigos):
            continue
        pasta = os.path.join(projetos, nome)
        for f in os.listdir(pasta) if os.path.isdir(pasta) else ():
            if not f.endswith('.jsonl'):
                continue
            try:
                with open(os.path.join(pasta, f), 'rb') as fh:
                    achadas |= {json.loads(m) for m in rx.findall(fh.read(CABECA))}
            except (OSError, ValueError):
                continue
    reais = {os.path.realpath(p) for p in achadas}
    return sorted(p for p in reais if dentro(p, temp) and p != temp and os.path.isdir(p))


def raizes(c: Casa, wts: list[dict]) -> list[dict]:
    """[{nome, tipo, pasta}]: cujos filhos diretos são os itens. O mockup de um jogo desce um nível, na pasta da sigla dele."""
    out = [{'nome': 'rascunhos', 'tipo': 'rascunho', 'pasta': p} for p in rascunhos_da_casa(c, wts)]
    mockups = os.path.join(c.home, 'mockups')
    out += [{'nome': 'mockups', 'tipo': 'mockup', 'pasta': p} for p in (mockups, *(os.path.join(mockups, k) for k in c.chaves))]
    for x in c.extras:
        p = os.path.expanduser(x['pasta'])
        out.append({'nome': os.path.basename(p.rstrip('/\\')), 'tipo': x['tipo'],
                    'pasta': p if os.path.isabs(p) else os.path.join(c.principal, p)})
    unicas = {}
    for r in out:
        if os.path.isdir(r['pasta']):
            r['pasta'] = raiz_permitida(c, r['pasta'])
            unicas[r['pasta']] = r
    return list(unicas.values())


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', repo, *args], capture_output=True, encoding='utf-8', errors='replace',
                          stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0', LC_ALL='C'))


def worktrees(c: Casa) -> list[dict]:
    """Os worktrees registrados em cada repositório da casa, menos o principal."""
    out = []
    for chave, repo in c.repos.items():
        r = _git(repo, 'worktree', 'list', '--porcelain')
        if r.returncode:
            raise Recusa(f'o git não listou os worktrees de {repo}: {r.stderr.strip()[:200]}')
        for i, bloco in enumerate(x for x in r.stdout.split('\n\n') if x.strip()):
            campos = dict((l.split(' ', 1) + [''])[:2] for l in bloco.splitlines())
            if i and 'worktree' in campos:
                out.append({'caminho': os.path.realpath(campos['worktree']), 'repo': repo, 'chave': chave, 'head': campos.get('HEAD', ''),
                            'branch': campos.get('branch', '').removeprefix('refs/heads/'), 'preso': 'locked' in campos})
    return out


def itens(c: Casa) -> list[dict]:
    """Tudo o que a varredura alcança agora, sem medir. `apagar` só aceita o que está aqui."""
    wts = worktrees(c)
    rs = raizes(c, wts)
    pastas = {r['pasta'] for r in rs}
    out = [{'caminho': w['caminho'], 'raiz': 'worktrees', 'tipo': 'worktree', 'wt': w} for w in wts if os.path.isdir(w['caminho'])]
    dos_wts = {w['caminho'] for w in wts}
    for r in rs:
        for e in os.scandir(r['pasta']):
            if e.path not in dos_wts and not any(dentro(p, e.path) for p in pastas) and e.name != '.DS_Store':
                out.append({'caminho': e.path, 'raiz': r['nome'], 'tipo': r['tipo']})
    for x in out:
        x['wts_dentro'] = [w for w in dos_wts if w != x['caminho'] and dentro(w, x['caminho'])]
        x['nome'] = os.path.basename(x['caminho'])
    return out


# ---------------------------------------------------------------- medir
def medir(c: Casa, caminho: str) -> dict:
    """Tamanho no disco, idade, a impressão do conteúdo (nome, tamanho e data de tudo) e os sinais que pedem cuidado."""
    m = {'bytes': 0, 'arquivos': 0, 'mudou': 0.0, 'erro': '', 'midia': 0, 'imagem': '', 'pacote': '', 'pago': '', 'gerada': '', 'segredo': '', 'git': ''}
    partes = []

    def somar(p: str, st: os.stat_result, pasta: bool):
        rel = os.path.relpath(p, caminho)
        partes.append(f'{rel}\0{stat.S_IFMT(st.st_mode)}\0{0 if pasta else st.st_size}\0{0 if pasta else st.st_mtime_ns}')
        m['bytes'] += st.st_blocks * 512 if hasattr(st, 'st_blocks') else st.st_size
        m['mudou'] = max(m['mudou'], st.st_mtime, st.st_ctime)
        nome = os.path.basename(p)
        if nome == '.git':
            m['git'] = m['git'] or _git_de(p, pasta)
        secreto = c.segredo(nome if rel == '.' else os.path.join(os.path.basename(caminho), rel))
        if secreto:
            m['segredo'] = m['segredo'] or rel
        if pasta or not stat.S_ISREG(st.st_mode):
            return
        m['arquivos'] += 1
        if secreto:
            return                                     # nem para medir se abre
        ext = os.path.splitext(nome)[1].lower()
        m['midia'] += ext in MIDIA
        if ext in PACOTE:
            m['pacote'] = m['pacote'] or rel
        if not m['imagem'] and (ext in IMAGEM or ext in ('.json', '.jsonl', '.html', '.txt') and _imagem_em_texto(p, st.st_size)):
            m['imagem'] = rel
        if ext in SOM_E_VIDEO and not m['pago'] and _marcado(p, st.st_size):
            m['pago'] = rel
        elif ext in IMAGEM and not m['gerada'] and _marcado(p, st.st_size):
            m['gerada'] = rel

    def falhou(exc: OSError):
        m['erro'] = m['erro'] or f'{exc.strerror}: {exc.filename}'

    try:
        st = os.lstat(caminho)
        somar(caminho, st, stat.S_ISDIR(st.st_mode))
        if stat.S_ISDIR(st.st_mode):
            for d, pastas, arqs in os.walk(caminho, onerror=falhou):
                for n in pastas:
                    somar(os.path.join(d, n), os.lstat(os.path.join(d, n)), True)
                for n in arqs:
                    somar(os.path.join(d, n), os.lstat(os.path.join(d, n)), False)
    except OSError as exc:
        falhou(exc)
    m['impressao'] = hashlib.sha256('\n'.join(sorted(partes)).encode('utf-8', 'surrogatepass')).hexdigest()
    return m


def _marcado(caminho: str, tamanho: int) -> bool:
    try:
        with open(caminho, 'rb') as fh:
            b = fh.read(65536)
            if tamanho > 65536:
                fh.seek(max(65536, tamanho - 65536))
                b += fh.read()
    except OSError:
        return True                                    # não deu para ler: trata como se fosse
    b = b.lower()                                      # `in`, e não regex: são dezenas de milhares de arquivos
    return any(x in b for x in GERADO)


def _imagem_em_texto(caminho: str, tamanho: int) -> bool:
    if tamanho > TEXTO_MAX:
        return True                                    # texto deste tamanho quase sempre é isso; na dúvida, conta
    try:
        with open(caminho, 'rb') as fh:
            b = fh.read()
    except OSError:
        return True
    return any(x in b for x in IMAGEM_EM_TEXTO)


def _git_de(p: str, pasta: bool) -> str:
    """Um repositório dentro do item pode ter trabalho que só existe ali. O `.git` de um worktree já removido não tem."""
    if pasta:
        return p
    try:
        with open(p, encoding='utf-8') as fh:
            alvo = fh.read().strip().removeprefix('gitdir:').strip()
    except (OSError, ValueError):
        return p
    return p if os.path.isdir(os.path.join(os.path.dirname(p), alvo)) else ''


# ---------------------------------------------------------------- quem está usando
def ler_cards(c: Casa, pasta: str = '', agora: float | None = None) -> tuple[dict, list[str]]:
    """({card: {'lista', 'textos'}}, as falhas). Pela chave de leitura do Trello; com `pasta`, de `<CHAVE>.json` gravados agora há
    pouco pela rotina, com {"cards": [{"card", "lista", "textos": [...]}]}: descrição e comentários de cada card aberto."""
    out, falhas, agora = {}, [], time.time() if agora is None else agora
    chave = None
    if not pasta:
        try:
            chave = boards.ler_chave()
        except (boards.Falha, boards.SemChave) as exc:
            return {}, [f'sem a chave de leitura do Trello ({exc})']
    for b in c.org.get('boards') or []:
        k = b['chave']
        try:
            if pasta:
                arq = os.path.join(pasta, f'{k}.json')
                if agora - os.path.getmtime(arq) > CARDS_VALEM:
                    raise ValueError(f'a leitura tem mais de {CARDS_VALEM // 3600} h')
                with open(arq, encoding='utf-8') as fh:
                    lidos = {x['card'].upper(): {'lista': x['lista'], 'textos': [str(t) for t in x['textos']]} for x in json.load(fh)['cards']}
            else:
                lidos = {}
                for x in boards.ler_board(chave, b['id'])['cards']:
                    lidos[f'{k}-{x["numero"]}'] = {'lista': x['lista'], 'textos': [x['name'], x['desc']]}
                for a in boards._paginas(chave, f'boards/{b["id"]}/actions', filter='commentCard'):
                    card = f'{k}-{a["data"]["card"].get("idShort")}'
                    if card in lidos:
                        lidos[card]['textos'].append(a['data'].get('text') or '')
            if not lidos:
                raise ValueError('veio vazio')
            out.update(lidos)
        except (boards.Falha, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            falhas.append(f'{k}: {exc}')
    return out, falhas


def abertos_agora() -> dict[str, set[str]] | None:
    """{arquivo aberto ou pasta de trabalho: os programas deste usuário que o seguram}; None quando o sistema não diz."""
    achados = {}
    if sys.platform.startswith('linux'):
        for pid in (x for x in (e.name for e in _entradas('/proc')) if x.isdigit()):
            quem = ''
            for p in (f'/proc/{pid}/cwd', *(e.path for e in _entradas(f'/proc/{pid}/fd'))):
                try:
                    alvo = os.readlink(p)
                except OSError:
                    continue
                quem = quem or f'o programa {_nome_no_proc(pid)} (pid {pid})'
                achados.setdefault(alvo, set()).add(quem)
        return achados or None                         # nem este programa se viu: o sistema não deixa ler
    if sistema.WINDOWS or not shutil.which('lsof'):
        return None
    try:
        r = subprocess.run(['lsof', '-nPw', '+c', '0', '-Fpcn', '-u', sistema.usuario()], capture_output=True, encoding='utf-8', errors='replace',
                           timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    pid = quem = ''
    for l in r.stdout.splitlines():                    # por processo: p<pid>, c<programa> e um n<caminho> por arquivo
        if l.startswith('p'):
            pid, quem = l[1:], f'um programa (pid {l[1:]})'
        elif l.startswith('c'):
            quem = f'o programa {l[1:]} (pid {pid})'
        elif l.startswith('n/'):
            achados.setdefault(l[1:], set()).add(quem)
    return achados or None


def _nome_no_proc(pid: str) -> str:
    try:
        with open(f'/proc/{pid}/comm', encoding='utf-8', errors='replace') as fh:
            return fh.read().strip() or 'sem nome'
    except OSError:
        return 'sem nome'


def _entradas(pasta: str) -> list[os.DirEntry]:
    try:
        return list(os.scandir(pasta))
    except OSError:
        return []


def comandos_dos_outros() -> dict[int, str] | None:
    """{pid: linha de comando} da máquina, menos a deste comando e a de quem o chamou, que podem citar o item a apagar."""
    todos = sistema.processos()
    if todos is None:
        return None
    meus = {os.getpid(), *(p for p, _ in sistema.linhagem(os.getppid()))}
    return {pid: cmd for pid, cmd in todos.items() if pid not in meus}


def _nome_do_programa(pid: int) -> str:
    """O nome que o sistema dá ao programa, nunca o da linha de comando, que o próprio processo escreve; '' se ele já acabou."""
    if sistema.WINDOWS:
        return (sistema.pai_e_nome(pid) or (0, ''))[1]
    try:
        r = subprocess.run(['ps', '-p', str(pid), '-o', 'ucomm='], capture_output=True, encoding='utf-8', errors='replace', timeout=10,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip()


def _quem_cita(pid: int) -> str:
    nome = _nome_do_programa(pid)
    return f'{f"o programa {nome}" if nome else "um programa"} (pid {pid}), que cita o caminho'


def _componentes(texto: str) -> tuple[set[str], set[tuple[str, str]], set[str]]:
    """Os nomes que o texto cita, os pares (pasta, nome) dos caminhos dele e as pastas dos caminhos relativos."""
    nomes, pares, pastas = set(), set(), set()
    for t in set(RX_TOKEN.findall(texto)):
        t = unicodedata.normalize('NFC', urllib.parse.unquote(t) if '%' in t else t)
        partes = [p for p in re.split(r'[/\\]+', t.rstrip('.')) if p]
        nomes.update(partes)
        pares.update(zip(partes, partes[1:]))
        if not t.startswith(('/', '\\', '~')):
            pastas.update(partes if t.endswith(('/', '\\')) else partes[:-1])
    return nomes, pares, pastas


class Citacoes:
    """Quem cita cada item: os documentos, registros e scripts da casa, a base de conhecimento, a retomada e os cards abertos."""

    def __init__(self, c: Casa, alvos: list[dict]):
        self.c, self.quem, self.forte = c, {}, {}
        self.fraca, self.fraca_forte = {}, {}                        # o mesmo, do que só a limpeza cita
        self.por_nome, self.por_par, self.por_pasta, self.com_espaco = {}, {}, {}, []
        for x in alvos:
            nome = unicodedata.normalize('NFC', x['nome'])
            pai = os.path.basename(os.path.dirname(x['caminho']))
            self.por_par.setdefault((pai, nome), []).append(x['caminho'])
            self.por_pasta.setdefault(nome, []).append(x['caminho'])
            tronco = os.path.splitext(nome)[0]
            # nome comum ("base", "a.png") ou só a chave do card só vale com a pasta na frente
            if len(tronco) >= 6 and re.search(r'[a-z]', tronco, re.I) and re.search(r'[\d_-]', tronco) and not c.rx_card.fullmatch(tronco):
                self.por_nome.setdefault(nome, []).append(x['caminho'])
            if RX_TOKEN.fullmatch(nome) is None:
                self.com_espaco.append((nome, x['caminho']))

    def ler(self, texto: str, fonte: str, forte: bool = False, limpeza: bool = False):
        """`forte`: a fonte é trabalho em andamento (card aberto, retomada) e segura até um worktree já na main. `limpeza`: a fonte é da
        própria limpeza, e não segura nada."""
        baixo = texto.lower()
        if COPIA_DA_LISTA in baixo:
            return
        nomes, pares, pastas = _componentes(texto)
        achados = {p for n in nomes & self.por_nome.keys() for p in self.por_nome[n]}
        achados |= {p for n in pares & self.por_par.keys() for p in self.por_par[n]}
        achados |= {p for n in pastas & self.por_pasta.keys() for p in self.por_pasta[n]}
        achados |= {p for n, p in self.com_espaco if n in texto}
        achados = {p for p in achados if not dentro(fonte, p)}
        if len(achados) > INVENTARIO and fonte.lower().endswith(('.tsv', '.csv', '.txt')):
            return
        quem, fortes = (self.fraca, self.fraca_forte) if limpeza or MARCA_DA_LISTA in baixo else (self.quem, self.forte)
        for p in achados:
            quem.setdefault(p, fonte)
            if forte:
                fortes.setdefault(p, fonte)

    def arquivo(self, caminho: str, forte: bool = False, limpeza: bool = False):
        ext = os.path.splitext(caminho)[1].lower()
        if self.c.levantamentos and ext in ('.tsv', '.csv') and dentro(os.path.realpath(caminho), self.c.levantamentos):
            return                                                   # o que a própria limpeza levantou
        try:
            if ext in TEXTO and os.path.getsize(caminho) <= TEXTO_MAX and not os.path.islink(caminho):
                with open(caminho, encoding='utf-8', errors='replace') as fh:
                    self.ler(fh.read(), caminho, forte, limpeza)
        except OSError:
            pass

    def pasta(self, pasta: str, forte: bool = False, limpeza: bool = False):
        """Todo texto dela, menos o que tem nome de senha ou chave. O filho direto com a chave de um card da limpeza é da limpeza."""
        for d, sub, arqs in os.walk(pasta):
            sub[:] = [s for s in sub if s not in ('.git', 'node_modules', '__pycache__', '.godot')]
            for a in arqs:
                rel = os.path.relpath(os.path.join(d, a), pasta)
                if not self.c.segredo(rel):
                    self.arquivo(os.path.join(d, a), forte, limpeza or self.c.da_limpeza(rel.split(os.sep)[0]))


def citacoes(c: Casa, alvos: list[dict], cards: dict) -> Citacoes:
    q = Citacoes(c, alvos)
    for repo in c.repos.values():
        r = _git(repo, 'ls-files', '-z')
        if r.returncode:
            raise Recusa(f'o git não listou os arquivos de {repo}')
        for f in filter(None, r.stdout.split('\0')):
            q.arquivo(os.path.join(repo, f))
    q.pasta(os.path.join(c.home, 'mockups'))
    q.pasta(os.path.join(c.dados, 'retomada'), forte=True)
    for d in casa.dados_dos_worktrees(c.dados):
        q.pasta(os.path.join(d, 'retomada'), forte=True)
    q.arquivo(os.path.join(c.home, 'passagem', 'ULTIMA.md'), forte=True)
    if c.base:
        q.pasta(c.base)
    for r in c.repos.values():
        q.pasta(os.path.join(c.claude, 'projects', _slug(r), 'memory'))
    for k, x in cards.items():
        if x['lista'].lower() not in c.concluidas:
            for t in x['textos']:
                q.ler(t, k, forte=True, limpeza=k in c.cards_da_limpeza)
    # o rascunho de um card aberto usa o de outro
    for x in alvos:
        if x['tipo'] == 'rascunho' and any(aberto(c, k, cards) for k in c.cards_em(x['nome'])):
            dela = c.da_limpeza(x['nome'])
            if os.path.isdir(x['caminho']):
                q.pasta(x['caminho'], limpeza=dela)
            elif not c.segredo(x['nome']):
                q.arquivo(x['caminho'], limpeza=dela)
    return q


def aberto(c: Casa, card: str, cards: dict) -> bool:
    return card in cards and cards[card]['lista'].lower() not in c.concluidas


class Uso:
    """O retrato de quem usa o quê, tirado uma vez por comando; os programas abertos, de novo durante a apagada."""

    def __init__(self, c: Casa, alvos: list[dict], pasta_cards: str = '', agora: float | None = None):
        self.c, self.agora = c, time.time() if agora is None else agora
        self.cards, self.falhas = ler_cards(c, pasta_cards, self.agora)
        self.citam = citacoes(c, alvos, self.cards)
        self.travados, self.vistos = self._travas(), 0.0
        self.esperam = {p for l in _registro(c) for p in (*l.get('esperam', ()), *l.get('menos_conferidos', ()))}
        self.tirados = tirados(c)
        self.programas()

    def _travas(self) -> set[str]:
        try:
            with open(os.path.join(self.c.dados, 'travas.json'), encoding='utf-8') as fh:
                t = json.load(fh)
        except FileNotFoundError:
            return set()
        except (OSError, ValueError) as exc:
            raise Recusa(f'as travas não se leem ({exc}): não sei o que está em uso') from exc
        return {k for r, x in t.items() if isinstance(x, dict) and x.get('ate', 0) > self.agora
                for k in self.c.cards_em(r, str(x.get('dono') or ''))}

    def programas(self):
        if self.vistos and time.monotonic() - self.vistos < PROGRAMAS_VALEM:
            return
        self.vistos = time.monotonic()
        abertos, cmds = abertos_agora(), comandos_dos_outros()
        self.sem_programas = cmds is None or abertos is None
        self.abertos, self.comandos = {}, cmds or {}               # cada caminho aberto e as pastas acima dele, com quem o abriu
        for a, donos in (abertos or {}).items():
            while a and not donos <= self.abertos.get(a, set()):
                self.abertos.setdefault(a, set()).update(donos)
                a = os.path.dirname(a) if os.path.dirname(a) != a else ''

    def programa_em(self, caminho: str) -> list[str]:
        """Quem segura o item: os programas que o têm aberto e os comandos que citam o caminho dele. Vazia: ninguém."""
        rx = re.compile(re.escape(caminho) + r'(?![\w.-])')
        return [*sorted(self.abertos.get(caminho, ())), *(_quem_cita(n) for n, x in self.comandos.items() if caminho in x and rx.search(x))]


# ---------------------------------------------------------------- o balde
def _na_main(w: dict) -> bool:
    refs = [x for x in ('main', 'master', 'origin/main', 'origin/master') if not _git(w['repo'], 'rev-parse', '-q', '--verify', x).returncode]
    return any(_git(w['repo'], 'merge-base', '--is-ancestor', w['head'], x).returncode == 0 for x in refs)


def _worktree(c: Casa, x: dict, uso: Uso) -> tuple[str, str]:
    w, p = x['wt'], x['caminho']
    if w['preso']:
        return FICA, 'worktree trancado no git'
    r = _git(p, 'status', '--porcelain', '--untracked-files=all')
    if r.returncode:
        return FICA, 'o git não leu o worktree'
    if r.stdout.strip():
        return FICA, 'worktree com mudança não gravada'
    if not _na_main(w):
        return FICA, 'worktree com commit fora da main'
    sessao = os.path.join(c.claude, 'projects', _slug(p))
    if any(uso.agora - e.stat().st_mtime < c.dias * DIA for e in _entradas(sessao)):
        return FICA, 'uma sessão trabalhou nele há pouco'
    r = _git(p, 'ls-files', '-z', '-o', '-i', '--exclude-standard')
    fora = [f for f in r.stdout.split('\0') if f]
    if any(RX_SEGREDO.search(n) for f in fora if not RX_CACHE.search(f) for n in f.split('/')):
        return FICA, CHAVE
    solto = [f for f in fora if not RX_CACHE.search(f)]
    if r.returncode or solto:
        return PALAVRA, 'worktree na main, com arquivo que só existe nele'
    if RX_DO_APP.fullmatch(x['nome']):
        return PALAVRA, 'worktree criado pelo aplicativo de agentes'
    return PODE, 'worktree com tudo na main'


def julgar(c: Casa, x: dict, m: dict, uso: Uso) -> tuple[str, str]:
    """(balde, motivo). O motivo é curto e igual para casos iguais: é por ele que a lista se agrupa."""
    p, wt = x['caminho'], x['tipo'] == 'worktree'
    donos = c.cards_em(x['nome'], *([x['wt']['branch']] if wt else []))
    if sistema.alvo_do_atalho(p) is not None:
        return FICA, 'é um atalho'
    if m['erro']:
        return FICA, 'não consegui ler tudo'
    if m['segredo'] and not wt:
        return FICA, CHAVE
    if x['wts_dentro']:
        return FICA, 'tem um worktree dentro, que sai antes pelo git'
    if any(dentro(p, q) or dentro(q, p) for q in c.proibidas()):
        return FICA, 'fora do alcance da limpeza'
    if not wt and x['tipo'] != 'rascunho':
        for repo in c.repos.values():
            if dentro(p, repo):
                r = _git(repo, 'ls-files', '--', os.path.relpath(p, repo))
                if r.returncode or r.stdout.strip():
                    return FICA, 'está no git'
    if uso.programa_em(p):
        return FICA, ABERTO
    if donos & uso.travados:
        return FICA, 'o card tem trava viva'
    if any(aberto(c, k, uso.cards) for k in donos):
        return FICA, 'de card aberto'
    if uso.agora - m['mudou'] < c.dias * DIA:
        return FICA, f'mudou há menos de {c.dias:g} dias'
    if p in (uso.citam.forte if wt else uso.citam.quem):
        return FICA, 'citado por quem ainda o usa'
    if m['pago'] and not wt:
        return FICA, 'tem som ou vídeo pago com crédito'
    if uso.tirados.get(p, set()) & {m['impressao'], ''}:
        return FICA, TIRADO
    if x['tipo'] == 'rascunho' and not donos:
        return FICA, SEM_CARD
    if wt:
        balde, motivo = _worktree(c, x, uso)
        if balde != PODE:
            return balde, motivo
    if uso.falhas:
        return PALAVRA, SEM_CARDS
    if uso.sem_programas:
        return PALAVRA, SEM_PROGRAMAS
    if p in uso.esperam and (wt or x['tipo'] == 'rascunho'):
        return PALAVRA, ESPERA
    if wt:
        return (PALAVRA, SO_A_LIMPEZA) if p in uso.citam.fraca_forte else (balde, motivo)
    if x['tipo'] != 'rascunho':
        return PALAVRA, f'é {x["tipo"]}: pode ser algo que o dono aprovou'
    if m['git']:
        return PALAVRA, 'tem um repositório git dentro'
    if m['midia']:
        return PALAVRA, 'tem som, vídeo ou modelo 3D'
    if m['gerada']:
        return PALAVRA, 'tem imagem feita por gerador'
    if m['imagem']:
        return PALAVRA, TEM_IMAGEM
    if m['pacote']:
        return PALAVRA, 'tem pacote fechado: não vi o que há dentro'
    if any(k not in uso.cards for k in donos):
        return PALAVRA, 'de card que não está no board'
    if p in uso.citam.fraca:
        return PALAVRA, SO_A_LIMPEZA
    return PODE, 'de card concluído, sem uso'


def _com_quem(motivo: str, quem: list[str]) -> str:
    """O motivo com quem segura o item. Fica fora do `julgar`: lá o motivo é igual para casos iguais."""
    if motivo != ABERTO or not quem:
        return motivo
    return f'{motivo}: {"; ".join(quem[:3])}{f" e mais {len(quem) - 3}" if quem[3:] else ""}'


# ---------------------------------------------------------------- a lista
def tamanho(n: float) -> str:
    for u in ('B', 'KB', 'MB', 'GB'):
        if abs(n) < 1000 or u == 'GB':
            return f'{n:.0f} {u}' if u in ('B', 'KB') else f'{n:.1f} {u}'.replace('.', ',')
        n /= 1000


def livre(c: Casa) -> int:
    return shutil.disk_usage(c.principal).free


def _registro(c: Casa) -> list[dict]:
    try:
        with open(os.path.join(c.pasta, 'registro.jsonl'), encoding='utf-8') as fh:
            return [json.loads(l) for l in fh if l.strip()]
    except FileNotFoundError:
        return []


def tirados(c: Casa) -> dict[str, set[str]]:
    """{caminho: as impressões com que uma conferência o tirou}. '' é a que não se sabe mais, e segura o item sempre."""
    out = {}
    for l in _registro(c):
        if l['tipo'] != 'conferencia' or not l['menos_conferidos']:
            continue
        marcas = l.get('impressoes')
        if marcas is None:                             # a conferência antiga só guardou o caminho: a lista dela diz o resto
            try:
                marcas = {x['caminho']: x['impressao'] for x in ler_lista(c, os.path.join(c.pasta, l['arquivo']))['itens']}
            except (Recusa, ValueError, KeyError):
                marcas = {}
        for p in l['menos_conferidos']:
            out.setdefault(p, set()).add(marcas.get(p, ''))
    return out


def _anotar(c: Casa, linha: dict):
    with open(os.path.join(c.pasta, 'registro.jsonl'), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(linha, ensure_ascii=False) + '\n')


@contextmanager
def _uma_por_vez(c: Casa):
    os.makedirs(c.pasta, mode=0o700, exist_ok=True)
    with open(os.path.join(c.pasta, 'limpeza.lock'), 'w', encoding='utf-8') as fh:
        try:
            sistema.trancar(fh, esperar=False)
        except OSError:
            raise Recusa('outra limpeza está rodando agora') from None
        yield


def montar(c: Casa, pasta_cards: str = '', agora: float | None = None) -> dict:
    """A varredura inteira, sem gravar: {quando, livre, falhas, grupos, itens}."""
    agora = time.time() if agora is None else agora
    alvos = itens(c)
    uso = Uso(c, alvos, pasta_cards, agora)
    grupos, prontos = {}, []
    for x in alvos:
        m = medir(c, x['caminho'])
        if not os.path.lexists(x['caminho']):
            continue                                      # sumiu durante a varredura
        balde, motivo = julgar(c, x, m, uso)
        wt = x['tipo'] == 'worktree'
        donos = sorted(c.cards_em(x['nome'], *([x['wt']['branch']] if wt else [])))
        citam = (uso.citam.forte if wt else uso.citam.quem) if motivo != SO_A_LIMPEZA else (uso.citam.fraca_forte if wt else uso.citam.fraca)
        prontos.append({'caminho': x['caminho'], 'tipo': x['tipo'], 'raiz': x['raiz'], 'balde': balde, 'motivo': motivo, 'card': ' '.join(donos),
                        'citado_por': citam.get(x['caminho'], ''), 'bytes': m['bytes'], 'arquivos': m['arquivos'],
                        'mudou': f'{datetime.fromtimestamp(m["mudou"]):%Y-%m-%d %H:%M}', 'dias': int(max(0, agora - (m['mudou'] or agora)) // DIA),
                        'impressao': m['impressao'], **({'preso_por': uso.programa_em(x['caminho'])} if motivo == ABERTO else {})})
        g = grupos.setdefault((balde, x['raiz'], motivo), {'balde': balde, 'pasta': x['raiz'], 'motivo': motivo, 'itens': 0, 'bytes': 0, 'dias': 0})
        g['itens'] += 1
        g['bytes'] += m['bytes']
        g['dias'] = max(g['dias'], prontos[-1]['dias'])
    ordem = sorted(grupos, key=lambda k: ((PODE, PALAVRA, FICA).index(k[0]), -grupos[k]['bytes']))
    for i, k in enumerate(ordem, 1):
        grupos[k]['id'] = f'G{i}'
    for x in prontos:
        x['grupo'] = grupos[(x['balde'], x['raiz'], x['motivo'])]['id']
    prontos.sort(key=lambda x: (int(x['grupo'][1:]), -x['bytes']))
    return {'quando': agora, 'livre': livre(c), 'falhas': uso.falhas, 'sem_programas': uso.sem_programas, 'grupos': [grupos[k] for k in ordem], 'itens': prontos}


def listar(c: Casa, pasta_cards: str = '', agora: float | None = None, por: str = '') -> str:
    if not por.strip():
        raise Recusa('diga quem faz a lista: --por <nome>. Outra pessoa a confere')
    with _uma_por_vez(c):
        lista = montar(c, pasta_cards, agora)
        texto = json.dumps(lista, ensure_ascii=False, indent=1)
        arq = os.path.join(c.pasta, f'lista-{datetime.fromtimestamp(lista["quando"]):%Y-%m-%d-%H%M%S}.json')
        with open(arq, 'x', encoding='utf-8', newline='\n') as fh:
            fh.write(texto)
        soma = {b: sum(g['bytes'] for g in lista['grupos'] if g['balde'] == b) for b in (PODE, PALAVRA, FICA)}
        ja = {p for l in _registro(c) for p in l.get('esperam', ())}
        esperam = [x['caminho'] for x in lista['itens'] if x['balde'] == PALAVRA and x['motivo'] not in (SEM_CARDS, SEM_PROGRAMAS, SO_A_LIMPEZA)]
        _anotar(c, {'tipo': 'lista', 'por': por, 'esperam': sorted(set(esperam) - ja), 'quando': lista['quando'], 'arquivo': os.path.basename(arq),
                    'sha256': hashlib.sha256(texto.encode()).hexdigest(), 'livre': lista['livre'], 'bytes': soma})
    for b in (PODE, PALAVRA, FICA):
        print(f'{NOME_DO_BALDE[b]}: {tamanho(soma[b])}')
        for g in (g for g in lista['grupos'] if g['balde'] == b):
            print(f'  {g["id"]} · {g["pasta"]} · {g["motivo"]}: {g["itens"]} item(ns), {tamanho(g["bytes"])}, o mais velho de {g["dias"]} dia(s)')
    velho = max((g['dias'] for g in lista['grupos'] if g['balde'] != FICA), default=0)
    print(f'o mais velho do que pode sair: {velho} dia(s) · livre no disco: {tamanho(lista["livre"])}')
    for f in lista['falhas']:
        print(f'não conferi os cards de {f}: por isso nada está em "{NOME_DO_BALDE[PODE]}"', file=sys.stderr)
    if lista['sem_programas']:
        print(f'{SEM_PROGRAMAS}: sem isso, o `apagar` recusa tudo', file=sys.stderr)
    print(f'lista inteira: {arq}')
    return arq


# ---------------------------------------------------------------- apagar
def conferir(c: Casa, arquivo: str, por: str, menos: list[str], agora: float | None = None):
    """Registra que outra pessoa leu a lista. O que ela tira não sai com esta lista, nem com as próximas enquanto não mudar."""
    if not por.strip():
        raise Recusa('diga quem confere: --por <nome>')
    with _uma_por_vez(c):
        lista, nome = ler_lista(c, arquivo), os.path.basename(arquivo)
        autor = next(l for l in _registro(c) if l['tipo'] == 'lista' and l['arquivo'] == nome).get('por', '')
        if not autor:
            raise Recusa('esta lista não diz quem a fez: faça outra')
        if c.pessoa(autor) == c.pessoa(por):
            raise Recusa(f'{por.strip()} fez a lista: quem confere é outra pessoa')
        _na_lista(lista, menos)
        marcas = {x['caminho']: x['impressao'] for x in lista['itens']}
        _anotar(c, {'tipo': 'conferencia', 'quando': time.time() if agora is None else agora, 'arquivo': nome, 'por': por, 'menos_conferidos': menos,
                    'impressoes': {p: marcas[p] for p in menos}})
    print(f'conferida por {por.strip()}: {nome}, menos {len(menos)} item(ns)')


RX_ESCONDE = re.compile(r'(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|content-visibility:hidden|(?:opacity|font-size):(?:0+(?:\.0*)?|\.0+)(?![\d.]))')
SEM_TELA = {'script', 'style', 'template', 'head', 'title', 'noscript'}
SEM_FIM = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
# o que o navegador fecha sozinho quando o próximo abre, e o elemento em que ele para de procurar
FECHA = {'li': ({'li'}, {'ul', 'ol'}), 'tr': ({'tr'}, {'table'}), 'td': ({'td', 'th'}, {'tr'}), 'th': ({'td', 'th'}, {'tr'}), 'dt': ({'dt', 'dd'}, {'dl'}),
         'dd': ({'dt', 'dd'}, {'dl'}), **dict.fromkeys(('p', 'div', 'ul', 'ol', 'dl', 'table', 'section', 'article', 'details', 'pre', 'h1', 'h2', 'h3', 'h4'), ({'p'}, {'td', 'th', 'li'}))}
NA_LINHA = {'a', 'abbr', 'b', 'bdi', 'code', 'em', 'i', 'kbd', 'mark', 'samp', 'small', 'span', 'strong', 'u', 'wbr'}


def _esconde(css: str) -> bool:
    return bool(RX_ESCONDE.search(re.sub(r'/\*.*?\*/|\s', '', css.lower(), flags=re.S)))


def _seletores_que_escondem(css: str) -> list[tuple[str, set[str], set[str], set[str]]]:
    """(tag, ids, classes, atributos) do fim de cada seletor que esconde. Na dúvida esconde demais: o item não conta, e quem fez a página vê."""
    out = []
    for seletores, corpo in re.findall(r'([^{}]+)\{([^{}]*)\}', re.sub(r'/\*.*?\*/', '', css, flags=re.S)):
        for sel in seletores.split(',') if _esconde(corpo) else ():
            if '::' in sel:
                continue                               # um pedaço do elemento, como o marcador da lista
            sel = re.sub(r':[\w-]+(\([^)]*\))?', '', sel)
            fim = (re.split(r'[\s>+~]+', sel.strip()) or [''])[-1]
            tag = re.match(r'[\w-]*', fim)[0].lower()
            out.append((tag, set(re.findall(r'#([\w-]+)', fim)), set(re.findall(r'\.([\w-]+)', fim)), {a.lower() for a in re.findall(r'\[([\w-]+)', fim)}))
    return out


class _Pagina(HTMLParser):
    """O que se vê da página: o texto à vista e os `data-caminho` dos elementos que têm texto próprio à vista."""

    def __init__(self, texto: str):
        super().__init__()
        self.visto, self.marcados, self.pilha = [], set(), []       # pilha: (tag, escondido, caminho)
        self.regras = [r for css in re.findall(r'(?is)<style\b[^>]*>(.*?)</style', texto) for r in _seletores_que_escondem(css)]
        self.feed(texto)
        self.close()

    def _some(self, tag: str, a: dict) -> bool:
        classes = set((a.get('class') or '').split())
        return (tag in SEM_TELA or 'hidden' in a or tag == 'dialog' and 'open' not in a or _esconde(a.get('style') or '')
                or any(t in ('', tag) and ids <= {a.get('id')} and cl <= classes and at <= a.keys() for t, ids, cl, at in self.regras))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in NA_LINHA:
            self.visto.append('\n')
        fecha, para = FECHA.get(tag, ((), ()))
        for i in range(len(self.pilha) - 1, -1, -1):
            if self.pilha[i][0] in para:
                break
            if self.pilha[i][0] in fecha:
                del self.pilha[i:]
                break
        if tag not in SEM_FIM:
            acima = self.pilha[-1] if self.pilha else ('', False, '')
            self.pilha.append((tag, acima[1] or self._some(tag, a), (a.get('data-caminho') or '').strip() or acima[2]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)                             # `<li/>` abre do mesmo jeito: só os sem fim se fecham sozinhos

    def handle_endtag(self, tag):
        if tag not in NA_LINHA:
            self.visto.append('\n')
        i = next((i for i in range(len(self.pilha) - 1, -1, -1) if self.pilha[i][0] == tag), None)
        if i is not None:
            del self.pilha[i:]

    def handle_data(self, data):
        _, escondido, caminho = self.pilha[-1] if self.pilha else ('', False, '')
        if not escondido:
            self.visto.append(data)
            if caminho and re.search(r'\w', data):
                self.marcados.add(unicodedata.normalize('NFC', caminho))   # o texto é do `data-caminho` mais de dentro


def mostrados(lista: dict, texto: str) -> list[str]:
    """Os itens da lista que a página mostra pelo caminho inteiro. O mais longo primeiro: "a b" na página não é o "a" da lista."""
    pagina, out = _Pagina(texto), []
    texto = unicodedata.normalize('NFC', ''.join(pagina.visto))
    for p in sorted((x['caminho'] for x in lista['itens'] if x['caminho']), key=len, reverse=True):
        nfc, n = unicodedata.normalize('NFC', p), 0
        if nfc in texto:
            texto, n = re.subn(r'(?<![\w./~-])' + re.escape(nfc) + r'''(?=$|[\s"'`<>)\],;|]|[.:](?:\s|<|$))''', '\n', texto)
        out += [p] if n or nfc in pagina.marcados else []
    return sorted(out)


def mostrar(c: Casa, arquivo: str, pagina: str, por: str, agora: float | None = None):
    """Registra o que a página do dono lista, antes de ela ir a ele, e diz por grupo quanto dela ficou de fora."""
    if not por.strip():
        raise Recusa('diga quem fez a página: --por <nome>')
    with _uma_por_vez(c):
        lista = ler_lista(c, arquivo)
        with open(pagina, 'rb') as fh:
            b = fh.read()
        nela = set(mostrados(lista, b.decode('utf-8', 'replace')))
        if not nela:
            raise Recusa(f'{pagina} não mostra nenhum item da lista: ponha o caminho inteiro de cada um, à vista ou no data-caminho="..." de um elemento com texto')
        _anotar(c, {'tipo': 'pagina', 'quando': time.time() if agora is None else agora, 'arquivo': os.path.basename(arquivo), 'por': por,
                    'pagina': os.path.realpath(pagina), 'sha256': hashlib.sha256(b).hexdigest(), 'mostrados': sorted(nela)})
    print(f'a página mostra {len(nela)} item(ns) da lista: só eles saem com o sim dado a ela')
    for g in lista['grupos']:
        n = sum(x['grupo'] == g['id'] and x['caminho'] in nela for x in lista['itens'])
        if n:
            print(f'  {g["id"]} · {g["pasta"]} · {g["motivo"]}: {n} de {g["itens"]}{", e nada disto sai: está em uso" if g["balde"] == FICA else ""}')


def _pagina_do_sim(c: Casa, arquivo: str, dita: float) -> dict:
    """A última página desta lista registrada até a hora do sim."""
    paginas = [l for l in _registro(c) if l['tipo'] == 'pagina' and l['arquivo'] == os.path.basename(arquivo) and l['quando'] <= dita]
    if not paginas:
        raise Recusa('nenhuma página desta lista foi registrada antes do sim do dono: `limpeza mostrar <lista> --pagina ARQUIVO --por <nome>`, '
                     'e só então ela vai a ele')
    pagina = max(paginas, key=lambda l: l['quando'])
    try:
        with open(pagina['pagina'], 'rb') as fh:
            igual = hashlib.sha256(fh.read()).hexdigest() == pagina['sha256']
    except OSError as exc:
        raise Recusa(f'a página que o dono viu sumiu ou não se lê, e não sei o que ela mostrava: {exc}') from exc
    if not igual:
        raise Recusa(f'{pagina["pagina"]} mudou depois de registrada: não sei qual das duas o dono viu. Registre a de agora e peça outro sim')
    return pagina


def esperar(c: Casa, caminhos: list[str], por: str, motivo: str, agora: float | None = None):
    if not por.strip() or not motivo.strip():
        raise Recusa('diga quem e por quê: --por <nome> --motivo "..."')
    if ruins := [p for p in caminhos if not os.path.isabs(p)]:
        raise Recusa(f'use o caminho inteiro: {", ".join(ruins[:3])}')
    with _uma_por_vez(c):
        _anotar(c, {'tipo': 'espera', 'quando': time.time() if agora is None else agora, 'por': por, 'motivo': motivo,
                    'esperam': sorted({os.path.join(os.path.realpath(os.path.dirname(p.rstrip(os.sep))), os.path.basename(p.rstrip(os.sep))) for p in caminhos})})


def _na_lista(lista: dict, caminhos):
    if ruins := set(caminhos) - {x['caminho'] for x in lista['itens']}:
        raise Recusa(f'não está na lista: {", ".join(sorted(ruins))}')


def ler_lista(c: Casa, arquivo: str) -> dict:
    """A lista, só se é uma que o `listar` gravou e ninguém mudou."""
    real = os.path.realpath(arquivo)
    if os.path.dirname(real) != os.path.realpath(c.pasta):
        raise Recusa(f'{arquivo} não é uma lista gravada pelo `limpeza listar`')
    try:
        with open(real, 'rb') as fh:
            b = fh.read()
    except OSError as exc:
        raise Recusa(f'a lista não se lê: {exc}') from exc
    linha = next((l for l in _registro(c) if l['tipo'] == 'lista' and l['arquivo'] == os.path.basename(real)), None)
    if not linha or linha['sha256'] != hashlib.sha256(b).hexdigest():
        raise Recusa(f'{arquivo} mudou depois de gravada, ou não foi o `limpeza listar` que a gravou')
    return json.loads(b)


def escolher(lista: dict, grupos: list[str], caminhos: list[str]) -> list[dict]:
    """O que sai: sem grupo nem item, só o balde "pode apagar"; o de "palavra" sai citado. O que "fica" não se escolhe."""
    if not grupos and not caminhos:
        return [x for x in lista['itens'] if x['balde'] == PODE]
    por_id, por_caminho = {g['id'] for g in lista['grupos']}, {x['caminho'] for x in lista['itens']}
    ruins = [g for g in grupos if g not in por_id] + [p for p in caminhos if p not in por_caminho]
    if ruins:
        raise Recusa(f'não está na lista: {", ".join(ruins)}')
    escolhidos = [x for x in lista['itens'] if x['grupo'] in grupos or x['caminho'] in caminhos]
    presos = [f'{x["caminho"]} ({_com_quem(x["motivo"], x.get("preso_por") or [])})' for x in escolhidos if x['balde'] == FICA]
    if presos:
        raise Recusa(f'está em uso e não sai: {", ".join(presos[:3])}{" e outros" if presos[3:] else ""}')
    return escolhidos


def _remover(x: dict):
    p = x['caminho']
    if x['tipo'] == 'worktree':
        r = _git(x['wt']['repo'], 'worktree', 'remove', '--', p)
        if r.returncode:
            raise OSError(f'o git recusou: {r.stderr.strip()[:200]}')
    elif os.path.isdir(p):
        shutil.rmtree(p)                    # não segue atalho: o de dentro sai, o alvo dele fica
    else:
        os.remove(p)


def apagar(c: Casa, arquivo: str, *, palavra: str = '', hora: str = '', por: str = '', grupos=(), caminhos=(), sozinha=False, menos=(),
           pasta_cards: str = '', agora: float | None = None) -> dict:
    """Apaga o que a aprovação cobre e devolve a linha do registro. Um item recusado não para os outros."""
    agora = time.time() if agora is None else agora
    if not por.strip():
        raise Recusa('diga quem apaga: --por <nome>')
    if sozinha:
        if palavra or hora or grupos or caminhos:
            raise Recusa('--sozinha apaga só o balde "pode apagar", pela regra da casa: sem palavra, grupo nem item')
        if not c.regra:
            raise Recusa('a casa não tem regra aprovada pelo dono para apagar sem ele: `regra_aprovada`, em [limpeza] do estudio.toml, está vazia')
        palavra = c.regra
    with _uma_por_vez(c):
        lista = ler_lista(c, arquivo)
        if not sozinha:
            if not palavra.strip():
                raise Recusa('falta a aprovação do dono: --palavra "<o que ele disse>"')
            try:
                dita = datetime.strptime(hora, '%Y-%m-%d %H:%M').timestamp()
            except ValueError:
                raise Recusa('falta a hora em que o dono aprovou: --hora "AAAA-MM-DD HH:MM"') from None
            if not lista['quando'] - 60 <= dita <= agora + 60:
                raise Recusa('a aprovação tem de ser de depois da lista, e não do futuro: ele aprova o que viu')
        _na_lista(lista, menos)
        conferencias = [l for l in _registro(c) if l['tipo'] == 'conferencia' and l['arquivo'] == os.path.basename(arquivo)]
        if not conferencias:
            raise Recusa('a lista ainda não tem a conferência de outra pessoa: `limpeza conferir <lista> --por <nome>`')
        # o que a conferência tirou só sai se o dono citou aquele item; o --menos de agora vale sempre
        menos = set(menos) | {p for l in conferencias for p in l['menos_conferidos']} - set(caminhos)
        pagina = {} if sozinha else _pagina_do_sim(c, arquivo, dita)
        escolhidos = [x for x in escolher(lista, list(grupos), list(caminhos)) if x['caminho'] not in menos]
        alvos = itens(c)
        hoje = {x['caminho']: x for x in alvos}
        uso = Uso(c, alvos, pasta_cards, agora)
        if uso.falhas:
            raise Recusa(f'não li os cards ({"; ".join(uso.falhas)}): não sei o que um card aberto ainda usa. Nada foi apagado')
        if uso.sem_programas:
            raise Recusa(f'{SEM_PROGRAMAS}: neste sistema não sei se um item está em uso. Nada foi apagado')
        for p in caminhos:
            uso.tirados.pop(p, None)                   # tirado desta lista, mas o dono o citou pelo caminho
        antes, quando = livre(c), datetime.fromtimestamp(agora)
        saiu, recusou = [], []
        with open(os.path.join(c.pasta, f'apagada-{quando:%Y-%m-%d-%H%M%S}.jsonl'), 'x', encoding='utf-8') as diario:
            for velho in escolhidos:
                p, x = velho['caminho'], hoje.get(velho['caminho'])
                motivo = FORA_DA_PAGINA if pagina and p not in pagina['mostrados'] else _motivo_de_nao(c, velho, x, uso, sozinha)
                if not motivo:
                    try:
                        _remover(x)
                    except OSError as exc:
                        motivo = f'não saiu inteiro: {exc}' if os.path.lexists(p) else ''
                (recusou if motivo else saiu).append({'caminho': p, 'bytes': velho['bytes'], **({'motivo': motivo} if motivo else {})})
                diario.write(json.dumps({'saiu': not motivo, **(recusou if motivo else saiu)[-1]}, ensure_ascii=False) + '\n')
                diario.flush()
        depois = livre(c)
        linha = {'tipo': 'apagada', 'quando': agora, 'lista': os.path.basename(arquivo), 'por': por, 'palavra': palavra, 'hora': hora, 'pagina': pagina.get('pagina', ''),
                 'sozinha': sozinha, 'grupos': list(grupos), 'itens': list(caminhos), 'menos': sorted(menos), 'livre_antes': antes, 'livre_depois': depois,
                 'liberado': depois - antes, 'bytes': sum(x['bytes'] for x in saiu), 'saiu': [x['caminho'] for x in saiu], 'recusado': recusou}
        _anotar(c, linha)
    return linha


def _motivo_de_nao(c: Casa, velho: dict, x: dict | None, uso: Uso, sozinha: bool) -> str:
    """Por que este item não sai agora; '' quando sai. É a última conferência antes de apagar. O card da limpeza que registrou o sim do
    dono cita o item: isso não barra o que ele aprovou, só o que sairia sem ele."""
    if x is None or x['tipo'] != velho['tipo']:
        return 'não está mais entre os itens que a limpeza alcança'
    uso.programas()
    if uso.sem_programas:
        return SEM_PROGRAMAS
    m = medir(c, x['caminho'])
    if m['impressao'] != velho['impressao']:
        return 'mudou depois da lista'
    balde, motivo = julgar(c, x, m, uso)
    if balde == FICA or (balde == PALAVRA and velho['balde'] == PODE and (sozinha or motivo != SO_A_LIMPEZA)):
        return f'agora {NOME_DO_BALDE[balde]}: {_com_quem(motivo, uso.programa_em(x["caminho"]))}'
    return ''


# ---------------------------------------------------------------- já é hora?
def ultima_lista(c: Casa) -> dict:
    """A linha do registro da lista mais nova; {} se não há nenhuma."""
    return max((l for l in _registro(c) if l['tipo'] == 'lista'), key=lambda l: l['quando'], default={})


def precisa(c: Casa, agora: float | None = None) -> str:
    """Por que a ronda deve rodar agora; '' se não deve."""
    agora = time.time() if agora is None else agora
    lista = ultima_lista(c)
    if not lista:
        return 'nenhuma ronda registrada'
    ultima = lista['quando']
    if agora - ultima >= ENTRE_RONDAS:
        return f'a última ronda foi em {datetime.fromtimestamp(ultima):%d/%m às %H:%M}'
    respondida = any(l['tipo'] == 'apagada' and l['lista'] == lista.get('arquivo') for l in _registro(c))
    if livre(c) < c.disco_gb * 1e9 and agora - ultima >= (COM_DISCO_CHEIO if respondida else SEM_RESPOSTA):
        return f'o disco tem {tamanho(livre(c))} livres, abaixo do limite de {c.disco_gb:g} GB'
    return ''


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio limpeza', description='Acha o que ninguém usa mais e apaga só o que o dono aprovou.')
    s = p.add_subparsers(dest='acao', required=True)
    l = s.add_parser('listar', help='só lê, e grava a lista')
    a = s.add_parser('apagar', help='apaga o que o dono aprovou de uma lista')
    k = s.add_parser('conferir', help='outra pessoa leu a lista e diz o que não sai')
    m = s.add_parser('mostrar', help='registra o que a página do dono lista, antes de ela ir a ele')
    e = s.add_parser('esperar', help='põe itens à espera da palavra do dono')
    s.add_parser('precisa', help='diz se já é hora da ronda: sai com 1 se é')
    for x in (l, a):
        x.add_argument('--cards', default='', metavar='PASTA', help='sem a chave do Trello: a leitura dos boards, um <CHAVE>.json por board')
    for x in (a, k, m):
        x.add_argument('lista')
    for x in (a, k):
        x.add_argument('--menos', action='append', default=[], metavar='CAMINHO', help='este não sai')
    for x in (l, k, e, m):
        x.add_argument('--por', required=True, help='quem está fazendo isto')
    m.add_argument('--pagina', required=True, metavar='ARQUIVO', help='com o caminho inteiro de cada item, à vista ou em data-caminho="..."')
    e.add_argument('caminhos', nargs='+', metavar='CAMINHO')
    e.add_argument('--motivo', required=True)
    a.add_argument('--palavra', default='', help='o que o dono disse, com as palavras dele')
    a.add_argument('--hora', default='', help='quando ele disse: "AAAA-MM-DD HH:MM"')
    a.add_argument('--por', default='', help='quem está apagando')
    a.add_argument('--grupo', action='append', default=[], metavar='G2')
    a.add_argument('--item', action='append', default=[], metavar='CAMINHO')
    a.add_argument('--sozinha', action='store_true', help='pela regra aprovada da casa')
    o = p.parse_args(argv)
    try:
        c = Casa()
        if o.acao == 'precisa':
            motivo = precisa(c)
            print(f'hora da ronda de limpeza: {motivo}' if motivo else 'ainda não é hora da ronda de limpeza')
            return 1 if motivo else 0
        if o.acao == 'listar':
            listar(c, o.cards, por=o.por)
            return 0
        if o.acao == 'conferir':
            conferir(c, o.lista, o.por, o.menos)
            return 0
        if o.acao == 'mostrar':
            mostrar(c, o.lista, o.pagina, o.por)
            return 0
        if o.acao == 'esperar':
            esperar(c, o.caminhos, o.por, o.motivo)
            print(f'ok: {len(o.caminhos)} item(ns) à espera da palavra do dono')
            return 0
        r = apagar(c, o.lista, palavra=o.palavra, hora=o.hora, por=o.por, grupos=o.grupo, caminhos=o.item, sozinha=o.sozinha, menos=o.menos, pasta_cards=o.cards)
    except (Recusa, config.Invalida, OSError) as exc:
        print(f'limpeza: {exc}', file=sys.stderr)
        return 2
    print(f'saíram {len(r["saiu"])} item(ns), {tamanho(r["bytes"])}; livre no disco: {tamanho(r["livre_antes"])} → {tamanho(r["livre_depois"])}')
    fora = [x['caminho'] for x in r['recusado'] if x['motivo'] == FORA_DA_PAGINA]
    if fora:
        print(f'  não saíram {len(fora)}: {FORA_DA_PAGINA}. São {", ".join(fora[:3])}{f" e mais {len(fora) - 3}, no registro" if fora[3:] else ""}')
    for x in (x for x in r['recusado'] if x['motivo'] != FORA_DA_PAGINA):
        print(f'  não saiu: {x["caminho"]}: {x["motivo"]}')
    return 1 if r['recusado'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

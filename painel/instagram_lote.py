"""O lote de vídeos do Instagram: a pasta, a conferência, a prévia e o registro do que saiu.

Nada aqui fala com a rede: quem publica é o `instagram.py`, e só no comando que o dono roda no terminal dele.

**A pasta de um lote** tem os vídeos e um `lote.toml` (o formato: `skills/estudio/references/lote-do-instagram.md`). Só vídeo: ele vai
direto deste computador, e foto a API da Meta só busca num endereço público.

**O registro** é gravado antes de a Meta receber a ordem de publicar. Quem cai no meio encontra a peça como `publicando`, e ela só
volta a poder sair se a Meta disser que não saiu. A mesma peça, ou o mesmo conteúdo com outro nome, não sai duas vezes.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import time
import tomllib

import casa
import config
import sistema
from chave_do_dono import Falha

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.join(RAIZ, 'estudio')))
DADOS = casa.pasta_de_dados(HOME, RAIZ)
REGISTRO, TRAVA = 'instagram-publicado.json', 'instagram-publicado.lock'

# Os limites da API da Meta, v27.0 (referência de IG User Media, lida em 2026-12-22). MB é contado por baixo, em milhão de bytes.
MB = 1_000_000
VIDEO = {'reel': (300 * MB, 3, 15 * 60), 'story': (100 * MB, 3, 60)}                   # tamanho e segundos, mínimo e máximo
LEGENDA_MAX, HASHTAGS_MAX, MENCOES_MAX, POR_DIA = 2200, 30, 20, 50
CAMPOS = {'id', 'tipo', 'video', 'legenda', 'hashtags', 'capa', 'ia', 'sugestao'}
RX_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,40}')
RX_INVISIVEL = re.compile('[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]')
SO_VIDEO = 'só sai vídeo por aqui: foto a API da Meta só busca num endereço público, e o estúdio não tem um. Faça dela um reel'


# ------------------------------------------------------------------ os arquivos
def _caixas(b, ini: int, fim: int):
    while ini + 8 <= fim:
        n, nome, cab = struct.unpack('>I', b[ini:ini + 4])[0], bytes(b[ini + 4:ini + 8]), 8
        if n == 1:
            n, cab = struct.unpack('>Q', b[ini + 8:ini + 16])[0], 16
        n = n or fim - ini
        if n < cab or ini + n > fim:
            raise Falha('o vídeo está cortado ou estragado')
        yield nome, ini + cab, ini + n
        ini += n


def _trilha(b, ini: int, fim: int, achado: dict) -> dict:
    for n, a, z in _caixas(b, ini, fim):
        if n in (b'mdia', b'minf', b'stbl', b'edts'):
            _trilha(b, a, z, achado)
        else:
            achado.setdefault(n, a)                                  # o MOV tem um segundo hdlr, que não é o da trilha
    return achado


def _tempo(b, i: int) -> tuple[int, int]:
    """(unidades por segundo, duração) de um mvhd ou mdhd."""
    return struct.unpack('>IQ', b[i + 20:i + 32]) if b[i] else struct.unpack('>II', b[i + 12:i + 20])


def video(bruto: bytes) -> dict:
    """O que a conferência precisa de um MP4 ou MOV: duração, tamanho, quadros por segundo, codecs."""
    if bruto[4:8] != b'ftyp':
        raise Falha('não é MP4 nem MOV')
    b = memoryview(bruto)
    topo = list(_caixas(b, 0, len(b)))
    nomes = [n for n, _, _ in topo]
    if b'moov' not in nomes or b'mdat' not in nomes:
        raise Falha('o vídeo está cortado ou estragado')
    r = {'moov_antes': nomes.index(b'moov') < nomes.index(b'mdat'), 'lista_de_edicao': False, 'video': None, 'audio': None}
    for nome, i, f in _caixas(b, *topo[nomes.index(b'moov')][1:]):
        if nome == b'mvhd':
            escala, dur = _tempo(b, i)
            r['segundos'] = dur / (escala or 1)
        if nome != b'trak':
            continue
        t = _trilha(b, i, f, {})
        r['lista_de_edicao'] |= b'elst' in t
        tipo = bytes(b[t[b'hdlr'] + 8:t[b'hdlr'] + 12]) if b'hdlr' in t else b''
        if tipo not in (b'vide', b'soun') or b'stsd' not in t or b'mdhd' not in t:
            continue
        e = t[b'stsd'] + 8                                           # a primeira descrição: tamanho, codec, campos
        codec = bytes(b[e + 4:e + 8]).decode('latin-1')
        if tipo == b'soun':
            canais, taxa = struct.unpack('>H', b[e + 24:e + 26])[0], struct.unpack('>I', b[e + 32:e + 36])[0] >> 16
            r['audio'] = {'codec': codec, 'canais': canais, 'taxa': taxa}
        else:
            larg, alt = struct.unpack('>HH', b[e + 32:e + 36])
            escala, dur = _tempo(b, t[b'mdhd'])
            quadros, a = 0, t.get(b'stts')
            if a is not None:
                n = struct.unpack('>I', b[a + 4:a + 8])[0]
                quadros = sum(struct.unpack('>I', b[a + 8 + 8 * k:a + 12 + 8 * k])[0] for k in range(n))
            r['video'] = {'codec': codec, 'largura': larg, 'altura': alt, 'fps': quadros * escala / dur if dur else 0}
    if not r['video'] or 'segundos' not in r or not r['video']['altura'] or not r['video']['largura']:
        raise Falha('não achei a imagem do vídeo')
    return r


def _conferir_video(v: dict, bytes_: int, tipo: str) -> tuple[list[str], list[str]]:
    """(erros, avisos)."""
    _, minimo, maximo = VIDEO[tipo]
    im, som, erros = v['video'], v['audio'], []
    if not minimo <= v['segundos'] <= maximo:
        erros.append(f'{v["segundos"]:.1f} s, e o aceito é de {minimo} a {maximo} s')
    if im['codec'] not in ('avc1', 'avc3', 'hvc1', 'hev1'):
        erros.append(f'codec {im["codec"]!r}, e o aceito é H.264 ou HEVC')
    if not 22.9 <= im['fps'] <= 60.1:
        erros.append(f'{im["fps"]:.1f} quadros por segundo, e o aceito é de 23 a 60')
    if im['largura'] > 1920:
        erros.append(f'largura de {im["largura"]}, e o máximo é 1920')
    if not (0.01 if tipo == 'reel' else 0.1) <= im['largura'] / im['altura'] <= 10:
        erros.append('proporção fora do aceito')
    if bytes_ * 8 / max(v['segundos'], 0.1) > 25 * MB:
        erros.append('mais de 25 Mbps')
    if som and (som['codec'] != 'mp4a' or som['canais'] > 2 or som['taxa'] > 48000):
        erros.append('áudio fora do aceito (AAC, até 48 kHz, 1 ou 2 canais)')
    if not v['moov_antes'] or v['lista_de_edicao']:
        erros.append('a Meta pede o índice no começo e sem lista de edição: no ffmpeg,  -movflags +faststart -use_editlist 0')
    certo = abs(im['largura'] / im['altura'] - 9 / 16) < 0.01
    return erros, [] if certo else [f'{im["largura"]}x{im["altura"]} não é 9:16, e o Instagram vai cortar ou pôr borda']


# ------------------------------------------------------------------ o lote
class Peca:
    """Uma peça lida uma vez: os bytes conferidos são os do selo e os que sobem."""

    def __init__(self, jogo: str, conta: str, pasta: str, d: dict):
        self.jogo, self.conta, self.pasta, self.lote, self.d = jogo, conta, pasta, os.path.basename(pasta), d
        self.id, self.tipo, self.ia, self.capa = str(d.get('id') or ''), d.get('tipo'), d.get('ia'), d.get('capa', 0)
        self.sugestao, self.legenda, self.erros, self.avisos = str(d.get('sugestao') or ''), '', [], []
        self.arquivo, self.bytes = '', b''

    def _hash(self, **mais) -> str:
        base = {'conta': self.conta, 'tipo': self.tipo, 'legenda': self.legenda, 'video': hashlib.sha256(self.bytes).hexdigest(), **mais}
        return hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    @property
    def conteudo(self) -> str:
        """O post: a mesma conta, o mesmo formato, o mesmo vídeo e a mesma legenda."""
        return self._hash()

    @property
    def selo(self) -> str:
        """Tudo o que o dono viu na prévia. O começo dele é o código que ele digita."""
        return self._hash(ia=self.ia, capa=self.capa, jogo=self.jogo, lote=self.lote, id=self.id)


def _texto(p: Peca) -> None:
    legenda, tags = p.d.get('legenda', ''), p.d.get('hashtags', [])
    if not isinstance(legenda, str) or not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        p.erros.append('legenda é um texto; hashtags é uma lista de textos')
        return
    ruins = [t for t in tags if not re.fullmatch(r'#\w+', t) or t[1:].isdigit()]
    if ruins:
        p.erros.append(f'hashtag que não vale: {", ".join(ruins)} (é # e letras ou números, sem espaço)')
    p.legenda = '\n\n'.join(x for x in (legenda.strip(), ' '.join(tags)) if x)
    if RX_INVISIVEL.search(p.legenda + p.sugestao):                  # esconderia texto de quem confere a prévia
        p.erros.append('há um caractere invisível no texto: apague e escreva de novo')
    letras = len(p.legenda.encode('utf-16-le')) // 2                 # um emoji conta por dois: a conta mais apertada
    for tem, maximo, nome in ((letras, LEGENDA_MAX, 'letras na legenda com as hashtags'),
                              (len(re.findall(r'#\w', p.legenda)), HASHTAGS_MAX, 'hashtags'),
                              (len(re.findall(r'(?<!\w)@\w', p.legenda)), MENCOES_MAX, 'menções com @')):
        if tem > maximo:
            p.erros.append(f'{tem} {nome}, e o máximo é {maximo}')
    if p.tipo == 'story' and p.legenda:
        p.erros.append('story não leva legenda nem hashtag pela API: ponha o texto no vídeo')
    if p.tipo == 'reel' and not p.legenda:
        p.erros.append('falta a legenda')


def _video(p: Peca) -> None:
    nome = p.d.get('video')
    if not isinstance(nome, str) or not nome:
        p.erros.append('falta o video: é o nome do arquivo')
        return
    p.arquivo = os.path.realpath(os.path.join(p.pasta, nome))
    if not p.arquivo.startswith(p.pasta + os.sep):
        p.erros.append(f'{nome}: tem de estar dentro da pasta do lote')
        return
    if not nome.lower().endswith(('.mp4', '.mov')):
        p.erros.append(f'{nome}: {SO_VIDEO if nome.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")) else "a API só aceita MP4 e MOV"}')
        return
    try:
        teto = VIDEO[p.tipo][0]
        if os.path.getsize(p.arquivo) > teto:
            raise Falha(f'{os.path.getsize(p.arquivo) / MB:.1f} MB, e o máximo é {teto // MB} MB')
        with open(p.arquivo, 'rb') as fh:
            p.bytes = fh.read()
        v = video(p.bytes)
        erros, avisos = _conferir_video(v, len(p.bytes), p.tipo)
        p.erros += [f'{nome}: {e}' for e in erros]
        p.avisos += [f'{nome}: {a}' for a in avisos]
        if isinstance(p.capa, bool) or not isinstance(p.capa, (int, float)) or not 0 <= p.capa < v['segundos']:
            p.erros.append(f'capa é um instante do vídeo, em segundos, de 0 a {v["segundos"]:.1f}; imagem à parte a API só busca num endereço público')
        elif p.tipo == 'story' and p.capa:
            p.erros.append('story não tem capa: tire o campo')
    except Falha as exc:
        p.erros.append(f'{nome}: {exc}')
    except OSError as exc:
        p.erros.append(f'{nome}: não consegui abrir ({exc.strerror})')
    except (struct.error, IndexError, RecursionError):
        p.erros.append(f'{nome}: está cortado ou estragado')


def carregar(pasta: str, home: str = HOME) -> list[Peca]:
    """As peças do lote, cada uma com os erros e avisos dela. Não fala com a rede."""
    pasta = os.path.realpath(os.path.expanduser(pasta))
    try:
        with open(os.path.join(pasta, 'lote.toml'), 'rb') as fh:
            d = tomllib.load(fh)
    except OSError:
        raise Falha(f'não achei o lote.toml em {pasta}') from None
    except ValueError as exc:
        raise Falha(f'o lote.toml não se lê: {exc}') from None
    jogo, itens = str(d.get('jogo') or '').upper(), d.get('peca')
    contas = {j['chave']: str(j['instagram']).strip().lstrip('@').lower()
              for j in config.da_casa(home)['jogo'] if j.get('instagram')}
    if jogo not in contas:
        raise Falha(f'o lote.toml tem de dizer  jogo = "<SIGLA>"  de um jogo com @ no estudio.toml ({", ".join(contas) or "nenhum"})')
    if not isinstance(itens, list) or not itens or not all(isinstance(x, dict) for x in itens):
        raise Falha('o lote.toml não tem nenhuma [[peca]]')
    pecas, ids, conteudos = [], set(), set()
    for x in itens:
        p = Peca(jogo, contas[jogo], pasta, x)
        pecas.append(p)
        if p.tipo in ('foto', 'carrossel'):
            p.erros.append(SO_VIDEO)
            continue
        if set(x) - CAMPOS:
            p.erros.append(f'campo que não existe: {", ".join(sorted(set(x) - CAMPOS))}')
        if not RX_ID.fullmatch(p.id):
            p.erros.append('id é curto, de letras minúsculas, números e hífen')
        if p.id in ids:
            p.erros.append('o mesmo id de outra peça do lote')
        ids.add(p.id)
        if not isinstance(p.ia, bool):
            p.erros.append('ia é true ou false: diz ao Instagram se a peça foi feita com IA')
        if p.tipo not in VIDEO:
            p.erros.append(f'tipo é um destes: {", ".join(VIDEO)}')
            continue
        _video(p)
        _texto(p)
        if not p.erros:
            if p.conteudo in conteudos:
                p.erros.append('o mesmo conteúdo de outra peça do lote')
            conteudos.add(p.conteudo)
    return pecas


# ------------------------------------------------------------------ o registro
def _ler(nome: str, dados: str) -> dict:
    """O arquivo que não existe é vazio. O que não se lê é erro: sem o registro, uma peça sairia de novo."""
    try:
        with open(os.path.join(dados, nome), encoding='utf-8') as fh:
            d = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        d = None
    if not isinstance(d, dict):
        raise Falha(f'{nome} não se lê: nada sai até ele ser consertado')
    return d


def _gravar(nome: str, dados: str, d: dict) -> None:
    os.makedirs(dados, mode=0o700, exist_ok=True)
    destino = os.path.join(dados, nome)
    tmp = f'{destino}.{os.getpid()}.tmp'
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    sistema.trocar(tmp, destino)


def registro(dados: str = DADOS) -> dict:
    return _ler(REGISTRO, dados)


def anotar(p: Peca, estado: str, dados: str = DADOS, **mais) -> None:
    """Grava no disco, antes de voltar, em que ponto a peça está: `publicando`, `saiu` ou `nao_saiu`."""
    d = registro(dados)
    d[p.conteudo] = {'jogo': p.jogo, 'conta': p.conta, 'lote': p.lote, 'id': p.id, 'tipo': p.tipo, 'legenda': p.legenda,
                     'estado': estado, 'em': time.time(), **mais}
    _gravar(REGISTRO, dados, d)


def mudar(conteudo: str, estado: str, dados: str = DADOS, **mais) -> None:
    d = registro(dados)
    d[conteudo].update(estado=estado, **mais)
    _gravar(REGISTRO, dados, d)


def ja_foi(p: Peca, dados: str = DADOS) -> dict | None:
    """O registro que impede esta peça de sair: o mesmo conteúdo, ou o mesmo nome no mesmo lote."""
    d = registro(dados)
    achou = [d.get(p.conteudo)] + [x for x in d.values() if (x.get('jogo'), x.get('lote'), x.get('id')) == (p.jogo, p.lote, p.id)]
    return next((x for x in achou if x and x.get('estado') != 'nao_saiu'), None)


@contextlib.contextmanager
def sozinho(dados: str = DADOS):
    """Uma publicação por vez na máquina."""
    os.makedirs(dados, mode=0o700, exist_ok=True)
    with open(os.path.join(dados, TRAVA), 'w', encoding='utf-8') as fh:
        try:
            sistema.trancar(fh, esperar=False)
        except OSError:
            raise Falha('outra publicação está andando nesta máquina') from None
        yield


def situacao(p: Peca, dados: str = DADOS) -> str:
    foi = ja_foi(p, dados)
    if foi:
        return 'já saiu' if foi['estado'] == 'saiu' else 'em dúvida: a ordem foi dada e a Meta ainda não confirmou'
    return 'com erro' if p.erros else 'pronta'


def mostrar(p: Peca, dados: str = DADOS, inteira: bool = False) -> list[str]:
    saida = [f'{p.id or "(sem id)"}: {p.tipo}, {situacao(p, dados)}' + (f' (sugestão: {p.sugestao})' if p.sugestao else '')]
    if inteira:
        saida += [f'  vídeo: {p.arquivo}'] + ([f'  capa: o instante {p.capa:g} s do vídeo'] if p.tipo == 'reel' else [])
        saida += [f'  | {linha}' for linha in p.legenda.splitlines()] + [f'  feita com IA: {"sim" if p.ia else "não"}']
    return saida + [f'  ERRO: {e}' for e in p.erros] + [f'  aviso: {a}' for a in p.avisos]


def abrir_previa(p: Peca, pasta: str) -> None:
    """Abre uma cópia do vídeo que vai sair e, com o ffmpeg na máquina, a imagem da capa."""
    copia, capa = os.path.join(pasta, 'video' + os.path.splitext(p.arquivo)[1].lower()), os.path.join(pasta, 'capa.png')
    with open(copia, 'wb') as fh:
        fh.write(p.bytes)
    abrir = [copia]
    if p.tipo == 'reel' and shutil.which('ffmpeg'):
        subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(p.capa), '-i', copia, '-frames:v', '1', capa],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False)
        abrir += [capa] if os.path.exists(capa) else []
    if not sistema.abrir(*abrir):
        print(f'  não consegui abrir o vídeo: veja  {p.arquivo}')

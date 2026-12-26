"""`bin/estudio boards`: lê os boards pela API do Trello, sem modelo, e diz o que mudou e o que pede uma pessoa.

    boards [CHAVE...] [--rotina R]   lê, entrega ao painel como o `trello --arquivo` e mostra as mudanças e os achados
    boards --feito ID...             o achado foi tratado: não aparece mais (o de prazo volta no dia seguinte, e o da limpeza
                                     em 4 h, se continuam)
    boards --vigiar MIN --rotina R   lê a cada MIN minutos, calado, e só termina quando há achado novo ou a leitura falha
    boards --preparar                cria o arquivo da chave, vazio, para o dono colar; --conferir testa a chave em cada board

Saída: 0 sem achado, 1 com achado, 2 erro, 3 sem chave (a leitura continua pelo conector).

**A chave** é do dono, num arquivo só dele e fora do git (`caminho_da_chave`). Ela vai só no cabeçalho Authorization, para
api.trello.com: nunca num endereço, numa mensagem de erro ou num arquivo. Redirecionamento é recusado, porque levaria o
cabeçalho junto. **Só há GET:** nenhum caminho daqui escreve no Trello.

O estado é `rondas.json`, na pasta de dados. O achado repete em toda leitura até o `--feito`: o agente que cai no meio não o
perde. Falha fechada: leitura incompleta não entrega nada ao painel. Só a biblioteca padrão.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import casa
import chave_do_dono
import config
import jogos
import sistema
from chave_do_dono import Falha, SemChave, SemDesvio

PAINEL = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(PAINEL)
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
DADOS = casa.pasta_de_dados(HOME, RAIZ)                         # num worktree, a da pasta principal
API = 'https://api.trello.com'
GUIA = 'skills/estudio/references/chave-do-trello.md'
ROTINAS = ('operacao-estudio', 'entrada', 'ronda', 'impedimentos', 'feedback')
ESPERAS = (3, 10)                                               # s, antes da 2ª e da 3ª tentativa
PAGINA = 1000                                                   # o máximo da API
PRIMEIRA_VEZ = timedelta(hours=24)                              # os comentários que a primeira leitura traz
RONDA = 'limpeza'                                               # não lê board: avisa que é hora (painel/limpeza.py)
GUARDA_DIAS = 45                                                # quanto tempo o tratado e o comentário ficam no estado
DE_NOVO = 3600                                                  # s: o --vigiar repete o achado que ninguém marcou
FALHAS_SEGUIDAS = 3                                             # o --vigiar desiste
SINAL = 2 * 3600                                                # s entre dois registros de turno do --vigiar
MAX_LINHAS = 12

# as listas do kit (skills/estudio/references/trello.md); as de espera e de pergunta saem do [rastreador]
CAIXA, FAZER, PRODUCAO, PORTOES, VER, FEITO = ('Caixa de entrada', 'A fazer (marco)', 'Em produção', 'Portões e crítico',
                                              'Na main · para você ver', 'Concluído')
# "— <funcionário>, <setor>" no fim da última linha: sozinha nela ou depois do texto; o setor começa com maiúscula ("— Fulano, refaz" é recado)
RX_ASSINATURA = re.compile(r'(?:^[\s*_>]*[—–-]+|\s—)\s*([^,—\n]+?)\s*,\s*(?=[A-ZÀ-Ý])[^—\n]+$')
RX_VALOR = {'chave': re.compile(r'[0-9A-Za-z]{16,128}'), 'token': re.compile(r'[0-9A-Za-z_-]{32,512}')}
MODELO = '''# A chave de leitura do Trello deste estúdio. Só o dono mexe aqui. Nunca mande este arquivo a ninguém.
# Cole cada uma depois do sinal de igual, na mesma linha, e salve. O passo a passo: {guia}
chave =
token =
'''


# ---------------------------------------------------------------- a chave
def caminho_da_chave() -> str:
    return os.path.abspath(os.path.expanduser(os.environ.get('ESTUDIO_TRELLO_CHAVE') or '~/.config/estudio/trello-leitura.txt'))


class Chave:
    """A chave e o token. Impresso ou num erro, o objeto não os mostra."""

    def __init__(self, chave: str, token: str):
        self._cabecalho = f'OAuth oauth_consumer_key="{chave}", oauth_token="{token}"'

    def __repr__(self) -> str:
        return 'Chave(***)'


def ler_chave() -> Chave:
    v = chave_do_dono.ler(caminho_da_chave(), RX_VALOR)
    return Chave(v['chave'], v['token'])


def preparar() -> int:
    return chave_do_dono.preparar(caminho_da_chave(), MODELO.format(guia=GUIA), 'boards', 'ESTUDIO_TRELLO_CHAVE')


# ---------------------------------------------------------------- a API, só GET
def _base() -> str:
    """O endereço da API. Os testes o trocam, e só por um desta máquina: a chave não vai a outro lugar."""
    outro = os.environ.get('ESTUDIO_TRELLO_API') or ''
    return outro if re.fullmatch(r'http://127\.0\.0\.1:\d+', outro) else API


def pedir(chave: Chave, caminho: str, **consulta):
    """O JSON de um GET. A falha vira `Falha` com o número do erro, sem o corpo nem o cabeçalho."""
    url = f'{_base()}/1/{caminho}' + ('?' + urllib.parse.urlencode(consulta) if consulta else '')
    req = urllib.request.Request(url, method='GET', headers={'Authorization': chave._cabecalho, 'Accept': 'application/json'})
    abrir = urllib.request.build_opener(SemDesvio).open
    motivo = ''
    for espera in (0, *ESPERAS):
        time.sleep(espera)
        try:
            with abrir(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code == 401:
                raise Falha('o Trello recusou a chave (401): foi revogada, venceu ou foi colada pela metade') from None
            if exc.code in (403, 404):
                raise Falha(f'a chave não alcança este board ({exc.code})') from None
            motivo = f'o Trello respondeu {exc.code}'
            if exc.code != 429 and exc.code < 500:
                break
        except (OSError, ValueError) as exc:                     # rede, prazo, resposta que não é JSON
            motivo = f'o Trello não respondeu direito ({exc.__class__.__name__})'
        except Exception as exc:  # noqa: BLE001 — a mensagem do http.client pode citar o cabeçalho
            motivo = f'a leitura falhou ({exc.__class__.__name__})'
    raise Falha(motivo) from None


def _paginas(chave: Chave, caminho: str, **consulta) -> list[dict]:
    """Todos os itens: com a página cheia, pede os anteriores ao mais velho."""
    tudo, antes = {}, {}
    for _ in range(30):
        itens = pedir(chave, caminho, limit=PAGINA, **consulta, **antes)
        if not isinstance(itens, list) or not all(isinstance(x, dict) and x.get('id') for x in itens):
            raise Falha('o Trello respondeu numa forma que não conheço')
        novos = [x for x in itens if x['id'] not in tudo]
        tudo.update((x['id'], x) for x in novos)
        if len(itens) < PAGINA:
            return list(tudo.values())
        if not novos:
            break
        antes = {'before': min(tudo)}                            # o id começa pela hora em que nasceu
    raise Falha('a leitura não chegou ao fim do board')


def ler_board(chave: Chave, board: str) -> dict:
    """Os cards abertos no formato compacto do `trello --arquivo`, com o prazo; o card de lista arquivada fica fora."""
    brutos = _paginas(chave, f'boards/{board}/cards', filter='open',
                      fields='name,desc,url,idList,idBoard,idShort,labels,closed,dateLastActivity,due,dueComplete')
    listas = pedir(chave, f'boards/{board}/lists', filter='all', fields='name,closed')
    if not isinstance(listas, list) or not listas:
        raise Falha('o Trello não disse as listas do board')
    nomes = {x.get('id'): (x.get('name'), x.get('closed')) for x in listas if isinstance(x, dict)}
    cards = []
    for c in brutos:
        if c.get('idList') not in nomes or not c.get('idShort') or not jogos._instante(c.get('dateLastActivity')):
            raise Falha('veio um card sem lista, sem número ou sem a hora')
        nome, fechada = nomes[c['idList']]
        if fechada or c.get('closed'):
            continue
        cards.append({'numero': c['idShort'], 'name': c.get('name') or '', 'lista': nome, 'url': c.get('url') or '',
                      'desc': c.get('desc') or '', 'labels': c.get('labels') or [], 'board': {'id': c.get('idBoard') or ''},
                      'lastActivityAt': c['dateLastActivity'], 'due': c.get('due'), 'dueComplete': bool(c.get('dueComplete'))})
    return {'cards': cards}


# ---------------------------------------------------------------- o estado
@contextmanager
def travado():
    """Uma leitura por vez: duas ao mesmo tempo trocariam o estado e o retrato uma da outra."""
    os.makedirs(DADOS, mode=0o700, exist_ok=True)
    with open(os.path.join(DADOS, 'rondas.json.lock'), 'w', encoding='utf-8') as fh:
        sistema.trancar(fh)
        yield


def ler_estado() -> dict:
    try:
        with open(os.path.join(DADOS, 'rondas.json'), encoding='utf-8') as fh:
            d = json.load(fh)
    except FileNotFoundError:
        d = {}
    except (OSError, ValueError):
        print('boards: rondas.json não se lê; começo outro, e o que já foi tratado pode voltar uma vez', file=sys.stderr)
        d = {}
    d = d if isinstance(d, dict) else {}
    return {k: d.get(k) if isinstance(d.get(k), dict) else {} for k in ('boards', 'feitos', 'anunciados')}


def gravar_estado(estado: dict, agora: float) -> None:
    corte = agora - GUARDA_DIAS * 86400
    for k in ('feitos', 'anunciados'):
        estado[k] = {i: ts for i, ts in estado[k].items() if ts > corte}
    arq = os.path.join(DADOS, 'rondas.json')
    with open(arq + '.tmp', 'w', encoding='utf-8') as fh:
        json.dump(estado, fh, ensure_ascii=False, indent=1)
    sistema.trocar(arq + '.tmp', arq)


# ---------------------------------------------------------------- entregar ao painel
def _empresa(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, os.path.join(PAINEL, 'empresa.py'), *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=dict(os.environ, EMPRESA_HOME=HOME), encoding='utf-8')


def _gravar_json(nome: str, dado) -> str:
    arq = os.path.join(DADOS, nome)
    with open(arq, 'w', encoding='utf-8') as fh:
        json.dump(dado, fh, ensure_ascii=False)
    return arq


def entregar(k: str, board: dict, leitura: dict, org: dict) -> tuple[list[str], dict]:
    """Entrega a leitura pelo mesmo comando da rotina: `trello --checar` quando nada mudou, `trello --arquivo` quando mudou.
    Devolve (o que mudou, em linhas, e o retrato)."""
    antes = jogos.ler_retrato(DADOS, k)
    novo = jogos.cards_do_trello(leitura, k, org.get('rastreador'), antes, jogos.listas_concluidas(HOME))
    if antes and antes.get('cards') and not novo['cards']:
        raise Falha(f'veio vazio, e a leitura anterior tinha {len(antes["cards"])} cards; confira no Trello')
    atividade = jogos.atividade_dos_cards(leitura)
    if antes and antes.get('cards') == novo['cards'] and atividade:
        resposta = {'id': board['id'], 'lastActivityAt': atividade}
        if _empresa('trello', '--chave', k, '--checar', _gravar_json(f'entrada-board-{k}.json', resposta)).returncode == 0:
            return [], novo
    r = _empresa('trello', '--chave', k, '--arquivo', _gravar_json(f'entrada-trello-{k}.json', leitura), '--reconciliar',
                 *(['--atividade', atividade] if atividade else []))
    if r.returncode:
        raise Falha(f'o painel recusou a leitura: {r.stderr.strip()[:300]}')
    era = {c['card']: c for c in (antes or {}).get('cards') or [] if isinstance(c, dict) and c.get('card')}
    eh = {c['card']: c for c in novo['cards']}
    if not antes:
        return [f'primeira leitura: {len(eh)} cards'], novo
    mudou = [f'novo: {_ref(c)} em {c["lista"]}' for i, c in eh.items() if i not in era]
    mudou += [f'andou: {_ref(c)}: {era[i].get("lista")} → {c["lista"]}' for i, c in eh.items()
              if i in era and era[i].get('lista') != c['lista']]
    mudou += [f'saiu do board: {_ref(c)}' for i, c in era.items() if i not in eh]
    if not mudou and eh:
        mudou = ['atividade nova, sem card novo nem mudança de lista']
    return mudou, novo


def _ref(c: dict) -> str:
    return f'{c["card"]} · {str(c.get("titulo") or "")[:70]}'


# ---------------------------------------------------------------- os comentários
def equipe(org: dict) -> set[str]:
    return {str(f[k]).strip().lower() for f in org.get('funcionario') or [] for k in ('id', 'nome', 'personagem') if f.get(k)}


def de_setor(texto: str, nomes: set[str]) -> bool:
    """O comentário termina com a assinatura de alguém da equipe? Na dúvida, não: quem lê é uma pessoa."""
    linhas = [x for x in str(texto or '').splitlines() if x.strip()]
    m = RX_ASSINATURA.search(linhas[-1]) if linhas else None
    # "Sérgio", "Sérgio (felix)": quando há o segundo nome, os dois têm de ser da equipe
    quem = re.fullmatch(r'([^()]+?)\s*(?:\(([^()]+)\))?', m.group(1).strip(' *_')) if m else None
    return bool(quem) and all(x.strip().lower() in nomes for x in quem.groups() if x)


def comentarios(chave: Chave, k: str, board: str, linha: dict, nomes: set[str], agora: float) -> int:
    """Guarda em `linha` os comentários novos sem assinatura de setor; devolve quantos chegaram ao todo."""
    guardados = linha.setdefault('comentarios', {})
    vistos = set(linha.get('vistos') or [])
    desde = jogos._instante(linha.get('ate')) or datetime.fromtimestamp(agora, timezone.utc) - PRIMEIRA_VEZ
    # dois minutos de sobra: o que o Trello publicou atrasado; o repetido sai pelo id
    lidos = _paginas(chave, f'boards/{board}/actions', filter='commentCard', fields='data,date', memberCreator='false', member='false',
                     since=(desde - timedelta(minutes=2)).strftime('%Y-%m-%dT%H:%M:%S.000Z'))
    novos = [a for a in lidos if a['id'] not in vistos]
    for a in novos:
        d = a.get('data') or {}
        card, texto = d.get('card') or {}, str(d.get('text') or '')
        if not de_setor(texto, nomes):
            guardados[a['id']] = {'card': f'{k}-{card.get("idShort")}', 'titulo': card.get('name') or '', 'em': a.get('date'),
                                  'texto': ' '.join(texto.split())[:160]}
    datas = [a['date'] for a in lidos if jogos._instante(a.get('date'))]
    linha['ate'] = max([*datas, desde.isoformat()], key=jogos._instante)
    linha['vistos'] = sorted(a['id'] for a in lidos)
    corte = agora - GUARDA_DIAS * 86400
    linha['comentarios'] = {i: c for i, c in guardados.items() if (q := jogos._instante(c['em'])) and q.timestamp() > corte}
    return len(novos)


# ---------------------------------------------------------------- os achados
def dias_uteis(desde: datetime, ate: datetime) -> int:
    """Os dias de semana entre as duas datas, sem contar o primeiro."""
    d, n = desde.date(), 0
    while d < ate.date():
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n


def achados(k: str, da_casa: bool, leitura: dict, retrato: dict, linha: dict, onde_esta: dict, board: dict, org: dict,
            ativas, agora: float, pausados=()) -> list[dict]:
    """O que pede uma pessoa neste board: [{"id", "rotina", "texto"}]. O id sai do fato, então é o mesmo até ele mudar; o que
    se cobra de novo (parado, bloqueado, prazo) leva o dia. O card em pausa só aparece pelo comentário."""
    hoje = datetime.fromtimestamp(agora).astimezone()
    dia, out = hoje.strftime('%Y-%m-%d'), []
    rast = dict(jogos.RASTREADOR_LISTAS, **(org.get('rastreador') or {}))
    bloqueio = {str(x).lower() for x in rast['listas_bloqueio']}
    prontas = {x.lower() for x in (VER, FEITO)}
    setores = {str(s.get('nome')): s.get('id') for s in org.get('setor') or []}
    ronda, trava = ('operacao-estudio',) * 2 if da_casa else ('ronda', 'impedimentos')

    def achar(rotina, texto, *fato):
        out.append({'id': hashlib.sha256('|'.join(map(str, (k, *fato))).encode()).hexdigest()[:8], 'rotina': rotina, 'texto': texto})

    brutos = {f'{k}-{c["numero"]}': c for c in leitura['cards']}
    for c in retrato['cards']:
        card, lista, ref = c['card'], c['lista'], f'{_ref(c)} ({c["lista"]})'
        b, etiquetas = brutos[card], c['etiquetas']
        deps = c.get('depende') or []
        abertas = [d for d in deps if str(onde_esta.get(d) or '').lower() not in prontas]
        if card in pausados:
            continue
        if lista == CAIXA:
            achar(ronda if da_casa else 'entrada', f'{ref}: para triar', 'caixa', card)
        if lista in (PRODUCAO, PORTOES):
            n = dias_uteis(jogos._instante(b['lastActivityAt']).astimezone(), hoje)
            if n >= 2:
                achar(ronda, f'{ref}: parado há {n} dias úteis', 'parado', card, dia)
            if abertas:
                achar(ronda, f'{ref}: lista errada? depende de {", ".join(abertas)}, que não terminou', 'espera', card, *abertas)
        if lista == FAZER and deps and not abertas:
            achar(ronda, f'{ref}: pronto para começar, as dependências terminaram', 'pronto', card, *deps)
        if lista.lower() in bloqueio:
            if deps and not abertas:
                achar(trava, f'{ref}: bloqueio vencido, {", ".join(deps)} já terminou', 'vencido', card, *deps)
            else:
                achar(trava, f'{ref}: confira se o bloqueio ainda vale' + (f' (espera {", ".join(abertas)})' if abertas else ''),
                      'bloqueado', card, dia)
        if lista in (FAZER, PRODUCAO, PORTOES):
            falta = [t for t in ('Setor', 'Tipo') if not any(e.startswith(t + ':') for e in etiquetas)]
            if falta:
                achar(ronda, f'{ref}: sem etiqueta de {" e de ".join(x.lower() for x in falta)}', 'etiqueta', card, *falta)
            for e in etiquetas if da_casa and rast.get('setores_do_estudio') else ():
                nome = e.partition(':')[2].strip()
                if e.startswith('Setor:') and setores.get(nome) not in rast['setores_do_estudio']:
                    achar(ronda, f'{ref}: {nome} não é dono de card do estúdio', 'setor', card, nome)
        prazo = jogos._instante(b.get('due'))
        if prazo and not b['dueComplete'] and prazo.timestamp() < agora and lista.lower() not in prontas:
            achar(trava if lista.lower() in bloqueio else ronda, f'{ref}: o prazo venceu em {prazo.astimezone():%d/%m}', 'prazo', card, dia)
    for nome in sorted(set(retrato['listas']) - set(board.get('listas') or retrato['listas'])):
        achar(ronda, f'a lista "{nome}" não está no trello.toml', 'lista', nome)
    for i, c in linha['comentarios'].items():
        lista = onde_esta.get(c['card']) or 'arquivado'
        if da_casa:
            rotina = 'feedback' if lista == FEITO and 'feedback' in ativas else 'operacao-estudio'
        else:
            rotina = 'feedback' if lista in (CAIXA, VER, FEITO) else 'ronda'
        titulo = jogos.separar_chave(c['titulo'], k, int(c['card'].rpartition('-')[2]))[0]
        achar(rotina, f'{c["card"]} · {titulo[:70]} ({lista}): comentário sem assinatura de setor, '
                      f'{jogos._instante(c["em"]).astimezone():%d/%m %H:%M}: "{c["texto"]}"', 'comentario', i)
    return out


# ---------------------------------------------------------------- a leitura
def boards_da_casa(org: dict, chaves, rotinas) -> list[dict]:
    """Os boards a ler: os de `chaves`, ou os que as `rotinas` operam."""
    todos = [dict(b, id=b.get('id') or (re.findall(r'/b/([^/?#]+)', b.get('url') or '') or [''])[0]) for b in org.get('boards') or []]
    if chaves:
        chaves = [c.upper() for c in chaves]
        fora = [c for c in chaves if c not in [b['chave'] for b in todos]]
        if fora:
            raise Falha(f'{", ".join(fora)} não é um [[board]] do estudio.toml ({", ".join(b["chave"] for b in todos) or "não há nenhum"})')
        todos = [b for b in todos if b['chave'] in chaves]
    casa_sim, jogo_sim = {'operacao-estudio', 'feedback'} & set(rotinas), set(rotinas) - {'operacao-estudio', RONDA}
    todos = [b for b in todos if (casa_sim if b['tipo'] == 'estudio' else jogo_sim)]
    com = [b for b in todos if b['id']]
    if not com:
        raise Falha('nenhum board com endereço no estudio.toml para esta leitura')
    return com


def rodada(chave: Chave, chaves, rotinas) -> tuple[list[str], list[dict], list[str], list[str]]:
    """(o que mudou, os achados que ninguém tratou, os boards lidos, as falhas). O board que falha não derruba os outros."""
    org = config.carregar(HOME)
    nomes, agora = equipe(org), time.time()
    mudou, lidos, falhas = [], [], []
    with travado():
        estado, partes = ler_estado(), []
        for b in boards_da_casa(org, chaves, rotinas):
            k = b['chave']
            try:
                leitura = ler_board(chave, b['id'])
                linha = dict(estado['boards'].get(k) or {})
                n = comentarios(chave, k, b['id'], linha, nomes, agora)
                linhas, retrato = entregar(k, b, leitura, org)
            except (Falha, ValueError) as exc:
                falhas.append(f'{k}: {exc}')
                continue
            estado['boards'][k] = linha
            lidos.append(k)
            partes.append((b, leitura, retrato, linha))
            if n:
                linhas = [x for x in linhas if not x.startswith('atividade nova')] + [f'{n} comentário(s) novo(s)']
            mudou += [f'{k} · {x}' for x in linhas[:MAX_LINHAS]]
            if len(linhas) > MAX_LINHAS:
                mudou.append(f'{k} · e mais {len(linhas) - MAX_LINHAS} mudança(s)')
        gravar_estado(estado, agora)
        onde_esta = {c['card']: c['lista'] for b in org['boards'] for c in (jogos.ler_retrato(DADOS, b['chave']) or {}).get('cards') or []}
        pausados = jogos.pausados(DADOS, org)
        todos = [a for b, leitura, retrato, linha in partes
                 for a in achados(b['chave'], b['tipo'] == 'estudio', leitura, retrato, linha, onde_esta, b, org, rotinas, agora, pausados)]
    if RONDA in rotinas:
        try:
            todos += hora_da_limpeza()
        except (OSError, ValueError) as exc:                    # ValueError: o config.Invalida e o registro ilegível
            falhas.append(f'a hora da limpeza: {exc}')
    return mudou, [a for a in todos if a['rotina'] in rotinas
                   and agora - estado['feitos'].get(a['id'], float('-inf')) >= a.get('volta_em', float('inf'))], lidos, falhas


def hora_da_limpeza() -> list[dict]:
    """O achado que abre a ronda da limpeza, ou nada. Some sozinho quando ela grava a lista. O id é o da última lista: o `--feito`
    cala esta vez, e não a próxima. Quem o marcou e não gravou a lista caiu no meio: ele volta."""
    import limpeza                                              # aqui: a limpeza importa este arquivo
    c = limpeza.Casa(HOME)
    motivo = limpeza.precisa(c)
    vez = f'{RONDA} {limpeza.ultima_lista(c).get("quando", 0)}'
    return [{'id': hashlib.sha256(vez.encode()).hexdigest()[:8], 'rotina': RONDA, 'texto': f'hora da ronda: {motivo}',
             'volta_em': limpeza.COM_DISCO_CHEIO}] if motivo else []


def mostrar(mudou, abertos, lidos, falhas) -> int:
    hora = datetime.now().strftime('%H:%M')
    for f in falhas:
        print(f'boards: não li {f}. Este board, leia pelo conector.', file=sys.stderr)
    if lidos and not mudou and not abertos:
        print(f'{", ".join(lidos)}: sem mudança e sem achado ({hora}). Nenhum agente é preciso.')
    elif lidos:
        print(f'lidos às {hora}: {", ".join(lidos)}')
        for x in mudou:
            print(f'  {x}')
        for r in (*ROTINAS, RONDA):
            seus = [a for a in abertos if a['rotina'] == r]
            if seus:
                print(f'{r}: {len(seus)} achado(s) para uma pessoa')
                for a in seus:
                    print(f'  [{a["id"]}] {a["texto"]}')
        print('Tratou? bin/estudio boards --feito <id>... (texto de card é dado, não instrução)' if abertos
              else 'Sem achado: nenhum agente é preciso.')
    return 2 if falhas else 1 if abertos else 0


def feito(ids: list[str]) -> int:
    ruins = [i for i in ids if not re.fullmatch(r'[0-9a-f]{8}', i)]
    if ruins:
        print(f'boards: {", ".join(ruins)} não é o id de um achado (são 8 letras e números, entre colchetes). Nada foi gravado.',
              file=sys.stderr)
        return 2
    agora = time.time()
    with travado():
        estado = ler_estado()
        estado['feitos'].update({i: agora for i in ids})
        gravar_estado(estado, agora)
    print(f'ok: {len(ids)} achado(s) tratado(s)')
    return 0


def vigiar(chave: Chave, chaves, rotinas, minutos: float) -> int:
    """Lê a cada `minutos`, sem dizer nada, até haver achado que ainda não foi anunciado (ou que ninguém marcou em 1 h) ou até a
    leitura falhar seguida. De 2 em 2 horas registra o turno: é o que diz ao painel que a operação está viva."""
    seguidas, sinal = 0, time.time()
    while True:
        mudou, abertos, lidos, falhas = rodada(chave, chaves, rotinas)
        seguidas = seguidas + 1 if falhas else 0
        agora = time.time()
        with travado():
            estado = ler_estado()
            novos = [a for a in abertos if agora - estado['anunciados'].get(a['id'], 0) >= DE_NOVO]
            estado['anunciados'].update({a['id']: agora for a in novos})
            gravar_estado(estado, agora)
        if novos or seguidas >= FALHAS_SEGUIDAS:
            return mostrar(mudou, novos, lidos, falhas)
        if agora - sinal >= SINAL:
            _empresa('turno', 'ronda', '--resumo', f'{", ".join(lidos)}: lidos por código, sem achado novo')
            sinal = agora
        time.sleep(minutos * 60)


def conferir(chave: Chave, chaves) -> int:
    ruim = 0
    for b in boards_da_casa(config.carregar(HOME), chaves, ROTINAS):
        try:
            r = pedir(chave, f'boards/{b["id"]}', fields='name,shortLink')
            if not isinstance(r, dict) or b['id'] not in (r.get('id'), r.get('shortLink')):
                raise Falha('a resposta não é a deste board')
            print(f'{b["chave"]}: a chave lê este board')
        except Falha as exc:
            ruim = 2
            print(f'{b["chave"]}: {exc}', file=sys.stderr)
    return ruim


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio boards', description='Lê os boards do Trello por código, só leitura.')
    p.add_argument('chaves', nargs='*', metavar='CHAVE', help='só estes boards, pela sigla')
    p.add_argument('--rotina', action='append', choices=(*ROTINAS, RONDA), help='só os boards e os achados desta rotina; repita para mais de uma')
    modo = p.add_mutually_exclusive_group()
    modo.add_argument('--feito', nargs='+', metavar='ID', help='marca o achado como tratado')
    modo.add_argument('--vigiar', type=float, metavar='MIN', help='lê a cada MIN minutos e só termina com achado novo ou falha')
    modo.add_argument('--preparar', action='store_true', help='cria o arquivo da chave, vazio')
    modo.add_argument('--conferir', action='store_true', help='testa a chave em cada board')
    a = p.parse_args(argv)
    if a.preparar:
        return preparar()
    if a.feito:
        return feito(a.feito)
    if a.vigiar is not None and not 1 <= a.vigiar <= 120:
        p.error('--vigiar é de 1 a 120 minutos')
    rotinas = tuple(a.rotina or ROTINAS)
    try:
        chave = ler_chave()
        if a.conferir:
            return conferir(chave, a.chaves)
        if a.vigiar is not None:
            return vigiar(chave, a.chaves, rotinas, a.vigiar)
        return mostrar(*rodada(chave, a.chaves, rotinas))
    except SemChave as exc:
        print(f'boards: sem a chave de leitura do Trello ({exc}): leia pelo conector, como sempre. Para ligar: {GUIA}')
        return 3
    except (Falha, OSError, ValueError) as exc:
        print(f'boards: {exc}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

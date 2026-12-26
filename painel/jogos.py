"""Jogos do estúdio: a ponte do Trello com o painel e a visão macro por jogo.

Um estúdio com vários jogos tem um board por jogo. Este módulo faz duas coisas, sem rede e só com a biblioteca padrão:

  1. `cards_do_trello`: transforma os cards de um board (como o conector do Trello os devolve, ou no formato
     compacto abaixo) nos itens que o motor já entende (o evento `jira`: card, título, status). A chave do card é o
     prefixo do board e o número do card no Trello: FAR-nn. O número sai da URL do card (/c/<shortLink>/<n>-slug).
  2. `visao`: junta os jogos do estudio.toml (estágio, marco, produtor, board) com o último retrato de cada board
     (dados/trello-<CHAVE>.json) e devolve, por jogo, a barra de progresso: cards feitos ÷ cards do marco (a pergunta
     para o CEO não é card do marco, nem depois de respondida).

Formato compacto de um board:
  {"cards": [{"numero": 12, "titulo": "...", "lista": "Em produção", "etiquetas": ["Setor: Arte"], "url": "..."}]}
"""

import json
import os
import re
import subprocess
import time
from datetime import datetime

import casa
import config
import sistema

URL_CARD = re.compile(r'/c/[^/]+/(\d+)(?:-|/|$)')
# A chave no começo do título (regra da casa: a chave aparece no Trello): "FAR-nn · Ponte".
# O separador é o ponto do meio; também valem "-", "–", "—", ":" e "|", e a chave sozinha.
CHAVE_NO_TITULO = re.compile(r'^\s*([A-Za-z]+)-(\d+)(?=$|[\s·•:|–—-])\s*(?:[·•:|–—-]\s*)?')
PROGRESSO_PADRAO = {'feito': ['Concluído'], 'fora': ['Caixa de entrada']}
RASTREADOR_LISTAS = {'listas_ignoradas': [], 'listas_bloqueio': [], 'listas_pergunta': []}
ESPERA = {'bloqueio': 'bloqueado no Trello (o motivo está no card)', 'aguardando': 'sua resposta (Perguntas para você)'}


def _nomes(v) -> list[str]:
    """Nomes de uma lista de etiquetas, venham como texto ou como objeto {name|nome}."""
    out = []
    for x in v or []:
        n = x.get('name') or x.get('nome') if isinstance(x, dict) else x
        if n:
            out.append(str(n))
    return out


def _numero(c: dict):
    for k in ('numero', 'number', 'idShort', 'shortId'):
        if str(c.get(k) or '').strip().isdigit():
            return int(c[k])
    m = URL_CARD.search(str(c.get('url') or c.get('shortUrl') or ''))
    return int(m.group(1)) if m else None


def separar_chave(titulo: str, chave: str, numero: int) -> tuple[str, str]:
    """(o título sem a chave do board no começo, o aviso). No Trello o título começa pela chave do card
    ("FAR-nn · Ponte levadiça"); o painel põe a chave antes do rótulo, então ela sai do título. A chave do
    título que não bate com o número do card não vale: vale o número (o da URL), e o aviso diz isso. Chave de outro
    prefixo fica no título: é texto."""
    titulo = str(titulo or '').strip()
    m = CHAVE_NO_TITULO.match(titulo)
    if not m or m.group(1).upper() != str(chave).upper():
        return titulo, ''
    resto, n = titulo[m.end():].strip(), int(m.group(2))
    if n == numero:
        return resto, ''
    chave = str(chave).upper()
    return resto, (f'{chave}-{numero}: o título começa por {chave}-{n}, mas o número do card no Trello é {numero}; '
                   f'vale {chave}-{numero} (corrija o título no Trello)')


def _lista(c: dict, da_lista: str = '') -> str:
    li = c.get('lista') or c.get('listName') or c.get('list')
    if isinstance(li, dict):
        li = li.get('name') or li.get('nome')
    return str(li or da_lista or '').strip()


def _nos(valor, onde: str) -> list:
    """A lista de itens de `valor`: a própria lista, ou `nodes` da forma paginada do conector
    ({"totalCount", "nodes", "pageInfo"}). Página incompleta é recusada: sincronizar meio board apagaria o resto."""
    if valor is None:
        return []
    if isinstance(valor, list):
        return valor
    if isinstance(valor, dict) and isinstance(valor.get('nodes'), list):
        nos = valor['nodes']
        if (valor.get('pageInfo') or {}).get('hasNextPage'):
            raise ValueError(f'{onde}: a resposta está paginada e faltam páginas (hasNextPage); junte todas antes de entregar')
        total = valor.get('totalCount')
        if isinstance(total, int) and total != len(nos):
            raise ValueError(f'{onde}: vieram {len(nos)} de {total} itens; junte todas as páginas antes de entregar')
        return nos
    raise ValueError(f'{onde}: esperava uma lista ou {{"nodes": [...]}}')


def _brutos(bruto) -> list[tuple[dict, str]]:
    """(card, nome da lista que o contém) de qualquer das formas aceitas: lista de cards, {"cards": [...]},
    a resposta do conector ({"cards": {"totalCount", "nodes": [...], "pageInfo"}}), ou listas com os cards dentro
    ({"lists"|"listas": [{"name"|"nome": ..., "cards": [...]}]}). Forma desconhecida levanta ValueError: um board
    lido como vazio por engano apagaria o quadro na reconciliação."""
    if isinstance(bruto, list):
        return [(c, '') for c in bruto if isinstance(c, dict)]
    if not isinstance(bruto, dict):
        raise ValueError('esperava um objeto JSON com "cards" ou "lists"')
    chaves = [k for k in ('cards', 'lists', 'listas') if k in bruto]
    if not chaves:
        raise ValueError('não achei "cards" nem "lists" no JSON')
    out = [(c, '') for c in _nos(bruto.get('cards'), 'cards') if isinstance(c, dict)]
    for li in _nos(bruto.get('lists') if 'lists' in bruto else bruto.get('listas'), 'lists'):
        if isinstance(li, dict):
            nome = str(li.get('name') or li.get('nome') or '')
            out += [(c, nome) for c in _nos(li.get('cards'), f'lista {nome!r}') if isinstance(c, dict)]
    return out


def boards_dos_cards(bruto) -> set[str]:
    """Os ids de board que os cards trazem (o conector manda `board.id` em cada card); vazio quando não trazem."""
    ids = set()
    for c, _ in _brutos(bruto):
        b = c.get('board')
        bid = str((b.get('id') if isinstance(b, dict) else c.get('boardId')) or '')
        if bid:
            ids.add(bid.rsplit('/', 1)[-1])
    return ids


def _boards(home: str) -> dict[str, dict]:
    """Os boards da casa em `home`, por chave, com os ids; {} quando não há nenhum ou a configuração não se lê."""
    try:
        return {b['chave']: b for b in config.carregar(home)['boards']}
    except (OSError, ValueError):
        return {}


def board_da_chave(home: str, chave: str) -> str:
    """O id do board de `chave` no estudio.toml de `home`; '' quando o arquivo ou a chave não existem."""
    return str(_boards(home).get(str(chave).upper(), {}).get('id') or '')


def esperado_e_lidos(home: str, chave: str, lidos) -> str:
    """"esperava FAR (<id>) e li TRE (<id>)": o board da chave e os de `lidos` (ids), com a chave dos que se conhecem."""
    chave_de = {str(b.get('id') or ''): k for k, b in _boards(home).items()}
    nome = lambda i: f'{chave_de[i]} ({i})' if i in chave_de else i
    return f'esperava {nome(board_da_chave(home, chave))} e li {", ".join(nome(i) for i in sorted(lidos))}'


def board_trocado(home: str, chave: str, resposta) -> str:
    """Por que a resposta de `trelloReadBoard get` não serve para `chave`: é de outro board, ou não diz de qual. '' quando
    é do board dela, quando não há board no estudio.toml, ou quando a forma é outra (`atividade_do_board` a recusa).
    Quem diz o board é o `id`, o endereço e o campo `board`, e basta um deles ser de outro: a cópia gravada à mão pode
    trocar só um (entrada das 23:29 de 2026-12-21). O `board` que o conector devolve é o workspace, e esse não
    diz nada."""
    boards, certo = _boards(home), board_da_chave(home, chave)
    no, _ = _no_do_board(resposta)
    if not certo or no is None:
        return ''
    link = lambda u: (re.findall(r'/b/([^/?#]+)', str(u or '')) or [''])[0]
    id_do_link = {link(b.get('url')): str(b.get('id') or '') for b in boards.values()}
    dono = no.get('board')
    dono = str((dono.get('id') if isinstance(dono, dict) else dono) or '')
    lidos = {str(no.get('id') or '').rsplit('/', 1)[-1]}
    lidos |= {id_do_link.get(link(no.get(k)), link(no.get(k))) for k in ('url', 'webUrl')}
    if '::board/' in dono or dono in id_do_link.values():
        lidos.add(dono.rsplit('/', 1)[-1])
    lidos.discard('')
    if not lidos:
        return f'a resposta não diz de que board é (esperava {str(chave).upper()} ({certo}))'
    return f'a resposta é de outro board: {esperado_e_lidos(home, chave, lidos - {certo})}' if lidos - {certo} else ''


def _e_pergunta(lista: str, desc, antes: dict | None, pergunta: set[str], concluidas: set[str]) -> bool:
    """O card é uma pergunta para o CEO, e não trabalho do marco? Na lista de pergunta, sim. Respondida, ela vai
    para uma lista de `concluidas` e continua sendo pergunta: quem diz é a leitura anterior (`antes`, o card no último
    retrato) ou, para o card que nenhuma leitura viu, o formato da pergunta na descrição. Em qualquer outra lista o card
    é trabalho: a pergunta que virou trabalho conta no marco daí em diante."""
    if lista.lower() in pergunta:
        return True
    if not pergunta or lista.lower() not in concluidas:        # casa sem lista de pergunta: nenhum card é uma
        return False
    if antes:
        return bool(antes.get('pergunta')) or str(antes.get('lista') or '').lower() in pergunta
    return any(b['tipo'] in ('opcao', 'depois') for b in ler_pergunta(desc))


def cards_do_trello(bruto, chave: str, rastreador: dict | None = None, anterior: dict | None = None,
                    concluidas=PROGRESSO_PADRAO['feito']) -> dict:
    """Retrato de um board: {"chave", "ts", "cards": [...], "listas": {lista: n}, "sem_numero": n, "avisos": [...],
    "issues": [...]}. `issues` é o que vai ao motor (evento `jira`); as listas ignoradas
    ([rastreador].listas_ignoradas) ficam fora dele. Card arquivado e card sem número (sem URL) não entram: o segundo
    é contado em `sem_numero`. O título vem sem a chave do começo (`separar_chave`); a chave do título que não bate
    com o número vira um aviso em `avisos`. O card que é uma pergunta (`_e_pergunta`, com o retrato `anterior` do board
    e as listas `concluidas`) leva `pergunta: True` e fica fora da barra de progresso."""
    regras = dict(RASTREADOR_LISTAS, **(rastreador or {}))
    antes = {c['card']: c for c in (anterior or {}).get('cards') or [] if isinstance(c, dict) and c.get('card')}
    concluidas = {str(x).lower() for x in concluidas}
    ignoradas = {str(x).lower() for x in regras['listas_ignoradas']}
    bloqueio = {str(x).lower() for x in regras['listas_bloqueio']}
    pergunta = {str(x).lower() for x in regras['listas_pergunta']}
    chave = str(chave).upper()
    cards, issues, listas, sem_numero, vistos, avisos = [], [], {}, 0, set(), []
    for c, da_lista in _brutos(bruto):
        if c.get('closed') or c.get('arquivado'):
            continue
        n, lista = _numero(c), _lista(c, da_lista)
        if n is None:
            sem_numero += 1
            continue
        if n in vistos:
            continue
        vistos.add(n)
        etiquetas = _nomes(c.get('etiquetas') if 'etiquetas' in c else c.get('labels'))
        titulo, aviso = separar_chave(c.get('titulo') or c.get('name') or '', chave, n)
        if aviso:
            avisos.append(aviso)
        item = {'card': f'{chave}-{n}', 'numero': n, 'titulo': titulo, 'lista': lista, 'etiquetas': etiquetas,
                'url': str(c.get('url') or c.get('shortUrl') or '')}
        desc = c.get('desc') if 'desc' in c else c.get('descricao')
        if depende_de(desc):
            item['depende'] = depende_de(desc)
        if lista.lower() in pergunta and isinstance(desc, str):     # a pergunta inteira mora na descrição do card
            item['desc'] = desc[:DESC_MAX]
        if _e_pergunta(lista, desc, antes.get(item['card']), pergunta, concluidas):
            item['pergunta'] = True
        cards.append(item)
        listas[lista] = listas.get(lista, 0) + 1
        if lista.lower() in ignoradas:
            continue
        tipo = next((e.split(':', 1)[1].strip() for e in etiquetas if e.lower().startswith('tipo:')), None)
        issues.append({'card': item['card'], 'titulo': titulo, 'status': lista, 'tipo': tipo,
                       'bloqueio': ESPERA['bloqueio'] if lista.lower() in bloqueio else '',
                       'aguardando': ESPERA['aguardando'] if lista.lower() in pergunta else ''})
    cards.sort(key=lambda x: x['numero'])
    return {'chave': chave, 'ts': time.time(), 'cards': cards, 'listas': listas, 'sem_numero': sem_numero,
            'avisos': avisos, 'issues': issues}


DESC_MAX = 12000
CHAVE_CARD = re.compile(r'\b([A-Z]{2,5}-\d+)\b')
DEPENDE = re.compile(r'^[\s*_>-]*depende de\s*[:*]+\s*(.*)$', re.I | re.M)
# o começo de cada parte do formato da pergunta (references/trello.md, "Pergunta para ele"); negrito do Trello aceito
ROTULO = re.compile(r'^\s*\**\s*(Sobre|Op[çc][ãa]o\s+([A-Z])(?:\s*\([^)\n]{1,40}\))?|Recomenda[çc][ãa]o(?:\s+d[oa]\s+[^:\n]{1,30})?'
                    r'|Enquanto isso|Depois da resposta|Onde ver)\s*\**\s*:\s*\**\s*', re.I)
TIPO_ROTULO = {'so': 'sobre', 'op': 'opcao', 're': 'recomendacao', 'en': 'enquanto', 'de': 'depois', 'on': 'onde'}
# um arquivo citado num texto: entre crases (com espaço ou não) ou solto. Tem barra e termina em extensão; endereço da web não é um
CITADO = re.compile(r'`([^`\n]+)`|([^\s`"\'“”<>()\[\]]+)')
ARQUIVO_CITADO = re.compile(r'(?!\w+://).*[/\\][^/\\]*\.[A-Za-z][A-Za-z0-9]{1,4}$')


def depende_de(desc) -> list[str]:
    """As chaves da linha "Depende de:" da descrição de um card, na ordem em que aparecem; [] sem a linha."""
    if not isinstance(desc, str):
        return []
    out = []
    for m in DEPENDE.finditer(desc):
        for k in CHAVE_CARD.findall(m.group(1)):
            if k not in out:
                out.append(k)
    return out


def caminhos_no_texto(texto: str) -> list[str]:
    """Os arquivos citados no "Onde ver:" de uma pergunta, na ordem e sem repetir. Quem os entrega confere se abrem."""
    out = []
    for m in CITADO.finditer(str(texto or '').replace('\\_', '_')):      # o Trello escapa o sublinhado
        c = (m.group(1) or m.group(2)).strip().rstrip('.,;:!?')
        if ARQUIVO_CITADO.match(c) and c not in out:
            out.append(c)
    return out


def ler_pergunta(desc) -> list[dict]:
    """As partes da descrição de um card de pergunta, na ordem: [{"tipo", "rotulo", "letra", "texto"}]. `tipo` é sobre,
    opcao, recomendacao, enquanto, depois, onde (os arquivos que ele tem de ver) ou texto (o que não tem rótulo). Uma linha em branco fecha a parte, menos
    quando o que segue é lista ou recuo (continua a opção). "Opção B:" no meio de uma linha, depois de um ponto, abre
    parte nova. Descrição sem nenhum rótulo vira um bloco de texto só."""
    if not isinstance(desc, str) or not desc.strip():
        return []
    texto = re.sub(r'(?<=[.!?])[ \t]+(?=\**Op[çc][ãa]o\s+[A-Z]\b[^:\n]{0,40}:)', '\n', desc.replace('\r', ''))
    blocos, atual, fechado = [], None, False
    for linha in texto.split('\n'):
        if not linha.strip():
            fechado = atual is not None
            continue
        m = ROTULO.match(linha)
        if m:
            rotulo = re.sub(r'\s+', ' ', m.group(1)).strip()
            atual = {'tipo': TIPO_ROTULO.get(rotulo[:2].lower(), 'texto'), 'rotulo': rotulo,
                     'letra': (m.group(2) or '').upper(), 'texto': linha[m.end():].replace('**', '').strip()}
            blocos.append(atual)
        elif atual is not None and (not fechado or re.match(r'\s+|\d+[.)]\s|[-*]\s', linha)):
            atual['texto'] = (atual['texto'] + '\n' + linha.replace('**', '').rstrip()).strip('\n')
        else:
            atual = {'tipo': 'texto', 'rotulo': '', 'letra': '', 'texto': linha.replace('**', '').strip()}
            blocos.append(atual)
        fechado = False
    return blocos


def _nomes_dos_boards(home: str) -> dict:
    try:
        d = config.carregar(home)
    except (OSError, ValueError):
        return {}
    return {x['chave']: x['nome'] for x in d['jogos'] + d['boards']}


def anotadas(cards: dict) -> dict[str, tuple[str, float, str]]:
    """{card: (a lista, a hora, o título)} da última vez que alguém pôs cada card noutra lista no painel (`card --status`), com
    '' na lista do que foi arquivado: a `lista_dita` do motor, que nenhuma leitura troca. A que não se lê fica de fora."""
    out = {}
    for k, c in cards.items():
        try:
            lista, em = c['lista_dita']
            out[k] = (str(lista), float(em), str(c.get('titulo') or ''))
        except (KeyError, TypeError, ValueError):
            continue
    return out


RX_PAUSA = re.compile(r'\s*em pausa\b', re.I)


def diz_pausa(texto) -> bool:
    return bool(RX_PAUSA.match(str(texto or '')))


def em_pausa(c: dict, em_bloqueio: bool) -> bool:
    """O dono mandou o card esperar: a espera ou o próximo passo anotado começa por "em pausa", em qualquer lista. Ninguém o cobra nem o conta como parado. O bloqueio escrito à mão volta a cobrar; o genérico, que a leitura da
    lista põe, não. E a pausa acaba quando o card, depois dela, muda para uma lista em que se trabalha: o texto velho não o
    cala. `em_bloqueio`: o card está numa das `listas_bloqueio`."""
    if not (diz_pausa(c.get('aguardando')) or diz_pausa(c.get('proximo'))) or (c.get('bloqueio') or '') not in ('', c.get('bloqueio_rastreador') or ''):
        return False
    mudou = max((h.get('ts') or 0 for h in c.get('historico') or [] if h.get('para')), default=0)
    return em_bloqueio or c.get('etapa') == 'entrada' or (c.get('pausa_desde') or 0) >= mudou


def pausados(dados: str, org: dict) -> set[str]:
    """As chaves dos cards em pausa no cards.json, para um comando. Sem o arquivo, ou com ele ilegível, nenhuma."""
    bloqueio = {str(x).lower() for x in (org.get('rastreador') or {}).get('listas_bloqueio') or []}
    try:
        with open(os.path.join(dados, 'cards.json'), encoding='utf-8') as fh:
            return {k for k, c in json.load(fh).items() if em_pausa(c, str(c.get('status') or '').lower() in bloqueio)}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def anotadas_gravadas(dados: str) -> dict[str, tuple[str, float, str]]:
    """As `anotadas` do cards.json, que o painel grava 2 s depois da mudança: é o que um comando sabe delas. Sem o arquivo, ou
    com ele ilegível, {}: vale só a leitura do board."""
    try:
        with open(os.path.join(dados, 'cards.json'), encoding='utf-8') as fh:
            return anotadas(json.load(fh))
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _lido_ate(retrato: dict, sync: dict, chave: str) -> float:
    """Até que hora é certo que a leitura do retrato sabe do board: a atividade que ela gravou ou, sem ela, a hora em que
    chegou (`ts`). O que mudou entre uma e outra, ela pode saber ou não."""
    linha = sync.get(chave)
    lido = _instante(linha.get('atividade')) if isinstance(linha, dict) else None
    return lido.timestamp() if lido else retrato.get('ts') or 0


def _com_as_anotadas(retrato: dict | None, chave: str, anotadas: dict | None, sync: dict, board: dict | None, pergunta,
                     ver=()) -> dict | None:
    """O retrato com os cards que uma anotação mais nova que a leitura pôs numa lista que espera o CEO, ou tirou dela: as de `pergunta` e as de `ver` (as entregas), em minúsculas. Na dúvida ele aparece, e como pergunta: para entrar,
    basta a anotação ser mais nova que o que a leitura sabia (`_lido_ate`); para sair, ou passar de pergunta a entrega, tem de
    ser mais nova que a chegada dela e que a última conferência sem mudança, que a confirma: a rotina pula o board parado, e a
    anotação errada nunca seria desfeita. `board` traz as listas do trello.toml: o nome que não é uma delas não move o card. Os
    outros cards ficam como a leitura os deu."""
    if not (retrato and anotadas):
        return retrato
    peso = {**{nome: 1 for nome in ver}, **{nome: 2 for nome in pergunta}}
    cards = {str(c.get('card') or '').upper(): c for c in retrato.get('cards') or [] if isinstance(c, dict)}
    listas = dict(retrato.get('listas') or {})
    nomes, lido = {str(nome).lower(): nome for nome in listas}, _lido_ate(retrato, sync, chave)
    conferido = hora_da_conferencia(retrato.get('ts'), sync, chave) or 0
    do_board = {str(nome).lower() for nome in (board or {}).get('listas') or ()}
    for k, (lista, em, titulo) in anotadas.items():
        prefixo, _, n = k.rpartition('-')
        if prefixo != chave or not n.isdigit() or lista and do_board and lista.lower() not in do_board:
            continue
        c, titulo = cards.get(k), separar_chave(titulo, chave, int(n))[0]
        era, agora = peso.get(str((c or {}).get('lista') or '').lower(), 0), peso.get(lista.lower(), 0)
        if em <= (lido if agora > era else conferido):
            continue
        if era == agora:
            # voltou à lista com outro título depois da leitura: a pergunta é outra, e o texto que ela trouxe é o da velha
            if lista.lower() in pergunta and titulo and titulo != separar_chave(c.get('titulo'), chave, int(n))[0]:
                cards[k] = dict({campo: v for campo, v in c.items() if campo != 'desc'}, titulo=titulo)
            continue
        if c is not None and c.get('lista') in listas:
            listas[c['lista']] -= 1
        if not lista:                                                # arquivado
            del cards[k]
            continue
        lista = nomes.setdefault(lista.lower(), lista)               # com a caixa que o board usa
        listas[lista] = listas.get(lista, 0) + 1
        cards[k] = dict(c or {'numero': int(n), 'etiquetas': [], 'url': ''}, card=k, lista=lista,
                        titulo=titulo or (c or {}).get('titulo', ''))
    return dict(retrato, cards=list(cards.values()), listas={nome: q for nome, q in listas.items() if q > 0})


def saiu_da_lista(dados: str, card: str, desde: float, anotada: float = 0, rastreador: dict | None = None) -> bool:
    """O board confirma que a pergunta de `desde` saiu de "Perguntas para você"? A anotação não basta: ela pode estar errada, e
    a leitura seguinte trazer a pergunta de volta. Confirma a leitura que não traz o card na lista e sabe do que houve depois
    de `desde`, ou que chegou depois, se ela já sabia da última anotação do card (`anotada`): ele saiu antes da resposta."""
    pergunta = {str(x).lower() for x in dict(RASTREADOR_LISTAS, **(rastreador or {}))['listas_pergunta']}
    chave = str(card).upper().rpartition('-')[0]
    retrato = ler_retrato(dados, chave)
    if not retrato or any(str(c.get('card') or '').upper() == str(card).upper() and str(c.get('lista') or '').lower() in pergunta
                          for c in retrato.get('cards') or [] if isinstance(c, dict)):
        return False
    lido = _lido_ate(retrato, ler_sync(dados), chave)
    return lido > desde or (retrato.get('ts') or 0) > desde and anotada <= lido


def perguntas(home: str, dados: str, chaves, rastreador: dict | None = None, anotadas: dict | None = None) -> list[dict]:
    """Os cards em "Perguntas para você" ([rastreador].listas_pergunta) de todos os boards de `chaves`, pelo último
    retrato de cada um e pelo que se anotou depois dele (`anotadas`), com a pergunta lida da descrição (`ler_pergunta`) e o
    que a resposta destrava: os cards citados no "Sobre:" e os que trazem esta chave no "Depende de:". `tem_descricao` é
    falso quando a leitura do board não trouxe a descrição, ou ainda não a viu na lista: a tela mostra só o título e o link."""
    regras = dict(RASTREADOR_LISTAS, **(rastreador or {}))
    pergunta = {str(x).lower() for x in regras['listas_pergunta']}
    nomes, sync, boards = _nomes_dos_boards(home), ler_sync(dados), _boards(home)
    retratos = {k: r for k in (str(chave).upper() for chave in chaves or [])
                if (r := _com_as_anotadas(ler_retrato(dados, k), k, anotadas, sync, boards.get(k), pergunta))}
    todos = {str(c.get('card') or '').upper(): c for r in retratos.values() for c in r.get('cards') or [] if isinstance(c, dict)}

    def titulo(c):
        # o cartão já mostra a chave: o retrato gravado antes do EST-nn ainda a traz no começo do título
        k = str(c.get('card') or '')
        prefixo, _, n = k.rpartition('-')
        return separar_chave(c.get('titulo', ''), prefixo, int(n))[0] if prefixo and n.isdigit() else c.get('titulo', '')

    def ref(k, por):
        c = todos.get(k) or {}
        return {'card': k, 'titulo': titulo(c), 'lista': c.get('lista', ''), 'url': c.get('url', ''), 'por': por}
    out = []
    for chave, r in retratos.items():
        for c in r.get('cards') or []:
            if not isinstance(c, dict) or str(c.get('lista') or '').lower() not in pergunta:
                continue
            k = str(c.get('card') or '').upper()
            blocos = ler_pergunta(c.get('desc'))
            destrava, vistos = [], {k}
            for b in blocos:
                if b['tipo'] == 'sobre':
                    for d in CHAVE_CARD.findall(b['texto']):
                        if d not in vistos:
                            vistos.add(d)
                            destrava.append(ref(d, 'sobre'))
            for d, outro in todos.items():
                if k in (outro.get('depende') or []) and d not in vistos:
                    vistos.add(d)
                    destrava.append(ref(d, 'depende'))
            out.append({'card': k, 'board': chave, 'jogo': nomes.get(chave) or chave, 'titulo': titulo(c),
                        'url': c.get('url', ''), 'numero': c.get('numero'), 'blocos': blocos, 'destrava': destrava,
                        'tem_descricao': isinstance(c.get('desc'), str), 'sincronizado': r.get('ts'),
                        'conferido': hora_da_conferencia(r.get('ts'), sync, chave)})
    ordem = {str(k).upper(): i for i, k in enumerate(chaves or [])}
    out.sort(key=lambda p: (ordem.get(p['board'], 99), p.get('numero') or 0))
    return out

def _instante(valor):
    """O instante de uma data ISO 8601 do Trello ("2026-12-21T15:49:40.546Z"), ou None quando não é uma data."""
    if not isinstance(valor, str) or not valor.strip():
        return None
    try:
        dt = datetime.fromisoformat(valor.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    return dt if dt.tzinfo else None


def atividade_do_board(resposta, board_id: str = '') -> str | None:
    """A última atividade do board na resposta de `trelloReadBoard get`, ou None quando não dá para saber (e então
    o board se lê: falha fechada). Formas conferidas:
      - 2026-12-20: o board com `lastActivityAt`;
      - 2026-12-21: a forma de busca, {"cards": {"nodes": [{"iconType": "board", "due": ...}], "totalCount": 1}},
        sem `lastActivityAt` nem listas. O `due` do nó do board é a última atividade: no FAR, 15:49:40.546Z, igual
        ao `lastActivityAt` do card mais novo.
    Com `board_id`, o nó tem de ser desse board."""
    no, valor = _no_do_board(resposta)
    if no is None or (board_id and str(no.get('id') or '').rsplit('/', 1)[-1] not in ('', board_id.rsplit('/', 1)[-1])):
        return None
    return valor.strip() if _instante(valor) else None


def _no_do_board(resposta) -> tuple[dict | None, str | None]:
    """(o objeto do board, a atividade que ele traz) numa das formas de `atividade_do_board`; (None, None) nas outras."""
    if not isinstance(resposta, dict):
        return None, None
    candidatos = []
    if 'lastActivityAt' in resposta:
        candidatos.append((resposta, resposta.get('lastActivityAt')))
    nos = resposta.get('cards')
    nos = nos.get('nodes') if isinstance(nos, dict) else None
    if isinstance(nos, list):
        boards = [n for n in nos if isinstance(n, dict) and n.get('iconType') == 'board']
        if len(boards) == 1:
            n = boards[0]
            candidatos.append((n, n.get('lastActivityAt') if n.get('lastActivityAt') else n.get('due')))
    return candidatos[0] if len(candidatos) == 1 else (None, None)


def atividade_dos_cards(bruto) -> str | None:
    """O `lastActivityAt` mais novo entre os cards lidos (a resposta de `list_by_board`); None se nenhum traz."""
    try:
        valores = [c.get('lastActivityAt') for c, _ in _brutos(bruto)]
    except ValueError:
        return None
    validos = [v for v in valores if _instante(v)]
    return max(validos, key=_instante) if validos else None


def caminho_sync(dados: str) -> str:
    return os.path.join(dados, 'trello-sync.json')


def ler_sync(dados: str) -> dict:
    try:
        with open(caminho_sync(dados), encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def hora_da_conferencia(lido, sync: dict, chave: str):
    """Até quando se sabe que o retrato do board vale: a hora da leitura (`lido`, o `ts` do retrato) ou, se é mais nova, a
    da última conferência sem mudança (`conferido_em` de `ler_sync`). A conferência que falha não grava hora, então não
    renova esta. Board sem leitura: None. Quem mostra diz as duas quando diferem."""
    linha = sync.get(str(chave).upper())
    conferido = _instante(linha.get('conferido_em')) if isinstance(linha, dict) else None
    return max(lido, conferido.timestamp()) if lido and conferido else lido


def gravar_sync(dados: str, chave: str, **campos) -> dict:
    """Atualiza a linha de `chave` em dados/trello-sync.json ({"FAR": {"atividade", "lido_em", "cards"}}): quem a
    escreve é o CLI, ao sincronizar e ao conferir, nunca a rotina à mão."""
    os.makedirs(dados, mode=0o700, exist_ok=True)
    tudo = ler_sync(dados)
    linha = dict(tudo.get(chave.upper()) or {}, **campos)
    tudo[chave.upper()] = linha
    tmp = caminho_sync(dados) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(tudo, fh, ensure_ascii=False, indent=1)
    sistema.trocar(tmp, caminho_sync(dados))
    return linha


def conferir_board(dados: str, chave: str, resposta, board_id: str = '',
                   listas_pergunta=()) -> tuple[bool, str, str | None]:
    """(sem_mudanca, motivo, atividade). Só diz "sem mudança" quando a atividade de agora é uma data, o board tem
    retrato e a atividade gravada na última leitura é o mesmo instante. Todo o resto (campo ausente, forma nova,
    nada gravado, retrato faltando, atividade diferente) manda ler o board. A idade da leitura não pula nada.
    Pergunta (`listas_pergunta`) gravada sem a descrição também manda ler: sem ela o painel mostra só o título, e
    um board parado nunca mais seria lido (às 18:4x as três perguntas dos jogos estavam assim desde as 14:05)."""
    agora = atividade_do_board(resposta, board_id)
    if agora is None:
        return False, 'a resposta não traz a atividade do board', None
    if not os.path.exists(caminho_retrato(dados, chave)):
        return False, 'o board ainda não tem retrato', agora
    pergunta = {str(x).strip().lower() for x in listas_pergunta or []}
    if pergunta:
        try:
            with open(caminho_retrato(dados, chave), encoding='utf-8') as fh:
                gravados = json.load(fh).get('cards') or []
        except (OSError, ValueError, AttributeError):
            return False, 'o retrato do board não se lê', agora
        sem = [str(c.get('card')) for c in gravados if isinstance(c, dict)
               and str(c.get('lista') or '').strip().lower() in pergunta and not isinstance(c.get('desc'), str)]
        if sem:
            return False, f'a última leitura não trouxe a descrição da pergunta {", ".join(sem)}', agora
    antes = (ler_sync(dados).get(chave.upper()) or {}).get('atividade')
    if not _instante(antes):
        return False, 'a última leitura não gravou a atividade', agora
    if _instante(antes) != _instante(agora):
        return False, f'a atividade mudou ({antes} → {agora})', agora
    return True, f'atividade igual à da última leitura ({agora})', agora


def caminho_retrato(dados: str, chave: str) -> str:
    return os.path.join(dados, f'trello-{str(chave).upper()}.json')


def gravar_retrato(dados: str, retrato: dict) -> str:
    os.makedirs(dados, mode=0o700, exist_ok=True)
    caminho = caminho_retrato(dados, retrato['chave'])
    tmp = caminho + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({k: v for k, v in retrato.items() if k != 'issues'}, fh, ensure_ascii=False, indent=1)
    sistema.trocar(tmp, caminho)
    return caminho


def ler_retrato(dados: str, chave: str) -> dict | None:
    """O último retrato do board; None quando não existe ou não se lê. A hora (`ts`) que não é um número vira None."""
    try:
        with open(caminho_retrato(dados, chave), encoding='utf-8') as fh:
            retrato = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(retrato, dict):
        return None
    return retrato if isinstance(retrato.get('ts'), (int, float)) else dict(retrato, ts=None)


RX_CHAVES = r'[A-Z][A-Z0-9]*-\d+(?:(?:, | e )[A-Z][A-Z0-9]*-\d+)*(?![\w-])'
# depois da chave vem um sinal ou uma das palavras que a main já usa ("EST-nn parte 2", "EST-nn r2", "EST-nn com o EST-nn"); outra palavra
# faz dela uma citação ("EST-nn espera a arte", "EST-nn fica para depois")
RX_SEGUE = r'(?=\s*(?:[^\w\s]|(?:parte|com|conserto)\b|r\d|$))'
RX_DO_CARD = (re.compile(rf'^({RX_CHAVES}){RX_SEGUE}'),                                       # "EST-nn: a placa"
              re.compile(rf'\(({RX_CHAVES}){RX_SEGUE}[^()]*\)$'),                             # "Tema: a placa (EST-nn)"
              re.compile(rf'^Merge .*\(lote \w+\): ({RX_CHAVES})'),                            # "Merge branch '...' (lote 6): EST-nn, a placa"
              re.compile(r"^Merge (?:remote-tracking )?branch '(?:[\w.-]+/)*([a-z][a-z0-9]*-\d+)(?![\w])", re.I))      # "Merge branch 'est-nn-placa'"


def cards_do_commit(assunto: str) -> set[str]:
    """Os cards que um commit integra, pelo lugar da chave no assunto (`RX_DO_CARD`). A chave em qualquer outro lugar é só citada: quem
    pediu a peça, de quem ela depende, a branch que recebeu a main. O "(#45)" que o GitHub põe no fim não conta como fim."""
    assunto = re.sub(r'(?:\s*\(#\d+\))+$', '', assunto.strip())
    return {k.upper() for rx in RX_DO_CARD if (m := rx.search(assunto)) for k in re.findall(r'[A-Za-z][A-Za-z0-9]*-\d+', m.group(1))}


def no_board(dados: str, card: str) -> dict:
    """O card como o último retrato do board dele o traz. ValueError se o board não foi lido ou o card não existe nele."""
    card = str(card).upper()
    chave = card.rpartition('-')[0]
    retrato = ler_retrato(dados, chave)
    if not retrato or not retrato.get('cards'):
        raise ValueError(f'o board {chave} ainda não foi lido: rode a sincronia dele antes de registrar {card}')
    achado = next((c for c in retrato['cards'] if str(c.get('card') or '').upper() == card), None)
    if achado is None:
        lido = datetime.fromtimestamp(retrato.get('ts') or 0).strftime('%Y-%m-%d %H:%M')
        raise ValueError(f'{card} não existe no board {chave} (lido em {lido}): se ele acabou de nascer, sincronize o board antes')
    return achado


def _repo_do_card(home: str, cfg: dict, card: str) -> str:
    chave = card.rpartition('-')[0]
    return next((j['repo'] for j in cfg['jogos'] if j['chave'] == chave and j.get('repo')), None) \
        or casa.pasta_principal(os.path.dirname(os.path.abspath(home)))


def _git(repo: str, *args: str) -> str:
    try:
        return subprocess.run(['git', '-C', repo, *args], capture_output=True, text=True, errors='replace', timeout=20, stdin=subprocess.DEVNULL, encoding='utf-8').stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'não deu para ler o git de {repo}: {exc}') from exc


def _commits_do_card(repo: str, card: str) -> tuple[list[str], str]:
    """(os commits da main que são do card, do mais novo para o mais velho; tudo o que a cita, como o git escreve)."""
    log = _git(repo, 'log', 'main', '--format=%h%x00%s', '-E', '-i', f'--grep=(^|[^[:alnum:]-]){card}([^0-9]|$)')
    return [sha for sha, _, assunto in (x.partition('\0') for x in log.splitlines()) if card in cards_do_commit(assunto)], log


def entrou_na_main(home: str, card: str) -> float | None:
    """A hora em que o card entrou na main pela primeira vez: a do merge que trouxe o primeiro commit dele, e não a do commit na branch.
    None quando não dá para saber (sem git, fora da main): quem pergunta só avisa."""
    try:
        card = str(card).upper()
        repo = _repo_do_card(home, carregar(home), card)
        shas = _commits_do_card(repo, card)[0] if os.path.exists(os.path.join(repo, '.git')) else []
        if not shas:
            return None
        primeiro = _git(repo, 'rev-parse', shas[-1]).strip()
        com_ele = {primeiro, *_git(repo, 'rev-list', '--ancestry-path', f'{primeiro}..main').split()}
        passos = [x.split() for x in _git(repo, 'log', 'main', '--first-parent', '--format=%H %ct').splitlines()]
        return min((float(em) for sha, em in passos if sha in com_ele), default=None)
    except ValueError:
        return None


def na_main(home: str, dados: str, card: str) -> str:
    """O que mostra que o card entrou na main: um commit dele na main do repositório do board (o do jogo ou, no do
    estúdio, o da casa) ou, sem git, a lista de feito em que está. ValueError se ele não existe ou não entrou."""
    card, cfg = str(card).upper(), carregar(home)
    lista, repo = no_board(dados, card).get('lista'), _repo_do_card(home, cfg, card)
    if os.path.exists(os.path.join(repo, '.git')):
        shas, log = _commits_do_card(repo, card)
        if shas:
            return f'commit {shas[0]} na main'
        raise ValueError(f'{card} não está na main: ' + (f'o commit {log.split(chr(0))[0]} só cita o card, e é de outro' if log else 'nenhum commit é dele')
                         + f'. O commit de um card leva a chave no começo do assunto ("{card}: ..."), entre parênteses no fim ou na branch do merge')
    if str(lista or '').lower() in {str(x).lower() for x in cfg['progresso'].get('feito') or []}:
        return f'lista "{lista}" do board'
    raise ValueError(f'{card} não está na main: o repositório não tem git, e o card está em "{lista}"')


def cards_dos_retratos(dados: str, chaves, ignoradas=None) -> tuple[dict[str, str], set[str]]:
    """Os cards dos retratos gravados (um por board de `chaves`), em duas partes: {chave do card: título} dos que
    estão numa lista de trabalho, e as chaves dos que estão numa lista de `ignoradas`
    (`[rastreador].listas_ignoradas`: existem no board, mas ficam fora do quadro). É por aqui que o motor sabe que
    uma chave citada num texto é de um card que existe e que é trabalho."""
    fora_do_quadro = {str(x).strip().lower() for x in ignoradas or []}
    titulos, fora = {}, set()
    for chave in chaves or []:
        try:
            with open(caminho_retrato(dados, chave), encoding='utf-8') as fh:
                cards = json.load(fh).get('cards') or []
        except (OSError, ValueError, AttributeError):
            continue
        for c in cards:
            if not (isinstance(c, dict) and c.get('card')):
                continue
            k = str(c['card']).upper()
            if str(c.get('lista') or '').strip().lower() in fora_do_quadro:
                fora.add(k)
            else:
                titulos[k] = str(c.get('titulo') or '')
    return titulos, fora


def carregar(home: str) -> dict:
    """Os jogos do estudio.toml, com os estágios e a conta da barra da equipe padrão: {"estagios": [...], "progresso": {...},
    "jogos": [...]}. Sem estudio.toml não há jogos (uma casa que não é estúdio segue como antes). Config inválida diz o motivo
    (ValueError)."""
    d = config.carregar(home)
    return {'estagios': d.get('estagios') or [], 'progresso': dict(PROGRESSO_PADRAO, **d.get('progresso', {})), 'jogos': d['jogos']}


def listas_concluidas(home: str) -> list[str]:
    """As listas em que um card termina: as de `[progresso].feito` menos as de `para_ver` (à qual só trabalho chega). É
    para uma delas que vai a pergunta respondida. Configuração que não se lê vale o padrão: a leitura do board não para."""
    try:
        regras = carregar(home)['progresso']
    except (OSError, ValueError):
        regras = PROGRESSO_PADRAO
    ver = {str(x).lower() for x in regras.get('para_ver') or []}
    return [str(x) for x in regras.get('feito') or [] if str(x).lower() not in ver]


def progresso(retrato: dict | None, regras: dict, ignoradas=(), perguntas=()) -> dict:
    """Cards feitos ÷ cards do marco. Fora do marco: as listas ignoradas (recursos), as de `fora` (o que ainda não foi
    puxado para o marco), as de `perguntas` (uma decisão do CEO não é trabalho) e a pergunta já respondida, que está
    numa lista de feito com a marca `pergunta`. Sem card no marco, `pct` é None: a barra não finge um zero."""
    listas = dict((retrato or {}).get('listas') or {})
    fora = {str(x).lower() for x in list(regras.get('fora') or []) + list(ignoradas) + list(perguntas)}
    feito = {str(x).lower() for x in regras.get('feito') or []}
    for c in (retrato or {}).get('cards') or []:
        if c.get('pergunta') and listas.get(c.get('lista')):
            listas[c['lista']] -= 1
    total = sum(n for nome, n in listas.items() if nome.lower() not in fora)
    feitos = sum(n for nome, n in listas.items() if nome.lower() in feito and nome.lower() not in fora)
    return {'feitos': feitos, 'total': total, 'pct': round(100 * feitos / total) if total else None}


def _setor(etiquetas) -> str:
    """O setor dono do card: o que vem depois de "Setor:" numa etiqueta; '' quando o card não tem essa etiqueta."""
    return next((str(e).split(':', 1)[1].strip() for e in etiquetas or [] if str(e).lower().startswith('setor:')), '')


def visao(home: str, dados: str, rastreador: dict | None = None, funcionarios: dict | None = None,
          anotadas: dict | None = None) -> list[dict]:
    """Uma linha por jogo: o que o estudio.toml declara e o que o último retrato do board mostra, com as perguntas e as entregas
    para ver que as `anotadas` puseram ou tiraram depois dele. A barra e os cards por setor são só a conta da leitura: a barra é
    uma conta sobre os cards do Trello, e uma anotação que ele ainda não confirmou não a move."""
    cfg = carregar(home)
    regras = dict(RASTREADOR_LISTAS, **(rastreador or {}))
    pergunta = {str(x).lower() for x in regras['listas_pergunta']}
    ver = {str(x).lower() for x in cfg['progresso'].get('para_ver') or []}
    fora = pergunta | {str(x).lower() for x in list(cfg['progresso'].get('fora') or []) + list(regras['listas_ignoradas'])}
    out, sync, boards = [], ler_sync(dados), _boards(home)
    for j in cfg['jogos']:
        retrato = ler_retrato(dados, j['chave'])
        de_agora = _com_as_anotadas(retrato, j['chave'], anotadas, sync, boards.get(j['chave']), pergunta, ver) or {}
        listas = de_agora.get('listas') or {}
        produtor = j.get('produtor')
        # cards do marco por setor (a etiqueta "Setor:") e o que espera o CEO, pelo título: pergunta ou entrega para ver
        por_setor, espera = {}, []
        for c in de_agora.get('cards') or []:
            lista = str(c.get('lista') or '').lower()
            if lista in pergunta or lista in ver:
                espera.append({'card': c.get('card'), 'titulo': c.get('titulo', ''), 'tipo': 'pergunta' if lista in pergunta else 'ver'})
        for c in (retrato or {}).get('cards') or []:
            lista = str(c.get('lista') or '').lower()
            setor = _setor(c.get('etiquetas'))
            if setor and lista not in fora and not c.get('pergunta'):
                por_setor[setor] = por_setor.get(setor, 0) + 1
        etapa = cfg['estagios'].index(j['estagio']) + 1 if j.get('estagio') in cfg['estagios'] else None
        out.append({
            'chave': j['chave'], 'nome': j['nome'], 'estagio': j.get('estagio'), 'estagio_n': etapa,
            'estagios': len(cfg['estagios']), 'marco': j.get('marco', ''), 'marco_nota': j.get('marco_nota', ''),
            'produtor': produtor, 'produtor_nome': ((funcionarios or {}).get(produtor) or {}).get('nome', produtor),
            'repo': j.get('repo', ''), 'engine': j.get('engine', ''), 'board': j.get('board', ''),
            'progresso': progresso(retrato, cfg['progresso'], regras['listas_ignoradas'], regras['listas_pergunta']),
            'listas': listas, 'sincronizado': (retrato or {}).get('ts'),
            'conferido': hora_da_conferencia((retrato or {}).get('ts'), sync, j['chave']),
            'perguntas': sum(n for nome, n in listas.items() if nome.lower() in pergunta),
            'para_ver': sum(n for nome, n in listas.items() if nome.lower() in ver),
            'setores': [[nome, n] for nome, n in sorted(por_setor.items(), key=lambda kv: (-kv[1], kv[0]))],
            'espera': espera, 'cor': j.get('cor', ''), 'capa': j.get('capa', ''), 'capa_foco': j.get('capa_foco', ''),
            'capa_grande': j.get('capa_grande', ''),
        })
    return out


def times(linhas: list[dict], cards: list[dict], funcionarios: list[dict]) -> dict:
    """O time de cada jogo, por chave: o produtor e mais quem tem card aberto do jogo (o dono do card no motor, quem
    mais passou por ele e quem está nele agora). O estúdio é uma matriz: os setores atendem todos os jogos, então a
    mesma pessoa pode estar em mais de um time. Só conta card que o rastreador conhece (tem status): uma chave citada
    num texto vira card sem status no motor e não põe ninguém em time nenhum.

    Trabalho do estúdio (card EST ou INT, que não é de jogo nenhum) nunca entra em time de jogo (regra da casa,
    2026-12-21): quem está agora num card que não é de jogo fica fora de todos os times, menos o produtor, que é fixo
    do jogo. O freela entra só pelo card em que está agora: o número dele vale por uma subida do painel, e o dono
    gravado num card pode ser outro freela de antes."""
    out = {j['chave']: ([j['produtor']] if j.get('produtor') else []) for j in linhas}
    abertos = {str(c.get('card') or '').upper() for c in cards if c.get('status') and not c.get('encerrado')}
    freelas = {f.get('id') for f in funcionarios if f.get('freela')}
    # quem tem vários workers vivos está em vários cards (`cards`)
    cards_de = lambda f: [k for k in (f.get('cards') or [f.get('card')]) if k]
    no_estudio = {f.get('id') for f in funcionarios
                  if any(str(k).upper().split('-')[0] not in out for k in cards_de(f))}

    def por(card, fid):
        card = str(card or '').upper()
        chave = card.split('-')[0]
        if card in abertos and chave in out and fid and fid not in out[chave] and fid not in no_estudio:
            out[chave].append(fid)
    for c in cards:
        for fid in [c.get('func')] + list(c.get('quem') or []):
            if fid not in freelas and not str(fid or '').startswith('freela-'):
                por(c.get('card'), fid)
    for f in funcionarios:
        for k in cards_de(f):
            por(k, f.get('id'))
    return out


def ativos(linhas: list[dict], cards: list[dict], funcionarios: list[dict]) -> dict:
    """Quem está num card de cada jogo neste momento, por chave: {'trabalhando': [ids], 'aguardando': [ids]}. É a conta
    exata que acende a faixa do time: acesa só com alguém trabalhando no jogo.

    Trabalhando é ter um subagente ou uma sessão viva num card do jogo: estar alocado no time, ou ser o produtor dele,
    não conta, e card do estúdio (EST, INT) não conta para jogo nenhum, nem quando é do produtor. Quem parou à espera
    de uma resposta do dono está em 'aguardando'. Vale a mesma regra de `times`: só card que o rastreador conhece. O
    já encerrado conta: quem ainda está nele (a base de conhecimento, a limpeza) ainda trabalha no jogo. Quem tem
    vários workers vivos traz os outros em `outros`, cada um com o card dele."""
    out = {j['chave']: {'trabalhando': [], 'aguardando': []} for j in linhas}
    conhecidos = {str(c.get('card') or '').upper() for c in cards if c.get('status')}
    for f in funcionarios:
        for card, estado in [(f.get('card'), f.get('estado'))] + [(x.get('card'), x.get('estado') or 'trabalhando')
                                                                  for x in f.get('outros') or []]:
            card = str(card or '').upper()
            lista = out.get(card.split('-')[0], {}).get(estado)
            if lista is not None and card in conhecidos and f['id'] not in lista:
                lista.append(f['id'])
    for a in out.values():                       # a pessoa conta uma vez: quem trabalha num card não aparece esperando em outro
        a['aguardando'] = [x for x in a['aguardando'] if x not in a['trabalhando']]
    return out


# o que se faz com cada trava: (rodando, na fila); a que não está aqui é dita pelo nome dela
O_QUE_RODA = {'captura': ('Testes do jogo rodando', 'Esperando a vez para testar o jogo'),
              'suite': ('Suíte de testes rodando', 'Esperando a vez para rodar a suíte de testes')}


def testes(linhas: list[dict], cards: list[dict], funcionarios: list[dict], lidos: list[dict]) -> dict:
    """Os testes que rodam ou esperam a vez na máquina por um card de cada jogo (`rodando.ler`), por chave, com quem responde
    pelo card e a frase do que se faz: também acendem a faixa. Não entram na conta de `ativos`: quem encerrou o turno
    não está trabalhando, e quem segue com um subagente vivo já foi contado. Responde pelo card o dono dele no motor; sem dono,
    quem trabalhou nele por último."""
    out = {j['chave']: [] for j in linhas}
    pessoas = {f['id']: f for f in funcionarios if not f.get('freela')}
    donos = {str(c.get('card') or '').upper(): c.get('func') for c in cards}
    vivos = {str(k or '').upper() for f in funcionarios if f.get('estado') == 'trabalhando'
             for k in [f.get('card')] + [x.get('card') for x in f.get('outros') or []]}
    for x in lidos:
        card = x['card']
        if card.split('-')[0] not in out:
            continue
        func = donos.get(card)
        if func not in pessoas:
            ultimos = [f for f in pessoas.values() if f.get('ultimo_card') == card]
            func = max(ultimos, key=lambda f: f.get('concluiu_em') or 0)['id'] if ultimos else None
        roda, espera = O_QUE_RODA.get(x['recurso'], (f'Programa rodando ({x["recurso"]})', f'Esperando a vez ({x["recurso"]})'))
        texto = espera if x['estado'] == 'fila' else roda + ('' if card in vivos else ' sozinhos' if x['recurso'] == 'captura' else ' sozinha' if x['recurso'] == 'suite' else ' sozinho')
        out[card.split('-')[0]].append({'card': card, 'func': func, 'estado': x['estado'], 'texto': texto, 'desde': x.get('desde')})
    return out


def barra(pct, largura: int = 20) -> str:
    if pct is None:
        return '·' * largura
    cheio = max(0, min(largura, round(largura * pct / 100)))
    return '█' * cheio + '░' * (largura - cheio)


def texto(linhas: list[dict], agora: float | None = None) -> str:
    """A visão macro em texto, para o terminal e para a skill."""
    agora = agora or time.time()
    if not linhas:
        return 'Nenhum jogo em estudio.toml.'
    out = []
    for j in linhas:
        p = j['progresso']
        est = f'{j["estagio"]} ({j["estagio_n"]}/{j["estagios"]})' if j.get('estagio_n') else (j.get('estagio') or '?')
        out.append(f'{j["chave"]} · {j["nome"]} · {est} · marco: {j["marco"] or "a definir"} · produtor: {j["produtor_nome"] or "?"}')
        if j['sincronizado']:
            lido, conferido = (f'há {m} min' if m < 120 else f'há {m // 60}h' for m in
                               (int((agora - t) // 60) for t in (j['sincronizado'], j.get('conferido') or j['sincronizado'])))
            quando = f'lido {lido}' if conferido == lido else f'conferido {conferido}, lido {lido}'
            pct = f'{p["pct"]}%' if p['pct'] is not None else 'sem card no marco'
            out.append(f'  {barra(p["pct"])} {pct} ({p["feitos"]} de {p["total"]} cards) · board {quando}')
            ordem = ', '.join(f'{nome} {n}' for nome, n in j['listas'].items() if n)
            if ordem:
                out.append(f'  listas: {ordem}')
            if j['perguntas'] or j['para_ver']:
                out.append(f'  esperam você: {j["perguntas"]} pergunta(s), {j["para_ver"]} entrega(s) na main para ver')
        else:
            out.append(f'  {barra(None)} board ainda não lido: rode a sincronização ({j["board"] or "sem board"})')
        if j.get('marco_nota'):
            out.append(f'  nota: {j["marco_nota"]}')
    return '\n'.join(out)


# ---------------------------------------------------------------- os portões dos estágios (estagios.md)
# O portão de um estágio é o que o jogo tem de mostrar para sair dele e entrar no seguinte, em duas listas: o que tem
# de existir e o que tem de funcionar. O texto é o de estagios.md (seção "## Os portões"); a rotina metas responde
# cada item com a fonte. Este código só lê os itens: quem não mediu responde "não avaliado", que nunca é "passou".
RX_PORTAO = re.compile(r'^###\s+(\d+)\s*·\s*(.+?)\s*$')
RX_LISTA_DO_PORTAO = re.compile(r'^-\s+\*\*Tem de (existir|funcionar):\*\*\s*$')
RX_ITEM_DO_PORTAO = re.compile(r'^ {2,3}-\s+(\S.*)$')
RX_CONTINUA = re.compile(r'^ {4,}(\S.*)$')
NAO_AVALIADO = 'não avaliado'


def portoes(texto: str) -> list[dict]:
    """Os portões de estagios.md, na ordem em que aparecem: [{'n', 'de', 'para', 'existir': [...],
    'funcionar': [...], 'texto'}]. `para` é None no estágio sem saída (o último), e `texto` é o que vem escrito sob
    um portão sem listas. Só a seção "## Os portões" é lida; um item que continua na linha seguinte é juntado."""
    out, dentro, atual, lista = [], False, None, None
    for linha in str(texto).splitlines():
        if linha.startswith('## '):
            dentro = linha[3:].strip().lower() == 'os portões'
            atual = lista = None
            continue
        if not dentro:
            continue
        m = RX_PORTAO.match(linha)
        if m:
            de, _, para = m.group(2).partition('→')
            atual = {'n': int(m.group(1)), 'de': de.strip(), 'para': para.strip() or None,
                     'existir': [], 'funcionar': [], 'texto': ''}
            out.append(atual)
            lista = None
            continue
        if atual is None:
            continue
        m = RX_LISTA_DO_PORTAO.match(linha)
        if m:
            lista = m.group(1)
            continue
        m = RX_ITEM_DO_PORTAO.match(linha)
        if m and lista:
            atual[lista].append(m.group(1).strip())
            continue
        m = RX_CONTINUA.match(linha)
        if m and lista and atual[lista]:
            atual[lista][-1] += ' ' + m.group(1).strip()
            continue
        if linha.strip() and not linha.startswith((' ', '-')):
            lista = None
            atual['texto'] = (atual['texto'] + ' ' + linha.strip()).strip()
    for p in out:
        for k in ('existir', 'funcionar'):
            p[k] = [i.rstrip(';.').rstrip() for i in p[k]]
    return out


def problemas_dos_portoes(lista: list[dict], estagios: list[str]) -> list[str]:
    """O que falta para os portões cobrirem os estágios da equipe padrão: um portão por estágio, na ordem, cada um
    levando ao seguinte, e os dois tipos de item em todos menos o último (que não tem saída). Lista vazia: completo."""
    out = []
    nomes = [p['de'] for p in lista]
    if nomes != list(estagios):
        out.append(f'os portões não seguem os estágios: {nomes} em vez de {list(estagios)}')
    for i, p in enumerate(lista):
        if p['n'] != i + 1:
            out.append(f'o portão "{p["de"]}" tem o número {p["n"]}, e não {i + 1}')
        ultimo = i == len(lista) - 1
        seguinte = None if ultimo else lista[i + 1]['de']
        if p['para'] != seguinte:
            out.append(f'o portão {p["n"]} ("{p["de"]}") leva a "{p["para"]}", e não a "{seguinte}"')
        if ultimo:
            if p['existir'] or p['funcionar']:
                out.append(f'o portão {p["n"]} ("{p["de"]}") é o último e não tem saída: não leva listas')
            continue
        for k in ('existir', 'funcionar'):
            if not p[k]:
                out.append(f'o portão {p["n"]} ("{p["de"]} → {p["para"]}") está sem a lista "tem de {k}"')
    return out


def carregar_portoes(home: str, estagios: list[str]) -> list[dict]:
    """Os portões de <home>/estagios.md, conferidos contra os estágios. Sem o arquivo, ou com um portão faltando, é
    ValueError com o motivo: a rotina metas não lê uma lista pela metade."""
    caminho = os.path.join(home, 'estagios.md')
    if not os.path.exists(caminho):
        raise ValueError(f'{caminho} não existe')
    with open(caminho, encoding='utf-8') as fh:
        lista = portoes(fh.read())
    falta = problemas_dos_portoes(lista, estagios)
    if falta:
        raise ValueError('; '.join(falta))
    return lista


def portao_seguinte(estagio: str, lista: list[dict]) -> dict | None:
    """O portão que o jogo tem pela frente (o do estágio em que está), com cada item "não avaliado"."""
    p = next((x for x in lista if x['de'] == estagio), None)
    if p is None:
        return None
    itens = [{'lista': k, 'item': i, 'resposta': NAO_AVALIADO} for k in ('existir', 'funcionar') for i in p[k]]
    return dict(p, itens=itens)


def texto_dos_portoes(linhas: list[dict], dono: str) -> str:
    """O próximo portão de cada jogo em texto: a lista que a rotina metas responde, item por item."""
    out = []
    for j in linhas:
        est = f'{j["estagio"]} ({j["estagio_n"]}/{j["estagios"]})' if j.get('estagio_n') else (j.get('estagio') or '?')
        p = j.get('portao')
        if not p:
            out.append(f'{j["chave"]} · {j["nome"]} · {est} · sem portão para este estágio em estagios.md')
            continue
        if not p['para']:
            out.append(f'{j["chave"]} · {j["nome"]} · {est} · {p["texto"] or "sem saída"}')
            continue
        out.append(f'{j["chave"]} · {j["nome"]} · {est} · próximo portão: {p["n"]} · {p["de"]} → {p["para"]}')
        for k in ('existir', 'funcionar'):
            out.append(f'  tem de {k}:')
            out += [f'    [{i["resposta"]}] {i["item"]}' for i in p['itens'] if i['lista'] == k]
    if out:
        out.append(f'("{NAO_AVALIADO}" até alguém medir; nunca conta como passou. O portão passa com todos os itens '
                   f'em "passou". Mudar de estágio é do {dono}.)')
    return '\n'.join(out)

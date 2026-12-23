"""`bin/estudio instagram`: a ponte com o Instagram de um jogo, só pela API oficial da Meta (login unificado).

    instagram --preparar [JOGO]      cria o arquivo da chave, vazio, para o dono colar
    instagram --conferir [JOGO]      diz de quem é a chave, o que falta e o que sobra nela; não publica nada
    instagram --lote PASTA           confere um lote de vídeos contra os limites da API, sem falar com a Meta
    instagram --publicar PASTA [--peca ID]   só o dono, no terminal dele: mostra a peça, pede o código e publica na hora
    instagram --numeros [JOGO]       lê os números das peças que saíram por aqui, e tira a dúvida das que ficaram sem resposta

O @ de cada jogo é o campo `instagram` do [[jogo]], no estudio.toml. Com um jogo só com @, o JOGO é dispensado.

Saída: 0 certo, 1 ficou em dúvida ou não foi avaliado, 2 erro, 3 sem chave.

**A chave** é do dono, num arquivo só dele e fora do git. Ela vai no cabeçalho ou no corpo do pedido, para graph.facebook.com:
nunca num endereço, numa mensagem de erro ou num arquivo. Do erro da Meta sai só o número, porque o texto pode citar a chave.

**A lista fechada:** só se chama o que está em `ENDERECOS`. A Meta obriga a chave a alcançar as mensagens da conta, e aqui não
há caminho que as leia ou mande. Endereço novo entra na lista e no teste que a confere. Só a biblioteca padrão.

**Publicar** é um gesto só do dono: o "sim" dele vale para a peça que ele viu, dentro daquele comando, e não fica guardado em lugar
nenhum. O `pedir` recusa toda chamada que escreve sem esse "sim", e o gancho `publicar` recusa o comando vindo de uma sessão.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

import casa
import chave_do_dono
import config
import instagram_lote as lote
from chave_do_dono import Falha, SemChave, SemDesvio

PAINEL = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
DADOS = lote.DADOS
API, VERSAO = 'https://graph.facebook.com', 'v27.0'
ENVIO = 'https://rupload.facebook.com'                          # só o arquivo do vídeo vai para cá
GUIA = 'skills/estudio/references/chave-do-instagram.md'

# nome -> (método, caminho). O /debug_token, que diria o prazo, fica de fora: a Meta só responde à chave do próprio aplicativo ou à
# de usuário de um desenvolvedor dele (à nossa deu 400, erro 100), e a do aplicativo o estúdio não pede.
ENDERECOS = {
    'conta': ('GET', 'me/assigned_instagram_accounts'),
    'permissoes': ('GET', 'me/permissions'),
    'cota': ('GET', '{id}/content_publishing_limit'),
    'criar': ('POST', '{id}/media'),
    'enviar': ('POST', 'ig-api-upload/{id}'),
    'estado': ('GET', '{id}'),
    'publicar': ('POST', '{id}/media_publish'),
    'nossas': ('GET', '{id}/media'),
    'numeros': ('GET', '{id}/insights'),
    'link': ('GET', '{id}'),
}
CONSULTA = {'conta': 'fields=id,username', 'cota': 'fields=config,quota_usage', 'estado': 'fields=status_code',
            'link': 'fields=permalink', 'nossas': 'fields=id,caption,timestamp'}      # fixa: quem chama não escolhe
ESCREVE = {'criar': {'media_type', 'upload_type', 'caption', 'thumb_offset', 'is_ai_generated'}, 'enviar': set(), 'publicar': {'creation_id'}}
METRICAS = {'story': 'views,reach,replies,shares,total_interactions',
            None: 'views,reach,likes,comments,saved,shares,total_interactions'}
ESPERA, VEZES = 60, 5                                            # a Meta pede uma consulta por minuto, por até 5 minutos

PRECISA = {'instagram_basic': 'ler a conta', 'instagram_content_publish': 'publicar', 'instagram_manage_insights': 'ler os números'}
# a Meta põe sozinha ou na configuração padrão; o estúdio não usa
ACEITA = {'instagram_manage_messages', 'instagram_manage_comments', 'public_profile'}
RX_CONTA = re.compile(r'[a-z0-9._]{1,30}')
# a chave secreta do app (32 letras) e a do login antigo (começa por IG) não passam
RX_VALOR = {'token': re.compile(r'(?!IG)[0-9A-Za-z_-]{50,8000}')}
MODELO = '''# A chave do Instagram @{conta}. Só o dono mexe aqui. Nunca mande este arquivo a ninguém.
# Cole depois do sinal de igual, na mesma linha, e salve. O passo a passo: {guia}
token =
'''


class Sim:
    """O "sim" do dono para uma peça, com o conteúdo exato que ele viu. Só o `publicar` o cria, e ele acaba com o comando."""

    def __init__(self, p: lote.Peca):
        self.peca, self._selo = p, p.selo

    def vale(self) -> bool:
        return not self.peca.erros and self.peca.selo == self._selo


class Chave:
    """O token. Impresso ou num erro, o objeto não o mostra."""

    def __init__(self, token: str):
        self._token = token

    def __repr__(self) -> str:
        return 'Chave(***)'


def caminho_da_chave(jogo: str) -> str:
    pasta = os.environ.get('ESTUDIO_INSTAGRAM_PASTA') or '~/.config/estudio'
    return os.path.join(os.path.abspath(os.path.expanduser(pasta)), f'instagram-{jogo.lower()}.txt')


def escolher(chave: str | None) -> tuple[str, str]:
    """A sigla do jogo e o @ dele."""
    com = {j['chave']: j['instagram'].strip().lstrip('@').lower() for j in config.da_casa(HOME)['jogo'] if j.get('instagram')}
    if not com:
        raise Falha('nenhum jogo tem @: ponha  instagram = "<conta>"  no [[jogo]] dele, em estudio/estudio.toml')
    if chave is None and len(com) > 1:
        raise Falha(f'diga de qual jogo: {", ".join(com)}')
    k = (chave or next(iter(com))).upper()
    if k not in com:
        raise Falha(f'{k} não tem @ no estudio.toml (têm: {", ".join(com)})')
    if not RX_CONTA.fullmatch(com[k]):
        raise Falha(f'o @ de {k} no estudio.toml não é um nome de conta')
    return k, com[k]


def _base() -> str:
    """O endereço da API. Os testes o trocam, e só por um desta máquina: a chave não vai a outro lugar."""
    outro = os.environ.get('ESTUDIO_INSTAGRAM_API') or ''
    return outro if re.fullmatch(r'http://127\.0\.0\.1:\d+', outro) else API


def _motivo(http: int, bruto: bytes) -> str:
    """O que a Meta recusou, pelo número do erro; o texto dela fica de fora."""
    try:
        codigo = int(json.loads(bruto)['error']['code'])
    except (ValueError, KeyError, TypeError):
        codigo = 0
    if codigo in (102, 190):
        return f'a Meta recusou a chave ({codigo}): venceu, foi revogada ou foi colada pela metade'
    if codigo in (4, 17, 32, 613):
        return f'a Meta pediu para esperar: chamadas demais ({codigo})'
    if codigo in (3, 10) or 200 <= codigo <= 299:
        return f'a chave não tem permissão para isto ({codigo})'
    return f'a Meta respondeu {http}' + (f', erro {codigo}' if codigo else '')


def pedir(chave: Chave, nome: str, alvo: str = '', sim: Sim | None = None, story: bool = False, **campos) -> dict:
    """A resposta de um dos `ENDERECOS`. A falha vira `Falha`, sem o corpo nem o cabeçalho."""
    if nome not in ENDERECOS:
        raise Falha('endereço fora da lista do estúdio')
    metodo, caminho = ENDERECOS[nome]
    if '{id}' in caminho and not re.fullmatch(r'\d{1,40}', alvo):
        raise Falha('a Meta respondeu numa forma que não conheço')
    if nome in ESCREVE and not (isinstance(sim, Sim) and sim.vale()):
        raise Falha('recusado: o dono não confirmou esta peça')
    if set(campos) - ESCREVE.get(nome, set()):
        raise Falha('campo fora da lista do estúdio')
    url, corpo, cab = f'{_base()}/{VERSAO}/{caminho}'.replace('{id}', alvo), None, {'Authorization': f'Bearer {chave._token}'}
    if nome in CONSULTA:
        url += '?' + CONSULTA[nome]
    if nome == 'numeros':
        url += '?metric=' + METRICAS['story' if story else None]
    if nome in ESCREVE:
        corpo = urllib.parse.urlencode(campos).encode()
    if nome == 'enviar':
        base = ENVIO if _base() == API else _base()
        url, corpo = f'{base}/ig-api-upload/{VERSAO}/{alvo}', sim.peca.bytes
        cab = {'Authorization': f'OAuth {chave._token}', 'offset': '0', 'file_size': str(len(corpo)),
               'Content-Type': 'application/octet-stream'}
    motivo = ''
    try:
        req = urllib.request.Request(url, data=corpo, method=metodo, headers=cab)
        with urllib.request.build_opener(SemDesvio).open(req, timeout=900 if nome == 'enviar' else 30) as r:
            dado = json.loads(r.read())
        if isinstance(dado, dict):
            return dado
        motivo = 'a Meta respondeu numa forma que não conheço'
    except urllib.error.HTTPError as exc:
        with exc:
            motivo = _motivo(exc.code, exc.read())
    except Exception as exc:  # noqa: BLE001 — a mensagem pode citar o cabeçalho ou o corpo
        motivo = f'a Meta não respondeu direito ({exc.__class__.__name__})'
    raise Falha(motivo) from None


def _lista(dado: dict) -> list[dict]:
    itens = dado.get('data')
    if not isinstance(itens, list) or not all(isinstance(x, dict) for x in itens):
        raise Falha('a Meta respondeu numa forma que não conheço')
    return itens


def _da_conta(chave: Chave, jogo: str, conta: str) -> str:
    """O número da conta. Chave de outra, ou de mais de uma, é recusada."""
    achadas = _lista(pedir(chave, 'conta'))
    contas = [str(x.get('username') or '').lower() for x in achadas]
    if contas != [conta]:
        veio = ', '.join('@' + c for c in contas if RX_CONTA.fullmatch(c)) or 'nenhuma conta'
        raise Falha(f'recusada: a chave é de {veio}, e a de {jogo} tem de ser só de @{conta}. Gere outra escolhendo só essa conta')
    return str(achadas[0].get('id') or '')


def conferir(chave: Chave, jogo: str, conta: str) -> int:
    """A conta decide. O que a Meta não disser sai como não avaliado."""
    _da_conta(chave, jogo, conta)
    print(f'conta: @{conta} ({jogo})')
    print('prazo: não avaliado, porque a Meta não o diz a esta chave; ele está na prévia da configuração, no painel da Meta')
    try:
        tem = {str(x.get('permission')) for x in _lista(pedir(chave, 'permissoes')) if x.get('status') == 'granted'}
    except Falha as exc:
        print(f'permissões: não avaliado ({exc})')
        return 1
    falta = [f'{p} ({para})' for p, para in PRECISA.items() if p not in tem]
    sobra = sorted(p for p in tem - set(PRECISA) - ACEITA if re.fullmatch(r'[a-z_]{1,60}', p))
    if falta:
        print(f'falta permissão: {", ".join(falta)}')
    else:
        print(f'permissões: {", ".join(PRECISA)}')
    if 'instagram_manage_messages' in tem:
        print('mensagens: a chave as alcança, porque a Meta obriga; o estúdio não tem código que as leia ou mande')
    if sobra:
        print(f'sobra: {", ".join(sobra)}. O estúdio não usa' + ('' if falta else ', e a chave serve assim'))
    if falta:
        print('acerte tudo na configuração, no painel da Meta, e gere outra chave uma vez só')
    return 2 if falta else 0


# ------------------------------------------------------------------ publicar
def _esperar(chave: Chave, caixa: str) -> None:
    for vez in range(VEZES + 1):
        estado = pedir(chave, 'estado', caixa).get('status_code')
        if estado == 'FINISHED':
            return
        if estado in ('ERROR', 'EXPIRED'):
            raise Falha('a Meta recusou o vídeo ao processar')
        if vez < VEZES:
            print(f'a Meta está processando o vídeo; olho de novo em {ESPERA} s')
            time.sleep(ESPERA)
    raise Falha('a Meta não terminou de processar o vídeo. Nada saiu: rode de novo mais tarde')


def _montar(chave: Chave, conta: str, sim: Sim) -> str:
    """Entrega o vídeo à Meta sem publicar: o que se cria aqui some sozinho em 24 horas."""
    p = sim.peca
    campos = {'media_type': 'STORIES' if p.tipo == 'story' else 'REELS', 'upload_type': 'resumable'}
    if p.legenda:
        campos['caption'] = p.legenda
    if p.ia:
        campos['is_ai_generated'] = 'true'
    if p.tipo == 'reel':
        campos['thumb_offset'] = str(round(p.capa * 1000))
    caixa = str(pedir(chave, 'criar', conta, sim, **campos).get('id') or '')
    print('enviando o vídeo')
    pedir(chave, 'enviar', caixa, sim)
    _esperar(chave, caixa)
    return caixa


def _qual_saiu(chave: Chave, conta: str, r: dict) -> str | None:
    """O número do post que saiu sem a Meta responder: o único da conta com aquela legenda, daquela hora em diante."""
    def igual(x):                                                # a Meta às vezes tira o @ da legenda que devolve
        return str(x or '').replace('@', '').strip()
    try:
        achou = [x['id'] for x in _lista(pedir(chave, 'nossas', conta)) if r.get('legenda') and igual(x.get('caption')) == igual(r['legenda'])
                 and datetime.strptime(x['timestamp'], '%Y-%m-%dT%H:%M:%S%z').timestamp() > r['em'] - 120]
    except (Falha, KeyError, ValueError, TypeError):
        return None
    return str(achou[0]) if len(achou) == 1 else None


def _tirar_a_duvida(chave: Chave, conta: str, conteudo: str, r: dict) -> str:
    """Pergunta à Meta o que houve com uma ordem sem resposta. Na dúvida, fica na dúvida: nunca manda de novo."""
    try:
        estado = pedir(chave, 'estado', str(r.get('caixa') or '')).get('status_code')
    except Falha:
        estado = None
    if estado == 'PUBLISHED':
        lote.mudar(conteudo, 'saiu', DADOS, post=_qual_saiu(chave, conta, r))
        return 'saiu'
    if estado in ('EXPIRED', 'ERROR'):
        lote.mudar(conteudo, 'nao_saiu', DADOS)
        return 'nao_saiu'
    return 'publicando'


def _tirar_as_duvidas(chave: Chave, numero: str, jogo: str) -> int:
    """Pergunta à Meta pelas ordens que ficaram sem resposta. Devolve quantas continuam em dúvida."""
    ficam = 0
    for k, r in lote.registro(DADOS).items():
        if r['estado'] == 'publicando' and r['jogo'] == jogo:
            como = _tirar_a_duvida(chave, numero, k, r)
            ficam += como == 'publicando'
            print(f'{r["lote"]}/{r["id"]}: ' + {'saiu': 'a Meta confirmou que saiu', 'nao_saiu': 'a Meta confirmou que não saiu',
                                               'publicando': 'continua em dúvida; olhe a conta'}[como])
    return ficam


def _link(chave: Chave, post: str | None) -> str:
    try:
        link = str(pedir(chave, 'link', post or '').get('permalink') or '')
    except Falha:
        link = ''
    return link if re.fullmatch(r'https://www\.instagram\.com/[\w./-]+', link) else 'a Meta não disse; veja na conta'


def _ordem(chave: Chave, conta: str, sim: Sim) -> str:
    p = sim.peca
    caixa = _montar(chave, conta, sim)
    lote.anotar(p, 'publicando', DADOS, caixa=caixa)             # no disco antes da ordem: quem cair aqui não manda outra
    try:
        post = pedir(chave, 'publicar', conta, sim, creation_id=caixa).get('id')
    except Falha:
        return _tirar_a_duvida(chave, conta, p.conteudo, lote.registro(DADOS)[p.conteudo])
    lote.mudar(p.conteudo, 'saiu', DADOS, post=str(post) if post else None)
    return 'saiu'


def _escolher_peca(pecas: list[lote.Peca], qual: str | None) -> lote.Peca:
    achou = [p for p in pecas if p.id == qual] if qual else pecas
    if len(achou) != 1:
        print('\n'.join(x for p in pecas for x in lote.mostrar(p, DADOS)))
        raise Falha(f'não achei a peça {qual}' if qual else 'diga qual: --peca <id>')
    return achou[0]


def publicar(pasta: str, qual: str | None, *, entrada=None, env=None) -> int:
    """O gesto do dono: ver a peça, digitar o código e publicar. Sai aquela peça, agora, e mais nada."""
    import liberacao
    entrada, env = entrada or sys.stdin, os.environ if env is None else env
    if liberacao.por_que_nao_e_ele(entrada, sys.stdout, env):
        print(f'{liberacao.aviso(HOME)}: só ele publica, digitando no Terminal do macOS. Nada saiu.', file=sys.stderr)
        return 3
    p = _escolher_peca(lote.carregar(pasta, HOME), qual)
    with lote.sozinho(DADOS), tempfile.TemporaryDirectory(prefix='previa-') as previa:
        chave = Chave(chave_do_dono.ler(caminho_da_chave(p.jogo), RX_VALOR)['token'])
        numero = _da_conta(chave, p.jogo, p.conta)
        _tirar_as_duvidas(chave, numero, p.jogo)
        print('\n'.join(lote.mostrar(p, DADOS, inteira=True)))
        if lote.situacao(p, DADOS) != 'pronta':
            raise Falha(f'{p.id}: {lote.situacao(p, DADOS)}. Nada saiu')
        cota = (_lista(pedir(chave, 'cota', numero)) or [{}])[0]
        if cota.get('quota_usage', 0) >= (cota.get('config') or {}).get('quota_total', lote.POR_DIA):
            raise Falha('a conta chegou ao limite de posts da Meta em 24 horas. Nada saiu')
        lote.abrir_previa(p, previa)
        print(f'Publicar AGORA em @{p.conta}, como está acima e no vídeo que abriu. Digite {p.selo[:4]} para publicar: ', end='', flush=True)
        if entrada.readline().strip().lower() != p.selo[:4]:
            raise Falha('não confere. Nada saiu')
        como = _ordem(chave, numero, Sim(p))
        if como == 'saiu':
            print(f'saiu: {_link(chave, lote.registro(DADOS)[p.conteudo].get("post"))}')
        elif como == 'publicando':
            print(f'em dúvida: mandei publicar e a Meta não confirmou. Olhe a conta; não mando de novo até ela responder '
                  f'(bin/estudio instagram --numeros {p.jogo} pergunta)')
    return {'saiu': 0, 'publicando': 1}[como] if como != 'nao_saiu' else _erro('a Meta recusou; não saiu')


def numeros(chave: Chave, jogo: str, conta: str) -> int:
    """Só leitura, e só das peças que saíram por aqui."""
    numero = _da_conta(chave, jogo, conta)
    with lote.sozinho(DADOS):
        duvidas = _tirar_as_duvidas(chave, numero, jogo)
    nossas, saida = [r for r in lote.registro(DADOS).values() if r['jogo'] == jogo and r['conta'] == conta and r['estado'] == 'saiu'], int(duvidas > 0)
    if not nossas:
        print(f'@{conta}: nenhuma peça saiu por aqui ainda')
    for r in sorted(nossas, key=lambda r: r['em']):
        nome = f'{r["lote"]}/{r["id"]} ({r["tipo"]}, {datetime.fromtimestamp(r["em"]).strftime("%d/%m/%Y")})'
        try:
            if not r.get('post'):
                raise Falha('a Meta não disse o número do post')
            lidos = {str(m['name']): m['values'][0]['value'] for m in _lista(pedir(chave, 'numeros', r['post'], story=r['tipo'] == 'story'))}
            print(f'{nome}: ' + ', '.join(f'{k} {v}' for k, v in lidos.items()))
        except (Falha, KeyError, IndexError, TypeError) as exc:
            saida = 1
            print(f'{nome}: não avaliado ({exc if isinstance(exc, Falha) else "a Meta respondeu numa forma que não conheço"})')
    return saida


def ver_lote(pasta: str) -> int:
    pecas = lote.carregar(pasta, HOME)
    for p in pecas:
        print('\n'.join(lote.mostrar(p, DADOS)))
    ruins = sum(bool(p.erros) for p in pecas)
    print(f'{len(pecas)} peças, {ruins} com erro')
    for p in pecas:
        if lote.situacao(p, DADOS) == 'pronta':
            print(f'para o dono publicar {p.id}, no terminal dele:\n  {shlex.quote(casa.comando())} instagram --publicar {shlex.quote(p.pasta)} --peca {p.id}')
    return 2 if ruins else 0


def _erro(texto: str) -> int:
    print(f'instagram: {texto}', file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio instagram', allow_abbrev=False, description='O Instagram de um jogo, pela API oficial da Meta.')
    p.add_argument('jogo', nargs='?', metavar='JOGO', help='a sigla; dispensada quando só um jogo tem @')
    modo = p.add_mutually_exclusive_group(required=True)
    modo.add_argument('--preparar', action='store_true', help='cria o arquivo da chave, vazio')
    modo.add_argument('--conferir', action='store_true', help='de quem é a chave, o que falta e o que sobra nela')
    modo.add_argument('--lote', metavar='PASTA', help='confere um lote sem falar com a Meta')
    modo.add_argument('--publicar', metavar='PASTA', help='só o dono, no terminal dele: vê a peça, confirma e ela sai')
    modo.add_argument('--numeros', action='store_true', help='os números das peças que saíram por aqui')
    p.add_argument('--peca', metavar='ID', help='com --publicar: qual peça do lote')
    a = p.parse_args(argv)
    try:
        if a.lote or a.publicar:
            return ver_lote(a.lote) if a.lote else publicar(a.publicar, a.peca)
        jogo, conta = escolher(a.jogo)
        arq = caminho_da_chave(jogo)
        if a.preparar:
            rc = chave_do_dono.preparar(arq, MODELO.format(conta=conta, guia=GUIA), 'instagram', 'ESTUDIO_INSTAGRAM_PASTA')
            if not rc:
                print(f'para abrir no Mac:  open -e "{arq}"')
            return rc
        return (numeros if a.numeros else conferir)(Chave(chave_do_dono.ler(arq, RX_VALOR)['token']), jogo, conta)
    except SemChave as exc:
        print(f'instagram: sem a chave ({exc}). Para ligar: {GUIA}')
        return 3
    except (Falha, OSError, ValueError) as exc:
        return _erro(str(exc))
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

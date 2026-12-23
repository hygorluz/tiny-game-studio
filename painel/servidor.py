"""Servidor da empresa virtual: lê os eventos dos hooks em tempo real e empurra o estado por SSE.

GET /              dashboard (dashboard/index.html)
GET /api/estado    instantâneo JSON (o último que a difusão calculou)
GET /api/stream    Server-Sent Events: 'estado' a cada mudança (≤ 4/s) + heartbeat
GET /api/saude     ok + último evento
GET /api/consumo   tokens por funcionário, dia, modelo, rotina e card
GET /api/liga      Liga: rankings, funcionário da semana, bônus, patentes e curva ({"ativa": false} se desativada)
GET /api/xp/base   métricas do XP do dia por funcionário (?dia=AAAA-MM-DD), para `empresa.py xp avaliar`
GET /api/relatorio[.md]?dia=  relatório do expediente · GET /api/passagem · GET /api/relatorios · GET /api/token
GET /mockups/<arquivo>  a imagem, o áudio, o vídeo ou a página que uma pergunta manda ver (só de <EMPRESA_HOME>/mockups)
GET /api/guardadas  o texto das respostas que ninguém recebeu (só com o token da página)
GET /api/conversa?antes=&n=  a conversa com o Gerente, da mais nova para a mais velha (só com o token da página)
POST /api/responder, /api/despachar, /api/alertas  (Origin + X-Empresa-Token; ver LEIA-ME.md)
Só escuta em 127.0.0.1.
"""

from __future__ import annotations

import glob
import hashlib
import io
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

import casa
from consumo import DIAS as DIAS_CONSUMO, Leitor, agregar
import conversa
import liga
from motor import FuncRT, MetaSubagentes, Motor, Org, agora_iso, relatorio_md, ts_epoch
import prova_do_painel
import rh_fora
import rodando  # noqa: E402
import sistema

rh = rh_fora.modulo()
RAIZ = os.path.dirname(os.path.abspath(__file__))
VER_A_MAQUINA = 20 if sistema.WINDOWS else 5       # s entre uma leitura e outra dos testes que rodam na máquina; no Windows cada uma abre um PowerShell
CALCULO = 'calcular o estado e mandá-lo à página'       # o passo da difusão de que o `ultimo_estado` depende
NO_AR = 'manter no ar a thread que atualiza a página'
# KB_ENTRADAS aponta direto para a pasta das entradas (uma KB que não usa <KB_DIR>/entries)
KB_DIR = os.path.expanduser(os.environ.get('KB_ENTRADAS') or (os.environ.get('KB_DIR', '~/knowledge-base') + '/entries'))
KB_FORA = {'index.md', 'readme.md', 'sessions.md'}     # índice e registro: não são entradas
TIPOS = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
         '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.gif': 'image/gif'}
# o tema de quem usa o kit (<EMPRESA_HOME>/tema): só estes tipos saem pela rota /tema/
TIPOS_TEMA = {'.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png',
              '.jpg': 'image/jpeg', '.webp': 'image/webp', '.ttf': 'font/ttf', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8'}
# o que uma pergunta pode mandar ver: (como a tela o mostra, o tipo). Só isto sai pela rota /mockups/
TIPOS_MOCKUP = {'.png': ('imagem', 'image/png'), '.jpg': ('imagem', 'image/jpeg'), '.jpeg': ('imagem', 'image/jpeg'), '.gif': ('imagem', 'image/gif'),
                '.webp': ('imagem', 'image/webp'), '.mp3': ('audio', 'audio/mpeg'), '.m4a': ('audio', 'audio/mp4'), '.wav': ('audio', 'audio/wav'),
                '.ogg': ('audio', 'audio/ogg'), '.mp4': ('video', 'video/mp4'), '.webm': ('video', 'video/webm'), '.mov': ('video', 'video/quicktime'),
                '.html': ('pagina', 'text/html; charset=utf-8')}
# a página de mockup roda numa origem só dela: não lê a API nem o token do painel, e não manda nada para fora
ISOLADA = "sandbox allow-scripts allow-popups; connect-src 'none'; form-action 'none'; frame-src 'none'; object-src 'none'"
NAO_ENCONTRADO = '<!doctype html><meta charset="utf-8"><title>Arquivo não encontrado</title><p>arquivo não encontrado</p>'.encode()

GQL = """query($q:String!){search(query:$q,type:ISSUE,first:60){nodes{... on PullRequest{
number title url isDraft headRefName headRefOid createdAt updatedAt mergedAt reviewDecision mergeStateStatus repository{name}
latestReviews(first:20){nodes{state commit{oid}}}
commits(last:1){nodes{commit{statusCheckRollup{state}}}}}}}}"""


GQL_TIME = """query($q:String!){search(query:$q,type:ISSUE,first:80){nodes{... on PullRequest{
number title url isDraft headRefName createdAt author{login} repository{name} reviewDecision
reviews(first:1){totalCount}
commits(last:1){nodes{commit{statusCheckRollup{state}}}}}}}}"""
PASSAGEM = os.environ.get('EMPRESA_PASSAGEM') or os.path.join(
    os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or RAIZ)), 'passagem')


def ler_horas_jira(caminho: str) -> tuple[dict, float] | None:
    """dados/horas.json (soma do Jira feita pela pessoa das horas) e a hora da leitura: o campo `ultima` ou o mtime."""
    try:
        with open(caminho, encoding='utf-8') as fh:
            dados = json.load(fh)
        ts = os.path.getmtime(caminho)
    except (OSError, ValueError):
        return None
    if not isinstance(dados, dict):
        return None
    try:
        ts = datetime.fromisoformat(str(dados['ultima'])).timestamp()
    except (KeyError, ValueError):
        pass
    return dados, ts


def nome_do_erro(exc: BaseException) -> str:
    return f'{type(exc).__name__}: {exc}'.rstrip(': ')


def reproduzir(motor: Motor, eventos: list[dict]):
    """Passa eventos já ordenados pelo motor, com o relógio andando junto com o histórico."""
    relogio = 0.0
    for ev in eventos:
        t = ts_epoch(ev.get('ts'))
        if t - relogio >= 5:
            motor.tick(t)
            relogio = t
        motor.processar(ev)


class Empresa:
    def __init__(self, dados: str, organograma: str, esconder_teste: bool = False, transcripts: str | None = None,
                 home: str | None = None):
        self.dados = dados
        # a pasta de quem usa o kit (EMPRESA_HOME): estudio.toml e o tema da tela ficam nela, fora do painel
        self.home = os.path.abspath(os.path.expanduser(home or os.environ.get('EMPRESA_HOME') or RAIZ))
        self.tema = os.path.join(self.home, 'tema')
        # os mockups ficam fora do git, na pasta principal: num worktree também é a de lá
        self.principal = casa.pasta_principal(os.path.dirname(self.home))
        self.mockups = os.path.join(self.principal, os.path.basename(self.home), 'mockups')
        os.makedirs(dados, mode=0o700, exist_ok=True)
        self.organograma = organograma
        self.org = Org(organograma, dados)
        cards = {}
        try:
            with open(os.path.join(dados, 'cards.json'), encoding='utf-8') as fh:
                cards = json.load(fh)
        except (OSError, ValueError):
            pass
        self._retratos_marca = None
        retrato, fora = self._ler_retratos() or ({}, set())
        self.motor = Motor(self.org, cards, retrato=retrato, fora=fora)
        self.motor.esconder_teste = esconder_teste
        # o meta.json de cada subagente pareia o SubagentStart com a chamada Agent certa
        self.metas = MetaSubagentes(transcripts or os.environ.get('EMPRESA_TRANSCRIPTS', '~/.claude/projects'))
        self.motor.meta_subagente = self.metas
        self.trava = threading.RLock()
        self.clientes: list[queue.Queue] = []
        self.arquivo = None
        self.offset = 0
        self.resto = b''
        self.mudou = threading.Event()
        self._json = None
        self._json_seq = -1
        self._na_maquina: list[dict] = []                    # os testes na máquina (`rodando.ler`)
        self._difusao: threading.Thread | None = None        # quem calcula o estado enquanto o servidor está no ar
        self._falhas: dict[str, dict] = {}                   # passo da difusão -> as falhas dele (`_anotar_passo`)
        self._boards: tuple = (None, [], [])                 # (marca dos arquivos, visão dos jogos, perguntas)
        self.token = secrets.token_urlsafe(24)
        self.chave_ouvinte = prova_do_painel.criar(self.dados)     # o gancho de resposta e o painel se reconhecem por ela
        self.respostas: dict[str, list[dict]] = {}   # sid -> respostas do CEO a outra sessão {texto, ts}, até chegarem
        self.entregues: set[str] = set()       # despachos já entregues ao ouvinte, antes de o evento voltar pelo arquivo
        # respostas do CEO ao Gerente, até chegarem: {sid, card, texto, pergunta, ts, ninguem}. `card` é o da pergunta de
        # um board; `ninguem`, que na hora não havia quem a levasse. O texto nunca vai para o arquivo de eventos
        self.fila: list[dict] = []
        self.em_entrega: set[str] = set()      # sids com uma entrega no ar: enviada, ainda sem saber se chegou
        self.entrega_acabou = threading.Condition(self.trava)
        self.espera_entrega = 2.0              # segundos que outra consulta da mesma sessão espera a entrega no ar acabar
        self.respondidas: dict[str, float] = {}         # card de pergunta -> quando a resposta dada no painel chegou ao Gerente
        self.entregue_em: dict[str, float] = {}         # sessão -> quando ela recebeu o último texto escrito na caixa dela
        self._ler_guardadas()
        self.conversa = conversa.Conversa(self.dados)   # o que o Gerente escreveu ao dono, e o dono a ele
        self.versao_pagina = self._versao_da_pagina()   # a do código com que o servidor subiu: não muda com ele no ar
        self._gerente_dito: str | None = None           # a sessão que o gancho sabe ser a do Gerente
        self.porta = 0
        # consumo de tokens pelos transcripts (só usage e modelo; o texto nunca é lido para fora do parser)
        self.esconder_teste = esconder_teste
        self.leitor = Leitor(transcripts or os.environ.get('EMPRESA_TRANSCRIPTS', '~/.claude/projects'), DIAS_CONSUMO,
                             ignorar=(lambda sid: sid.startswith('teste-')) if esconder_teste else None)
        # até o primeiro cálculo deste processo (minutos, com a máquina carregada) vale o último guardado em disco, com a
        # hora dele (`gerado`) e desde quando se recalcula; sem guardado, só o desde quando
        guardado, agora = self._consumo_guardado(), time.time()
        self._consumo_json = json.dumps(dict(guardado or {'carregando': True, 'periodos': {}, 'por_dia': []},
                                             recalculando_desde=agora), ensure_ascii=False, separators=(',', ':'))
        # a ficha e o total do setor usam o mesmo guardado, mas só o de hoje: o de outro dia diria "hoje" do gasto de ontem
        self.motor.aplicar_consumo(guardado if self._serve_a_ficha(guardado) else {}, recalculando_desde=agora)
        self._consumo_ts = 0.0
        self._consumo_res: dict = {}
        self.por_card: dict[str, dict] | None = None        # None até o primeiro cálculo: a medida ainda não existe
        # Liga (XP por dia em dados/xp/, funcionário da semana em dados/xp-semanas.json)
        self._liga_marca = None
        self._liga_json = json.dumps({'carregando': True})
        livro = rh.ler(dados) if rh.ligada(self.org) else None
        self.motor.conta_desde = livro.inicio if livro else None
        self._quadro = self._quadro_de(livro)

    # ------------------------------------------------------------ o que o CEO respondeu e ainda não chegou
    def _caminho_guardadas(self) -> str:
        return os.path.join(self.dados, 'respostas-guardadas.json')

    def _ler_guardadas(self):
        """As respostas que ainda não chegaram atravessam o reinício do painel. As de mais de 7 dias não voltam."""
        caminho = self._caminho_guardadas()
        try:
            with open(caminho, encoding='utf-8') as fh:
                d = json.load(fh)
            desde = time.time() - 7 * 86400
            self.fila = [dict(x) for x in d['fila'] if x['ts'] > desde and x['texto']]
            self.respostas = {sid: r for sid, l in d['respostas'].items() if (r := [dict(x) for x in l if x['ts'] > desde])}
            self.respondidas = {str(k): float(v) for k, v in d['respondidas'].items()}
            self.motor.ouvintes = {str(x) for x in d['ouvintes']}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f'respostas guardadas: não li {caminho} ({type(exc).__name__}); o arquivo foi para {caminho}.ilegivel', flush=True)
            try:
                sistema.trocar(caminho, caminho + '.ilegivel')
            except OSError:
                pass

    def guardar(self):
        """Escreve as respostas que ainda não chegaram (só o dono do computador lê o arquivo). Chame com a trava."""
        os.makedirs(self.dados, mode=0o700, exist_ok=True)
        tmp = self._caminho_guardadas() + '.tmp'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as fh:
            json.dump({'fila': self.fila, 'respostas': {k: v for k, v in self.respostas.items() if v},
                       'respondidas': self.respondidas, 'ouvintes': sorted(self.motor.ouvintes & self.motor.gerente_sids)}, fh, ensure_ascii=False)
        sistema.trocar(tmp, self._caminho_guardadas())

    def por_na_fila(self, item: dict):
        """Uma resposta ao Gerente entra na fila. A que ninguém recebeu dá lugar à nova da mesma pergunta: na tela, o
        texto guardado continua na caixa, e enviar de novo é corrigi-lo. Se não deu para guardar, não entra."""
        antes = list(self.fila)
        self.fila = [x for x in self.fila if not (x.get('ninguem') and self._mesma(x, item))]
        # a tela devolve à caixa o texto que ninguém recebeu; se volta igual, é o mesmo recado, com a hora do primeiro
        if item.get('card') or not any(x['texto'] == item['texto'] and self._pergunta_de(x) == self._pergunta_de(item) and (item.get('ninguem') or x['sid'] != item['sid']) for x in self._da_caixa()):
            self.fila.append(item)
        try:
            self.guardar()
        except OSError:
            self.fila = antes
            raise

    def _pergunta_de(self, x: dict) -> float | None:
        """A pergunta da conversa que este texto responde, pela hora dela; None no recado. A resposta escrita para uma sessão
        que já não é a do Gerente conta como recado: é assim que a seguinte a recebe (`rotulo`)."""
        return x.get('pergunta_ts') if x['sid'] == self.motor.gerente_sid else None

    def _mesma(self, x: dict, item: dict) -> bool:
        """Os dois textos são da mesma caixa? O recado e a resposta a cada pergunta têm a sua, e um não apaga o outro."""
        if item.get('card'):
            return x['card'] == item['card']
        return not x.get('card') and x['sid'] == item['sid'] and self._pergunta_de(x) == self._pergunta_de(item)

    def para_o_gerente(self, sid: str) -> list[dict]:
        """O que entregar à sessão do Gerente. Vale para o Gerente que estiver aberto, também o que foi escrito para uma
        sessão que já fechou. A resposta a um card que ficou guardada só vai se ele ainda espera em "Perguntas
        para você": fora dali, a pergunta já foi resolvida."""
        if self.motor.gerente_sid != sid:
            return []
        abertas = {p['card'] for p in self._perguntas()} if any(x.get('card') and x.get('ninguem') for x in self.fila) else set()
        return [x for x in self.fila if not x.get('card') or x['card'] in abertas or not x.get('ninguem')]

    def rotulo(self, x: dict, sid: str) -> str:
        """O que é este texto para a sessão que o recebe. Resposta, só à pergunta que ela mesma fez ou à de um card; o que foi
        escrito para a sessão anterior é recado, com a hora e a pergunta de lá. O recado que chega com uma pergunta dela de pé
        diz que não a responde."""
        if x.get('card') or x['sid'] == sid:
            if x.get('pergunta'):
                return f'Resposta digitada no painel à sua pergunta "{x["pergunta"]}"'
            de_pe = self.motor.gerente_pergunta if sid == self.motor.gerente_sid else None
            return 'Recado digitado no painel' + (f', que não responde à sua pergunta "{de_pe["texto"]}"' if de_pe else '')
        quando = time.strftime('%H:%M de %d/%m', time.localtime(x['ts']))
        pergunta = f', que tinha perguntado "{x["pergunta"]}"' if x.get('pergunta') else ''
        return f'Recado digitado no painel às {quando}, para a sessão anterior do Gerente{pergunta}'

    def gerente_recebendo(self) -> bool:
        """Há uma entrega da fila no ar, para o Gerente de agora ou o anterior? A fila é uma só: enquanto não se sabe se
        chegou, ninguém mais a recebe."""
        return bool(self.em_entrega & (self.motor.gerente_sids | {self.motor.gerente_sid}))

    def guardada_na_conversa(self) -> dict | None:
        """O que foi escrito na caixa de recado ao Gerente e ninguém recebeu."""
        return None if self.motor.gerente_escuta() else next((x for x in self._da_caixa() if self._pergunta_de(x) is None), None)

    def respostas_na_conversa(self) -> list[dict]:
        """As respostas às perguntas da conversa do Gerente que ninguém recebeu: a da pergunta de pé e as de perguntas que já
        passaram, que a tela ainda mostra para ele copiar ou apagar."""
        return [] if self.motor.gerente_escuta() else [x for x in self._da_caixa() if self._pergunta_de(x) is not None]

    def _da_caixa(self) -> list[dict]:
        return [x for x in self.fila if not x.get('card')]

    def da_caixa_do_gerente(self) -> dict:
        """Em que pé está o que se escreveu na caixa do Gerente, sem o texto: guardado porque ninguém recebeu, na
        fila até o fim do turno dele, ou a hora em que ele recebeu o último (só desde que este painel subiu)."""
        return {'guardada_em': (self.guardada_na_conversa() or {}).get('ts'),
                'respostas_guardadas': [{'em': x['ts'], 'pergunta_ts': x['pergunta_ts'], 'pergunta': x.get('pergunta')}
                                        for x in self.respostas_na_conversa()],
                'na_fila': self.em_espera() if self.motor.gerente_escuta() else None,
                'entregue_em': self.entregue_em.get(self.motor.gerente_sid)}

    def em_espera(self) -> dict | None:
        """Quantos recados ainda não foram entregues, e desde quando o mais antigo espera."""
        fila = self._da_caixa()
        return {'n': len(fila), 'desde': min(x['ts'] for x in fila)} if fila else None

    # ------------------------------------------------------------ leitura dos eventos
    def _ler_retratos(self) -> tuple[dict, set] | None:
        """Os cards dos retratos dos boards (dados/trello-<CHAVE>.json), relidos só quando algum arquivo muda: os das
        listas de trabalho ({chave: título}) e os das listas ignoradas (chaves). None quando nada mudou desde a
        última leitura. Casa sem retrato do board (o kit) não lê nada."""
        if not self.org.card_so_conhecido:
            return None
        import jogos
        marca = []
        for chave in self.org.chaves:
            try:
                st = os.stat(jogos.caminho_retrato(self.dados, chave))
                marca.append((chave, st.st_mtime_ns, st.st_size))
            except OSError:
                pass
        if marca == self._retratos_marca:
            return None
        self._retratos_marca = marca
        return jogos.cards_dos_retratos(self.dados, self.org.chaves, self.org.rastreador.get('listas_ignoradas'))

    def _arquivo_de(self, dia: datetime) -> str:
        return os.path.join(self.dados, f'eventos-{dia.strftime("%Y-%m-%d")}.jsonl')

    def reconstruir(self):
        """Reprocessa ontem e hoje (importados + hooks) em ordem de tempo."""
        hoje = datetime.now()
        eventos, lido = [], 0
        for dia in (hoje - timedelta(days=1), hoje):
            d = dia.strftime('%Y-%m-%d')
            for caminho in (os.path.join(self.dados, f'importado-{d}.jsonl'), self._arquivo_de(dia)):
                novos, lido = self._ler_ate(caminho)         # o último é o arquivo de hoje
                eventos += novos
        eventos.sort(key=lambda e: e.get('ts', ''))
        with self.trava:
            self.motor.inicios |= self._inicios(hoje - timedelta(days=2))
            self.motor.operacao.update(self._turno_antigo(hoje - timedelta(days=1)))
            reproduzir(self.motor, eventos)
            self.motor.tick()
        self.arquivo = self._arquivo_de(hoje)
        # daqui segue o `_ler_novos`: de onde a leitura parou, e não do fim do arquivo, que cresceu enquanto o painel
        # reprocessava (o que se gravou nesses segundos se perdia)
        self.offset = lido
        self.resto = b''

    def _turno_antigo(self, antes: datetime) -> dict:
        """A operação que ficou aberta antes dos dias que se reprocessam: sem prazo para vencer, a abertura pode ter dias. Só no modo "sessao": no "horario" quem abre é o relógio."""
        if self.org.expediente.get('modo') != 'sessao':
            return {}
        limite = os.path.basename(self._arquivo_de(antes))
        for nome in sorted((n for n in os.listdir(self.dados) if n.startswith('eventos-') and n < limite), reverse=True):
            turnos = []
            with open(os.path.join(self.dados, nome), 'rb') as fh:
                for linha in fh:
                    if b'"abertura"' not in linha and b'"fechamento"' not in linha:
                        continue                         # o arquivo de um dia passa de 18 MB: só estas linhas se interpretam
                    try:
                        ev = json.loads(linha)
                    except ValueError:
                        continue
                    if ev.get('op') == 'turno' and ev.get('tipo') in ('abertura', 'fechamento'):
                        turnos.append((ts_epoch(ev.get('ts')), ev['tipo']))
            if turnos:
                t, tipo = max(turnos)
                return {'ultimo': t, 'tipo': tipo, tipo: t}
        return {}

    def _inicios(self, dia: datetime) -> set[str]:
        """Os subagentes com início registrado num dia que não se reprocessa: quem começou antes da meia-noite e entregou
        depois tem início, e a entrega dele conta."""
        out = set()
        try:
            with open(self._arquivo_de(dia), 'rb') as fh:
                for linha in fh:
                    if b'"SubagentStart"' not in linha and b'"aid_lancado"' not in linha:
                        continue             # o arquivo de um dia passa de 18 MB: só estas linhas se interpretam
                    try:
                        ev = json.loads(linha)
                    except ValueError:
                        continue
                    out.add(ev.get('aid') if ev.get('ev') == 'SubagentStart' else ev.get('aid_lancado'))
        except OSError:
            pass
        return out - {None}

    @staticmethod
    def _ler_ate(caminho: str) -> tuple[list[dict], int]:
        """Os eventos do arquivo e o byte até onde os leu: a última linha ainda pela metade fica para a próxima leitura."""
        out, lido = [], 0
        try:
            with open(caminho, 'rb') as fh:
                for linha in fh:
                    try:
                        out.append(json.loads(linha.decode('utf-8', 'replace')))
                    except ValueError:
                        if not linha.endswith(b'\n'):
                            break
                    lido += len(linha)
        except OSError:
            pass
        return out, lido

    def _ler_tudo(self, caminho: str) -> list[dict]:
        return self._ler_ate(caminho)[0]

    def _seguir(self):
        while True:
            try:
                atual = self._arquivo_de(datetime.now())
                if atual != self.arquivo:
                    self._ler_novos()           # termina o arquivo do dia anterior
                    self.arquivo, self.offset, self.resto = atual, 0, b''
                if self._ler_novos():
                    self.mudou.set()
                self.acompanhar_conversa()
            except Exception as exc:  # noqa: BLE001
                print('erro ao seguir eventos:', exc, flush=True)
            time.sleep(0.2)

    def acompanhar_conversa(self):
        """Diz ao gancho qual sessão é a do Gerente e, com mensagem nova na conversa, avisa a página."""
        sid = self.motor.gerente_sid or ''
        if sid != self._gerente_dito:
            conversa.dizer_gerente(self.dados, sid)
            self._gerente_dito = sid
        with self.trava:
            if self.conversa.mudou():
                self.motor.seq += 1
                self.mudou.set()

    def _ler_novos(self) -> bool:
        if not self.arquivo or not os.path.exists(self.arquivo):
            return False
        tam = os.path.getsize(self.arquivo)
        if tam < self.offset:
            self.offset, self.resto = 0, b''
        if tam == self.offset:
            return False
        with open(self.arquivo, 'rb') as fh:
            fh.seek(self.offset)
            bloco = fh.read(tam - self.offset)
        self.offset = tam
        dados = self.resto + bloco
        linhas = dados.split(b'\n')
        self.resto = linhas.pop()
        n = 0
        retratos = self._ler_retratos()          # `bin/estudio trello` gravou um retrato novo: as chaves dele já valem
        with self.trava:
            if retratos is not None:
                self.motor.retrato, self.motor.fora_do_quadro = retratos
                self.motor.seq += 1                  # as perguntas e a visão dos jogos saem dos retratos: refaz o estado
                self.mudou.set()
            for linha in linhas:
                try:
                    ev = json.loads(linha)
                except ValueError:
                    continue
                self.motor.processar(ev)
                n += 1
        return n > 0

    # ------------------------------------------------------------ fontes externas
    def _prs(self):
        if not self.org.tem_prs or os.environ.get('EMPRESA_SEM_GH') == '1':
            return          # casa sem PR ([git] prs = false), demo e testes: nada de PR real do GitHub
        ultimo = 0.0
        while True:
            pedir = self.motor.pedir_prs
            if pedir or time.time() - ultimo > 180:
                if pedir:
                    time.sleep(4)               # dá tempo do GitHub registrar
                self.motor.pedir_prs = False
                ultimo = time.time()
                try:
                    r = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={GQL}', '-f',
                                        'q=is:pr is:open author:@me archived:false'],
                                       capture_output=True, text=True, timeout=40, encoding='utf-8')
                    if r.returncode == 0:
                        nos = json.loads(r.stdout)['data']['search']['nodes']
                        prs = []
                        for n in nos:
                            if not n:
                                continue
                            ci = (((n.get('commits') or {}).get('nodes') or [{}])[0].get('commit') or {}).get('statusCheckRollup') or {}
                            revs = [r for r in ((n.get('latestReviews') or {}).get('nodes') or []) if r]
                            aprov = [r for r in revs if r.get('state') == 'APPROVED']
                            head_ok = any(((r.get('commit') or {}).get('oid')) == n.get('headRefOid') for r in aprov)
                            prs.append({'repo': n['repository']['name'], 'numero': n['number'], 'titulo': n['title'],
                                        'url': n['url'], 'draft': n['isDraft'], 'branch': n['headRefName'],
                                        'review': n.get('reviewDecision'), 'ci': ci.get('state'),
                                        'aprovado_head': head_ok, 'tem_aprovacao': bool(aprov),
                                        'descartada': any(r.get('state') == 'DISMISSED' for r in revs),
                                        'merge': n.get('mergeStateStatus'),
                                        'criado': n['createdAt'], 'atualizado': n['updatedAt']})
                        mergeados = self._mergeados()
                        fila_time = (self._fila_time() if self.org.tem_fila_time
                                     and time.time() - getattr(self, '_fila_ts', 0) > 600 else None)
                        with self.trava:
                            self.motor.prs = prs
                            self.motor.prs_carregados = True
                            if mergeados is not None:
                                self.motor.prs_mergeados = mergeados
                            if fila_time is not None:
                                self.motor.fila_time = fila_time
                            self.motor.seq += 1
                        self.mudou.set()
                    else:
                        print('gh falhou:', r.stderr[:200], flush=True)
                except Exception as exc:  # noqa: BLE001
                    print('erro nos PRs:', exc, flush=True)
            time.sleep(1)

    def _fila_time(self) -> list[dict] | None:
        """PRs abertos de colegas ([git].org; vazio = sem filtro de org), sem nenhuma revisão (setor Revisão do Time).
        A cada 10 min."""
        self._fila_ts = time.time()
        org = str(self.org.git.get('org') or '').strip()
        r = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={GQL_TIME}', '-f',
                            f'q=is:pr is:open draft:false {"org:" + org + " " if org else ""}-author:@me -author:app/dependabot '
                            'review:none archived:false sort:updated-desc'],
                           capture_output=True, text=True, timeout=40, encoding='utf-8')
        if r.returncode != 0:
            print('gh (fila do time) falhou:', r.stderr[:200], flush=True)
            return None
        out = []
        for n in json.loads(r.stdout)['data']['search']['nodes']:
            if not n or n.get('isDraft') or ((n.get('reviews') or {}).get('totalCount') or 0) > 0:
                continue
            ci = (((n.get('commits') or {}).get('nodes') or [{}])[0].get('commit') or {}).get('statusCheckRollup') or {}
            m = self.org.rx_card.search(f"{n.get('title', '')} {n.get('headRefName', '')}")
            out.append({'repo': n['repository']['name'], 'numero': n['number'], 'titulo': n['title'], 'url': n['url'],
                        'autor': (n.get('author') or {}).get('login', ''), 'branch': n['headRefName'],
                        'card': m.group(0).upper() if m else None, 'ci': ci.get('state'), 'criado': n['createdAt']})
        return out

    def _mergeados(self) -> list[dict] | None:
        dia = datetime.now().strftime('%Y-%m-%d')
        r = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={GQL}', '-f',
                            f'q=is:pr is:merged author:@me merged:>={dia}'],
                           capture_output=True, text=True, timeout=40, encoding='utf-8')
        if r.returncode != 0:
            return None
        out = []
        for n in json.loads(r.stdout)['data']['search']['nodes']:
            if n and n.get('mergedAt') and datetime.fromtimestamp(ts_epoch(n['mergedAt'])).strftime('%Y-%m-%d') == dia:
                out.append({'repo': n['repository']['name'], 'numero': n['number'], 'titulo': n['title'],
                            'url': n['url'], 'branch': n['headRefName'], 'merged': n['mergedAt']})
        return out

    # ------------------------------------------------------------ ronda e relatório
    def _ronda(self):
        time.sleep(20)                                   # deixa o gh e a KB carregarem antes da 1ª ronda
        while True:
            try:
                from motor import estado_expediente
                if not estado_expediente(self.org.expediente, time.time(), self.motor.operacao)['aberto']:
                    time.sleep(60)                       # empresa fechada: a ronda não anuncia nada
                    continue
                with self.trava:
                    agora = time.time()
                    self.motor.agora = agora
                    novos, ativos = self.motor.novidades_ronda(agora)
                    mudou = novos or set(ativos) != self.motor.ronda_vista
                    if not mudou:
                        self.motor.ronda['ts'] = agora
                        self.motor.seq += 1
                if mudou:
                    from empresa import gravar
                    gravar({'ts': agora_iso(), 'ev': 'empresa', 'op': 'ronda', 'itens': novos, 'ativos': ativos}, self.dados)
                self.mudou.set()
            except Exception as exc:  # noqa: BLE001
                print('erro na ronda:', exc, flush=True)
            time.sleep(max(60, self.org.ronda['intervalo_min'] * 60))

    def _arquivo_relatorio(self, dia: str) -> str:
        return os.path.join(self.dados, f'relatorio-{dia}.json')

    def salvar_relatorio(self):
        with self.trava:
            self.motor.agora = time.time()
            r = self.motor.relatorio()
        if not r.get('dia'):
            return
        caminho = self._arquivo_relatorio(r['dia'])
        tmp = caminho + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(r, fh, ensure_ascii=False)
        sistema.trocar(tmp, caminho)

    def passagem_automatica(self, agora: float | None = None) -> str | None:
        """Às 18h de dia útil grava passagem/<dia>-painel.md (uma vez por dia). A abertura lê a passagem."""
        from motor import hora_da_passagem, passagem_md
        agora = agora or time.time()
        if not hora_da_passagem(self.org.expediente, agora):
            return None
        os.makedirs(PASSAGEM, exist_ok=True)
        caminho = os.path.join(PASSAGEM, datetime.fromtimestamp(agora).strftime('%Y-%m-%d') + '-painel.md')
        if os.path.exists(caminho):
            return None
        with self.trava:
            self.motor.agora = agora
            texto = passagem_md(self.motor.relatorio(), agora)
        fd = os.open(caminho + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(texto + '\n')
        sistema.trocar(caminho + '.tmp', caminho)
        print('passagem automática gravada:', caminho, flush=True)
        return caminho

    def passagem(self) -> dict | None:
        """A passagem de turno mais recente para a mesa do CEO; no mesmo dia, a completa vence a do painel."""
        try:
            nomes = os.listdir(PASSAGEM)
        except OSError:
            return None
        melhor = None
        for n in nomes:
            m = re.fullmatch(r'(\d{4}-\d{2}-\d{2})(-painel)?\.md', n)
            if m and (melhor is None or (m.group(1), not m.group(2)) > melhor[0]):
                melhor = ((m.group(1), not m.group(2)), n)
        if not melhor:
            return None
        caminho = os.path.join(PASSAGEM, melhor[1])
        try:
            with open(caminho, encoding='utf-8') as fh:
                texto = fh.read()
        except OSError:
            return None
        return {'arquivo': melhor[1], 'dia': melhor[0][0], 'painel': not melhor[0][1],
                'gerado': os.path.getmtime(caminho), 'texto': texto}

    def _relatorios(self):
        while True:
            time.sleep(120)
            try:
                self.salvar_relatorio()
                self.passagem_automatica()
            except Exception as exc:  # noqa: BLE001
                print('erro no relatório:', exc, flush=True)

    def relatorio(self, dia: str | None) -> dict | None:
        with self.trava:
            hoje = self.motor.dia
            if not dia or dia == hoje:
                self.motor.agora = time.time()
                return self.motor.relatorio()
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', dia or ''):
            return None
        try:
            with open(self._arquivo_relatorio(dia), encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def dias_com_relatorio(self) -> list[str]:
        dias = {n[10:20] for n in os.listdir(self.dados) if re.fullmatch(r'relatorio-\d{4}-\d{2}-\d{2}\.json', n)}
        dias.add(self.motor.dia)
        return sorted(dias, reverse=True)[:60]

    def _kb(self):
        while True:
            try:
                arquivos = [a for a in glob.glob(os.path.join(KB_DIR, '*.md'))
                            if not (os.environ.get('KB_ENTRADAS') and os.path.basename(a).lower() in KB_FORA)]
                hoje = datetime.now().strftime('%Y-%m-%d')
                recentes = sorted(arquivos, key=os.path.getmtime, reverse=True)[:6]
                titulos = []
                for a in recentes:
                    with open(a, encoding='utf-8', errors='replace') as fh:
                        cab = fh.read(1500)
                    m = re.search(r'^(?:title|topic):\s*(.+)$', cab, re.M)
                    titulos.append({'titulo': (m.group(1) if m else os.path.basename(a))[:120],
                                    'ts': os.path.getmtime(a)})
                n_hoje = sum(1 for a in arquivos
                             if datetime.fromtimestamp(os.path.getmtime(a)).strftime('%Y-%m-%d') == hoje)
                kb = {'total': len(arquivos), 'hoje': n_hoje, 'recentes': titulos}
                if kb != self.motor.kb:
                    with self.trava:
                        self.motor.kb = kb
                        self.motor.seq += 1
                    self.mudou.set()
            except Exception as exc:  # noqa: BLE001
                print('erro na KB:', exc, flush=True)
            time.sleep(60)

    def ver_a_maquina(self):
        """Os testes que rodam ou esperam a vez, sem subagente nem evento que os conte: mudou, a página muda."""
        lidos = rodando.ler(self.dados)
        if lidos is not None and lidos != self._na_maquina:
            with self.trava:
                self._na_maquina = lidos
                self.motor.seq += 1
            self.mudou.set()

    def _maquina(self):
        while True:
            self._passo('ver os testes que rodam na máquina', self.ver_a_maquina)
            time.sleep(VER_A_MAQUINA)

    # ------------------------------------------------------------ difusão
    def ultimo_estado(self) -> str:
        """O estado para quem pergunta (`/api/estado`, a página que abre): o último que a difusão calculou, sem esperar a
        trava nem calcular de novo. Com a máquina carregada, esperar o cálculo levava segundos. A difusão o refaz
        a cada mudança, no máximo 4 vezes por segundo. Sem ela no ar, antes do primeiro cálculo ou com o cálculo falhando,
        calcula aqui: um estado velho não passa por atual."""
        pronto = self._json
        em_dia = self._difusao is not None and self._difusao.is_alive() and not self._falhas.get(CALCULO, {}).get('seguidas')
        return pronto if pronto is not None and em_dia else self.estado_json()

    def estado_json(self) -> str:
        with self.trava:
            if self._json_seq != self.motor.seq or self._json is None:
                self.motor.agora = time.time()
                estado = self.motor.instantaneo()
                estado['jogos'] = self._jogos(estado)
                estado['perguntas'] = self._perguntas()
                # "Aguardando você" conta também as perguntas dos boards (cards em "Perguntas para você"), não só as
                # sessões paradas esperando no terminal. A que ele já respondeu pelo painel não espera mais por ele: fica
                # na lista, marcada, até o card sair de "Perguntas para você", e sai das contas.
                abertas = sum(1 for p in estado['perguntas'] if not p.get('respondida_em'))
                estado['kpis']['perguntas'] = abertas
                estado['kpis']['perguntas_respondidas'] = len(estado['perguntas']) - abertas
                estado['kpis']['aguardando'] += abertas
                if estado.get('gerente'):
                    estado['gerente'].update(self.da_caixa_do_gerente())
                estado['recados_em_espera'] = None if estado.get('gerente') else self.em_espera()      # espera a próxima sessão dele
                estado['conversa'] = {'versao': self.conversa.versao}       # o texto não vai no estado: a página o pede
                estado['tema'] = self.tem_tema()
                estado['versao_pagina'] = self.versao_pagina
                self._json = json.dumps(estado, ensure_ascii=False, separators=(',', ':'))
                self._json_seq = self.motor.seq
            return self._json

    def _dos_boards(self) -> tuple[list[dict], list[dict]]:
        """(a visão dos jogos, as perguntas) como a configuração da casa e os retratos dos boards as dizem, com o que se anotou
        depois da leitura. Só se relê quando um desses arquivos ou uma lista anotada muda, ou a cada minuto (eram relidos do disco a cada evento, com a trava). Os itens são os mesmos de uma chamada para a outra: quem os usa
        grava por cima os campos do momento. Config inválida ou arquivo que não se lê: lista vazia, e a próxima chamada tenta
        de novo."""
        import jogos
        anotadas = jogos.anotadas(self.motor.cards)
        marca = [int(time.time() // 60), anotadas]           # o retrato que não abriu numa leitura não some por mais de 1 min
        for arq in [*(os.path.join(self.home, a) for a in ('organograma.toml', 'estudio.toml', 'trello.toml')),
                    *sorted(glob.glob(os.path.join(glob.escape(self.dados), 'trello-*.json')))]:
            try:
                st = os.stat(arq)
                marca.append((arq, st.st_ino, st.st_mtime_ns, st.st_size))
            except OSError:
                marca.append((arq,))
        if marca == self._boards[0]:
            return self._boards[1:]
        try:
            linhas = jogos.visao(self.home, self.dados, self.org.rastreador, self.org.funcionarios, anotadas)
        except (ValueError, OSError):
            linhas = marca = None
        try:
            lista = jogos.perguntas(self.home, self.dados, self.org.chaves, self.org.rastreador, anotadas)
        except (ValueError, OSError):
            lista = marca = None
        # a resposta dele só se esquece quando o board confirma a saída: a pergunta que uma anotação errada tirou volta respondida
        abertas = {p['card'] for p in lista or []}
        self._esquecer([k for k, em in self.respondidas.items() if k not in abertas and jogos.saiu_da_lista(
            self.dados, k, em, anotadas.get(k, ('', 0))[1], self.org.rastreador)])
        self._boards = (marca, linhas or [], lista or [])
        return self._boards[1:]

    def _jogos(self, estado: dict) -> list[dict]:
        """A visão por jogo (estudio.toml + o último retrato de cada board) com o time de cada um e quem está num card
        dele agora (`trabalhando` e `aguardando`; quem está é sempre do time), e os `testes` que rodam sozinhos. Casa sem jogo: lista vazia. Config
        inválida não derruba o painel: fica sem a visão e o CLI `jogos` diz o motivo."""
        import jogos
        linhas = self._dos_boards()[0]
        do_jogo = jogos.times(linhas, estado.get('cards') or [], estado.get('funcionarios') or [])
        agora = jogos.ativos(linhas, estado.get('cards') or [], estado.get('funcionarios') or [])
        testes = jogos.testes(linhas, estado.get('cards') or [], estado.get('funcionarios') or [], self._na_maquina)
        for j in linhas:
            j.update(agora[j['chave']], testes=testes[j['chave']])
            j['time'] = list(dict.fromkeys(do_jogo.get(j['chave'], []) + j['trabalhando'] + j['aguardando']
                                           + [t['func'] for t in j['testes'] if t['func']]))
        return linhas

    def _esquecer(self, cards: list[str]):
        """As respostas dadas a estes cards são de perguntas que já saíram. Sai do disco também: o reinício não as traz."""
        for k in cards:
            del self.respondidas[k]
        if cards:
            try:
                self.guardar()
            except OSError:
                pass                                         # na próxima escrita das respostas

    def _e_da_pergunta_de_agora(self, card: str, em: float) -> bool:
        """A resposta dada em `em` é da pergunta que o card traz agora? Não é, se depois dela alguém o pôs de novo em
        "Perguntas para você": a pergunta é outra e espera por ele."""
        import jogos
        lista, quando, _ = jogos.anotadas({card: self.motor.cards.get(card)}).get(card, ('', 0, ''))
        return quando <= em or lista.lower() not in {str(x).lower() for x in self.org.rastreador.get('listas_pergunta') or []}

    def _perguntas(self) -> list[dict]:
        """Os cards em "Perguntas para você" dos boards, com a pergunta inteira (jogos.perguntas) e, quando o CEO já
        respondeu pelo painel, a hora: o card fica na lista até alguém o anotar fora dela, ou a leitura do board o vir fora."""
        lista = self._dos_boards()[1]
        self._esquecer([k for k, em in self.respondidas.items() if not self._e_da_pergunta_de_agora(k, em)])
        # três casos, e a tela diz qual: chegou (`respondida_em`), está a caminho de um Gerente que escuta
        # (também `a_caminho`) ou está guardada porque ninguém recebeu (`guardada_em`): essa ainda espera por ele
        escuta, na_fila = self.motor.gerente_escuta(), {x['card']: x for x in self.fila if x.get('card')
                                                         and self._e_da_pergunta_de_agora(x['card'], x['ts'])}
        for p in lista:
            x = na_fila.get(p['card'])
            p['respondida_em'] = self.respondidas.get(p['card']) if x is None else x['ts'] if escuta else None
            p['a_caminho'] = x is not None and escuta
            p['guardada_em'] = x['ts'] if x is not None and not escuta else None
            for b in p['blocos']:
                if b['tipo'] == 'onde':
                    b['arquivos'] = self._onde_ver(b['texto'])
        return lista

    def _versao_da_pagina(self) -> str:
        """Uma marca do que o navegador recebe (a página do kit e o tema). A página aberta a compara com a que tinha: se o
        painel reiniciou com outra, ela se recarrega."""
        h = hashlib.sha1()
        for raiz in (os.path.join(RAIZ, 'dashboard'), self.tema):
            for pasta, subs, nomes in os.walk(raiz):
                subs.sort()
                for nome in sorted(nomes):
                    if os.path.splitext(nome)[1] in TIPOS:
                        try:
                            with open(os.path.join(pasta, nome), 'rb') as fh:
                                h.update(nome.encode() + b'\0' + hashlib.sha1(fh.read()).digest())
                        except OSError:
                            pass
        return h.hexdigest()[:12]

    def tem_tema(self) -> bool:
        return os.path.isfile(os.path.join(self.tema, 'tema.js'))

    def com_tema(self, pagina: bytes) -> bytes:
        """A página do painel com o tema da casa ligado: a folha de estilo no fim do <head> e o script depois do do
        painel. Sem <home>/tema/tema.js a página sai como é: o kit não conhece o tema de ninguém."""
        if not self.tem_tema():
            return pagina
        if os.path.isfile(os.path.join(self.tema, 'tema.css')):
            pagina = pagina.replace(b'</head>', b'<link rel="stylesheet" href="/tema/tema.css">\n</head>', 1)
        return pagina.replace(b'</body>', b'<script src="/tema/tema.js"></script>\n</body>', 1)

    def arquivo_do_tema(self, rel: str) -> tuple[str, str] | None:
        """(caminho, tipo) de um arquivo do tema, ou None: fora da pasta, inexistente ou de um tipo que a tela não usa."""
        arquivo = os.path.normpath(os.path.join(self.tema, rel))
        tipo = TIPOS_TEMA.get(os.path.splitext(arquivo)[1].lower())
        if not tipo or not arquivo.startswith(self.tema + os.sep) or not os.path.isfile(arquivo):
            return None
        return arquivo, tipo

    def arquivo_de_mockup(self, rel: str) -> tuple[str, str, str] | None:
        """(caminho, como a tela o mostra, tipo) de um arquivo de `mockups`, ou None. O caminho se resolve antes de conferir:
        `..`, um caminho inteiro ou um atalho que saem da pasta, e o atalho para um tipo que não se mostra, são recusados."""
        try:
            base = os.path.realpath(self.mockups)
            arquivo = os.path.realpath(os.path.join(base, rel))
            tipo = TIPOS_MOCKUP.get(os.path.splitext(arquivo)[1].lower())
            if not tipo or not arquivo.startswith(base + os.sep) or not os.path.isfile(arquivo):
                return None
        except (OSError, ValueError):                        # nome comprido demais, ou com um byte nulo
            return None
        return arquivo, *tipo

    def _onde_ver(self, texto: str) -> list[dict]:
        """Os arquivos do "Onde ver:" de uma pergunta, como a tela os mostra. O que não abre vem com `tipo` e `url` vazios."""
        import jogos
        base, out = os.path.realpath(self.mockups), []
        for c in jogos.caminhos_no_texto(texto)[:24]:
            achado = self.arquivo_de_mockup(os.path.join(self.principal, c))
            rel = os.path.relpath(achado[0], base).replace(os.sep, '/') if achado else ''
            out.append({'caminho': c, 'nome': re.split(r'[/\\]', c)[-1], 'tipo': achado[1] if achado else '', 'url': '/mockups/' + quote(rel) if rel else ''})
        return out

    def _difundir(self):
        """Três passos, cada um por si: a falha de um fica no log e não para os outros nem a thread. O que falhou é
        tentado de novo nas voltas seguintes."""
        ultimo_tick = 0.0
        ultimo_salvo = 0.0
        while True:
            self.mudou.wait(timeout=1.0)
            agora = time.time()
            if agora - ultimo_tick >= 2:
                ultimo_tick = agora
                self._passo('conferir os prazos', lambda: self._conferir_prazos(agora))
            if self.mudou.is_set() or self._json_seq != self.motor.seq:         # a mudança sem aviso espera 1 s, não a próxima
                self.mudou.clear()
                self._passo(CALCULO, self._enviar_estado)
                time.sleep(0.25)                 # no máximo 4 envios por segundo
            if self.motor.cards_sujos and agora - ultimo_salvo > 2:
                ultimo_salvo = agora
                self._passo('gravar o cards.json', self._salvar_cards)

    def _conferir_prazos(self, agora: float):
        with self.trava:
            if self.motor.tick(agora):
                self.mudou.set()

    def _enviar_estado(self):
        dados = self.estado_json()
        for q in list(self.clientes):
            try:
                q.put_nowait(dados)
            except queue.Full:
                pass

    def _salvar_cards(self):
        try:
            with self.trava:
                texto = self.motor.cards_json()
            tmp = os.path.join(self.dados, 'cards.json.tmp')
            with open(tmp, 'w', encoding='utf-8') as fh:
                fh.write(texto)
            sistema.trocar(tmp, os.path.join(self.dados, 'cards.json'))
        except BaseException:
            self.motor.cards_sujos = True        # o `cards_json` já a tinha dado por gravada
            raise

    def _passo(self, nome: str, fazer):
        try:
            fazer()
        except Exception as exc:  # noqa: BLE001
            self._anotar_passo(nome, exc)
        else:
            self._anotar_passo(nome)

    def _anotar_passo(self, nome: str, exc: BaseException | None = None):
        """O log de um passo da difusão. Falha nova sai na hora, com o traceback; a mesma, repetida, uma linha por minuto
        com a conta; e uma linha quando o passo volta a funcionar."""
        if exc is None and nome not in self._falhas:
            return
        agora = time.time()
        f = self._falhas.setdefault(nome, {'seguidas': 0, 'caladas': 0, 'erro': None, 'dito': 0.0, 'avisada': False})
        if exc is not None:
            f['seguidas'] += 1
            erro = nome_do_erro(exc)
            if erro == f['erro'] and agora - f['dito'] < 60:
                f['caladas'] += 1
                return
            novo, f['erro'], f['avisada'] = erro != f['erro'], erro, True
            texto = f'painel: falha ao {nome}: {erro}' + (f" (mais {f['caladas']} vezes desde a última linha)" if f['caladas'] else '')
            texto += '\n' + ''.join(traceback.format_exception(exc)).rstrip() if novo else ''
        else:
            f['seguidas'] = 0
            if not f['avisada'] and not (f['caladas'] and agora - f['dito'] >= 60):
                return
            texto = f'painel: {nome} voltou a funcionar' + (f" (mais {f['caladas']} falhas iguais depois da última linha)" if f['caladas'] else '')
            f['avisada'] = False
        f['caladas'], f['dito'] = 0, agora
        self._dizer(texto)

    def _dizer(self, texto: str):
        try:
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {texto}", flush=True)
        except (OSError, ValueError):            # disco cheio: nem o log se grava, e isso não para quem ia dizer
            pass

    def _subir_difusao(self):
        def correr():
            try:
                self._difundir()
            except BaseException as exc:  # noqa: BLE001 — a thread acaba aqui; quem a sobe de novo é o `_vigiar_difusao`
                self._queda = nome_do_erro(exc)
                self._anotar_passo(NO_AR, exc)
        self._queda = ''
        self._difusao = threading.Thread(target=correr, daemon=True)
        self._difusao.start()

    def _vigiar_difusao(self):
        """Sobe de novo a difusão que morreu mesmo assim, no segundo seguinte, e deixa um alerta na página."""
        while True:
            time.sleep(1)
            if not self._difusao.is_alive():
                self._passo('subir de novo a thread que atualiza a página', self._religar_difusao)

    def _religar_difusao(self):
        queda, agora = self._queda, time.time()
        self._subir_difusao()                    # primeiro a página volta; depois se avisa
        self._anotar_passo(NO_AR)
        hora = time.strftime('%H:%M', time.localtime(agora))
        with self.trava:
            self.motor.alertar_do_painel(lambda n: (
                (f'A atualização da página parou às {hora}' if n == 1 else f'A atualização da página parou {n} vezes, a última às {hora},')
                + f' e o painel a religou sozinho. Motivo: {queda}. Se voltar a acontecer, avise o Gerente.'), agora)
            self.motor.seq += 1
        self.mudou.set()

    def carregar_horas_jira(self) -> bool:
        """Aplica o dados/horas.json quando ele muda (a pessoa das horas grava a soma do Jira ao apontar)."""
        caminho = os.path.join(self.dados, 'horas.json')
        try:
            marca = os.path.getmtime(caminho)
        except OSError:
            return False
        if marca == getattr(self, '_horas_marca', None):
            return False
        lido = ler_horas_jira(caminho)
        self._horas_marca = marca
        if not lido:
            return False
        with self.trava:
            self.motor.aplicar_horas_jira(*lido)
        self.mudou.set()
        return True

    def _horas(self):
        while True:
            try:
                self.carregar_horas_jira()
            except Exception as exc:  # noqa: BLE001
                print('erro nas horas do Jira:', exc, flush=True)
            try:
                self.carregar_liga()
            except Exception as exc:  # noqa: BLE001
                print('erro na liga:', exc, flush=True)
            time.sleep(30)

    # ------------------------------------------------------------ consumo de tokens
    def donos_antigos(self, dias: int = DIAS_CONSUMO) -> int:
        """Quem ocupava cada sessão/subagente nos dias que o reconstruir não reprocessa (de anteontem para trás):
        roda esses eventos num motor à parte e junta só a trilha de donos. Assim o ranking de 14 dias usa o mesmo
        roteamento do painel. Devolve quantas sessões/subagentes entraram."""
        hoje = datetime.now()
        eventos = []
        for n in range(dias, 1, -1):
            dia = hoje - timedelta(days=n)
            d = dia.strftime('%Y-%m-%d')
            for caminho in (os.path.join(self.dados, f'importado-{d}.jsonl'), self._arquivo_de(dia)):
                eventos += self._ler_tudo(caminho)
        if not eventos:
            return 0
        eventos.sort(key=lambda e: e.get('ts', ''))
        m = Motor(self.org, {}, retrato=self.motor.retrato, fora=self.motor.fora_do_quadro)
        m.esconder_teste = self.esconder_teste
        m.meta_subagente = self.metas
        reproduzir(m, eventos)
        with self.trava:
            novos = 0
            for k, tr in m.donos.items():
                if k not in self.motor.donos:
                    self.motor.donos[k] = tr
                    novos += 1
            for k, v in m.donos_info.items():
                self.motor.donos_info.setdefault(k, v)
            self.motor.gerente_sids |= m.gerente_sids
        return novos

    def atualizar_consumo(self, forcar: bool = False) -> bool:
        """Lê o que os transcripts ganharam e refaz o resumo. Sem novidade, refaz só a cada 2 min (virada do dia)."""
        novo = self.leitor.varrer()
        if not (novo or forcar or time.time() - self._consumo_ts > 120):
            return False
        with self.trava:
            atribuir = self.motor.atribuidor()
        res = agregar(self.leitor.registros(), atribuir, dias=DIAS_CONSUMO)
        por_card = res.pop('por_card')                     # minutos e custo de cada um em cada card: só a conta da entrega os usa
        texto = json.dumps(res, ensure_ascii=False, separators=(',', ':'))
        with self.trava:
            self.por_card = por_card
            self.motor.aplicar_consumo(res)
            self._consumo_json = texto
            self._consumo_res = res
        self._consumo_ts = time.time()
        self.mudou.set()
        try:
            self._guardar_consumo(texto)
        except OSError as exc:                 # disco cheio ou pasta sem escrita: a tela já tem o cálculo
            print('erro ao guardar o consumo:', exc, flush=True)
        return True

    def _guardar_consumo(self, texto: str):
        """O último cálculo em dados/consumo.json (só números, nomes e modelos), trocado de uma vez."""
        arq = os.path.join(self.dados, 'consumo.json')
        fd = os.open(arq + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(texto)
        sistema.trocar(arq + '.tmp', arq)

    def _consumo_guardado(self) -> dict | None:
        """O cálculo que o processo anterior guardou; None se não há ou se o arquivo não serve para a aba."""
        try:
            with open(os.path.join(self.dados, 'consumo.json'), encoding='utf-8') as fh:
                r = json.load(fh)
        except (OSError, ValueError):
            return None
        p = r.get('periodos') if isinstance(r, dict) else None
        serve = (isinstance(p, dict) and isinstance(r.get('por_dia'), list) and isinstance(r.get('gerado'), (int, float))
                 and r.get('dias') == DIAS_CONSUMO
                 and all(isinstance(p.get(k), dict) and p[k].get('resumo') for k in ('hoje', '7d', f'{DIAS_CONSUMO}d')))
        for x in [x for k in p for x in p[k].get('funcionarios') or []] if serve else []:      # o nome é o de agora
            x['nome'] = (self.motor.org.funcionarios.get(x.get('id')) or x).get('nome')
        return r if serve else None

    @staticmethod
    def _serve_a_ficha(r: dict | None) -> bool:
        return (r is not None and r.get('dia') == time.strftime('%Y-%m-%d') and isinstance(r.get('ultimo_modelo'), dict)
                and isinstance(r.get('func'), dict) and all(isinstance(x, dict) for x in r['func'].values()))

    def consumo_json(self) -> str:
        return self._consumo_json

    def _consumo(self):
        try:
            print('consumo: trilhas de dias antigos:', self.donos_antigos(), flush=True)
        except Exception as exc:  # noqa: BLE001
            print('erro nas trilhas antigas:', exc, flush=True)
        while True:
            try:
                self.atualizar_consumo()
            except Exception as exc:  # noqa: BLE001
                print('erro no consumo:', exc, flush=True)
            time.sleep(20)

    # ------------------------------------------------------------ Liga
    def carregar_liga(self, forcar: bool = False) -> bool:
        """Relê dados/xp/*.json, dados/xp-semanas.json e dados/xp-bonus.json (bônus da semana) quando mudam (ou na
        virada do dia) e refaz os rankings. Liga desativada: /api/liga responde {"ativa": false}."""
        if not self.org.liga['ativa']:
            if self._liga_marca != 'off':
                self._liga_marca = 'off'
                self._liga_json = json.dumps({'ativa': False})
                self.mudou.set()
                return True
            return False
        p = liga.pasta(self.dados)
        marcas = [self.motor.dia]
        for c in (p, os.path.join(self.dados, 'xp-semanas.json'), os.path.join(self.dados, 'xp-bonus.json'), rh.caminho(self.dados)):
            try:
                marcas.append(os.path.getmtime(c))
            except OSError:
                marcas.append(None)
        try:
            marcas += [os.path.getmtime(os.path.join(p, n)) for n in sorted(os.listdir(p))]
        except OSError:
            pass
        livro, metricas = rh.ler(self.dados) if rh.ligada(self.org) else None, None
        marcas.append(livro.fechado if livro is not None else '')
        if livro is not None and livro.inicio:             # a rotina sem card de hoje também muda a conta
            with self.trava:
                if self.motor.conta_desde is None:         # o livro não abria quando o painel subiu, e voltou a abrir
                    self.motor.conta_desde = livro.inicio
                metricas = self.motor.metricas_xp()
            marcas.append(sorted((f, m.get('rotinas'), m.get('rotinas_julgamento')) for f, m in metricas.items()
                                 if m.get('rotinas') or m.get('rotinas_julgamento')))
        if not forcar and marcas == self._liga_marca:
            return False
        self._liga_marca = marcas
        self._atualizar_quadro(livro)
        docs = liga.completar(liga.carregar(self.dados), self.org, livro, self.motor.dia, metricas)
        semanas = liga.carregar_semanas(self.dados)
        bonus = liga.carregar_bonus(self.dados)
        with self.trava:
            self.motor.aplicar_liga(docs, semanas, dia_ref=self.motor.dia, bonus=bonus, livro=livro)
            dia = self.motor.dia
        self._liga_json = json.dumps(liga.rankings(list(docs.values()), self.org, dia, semanas, bonus=bonus, livro=livro),
                                     ensure_ascii=False, separators=(',', ':'))
        self.mudou.set()
        return True

    @staticmethod
    def _quadro_de(livro) -> tuple:
        return (sorted(livro.saidas), sorted(c['novo'] for c in livro.contratacoes.values())) if livro else ()

    def _atualizar_quadro(self, livro):
        """Alguém saiu ou entrou (o livro do RH): o organograma é relido com o painel no ar, sem reiniciar."""
        quadro = self._quadro_de(livro)
        if quadro == self._quadro or livro is not None and livro.fechado:      # sem ler o livro, quem estava na sala fica
            return
        novo = Org(self.organograma, self.dados)
        with self.trava:
            self.org.__dict__.update(novo.__dict__)        # o motor e as threads guardam este mesmo objeto
            for fid in self.org.funcionarios:
                self.motor.rt.setdefault(fid, FuncRT())
            self.motor.seq += 1
        self._quadro = quadro

    def medida(self, pessoa: str, card: str) -> dict:
        """Os minutos de trabalho e o custo de uma pessoa num card, pelas transcrições; vazio se não dá para dizer."""
        m = ((self.por_card or {}).get(pessoa) or {}).get(card) or {}
        return {k: m[k] for k in ('minutos', 'custo') if (m.get(k) or 0) > 0}

    def liga_json(self) -> str:
        return self._liga_json

    def metricas_xp(self, dia: str | None = None) -> dict:
        """Base do XP de um dia: métricas do motor por funcionário + tokens do dia (consumo). Dia passado: o motor
        reprocessa só os eventos daquele dia num motor à parte."""
        dia = dia or self.motor.dia
        if dia == self.motor.dia:
            with self.trava:
                met = self.motor.metricas_xp()
        else:
            d = datetime.fromisoformat(dia)
            eventos = []
            for caminho in (os.path.join(self.dados, f'importado-{dia}.jsonl'), self._arquivo_de(d)):
                eventos += self._ler_tudo(caminho)
            eventos.sort(key=lambda e: e.get('ts', ''))
            m = Motor(self.org, {}, retrato=self.motor.retrato, fora=self.motor.fora_do_quadro)
            m.esconder_teste = self.esconder_teste
            m.meta_subagente = self.metas
            m.conta_desde = self.motor.conta_desde
            m.inicios |= self._inicios(d - timedelta(days=1))
            m._zerar_dia(d.replace(hour=12).timestamp())
            m.agora = d.replace(hour=23, minute=59).timestamp()
            reproduzir(m, eventos)
            met = m.metricas_xp()
        for fid, por_dia in (self._consumo_res.get('func_dia') or {}).items():
            if por_dia.get(dia):
                met.setdefault(fid, {})['tokens'] = por_dia[dia]
        return {'dia': dia, 'metricas': met, 'consumo_ok': bool(self._consumo_res)}

    def comecar_a_conta(self) -> float | None:
        """A conta por entrega vale de agora em diante. Livro que não se deixa gravar não impede o painel de subir."""
        try:
            return rh.comecar(self.dados).get('em')
        except OSError as exc:
            print(f'painel: o livro do RH ({rh.caminho(self.dados)}) não abriu: {exc}. A conta por entrega não começou.', file=sys.stderr, flush=True)
            return None

    def iniciar(self):
        if rh.ligada(self.org) and self.motor.conta_desde is None:
            self.motor.conta_desde = self.comecar_a_conta()
        self.reconstruir()
        self._subir_difusao()
        for alvo in (self._vigiar_difusao, self._seguir, self._prs, self._kb, self._ronda, self._relatorios, self._horas,
                     self._consumo, self._maquina):
            threading.Thread(target=alvo, daemon=True).start()


def onde_caiu(exc: ConnectionError):
    """O socket que caiu e a função da biblioteca que o usava: `readinto` (lendo) ou `write` (enviando)."""
    tb = exc.__traceback__
    while tb.tb_next:
        tb = tb.tb_next
    return getattr(tb.tb_frame.f_locals.get('self'), '_sock', None), tb.tb_frame.f_code.co_name


def fabricar_handler(emp: Empresa):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def handle(self):
            """O cliente fechar a conexão não é erro do painel (180 tracebacks num dia, todos disso). Fechou
            enquanto o servidor esperava ou lia um pedido (a aba que some, o keep-alive que acaba): nada a dizer. Fechou
            antes de receber a resposta: uma linha, sem traceback. A queda de qualquer outra conexão segue como erro."""
            try:
                super().handle()
            except ConnectionError as exc:
                conexao, passo = onde_caiu(exc)
                if conexao is not self.connection:
                    raise
                if passo != 'readinto':
                    self._dizer_queda(exc)

        def _dizer_queda(self, exc: OSError):
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} o cliente fechou a conexão antes da resposta: "
                  f"{self.command} {self.path.split('?')[0]!r} ({type(exc).__name__})", file=sys.stderr, flush=True)

        def _enviar(self, codigo: int, corpo: bytes, tipo: str, cache: str = 'no-store'):
            self.send_response(codigo)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(corpo)))
            self.send_header('Cache-Control', cache)
            self.end_headers()
            self.wfile.write(corpo)

        def _host_ok(self) -> bool:
            host = (self.headers.get('Host') or '').lower()
            return host in (f'127.0.0.1:{emp.porta}', f'localhost:{emp.porta}')

        def _json_resp(self, codigo: int, obj: dict | None):
            return self._enviar(codigo, json.dumps(obj, ensure_ascii=False).encode(), 'application/json; charset=utf-8')

        def do_POST(self):
            # lê o corpo antes de qualquer recusa: em HTTP/1.1 keep-alive o corpo não lido virava o começo da próxima
            # requisição da mesma conexão (a renovação do token depois do 403 recebia 501)
            try:
                declarado = max(int(self.headers.get('Content-Length') or 0), 0)
            except ValueError:
                declarado = 0
            bruto = self.rfile.read(min(declarado, 20000)) if declarado else b''
            if declarado > 20000:
                self.close_connection = True       # sobrou corpo no socket: não reaproveita a conexão
            if not self._host_ok():
                return self._enviar(403, b'host', 'text/plain')
            origem = self.headers.get('Origin') or ''
            if origem not in (f'http://127.0.0.1:{emp.porta}', f'http://localhost:{emp.porta}'):
                return self._enviar(403, b'origem', 'text/plain')
            if not secrets.compare_digest(self.headers.get('X-Empresa-Token') or '', emp.token):
                return self._enviar(403, b'token', 'text/plain')
            caminho = self.path.split('?')[0]
            if caminho not in ('/api/responder', '/api/despachar', '/api/alertas'):
                return self._enviar(404, b'nao encontrado', 'text/plain')
            try:
                corpo = json.loads(bruto or b'{}')
            except ValueError:
                return self._json_resp(400, {'erro': 'json inválido'})
            if caminho == '/api/alertas':
                return self._resolver_alertas(corpo)
            card = str(corpo.get('card') or '').upper()
            if card and (len(card) > 30 or not emp.org.eh_card(card)):
                return self._json_resp(400, {'erro': 'card inválido'})
            if caminho == '/api/despachar':
                return self._despachar(card, bool(corpo.get('flow')))
            sid, texto = str(corpo.get('sid', '')), str(corpo.get('texto', '')).strip()
            if corpo.get('descartar'):
                return self._descartar(card if corpo.get('pergunta') else None, sid, corpo.get('pergunta_ts'))
            if corpo.get('pergunta') and card and texto:
                return self._responder_pergunta(card, texto)
            if not sid or not texto:
                return self._json_resp(400, {'erro': 'sid e texto são obrigatórios'})
            with emp.trava:
                g = emp.motor.gerente()
                if g and g['sid'] == sid:
                    # Gerente: vai para a fila dele e chega no próximo ouvinte, mesmo que agora esteja ocupado
                    # a caixa diz o que o texto é: um recado nunca responde, e uma resposta é só à pergunta que ele leu.
                    # A página aberta antes disso não diz nada: vale a pergunta que está de pé agora
                    recado = bool(corpo.get('recado'))
                    if not recado and corpo.get('pergunta_ts') is not None and corpo['pergunta_ts'] != g.get('pergunta_ts'):
                        return self._json_resp(409, {'erro': 'Essa pergunta do Gerente não espera mais resposta.'})
                    qual = {'pergunta_ts': None if recado else g.get('pergunta_ts')}
                    return self._para_a_fila({'sid': sid, 'card': None, 'texto': texto[:4000], 'pergunta': None if recado else g.get('pergunta'), **qual}, g,
                                             {**qual, **({'card': card} if card else {})})
                w = emp.motor.workers.get(f's:{sid}')
                if g is None and sid in emp.motor.gerente_sids:
                    return self._json_resp(409, {'erro': 'Nenhum Gerente aberto agora.'})
                if w is None or w.parado_em is None or w.encerrada:
                    return self._json_resp(409, {'erro': 'essa sessão não está esperando resposta (respondida pelo terminal ou fechada)'})
                if w.ouvindo_ate < time.time():
                    return self._json_resp(409, {'erro': 'essa sessão não está ouvindo o dashboard; responda pelo terminal'})
                emp.respostas.setdefault(sid, []).append({'texto': texto[:4000], 'ts': time.time()})
                emp.guardar()
            from empresa import gravar                     # registra o fato (sem o texto) no feed
            gravar(dict({'ts': agora_iso(), 'ev': 'empresa', 'op': 'resposta', 'sid': sid}, **({'card': card} if card else {})), emp.dados)
            return self._json_resp(200, {'ok': True})

        def _responder_pergunta(self, card: str, texto: str):
            """Resposta do CEO a um card de "Perguntas para você": vai para a fila do Gerente, como as outras respostas
            do painel, com a chave e a pergunta na frente ("Resposta digitada no painel à sua pergunta "EST-nn · …"")."""
            with emp.trava:
                p = next((x for x in emp._perguntas() if x['card'] == card), None)
                if p is None:
                    return self._json_resp(404, {'erro': f'{card} não está em "Perguntas para você"'})
                g = emp.motor.gerente()
                if g is None:
                    return self._json_resp(409, {'erro': 'nenhum Gerente aberto para receber a resposta: abra a operação '
                                                         '(/estudio operar) ou responda no card do Trello'})
                return self._para_a_fila({'sid': g['sid'], 'card': card, 'texto': texto[:4000], 'pergunta': f'{card} · {p["titulo"]}'},
                                         g, {'card': card, 'pergunta': True})

        def _para_a_fila(self, item: dict, g: dict, evento: dict):
            """Guarda a resposta ao Gerente e diz a verdade a quem respondeu: `recebe` é falso quando não há quem a leve.
            Chame com a trava."""
            from empresa import gravar
            ninguem = {} if g['escuta'] else {'ninguem': True}
            try:
                emp.por_na_fila(dict(item, ts=time.time(), **ninguem))
            except OSError as exc:
                return self._json_resp(500, {'erro': f'não consegui guardar a resposta ({type(exc).__name__}): responda no chat do Gerente'})
            # o motor lê o evento pelo arquivo (sem id: processar aqui duplicaria o feed); o texto não vai nele
            gravar({'ts': agora_iso(), 'ev': 'empresa', 'op': 'resposta_fila', 'sid': g['sid'], **evento, **ninguem}, emp.dados)
            emp.motor.seq += 1                           # a tela passa a dizer em que pé está a resposta
            emp.mudou.set()
            return self._json_resp(200, {'ok': True, 'ouvindo': g['ouvindo'], 'recebe': g['escuta'], 'gerente': g['nome']})

        def _descartar(self, card: str | None, sid: str, pergunta_ts: float | None = None):
            """O CEO apaga a resposta que ninguém recebeu (já respondeu no chat ou no card): ela não chega mais tarde."""
            with emp.trava:
                if emp.gerente_recebendo():
                    return self._json_resp(409, {'erro': 'a resposta já está indo para o Gerente'})
                na_caixa = None if card or pergunta_ts is not None else emp.guardada_na_conversa()        # o texto que a tela mostra, de que sessão for
                emp.fila = [x for x in emp.fila if x is not na_caixa and not (x.get('ninguem') and emp._mesma(x, {'card': card, 'sid': sid, 'pergunta_ts': pergunta_ts}))]
                emp.guardar()
                emp.motor.seq += 1
                emp.mudou.set()
            return self._json_resp(200, {'ok': True})

        def _resolver_alertas(self, corpo: dict):
            """o CEO marca alertas como resolvidos; o evento persiste e o replay não os traz de volta."""
            todos = bool(corpo.get('todos'))
            chaves = [str(c)[:120] for c in (corpo.get('chaves') or [])][:200]
            if not todos and not chaves:
                return self._json_resp(400, {'erro': 'chaves ou todos'})
            from empresa import gravar
            with emp.trava:
                if todos:
                    chaves = [a['chave'] for a in emp.motor.lista_alertas()]   # só os que existem agora
                ev = {'ts': agora_iso(), 'ev': 'empresa', 'op': 'alerta_resolvido', 'chaves': chaves}
                gravar(ev, emp.dados)
                emp.motor.processar(ev)                  # idempotente: o replay do arquivo não muda nada
                emp.motor.seq += 1
                emp.mudou.set()
                restantes = len(emp.motor.alertas)
            return self._json_resp(200, {'ok': True, 'resolvidos': len(chaves), 'restantes': restantes})

        def _despachar(self, card: str, flow: bool):
            """Despacho do painel para o Gerente: entra na fila dele e é entregue no próximo ouvinte (mesmo ocupado)."""
            if not card:
                return self._json_resp(400, {'erro': 'card é obrigatório'})
            from empresa import gravar
            with emp.trava:
                g = emp.motor.gerente()
                if g is None:
                    return self._json_resp(409, {'erro': 'nenhum Gerente aberto: rode claude "/empresa operar" ou use Copiar comando'})
                if any(d['card'] == card for d in g['fila']):
                    return self._json_resp(200, {'ok': True, 'ja_na_fila': True, 'ouvindo': g['ouvindo'], 'recebe': g['escuta'], 'gerente': g['nome']})
                ev = {'ts': agora_iso(), 'ev': 'empresa', 'op': 'despacho', 'id': secrets.token_hex(6), 'card': card,
                      'sid': g['sid'], **({'flow': True} if flow else {}), **({} if g['escuta'] else {'ninguem': True})}
                gravar(ev, emp.dados)
                emp.motor.processar(ev)               # já na fila; o replay do arquivo não duplica (mesmo id)
                emp.mudou.set()
            return self._json_resp(200, {'ok': True, 'ouvindo': g['ouvindo'], 'recebe': g['escuta'], 'gerente': g['nome']})

        def _fila_do_gerente(self, sid: str):
            """Fila do Gerente para o ouvinte que acabou de consultar (a sessão está parada esperando): o que enviar e o
            que fazer quando chegar. Nada sai da fila aqui; None se ela está vazia."""
            itens = [d for d in emp.motor.despachos_para(sid) if d['id'] not in emp.entregues]
            textos = emp.para_o_gerente(sid)
            if not itens and not textos:
                return None
            partes = []
            for r in textos:
                partes.append(f'{emp.rotulo(r, sid)}:\n{r["texto"]}')
            if itens:
                partes.append(emp.motor.texto_despacho(itens))

            def chegou():
                emp.motor.ouvintes.add(sid)                      # recebeu: há quem leve o próximo a ela
                emp.entregues.update(d['id'] for d in itens)
                if textos:
                    emp.fila = [x for x in emp.fila if not any(x is y for y in textos)]      # a que entrou durante a entrega fica
                    emp.respondidas.update({x['card']: x['ts'] for x in textos if x.get('card')})
                    if any(not x.get('card') for x in textos):
                        emp.entregue_em[sid] = time.time()       # a caixa diz que o Gerente recebeu
                    emp.guardar()
                    for x in textos:                             # na conversa, só o que chegou, com a hora em que foi escrito
                        try:
                            conversa.gravar(emp.dados, 'dono', x['texto'], sid, x['ts'], 'painel', x.get('pergunta') or '')
                        except OSError as exc:
                            print(f'conversa: não gravei o recado entregue ({type(exc).__name__})', flush=True)
                from empresa import gravar
                ev = {'ts': agora_iso(), 'ev': 'empresa', 'op': 'resposta', 'sid': sid, 'entrega': True}
                if textos:
                    ev['respostas'] = len(textos)
                    if recados := sum(1 for x in textos if emp.rotulo(x, sid).startswith('Recado')):
                        ev['recados'] = recados
                    if ts := [x['pergunta_ts'] for x in textos if x.get('pergunta_ts') and x['sid'] == sid]:
                        ev['perguntas_ts'] = ts                  # as do terminal que estas respostas respondem
                if itens:
                    ev.update(card=itens[0]['card'], despachos=[d['id'] for d in itens])
                gravar(ev, emp.dados)
            return {'estado': 'respondido', 'tipo': 'despacho' if itens and not textos else 'fila', 'texto': '\n\n'.join(partes)}, chegou

        def _respostas_da_sessao(self, sid: str, desde: float):
            """O mesmo para as respostas a uma sessão que não é a do Gerente: só as dadas depois de `desde`."""
            todas = list(emp.respostas.get(sid, []))
            novas = [r for r in todas if r['ts'] >= desde]
            if not novas:
                return None

            def chegou():                                        # as de antes de `desde` eram de uma pergunta que já passou
                del emp.respostas[sid][:len(todas)]              # a que entrou durante a entrega fica para a próxima
                emp.guardar()
            return {'estado': 'respondido', 'texto': '\n\n'.join(r['texto'] for r in novas)}, chegou

        def _enviar_e_saber(self, obj: dict) -> bool:
            """Envia e só volta quando sabe se chegou. Envio sem erro não prova nada: com o cliente que já fechou,
            o sistema aceita os bytes. O que prova é a conexão: antes de enviar, ela não pode ter acabado; depois, o
            cliente a fecha limpa (ou manda o próximo pedido) se leu tudo, e o sistema a corta se sobrou byte sem ler,
            mesmo com o processo morto. Vai num envio só: em dois, quem morre entre o cabeçalho e o corpo parece ter lido.
            O que isto não vê: a queda no instante entre o olhar e o envio, e o ouvinte que leu tudo e morreu antes de usar."""
            pacote, saida = io.BytesIO(), self.wfile
            self.wfile = pacote
            try:
                self._json_resp(200, obj)
            finally:
                self.wfile = saida
            try:
                try:
                    if self.connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b'':
                        raise ConnectionAbortedError('fechada antes do envio')
                except BlockingIOError:
                    pass                                         # aberta e calada: é o ouvinte esperando
                self.wfile.write(pacote.getvalue())
                if self.close_connection:
                    self.connection.shutdown(socket.SHUT_WR)     # quem lê até o fim da conexão também termina
                self.rfile.peek(1)
                return True
            except OSError as exc:                               # OSError: o shutdown de uma conexão já cortada dá ENOTCONN
                self.close_connection = True
                self._dizer_queda(exc)
                return False

        def _resposta(self, sid: str, desde: float):
            """O ouvinte de uma sessão consulta: a resposta do CEO só sai da memória depois de chegar a ele, e enquanto
            está a caminho de um ouvinte nenhum outro a recebe."""
            vez = self.headers.get('X-Empresa-Vez') or ''
            if not prova_do_painel.consulta_vale(emp.chave_ouvinte, sid, self.headers):
                return self._json_resp(403, {'erro': 'só o gancho de resposta deste estúdio consulta aqui'})      # não é o ouvinte: nem recebe, nem conta como um
            with emp.trava:
                # o fim da entrega no ar decide esta consulta: chegou, não há o que repetir; não chegou, vai agora
                livre = emp.entrega_acabou.wait_for(lambda: sid not in emp.em_entrega and not (sid == emp.motor.gerente_sid and emp.gerente_recebendo()),
                                                    emp.espera_entrega)
                entrega = self._respostas_da_sessao(sid, desde) if livre else None
                estado = 'respondido' if entrega else emp.motor.situacao_resposta(sid, desde)
                if livre and estado == 'esperando':
                    entrega = self._fila_do_gerente(sid)
                if entrega:
                    emp.em_entrega.add(sid)
                elif estado == 'esperando':
                    novo = sid not in emp.motor.ouvintes
                    if emp.motor.ouvir(sid, time.time()):
                        emp.mudou.set()
                    if novo and sid in emp.motor.ouvintes:
                        emp.guardar()                            # depois de um reinício, o painel ainda sabe que ela escuta
            if not entrega:
                return self._json_resp(200, prova_do_painel.assinar(emp.chave_ouvinte, sid, vez, {'estado': estado}))
            obj, ao_chegar = entrega
            chegou = False
            try:
                chegou = self._enviar_e_saber(prova_do_painel.assinar(emp.chave_ouvinte, sid, vez, obj))
            finally:
                with emp.trava:
                    emp.em_entrega.discard(sid)
                    emp.entrega_acabou.notify_all()
                    if chegou:
                        ao_chegar()

        def do_GET(self):
            if not self._host_ok():
                return self._enviar(403, b'host', 'text/plain')
            caminho = self.path.split('?')[0]
            if caminho == '/api/token':                 # a página renova o token depois de um restart do serviço
                if (self.headers.get('Sec-Fetch-Site') or 'same-origin') != 'same-origin':
                    return self._enviar(403, b'origem', 'text/plain')
                return self._json_resp(200, {'token': emp.token})
            if caminho == '/api/guardadas':             # o texto das respostas que ninguém recebeu, só para a página
                if not secrets.compare_digest(self.headers.get('X-Empresa-Token') or '', emp.token):
                    return self._enviar(403, b'token', 'text/plain')
                with emp.trava:
                    conversa = emp.guardada_na_conversa()
                    d = {'perguntas': {} if emp.motor.gerente_escuta() else {x['card']: x['texto'] for x in emp.fila if x.get('card')},
                         'sessoes': {emp.motor.gerente_sid: conversa['texto']} if conversa and emp.motor.gerente_sid else {},
                         'respostas': [{'pergunta_ts': x['pergunta_ts'], 'texto': x['texto']} for x in emp.respostas_na_conversa()]}
                return self._json_resp(200, d)
            if caminho == '/api/conversa':
                if not secrets.compare_digest(self.headers.get('X-Empresa-Token') or '', emp.token):
                    return self._enviar(403, b'token', 'text/plain')
                qs = parse_qs(urlparse(self.path).query)
                n = (qs.get('n') or ['200'])[0]
                with emp.trava:
                    d = emp.conversa.pagina((qs.get('antes') or [''])[0], min(500, max(1, int(n))) if n.isdigit() else 200)
                return self._json_resp(200, d)
            if caminho == '/api/resposta':
                qs = parse_qs(urlparse(self.path).query)
                return self._resposta((qs.get('sid') or [''])[0], float((qs.get('desde') or ['0'])[0] or 0))
            if caminho in ('/api/relatorio', '/api/relatorio.md'):
                dia = (parse_qs(urlparse(self.path).query).get('dia') or [''])[0]
                r = emp.relatorio(dia)
                if r is None:
                    return self._json_resp(404, {'erro': 'sem relatório para esse dia'})
                if caminho.endswith('.md'):
                    return self._enviar(200, relatorio_md(r).encode(), 'text/markdown; charset=utf-8')
                return self._json_resp(200, r)
            if caminho == '/api/passagem':
                return self._json_resp(200, emp.passagem())      # `null` sem nenhuma: não é erro da página
            if caminho == '/api/relatorios':
                return self._json_resp(200, {'dias': emp.dias_com_relatorio()})
            if caminho == '/api/liga':
                return self._enviar(200, emp.liga_json().encode(), 'application/json; charset=utf-8')
            if caminho == '/api/xp/base':
                dia = (parse_qs(urlparse(self.path).query).get('dia') or [None])[0]
                if dia and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', dia):
                    return self._json_resp(400, {'erro': 'dia no formato AAAA-MM-DD'})
                return self._json_resp(200, emp.metricas_xp(dia))
            if caminho == '/api/xp/medida':
                qs = parse_qs(urlparse(self.path).query)
                return self._json_resp(200, emp.medida((qs.get('pessoa') or [''])[0], (qs.get('card') or [''])[0].upper()))
            if caminho == '/api/consumo':
                return self._enviar(200, emp.consumo_json().encode(), 'application/json; charset=utf-8')
            if caminho == '/api/estado':
                return self._enviar(200, emp.ultimo_estado().encode(), 'application/json; charset=utf-8')
            if caminho == '/api/sessao':                # o card em que uma sessão está (gancho da retomada); vale
                sid = (parse_qs(urlparse(self.path).query).get('sid') or [''])[0]     # também para sessão já fechada
                with emp.trava:
                    w = emp.motor.workers.get(f's:{sid}')
                    card = w.card if w is not None else None
                return self._json_resp(200, {'sid': sid, 'card': card})
            if caminho == '/api/saude':
                corpo = json.dumps({'ok': True, 'ultimo_evento': emp.motor.ultimo_evento,
                                    'clientes': len(emp.clientes), 'seq': emp.motor.seq}).encode()
                return self._enviar(200, corpo, 'application/json')
            if caminho == '/api/stream':
                return self._stream()
            if caminho.startswith('/tema/'):
                achado = emp.arquivo_do_tema(caminho[len('/tema/'):])
                if not achado:
                    return self._enviar(404, b'nao encontrado', 'text/plain')
                with open(achado[0], 'rb') as fh:
                    return self._enviar(200, fh.read(), achado[1])
            if caminho.startswith('/mockups/'):
                return self._mockup(unquote(caminho[len('/mockups/'):]))
            if caminho in ('/', ''):
                caminho = '/index.html'
            arquivo = os.path.normpath(os.path.join(RAIZ, 'dashboard', caminho.lstrip('/')))
            if not arquivo.startswith(os.path.join(RAIZ, 'dashboard')) or not os.path.isfile(arquivo):
                return self._enviar(404, b'nao encontrado', 'text/plain')
            with open(arquivo, 'rb') as fh:
                corpo = fh.read()
            if arquivo.endswith('index.html'):
                corpo = emp.com_tema(corpo.replace(b'__EMPRESA_TOKEN__', emp.token.encode()))
            return self._enviar(200, corpo, TIPOS.get(os.path.splitext(arquivo)[1], 'application/octet-stream'))

        def _mockup(self, rel: str):
            achado = emp.arquivo_de_mockup(rel)
            try:
                fh = open(achado[0], 'rb') if achado else None
            except OSError:
                fh = None
            if fh is None:
                return self._enviar(404, NAO_ENCONTRADO, 'text/html; charset=utf-8')
            with fh:
                total = os.fstat(fh.fileno()).st_size
                ini, fim, codigo = 0, total - 1, 200
                # um pedaço só (bytes=a-b, a- ou -n): sem isso o Safari não toca e o Chrome não avança. O resto vai inteiro
                m = re.fullmatch(r'bytes=(\d*)-(\d*)', (self.headers.get('Range') or '').strip())
                if m and (m[1] or m[2]) and not (m[1] and m[2] and int(m[1]) > int(m[2])):
                    ini, fim = (int(m[1]), min(int(m[2] or total), total - 1)) if m[1] else (max(0, total - int(m[2])), total - 1)
                    codigo = 206 if ini <= fim else 416
                self.send_response(codigo)
                self.send_header('Content-Type', achado[2])
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Security-Policy', ISOLADA)
                if codigo != 200:
                    self.send_header('Content-Range', f'bytes {ini}-{fim}/{total}' if codigo == 206 else f'bytes */{total}')
                falta = fim - ini + 1 if codigo != 416 else 0
                self.send_header('Content-Length', str(falta))
                self.end_headers()
                fh.seek(ini)
                while falta > 0 and (parte := fh.read(min(falta, 1 << 18))):
                    self.wfile.write(parte)
                    falta -= len(parte)
                if falta:
                    self.close_connection = True             # o arquivo encolheu no meio: esta conexão não serve mais

        def _stream(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'keep-alive')
            self.end_headers()
            q: queue.Queue = queue.Queue(maxsize=4)
            emp.clientes.append(q)
            try:
                self.wfile.write(f'retry: 1500\nevent: estado\ndata: {emp.ultimo_estado()}\n\n'.encode())
                self.wfile.flush()
                while True:
                    try:
                        dados = q.get(timeout=15)
                        while not q.empty():           # junta rajadas: manda só o mais novo
                            dados = q.get_nowait()
                        self.wfile.write(f'event: estado\ndata: {dados}\n\n'.encode())
                    except queue.Empty:
                        self.wfile.write(b': batimento\n\n')
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                if q in emp.clientes:
                    emp.clientes.remove(q)

    return Handler


def servir(porta: int, dados: str, organograma: str):
    emp = Empresa(dados, organograma, esconder_teste=True)   # sid teste-* nunca chega ao CEO
    emp.porta = porta
    emp.iniciar()
    srv = ThreadingHTTPServer(('127.0.0.1', porta), fabricar_handler(emp))
    srv.daemon_threads = True
    print(f'empresa no ar: http://127.0.0.1:{porta}  (dados: {dados})', flush=True)
    srv.serve_forever()

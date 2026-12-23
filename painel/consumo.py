"""Consumo de tokens da empresa.

Fonte: os transcripts do Claude Code (`~/.claude/projects/<projeto>/<sid>.jsonl` e
`<projeto>/<sid>/subagents/agent-<aid>.jsonl`). Cada mensagem do assistente traz `message.model` e
`message.usage` (entrada, saída, escrita e leitura de cache): é a contagem que a API devolveu, não uma
estimativa. Estimado é só o custo em US$, pela tabela de preço abaixo.

O leitor nunca guarda o texto: de cada linha do assistente sobram a hora, o modelo, o esforço (`effort`, que o Claude
Code grava na própria linha) e os números. A leitura é incremental (offset por arquivo); uma mensagem que aparece em
várias linhas (uma por bloco do stream) conta uma vez, pela última linha. Quem gastou vem do roteamento do painel
(`Motor.atribuidor`). O que o painel não viu nascer (sessão de fora da casa e os subagentes dela) entra no total da
máquina e fica separado, em `fora`: não é de nenhum funcionário.
"""

from __future__ import annotations

import glob
import json
import os
import re
import time
from datetime import datetime, timedelta

import textos

DIAS = 14
# Tempo de trabalho de uma entrega: do começo de uma chamada à seguinte, até 5 min. Depois de um comando que só espera
# (trava, fila, suíte, captura, um sleep de 10 s ou mais, um laço que dorme) e depois do fim de um turno, não conta. O `sleep 0`
# e a palavra `while` num programa não apagam o tempo de um comando de trabalho. Também não conta a pausa até a pessoa ser chamada
# de novo: depois do relatório, de uma queda ou de uma interrupção; nem a espera por outra pessoa (`SO_ESPERA`).
RX_ESPERA = re.compile(r'trava pegar|--espera|estudio suite|estudio captura|(?:^|[\s;&|(])sleep\s+(?:["\']?\$|\d{2,})'
                       r'|\b(?:for|until|while)\b.*\bsleep\s+(?:["\']?\$|[\d.]*[1-9])', re.S)
SO_ESPERA = {'SubagentHandback', 'Agent', 'AskUserQuestion'}       # entregou o relatório; espera um subagente; espera uma resposta
TETO_DO_PASSO = 300
# US$ por milhão de tokens: entrada, saída, escrita de cache 5 min, escrita de cache 1 h, leitura de cache.
# Tabela de referência da API da Anthropic (confira os preços atuais antes de usar os valores). Escrita de cache = 1,25× (5 min) e 2× (1 h)
# a entrada. O Haiku 5.5 cobra mais acima de 100 mil tokens de prompt; aqui vale a faixa de baixo.
PRECOS = {
    'claude-opus-5-6': (4.00, 20.00, 5.00, 8.00, 0.20),
    'claude-sonnet-5-6': (2.00, 10.00, 2.50, 4.00, 0.10),
    'claude-opus-5-5': (4.00, 20.00, 5.00, 8.00, 0.20),
    'claude-sonnet-5-5': (2.00, 10.00, 2.50, 4.00, 0.10),
    'claude-haiku-5-5': (0.10, 0.50, 0.125, 0.20, 0.01),
    'claude-fable-5-2': (8.00, 40.00, 10.00, 16.00, 0.20),
}
CAMPOS = ('entrada', 'saida', 'cache_escrita_5m', 'cache_escrita_1h', 'cache_leitura')


def custo(r: dict) -> float | None:
    """Custo estimado em US$ de um registro (ou soma) de um modelo; None se o modelo não está na tabela."""
    p = PRECOS.get(r.get('modelo') or '')
    if p is None:
        return None
    return sum(r.get(c, 0) * preco for c, preco in zip(CAMPOS, p)) / 1_000_000


def _epoch(ts: str | None) -> float:
    try:
        return datetime.fromisoformat(str(ts).replace('Z', '+00:00')).timestamp()
    except (TypeError, ValueError):
        return 0.0


def registro_da_linha(linha: bytes) -> tuple[str, dict] | None:
    """(id da mensagem, registro) de uma linha do assistente com usage; None para o resto. Sem texto."""
    if b'"usage"' not in linha or b'"assistant"' not in linha:
        return None
    try:
        d = json.loads(linha)
    except ValueError:
        return None
    if not isinstance(d, dict) or d.get('type') != 'assistant':
        return None
    msg = d.get('message') or {}
    u = msg.get('usage') or {}
    modelo = msg.get('model') or ''
    if not u or not modelo or modelo.startswith('<'):          # <synthetic>: erro local, não houve chamada
        return None
    cw = int(u.get('cache_creation_input_tokens') or 0)
    cc = u.get('cache_creation') or {}
    cw1 = int(cc.get('ephemeral_1h_input_tokens') or 0) if isinstance(cc, dict) else 0
    cw1 = min(cw1, cw)
    reg = {'t': _epoch(d.get('timestamp')), 'modelo': modelo,
           'entrada': int(u.get('input_tokens') or 0), 'saida': int(u.get('output_tokens') or 0),
           'cache_escrita_5m': cw - cw1, 'cache_escrita_1h': cw1,
           'cache_leitura': int(u.get('cache_read_input_tokens') or 0)}
    if isinstance(d.get('effort'), str):          # o esforço com que a chamada rodou; harness antigo não o grava
        reg['esforco'] = d['effort']
    for b in msg['content'] if isinstance(msg.get('content'), list) else ():       # só dois sins: continua? é espera?
        if isinstance(b, dict) and b.get('type') == 'tool_use':
            reg['segue'] = True
            comando = b['input'].get('command') if isinstance(b.get('input'), dict) else None
            if b.get('name') in SO_ESPERA or RX_ESPERA.search(str(comando or '')):
                reg['espera'] = True
    return str(msg.get('id') or d.get('requestId') or d.get('uuid') or reg['t']), reg


def nova_rodada(linha: bytes) -> bool:
    """A linha chama a pessoa de novo (pedido, recado, aviso) ou a interrompe? Quem estava no meio de um passo tinha parado.

    O resultado de ferramenta, o texto de uma skill (`isMeta` sem `origin`) e o resumo da compactação chegam no meio da rodada."""
    if b'"user"' not in linha or b'"tool_result"' in linha:
        return False
    try:
        d = json.loads(linha)
    except ValueError:
        return False
    return (isinstance(d, dict) and d.get('type') == 'user' and not d.get('isCompactSummary')
            and bool(d.get('origin') or not d.get('isMeta')))


class Arquivo:
    __slots__ = ('caminho', 'sid', 'aid', 'meta', 'offset', 'resto', 'msgs')

    def __init__(self, caminho: str, sid: str, aid: str | None):
        self.caminho, self.sid, self.aid = caminho, sid, aid
        self.meta: dict | None = None if aid else {}
        self.offset, self.resto = 0, b''
        self.msgs: dict[str, dict] = {}


class Leitor:
    """Acompanha os transcripts dos últimos `dias` dias, lendo só o que cresceu desde a última varredura."""

    def __init__(self, raiz: str, dias: int = DIAS, ignorar=None):
        self.raiz = os.path.expanduser(raiz)
        self.dias = dias
        self.ignorar = ignorar or (lambda sid: False)
        self.arquivos: dict[str, Arquivo] = {}

    def _achar(self) -> list[tuple[str, str, str | None]]:
        out = []
        for c in glob.glob(os.path.join(self.raiz, '*', '*.jsonl')):
            out.append((c, os.path.basename(c)[:-6], None))
        for c in glob.glob(os.path.join(self.raiz, '*', '*', 'subagents', 'agent-*.jsonl')):
            out.append((c, os.path.basename(os.path.dirname(os.path.dirname(c))), os.path.basename(c)[6:-6]))
        return out

    def varrer(self, agora: float | None = None) -> bool:
        """Lê o que é novo. Devolve True se entrou algum registro."""
        limite = (agora or time.time()) - (self.dias + 1) * 86400
        mudou = False
        for caminho, sid, aid in self._achar():
            if self.ignorar(sid):
                continue
            try:
                st = os.stat(caminho)
            except OSError:
                continue
            arq = self.arquivos.get(caminho)
            if arq is None:
                if st.st_mtime < limite:
                    continue
                arq = self.arquivos[caminho] = Arquivo(caminho, sid, aid)
            if arq.meta is None:
                arq.meta = self._meta(caminho)
            if st.st_size < arq.offset:                 # arquivo reescrito: começa de novo
                arq.offset, arq.resto, arq.msgs = 0, b'', {}
            if st.st_size > arq.offset:
                mudou = self._ler(arq, st.st_size) or mudou
        return mudou

    @staticmethod
    def _meta(caminho: str) -> dict | None:
        """description/agentType/model do subagente (o .meta.json ao lado). None enquanto não existe."""
        try:
            with open(caminho[:-6] + '.meta.json', encoding='utf-8') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        return {k: d.get(k) for k in ('agentType', 'description', 'model', 'effort') if d.get(k) is not None}

    def _ler(self, arq: Arquivo, tam: int) -> bool:
        with open(arq.caminho, 'rb') as fh:
            fh.seek(arq.offset)
            bloco = fh.read(tam - arq.offset)
        arq.offset = tam
        linhas = (arq.resto + bloco).split(b'\n')
        arq.resto = linhas.pop()
        novo = False
        for linha in linhas:
            r = registro_da_linha(linha)
            if r:
                antes = arq.msgs.get(r[0]) or {}        # uma linha por bloco: o que uma delas disse vale para a mensagem
                arq.msgs[r[0]] = dict({k: True for k in ('segue', 'espera') if antes.get(k)}, **r[1])
                novo = True
            elif arq.msgs and nova_rodada(linha):
                arq.msgs[next(reversed(arq.msgs))]['espera'] = True
        return novo

    def registros(self):
        """Cada chamada à API: t, modelo, os 5 campos de tokens, sid, aid e o meta do subagente."""
        for arq in self.arquivos.values():
            for r in arq.msgs.values():
                yield dict(r, sid=arq.sid, aid=arq.aid, meta=arq.meta or {})


def _soma() -> dict:
    return {'entrada': 0, 'saida': 0, 'cache_escrita': 0, 'cache_leitura': 0, 'total': 0, 'custo': 0.0, 'chamadas': 0}


def _somar(s: dict, r: dict, c: float | None):
    cw = r['cache_escrita_5m'] + r['cache_escrita_1h']
    s['entrada'] += r['entrada']
    s['saida'] += r['saida']
    s['cache_escrita'] += cw
    s['cache_leitura'] += r['cache_leitura']
    s['total'] += r['entrada'] + r['saida'] + cw + r['cache_leitura']
    s['custo'] += c or 0.0
    s['chamadas'] += 1


def _fechar(s: dict) -> dict:
    s['custo'] = round(s['custo'], 4)
    return s


def _lista(d: dict, chave: str) -> list[dict]:
    out = [dict(_fechar(v), **{chave: k}) for k, v in d.items()]
    out.sort(key=lambda x: -x['total'])
    return out


def agregar(registros, atribuir, agora: float | None = None, dias: int = DIAS) -> dict:
    """Soma o consumo por dia, funcionário, modelo, rotina e card, para os períodos hoje, 7d e 14d (`dias`).

    `atribuir(sid, aid, meta, t)` devolve {func, nome, setor, rotina, card, gerente, estudio} (Motor.atribuidor).

    Com `estudio` falso, o registro é de fora da casa: conta no total da máquina (`resumo`, `por_dia`, `modelos`) e
    em `fora` (com quantas sessões e subagentes) e `origem.fora`, e não entra em funcionário, rotina nem card. Assim
    `resumo.total` = soma de `funcionarios` + `fora.total`. Atribuidor que não diz `estudio` vale como da casa.
    """
    agora = agora or time.time()
    hoje = datetime.fromtimestamp(agora).date()
    nomes_dias = [(hoje - timedelta(days=i)).isoformat() for i in range(dias - 1, -1, -1)]
    periodos = {'hoje': nomes_dias[-1:], '7d': nomes_dias[-7:], f'{dias}d': nomes_dias}
    ini = {p: ds[0] for p, ds in periodos.items()}
    por_dia = {d: {'total': 0, 'custo': 0.0, 'chamadas': 0, 'modelos': {}, 'fora': 0} for d in nomes_dias}
    P = {p: {'resumo': _soma(), 'func': {}, 'modelo': {}, 'rotina': {}, 'card': {}, 'origem': {},
             'subs': set(), 'subs_modelo': {}, 'sess_modelo': {}, 'subs_total': 0,
             'fora': _soma(), 'fora_subs': set(), 'fora_sess': set()} for p in periodos}
    info: dict[str, dict] = {}
    func_ult: dict[str, tuple] = {}                     # funcionário -> (hora, modelo, esforço) da última chamada
    func_ult_sub: dict[str, tuple] = {}                 # só subagentes (a delegação tem modelo; a sessão não)
    func_dia: dict[str, dict[str, int]] = {}            # tokens por funcionário e dia (XP do dia)
    chave_ult: dict[str, tuple] = {}                    # sessão ou subagente -> (hora, modelo, esforço)
    cache: dict[tuple, dict] = {}
    por_card: dict[str, dict] = {}                      # funcionário -> card -> minutos de trabalho e custo
    passo: dict[str, tuple] = {}                        # sessão ou subagente -> (hora, de quem, card) da chamada que segue
    for r in registros:
        dia = datetime.fromtimestamp(r['t']).date().isoformat()
        if dia not in por_dia:
            continue
        aid = r.get('aid')
        chave = f'a:{aid}' if aid else f's:{r["sid"]}'
        k = (r['sid'], aid, int(r['t'] // 30))           # a atribuição muda devagar: cache por 30 s
        dono = cache.get(k)
        if dono is None:
            dono = cache[k] = atribuir(r['sid'], aid, r.get('meta') or {}, r['t'])
        fora = not dono.get('estudio', True)                 # sessão de fora da casa, ou subagente dela
        fid = dono.get('func') or '?'
        if fid.startswith('freela-'):
            fid = 'freelas'
            dono = dict(dono, func=fid, nome='Freelas (terceirizados)')
        if not fora:
            info.setdefault(fid, {'nome': dono.get('nome') or fid, 'setor': dono.get('setor')})
        c = custo(r)
        ant = passo.pop(chave, None)
        if ant and r['t'] > ant[0]:
            por_card[ant[1]][ant[2]]['minutos'] += min(r['t'] - ant[0], TETO_DO_PASSO) / 60
        if not fora and dono.get('card'):
            pc = por_card.setdefault(fid, {}).setdefault(dono['card'], {'minutos': 0.0, 'custo': 0.0})
            pc['custo'] += c or 0.0
            if r.get('segue') and not r.get('espera'):
                passo[chave] = (r['t'], fid, dono['card'])
        m = r['modelo']
        pd = por_dia[dia]
        n = r['entrada'] + r['saida'] + r['cache_escrita_5m'] + r['cache_escrita_1h'] + r['cache_leitura']
        pd['total'] += n
        pd['custo'] += c or 0.0
        pd['chamadas'] += 1
        pd['modelos'][m] = pd['modelos'].get(m, 0) + n
        if r['t'] >= chave_ult.get(chave, (0, ''))[0]:
            chave_ult[chave] = (r['t'], m, r.get('esforco'))
        if fora:
            # não é de ninguém da casa: só o total da máquina, os modelos e a parte "fora" de cada período
            pd['fora'] += n
            for p, d0 in ini.items():
                if dia < d0:
                    continue
                a = P[p]
                _somar(a['resumo'], r, c)
                _somar(a['modelo'].setdefault(m, _soma()), r, c)
                _somar(a['fora'], r, c)
                _somar(a['origem'].setdefault('fora', _soma()), r, c)
                if aid:
                    a['subs'].add(aid)
                    a['subs_modelo'].setdefault(m, set()).add(aid)
                    a['subs_total'] += n
                    a['fora_subs'].add(aid)
                else:
                    a['sess_modelo'].setdefault(m, set()).add(r['sid'])
                    a['fora_sess'].add(r['sid'])
            continue
        # o "modelo real" do funcionário só vem de trabalho que o painel viu nascer (`visto`): o de uma sessão de
        # fora, atribuído por palpite pela descrição, não é dele. E a divergência só de subagente delegado
        # (`delegado`: tipo geral, numa rotina de [[delegacao]]). Atribuidor que não diz nada vale como antes.
        if dono.get('visto', True) and r['t'] >= func_ult.get(fid, (0, ''))[0]:
            func_ult[fid] = (r['t'], m, r.get('esforco'))
        if aid and dono.get('delegado', True) and r['t'] >= func_ult_sub.get(fid, (0, ''))[0]:
            func_ult_sub[fid] = (r['t'], m, dono.get('rotina'), r.get('esforco'), dono.get('forte_da_casa'))
        fd = func_dia.setdefault(fid, {})
        fd[dia] = fd.get(dia, 0) + n
        origem = 'gerente' if dono.get('gerente') and not aid else ('subagentes' if aid else 'sessoes')
        for p, d0 in ini.items():
            if dia < d0:
                continue
            a = P[p]
            _somar(a['resumo'], r, c)
            fs = a['func'].setdefault(fid, dict(_soma(), modelos={}, gerente=0))
            _somar(fs, r, c)
            fs['modelos'][m] = fs['modelos'].get(m, 0) + 1
            if origem == 'gerente':
                fs['gerente'] += n
            _somar(a['modelo'].setdefault(m, _soma()), r, c)
            _somar(a['rotina'].setdefault(dono.get('rotina') or 'outros', _soma()), r, c)
            if dono.get('card'):
                _somar(a['card'].setdefault(dono['card'], _soma()), r, c)
            _somar(a['origem'].setdefault(origem, _soma()), r, c)
            if aid:
                a['subs'].add(aid)
                a['subs_modelo'].setdefault(m, set()).add(aid)
                a['subs_total'] += n
            else:
                a['sess_modelo'].setdefault(m, set()).add(r['sid'])
    saida_p = {}
    for p, a in P.items():
        res = _fechar(a['resumo'])
        base_entrada = res['entrada'] + res['cache_escrita'] + res['cache_leitura']
        res['cache_pct'] = round(100 * res['cache_leitura'] / base_entrada, 1) if base_entrada else 0.0
        res['subagentes'] = len(a['subs'])
        res['media_subagente'] = round(a['subs_total'] / len(a['subs'])) if a['subs'] else 0
        res['custo_desconhecido'] = sorted(m for m in a['modelo'] if m not in PRECOS)
        funcs = _lista(a['func'], 'id')
        for f in funcs:
            f.update(info.get(f['id'], {}))
        modelos = _lista(a['modelo'], 'modelo')
        for x in modelos:
            x['subagentes'] = len(a['subs_modelo'].get(x['modelo'], ()))
            x['sessoes'] = len(a['sess_modelo'].get(x['modelo'], ()))
        modelos.sort(key=lambda x: (-x['chamadas'], -x['total']))
        rotinas = _lista(a['rotina'], 'rotina')
        nomes = textos.nomes_das_rotinas(r['rotina'] for r in rotinas)
        for r in rotinas:
            r['nome'] = nomes[r['rotina']]
        saida_p[p] = {'dias': periodos[p], 'resumo': res, 'funcionarios': funcs, 'modelos': modelos,
                      'rotinas': rotinas, 'cards': _lista(a['card'], 'card')[:15],
                      'origem': {k: _fechar(v) for k, v in a['origem'].items()},
                      'fora': dict(_fechar(a['fora']), sessoes=len(a['fora_sess']), subagentes=len(a['fora_subs']))}
    func = {}
    for fid in set(P['hoje']['func']) | set(P[f'{dias}d']['func']):
        h = P['hoje']['func'].get(fid)
        tot = P[f'{dias}d']['func'].get(fid)
        func[fid] = {'hoje': h, 'periodo': tot, 'dias': dias,
                     'ultimo_modelo': func_ult.get(fid, (0, None))[1], 'ultimo_ts': func_ult.get(fid, (0, None))[0],
                     'ultimo_esforco': func_ult.get(fid, (0, None, None))[2],
                     'ultimo_modelo_sub': func_ult_sub.get(fid, (0, None))[1],
                     'ultimo_ts_sub': func_ult_sub.get(fid, (None, None))[0],
                     'ultima_rotina_sub': func_ult_sub.get(fid, (None, None, None))[2],
                     'ultimo_esforco_sub': func_ult_sub.get(fid, (None, None, None, None))[3],
                     'ultimo_forte_da_casa': func_ult_sub.get(fid, (None, None, None, None, None))[4]}
    return {
        'gerado': agora, 'dia': nomes_dias[-1], 'dias': dias,
        'fonte': 'usage das mensagens do assistente nos transcripts do Claude Code (~/.claude/projects); '
                 'custo estimado pela tabela de preço da API',
        'precos': {m: dict(zip(CAMPOS, p)) for m, p in PRECOS.items()},
        'por_dia': [dict(dia=d, custo=round(v['custo'], 4), **{k: v[k] for k in ('total', 'chamadas', 'modelos', 'fora')})
                    for d, v in por_dia.items()],
        'periodos': saida_p, 'func': func, 'func_dia': func_dia,
        'por_card': {f: {k: {c: round(v, 2) for c, v in x.items()} for k, x in d.items()} for f, d in por_card.items()},
        'ultimo_modelo': {k: list(v) for k, v in chave_ult.items()},
    }

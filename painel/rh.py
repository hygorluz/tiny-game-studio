"""O livro do RH: as entregas conferidas, as avaliações, os avisos, as saídas e as contratações.

Um arquivo só, `dados/rh.jsonl`, em que se acrescenta e nunca se apaga: cada linha é um fato, com a hora e quem o registrou.
Dele saem quatro coisas:

- **A conta por entrega** (`[liga] conta = "entregas"`): entrega é o que alguém deu por pronto e entrou na main. O grau é dado
  pelo coordenador antes, o resultado é registrado por quem conferiu, nunca por quem fez, e o XP sai na hora e fica escrito
  na linha. Correção (um defeito achado depois, o grau revisto, um registro desfeito) entra no dia em que foi feita: semana
  fechada não muda. A conta vale do fato `inicio` em diante, que o painel grava na primeira vez que sobe com ela.
- **A parte do coordenador:** metade da média do setor inteiro na semana: as entregas com o grau revisto pelo RH e a rotina que
  acabou sem erro, sem recusa e sem card de correção.
- **A situação de cada pessoa:** a avaliação ruim só vale com prova no livro, e a saída só depois de orientação e aviso.
- **O quadro:** `aplicar` põe as saídas e as contratações por cima do organograma. Quem saiu não recebe trabalho nem tem mesa,
  mas o que fez e gastou continua no nome dele.

O que não se mede não dá nem tira XP: aparece como "não medido". Sem `[liga] conta = "entregas"` (o kit), nada disto roda.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta

import casa
import sistema

ARQUIVO = 'rh.jsonl'
CONTA = 'entregas'
FORA = ''                                     # por que o rh.py não abriu: só `rh_fora` o preenche

GRAUS = {'simples': 5, 'medio': 15, 'dificil': 45}
NOME_GRAU = {'simples': 'simples', 'medio': 'médio', 'dificil': 'difícil'}
# resultado -> (o que aparece, parte do grau que paga, parte do bônus de tempo e tokens, pesa contra?)
RESULTADOS = {
    'limpa': ('limpa', 1.0, 1.0, False),
    'contada': ('falha contada por quem fez', 1.0, 0.5, False),
    'casa': ('voltou por falha da casa', 1.0, 1.0, False),       # teste vencido, máquina, API, outro setor: não é de quem fez
    'devolvida': ('devolvida', 0.75, 0.0, True),
    'defeito': ('defeito achado por outro', 0.5, 0.0, True),
    'pulado': ('portão pulado ou resultado inflado', 0.0, 0.0, True),
}
PIORA = ('contada', 'defeito', 'pulado')      # o que ainda pode acontecer com uma entrega que já entrou
ACHADA = {'defeito': 'o defeito', 'pulado': 'o portão pulado'}      # a falha que outra pessoa acha: só conta a achada depois do começo da conta
BONUS_MAX = 0.25                              # do grau, no tempo e nos tokens (cada um)
MIN_COMPARAR = 5                              # entregas limpas do mesmo grau para haver mediana
PISO_MINUTOS = 3                              # menos que isto no nome da pessoa: o trabalho foi medido em outro card, e não se compara
ROTINA_XP, JULGAMENTO_XP, TETO_ROTINA = 2, 5, 50
PARTE_COORDENADOR = 0.5
MIN_NOVAS, ULTIMAS, FRACAO_RUIM = 5, 10, 0.30
DIA = 86400
ENTRE_AVALIACOES = DIA                        # da avaliação ruim (ou do aviso) à avaliação ruim seguinte: tempo de melhorar
PERGUNTA_DO_DEFEITO = 7 * DIA                 # por quanto tempo a falha de uma pessoa e as entregas dela perguntam se uma conserta a outra


def ligada(org) -> bool:
    """A casa usa a conta por entrega? `org` é o Org do motor ou o dict do organograma."""
    cfg = (org.get('liga') if isinstance(org, dict) else getattr(org, 'liga', None)) or {}
    return cfg.get('conta') == CONTA


def dia_de(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime('%Y-%m-%d')


def grau_id(texto) -> str:
    g = sem_acento(texto)
    if g not in GRAUS:
        raise ValueError(f'grau {texto!r} não existe: use simples, medio ou dificil')
    return g


def nome_do_grau(grau: str, peca=False) -> str:
    return NOME_GRAU[grau] + (' (peça)' if peca else '')


def sem_acento(texto) -> str:
    return unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode().strip().lower()


def o_que_vale(resultados: list[str]) -> tuple[str, str]:
    """(o resultado que decide a conta, o nome dele na tela) do que se registrou de uma entrega, em ordem. É o último, menos quando houve
    portão pulado: ele continua valendo, e o defeito achado antes ou depois vai no nome, ao lado."""
    if 'pulado' in resultados:
        return 'pulado', RESULTADOS['pulado'][0] + (', com defeito achado por outro' if 'defeito' in resultados else '')
    return resultados[-1], RESULTADOS[resultados[-1]][0]


def mediana(vals: list[float]) -> float | None:
    v = sorted(vals)
    if not v:
        return None
    k = len(v) // 2
    return v[k] if len(v) % 2 else (v[k - 1] + v[k]) / 2


# ------------------------------------------------------------------ o arquivo


def caminho(dados: str) -> str:
    return os.path.join(dados, ARQUIVO)


def _num_ok(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -1e12 < v < 1e12      # nem infinito, nem o número que não cabe


_txt = lambda v: isinstance(v, str) and bool(v.strip())
_xp = lambda v: isinstance(v, int) and _num_ok(v)
_hora_ok = lambda v: _num_ok(v) and 946684800 <= v < 4102444800      # de 2000 a 2099: em milissegundos ela cai fora, e derrubava a data
_conta = lambda v: isinstance(v, list) and all(isinstance(p, list) and len(p) == 2 and isinstance(p[0], str)
                                               and (p[1] is None or _num_ok(p[1])) for p in v)
_medida = lambda v: v is None or _num_ok(v)
_lista = lambda v: isinstance(v, list)
_grau = lambda v: isinstance(v, str) and v in GRAUS
_refeitas = lambda v: isinstance(v, list) and all(isinstance(r, dict) and _txt(r.get('pessoa')) and _xp(r.get('xp')) and _conta(r.get('conta'))
                                                  and (r.get('grau') is None or _grau(r['grau'])) for r in v)
# tipo -> campo -> o que ele tem de ser: a linha que não cumpre isto não entra no livro (e o painel diz qual foi)
CAMPOS = {
    'inicio': {},
    'grau': {'card': _txt, 'grau': _grau, 'por': _txt},
    'entrega': {'pessoa': _txt, 'card': _txt, 'resultado': lambda v: isinstance(v, str) and v in RESULTADOS, 'grau': _grau, 'por': _txt,
                'prova': _txt, 'xp': _xp, 'conta': _conta},
    'conferencia': {'card': _txt, 'grau': _grau, 'por': _txt, 'motivo': _txt, 'refeitas': _refeitas},
    'peca': {'card': _txt, 'pessoa': _txt, 'grau': _grau, 'por': _txt, 'motivo': _txt, 'refeitas': _refeitas},
    'orientacao': {'pessoa': _txt, 'por': _txt, 'bem': _txt, 'melhorar': _txt},
    'avaliacao': {'pessoa': _txt, 'por': _txt, 'nota': lambda v: v in ('boa', 'ruim'), 'motivo': _txt, 'provas': _txt},
    'aviso': {'pessoa': _txt, 'por': _txt, 'conferiu': _txt, 'motivo': _txt, 'provas': _lista},
    'saida': {'pessoa': _txt, 'nome': _txt, 'por': _txt, 'conferiu': _txt, 'motivo': _txt, 'provas': _lista},
    'contratacao': {'vaga': _txt, 'novo': _txt, 'nome': _txt, 'por': _txt, 'orientacao': _txt},
    'falha': {'pessoa': _txt, 'rotina': _txt, 'card': _txt, 'por': _txt, 'prova': _txt, 'xp': _xp},
    'desfazer': {'fato': _xp, 'por': _txt, 'motivo': _txt},
}
_talvez = lambda vale: lambda v: v is None or vale(v)
OPCIONAIS = {'minutos': _medida, 'custo': _medida, 'nao_conserta': _talvez(lambda v: isinstance(v, list) and all(map(_txt, v))),
             'achado_em': _talvez(_hora_ok), 'peca': _talvez(_grau), **{c: _talvez(_txt) for c in ('conserta', 'consertado_em', 'interino', 'modelo')}}


def _problema(ev, ids: set) -> str:
    """O que impede a linha de entrar no livro; vazio se nada."""
    if not isinstance(ev, dict):
        return 'não é um fato'
    if not _xp(ev.get('id')):
        return 'sem o número do registro'
    if ev['id'] in ids:
        return f'o número {ev["id"]} já é de outra linha'
    if not _hora_ok(ev.get('em')):
        return 'sem a hora, ou com uma hora fora deste século'
    campos = CAMPOS.get(ev.get('tipo') if isinstance(ev.get('tipo'), str) else '')
    if campos is None:
        return f'o tipo {ev.get("tipo")!r} não existe'
    return next((f'"{c}" faltando ou inválido' for c, vale in {**campos, **OPCIONAIS}.items() if not vale(ev.get(c))), '')


def _linhas(bruto: bytes) -> tuple[list[dict], list[tuple[int, str]], int]:
    """(os fatos, as linhas puladas com o motivo, o maior número de registro já usado). Uma linha ruim (cortada, com um campo a
    menos, de uma versão mais nova) nunca derruba quem lê o livro: ela fica de fora, e quem lê diz qual foi."""
    fatos, puladas, ids, maior = [], [], set(), 0
    for n, linha in enumerate(bruto.split(b'\n'), 1):
        if not linha.strip():
            continue
        try:
            ev = json.loads(linha.decode('utf-8'))
        except (ValueError, RecursionError):
            m = re.search(rb'"id": ?(\d{1,9})\b', linha)
            ev, problema = {'id': int(m.group(1)) if m else 0}, 'cortada ou ilegível'
        else:
            problema = _problema(ev, ids)
        if isinstance(ev, dict) and _xp(ev.get('id')):
            maior = max(maior, ev['id'])
        if problema:
            puladas.append((n, problema))
        else:
            ids.add(ev['id'])
            fatos.append(ev)
    return fatos, puladas, maior


def ler(dados: str | None) -> 'Livro':
    """O livro da pasta de dados; sem arquivo, um livro vazio. O arquivo que existe e não abre dá um livro `fechado`: vazio também,
    mas quem lê avisa, e ninguém grava por cima."""
    try:
        with open(caminho(dados or ''), 'rb') as fh:
            return Livro(*_linhas(fh.read()))
    except FileNotFoundError:
        return Livro([])
    except OSError as exc:
        return Livro([], fechado=nao_abriu(exc))


def nao_abriu(exc: OSError, para: str = 'leitura') -> str:
    return f'o livro do RH não abriu ({f"sem permissão de {para}" if isinstance(exc, PermissionError) else exc.strerror or type(exc).__name__})'


def registrar(dados: str, montar, agora: float | None = None) -> dict:
    """Acrescenta um fato. `montar(livro)` recebe o livro como está, sob a trava do arquivo, e devolve o fato (ou None, para não
    gravar nada); recusa com ValueError. Assim dois registros ao mesmo tempo nunca decidem sobre o mesmo livro velho."""
    os.makedirs(dados, mode=0o700, exist_ok=True)
    fd = os.open(caminho(dados), os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, 'r+b') as fh:
        sistema.trancar(fh)
        bruto = fh.read()
        livro = Livro(*_linhas(bruto))
        livro.agora = agora or time.time()
        ev = montar(livro)
        if ev is None:
            return {}
        ev = dict({'id': livro.proximo_id, 'em': livro.agora}, **ev)
        fh.write((b'' if not bruto or bruto.endswith(b'\n') else b'\n') + json.dumps(ev, ensure_ascii=False).encode() + b'\n')
    return ev


def comecar(dados: str, agora: float | None = None) -> dict:
    """Grava o `inicio`, uma vez só: daí em diante vale a conta por entrega."""
    return registrar(dados, lambda l: None if l.inicio else {'tipo': 'inicio', 'por': 'painel'}, agora)


# ------------------------------------------------------------------ o livro lido

PASSOS = ('em_dia', 'orientacao', 'aviso_pendente', 'aviso', 'decisao', 'saiu')      # a situação de cada pessoa, até a saída


def conta_do_conserto(card: str) -> list:
    return [[f'conserto da própria falha em {card}: não paga de novo', 0]]


class Livro:
    """Os fatos em ordem e o que se tira deles."""

    def __init__(self, fatos: list[dict], puladas: list[tuple[int, str]] = (), maior: int = 0, fechado: str = ''):
        self.todos, self.fechado = fatos, fechado
        self.puladas = list(puladas)               # as linhas do arquivo que não deu para ler: (número, motivo)
        self.agora: float | None = None            # a hora do registro que se está fazendo (`registrar`)
        self.proximo_id = max([maior, *(f['id'] for f in fatos)]) + 1
        desfeitos = {f.get('fato') for f in fatos if f['tipo'] == 'desfazer'}
        self.fatos = [f for f in fatos if f['id'] not in desfeitos and f['tipo'] != 'desfazer']
        self.desfeitos = desfeitos
        self.inicio: float | None = next((f['em'] for f in fatos if f['tipo'] == 'inicio'), None)
        if self.inicio is None and puladas:        # o `inicio` pode ser a linha perdida: vale desde o primeiro fato que se leu
            self.inicio = next((f['em'] for f in fatos), None)
        self.graus: dict[str, dict] = {}           # card -> o último grau dado antes da entrega
        self.revistos: dict[str, dict] = {}        # card -> o grau revisto pelo RH
        self.entregas: dict[tuple, dict] = {}      # (pessoa, card) -> a entrega como está agora
        self.por_dia: dict[str, dict] = {}         # dia -> pessoa -> [(rótulo, XP, card)]
        self.revisto_por_dia: dict[str, dict] = {}   # dia -> pessoa -> XP das entregas que já têm o grau revisto
        self.falhas_por_dia: dict[str, dict] = {}    # dia -> pessoa -> XP das rotinas com card de correção: sai da média do setor
        self._refazer(fatos, desfeitos)
        por_tipo = lambda t: [f for f in self.fatos if f['tipo'] == t]
        self.falhas = por_tipo('falha')
        self.saidas = {f['pessoa']: f for f in por_tipo('saida')}
        self.contratacoes = {f['vaga']: f for f in por_tipo('contratacao')}
        self.orientacoes = por_tipo('orientacao')
        self.avaliacoes, self.avisos = por_tipo('avaliacao'), por_tipo('aviso')

    def _refazer(self, fatos, desfeitos):
        """O XP de cada dia é a diferença que cada fato fez: o valor da entrega depois dele menos o de antes. O dia que passou
        nunca muda: a correção, a revisão do grau e o registro desfeito contam no dia em que foram feitos."""
        pilha: dict[tuple, list] = {}              # (pessoa, card) -> [(id do fato, a entrega)]
        revisoes: dict[str, set] = {}              # card -> as revisões que valiam naquela hora
        valia: dict[tuple, int] = {}               # (pessoa, card) -> o XP revisto que já entrou em algum dia
        falhas = {f['id']: f for f in fatos if f['tipo'] == 'falha'}
        self.pilha = pilha
        for f in fatos:
            mudou: dict[tuple, str] = {}
            if f['tipo'] == 'grau':
                if f['id'] not in desfeitos:
                    self.graus[f['card']] = f
            elif f['tipo'] == 'entrega':
                k = (f['pessoa'], f['card'])
                antes = pilha.setdefault(k, [])
                primeira = antes[0][1]['desde'] if antes else f['em']
                antes.append((f['id'], dict(f, desde=primeira, mudou_em=f['em'])))
                mudou[k] = f'{f["card"]}: {o_que_vale([e["resultado"] for _, e in antes])[1]}'
                c = (f['pessoa'], f.get('consertado_em'))
                if pilha.get(c) and c != k:       # a falha apareceu depois do conserto dela: o que ele pagou sai no dia de hoje
                    pilha[c].append((f['id'], dict(pilha[c][-1][1], conserta=f['card'], xp=0, conta=conta_do_conserto(f['card']))))
                    mudou[c] = f'{c[1]}: conserto da própria falha em {f["card"]}'
            elif f['tipo'] in ('conferencia', 'peca'):
                da_peca = {'peca': f['grau']} if f['tipo'] == 'peca' else {}      # o grau que o RH deu à peça; o `grau` da entrega é o que ela paga
                if not da_peca:
                    if f['id'] not in desfeitos:
                        self.revistos[f['card']] = f
                    revisoes.setdefault(f['card'], set()).add(f['id'])
                for r in f.get('refeitas') or []:
                    k = (r['pessoa'], f['card'])
                    if pilha.get(k):
                        e = dict(pilha[k][-1][1], grau=r.get('grau') or f['grau'], xp=r['xp'], conta=r['conta'], **da_peca)
                        pilha[k].append((f['id'], e))
                        mudou[k] = f'{f["card"]}: grau {nome_do_grau(e["grau"], e.get("peca"))}, revisto pelo RH'
            elif f['tipo'] == 'desfazer':
                for ids in revisoes.values():
                    ids.discard(f['fato'])
                for k, p in pilha.items():
                    if any(i == f['fato'] for i, _ in p):
                        pilha[k] = [(i, e) for i, e in p if i != f['fato']]
                        mudou[k] = f'{k[1]}: registro {f["fato"]} desfeito'
            dia = dia_de(f['em'])
            falha = f if f['tipo'] == 'falha' else falhas.get(f['fato']) if f['tipo'] == 'desfazer' else None
            if falha:
                d = self.falhas_por_dia.setdefault(dia, {})
                d[falha['pessoa']] = d.get(falha['pessoa'], 0) + (falha['xp'] if falha is f else -falha['xp'])
            for k, rotulo in mudou.items():
                atual, novo = self.entregas.get(k, {}).get('xp', 0), pilha[k][-1][1]['xp'] if pilha[k] else 0
                if pilha[k]:
                    self.entregas[k] = pilha[k][-1][1]
                else:
                    self.entregas.pop(k, None)
                if novo != atual or f['tipo'] == 'entrega':
                    self.por_dia.setdefault(dia, {}).setdefault(k[0], []).append((rotulo, novo - atual, k[1]))
                revisto = novo if revisoes.get(k[1]) else 0
                if revisoes.get(k[1]) or k in valia:
                    d = self.revisto_por_dia.setdefault(dia, {})
                    d[k[0]] = d.get(k[0], 0) + revisto - valia.get(k, 0)
                    valia[k] = revisto

    def problemas(self) -> list[str]:
        """O que este livro tem de errado, para o painel, os comandos e o gancho dizerem."""
        return [self.fechado] * bool(self.fechado) + [f'linha {n} do livro: {motivo}' for n, motivo in self.puladas]

    # -------------------------------------------------------------- entregas e grau
    def resultados(self, pessoa: str, card: str) -> list[str]:
        """Tudo o que se registrou da entrega e não foi desfeito, em ordem: o último resultado sozinho esconderia o portão pulado."""
        return [e['resultado'] for _, e in self.pilha.get((pessoa, card)) or []]

    def pulado_em(self, e: dict) -> float | None:
        """Quando se registrou o portão pulado (ou o resultado inflado) desta entrega; None se não houve."""
        return next((x['mudou_em'] for _, x in self.pilha[(e['pessoa'], e['card'])] if x['resultado'] == 'pulado'), None)

    def grau_do_card(self, card: str, quem_fez: str | None = None) -> tuple[str, str]:
        """(grau, de onde veio): 'rh', 'coordenador' ou '' (ninguém deu, ou só quem fez: conta como simples)."""
        r = self.revistos.get(card)
        if r:
            return r['grau'], 'rh'
        g = self.graus.get(card)
        if g and g['por'] != quem_fez:
            return g['grau'], 'coordenador'
        return 'simples', ''

    def de(self, pessoa: str) -> list[dict]:
        """As entregas da pessoa, na ordem em que entraram."""
        return sorted((e for (p, _), e in self.entregas.items() if p == pessoa), key=lambda e: (e['desde'], e['id']))

    def donos(self, card: str) -> list[str]:
        """Quem tem entrega registrada neste card. Cada um leva o grau do card, menos quem fez só uma peça e já tem o grau dela."""
        return sorted(p for p, c in self.entregas if c == card)

    def no_grau_do_card(self, card: str) -> list[str]:
        return [p for p in self.donos(card) if not self.entregas[(p, card)].get('peca')]

    def defeitos_abertos(self, pessoa: str) -> list[str]:
        """Os cards da pessoa com falha registrada na última semana (contada por ela, achada por outro ou portão pulado) que nenhuma
        entrega dela disse consertar, fora a que ela contou e consertou no próprio card."""
        consertados = {e.get('conserta') for e in self.de(pessoa)}
        return [e['card'] for e in self.de(pessoa) if e['resultado'] in PIORA and e['card'] not in (*consertados, e.get('consertado_em'))
                and (self.agora or time.time()) - e['mudou_em'] <= PERGUNTA_DO_DEFEITO]

    def talvez_o_conserto(self, pessoa: str, card: str, outro: bool = False) -> list[str]:
        """As entregas da pessoa na última semana que podem ser o conserto da falha de `card`, que se vai registrar: as que pagaram
        alguma coisa, não são conserto de nada, e de que ninguém disse ainda que são outro trabalho. A falha que já tem um conserto dito
        não pergunta mais; `outro` procura mesmo assim."""
        este = self.entregas.get((pessoa, card)) or {}
        if not outro and any(e.get('conserta') == card for e in self.de(pessoa)):
            return []
        return [e['card'] for e in self.de(pessoa) if e['card'] not in (card, este.get('conserta'), *(este.get('nao_conserta') or ()))
                and not self.pulado_em(e) and not e.get('conserta') and card not in (e.get('nao_conserta') or ())
                and (self.agora or time.time()) - e['desde'] <= PERGUNTA_DO_DEFEITO]

    def outro_conserto(self, pessoa: str, card: str) -> list[tuple[str, str, int]]:
        """[(falha, entrega paga, registro dela)] em que `card` é uma das duas, a falha já tem um conserto dito e a entrega talvez também a
        conserte. É aviso, e não pergunta: quem consertou de uma vez só não tem de responder a cada card da semana."""
        ditas = {e.get('conserta') for e in self.de(pessoa)}
        falhas = [e['card'] for e in self.de(pessoa) if e['card'] in ditas and (self.agora or time.time()) - e['mudou_em'] <= PERGUNTA_DO_DEFEITO]
        return [(f, c, self.entregas[(pessoa, c)]['id']) for f in falhas for c in self.talvez_o_conserto(pessoa, f, True) if card in (f, c)]

    def comparaveis(self, grau: str, campo: str, menos: tuple | None = None, modelo: str | None = None, peca: bool = False) -> list[float]:
        """O que as entregas limpas do mesmo grau gastaram, menos a que se está medindo. Os tokens (`custo`) só se comparam com os de
        quem roda no mesmo nível de modelo (`modelo`): cada nível tem outro preço. Card inteiro se compara com card inteiro, e peça com
        peça (Gerência, 2026-12-22): inteiro é o que uma pessoa só levou no grau do card, com os outros donos, se há, em peças."""
        inteiros = Counter(c for (_, c), e in self.entregas.items() if not e.get('peca'))
        return [e[campo] for k, e in self.entregas.items()
                if k != menos and e['grau'] == grau and e['resultado'] == 'limpa' and (e.get(campo) or 0) > 0
                and (e.get('minutos') or 0) >= PISO_MINUTOS and not e.get('conserta')
                and (campo != 'custo' or modelo is None or e.get('modelo') == modelo)
                and (bool(e.get('peca')) if peca else not e.get('peca') and inteiros[k[1]] == 1)]

    def conta(self, pessoa: str, card: str, grau: str, resultados: list[str], minutos=None, custo=None,
              conserta: str | None = None, modelo: str | None = None, peca: bool = False) -> tuple[int, list]:
        """(XP, parcelas) de uma entrega. Parcela é [rótulo, XP], com XP None quando não deu para medir."""
        if conserta:
            return 0, conta_do_conserto(conserta)
        vale, rotulo = o_que_vale(resultados)
        _, paga, parte_bonus, _ = RESULTADOS[vale]
        base = GRAUS[grau]
        conta: list = [[f'{nome_do_grau(grau, peca)}, {rotulo}', base * paga]]
        if parte_bonus:
            for campo, nome, valor, escrita in (('minutos', 'tempo', minutos, lambda v: f'{v:.0f} min'),
                                                ('custo', 'tokens', custo, lambda v: f'US$ {v:.2f}'.replace('.', ','))):
                outras = self.comparaveis(grau, campo, (pessoa, card), modelo, peca)
                if not valor or valor <= 0 or not minutos:
                    conta.append([f'{nome}: não medido', None])
                elif minutos < PISO_MINUTOS:
                    conta.append([f'{nome}: não medido, há menos de {PISO_MINUTOS} min no nome da pessoa neste card', None])
                elif len(outras) < MIN_COMPARAR:
                    do_modelo = ' e do mesmo modelo' if campo == 'custo' and modelo else ''
                    conta.append([f'{nome}: não medido, só há {len(outras)} {"peças" if peca else "entregas"} de grau {NOME_GRAU[grau]}{do_modelo} para comparar', None])
                else:
                    med = mediana(outras)
                    ganho = max(0.0, min(1.0, math.log2(med / valor))) * BONUS_MAX * parte_bonus * base
                    conta.append([f'{nome}: {escrita(valor)} (mediana {escrita(med)})', ganho])
        total = round(sum(v for _, v in conta if v))
        return total, [[r, v if v is None else round(v, 1)] for r, v in conta]

    # -------------------------------------------------------------- a parte do coordenador
    def parte_do_setor(self, org, setor: str, de: str, ate: str, docs: dict | None = None) -> dict:
        """Metade da média do setor entre `de` e `ate`. Entram, de cada pessoa além de quem coordena, as entregas com o grau revisto e a
        rotina limpa (as métricas do dia, em `docs`: dia -> doc). A divisão é pelo setor inteiro: quem ainda não fez nada conta zero,
        e assim mais um trabalho nunca baixa a média. `esperando` são os cards que ainda não têm a revisão do RH."""
        media = rotina = 0.0
        membros, d, fim = set(), date.fromisoformat(de), date.fromisoformat(ate)
        while d <= fim:
            dia, d = d.isoformat(), d + timedelta(days=1)
            doc = (docs or {}).get(dia) or {}
            coord, vagas = (doc.get('quadro') or {}).get(setor) or quadro_do_setor(org, setor)
            membro = lambda p: p != coord and (org.funcionarios.get(p) or {}).get('setor') == setor
            entregas, falhas = self.revisto_por_dia.get(dia) or {}, self.falhas_por_dia.get(dia) or {}
            feitas = {p: rotina_limpa(it.get('metricas') or {}) for p, it in (doc.get('funcionarios') or {}).items()}
            for p in filter(membro, {*entregas, *falhas, *(p for p, xp in feitas.items() if xp)}):
                r = min(TETO_ROTINA, feitas.get(p, 0) - falhas.get(p, 0))
                media, rotina = media + (entregas.get(p, 0) + r) / max(1, vagas), rotina + r / max(1, vagas)
                membros.add(p)
        coord, vagas = quadro_do_setor(org, setor)
        return {'xp': round(PARTE_COORDENADOR * media), 'media': round(media, 1), 'rotina': round(rotina, 1), 'pessoas': vagas, 'membros': sorted(membros),
                'esperando': sorted({c for p, c in self.entregas if c not in self.revistos and p != coord
                                     and (org.funcionarios.get(p) or {}).get('setor') == setor})}

    def pularam(self, desde: float, ate: float) -> set[str]:
        """Quem teve portão pulado ou resultado inflado registrado entre um bônus e o seguinte: fica fora do seguinte."""
        return {p for (p, _), e in self.entregas.items() if desde < (self.pulado_em(e) or 0) <= ate}

    # -------------------------------------------------------------- a situação de cada pessoa
    def acusou(self, quem: str, pessoa: str) -> bool:
        """`quem` registrou falha da pessoa: uma entrega que pesa contra ela ou uma rotina com card de correção. O desfeito não conta."""
        return (any(e['por'] == quem and RESULTADOS[e['resultado']][3] for (p, _), pilha in self.pilha.items() if p == pessoa for _, e in pilha)
                or any(f['por'] == quem for f in self.falhas if f['pessoa'] == pessoa))

    def ruins(self, pessoa: str) -> list[dict]:
        """As avaliações ruins que ainda valem: uma boa apaga a última ruim."""
        pilha = []
        for a in self.avaliacoes:
            if a['pessoa'] != pessoa:
                continue
            if a['nota'] == 'ruim':
                pilha.append(a)
            elif pilha:
                pilha.pop()
        return pilha

    def aviso(self, pessoa: str) -> dict | None:
        """O aviso do RH que ainda vale: há duas ruins valendo e ele veio depois da segunda."""
        ruins = self.ruins(pessoa)
        if len(ruins) < 2:
            return None
        return next((a for a in reversed(self.avisos) if a['pessoa'] == pessoa and a['em'] >= ruins[1]['em']), None)

    def novas(self, pessoa: str) -> list[dict]:
        """As entregas que contam para a próxima avaliação: as de depois da última."""
        ult = max([a['em'] for a in self.avaliacoes if a['pessoa'] == pessoa] or [0])
        return [e for e in self.de(pessoa) if not e.get('conserta')
                and (e['desde'] > ult or RESULTADOS[e['resultado']][3] and e['mudou_em'] > ult)]

    def com_volta(self, pessoa: str) -> tuple[list[str], int]:
        """Os cards que voltaram, das últimas 10 entregas novas, e quantas são."""
        ultimas = self.novas(pessoa)[-ULTIMAS:]
        return [e['card'] for e in ultimas if RESULTADOS[e['resultado']][3]], len(ultimas)

    def pode_avaliar_ruim(self, pessoa: str, agora: float | None = None) -> tuple[bool, str]:
        """(pode, porquê): há prova, e passou um dia inteiro desde a última avaliação ruim ou o aviso. Sem esse tempo, a orientação, o aviso
        e a saída cabem em minutos, e ninguém melhora em minutos."""
        antes = max([a['em'] for a in (*self.ruins(pessoa), *self.avisos) if a['pessoa'] == pessoa] or [0])
        agora = agora or self.agora or time.time()
        if agora - antes < ENTRE_AVALIACOES:
            return False, (f'teve avaliação ruim ou aviso em {_hora(antes)}: até a avaliação ruim seguinte passa um dia inteiro, que é o tempo de '
                           'melhorar')
        return self.prova_de_ruim(pessoa)

    def prova_de_ruim(self, pessoa: str) -> tuple[bool, str]:
        """(há, qual), pela regra do brief: portão pulado provado, ou 5 entregas novas e 30% das últimas 10 com volta."""
        ult = max([a['em'] for a in self.avaliacoes if a['pessoa'] == pessoa] or [0])
        pulados = [e['card'] for e in self.de(pessoa) if (self.pulado_em(e) or 0) > ult]
        if pulados:
            return True, f'portão pulado ou resultado inflado em {", ".join(pulados)}'
        novas = self.novas(pessoa)
        if len(novas) < MIN_NOVAS:
            return False, f'tem {len(novas)} entregas conferidas desde a última avaliação, e a regra pede {MIN_NOVAS}'
        com_volta, ultimas = self.com_volta(pessoa)
        fracao = f'{len(com_volta)} das últimas {ultimas} entregas voltaram ou tiveram defeito achado por outro'
        if len(com_volta) < FRACAO_RUIM * ultimas:
            return False, f'{fracao}: menos de {FRACAO_RUIM:.0%}'
        return True, f'{fracao} ({", ".join(com_volta)})'

    def situacao(self, pessoa: str) -> dict:
        """{'id', 'texto'}: em dia, orientação, aviso pendente, aviso, saída possível ou saiu."""
        if pessoa in self.saidas:
            return {'id': 'saiu', 'texto': f'saiu em {dia_de(self.saidas[pessoa]["em"])}'}
        ruins, aviso = self.ruins(pessoa), self.aviso(pessoa)
        if not ruins:
            return {'id': 'em_dia', 'texto': 'em dia, sem avaliação ruim'}
        if aviso and any(r['em'] > aviso['em'] for r in ruins):
            return {'id': 'decisao', 'texto': 'nova avaliação ruim depois do aviso; o RH confere as provas e decide, e uma avaliação boa antes disso a apaga'}
        if aviso:
            return {'id': 'aviso', 'texto': 'com aviso do RH; uma avaliação boa o retira'}
        if len(ruins) >= 2:
            return {'id': 'aviso_pendente', 'texto': 'duas avaliações ruins; o RH vai conferir as provas'}
        return {'id': 'orientacao', 'texto': 'em orientação, com uma avaliação ruim; uma boa a apaga'}


# ------------------------------------------------------------------ registrar com regra


def _texto(v, nome: str, teto: int = 500) -> str:
    t = ' '.join(str(v or '').split())
    if not t:
        raise ValueError(f'falta {nome}')
    return t[:teto]


def _pessoa(org, fid: str | None, papel: str, ativa: bool = True) -> str:
    achada = achar(org, fid)
    if not achada:
        raise ValueError(f'{papel}: {fid!r} não é funcionário do estúdio')
    if ativa and org.funcionarios[achada].get('saiu'):
        raise ValueError(f'{papel}: {org.funcionarios[achada]["nome"]} saiu do quadro')
    return achada


def achar(org, texto: str | None) -> str | None:
    """O id do funcionário pelo id, pelo nome de antes ou pelo nome da tela, sem diferenciar maiúscula nem acento."""
    t = sem_acento(texto)
    return next((fid for fid, f in org.funcionarios.items()
                 if t and t in {sem_acento(x) for x in (fid, f.get('nome'), f.get('nome_interno'))}), None)


def _no_ar(livro: Livro):
    if not livro.inicio:
        raise ValueError('a conta por entrega ainda não entrou no ar: ela começa quando o painel subir com ela')


def _nome(org, fid: str) -> str:
    return (org.funcionarios.get(fid) or {}).get('nome', fid)


def _dono(org) -> str:
    return org.empresa.get('ceo') or 'CEO'


def _setor(org, fid: str) -> str | None:
    return (org.funcionarios.get(fid) or {}).get('setor')


def coordena(org, fid: str) -> bool:
    return any(s.get('coordenador') == fid for s in org.setores.values())


def quadro_do_setor(org, setor: str) -> tuple[str | None, int]:
    """(quem coordena, quantas vagas há além da dele). A vaga de quem saiu conta até ter dono: perder alguém nunca sobe a média."""
    coord = org.coordenador(setor)
    trocadas = {(f.get('entrou') or {}).get('vaga') for f in org.funcionarios.values()}
    return coord, sum(f.get('setor') == setor and p != coord and p not in trocadas for p, f in org.funcionarios.items())


def direcao(org) -> str | None:
    return org.coordenador(getattr(org, 'setor_base', None) or 'diretoria')


def _do_rh(org, por: str, pessoa: str):
    """Quem confere o grau e contrata: alguém do RH; sobre gente do RH, a Direção. O aviso e a saída pedem mais (`_decide`)."""
    do_rh = _setor(org, pessoa) == 'rh'
    if do_rh and por != direcao(org):
        raise ValueError('sobre alguém do RH, quem decide é a Direção')
    if not do_rh and org.funcionarios[por]['setor'] != 'rh':
        raise ValueError(f'{_nome(org, por)} não é do RH')


def quem_decide(org, livro: Livro, pessoa: str) -> list[str]:
    """Quem decide o aviso e a saída da pessoa (Gerência, 2026-12-22): quem coordena o RH. Quem registrou falha dela não
    decide: aí é outra pessoa do RH e, sem ninguém livre, a Direção, que também decide sobre gente do RH. Para quem fica por último a regra
    não vale, senão ninguém decidiria; e sobre a própria Direção o último é quem coordena o RH."""
    podem, coord = _livres(org, livro, pessoa), org.coordenador('rh')
    return [coord] if coord in podem else podem


def _livres(org, livro: Livro, pessoa: str) -> list[str]:
    """Quem do RH não registrou falha da pessoa ou, sem ninguém (e sobre gente do RH), quem fica por último."""
    coord, direc = org.coordenador('rh'), direcao(org)
    livres = [p for p, f in org.funcionarios.items() if f['setor'] == 'rh' and not f.get('saiu') and not livro.acusou(p, pessoa)]
    return livres if livres and _setor(org, pessoa) != 'rh' else [p for p in [coord if pessoa == direc else direc] if p]


def _decide(org, livro: Livro, por: str, pessoa: str):
    podem = quem_decide(org, livro, pessoa)
    if por not in podem:
        raise _nao_decide(org, livro, por, pessoa, podem, 'decide o aviso nem a saída')


def _nao_decide(org, livro: Livro, por: str, pessoa: str, podem: list[str], o_que: str) -> ValueError:
    """Por que `por` não decide isto sobre a pessoa, e quem pode. A Direção só aparece quando não há outra pessoa: ela age a pedido do dono."""
    direc, do_rh = direcao(org), org.funcionarios[por]['setor'] == 'rh'
    podem = [p for p in podem if p != direc] or podem
    nomes = ' ou '.join(_nome(org, p) for p in podem) or 'ninguém'
    if _setor(org, pessoa) == 'rh' and podem == [direc]:
        return ValueError(f'sobre alguém do RH, quem decide é a Direção: {nomes}')
    if (do_rh or por == direc) and livro.acusou(por, pessoa):
        porque = f'{_nome(org, por)} registrou falha de {_nome(org, pessoa)}, e quem acusa não {o_que}'
    elif do_rh:
        porque = f'{_nome(org, por)} só decide quando quem coordena o RH está impedido ou fora da casa, e {nomes} está livre'
    else:
        porque = f'{_nome(org, por)} não é do RH'
    return ValueError(f'{porque}. Pode decidir: {nomes}' + (', a Direção, porque ninguém do RH está livre' if podem == [direc] else ''))


def dar_grau(org, livro: Livro, card: str, grau: str, por: str, motivo: str = '') -> dict:
    """O coordenador (ou a Direção) diz o grau antes de a tarefa ficar pronta."""
    card, por = str(card).upper(), _pessoa(org, por, 'quem dá o grau')
    if not org.eh_card(card):
        raise ValueError(f'{card!r} não é a chave de um card')
    if not coordena(org, por):
        raise ValueError(f'{_nome(org, por)} não coordena um setor: o grau é do coordenador')
    if card in livro.revistos or any(c == card for _, c in livro.entregas):
        raise ValueError(f'{card} já foi entregue: agora o grau só muda pela revisão do RH (`rh grau`)')
    return {'tipo': 'grau', 'card': card, 'grau': grau_id(grau), 'por': por, 'motivo': str(motivo or '').strip()[:300]}


def entregar(org, livro: Livro, pessoa: str, card: str, resultado: str, por: str, prova: str, medida: dict | None = None,
             conserta: str | None = None, na_main: str = '', consertado: str | None = None, achado: str | None = None) -> dict:
    """O resultado de uma entrega, registrado por quem a conferiu. `na_main`: o que mostra que o card entrou na main
    (`jogos.na_main`); sem isso, não há entrega. Quem conserta a própria falha não recebe de novo, e a pergunta vem dos dois lados:
    `conserta` é a falha que este card conserta e `consertado`, o card que já tinha consertado a falha que se registra (ou 'nao').
    `achado`: quando outra pessoa achou a falha (`ACHADA`); o primeiro registro do card não entra sem ela."""
    _no_ar(livro)
    pessoa, por, card = _pessoa(org, pessoa, 'quem entregou', ativa=False), _pessoa(org, por, 'quem conferiu'), str(card).upper()
    if not org.eh_card(card):
        raise ValueError(f'{card!r} não é a chave de um card')
    if resultado not in RESULTADOS:
        raise ValueError(f'resultado {resultado!r} não existe: use {", ".join(RESULTADOS)}')
    if por == pessoa:
        raise ValueError('quem fez não registra o próprio resultado: quem registra é quem conferiu')
    if org.coordenador(org.funcionarios[pessoa]['setor']) == por:
        raise ValueError(f'{_nome(org, por)} coordena o setor de {_nome(org, pessoa)}, e a média dele vira XP seu: quem confere é outra pessoa')
    prova = _texto(prova, 'a prova (o commit, o teste, o comentário do card)')
    if achado and resultado not in ACHADA:
        raise ValueError('--achado-em é da falha que outra pessoa achou (defeito ou pulado)')
    quando = {'achado_em': _achado(livro, achado)} if achado else {}
    ja = livro.entregas.get((pessoa, card))
    medida = medida or {}
    if ja:
        antes = livro.resultados(pessoa, card)
        if resultado not in PIORA or resultado in antes:
            raise ValueError(f'{card} já está registrado para {_nome(org, pessoa)} como "{o_que_vale(antes)[1]}" (registro '
                             f'{ja["id"]}). Para corrigir um engano: `rh desfazer {ja["id"]}`')
        if resultado == 'contada' and RESULTADOS[ja['resultado']][3]:
            raise ValueError(f'a falha de {card} já foi achada por outra pessoa: não vale mais como falha contada')
        consertado, faltam = _consertado(org, livro, pessoa, card, resultado, consertado)
        if faltam:
            raise ValueError(faltam)
        # a entrega que piora sai da conta que já tinha: o grau paga menos, e a mediana de hoje não entra
        vale, rotulo = o_que_vale([*antes, resultado])                # o portão pulado continua valendo: o defeito não o faz pagar
        _, paga, parte_bonus, _ = RESULTADOS[vale]
        conta = [[f'{nome_do_grau(ja["grau"], ja.get("peca"))}, {rotulo}', GRAUS[ja['grau']] * paga]] if not ja.get('conserta') else ja['conta']
        conta += [[r, v and round(v * parte_bonus, 1)] for r, v in ja['conta'][1:]] if parte_bonus and not ja.get('conserta') else []
        ev = {k: ja.get(k) for k in ('grau', 'peca', 'aceita_peca', 'minutos', 'custo', 'modelo', 'conserta', 'nao_conserta', 'na_main') if ja.get(k) is not None}
        return dict(ev, tipo='entrega', pessoa=pessoa, card=card, resultado=resultado, por=por, prova=prova,
                    xp=round(sum(v for _, v in conta if v)), conta=conta, **consertado, **quando)
    if resultado in ACHADA and not quando:
        raise ValueError(f'{card} ainda não tem registro de {_nome(org, pessoa)}: {ACHADA[resultado]} entra direto, com a hora em que outra pessoa o achou '
                         '(--achado-em "AAAA-MM-DD HH:MM")')
    if not na_main:
        raise ValueError(f'{card} não está na main: sem entrar na main não há entrega')
    grau = livro.grau_do_card(card, pessoa)[0]
    abertos, faltam = livro.defeitos_abertos(pessoa), []
    if abertos and not conserta:
        faltam.append(f'{_nome(org, pessoa)} tem falha aberta em {", ".join(abertos)}: diga se {card} a conserta (--conserta {abertos[0]}), que não '
                      'paga de novo, ou se é outro trabalho (--conserta nao)')
    outro, consertado_em = sem_acento(conserta) == 'nao', {}
    if resultado in PIORA:                          # a falha que já entra com o card: o conserto dela pode ter entrado antes
        consertado_em, falta = _consertado(org, livro, pessoa, card, resultado, consertado, abertos if outro else [str(conserta or '').upper()])
        faltam += [falta] if falta else []
    elif consertado and sem_acento(consertado) != 'nao':
        raise ValueError('--consertado-em é de uma falha (contada, defeito ou pulado)')
    if faltam:
        raise ValueError('; e '.join(faltam))
    if conserta and outro:
        conserta = None
    elif conserta:
        conserta = str(conserta).upper()
        if (pessoa, conserta) not in livro.entregas:
            raise ValueError(f'{conserta} não é uma entrega de {_nome(org, pessoa)}: consertar o defeito de outro paga normalmente')
    minutos, custo = medida.get('minutos'), medida.get('custo')
    modelo = (org.modelo_func(pessoa) or {}).get('modelo')
    xp, conta = livro.conta(pessoa, card, grau, [resultado], minutos, custo, conserta, modelo)
    ev = {'tipo': 'entrega', 'pessoa': pessoa, 'card': card, 'resultado': resultado, 'grau': grau, 'por': por, 'prova': prova,
          'na_main': na_main, 'minutos': minutos, 'custo': custo, 'modelo': modelo, 'xp': xp, 'conta': conta,
          'aceita_peca': True,                      # registrada com a regra da peça no ar: a de antes não tem isto e fica no grau do card
          **consertado_em, **quando}
    if outro and abertos:
        ev['nao_conserta'] = sorted({*abertos, *ev.get('nao_conserta', ())})
    return dict(ev, conserta=conserta) if conserta else ev


def _achado(livro: Livro, texto: str) -> float:
    """A hora em que a falha foi achada. É ela que diz se a falha é desta conta, e não a hora em que o código entrou na main (Gerência,
    2026-12-22). Escreve-se sem segundos: o minuto em que a conta começou já vale."""
    try:
        em = datetime.strptime(' '.join(str(texto).split()), '%Y-%m-%d %H:%M').timestamp()
    except (ValueError, OverflowError):
        raise ValueError(f'--achado-em {texto!r}: escreva a hora em que a falha foi achada com a data, "AAAA-MM-DD HH:MM"') from None
    if em > (livro.agora or time.time()):
        raise ValueError(f'--achado-em {texto!r}: essa hora ainda não chegou')
    if em < livro.inicio // 60 * 60:
        raise ValueError(f'a falha foi achada antes de a conta entrar no ar ({_hora(livro.inicio)}): vira card de correção e não conta contra ninguém')
    return em


def _consertado(org, livro: Livro, pessoa: str, card: str, resultado: str, consertado: str | None, ditas=()) -> tuple[dict, str]:
    """(o que o registro da falha de `card` guarda sobre o conserto dela, a pergunta que ficou sem resposta). `ditas`: os cards de que
    este mesmo registro já disse algo."""
    if consertado and sem_acento(consertado) != 'nao':
        c = str(consertado).strip().upper()
        e = livro.entregas.get((pessoa, c))
        if c == card and resultado != 'contada':
            raise ValueError(f'só a falha contada por quem fez se fecha no próprio card: aqui --consertado-em leva o card que entrou depois de {card}, '
                             'ou `nao`')
        if c == card:
            return {'consertado_em': c}, ''
        if e is None:
            raise ValueError(f'{c} não é uma entrega de {_nome(org, pessoa)}: o conserto feito por outro paga normalmente (--consertado-em nao)')
        if e.get('conserta') not in (None, card):
            raise ValueError(f'{c} já é o conserto de {e["conserta"]}')
        return ({} if e.get('conserta') else {'consertado_em': c}), ''
    talvez = [c for c in livro.talvez_o_conserto(pessoa, card) if c not in ditas]
    if talvez and not consertado:
        return {}, (f'{_nome(org, pessoa)} entregou {", ".join(talvez)} na última semana: diga se um deles já era o conserto da falha de {card} '
                    f'(--consertado-em {talvez[-1]}), que não paga de novo, '
                    + (f'se ela foi consertada no próprio card (--consertado-em {card}) ' if resultado == 'contada' else '')
                    + 'ou se são outros trabalhos (--consertado-em nao)')
    antes = (livro.entregas.get((pessoa, card)) or {}).get('nao_conserta') or ()
    return ({'nao_conserta': sorted({*antes, *talvez})} if talvez else {}), ''


def falha_de_rotina(org, livro: Livro, pessoa: str, rotina: str, card: str, por: str, prova: str) -> dict:
    """A rotina que abriu um card de correção: os pontos dela saem da média do setor, no dia em que se registra. O XP de quem a fez fica.
    O que é falha da casa (queda, máquina, outro setor) não se registra aqui."""
    _no_ar(livro)
    pessoa, por, card = _pessoa(org, pessoa, 'quem fez', ativa=False), _pessoa(org, por, 'quem viu'), str(card or '').upper()
    rotina, conhecidas = str(rotina or '').strip().lower(), {str(x.get('rotina') or '').lower() for x in org.delegacao}
    if rotina not in conhecidas or rotina in org.liga['rotinas_de_card']:
        raise ValueError(f'{rotina!r} não é uma rotina sem card: a falha num card é o resultado da entrega dele (`xp entrega`)')
    if not org.eh_card(card):
        raise ValueError('falta o card de correção que a falha abriu (--card)')
    if por == pessoa:
        raise ValueError('quem registra a falha é quem a viu, e não quem fez')
    if any((f['pessoa'], f['rotina'], f['card']) == (pessoa, rotina, card) for f in livro.falhas):
        raise ValueError(f'a falha de {_nome(org, pessoa)} em {rotina} ({card}) já está registrada')
    return {'tipo': 'falha', 'pessoa': pessoa, 'rotina': rotina, 'card': card, 'por': por, 'prova': _texto(prova, 'a prova (o que saiu errado)'),
            'xp': JULGAMENTO_XP if rotina in org.liga['rotinas_de_julgamento'] else ROTINA_XP}


def rever_grau(org, livro: Livro, card: str, grau: str, por: str, motivo: str, de: str | None = None) -> dict:
    """O RH confere o grau contra o que foi mudado: confirma ou corrige, com motivo, e a conta da entrega é refeita. Quem registrou falha da
    pessoa não o baixa, pela regra do desfazer (Gerência, 2026-12-22); sem ninguém livre no RH, baixa quem fica por último.
    `de`: o grau é só da peça que esta pessoa fez, e nunca passa do grau do card (Gerência, 2026-12-22)."""
    card, por, grau = str(card).upper(), _pessoa(org, por, 'quem revê'), grau_id(grau)
    donos = [p for p, c in livro.entregas if c == card]
    if not donos:
        raise ValueError(f'{card} ainda não tem entrega registrada')
    if por in donos:
        raise ValueError('quem fez não revê o próprio grau')
    sobre = donos if de is None else [_peca_de(org, livro, card, grau, de)]
    refeitas = []
    for p in sobre:
        e = livro.entregas[(p, card)]
        peca = e.get('peca') if de is None else grau
        vale = min(grau, peca or grau, key=GRAUS.get)              # o grau do card que baixa leva a peça junto; o que sobe a deixa no grau dela
        a_mais = {'grau': vale} if vale != grau else {}
        if e['grau'] == vale and bool(e.get('peca')) == bool(peca):      # grau confirmado: a conta de quando a entrega entrou fica como está
            refeitas.append({'pessoa': p, 'xp': e['xp'], 'conta': e['conta'], **a_mais})
            continue
        xp, conta = livro.conta(p, card, vale, livro.resultados(p, card), e.get('minutos'), e.get('custo'), e.get('conserta'), e.get('modelo'), bool(peca))
        refeitas.append({'pessoa': p, 'xp': xp, 'conta': conta, **a_mais})
    ev = {'tipo': 'conferencia'} if de is None else {'tipo': 'peca', 'pessoa': sobre[0]}
    ev.update(card=card, grau=grau, por=por, refeitas=refeitas)
    depois = _com(livro, ev)
    pior = [p for p in sobre if _piora(livro, depois, p)]
    podem = [p for p in org.funcionarios if p not in donos and all(p in _livres(org, livro, d) for d in pior)] or _por_ultimo(org, donos)
    if not pior or podem != [por] or any(_setor(org, p) == 'rh' for p in sobre):       # quem fica por último pode não ser do RH
        for p in sobre:
            _do_rh(org, por, p)
    if pior and por not in podem:
        raise _nao_decide(org, livro, por, next(p for p in pior if livro.acusou(por, p)), podem,
                          'baixa o grau de uma entrega dela' if de is None else 'marca uma entrega dela como peça nem baixa o grau dela')
    return dict(ev, motivo=_texto(motivo, 'o motivo (o que o card mudou)'))


def _peca_de(org, livro: Livro, card: str, grau: str, de: str) -> str:
    """De quem é a peça, se ela pode ter este grau."""
    pessoa = _pessoa(org, de, 'de quem é a peça', ativa=False)
    e, teto = livro.entregas.get((pessoa, card)), livro.grau_do_card(card, pessoa)[0]
    if e is None:
        raise ValueError(f'{_nome(org, pessoa)} não tem entrega registrada em {card}')
    if not e.get('aceita_peca'):
        raise ValueError(f'a entrega de {_nome(org, pessoa)} em {card} foi registrada antes de a peça ter grau próprio: segue com o grau do card')
    if GRAUS[grau] > GRAUS[teto]:
        raise ValueError(f'a peça não passa do grau do card, que é {NOME_GRAU[teto]}. Se o card vale mais, reveja antes o grau dele (sem --de)')
    return pessoa


def orientar(org, livro: Livro, pessoa: str, por: str, bem: str, melhorar: str) -> dict:
    """O coordenador escreve o que foi bem e o que melhorar. Vai na orientação de quem começa o próximo trabalho."""
    pessoa, por = _pessoa(org, pessoa, 'quem recebe'), _pessoa(org, por, 'quem orienta')
    _avalia(org, por, pessoa)
    return {'tipo': 'orientacao', 'pessoa': pessoa, 'por': por, 'bem': _texto(bem, 'o que foi bem', 300),
            'melhorar': _texto(melhorar, 'o que melhorar', 300)}


def _avalia(org, por: str, pessoa: str):
    import liga
    certo = liga.avaliador(org, pessoa)
    if por == pessoa:
        raise ValueError('ninguém avalia a si mesmo')
    if por != certo:
        raise ValueError(f'quem avalia {_nome(org, pessoa)} é {_nome(org, certo) if certo != "ceo" else f"o {_dono(org)}"}')


def avaliar(org, livro: Livro, pessoa: str, nota: str, por: str, motivo: str, bem: str = '', melhorar: str = '') -> dict:
    """A avaliação do coordenador. A ruim só passa com a prova no livro, e leva a orientação escrita junto."""
    _no_ar(livro)
    pessoa, por = _pessoa(org, pessoa, 'quem é avaliado'), _pessoa(org, por, 'quem avalia')
    _avalia(org, por, pessoa)
    if nota not in ('boa', 'ruim'):
        raise ValueError(f'nota {nota!r} não existe: use boa ou ruim')
    motivo = _texto(motivo, 'o motivo')
    pode, porque = livro.pode_avaliar_ruim(pessoa)
    novas = livro.novas(pessoa)
    if nota == 'ruim':
        if not pode:
            raise ValueError(f'avaliação ruim recusada: {_nome(org, pessoa)} {porque}')
        bem, melhorar = _texto(bem, 'o que foi bem', 300), _texto(melhorar, 'o que melhorar', 300)
    else:
        voltas, ultimas = livro.com_volta(pessoa)
        if livro.prova_de_ruim(pessoa)[0] or voltas and len(voltas) >= FRACAO_RUIM * ultimas:
            raise ValueError(f'avaliação boa recusada: {len(voltas)} das últimas {ultimas} entregas voltaram ({", ".join(voltas)})')
        if len(novas) < (MIN_NOVAS if livro.ruins(pessoa) else 1):
            raise ValueError(f'avaliação boa recusada: {_nome(org, pessoa)} tem {len(novas)} entregas novas'
                             + (f', e apagar a ruim pede {MIN_NOVAS}' if livro.ruins(pessoa) else ''))
        porque = f'{len(novas)} entregas novas'
    ev = {'tipo': 'avaliacao', 'pessoa': pessoa, 'nota': nota, 'por': por, 'motivo': motivo, 'provas': porque}
    return dict(ev, bem=str(bem).strip(), melhorar=str(melhorar).strip()) if bem or melhorar else ev


def _conferiu(org, livro: Livro, conferiu: str, pessoa: str, por: str) -> str:
    """Quem confere as provas do aviso e da saída: alguém de fora, que não acusou a pessoa de nada."""
    conferiu = _pessoa(org, conferiu, 'quem conferiu as provas')
    if org.funcionarios[conferiu]['setor'] in {org.funcionarios[pessoa]['setor'], org.funcionarios[por]['setor'], 'rh'}:
        raise ValueError('as provas são conferidas por alguém de fora do setor da pessoa, de fora do RH e de fora do setor de quem decide')
    if any(a['por'] == conferiu for a in livro.ruins(pessoa)):
        raise ValueError(f'{_nome(org, conferiu)} deu a avaliação ruim: quem acusa não confere a própria prova')
    if livro.acusou(conferiu, pessoa):
        raise ValueError(f'{_nome(org, conferiu)} registrou falha de {_nome(org, pessoa)}: quem acusa não confere a própria prova')
    return conferiu


def avisar(org, livro: Livro, pessoa: str, por: str, conferiu: str, motivo: str) -> dict:
    """O aviso do RH, depois da segunda avaliação ruim."""
    _no_ar(livro)
    pessoa, por = _pessoa(org, pessoa, 'quem recebe'), _pessoa(org, por, 'quem avisa')
    _decide(org, livro, por, pessoa)
    ruins = livro.ruins(pessoa)
    if len(ruins) < 2:
        raise ValueError(f'{_nome(org, pessoa)} tem {len(ruins)} avaliação ruim valendo: o aviso vem depois da segunda')
    if livro.aviso(pessoa):
        raise ValueError(f'{_nome(org, pessoa)} já tem aviso')
    return {'tipo': 'aviso', 'pessoa': pessoa, 'por': por, 'conferiu': _conferiu(org, livro, conferiu, pessoa, por),
            'motivo': _texto(motivo, 'o motivo'), 'provas': [r['provas'] for r in ruins]}


def desligar(org, livro: Livro, pessoa: str, por: str, conferiu: str, motivo: str, interino: str | None = None) -> dict:
    """A saída: só com aviso dado e uma avaliação ruim depois dele. Quem coordena deixa um interino do setor."""
    _no_ar(livro)
    pessoa, por = _pessoa(org, pessoa, 'quem sai'), _pessoa(org, por, 'quem decide')
    _decide(org, livro, por, pessoa)
    if livro.situacao(pessoa)['id'] != 'decisao':
        raise ValueError(f'saída recusada: {_nome(org, pessoa)} está "{livro.situacao(pessoa)["texto"]}". A saída vem depois da '
                         'orientação, do aviso do RH e de mais uma avaliação ruim')
    f = org.funcionarios[pessoa]
    if coordena(org, pessoa):
        colegas = [x for x in org.setores[f['setor']]['funcionarios'] if x != pessoa]
        interino = achar(org, interino)
        if interino not in colegas:
            raise ValueError('quem coordena só sai com um interino do mesmo setor (--interino): '
                             + (', '.join(_nome(org, x) for x in colegas) or 'o setor não tem mais ninguém, contrate antes'))
    else:
        interino = None
    ev = {'tipo': 'saida', 'pessoa': pessoa, 'nome': f['nome'], 'por': por, 'conferiu': _conferiu(org, livro, conferiu, pessoa, por),
          'motivo': _texto(motivo, 'o motivo'), 'provas': [r['provas'] for r in livro.ruins(pessoa)]}
    return _setor_com_coordenador(org, livro, dict(ev, interino=interino) if interino else ev)


def contratar(org, livro: Livro, vaga: str, novo_id: str, nome: str, por: str, orientacao: str, figura: bool = True) -> dict:
    """Outra pessoa na vaga de quem saiu: nome e figura novos, o mesmo nível de modelo, e a orientação da vaga corrigida pelo
    que derrubou a anterior. `figura`: a dela já está no tema (sem figura, a pessoa não entra)."""
    vaga, por = _pessoa(org, vaga, 'vaga', ativa=False), _pessoa(org, por, 'quem contrata')
    _do_rh(org, por, vaga)
    if vaga not in livro.saidas:
        raise ValueError(f'{_nome(org, vaga)} não saiu: não há vaga')
    if vaga in livro.contratacoes:
        raise ValueError(f'a vaga já é de {livro.contratacoes[vaga]["nome"]}')
    novo_id, nome = str(novo_id or '').strip().lower(), _texto(nome, 'o nome', 40)
    if not re.fullmatch(r'[a-z][a-z0-9-]{1,30}', novo_id):
        raise ValueError(f'id {novo_id!r}: use letras minúsculas, sem acento nem espaço')
    usados = {x for f in livro.todos if f['tipo'] == 'contratacao' for x in (f['novo'], f['nome'])}
    if novo_id in org.funcionarios or novo_id in usados or achar(org, nome) or nome in usados:
        raise ValueError(f'{nome} ({novo_id}): nome ou id que o estúdio já usou')
    if not figura:
        raise ValueError(f'a figura de {nome} ainda não está no tema: peça à Arte antes de contratar')
    return _setor_com_coordenador(org, livro, {
        'tipo': 'contratacao', 'vaga': vaga, 'novo': novo_id, 'nome': nome, 'por': por,
        'orientacao': _texto(orientacao, 'a orientação da vaga (o que derrubou quem saiu e como evitar)', 600)})


def _piora(antes: Livro, depois: Livro, pessoa: str) -> str:
    """O que a pessoa perde de um livro para o outro: 'caso', se fica mais perto da saída (uma avaliação ruim volta a valer, a boa some, ou
    ela deixa de estar na casa); 'conta', se some uma entrega que não pesa contra ela, cai o XP de uma que fica, ou o que ela ainda pode vir a
    pagar, ou cresce a prova para uma avaliação ruim; vazio, se nada piora. A acusação que sai leva o que pagou, e isso não é piorar."""
    na_casa = lambda l: pessoa not in {c['novo'] for c in antes.contratacoes.values()} - {c['novo'] for c in l.contratacoes.values()}
    boas = lambda l: sum(a['pessoa'] == pessoa and a['nota'] == 'boa' for a in l.avaliacoes)
    # até onde a entrega sobe com o card: a peça para no grau dela, e esse limite baixa mesmo quando o XP de hoje não muda
    teto = lambda e: GRAUS[e['peca']] if e.get('peca') else math.inf
    passo = lambda l: (not na_casa(l), PASSOS.index(l.situacao(pessoa)['id']), len(l.ruins(pessoa)), -boas(l))
    if passo(antes) != passo(depois):
        return 'caso' if passo(depois) > passo(antes) else ''
    for e in antes.de(pessoa):
        fica = depois.entregas.get((pessoa, e['card']))
        if (fica['xp'] < e['xp'] or teto(fica) < teto(e)) if fica else not RESULTADOS[e['resultado']][3]:
            return 'conta'
    def prova(l):
        voltas, ultimas = l.com_volta(pessoa)
        return l.prova_de_ruim(pessoa)[0], len(voltas) / max(1, ultimas)
    return 'conta' if prova(depois) > prova(antes) else ''


def _com(livro: Livro, ev: dict) -> Livro:
    """O livro como ficaria com mais este registro."""
    return Livro([*livro.todos, dict({'id': livro.proximo_id, 'em': livro.agora or time.time()}, **ev)])


def _por_ultimo(org, sobre) -> list[str]:
    """Quem decide quando não há ninguém livre: a Direção, ou quem coordena o RH, e nunca de quem é o registro."""
    do_rh = [p for p, f in org.funcionarios.items() if f['setor'] == 'rh' and not f.get('saiu')]
    return [p for p in (direcao(org), org.coordenador('rh'), *do_rh) if p and p not in sobre][:1]


def _quem_desfaz(org, livro: Livro, alvo: dict, sobre: set) -> tuple[list[str], dict[str, str]]:
    """(quem pode desfazer o registro, quem fica pior sem ele). A regra é uma, pelo efeito e não pelo tipo do registro (Gerência, 2026-12-22): quem registrou falha da pessoa não desfaz nada que a deixe pior, e o que a põe mais perto da saída se decide como o aviso.
    `sobre`: de quem é o registro, que nunca o desfaz. Sem ninguém livre, a regra não vale para quem fica por último."""
    direc, do_rh = direcao(org), [p for p, f in org.funcionarios.items() if f['setor'] == 'rh' and not f.get('saiu')]
    depois = _com(livro, {'tipo': 'desfazer', 'fato': alvo['id']})
    podem = [p for p in dict.fromkeys((*do_rh, direc)) if p and p not in sobre]
    conhecidas = {p for p, _ in livro.entregas} | {a['pessoa'] for a in livro.avaliacoes} | {c['novo'] for c in livro.contratacoes.values()}
    pior = {p: e for p in sorted(conhecidas) if (e := _piora(livro, depois, p))}
    for pessoa, efeito in pior.items():
        decide = quem_decide(org, livro, pessoa) if efeito == 'caso' else do_rh
        ultima = efeito == 'caso' and decide == [direc]
        podem = [p for p in podem if ultima and p == direc or p in (*decide, direc) and not livro.acusou(p, pessoa)]
    return podem or _por_ultimo(org, sobre), pior


def desfazer(org, livro: Livro, fato: int, por: str, motivo: str) -> dict:
    """Desfaz um registro, sem apagá-lo. É do RH ou da Direção (a pedido do dono); quem tem interesse nele não desfaz (`_quem_desfaz`)."""
    por = _pessoa(org, por, 'quem desfaz')
    alvo = next((f for f in livro.fatos if f['id'] == int(fato)), None)
    if alvo is None or alvo['tipo'] == 'inicio':
        raise ValueError(f'registro {fato} não existe ou já foi desfeito')
    if org.funcionarios[por]['setor'] != 'rh' and por != direcao(org):
        raise ValueError('só o RH e a Direção desfazem um registro')
    sobre = {p for p in (alvo.get('pessoa'), alvo.get('novo'), *(r['pessoa'] for r in alvo.get('refeitas') or [])) if p}
    if por in sobre:
        raise ValueError('ninguém desfaz um registro sobre si mesmo')
    if alvo['tipo'] in ('conferencia', 'peca'):             # a mesma regra de quem dá o grau
        sobre |= set(livro.donos(alvo['card']))
        if por in sobre:
            raise ValueError(f'quem fez parte de {alvo["card"]} não desfaz um grau dado nele')
    for p in livro.pilha.values():
        if any(i == alvo['id'] for i, _ in p) and p[-1][0] != alvo['id']:
            raise ValueError(f'há um registro mais novo sobre a mesma entrega: desfaça antes o {p[-1][0]}')
    if alvo['tipo'] == 'saida' and alvo['pessoa'] in livro.contratacoes:
        raise ValueError(f'a vaga já é de {livro.contratacoes[alvo["pessoa"]]["nome"]}: desfaça antes a contratação '
                         f'(registro {livro.contratacoes[alvo["pessoa"]]["id"]})')
    if alvo['tipo'] == 'contratacao' and alvo['novo'] in livro.saidas:
        raise ValueError(f'{alvo["nome"]} já saiu: o registro fica no histórico')
    podem, pior = _quem_desfaz(org, livro, alvo, sobre)
    if por not in podem:
        de_quem = next((p for p in pior if livro.acusou(por, p)), next(iter(pior)))
        raise _nao_decide(org, livro, por, de_quem, podem, 'desfaz o que conta a favor dela')
    return _setor_com_coordenador(org, livro, {'tipo': 'desfazer', 'fato': alvo['id'], 'por': por, 'motivo': _texto(motivo, 'o motivo')})


# ------------------------------------------------------------------ o quadro: saídas e contratações por cima do organograma


def aplicar(d: dict, livro: Livro) -> dict:
    """O organograma (o dict do TOML) com as saídas e as contratações. Quem saiu fica na lista com `saiu`, sem skills nem lugar
    de padrão; quem entrou herda a ficha da vaga (setor, cargo, modelo) e tudo que apontava para ela."""
    if not livro.saidas:
        return d
    d = dict(d, funcionario=[dict(f) for f in d.get('funcionario') or []], setor=[dict(s) for s in d.get('setor') or []])
    for vaga, s in livro.saidas.items():
        i = next((n for n, f in enumerate(d['funcionario']) if f.get('id') == vaga), None)
        if i is None:                                # a pessoa já não está no organograma: não há o que trocar
            continue
        antes = d['funcionario'][i]
        c = livro.contratacoes.get(vaga)
        d['funcionario'][i] = dict(antes, skills=[], padrao=False, saiu={'em': s['em'], 'motivo': s['motivo'], 'fato': s['id']})
        if c:
            novo = {k: v for k, v in antes.items() if k not in ('nome', 'personagem')}
            d['funcionario'].insert(i + 1, dict(novo, id=c['novo'], nome=c['nome'], entrou={'em': c['em'], 'vaga': vaga}))
    for s in d['setor']:
        if s.get('coordenador') in livro.saidas:
            s['coordenador'] = _na_coordenacao(livro, s['coordenador'])
    d['avisos_do_rh'] = _com_quem_coordene(d, livro)
    dono, coord_de = {f.get('id'): f for f in d['funcionario']}, {x.get('id'): x.get('coordenador') for x in d['setor']}
    trocas = {}
    for vaga in filter(dono.get, livro.saidas):      # o que apontava para quem saiu vai para quem está na vaga ou, sem ninguém, para quem coordena
        p, vistas = vaga, set()
        while p in livro.contratacoes and p not in vistas:
            vistas.add(p)
            p = livro.contratacoes[p]['novo']
        trocas[vaga] = p if (dono.get(p) or {'saiu': 1}).get('saiu') is None else coord_de.get(dono[vaga].get('setor'))
    for secao in ('delegacao', 'rota_descricao', 'rota_ferramenta'):
        if d.get(secao):
            d[secao] = [dict(x, funcionario=trocas[x['funcionario']]) if isinstance(x, dict) and x.get('funcionario') in trocas else x for x in d[secao]]
    if (d.get('mensageira') or {}).get('funcionario') in trocas:
        d['mensageira'] = dict(d['mensageira'], funcionario=trocas[d['mensageira']['funcionario']])
    return d


def _na_coordenacao(livro: Livro, pessoa: str | None) -> str | None:
    """Quem coordena no lugar de `pessoa`: quem entrou na vaga dela ou, enquanto a vaga espera dono, o interino (e o interino dele). Quem
    entra na vaga de um interino que saiu herda o trabalho dele, e não a coordenação."""
    vistas, da_vaga = set(), True
    while pessoa in livro.saidas and pessoa not in vistas:
        vistas.add(pessoa)
        novo = livro.contratacoes.get(pessoa) if da_vaga else None
        pessoa, da_vaga = (novo['novo'], True) if novo else (livro.saidas[pessoa].get('interino'), False)
    return pessoa


def _ativo(d: dict, pessoa: str | None, setor: str | None) -> bool:
    return any(f.get('id') == pessoa and f.get('setor') == setor and not f.get('saiu') for f in d['funcionario'])


def _com_quem_coordene(d: dict, livro: Livro) -> list[str]:
    """O livro pode deixar um setor sem quem o coordene (um interino que também saiu, uma linha escrita à mão), e sem coordenador o
    organograma não abre: o painel não sobe e o gancho se cala. Coordena o primeiro que está no setor, e o aviso diz até quando."""
    avisos, mexidos = [], {f.get('setor') for f in d['funcionario'] if f.get('id') in livro.saidas}
    for s in d['setor']:
        if s.get('id') not in mexidos or _ativo(d, s.get('coordenador'), s['id']):
            continue
        do_setor = [f for f in d['funcionario'] if f.get('setor') == s['id']]
        fica = next((f for f in do_setor if not f.get('saiu')), None)
        s['coordenador'] = (fica or do_setor[0])['id']
        nome = s.get('nome') or s['id']
        avisos.append(f'{nome} está sem quem coordena no livro do RH: '
                      + (f'{fica.get("personagem") or fica.get("nome") or fica["id"]} coordena até a vaga ter dono' if fica else 'todos saíram, e as vagas esperam dono'))
    return avisos


def _setor_com_coordenador(org, livro: Livro, ev: dict) -> dict:
    """Recusa o passo que deixaria um setor sem quem o coordene. O que conserta um livro que já está assim passa."""
    cru = getattr(org, 'do_arquivo', None)
    if cru:
        aviso = lambda fatos: aplicar(cru, Livro(fatos)).get('avisos_do_rh') or []
        novos = set(aviso([*livro.todos, dict(ev, id=livro.proximo_id, em=livro.agora or time.time())])) - set(aviso(livro.todos))
        if novos:
            setor = sorted(novos)[0].split(' está sem quem coordena')[0]
            raise ValueError(f'com isso {setor} ficaria sem quem coordena: o interino dele também saiu. Desfaça antes a saída do interino, ou '
                             'contrate para a vaga de quem coordenava')
    return ev


def do_organograma(d: dict, dados: str | None) -> dict:
    """`aplicar` com o livro da pasta de dados, numa casa que tem a conta por entrega; nas outras, o dict como veio."""
    return aplicar(d, ler(dados)) if dados and ligada(d) else d


# ------------------------------------------------------------------ a orientação de quem começa


def pede_orientacao(pedido: str, nomes) -> bool:
    """O pedido a um subagente manda rodar a orientação da pessoa (`bin/estudio orientacao <nome>`)? Só citá-la, ou mandar não a
    rodar, não vale."""
    certos = {sem_acento(n) for n in nomes if n}
    return any(m.group(2) in certos and not m.group(1) for m in re.finditer(
        r'(\bnao rode\s+\S*?)?(?:estudio|\$e)["\'`]?\s+orientacao\s+["\'`]?([a-z0-9-]+)', sem_acento(pedido)))


SEM_ORIENTACAO = 'Sem orientação agora: {}. Diga isso ao Gerente e siga com o trabalho.'


def _num(n) -> str:
    return f'{n:,}'.replace(',', '.')


def orientacao(org, livro: Livro, docs: list[dict], pessoa: str, dia: str, bonus: dict | None = None) -> str:
    """O que a pessoa lê antes de começar: como está, o que foi bem, o que melhorar, o que rende e a quem pedir ajuda."""
    import liga
    if livro.fechado:
        return SEM_ORIENTACAO.format(livro.fechado)
    f = org.funcionarios[pessoa]
    cfg = org.liga
    rk = liga.rankings(docs, org, dia, bonus=bonus)
    tot = next((x for x in rk['funcionarios_total'] if x['id'] == pessoa), {'xp': 0})
    p = liga.progresso(tot['xp'], liga.bonus_por_func(bonus or {}).get(pessoa, 0))
    corrida = [x for x in rk['funcionarios_semana'] if x['xp'] > 0]
    lugar = next((i for i, x in enumerate(corrida, 1) if x['id'] == pessoa), None)
    semana = next((x['xp'] for x in corrida if x['id'] == pessoa), 0)
    top = cfg['bonus_top']
    if lugar and lugar <= top:
        falta = f'{lugar}º, dentro dos {top} que ganham {cfg["bonus_nome"]} na sexta'
    elif len(corrida) >= top:
        falta = f'{f"{lugar}º" if lugar else "ainda sem lugar"}; faltam {corrida[top - 1]["xp"] - semana + 1} XP para entrar nos {top} que ganham {cfg["bonus_nome"]}'
    else:
        falta = f'ainda há lugar entre os {top} que ganham {cfg["bonus_nome"]} na sexta'
    avaliador = liga.avaliador(org, pessoa)
    quem = _nome(org, avaliador) if avaliador != 'ceo' else _dono(org)
    bem, melhorar = _bem_e_melhorar(org, livro, pessoa)
    linhas = [
        f'Orientação de {f["nome"]} · {f.get("cargo", "")}',
        f'Nível {p["nivel"]}, {liga.patente(p["nivel"], cfg["patentes"])["nome"]}, {_num(p["xp"])} XP; faltam '
        f'{_num(max(0, p["ate"] - p["xp"]))} para o próximo. Semana: {_num(semana)} XP, {falta}.',
        f'O que foi bem: {bem}',
        f'O que melhorar: {melhorar}',
        f'Situação: {livro.situacao(pessoa)["texto"]}.',
        f'O que rende: entrega limpa que entra na main (simples {GRAUS["simples"]}, médio {GRAUS["medio"]}, difícil {GRAUS["dificil"]} XP), e até '
        'mais 25% pelo tempo e 25% pelos tokens, contra tarefas do mesmo grau (os tokens, no mesmo modelo). Falha que você mesmo conta não tira nada do grau.',
        'O que não rende: consertar a própria falha noutro card não paga de novo; portão pulado e resultado inflado zeram a entrega e tiram do '
        'próximo bônus. Queda, limite, espera por '
        'outro setor e entrega que voltou por falha da casa não contam contra você.',
        f'Travou? Diga cedo: {quem} ajuda, e pedir ajuda não tira ponto.',
    ]
    vaga = next((c for c in livro.contratacoes.values() if c['novo'] == pessoa), None)
    da_vaga = vaga['orientacao'] if vaga else f.get('orientacao')        # sem contratação no livro (vaga nova), a do organograma
    if da_vaga:
        linhas.insert(4, f'Desta vaga: {da_vaga}')
    if coordena(org, pessoa):
        linhas.insert(-1, _do_setor(org, livro, f['setor'], pessoa, dia, {d['dia']: d for d in docs}))
    return '\n'.join(linhas)


def _bem_e_melhorar(org, livro: Livro, pessoa: str) -> tuple[str, str]:
    """O que o avaliador escreveu por último, com o que aconteceu depois; sem isso, o que o livro mostra."""
    escritas = [x for x in (*livro.orientacoes, *livro.avaliacoes) if x['pessoa'] == pessoa and x.get('bem') and x.get('melhorar')]
    ent = livro.de(pessoa)
    limpas = [e['card'] for e in ent if e['resultado'] == 'limpa']
    volta = max((e for e in ent if RESULTADOS[e['resultado']][3]), key=lambda e: e['mudou_em'], default=None)      # a falha mais nova, e não o card mais novo
    voltou = volta and f'{volta["card"]}, {o_que_vale(livro.resultados(pessoa, volta["card"]))[1]}: {volta["prova"]}'
    if escritas:
        u = max(escritas, key=lambda x: (x['em'], x['id']))
        novas = [e['card'] for e in ent if e['resultado'] == 'limpa' and e['desde'] > u['em']]
        junto = lambda recado, depois: f'{recado}{"" if recado[-1] in ".!?" else "."} Depois disso, {depois}' if depois else recado
        return (junto(u['bem'], novas and f'limpas: {", ".join(novas[-3:])}.'),
                junto(u['melhorar'], volta and volta['mudou_em'] > u['em'] and voltou))
    bem = (f'{len(limpas)} de {len(ent)} entregas limpas ({", ".join(limpas[-3:])})' if limpas else
           f'ainda sem entrega {"limpa" if ent else "conferida"} nesta conta')
    return bem, voltou or 'nada anotado'


def _do_setor(org, livro: Livro, setor: str, coord: str, dia: str, docs: dict) -> str:
    """A linha a mais do coordenador: quanto o setor rende para ele, quem precisa de ajuda e quem merece reconhecimento."""
    import liga
    _, de, _ = liga.semana_da_corrida(dia, True)
    parte = livro.parte_do_setor(org, setor, de, dia, docs)
    outros = [x for x in org.setores[setor]['funcionarios'] if x != coord]
    ajuda = [_nome(org, x) for x in outros if livro.situacao(x)['id'] != 'em_dia' or livro.prova_de_ruim(x)[0]]
    limpas = {x: sum(e['resultado'] == 'limpa' and dia_de(e['desde']) >= de for e in livro.de(x)) for x in outros}
    destaque = [f'{_nome(org, x)} ({n} limpas)' for x, n in sorted(limpas.items(), key=lambda i: -i[1]) if n][:2]
    sem_grau = [c for c in parte['esperando']]
    return (f'Seu setor: a média das {parte["pessoas"]} pessoas na semana é {parte["media"]:g} XP ({parte["rotina"]:g} de rotina), e metade dela é sua '
            f'({parte["xp"]} XP). '
            f'Precisam de ajuda: {", ".join(ajuda) or "ninguém"}. Merecem reconhecimento: {", ".join(destaque) or "sem entrega limpa ainda"}.'
            + (f' Esperam a revisão do RH: {", ".join(sem_grau)}.' if sem_grau else '')
            + f' Dê o grau de cada card antes de ele começar (`{casa.comando()} xp grau`).')


# ------------------------------------------------------------------ a rotina sem card e a tabela da conta


def xp_da_rotina(m: dict) -> tuple[str, int] | None:
    """(rótulo, XP) das rotinas sem card do dia, com o teto; None sem nenhuma."""
    simples, julga = int(m.get('rotinas') or 0), int(m.get('rotinas_julgamento') or 0)
    if not simples and not julga:
        return None
    n = simples + julga
    return f'{n} rotina{"s" if n > 1 else ""} sem card (teto {TETO_ROTINA} por dia)', min(TETO_ROTINA, simples * ROTINA_XP + julga * JULGAMENTO_XP)


def rotina_limpa(m: dict) -> int:
    """Os pontos das rotinas do dia que acabaram sem erro e sem recusa: os que entram na média do setor, com o mesmo teto."""
    return min(TETO_ROTINA, int(m.get('rotinas_limpas') or 0) * ROTINA_XP + int(m.get('rotinas_julgamento_limpas') or 0) * JULGAMENTO_XP)


def tabela(cfg: dict) -> dict:
    """A conta, em linhas que a aba Liga mostra."""
    pct = lambda v: f'{v:.0%}'
    return {
        'graus': [{'nome': NOME_GRAU[g], 'xp': x} for g, x in GRAUS.items()],
        'resultados': [{'nome': r[0], 'paga': pct(r[1]), 'bonus': 'inteiro' if r[2] == 1 else 'metade' if r[2] else 'nenhum'}
                       for r in RESULTADOS.values()],
        'bonus': pct(BONUS_MAX), 'comparar': MIN_COMPARAR, 'piso': PISO_MINUTOS, 'rotina': ROTINA_XP, 'julgamento': JULGAMENTO_XP, 'teto_rotina': TETO_ROTINA,
        'bonus_nome': cfg['bonus_nome'],
    }


# ------------------------------------------------------------------ o que o painel mostra


def _hora(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')


def frase(org, f: dict) -> str:
    """Um fato do livro numa linha, para o relatório e o painel."""
    n = lambda x: _nome(org, x)
    t = f['tipo']
    if t == 'aviso':
        return f'Aviso do RH a {n(f["pessoa"])}: {f["motivo"]} (decidiu {n(f["por"])}, conferiu {n(f["conferiu"])})'
    if t == 'saida':
        return f'{f["nome"]} saiu do quadro: {f["motivo"]} (decidiu {n(f["por"])}, conferiu {n(f["conferiu"])}; desfaz com `rh desfazer {f["id"]}`)'
    if t == 'contratacao':
        return f'{f["nome"]} entrou na vaga de {n(f["vaga"])} (contratou {n(f["por"])})'
    if t == 'avaliacao':
        return f'Avaliação {f["nota"]} de {n(f["pessoa"])}, por {n(f["por"])}: {f["motivo"]} ({f["provas"]})'
    if t == 'orientacao':
        return f'{n(f["por"])} orientou {n(f["pessoa"])}: {f["melhorar"]}'
    if t == 'falha':
        return f'Rotina {f["rotina"]} de {n(f["pessoa"])} com falha ({f["card"]}), fora da média do setor: {f["prova"]} (viu {n(f["por"])})'
    if t == 'desfazer':
        return f'Registro {f["fato"]} desfeito por {n(f["por"])}: {f["motivo"]}'
    return ''


def resumo(org, livro: Livro, dias: int = 14, agora: float | None = None) -> dict:
    """O que a aba Liga e o relatório mostram do RH: as decisões, a situação de quem não está em dia e as vagas abertas."""
    desde = (agora or time.time()) - timedelta(days=dias).total_seconds()
    decisoes = [{'id': f['id'], 'em': f['em'], 'tipo': f['tipo'], 'texto': frase(org, f), 'desfeito': f['id'] in livro.desfeitos}
                for f in livro.todos if f['em'] >= desde and frase(org, f)]
    return {
        'inicio': livro.inicio, 'avisos': [*livro.problemas(), *(getattr(org, 'avisos_do_rh', None) or ())],
        'decisoes': decisoes[::-1],
        'situacoes': [{**livro.situacao(fid), 'id': fid, 'nome': f['nome'], 'setor': f['setor']}
                      for fid, f in org.funcionarios.items() if not f.get('saiu') and livro.ruins(fid)],
        'vagas': [{'id': p, 'nome': s['nome'], 'setor': (org.funcionarios.get(p) or {}).get('setor'), 'em': s['em'], 'motivo': s['motivo']}
                  for p, s in livro.saidas.items() if p not in livro.contratacoes],
    }


def ficha(livro: Livro, pessoa: str) -> dict:
    """A parte da ficha: a situação e as últimas entregas, com a conta de cada uma."""
    return {'situacao': livro.situacao(pessoa),
            'entregas': [{k: e.get(k) for k in ('id', 'card', 'grau', 'resultado', 'xp', 'conta', 'prova', 'por', 'em')}
                         | {'resultado_nome': o_que_vale(livro.resultados(pessoa, e['card']))[1], 'grau_nome': nome_do_grau(e['grau'], e.get('peca')),
                            'revisto': e['card'] in livro.revistos}
                         for e in livro.de(pessoa)[-8:]][::-1]}

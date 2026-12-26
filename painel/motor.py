"""Motor da empresa virtual: transforma os eventos dos hooks em estado (setores, funcionários, cards).

Conceitos:
- worker: quem está trabalhando de verdade — uma sessão do agente ('sessao'), um subagente
  ('subagente') ou um atendimento rápido de outro setor ('pontual', ex.: lançar horas, postar no chat).
- funcionário: a persona do organograma que "veste" o worker. O roteamento decide o setor pela skill,
  pelo tipo do agente, pela descrição ou pela ferramenta; o motor aloca um funcionário livre do setor
  (ou um freela, se o setor estiver lotado e o trabalho não for de ninguém; com `[empresa] freela = false`,
  quem tem menos trabalho).
- card: chave do rastreador (as de `[rastreador].chaves` do organograma; INT- é sempre a tarefa interna);
  etapa derivada do status do rastreador.

Tudo aqui é puro (sem I/O de rede); o servidor chama processar(evento) e instantaneo().
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from bisect import bisect_right
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache

import config
import jogos
import liga
import rh_fora
import textos

rh = rh_fora.modulo()
CHAVE_INTERNA = 'INT'      # tarefa interna (fora do rastreador): sempre reconhecida


def regex_card(chaves=None) -> tuple[re.Pattern, re.Pattern]:
    """(CARD, CARD_PASTA) das chaves do rastreador. CARD acha "PROJ-12" no texto (grupos: chave, número);
    CARD_PASTA acha a chave no nome de pasta/branch ("api-proj1234"). Sem chaves configuradas, o padrão genérico
    `[A-Z][A-Z0-9]+-\\d+` (maiúsculas, para não pegar palavra comum)."""
    ks = [str(k).strip().upper() for k in (chaves or []) if str(k).strip() and str(k).strip().upper() != CHAVE_INTERNA]
    if ks:
        alt = '|'.join(re.escape(k) for k in ks)
        return (re.compile(rf'\b({alt}|{CHAVE_INTERNA})-(\d+)\b', re.IGNORECASE),
                re.compile(rf'(?<![a-z])({alt})-?(\d{{3,5}})\b', re.IGNORECASE))
    return (re.compile(r'\b([A-Z][A-Z0-9]+)-(\d+)\b'),
            re.compile(r'(?<![A-Za-z0-9])([a-z][a-z0-9]{1,9})-(\d{3,5})\b'))


CARD, CARD_PASTA = regex_card()      # padrão genérico; o Org tem os do organograma (org.rx_card, org.rx_card_pasta)
PAUSA_CAFE = 90          # segundos de café depois de concluir
PONTUAL_DURACAO = 40     # segundos de um atendimento rápido
OCIOSO_SESSAO = 20 * 60  # sessão sem evento vira ociosa
OCIOSO_SUBAGENTE = 45 * 60
CITADAS_MAX = 8          # chaves ainda sem card que um worker guarda (Motor._lembrar)
PAR_TENTATIVAS = 5       # eventos de um subagente pareado por palpite em que o meta.json dele ainda é procurado
AGUARDANDO_MAX = 6 * 3600
MOSTRAR_ENTREGUE = 36 * 3600
DESPACHO_VALIDADE = 8 * 3600   # despacho do painel não entregue ao Gerente expira (a fila não vira surpresa à noite)
GERENTE_FORK_JANELA = 180      # s: o fork aberto até aqui depois do fim da sessão do Gerente continua o Gerente
# `/empresa <arg>` que marca a sessão do Gerente: o operar e os jobs que ele agenda na própria sessão
ARGS_GERENTE = {'operar', 'abertura', 'ronda', 'entrada', 'operacao-estudio', 'impedimentos', 'feedback', 'revisar-time',
                'fechamento', 'fechar'}
COMANDO_OPERAR_PADRAO = '/empresa operar'    # [empresa].comando_operar troca (ex.: "/estudio operar")
# modo "horario": aberto de inicio a fim nos dias marcados. modo "sessao": aberto do `turno abertura` ao
# `turno fechamento`, sem relógio nem prazo; a sessão que sumiu sem fechar é acusada pelo alerta_sem_ronda_min.
EXPEDIENTE_PADRAO = {'inicio': '08:00', 'fim': '18:00', 'dias': [1, 2, 3, 4, 5], 'ronda_min': 30, 'alerta_sem_ronda_min': 50,
                     'modo': 'horario'}
MENSAGEIRA_PADRAO = {'ativa': False, 'funcionario': '', 'prefixo': '[Empresa]', 'ignorar': ['Sent using Claude'],
                     'estado': 'listener-slack.json', 'cron': '*/2 8-18 * * 1-5'}
# nível do modelo -> id concreto no harness (Claude Code por padrão; troque pelos ids do seu harness)
MODELOS_PADRAO = {'forte': 'opus', 'medio': 'sonnet', 'rapido': 'haiku'}
ESFORCOS = config.ESFORCOS
RASTREADOR_PADRAO = {'chaves': [], 'url_card': ''}
GIT_PADRAO = {'org': '', 'canal_revisao': '#revisao'}
# setores com papel no motor, pelo id (todos opcionais): sem o setor, o item cai na sala base (o 1º [[setor]] ou o de
# id "diretoria"). Ver LEIA-ME.md, "Papéis de setor".
PAPEIS = ('diretoria', 'pmo', 'revisao', 'qa', 'devops', 'adm', 'interno', 'revisao-time')
# tipos de subagente sem modelo próprio: o modelo e o esforço vêm de quem abre (a delegação da rotina)
TIPOS_GERAIS = ('general-purpose', 'claude')


def _sem_acento(t: str) -> str:
    return unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode().lower().strip()


def pessoa_de(desc: str | None, funcionarios: dict) -> str | None:
    """O funcionário que a descrição de um subagente nomeia entre parênteses ("critico EST-nn r1 (Dupin)"), pelo nome
    ou pelo id, sem distinguir acento nem caixa; None se nenhum parêntese nomeia alguém do organograma.
    Com `personagem`, valem os dois nomes: o interno ("Dupin", que as regras e as cartas escrevem) e o que o
    painel mostra, venha o funcionário do organograma cru ou do `Org`."""
    nomes = {}
    for fid, f in (funcionarios or {}).items():
        nomes[_sem_acento(fid)] = fid
    for fid, f in (funcionarios or {}).items():
        for campo in ('nome', 'nome_interno', 'personagem'):
            if f.get(campo):
                nomes.setdefault(_sem_acento(f[campo]), fid)
    # o nome que já tem parênteses ("Nome (Apelido)") vem inteiro dentro dos de fora: "card (Nome (Apelido))"
    d = _sem_acento(desc)
    for n in sorted((n for n in nomes if '(' in n), key=len, reverse=True):
        if f'({n})' in d:
            return nomes[n]
    for g in re.findall(r'\(([^()]{1,40})\)', str(desc or '')):
        if _sem_acento(g) in nomes:
            return nomes[_sem_acento(g)]
    return None


def mesmo_modelo(a: str | None, b: str | None) -> bool:
    """O modelo `a` é o `b`? Um contém o outro ("opus" × "claude-opus-5-5") ou as mesmas palavras sem números
    ("claude-opus-5-5" × "claude-opus-5-1"). Sem lista fixa de famílias: serve a qualquer harness."""
    a, b = str(a or '').strip().lower(), str(b or '').strip().lower()
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    pa, pb = set(re.findall(r'[a-z]+', a)), set(re.findall(r'[a-z]+', b))
    return bool(pa) and pa == pb


def estado_expediente(cfg: dict, agora: float, operacao: dict | None = None) -> dict:
    """Aberto agora? Quando fecha / quando abre de novo (horário local). No modo "sessao" quem abre e fecha é o
    turno (`operacao`: abertura e fechamento registrados pelo `turno`), não o relógio."""
    from datetime import timedelta
    if cfg.get('modo') == 'sessao':
        op = operacao or {}
        abriu, fechou = float(op.get('abertura') or 0), float(op.get('fechamento') or 0)
        aberto = bool(abriu) and fechou < abriu <= agora
        return {'aberto': aberto, 'modo': 'sessao', 'inicio': '', 'fim': '', 'dias': sorted(set(cfg.get('dias') or [])),
                'abriu': abriu if aberto else None, 'fecha': None,
                'proxima_abertura': None, 'ronda_min': cfg['ronda_min']}
    dt = datetime.fromtimestamp(agora)
    hi, mi = map(int, cfg['inicio'].split(':'))
    hf, mf = map(int, cfg['fim'].split(':'))
    dias = set(cfg['dias'])
    abre_hoje = dt.replace(hour=hi, minute=mi, second=0, microsecond=0)
    fecha_hoje = dt.replace(hour=hf, minute=mf, second=0, microsecond=0)
    aberto = dt.isoweekday() in dias and abre_hoje <= dt < fecha_hoje
    prox = abre_hoje if (dt.isoweekday() in dias and dt < abre_hoje) else None
    d = abre_hoje
    while prox is None and dias & set(range(1, 8)):       # sem dia de expediente não há próxima abertura
        d += timedelta(days=1)
        if d.isoweekday() in dias:
            prox = d
    return {'aberto': aberto, 'modo': 'horario', 'inicio': cfg['inicio'], 'fim': cfg['fim'], 'dias': sorted(dias),
            'abriu': abre_hoje.timestamp() if aberto else None, 'fecha': fecha_hoje.timestamp() if aberto else None,
            'proxima_abertura': None if aberto or prox is None else prox.timestamp(), 'ronda_min': cfg['ronda_min']}


RONDA_PADRAO = {'intervalo_min': 10, 'parado_dias_uteis': 2, 'espera_alerta_min': 15, 'sync_jira_horas': 4}
# tarefa interna encerrada = o `proximo` começa com "feito", "concluído", "encerrado" ou "nada pendente", ou
# termina em "; nada pendente" (é o que o `card INT-n --proximo "feito: ..."` grava ao fechar).
FIM_INTERNO = re.compile(r'^\s*(feito|conclu[ií]d[oa]|encerrad[oa]|nada pendente)\b|;\s*nada pendente\W*$', re.I)


def dias_uteis(de: float, ate: float) -> int:
    """Dias úteis (seg–sex) completos entre duas datas: de sexta para segunda é 1."""
    from datetime import timedelta
    if not de or ate <= de:
        return 0
    d, fim, n = datetime.fromtimestamp(de).date(), datetime.fromtimestamp(ate).date(), 0
    while d < fim:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def ts_epoch(ts: str | float | None) -> float:
    if isinstance(ts, (int, float)):
        return float(ts)
    if not ts:
        return time.time()
    try:
        return datetime.fromisoformat(str(ts).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return time.time()


def minutos(tempo: str) -> int:
    """'1h 35m' -> 95."""
    total = 0
    for n, u in re.findall(r'(\d+)\s*([hmd])', str(tempo or '')):
        total += int(n) * {'h': 60, 'm': 1, 'd': 480}[u]
    return total


def curto(nome: str | None) -> str:
    return (nome or '').split(':')[-1].strip()


class Org:
    """O organograma (organograma.toml com o que é da casa por cima, ou o arquivo de EMPRESA_CONFIG): setores, funcionários, rotas, etapas e as
    seções de configuração. Config inválida não sobe (ValueError com o motivo)."""

    def __init__(self, caminho: str, dados: str | None = None):
        """`dados`: a pasta de dados da casa. Com a conta por entrega ligada, as saídas e as contratações do livro do RH entram
        por cima do arquivo (`rh.aplicar`)."""
        self.do_arquivo = config.ler(caminho)
        d = rh.do_organograma(self.do_arquivo, dados)
        self.avisos_do_rh = list(d.get('avisos_do_rh') or [])      # o que o livro do RH deixou torto no quadro, ou o rh.py que não abriu
        self.caminho = caminho
        self.empresa = d.get('empresa', {})
        # com `freela = false`, setor cheio não chama freela (ver Motor._menos_ocupada); sem a chave (o kit), chama
        self.sem_freela = self.empresa.get('freela') is False
        self.setores = {s['id']: dict(s, funcionarios=[]) for s in d.get('setor', [])}
        if not self.setores:
            raise ValueError('organograma sem [[setor]]')
        self.funcionarios = {}
        self.skill_func: dict[str, str] = {}
        for f in d.get('funcionario', []):
            if f.get('setor') not in self.setores:
                raise ValueError(f'[[funcionario]] "{f.get("id")}": setor "{f.get("setor")}" não existe')
            self.funcionarios[f['id']] = dict(f)
            # `personagem`: o nome que o painel mostra no lugar do nome da pessoa. A chave (`id`) não muda, e o nome de
            # antes fica em `nome_interno` (é o que as cartas, as regras e as skills escrevem).
            if f.get('personagem'):
                self.funcionarios[f['id']].update(nome=str(f['personagem']), nome_interno=f.get('nome', f['id']))
            if f.get('saiu'):                 # fica só o nome, para o que a pessoa fez e gastou: sem mesa e sem trabalho novo
                continue
            self.setores[f['setor']]['funcionarios'].append(f['id'])
            for s in f.get('skills', []):
                self.skill_func[s.lower()] = f['id']
        self.rastreador = dict(RASTREADOR_PADRAO, **d.get('rastreador', {}))
        self.chaves = [str(k).upper() for k in self.rastreador.get('chaves') or []]
        self.rx_card, self.rx_card_pasta = regex_card(self.chaves)
        # rastreador com retrato do board (`tipo = "trello"`): chave citada em texto só vira card se o card é conhecido
        # (Motor._citados). Sem o campo, como no kit, toda chave citada cria o card.
        self.card_so_conhecido = str(self.rastreador.get('tipo') or '').strip().lower() == 'trello'
        self.git = dict(GIT_PADRAO, **d.get('git', {}))
        # `[git] prs = false`: casa sem PR, o painel não chama o gh. Sem a chave, como no kit, acompanha os PRs;
        # a fila de PRs de colegas é do setor da revisão do time, e sem ele não é pedida.
        prs = self.git.get('prs', True)
        if not isinstance(prs, bool):
            raise ValueError(f'[git] prs: use true ou false, sem aspas (veio {prs!r})')
        self.tem_prs, self.tem_fila_time = prs, prs and 'revisao-time' in self.setores
        self.modelos = dict(MODELOS_PADRAO, **d.get('modelos', {}))
        self.modelos_anteriores = self._modelos_anteriores(d.get('modelo_anterior'))
        self.liga = liga.config(d.get('liga'))
        self._validar()
        self.rotas_desc = [(re.compile(r['padrao'], re.I), r['setor'], r.get('funcionario'))
                           for r in d.get('rota_descricao', [])]
        self.rotas_ferr = [(re.compile(r['ferramenta'], re.I),
                            re.compile(r['resumo'], re.I) if r.get('resumo') else None,
                            r['setor'], r.get('funcionario'))
                           for r in d.get('rota_ferramenta', [])]
        # atendimento de canal (ex.: a mensageira no DM do CEO): vale mesmo com a sessão na mesma sala (a da Diretoria,
        # onde o Gerente senta) e não se liga ao card em que a sessão estava (o DM não é de card)
        self.funcs_canal: set[str] = set()
        self.mensageira = self._mensageira(d)
        if self.mensageira:
            fid = self.mensageira['funcionario']
            self.rotas_ferr.insert(0, (re.compile(r'Slack__slack_(read_channel|read_thread|send_message|add_reaction)$', re.I),
                                       re.compile(rf'\b{re.escape(self.mensageira["canal"])}\b'),
                                       self.funcionarios[fid]['setor'], fid))
            self.funcs_canal.add(fid)
        self.delegacao = [x for x in d.get('delegacao', []) if isinstance(x, dict) and x.get('rotina')]
        # nomes das rotinas, a mais longa primeiro ("card-arte" antes de "card"): descrição de subagente que começa
        # por um deles declara a rotina (rotina_de)
        self.rotinas = tuple(sorted({str(x['rotina']).lower() for x in self.delegacao}, key=lambda r: (-len(r), r)))
        self.donos_anteriores = self._donos_anteriores(d.get('dono_anterior'), dados)
        self.etapas = d.get('etapa', [])
        self.skills_pontuais = {x.lower() for x in self.empresa.get('skills_pontuais', [])}
        self.ronda = dict(RONDA_PADRAO, **d.get('ronda', {}))
        self.expediente = dict(EXPEDIENTE_PADRAO, **d.get('expediente', {}))
        self.status_etapa = {}
        for e in self.etapas:
            for s in e.get('status', []):
                self.status_etapa[s.lower()] = e['id']
        # os nomes de lista que a casa conhece: `card --status` também recebe frase ("pronto para integrar"), que não é uma
        self.listas = set(self.status_etapa) | {str(x).lower() for regra in ('listas_ignoradas', 'listas_bloqueio', 'listas_pergunta')
                                                for x in self.rastreador.get(regra) or []}
        # sala base (Gerente, sessões sem rota, CEO) e sala de execução (trabalho delegado sem pista)
        self.setor_base = 'diretoria' if 'diretoria' in self.setores else next(iter(self.setores))
        squads = self.squads()
        self.setor_execucao = squads[0] if squads else self.setor_base
        # comando que abre a operação (a sessão do Gerente): "/empresa operar" ou o de [empresa].comando_operar
        self.comando_operar = str(self.empresa.get('comando_operar') or COMANDO_OPERAR_PADRAO).strip()
        self.comando_base = self.comando_operar.split()[0]
        self.proximo_etapa = {e['id']: str(e['proximo']).strip() for e in self.etapas if str(e.get('proximo') or '').strip()}

    def _validar(self):
        """Coordenador do próprio setor em todo setor; modelo é um nível de [modelos]; esforço conhecido."""
        for k, v in self.modelos.items():
            if not str(v or '').strip():
                raise ValueError(f'[modelos] {k} sem id de modelo')
        for sid, s in self.setores.items():
            co = s.get('coordenador')
            if not co:
                raise ValueError(f'[[setor]] "{sid}" sem coordenador')
            if (self.funcionarios.get(co) or {}).get('setor') != sid:
                raise ValueError(f'[[setor]] "{sid}": coordenador "{co}" precisa ser funcionário do próprio setor')
        vistos: dict[str, str] = {}
        for fid, f in self.funcionarios.items():
            if f.get('personagem'):
                p = str(f['personagem']).strip().lower()
                if not p:
                    raise ValueError(f'[[funcionario]] "{fid}": personagem vazio')
                if p in vistos:
                    raise ValueError(f'[[funcionario]] "{fid}": personagem "{f["personagem"]}" repetido '
                                     f'(já é de "{vistos[p]}")')
                vistos[p] = fid
        for tipo, itens in (('setor', self.setores), ('funcionario', self.funcionarios)):
            for i, x in itens.items():
                if x.get('modelo') and x['modelo'] not in self.modelos:
                    raise ValueError(f'[[{tipo}]] "{i}": modelo "{x["modelo"]}" não é um nível de [modelos] '
                                     f'({", ".join(self.modelos)})')
                if x.get('esforco') and x['esforco'] not in ESFORCOS:
                    raise ValueError(f'[[{tipo}]] "{i}": esforco "{x["esforco"]}" fora de {"|".join(ESFORCOS)}')
                if x.get('ponte_modelo') and x['ponte_modelo'] not in self.modelos:
                    raise ValueError(f'[[{tipo}]] "{i}": ponte_modelo "{x["ponte_modelo"]}" não é um nível de [modelos] '
                                     f'({", ".join(self.modelos)})')
                if x.get('ponte_esforco') and x['ponte_esforco'] not in ESFORCOS:
                    raise ValueError(f'[[{tipo}]] "{i}": ponte_esforco "{x["ponte_esforco"]}" fora de {"|".join(ESFORCOS)}')

    def papel(self, nome: str) -> str:
        """Setor que cumpre um papel do motor (PAPEIS): o de mesmo id ou, sem ele, a sala base."""
        if nome in self.setores:
            return nome
        return getattr(self, 'setor_base', None) or next(iter(self.setores))

    def squads(self) -> list[str]:
        """Setores de execução (`squad = true`): recebem o worker de card e o trabalho delegado sem pista."""
        return [sid for sid, s in self.setores.items() if s.get('squad')]

    def func_ou(self, preferido: str | None, rotina: str | None = None, setor: str | None = None,
                quando: float | None = None) -> str | None:
        """Quem assina um item do feed: o funcionário preferido, se existe; senão o dono da rotina (em `quando`, se ela já
        trocou de dono); senão o coordenador do setor; senão None."""
        if preferido and preferido in self.funcionarios:
            return preferido
        dono = self.dono_rotina(rotina, quando) if rotina else None
        if dono:
            return dono
        return self.coordenador(setor) if setor else None

    def url_card(self, chave: str | None) -> str:
        """Link do card no rastreador ([rastreador].url_card com {chave}); vazio sem modelo ou para INT-n."""
        modelo = str(self.rastreador.get('url_card') or '')
        if not chave or not modelo or str(chave).upper().startswith(CHAVE_INTERNA + '-'):
            return ''
        return modelo.replace('{chave}', str(chave).upper())

    def eh_card(self, chave: str | None) -> bool:
        m = self.rx_card.fullmatch(str(chave or ''))
        return bool(m)

    def nivel_do_modelo(self, modelo: str | None, quando: float | None = None) -> str | None:
        """Nível ([modelos]) de um id de modelo do harness (ex.: "claude-sonnet-5-5" → "medio"); None se nenhum.
        Com `quando`, o id que um nível tinha naquela hora ([[modelo_anterior]]) vence o nível de hoje."""
        if not modelo:
            return None
        if modelo in self.modelos:
            return modelo
        if quando is not None:                  # na hora em que o id era de outro nível, vale o de então
            antes = next((a['nivel'] for a in self.modelos_anteriores
                          if float(quando) <= a['ate'] and mesmo_modelo(modelo, a['id'])), None)
            if antes:
                return antes
        return next((n for n, i in self.modelos.items() if mesmo_modelo(modelo, i)), None)

    def modelo_valia(self, nivel: str | None, modelo: str | None, quando: float | None = None) -> bool:
        """O modelo real `modelo` era o do nível `nivel` em `quando` (epoch)? O id de hoje ([modelos]) sempre vale; o
        de um [[modelo_anterior]] só para o que rodou até o `ate` dele. Sem `quando`, só o de hoje."""
        if not nivel or not modelo:
            return False
        if mesmo_modelo(modelo, self.modelos.get(nivel, nivel)):
            return True
        return quando is not None and any(a['nivel'] == nivel and float(quando) <= a['ate'] and mesmo_modelo(modelo, a['id'])
                                          for a in self.modelos_anteriores)

    def _modelos_anteriores(self, itens) -> list[dict]:
        """[[modelo_anterior]]: o id que um nível teve até uma hora (`nivel`, `id`, `ate` em ISO 8601 com fuso). Trocar
        o id de um nível não faz o histórico acusar divergência: o subagente que rodou até `ate` é julgado pelo modelo
        de então. Sem a seção (o kit), nada muda."""
        out = []
        for x in itens or []:
            if not isinstance(x, dict):
                raise ValueError('[[modelo_anterior]] precisa de nivel, id e ate')
            nivel, mid, ate = str(x.get('nivel') or ''), str(x.get('id') or '').strip(), x.get('ate')
            if nivel not in self.modelos:
                raise ValueError(f'[[modelo_anterior]] nivel "{nivel}" não é um nível de [modelos] ({", ".join(self.modelos)})')
            if not mid:
                raise ValueError(f'[[modelo_anterior]] "{nivel}" sem id de modelo')
            if isinstance(ate, str):
                try:
                    ate = datetime.fromisoformat(ate)
                except ValueError:
                    ate = None
            if not isinstance(ate, datetime) or ate.tzinfo is None:
                raise ValueError(f'[[modelo_anterior]] "{nivel}" = "{mid}": ate precisa de data, hora e fuso '
                                 '(ISO 8601, ex.: 2026-12-21T14:00:00-03:00)')
            out.append({'nivel': nivel, 'id': mid, 'ate': ate.timestamp()})
        return out

    def _donos_anteriores(self, itens, dados: str | None) -> dict[str, list[tuple[float, str]]]:
        """Quem tinha cada rotina antes do dono de hoje: rotina -> [(até quando, dono)], da troca mais antiga para a mais nova.
        Vem de [[dono_anterior]] (`rotina`, `funcionario`, `ate` em ISO 8601 com fuso) e das saídas do livro do RH, que já têm a
        hora. A releitura dos eventos dá o trabalho sem nome a quem era o dono na hora dele, e não ao de hoje. Sem a
        seção e sem saída, como no kit, nada muda."""
        out: dict[str, list[tuple[float, str]]] = {}
        for x in itens or []:
            if not isinstance(x, dict):
                raise ValueError('[[dono_anterior]] precisa de rotina, funcionario e ate')
            rotina, quem, ate = str(x.get('rotina') or '').lower(), x.get('funcionario'), x.get('ate')
            if rotina not in self.rotinas:
                raise ValueError(f'[[dono_anterior]] rotina "{rotina}" não está em [[delegacao]]')
            if quem not in self.funcionarios and quem not in self.setores and quem not in ('squads', 'coordenadores'):
                raise ValueError(f'[[dono_anterior]] "{rotina}": funcionario "{quem}" não está no organograma')
            try:
                ate = datetime.fromisoformat(ate) if isinstance(ate, str) else ate
            except ValueError:
                ate = None
            if not isinstance(ate, datetime) or ate.tzinfo is None:
                raise ValueError(f'[[dono_anterior]] "{rotina}" = "{quem}": ate precisa de data, hora e fuso '
                                 '(ISO 8601, ex.: 2026-12-21T14:00:00-03:00)')
            out.setdefault(rotina, []).append((ate.timestamp(), quem))
        if any(f.get('saiu') for f in self.funcionarios.values()):
            self._donos_que_sairam(out, dados)
        return {r: sorted(antes, key=lambda a: a[0]) for r, antes in out.items()}

    def _donos_que_sairam(self, out: dict, dados: str | None):
        """O RH troca o dono da rotina de quem saiu por quem coordena o setor e, com a vaga preenchida, por quem entrou. O nome
        de antes está no organograma do arquivo; as horas, em `saiu` e `entrou`."""
        linhas = [x for x in config.ler(self.caminho).get('delegacao') or [] if isinstance(x, dict) and x.get('rotina')]
        saidas = rh.ler(dados).saidas if dados else {}
        na_vaga = {f['entrou']['vaga']: fid for fid, f in self.funcionarios.items() if f.get('entrou')}
        for x in linhas:
            quem, vistos = x.get('funcionario'), set()
            while quem not in vistos and (self.funcionarios.get(quem) or {}).get('saiu'):
                vistos.add(quem)
                f, novo = self.funcionarios[quem], na_vaga.get(quem)
                antes = out.setdefault(str(x['rotina']).lower(), [])
                antes.append((float(f['saiu']['em']), quem))
                if novo:                          # até a vaga ter dono, a rotina foi de quem coordenava o setor
                    interino = (saidas.get(quem) or {}).get('interino') or self.coordenador(f['setor'])
                    antes.append((float(self.funcionarios[novo]['entrou']['em']), interino))
                quem = novo

    def _mensageira(self, d: dict) -> dict | None:
        """[mensageira] do organograma: canal remoto do CEO no Slack. Desativada (padrão) não valida nada;
        ativa com config inválida não sobe."""
        m = d.get('mensageira')
        if not m or not m.get('ativa', MENSAGEIRA_PADRAO['ativa']):
            return None
        cfg = dict(MENSAGEIRA_PADRAO, **m)
        fid = cfg.get('funcionario')
        if fid not in self.funcionarios:
            raise ValueError(f'[mensageira] funcionario "{fid}" não está no organograma')
        if self.funcionarios[fid].get('rotina') != 'mensageira':
            raise ValueError(f'[mensageira] "{fid}" precisa de rotina = "mensageira"')
        if not re.fullmatch(r'[CDG][A-Z0-9]{6,20}', str(cfg.get('canal') or '')):
            raise ValueError(f'[mensageira] canal inválido: {cfg.get("canal")!r} (id do Slack, ex. D0…)')
        if not re.fullmatch(r'[UW][A-Z0-9]{6,20}', str(cfg.get('dono') or '')):
            raise ValueError(f'[mensageira] dono inválido: {cfg.get("dono")!r} (user id do Slack, ex. U0…)')
        if not str(cfg.get('prefixo') or '').strip():
            raise ValueError('[mensageira] prefixo vazio: sem ele o Gerente leria as próprias mensagens como comando')
        if cfg['prefixo'] not in cfg['ignorar']:
            cfg['ignorar'] = [cfg['prefixo']] + list(cfg['ignorar'])
        return cfg

    def modelo_func(self, fid: str, setor: str | None = None) -> dict | None:
        """Nível do modelo, id concreto no harness e esforço configurados do funcionário: os dele ou, sem
        eles (freela), o padrão do setor."""
        f = self.funcionarios.get(fid) or {}
        s = self.setores.get(f.get('setor') or setor or '', {})
        modelo, esforco = f.get('modelo') or s.get('modelo'), f.get('esforco') or s.get('esforco')
        return {'modelo': modelo, 'id': self.modelos.get(modelo, modelo), 'esforco': esforco} if modelo else None

    def pessoa_da_descricao(self, desc: str | None) -> str | None:
        """O funcionário nomeado na descrição de um subagente de rotina (pessoa_de), ou None. Só com
        `[empresa] subagente_nomeado = true`; sem ele (o kit), nada muda."""
        if not self.empresa.get('subagente_nomeado'):
            return None
        return pessoa_de(desc, self.funcionarios)

    def rotina(self, desc: str | None) -> str:
        """Rotina de um subagente pela descrição: a declarada (a descrição começa pelo nome de uma rotina de
        [[delegacao]]) ou, sem ela, a das regras de palavra-chave (rotina_de)."""
        return rotina_de(desc, self.chaves, self.rotinas)

    def chave_declarada(self, desc: str | None) -> str | None:
        """A chave que a descrição do subagente declara depois da rotina (`chave_declarada`)."""
        return chave_declarada(desc, self.rx_card, self.rotinas)

    def rotina_declarada(self, desc: str | None) -> str | None:
        """A rotina por que a descrição começa (`rotina_no_inicio`); None sem ela, mesmo que a regra de palavra-chave
        de `rotina` ache uma."""
        return rotina_no_inicio(desc, self.rotinas)

    def pode_ter_card(self, setor: str | None, chave: str | None) -> bool:
        """Quem é do setor `setor` pode ser dono do card `chave`? Card do estúdio (prefixo de
        `[rastreador].chaves_do_estudio`) só é de quem é de `[rastreador].setores_do_estudio` (regra da casa,
        2026-12-21: os setores de jogo, menos Arte, Conhecimento e QA, não trabalham em tarefa interna). Sem
        `setores_do_estudio`, como no kit, todo mundo pode."""
        setores = self.rastreador.get('setores_do_estudio') or []
        if not setores:
            return True
        chaves = {str(k).upper() for k in self.rastreador.get('chaves_do_estudio') or []}
        return str(chave or '').upper().split('-')[0] not in chaves or setor in setores

    def setor_da_casa(self) -> str | None:
        """Quem opera o board do estúdio: o primeiro de `[rastreador].setores_do_estudio`. None no kit."""
        return next(iter(self.rastreador.get('setores_do_estudio') or []), None)

    def setor_do_card(self, setor: str | None, chave: str | None) -> str | None:
        """`setor`, se pode ter o card `chave` (`pode_ter_card`); senão o da casa. Um aviso sobre um card do estúdio
        nunca é de um setor de jogo. `chave` pode ser só o prefixo de um board."""
        return setor if self.pode_ter_card(setor, chave) else self.setor_da_casa()

    def espera_anotada(self, c: dict) -> bool:
        """O card está numa lista de bloqueio e alguém anotou nele o que ele espera (`card --aguardando`): quem resolve
        já está dito, e não há o que destravar nem retomar. A espera que o painel mesmo leu da lista não conta,
        nem o bloqueio anotado num card em outra lista (um CI vermelho). O kit não tem `listas_bloqueio`."""
        posto = c.get('aguardando_rastreador')           # `True` é o do cards.json de antes do EST-nn
        return bool(c.get('aguardando') and posto is not True and c['aguardando'] != posto
                    and self.na_lista(c, 'listas_bloqueio'))

    def em_pausa(self, c: dict) -> bool:
        """O dono mandou o card esperar: a regra está em `jogos.em_pausa`."""
        return jogos.em_pausa(c, self.na_lista(c, 'listas_bloqueio'))

    def e_lista(self, nome: str | None) -> bool:
        """`nome` é uma lista do rastreador (as das etapas e as de `[rastreador]`), e não um texto livre?"""
        return str(nome or '').lower() in self.listas

    def na_lista(self, c: dict, regra: str) -> bool:
        """O card está numa das listas de `[rastreador].<regra>` (`listas_bloqueio`, `listas_pergunta`)?"""
        return str(c.get('status') or '').lower() in {str(x).lower() for x in self.rastreador.get(regra) or []}

    def ponte(self, setor: str | None) -> dict | None:
        """Setor que roda em outro harness (`harness = "codex"`: a Arte, pelo Astra): o subagente do Claude que o
        atende é a ponte, com modelo e esforço próprios (`ponte_modelo`, `ponte_esforco` do setor). None nos setores
        do harness do Claude."""
        s = self.setores.get(setor or '', {})
        if not s.get('harness') or str(s['harness']).lower() == 'claude' or not s.get('ponte_modelo'):
            return None
        nivel = s['ponte_modelo']
        return {'modelo': nivel, 'id': self.modelos.get(nivel, nivel), 'esforco': s.get('ponte_esforco'),
                'harness': s['harness']}

    def delegado(self, atype: str | None, desc: str | None) -> bool:
        """O subagente é uma delegação com modelo configurado? Só o do tipo geral (o modelo sai do `model` de quem o
        abre) numa rotina de [[delegacao]]. Tipo próprio (Explore, web-fetch, fork...) roda no modelo do tipo ou de
        quem o abriu: não há configurado de que divergir."""
        return curto(atype or 'general-purpose').lower() in TIPOS_GERAIS and self.rotina(desc) in self.rotinas

    def rotinas_func(self, fid: str) -> list[str]:
        """Rotinas do Gerente ([[delegacao]]) de que o funcionário é dono, direto ou pelo setor ("squads" = os setores
        com `squad = true`; "coordenadores" = quem coordena um setor)."""
        f = self.funcionarios.get(fid)
        if not f:
            return []
        setor = f['setor']
        diretas = [x['rotina'] for x in self.delegacao if x.get('funcionario') == fid]
        do_setor = [x['rotina'] for x in self.delegacao if x.get('funcionario') == setor
                    or (x.get('funcionario') == 'squads' and self.setores[setor].get('squad'))
                    or (x.get('funcionario') == 'coordenadores' and self.coordenador(setor) == fid)]
        return diretas + do_setor

    def coordenador(self, setor: str | None) -> str | None:
        """Coordenador do setor: pondera e delega no setor, fala com outro setor e escala para a Diretoria."""
        return (self.setores.get(setor or '') or {}).get('coordenador')

    def _dono_em(self, rotina: str | None, quando: float | None) -> str | None:
        """Quem tinha a rotina em `quando` (epoch), se ela trocou de dono depois disso; None quando vale o dono de hoje."""
        if quando is None:
            return None
        return next((quem for ate, quem in self.donos_anteriores.get(rotina or '', ()) if float(quando) <= ate), None)

    def dono_rotina(self, rotina: str | None, quando: float | None = None) -> str | None:
        """Funcionário dono da rotina do Gerente ([[delegacao]]); None quando o dono é um setor ("squads", "qa", "adm"). Com
        `quando`, o dono naquela hora ([[dono_anterior]])."""
        antes = self._dono_em(rotina, quando)
        if antes:
            return antes if antes in self.funcionarios else None
        for x in self.delegacao:
            if x.get('rotina') == rotina and x.get('funcionario') in self.funcionarios:
                return x['funcionario']
        return None

    def setor_rotina(self, rotina: str | None, quando: float | None = None) -> str | None:
        """Setor dono da rotina quando a [[delegacao]] aponta um setor (ex.: critico → qa, mecanico → adm). Com `quando`, o de
        então."""
        antes = self._dono_em(rotina, quando)
        if antes:
            return antes if antes in self.setores else None
        for x in self.delegacao:
            if x.get('rotina') == rotina and x.get('funcionario') in self.setores:
                return x['funcionario']
        return None

    def padrao_do_setor(self, setor: str) -> str | None:
        membros = self.setores.get(setor, {}).get('funcionarios', [])
        padrao = [f for f in membros if self.funcionarios[f].get('padrao')]
        return (padrao or membros or [None])[0]

    def etapa_do_status(self, status: str | None) -> str:
        if not status:
            return 'entrada'
        return self.status_etapa.get(status.lower(), 'execucao')

    def etapa_id(self, texto: str | None) -> str | None:
        """Id da etapa para `card --etapa`: o próprio id, o nome da etapa ou um status do Jira do organograma,
        sem diferenciar maiúsculas. Texto livre, vazio ou ambíguo dá None: a coluna do card nunca vira texto."""
        t = (texto or '').strip().lower()
        if not t:
            return None
        achados = {e['id'] for e in self.etapas if t in (str(e['id']).lower(), str(e.get('nome', '')).lower())}
        if t in self.status_etapa:
            achados.add(self.status_etapa[t])
        return achados.pop() if len(achados) == 1 else None

    def etapa_valida(self, etapa: str | None) -> bool:
        return any(e['id'] == etapa for e in self.etapas)

    def rota_skill(self, skill: str) -> tuple[str, str] | None:
        fid = self.skill_func.get(curto(skill).lower())
        if fid:
            return self.funcionarios[fid]['setor'], fid
        return None

    def rota_descricao(self, texto: str) -> tuple[str, str | None] | None:
        for rx, setor, fid in self.rotas_desc:
            if rx.search(texto or ''):
                return setor, fid
        return None

    def rota_agente(self, atype: str | None, desc: str) -> tuple[str, str | None] | None:
        r = self.rota_skill(atype or '')
        if r and curto(atype).lower() not in ('general-purpose', 'claude', 'fork'):
            return r
        return self.rota_descricao(f'{desc} {curto(atype)}')

    def rota_ferramenta(self, tool: str, texto: str) -> tuple[str, str | None] | None:
        for rx_t, rx_r, setor, fid in self.rotas_ferr:
            if rx_t.search(tool or '') and (rx_r is None or rx_r.search(texto or '')):
                return setor, fid
        return None


@dataclass
class Worker:
    id: str
    tipo: str                 # sessao | subagente | pontual
    sid: str
    aid: str | None = None
    atype: str | None = None
    descricao: str = ''
    setor: str = 'diretoria'
    func: str | None = None
    card: str | None = None
    atividade: str = ''
    estado: str = 'trabalhando'   # trabalhando | aguardando | ocioso | concluido
    pergunta: str | None = None
    inicio: float = 0.0
    ultimo: float = 0.0
    fim: float | None = None
    ferramentas: int = 0
    delegado_por: str | None = None
    resultado: str = ''
    cwd: str = ''
    desde: float = 0.0
    espera_tipo: str | None = None   # pergunta | permissao | dialogo
    parado_em: float | None = None   # turno terminou; hook de resposta esperando
    parou: float | None = None        # quando terminou o primeiro turno
    encerrada: bool = False
    ultimo_func: str | None = None
    ouvindo_ate: float = 0.0          # hook de resposta consultou o servidor há pouco
    espera_ini: float | None = None
    espera_card: str | None = None
    espera_func: str | None = None
    # chaves que ele citou com força (prompt, skill, brief) e que o painel ainda não conhecia (Motor._lembrar)
    citadas: list = field(default_factory=list)
    # a chave que a descrição do subagente declara depois da rotina (Org.chave_declarada): o card dele, e só ele
    declarado: str | None = None
    # o que ele faz diz o card de agora (Motor._card_de_agora): as travas `card-` que pegou (chave -> desde, até),
    # o card do último `--dono` ou worktree em que gravou (e o anterior, se a trava pedida foi negada), cada um com a hora, e
    # as trocas de card (hora, chave; None: o da descrição), com o card que ele tinha antes da primeira
    travas: dict = field(default_factory=dict)
    trabalha_em: str | None = None
    trabalha_t: float = 0.0
    trabalhava_em: str | None = None
    trabalhava_t: float = 0.0
    # o card que a mensagem do Gerente que o retomou declara, e a hora da retomada
    chamado: str | None = None
    chamado_t: float = 0.0
    trocas: list = field(default_factory=list)
    nasceu_em: str | None = None
    # a chamada Agent que lançou o subagente e como o painel a achou: 'aid' (o PostToolUse disse),
    # 'meta' (o agent-<aid>.meta.json disse) ou 'palpite' (o pendente mais antigo da sessão, a conferir)
    tuid: str | None = None
    par: str = ''
    par_tentativas: int = 0
    modelo_pedido: str | None = None
    # o subagente que um erro da API derrubou (StopFailure): {'ts', 'motivo'}; some quando ele volta
    queda: dict | None = None
    recusado: bool = False           # uma chamada dele foi recusada: pela permissão ou por um comando da casa
    trabalhou: bool = False          # usou ferramenta ou deixou texto desde o último fim (Motor._rende)

    def o_que_faz(self, org: Org) -> str:
        """O trabalho em palavras de gente (textos.trabalho): a do subagente que veio em inglês (ou só com o tipo
        dele) vira "subagente". A que nomeia o card com que ele nasceu não vale para o de agora: fica a rotina,
        com a chave certa."""
        if self.tipo != 'subagente':
            return self.descricao
        rotina = org.rotina_declarada(self.descricao)
        if self.declarado and self.card and self.card != self.declarado and rotina:
            return textos.trabalho(f'{rotina} {self.card}', rotina)
        return textos.trabalho(self.descricao, rotina, bool(org.pessoa_da_descricao(self.descricao)))

    def papel(self, org: Org) -> str:
        """O que ele é no card, quando não é quem o faz: "Revisão", "Crítico cego" (textos.papel)."""
        return textos.papel(org.rotina_declarada(self.descricao)) if self.tipo == 'subagente' else ''

    def publico(self, org: Org) -> dict:
        return {
            'id': self.id, 'tipo': self.tipo, 'setor': self.setor, 'func': self.func,
            'card': self.card, 'atividade': self.atividade, 'estado': self.estado,
            'pergunta': self.pergunta, 'inicio': self.inicio, 'ultimo': self.ultimo,
            'ferramentas': self.ferramentas, 'descricao': self.o_que_faz(org), 'papel': self.papel(org),
            'atype': textos.tipo_subagente(curto(self.atype)), 'resultado': self.resultado,
            'repo': os.path.basename(self.cwd.rstrip('/')) if self.cwd else '',
            'sid': self.sid, 'espera_tipo': self.espera_tipo,
            'pode_responder': self.tipo == 'sessao' and self.parado_em is not None and not self.encerrada and self.ouvindo_ate > 0,
        }


SEM_INICIO = 'terminou sem início registrado'       # o fim de um subagente cujo começo não chegou ao painel


@dataclass
class FuncRT:
    worker: str | None = None
    # os outros workers vivos que nomeiam esta pessoa, além de `worker`: contam para ela, com o gasto, e nunca viram freela
    extras: list = field(default_factory=list)
    pausa_ate: float = 0.0
    erro_em: float = 0.0
    concluiu_em: float = 0.0
    ultimo_card: str | None = None
    ultimo_resultado: str = ''
    historico: deque = field(default_factory=lambda: deque(maxlen=30))
    ferramentas_hoje: int = 0
    tarefas_hoje: int = 0
    cards_hoje: set = field(default_factory=set)


def mergeavel(p: dict) -> bool:
    """PR com aprovação e merge liberado pelo GitHub: merge sem perguntar (regra da operação)."""
    if p.get('draft'):
        return False
    if 'merge' not in p:                     # dado antigo, sem o estado de merge do GitHub
        return p.get('review') == 'APPROVED' and p.get('aprovado_head') is not False
    tem = p.get('tem_aprovacao', p.get('review') == 'APPROVED')
    return bool(tem) and p.get('merge') in ('CLEAN', 'HAS_HOOKS', 'UNSTABLE')


def reaprovar(p: dict) -> bool:
    """O GitHub exige nova aprovação: a anterior foi descartada no push (proteção de branch). Único caso de mensagem
    no canal de revisão ([git].canal_revisao)."""
    return (not p.get('draft') and p.get('merge') == 'BLOCKED' and p.get('review') == 'REVIEW_REQUIRED'
            and bool(p.get('descartada')))


class Motor:
    def __init__(self, org: Org, cards: dict | None = None, retrato: dict | None = None, fora=None):
        self.org = org
        # o último retrato de cada board (dados/trello-<CHAVE>.json), que o servidor mantém, em duas partes:
        # {chave: título} dos cards das listas de trabalho, e as chaves dos cards das listas ignoradas
        # ([rastreador].listas_ignoradas: existem no board, mas não são trabalho e ficam fora do quadro)
        self.retrato: dict[str, str] = dict(retrato or {})
        self.fora_do_quadro: set[str] = set(fora or ())
        self.workers: dict[str, Worker] = {}
        # só as sessões de `workers`, as mesmas e na mesma ordem: a espera e a escuta são só delas, e a cada evento o
        # motor percorria centenas de subagentes terminados para achar umas dez
        self.workers_sessao: dict[str, Worker] = {}
        self.rt: dict[str, FuncRT] = {fid: FuncRT() for fid in org.funcionarios}
        self.freelas: dict[str, dict] = {}
        self.conta_desde: float | None = None    # o começo da conta por entrega (rh.py); o servidor a lê do livro
        self.pendentes: list[dict] = []          # Agent lançado, esperando SubagentStart
        self.lancados: dict[str, dict] = {}      # tuid -> o pendente que um SubagentStart já levou
        self.chamados: dict[str, str | None] = {}       # aid -> o card que a mensagem por ler declara, se declara
        # os aids com início registrado: o SubagentStart ou a chamada Agent que diz tê-lo lançado
        self.inicios: set[str] = set()
        self._lancado_velho = float('inf')       # nenhum dos lançados é mais antigo que isto: até vencer, o tick não os relê
        # (sid, aid) -> o agent-<aid>.meta.json do subagente ({description, toolUseId, ...}) ou None: o servidor liga
        # o leitor dos transcripts (MetaSubagentes). Sem ele (o kit nos testes, a demo), o par segue pelo palpite.
        self.meta_subagente = None
        self.cards: dict[str, dict] = cards or {}
        fantasmas = [k for k, c in self.cards.items() if self._fantasma(k, c)] if org.card_so_conhecido else []
        for k in fantasmas:
            del self.cards[k]
        for k, c in self.cards.items():          # card do retrato que ficou sem título (citado antes de sincronizar)
            if not c.get('titulo') and self.retrato.get(k):
                c['titulo'] = self.retrato[k]
        for c in self.cards.values():
            c.setdefault('status_ts', c.get('etapa_desde') or c.get('toque') or 0)
            self._hist_norm(c)
            self._etapa_norm(c)
            self._migrar_horas(c)
        sem_dita = [c for c in self.cards.values() if self._dita_norm(c)]
        self.conhecidos: dict[str, dict] = {}
        self.atividade_main: dict[str, float] = {}
        self.ultima_sync_jira = 0.0
        self.sync_boards: dict[str, float] = {}       # board (chave do rastreador) -> a última leitura ou conferência dele
        self.ronda_vista: set[str] = set()
        self.ronda = {'ts': 0.0, 'itens': [], 'ativos': 0, 'itens_ts': 0.0}
        self.prs_mergeados: list[dict] = []
        self.prs_carregados = False           # o gh já respondeu desde que o servidor subiu?
        self.fila_time: list[dict] = []       # PRs abertos de colegas, sem nenhuma revisão (gh, servidor)
        self.cr_time: set[str] = set()        # cards de colegas na raia Code Review (Jira, pela rotina)
        self.cr_time_ts = 0.0
        self.revisao_ativa: dict | None = None
        # `ultimo`: o último turno registrado; `sinal`: a última ação da sessão do Gerente ou de um subagente dela
        self.operacao = {'ultimo': 0.0, 'sinal': 0.0, 'tipo': None, 'resumo': '', 'abertura': 0.0, 'fechamento': 0.0}
        self.gerente_sid: str | None = None   # sessão do /empresa operar: recebe os despachos do painel
        self.gerente_fim: tuple | None = None  # (sid, t, cwd) do último fim da sessão do Gerente (`_ev_SessionStart`)
        self.despachos: list[dict] = []       # fila do Gerente: {id, card, flow, ts}, até a entrega
        self.ouvintes: set[str] = set()       # sessões cujo hook de resposta já consultou o painel alguma vez
        self._escutava = (False, False)
        self.alertas: dict[str, dict] = {}    # chave -> alerta aberto (o que vira notificação no Chrome)
        self.alertas_resolvidos: set[str] = set()
        # no serviço de verdade (servir), sessão `teste-*` não aparece: nem alerta, nem pergunta, nem funcionário
        self.esconder_teste = False
        self.gerente_pergunta: dict | None = None   # {texto, ts, card}: última pergunta do Gerente ainda sem resposta
        # quem ocupou cada sessão/subagente ao longo do tempo, para atribuir os tokens dos transcripts.
        # 's:<sid>' | 'a:<aid>' -> [(t, func, card, setor, nome)], só quando muda; sobrevive ao worker (apagado em 6 h)
        self.donos: dict[str, list[tuple]] = {}
        self.donos_info: dict[str, str] = {}      # 'a:<aid>' -> descrição do subagente (decide a rotina)
        self.gerente_sids: set[str] = set()       # toda sessão que já foi Gerente
        self.consumo_func: dict[str, dict] = {}   # fid -> {hoje, periodo, ultimo_modelo, …} (consumo.agregar)
        self.consumo_ultimo: dict[str, list] = {}  # 's:<sid>' | 'a:<aid>' -> [t, modelo, esforço] da última chamada
        # de quando são os números acima: {gerado: a hora do cálculo ou None, recalculando_desde: None com o cálculo em dia}
        self.consumo_em: dict = {'gerado': None, 'recalculando_desde': None}
        self.liga: dict = {'total': {}, 'semana': {}, 'hoje': {}, 'destaque': None, 'destaque_info': None, 'dias': 0,
                           'bonus': {}, 'bonus_hist': {}, 'bonus_semana': set()}
        self.feed: deque = deque(maxlen=400)
        self.prs: list[dict] = []
        self.kb: dict = {'total': 0, 'hoje': 0, 'recentes': []}
        self.horas_jira: tuple[dict, float] | None = None   # (dados/horas.json da pessoa das horas, hora da leitura)
        self.seq = 0
        self.feed_seq = 0
        self.cards_sujos = bool(fantasmas or sem_dita)      # o cards.json é regravado sem os fantasmas e com a `lista_dita`
        self.pedir_prs = False
        self.ultimo_evento = 0.0
        self.agora = time.time()
        self.dia = ''
        self._zerar_dia()
        self._n_pontual = 0
        self._n_freela = 0
        # a casa do estúdio (`setores_do_estudio`): o Gerente opera sem card e a chave do brief nunca é o card de um
        # subagente. O kit segue como sempre foi.
        self.casa_do_estudio = bool(org.rastreador.get('setores_do_estudio'))
        # card do estúdio aberto com dono de setor que não pode tê-lo (o Gerente, um produtor) perde o dono gravado:
        # o próximo a mexer nele, de um setor do estúdio, passa a ser o dono. O concluído fica como está.
        # quem atende o Gerente também perde o dono gravado no card aberto: a reprodução do dia devolve o que for
        # trabalho de outra sessão dele, e o que o Gerente tocou fica sem dono
        gerente = self._rota_gerente()[1] if org.rastreador.get('setores_do_estudio') else None
        for k, c in self.cards.items():
            if c.get('func') and (not self._pode_ter(k, c['func']) or c['func'] == gerente) and not self.encerrado(c):
                c['func'] = None
                self.cards_sujos = True
            elif str(c.get('func') or '').startswith('freela-') and c['func'] not in org.funcionarios:
                c['func'] = None             # freela de outra subida (o número vale por uma subida): ninguém, aberto ou não
                self.cards_sujos = True

    # ------------------------------------------------------------------ dia
    def _zerar_dia(self, ref: float | None = None):
        self.dia = datetime.fromtimestamp(ref or time.time()).strftime('%Y-%m-%d')
        velho = (ref or time.time()) - 16 * 86400
        for k in [k for k, tr in getattr(self, 'donos', {}).items() if tr and tr[-1][0] < velho]:
            del self.donos[k]
            self.donos_info.pop(k, None)
        self.por_hora = [0] * 24
        self.por_hora_setor: list[dict[str, int]] = [{} for _ in range(24)]   # quebra do hover do gráfico
        self.por_setor: dict[str, int] = {s: 0 for s in self.org.setores}
        self.minutos_ativos: set[int] = set()
        self.horas_hoje = 0
        self.subagentes_hoje = 0
        self.decisoes_hoje = 0                       # o que o CEO decidiu no chat; o recado do painel não conta
        self.esperas_hoje: list[dict] = []
        self.horas_por_card_hoje: dict[str, int] = {}
        self.worklogs_hoje: dict[str, list[tuple[float, str, int, str | None]]] = {}   # id -> [(ts, card, min, acao)]
        self.revisoes_time_hoje: list[dict] = []
        self.xp_m: dict[str, dict[str, int]] = {}       # métricas do XP do dia por funcionário
        self.xp_min: dict[str, set] = {}                # minutos com ação, por funcionário
        self.rotinas_pagas: set[str] = set()            # subagentes de rotina sem card já contados hoje
        self.xp_criticos: dict[str, dict] = {}          # card -> quem executou e a maior rodada do crítico
        for r in self.rt.values():
            r.ferramentas_hoje = 0
            r.tarefas_hoje = 0
            r.cards_hoje = set()

    def aplicar_horas_jira(self, dados: dict, ts: float):
        """Soma do dia lida no Jira pela pessoa das horas (dados/horas.json): vira a base de horas_hoje e do "por card"."""
        self.horas_jira = (dados, ts)
        self._recalcular_horas()
        self.seq += 1

    def _recalcular_horas(self):
        """
        Horas do dia = último valor de cada worklog (por id). Com o horas.json do dia, ele é a base e os eventos só
        completam o que veio depois da leitura: id novo entra inteiro, update de id já lido entra pela diferença.
        """
        dados, leitura = self.horas_jira or ({}, 0.0)
        base = dados.get('dia') == self.dia and isinstance(dados.get('por_card'), dict)
        por_card: dict[str, int] = {k.upper(): int(v) for k, v in dados['por_card'].items()} if base else {}
        total = int(dados.get('total_min') or sum(por_card.values())) if base else 0
        base_card = dict(por_card)
        # cards com worklog sem id antes da leitura (eventos de antes desta versão): um id "novo" pode ser o update dele
        sem_id = {evs[0][1] for wid, evs in self.worklogs_hoje.items() if '@' in wid and evs[0][0] <= leitura} if base else set()
        for evs in self.worklogs_hoje.values():
            _, k, final, _ = evs[-1]
            antes = [m for (t, _, m, _) in evs if t <= leitura] if base else []
            depois = [e for e in evs if e[0] > leitura] if base else evs
            if not depois:
                continue
            if antes:
                extra = final - antes[-1]
            elif base and any(e[3] == 'update' or (e[3] is None and k in sem_id) for e in depois):
                # update de um worklog cujo valor na leitura não se conhece (lançado antes do id no hook, ou por fora):
                # supõe que ele já estava na soma do card e não passa do valor novo — nunca conta duas vezes
                extra = max(0, final - base_card.get(k, 0))
            else:
                extra = final
            total += extra
            if k:
                por_card[k] = por_card.get(k, 0) + extra
        self.horas_hoje = total
        self.horas_por_card_hoje = {k: v for k, v in por_card.items() if v}

    # ------------------------------------------------------------------ Liga
    def _xp(self, fid: str | None, chave: str, t: float, n: int = 1):
        if not fid or not self._hoje(t):
            return
        d = self.xp_m.setdefault(fid, {})
        d[chave] = d.get(chave, 0) + n

    def _avanco(self, antes: str | None, nova: str) -> bool:
        ordem = {e['id']: i for i, e in enumerate(self.org.etapas)}
        if antes is None:
            return nova in ('revisao', 'teste', 'hml', 'cliente', 'entregue')
        return ordem.get(nova, -1) > ordem.get(antes, -1)

    def _rota_gerente(self) -> tuple[str, str | None]:
        return self.org.setor_base, self.org.coordenador(self.org.setor_base)

    def metricas_xp(self) -> dict[str, dict[str, int]]:
        """Métricas do dia por funcionário (base objetiva do XP): contadores + minutos com ação."""
        out = {fid: dict(d) for fid, d in self.xp_m.items()}
        for fid, mins in self.xp_min.items():
            out.setdefault(fid, {})['minutos'] = len(mins)
        for ck in self.xp_criticos.values():
            if ck['max'] == 1:
                d = out.setdefault(ck['quem'], {})
                d['criticos_limpos'] = d.get('criticos_limpos', 0) + 1
        return out

    def aplicar_liga(self, docs: dict[str, dict], semanas: list[dict] | None = None, dia_ref: str | None = None,
                     bonus: dict | None = None, livro=None):
        """XP acumulado (dados/xp/*.json), o funcionário da semana e o bônus da semana, para a ficha e o mapa."""
        dia = dia_ref or self.dia
        tot: dict[str, int] = {}
        hoje: dict[str, dict] = {}
        ate = liga.semana_da_corrida(dia, liga.da_conta_nova(docs.values(), dia))[2]
        sem = {fid: v['xp'] for fid, v in liga.da_semana(docs.values(), dia, ate, bonus).items()}
        for d, doc in docs.items():
            for fid, it in (doc.get('funcionarios') or {}).items():
                v = it['total'] if 'total' in it else liga.total_dia(it)
                tot[fid] = tot.get(fid, 0) + v
                if d == dia:
                    hoje[fid] = {k: it.get(k) for k in ('base', 'ajuste', 'nota', 'total', 'avaliador')}
        atual = next((s for s in reversed(semanas or []) if s.get('destaque_ate', 0) > time.time()), None)
        bonus = bonus or {}
        ult = next((s for s in reversed(bonus.get('semanas') or []) if s.get('destaque_ate', 0) > time.time()), None)
        por_func = liga.bonus_por_func(bonus)
        self.liga = {'total': tot, 'semana': sem, 'hoje': hoje, 'destaque': (atual or {}).get('funcionario'),
                     'destaque_info': atual, 'dias': len(docs), 'bonus': por_func,
                     'bonus_hist': {fid: liga.historico_bonus(bonus, fid) for fid in por_func},
                     'bonus_semana': {g['funcionario'] for g in (ult or {}).get('ganhadores') or [] if g.get('bonus')},
                     'livro': livro if livro is not None and livro.inicio else None}
        self.seq += 1

    def _liga_func(self, fid: str, base: dict) -> dict | None:
        """Nível, XP, patente e bônus do funcionário; None com a liga desativada ([liga].ativa = false)."""
        cfg = self.org.liga
        if not cfg['ativa']:
            return None
        xp = self.liga['total'].get(fid, 0)
        p = liga.progresso(xp, self.liga.get('bonus', {}).get(fid, 0))
        livro = self.liga.get('livro')
        setor = base.get('setor')
        s = self.org.setores.get(setor) or {}
        return dict(p, patente=liga.patente(p['nivel'], cfg['patentes']), coordenador=self.org.coordenador(setor) == fid,
                    cor=s.get('cor'), icone=s.get('icone', ''),
                    semana=self.liga['semana'].get(fid, 0), hoje=self.liga['hoje'].get(fid),
                    semana_destaque=self.liga['destaque'] == fid, avaliador=liga.avaliador(self.org, fid),
                    bonus_hist=self.liga.get('bonus_hist', {}).get(fid, []),
                    bonus_semana=fid in self.liga.get('bonus_semana', ()),
                    rh=rh.ficha(livro, fid) if livro is not None and fid in self.org.funcionarios else None)

    def _rotina_feita(self, w: Worker, t: float):
        """A rotina sem card que acabou, para a conta por entrega: uma vez por subagente, por mais que o retomem. Só a rotina
        declarada na descrição, e nunca a de trabalho de card: essa quem paga é a entrega."""
        cfg, rotina = self.org.liga, self.org.rotina_declarada(w.descricao) if w.tipo == 'subagente' else None
        if cfg['conta'] != rh.CONTA or not rotina or rotina in cfg['rotinas_de_card'] or w.id in self.rotinas_pagas \
                or self.conta_desde is None or t < self.conta_desde or not self._hoje(t):
            return
        self.rotinas_pagas.add(w.id)
        qual = 'rotinas_julgamento' if rotina in cfg['rotinas_de_julgamento'] else 'rotinas'
        self._xp(w.func, qual, t)
        if not w.recusado:                       # só a que acabou sem recusa entra na média do setor (a que caiu nem chega aqui)
            self._xp(w.func, f'{qual}_limpas', t)

    def _quem_opera(self, chave: str, preferido: str | None = None, rotina: str | None = None, quando: float | None = None) -> tuple:
        """(quem assina, setor) de uma linha do feed sobre a operação do card ou do board `chave`: a Produção ou, no do
        estúdio, quem opera o board dele."""
        pmo = self.org.papel('pmo')
        setor = self.org.setor_do_card(pmo, chave)
        if setor != pmo:
            preferido, rotina = None, 'operacao-estudio'
        return self.org.func_ou(preferido, rotina=rotina, setor=setor, quando=quando), setor

    def _revisor_time(self, t: float) -> str | None:
        return self.org.func_ou('renata', rotina='revisar-time', setor=self.org.papel('revisao-time'), quando=t)

    def _hoje(self, t: float) -> bool:
        return datetime.fromtimestamp(t).strftime('%Y-%m-%d') == self.dia

    # ------------------------------------------------------------------ feed
    def _feed(self, t: float, tipo: str, texto: str, func: str | None = None, setor: str | None = None,
              card: str | None = None, **partes):
        """`partes`: o trabalho e o resultado à parte, para a página não os mostrar emendados numa frase só."""
        self.feed_seq += 1
        nome = self._nome(func) if func else None
        self.feed.append({'id': self.feed_seq, 'ts': t, 'tipo': tipo, 'texto': texto, 'func': func,
                          'nome': nome, 'setor': setor or (self._setor_func(func) if func else None),
                          'card': card, **partes})
        if func and func in self.rt:
            self.rt[func].historico.append({'ts': t, 'tipo': tipo, 'texto': texto, 'card': card, **partes})

    def _nome(self, fid: str | None) -> str:
        if not fid:
            return ''
        if fid in self.org.funcionarios:
            return self.org.funcionarios[fid]['nome']
        return self.freelas.get(fid, {}).get('nome', fid)

    def _setor_func(self, fid: str | None) -> str | None:
        if fid in self.org.funcionarios:
            return self.org.funcionarios[fid]['setor']
        return self.freelas.get(fid, {}).get('setor')

    # ------------------------------------------------------------------ cards
    def _fantasma(self, chave: str, c: dict) -> bool:
        """Card do cards.json que só nasceu de uma chave citada em texto: sem título, sem status, sem anotação, sem
        operação explícita (`card`, `nova`, despacho) e fora das listas de trabalho do retrato do board. No card de
        lista ignorada o título não conta: pode ter vindo do retrato, não de uma fonte. Só vale com
        `card_so_conhecido`."""
        chave = str(chave).upper()
        if c.get('explicito') or chave in self.retrato:
            return False
        campos = ('status', 'proximo', 'bloqueio', 'aguardando', 'horas_min', 'worklogs')
        if any(c.get(k) for k in (campos if chave in self.fora_do_quadro else campos + ('titulo',))):
            return False
        return not any(h.get('para') or h.get('etapa') for h in c.get('historico') or [])

    def _citados(self, cards, arquivados: bool = False) -> list[str]:
        """As chaves que o gancho achou no texto (prompt, comando, descrição) e que podem virar card ou prender a
        sessão. Com `card_so_conhecido`, só as de card conhecido: já no painel (operação explícita ou sincronização),
        já lido do rastreador, ou numa lista de trabalho do retrato do board (card de lista ignorada não é trabalho:
        citado, não entra no quadro). O card arquivado no painel (`arquivar`) ou tirado do quadro pela leitura do board
        conta como desconhecido: citado, não volta ao quadro nem prende a sessão; `arquivados` o
        inclui, para a escrita do rastreador. Sem `card_so_conhecido`, todas, como sempre foi."""
        if not self.org.card_so_conhecido:
            return cards or []
        cards = [str(c).upper() for c in cards or [] if c]
        return [c for c in cards if (arquivados or not self._arquivado(c))
                and (c in self.cards or c in self.conhecidos or c in self.retrato)]

    def _arquivado(self, chave: str) -> bool:
        """O card foi tirado do quadro por `bin/estudio arquivar`, ou pela leitura do board que não o trouxe, e nenhuma
        fonte que declara o card o reabriu."""
        return bool((self.cards.get(str(chave).upper()) or {}).get('arquivado'))

    def _novas(self, citadas, validas) -> list[str]:
        """Das chaves citadas, as que `_citados` deixou de fora: ainda não são de card. Vazio no kit, que não filtra."""
        if not self.org.card_so_conhecido:
            return []
        return [c for c in dict.fromkeys(str(x).upper() for x in citadas or [] if x) if c not in validas]

    def _lembrar(self, w: Worker, novas: list[str]):
        """Guarda no worker as chaves que ele citou com força (prompt, skill, brief de subagente) e que ainda não são
        de card: se a própria sessão declarar o card depois (`_declarou`), ele passa a figurar nele."""
        if novas:
            w.citadas = ([c for c in w.citadas if c not in novas] + novas)[-CITADAS_MAX:]

    def _declarou(self, chave: str, sid: str | None, t: float):
        """A sessão `sid` declarou o card pela CLI (o evento `card` leva a sessão quando o harness a informa): quem,
        nessa sessão, tinha citado a chave antes de o painel conhecê-la passa a figurar no card. Quem só anota um
        card que o painel já conhecia (a ronda) não muda de card, nem quem é de outra sessão. O subagente cuja
        descrição declara o card (`Worker.declarado`) só vai para esse card, venha a declaração de onde vier: os
        subagentes do Gerente dividem a sessão dele, e a chave que um brief cita como dado é o card de outro worker."""
        for w in self.workers.values():
            if w.estado == 'concluido' or w.card == chave or self._gerente_sem_card(w):
                continue
            if self._card_fixo(w):
                vale = w.declarado == chave
            else:
                vale = bool(sid) and w.sid == sid and chave in w.citadas
            if not vale:
                continue
            if chave in w.citadas:
                w.citadas.remove(chave)
            if w.travas or w.trabalha_em or w.chamado:       # o que ele faz e a retomada vencem a descrição
                self._card_de_agora(w, t)
                continue
            w.card = chave
            self._tocar(chave, t, w)
            self._marcar_dono(w, t)

    def _fatos(self, w: Worker, ev: dict, t: float):
        """Guarda no subagente o que o gancho tirou do comando dele (painel/card_de_agora.py). A trava solta sai de quem a
        tinha, seja quem for que a soltou; a negada, só de quem a pediu, que volta ao card em que estava."""
        for acao, chave, *ttl in ev.get('travas') or []:
            if acao == 'soltar':
                for x in self.workers.values():
                    x.travas.pop(chave, None)
            elif w.tipo == 'subagente' and acao == 'pegar':
                w.travas.pop(chave, None)                # pega de novo: passa a ser a última
                w.travas[chave] = (t, t + (ttl[0] if ttl else 0))
            elif w.tipo == 'subagente' and acao == 'negada' and w.travas.pop(chave, None) and w.trabalha_em == chave:
                w.trabalha_em, w.trabalha_t = w.trabalhava_em, w.trabalhava_t
        if w.tipo == 'subagente' and ev.get('trabalha_em'):
            if ev['trabalha_em'] != w.trabalha_em:
                w.trabalhava_em, w.trabalhava_t = w.trabalha_em, w.trabalha_t
            w.trabalha_em, w.trabalha_t = ev['trabalha_em'], t

    def _card_de_agora(self, w: Worker, t: float):
        """Põe o subagente no card do trabalho de agora (continuado num card novo, ele aparecia no card com que
        nasceu). Na ordem de confiança: a trava `card-` que pegou por último e ainda segura (das pegas no mesmo comando, a
        do card em que grava); o `--dono` ou o worktree em que grava; a chave da descrição, assim que o painel conhece
        esse card. A mensagem que o retomou em outro card vence o que ele fez antes dela e perde para o que faz
        depois. Card fechado só vale se não houver outro (o integrador, que não tem card na descrição, volta a nenhum) ou se
        a mensagem o chamou para ele já fechado (registrar a entrega, rever o grau), e chave que o painel não conhece não
        vale: nunca a de um brief. Muda o card, nunca a pessoa."""
        if w.tipo != 'subagente':
            return
        presas = sorted((k for k in reversed(w.travas) if w.travas[k][1] > t),
                        key=lambda k: (w.travas[k][0], k == w.trabalha_em), reverse=True)
        fatos = [k for k in (*presas, w.trabalha_em) if k]
        if w.chamado:
            horas = [*(w.travas[k][0] for k in presas), w.trabalha_t]
            fatos = [*(k for k, h in zip(fatos, horas) if h > w.chamado_t), w.chamado, *fatos]
        cards = self._citados([k for k in (*fatos, w.declarado, w.card if fatos else None) if k])
        if not cards:
            return
        card = next((k for k in cards if not self._fechado_em(k, t) or k == w.chamado and self._fechado_em(k, w.chamado_t)), None)
        if card is None:         # todos fechados: o último; quem nasceu sem card na descrição volta ao que tinha (nenhum)
            card = cards[0] if w.declarado or w.chamado in cards else w.nasceu_em if w.trocas else w.card
        self._trocar_de_card(w, card, t, None if card == w.declarado and card not in fatos else card)

    def _fechado_em(self, chave: str, t: float) -> bool:
        """O card estava fechado na hora `t`? Ao reler o dia, ele já está fechado desde o primeiro evento, e o trabalho de
        antes de fechar é dele."""
        c = self.cards.get(chave) or self.conhecidos.get(chave) or {}
        return self.encerrado(c) and t >= (c.get('etapa_desde') or 0)

    def _trocar_de_card(self, w: Worker, card: str | None, t: float, marca: str | None):
        if card != w.card:
            if not w.trocas:
                w.nasceu_em = w.card
            w.trocas.append((t, marca))
            w.card = card
            self._marcar_dono(w, t)

    def _chamar(self, w: Worker, t: float):
        """o subagente começa de novo com uma mensagem por ler. A que declara um card o põe nele. A que não declara
        deixa no da mensagem anterior quem tem card na descrição (é o mesmo trabalho); quem não tem, como o integrador, atende
        um pedido de cada vez e volta ao que tinha."""
        if w.aid not in self.chamados:
            return
        if chave := self.chamados.pop(w.aid):
            w.chamado, w.chamado_t = chave, t
        elif w.chamado and not w.declarado:
            w.chamado = None
            if w.trocas:
                self._trocar_de_card(w, w.nasceu_em, t, w.nasceu_em)
        self._card_de_agora(w, t)

    def _card_da_rota(self, w: Worker) -> str | None:
        """O card pelo qual se escolhe a sala e a pessoa do subagente: o da descrição ou aquele com que nasceu. O de agora
        não entra, para que mudar de card nunca mude de quem é o trabalho nem o gasto."""
        if not w.trocas:
            return w.card
        return w.declarado if w.declarado and self._citados([w.declarado]) else w.nasceu_em

    def _trilha(self, w: Worker, fid: str, card: str | None) -> list[tuple]:
        """A trilha de dono refeita do começo: o trabalho todo é de `fid`, no card da descrição até cada troca."""
        return [(t, fid, c, self._setor_func(fid), self._nome(fid))
                for t, c in [(w.inicio, card), *((t, c or card) for t, c in w.trocas)]]

    def _card_do_subagente(self, desc: str | None, cards: list[str], herdado: str | None) -> tuple[str | None, str | None]:
        """(card, declarado) de um subagente novo: a chave que a descrição declara depois da rotina, se o painel a
        conhece (senão nenhum); sem chave declarada, a primeira chave de card do brief ou o card de quem o lançou."""
        decl = self.org.chave_declarada(desc)
        if decl:
            return (decl if self._citados([decl]) else None), decl
        if self.casa_do_estudio and self.org.rotina_declarada(desc):
            return herdado, None          # rotina sem chave ("ronda 13:07", "registro-estudio: ..."): o card de quem a lançou, nunca o do brief
        return (cards[0] if cards else herdado), None

    def _explicito(self, chave: str | None):
        """Marca o card criado ou tocado por operação explícita (`card`, `nova`, despacho do painel): não é fantasma
        na próxima carga, mesmo sem título. O kit, que não filtra, não ganha o campo."""
        c = self.cards.get(str(chave or '').upper())
        if c is not None and self.org.card_so_conhecido and not c.get('explicito'):
            c['explicito'] = True
            self.cards_sujos = True

    def _card(self, chave: str, t: float, admitir: bool = False, reabrir: bool = False) -> dict | None:
        """O card da chave; com `admitir`, cria o que falta e põe no quadro o que estava fora. O card arquivado
        (`arquivado`, só com `card_so_conhecido`) só volta com `reabrir`, de uma fonte que declara o card e não é mais
        velha que o arquivamento (o reinício reprocessa o dia em ordem): `bin/estudio card` e `nova`, o despacho pelo
        painel, a leitura do board que o traz numa lista de trabalho e a escrita no card pela ferramenta do
        rastreador. Citação num texto não o reabre."""
        chave = chave.upper()
        c = self.cards.get(chave)
        if c is None:
            if not admitir:
                return None
            c = self.cards[chave] = {
                'card': chave, 'titulo': '', 'status': None, 'etapa': 'entrada', 'prioridade': None,
                'tipo': None, 'proximo': '', 'bloqueio': '', 'aguardando': '', 'interno': chave.startswith('INT-'),
                'primeiro': t, 'toque': t, 'historico': [], 'horas_min': 0, 'quadro': True,
            }
            conhecido = self.conhecidos.get(chave) or {}
            for k in ('titulo', 'prioridade', 'tipo'):
                if conhecido.get(k):
                    c[k] = conhecido[k]
            if not c['titulo'] and self.retrato.get(chave):
                c['titulo'] = self.retrato[chave]       # card de lista fora do quadro (ex.: Recursos), citado num texto
            if conhecido.get('status'):
                c['status'] = conhecido['status']
                c['etapa'] = self.org.etapa_do_status(conhecido['status'])
                c['etapa_desde'] = t
            if str(c.get('tipo') or '').lower() in ('epic', 'épico'):
                c['quadro'] = False
            self.cards_sujos = True
        elif admitir and not c.get('quadro') and str(c.get('tipo') or '').lower() not in ('epic', 'épico'):
            if c.get('arquivado') and not (reabrir and t >= float(c['arquivado'])):
                return c                             # arquivado: a citação não o traz de volta
            c['quadro'] = True                       # épico nunca volta ao quadro, mesmo citado na atividade
            c.pop('arquivado', None)
            self.cards_sujos = True
        return c

    # ------------------------------------------------------------------ horas do card
    @staticmethod
    def _horas_card(c: dict):
        """
        horas_min = tempo gasto lido no Jira (horas_jira, no sync) + ajuste dos worklogs vistos depois da leitura:
        id novo entra inteiro, update de id já visto entra pela diferença e update de valor desconhecido espera o
        próximo sync. Sem sync ainda, é a soma do último valor de cada worklog visto.
        """
        base, lido = c.get('horas_jira'), c.get('horas_jira_ts') or 0
        total = base or 0
        for evs in (c.get('worklogs') or {}).values():
            if not evs:
                continue
            final = evs[-1][1]
            if base is None:
                total += final
                continue
            antes = [e for e in evs if e[0] <= lido]
            depois = [e for e in evs if e[0] > lido]
            if not depois:
                continue
            if antes:
                ref = antes[-1][1]
            elif depois[0][2] == 'update':
                ref = depois[0][1]
            else:
                ref = 0
            total += final - ref
        c['horas_min'] = max(0, total)

    def _migrar_horas(self, c: dict):
        """cards.json de antes desta versão: horas_base e worklogs {id: min} vinham de somas repetidas; não valem mais."""
        c.pop('horas_base', None)
        wls = c.get('worklogs')
        if not isinstance(wls, dict) or any(not isinstance(v, list) for v in wls.values()):
            c['worklogs'] = {}
        self._horas_card(c)

    def _horas_do_jira(self, chave: str, minutos, t: float):
        """Tempo gasto da issue (timetracking) no sync: vira a base do card; sync velho do replay não volta o valor."""
        c = self.cards.get(chave.upper())
        if c is None or minutos is None or t < (c.get('horas_jira_ts') or 0):
            return
        c['horas_jira'], c['horas_jira_ts'] = int(minutos), t
        wls = {}
        for wid, evs in (c.get('worklogs') or {}).items():
            antes = [e for e in evs if e[0] <= t]
            depois = [e for e in evs if e[0] > t]
            if '@' in wid and not depois:      # evento sem id já está no Jira e nunca é editado pelo id
                continue
            if antes[-1:] + depois:
                wls[wid] = antes[-1:] + depois  # o último valor lido serve de referência para um update
        c['worklogs'] = wls
        self._horas_card(c)
        self.cards_sujos = True

    def _tocar(self, chave: str | None, t: float, w: 'Worker'):
        if not chave:
            return
        c, func = self.cards.get(chave), w.func
        pode = self._pode_ter(chave, func)
        if c:
            c['toque'] = max(c.get('toque', 0), t)
            if pode and (chave in w.travas or not self._so_confere(w)):
                c['func'] = func
        if pode and func in self.rt and self._hoje(t):
            self.rt[func].cards_hoje.add(chave)

    def _so_confere(self, w: 'Worker') -> bool:
        """O subagente de rotina que não é de card (registro, consulta, ronda, crítico) passa pelo card sem virar o dono
        dele: o registro que limpava um dono errado ficava no lugar dele. Enquanto roda, aparece em `quem`. A
        lista é `[liga].rotinas_de_card`; sem ela, como no kit, toda rotina dá dono. Quem nasceu numa consulta e foi
        retomado para fazer o card pega a trava `card-` dele, e `_tocar` lhe dá o dono; `trabalha_em` não serve de prova,
        porque quem confere também passa pela trava da suíte ou da captura com o `--dono` do card."""
        de_card = self.org.liga['rotinas_de_card']
        rotina = self.org.rotina_declarada(w.descricao) if de_card and w.tipo == 'subagente' else None
        return rotina is not None and rotina not in de_card

    def _gerente_sem_card(self, w: 'Worker | None') -> bool:
        """`w` é a sessão do Gerente na casa do estúdio, que opera sem card: chave num prompt, num
        comando, numa leitura do rastreador, num despacho ou num card declarado por outro worker da mesma sessão nunca a
        põe num card."""
        return (self.casa_do_estudio and w is not None and w.tipo == 'sessao' and w.sid in self.gerente_sids)

    def _card_fixo(self, w: 'Worker') -> bool:
        """O card do subagente não muda pelo que ele lê ou cita: o da chave declarada na descrição, ou, na casa do
        estúdio, o da rotina declarada sem chave (o card de quem a lançou, ou nenhum): o mecânico que confere um card
        no Trello e o registro que escreve nele não passam a figurar nele. Nem o de quem já tem um fato que
        diga em que card trabalha."""
        return bool(w.declarado or w.travas or w.trabalha_em or w.chamado) or (self.casa_do_estudio and w.tipo == 'subagente'
                                     and bool(self.org.rotina_declarada(w.descricao)))

    def _pode_ter(self, chave: str | None, func: str | None) -> bool:
        """`func` pode ser dono do card `chave` (Org.pode_ter_card, pelo setor de quem é)? Sem ninguém, pode. Na casa
        com `setores_do_estudio`, quem está agora na sessão do Gerente opera sem ser dono de card nenhum (regra do
        o dono, 2026-12-21)."""
        if not func:
            return True
        if self.org.rastreador.get('setores_do_estudio') and func in self.rt:
            w = self.workers.get(self.rt[func].worker or '')
            if w is not None and w.tipo == 'sessao' and w.sid in self.gerente_sids:
                return False
        return self.org.pode_ter_card(self._setor_func(func), chave)

    def _status_card(self, chave: str, status: str | None, t: float, admitir: bool = False, reabrir: bool = False,
                     **extra):
        k = chave.upper()
        if extra.get('titulo'):          # o título do Trello começa pela chave: o card guarda o resto
            extra['titulo'] = sem_chave(extra['titulo'], k).strip()
        conhecido = self.conhecidos.setdefault(k, {})
        conhecido.update({a: b for a, b in extra.items() if b})
        if status:
            conhecido['status'] = status
        c = self._card(chave, t, admitir, reabrir)
        if c is None:
            return
        for k, v in extra.items():
            if v:
                c[k] = v
        if extra.get('tipo') and str(extra['tipo']).lower() in ('epic', 'épico'):
            c['quadro'] = False
        if status and status != c.get('status') and t < (c.get('status_ts') or 0):
            self._hist_add(c, {'ts': t, 'de': None, 'para': status})   # evento antigo (replay): só histórico
            self.cards_sujos = True
            return
        if status:
            c['status_ts'] = max(c.get('status_ts') or 0, t)
        if status and status != c.get('status'):
            antes = c.get('status')
            etapa_antes = c.get('etapa') if antes else None
            c['status'] = status
            nova = self.org.etapa_do_status(status)
            if etapa_antes in ('hml', 'cliente') and nova in ('entrada', 'execucao'):
                self._xp(c.get('xp_avanco'), 'reprovacoes', t)      # reprovação do QA pesa em quem entregou
            if nova != c.get('etapa'):
                c['etapa'] = nova
                c['etapa_desde'] = t
            self._hist_add(c, {'ts': t, 'de': antes, 'para': status})
            if antes and c.get('quadro'):
                self._feed(t, 'etapa', f'{chave}: {antes} → {status}', setor=self._quem_opera(chave)[1], card=chave)
        self.cards_sujos = True

    # ------------------------------------------------------------------ alocação
    def _livre(self, fid: str, wid: str) -> bool:
        r = self.rt.get(fid)
        if r is None:
            return False
        return r.worker in (None, wid) or not self._vivo(r.worker)

    def _vivo(self, wid: str | None) -> bool:
        """O worker existe e não terminou: só ele ocupa uma pessoa."""
        w = self.workers.get(wid) if wid else None
        return w is not None and w.estado != 'concluido'

    def _alocar(self, w: Worker, setor: str, pref: str | None, t: float, modelo: str | None = None,
                compartilha: str | None = None):
        """Põe o worker num funcionário do setor. `modelo` (o pedido ao subagente) faz preferir quem tem esse
        modelo no organograma, e um freela do setor (que herda o padrão do setor) antes de alguém de outro modelo;
        `compartilha` (id do worker que lançou o subagente) deixa o dono da rotina atender o próprio subagente mesmo
        ocupado com ele (ex.: o Gerente, no fechamento)."""
        if setor not in self.org.setores:
            setor = self.org.setor_base
        if w.tipo == 'sessao' and w.card and not self.org.pode_ter_card(setor, w.card):
            setor, pref = self.org.papel('interno'), None     # como o subagente (`_rota_subagente`)
        if w.func and self._setor_func(w.func) == setor and (pref is None or pref == w.func):
            w.setor = setor
            self._marcar_dono(w, t)
            return
        self._soltar(w, t, concluiu=False)
        w.setor = setor
        if pref and compartilha and pref in self.rt and compartilha in (self.rt[pref].worker, *self.rt[pref].extras):
            w.func = pref                      # mesmo funcionário: não toma a mesa de quem o lançou
            w.desde = t
            self._marcar_dono(w, t)
            return
        escolha = None
        membros = self.org.setores[setor]['funcionarios']
        fam = self.org.nivel_do_modelo(modelo, t)    # o modelo pedido ao subagente, como nível de [modelos]
        do_modelo = lambda f: fam is None or (self.org.modelo_func(f, setor) or {}).get('modelo') == fam
        deslocado = self._deslocavel(w, pref)
        if deslocado is not None:
            self._soltar(deslocado, t, concluiu=False)
        dela = self._e_dela(w, pref)
        if pref and (dela or (self._livre(pref, w.id) and do_modelo(pref))):
            escolha = pref                     # ocupada, ela conta mais este trabalho (abaixo), e o gasto também
        if escolha is None and w.card:
            for fid in membros:
                if self.rt[fid].ultimo_card == w.card and self._livre(fid, w.id) and do_modelo(fid):
                    escolha = fid
                    break
        if escolha is None:
            livres = [f for f in membros if self._livre(f, w.id)]
            candidatos = [f for f in livres if do_modelo(f)]
            if not candidatos and fam and (self.org.setores[setor].get('modelo') != fam):
                candidatos = livres                # nem o freela teria o modelo: segue a regra de antes
            padrao = [f for f in candidatos if self.org.funcionarios[f].get('padrao')]
            fora_pausa = [f for f in (padrao or candidatos) if self.rt[f].pausa_ate <= t]
            lista = fora_pausa or padrao or candidatos
            escolha = lista[0] if lista else None
        if escolha is None and self.org.sem_freela:
            escolha = self._menos_ocupada(w, membros, pref, do_modelo)
        if escolha is None:
            self._n_freela += 1
            escolha = f'freela-{self._n_freela}'
            self.freelas[escolha] = {'id': escolha, 'nome': f'Freela {self._n_freela}', 'cargo': 'Terceirizado',
                                     'setor': setor, 'freela': True, 'skills': []}
            self.rt[escolha] = FuncRT()
        r = self.rt[escolha]
        if self._livre(escolha, w.id):
            r.worker = w.id
            r.pausa_ate = 0.0
        else:                                # já tem outro worker vivo: este é mais um dela, nunca de um freela
            r.extras.append(w.id)
        w.desde = t
        if self._hoje(t):
            r.tarefas_hoje += 1
        w.func = escolha
        self._marcar_dono(w, t)
        if deslocado is not None:            # quem estava na mesa sem ser nomeado vai para outra
            self._realocar(deslocado, t)

    def _na_sala_do_card(self, w: Worker, t: float):
        """a sessão que acabou de pegar um card muda de sala se a dela não pode tê-lo (card do estúdio num setor de
        jogo; a regra está no `_alocar`). Antes ficava onde estava, e a Mina apareceu nos cards EST de uma sessão comum."""
        if w.tipo == 'sessao' and w.func:
            self._alocar(w, w.setor, w.func, t)

    def _menos_ocupada(self, w: Worker, membros: list, pref: str | None, do_modelo) -> str | None:
        """EST-nn, com `[empresa] freela = false`: o setor está cheio e o trabalho não é de ninguém pela descrição (uma
        sessão, um subagente sem rotina, uma rotina de setor sem nome). Fica com quem já o rodava ou, sem isso, com quem
        tem menos trabalhos vivos, entre as pessoas do modelo pedido (sem nenhuma, entre todas) que podem ter o card. No
        empate, o padrão do setor e depois a ordem do organograma."""
        cand = [f for f in membros if do_modelo(f)] or list(membros)
        if w.card:
            cand = [f for f in cand if self._pode_ter(w.card, f)] or cand
        if pref in cand:
            return pref
        vivos = lambda f: sum(self._vivo(x) for x in (self.rt[f].worker, *self.rt[f].extras))
        return min(cand, key=lambda f: (vivos(f), not self.org.funcionarios[f].get('padrao')), default=None)

    def _deslocavel(self, w: Worker, pref: str | None) -> Worker | None:
        """o subagente cuja descrição nomeia `pref` ("interno EST-nn: ... (Krempe)") tem a mesa dela. Quem
        a ocupa sem nomeá-la (o transbordo de outra pessoa ocupada, ou um subagente sem nome) cede o lugar e vai para
        outra mesa: antes, o worker retomado do EST-nn virou freela-85 porque o transbordo da Kirwin estava na mesa
        da Krempe. Só quem nomeia a pessoa tira alguém da mesa; quem já é dela (nomeia, ou é a rotina de dono fixo
        sem nome: "interno EST-nn: ..." é do Fritz) fica, e o novo também é dela (`FuncRT.extras`)."""
        if not self._e_dela(w, pref):
            return None
        r = self.rt.get(pref)
        if r is None or r.worker in (None, w.id) or not self._vivo(r.worker):
            return None
        atual = self.workers[r.worker]
        if atual.tipo != 'subagente' or self._de_quem(atual) == pref:
            return None
        return atual

    def _nomeada(self, w: Worker) -> str | None:
        """A pessoa que a descrição do subagente de rotina nomeia entre parênteses (como em `_rota_subagente`)."""
        return self.org.pessoa_da_descricao(w.descricao) if self.org.rotina(w.descricao) in self.org.rotinas else None

    def _e_dela(self, w: Worker, pref: str | None) -> bool:
        """O subagente é de `pref`: a descrição a nomeia ou, sem nome, ela é a dona fixa da rotina ("interno EST-nn: ..."
        é do Fritz). O trabalho é dela, esteja ela livre ou não, e nunca de um freela. Só com
        `[empresa] subagente_nomeado = true`: no kit, o dono ocupado segue transbordando para um colega."""
        return bool(pref) and w.tipo == 'subagente' and pref in self.org.funcionarios \
            and bool(self.org.empresa.get('subagente_nomeado')) and self._de_quem(w) == pref

    def _de_quem(self, w: Worker) -> str | None:
        """A pessoa de quem é o subagente: a que a descrição nomeia ou, sem nome, o dono fixo da rotina quando ele nasceu."""
        return self._nomeada(w) or self.org.dono_rotina(self.org.rotina(w.descricao), w.inicio)

    def _realocar(self, w: Worker, t: float):
        """O subagente que cedeu a mesa vai para onde a rotina dele manda, sem a mesa de onde saiu."""
        mae = self.workers.get(w.delegado_por or '') or self.workers.get(f's:{w.sid}')
        setor, pref, modelo, compartilha = self._rota_subagente(w.atype, w.descricao, w.modelo_pedido, mae, self._card_da_rota(w),
                                                                w.declarado, w.inicio)
        self._alocar(w, setor, pref, t, modelo=modelo, compartilha=compartilha)

    def _marcar_dono(self, w: Worker, t: float):
        """anota quem está nessa sessão/subagente (e em que card) a partir de t, quando muda."""
        if w.tipo == 'pontual' or not w.func:
            return
        k = f'a:{w.aid}' if w.tipo == 'subagente' else f's:{w.sid}'
        tr = self.donos.setdefault(k, [])
        if not tr or tr[-1][1] != w.func or tr[-1][2] != w.card:
            tr.append((t, w.func, w.card, self._setor_func(w.func), self._nome(w.func)))
        if w.tipo == 'subagente' and k not in self.donos_info:
            self.donos_info[k] = w.descricao

    def _soltar(self, w: Worker, t: float, concluiu: bool):
        fid = w.func
        rende = concluiu and self._rende(w)
        if concluiu:
            w.trabalhou = False
        if fid:
            w.ultimo_func = fid
            if rende:
                self._xp(fid, {'subagente': 'concluidas', 'sessao': 'turnos', 'pontual': 'pontuais'}[w.tipo], t)
                self._rotina_feita(w, t)
        if not fid or fid not in self.rt:
            w.func = None
            return
        r = self.rt[fid]
        if w.id in r.extras:                 # um dos outros workers da pessoa: ela segue com o principal
            r.extras.remove(w.id)
            r.ultimo_card = w.card or r.ultimo_card
            if concluiu:
                r.ultimo_resultado = self._resultado_de(w)
        elif r.worker == w.id:
            r.worker = None
            r.ultimo_card = w.card or r.ultimo_card
            if concluiu:
                r.concluiu_em = t
                r.pausa_ate = t + PAUSA_CAFE
                r.ultimo_resultado = self._resultado_de(w)
            self._promover(r)
        w.func = None

    def _rende(self, w: Worker) -> bool:
        """o fim de um subagente só é tarefa concluída, e só rende XP, com início registrado e trabalho desde o fim
        anterior (uma ferramenta ou um texto de resposta). O da sessão e o do atendimento rápido contam como sempre."""
        return w.tipo != 'subagente' or (w.aid in self.inicios and w.trabalhou)

    def _resultado_de(self, w: Worker) -> str:
        """O "Último resultado" da ficha: o texto com que ele terminou. Subagente que não deixou texto (entregou pelo
        relatório) fica com o que ele fez, a descrição que o lançou, e não com o nome da última ferramenta."""
        return w.resultado or (f'Concluiu: {w.o_que_faz(self.org)}' if w.tipo == 'subagente' else w.atividade)

    def _promover(self, r: FuncRT):
        """Sem o worker principal, o próximo worker vivo da pessoa passa a ser o principal."""
        r.extras = [x for x in r.extras if self._vivo(x)]
        if r.worker is None and r.extras:
            r.worker = r.extras.pop(0)
            r.pausa_ate = 0.0

    # ------------------------------------------------------------------ workers
    def _sessao(self, sid: str, t: float, cwd: str = '') -> Worker:
        wid = f's:{sid}'
        w = self.workers.get(wid)
        if w is None:
            w = self.workers[wid] = self.workers_sessao[wid] = Worker(id=wid, tipo='sessao', sid=sid, inicio=t, ultimo=t,
                                                                      cwd=cwd)
            self._alocar(w, self.org.setor_base, None, t)
        if cwd:
            w.cwd = cwd
        return w

    def _lancar(self, tuid: str, pend: dict):
        self.lancados[tuid] = pend
        self._lancado_velho = min(self._lancado_velho, pend.get('ts', self._lancado_velho))

    def _subagente(self, ev: dict, t: float) -> Worker:
        aid = ev['aid']
        wid = f'a:{aid}'
        w = self.workers.get(wid)
        if w is not None:
            return w
        sid = ev.get('sid', '')
        mae = self.workers.get(f's:{sid}')
        atype = ev.get('atype') or 'general-purpose'
        # o pendente deste aid (o PostToolUse já o ligou); senão o da chamada que o meta.json do subagente nomeia
        # (o SubagentStart não traz a descrição, e o pendente mais antigo pode ser o de uma chamada em paralelo
        # ou o de uma que a trava de delegação recusou, que não deixa PostToolUse); só sem os dois, o primeiro do
        # mesmo tipo ainda sem aid, a conferir pelo meta.json nos próximos eventos (`_conferir_par`)
        livres = [p for p in self.pendentes if p['sid'] == sid and not p.get('aid')]
        pend = next((p for p in self.pendentes if p.get('aid') == aid), None)
        par = 'aid' if pend else ''
        meta = None
        if pend is None:
            meta = self._meta(sid, aid)
            tu = (meta or {}).get('toolUseId')
            pend = next((p for p in livres if tu and p.get('tuid') == tu), None)
            if pend is None and tu and tu in self.lancados:
                # outro subagente levou esta chamada por palpite: ela é deste; aquele confere o meta.json dele depois
                pend = self.lancados[tu]
                for x in self.workers.values():
                    if x.tipo == 'subagente' and x.tuid == tu and x.par == 'palpite':
                        x.tuid = None
            par = 'meta' if pend else ''
        if pend is None and not (meta or {}).get('description'):
            pend = (next((p for p in livres if curto(p['subtipo']) == curto(atype)), None)
                    or next(iter(livres), None))
            par = 'palpite' if pend else ''
        if pend:
            if pend in self.pendentes:
                self.pendentes.remove(pend)
            if pend.get('tuid'):
                self._lancar(pend['tuid'], pend)
        elif (meta or {}).get('description'):     # lançado fora do que o painel viu: a descrição é a do meta.json
            mae_card = mae.card if mae else None
            card0, decl0 = self._card_do_subagente(meta['description'][:120], [], mae_card)
            pend = {'sid': sid, 'tuid': meta.get('toolUseId'), 'desc': meta['description'][:120], 'subtipo': atype,
                    'card': card0, 'declarado': decl0, 'modelo': meta.get('model'), 'citadas': [], 'cards': []}
            par = 'meta'
        desc = pend['desc'] if pend else curto(atype)
        decl = (pend or {}).get('declarado')
        if decl:                     # a chave da descrição; desconhecida, nenhum card (nem o de quem o lançou)
            card = decl if self._citados([decl]) else None
        elif pend and self.casa_do_estudio:
            card = pend.get('card')  # o que `_card_do_subagente` decidiu no lançamento (rotina sem chave: nenhum)
        else:
            card = (pend or {}).get('card') or (mae.card if mae else None)
        quem = self.workers.get((pend or {}).get('quem') or '') or mae
        w = self.workers[wid] = Worker(id=wid, tipo='subagente', sid=sid, aid=aid, atype=atype, descricao=desc,
                                       card=card, inicio=t, ultimo=t, delegado_por=mae.id if mae else None,
                                       atividade='Começando', cwd=ev.get('cwd', ''),
                                       citadas=list((pend or {}).get('citadas') or []), declarado=decl,
                                       tuid=(pend or {}).get('tuid'), par=par, modelo_pedido=(pend or {}).get('modelo'))
        setor, pref, modelo, compartilha = self._rota_subagente(atype, desc, (pend or {}).get('modelo'), mae, card, decl, t)
        self._alocar(w, setor, pref, t, modelo=modelo, compartilha=compartilha)
        if CRITICO.search(desc):
            self._xp(w.func, 'criticas', t)
            rodada = re.search(r'\br(\d+)\b', desc, re.I)
            if rodada and int(rodada.group(1)) >= 2 and quem is not None:
                self._xp(quem.func or quem.ultimo_func, 'retrabalho', t)
            # crítico que fecha na 1ª rodada (sem r2 do mesmo card no dia) é entrega verificada de quem fez
            exe = (quem.func or quem.ultimo_func) if quem is not None else None
            if card and exe and self._hoje(t):
                ck = self.xp_criticos.setdefault(card, {'quem': exe, 'max': 0})
                ck['max'] = max(ck['max'], int(rodada.group(1)) if rodada else 1)
        if self._hoje(t):
            self.subagentes_hoje += 1
        self._tocar(card, t, w)
        faz = w.o_que_faz(self.org)
        self._feed(t, 'inicio', f'começou: {faz}', func=w.func, card=card, trabalho=faz, papel=w.papel(self.org))
        return w

    def _rota_subagente(self, atype: str | None, desc: str, modelo: str | None, mae: Worker | None,
                        card: str | None = None, declarado: str | None = None, quando: float | None = None):
        """(setor, preferido) e os nomes `modelo` e `compartilha` do `_alocar` de um subagente pela descrição. Sem
        rotina com dono ou setor (ou com a chave declarada na descrição), o subagente de um card que o setor achado não pode
        ter (card do estúdio caindo num setor de jogo) vai para a Engenharia Interna, que sempre tem alguém para isso. A ronda e a
        entrada, que citam cards do estúdio no brief, ficam onde estão. `quando` é a hora em que ele nasceu: sem nome na descrição, é de quem tinha a rotina então."""
        # subagente de rotina do Gerente ("ronda 13:07", "Rotina entrada (Rita)") é trabalho do dono da rotina
        # ([[delegacao]]), não do setor que a regex da descrição acharia (a ronda e o revisar-time caíam noutra pessoa)
        rot = self.org.rotina(desc)
        dono = self.org.dono_rotina(rot, quando)
        nomeada = self.org.pessoa_da_descricao(desc) if rot in self.org.rotinas else None
        dono = nomeada or dono                  # "critico EST-nn r1 (Dupin)": o trabalho é de quem a descrição nomeia
        rota = (self.org.funcionarios[dono]['setor'], dono) if dono else self.org.rota_agente(atype, desc)
        modelo = None if dono else modelo
        if nomeada:                             # ocupada, o transbordo fica no nível dela, não no colega mais barato
            modelo = (self.org.modelo_func(nomeada) or {}).get('modelo')
        setor_rot = None if dono else self.org.setor_rotina(rot, quando)
        if setor_rot:                    # rotina de um setor (crítico → QA, mecânico → Administrativo), no modelo dele
            if not rota or rota[0] != setor_rot:
                rota = (setor_rot, None)
            modelo = modelo or self.org.setores[setor_rot].get('modelo')
        setor, pref = rota if rota else ((mae.setor if mae else self.org.setor_execucao), None)
        if not rota and setor in (self.org.setor_base, self.org.papel('pmo')):
            setor = self.org.setor_execucao     # execução delegada sem pista vai para o 1º squad
        interno = self.org.papel('interno')
        sem_rotina = not dono and not setor_rot
        if card and interno and (sem_rotina or declarado == card) and not self.org.pode_ter_card(setor, card):
            setor, pref, dono = interno, None, None
        return setor, pref, modelo, (mae.id if (dono and mae) else None)

    def _corrigir_subagente(self, sub: Worker, ev: dict, mae: Worker, t: float):
        """O SubagentStart não traz a descrição: com chamadas Agent em paralelo, o subagente pode ter nascido com o
        pendente de outra chamada. O PostToolUse diz o aid de cada chamada, e dele saem a descrição, o card e a sala."""
        desc = ev['desc']
        cards = self._citados(ev.get('cards'))
        sub.descricao = desc
        nascido, sub.declarado = self._card_do_subagente(desc, cards, mae.card if mae else None)
        sub.card = sub.trocas[-1][1] or nascido if sub.trocas else nascido       # o que ele fez continua valendo
        sub.nasceu_em = nascido
        sub.citadas = self._novas(ev.get('cards'), cards)[-CITADAS_MAX:]
        sub.modelo_pedido = ev.get('modelo') or sub.modelo_pedido
        k = f'a:{sub.aid}'
        self.donos_info[k] = desc
        setor, pref, modelo, compartilha = self._rota_subagente(sub.atype, desc, ev.get('modelo'), mae, nascido, sub.declarado,
                                                                sub.inicio)
        if sub.estado == 'concluido':
            # o PostToolUse de uma chamada síncrona chega depois do SubagentStop. O que terminou não volta a
            # ocupar ninguém (antes, a pessoa ficava "trabalhando" nele por horas); o gasto dele, sim, é de quem a
            # descrição nomeia (ou do dono da rotina), do começo ao fim
            if pref in self.org.funcionarios:
                self.donos[k] = self._trilha(sub, pref, nascido)
            return
        self._alocar(sub, setor, pref, t, modelo=modelo, compartilha=compartilha)
        self._marcar_dono(sub, t)
        if sub.func:          # o par estava errado desde o começo: a trilha de dono também (o gasto, o "diverge")
            self.donos[k] = self._trilha(sub, sub.func, nascido)

    def _meta(self, sid: str | None, aid: str | None) -> dict | None:
        if not self.meta_subagente or not sid or not aid:
            return None
        try:
            return self.meta_subagente(sid, aid)
        except Exception:  # noqa: BLE001 — o painel segue pelo palpite
            return None

    def _conferir_par(self, w: Worker, t: float):
        """o subagente pareado por palpite confere o meta.json dele (que o Claude Code grava logo depois do
        SubagentStart) e, se a chamada é outra, fica com ela; o subagente que estava com essa chamada, também por
        palpite, fica com a que este tinha (dois lançamentos em paralelo que começaram na ordem inversa)."""
        if w.par != 'palpite' or w.par_tentativas >= PAR_TENTATIVAS or not self.meta_subagente:
            return
        w.par_tentativas += 1
        meta = self._meta(w.sid, w.aid) or {}
        tu = meta.get('toolUseId')
        if not tu:
            return
        w.par = 'meta'
        if tu == w.tuid:
            return
        lanc = self.lancados.get(tu) or next((p for p in self.pendentes if p.get('tuid') == tu), None)
        if lanc is None:              # a chamada não passou pelo painel: vale a descrição do meta.json
            if meta.get('description') and meta['description'][:120] != w.descricao[:120]:
                w.tuid = tu
                self._corrigir_subagente(w, {'desc': meta['description'][:120], 'cards': [], 'modelo': meta.get('model')},
                                         self.workers.get(f's:{w.sid}'), t)
            return
        if lanc in self.pendentes:
            self.pendentes.remove(lanc)
            self._lancar(tu, lanc)
        velho = self.lancados.get(w.tuid) if w.tuid else None
        outro = next((x for x in self.workers.values()
                      if x is not w and x.tipo == 'subagente' and x.tuid == tu and x.par == 'palpite'), None)
        if outro is not None and velho is not None:
            self._soltar(outro, t, concluiu=False)     # a mesa do outro é a deste: solta antes de trocar
            self._repor(w, lanc, t)
            self._repor(outro, velho, t)
            return
        if outro is not None:
            outro.tuid = None
        self._repor(w, lanc, t)

    def _repor(self, w: Worker, lanc: dict, t: float):
        """Dá ao subagente a chamada Agent `lanc`: a descrição, o card e o dono que o lançamento diz."""
        w.tuid = lanc.get('tuid')
        w.declarado = lanc.get('declarado')
        quem = self.workers.get(lanc.get('quem') or '') or self.workers.get(f's:{w.sid}')
        if w.descricao != lanc['desc']:
            self._corrigir_subagente(w, {'desc': lanc['desc'], 'cards': lanc.get('cards') or [],
                                         'modelo': lanc.get('modelo')}, quem, t)
        elif w.func is None and w.estado != 'concluido':     # a mesma descrição: só volta para a mesa
            self._retomar(w, t)

    def _retomar(self, w: Worker, t: float):
        """O subagente que terminou e volta a trabalhar (retomado por SendMessage: o mesmo aid ganha outro
        SubagentStart; ou um evento depois do fim por inatividade) volta para quem a descrição nomeia ou para o dono
        da rotina, como no lançamento; sem nenhum dos dois, para quem o rodava (antes, para o primeiro livre
        do setor, e a retomada do EST-nn apareceu como freela-85)."""
        w.estado, w.fim, w.ultimo, w.pergunta, w.queda = 'trabalhando', None, t, None, None
        mae = self.workers.get(w.delegado_por or '') or self.workers.get(f's:{w.sid}')
        setor, pref, modelo, compartilha = self._rota_subagente(w.atype, w.descricao, w.modelo_pedido, mae, self._card_da_rota(w),
                                                                w.declarado, w.inicio)
        if pref is None and w.ultimo_func and self._setor_func(w.ultimo_func) == setor:
            pref = w.ultimo_func
        self._alocar(w, setor, pref, t, modelo=modelo, compartilha=compartilha)

    def _pontual(self, setor: str, fid: str | None, texto: str, card: str | None, sid: str, t: float):
        membros = self.org.setores.get(setor, {}).get('funcionarios', [])
        if not self.org.pode_ter_card(setor, card):      # card do estúdio: quem é do time de um jogo não o atende
            membros = [f for f in membros if not self.org.funcionarios[f].get('jogo')]
            if fid not in membros or not self._livre(fid, ''):
                fid = next((f for f in membros if self._livre(f, '')), None)
        if not ((fid and self._livre(fid, '')) or any(self._livre(f, '') for f in membros)):
            self._feed(t, 'pontual', texto, func=fid, setor=setor, card=card)   # setor ocupado: só registra
            return
        self._n_pontual += 1
        w = Worker(id=f'p:{self._n_pontual}', tipo='pontual', sid=sid, descricao=texto, card=card, inicio=t,
                   ultimo=t, atividade=texto)
        self.workers[w.id] = w
        self._alocar(w, setor, fid, t)
        self._tocar(card, t, w)
        self._feed(t, 'pontual', texto, func=w.func, card=card)
        if w.func in self.rt and self._hoje(t):
            self.rt[w.func].ferramentas_hoje += 1

    def _contar(self, w: Worker, t: float):
        self._marcar_dono(w, t)
        if not self._hoje(t):
            return
        if w.func:
            self.xp_min.setdefault(w.func, set()).add(int(t // 60))
        h = datetime.fromtimestamp(t).hour
        self.por_hora[h] += 1
        self.por_hora_setor[h][w.setor] = self.por_hora_setor[h].get(w.setor, 0) + 1
        self.por_setor[w.setor] = self.por_setor.get(w.setor, 0) + 1
        self.minutos_ativos.add(int(t // 60))
        if w.func in self.rt:
            self.rt[w.func].ferramentas_hoje += 1

    # ------------------------------------------------------------------ eventos
    def processar(self, ev: dict):
        t = ts_epoch(ev.get('ts'))
        if not self._hoje(t) and t > self.agora - 60 and datetime.fromtimestamp(t).strftime('%Y-%m-%d') > self.dia:
            self._zerar_dia(t)
        self.ultimo_evento = max(self.ultimo_evento, t)
        nome = ev.get('ev', '')
        try:
            if nome == 'empresa':
                self._cmd(ev, t)
            elif self.esconder_teste and str(ev.get('sid') or '').startswith('teste-'):
                pass
            elif ev.get('aid') and nome not in ('SubagentStart', 'SubagentStop'):
                self._evento_subagente(ev, t)
            else:
                getattr(self, f'_ev_{nome}', self._ev_outro)(ev, t)
            if ev.get('sid') and ev['sid'] == self.gerente_sid:       # o evento do subagente traz o sid de quem o abriu
                self.operacao['sinal'] = max(self.operacao['sinal'], t)
            self._acompanhar_esperas(t)
        finally:
            self.seq += 1

    def _ev_outro(self, ev, t):
        pass

    def _ev_SessionStart(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        w.estado, w.ultimo, w.atividade = 'ocioso', t, 'Sessão aberta'
        if ev.get('origem') in ('startup', ''):
            self._feed(t, 'sessao', 'abriu uma sessão', func=w.func)
        if self._continua_o_gerente(w, ev, t):
            self.gerente_sid = w.sid
            self.gerente_sids.add(w.sid)
            w.encerrada, w.card = False, None

    def _continua_o_gerente(self, w: Worker, ev: dict, t: float) -> bool:
        """Na casa do estúdio, a sessão que reabre a conversa do Gerente é o Gerente: a própria sessão
        retomada (source "resume") depois do fim, ou outra ("fork", ou "resume" com id novo) aberta na mesma pasta até
        GERENTE_FORK_JANELA s depois do fim da sessão do Gerente, sem outro Gerente aberto. Em 2026-12-21 o Claude Code
        reiniciou às 16:13: a sessão do Gerente terminou (SessionEnd, motivo "other") e voltou 6 s depois como fork, que o
        painel não sabia Gerente (o card do primeiro prompt nela, o "registro-estudio: ..." herdando esse card, a trava de
        escrita do EST-nn sem reconhecê-la). O SessionStart não diz de que sessão o fork saiu."""
        fim = self.gerente_fim
        if not (self.casa_do_estudio and fim and self.gerente_sid is None and ev.get('origem') in ('fork', 'resume')):
            return False
        sid, t_fim, cwd = fim
        if w.sid == sid:
            return True
        return 0 <= t - t_fim <= GERENTE_FORK_JANELA and bool(cwd) and (ev.get('cwd') or w.cwd) == cwd

    def _ev_SessionEnd(self, ev, t):
        sid = ev.get('sid', '')
        self.atividade_main[sid] = max(self.atividade_main.get(sid, 0), t)
        if f's:{sid}' in self.workers:
            self.workers[f's:{sid}'].encerrada = True
            self.workers[f's:{sid}'].parado_em = None
        if sid == self.gerente_sid:
            w = self.workers.get(f's:{sid}')
            self.gerente_fim = (sid, t, ev.get('cwd') or (w.cwd if w else ''))
            self.gerente_sid, self.gerente_pergunta = None, None
        self._resolver_alertas_da_sessao(sid)
        for w in list(self.workers.values()):
            if w.sid == sid and w.estado in ('trabalhando', 'aguardando', 'ocioso'):
                w.estado, w.fim = 'concluido', t
                self._soltar(w, t, concluiu=w.tipo != 'sessao')
        self.pendentes = [p for p in self.pendentes if p['sid'] != sid]

    def _ev_UserPromptSubmit(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        auto = bool(ev.get('auto'))                   # aviso de subagente ou ronda agendada, não é o usuário
        dele = ev.get('quem') == 'usuario'            # a transcrição prova que foi ele; sem a prova, nada diz "Você"
        # a pergunta do Gerente atravessa os avisos: quem fala depois deles ainda a responde
        era_espera = not auto and (w.estado == 'aguardando' or bool(self.gerente_pergunta and w.sid == self.gerente_sid))
        cards = self._citados(ev.get('cards'))
        self._lembrar(w, self._novas(ev.get('cards'), cards))
        for c in cards:
            self._card(c, t, admitir=True)
        if cards:
            w.card = cards[0]
        w.estado, w.pergunta, w.ultimo, w.desde = 'trabalhando', None, t, t
        w.parado_em, w.espera_tipo = None, None
        self.atividade_main[w.sid] = max(self.atividade_main.get(w.sid, 0), t)
        cmd = ev.get('comando')
        if cmd in ('/empresa', self.org.comando_base) and ev.get('arg') in ARGS_GERENTE:
            self.gerente_sid = w.sid
            self.gerente_sids.add(w.sid)
        if self._gerente_sem_card(w):
            w.card = None
        if w.sid == self.gerente_sid and not ev.get('auto'):
            self.gerente_pergunta = None              # o usuário falou com o Gerente pelo terminal
        if not ev.get('auto'):
            self._resolver_alertas_da_sessao(w.sid)
        w.atividade = f'Recebeu {cmd}' if cmd else (
            'Lendo o relatório de um subagente' if auto else 'Recebeu instrução do CEO' if dele else 'Recebeu uma mensagem')
        rota = self.org.rota_skill(cmd.lstrip('/')) if cmd else None
        if w.sid in self.gerente_sids:
            rota = self._rota_gerente()
        if rota:
            self._alocar(w, rota[0], rota[1], t)
        elif w.func is None:
            self._alocar(w, w.setor, None, t)
        else:
            self._na_sala_do_card(w, t)
        if era_espera and ev.get('quem') != 'incerto' and self._hoje(t):      # o evento de antes da EST-nn não traz a origem
            self.decisoes_hoje += 1
        self._tocar(w.card, t, w)
        self._marcar_dono(w, t)
        if auto:
            return
        alvo = f' ({", ".join(cards)})' if cards else ''
        o_que = f'Você → {self._nome(w.func)}: {"respondeu" if era_espera else "nova instrução"}' if dele else 'recebeu uma mensagem'
        self._feed(t, 'ceo', f'{o_que}{" " + cmd if cmd else ""}{alvo}', func=w.func, card=w.card)

    def _ev_PreToolUse(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        w.parado_em = None
        self.atividade_main[w.sid] = max(self.atividade_main.get(w.sid, 0), t)
        if w.espera_tipo in ('pergunta', 'permissao'):
            w.espera_tipo = None
        self._ferramenta(w, ev, t, principal=True)

    def _evento_subagente(self, ev, t):
        w = self._subagente(ev, t)
        self._conferir_par(w, t)
        nome = ev.get('ev')
        w.trabalhou = w.trabalhou or nome == 'PreToolUse'
        if ev.get('tool'):                    # no meio do turno ele lê a mensagem e segue no que fazia
            self.chamados.pop(w.aid, None)
        if nome != 'PreToolUse' and ev.get('travas'):        # a trava que o comando pediu e estava com outro
            self._fatos(w, ev, t)
            self._card_de_agora(w, t)
        if nome == 'PreToolUse':
            self._ferramenta(w, ev, t, principal=False)
        elif nome == 'PostToolUse':
            self._pos(w, ev, t)
        elif nome == 'PostToolUseFailure':
            self._falha(w, ev, t)
        elif nome == 'StopFailure':
            self._caiu(w, ev, t)

    def _caiu(self, w: Worker, ev: dict, t: float):
        """O subagente que um erro da API derrubou: no lugar do SubagentStop, que não vem. Solta a pessoa sem
        contar entrega e fica nos gargalos até alguém voltar ao trabalho dele."""
        w.queda = {'ts': t, 'motivo': motivo_da_queda(ev.get('erro'))}
        w.estado, w.fim, w.ultimo = 'concluido', t, t
        w.resultado = w.atividade = f'Caiu: {w.queda["motivo"]}'
        func = w.func
        self._soltar(w, t, concluiu=False)
        if func in self.rt:
            self.rt[func].erro_em, self.rt[func].ultimo_resultado = t, w.resultado
        faz = w.o_que_faz(self.org)
        self._feed(t, 'erro', f'caiu: {faz} — {w.queda["motivo"]}', func=func, card=w.card, trabalho=faz, papel=w.papel(self.org), resultado=w.queda['motivo'])

    def _ev_StopFailure(self, ev, t):
        """O turno de uma sessão que um erro da API encerrou: ela segue aberta, à espera de quem a abriu."""
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        motivo = motivo_da_queda(ev.get('erro'))
        w.estado, w.ultimo, w.parado_em, w.atividade = 'ocioso', t, t, f'Parou: {motivo}'
        w.parou = w.parou or t
        func = w.func
        self._soltar(w, t, concluiu=False)
        self._feed(t, 'erro', f'parou no meio do turno: {motivo}', func=func, card=w.card)

    def _caidos(self, agora: float) -> list[Worker]:
        """Os subagentes caídos cujo trabalho ninguém retomou: nem ele, nem outro no mesmo card (o que estava vivo na
        hora da queda, como o worker que abriu o crítico, conta). Um por card, o último a cair. Sem card, vale 2 h."""
        out = []
        for w in self.workers.values():
            if not w.queda or w.estado != 'concluido':
                continue
            c = self.cards.get(w.card) if w.card else None
            if (c and self.encerrado(c)) or (not w.card and agora - w.queda['ts'] > 2 * 3600):
                continue
            if w.card and any(x is not w and x.card == w.card and x.tipo != 'pontual'
                              and (x.estado in ('trabalhando', 'aguardando') or (x.fim or 0) > w.queda['ts'])
                              for x in self.workers.values()):
                continue
            out.append(w)
        return out

    def _ferramenta(self, w: Worker, ev: dict, t: float, principal: bool):
        tool = ev.get('tool') or ''
        resumo = ev.get('resumo') or tool
        cards = self._citados(ev.get('cards'))
        novas = self._novas(ev.get('cards'), cards)      # citadas que ainda não são card: só contam em skill e brief
        if w.func is None or w.estado in ('ocioso', 'aguardando', 'concluido'):
            if w.tipo == 'subagente' and (w.func is None or w.estado == 'concluido'):
                self._retomar(w, t)
            w.estado = 'trabalhando'
            w.pergunta = None
            if w.func is None:
                self._alocar(w, w.setor, None, t)
        w.ultimo = t
        w.ferramentas += 1
        w.atividade = textos.atividade(tool, resumo, ev.get('cmd'))     # a rota, abaixo, segue com o resumo cru
        self._contar(w, t)
        self._fatos(w, ev, t)
        self._card_de_agora(w, t)
        if ev.get('para'):         # de um colega é aviso: só a mensagem da sessão põe alguém num card
            self.chamados[ev['para']] = (ev.get('retoma_em') if principal else None) or self.chamados.get(ev['para'])
        if tool == 'Skill':
            skill = ev.get('skill') or ''
            if cards and skill == 'tarefa':
                for c in cards:
                    self._card(c, t, admitir=True)
            if cards and not self._card_fixo(w) and not self._gerente_sem_card(w):   # a chave da descrição vence a da skill
                w.card = cards[0]
                self._na_sala_do_card(w, t)
            self._lembrar(w, novas)
            rota = self.org.rota_skill(skill)
            ra = self.revisao_ativa
            rv = self.org.func_ou('renata', rotina='revisar-time', quando=t)
            if curto(skill).lower() == 'pr-check' and ra and t - ra['ini'] < 2 * 3600 and rv:
                rota = (self.org.funcionarios[rv]['setor'], rv)    # revisão de PR de colega, pela rotina do setor
            if principal and w.tipo == 'sessao' and w.sid in self.gerente_sids:
                rota = self._rota_gerente()          # o Gerente é o coordenador da sala base; a skill empresa não o muda
            if rota and principal and curto(skill).lower() in self.org.skills_pontuais and w.func:
                self._pontual(rota[0], rota[1], f'skill {curto(skill)}', w.card, w.sid, t)
            else:
                if rota and principal:
                    self._alocar(w, rota[0], rota[1], t)
                self._feed(t, 'skill', f'skill {curto(skill)}', func=w.func, card=w.card)
        elif tool in ('Agent', 'Task'):
            card, decl = self._card_do_subagente(ev.get('desc'), cards, w.card)
            if card and principal:
                self._card(card, t, admitir=True)
            self.pendentes.append({'sid': w.sid, 'tuid': ev.get('tuid'), 'desc': ev.get('desc') or '',
                                   'subtipo': ev.get('subtipo') or 'general-purpose', 'card': card, 'ts': t,
                                   'quem': w.id, 'modelo': ev.get('modelo'), 'citadas': novas, 'declarado': decl,
                                   'cards': list(ev.get('cards') or [])})
            self.pendentes = self.pendentes[-60:]
        elif tool in ('AskUserQuestion', 'ExitPlanMode'):
            w.estado = 'aguardando'
            w.espera_tipo = 'dialogo'
            w.pergunta = resumo.replace('Pergunta: ', '')
            self._feed(t, 'aguardando', f'aguarda você: {w.pergunta}', func=w.func, card=w.card)
        else:
            forte = None
            alvos = self._citados(ev.get('cards'), arquivados=True) if ferramenta_rastreador(tool, ev.get('op')) else []
            if alvos:
                o_que = f'{tool} {ev.get("op")}'
                escrita = bool(re.search(r'transition|Worklog|Comment', o_que))     # escrita no card: reabre o arquivado
                for c in alvos:
                    self._card(c, t, admitir=escrita or 'getJiraIssue' in o_que, reabrir=escrita)
                forte = next((c for c in alvos if not self._arquivado(c)), None)   # a leitura do arquivado não prende
            m = self.org.rx_card_pasta.search(os.path.basename((ev.get('cwd') or '').rstrip('/')))
            if m and not forte:
                forte = f'{m.group(1).upper()}-{m.group(2)}'
            if forte and forte in self.cards and not self._card_fixo(w) and not self._gerente_sem_card(w):
                w.card = forte
                self._na_sala_do_card(w, t)
            if principal and not self._gerente_sem_card(w):     # leitura e conferência do Gerente ficam com ele
                rota = self.org.rota_ferramenta(tool, f'{resumo} {ev.get("cmd", "")} {ev.get("op") or ""}')
                canal = rota is not None and rota[1] in self.org.funcs_canal
                if rota and (rota[0] != w.setor or (canal and rota[1] != w.func)):
                    self._pontual(rota[0], rota[1], w.atividade, None if canal else (cards[0] if cards else w.card), w.sid, t)
        self._tocar(w.card, t, w)

    def _ev_PostToolUse(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        if w.estado == 'aguardando':
            w.estado, w.pergunta, w.ultimo, w.espera_tipo = 'trabalhando', None, t, None
            if self._hoje(t):
                self.decisoes_hoje += 1
            self._feed(t, 'ceo', f'Você decidiu ({textos.ferramenta(ev.get("tool"))}) → {self._nome(w.func)} segue', func=w.func, card=w.card)
        self._pos(w, ev, t)

    def _pos(self, w: Worker, ev: dict, t: float):
        tool = ev.get('tool') or ''
        if tool in ('Agent', 'Task') and ev.get('aid_lancado'):
            aid = ev['aid_lancado']
            self.inicios.add(aid)             # há tipo que não dispara SubagentStart (o `web-fetch`): o lançamento o prova
            for p in self.pendentes:
                if p['sid'] == w.sid and p.get('tuid') == ev.get('tuid'):
                    p['aid'] = aid
            sub = self.workers.get(f'a:{aid}')
            if sub is None and ev.get('async'):
                sub = self._subagente({'aid': aid, 'sid': w.sid, 'cwd': ev.get('cwd', ''),
                                       'atype': next((p['subtipo'] for p in self.pendentes if p.get('aid') == aid), None)}, t)
            if sub and ev.get('desc') and sub.descricao != ev['desc']:
                self._corrigir_subagente(sub, ev, w, t)
            if sub:
                sub.tuid, sub.par = ev.get('tuid') or sub.tuid, 'aid'
            self.pendentes = [p for p in self.pendentes if p.get('aid') != aid]   # a chamada já tem o seu subagente
            if not ev.get('async') and sub and sub.estado == 'trabalhando':
                sub.estado, sub.fim = 'concluido', t
                self._soltar(sub, t, concluiu=True)
        jira = ev.get('jira') or {}
        for i in jira.get('issues') or []:
            if i.get('card'):
                adm = i['card'] in self.cards
                self._status_card(i['card'], i.get('status'), t, admitir=adm, titulo=i.get('titulo'),
                                  prioridade=i.get('prioridade'), tipo=i.get('tipo'))
                self._horas_do_jira(i['card'], i.get('horas_min'), t)
        tr = jira.get('transicao')
        if tr and tr.get('card'):
            c0 = self.cards.get(tr['card'].upper())
            antes = (c0 or {}).get('etapa') if (c0 or {}).get('status') else None
            mudou = tr.get('status') and tr.get('status') != (c0 or {}).get('status')
            self._status_card(tr['card'], tr.get('status'), t, admitir=True, reabrir=True)
            nova = self.org.etapa_do_status(tr.get('status'))
            if mudou and self._avanco(antes, nova):
                fid = w.func or w.ultimo_func
                self._xp(fid, 'avancos', t)
                if nova in ('hml', 'cliente'):
                    self._xp(fid, 'entregas_hml', t)
                c1 = self.cards.get(tr['card'].upper())
                if c1 is not None and fid:
                    c1['xp_avanco'] = fid
        texto_pr = f'{tool} {ev.get("resumo") or ""} {ev.get("cmd") or ""}'
        if re.search(r'gh pr merge|merge_pull_request', texto_pr):
            self._xp(w.func or w.ultimo_func, 'prs_mergeados', t)
        elif re.search(r'gh pr create|create_pull_request', texto_pr):
            self._xp(w.func or w.ultimo_func, 'prs_abertos', t)
        wl = jira.get('worklog')
        if wl:
            m = minutos(wl.get('tempo'))
            k = (wl.get('card') or '').upper()
            # um worklog é contado pelo id, com o último valor (update/edit não soma de novo). Evento antigo,
            # sem id, vira um worklog próprio (card@ts), o que também deixa o replay do reinício idempotente.
            wid = str(wl.get('id') or f'{k}@{t:.3f}')
            dia_wl = str(wl.get('started') or '')[:10] or datetime.fromtimestamp(t).strftime('%Y-%m-%d')
            if self._hoje(t) and dia_wl == self.dia:
                self.worklogs_hoje.setdefault(wid, []).append((t, k, m, wl.get('acao')))
                self._recalcular_horas()
            c = self._card(k, t, admitir=bool(k), reabrir=bool(k))
            if c:
                # o worklog visto pelo hook só ajusta o tempo do Jira até o próximo sync (_horas_do_jira)
                evs = c.setdefault('worklogs', {}).setdefault(wid, [])
                if not any(abs(e[0] - t) < 1e-3 and e[1] == m for e in evs):     # replay do reinício: idempotente
                    evs.append([t, m, wl.get('acao')])
                    evs.sort(key=lambda e: e[0])
                self._horas_card(c)
                self.cards_sujos = True
            self._feed(t, 'horas', f'lançou {wl.get("tempo")} em {wl.get("card")}',
                       func=self.org.func_ou('ursula', rotina='horas', setor=self.org.papel('adm'), quando=t), card=wl.get('card'))
        if jira.get('criado'):
            self._card(jira['criado'], t, admitir=True, reabrir=True)
        if ev.get('gh'):
            self.pedir_prs = True
        if ev.get('pr_url'):
            self._feed(t, 'pr', f'PR {ev["pr_url"].split("github.com/")[-1]}', func=w.func, card=w.card)

    def _ev_PostToolUseFailure(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        self._falha(w, ev, t)

    def _falha(self, w: Worker, ev: dict, t: float):
        w.ultimo = t
        if ev.get('tool') in ('Agent', 'Task'):       # lançamento que falhou não deixa pendente para o próximo subagente
            self.pendentes = [p for p in self.pendentes if not (p['sid'] == w.sid and p.get('tuid') == ev.get('tuid'))]
        erro = ev.get('erro') or ''
        if 'terminated early due to an API error' in erro:      # caiu o subagente, não quem o chamou: nem erro nem recusa
            w.atividade = f'Caiu o subagente: {ev.get("desc") or "sem descrição"}'
            self._feed(t, 'erro', w.atividade, func=w.func, card=w.card)
            return
        self._xp(w.func, 'erros', t)
        if w.func in self.rt:
            self.rt[w.func].erro_em = t
        if re.search(r'denied|recus|rejected|interrupted|user doesn', erro, re.I):
            texto, w.recusado = f'{textos.ferramenta(ev.get("tool"))}: recusado pelo CEO', True
        else:
            texto = textos.erro(ev.get('tool'), erro)
        w.atividade = texto
        self._feed(t, 'erro', texto, func=w.func, card=w.card)

    def _ev_SubagentStart(self, ev, t):
        if ev.get('aid'):
            w = self._subagente(ev, t)
            self.inicios.add(ev['aid'])
            self._chamar(w, t)                    # antes da mesa: a trilha de dono já começa no card novo
            if w.estado == 'concluido':           # retomado por mensagem: o mesmo aid começa de novo
                self._retomar(w, t)
                w.atividade = 'Retomado'
                faz = w.o_que_faz(self.org)
                self._feed(t, 'inicio', f'retomou: {faz}', func=w.func, card=w.card, trabalho=faz, papel=w.papel(self.org))

    def _ev_SubagentStop(self, ev, t):
        aid = ev.get('aid')
        if not aid:
            return
        if aid not in self.inicios and f'a:{aid}' not in self.workers:
            return self._fim_sem_inicio(ev, t)
        w = self._subagente(ev, t)
        w.estado, w.fim, w.ultimo = 'concluido', t, t
        bruto = textos.relato(textos.portugues(ev.get('resultado')))      # o começo do último texto dele; em inglês, fica a descrição
        w.resultado = textos.comeco(bruto, 200, cortado=len(ev.get('resultado') or '') >= textos.LIMITE_SUBAGENTE)
        w.trabalhou = w.trabalhou or bool(ev.get('resultado'))
        func = w.func
        self._soltar(w, t, concluiu=True)
        faz, saiu = w.o_que_faz(self.org), textos.comeco(w.resultado, 140) if w.resultado else ''
        texto = f'{"concluiu" if aid in self.inicios else SEM_INICIO}: {faz}' + (f' — {saiu}' if saiu else '')
        self._feed(t, 'fim', texto, func=func, card=w.card, trabalho=faz, papel=w.papel(self.org), resultado=saiu)

    def _fim_sem_inicio(self, ev: dict, t: float):
        """o fim de um subagente que o painel nunca viu. Quase todos são execuções internas do Claude Code (a sugestão
        da próxima mensagem, a compactação, a pergunta lateral), que disparam SubagentStop sem início e sem transcrição:
        não são trabalho de ninguém e não deixam nada. Os outros são fins de verdade com o início perdido: ficam no
        histórico, no nome de quem a descrição diz, sem ocupar ninguém, sem contar como tarefa e sem XP."""
        if ev.get('sem_transcricao') or not (ev.get('atype') or ev.get('resultado')):
            return           # sem o campo (evento de antes dele): o interno é o que não tem tipo nem texto
        sid, aid = ev.get('sid', ''), ev['aid']
        mae = self.workers.get(f's:{sid}')
        meta = self._meta(sid, aid) or {}
        desc = str(meta.get('description') or '')[:120]
        card, decl = self._card_do_subagente(desc, [], None)
        atype = ev.get('atype') or 'general-purpose'
        quem = self._rota_subagente(atype, desc, meta.get('model'), mae, card, decl, t)[1] if desc else None
        w = self.workers[f'a:{aid}'] = Worker(
            id=f'a:{aid}', tipo='subagente', sid=sid, aid=aid, atype=atype, descricao=desc or curto(atype), card=card,
            declarado=decl, estado='concluido', atividade=SEM_INICIO, inicio=t, ultimo=t, fim=t, ultimo_func=quem,
            cwd=ev.get('cwd', ''), modelo_pedido=meta.get('model'), delegado_por=mae.id if mae else None)
        w.resultado = textos.comeco(textos.relato(textos.portugues(ev.get('resultado'))), 200)
        self._feed(t, 'fim', f'{SEM_INICIO}: {w.o_que_faz(self.org)}', func=quem, card=card, trabalho=w.o_que_faz(self.org))

    def _ev_Stop(self, ev, t):
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        w.ultimo = t
        w.parado_em = t
        w.parou = w.parou or t
        w.espera_tipo = 'pergunta' if ev.get('pergunta') else None
        texto = ev.get('texto') or ''                      # o fim do último texto dela
        cortado = len(texto) >= textos.LIMITE_STOP
        if ev.get('pergunta'):
            w.estado = 'aguardando'
            tudo = textos.limpo(texto)
            q = tudo[: tudo.rfind('?') + 1] or tudo
            frase = re.split(r'(?<=[.!:])\s', q)[-1]
            w.pergunta = textos.fim(frase, 200, cortado and frase == q) or 'aguarda sua decisão'
            if w.sid == self.gerente_sid:
                self.gerente_pergunta = {'texto': w.pergunta, 'ts': t, 'card': w.card}
            self._resolver_alertas_da_sessao(w.sid)            # a pergunta nova substitui a anterior da mesma sessão
            self._alerta(f'pergunta:{w.sid}:{t:.0f}', w, w.pergunta, 'pergunta', t)
            self._feed(t, 'aguardando', f'aguarda você: {w.pergunta}', func=w.func, card=w.card)
        else:
            w.estado = 'ocioso'
            texto = textos.portugues(texto)
            w.resultado = textos.fim(texto, 200, cortado)
            w.atividade = 'Entregou e aguarda a próxima instrução'
            func = w.func
            self._soltar(w, t, concluiu=True)
            trecho = textos.fim(texto if cortado else textos.relato(texto), 120, cortado)
            self._feed(t, 'fim', 'entregou' + (f': {trecho}' if trecho else ''), func=func, card=w.card, resultado=trecho)

    def _ev_Notification(self, ev, t):
        msg = ev.get('msg') or ''
        if not re.search(r'permission|permiss|approval|aprova', msg, re.I):
            return
        w = self._sessao(ev.get('sid', ''), t, ev.get('cwd', ''))
        w.estado, w.pergunta, w.ultimo = 'aguardando', textos.aviso(msg), t
        w.espera_tipo = 'permissao'
        self._alerta(f'permissao:{w.sid}:{t:.0f}', w, w.pergunta, 'permissao', t)
        self._feed(t, 'aguardando', f'aguarda você: {w.pergunta}', func=w.func, card=w.card)

    # ------------------------------------------------------------------ comandos da CLI
    def _cmd(self, ev, t):
        op = ev.get('op')
        if op == 'card':
            chave = ev['card'].upper()
            fora = not (self.cards.get(chave) or {}).get('quadro')
            lista_antes = self._ultima_lista(self.cards.get(chave))
            c = self._card(chave, t, admitir=True, reabrir=True)
            self._explicito(chave)
            # anotar algo novo é mexer no card: sai do aviso de parado. O mesmo texto de novo não: a ronda repete o
            # próximo passo de todo card ativo, e nenhum apareceria parado
            novo = [k for k in ('proximo', 'bloqueio', 'aguardando') if k in ev and (ev[k] or '') != (c.get(k) or '')]
            if novo or ev.get('nota'):
                c['toque'] = max(c.get('toque') or 0, t)
            for k in ('titulo', 'proximo', 'bloqueio', 'aguardando', 'prioridade', 'tipo', 'setor'):
                if k in ev:
                    c[k] = ev[k]
            if any(k in novo and jogos.diz_pausa(c.get(k)) for k in ('proximo', 'aguardando')):
                c['pausa_desde'] = t                   # a mudança de lista depois daqui a encerra (jogos.em_pausa)
            if ev.get('status'):
                antes, status = c.get('status'), unicodedata.normalize('NFC', str(ev['status'])).strip()
                self._status_card(chave, status, t, admitir=True, reabrir=True)
                if c.get('status') != antes or fora and c.get('quadro'):
                    c['lista_anotada'] = max(c.get('lista_anotada') or 0, t)     # leitura de antes não a desfaz
                if c.get('status') == status and c.get('quadro') and self.org.e_lista(status) and status.lower() != lista_antes.lower():
                    self._disse(c, status, t)
            if ev.get('dono') == 'ninguem':
                c['func'] = None            # o dono gravado de quem não trabalhou nele; quem trabalhar o ganha de novo
            if ev.get('etapa') is not None:
                self._etapa_manual(c, ev['etapa'], t)
            for campo, regra in (('bloqueio', 'listas_bloqueio'), ('aguardando', 'listas_pergunta')):
                if campo in ev and c.get(campo + '_rastreador') and not self.org.na_lista(c, regra):
                    c[campo + '_rastreador'] = ''      # anotado com o card fora da lista: não sai com ela na leitura
            self._declarou(chave, ev.get('sid'), t)
            self.cards_sujos = True
            if ev.get('nota'):
                self._feed(t, 'nota', f'{chave}: {ev["nota"]}',
                           func=ev.get('func') or self._quem_opera(chave, 'paula', quando=t)[0], card=chave)
        elif op == 'jira':
            vistos = set()
            # prefixo: a sincronização é de um board só (ex.: "FAR"); reconciliar não toca nos cards dos outros
            prefixo = str(ev.get('prefixo') or '').upper()
            # lido_ate: a última atividade do board que a leitura já trazia. O card cuja lista foi anotada, ou que foi
            # arquivado, depois dela fica como está; a leitura seguinte, mais nova, volta a valer para ele
            lido = ts_epoch(ev['lido_ate']) if ev.get('lido_ate') else None
            velha = lambda c: lido is not None and lido < ((c or {}).get('lista_anotada') or 0)
            for i in ev.get('issues') or []:
                if not i.get('card'):
                    continue
                if str(i.get('tipo', '')).lower() in ('epic', 'épico'):      # épico é guarda-chuva, nunca card do quadro
                    ce = self.cards.get(i['card'].upper())
                    if ce:
                        ce['quadro'], ce['tipo'] = False, i.get('tipo')
                        self.cards_sujos = True
                    continue
                vistos.add(i['card'].upper())
                fica = velha(self.cards.get(i['card'].upper()))
                self._status_card(i['card'], None if fica else i.get('status'), t, admitir=not fica, reabrir=True,
                                  titulo=i.get('titulo'), prioridade=i.get('prioridade'), tipo=i.get('tipo'))
                self._horas_do_jira(i['card'], i.get('horas_min'), t)
                if fica:
                    continue
                # espera lida do rastreador (a lista do card): entra e sai com ele. `<campo>_rastreador` é o texto que a
                # leitura deu: o campo com outro texto foi anotado à mão, e a leitura não o troca
                ci = self.cards.get(i['card'].upper())
                for campo in ('bloqueio', 'aguardando'):
                    if ci is None or campo not in i:
                        continue
                    posto = ci.get(campo + '_rastreador')
                    if i[campo]:
                        if not ci.get(campo) or ci[campo] == posto:
                            ci[campo] = str(i[campo])
                        ci[campo + '_rastreador'] = str(i[campo])
                    elif posto:
                        ci[campo], ci[campo + '_rastreador'] = '', ''
            if ev.get('reconciliar'):
                for k, c in self.cards.items():
                    if prefixo and not k.startswith(prefixo + '-'):
                        continue
                    if k in vistos or c.get('interno') or c.get('etapa') == 'entregue' or velha(c):
                        continue
                    if self.org.card_so_conhecido and (c.get('quadro') or not c.get('arquivado')):
                        c['arquivado'] = t             # no estúdio, como no `arquivar`: a citação não o traz
                    c['quadro'] = False
            quem, setor = self._quem_opera(prefixo, 'rita', 'entrada', t)
            self._feed(t, 'pontual', f'sincronizou {textos.plural(len(vistos), "card", "cards")} do rastreador', func=quem,
                       setor=setor)
            self._board_em_dia(prefixo, t)
            self.cards_sujos = True
        elif op == 'conferido':                   # board conferido sem mudança desde a última leitura: está em dia
            self._board_em_dia(str(ev.get('prefixo') or '').upper(), t)
        elif op == 'arquivar':
            c = self.cards.get(ev['card'].upper())
            if c:
                c['quadro'], c['lista_anotada'] = False, max(c.get('lista_anotada') or 0, t)
                self._disse(c, '', t)
                if self.org.card_so_conhecido:     # no estúdio, só uma fonte que declara o card o reabre
                    c['arquivado'] = t
                self.cards_sujos = True
        elif op == 'revisao_time':
            acao = ev.get('acao')
            if acao == 'fila':
                self.cr_time = {str(k).upper() for k in ev.get('cards') or []}
                self.cr_time_ts = t
                self._feed(t, 'pontual', f'leu a raia Code Review: {textos.plural(len(self.cr_time), "card de colega", "cards de colegas")}',
                           func=self._revisor_time(t), setor=self.org.papel('revisao-time'))
            elif acao == 'inicio':
                self.revisao_ativa = {'pr': ev.get('pr'), 'ref': ev.get('ref') or ev.get('pr'), 'card': ev.get('card'), 'ini': t,
                                      'tipo': ev.get('tipo') or 'nova'}
                verbo = 're-revisar (conferir as mudanças pedidas)' if ev.get('tipo') == 'rerevisao' else 'revisar'
                self._feed(t, 'skill', f'pegou {self.revisao_ativa["ref"]} para {verbo}', func=self._revisor_time(t), card=ev.get('card'))
            elif acao == 'fim':
                a = self.revisao_ativa or {}
                item = {'pr': ev.get('pr') or a.get('pr'), 'ref': ev.get('ref') or a.get('ref') or ev.get('pr'),
                        'card': ev.get('card') or a.get('card'), 'veredito': ev.get('veredito') or 'comentario', 'ts': t,
                        'ini': a.get('ini') or t, 'tipo': ev.get('tipo') or a.get('tipo') or 'nova'}
                if self._hoje(t):
                    self.revisoes_time_hoje.append(item)
                self.revisao_ativa = None
                texto = {'aprovado': 'aprovou', 'mudancas': 'pediu mudanças em', 'comentario': 'comentou'}.get(item['veredito'], item['veredito'])
                self._feed(t, 'fim', f'{texto} {item["ref"]}', func=self._revisor_time(t), card=item.get('card'))
            self.cards_sujos = True
        elif op == 'turno':
            tipo = ev.get('tipo') or 'ronda'
            self.operacao.update({'ultimo': t, 'tipo': tipo, 'resumo': ev.get('resumo') or ''})
            if tipo in ('abertura', 'fechamento'):
                self.operacao[tipo] = t
            base = self.org.setor_base
            quem = (self.org.func_ou('sofia', setor=base) if tipo in ('abertura', 'fechamento')
                    else self.org.func_ou('otavio', rotina='ronda', setor=self.org.papel('pmo'), quando=t))
            texto = {'abertura': 'abriu o expediente', 'ronda': 'fez a ronda das raias', 'fechamento': 'fechou o expediente'}.get(tipo, tipo)
            self._feed(t, 'turno', texto + (f': {ev["resumo"]}' if ev.get('resumo') else ''), func=quem)
        elif op == 'ronda':
            self.ronda_vista = set(ev.get('ativos') or [])
            # o setor sai do card também na releitura: a ronda gravada antes do EST-nn dizia Produção num card do estúdio
            itens = [dict(i, setor=self.org.setor_do_card(i.get('setor'), i.get('card'))) for i in ev.get('itens') or []]
            casa = self.org.setor_da_casa()
            # sem novidade, as da ronda anterior ficam só enquanto continuam ativas: um aviso que já se resolveu
            # (ex.: "boards sem sincronizar") não pode seguir no estado, que as rotinas leem como o de agora
            velhos = [i for i in self.ronda.get('itens', []) if i.get('chave') in self.ronda_vista]
            self.ronda = {'ts': t, 'ativos': len(self.ronda_vista),
                          'itens': itens or velhos,
                          'itens_ts': t if itens else (self.ronda.get('itens_ts', 0.0) if velhos else 0.0)}
            for i in itens:
                quem = (self.org.func_ou(None, rotina='operacao-estudio', setor=casa, quando=t) if casa and i['setor'] == casa
                        else self.org.func_ou('otavio', rotina='ronda', setor=self.org.papel('pmo'), quando=t))
                self._feed(t, 'ronda', f'ronda: {i.get("texto")} → {i.get("acao")}', func=quem, setor=i['setor'],
                           card=i.get('card'))
        elif op == 'nota':
            self._feed(t, 'nota', ev.get('texto', ''), func=ev.get('func'), card=ev.get('card'))
        elif op == 'gerente':
            self.gerente_sid = ev.get('sid') or None
            if self.gerente_sid:
                self.gerente_sids.add(self.gerente_sid)
                g = self.workers.get(f's:{self.gerente_sid}')
                if self._gerente_sem_card(g):
                    g.card = None
        elif op == 'alerta_resolvido':
            chaves = list(self.alertas) if ev.get('todos') else list(ev.get('chaves') or [])
            for ch in chaves:
                self.alertas_resolvidos.add(ch)
                self.alertas.pop(ch, None)
        elif op == 'resposta_fila' and ev.get('pergunta') and ev.get('card'):
            # resposta a um card de "Perguntas para você": vai na mesma fila, mas não responde à pergunta que
            # o Gerente fez no terminal, que continua de pé
            w = self.workers.get(f's:{ev.get("sid", "")}')
            ainda = ' ainda' if self.gerente_no_primeiro_turno() else ''
            # o painel não prova quem digitou: nenhuma linha do que vem dele diz "você"
            self._feed(t, 'ceo', f'A resposta à pergunta {ev["card"]} está guardada no painel: ninguém recebeu{ainda}' if ev.get('ninguem')
                       else f'recebe a resposta à pergunta {ev["card"]} (pelo painel, ao fim do turno)',
                       func=(w.func or w.ultimo_func) if w and not ev.get('ninguem') else None, card=ev['card'])
        elif op == 'resposta_fila' and ev.get('ninguem'):
            # ninguém leva a resposta ao Gerente: a pergunta dele continua de pé
            self._feed(t, 'ceo', ('A resposta ao Gerente está guardada' if ev.get('pergunta_ts') else 'O recado ao Gerente está guardado') +
                       ' no painel: ninguém recebeu' + (' ainda' if self.gerente_no_primeiro_turno() else ''))
        elif op == 'resposta_fila':
            # o CEO respondeu ao Gerente ocupado: o texto fica na memória do servidor até o próximo ouvinte
            p = self.gerente_pergunta
            respondida = p is None or ev.get('pergunta_ts', p['ts']) == p['ts']      # senão ele já fez outra pergunta
            if respondida:
                self._pergunta_respondida(ev.get('sid', ''))
            w = self.workers.get(f's:{ev.get("sid", "")}')
            if w:
                if w.estado == 'aguardando' and respondida:
                    w.estado, w.pergunta, w.espera_tipo = 'trabalhando', None, None
                fid = w.func or w.ultimo_func
                o_que = 'a resposta à pergunta dele' if ev.get('pergunta_ts') else 'o recado'
                self._feed(t, 'ceo', f'{"" if fid else "Gerente "}recebe {o_que} (pelo painel, ao fim do turno)', func=fid, card=w.card)
        elif op == 'despacho':
            did, card = ev.get('id') or f'{t:.3f}', (ev.get('card') or '').upper()
            if card and not any(d['id'] == did for d in self.despachos):
                self.despachos.append({'id': did, 'card': card, 'flow': bool(ev.get('flow')), 'ts': t})
                self._card(card, t, admitir=True, reabrir=True)
                self._explicito(card)
                g = self.workers.get(f's:{self.gerente_sid}')
                fid = (g.func or g.ultimo_func) if g else None
                self._feed(t, 'ceo', f'O despacho de {card} está guardado no painel: ninguém recebeu' if ev.get('ninguem')
                           else f'{"" if fid else "Gerente "}recebe o despacho de {card} (pelo painel)', func=None if ev.get('ninguem') else fid, card=card)
        elif op == 'resposta':
            # o que chegou ao Gerente só tira da espera a pergunta que respondeu: a de um card não apaga a do terminal
            if not ev.get('entrega') or (self.gerente_pergunta or {}).get('ts', 0) in (ev.get('perguntas_ts') or []):
                self._pergunta_respondida(ev.get('sid', ''))
            if ev.get('despachos'):
                self.despachos = [d for d in self.despachos if d['id'] not in ev['despachos']]
            w = self.workers.get(f's:{ev.get("sid", "")}')
            if w:
                quem = self._nome(w.func or w.ultimo_func) or 'sessão'
                tipo = 'uma resposta' if w.estado == 'aguardando' else 'uma instrução'
                # na entrega ao Gerente, quantos dos textos não respondiam a pergunta nenhuma
                recados = ev.get('recados') or 0
                veio = 'a resposta' if not recados else 'o recado' if recados == ev.get('respostas') else 'a resposta e o recado'
                if ev.get('card'):
                    tipo = f'o despacho de {ev["card"]}'
                    if self._card(ev['card'], t, admitir=True, reabrir=True) is not None:
                        self._explicito(ev['card'].upper())
                        if not self._gerente_sem_card(w):
                            w.card = ev['card'].upper()
                            self._na_sala_do_card(w, t)
                if ev.get('despachos'):
                    self._feed(t, 'ceo', f'Gerente ({quem}) recebeu o despacho de {ev.get("card") or "card"} e abre o worker',
                               func=w.func or w.ultimo_func, card=w.card)
                elif ev.get('entrega'):
                    self._feed(t, 'ceo', f'{"" if w.func or w.ultimo_func else "Gerente "}recebeu {veio} do painel', func=w.func or w.ultimo_func, card=w.card)
                else:
                    self._feed(t, 'ceo', f'{"" if w.func or w.ultimo_func else "Uma sessão "}recebeu {tipo} pelo dashboard', func=w.func or w.ultimo_func, card=w.card)
                w.estado, w.pergunta, w.espera_tipo = 'trabalhando', None, None
                w.parado_em, w.ouvindo_ate, w.ultimo = None, 0.0, t
                w.atividade = 'Lendo o que chegou pelo painel'
                setor = self._setor_func(w.ultimo_func)
                if w.func is None and setor:
                    self._alocar(w, setor, w.ultimo_func, t)

    # ------------------------------------------------------------------ tempo
    def tick(self, agora: float | None = None) -> bool:
        """Decaimento por tempo. Devolve True se algo mudou."""
        agora = agora or time.time()
        self.agora = agora
        mudou = False
        if datetime.fromtimestamp(agora).strftime('%Y-%m-%d') != self.dia:
            self._zerar_dia(agora)
            mudou = True
        for w in list(self.workers.values()):
            if w.estado == 'concluido':                 # quase todos, no fim do dia: só falta saber se já sai da memória
                if w.func is None and agora - w.ultimo > (24 if w.queda else 6) * 3600:
                    self._esquecer(w)
                continue
            if w.tipo == 'pontual' and w.estado == 'trabalhando' and agora - w.inicio > PONTUAL_DURACAO:
                w.estado, w.fim = 'concluido', agora
                self._soltar(w, agora, concluiu=True)
                mudou = True
            elif w.estado == 'trabalhando':
                limite = OCIOSO_SUBAGENTE if w.tipo == 'subagente' else OCIOSO_SESSAO
                if agora - w.ultimo > limite:
                    w.estado = 'ocioso' if w.tipo == 'sessao' else 'concluido'
                    w.atividade = 'Sem atividade' if w.tipo == 'sessao' else w.atividade
                    self._soltar(w, agora, concluiu=False)
                    mudou = True
            elif w.estado == 'aguardando' and agora - w.ultimo > AGUARDANDO_MAX:
                w.estado = 'ocioso'
                self._soltar(w, agora, concluiu=False)
                mudou = True
            if w.estado in ('concluido', 'ocioso') and w.func is None and agora - w.ultimo > (24 if w.queda else 6) * 3600:
                self._esquecer(w)
        self._acompanhar_esperas(agora)
        velhos = [ch for ch, a in self.alertas.items() if agora - a['ts'] > 24 * 3600]
        for ch in velhos:
            del self.alertas[ch]
        mudou = mudou or bool(velhos)
        if self.gerente_pergunta and agora - self.gerente_pergunta['ts'] > AGUARDANDO_MAX:
            self.gerente_pergunta = None
            mudou = True
        if any(agora - d['ts'] > DESPACHO_VALIDADE for d in self.despachos):
            self.despachos = [d for d in self.despachos if agora - d['ts'] <= DESPACHO_VALIDADE]
            mudou = True
        for w in self.workers_sessao.values():
            if w.ouvindo_ate and w.ouvindo_ate < agora:
                w.ouvindo_ate = 0.0
                mudou = True
        if (escuta := (self.gerente_escuta(), self.gerente_no_primeiro_turno())) != self._escutava:
            self._escutava = escuta
            mudou = True
        for fid in list(self.freelas):
            r = self.rt.get(fid)
            if r and r.worker is None and r.pausa_ate < agora:
                del self.freelas[fid]
                del self.rt[fid]
                for c in self.cards.values():        # o número do freela volta a valer para outro: o card fica sem dono
                    if c.get('func') == fid:
                        c['func'] = None
                        self.cards_sujos = True
                mudou = True
        for fid, r in self.rt.items():
            if r.worker and not self._vivo(r.worker):    # ninguém fica "trabalhando" num worker que terminou
                r.worker = None
                mudou = True
            if r.extras and (r.worker is None or not all(self._vivo(x) for x in r.extras)):
                self._promover(r)
                mudou = True
            if r.pausa_ate and r.pausa_ate < agora and r.worker is None:
                r.pausa_ate = 0
                mudou = True
        self.pendentes = [p for p in self.pendentes if agora - p['ts'] < 3600]
        if agora - self._lancado_velho >= 6 * 3600:
            self.lancados = {k: p for k, p in self.lancados.items() if agora - p.get('ts', agora) < 6 * 3600}
            self._lancado_velho = min((p['ts'] for p in self.lancados.values() if 'ts' in p), default=float('inf'))
        if mudou:
            self.seq += 1
        return mudou

    def _esquecer(self, w: Worker):
        del self.workers[w.id]
        self.workers_sessao.pop(w.id, None)

    # ------------------------------------------------------------------ esperas por você
    def _acompanhar_esperas(self, t: float):
        for w in self.workers_sessao.values():
            if w.estado == 'aguardando':
                if w.espera_ini is None:
                    w.espera_ini, w.espera_card, w.espera_func = t, w.card, w.func
            elif w.espera_ini is not None:
                self._fechar_espera(w, t)

    def _fechar_espera(self, w: Worker, t: float):
        ini, card, func = w.espera_ini, w.espera_card or w.card, w.espera_func or w.ultimo_func
        w.espera_ini = w.espera_card = w.espera_func = None
        if ini is None or t - ini < 5:
            return
        rec = {'ini': round(ini, 1), 'fim': round(t, 1), 'card': card, 'func': func}
        if (self._hoje(ini) or self._hoje(t)) and not any(abs(e['ini'] - rec['ini']) < 1 for e in self.esperas_hoje):
            self.esperas_hoje.append(rec)
        c = self.cards.get(card or '')
        if c is not None:
            lst = c.setdefault('esperas', [])
            if not any(abs(e['ini'] - rec['ini']) < 1 for e in lst):
                lst.append({'ini': rec['ini'], 'fim': rec['fim']})
                lst.sort(key=lambda e: e['ini'])
                del lst[:-30]
                self.cards_sujos = True

    # ------------------------------------------------------------------ histórico e linha do tempo
    @staticmethod
    def _hist_norm(c: dict):
        """Ordena, tira repetidos e refaz a cadeia de/para (o 'de' vem do 'para' anterior)."""
        h, vistos, limpo = sorted(c.get('historico') or [], key=lambda x: x.get('ts', 0)), set(), []
        for x in h:
            k = (round(x.get('ts', 0)), x.get('para'), x.get('etapa'))
            if k in vistos:
                continue
            vistos.add(k)
            if limpo and x.get('para') and x.get('para') == limpo[-1].get('para') and not x.get('etapa'):
                continue                                # mesmo status de novo: não é transição
            limpo.append(dict(x))
        for i in range(1, len(limpo)):
            if limpo[i].get('para') and limpo[i - 1].get('para'):
                limpo[i]['de'] = limpo[i - 1]['para']
        if len(limpo) > 1 and limpo[0].get('de') and limpo[0]['de'] == c.get('status') and \
                any(x.get('para') == c.get('status') for x in limpo[1:]):
            limpo[0]['de'] = None                       # 'de' herdado do status final por replay antigo
        c['historico'] = limpo[-40:]

    @staticmethod
    def _ult_troca_status(c: dict) -> float:
        """Quando o status do Jira mudou pela última vez (o `status_ts` é a última vez em que foi visto)."""
        return max((h.get('ts', 0) for h in c.get('historico') or [] if h.get('para')), default=0)

    def _etapa_manual(self, c: dict, bruto, t: float):
        """`card --etapa`: id válido vira a coluna do card; "" volta à etapa calculada pelo status; texto livre
        é ignorado (a CLI já recusa, mas evento antigo ou de outra origem não tira o card do quadro). Etapa à mão
        anterior à última troca de status (replay do reinício) só entra no histórico: o status mais novo manda."""
        if not str(bruto).strip():
            nova = self.org.etapa_do_status(c.get('status'))
            if nova != c.get('etapa'):
                c['etapa'], c['etapa_desde'] = nova, t
            return
        eid = self.org.etapa_id(str(bruto))
        if eid is None:
            return
        if t >= self._ult_troca_status(c):
            if eid != c.get('etapa'):
                c['etapa_desde'] = t
            c['etapa'] = eid
        self._hist_add(c, {'ts': t, 'de': None, 'para': None, 'etapa': eid})

    def _etapa_norm(self, c: dict):
        """Carga: tira do histórico a etapa em texto livre e acerta a coluna. Etapa fora dos ids, ou calculada
        de um status que o organograma passou a mapear diferente, volta à etapa do status; a posta à mão (id válido,
        depois da última troca de status) fica."""
        hist = c.get('historico') or []
        limpo = [h for h in hist if not h.get('etapa') or self.org.etapa_valida(h['etapa'])
                 or h.get('para')]
        if len(limpo) != len(hist):
            c['historico'] = limpo
        etapa, calc = c.get('etapa'), self.org.etapa_do_status(c.get('status'))
        if etapa == calc:
            return
        if self.org.etapa_valida(etapa):
            ult = self._ult_troca_status(c)
            if any(h.get('etapa') == etapa and h.get('ts', 0) >= ult for h in limpo):
                return
        c['etapa'] = calc
        c['etapa_desde'] = self._ult_troca_status(c) or c.get('etapa_desde') or c.get('toque') or 0

    def _ultima_lista(self, c: dict | None) -> str:
        """A última lista de verdade do card: o texto livre anotado depois não o tirou dela. '' para o que está fora do quadro."""
        if not c or not c.get('quadro'):
            return ''
        return c['status'] if self.org.e_lista(c.get('status')) else next(
            (h['de'] for h in reversed(c.get('historico') or []) if self.org.e_lista(h.get('de'))), '')

    def _disse(self, c: dict, lista: str, t: float):
        """Alguém pôs o card noutra lista, ou o arquivou (''): `lista_dita` guarda o par (a lista, a hora), que nenhuma leitura
        do board troca. É por ele que a pergunta entra e sai da tela na hora (jogos.py)."""
        if t >= (c.get('lista_dita') or ['', 0])[1]:
            c['lista_dita'] = [lista, t]

    def _dita_norm(self, c: dict) -> bool:
        """O cards.json de antes da `lista_dita`: a lista anotada em `lista_anotada` está no histórico. Hora que não é número
        (arquivo editado à mão) sai. Devolve se mudou o card."""
        numero = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        antes = (c.get('lista_anotada'), c.get('lista_dita'))
        if not numero(c.get('lista_anotada')):
            c.pop('lista_anotada', None)
        dita = c.pop('lista_dita', None)
        if isinstance(dita, list) and len(dita) == 2 and isinstance(dita[0], str) and numero(dita[1]):
            c['lista_dita'] = dita
        elif em := c.get('lista_anotada'):
            lista = next((h['para'] for h in reversed(c.get('historico') or []) if h.get('ts') == em and h.get('para')), c.get('status'))
            if not c.get('quadro') or self.org.e_lista(lista):
                c['lista_dita'] = [lista if c.get('quadro') else '', em]
        return antes != (c.get('lista_anotada'), c.get('lista_dita'))

    def _hist_add(self, c: dict, item: dict):
        c.setdefault('historico', []).append(item)
        self._hist_norm(c)

    def _esperas_abertas(self) -> dict[str, float]:
        """card -> desde quando a espera mais antiga dele está aberta. Uma passada pelos workers serve o quadro inteiro."""
        abertas: dict[str, float] = {}
        for w in self.workers.values():
            card = w.espera_card or w.card
            if w.espera_ini and card:
                abertas[card] = min(w.espera_ini, abertas.get(card, w.espera_ini))
        return abertas

    def linha_do_tempo(self, c: dict, agora: float | None = None, abertas: dict[str, float] | None = None) -> dict:
        agora = agora or self.agora
        abertas = self._esperas_abertas() if abertas is None else abertas
        hist = sorted(c.get('historico') or [], key=lambda x: x.get('ts', 0))
        etapa_de = lambda h, k: h.get('etapa') if k == 'para' and h.get('etapa') else (
            self.org.etapa_do_status(h[k]) if h.get(k) else None)
        if hist and not hist[0].get('de'):              # antes do 1º registro a etapa é desconhecida
            inicio, primeira = hist[0]['ts'], etapa_de(hist[0], 'para') or c.get('etapa')
        else:
            inicio = min([c.get('primeiro') or agora] + [h['ts'] for h in hist[:1]])
            primeira = (etapa_de(hist[0], 'de') if hist else None) or c.get('etapa') or 'entrada'
        segs = [{'etapa': primeira, 'ini': inicio}]
        for h in hist:
            e = etapa_de(h, 'para')
            if not e or e == segs[-1]['etapa']:
                continue
            if h['ts'] <= segs[-1]['ini']:
                segs[-1]['etapa'] = e
                continue
            segs.append({'etapa': e, 'ini': h['ts']})
        if c.get('etapa') and segs[-1]['etapa'] != c['etapa']:
            segs.append({'etapa': c['etapa'], 'ini': max(segs[-1]['ini'], c.get('etapa_desde') or agora)})
        for i, sg in enumerate(segs):
            sg['fim'] = segs[i + 1]['ini'] if i + 1 < len(segs) else None
            sg['dur'] = round(((sg['fim'] or agora) - sg['ini']), 1)
        segs = [sg for sg in segs if sg['dur'] > 0 or sg['fim'] is None]
        esperas = [e for e in (c.get('esperas') or []) if e['fim'] >= inicio]
        return {'inicio': inicio, 'agora': agora, 'segmentos': segs, 'esperas': esperas,
                'espera_aberta': abertas.get(c['card']),
                'espera_total': round(sum(e['fim'] - e['ini'] for e in esperas), 1)}

    # ------------------------------------------------------------------ gargalos e ronda
    def _card_de_pr(self, p: dict) -> str | None:
        m = (self.org.rx_card.search(f'{p.get("titulo", "")} {p.get("branch", "")}')
             or self.org.rx_card_pasta.search(p.get('branch', '')))
        return f'{m.group(1).upper()}-{m.group(2)}' if m else None

    def encerrado(self, c: dict) -> bool:
        """Card sem trabalho nosso pela frente, critério único do painel, dos gargalos e do relatório:
        status do Jira na etapa Entregue (Concluído, Done, HML Aprovado…) ou a etapa já em Entregue; e, na tarefa
        interna, o `proximo` de fechamento (FIM_INTERNO)."""
        if c.get('etapa') == 'entregue' or (c.get('status') and self.org.etapa_do_status(c['status']) == 'entregue'):
            return True
        return bool(c.get('interno')) and bool(FIM_INTERNO.search(c.get('proximo') or ''))

    def _interno_fora(self, chave: str | None) -> bool:
        """Tarefa interna arquivada ou encerrada: nunca vira gargalo, de nenhum tipo."""
        c = self.cards.get((chave or '').upper())
        return bool(c and c.get('interno') and (not c.get('quadro') or self.encerrado(c)))

    def gargalos(self, agora: float | None = None) -> list[dict]:
        agora = agora or self.agora
        cfg = self.org.ronda
        out = []
        for p in self.prs:
            ref = f'{p.get("repo")}#{p.get("numero")}'
            card = self._card_de_pr(p)
            if self._interno_fora(card):
                continue
            if p.get('ci') in ('FAILURE', 'ERROR'):
                out.append({'chave': f'ci:{p.get("url")}', 'tipo': 'ci', 'nivel': 'critico', 'setor': self.org.papel('devops'),
                            'card': card, 'url': p.get('url'), 'texto': f'CI vermelho em {ref}',
                            'acao': 'verificar-ci: ler o log e corrigir'})
            if p.get('review') == 'CHANGES_REQUESTED':
                out.append({'chave': f'mudancas:{p.get("url")}', 'tipo': 'mudancas', 'nivel': 'atencao', 'setor': self.org.papel('revisao'),
                            'card': card, 'url': p.get('url'), 'texto': f'Mudanças pedidas em {ref}',
                            'acao': 'responder a revisão e voltar o card a Code Review'})
            if reaprovar(p):
                out.append({'chave': f'reaprovar:{p.get("url")}', 'tipo': 'reaprovar', 'nivel': 'atencao', 'setor': self.org.papel('revisao'),
                            'card': card, 'url': p.get('url'), 'texto': f'{ref} precisa de nova aprovação (o push descartou a anterior)',
                            'acao': f'uma linha no {self.org.git["canal_revisao"]} pedindo nova aprovação, com o link'})
        for c in self.cards.values():
            if not c.get('quadro') or self.encerrado(c):      # concluído no Jira ou INT encerrada: nada a destravar
                continue
            if self.org.em_pausa(c):              # o dono mandou esperar, em qualquer lista
                continue
            if self.org.espera_anotada(c):        # espera de propósito: quem a confere é a rotina de impedimentos
                continue
            if c.get('bloqueio'):
                out.append({'chave': f'bloqueio:{c["card"]}:{c["bloqueio"][:40]}', 'tipo': 'bloqueio', 'nivel': 'critico',
                            'setor': self.org.papel('pmo'), 'card': c['card'], 'texto': f'{c["card"]} bloqueado: {c["bloqueio"]}',
                            'acao': 'destravar ou registrar quem resolve'})
            if c.get('etapa') in ('hml', 'cliente', 'entregue'):
                continue
            ultimo = max(c.get('toque') or 0, c.get('etapa_desde') or 0, c.get('primeiro') or 0)
            dias = dias_uteis(ultimo, agora)
            if ultimo and dias >= cfg['parado_dias_uteis']:
                setor = self.org.papel({'revisao': 'revisao', 'teste': 'qa'}.get(c.get('etapa'), 'pmo'))
                espera = f' (aguarda: {c["aguardando"]})' if c.get('aguardando') else ''
                out.append({'chave': f'parado:{c["card"]}:{int(ultimo)}', 'tipo': 'parado', 'nivel': 'atencao',
                            'setor': setor, 'card': c['card'], 'desde': ultimo,
                            'texto': f'{c["card"]} parado há {textos.plural(dias, "dia útil", "dias úteis")}{espera}',
                            'acao': 'retomar pela tarefa ou atualizar o próximo passo'})
        for w in self._caidos(agora):
            quem = self._nome(w.ultimo_func) if w.ultimo_func else 'subagente'
            out.append({'chave': f'caiu:{w.aid}:{int(w.queda["ts"])}', 'tipo': 'caiu', 'nivel': 'critico',
                        'setor': self._setor_func(w.ultimo_func) or w.setor, 'func': w.ultimo_func, 'card': w.card,
                        'desde': w.queda['ts'],
                        'texto': f'{quem} caiu às {datetime.fromtimestamp(w.queda["ts"]):%H:%M} ({w.queda["motivo"]}): '
                                 f'{w.o_que_faz(self.org)}',
                        'acao': 'retomar pelo ponto de retomada do card' if w.card else 'abrir a rotina de novo'})
        exp = estado_expediente(self.org.expediente, agora, self.operacao)
        if exp['aberto'] and agora - exp['abriu'] > 20 * 60:
            ref = max(self.operacao['ultimo'], self.operacao['sinal'], exp['abriu'])
            if agora - ref > self.org.expediente['alerta_sem_ronda_min'] * 60:
                # no modo "sessao" a abertura é o próprio turno: a contagem parte dela
                com_sinal = ref > exp['abriu'] or exp.get('modo') == 'sessao'
                desde = int((agora - ref) // 60) if com_sinal else None
                out.append({'chave': f'operacao:{datetime.fromtimestamp(agora).strftime("%Y-%m-%d")}', 'tipo': 'operacao',
                            'nivel': 'critico', 'setor': self.org.setor_base, 'desde': ref,
                            'texto': 'Operação parada: ' + (f'nenhum sinal de vida há {desde} min' if desde is not None else 'o expediente não foi aberto hoje'),
                            'acao': f'inicie a sessão do expediente: claude "{self.org.comando_operar}"'})
        for w in self.workers.values():
            if w.tipo == 'sessao' and w.estado == 'aguardando' and w.espera_ini and                     agora - w.espera_ini >= cfg['espera_alerta_min'] * 60:
                fid = w.func or w.ultimo_func
                out.append({'chave': f'espera:{w.sid}:{int(w.espera_ini)}', 'tipo': 'espera', 'nivel': 'atencao',
                            'setor': self._setor_func(fid) or self.org.setor_base, 'func': fid, 'card': w.card,
                            'desde': w.espera_ini,
                            'texto': f'{self._nome(fid) or "Sessão"} espera você há {int((agora - w.espera_ini) // 60)} min',
                            'acao': 'responder (dashboard ou terminal)'})
        return [dict(g, setor=self.org.setor_do_card(g['setor'], g.get('card'))) for g in out
                if not self._interno_fora(g.get('card'))]

    def _board_em_dia(self, board: str, t: float):
        """O board foi lido, ou conferido sem mudança, em `t`. Só ele: os outros ficam com a hora deles."""
        self.ultima_sync_jira = max(self.ultima_sync_jira, t)
        if board:
            self.sync_boards[board] = max(self.sync_boards.get(board, 0.0), t)

    def _board_andando(self, chave: str) -> bool:
        """Alguém trabalha agora num card do board, ou há card dele entre começar e chegar à main, fora das listas de espera."""
        meu = lambda card: str(card or '').upper().split('-')[0] == chave
        if any(meu(w.card) and w.estado in ('trabalhando', 'aguardando') for w in self.workers.values()):
            return True
        return any(meu(c['card']) and c.get('etapa') in ('execucao', 'revisao', 'teste', 'hml')
                   and not any(self.org.na_lista(c, regra) for regra in ('listas_bloqueio', 'listas_pergunta', 'listas_ignoradas'))
                   for c in self.cards.values())

    def _boards_atrasados(self, agora: float) -> list[dict]:
        """Um aviso por board do Trello sem leitura nem conferência há mais de `sync_jira_horas`, com a chave dele. Com uma
        hora só para todos, a leitura do board do estúdio calava o alarme de um jogo esquecido. O do estúdio se lê
        sempre; o de um jogo, só com ele andando: parado, as rondas dele estão desligadas e ninguém devia ler."""
        out = []
        do_estudio = {str(k).upper() for k in self.org.rastreador.get('chaves_do_estudio') or []}
        for k in self.org.chaves:
            if do_estudio and k not in do_estudio and not self._board_andando(k):
                continue
            visto = self.sync_boards.get(k, 0.0)
            if agora - visto <= self.org.ronda['sync_jira_horas'] * 3600:
                continue
            out.append({'chave': f'sync-jira:{k}', 'tipo': 'sync', 'nivel': 'atencao',
                        'setor': self.org.setor_do_card(self.org.papel('pmo'), k),
                        'texto': f'Board {k} sem leitura nem conferência ' + (
                            f'há {int((agora - visto) // 3600)}h' if visto else 'ontem nem hoje'),
                        'acao': f'{self.org.comando_operar} (a ronda sincroniza os boards)'})
        return out

    def revisao_time(self) -> dict:
        """Fila do setor Revisão do Time: PRs de colegas sem nenhuma revisão; candidato = card na raia Code Review."""
        revisados = {r.get('pr') for r in self.revisoes_time_hoje}
        fila = []
        for p in self.fila_time:
            cr = bool(p.get('card')) and p['card'] in self.cr_time
            fila.append(dict(p, code_review=cr, revisado_hoje=p.get('url') in revisados,
                             candidato=cr and p.get('ci') not in ('FAILURE', 'ERROR') and p.get('url') not in revisados))
        fila.sort(key=lambda x: (not x['candidato'], x.get('criado') or ''))
        return {'fila': fila, 'cr_cards': sorted(self.cr_time), 'cr_ts': self.cr_time_ts,
                'ativa': self.revisao_ativa, 'hoje': self.revisoes_time_hoje}

    def cards_prontos(self) -> list[dict]:
        """Cards em Code Review com TODOS os PRs abertos aprovados e CI ok: o flow pode seguir."""
        out = []
        for c in self.cards.values():
            if not c.get('quadro') or c.get('etapa') != 'revisao':
                continue
            prs = self._prs_do_card(c['card'])
            if not prs or not all(mergeavel(p) for p in prs):
                continue
            ci_ruim = [p for p in prs if p.get('ci') in ('FAILURE', 'ERROR', 'PENDING')]
            refs = ', '.join(f'{p.get("repo")}#{p.get("numero")}' for p in prs)
            out.append({'chave': f'pronto:{c["card"]}:{",".join(sorted(str(p.get("url")) for p in prs))}',
                        'tipo': 'pronto', 'nivel': 'atencao' if ci_ruim else 'bom', 'setor': self.org.papel('revisao'),
                        'func': self.org.func_ou('julio', setor=self.org.papel('revisao')),
                        'card': c['card'], 'prs': [p.get('url') for p in prs], 'ci_ok': not ci_ruim,
                        'texto': f'{c["card"]}: {"todos os " + str(len(prs)) + " PRs" if len(prs) > 1 else "o PR"} aprovado{"s" if len(prs) > 1 else ""} ({refs})'
                                 + (' — CI ainda não está verde' if ci_ruim else ''),
                        'acao': 'seguir o flow sem perguntar: merge → horas → Teste → validar em DEV (sem validação em DEV em andamento)'})
        return out

    def novidades_ronda(self, agora: float) -> tuple[list[dict], list[str]]:
        """Itens que a ronda anuncia (só o que é novo desde a última) e as chaves ativas agora."""
        itens = {g['chave']: g for g in self.gargalos(agora)}
        prontos = self.cards_prontos()
        for i in prontos:
            itens[i['chave']] = i
        cobertos = {u for i in prontos for u in i['prs']}
        for p in self.prs:
            if mergeavel(p) and p.get('url') not in cobertos:
                ref = f'{p.get("repo")}#{p.get("numero")}'
                itens[f'aprovado:{p.get("url")}'] = {
                    'chave': f'aprovado:{p.get("url")}', 'tipo': 'aprovado', 'nivel': 'bom', 'setor': self.org.papel('revisao'),
                    'card': self._card_de_pr(p), 'url': p.get('url'), 'texto': f'PR {ref} com aprovação e merge liberado',
                    'acao': 'merge sem perguntar; o card vai a Teste quando todos os PRs estiverem mergeados'}
        dt = datetime.fromtimestamp(agora)
        expediente = dt.weekday() < 5 and 9 <= dt.hour < 18
        if self.org.expediente.get('modo') == 'sessao':       # sem relógio: vale enquanto o turno está aberto
            expediente = estado_expediente(self.org.expediente, agora, self.operacao)['aberto']
        if expediente and self.org.card_so_conhecido and self.org.chaves:      # Trello: um board por chave
            itens.update({i['chave']: i for i in self._boards_atrasados(agora)})
        elif expediente and agora - self.ultima_sync_jira > self.org.ronda['sync_jira_horas'] * 3600:
            padrao = self.org.comando_operar == COMANDO_OPERAR_PADRAO
            itens['sync-jira'] = {'chave': 'sync-jira', 'tipo': 'sync', 'nivel': 'atencao', 'setor': self.org.papel('pmo'),
                                  'texto': ('Sprint do rastreador' if padrao else 'Boards do rastreador') + ' sem sincronizar' + (
                                      f' há {int((agora - self.ultima_sync_jira) // 3600)}h' if self.ultima_sync_jira else ' hoje'),
                                  'acao': '/empresa expediente (ou /empresa ronda)' if padrao
                                          else f'{self.org.comando_operar} (a ronda sincroniza os boards)'}
        ativos = set(itens)
        if not self.prs_carregados:                  # sem gh ainda: mantém os avisos de PR da ronda anterior
            ativos |= {k for k in self.ronda_vista if k.split(':', 1)[0] in ('ci', 'mudancas', 'aprovado')}
        novos = [i for k, i in itens.items() if k not in self.ronda_vista]
        return novos, sorted(ativos)

    # ------------------------------------------------------------------ resposta pelo dashboard
    def ouvir(self, sid: str, agora: float) -> bool:
        """O hook de resposta da sessão está consultando. Devolve True se passou a ouvir agora."""
        w = self.workers.get(f's:{sid}')
        if w is None or w.encerrada or w.parado_em is None:
            return False
        novo = w.ouvindo_ate == 0
        w.ouvindo_ate = agora + 10
        self.ouvintes.add(sid)
        if novo:
            self.seq += 1
        return novo

    def situacao_resposta(self, sid: str, desde: float) -> str:
        """'cancelado' se a sessão voltou a agir (ou fechou) depois de 'desde'; senão 'esperando'."""
        w = self.workers.get(f's:{sid}')
        if w is not None and w.encerrada:
            return 'cancelado'
        if self.atividade_main.get(sid, 0) > desde + 0.5:
            return 'cancelado'
        return 'esperando'

    # ------------------------------------------------------------------ alertas
    def _alerta(self, chave: str, w: 'Worker', texto: str, tipo: str, t: float):
        if chave in self.alertas_resolvidos:
            return
        self.alertas[chave] = {'chave': chave, 'tipo': tipo, 'sid': w.sid, 'func': w.func or w.ultimo_func,
                               'card': w.card, 'texto': texto, 'ts': t}

    def alertar_do_painel(self, texto, t: float):
        """Um alerta sobre o próprio painel, sem sessão nem card. `texto(n)` recebe quantas vezes isso aconteceu desde
        que ele resolveu o último: enquanto há um aberto, o novo só troca o texto dele."""
        a = next((a for a in self.alertas.values() if a['tipo'] == 'painel'), None)
        if a is None:
            chave = f'painel:{t:.3f}'
            a = self.alertas[chave] = {'chave': chave, 'tipo': 'painel', 'sid': None, 'func': None, 'card': None, 'vezes': 0}
        a['vezes'] += 1
        a.update(texto=texto(a['vezes']), ts=t)

    def _pergunta_respondida(self, sid: str):
        """O CEO respondeu no painel ao que essa sessão perguntou na conversa dela: isso não espera mais por ele."""
        self._resolver_alertas_da_sessao(sid)
        if sid == self.gerente_sid:
            self.gerente_pergunta = None

    def _resolver_alertas_da_sessao(self, sid: str):
        for ch in [ch for ch, a in self.alertas.items() if a['sid'] == sid]:
            self.alertas_resolvidos.add(ch)
            del self.alertas[ch]

    def lista_alertas(self) -> list[dict]:
        out = []
        for a in sorted(self.alertas.values(), key=lambda x: -x['ts']):
            out.append(dict(a, nome=self._nome(a['func']) if a['func'] else 'Painel' if a['tipo'] == 'painel' else 'sessão'))
        return out

    def gerente_escuta(self) -> bool:
        """Há quem leve ao Gerente o que o CEO manda pelo painel: o hook de resposta da sessão dele está consultando
        agora ou, com ele no meio de um turno, já consultou nesta sessão (volta ao fim do turno; os 15 s são o tempo de
        ele subir). Sem isso, o que sai do painel não chega a ninguém, e a tela tem de dizer."""
        w = self.workers.get(f's:{self.gerente_sid}') if self.gerente_sid else None
        if w is None or w.encerrada:
            return False
        if w.parado_em is not None and w.ouvindo_ate > 0:
            return True
        return w.sid in self.ouvintes and (w.parado_em is None or self.agora - w.parado_em < 15)

    def gerente_no_primeiro_turno(self) -> bool:
        """Ainda não se sabe se há quem leve algo a ele: a sessão do Gerente não terminou nenhum turno, ou terminou o
        primeiro há menos dos 15 s que o hook leva para subir. A tela espera para dizer que ninguém recebeu."""
        w = self.workers.get(f's:{self.gerente_sid}') if self.gerente_sid else None
        return bool(w and not w.encerrada and w.sid not in self.ouvintes and (w.parou is None or self.agora - w.parou < 15))

    def gerente(self) -> dict | None:
        """A sessão do Gerente (/empresa operar) e a fila de despachos dela; None se não há Gerente aberto."""
        w = self.workers.get(f's:{self.gerente_sid}') if self.gerente_sid else None
        if w is None or w.encerrada:
            return None
        fid = w.func or w.ultimo_func
        return {'sid': w.sid, 'nome': self._nome(fid) if fid else 'sessão', 'estado': w.estado,
                'ouvindo': w.parado_em is not None and w.ouvindo_ate > 0,
                'escuta': self.gerente_escuta(),
                'primeiro_turno': self.gerente_no_primeiro_turno(),
                'pergunta': (self.gerente_pergunta or {}).get('texto'),
                'pergunta_ts': (self.gerente_pergunta or {}).get('ts'),
                'pergunta_card': (self.gerente_pergunta or {}).get('card'),
                'fila': [{'id': d['id'], 'card': d['card'], 'ts': d['ts']} for d in self.despachos]}

    def despachos_para(self, sid: str) -> list[dict]:
        """Despachos na fila a entregar a essa sessão: só o Gerente recebe a fila do painel."""
        if not sid or sid != self.gerente_sid or self.gerente() is None:
            return []
        return [dict(d) for d in self.despachos]

    def texto_despacho(self, itens: list[dict]) -> str:
        """O que o Gerente lê ao receber despachos do painel: abrir o worker de card, nunca executar o card ele mesmo."""
        linhas = []
        for d in itens:
            c = d['card']
            linha = (f'Despacho pedido no painel para o card {c}: inicie o worker de card dele (brief de card '
                     f'da skill {self.org.comando_base.lstrip("/")}, `delegacao card`). Valem o limite de workers e as travas de sempre; '
                     f'passar na frente deles, com o dono usuario-{c}, só com a palavra do CEO no chat. Se já houver um worker vivo nesse card, mande o despacho '
                     f'a ele por SendMessage.')
            if d.get('flow'):
                rev = self._nome(self.org.func_ou('julio', setor=self.org.papel('revisao'))) or 'A Revisão'
                linha += (f' {rev} (Revisão) conferiu que todos os PRs abertos da {c} estão aprovados: o worker segue o '
                          f'flow da tarefa (merge → horas → Teste → validação em DEV; sem credencial no local, o teste é em DEV).')
            linhas.append(linha)
        return '\n'.join(linhas) + ('\nVocê é o Gerente: não execute o card nesta sessão. Avise em uma linha que despachou '
                                     'e siga esperando os subagentes.')

    def sessoes(self) -> list[dict]:
        out = []
        for w in self.workers.values():
            if w.tipo != 'sessao' or w.encerrada or self.agora - w.ultimo > 12 * 3600:
                continue
            fid = w.func or w.ultimo_func
            out.append({
                'sid': w.sid, 'func': fid, 'nome': self._nome(fid) if fid else 'sessão',
                'estado': w.estado, 'card': w.card, 'atividade': w.atividade, 'pergunta': w.pergunta,
                'espera_tipo': w.espera_tipo, 'parado_em': w.parado_em, 'ultimo': w.ultimo,
                'repo': os.path.basename(w.cwd.rstrip('/')) if w.cwd else '',
                'pode_responder': w.parado_em is not None and w.ouvindo_ate > 0,
                'gerente': w.sid == self.gerente_sid,
            })
        out.sort(key=lambda x: -x['ultimo'])
        return out

    # ------------------------------------------------------------------ consumo de tokens
    def atribuidor(self):
        """Função (sid, aid, meta, t) -> {func, nome, setor, rotina, card, gerente, estudio}: de quem são os tokens.

        Usa o roteamento do painel (quem ocupava a sessão ou o subagente na hora). Subagente sem trilha própria numa
        sessão que o painel viu é de quem ocupava a sessão na hora. Sem trilha nenhuma (nem a da sessão), o trabalho
        não nasceu no painel: `estudio` vem falso e o dono é só um palpite pela descrição, que o consumo não soma a
        ninguém (consumo.agregar o põe em "fora"). É um retrato: pode rodar fora da trava do servidor."""
        donos = {k: list(v) for k, v in self.donos.items()}
        info = dict(self.donos_info)
        tipos = {w.id: w.atype for w in self.workers.values() if w.tipo == 'subagente'}
        gerentes = set(self.gerente_sids)
        org = self.org

        def dono(sid: str, aid: str | None, meta: dict, t: float) -> dict:
            k = f'a:{aid}' if aid else f's:{sid}'
            tr = donos.get(k)
            mae = donos.get(f's:{sid}') if aid and not tr else None      # o painel viu a sessão, não o subagente
            desc = info.get(k) or (meta or {}).get('description') or ''
            if tr or mae:
                i = bisect_right([e[0] for e in tr or mae], t) - 1
                _, fid, card, setor, nome = (tr or mae)[max(i, 0)]
            elif aid and org.rotina(desc) in org.rotinas and (org.pessoa_da_descricao(desc) or org.dono_rotina(org.rotina(desc), t)):
                # rotina do Gerente → quem a descrição nomeia, ou o dono da rotina na hora
                fid = org.pessoa_da_descricao(desc) or org.dono_rotina(org.rotina(desc), t)
                setor, nome = org.funcionarios[fid]['setor'], org.funcionarios[fid]['nome']
                m = org.rx_card.search(desc)
                card = m.group(0).upper() if m else None
            elif aid:
                rota = org.rota_agente((meta or {}).get('agentType') or 'general-purpose', desc)
                sr = org.setor_rotina(org.rotina(desc), t)
                if sr and (not rota or rota[0] != sr):
                    rota = (sr, None)
                setor, pref = rota if rota else (org.setor_execucao, None)
                fid = pref or org.padrao_do_setor(setor)
                m = org.rx_card.search(desc)
                card = m.group(0).upper() if m else None
                nome = org.funcionarios.get(fid, {}).get('nome', fid)
            else:
                fid = org.padrao_do_setor(org.setor_base)
                setor, card, nome = org.setor_base, None, org.funcionarios.get(fid, {}).get('nome', fid)
            gerente = sid in gerentes
            if gerente and not aid and org.coordenador(org.setor_base):
                fid = org.coordenador(org.setor_base)          # a sessão do Gerente é o coordenador da sala base
                setor, nome = org.setor_base, org.funcionarios[fid]['nome']
            rotina = org.rotina(desc) if aid else ('gerente' if gerente else 'sessao')
            # `visto`: o painel viu este trabalho nascer (há trilha); sem trilha, o dono é palpite pela descrição.
            # `delegado`: subagente geral numa rotina de [[delegacao]], o único de que se cobra o modelo configurado.
            # `forte_da_casa`: o esforço do nível forte, se o trabalho é interno e a casa lhe dá outro.
            # `estudio`: nasceu numa sessão que o painel viu ou num subagente dela; o resto é de fora da casa.
            delegado = bool(aid and tr and org.delegado(tipos.get(k) or (meta or {}).get('agentType'), desc))
            return {'func': fid, 'nome': nome, 'setor': setor, 'card': card, 'rotina': rotina, 'gerente': gerente,
                    'visto': bool(tr), 'delegado': delegado, 'estudio': bool(tr or mae),
                    'forte_da_casa': config.esforco_da_casa(org.do_arquivo, rotina, desc) if delegado else None}
        return dono

    def aplicar_consumo(self, res: dict, recalculando_desde: float | None = None):
        """Guarda o resumo de consumo (consumo.agregar) para a ficha de cada funcionário. Com `recalculando_desde`, é o
        último cálculo guardado (ou nenhum, `{}`), à espera do novo."""
        self.consumo_func = res.get('func') or {}
        self.consumo_ultimo = res.get('ultimo_modelo') or {}
        self.consumo_em = {'gerado': res.get('gerado'), 'recalculando_desde': recalculando_desde}
        self.seq += 1

    def _modelo_func(self, fid: str, w: Worker | None) -> dict | None:
        """Modelo configurado (organograma: nível + id concreto de [modelos]) e o real: o da sessão/subagente em curso
        ou o último usado. `diverge` acusa quando o real não é o id do nível configurado (mesmo_modelo) ou rodou com
        outro esforço; `diverge_em` diz em quê ("modelo", "esforco")."""
        cfg = self.org.modelo_func(fid, setor=self._setor_func(fid))
        configurado = dict(cfg, rotinas=self.org.rotinas_func(fid)) if cfg else None
        # setor de outro harness (a Arte, pelo Codex): o subagente do Claude que o atende é a ponte, e é do modelo
        # da ponte que ele pode divergir. O modelo do funcionário (o Astra) é o da execução pelo Codex.
        ponte = self.org.ponte(self._setor_func(fid))
        if configurado and ponte:
            configurado['ponte'] = ponte
        chave = (f'a:{w.aid}' if w.tipo == 'subagente' else f's:{w.sid}') if w is not None else None
        real = self.consumo_ultimo.get(chave) if chave else None
        em_curso = bool(real)
        c = self.consumo_func.get(fid)
        if not real and c and c.get('ultimo_modelo'):
            real = [c.get('ultimo_ts'), c['ultimo_modelo'], c.get('ultimo_esforco')]
        if real:
            real = [*real, None][:3]             # o par [t, modelo], sem o esforço, também vale
        if not real and not configurado:
            return None
        # ⚠ só quando um subagente delegado rodou fora do modelo do funcionário. A sessão (do CEO ou do
        # Gerente) roda no modelo que o usuário escolheu no terminal; ela não é delegação e não acusa divergência.
        # E só de subagente delegado: do tipo geral, numa rotina de [[delegacao]] (Org.delegado). Tipo próprio (Explore,
        # web-fetch, fork) e subagente sem rotina não têm modelo configurado de que divergir.
        if real and em_curso and w is not None and w.tipo == 'subagente':
            quando, sub, esforco_sub = real if self.org.delegado(w.atype, w.descricao) else (None, None, None)
            rotina_sub = self.org.rotina(w.descricao) if sub else None
            da_casa = config.esforco_da_casa(self.org.do_arquivo, rotina_sub, w.descricao)
        else:
            sub, quando = (c or {}).get('ultimo_modelo_sub'), (c or {}).get('ultimo_ts_sub')
            rotina_sub, esforco_sub, da_casa = ((c or {}).get(k) for k in ('ultima_rotina_sub', 'ultimo_esforco_sub', 'ultimo_forte_da_casa'))
        # o real se compara com o id do nível na hora em que rodou ([[modelo_anterior]]): trocar o id de um nível
        # não faz o histórico de antes da troca acusar divergência. O esforço se compara quando o transcript o traz.
        alvo, em = ponte or configurado or {}, []
        if sub and configurado and not self.org.modelo_valia(alvo['modelo'], sub, quando):
            em.append('modelo')
        # no trabalho da casa, o esforço que o board dela dá ao nível forte também é o certo, e o de sempre segue valendo:
        # quem começou antes da troca não vira alarme
        if sub and esforco_sub and alvo.get('esforco') and esforco_sub != alvo['esforco'] \
                and not (alvo['modelo'] == 'forte' and esforco_sub == da_casa):
            em.append('esforco')
        out = {'configurado': configurado, 'esforco': (configurado or {}).get('esforco'), 'diverge': bool(em)}
        if em:
            out.update(diverge_em=em, modelo_sub=sub, esforco_sub=esforco_sub)
        if em and rotina_sub:
            out['rotina_sub'] = rotina_sub       # ex.: "emergencia" (o Fable): fora do nível dele, e o painel diz por quê
        if real:
            out.update(nome=real[1], fonte='real', quando=real[0], em_curso=em_curso, esforco_real=real[2])
        else:
            out.update(nome=configurado['id'], fonte='configurado')
        return out

    def _modelo_dos(self, fid: str, w: Worker | None, outros: list) -> dict | None:
        """O modelo do worker à vista; se outro worker vivo da pessoa roda fora do nível dela, o dele (o ⚠ não se
        esconde atrás do principal)."""
        m = self._modelo_func(fid, w)
        if not (m or {}).get('diverge'):
            for x in outros:
                mx = self._modelo_func(fid, x)
                if mx and mx.get('diverge') and mx.get('em_curso'):
                    return mx
        return m

    def _consumo_publico(self, fid: str) -> dict | None:
        c = self.consumo_func.get(fid)
        if not c or not (c.get('hoje') or c.get('periodo')):
            return None
        return {'hoje': c.get('hoje'), 'periodo': c.get('periodo'), 'dias': c.get('dias')}

    # ------------------------------------------------------------------ saída
    def _estado_func(self, fid: str) -> dict:
        r = self.rt[fid]
        base = self.org.funcionarios.get(fid) or self.freelas[fid]
        # todos os workers vivos da pessoa: o que espera uma resposta do usuário vem primeiro; entre subagentes, o que
        # tem card antes do que não tem (a cena mostra um só); senão, o principal
        vivos = [self.workers[x] for x in dict.fromkeys([r.worker, *r.extras]) if self._vivo(x)]
        if vivos and vivos[0].tipo == 'subagente':
            vivos.sort(key=lambda x: not x.card)
        w = next((x for x in vivos if x.estado == 'aguardando'), vivos[0] if vivos else None)
        outros = [x for x in vivos if x is not w]
        if w is not None:
            estado = 'aguardando' if w.estado == 'aguardando' else 'trabalhando'
        elif r.pausa_ate > self.agora:
            estado = 'pausa'
        else:
            estado = 'disponivel'
        return {
            'id': fid, 'nome': base['nome'], 'nome_interno': base.get('nome_interno', base['nome']),
            'cargo': base.get('cargo', ''), 'setor': base['setor'], 'subsetor': base.get('subsetor', ''),
            'skills': base.get('skills', []), 'freela': bool(base.get('freela')), 'estado': estado,
            **({'entrou': True} if base.get('entrou') else {}),        # contratado pelo RH: a figura dele não está na lista fixa do tema
            'worker': w.publico(self.org) if w else None,
            'card': w.card if w else None, 'atividade': w.atividade if w else '',
            'pergunta': w.pergunta if w else None,
            # os outros workers vivos que nomeiam a pessoa (a mesma pessoa em dois cards, nunca um freela)
            'trabalhos': len(vivos),
            'outros': [{'id': x.id, 'tipo': x.tipo, 'card': x.card, 'atividade': x.atividade, 'descricao': x.o_que_faz(self.org), 'papel': x.papel(self.org),
                        'estado': 'aguardando' if x.estado == 'aguardando' else 'trabalhando',     # a conta da faixa do time
                        'desde': x.desde or x.inicio} for x in outros],
            'cards': list(dict.fromkeys(x.card for x in [w, *outros] if x and x.card)),     # o de `card` primeiro
            'desde': (w.ultimo if w and w.estado == 'aguardando' else ((w.desde or w.inicio) if w else r.concluiu_em)),
            'pausa_ate': r.pausa_ate, 'erro_em': r.erro_em, 'concluiu_em': r.concluiu_em,
            'ultimo_resultado': r.ultimo_resultado, 'ultimo_card': r.ultimo_card,
            'hoje': {'ferramentas': r.ferramentas_hoje, 'tarefas': r.tarefas_hoje, 'cards': sorted(r.cards_hoje)},
            'historico': list(r.historico)[-15:],
            'modelo': self._modelo_dos(fid, w, outros), 'consumo': self._consumo_publico(fid),
            'liga': self._liga_func(fid, base),
        }

    def _prs_do_card(self, chave: str) -> list[dict]:
        rx = re.compile(rf'\b{re.escape(chave)}\b', re.I)
        return [p for p in self.prs if rx.search(f'{p.get("titulo", "")} {p.get("branch", "")}')]

    def instantaneo(self) -> dict:
        # quem saiu do quadro some da sala quando acaba o que tinha na mão
        no_quadro = [fid for fid, f in self.org.funcionarios.items() if not f.get('saiu') or self._vivo(self.rt[fid].worker)]
        funcs = [self._estado_func(fid) for fid in no_quadro + list(self.freelas)]
        for f in funcs:          # quem não pode ter o card (o Gerente, um produtor num card do estúdio) não aparece nele
            f['cards'] = [k for k in f['cards'] if self._pode_ter(k, f['id'])]
            for x in f['outros']:
                if x['card'] not in f['cards']:
                    x['card'] = None
            if f['card'] and f['card'] not in f['cards']:
                f['card'] = None
                if f['worker']:
                    f['worker']['card'] = None
        quem: dict[str, list[str]] = {}
        for f in funcs:
            if f['estado'] in ('trabalhando', 'aguardando'):
                for k in f['cards']:
                    quem.setdefault(k, []).append(f['id'])
        abertas = self._esperas_abertas()
        quadro = []
        for c in self.cards.values():
            if not c.get('quadro'):
                continue
            if c.get('etapa') == 'entregue' and self.agora - c.get('etapa_desde', c.get('toque', 0)) > MOSTRAR_ENTREGUE:
                continue
            item = dict(c)
            item['titulo'], item['rotulo'] = sem_chave(c.get('titulo'), c['card']), rotulo_card(c)
            item['encerrado'] = self.encerrado(c)
            item['em_pausa'] = self.org.em_pausa(c)
            item['prs'] = self._prs_do_card(c['card'])
            item['quem'] = quem.get(c['card'], [])
            item['historico'] = (c.get('historico') or [])[-6:]
            item['linha'] = self.linha_do_tempo(c, abertas=abertas)
            item['horas_hoje_min'] = self.horas_por_card_hoje.get(c['card'], 0)
            quadro.append(item)
        ordem = {e['id']: i for i, e in enumerate(self.org.etapas)}
        quadro.sort(key=lambda c: (ordem.get(c.get('etapa'), 9), -c.get('toque', 0)))
        trabalhando = [f for f in funcs if f['estado'] == 'trabalhando']
        aguardando = [f for f in funcs if f['estado'] == 'aguardando']
        # a pergunta que o Gerente fez no terminal espera mesmo com ele trabalhando: a conta é a mesma da lista da página
        de_pe = bool(self.gerente() and self.gerente_pergunta) and not any(
            (f.get('worker') or {}).get('sid') == self.gerente_sid for f in aguardando)
        setores = []
        ativa = self.org.liga['ativa']
        for sid, s in self.org.setores.items():
            membros = [f for f in funcs if f['setor'] == sid]
            fixos = [f for f in membros if not f['freela'] and f.get('liga')]
            setores.append({
                'id': sid, 'nome': s['nome'], 'cor': s.get('cor'), 'icone': s.get('icone', ''), 'missao': s.get('missao', ''),
                'sala': s.get('sala'), 'funcionarios': [f['id'] for f in membros],
                'anexo': s.get('anexo'), 'subsetores': s.get('subsetores') or [],     # a sala extra e os sub-setores
                'squad': bool(s.get('squad')), 'decoracao': s.get('decoracao') or '',
                'ativos': sum(1 for f in membros if f['estado'] in ('trabalhando', 'aguardando')),
                'ferramentas_hoje': self.por_setor.get(sid, 0),
                'coordenador': s.get('coordenador'),
                'liga': {'nivel_medio': round(sum(f['liga']['nivel'] for f in fixos) / max(1, len(fixos)), 1),
                         'xp_semana': sum(f['liga']['semana'] for f in membros if f.get('liga')),
                         'xp_total': sum(f['liga']['xp'] for f in membros if f.get('liga'))} if ativa else None,
            })
        cfg_liga = self.org.liga
        return {
            'seq': self.seq, 'agora': self.agora, 'dia': self.dia,
            'empresa': self.org.empresa,
            'rastreador': {'chaves': self.org.chaves, 'url_card': self.org.rastreador.get('url_card') or ''},
            'setor_base': self.org.setor_base, 'recepcao': self.org.dono_rotina('entrada'),
            'modelos': self.org.modelos, 'consumo_em': self.consumo_em,
            'etapas': [{'id': e['id'], 'nome': e['nome'], 'setor': e.get('setor'), 'dono': e.get('dono'),
                        'processo': e.get('processo', '')} for e in self.org.etapas],
            'expediente': dict(estado_expediente(self.org.expediente, self.agora, self.operacao), operacao=self.operacao),
            'setores': setores, 'funcionarios': funcs, 'cards': quadro, 'prs': self.prs,
            'feed': list(self.feed)[-150:], 'kb': self.kb, 'sessoes': self.sessoes(),
            'gerente': self.gerente(),
            'liga': {'ativa': cfg_liga['ativa'], 'destaque': self.liga['destaque_info'] if cfg_liga['ativa'] else None,
                     'dias_avaliados': self.liga['dias'], 'bonus_nome': cfg_liga['bonus_nome'],
                     'bonus_icone': cfg_liga['bonus_icone'], 'bonus_top': cfg_liga['bonus_top'],
                     'bonus_primeiro': cfg_liga['bonus_primeiro']},
            'alertas': self.lista_alertas(),
            'revisao_time': self.revisao_time() if 'revisao-time' in self.org.setores else None,     # setor opcional do kit
            'gargalos': self.gargalos(), 'prontos': self.cards_prontos(), 'ronda': dict(self.ronda, intervalo_min=self.org.ronda['intervalo_min']),
            'ultima_sync_jira': self.ultima_sync_jira, 'sync_boards': dict(self.sync_boards),
            'kpis': {
                'cards_ativos': sum(1 for c in quadro if not c['encerrado']),     # só o que tem trabalho nosso
                'aguardando': len(aguardando) + de_pe,
                'trabalhando': len(trabalhando),
                'trabalhos': sum(f['trabalhos'] for f in trabalhando),     # pessoas com vários workers contam cada um
                'prs_abertos': len(self.prs),
                'prs_aprovados': sum(1 for p in self.prs if p.get('review') == 'APPROVED'),
                'horas_hoje_min': self.horas_hoje,
                'ativo_hoje_min': len(self.minutos_ativos),
                'subagentes_hoje': self.subagentes_hoje,
                'decisoes_hoje': self.decisoes_hoje,
                'alertas': len(self.alertas),
                'kb_total': self.kb.get('total', 0), 'kb_hoje': self.kb.get('hoje', 0),
            },
            'stats': {'por_hora': self.por_hora, 'por_hora_setor': self.por_hora_setor, 'por_setor': self.por_setor},
            'ultimo_evento': self.ultimo_evento,
        }

    # ------------------------------------------------------------------ relatório do expediente
    def _proximo_auto(self, c: dict) -> str:
        """Próximo passo deduzido da raia e dos PRs, quando ninguém anotou um."""
        etapa, prs = c.get('etapa'), self._prs_do_card(c['card'])
        if not c.get('status') and not c.get('interno'):
            return 'status desconhecido: sincronizar com o rastreador (o card entrou no quadro pela atividade)'
        if etapa in self.org.proximo_etapa:              # [[etapa]].proximo: o texto da casa vence o do kit
            return self.org.proximo_etapa[etapa]
        if etapa == 'revisao':
            if not prs:
                return 'PRs mergeados ou fora do ar: conferir e mover para Teste' if self.prs_carregados else 'conferir os PRs'
            if any(p.get('ci') in ('FAILURE', 'ERROR') for p in prs):
                return 'corrigir o CI'
            if any(p.get('review') == 'CHANGES_REQUESTED' for p in prs):
                return 'atender as mudanças pedidas na revisão'
            refs = lambda ps: ', '.join(f'{p.get("repo")}#{p.get("numero")}' for p in ps)
            reap = [p for p in prs if reaprovar(p)]
            prontos = [p for p in prs if mergeavel(p)]
            if len(prontos) == len(prs):
                return 'todos os PRs com aprovação e merge liberado: merge → horas → Teste → DEV'
            partes = []
            if prontos:
                partes.append('mergear já ' + refs(prontos))
            if reap:
                partes.append('nova aprovação necessária em ' + refs(reap) + f' (pedir no {self.org.git["canal_revisao"]})')
            pend = len(prs) - len(prontos) - len(reap)
            if pend:
                partes.append(f'aguardando aprovação de {pend} de {textos.plural(len(prs), "PR", "PRs")}')
            return '; '.join(partes)
        return {'entrada': 'preparar a entrada: pedido, KB e proposta', 'execucao': 'seguir pela tarefa até o PR',
                'teste': 'validar em DEV (teste real) e depois o Deploy HML', 'hml': 'aguardando o QA do cliente',
                'cliente': 'aguardando o QA do cliente'}.get(etapa, '')

    def relatorio(self) -> dict:
        agora = self.agora
        esperas = sorted(e['fim'] - e['ini'] for e in self.esperas_hoje)
        mediana = (esperas[len(esperas) // 2] if len(esperas) % 2 else
                   (esperas[len(esperas) // 2 - 1] + esperas[len(esperas) // 2]) / 2) if esperas else 0
        abertas = [w for w in self.workers.values() if w.tipo == 'sessao' and w.espera_ini]
        movidos = []
        for c in self.cards.values():
            for h in c.get('historico') or []:
                if self._hoje(h.get('ts', 0)) and (h.get('para') or h.get('etapa')):
                    movidos.append({'card': c['card'], 'titulo': c.get('titulo', ''), 'de': h.get('de'),
                                    'para': h.get('para') or h.get('etapa'), 'ts': h['ts']})
        movidos.sort(key=lambda x: x['ts'])
        horas = [{'card': k, 'titulo': (self.cards.get(k) or {}).get('titulo', ''), 'min': m}
                 for k, m in sorted(self.horas_por_card_hoje.items(), key=lambda kv: -kv[1])]
        nomes = {sid: s['nome'] for sid, s in self.org.setores.items()}
        # o que falta: cards ativos, do mais perto da entrega para a entrada, com o próximo passo
        ordem = {e['id']: i for i, e in enumerate(self.org.etapas)}
        enome = {e['id']: e['nome'] for e in self.org.etapas}
        ativos = sorted((c for c in self.cards.values() if c.get('quadro') and not self.encerrado(c) and not self.org.em_pausa(c)),
                        key=lambda c: (-ordem.get(c.get('etapa'), 0), c['card']))
        falta = [{'card': c['card'], 'titulo': c.get('titulo', ''), 'etapa': c.get('etapa'),
                  'etapa_nome': enome.get(c.get('etapa'), c.get('etapa') or ''), 'status': c.get('status', ''),
                  'proximo': c.get('proximo') or self._proximo_auto(c), 'auto': not c.get('proximo'),
                  'prs': len(self._prs_do_card(c['card']))} for c in ativos]
        # impedimentos: bloqueio, espera de terceiros, gargalos e sessões esperando o CEO
        imp = []
        for c in ativos:
            if c.get('bloqueio'):
                imp.append({'tipo': 'bloqueio', 'card': c['card'], 'texto': c['bloqueio']})
            if c.get('aguardando'):
                imp.append({'tipo': 'aguardando', 'card': c['card'], 'texto': c['aguardando']})
        for g in self.gargalos():
            if g.get('tipo') != 'bloqueio':
                imp.append({'tipo': g.get('tipo'), 'card': g.get('card'), 'texto': g.get('texto', ''), 'nivel': g.get('nivel')})
        for w in abertas:
            imp.append({'tipo': 'voce', 'card': w.espera_card or w.card, 'nivel': 'atencao',
                        'texto': f'{self._nome(w.espera_func or w.func)} espera sua decisão há {int((agora - w.espera_ini) // 60)} min'})
        # rótulo curto ("portal — problema") de cada card citado no relatório, para o markdown e o painel
        citados = ({x['card'] for x in falta + movidos + horas} | {i['card'] for i in imp if i.get('card')}
                   | {m.group(0) for p in self.prs_mergeados
                      for m in [CHAVE_CARD.search(f'{p.get("titulo", "")} {p.get("branch", "")}')] if m}
                   | {x['card'] for x in self.revisoes_time_hoje if x.get('card')})
        rotulos = {k: rotulo_card(self.cards.get(k)) for k in sorted(citados)}
        return {
            'rotulos': {k: v for k, v in rotulos.items() if v},
            'titulos': {k: sem_chave(self.cards[k]['titulo'], k) for k, v in rotulos.items() if v},   # inteiros, para a lateral
            'movidos': resumo_movidos(movidos),   # cards distintos e cadeia; cards_movidos segue cru (histórico)
            'falta': falta, 'impedimentos': imp,
            'dia': self.dia, 'gerado': agora, 'empresa': self.org.empresa.get('nome', ''),
            'ativo_min': len(self.minutos_ativos), 'horas_min': self.horas_hoje, 'horas_por_card': horas,
            'decisoes': self.decisoes_hoje,
            'esperas': {'n': len(esperas), 'abertas': len(abertas), 'mediana_min': round(mediana / 60, 1),
                        'max_min': round((esperas[-1] if esperas else 0) / 60, 1),
                        'total_min': round(sum(esperas) / 60, 1),
                        'itens': [dict(e, nome=self._nome(e.get('func'))) for e in self.esperas_hoje[-20:]]},
            'cards_movidos': movidos, 'prs_mergeados': self.prs_mergeados,
            'prs_abertos': len(self.prs), 'prs_aprovados': sum(1 for p in self.prs if p.get('review') == 'APPROVED'),
            'subagentes': self.subagentes_hoje, 'kb_hoje': self.kb.get('hoje', 0),
            'por_setor': sorted(({'setor': k, 'nome': nomes.get(k, k), 'acoes': v} for k, v in self.por_setor.items() if v),
                                key=lambda x: -x['acoes']),
            'por_hora': self.por_hora, 'gargalos': len(self.gargalos()), 'revisoes_time': self.revisoes_time_hoje,
            'rh': self._rh_do_dia(),
        }

    def _rh_do_dia(self) -> list[dict]:
        """O que o RH e os coordenadores decidiram hoje sobre alguém, para o dono ver e poder desfazer."""
        livro = self.liga.get('livro')
        return [{'id': f['id'], 'ts': f['em'], 'tipo': f['tipo'], 'texto': rh.frase(self.org, f)}
                for f in (livro.todos if livro else ())
                if self._hoje(f['em']) and f['tipo'] in ('avaliacao', 'aviso', 'saida', 'contratacao', 'desfazer')]

    # ------------------------------------------------------------------ persistência
    def cards_json(self) -> str:
        self.cards_sujos = False
        return json.dumps(self.cards, ensure_ascii=False, indent=1)


# rotina de um subagente pela descrição que o Gerente dá (ex. "ronda 13:44", "Rotina horas (pessoa das horas)",
# "Worker de card PROJ-1"). Primeira regra que bate, sem acento e sem caixa; sem regra: "outros". {CARD} é a chave de
# card do rastreador (as de [rastreador].chaves, ou o padrão genérico).
ROTINAS_MODELO = (
    (r'\bint-\d+|painel|organograma|da casa|da empresa', 'interno'), (r'critico|\bcritic\b|blind|revisao cega', 'critico'),
    (r'revisar-time|revisao do time', 'revisar-time'), (r'\bmecanico\b', 'mecanico'),
    (r'reprova.*{CARD}', 'card'), (r'reprova', 'reprovacoes'), (r'comunica', 'comunicacao'), (r'impediment', 'impedimentos'), (r'\bflow\b', 'flow'),
    (r'\bhoras\b|worklog|apontar', 'horas'), (r'\babertura\b', 'abertura'), (r'\bfechamento\b|passagem', 'fechamento'),
    (r'\bronda\b|\braias\b', 'ronda'), (r'\bworker\b|\bcards?\b|fila dev|{CARD}', 'card'),
    (r'\bentrada\b', 'entrada'), (r'pattern|revisao a frio|\breview\b|code-review', 'revisao'))


@lru_cache(maxsize=32)
def _rotinas(chaves: tuple) -> list[tuple[re.Pattern, str]]:
    ks = [k.lower() for k in chaves if k and k.upper() != CHAVE_INTERNA]
    card = (r'\b(' + '|'.join(re.escape(k) for k in ks) + r')-\d+') if ks else r'\b[a-z][a-z0-9]+-\d+'
    return [(re.compile(p.replace('{CARD}', card)), r) for p, r in ROTINAS_MODELO]


# o `error` do StopFailure do Claude Code, dito para quem lê o painel e o ponto de retomada
MOTIVOS_DA_QUEDA = {
    'rate_limit': 'limite de uso do modelo', 'billing_error': 'cobrança da conta', 'account_on_hold': 'conta suspensa',
    'authentication_failed': 'login da conta', 'oauth_org_not_allowed': 'login da conta', 'server_error': 'erro no servidor do modelo',
    'model_not_found': 'modelo não encontrado', 'max_output_tokens': 'resposta acima do tamanho máximo',
    'invalid_request': 'pedido recusado pela API',
}


def motivo_da_queda(erro: str | None) -> str:
    return MOTIVOS_DA_QUEDA.get(str(erro or ''), 'erro da API')


CRITICO = re.compile(r'cr[ií]tic|\bcritic\b|revis[aã]o cega|blind', re.I)


def ferramenta_rastreador(tool: str | None, op: str | None = None) -> bool:
    """A ferramenta fala com o rastreador de cards (Jira por MCP: getJiraIssue, transitionJiraIssue,
    searchJiraIssuesUsingJql, ou execute* com uma operação de issue; Trello: trelloReadCard, trelloWriteCard...)?
    Pelo nome, sem depender do servidor MCP."""
    return bool(re.search(r'jira|trello', f'{tool or ""} {op or ""}', re.I))


def rotina_no_inicio(desc: str | None, rotinas=()) -> str | None:
    """A rotina de [[delegacao]] por que a descrição começa ("registro-estudio: ...", "ronda 13:07", "critico FAR-nn r2"),
    ou None. `rotinas` vem do mais longo para o mais curto: "registro-estudio" antes de "registro"."""
    inicio = unicodedata.normalize('NFKD', str(desc or '')).encode('ascii', 'ignore').decode().lower().lstrip(' [(')
    for r in rotinas:
        if inicio.startswith(r) and not re.match(r'[a-z0-9-]', inicio[len(r):len(r) + 1] or ' '):
            return r
    return None


def rotina_de(desc: str | None, chaves=None, rotinas=()) -> str:
    """`rotinas` são os nomes de [[delegacao]] (o mais longo primeiro): a descrição que começa por um deles declara a
    rotina ("critico FAR-nn r2", "card-arte: ...", "Crítico cego ...") e vence as regras de palavra-chave."""
    t = unicodedata.normalize('NFKD', str(desc or '')).encode('ascii', 'ignore').decode().lower()
    declarada = rotina_no_inicio(desc, rotinas)
    if declarada:
        return declarada
    for rx, rotina in _rotinas(tuple(chaves or ())):
        if rx.search(t):
            return rotina
    return 'outros'


def chave_declarada(desc: str | None, rx_card: re.Pattern, rotinas=()) -> str | None:
    """A chave de card que a descrição de um subagente declara logo depois da rotina ("interno EST-nn: ...",
    "critico FAR-nn r2", "card-arte FAR-nn ..."). É o card do subagente, contra qualquer chave que o brief cite como
    dado. None quando a descrição não começa por uma rotina de [[delegacao]] ou não traz a chave logo depois dela."""
    t = unicodedata.normalize('NFKD', str(desc or '')).encode('ascii', 'ignore').decode().lstrip(' [(')
    baixo = t.lower()
    for r in rotinas:
        if baixo.startswith(r) and not re.match(r'[a-z0-9-]', baixo[len(r):len(r) + 1] or ' '):
            m = rx_card.match(t[len(r):].lstrip(' :-'))
            return f'{m.group(1).upper()}-{m.group(2)}' if m else None
    return None


class MetaSubagentes:
    """Lê o `agent-<aid>.meta.json` que o Claude Code grava ao lado do transcript do subagente
    (`<raiz>/<projeto>/<sid>/subagents/`), com a descrição e o `toolUseId` da chamada Agent que o lançou: é o que
    pareia o SubagentStart, que não traz nenhum dos dois, com a chamada certa. Só lê esses campos."""

    CAMPOS = ('description', 'toolUseId', 'agentType', 'model')
    NOME = re.compile(r'[A-Za-z0-9_-]{1,80}')

    def __init__(self, raiz: str):
        self.raiz = os.path.expanduser(raiz)
        self.pastas: dict[str, tuple[str | None, float]] = {}     # sid -> (pasta subagents, quando procurou)

    def _pasta(self, sid: str) -> str | None:
        pasta, quando = self.pastas.get(sid, (None, 0.0))
        if pasta or time.time() - quando < 30:
            return pasta
        try:
            projetos = os.listdir(self.raiz)
        except OSError:
            projetos = []
        pasta = next((c for c in (os.path.join(self.raiz, d, sid, 'subagents') for d in projetos) if os.path.isdir(c)),
                     None)
        self.pastas[sid] = (pasta, time.time())
        return pasta

    def __call__(self, sid: str | None, aid: str | None) -> dict | None:
        if not (sid and aid and self.NOME.fullmatch(sid) and self.NOME.fullmatch(aid)):
            return None
        pasta = self._pasta(sid)
        if not pasta:
            return None
        try:
            with open(os.path.join(pasta, f'agent-{aid}.meta.json'), encoding='utf-8') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict):
            return None
        return {k: d[k] for k in self.CAMPOS if isinstance(d.get(k), str)}


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def hora_da_passagem(cfg: dict, agora: float) -> bool:
    """Dia útil do expediente e já passou do fim (18h): hora de gravar a passagem de turno."""
    dt = datetime.fromtimestamp(agora)
    hf, mf = map(int, cfg['fim'].split(':'))
    return dt.isoweekday() in set(cfg['dias']) and (dt.hour, dt.minute) >= (hf, mf)


def passagem_md(r: dict, gerado: float) -> str:
    """Passagem automática (rede de segurança do servidor): o relatório do painel, com o aviso de que é parcial."""
    quando = datetime.fromtimestamp(gerado).strftime('%d/%m/%Y %H:%M')
    return '\n'.join([
        f'# Passagem automática do painel — {quando}', '',
        '> Gerada pelo servidor no fim do expediente. É só o que o painel sabe (cards, PRs, gargalos, feed).',
        '> A passagem completa é a do fechamento da sessão do Gerente (`passagem/AAAA-MM-DD.md` e `ULTIMA.md`);',
        '> se ela não existir para este dia, a abertura parte daqui e confere cada card no rastreador e no GitHub.', '',
        '## Feito ontem', '']
        + feito_md(r)
        + ['', '## O que será feito hoje', '']
        + ([f'- {_ref(r, f["card"], f.get("titulo"))}: {f.get("proximo") or "sem próximo passo anotado"}' for f in r.get('falta') or []]
           or ['- nenhum card ativo no painel'])
        + ['', '## Depende de você', '']
        + ([f'- {_ref(r, i.get("card")) + ": " if i.get("card") else ""}{i.get("texto", "")}' for i in r.get('impedimentos') or []
            if i.get('tipo') in ('voce', 'aguardando', 'bloqueio')]
           + [f'- {_ref(r, f["card"], f.get("titulo"))}: {f["proximo"]}' for f in r.get('falta') or []
              if re.search(r'pedir ok|com ok|\bok d|login|decis|pergunt', f.get('proximo') or '', re.I)]
           or ['- nada registrado pelo painel; confira as perguntas abertas nos cards'])
        + ['', relatorio_md(r)])


CHAVE_CARD = re.compile(r'\b[A-Z][A-Z0-9]+-\d+\b')

# ---------------------------------------------------------------- rótulo do card
ROTULO_MAX = 60
RX_PORTAL = re.compile(r'\s+[-–—]\s+')                       # "Checkout web - problema"
RX_CAMPO = re.compile(r'\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b')   # VENCIMENTO_DO_BOLETO → vencimento do boleto
RX_CLAUSULA = re.compile(r'\s*;\s*|,\s+')


def _encurtar(texto: str, n: int) -> str:
    """Corta em até n caracteres numa palavra inteira, com reticências."""
    if len(texto) <= n:
        return texto
    corte = texto[:n - 1]
    espaco = corte.rfind(' ')
    if espaco >= n // 2:
        corte = corte[:espaco]
    return corte.rstrip(' ,;:/-–—(·') + '…'


@lru_cache(maxsize=4096)
def rotulo_titulo(titulo: str | None, n: int = ROTULO_MAX) -> str:
    """
    Rótulo curto (uma linha, até n caracteres) tirado só do título do Jira: "portal — começo do problema".

    O portal é o prefixo antes do " - " do título; sem prefixo, é o começo do título (nunca inventa portal).
    Campo em MAIÚSCULAS_COM_SUBLINHADO vira texto ("vencimento do boleto"). Título vazio: rótulo vazio.
    """
    titulo = ' '.join((titulo or '').split())
    if not titulo:
        return ''
    partes = RX_PORTAL.split(titulo, maxsplit=1)
    portal, problema = (partes if len(partes) == 2 and partes[0] and partes[1] and len(partes[0]) <= 40
                        else ('', titulo))
    problema = RX_CAMPO.sub(lambda m: m.group(0).replace('_', ' ').lower(), problema)
    if not portal:
        return _encurtar(problema, n)
    resto = n - len(portal) - 3
    if len(problema) > resto:
        clausula = RX_CLAUSULA.split(problema, maxsplit=1)[0]
        if len(clausula) >= 8:
            problema = clausula
    if resto < 12:
        return _encurtar(f'{portal} — {problema}', n)
    return f'{portal} — {_encurtar(problema, resto)}'


@lru_cache(maxsize=4096)
def sem_chave(titulo: str | None, chave: str | None) -> str:
    """O título sem a própria chave no começo ("FAR-nn · Ponte" → "Ponte"). No Trello do estúdio o título começa pela
    chave e o rótulo já sai depois dela: sem isto ele sairia repetido. Outra chave, ou nenhuma, fica."""
    titulo = str(titulo or '')
    if not chave:
        return titulo
    m = re.match(rf'\s*{re.escape(str(chave))}(?=$|[\s·•:|–—-])\s*(?:[·•:|–—-]\s*)?', titulo, re.I)
    return titulo[m.end():] if m else titulo


def rotulo_card(card: dict | None) -> str:
    """Rótulo do card para painel, relatório, passagem e CLI (o painel recebe pronto em cards[].rotulo)."""
    return rotulo_titulo(sem_chave((card or {}).get('titulo'), (card or {}).get('card')))


def card_com_rotulo(chave: str | None, rotulo: str | None) -> str:
    """"CHAVE · rótulo", ou só a chave quando o card não tem título."""
    if not chave:
        return ''
    return f'{chave} · {rotulo}' if rotulo else chave


IDA_E_VOLTA_S = 300


def resumo_movidos(itens: list[dict]) -> dict:
    """
    "Cards movidos" do dia: só transição real de status do Jira (com `de` e `para`), agrupada por card, com a
    cadeia do dia ("Teste → Hml → Reprovado"). Ficam de fora: anotação de etapa/próximo passo, entrada no quadro
    ("— → To Do"), tarefa interna INT-n, a mesma transição repetida e a ida e volta em segundos (A → B → A).
    """
    por: dict[str, list[dict]] = {}
    for m in sorted(itens, key=lambda x: x.get('ts') or 0):
        k, de, para = (m.get('card') or '').upper(), m.get('de'), m.get('para')
        if not k or k.startswith('INT-') or not de or not para or de == para or m.get('etapa'):
            continue
        ant = (por.get(k) or [None])[-1]
        if ant and (ant['de'], ant['para']) == (de, para):
            continue                                     # repetida (replay ou duas fontes)
        por.setdefault(k, []).append(dict(m, card=k))
    out = []
    for k, ms in por.items():
        cadeia = [(ms[0]['de'], ms[0].get('ts') or 0)]
        for m in ms:
            if m['de'] != cadeia[-1][0]:
                cadeia.append((m['de'], m.get('ts') or 0))   # transição que não chegou: emenda pelo `de`
            if len(cadeia) >= 2 and m['para'] == cadeia[-2][0] and (m.get('ts') or 0) - cadeia[-1][1] <= IDA_E_VOLTA_S:
                cadeia.pop()                                  # ida e volta em segundos: não é movimento
                continue
            cadeia.append((m['para'], m.get('ts') or 0))
        if len(cadeia) > 1:
            out.append({'card': k, 'titulo': ms[0].get('titulo', ''), 'cadeia': [s for s, _ in cadeia],
                        'movimentos': len(cadeia) - 1, 'ts': cadeia[-1][1]})
    out.sort(key=lambda x: x['ts'])
    return {'cards': len(out), 'movimentos': sum(x['movimentos'] for x in out), 'por_card': out}


def _movidos(r: dict) -> dict:
    """O resumo `movidos` do relatório; num relatório salvo antes desta versão, calculado de `cards_movidos`."""
    return r.get('movidos') or resumo_movidos(r.get('cards_movidos') or [])


def _ref(r: dict, chave: str | None, titulo: str | None = None) -> str:
    """Card no relatório: rótulo do mapa `rotulos` (ou do título do item, em relatório salvo antes desta versão)."""
    return card_com_rotulo(chave, (r.get('rotulos') or {}).get(chave) or rotulo_titulo(sem_chave(titulo, chave)))


def feito_md(r: dict) -> list[str]:
    """Feito no dia, uma linha por card, para a daily do dia seguinte: cards movidos, PRs mergeados e horas."""
    hm = lambda m: f'{int(m) // 60}h{int(m) % 60:02d}' if m >= 60 else f'{int(m)} min'
    por_card: dict[str, list[str]] = {}
    titulos: dict[str, str] = {}
    for m in _movidos(r)['por_card']:
        por_card.setdefault(m['card'], []).append(' → '.join(m['cadeia']))
        titulos.setdefault(m['card'], m.get('titulo') or '')
    for p in r.get('prs_mergeados') or []:
        achado = CHAVE_CARD.search(f'{p.get("titulo", "")} {p.get("branch", "")}')
        por_card.setdefault(achado.group(0) if achado else 'PRs sem card', []).append(f'{p["repo"]}#{p["numero"]} mergeado')
    for h in r.get('horas_por_card') or []:
        por_card.setdefault(h['card'], []).append(f'{hm(h["min"])} apontados')
        titulos.setdefault(h['card'], h.get('titulo') or '')
    return ([f'- **{_ref(r, c, titulos.get(c)) if c != "PRs sem card" else c}**: ' + '; '.join(itens)
             for c, itens in por_card.items()]
            or ['- nada registrado pelo painel (sem card movido, PR mergeado nem horas)'])


def relatorio_md(r: dict) -> str:
    """Relatório do expediente em markdown (para colar no Slack ou no card de daily)."""
    hm = lambda m: f'{int(m) // 60}h{int(m) % 60:02d}' if m >= 60 else f'{int(m)} min'
    linhas = [f'## Expediente {r.get("dia", "")}' + (f' · {r["empresa"]}' if r.get('empresa') else ''), '',
              f'- Tempo ativo: {hm(r.get("ativo_min", 0))} · horas apontadas: {hm(r.get("horas_min", 0))}',
              f'- Decisões tomadas: {r.get("decisoes", 0)} · subagentes: {r.get("subagentes", 0)} · KB nova/alterada: {r.get("kb_hoje", 0)}']
    e = r.get('esperas') or {}
    if e.get('n'):
        linhas.append(f'- Espera por mim: {e["n"]}x, mediana {e["mediana_min"]} min, máxima {e["max_min"]} min')
    if r.get('horas_por_card'):
        linhas += ['', '**Horas por card**'] + [f'- {_ref(r, h["card"], h.get("titulo"))}: {hm(h["min"])}'
                                               for h in r['horas_por_card']]
    mv = _movidos(r)
    if mv['por_card']:
        linhas += ['', f'**Cards movidos** ({textos.plural(mv["cards"], "card", "cards")}, {textos.plural(mv["movimentos"], "movimento", "movimentos")})'] + [
            f'- {_ref(r, m["card"], m.get("titulo"))}: {" → ".join(m["cadeia"])}' for m in mv['por_card']]
    if r.get('prs_mergeados'):
        linhas += ['', '**PRs mergeados**'] + [f'- {p["repo"]}#{p["numero"]} {p["titulo"]}' for p in r['prs_mergeados']]
    if r.get('falta'):
        linhas += ['', '**O que falta**'] + [f'- {_ref(r, f["card"], f.get("titulo"))} ({f["etapa_nome"]}): {f.get("proximo") or "sem próximo passo anotado"}'
                                            + (' (automático)' if f.get('auto') and f.get('proximo') else '')
                                            for f in r['falta']]
    rot = {'bloqueio': 'bloqueio', 'aguardando': 'aguarda', 'voce': 'decisão sua', 'ci': 'CI', 'mudancas': 'mudanças pedidas',
           'parado': 'parado', 'espera': 'espera', 'operacao': 'operação'}
    linhas += ['', '**Impedimentos**'] + ([f'- {_ref(r, i.get("card")) or "—"} · {rot.get(i["tipo"], i["tipo"])}: {i["texto"]}'
                                           for i in r.get('impedimentos') or []] or ['- nenhum'])
    if r.get('revisoes_time'):
        vt = {'aprovado': 'aprovado', 'mudancas': 'mudanças pedidas', 'comentario': 'comentado'}
        linhas += ['', '**PRs do time revisados**'] + [f'- {x["ref"]}' + (f' ({_ref(r, x["card"])})' if x.get('card') else '') + f': {vt.get(x["veredito"], x["veredito"])}'
                                                     for x in r['revisoes_time']]
    if r.get('rh'):
        linhas += ['', '**RH**'] + [f'- {x["texto"]}' for x in r['rh']]
    linhas += ['', f'PRs abertos: {r.get("prs_abertos", 0)} ({textos.plural(r.get("prs_aprovados", 0), "aprovado", "aprovados")}) · gargalos: {r.get("gargalos", 0)}']
    return '\n'.join(linhas) + '\n'

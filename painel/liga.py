"""Liga da empresa: nível, XP, patente, coordenadores, rankings, funcionário da semana e bônus da semana.

Gamificação opcional ([liga].ativa no organograma; desativada, a empresa funciona igual, sem aba Liga nem avaliação).

- **Curva:** XP acumulado para chegar ao nível n = 10·n·(n−1) (nível 2 com 20, 16 com 2.400, 36 com 12.600; teto 100).
- **XP do dia** = base objetiva (`xp_base`, calculada pelo código a partir das métricas do motor e do consumo) +
  ajuste do coordenador (`ajustar`, no máximo ±`teto_ajuste(base)`, sempre com nota). O dia nunca tira XP: o total
  do dia é no mínimo 0.
- **Patente:** nome por faixa de nível, de `[liga].patentes` (lista `[nível_mínimo, "nome"]`).
- **Bônus da semana:** na sexta, os `[liga].bonus_top` primeiros em XP da semana ganham 1 unidade do bônus (o 1º,
  funcionário da semana, ganha `[liga].bonus_primeiro`); cada unidade sobe 1 nível na hora. Nome e ícone vêm de
  `[liga].bonus_nome` e `[liga].bonus_icone`. Entrega idempotente; desclassificação com nota.
- **Conta por entrega** (`[liga] conta = "entregas"`): no lugar da base acima, o XP do dia sai do livro do RH
  (`rh.py`) e o ranking da semana só conta o que ela mediu. A curva, as patentes e o bônus são os mesmos.
- **Arquivos:** `dados/xp/AAAA-MM-DD.json` (um por dia avaliado), `dados/xp-semanas.json` (funcionários da semana) e
  `dados/xp-bonus.json` (bônus entregues e desclassificações).
"""

from __future__ import annotations

import json
import math
import os
import time
from datetime import date, datetime, timedelta

import rh_fora
import sistema

rh = rh_fora.modulo()
NIVEL_MAX = 100

LIGA_PADRAO = {
    'ativa': True,
    'patentes': [[1, 'Estagiário'], [10, 'Júnior'], [20, 'Pleno'], [35, 'Sênior'], [50, 'Especialista'], [70, 'Principal']],
    'bonus_nome': 'Destaque',
    'bonus_icone': '⭐',
    'bonus_top': 5,
    'bonus_primeiro': 2,
    'conta': '',                       # 'entregas': a conta por entrega do livro do RH
    'rotinas_de_card': [],             # as que não pagam sozinhas: quem paga é a entrega do card
    'rotinas_de_julgamento': [],       # as que pagam mais que uma rotina simples
}


def config(bruto: dict | None) -> dict:
    """[liga] do organograma com os padrões, validada (ValueError com o motivo)."""
    cfg = dict(LIGA_PADRAO, **(bruto or {}))
    cfg['ativa'] = bool(cfg['ativa'])
    pats = cfg['patentes']
    if not isinstance(pats, list) or not pats:
        raise ValueError('[liga] patentes: lista de [nível_mínimo, "nome"] não vazia')
    limpo = []
    for p in pats:
        if not (isinstance(p, (list, tuple)) and len(p) == 2 and isinstance(p[0], int) and str(p[1]).strip()):
            raise ValueError(f'[liga] patente inválida: {p!r} (use [nível_mínimo, "nome"])')
        if not 1 <= p[0] <= NIVEL_MAX:
            raise ValueError(f'[liga] patente {p[1]!r}: nível {p[0]} fora de 1..{NIVEL_MAX}')
        if limpo and p[0] <= limpo[-1][0]:
            raise ValueError('[liga] patentes em ordem crescente de nível, sem repetir')
        limpo.append([int(p[0]), str(p[1]).strip()])
    cfg['patentes'] = limpo
    for k in ('bonus_top', 'bonus_primeiro'):
        if not isinstance(cfg[k], int) or cfg[k] < 1:
            raise ValueError(f'[liga] {k} precisa ser inteiro ≥ 1')
    if cfg['conta'] not in ('', rh.CONTA):
        raise ValueError(f'[liga] conta {cfg["conta"]!r}: use "{rh.CONTA}" ou deixe sem o campo')
    cfg['bonus_nome'] = str(cfg['bonus_nome'] or 'Destaque')
    cfg['bonus_icone'] = str(cfg['bonus_icone'] or '')
    return cfg


def _cfg(org=None) -> dict:
    return getattr(org, 'liga', None) or config(None)


def patente(nv: int, patentes=None) -> dict:
    """Patente do nível (a maior faixa com nível_mínimo ≤ nv) e a próxima."""
    pats = patentes or LIGA_PADRAO['patentes']
    i = max([j for j, (de, _) in enumerate(pats) if de <= max(1, int(nv or 1))] or [0])
    prox = {'nome': pats[i + 1][1], 'nivel': pats[i + 1][0]} if i + 1 < len(pats) else None
    return {'nome': pats[i][1], 'nivel_min': pats[i][0], 'indice': i + 1, 'total': len(pats), 'proxima': prox}


# ------------------------------------------------------------------ curva de nível


def xp_para_nivel(n: int) -> int:
    """XP acumulado para chegar ao nível n."""
    n = max(1, min(NIVEL_MAX, int(n)))
    return 10 * n * (n - 1)


def nivel(xp: float) -> int:
    xp = max(0, xp or 0)
    n = int((1 + math.sqrt(1 + 0.4 * xp)) / 2)
    while n < NIVEL_MAX and xp_para_nivel(n + 1) <= xp:
        n += 1
    while n > 1 and xp_para_nivel(n) > xp:
        n -= 1
    return max(1, min(NIVEL_MAX, n))


def nivel_total(xp: float, bonus: int = 0) -> int:
    """Nível do funcionário: o do XP mais 1 por unidade de bônus ganha, até o teto."""
    return max(1, min(NIVEL_MAX, nivel(xp) + max(0, int(bonus or 0))))


def progresso(xp: float, bonus: int = 0) -> dict:
    """Nível e a barra: XP no início do nível do XP (`de`), no próximo (`ate`) e o % andado. `nivel` já soma o bônus
    (`nivel_xp` é só o do XP); a barra anda pelo XP, e o próximo nível do XP é o `nivel` + 1."""
    xp = int(max(0, xp or 0))
    n = nivel(xp)
    tot = nivel_total(xp, bonus)
    de = xp_para_nivel(n)
    base = {'nivel': tot, 'nivel_xp': n, 'bonus': max(0, int(bonus or 0)), 'xp': xp, 'de': de}
    if tot >= NIVEL_MAX:
        return dict(base, ate=de, pct=100.0)
    ate = xp_para_nivel(n + 1)
    return dict(base, ate=ate, pct=round(100 * (xp - de) / (ate - de), 1))


# ------------------------------------------------------------------ XP do dia
# métrica -> (rótulo, XP por unidade, teto do total da métrica ou None). As métricas vêm de Motor.metricas_xp();
# `tokens` vem do /api/consumo (dia avaliado).
PESOS = {
    'concluidas': ('tarefas de subagente concluídas', 5, 100),
    'avancos': ('cards avançados no Jira', 15, None),
    'entregas_hml': ('cards entregues em Hml/QA', 25, None),
    'prs_abertos': ('PRs abertos', 10, None),
    'prs_mergeados': ('PRs mergeados', 20, None),
    'criticas': ('rodadas de crítico feitas', 5, None),
    'criticos_limpos': ('crítico limpo na 1ª rodada (entrega verificada)', 10, None),
    'pontuais': ('atendimentos rápidos', 2, 20),
    'turnos': ('turnos de sessão entregues', 1, 15),
    'erros': ('erros de ferramenta', -1, -10),
    'retrabalho': ('retrabalho (rodada extra do crítico)', -5, None),
    'reprovacoes': ('reprovações do QA', -25, None),
}
MIN_POR_XP = 10       # tempo ativo: 1 XP a cada 10 min com ação
TETO_TEMPO = 48       # = 8 h
EFICIENCIA_MAX, EFICIENCIA_MIN = 15, -10


def entregas(m: dict) -> int:
    """Entregas objetivas do dia (para eficiência por token e por hora)."""
    return sum(int(m.get(k) or 0) for k in ('concluidas', 'avancos', 'prs_mergeados', 'criticas'))


def mediana_tok_entrega(metricas: dict[str, dict]) -> float | None:
    """Mediana de tokens por entrega entre quem entregou e gastou tokens no dia."""
    vals = sorted(m['tokens'] / entregas(m) for m in metricas.values() if entregas(m) > 0 and (m.get('tokens') or 0) > 0)
    if not vals:
        return None
    k = len(vals) // 2
    return vals[k] if len(vals) % 2 else (vals[k - 1] + vals[k]) / 2


def xp_base(m: dict, mediana: float | None = None) -> tuple[int, list[tuple[str, int]]]:
    """Base objetiva do XP de um funcionário no dia e o detalhe (rótulo, XP) de cada parcela. Nunca negativa."""
    det: list[tuple[str, int]] = []
    for k, (rot, peso, teto) in PESOS.items():
        n = int(m.get(k) or 0)
        if not n:
            continue
        v = n * peso
        if teto is not None:
            v = min(v, teto) if peso > 0 else max(v, teto)
        det.append((f'{rot}: {n}', v))
    minutos = int(m.get('minutos') or 0)
    if minutos >= MIN_POR_XP:
        det.append((f'tempo ativo: {minutos} min', min(TETO_TEMPO, minutos // MIN_POR_XP)))
    tok, ent = int(m.get('tokens') or 0), entregas(m)
    if mediana and tok > 0 and ent > 0:
        razao = mediana / (tok / ent)
        bonus = max(EFICIENCIA_MIN, min(EFICIENCIA_MAX, round(10 * math.log2(razao))))
        if bonus:
            det.append((f'eficiência de tokens: {round(tok / ent):,} por entrega (mediana {round(mediana):,})'.replace(',', '.'), bonus))
    return max(0, sum(v for _, v in det)), det


def teto_ajuste(base: int) -> int:
    """Quanto o coordenador pode tirar ou dar sobre a base: 25% dela, no mínimo 15 XP."""
    return max(15, round(0.25 * max(0, base or 0)))


def total_dia(item: dict) -> int:
    """O XP do dia. Na conta por entrega ele pode ser negativo: o defeito achado depois devolve parte do que a entrega deu."""
    v = int(item.get('base') or 0) + int(item.get('ajuste') or 0)
    return v if item.get('conta') else max(0, v)


def xp_na_semana(doc: dict, item: dict, so_conta: bool) -> int:
    """O XP de um dia para o ranking e o bônus da semana. Com `so_conta`, só o que a conta por entrega mediu: nem os dias de
    antes dela, nem o que já estava dado no dia em que ela começou."""
    v = item['total'] if 'total' in item else total_dia(item)
    if not so_conta:
        return v
    return v - int(item.get('antes') or 0) if doc.get('conta') == rh.CONTA else 0


def avaliador(org, fid: str) -> str:
    """Quem avalia: o coordenador do setor; o coordenador é avaliado pelo coordenador da sala base (a Diretoria) e
    este, pelo CEO."""
    f = org.funcionarios.get(fid)
    if not f:
        return 'ceo'
    coord = org.coordenador(f['setor'])
    if coord and coord != fid:
        return coord
    dire = org.coordenador(getattr(org, 'setor_base', None) or 'diretoria')
    return dire if dire and dire != fid else 'ceo'


def ajustar(doc: dict, fid: str, delta: int, nota: str, org) -> dict:
    """Ajuste do coordenador no dia (substitui o anterior). Recusa sem nota, acima do teto, funcionário sem base e, desde a conta
    por entrega, o dia dela: ali o XP só muda pelo grau, pelo resultado conferido ou por um registro desfeito."""
    if doc.get('conta') == rh.CONTA:
        raise ValueError(f'{doc.get("dia")} é da conta por entrega, que não tem ajuste à mão. O que muda o XP é o grau (`rh grau`), o resultado '
                         'conferido (`xp entrega`) ou um registro desfeito (`rh desfazer`), com motivo escrito')
    item = (doc.get('funcionarios') or {}).get(fid)
    if item is None:
        raise ValueError(f'{fid} não tem avaliação no dia {doc.get("dia")}: rode `xp avaliar` antes')
    if not str(nota or '').strip():
        raise ValueError('o ajuste precisa de uma nota curta de justificativa')
    teto = teto_ajuste(item.get('base') or 0)
    if abs(int(delta)) > teto:
        raise ValueError(f'ajuste {delta:+d} acima do teto ±{teto} (25% da base {item.get("base")}, mínimo 15)')
    item['ajuste'] = int(delta)
    item['nota'] = str(nota).strip()[:200]
    item['avaliador'] = avaliador(org, fid)
    item['ajustado_em'] = time.time()
    item['total'] = total_dia(item)
    return doc


# ------------------------------------------------------------------ semana e rankings


def semana_de(dia: str) -> tuple[str, str]:
    """Segunda e domingo da semana do dia (ISO)."""
    d = date.fromisoformat(dia)
    seg = d - timedelta(days=d.weekday())
    return seg.isoformat(), (seg + timedelta(days=6)).isoformat()


def semana_da_corrida(dia: str, nova: bool) -> tuple[str, str, str]:
    """(a segunda que dá nome à semana, o primeiro dia da corrida, o último). Na conta por entrega (`nova`) a corrida vai de sábado a
    sexta: o bônus sai na sexta, e o que se faz no fim de semana vale na corrida seguinte, em vez de não valer em nenhuma."""
    if not nova:
        de, ate = semana_de(dia)
        return de, de, ate
    d = date.fromisoformat(dia)
    sab = d - timedelta(days=(d.weekday() - 5) % 7)
    return (sab + timedelta(days=2)).isoformat(), sab.isoformat(), (sab + timedelta(days=6)).isoformat()


def da_conta_nova(docs, dia: str) -> bool:
    """A corrida em que `dia` cai já é da conta por entrega? É a partir da semana em que ela começou."""
    ini = min((d['dia'] for d in docs if d.get('conta') == rh.CONTA and d.get('dia')), default=None)
    return ini is not None and ini <= semana_da_corrida(dia, True)[2]


def _somar(docs, de: str | None = None, ate: str | None = None, so_conta: bool = False) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for doc in docs:
        dia = doc.get('dia', '')
        if (de and dia < de) or (ate and dia > ate):
            continue
        for fid, it in (doc.get('funcionarios') or {}).items():
            s = out.setdefault(fid, {'xp': 0, 'ajustes': 0, 'entregas': 0, 'tokens': 0, 'minutos': 0, 'dias': 0, 'setor': it.get('setor')})
            m = it.get('metricas') or {}
            s['xp'] += xp_na_semana(doc, it, so_conta)
            s['ajustes'] += int(it.get('ajuste') or 0)
            s['entregas'] += int(it.get('entregas') or 0) if doc.get('conta') else entregas(m)
            s['tokens'] += int(m.get('tokens') or 0)
            s['minutos'] += int(m.get('minutos') or 0)
            s['dias'] += 1
    return out


def da_semana(docs, dia: str, ate: str | None = None, bonus: dict | None = None) -> dict[str, dict]:
    """O que cada um fez na corrida da semana de `dia`, até `ate` (sem ele, até `dia`). Na conta por entrega entra também o que
    mudou na semana anterior depois de o bônus dela sair (a sexta à noite), que senão não valeria em corrida nenhuma."""
    docs = list(docs)
    nova = da_conta_nova(docs, dia)
    chave, ini, _ = semana_da_corrida(dia, nova)
    out = _somar(docs, ini, ate or dia, nova)
    antes = (date.fromisoformat(chave) - timedelta(days=7)).isoformat()
    contado = (semana_entregue(bonus or {}, antes) or {}).get('contado')
    if contado is not None:
        _, de0, ate0 = semana_da_corrida(antes, True)
        agora = _somar(docs, de0, ate0, True)
        for fid in {*agora, *contado}:
            sobra = agora.get(fid, {}).get('xp', 0) - int(contado.get(fid) or 0)
            if sobra:
                vazio = {'xp': 0, 'ajustes': 0, 'entregas': 0, 'tokens': 0, 'minutos': 0, 'dias': 0, 'setor': agora.get(fid, {}).get('setor')}
                out.setdefault(fid, vazio)['xp'] += sobra
    return out


def corrida_semana(docs: list[dict], dia: str, desclassificados=(), bonus: dict | None = None) -> list[dict]:
    """A corrida da semana (até o dia) por XP; empate → maior soma de ajustes dos coordenadores → id.
    Quem não fez XP ou foi desclassificado na semana fica de fora."""
    fora = set(desclassificados or ())
    cands = sorted(((v['xp'], v['ajustes'], fid, v['setor']) for fid, v in da_semana(docs, dia, bonus=bonus).items() if v['xp'] > 0 and fid not in fora),
                   key=lambda x: (-x[0], -x[1], x[2]))
    return [{'funcionario': c[2], 'setor': c[3], 'xp': c[0], 'ajustes': c[1]} for c in cands]


def eleger_semana(docs: list[dict], dia: str, desclassificados=(), bonus: dict | None = None) -> dict | None:
    """Funcionário da semana: mais XP na corrida da semana até o dia; empate → maior soma de ajustes dos coordenadores.
    Desclassificado da semana não é eleito."""
    cands = corrida_semana(docs, dia, desclassificados, bonus)
    if not cands:
        return None
    c = cands[0]
    return {'funcionario': c['funcionario'], 'setor': c['setor'], 'xp': c['xp'], 'ajustes': c['ajustes'],
            'de': semana_da_corrida(dia, da_conta_nova(docs, dia))[0], 'ate': dia,
            'vice': [{'funcionario': x['funcionario'], 'xp': x['xp']} for x in cands[1:3]]}


def rankings(docs: list[dict], org, dia: str, semanas: list[dict] | None = None, bonus: dict | None = None,
             livro=None) -> dict:
    """Os três rankings (funcionários, setores, eficiência dos setores), o funcionário da semana e o bônus."""
    cfg = _cfg(org)
    de, ini, ate = semana_da_corrida(dia, da_conta_nova(docs, dia))
    sem, tot = da_semana(docs, dia, ate, bonus), _somar(docs)
    nome = lambda fid: (org.funcionarios.get(fid) or {}).get('nome', fid)
    bpf = bonus_por_func(bonus or {})
    nv = lambda fid: nivel_total(tot.get(fid, {}).get('xp', 0), bpf.get(fid, 0))

    def lista(d):
        return sorted(({'id': k, 'nome': nome(k), 'setor': v['setor'], 'xp': v['xp'], 'ajustes': v['ajustes'],
                        'nivel': nv(k), 'patente': patente(nv(k), cfg['patentes'])['nome'], 'bonus': bpf.get(k, 0)}
                       for k, v in d.items() if k in org.funcionarios),
                      key=lambda x: (-x['xp'], -x['ajustes'], x['id']))      # o empate da `corrida_semana`: o 1º da lista é o do prêmio
    setores = []
    for sid, s in org.setores.items():
        membros = s['funcionarios']
        xs = sum(sem.get(f, {}).get('xp', 0) for f in membros)
        xt = sum(tot.get(f, {}).get('xp', 0) for f in membros)
        ent = sum(sem.get(f, {}).get('entregas', 0) for f in membros)
        tok = sum(sem.get(f, {}).get('tokens', 0) for f in membros)
        mins = sum(sem.get(f, {}).get('minutos', 0) for f in membros)
        niveis = [nv(f) for f in membros] or [1]
        setores.append({'id': sid, 'nome': s['nome'], 'icone': s.get('icone', ''), 'cor': s.get('cor'),
                        'coordenador': s.get('coordenador'),
                        'xp_semana': xs, 'xp_total': xt, 'xp_por_pessoa': round(xs / max(1, len(membros))),
                        'nivel_medio': round(sum(niveis) / len(niveis), 1), 'pessoas': len(membros),
                        'entregas': ent, 'tokens': tok, 'horas': round(mins / 60, 1),
                        'entregas_por_mtok': round(ent / (tok / 1e6), 2) if tok else None,
                        'entregas_por_hora': round(ent / (mins / 60), 2) if mins >= 30 else None})
    efic = sorted((s for s in setores if s['entregas'] and s['tokens']),
                  key=lambda s: (-(s['entregas_por_mtok'] or 0), -(s['entregas_por_hora'] or 0)))
    semanas = semanas or []
    atual = next((s for s in reversed(semanas) if s.get('destaque_ate', 0) > time.time()), None)
    return {
        'ativa': cfg['ativa'], 'patentes': cfg['patentes'],
        'dia': dia, 'semana': {'de': ini, 'ate': ate, 'atual': atual, 'historico': semanas[-10:],
                               'parcial': eleger_semana(docs, dia, fora_do_bonus(bonus or {}, de, livro), bonus)},
        'bonus': dict(previa_bonus(docs, dia, bonus or {}, org, livro), nome=cfg['bonus_nome'], icone=cfg['bonus_icone'],
                      top_n=cfg['bonus_top'], primeiro=cfg['bonus_primeiro'],
                      historico=[_resumo_semana(s, nome) for s in (bonus or {}).get('semanas', [])[-10:]]),
        'funcionarios_semana': lista(sem), 'funcionarios_total': lista(tot),
        'setores': sorted(setores, key=lambda s: (-s['xp_semana'], -s['xp_total'], s['nome'])),
        'eficiencia': efic,
        'curva': {'formula': '10·n·(n−1)', 'exemplos': {n: xp_para_nivel(n) for n in (2, 5, 10, 16, 20, 36, 50, 100)}},
        'pesos': {k: {'rotulo': r, 'xp': p, 'teto': t} for k, (r, p, t) in PESOS.items()},
        'conta': rh.tabela(cfg) if livro is not None and livro.inicio else None,
        'rh': rh.resumo(org, livro) if cfg['conta'] and (rh.FORA or livro is not None and (livro.inicio or livro.problemas())) else None,
        'dias': sorted(d['dia'] for d in docs),
    }


# ------------------------------------------------------------------ arquivos


def pasta(dados: str) -> str:
    return os.path.join(dados, 'xp')


def carregar(dados: str) -> dict[str, dict]:
    """Todos os dias avaliados: dia -> doc."""
    out = {}
    p = pasta(dados)
    try:
        nomes = sorted(os.listdir(p))
    except OSError:
        return out
    for n in nomes:
        if not (n.endswith('.json') and len(n) == 15):
            continue
        try:
            with open(os.path.join(p, n), encoding='utf-8') as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get('dia'):
            out[doc['dia']] = doc
    return out


def _gravar_json(caminho: str, obj):
    os.makedirs(os.path.dirname(caminho), mode=0o700, exist_ok=True)
    tmp = caminho + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    sistema.trocar(tmp, caminho)


def salvar_dia(dados: str, doc: dict):
    _gravar_json(os.path.join(pasta(dados), f'{doc["dia"]}.json'), doc)


def carregar_semanas(dados: str) -> list[dict]:
    try:
        with open(os.path.join(dados, 'xp-semanas.json'), encoding='utf-8') as fh:
            return (json.load(fh) or {}).get('semanas') or []
    except (OSError, ValueError):
        return []


def salvar_semana(dados: str, item: dict) -> list[dict]:
    """Grava o eleito da semana (substitui o da mesma semana)."""
    sems = [s for s in carregar_semanas(dados) if s.get('de') != item.get('de')]
    sems.append(item)
    sems.sort(key=lambda s: s.get('de', ''))
    _gravar_json(os.path.join(dados, 'xp-semanas.json'), {'semanas': sems})
    return sems


def destaque_ate(dia: str) -> float:
    """O destaque fica até o fechamento da sexta seguinte (18h)."""
    d = date.fromisoformat(dia)
    prox = d + timedelta(days=(4 - d.weekday()) % 7 or 7)
    return datetime(prox.year, prox.month, prox.day, 18, 0).timestamp()


def montar_dia(dia: str, metricas: dict[str, dict], org, origem: str = 'fechamento', anterior: dict | None = None) -> dict:
    """Doc do dia a partir das métricas (motor + tokens). Mantém o ajuste e a nota já dados naquele dia."""
    med = mediana_tok_entrega(metricas)
    funcs = {}
    antes = (anterior or {}).get('funcionarios') or {}
    for fid, m in sorted(metricas.items()):
        if fid not in org.funcionarios:
            continue                      # freela não sobe de nível: é temporário
        base, det = xp_base(m, med)
        a = antes.get(fid) or {}
        item = {'setor': org.funcionarios[fid]['setor'], 'metricas': m, 'base': base, 'detalhe': det,
                'ajuste': int(a.get('ajuste') or 0), 'nota': a.get('nota', ''), 'avaliador': avaliador(org, fid),
                'teto_ajuste': teto_ajuste(base)}
        if abs(item['ajuste']) > item['teto_ajuste']:            # base caiu depois do ajuste: corta no teto
            item['ajuste'] = item['teto_ajuste'] * (1 if item['ajuste'] > 0 else -1)
        item['total'] = total_dia(item)
        funcs[fid] = item
    doc = {'dia': dia, 'gerado': time.time(), 'origem': origem, 'mediana_tok_entrega': med, 'funcionarios': funcs}
    if (anterior or {}).get('correcoes'):          # o que já se corrigiu à mão no registro, de quem e por quê
        doc['correcoes'] = anterior['correcoes']
    return doc


# ------------------------------------------------------------------ a conta por entrega


def montar_dia_por_entrega(dia: str, metricas: dict[str, dict], org, livro, origem: str = 'fechamento',
                           anterior: dict | None = None, docs: dict[str, dict] | None = None, hoje: bool = False) -> dict:
    """Doc do dia pelo livro do RH: as entregas de cada um, a rotina sem card e, para quem coordena, metade da média do setor.
    `antes`: o XP que já estava dado naquele dia pela conta anterior (só no dia em que esta começou), que fica como está.
    `docs`: os outros dias da semana, de onde a média tira o que já foi dado. `quadro`: quem coordenava cada setor e quantas vagas ele
    tinha naquele dia; o dia que passou o guarda, para uma troca no time de hoje não mexer no XP de ontem (`hoje` o refaz)."""
    cfg, ini = _cfg(org), semana_da_corrida(dia, True)[1]
    ontem = (date.fromisoformat(dia) - timedelta(days=1)).isoformat()
    ja, antiga = (anterior or {}).get('funcionarios') or {}, (anterior or {}).get('conta') != rh.CONTA
    do_livro = livro.por_dia.get(dia, {})
    quadro = dict({sid: list(rh.quadro_do_setor(org, sid)) for sid in org.setores}, **({} if hoje else (anterior or {}).get('quadro') or {}))
    daqui = {'dia': dia, 'quadro': quadro, 'funcionarios': {f: {'metricas': m} for f, m in metricas.items()}}
    com_hoje = dict(docs or {}, **{dia: daqui})
    parte = {}
    for sid, (coord, _) in quadro.items():
        agora, antes = livro.parte_do_setor(org, sid, ini, dia, com_hoje), livro.parte_do_setor(org, sid, ini, ontem, com_hoje) if ini < dia else {'xp': 0}
        if coord and agora['xp'] != antes['xp']:
            parte[coord] = (agora['xp'] - antes['xp'], agora)
    funcs = {}
    for fid in sorted({*metricas, *do_livro, *parte, *ja}):
        if fid not in org.funcionarios:
            continue                      # freela não sobe de nível: é temporário
        m, a = metricas.get(fid) or {}, ja.get(fid) or {}
        det = [(rot, xp) for rot, xp, _ in do_livro.get(fid, [])]
        rotina = rh.xp_da_rotina(m)
        if rotina:
            det.append(rotina)
        if fid in parte:
            p = parte[fid][1]
            det.append((f'metade da média do setor na semana ({p["media"]:g} XP por pessoa, {p["rotina"]:g} deles de rotina)', parte[fid][0]))
        antes = (a['total'] if 'total' in a else total_dia(a)) if antiga and a else int(a.get('antes') or 0)
        if antes:
            det.append(('já dado neste dia, antes da conta por entrega', antes))
        base = sum(v for _, v in det)
        item = {'setor': org.funcionarios[fid]['setor'], 'metricas': m, 'conta': rh.CONTA, 'base': base, 'detalhe': det,
                'antes': antes, 'entregas': len({c for _, _, c in do_livro.get(fid, [])
                                                  if (fid, c) in livro.entregas and rh.dia_de(livro.entregas[(fid, c)]['desde']) == dia}),
                'ajuste': 0, 'nota': '', 'avaliador': avaliador(org, fid), 'teto_ajuste': 0}      # não há ajuste à mão nesta conta
        item['total'] = total_dia(item)
        funcs[fid] = item
    doc = {'dia': dia, 'gerado': time.time(), 'origem': origem, 'conta': rh.CONTA, 'quadro': quadro, 'mediana_tok_entrega': None,
           'funcionarios': funcs}
    if (anterior or {}).get('correcoes'):
        doc['correcoes'] = anterior['correcoes']
    return doc


def completar(docs: dict[str, dict], org, livro, hoje: str | None = None, metricas: dict | None = None) -> dict[str, dict]:
    """Os dias avaliados com o que o livro do RH diz agora: desde o começo da conta por entrega, cada dia é refeito dele, com as
    métricas e o ajuste que o registro do dia guardou (`metricas`: as de `hoje`, ainda sem registro). Assim uma entrega nunca
    se perde porque o dia não foi fechado, nem fica de fora porque veio depois do fechamento."""
    if livro is None or not livro.inicio:
        return docs
    ini = rh.dia_de(livro.inicio)
    dias = {d for d in (ini, hoje, *docs, *livro.por_dia, *livro.revisto_por_dia, *livro.falhas_por_dia) if d and d >= ini}
    out = dict(docs)
    for d in sorted(dias):
        a = docs.get(d)
        m = metricas if d == hoje and metricas is not None else \
            {f: it.get('metricas') or {} for f, it in ((a or {}).get('funcionarios') or {}).items()}
        out[d] = montar_dia_por_entrega(d, m, org, livro, (a or {}).get('origem', 'livro'), a, out, d == hoje)
    return out


def fora_do_bonus(bonus: dict, de: str, livro=None) -> set:
    """Quem está fora do bônus da semana que começa em `de`: os desclassificados e, na conta por entrega, quem teve portão pulado
    ou resultado inflado. Cada um pesa uma vez, no primeiro bônus que sai depois do registro: o achado na sexta à noite pesa no da
    semana seguinte, e o que já foi entregue não muda."""
    fora = desclassificados(bonus, de)
    if livro is None:
        return fora
    este = semana_entregue(bonus, de)
    anterior = max((s['entregue_em'] for s in bonus.get('semanas') or [] if s['de'] < de), default=0.0)
    return fora | livro.pularam(anterior, este['entregue_em'] if este else math.inf)


# ------------------------------------------------------------------ bônus da semana
# Na sexta, junto com o `xp semana`, os `bonus_top` primeiros em XP da semana ganham 1 unidade do bônus (o 1º, que é o
# funcionário da semana, ganha `bonus_primeiro`); cada unidade sobe 1 nível na hora (soma ao nível do XP) e a patente
# acompanha. O ranking da semana continua por XP. Gate pulado, erro escondido ou resultado inflado: `xp desclassificar`
# (com nota) tira o funcionário do bônus daquela semana (o próximo entra); depois da entrega, revoga o bônus dele.
# Arquivo: `dados/xp-bonus.json`.


def carregar_bonus(dados: str) -> dict:
    try:
        with open(os.path.join(dados, 'xp-bonus.json'), encoding='utf-8') as fh:
            b = json.load(fh) or {}
    except (OSError, ValueError):
        b = {}
    b.setdefault('semanas', [])
    b.setdefault('desclassificacoes', [])
    return b


def salvar_bonus(dados: str, bonus: dict):
    _gravar_json(os.path.join(dados, 'xp-bonus.json'), bonus)


def desclassificados(bonus: dict, de: str) -> set:
    """Quem está fora do bônus da semana que começa em `de`."""
    return {d['funcionario'] for d in bonus.get('desclassificacoes') or [] if d.get('de') == de}


def desclassificar(bonus: dict, fid: str, dia: str, nota: str, org, por: str | None = None) -> dict:
    """Tira `fid` do bônus da semana de `dia` (gate pulado, erro escondido, resultado inflado). Nota obrigatória.
    Se a semana já foi entregue, revoga o bônus dele (o próximo não entra depois da entrega)."""
    if fid not in org.funcionarios:
        raise ValueError(f'{fid} não é funcionário')
    if not str(nota or '').strip():
        raise ValueError('a desclassificação precisa de uma nota (o que foi pulado, escondido ou inflado)')
    de = semana_da_corrida(dia, rh.ligada(org))[0]
    item = {'funcionario': fid, 'de': de, 'dia': dia, 'nota': str(nota).strip()[:300],
            'por': por or avaliador(org, fid), 'em': time.time()}
    lst = [d for d in bonus.setdefault('desclassificacoes', []) if not (d.get('funcionario') == fid and d.get('de') == de)]
    lst.append(item)
    bonus['desclassificacoes'] = lst
    for s in bonus.setdefault('semanas', []):
        if s.get('de') != de:
            continue
        for g in s.get('ganhadores') or []:
            if g['funcionario'] == fid and g.get('bonus'):
                g['revogado'] = {'bonus': g['bonus'], 'nota': item['nota'], 'em': item['em']}
                g['bonus'] = 0
    return item


def bonus_por_func(bonus: dict) -> dict[str, int]:
    out: dict[str, int] = {}
    for s in bonus.get('semanas') or []:
        for g in s.get('ganhadores') or []:
            if g.get('bonus'):
                out[g['funcionario']] = out.get(g['funcionario'], 0) + int(g['bonus'])
    return out


def historico_bonus(bonus: dict, fid: str) -> list[dict]:
    return [{'de': s['de'], 'ate': s['ate'], 'posicao': g['posicao'], 'bonus': g['bonus'], 'xp': g['xp']}
            for s in bonus.get('semanas') or [] for g in s.get('ganhadores') or [] if g['funcionario'] == fid and g.get('bonus')]


def _premiar(corrida: list[dict], cfg: dict) -> list[dict]:
    return [dict(c, posicao=i + 1, bonus=cfg['bonus_primeiro'] if i == 0 else 1)
            for i, c in enumerate(corrida[:cfg['bonus_top']])]


def semana_entregue(bonus: dict, de: str) -> dict | None:
    return next((s for s in bonus.get('semanas') or [] if s.get('de') == de), None)


def previa_bonus(docs: list[dict], dia: str, bonus: dict, org=None, livro=None) -> dict:
    """Quem leva o bônus se a semana fechasse agora, a corrida e quanto falta ao primeiro de fora para entrar."""
    cfg = _cfg(org)
    top_n = cfg['bonus_top']
    de, ini, _ = semana_da_corrida(dia, da_conta_nova(docs, dia))
    fora = fora_do_bonus(bonus, de, livro)
    corrida = corrida_semana(docs, dia, fora, bonus)
    nome = (lambda f: (org.funcionarios.get(f) or {}).get('nome', f)) if org else (lambda f: f)
    top = [dict(g, nome=nome(g['funcionario'])) for g in _premiar(corrida, cfg)]
    proximo = dict(corrida[top_n], nome=nome(corrida[top_n]['funcionario'])) if len(corrida) > top_n else None
    falta = corrida[top_n - 1]['xp'] - proximo['xp'] + 1 if proximo else None
    return {'de': de, 'ini': ini, 'ate': dia, 'top': top, 'proximo': proximo, 'falta_proximo': falta,
            'corrida': [dict(c, nome=nome(c['funcionario'])) for c in corrida[:10]],
            'desclassificados': [dict(d, nome=nome(d['funcionario'])) for d in bonus.get('desclassificacoes') or []
                                 if d.get('de') == de],
            'entregue': semana_entregue(bonus, de)}


def entregar_bonus(bonus: dict, docs: list[dict], dia: str, org, agora: float | None = None,
                   livro=None) -> tuple[dict | None, bool]:
    """Entrega o bônus da semana de `dia` aos `bonus_top` primeiros (o 1º com `bonus_primeiro`). Idempotente: semana
    já entregue devolve o registro dela e False. Grava nível e patente antes/depois de cada ganhador."""
    cfg = _cfg(org)
    nova = da_conta_nova(docs, dia)
    de, ini, ate = semana_da_corrida(dia, nova)
    ja = semana_entregue(bonus, de)
    if ja:
        return ja, False
    corrida = corrida_semana(docs, dia, fora_do_bonus(bonus, de, livro), bonus)
    if not corrida:
        return None, False
    tot = {fid: v['xp'] for fid, v in _somar(docs, ate=dia).items()}
    antes = bonus_por_func(bonus)
    ganh = []
    for g in _premiar(corrida, cfg):
        fid = g['funcionario']
        f = org.funcionarios.get(fid) or {}
        n0 = nivel_total(tot.get(fid, 0), antes.get(fid, 0))
        n1 = nivel_total(tot.get(fid, 0), antes.get(fid, 0) + g['bonus'])
        p0, p1 = patente(n0, cfg['patentes'])['nome'], patente(n1, cfg['patentes'])['nome']
        ganh.append(dict(g, nome=f.get('nome', fid), nivel_antes=n0, nivel_depois=n1, patente_antes=p0,
                         patente_depois=p1, subiu_patente=p0 != p1))
    top_n = cfg['bonus_top']
    proximo = corrida[top_n] if len(corrida) > top_n else None
    rec = {'de': de, 'ate': dia, 'entregue_em': agora or time.time(), 'destaque_ate': destaque_ate(dia),
           'ganhadores': ganh, 'proximo': proximo,
           'desclassificados': [d for d in bonus.get('desclassificacoes') or [] if d.get('de') == de]}
    if nova:                         # o que a corrida já contou de cada um: o resto da sexta vale na próxima (`da_semana`)
        rec['contado'] = {fid: v['xp'] for fid, v in _somar(docs, ini, ate, True).items() if v['xp']}
    bonus.setdefault('semanas', []).append(rec)
    bonus['semanas'].sort(key=lambda s: s.get('de', ''))
    return rec, True


def linha_passagem(rec: dict | None, org=None) -> str:
    """A linha da passagem de sexta: "<bônus>: <ganhadores> (o 1º com N)"."""
    cfg = _cfg(org)
    if not rec or not rec.get('ganhadores'):
        return f'{cfg["bonus_nome"]}: ninguém fez XP nesta semana'
    return f'{cfg["bonus_nome"]}: {", ".join(g["nome"] for g in rec["ganhadores"])} (o 1º com {cfg["bonus_primeiro"]})'


def _resumo_semana(s: dict, nome) -> dict:
    return {'de': s['de'], 'ate': s['ate'], 'ganhadores': [{'funcionario': g['funcionario'], 'nome': nome(g['funcionario']),
            'bonus': g['bonus'], 'posicao': g['posicao'], 'subiu_patente': g.get('subiu_patente'),
            'patente_depois': g.get('patente_depois')}
            for g in s.get('ganhadores') or []]}

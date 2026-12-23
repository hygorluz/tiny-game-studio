#!/usr/bin/env python3
"""UserPromptSubmit: prompt que cita um card do rastreador (chave de `[rastreador].chaves` ou link de
`[rastreador].url_card`) passa pela skill `tarefa`. Sem chaves configuradas, o hook não faz nada. Conta só o que o
usuário digitou: a mensagem de um subagente e o aviso do sistema que citam um card não pedem nada.
O aviso é o padrão abaixo, ou `[rastreador].aviso_tarefa` do organograma (com `{cards}` onde entram as chaves).

Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/) e EMPRESA_CONFIG (padrão: <EMPRESA_HOME>/organograma.toml).
"""

import importlib.util
import json
import os
import re
import sys

HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME')
                                          or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')


def _rastreador(caminho):
    """`[rastreador]` da configuração da casa (painel/config.py); {} se ela não se lê."""
    try:
        pasta = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if pasta not in sys.path:
            sys.path.insert(0, pasta)
        import config
        return config.ler(caminho).get('rastreador') or {}
    except Exception:  # noqa: BLE001
        return {}


def regex_gate(caminho=CONFIG):
    """Regex das chaves do rastreador e do link do card; None sem chaves (o gate fica desligado)."""
    r = _rastreador(caminho)
    chaves = [str(k).strip().upper() for k in r.get('chaves') or [] if str(k).strip() and str(k).strip().upper() != 'INT']
    if not chaves:
        return None
    partes = [r'\b(?:' + '|'.join(re.escape(k) for k in chaves) + r')-\d+\b']
    url = str(r.get('url_card') or '')
    if '{chave}' in url:
        partes.append(re.escape(url.split('{chave}')[0]) + r'[A-Z][A-Z0-9]+-\d+')
    return re.compile('|'.join(partes), re.IGNORECASE)


AVISO_PADRAO = ('Regra da empresa: este pedido cita card do rastreador ({cards}). '
                'Todo trabalho de card passa pela skill `tarefa`. '
                'Se ela ainda não foi carregada nesta sessão para este card, invoque-a (Skill "tarefa") '
                'antes de agir, e siga a rotina — inclusive a parte de retomar uma tarefa em andamento para '
                'pedidos no meio do fluxo (deploy, validação, análise de log, revisão de PR).')


def aviso(cards, caminho=CONFIG):
    """O texto que a sessão recebe: `[rastreador].aviso_tarefa` do organograma, senão o padrão do kit."""
    modelo = str(_rastreador(caminho).get('aviso_tarefa') or '')
    return (modelo or AVISO_PADRAO).replace('{cards}', ', '.join(cards))


def digitado(prompt):
    """Só o que o usuário digitou, pela função do gancho que registra: card citado por um subagente ou por um aviso não é
    pedido dele. Sem o arquivo do outro gancho, vale o prompt inteiro."""
    try:
        spec = importlib.util.spec_from_file_location(
            'empresa_registrar', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'empresa-registrar.py'))
        reg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reg)
        return reg.sem_envelopes(prompt)
    except Exception:  # noqa: BLE001 — o hook nunca pode atrapalhar a sessão
        return prompt


def main():
    try:
        prompt = json.load(sys.stdin).get('prompt', '')
    except (json.JSONDecodeError, AttributeError):
        sys.exit(0)
    card = regex_gate()
    if card is None or not card.search(prompt) or prompt.lstrip().startswith('/tarefa'):
        sys.exit(0)
    prompt = digitado(prompt)
    if not card.search(prompt):
        sys.exit(0)
    cards = sorted({m.group(0).rsplit('/', 1)[-1].upper() for m in card.finditer(prompt)})
    print(json.dumps({
        'hookSpecificOutput': {
            'hookEventName': 'UserPromptSubmit',
            'additionalContext': aviso(cards),
        }
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""SessionStart (síncrono): devolve à sessão o ponto de retomada do card em que ela está.

Lê o JSON do gancho pela entrada padrão (`session_id`, `source`: startup, resume, clear ou compact). Se o painel sabe em
qual card a sessão está e esse card tem ponto de retomada (`bin/estudio retomada <chave>`), devolve o ponto. Senão,
lista os pontos gravados mais recentes, uma linha cada. Sem nenhum ponto, não imprime nada.

Sai sempre com 0 e engole qualquer erro próprio: um gancho quebrado não pode atrapalhar o início de uma sessão. A
consulta ao painel (127.0.0.1:EMPRESA_PORTA) desiste em `retomada.PRAZO_PAINEL` segundos, que cabem no tempo que o
settings.json dá a este gancho; com o painel fora do ar, a conexão é recusada na hora e ninguém espera.

Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/), EMPRESA_DADOS (padrão: <EMPRESA_HOME>/dados), EMPRESA_PORTA.
"""

import json
import os
import sys

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
sys.path.insert(0, PAINEL)
import casa  # noqa: E402

DADOS = casa.pasta_de_dados(HOME, os.path.dirname(PAINEL))      # num worktree, a da pasta principal
PORTA = os.environ.get('EMPRESA_PORTA', '8765')


def main():
    try:
        import retomada
        if not os.path.isdir(retomada.pasta(DADOS)):        # ninguém gravou ponto nenhum: nem pergunta ao painel
            return
        try:
            h = json.loads(sys.stdin.read() or '{}')
        except ValueError:
            h = {}
        sid = str(h.get('session_id') or '') if isinstance(h, dict) else ''
        saida = retomada.saida_do_gancho(retomada.contexto(DADOS, retomada.card_da_sessao(sid, PORTA)))
        if saida:
            print(saida)
    except Exception:  # noqa: BLE001 — o gancho nunca pode atrapalhar a sessão
        pass


if __name__ == '__main__':
    main()
    sys.exit(0)

#!/usr/bin/env python3
"""StopFailure (síncrono): o subagente que um erro da API derrubou solta as travas dele e deixa o ponto de retomada
(a regra está em painel/queda.py). O erro da sessão principal não solta nada: quem a abriu continua nela.

Sai sempre com 0, sem imprimir nada, e engole qualquer erro próprio. Ambiente: EMPRESA_HOME, EMPRESA_CONFIG e
EMPRESA_DADOS, como os outros ganchos.
"""

import json
import os
import sys

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
sys.path.insert(0, PAINEL)
import casa  # noqa: E402

DADOS = casa.pasta_de_dados(HOME, os.path.dirname(PAINEL))      # num worktree, a da pasta principal: as travas e a retomada
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')


def main():
    try:
        h = json.loads(sys.stdin.read() or '{}')
        if not isinstance(h, dict) or not h.get('agent_id'):
            return
        import queda
        queda.processar(h, DADOS, HOME, CONFIG)
    except Exception:  # noqa: BLE001 — o gancho nunca pode atrapalhar a sessão
        pass


if __name__ == '__main__':
    main()
    sys.exit(0)

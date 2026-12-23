#!/usr/bin/env python3
"""SubagentStop e PreToolUse do SubagentHandback: guarda as lições do subagente e cobra uma vez o worker de card que as esqueceu
(a regra está em painel/licoes.py).

Sai sempre com 0 e engole qualquer erro próprio: com defeito aqui, o relatório passa. Ambiente: EMPRESA_HOME,
EMPRESA_CONFIG e EMPRESA_DADOS, como os outros ganchos.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    try:
        h = json.loads(sys.stdin.read() or '{}')
        import licoes
        resposta = licoes.gancho(h) if isinstance(h, dict) else None
        if resposta:
            print(json.dumps(resposta, ensure_ascii=False))
    except Exception:  # noqa: BLE001 — o gancho nunca pode atrapalhar a sessão
        pass


if __name__ == '__main__':
    main()
    sys.exit(0)

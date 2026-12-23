#!/usr/bin/env python3
"""PreToolUse (Bash e o terminal do app): publicar é do dono.

Recusa `butler push`, `gh release create`, `steamcmd` e os scripts de publicar dos jogos sem a liberação dele para
aquele jogo e aquela versão, e recusa o próprio `bin/estudio liberar` vindo de uma sessão. O argumento opcional é a
chave do jogo (o `.claude/settings.json` de cada jogo o passa). A lógica e o comando dele estão em
`painel/liberacao.py`.

Depois dela, a trava do crítico (`painel/critico.py`): o merge e o push na main de um jogo pedem o laudo aprovado. Se ela
falha por defeito próprio, o comando que parece merge ou push é recusado com o erro escrito, porque o que não se conferiu
não conta como aprovado; os outros seguem.

Recusa = código de saída 2 com o motivo na saída de erro (o contrato do PreToolUse do Claude Code).
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import liberacao  # noqa: E402


def do_critico(h: dict) -> int:
    try:
        import critico
        return critico.main_gancho(h)
    except Exception as e:  # noqa: BLE001
        cmd, cwd = liberacao.comando_do_evento(h) or ('', '')
        if not re.search(r'\b(?:git|gh)\b[^;&|\n]*\b(?:push|merge|pull)\b', cmd):
            return 0
        erro = ' '.join(f'{type(e).__name__}: {e}'.split())[:200]
        na_casa = liberacao.jogo_da_pasta(cwd, {'casa': liberacao.PRINCIPAL}) and not re.search(r'\bcd\b|\s-C\b', cmd)
        print(f'defeito do próprio gancho do crítico ({erro}): não é falta de laudo, é que nada foi conferido. Registre a falha para a '
              'Engenharia Interna e siga com outro card; o conserto, feito no repositório do estúdio, passa se rodar da pasta dele, sem '
              'cd nem -C.', file=sys.stderr)
        return 1 if na_casa else 2                          # 1: o Claude Code mostra o erro e o comando segue


if __name__ == '__main__':
    try:
        evento = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        sys.exit(0)
    sys.exit(liberacao.main_gancho(sys.argv[1:], evento) or do_critico(evento))

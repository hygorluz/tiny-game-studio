"""O rh.py que não abre não derruba a casa: o motor, a liga, o servidor, os comandos e o gancho o pedem a `modulo`.

Sem o arquivo, ou com ele quebrado (um merge pela metade), vem no lugar um módulo que desliga a conta por entrega: os dias já
gravados ficam na tela como estão, nada se grava no livro do RH nem na conta antiga, e o aviso diz o que houve.
"""

from __future__ import annotations

import os
import types

NOMES = ('CONTA', 'FORA', 'ligada', 'ler', 'do_organograma', 'resumo')


def modulo():
    """O módulo do RH ou o que fica no lugar dele: neste, `FORA` diz por que o rh.py não abriu (no de verdade, é vazio)."""
    try:
        import rh
        if all(hasattr(rh, n) for n in NOMES):
            return rh
        raise ImportError('o arquivo está vazio ou incompleto')
    except Exception as exc:  # noqa: BLE001  (qualquer erro do arquivo: o resto da casa segue)
        motivo = f'rh.py não abriu ({type(exc).__name__}: {exc})'[:200] + ': a conta por entrega está parada'
    fora = types.ModuleType('rh')
    fora.FORA, fora.CONTA = motivo, 'entregas'
    fora.ligada = lambda org: False
    fora.ler = lambda dados: None
    fora.caminho = lambda dados: os.path.join(dados, 'rh.jsonl')
    fora.do_organograma = lambda d, dados: dict(d, avisos_do_rh=[motivo]) if (d.get('liga') or {}).get('conta') == fora.CONTA else d
    fora.resumo = lambda org, livro, **_: {'inicio': None, 'avisos': [motivo], 'decisoes': [], 'situacoes': [], 'vagas': []}
    return fora

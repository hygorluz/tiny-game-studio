"""O gancho que leva à sessão o que foi digitado no painel está ligado no `.claude/settings.json` do estúdio.

Rode da raiz: python3 -m unittest discover -s painel/tests
"""

import json
import os
import re
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ganchos():
    with open(os.path.join(RAIZ, '.claude', 'settings.json'), encoding='utf-8') as fh:
        return json.load(fh)['hooks']


class TestGanchoDaRespostaLigado(unittest.TestCase):
    def test_o_stop_registra_e_leva_a_resposta_do_painel_a_sessao(self):
        por = {h['command'].split()[-1]: h for bloco in ganchos()['Stop'] for h in bloco['hooks']}
        self.assertEqual(set(por), {'registrar', 'resposta'})
        self.assertTrue(por['registrar']['async'])
        self.assertIs(por['resposta'].get('asyncRewake'), True)                 # sem ele, o texto não acorda a sessão
        self.assertEqual(por['resposta']['timeout'], 8 * 3600)                  # o limite de espera do próprio gancho

    def test_o_bin_estudio_conhece_todo_gancho_que_o_settings_chama(self):
        # um gancho desconhecido sai com 2: no Stop, isso acordaria a sessão a cada fim de turno
        with open(os.path.join(RAIZ, 'bin', 'estudio'), encoding='utf-8') as fh:
            conhecidos = set(re.findall(r'^    (\w+)\) (?:shift; )?exec "\$PY" "\$RAIZ/painel/hooks/', fh.read(), re.M))
        chamados = {re.search(r'bin/estudio hook (\w+)', h['command']).group(1)
                    for blocos in ganchos().values() for b in blocos for h in b['hooks']}
        self.assertGreater(len(chamados), 5)
        self.assertEqual(chamados - conhecidos, set())


if __name__ == '__main__':
    unittest.main()

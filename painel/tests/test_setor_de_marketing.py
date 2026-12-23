"""o setor da vitrine também cuida das redes sociais, e as pessoas dele rodam a rotina `card` nos jogos.

Antes a carta dizia que o setor trabalha pela rotina `card`, mas ninguém dele podia rodá-la: faltava o `squad = true`.

Rode da raiz: python3 -I -m unittest discover -s painel/tests -p test_setor_de_marketing.py
"""
import os
import re
import sys
import unittest

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, 'painel'))

import config  # noqa: E402
import empresa  # noqa: E402

ORG = config.carregar(os.path.join(RAIZ, 'estudio'))
SETOR = 'publishing'


def setor_da_descricao(desc):
    return next((r['setor'] for r in ORG['rota_descricao'] if re.search(r['padrao'], desc, re.I)), None)


class TestSetorDeMarketing(unittest.TestCase):

    def test_todas_as_pessoas_do_setor_rodam_card_de_jogo_no_par_delas(self):
        gente = [f['id'] for f in ORG['funcionario'] if f['setor'] == SETOR]
        self.assertGreaterEqual(len(gente), 6)
        rodam = empresa.pessoas_da_rotina(ORG, 'card')
        aceitos = {p[:2] for p in empresa.pares_do_agente(ORG, 'card')}
        for p in gente:
            self.assertIn(p, rodam)
            self.assertIn(empresa.par_da_pessoa(ORG, 'card', p), aceitos)

    def test_o_trabalho_sem_pista_segue_no_primeiro_setor_de_producao(self):
        self.assertEqual(empresa.setor_do_dono(ORG, 'squads')['id'], 'gameplay')

    def test_o_trabalho_de_rede_social_cai_no_setor(self):
        for desc in ('marketing do marco', 'calendário de posts de janeiro', 'legendas dos posts', 'bio do Instagram', 'plano de divulgação'):
            self.assertEqual(setor_da_descricao(desc), SETOR, desc)
        self.assertNotEqual(setor_da_descricao('user story da colheita'), SETOR)


if __name__ == '__main__':
    unittest.main()

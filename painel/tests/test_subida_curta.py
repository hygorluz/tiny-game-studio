"""o painel, ao subir, passa ontem e hoje pelo motor antes de abrir a porta. Medido em 2026-12-21 com 40 mil
eventos: a cada evento o motor percorria uns 260 workers, quase todos subagentes terminados, para achar umas 8 sessões, e
o tick fazia o mesmo mais três vezes. A espera e a escuta são só das sessões, que têm índice próprio
(`Motor.workers_sessao`). Aqui: o motor não os relê, e quem sai da memória segue saindo na mesma hora.

Rode da raiz: python3 -m unittest discover -s painel/tests
"""

import os
import sys
import unittest
from datetime import datetime

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PAINEL)

from motor import Motor, Org  # noqa: E402

ORG = Org(os.path.join(os.path.dirname(PAINEL), 'estudio', 'organograma.toml'))
H = 3600


class Contado(dict):
    """Um dicionário que conta quantas vezes foi percorrido inteiro."""
    voltas = 0

    def values(self):
        self.voltas += 1
        return super().values()


class Base(unittest.TestCase):
    def setUp(self):
        self.t = datetime(2026, 12, 21, 9).timestamp()      # hora fixa: o teste não depende da meia-noite
        self.m = Motor(ORG, {})
        self.m.workers = Contado()
        self.m.tick(self.t)
        self.ev('SessionStart', 0, origem='startup')

    def ev(self, nome, d, sid='s1', **x):
        self.m.processar(dict({'ev': nome, 'ts': self.t + d, 'sid': sid, 'cwd': '/x', 'cards': []}, **x))

    def subagente(self, aid, d, cai=False):
        self.ev('PreToolUse', d, tool='Agent', resumo='interno: teste', desc='interno: teste', subtipo='general-purpose',
                tuid='tu-' + aid, modelo='opus')
        self.ev('SubagentStart', d + .1, aid=aid, atype='general-purpose')
        if cai:
            self.ev('StopFailure', d + .2, aid=aid, erro='overloaded_error')
        else:
            self.ev('SubagentStop', d + .2, aid=aid, atype='general-purpose', resultado='feito')

    def indice_certo(self):
        self.assertEqual(list(self.m.workers_sessao.items()),
                         [(k, w) for k, w in self.m.workers.items() if w.tipo == 'sessao'])


class TestNaoReleOsTerminados(Base):
    def setUp(self):
        super().setUp()
        for i in range(60):
            self.subagente(f'a{i}', 1 + i)
        self.assertEqual(sum(w.estado == 'concluido' for w in self.m.workers.values()), 60)

    def test_o_evento_nao_percorre_os_workers(self):
        self.m.workers.voltas = 0
        for i in range(20):
            self.ev('PreToolUse', 100 + i, tool='Read', resumo='Lendo')
        self.assertEqual(self.m.workers.voltas, 0)

    def test_o_tick_percorre_os_workers_uma_vez_so(self):
        self.m.workers.voltas = 0
        self.m.tick(self.t + 130)
        self.assertEqual(self.m.workers.voltas, 1)


class TestQuemSaiSaiNaMesmaHora(Base):
    def test_a_espera_abre_e_fecha_com_a_sessao(self):
        self.ev('Stop', 10, pergunta=True, texto='Posso seguir?')
        self.assertEqual(self.m.workers['s:s1'].espera_ini, self.t + 10)
        self.ev('UserPromptSubmit', 70, prompt='pode')
        self.assertIsNone(self.m.workers['s:s1'].espera_ini)
        self.assertEqual([(e['ini'], e['fim']) for e in self.m.esperas_hoje], [(self.t + 10, self.t + 70)])

    def test_a_sessao_que_sai_da_memoria_sai_do_indice_e_pode_voltar(self):
        self.ev('SessionStart', 5, sid='s2', origem='startup')
        self.subagente('a1', 6)
        self.indice_certo()
        self.ev('SessionEnd', 10)
        ultimo = self.m.workers['s:s1'].ultimo                # as 6 h contam da última atividade, não do fim da sessão
        self.m.tick(ultimo + 6 * H)
        self.assertIn('s:s1', self.m.workers)
        self.m.tick(ultimo + 6 * H + 1)
        self.assertNotIn('s:s1', self.m.workers)
        self.indice_certo()
        self.ev('SessionStart', 12 + 6 * H, origem='resume')
        self.assertIn('s:s1', self.m.workers_sessao)
        self.indice_certo()

    def test_o_subagente_que_caiu_fica_um_dia_e_o_que_terminou_seis_horas(self):
        self.subagente('fim', 1)
        self.subagente('caiu', 2, cai=True)
        self.m.tick(self.t + 3 + 6 * H)
        self.assertNotIn('a:fim', self.m.workers)
        self.assertIn('a:caiu', self.m.workers)
        self.m.tick(self.t + 3 + 24 * H)
        self.assertNotIn('a:caiu', self.m.workers)

    def test_o_lancado_vence_em_seis_horas_mesmo_que_entre_fora_de_ordem(self):
        for i, d in enumerate((0, 2 * H, 5 * H)):
            self.subagente(f'a{i}', d + 1)
        self.m._lancar('antigo', {'ts': self.t - H})          # mais velho que os que já estavam
        todos = dict(self.m.lancados)
        self.assertEqual(len(todos), 4)
        for d in (5 * H - 1, 5 * H, 6 * H, 6 * H + 1, 8 * H + 2, 11 * H, 11 * H + 1):
            self.m.tick(self.t + d)
            self.assertEqual(self.m.lancados, {k: p for k, p in todos.items() if self.t + d - p['ts'] < 6 * H}, d)
        self.assertEqual(self.m.lancados, {})


if __name__ == '__main__':
    unittest.main()

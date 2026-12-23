"""O balão de quem usa um conector diz o nome do serviço, não o código do conector.

Os servidores são os que apareceram nos eventos do estúdio em 2026-12-21; o do Trello chega como um código (UUID).
"""
import importlib.util
import os
import re
import sys
import unittest

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import textos  # noqa: E402

_spec = importlib.util.spec_from_file_location('registrar_servico', os.path.join(RAIZ, 'hooks', 'empresa-registrar.py'))
reg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reg)
CODIGO = '01234567-89ab-cdef-0123-456789abcdef'        # inventado: o de verdade identifica o conector de alguém


def texto(ferramenta, **inp):
    e = reg.montar({'hook_event_name': 'PreToolUse', 'session_id': 's', 'cwd': '/x', 'tool_name': ferramenta, 'tool_input': inp})
    return e['resumo']


class TestNomeDoServico(unittest.TestCase):
    def test_os_conectores_do_estudio_tem_nome(self):
        for servidor, op, nome in ((CODIGO, 'trelloWriteCard', 'Trello'), (CODIGO, 'trelloSearch', 'Trello'),
                                   ('pixellab', 'get_character', 'PixelLab'), ('Claude_Browser', 'browser_batch', 'Navegador'),
                                   ('claude-in-chrome', 'navigate', 'Chrome'), ('claude-artifacts', 'guide', 'Artefatos'),
                                   ('ccd_turn', 'update_plan', 'App do Claude'), ('ccd_session_mgmt', 'get_usage', 'App do Claude')):
            with self.subTest(op):
                self.assertEqual(texto(f'mcp__{servidor}__{op}'), f'{nome}: {op}')

    def test_codigo_sem_nome_conhecido_vira_texto_que_se_le(self):
        r = texto('mcp__01234567-89ab-cdef-0123-456789abcde0__update_values')
        self.assertEqual(r, 'Conector: update_values')
        self.assertNotRegex(r, r'[0-9a-f]{8}-')

    def test_quem_ja_tinha_nome_continua_igual(self):
        self.assertEqual(texto('mcp__claude_ai_Slack__slack_read_channel'), 'Slack: slack_read_channel')
        self.assertEqual(texto('mcp__plugin_kit-mcp_jira__getJiraIssue', issueIdOrKey='X'), 'jira: getJiraIssue X')
        self.assertEqual(texto('mcp__easel__chart'), 'easel: chart')

    def test_o_nome_cabe_no_balao(self):
        nomes = [n for _, n in reg.SERVICOS] + ['Conector']
        self.assertTrue(all(len(n) <= 15 and re.fullmatch(r'[A-Z][\w ]+', n) for n in nomes), nomes)   # o balão tem 16 letras



class TestBalao(unittest.TestCase):
    """O balão da cena mostra as primeiras palavras, umas 16 letras (`fraseDoBalao`, no tema): o serviço tem de estar nelas."""

    def test_o_servico_cabe_no_balao(self):
        for ferramenta, servico in ((f'mcp__{CODIGO}__trelloReadCard', 'Trello'), (f'mcp__{CODIGO}__trelloWriteCard', 'Trello'),
                                    ('mcp__pixellab__create_character', 'PixelLab'), ('mcp__Claude_Browser__navigate', 'navegador'),
                                    ('mcp__claude-in-chrome__navigate', 'navegador'), ('mcp__claude-artifacts__publish_files', 'artefatos'),
                                    ('mcp__slack__send', 'Slack'), ('mcp__ccd_session__mark_chapter', 'Claude'),
                                    (f'mcp__{CODIGO}__do_it', 'conector')):
            with self.subTest(ferramenta):
                self.assertIn(servico, textos.atividade(ferramenta, '')[:16])


if __name__ == '__main__':
    unittest.main()

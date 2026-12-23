"""Quem escreveu: o lembrete da `tarefa` e a importação de transcrições separam a máquina do usuário.

Os dois usam a função do gancho que registra (`so_de_maquina`). O formato das transcrições é o medido em
2026-12-21: a frase digitada depois de um lembrete do sistema vem na mesma mensagem, em outro bloco de texto.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = 'PROJ' + '-12'
SUBAGENTE = f'<agent-message from="a1">\nRESUMO: o {CARD} foi entregue.\n</agent-message>'
AVISO = f'<task-notification>\n<task-id>a1</task-id>\n<summary>{CARD}</summary>\n</task-notification>'
LEMBRETE = f'<system-reminder>\nA sessão do {CARD} terminou o turno.\n</system-reminder>'
FRASE = f'retoma o {CARD}'


class TestLembreteDaTarefa(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.organograma = os.path.join(pasta.name, 'organograma.toml')
        with open(self.organograma, 'w', encoding='utf-8') as fh:
            fh.write('[rastreador]\nchaves = ["PROJ"]\n')

    def pedir(self, prompt):
        """O gancho de verdade, num processo, com um organograma do teste: na cópia pública o do kit não existe."""
        amb = {k: v for k, v in os.environ.items() if not k.startswith('EMPRESA_')} | {'EMPRESA_CONFIG': self.organograma}
        r = subprocess.run([sys.executable, os.path.join(RAIZ, 'hooks', 'tarefa-gate.py')], capture_output=True, text=True,
                           input=json.dumps({'hook_event_name': 'UserPromptSubmit', 'prompt': prompt}), timeout=120, env=amb)
        self.assertEqual((r.returncode, r.stderr), (0, ''))
        return r.stdout

    def test_mensagem_de_maquina_que_cita_card_nao_pede_a_tarefa(self):
        for nome, texto in (('subagente', SUBAGENTE), ('aviso', AVISO), ('lembrete', LEMBRETE)):
            with self.subTest(nome):
                self.assertEqual(self.pedir(texto), '')

    def test_pedido_digitado_que_cita_card_continua_pedindo(self):
        for nome, texto in (('sozinho', FRASE), ('depois do lembrete', LEMBRETE + '\n' + FRASE),
                            ('depois da mensagem', SUBAGENTE + '\n' + FRASE)):
            with self.subTest(nome):
                self.assertIn(CARD, json.loads(self.pedir(texto))['hookSpecificOutput']['additionalContext'])

    def test_o_card_que_so_o_aviso_cita_nao_e_pedido_dele(self):
        self.assertEqual(self.pedir(SUBAGENTE + '\nobrigado, pode seguir'), '')
        dele = json.loads(self.pedir(SUBAGENTE + '\nagora o ' + 'PROJ' + '-13'))['hookSpecificOutput']['additionalContext']
        self.assertIn('PROJ' + '-13', dele)
        self.assertNotIn(CARD, dele)


class TestImportacao(unittest.TestCase):
    def importar(self, *conteudos):
        """Importa uma transcrição com estas mensagens de usuário e devolve os prompts que ela gerou.

        Cada mensagem é o conteúdo, ou o par (conteúdo, campos que a linha da transcrição tem a mais)."""
        spec = importlib.util.spec_from_file_location('empresa_importar', os.path.join(RAIZ, 'empresa.py'))
        emp = importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as d:
            dados, trans = os.path.join(d, 'dados'), os.path.join(d, 'transcricoes')
            os.makedirs(os.path.join(trans, 'projeto'))
            with open(os.path.join(trans, 'projeto', 's1.jsonl'), 'w', encoding='utf-8') as fh:
                for i, c in enumerate(conteudos):
                    c, campos = c if isinstance(c, tuple) else (c, {})
                    ts = datetime.fromtimestamp(time.time() - 60 + i, timezone.utc).isoformat(timespec='milliseconds')
                    fh.write(json.dumps(dict({'type': 'user', 'timestamp': ts, 'sessionId': 's1', 'cwd': '/x',
                                              'message': {'role': 'user', 'content': c}}, **campos)) + '\n')
            with mock.patch.dict(os.environ, {'EMPRESA_DADOS': dados, 'EMPRESA_TRANSCRIPTS': trans}), \
                    contextlib.redirect_stdout(io.StringIO()):
                spec.loader.exec_module(emp)
                emp.DADOS = dados
                emp.importar(1)
            evs = []
            for n in os.listdir(dados) if os.path.isdir(dados) else []:
                with open(os.path.join(dados, n), encoding='utf-8') as fh:
                    evs += [json.loads(x) for x in fh]
        return [e for e in evs if e['ev'] == 'UserPromptSubmit']

    @staticmethod
    def blocos(*textos):
        return [{'type': 'text', 'text': t} for t in textos]

    def test_a_frase_depois_de_um_lembrete_entra(self):
        for nome, conteudo in (('em outro bloco', self.blocos(LEMBRETE, FRASE)), ('no mesmo texto', LEMBRETE + '\n' + FRASE),
                               ('com imagem', self.blocos(LEMBRETE, FRASE) + [{'type': 'image', 'source': {}}])):
            with self.subTest(nome):
                self.assertEqual([e['cards'] for e in self.importar(conteudo)], [[CARD]])

    def test_so_aviso_continua_fora(self):
        for nome, conteudo in (('lembrete', LEMBRETE), ('lembretes em blocos', self.blocos(LEMBRETE, LEMBRETE)),
                               ('aviso', AVISO), ('subagente', SUBAGENTE), ('saída de comando', '<local-command-stdout>x</local-command-stdout>'),
                               ('interrupção', self.blocos('[Request interrupted by user for tool use]')),
                               ('resultado de ferramenta', [{'type': 'tool_result', 'tool_use_id': 't1', 'content': FRASE}])):
            with self.subTest(nome):
                self.assertEqual(self.importar(conteudo), [])

    def test_a_frase_sozinha_continua_entrando(self):
        self.assertEqual(len(self.importar(FRASE, 'e mais uma')), 2)

    def test_o_que_o_aplicativo_escreveu_na_transcricao_fica_fora(self):
        """O resumo da sessão continuada e o artefato de outra pessoa vêm com `isVisibleInTranscriptOnly`."""
        so_transcricao = {'isVisibleInTranscriptOnly': True, 'turnOrigin': 'human'}      # a origem é a do turno, não a do texto
        for nome, texto in (('sessão continuada', f'This session is being continued from a previous conversation. {CARD}'),
                            ('artefato', f'<artifact-content-authored-by-others>{CARD}</artifact-content-authored-by-others>')):
            with self.subTest(nome):
                self.assertEqual(self.importar((texto, so_transcricao)), [])
                self.assertEqual(len(self.importar((texto, so_transcricao), FRASE)), 1)

    def test_a_ronda_do_agendador_fica_fora_e_a_digitada_entra(self):
        """O mesmo comando, com a origem que a transcrição dá a cada um."""
        ronda = '<command-message>empresa</command-message>\n<command-name>/empresa</command-name>\n<command-args>ronda</command-args>'
        agendada = {'turnOrigin': 'scheduled', 'wakeupSource': 'schedule_wakeup'}
        self.assertEqual(self.importar((ronda, agendada)), [])
        for origem in ({'turnOrigin': 'human', 'origin': {'kind': 'human'}}, {'turnOrigin': 'sdk'}, {}):
            with self.subTest(origem):
                self.assertEqual([e.get('comando') for e in self.importar((ronda, agendada), (ronda, origem))], ['/empresa'])


if __name__ == '__main__':
    unittest.main()

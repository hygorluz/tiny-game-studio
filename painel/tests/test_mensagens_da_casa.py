"""O nome do dono, a sigla e o board de cada mensagem saem do estudio.toml: numa casa com outro dono, a recusa de cada
gancho e a ajuda de cada comando dizem os de lá, e nunca os desta."""

import ast
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
ESTUDIO = os.path.join(RAIZ, 'estudio')
sys.path.insert(0, PAINEL)
import config  # noqa: E402
import liga  # noqa: E402
import motor  # noqa: E402
import rh  # noqa: E402

DAQUI = config.da_casa(ESTUDIO)
URL = 'https://trello.com/b/abc/zzz'
OUTRA = f'''[estudio]
nome = "Estúdio de Lá"
sigla = "ZZZ"
[dono]
nome = "Beltrano"
[[jogo]]
chave = "JGO"
nome = "Jogo de Lá"
repo = "%s"
[[board]]
chave = "ZZZ"
url = "{URL}"
'''


class TestOutraCasa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='outra-casa-')
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        cls.home, cls.jogo = os.path.join(cls.dir, 'estudio'), os.path.join(cls.dir, 'jogo')
        for p in ('bin', 'estudio', 'jogo'):
            os.makedirs(os.path.join(cls.dir, p))
        shutil.copy(os.path.join(RAIZ, 'bin', 'estudio'), os.path.join(cls.dir, 'bin'))
        os.symlink(PAINEL, os.path.join(cls.dir, 'painel'))
        for nome in ('organograma.toml', 'estagios.md'):
            shutil.copy(os.path.join(ESTUDIO, nome), cls.home)
        with open(os.path.join(cls.home, 'estudio.toml'), 'w', encoding='utf-8') as fh:
            fh.write(OUTRA % cls.jogo)

    def rodar(self, *args, evento=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith('EMPRESA_')}
        env.update(EMPRESA_PORTA='1', ESTUDIO_PYTHON=sys.executable, COLUMNS='400')
        r = subprocess.run(['bash', os.path.join(self.dir, 'bin', 'estudio'), *args], input=json.dumps(evento) if evento else '',
                           cwd=self.jogo, env=env, capture_output=True, text=True, timeout=60)
        return r.returncode, self.de_la(r.stdout + r.stderr)

    def de_la(self, texto):
        """O texto, conferido: nada do dono nem da sigla desta casa."""
        for daqui in (DAQUI['dono']['nome'], DAQUI['estudio']['sigla']):
            self.assertNotRegex(texto, rf'\b{re.escape(daqui)}\b')
        return texto

    def agente(self, desc):
        return {'hook_event_name': 'PreToolUse', 'tool_name': 'Agent',
                'tool_input': {'description': desc, 'prompt': 'x', 'model': 'opus', 'effort': 'xhigh'}}

    def test_a_recusa_de_cada_gancho(self):
        cod, texto = self.rodar('hook', 'delegacao', evento=self.agente('critico ZZZ-1 r1 (Dupin)'))
        self.assertEqual(cod, 2, texto)
        self.assertIn('card do estúdio (ZZZ) não passa pelo crítico', texto)
        cod, texto = self.rodar('hook', 'delegacao', evento=self.agente('consulta ZZZ-1: o que falta'))
        self.assertEqual(cod, 2, texto)
        self.assertIn('Num card do estúdio (ZZZ)', texto)
        cod, texto = self.rodar('hook', 'publicar', evento={'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'cwd': self.jogo,
                                                            'tool_input': {'command': 'butler push d u/g:mac --userversion 1.0.0'}})
        self.assertEqual(cod, 2, texto)
        self.assertTrue(texto.startswith('publicar é do Beltrano: '), texto)

    def test_a_recusa_da_escrita_e_da_leitura(self):
        sp = importlib.util.spec_from_file_location('escrita_de_la', os.path.join(PAINEL, 'hooks', 'escrita-gate.py'))
        gate = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(gate)
        diz = lambda cmd: self.de_la(gate.decidir({'session_id': 's1', 'tool_name': 'Bash', 'tool_input': {'command': cmd}},
                                                  config.carregar(self.home), 's1', {}))
        self.assertIn('com a pergunta do Beltrano nas palavras dele', diz('bin/estudio status'))
        self.assertIn(' ZZZ-nn: ..."', diz('bin/estudio nota'))

    def test_a_falha_vira_tarefa_sem_esperar_o_dono(self):
        subs = os.path.join(self.dir, 'sessao', 'subagents')
        os.makedirs(subs)
        with open(os.path.join(subs, 'agent-a1.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'timestamp': datetime.now(timezone.utc).isoformat(), 'isApiErrorMessage': True, 'error': 'rate_limit',
                                 'message': {'content': 'limite'}}) + '\n')
        texto = self.rodar('hook', 'falhas', evento={'transcript_path': os.path.join(self.dir, 'sessao.jsonl'), 'prompt': 'oi'})[1]
        self.assertIn('sem esperar o Beltrano:', texto)

    def test_os_comandos(self):
        cod, texto = self.rodar('nova', 'x')
        self.assertEqual(cod, 2, texto)
        for dito in ('tarefa interna é card ZZZ.', f'board do estúdio ({URL}):', 'bin/estudio card ZZZ-nn ', 'Nada foi gravado.'):
            self.assertIn(dito, texto)
        for args in (('suite', '--help'), ('trava', '--help')):
            texto = self.rodar(*args)[1]
            self.assertIn('o card que o Beltrano marcou', texto, args)
            self.assertIn('(ex. ZZZ-nn)', texto, args)
        self.assertIn('a chave do jogo (JGO); sem ela, todos', self.rodar('ci', '--help')[1])
        self.assertIn('Mudar de estágio é do Beltrano.', self.rodar('jogos', '--portao')[1])
        org = motor.Org(os.path.join(self.home, 'organograma.toml'))
        dire = next(p for p in org.funcionarios if liga.avaliador(org, p) == 'ceo')
        self.assertIn('Travou? Diga cedo: Beltrano ajuda', self.rodar('orientacao', dire)[1])
        with self.assertRaisesRegex(ValueError, 'é o Beltrano$'):
            rh._avalia(org, next(p for p in org.funcionarios if p != dire), dire)


class TestNenhumNomeEscritoAMao(unittest.TestCase):
    def test_o_nome_do_dono_nao_esta_em_texto_nenhum_do_programa(self):
        nome, padrao = DAQUI['dono']['nome'], config.CAMPOS['dono']['nome'][0]
        if nome == padrao:
            self.skipTest('a casa não disse o nome do dono')
        achados = []
        for arq in glob.glob(os.path.join(PAINEL, '*.py')) + glob.glob(os.path.join(PAINEL, 'hooks', '*.py')):
            with open(arq, encoding='utf-8') as fh:
                arvore = ast.parse(fh.read())
            solto = {id(n.value) for n in ast.walk(arvore) if isinstance(n, ast.Expr)}          # a docstring é comentário
            achados += [f'{os.path.relpath(arq, RAIZ)}:{n.lineno}' for n in ast.walk(arvore)
                        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in solto and nome in n.value]
        with open(os.path.join(RAIZ, 'bin', 'estudio'), encoding='utf-8') as fh:
            achados += [f'bin/estudio:{n}' for n, linha in enumerate(fh, 1) if nome in linha and not linha.lstrip().startswith('#')]
        self.assertEqual(achados, [])


if __name__ == '__main__':
    unittest.main()

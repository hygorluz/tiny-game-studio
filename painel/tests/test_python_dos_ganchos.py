"""Um gancho por chamada abre um Python só.

O bin/estudio subia um Python para conferir o `tomllib` a cada chamada, antes do Python que faz o trabalho: cada Bash de
cada worker passa por cinco ganchos, dez Pythons (medido no EST-nn: 1,1 a 2,2 s por gancho com a carga em 277). Agora ele
guarda em `estudio/dados/python-conferido` qual interpretador já conferiu e só confere de novo quando ele muda. O que
faltar ou não bater nesse arquivo cai na conferência de sempre: nunca num gancho quebrado.

Os Pythons são contados de verdade: um `sitecustomize` no PYTHONPATH anota uma linha a cada interpretador que sobe.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
REAL = os.path.realpath(sys.executable)
CANDIDATOS = '/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 python3.13 python3.12 python3.11 python3 python'


class TestUmPythonPorGancho(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='python-ganchos-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in ('bin', 'estudio/dados', 'py', 'site', 'painel/hooks'):
            os.makedirs(os.path.join(self.tmp, p))
        self.py = os.path.join(self.tmp, 'py', 'python3')
        os.symlink(REAL, self.py)
        self.reserva = os.path.join(self.tmp, 'reserva-python3')
        os.symlink(REAL, self.reserva)
        with open(os.path.join(RAIZ, 'bin', 'estudio'), encoding='utf-8') as fh:
            script = fh.read()
        self.assertEqual(script.count(CANDIDATOS), 1, 'a lista de candidatos do bin/estudio mudou')
        self.estudio = os.path.join(self.tmp, 'bin', 'estudio')
        with open(self.estudio, 'w', encoding='utf-8') as fh:       # os mesmos passos, com dois candidatos deste teste
            fh.write(script.replace(CANDIDATOS, f'{self.py} {self.reserva}'))
        with open(os.path.join(self.tmp, 'painel', 'hooks', 'escrita-gate.py'), 'w') as fh:
            fh.write('import json, sys, tomllib\nprint(json.dumps({"py": sys.executable, "li": sys.stdin.read()}))\n')
        self.log = os.path.join(self.tmp, 'subiram')
        with open(os.path.join(self.tmp, 'site', 'sitecustomize.py'), 'w') as fh:
            fh.write(f'open({self.log!r}, "a").write("x\\n")\n')
        self.dados = os.path.join(self.tmp, 'estudio', 'dados')
        self.cache = os.path.join(self.dados, 'python-conferido')

    def gancho(self, **env):
        """Roda um gancho pelo bin/estudio: (o que ele devolveu, quantos Pythons subiram)."""
        if os.path.exists(self.log):
            os.remove(self.log)
        amb = {k: v for k, v in os.environ.items() if k not in ('ESTUDIO_PYTHON', 'EMPRESA_HOME', 'EMPRESA_DADOS')}
        amb.update(PYTHONPATH=os.path.join(self.tmp, 'site'), **env)
        r = subprocess.run(['/bin/bash', self.estudio, 'hook', 'escrita'], input='evento', env=amb, cwd=self.tmp,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual((r.returncode, r.stderr), (0, ''), r.stdout)
        d = json.loads(r.stdout)
        self.assertEqual(d['li'], 'evento')                         # a entrada do evento chega inteira ao gancho
        with open(self.log) as fh:
            return d['py'], len(fh.readlines())

    def envelhecer(self):
        """O interpretador e a pasta dele são mais velhos que o cache, como numa máquina de verdade."""
        antes = time.time() - 3600
        os.utime(os.path.dirname(self.py), (antes, antes))

    def test_o_segundo_gancho_abre_um_python_so(self):
        self.envelhecer()
        self.assertEqual(self.gancho()[1], 2)                       # o primeiro confere e guarda
        self.assertEqual(sorted(os.listdir(self.dados)), ['python-conferido'])
        with open(self.cache) as fh:
            self.assertEqual(fh.read().splitlines(), [self.py, REAL, 'conferido'])
        self.assertEqual([self.gancho()[1], self.gancho()[1]], [1, 1])

    def test_cache_errado_cai_na_conferencia_de_sempre_e_se_conserta(self):
        self.envelhecer()
        nao_executa = os.path.join(self.tmp, 'python3-sem-permissao')
        open(nao_executa, 'w').close()
        ruins = {'vazio': '', 'lixo': '\x01\x02{"py":', 'cortado': f'{self.py}\n{REAL}\n', 'relativo': 'python3\npython3\nconferido\n',
                 'que sumiu': '/nao/existe/python3\n/nao/existe/python3\nconferido\n',
                 'sem permissão': f'{nao_executa}\n{nao_executa}\nconferido\n',
                 'pasta': f'{self.tmp}\n{self.tmp}\nconferido\n',
                 'outro programa': '/bin/echo\n/bin/echo\nconferido\n',
                 'alvo trocado': f'{self.py}\n/bin/echo\nconferido\n'}
        for nome, texto in ruins.items():
            with self.subTest(cache=nome):
                with open(self.cache, 'w') as fh:
                    fh.write(texto)
                self.assertEqual(self.gancho()[1], 2)
                with open(self.cache) as fh:
                    self.assertEqual(fh.read().splitlines()[0], self.py)

    def executavel(self, caminho, corpo):
        if os.path.lexists(caminho):
            os.remove(caminho)
        with open(caminho, 'w') as fh:
            fh.write('#!/bin/sh\n' + corpo)
        os.chmod(caminho, 0o755)
        antes = time.time() - 3600
        os.utime(caminho, (antes, antes))

    def test_instalaram_por_cima_confere_de_novo(self):
        """O arquivo do interpretador mudou, ou a pasta dele (quem instala por cima com a data velha muda a pasta)."""
        # um interpretador que mora mesmo na pasta do teste: responde à conferência com o próprio caminho
        self.executavel(self.py, f'if [ "$1" = -c ]; then echo x >>"{self.log}"; echo "$0"; exit 0; fi\nexec "{REAL}" "$@"\n')
        self.envelhecer()
        self.assertEqual([self.gancho()[1], self.gancho()[1]], [2, 1])
        for mudou in (os.path.dirname(self.py), self.py):
            with self.subTest(mudou=mudou):
                depois = time.time() + 3600
                os.utime(mudou, (depois, depois))
                self.assertEqual(self.gancho()[1], 2)
                os.utime(mudou, (depois - 7200, depois - 7200))
                self.assertEqual(self.gancho()[1], 1)

    def test_o_caminho_da_noutro_interpretador_confere_de_novo(self):
        self.envelhecer()
        self.assertEqual([self.gancho()[1], self.gancho()[1]], [2, 1])
        self.executavel(self.py, 'exit 1\n')                        # agora dá num Python sem tomllib, com a data velha
        self.envelhecer()
        self.assertEqual(self.gancho()[1], 2)                       # o reserva: conferido e usado
        with open(self.cache) as fh:
            self.assertEqual(fh.read().splitlines()[0], self.reserva)
        self.assertEqual(self.gancho()[1], 1)
        os.remove(self.reserva)                                     # o guardado sumiu: volta à lista, sem quebrar
        os.remove(self.py)
        os.symlink(REAL, self.py)
        self.envelhecer()
        self.assertEqual(self.gancho()[1], 2)

    def test_atalho_que_escolhe_o_python_na_hora_nunca_e_guardado(self):
        """/usr/bin/python3 e os shims do pyenv trocam de Python sem que o arquivo deles mude."""
        os.remove(self.py)
        with open(self.py, 'w') as fh:
            fh.write(f'#!/bin/sh\nexec "{REAL}" "$@"\n')
        os.chmod(self.py, 0o755)
        self.envelhecer()
        for _ in range(2):
            self.assertEqual(self.gancho()[1], 2)
        self.assertEqual(os.listdir(self.dados), [])

    def test_sem_onde_guardar_funciona_como_antes(self):
        self.envelhecer()
        os.chmod(self.dados, 0o500)
        try:
            self.assertEqual(self.gancho()[1], 2)
        finally:
            os.chmod(self.dados, 0o700)
        os.makedirs(self.cache)                                     # uma pasta no lugar do arquivo
        self.assertEqual(self.gancho()[1], 2)
        self.assertEqual(os.listdir(self.cache), [])
        shutil.rmtree(self.dados)                                   # worktree: não tem estudio/dados, e não nasce por isso
        self.assertEqual(self.gancho()[1], 2)
        self.assertFalse(os.path.exists(self.dados))

    def test_estudio_python_continua_mandando(self):
        self.envelhecer()
        self.gancho()
        self.assertEqual(self.gancho(ESTUDIO_PYTHON=self.reserva)[1], 1)
        with open(self.cache) as fh:
            self.assertEqual(fh.read().splitlines()[0], self.py)


if __name__ == '__main__':
    unittest.main()

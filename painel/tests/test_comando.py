"""Testes do EST-nn: o corpo do `bin/estudio` em Python e as duas entradas finas dizem a mesma coisa.

A do Windows é provada no Windows, pelo CI. Rode da raiz: python3 -m unittest discover -s painel/tests
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
sys.path.insert(0, PAINEL)
import comando  # noqa: E402
import sistema  # noqa: E402

BASH = os.path.join(RAIZ, 'bin', 'estudio')


def ler(*partes):
    with open(os.path.join(RAIZ, *partes), encoding='utf-8', newline='') as fh:
        return fh.read()


class TestEntradas(unittest.TestCase):
    def test_a_tabela_dos_ganchos_e_a_mesma_nas_duas_entradas(self):
        no_bash = dict(re.findall(r'^    (\w+)\) (?:shift; )?exec "\$PY" "\$RAIZ/painel/hooks/([\w-]+\.py)"', ler('bin', 'estudio'), re.M))
        self.assertGreater(len(no_bash), 5)
        self.assertEqual(comando.GANCHOS, no_bash)

    def test_todo_programa_da_tabela_existe(self):
        for arquivo in [p[0] for p in comando.PROGRAMAS.values()] + [f'hooks/{g}' for g in comando.GANCHOS.values()]:
            self.assertTrue(os.path.isfile(os.path.join(PAINEL, arquivo)), arquivo)

    def test_o_ambiente_e_o_mesmo_nas_duas_entradas(self):
        nomes = re.findall(r'^export ([A-Z_]+)=', ler('bin', 'estudio'), re.M)
        self.assertGreater(len(nomes), 3)
        limpo = {k: v for k, v in os.environ.items() if k not in nomes}
        with tempfile.TemporaryDirectory() as d:
            falso = os.path.join(d, 'python3')
            with open(falso, 'w', encoding='utf-8') as fh:
                fh.write('#!/bin/sh\nenv\n')
            os.chmod(falso, 0o755)
            r = subprocess.run(['bash', BASH], env={**limpo, 'ESTUDIO_PYTHON': falso}, capture_output=True, text=True, timeout=60)
        do_bash = dict(l.split('=', 1) for l in r.stdout.splitlines() if l.split('=', 1)[0] in nomes)
        with mock.patch.dict(os.environ, limpo, clear=True):
            comando.ambiente()
            self.assertEqual({k: os.environ.get(k) for k in nomes}, do_bash)

    def test_a_do_windows_e_so_ascii_com_a_quebra_de_linha_dele(self):
        texto = ler('bin', 'estudio.cmd')
        self.assertTrue(texto.isascii())                     # o cmd lê o arquivo na página de código da máquina
        self.assertEqual(texto.count('\n'), texto.count('\r\n'))
        self.assertIn('PYTHONUTF8=1', texto)


class TestTrocarPor(unittest.TestCase):
    def test_no_windows_a_saida_do_filho_e_a_nossa(self):
        with mock.patch.object(sistema, 'WINDOWS', True):
            self.assertEqual(comando.trocar_por(sys.executable, '-c', 'raise SystemExit(7)'), 7)

    def test_aqui_o_programa_toma_o_lugar_do_processo(self):
        # a linha de comando é a do programa: é por ela que se acha a suíte de quem caiu (queda.py)
        with mock.patch.object(os, 'execv') as troca, mock.patch.object(sistema, 'WINDOWS', False), mock.patch.dict(os.environ):
            troca.side_effect = SystemExit
            with self.assertRaises(SystemExit):
                comando.main(['suite', '--dono', 'x y'])
            troca.assert_called_once_with(sys.executable, [sys.executable, os.path.join(PAINEL, 'suite.py'), '--dono', 'x y'])


class TestErros(unittest.TestCase):
    def rodar(self, *args):
        with tempfile.TemporaryDirectory() as casa:
            return subprocess.run([sys.executable, os.path.join(PAINEL, 'comando.py'), *args], capture_output=True, encoding='utf-8',
                                  timeout=60, env={**os.environ, 'HOME': casa, 'USERPROFILE': casa, 'PYTHONUTF8': '1'})

    def test_uso_errado_sai_com_2(self):
        for args in (('painel', 'x'), ('painel', 'start', '--dono'), ('skills', 'x'), ('hook',), ('hook', 'x')):
            with self.subTest(args=args):
                r = self.rodar(*args)
                self.assertEqual((r.returncode, r.stdout), (2, ''))
                self.assertTrue(r.stderr.startswith('uso: bin/estudio '), r.stderr)

    def test_skills_num_lugar_vazio(self):
        r = self.rodar('skills', 'status')
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn('estudio: não ligada (bin/estudio skills instalar)', r.stdout)


if __name__ == '__main__':
    unittest.main()

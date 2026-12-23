"""Testes do EST-nn: o que muda de um sistema para o outro mora em `sistema.py`, e só nele.

O caminho do Windows é provado no Windows, pelo CI. Aqui, o que dá para conferir de qualquer máquina: a lógica da trava dele,
com um `msvcrt` de mentira. Rode da raiz: python3 -m unittest discover -s painel/tests
"""
import ast
import os
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PAINEL)
import sistema  # noqa: E402

SEGURA = ('import sys; sys.path.insert(0, sys.argv[1]); import sistema\n'
          'f = open(sys.argv[2], "a"); sistema.trancar(f); print("peguei", flush=True); sys.stdin.read()')
SO_NELE = {'fcntl', 'msvcrt', 'pwd', 'grp', 'termios', 'resource'}
CHAMADAS = {'os.kill', 'os.killpg', 'os.symlink', 'os.getuid', 'os.getloadavg', 'os.replace', 'os.startfile', 'os.setsid', 'os.uname'}


class TestTrava(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arq = os.path.join(pasta.name, 'x.lock')

    def test_uma_por_vez_entre_processos(self):
        with subprocess.Popen([sys.executable, '-c', SEGURA, PAINEL, self.arq], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
            self.assertEqual(p.stdout.readline().strip(), 'peguei')
            with open(self.arq, 'a') as f:
                with self.assertRaises(OSError):
                    sistema.trancar(f, esperar=False)
                p.stdin.close()                         # quem segurava sai: a trava se solta sozinha
                sistema.trancar(f)
                sistema.destrancar(f)
                sistema.trancar(f, esperar=False)

    def test_a_do_windows_prende_um_byte_longe_e_volta_ao_lugar(self):
        pedidos, recusas = [], [OSError('ocupada'), OSError('ocupada')]

        def locking(fd, modo, n):
            pedidos.append((modo, os.lseek(fd, 0, os.SEEK_CUR), n))
            if modo == 1 and recusas:
                raise recusas.pop()
        falso = types.SimpleNamespace(locking=locking, LK_NBLCK=1, LK_UNLCK=2)
        with open(self.arq, 'w+') as f, mock.patch.multiple(sistema, create=True, WINDOWS=True, msvcrt=falso, ENTRE_TENTATIVAS=0):
            f.write('abc')
            f.flush()
            sistema.trancar(f)
            sistema.destrancar(f.fileno())
            self.assertEqual(pedidos, [(1, sistema.BYTE_DA_TRAVA, 1)] * 3 + [(2, sistema.BYTE_DA_TRAVA, 1)])
            self.assertEqual(os.lseek(f.fileno(), 0, os.SEEK_CUR), 3)
            recusas.append(OSError('ocupada'))
            with self.assertRaises(OSError):
                sistema.trancar(f, esperar=False)
        self.assertEqual(os.path.getsize(self.arq), 3)


class TestProcesso(unittest.TestCase):
    def test_vivo_comando_e_fim(self):
        p = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()', 'marca-do-teste'], stdin=subprocess.PIPE)
        self.addCleanup(p.stdin.close)
        self.assertTrue(sistema.vivo(p.pid))
        self.assertIn('marca-do-teste', sistema.comando_de(p.pid))
        self.assertTrue(any('marca-do-teste' in c for c in sistema.comandos()))
        self.assertEqual(sistema.pai_e_nome(p.pid)[0], os.getpid())
        sistema.encerrar(p.pid)
        self.assertNotEqual(p.wait(20), 0)
        self.assertFalse(sistema.vivo(p.pid))
        self.assertEqual((sistema.comando_de(p.pid), sistema.pai_e_nome(p.pid)), ('', None))

    def test_sinais_de_saida(self):
        self.assertIn(signal.SIGTERM, sistema.SINAIS_DE_SAIDA)
        if not sistema.WINDOWS:
            self.assertEqual(sistema.SINAIS_DE_SAIDA, (signal.SIGTERM, signal.SIGHUP))


class TestAtalho(unittest.TestCase):
    def test_pasta_ligada_mostra_o_que_ha_nela_e_apagar_o_atalho_nao_apaga_o_alvo(self):
        with tempfile.TemporaryDirectory() as d:
            alvo, atalho = os.path.join(d, 'alvo'), os.path.join(d, 'casa', 'atalho')
            os.makedirs(alvo)
            os.makedirs(os.path.dirname(atalho))
            open(os.path.join(alvo, 'x'), 'w').close()
            sistema.ligar(alvo, atalho)
            self.assertEqual(os.listdir(atalho), ['x'])
            self.assertEqual(os.path.realpath(sistema.alvo_do_atalho(atalho)), os.path.realpath(alvo))
            self.assertIsNone(sistema.alvo_do_atalho(alvo))
            import shutil
            shutil.rmtree(os.path.dirname(atalho))
            self.assertEqual(os.listdir(alvo), ['x'])


class TestSoNele(unittest.TestCase):
    def test_o_que_e_de_um_sistema_so_nao_aparece_fora_daqui(self):
        achados, lidos = [], 0
        for pasta in (PAINEL, os.path.join(PAINEL, 'hooks')):
            for nome in sorted(os.listdir(pasta)):
                if not nome.endswith('.py') or nome == 'sistema.py':
                    continue
                with open(os.path.join(pasta, nome), encoding='utf-8') as fh:
                    arvore = ast.parse(fh.read())
                lidos += 1
                for no in ast.walk(arvore):
                    if isinstance(no, ast.Import) and SO_NELE & {a.name for a in no.names}:
                        achados.append((nome, no.lineno, ast.unparse(no)))
                    elif isinstance(no, ast.Attribute) and ast.unparse(no) in CHAMADAS | {'signal.SIGHUP', 'os.O_NOFOLLOW'}:
                        achados.append((nome, no.lineno, ast.unparse(no)))
        self.assertGreater(lidos, 20)
        self.assertEqual(achados, [])


if __name__ == '__main__':
    unittest.main()

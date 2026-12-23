"""Testes do EST-nn: todo texto que o painel lê ou grava diz `encoding='utf-8'`. Sem isso, o Windows usa a página de código da
máquina, e um acento troca de letra ou derruba o comando. Rode da raiz: python3 -m unittest discover -s painel/tests
"""
import ast
import glob
import os
import unittest

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
FORA = {'exportar.py'}            # só roda na casa que gera a cópia, e não vai nela


def sem_codificacao(texto: str) -> list[ast.Call]:
    """As chamadas que abrem um texto (ou leem a saída de um programa como texto) sem dizer a codificação."""
    achadas = []
    for no in ast.walk(ast.parse(texto)):
        if not isinstance(no, ast.Call):
            continue
        nome, dados = ast.unparse(no.func), {k.arg: k.value for k in no.keywords}
        if 'encoding' in dados or None in dados:
            continue
        if nome in ('open', 'os.fdopen'):
            modo = dados.get('mode') or (no.args[1] if len(no.args) > 1 else ast.Constant('r'))
            if not (isinstance(modo, ast.Constant) and 'b' in modo.value):
                achadas.append(no)
        elif nome.startswith('subprocess.') and {'text', 'universal_newlines'} & set(dados):
            achadas.append(no)
        elif nome.endswith(('.read_text', '.write_text')):
            achadas.append(no)
    return achadas


class TestTextosEmUtf8(unittest.TestCase):
    def test_todo_texto_diz_a_codificacao(self):
        arquivos = [a for padrao in ('painel/*.py', 'painel/hooks/*.py', 'skills/*/scripts/kb.py')
                    for a in sorted(glob.glob(os.path.join(RAIZ, padrao))) if os.path.basename(a) not in FORA]
        self.assertGreater(len(arquivos), 30)
        achados = []
        for a in arquivos:
            with open(a, encoding='utf-8') as fh:
                achados += [f'{os.path.relpath(a, RAIZ)}:{no.lineno}' for no in sem_codificacao(fh.read())]
        self.assertEqual(achados, [])

    def test_a_regra_ve_o_que_procura(self):
        for ruim in ("open('x')", "open('x', 'w')", "os.fdopen(fd, 'r+')", "subprocess.run(['a'], text=True)", "p.read_text()"):
            self.assertEqual(len(sem_codificacao(ruim)), 1, ruim)
        for bom in ("open('x', 'rb')", "open('x', encoding='utf-8')", "os.open('x', 0)", "subprocess.run(['a'])",
                    "subprocess.run(['a'], text=True, encoding='utf-8')"):
            self.assertEqual(sem_codificacao(bom), [], bom)


if __name__ == '__main__':
    unittest.main()

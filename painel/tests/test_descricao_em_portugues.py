"""O estúdio pede a descrição de cada comando em português do Brasil: é ela que o painel mostra como o que a
pessoa faz agora, e a que vem em inglês vira uma frase genérica. Medido em 20 e 21/12/2026: cerca de 9 em cada
10 das 7.926 descrições diferentes estavam em inglês.

Rode da raiz: python3 -m unittest discover -s painel/tests
"""

import os
import re
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PEDE = re.compile(r'descrição de cada comando\b.{0,120}?\bportuguês do Brasil', re.I)


def corrido(*partes):
    """O documento numa linha só, sem a marca de citação do começo das linhas nem o negrito."""
    with open(os.path.join(RAIZ, *partes), encoding='utf-8') as fh:
        return ' '.join(re.sub(r'(?m)^>\s?', '', fh.read()).replace('**', '').split())


class TestDescricaoEmPortugues(unittest.TestCase):
    def test_as_regras_que_todo_funcionario_le_pedem(self):
        self.assertRegex(corrido('REGRAS.md'), PEDE)

    def test_os_dois_briefs_e_a_tarefa_pedem(self):
        skill = corrido('skills', 'estudio', 'SKILL.md')
        rotina, resto = skill.split('Brief de rotina', 1)[1].split('Brief de card', 1)
        for nome, texto in (('rotina', rotina), ('card', resto.split('Lições:', 1)[0]), ('tarefa', corrido('skills', 'tarefa', 'SKILL.md'))):
            with self.subTest(nome):
                self.assertRegex(texto, PEDE)

    def test_o_brief_do_haiku_termina_com_o_exemplo(self):
        """No Haiku só o pedido não pega: 0 de 5 descrições em português com ele, 9 de 9 com o par de exemplos no fim do
        brief (Lucy, rotina entrada, 21/12/2026, às 22:25 e às 22:55). O brief não diz o nome da ferramenta."""
        brief = corrido('skills', 'estudio', 'SKILL.md').split('Brief de rotina', 1)[1].split('Brief de card', 1)[0]
        self.assertRegex(brief, r'modelo=haiku')
        exemplo = 'Na `description` de cada comando, escreva "Ler a rotina <rotina>", nunca "Read the <rotina> routine".'
        self.assertIn(exemplo, brief)
        self.assertEqual(brief.split(exemplo, 1)[1].strip(), '', 'o exemplo é a última coisa do brief')


if __name__ == '__main__':
    unittest.main()

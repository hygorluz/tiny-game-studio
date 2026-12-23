"""A aba Jogos: os painéis dos três jogos têm a mesma altura.

Cada painel acabava onde o texto dele acabava. A nota do marco tem um tamanho em cada jogo, e as três molduras ficavam
com alturas diferentes. Desde o EST-nn o recado "Para você" é o primeiro bloco do painel, e a nota, o último. A altura na tela é medida na captura; aqui ficam
as regras do tema que a garantem, nas três larguras do palco.
"""
import os
import re
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
TEMA = os.path.join(AQUI, '..', '..', 'estudio', 'tema', 'tema.css')


class TestPaineisDaMesmaAltura(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(TEMA, encoding='utf-8') as fh:
            cls.css = re.sub(r'/\*.*?\*/', '', fh.read(), flags=re.S)

    def regra(self, seletor):
        achadas = re.findall(r'(?:^|\})\s*' + re.escape('html.tema-c ' + seletor) + r'\s*\{([^}]*)\}', self.css, flags=re.M)
        self.assertEqual(len(achadas), 1, seletor)
        return dict((p.strip() for p in d.split(':', 1)) for d in achadas[0].split(';') if d.strip())

    def test_o_estande_estica_ate_o_mais_alto_da_fila(self):
        fila = self.regra('#parede .estandes')
        self.assertEqual(fila['align-items'], 'stretch')
        # a fila tem a altura do estande mais alto, não a da parede: numa tela alta o painel não vai até o rodapé
        self.assertEqual(fila['flex'], 'none')
        self.assertEqual(self.regra('#parede .rodape')['margin-top'], 'auto')

    def test_o_painel_enche_o_estande_e_o_recado_e_o_primeiro_bloco(self):
        estande, painel = self.regra('.estande'), self.regra('.painel-jogo')
        self.assertEqual((estande['display'], estande['flex-direction']), ('flex', 'column'))
        self.assertEqual((painel['display'], painel['flex-direction']), ('flex', 'column'))
        self.assertEqual(painel['flex'], '1 0 auto')
        self.assertEqual(self.regra('.recado')['margin'], '0 0 12px')
        with open(os.path.join(os.path.dirname(TEMA), 'tema.js'), encoding='utf-8') as fh:
            self.assertIn('l.recado + l.estagio + l.marco + l.progresso + l.producao + l.equipe + l.testes + l.nota', fh.read())

    def test_no_palco_apertado_quem_estica_e_a_linha_do_painel(self):
        # abaixo de 1208 px a capa e o nome dividem a linha de cima, e a sobra vai toda para a linha do painel
        estande = self.regra('#parede.apertada .estande')
        self.assertEqual(estande['grid-template-rows'], 'auto 1fr')
        self.assertNotIn('align-items', estande)


if __name__ == '__main__':
    unittest.main()

"""na aba Liga, o nome comprido quebra a linha e nunca sai cortado com reticências."""
import os
import re
import unittest

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTUDIO = os.path.join(os.path.dirname(PAINEL), 'estudio')
CORTA = r'ellipsis|nowrap|overflow(-x)?:\s*(hidden|clip)|line-clamp'
# as regras que vestem um nome na aba: o ranking (pessoa e setor), a patente embaixo dele e o pódio do bônus
NOMES = ('.lrank .nm', '.lrank .nm .cargo', '.bonus-b .g b')


def ler(*partes):
    with open(os.path.join(*partes), encoding='utf-8') as f:
        return f.read()


def regras(css, seletor):
    """O corpo de toda regra que termina no seletor, inclusive as do tema, que vêm com html.tema-c na frente."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    return [corpo for lista, corpo in re.findall(r'([^{}]+)\{([^{}]*)\}', css)
            if any(re.sub(r'^html\.tema-c ', '', s.strip()) == seletor for s in lista.split(','))]


class TestNomesDaLiga(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pagina = ler(PAINEL, 'dashboard', 'index.html')
        cls.pagina, cls.css = pagina, pagina[pagina.index('<style>') + 7:pagina.index('</style>')]

    def test_a_pagina_nao_corta_nome(self):
        for seletor in NOMES:
            with self.subTest(seletor):
                achadas = regras(self.css, seletor)
                self.assertTrue(achadas, f'{seletor} sumiu da página: o teste não olhou nada')
                for corpo in achadas:
                    self.assertNotRegex(corpo, CORTA)

    def test_o_nome_comprido_quebra_a_linha(self):
        for seletor in ('.lrank .nm', '.bonus-b .g b'):
            with self.subTest(seletor):
                self.assertIn('overflow-wrap:anywhere', ''.join(regras(self.css, seletor)))

    def test_o_podio_tem_no_maximo_tres_por_fileira(self):
        """Com cinco lado a lado, "Professor" não cabe na coluna e sai partido ("Profess" e "or")."""
        podio, lugar = (''.join(regras(self.css, s)) for s in ('.bonus-b .topn', '.bonus-b .g'))
        self.assertIn('display:flex', podio)                       # a página manda uma coluna por pessoa: o flex a ignora
        self.assertIn('flex-wrap:wrap', podio)
        base = int(re.search(r'flex:1 1 (\d+)%', lugar).group(1))
        self.assertGreater(base * 4, 100)

    def test_o_tema_do_estudio_nao_volta_a_cortar(self):
        tema = ler(ESTUDIO, 'tema', 'tema.css')
        for seletor in NOMES:
            for corpo in regras(tema, seletor):
                self.assertNotRegex(corpo, CORTA, seletor)

    def test_a_aba_usa_so_as_regras_conferidas(self):
        """Se a Liga ganhar outra classe de nome, este teste pede que ela entre em NOMES."""
        i = self.pagina.index('function renderLiga(')
        aba = self.pagina[i:self.pagina.index('\n}\n', i)]
        self.assertIn('class="lrank"', aba)
        self.assertEqual(set(re.findall(r'class="(\w*rank)"', aba)), {'lrank'})


if __name__ == '__main__':
    unittest.main()

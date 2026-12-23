"""A cara nova do painel: a base de estilo do tema, a letra de pixel presa à cena e a peça "retrato"."""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
TEMA = os.path.join(RAIZ, 'estudio', 'tema')


def ler(*partes):
    with open(os.path.join(*partes), encoding='utf-8') as fh:
        return fh.read()


class CaraNova(unittest.TestCase):
    def setUp(self):
        self.cara, self.lateral, self.css = ler(TEMA, 'cara.css'), ler(TEMA, 'cara-lateral.css'), ler(TEMA, 'tema.css')
        self.pagina = ler(RAIZ, 'painel', 'dashboard', 'index.html')

    def test_a_base_vem_antes_de_qualquer_regra_do_tema(self):
        """O navegador ignora o @import que vem depois de uma regra."""
        sem_nota = re.sub(r'/\*.*?\*/', '', self.css, flags=re.S).strip()
        self.assertRegex(sem_nota, r"^@import url\('cara\.css'\);\s*@import url\('cara-lateral\.css'\);")

    def test_nada_vem_de_fora(self):
        for css in (self.cara, self.lateral):
            self.assertNotRegex(css, r'https?:|@import|@font-face|url\(')

    def test_a_letra_de_pixel_e_da_cena_e_nao_da_tela_inteira(self):
        self.assertNotIn('html.tema-c #app *,', self.css)
        lista = re.search(r'html\.tema-c #app :where\((.+)\) \* \{', self.css)[1]
        self.assertIn('#quadro', lista)
        for nova in ('#telas', '#abas', '#conteudo', '#lente', '#toasts', '#dica', '#mais-abaixo'):
            self.assertNotIn(nova, lista)
        for css in (self.cara, self.lateral):
            self.assertNotIn('Pixel Operator', css)
        for nova in ('#hud', '#dock', '#times', '.lado-palco', '#parede', '#mural', '#folha-gerente'):
            self.assertNotIn(nova, lista)

    def test_toda_aba_da_lateral_usa_a_base(self):
        self.assertIn('<div id="conteudo" class="cv">', self.pagina)
        self.assertNotIn('CARA_NOVA', self.pagina)

    def test_a_regra_geral_da_letra_nao_vence_a_de_cada_botao_do_menu(self):
        """Num :is() com `#conteudo.cv`, a regra de todas as letras pesava mais que a do botão: dois botões do menu saíam menores."""
        self.assertNotRegex(self.cara, r':is\([^)]*#telas[^)]*\.cv[^)]*\) \*')

    def test_o_estilo_da_lateral_fecha_toda_chave(self):
        limpo = re.sub(r'/\*.*?\*/', '', self.lateral, flags=re.S)
        self.assertEqual(limpo.count('{'), limpo.count('}'))

    def test_as_regras_da_lateral_deixam_a_liga_de_fora(self):
        """O peso de dois ids do cara-lateral.css vencia as regras da Liga: o retrato da semana encolheu de 116 para 40 px."""
        self.assertIn('c.dataset.mostra = aba', self.pagina)
        limpo = re.sub(r'/\*.*?\*/', '', self.lateral, flags=re.S)
        self.assertIn('#conteudo', limpo)
        self.assertEqual(re.findall(r'#conteudo(?!:where\(:not\(\[data-mostra="liga"\]\)\)).{0,40}', limpo), [])

    def test_as_barras_de_uma_lista_tem_a_mesma_regua(self):
        """Com a coluna do número em `auto`, cada linha tinha uma barra de largura própria, e a comparação mentia."""
        colunas = re.search(r'\.lrank \{[^}]*grid-template-columns: ([^;]+);', self.cara)[1]
        self.assertIn('var(--v)', colunas)
        self.assertNotIn('auto', colunas)

    def test_todo_retrato_do_manifesto_tem_o_arquivo(self):
        pasta = os.path.join(TEMA, 'arte', 'retratos')
        for quem in json.loads(ler(pasta, 'manifesto.json'))['retratos']:
            with self.subTest(quem):
                self.assertTrue(os.path.isfile(os.path.join(pasta, quem + '.webp')))


class Retratos(unittest.TestCase):
    """Os retratos em 3D: a regra é do lugar, o do CEO segue a figura dele, e a chegada deles não toca na cena."""

    def setUp(self):
        self.js, self.pagina = ler(TEMA, 'tema.js'), ler(RAIZ, 'painel', 'dashboard', 'index.html')

    def test_abaixo_de_24_px_todos_sao_de_pixel_e_o_ceo_segue_a_figura(self):
        corte = re.search(r'const MENOR_3D = .*?\nconst retratoDe = [^\n]+', self.js, re.S)[0]
        conta = "const RETRATOS = new Map([['mina', 'M'], ['ceo', 'C']]); let figuraCeo = 'ceo';" + corte + \
            "const r = [retratoDe({id: 'mina'}, 22), retratoDe({id: 'mina'}, 36), retratoDe({id: 'ceo'}, 38), retratoDe({id: 'x'}, 36), retratoDe(null, 36)];" \
            "figuraCeo = 'rei'; r.push(retratoDe({id: 'ceo'}, 38)); console.log(JSON.stringify(r));"
        r = subprocess.run(['node', '-e', conta], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout), [None, 'M', 'C', None, None, None])

    def test_a_chegada_dos_retratos_nao_toca_na_cena(self):
        chega = re.search(r'function retratosChegaram\(\) \{.*?\n\}', self.js, re.S)[0]
        for da_cena in ('instalarTema', 'aoEstado', 'irCamera', 'medir('):
            self.assertNotIn(da_cena, chega)

    def test_a_pagina_diz_ao_tema_o_tamanho_do_lugar(self):
        self.assertIn('TEMA?.retrato?.(f, tam)', self.pagina)

    def test_o_rosto_baixo_tem_corte_proprio_na_etiqueta(self):
        """36x30, cortada pelo alto: sem isto, quem tem o rosto baixo no desenho perde os olhos."""
        tema = ler(TEMA, 'tema.js')
        chaves = set(re.findall(r"'(\w+)'", re.search(r'ROSTO_BAIXO = new Set\(\[(.*?)\]', tema)[1]))
        self.assertLessEqual(chaves, {f['id'] for f in tomllib.loads(ler(RAIZ, 'estudio', 'organograma.toml'))['funcionario']})
        self.assertIn("TEMA.rostoBaixo?.(f) ? ' baixo'", ler(RAIZ, 'painel', 'dashboard', 'index.html'))
        self.assertRegex(ler(TEMA, 'cara-tela.css'), r'#app#app \.time-j \.ret img\.foto\.baixo \{ object-position: 50% 100%; \}')


class PorOsRetratos(unittest.TestCase):
    """estudio/ferramentas/retratos/por.py: copia, refaz o manifesto e escreve a origem; com um defeito, nada muda."""

    def setUp(self):
        sys.path.insert(0, os.path.join(RAIZ, 'estudio', 'ferramentas', 'retratos'))
        import por
        self.por, tmp = por, tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa, self.de = os.path.join(tmp.name, 'casa'), os.path.join(tmp.name, 'de')
        os.makedirs(os.path.join(self.casa, por.PASTA))
        os.makedirs(self.de)
        self.escrever('estudio/organograma.toml', '[[funcionario]]\nid = "mina"\n[[funcionario]]\nid = "lucy"\n')
        self.escrever('estudio/estudio.toml', '[estudio]\nfigura_ceo = "ceo"\n')
        self.escrever(por.ORIGEM, '# origem\n\n[[peca]]\narquivo = "a.png"\nsha256 = "x"\n')

    def escrever(self, c, t):
        with open(os.path.join(self.casa, c), 'w', encoding='utf-8') as fh:
            fh.write(t)

    def webp(self, chave, lado=256, alfa=16, fim=b''):
        lados = (lado - 1).to_bytes(3, 'little') * 2
        with open(os.path.join(self.de, chave + '.webp'), 'wb') as fh:
            fh.write(b'RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0' + bytes([alfa, 0, 0, 0]) + lados + fim)

    def pecas(self):
        return {p['arquivo'].split('/')[-1]: p for p in tomllib.loads(ler(self.casa, self.por.ORIGEM))['peca']}

    def test_poe_e_o_ceo_fica_fora_da_copia(self):
        self.webp('mina')
        self.webp('ceo')
        self.assertEqual(self.por.por(self.casa, self.de, 'AZL-3'), (['ceo', 'mina'], ['lucy']))
        self.assertEqual(json.loads(ler(self.casa, self.por.PASTA, 'manifesto.json')), {'retratos': ['ceo', 'mina']})
        self.assertEqual({k: p.get('vai') for k, p in self.pecas().items()}, {'a.png': None, 'ceo.webp': False, 'mina.webp': True})
        antes = ler(self.casa, self.por.ORIGEM)
        self.por.por(self.casa, self.de, 'AZL-4')      # os mesmos arquivos: nada muda, nem o card
        self.assertEqual(ler(self.casa, self.por.ORIGEM), antes)
        self.webp('mina', fim=b'novo')
        self.por.por(self.casa, self.de, 'AZL-4')
        self.assertEqual((self.pecas()['mina.webp']['card'], self.pecas()['ceo.webp']['card'], len(self.pecas())), ('AZL-4', 'AZL-3', 3))

    def test_quem_esta_entrando_vale_pela_figura_que_ja_esta_no_tema(self):
        # a contratação espera a arte, então o retrato chega antes da pessoa no organograma
        self.webp('nova')
        with self.assertRaisesRegex(ValueError, 'nova.webp: ninguém da equipe'):
            self.por.por(self.casa, self.de, 'AZL-3')
        os.makedirs(os.path.join(self.casa, self.por.FIGURAS))
        open(os.path.join(self.casa, self.por.FIGURAS, 'nova.png'), 'wb').close()
        self.assertEqual(self.por.por(self.casa, self.de, 'AZL-3')[0], ['nova'])

    def test_com_um_defeito_diz_todos_e_nada_muda(self):
        self.webp('mina')
        self.webp('ninguem')
        self.webp('lucy', lado=512, alfa=0)
        antes = ler(self.casa, self.por.ORIGEM)
        with self.assertRaises(ValueError) as e:
            self.por.por(self.casa, self.de, 'AZL-3')
        for trecho in ('ninguem.webp: ninguém da equipe', 'lucy.webp: 512x512', 'lucy.webp: sem fundo transparente'):
            self.assertIn(trecho, str(e.exception))
        self.assertEqual(ler(self.casa, self.por.ORIGEM), antes)
        self.assertEqual(os.listdir(os.path.join(self.casa, self.por.PASTA)), [])


class CaraEmVoltaDaCena(unittest.TestCase):
    """A parte 2b: o topo, as faixas, os quadros, as abas Jogos, Perguntas e Gerente, e o rodapé (cara-tela.css)."""

    def setUp(self):
        self.tela, self.js = re.sub(r'/\*.*?\*/', '', ler(TEMA, 'cara-tela.css'), flags=re.S), ler(TEMA, 'tema.js')

    def test_a_folha_e_ligada_e_nada_vem_de_fora(self):
        self.assertIn("@import url('cara-tela.css');", ler(TEMA, 'tema.css'))
        self.assertNotRegex(self.tela, r'https?:|@import|@font-face|url\(|Pixel Operator')

    def test_nenhuma_regra_entra_na_cena(self):
        for da_cena in ('#quadro', '#mundo', '#rotulos', '.gente', '.cracha', '.zona', '.fala', '.placa-sub', '#afastar'):
            self.assertNotRegex(self.tela, re.escape(da_cena) + r'(?![\w-])')

    def test_a_faixa_cresce_para_cima_sem_mexer_no_predio(self):
        """O lugar do prédio sai da altura antiga da barra; o que a faixa ganha só sobe o começo dela."""
        medir = self.js[self.js.index('function medir() {'):self.js.index('function nitidez(')]
        sobe = int(re.search(r'const SOBE_FAIXA = (\d+);', self.js)[1])
        self.assertNotIn('SOBE_FAIXA', medir[:medir.index('Object.assign(quadro.style')])
        self.assertIn('hy -= alta;', medir)
        self.assertIn('#times.alta { height: %dpx; }' % (40 + sobe), self.tela)

    def test_ninguem_trabalhando_se_le_e_tem_outra_forma(self):
        self.assertIn("trabalham ? trabalham + ' trabalhando' : 'Ninguém trabalhando'", self.js)
        self.assertRegex(self.tela, r'\.vivo\.parado::before \{ background: none; box-shadow: inset')
        self.assertRegex(self.tela, r'\.time-card\.parado small::before \{ background: none; box-shadow: inset')

    def test_na_conversa_cada_um_tem_o_seu_lado(self):
        self.assertRegex(self.tela, r"\.msg\.de-dono \{[^}]*margin: 0 54px 20px auto")
        self.assertIn("m.via === 'painel' ? ' do-painel' : ''", self.js)      # o painel não prova quem digitou: sem o retrato do dono


if __name__ == '__main__':
    unittest.main()

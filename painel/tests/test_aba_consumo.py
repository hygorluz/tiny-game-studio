"""a aba Consumo sem os menores do crítico da INT-nn, sem os dois defeitos vistos em 2026-12-21, e com a
tabela inteira dentro da lateral.

O teste roda o trecho de consumo da página no Node, com dados de mentira, e lê o HTML que sai: dois modelos nunca saem
iguais (nem sem a cor), o dourado é só de "saída", os números do eixo ficam fora das barras, o milhão tem casa fixa.

Rodar: python3 -m unittest discover -s painel/tests
"""
import json
import os
import re
import shutil
import struct
import subprocess
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
PAINEL = os.path.dirname(AQUI)
RAIZ = os.path.dirname(PAINEL)

MODELOS = ['claude-opus-5-5', 'claude-opus-5-6', 'claude-sonnet-5-5', 'claude-sonnet-5-6', 'claude-haiku-5-5', 'claude-fable-5-2', 'gpt-6.3-astra']
OURO = 'var(--s4)'


def ler(*caminho):
    with open(os.path.join(*caminho), encoding='utf-8') as fh:
        return fh.read()


def soma(total, **x):
    return dict({'total': total, 'custo': total / 1e6, 'entrada': total // 100, 'saida': total // 50, 'cache_escrita': total // 20,
                 'cache_leitura': total // 2, 'chamadas': 10}, **x)


def periodo(modelos):
    return {'resumo': soma(2_580_000_000, custo=1217.06, cache_pct=97.3, subagentes=229, media_subagente=8_300_000),
            'origem': {'gerente': soma(260_000_000), 'subagentes': soma(1_900_000_000), 'sessoes': soma(246_000_000), 'fora': soma(174_000_000)},
            'fora': soma(174_000_000, sessoes=32, subagentes=19),
            'funcionarios': [soma(n, id=f'f{i}', nome=f'Pessoa {i}', setor='x') for i, n in enumerate((252_000_000, 11_000_000, 10_800_000))],
            'modelos': [soma(9_000_000, modelo=m, subagentes=3, sessoes=1) for m in modelos], 'rotinas': [], 'cards': []}


CONSUMO = {'gerado': 1797896113, 'dias': 14, 'fonte': 'teste', 'precos': {},
           'periodos': {'hoje': periodo(MODELOS[1:3]), '14d': periodo(MODELOS)},      # hoje só dois modelos: o filtro não muda a cara deles
           'por_dia': [{'dia': f'2026-12-{d:02}', 'total': 2_580_000_000 if d == 21 else 1_290_000_000, 'custo': 1217.06, 'chamadas': 9,
                        'modelos': {m: 1_000_000 * (i + 40) for i, m in enumerate(MODELOS)}} for d in range(8, 22)]}

CASCA = r"""
const $ = () => ({clientWidth: 410}), TEMA = {fora: 'Fora do estúdio'}, setorDe = {}, funcDe = {}, aba = '', renderPainel = () => {};
const estado = {modelos: {forte: 'opus', medio: 'sonnet', rapido: 'haiku', astra: 'gpt-6.3-astra', emergencia: 'fable'}, funcionarios: []};
const esc = s => String(s ?? ''), plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`, hora = () => '20:35', refCard = c => c, detalhe = (id, nome, corpo) => corpo ? `<details><summary>${nome}</summary>${corpo}</details>` : '';
"""
FIM = r"""
consumo = JSON.parse(process.argv.at(-1)); consumoBusca = performance.now();
const sai = {fmt: [11e6, 11.5e6, 99.96e6, 252e6, 2.5e9, 1.28e9, 45e3].map(fmtTok), nivel: COR_MODELO('forte')};
for (const [k, p, m] of [['hoje', 'hoje', 'tokens'], ['tudo', '14d', 'tokens'], ['custo', '14d', 'custo']]) { consPeriodo = p; consMetrica = m; sai[k] = renderConsumo(); }
process.stdout.write(JSON.stringify(sai));
"""


class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        if not node:
            raise unittest.SkipTest('sem node nesta máquina')
        pagina = ler(PAINEL, 'dashboard', 'index.html')
        trecho = "const retratoF = () => '';" + pagina[pagina.index('const pessoaL ='):pagina.index('const htmlOutros =')] + pagina[pagina.index('let consumo = null'):pagina.index('// ---------------------------------------------------------------- Liga')]
        r = subprocess.run([node, '-e', CASCA + trecho + FIM, '--', json.dumps(CONSUMO)], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise AssertionError(r.stderr[-2000:])
        cls.sai = json.loads(r.stdout)

    def bloco(self, titulo, tela='tudo'):
        """o HTML de um bloco .grafico, pelo começo do título dele"""
        return next(b for b in self.sai[tela].split('<div class="grafico">')[1:] if b.startswith(f'<div class="tit">{titulo}'))


class TestAbaConsumo(Tela):
    def amostras(self, tela='tudo'):
        """nome do modelo -> o fundo da amostra dele na legenda de "Tokens por dia\""""
        return dict((nome, fundo) for fundo, nome in re.findall(r'<span><i style="background:([^"]*)"></i>([^<]*)</span>', self.bloco('Tokens por dia', tela)))

    def test_dois_modelos_nunca_saem_iguais_nem_sem_a_cor(self):
        am = self.amostras()
        self.assertEqual(len(am), len(MODELOS))
        self.assertEqual(len(set(am.values())), len(MODELOS), am)
        # sem a cor sobra o desenho: o que está antes da vírgula que a separa (o liso não tem nenhum)
        desenhos = {n: re.findall(r"url\('([^']*)'\)", f) for n, f in am.items()}
        self.assertEqual(len({str(d) for d in desenhos.values()}), len(MODELOS), desenhos)
        self.assertEqual([n for n, d in desenhos.items() if not d], ['Opus 5.6'])
        # a versão anterior sai em tom mais escuro da mesma família
        self.assertIn('color-mix(in srgb, var(--s1) 62%', am['Opus 5.5'])
        self.assertIn('color-mix(in srgb, var(--s2) 62%', am['Sonnet 5.5'])

    def test_o_grafico_usa_o_mesmo_desenho_da_legenda_e_o_filtro_nao_o_muda(self):
        svg = self.bloco('Tokens por dia')
        padroes = re.findall(r'<pattern id="(cons-mod-\d+)".*?</pattern>', svg)
        self.assertEqual(len(padroes), len(MODELOS))
        usados = set(re.findall(r'fill="url\(#(cons-mod-\d+)\)"', svg))
        self.assertEqual(usados, set(padroes))
        self.assertEqual(self.amostras('hoje'), self.amostras('tudo'))
        # e a barra de "Modelos mais requisitados" repete o fundo da legenda
        for tela in ('hoje', 'tudo'):
            linhas = re.findall(r'<i class="bola" style="background:([^"]*)"></i> ([^<]*)</span>', self.bloco('Modelos mais', tela))
            self.assertTrue(linhas)
            for fundo, nome in linhas:
                self.assertEqual(fundo, self.amostras()[nome], (tela, nome))

    def test_o_dourado_e_so_da_saida(self):
        ranking = self.bloco('Quem mais gasta')
        self.assertIn(f'background:{OURO}"></i>saída', ranking)
        for titulo in ('Tokens por dia', 'Modelos mais', 'Por origem'):
            self.assertNotIn(OURO, self.bloco(titulo), titulo)

    def test_numeros_do_eixo_ficam_fora_das_barras(self):
        for tela, titulo, eixo in (('tudo', 'Tokens por dia', ['1,29 bi', '2,58 bi']), ('custo', 'Custo estimado por dia', ['US$ 609', 'US$ 1.217'])):
            with self.subTest(tela=tela):
                svg = self.bloco(titulo, tela)
                marcas = re.findall(r'<text class="eixo" x="([\d.]+)"[^>]*text-anchor="end"[^>]*>([^<]*)</text>', svg)
                self.assertEqual([t for _, t in marcas], eixo)
                barras = [float(x) for x in re.findall(r'<rect x="([\d.]+)" y=', svg)]
                self.assertEqual(len(barras), 14 * (len(MODELOS) if tela == 'tudo' else 1))
                self.assertLess(max(float(x) for x, _ in marcas), min(barras))
                # e o texto inteiro cabe na coluna: a letra do tema tem 7 px em média
                self.assertGreaterEqual(min(float(x) for x, _ in marcas), 7 * max(len(t) for _, t in marcas))

    def test_milhao_abaixo_de_cem_tem_sempre_uma_casa(self):
        self.assertEqual(self.sai['fmt'], ['11,0 mi', '11,5 mi', '100 mi', '252 mi', '2,50 bi', '1,28 bi', '45 mil'])
        self.assertIn('>11,0 mi<', self.bloco('Quem mais gasta'))

    def test_nenhum_valor_quebra_no_meio(self):
        nb = '\u00a0'
        self.assertIn(f'>10{nb}·{nb}3{nb}sub · US${nb}9,00<', self.bloco('Modelos mais', 'custo'))
        self.assertIn(f'hoje US${nb}1.217,06 · média dos dias com uso US${nb}1.217,06', self.bloco('Custo estimado por dia', 'custo'))

    def test_a_barra_de_origem_diz_o_que_mostra_e_o_de_fora_tem_cor_propria(self):
        b = self.bloco('Por origem')
        self.assertNotIn('Gerente × subagentes', self.sai['tudo'])
        fundos = re.findall(r'<span><i style="background:([^"]*)"></i>', b)
        self.assertEqual((len(fundos), len(set(fundos))), (4, 4))
        self.assertIn('url(', fundos[3])                      # o de fora também se separa sem a cor: é o único listrado

    def test_o_cabecalho_do_ranking_deixa_espaco_para_os_nomes(self):
        # em 1440x900 só cabiam 6 nomes: a nota do que é de fora vem depois da lista, e o número grande não quebra a linha
        b = self.bloco('Quem mais gasta')
        self.assertLess(b.index('id="cons-fora"'), b.index('Pessoa 0'))
        self.assertLess(b.index('Pessoa 2'), b.index('id="cons-fora-nota"'))
        self.assertIn('Não contam para nenhum funcionário.', b)
        self.assertIn('<div class="v">US$ 1.217</div>', self.sai['tudo'])

    def test_a_ficha_mostra_o_nivel_na_cor_dele(self):
        self.assertEqual(self.sai['nivel'], 'var(--s1)')      # "Forte" saía cinza, ao lado do Opus azul

    def test_bloco_com_grafico_nunca_aparece_so_com_o_titulo(self):
        js = ler(RAIZ, 'estudio', 'tema', 'tema.js')
        corte = js[js.index('function maisAbaixoJa()'):js.index('let maisPedido = 0;')]
        # a tabela fechada não aparece, mas tem medida: contava como linha cortada e subia a dobra
        self.assertIn("const fechado = x => x.closest('details:not([open]) > :not(summary)');", corte)
        self.assertEqual(corte.count('fechado('), 2)
        self.assertIn("[...g.children].find(x => !x.matches('.tit, .sub, .leg'))", corte)
        self.assertIn('if (d && (dado instanceof SVGElement ? d.bottom > corte + 1 : d.top >= corte - 1)) corte = b.top;', corte)



def largura_da_letra(caminho):
    """(texto, corpo) -> largura em px, com os avanços da própria fonte (cmap formato 4 e hmtx)"""
    with open(caminho, 'rb') as fh:
        d = fh.read()
    u16 = lambda o: struct.unpack('>H', d[o:o + 2])[0]
    tab = {d[12 + 16 * i:16 + 16 * i]: struct.unpack('>I', d[20 + 16 * i:24 + 16 * i])[0] for i in range(u16(4))}
    c = tab[b'cmap']
    m = next(c + struct.unpack('>I', d[c + 8 + 8 * i:c + 12 + 8 * i])[0] for i in range(u16(c + 2)) if (u16(c + 4 + 8 * i), u16(c + 6 + 8 * i)) == (3, 1))
    n = u16(m + 6)                                             # dobro do número de trechos
    em, longos = u16(tab[b'head'] + 18), u16(tab[b'hhea'] + 34)

    def avanco(ch):
        for i in range(0, n, 2):
            if ord(ch) <= u16(m + 14 + i):
                ini, delta, ro = u16(m + 16 + n + i), u16(m + 16 + 2 * n + i), u16(m + 16 + 3 * n + i)
                if ord(ch) < ini:
                    break
                g = (ord(ch) + delta) % 65536 if not ro else u16(m + 16 + 3 * n + i + ro + 2 * (ord(ch) - ini))
                return u16(tab[b'hmtx'] + 4 * min(g, longos - 1))
        raise AssertionError(f'a fonte não tem {ch!r}')
    return lambda texto, corpo=16: sum(avanco(ch) for ch in texto) * corpo / em


class TestTabelaCabeNaLateral(Tela):
    """a tabela de "Quem mais gasta" rolava para o lado com o tema (7 colunas numa lateral de 410 px)."""
    # lateral 410, menos a borda dela (2), o respiro da lista (12 de cada lado) e a borda e o respiro do bloco (2 + 8)
    DENTRO = 410 - 2 - 24 - 20

    def colunas(self):
        css = ler(RAIZ, 'estudio', 'tema', 'tema.css')
        r = re.search(r'\.tab-cons tr \{ display: grid; grid-template-columns: ([^;]+);', css)
        if not r:
            return None
        cols = r[1].split()
        sobra = (self.DENTRO - sum(int(c[:-2]) for c in cols if c.endswith('px'))) / max(1, cols.count('1fr'))
        return [sobra if c == '1fr' else int(c[:-2]) for c in cols]

    def test_cada_coluna_cabe_o_titulo_e_o_maior_valor(self):
        larg = largura_da_letra(os.path.join(RAIZ, 'estudio', 'tema', 'fontes', 'PixelOperator-Bold.ttf'))
        tabela = self.bloco('Quem mais gasta').split('<table class="tab-cons">')[1].split('</table>')[0]
        titulos = re.findall(r'<th>([^<]*)</th>', tabela)
        self.assertEqual(titulos, ['Funcionário', 'Tokens', 'Entrada', 'Saída', 'Cache escr.', 'Cache lido', 'US$'])
        maiores = ['99,9 mi', '9,99 bi', '999 mil']                         # os formatos mais largos de fmtTok
        precisa = [max(larg(x) for x in [*t.split(), *(maiores if t != 'US$' else ['9.999,99'])]) for t in titulos[1:]]   # a casa toda gastou 3.688 em 14 dias
        cols = self.colunas()
        # antes, as sete lado a lado: só os títulos, os valores e o respiro de 4 px de cada lado já passavam da lateral
        self.assertGreater(larg('Funcionário') + sum(precisa) + 7 * 8, self.DENTRO)
        self.assertIsNotNone(cols, 'as sete colunas seguem numa linha só')
        self.assertEqual(len(cols), len(precisa))
        for t, tem, quer in zip(titulos[1:], cols, precisa):
            self.assertGreaterEqual(tem, quer + 4, t)                       # e 4 px entre uma coluna e a outra

    def test_o_nome_ocupa_uma_linha_so_dele_e_a_pessoa_nao_se_parte_na_dobra(self):
        css, js = ler(RAIZ, 'estudio', 'tema', 'tema.css'), ler(RAIZ, 'estudio', 'tema', 'tema.js')
        self.assertIn('html.tema-c .tab-cons :is(th, td):first-child { grid-column: 1 / -1;', css)
        self.assertRegex(js, r"const INTEIROS = '[^']*\.tab-cons tr,")

    def test_o_custo_da_tabela_sai_em_portugues(self):
        self.assertIn('<td>252,00</td>', self.bloco('Quem mais gasta'))      # era 252.00

if __name__ == '__main__':
    unittest.main()

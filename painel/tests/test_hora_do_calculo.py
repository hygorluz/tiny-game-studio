"""EST-nn, a metade da página: a ficha da pessoa e "Tokens do setor hoje" dizem de quando é o cálculo.

Depois de reiniciar o painel, a ficha mostrava "nenhum token" e o setor zero até o primeiro cálculo acabar. O servidor
passou a mandar o último cálculo do dia e a hora dele (`consumo_em`); aqui o trecho da página roda no Node, com dados de
mentira, nos três estados: em dia, recalculando e sem cálculo de hoje.

Rodar: python3 -m unittest discover -s painel/tests
"""
import json
import os
import shutil
import subprocess
import unittest

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GASTO = {'total': 12_500_000, 'custo': 34.5, 'entrada': 10, 'saida': 20, 'cache_escrita': 30, 'cache_leitura': 40, 'chamadas': 7}
MODELO = {'configurado': {'modelo': 'claude-opus-5-6', 'esforco': 'xhigh', 'rotinas': []}, 'fonte': 'configurado'}
FUNCIONARIOS = [
    {'id': 'ana', 'nome': 'Ana', 'setor': 'casa', 'modelo': MODELO, 'consumo': {'hoje': GASTO, 'periodo': GASTO, 'dias': 14}},
    {'id': 'bia', 'nome': 'Bia', 'setor': 'casa', 'modelo': MODELO, 'consumo': None},
]
SEM_GASTO = [dict(f, consumo=None) for f in FUNCIONARIOS]
CASOS = {                                       # o estado que o servidor manda em cada caso
    'em_dia': (FUNCIONARIOS, {'gerado': 1000, 'recalculando_desde': None}),
    'recalculando': (FUNCIONARIOS, {'gerado': 1000, 'recalculando_desde': 2000}),
    'sem_calculo': (SEM_GASTO, {'gerado': None, 'recalculando_desde': 2000}),
    'sem_campo': (FUNCIONARIOS, None),          # servidor anterior a este card
}

CASCA = r"""
Date.prototype.toDateString = () => 'hoje';        // as horas de mentira são de hoje, em qualquer hora que o teste rode
const TEMA = null, setorDe = {}, aba = '', renderPainel = () => {}, esc = s => String(s ?? '');
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`, hora = ts => ({1000: '21:50', 2000: '22:05'})[ts], textoCard = c => c;
let estado = {modelos: {forte: 'opus'}, funcionarios: []}, funcDe = {}, achados = {};
const $ = () => ({clientWidth: 410}), document = {querySelectorAll: s => Object.keys(achados).filter(k => s.includes(k)).flatMap(k => achados[k])};
"""
FIM = r"""
const casos = JSON.parse(process.argv.at(-1)), sai = {}, limpo = h => h.replace(/<br>/g, '\n').replace(/<[^>]+>/g, '').replace(/\u00a0/g, ' ');
const por = ([fs, em]) => { estado = {modelos: estado.modelos, funcionarios: fs, consumo_em: em ?? undefined}; funcDe = Object.fromEntries(fs.map(f => [f.id, f])); };
const tela = () => ({ana: limpo(htmlConsumoFunc(funcDe.ana, true)), bia: limpo(htmlConsumoFunc(funcDe.bia, true)),
                     lista: limpo(htmlConsumoFunc(funcDe.ana)), lista_bia: limpo(htmlConsumoFunc(funcDe.bia)), setor: limpo(htmlConsumoSetor('casa'))});
for (const k in casos) { por(casos[k]); sai[k] = tela(); }
// a gaveta aberta durante o cálculo, e o cálculo que chega depois
const parte = dataset => ({dataset, outerHTML: 'calculando'});
const ficha = parte({consFunc: 'ana', ficha: ''}), item = parte({consFunc: 'ana'}), setor = parte({consSetor: 'casa'});
achados = {'data-cons-func': [ficha, item], 'data-cons-setor': [setor]};
por(casos.em_dia); renovarConsumo();
sai.depois = {ficha: limpo(ficha.outerHTML), item: limpo(item.outerHTML), setor: limpo(setor.outerHTML)};
process.stdout.write(JSON.stringify(sai));
"""


class TestHoraDoCalculo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(PAINEL, 'dashboard', 'index.html'), encoding='utf-8') as fh:
            cls.pagina = fh.read()

    def tela(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('sem node nesta máquina')
        p = self.pagina
        trecho = p[p.index('let consumo = null'):p.index('// ---------------------------------------------------------------- Liga')]
        r = subprocess.run([node, '-e', CASCA + trecho + FIM, '--', json.dumps(CASOS)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return json.loads(r.stdout)

    def test_em_dia_a_ficha_e_o_setor_dizem_a_hora(self):
        t = self.tela()['em_dia']
        for onde in ('ana', 'bia', 'setor'):
            self.assertTrue(t[onde].endswith('\nÚltimo cálculo: 21:50'), t[onde])
        self.assertIn('Hoje: 12,5 mi tokens', t['ana'])
        self.assertIn('Hoje: nenhum token', t['bia'])                 # com o cálculo feito, zero é verdade
        self.assertIn('Tokens do setor hoje: 12,5 mi · US$ 34,50 estimado', t['setor'])

    def test_na_lista_do_setor_a_hora_sai_uma_vez_so(self):
        t = self.tela()
        for caso in ('em_dia', 'recalculando'):
            self.assertNotIn('cálculo', t[caso]['lista'] + t[caso]['lista_bia'])

    def test_recalculando_diz_as_duas_horas(self):
        t = self.tela()['recalculando']
        for onde in ('ana', 'setor'):
            self.assertTrue(t[onde].endswith('Último cálculo: 21:50 · recalculando desde 22:05'), t[onde])
        self.assertIn('12,5 mi', t['setor'])

    def test_sem_calculo_de_hoje_diz_calculando_e_nunca_zero(self):
        t = self.tela()['sem_calculo']
        self.assertEqual(t['setor'], 'Tokens do setor hoje: calculando desde 22:05')
        for onde in ('ana', 'bia', 'lista', 'lista_bia'):
            self.assertTrue(t[onde].endswith('Hoje: calculando desde 22:05'), t[onde])
            self.assertNotIn('nenhum token', t[onde])

    def test_servidor_sem_o_campo_segue_como_antes(self):
        t = self.tela()['sem_campo']
        self.assertEqual(t['setor'], 'Tokens do setor hoje: 12,5 mi · US$ 34,50 estimado')
        self.assertTrue(t['bia'].endswith('Hoje: nenhum token'))
        self.assertNotIn('cálculo', t['ana'])

    def test_a_gaveta_aberta_troca_o_calculando_pelo_numero(self):
        t = self.tela()['depois']
        self.assertIn('12,5 mi', t['ficha'])
        self.assertIn('Último cálculo: 21:50', t['ficha'])
        self.assertNotIn('cálculo', t['item'])
        self.assertIn('12,5 mi', t['setor'])
        aplicar = self.pagina[self.pagina.index('function aplicar(novo){'):self.pagina.index('function agendarRender(){')]
        self.assertIn('if (outroCalculo) renovarConsumo();', aplicar)
        self.assertLess(aplicar.index('const outroCalculo'), aplicar.index('estado = novo'))      # compara antes de trocar


if __name__ == '__main__':
    unittest.main()

"""a pergunta aberta por um clique parava com a primeira linha sob a faixa fixa do topo da aba Perguntas.

A `abrirPerguntas` e a `margensDoMural` de verdade rodam num mural de mentira que rola como o do navegador: a
`scrollIntoView` põe o cartão no alto da área à vista, menos a margem de rolagem (`scroll-padding-top`) do mural.

Rode da raiz: python3 -m unittest discover -s painel/tests
"""
import json
import os
import shutil
import subprocess
import unittest

TEMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'estudio', 'tema', 'tema.js')
MURAL = r"""
const fs = require('fs'), js = fs.readFileSync(process.argv[1], 'utf8'), {faixa, cartoes, alto} = JSON.parse(process.argv[2]);
const entre = (a, b) => { const i = js.indexOf(a), f = js.indexOf(b, i); if (i < 0 || f < 0) throw new Error('sumiu do tema.js: ' + (i < 0 ? a : b)); return js.slice(i, f); };
const px = v => parseFloat(v) || 0, CSS = {escape: x => x}, setTimeout = () => 0;
let tela = 'estudio';
const total = faixa + 16 + cartoes.length * (cartoes[0] + 16);
const lista = cartoes.map((h, i) => ({dataset: {card: 'P' + i}, classList: {add() {}, remove() {}}, y: faixa + 16 + i * (h + 16),
  scrollIntoView() { mural.scrollTop = Math.max(0, Math.min(this.y - px(mural.style.scrollPaddingTop), total - alto)); }}));
const cab = {offsetHeight: faixa};
const mural = {style: {}, scrollTop: 0, querySelector: s => s === '.mural-cab' ? cab : lista.find(c => s === `[data-card="${c.dataset.card}"]`) || null};
const temMargem = js.includes('function margensDoMural() {'), margens = temMargem ? entre('const PE_DO_MURAL', 'function muralMais() {') : '';
const abrir = new Function('mural', 'CSS', 'setTimeout', `let tela = ''; ${margens}
  const porTela = () => { ${temMargem ? 'margensDoMural();' : ''} }; ${entre('function abrirPerguntas(card) {', '// "Aguardando você"')}; return abrirPerguntas;`)(mural, CSS, setTimeout);
console.log(JSON.stringify(lista.map(c => { mural.scrollTop = 0; abrir(c.dataset.card); return c.y - mural.scrollTop - faixa; })));      // quanto o cartão fica abaixo da faixa
"""

# Quem escuta o Tab, com o foco andando entre a tecla e o quadro seguinte, como no navegador.
TAB = r"""
const js = require('fs').readFileSync(process.argv[1], 'utf8'), {tela, key, alvo} = JSON.parse(process.argv[2]);
const i = js.indexOf("document.addEventListener('keydown', ev => {\n  if (ev.key !== 'Tab'"); if (i < 0) throw new Error('sumiu do tema.js: quem escuta o Tab');
const feitos = [], quadros = [], cartao = {nome: 'cartao', classes: new Set(['sob-dobra']), scrollIntoView: o => feitos.push(['cartao', o.block])};
cartao.classList = {remove: c => cartao.classes.delete(c)};
const bloco = {scrollIntoView: o => feitos.push(['bloco', o.block])};
const foco = {closest: s => s === '.perg-c' ? cartao : alvo === 'bloco' ? bloco : null};
const document = {activeElement: null, addEventListener: (t, f) => { document.ouvir = f; }};
const mural = {contains: a => a === foco, querySelectorAll: () => cartao.classes.has('sob-dobra') ? [cartao] : []};
new Function('document', 'mural', 'tela', 'requestAnimationFrame', 'muralMais', js.slice(i, js.indexOf('\n});\n', i) + 5))(document, mural, tela, f => quadros.push(f), () => feitos.push(['dobra']));
document.ouvir({key}); const focavel = !cartao.classes.has('sob-dobra');
if (alvo !== 'fora') document.activeElement = foco; for (const f of quadros) f();
console.log(JSON.stringify({focavel, feitos}));
"""


class TestPerguntaAVista(unittest.TestCase):
    def rodar(self, codigo, entrada):
        node = shutil.which('node')
        if not node:
            self.skipTest('não avaliado: sem Node nesta máquina')
        r = subprocess.run([node, '-e', codigo, TEMA, json.dumps(entrada)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return json.loads(r.stdout)

    def abrir_cada(self, faixa):
        return self.rodar(MURAL, {'faixa': faixa, 'cartoes': [600] * 6, 'alto': 900})

    def test_a_pergunta_aberta_comeca_abaixo_da_faixa(self):
        # a faixa numa linha (44 px) e quebrada em três, com o aviso de que nada leva a resposta ao Gerente (104 px)
        for faixa in (44, 104):
            with self.subTest(faixa=faixa):
                abaixo = self.abrir_cada(faixa)
                self.assertEqual(abaixo[:-1], [16] * 5)            # o vão de sempre entre a faixa e o cartão
                self.assertGreaterEqual(abaixo[-1], 16)            # a última: a lista acaba antes, e ela fica mais embaixo

    def test_a_margem_e_medida_a_cada_desenho_e_rolagem(self):
        with open(TEMA, encoding='utf-8') as f:
            js = f.read()
        mais = js[js.index('function muralMais() {'):js.index("mural.addEventListener('scroll', muralMais")]
        self.assertIn('margensDoMural();', mais)
        self.assertIn('fundo = r.bottom - PE_DO_MURAL', mais)      # a tira do pé: a mesma medida na dobra e na margem

    def test_o_tab_traz_para_a_vista_o_bloco_que_recebe_o_foco(self):
        # a resposta e a lista do que ela destrava entram inteiras; na chave e no "abrir o card", o cartão. O cartão que
        # saiu da dobra (visibility: hidden, sem foco) volta antes de o foco andar, e a dobra é medida depois
        ver = lambda alvo, tela='perguntas', key='Tab': self.rodar(TAB, {'tela': tela, 'key': key, 'alvo': alvo})
        self.assertEqual(ver('bloco'), {'focavel': True, 'feitos': [['bloco', 'nearest'], ['dobra']]})
        self.assertEqual(ver('cartao'), {'focavel': True, 'feitos': [['cartao', 'nearest'], ['dobra']]})
        self.assertEqual(ver('fora'), {'focavel': True, 'feitos': [['dobra']]})
        # nas outras abas e nas outras teclas (a letra digitada na resposta), nada anda
        self.assertEqual(ver('bloco', tela='estudio'), {'focavel': False, 'feitos': []})
        self.assertEqual(ver('bloco', key='a'), {'focavel': False, 'feitos': []})


if __name__ == '__main__':
    unittest.main()

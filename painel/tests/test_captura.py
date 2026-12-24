"""a captura do painel (`bin/estudio captura`) com a máquina carregada.

Antes a ferramenta morava num rascunho, sem teste. Com carga alta ela fotografava a tela pela metade (letras faltando
nos crachás), desistia do Chrome em 10 s e às vezes não saía depois de gravar o `sonda.json`. Aqui o Chrome é o de
verdade, atrás de um atalho que o faz falhar uma vez, abrir tarde e deixar um filho segurando o cano da saída.
"""
import http.server
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ESTUDIO = os.path.join(RAIZ, 'bin', 'estudio')
FONTE = os.path.join(RAIZ, 'estudio', 'tema', 'fontes', 'PixelOperator-Bold.ttf')
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
# O Chrome de verdade aparece no Dock de quem está na máquina: só no CI, ou com o pedido dito no ambiente
COM_CHROME = os.path.exists(CHROME) and bool(os.environ.get('CI') or os.environ.get('ESTUDIO_TESTA_CHROME'))
SEM_CHROME = 'não avaliado: ' + ('esta máquina não tem o Chrome do Mac' if not os.path.exists(CHROME) else
                                 'falta o node ou o pkill, ou o pedido ESTUDIO_TESTA_CHROME=1 para abrir o Chrome')
ATRASO = 11         # s: mais do que os 10 s em que a ferramenta antiga desistia

ESTILO = "<!doctype html><meta charset=utf-8><style>@font-face{font-family:F;src:url(/fonte%s.ttf)}body{margin:20px;font:32px F}</style>"
TEXTO = '<p>Sala do Conselho · Krempe 0123456789</p>'
PAGINAS = {
    '/ja': ESTILO % '' + TEXTO,
    '/fonte-tarde': ESTILO % '-tarde' + TEXTO,
    # as letras entram aos poucos durante 3 s. O número na frente nunca se repete: só com as letras, que voltam ao começo a cada
    # 0,8 s, duas fotos numa máquina lenta caíam no mesmo ponto da volta e saíam iguais no meio do caminho (visto no CI do Mac)
    '/aos-poucos': ESTILO % '' + '<p id=p>&nbsp;</p><script>const T="Sala do Conselho · Krempe 0123456789",t0=performance.now();'
                   'const f=()=>{const d=performance.now()-t0;p.textContent=d>3000?T:Math.floor(d/40)+T.slice(0,1+Math.floor(d/40)%20);'
                   'if(d<=3000)requestAnimationFrame(f)};f()</script>',
    '/nunca': '<!doctype html><p id=p style="position:absolute;left:300px;top:200px">0</p><script>let n=0;'
              'const f=()=>{p.textContent=++n;requestAnimationFrame(f)};f()</script>',
    # as luzes da cena com ?parado=1: a animação anda com o tempo do quadro, e a caixa pára em 100 px depois de 1,5 s
    '/luzes': '<!doctype html><style>i{position:absolute;top:0;left:0;width:20px;height:20px;background:#a00}#c{top:90px}#v{top:60px;transition:left 1.5s}'
              '@keyframes k{50%{left:300px}}#c{animation:k 1s infinite}</style><i id=l></i><i id=c></i><i id=v></i><script>'
              'let T=0,u=0;const f=t=>{T+=Math.min(.1,(t-u)/1000);u=t;l.style.left=20+20*Math.sin(T*3)+"px";requestAnimationFrame(f)};'
              'requestAnimationFrame(f);setTimeout(()=>{v.style.left="100px"},300)</script>',
    # o relógio e os dados ao vivo do painel: mudam a cada 20 ms e a tela, sozinha, nunca pararia
    '/ao-vivo': '<!doctype html><p id=r>0</p><p id=d>0</p><script>let n=0,m=0;setInterval(()=>{r.textContent=++n},20);'
                'new EventSource("/eventos").addEventListener("estado",()=>{d.textContent=++m})</script>',
    # uma página que vê o 404 e não lê o corpo dele, como fazia a do painel sem passagem de turno
    '/sem-ler': '<!doctype html><p id=p>-</p><script>fetch("/api/falta").then(r=>{p.textContent=r.status})</script>',
    '/pela-metade': '<!doctype html><p id=p>-</p><script>fetch("/api/metade").then(r=>{p.textContent=r.status})</script>',
    '/sem-resposta': '<!doctype html><p id=p>-</p><script>fetch("/api/muda").then(r=>{p.textContent=r.status})</script>',
}
NAO_HA = b'{"erro": "nenhuma passagem gravada"}'


class Servidor(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/eventos':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b'event: estado\ndata: {}\n\n')
                    self.wfile.flush()
                    time.sleep(0.02)
            except OSError:
                return
        if self.path.startswith('/api/'):
            if self.path == '/api/muda':
                time.sleep(60)
            self.send_response(404)
            self.send_header('Content-Length', str(len(NAO_HA)))
            self.send_header('Cache-Control', 'no-store')      # como o painel: sem ele o Chrome avisa o fim mesmo assim
            self.end_headers()
            self.wfile.write(NAO_HA[:10] if self.path == '/api/metade' else NAO_HA)
            self.wfile.flush()
            if self.path == '/api/metade':
                time.sleep(60)
            return
        if self.path.startswith('/fonte') and self.path.endswith('.ttf'):
            if 'tarde' in self.path:
                time.sleep(4)
            tipo = 'font/ttf'
            with open(FONTE, 'rb') as fh:
                corpo = fh.read()
        else:
            tipo, corpo = 'text/html; charset=utf-8', PAGINAS.get(self.path, '').encode()
        self.send_response(200 if corpo else 404)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        pass


def png(caminho, w, h, pintados=()):
    """Um PNG RGB branco, com os pixels (x, y) de `pintados` em preto."""
    linhas = b''.join(b'\0' + b''.join(b'\0\0\0' if (x, y) in pintados else b'\xff\xff\xff' for x in range(w)) for y in range(h))

    def pedaco(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    with open(caminho, 'wb') as fh:
        fh.write(b'\x89PNG\r\n\x1a\n' + pedaco(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                 + pedaco(b'IDAT', zlib.compress(linhas)) + pedaco(b'IEND', b''))


def captura(*args, **env):
    return subprocess.run([ESTUDIO, 'captura', *args], env=dict(os.environ, **env), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=900)


@unittest.skipUnless(shutil.which('node'), 'não avaliado: sem node nesta máquina')
class TestCompararCapturas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='comparar-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in ('antes', 'agora'):
            os.makedirs(os.path.join(self.tmp, p))

    def comparar(self):
        r = captura('comparar', os.path.join(self.tmp, 'antes'), os.path.join(self.tmp, 'agora'))
        return r.returncode, r.stdout + r.stderr

    def test_diz_quantos_pixels_mudaram_e_onde(self):
        for p in ('antes', 'agora'):
            png(os.path.join(self.tmp, p, 'igual.png'), 40, 30, {(1, 1)})
        self.assertEqual(self.comparar(), (0, 'igual.png: iguais\n1 de 1 pares iguais\n'))
        png(os.path.join(self.tmp, 'antes', 'muda.png'), 40, 30)
        png(os.path.join(self.tmp, 'agora', 'muda.png'), 40, 30, {(5, 7), (9, 8)})
        rc, dito = self.comparar()
        self.assertEqual(rc, 1)
        self.assertIn('muda.png: DIFERENTES, 2 de 1200 pixels, na caixa x 5, y 7, 5x2', dito)

    def test_foto_sem_par_e_pasta_vazia_nao_passam(self):
        rc, dito = self.comparar()
        self.assertEqual(rc, 2, dito)
        self.assertIn('não avaliado', dito)
        for nome in ('antes/a.png', 'agora/a.png', 'antes/b.png', 'agora/c.instavel.png'):
            png(os.path.join(self.tmp, nome), 4, 4)
        rc, dito = self.comparar()
        self.assertEqual(rc, 1, dito)
        self.assertIn('b.png: só em', dito)


@unittest.skipUnless(shutil.which('node'), 'não avaliado: sem node nesta máquina')
class TestNomesRepetidos(unittest.TestCase):
    """EST-nn. Quatro trabalhos com um recorte "sala" cada um gravavam os quatro em sala.png, um por cima do outro, e a
    captura dizia que estava tudo certo. No lugar do Chrome, um atalho que só deixa um sinal de que foi chamado."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='nomes-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.chrome, self.chamado = os.path.join(self.tmp, 'chrome.sh'), os.path.join(self.tmp, 'chamado')
        with open(self.chrome, 'w', encoding='utf-8') as fh:
            fh.write(f'#!/bin/bash\nprintf "%s\\n" "$@" >"{self.chamado}"\n')
        os.chmod(self.chrome, 0o755)

    def pedir(self, *trabalhos):
        arq, saida = os.path.join(self.tmp, 'trabalhos.json'), os.path.join(self.tmp, 'fotos')
        with open(arq, 'w', encoding='utf-8') as fh:
            json.dump([{'url': 'http://127.0.0.1:9/', **t} for t in trabalhos], fh)
        r = captura(arq, saida, TMPDIR=self.tmp, CAPTURA_CHROME=self.chrome, CAPTURA_TENTATIVAS='1')
        abriu = os.path.exists(self.chamado)
        if abriu:
            with open(self.chamado, encoding='utf-8') as fh:
                self.argumentos = fh.read().splitlines()
            os.remove(self.chamado)
        return r.returncode, r.stdout + r.stderr, abriu, os.path.exists(saida)

    def test_recusa_antes_de_abrir_o_chrome_e_diz_os_nomes(self):
        sala = [{'nome': 'sala', 'clip': [0, 0, 9, 9]}]
        rc, dito, abriu, gravou = self.pedir({'nome': 'dia', 'recortes': sala}, {'nome': 'noite', 'recortes': sala}, {'nome': 'outra'})
        self.assertEqual((rc, abriu, gravou), (2, False, False), dito)
        self.assertIn('"sala" (recorte de dia, recorte de noite)', dito)
        self.assertNotIn('outra', dito)
        for lista, nome in (([{'nome': 'a'}, {'nome': 'a'}], '"a" (trabalho, trabalho)'),
                            ([{'nome': 'a', 'recortes': [{'nome': 'A'}]}], '"a" (trabalho, recorte de a)'),         # o disco do Mac não os distingue
                            ([{'nome': 'a', 'quadros': 3}, {'nome': 'a-q2'}], '"a-q2" (quadro de a, trabalho)'),
                            ([{'nome': 'a', 'quadros': 1}, {'nome': 'a', 'quadros': 1}], '"a" (trabalho, só quadros, trabalho, só quadros)')):
            rc, dito, abriu, gravou = self.pedir(*lista)
            self.assertEqual((rc, abriu, gravou), (2, False, False), dito)
            self.assertIn(nome, dito)

    def test_lista_sem_repeticao_segue(self):
        # quem só tira quadros não grava <nome>.png: um recorte dele pode ter esse nome
        rc, dito, abriu, _ = self.pedir({'nome': 'a', 'quadros': 2, 'recortes': [{'nome': 'a'}, {'nome': 'a-q3'}]}, {'nome': 'b'})
        self.assertTrue(abriu, dito)
        self.assertNotIn('mesmo nome', dito)

    def test_o_chrome_nao_toca_nas_chaves_de_ninguem(self):
        """com outra pasta pessoal, o Chrome abria na tela o pedido das chaves do Mac. Aqui ele não abre: só se leem os
        argumentos que a captura lhe daria."""
        _, dito, abriu, _ = self.pedir({'nome': 'a'})
        self.assertTrue(abriu, dito)
        self.assertIn('--headless=new', self.argumentos)
        for arg in ('--use-mock-keychain', '--password-store=basic'):
            self.assertIn(arg, self.argumentos)


@unittest.skipUnless(shutil.which('node') and COM_CHROME, SEM_CHROME)
class TestCaptura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='captura-')
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Servidor)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        cls.addClassCleanup(srv.server_close)
        cls.addClassCleanup(srv.shutdown)
        cls.base = f'http://127.0.0.1:{srv.server_address[1]}'
        # 1ª vez: sai sem abrir. 2ª: abre só depois de ATRASO s, com um filho que segura o cano da saída por 10 min.
        cls.atalho = os.path.join(cls.tmp, 'chrome.sh')
        with open(cls.atalho, 'w', encoding='utf-8') as fh:
            fh.write(f'#!/bin/bash\ncd "{cls.tmp}"\nif [ ! -f vez ]; then touch vez; exit 3; fi\n'
                     f'sleep 600 & echo $! > filho\nsleep {ATRASO}\nexec "{CHROME}" "$@"\n')
        os.chmod(cls.atalho, 0o755)
        cls.addClassCleanup(cls.matar_filho)
        cls.fotos = os.path.join(cls.tmp, 'fotos')
        cls.r = cls.rodar(cls.fotos, [
            {'nome': 'ja', 'url': '/ja'}, {'nome': 'fonte-tarde', 'url': '/fonte-tarde'},
            {'nome': 'aos-poucos', 'url': '/aos-poucos'},
            # o `antes` só põe na página, 1 s depois, o que o `ate` espera
            {'nome': 'aba', 'url': '/ja', 'antes': 'setTimeout(() => document.body.append(document.createElement("b")), 1000)', 'depois': 1,
             'limite': 20, 'ate': 'document.querySelector("b")', 'medir': '!!document.querySelector("b")'},
            {'nome': 'luzes', 'url': '/luzes', 'medir': 'new Promise(ok => { const a = [l, c, v].map(e => e.getBoundingClientRect().left); '
                                                        'setTimeout(() => ok([a[2], [l, c].map((e, i) => e.getBoundingClientRect().left !== a[i])]), 270); })'},
            {'nome': 'ao-vivo', 'url': '/ao-vivo', 'medir': 'new Promise(ok => { const a = [+r.textContent, +d.textContent]; '
                                                            'setTimeout(() => ok([+r.textContent - a[0], +d.textContent - a[1]]), 600); })'},
        ], CAPTURA_CHROME=cls.atalho)
        cls.saiu = time.time()
        cls.dito = cls.r.stdout + cls.r.stderr

    @classmethod
    def matar_filho(cls):
        try:
            with open(os.path.join(cls.tmp, 'filho'), encoding='utf-8') as fh:
                pid = int(fh.read())
            if pid > 1:                     # 0 derrubaria o grupo de processos deste próprio teste
                os.kill(pid, signal.SIGKILL)
        except (OSError, ValueError):
            pass

    @classmethod
    def rodar(cls, saida, trabalhos, **env):
        os.makedirs(saida, exist_ok=True)
        arq = os.path.join(saida, 'trabalhos.json')
        for t in trabalhos:
            t.update(url=cls.base + t['url'] if t['url'].startswith('/') else t['url'], w=800, h=400, exemplo=False, sonda=False)
            t.setdefault('espera', 1)
        with open(arq, 'w', encoding='utf-8') as fh:
            json.dump(trabalhos, fh)
        return captura(arq, saida, TMPDIR=cls.tmp, **env)

    def sonda(self):
        with open(os.path.join(self.fotos, 'sonda.json'), encoding='utf-8') as fh:
            return json.load(fh)

    def ler(self, nome):
        with open(os.path.join(self.fotos, nome + '.png'), 'rb') as fh:
            return fh.read()

    def test_espera_o_chrome_que_falha_e_depois_abre_tarde_e_diz_quanto(self):
        self.assertEqual(self.r.returncode, 0, self.dito)
        self.assertIn('tentativa 1 de 3: o Chrome saiu sem abrir o DevTools em', self.dito)
        self.assertRegex(self.dito, r'DevTools em \d+\.?\d* s \(tentativa 2 de 3, carga \d+\)')
        segundos = float(self.dito.split('DevTools em ')[-1].split(' s')[0])
        self.assertGreaterEqual(segundos, ATRASO)

    def test_o_chrome_que_nunca_abre_vira_uma_linha_com_o_tempo_todo(self):
        mudo = os.path.join(self.tmp, 'mudo.sh')
        with open(mudo, 'w', encoding='utf-8') as fh:
            fh.write('#!/bin/bash\nexec sleep 600\n')
        os.chmod(mudo, 0o755)
        r = self.rodar(os.path.join(self.tmp, 'mudo'), [{'nome': 'x', 'url': '/ja'}],
                       CAPTURA_CHROME=mudo, CAPTURA_ESPERA_CHROME='0.5', CAPTURA_TENTATIVAS='2')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stderr, r'^captura: o Chrome não abriu o DevTools: 2 tentativas, \d+\.?\d* s ao todo, carga \d+\n$')

    def test_sai_sozinha_depois_do_sonda_json(self):
        """Um filho do Chrome com o cano da saída aberto não prende o processo."""
        gravou = os.path.getmtime(os.path.join(self.fotos, 'sonda.json'))
        self.assertLess(self.saiu - gravou, 60)
        with open(os.path.join(self.tmp, 'filho'), encoding='utf-8') as fh:
            os.kill(int(fh.read()), 0)                       # o filho ainda estava lá: não foi ele que soltou o processo
        pid = int(self.dito.split('chrome pid ')[1].split(':')[0])
        self.assertRaises(ProcessLookupError, os.kill, pid, 0)
        self.assertEqual([p for p in os.listdir(self.tmp) if p.startswith('captura-chrome-')], [])

    def test_espera_a_fonte(self):
        self.assertEqual(self.ler('fonte-tarde'), self.ler('ja'))

    def test_so_aceita_duas_fotos_iguais(self):
        self.assertEqual(self.ler('aos-poucos'), self.ler('ja'))
        foto = self.sonda()['aos-poucos']['fotos']['aos-poucos']
        self.assertTrue(foto['estavel'])
        self.assertGreaterEqual(foto['fotos'], 2)

    def test_segura_o_relogio_e_os_dados_ao_vivo_e_depois_solta(self):
        s = self.sonda()['ao-vivo']
        self.assertTrue(s['fotos']['ao-vivo']['estavel'], self.dito)
        self.assertGreater(min(s['medida']), 0, 'o relógio ou os dados não voltaram a andar depois da foto')

    def test_ate_vale_depois_do_antes(self):
        """Falhava: o `ate` era cobrado antes do `antes`, que é quem abre a aba, e a página nunca ficava pronta."""
        s = self.sonda()['aba']
        self.assertNotIn('falha', s)
        self.assertTrue(s['fotos']['aba']['estavel'] and s['medida'])

    def test_congela_a_animacao_que_nao_para_e_deixa_a_transicao_acabar(self):
        """Com ?parado=1 as luzes do estúdio seguem andando: a foto sai de um instante só, e depois a cena volta a andar."""
        s = self.sonda()['luzes']
        self.assertTrue(s['fotos']['luzes']['estavel'], self.dito)
        self.assertTrue(s['fotos']['luzes']['congelada'])
        self.assertEqual(s['medida'], [100, [True, True]])
        self.assertFalse(self.sonda()['ja']['fotos']['ja']['congelada'])

    def test_404_que_chegou_inteiro_nao_reprova_e_rede_que_carrega_reprova(self):
        """EST-nn. Numa resposta com `Cache-Control: no-store`, o Chrome só avisa que o pedido acabou quando a página lê o
        corpo. O painel sem passagem de turno respondia assim, 404, a /api/passagem, a página não lia o corpo, e a foto era
        reprovada por "falta 1 pedido(s) de rede" com a resposta inteira já na máquina."""
        pasta = os.path.join(self.tmp, 'rede')
        r = self.rodar(pasta, [{'nome': 'inteiro', 'url': '/sem-ler', 'limite': 15, 'medir': 'p.textContent'},
                               {'nome': 'metade', 'url': '/pela-metade', 'limite': 3}, {'nome': 'muda', 'url': '/sem-resposta', 'limite': 3}])
        dito = r.stdout + r.stderr
        with open(os.path.join(pasta, 'sonda.json'), encoding='utf-8') as fh:
            s = json.load(fh)
        self.assertNotIn('falha', s['inteiro'], dito)
        self.assertTrue(s['inteiro']['fotos']['inteiro']['estavel'])
        self.assertEqual(s['inteiro']['medida'], '404')
        self.assertIn(f'rede 404: {self.base}/api/falta', s['inteiro']['erros'])                       # segue dito, sem reprovar
        for nome in ('metade', 'muda'):
            self.assertRegex(s[nome].get('falha', ''), r'^a página não ficou pronta em .*: falta 1 pedido\(s\) de rede$', dito)
        self.assertEqual(r.returncode, 1, dito)
        self.assertIn('1 de 1 fotos paradas, 2 trabalho(s) reprovado(s)', dito)

    def test_tela_que_nao_para_e_pagina_fora_do_ar_reprovam(self):
        pasta = os.path.join(self.tmp, 'ruins')
        os.makedirs(pasta)
        for nome in ('nunca', 'fora', 'falta'):                                                 # sobras de outra rodada
            shutil.copy(os.path.join(self.fotos, 'ja.png'), os.path.join(pasta, nome + '.png'))
        r = self.rodar(pasta, [{'nome': 'nunca', 'url': '/nunca', 'limite': 2}, {'nome': 'fora', 'url': 'http://127.0.0.1:9/'},
                               {'nome': 'falta', 'url': '/ja', 'limite': 2, 'ate': 'document.querySelector("b")'},
                               {'nome': 'movel', 'url': '/nunca', 'movel': True}])
        dito = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, dito)
        self.assertRegex(dito, r'nunca: REPROVADA, a tela não parou em \d+ fotos .*pixels, na caixa x 3\d\d, y 2\d\d')
        self.assertRegex(dito, r'fora: REPROVADA, a página não abriu')
        self.assertRegex(dito, r'falta: REPROVADA, a página não ficou pronta em .*falta "document.querySelector')
        self.assertIn('movel: não avaliada', dito)
        self.assertIn('0 de 2 fotos paradas, 3 trabalho(s) reprovado(s)', dito)
        nomes = sorted(f for f in os.listdir(pasta) if f.endswith('.png'))
        self.assertEqual(nomes, ['falta.instavel.png', 'movel.png', 'nunca.instavel.png'])


@unittest.skipUnless(shutil.which('node') and shutil.which('pkill') and COM_CHROME, SEM_CHROME)
class TestSobras(unittest.TestCase):
    """EST-nn. Com a máquina carregada, um auxiliar do Chrome sobrevivia ao principal, sem pai, por minutos. O atalho põe
    ao lado do Chrome de verdade um auxiliar assim: com a pasta de perfil na linha de comando e surdo ao SIGTERM."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix='sobras-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(self.matar)
        self.atalho, teimoso = os.path.join(self.tmp, 'chrome.sh'), os.path.join(self.tmp, 'teimoso.py')
        with open(teimoso, 'w', encoding='utf-8') as fh:
            fh.write('import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(600)\n')
        with open(self.atalho, 'w', encoding='utf-8') as fh:
            fh.write(f'#!/bin/bash\n"{sys.executable}" -I "{teimoso}" --type=renderer "$@" >/dev/null 2>&1 &\nexec "{CHROME}" "$@"\n')
        os.chmod(self.atalho, 0o755)
        # o Chrome de outra captura, que não é desta e tem de continuar de pé
        self.vizinho = subprocess.Popen([sys.executable, '-I', teimoso, '--type=renderer', f'--user-data-dir={self.tmp}/captura-chrome-vizinha'])
        self.addCleanup(self.vizinho.wait)
        self.addCleanup(self.vizinho.kill)

    def meus(self):
        linhas = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True, text=True).stdout.splitlines()
        return [int(x.split(None, 1)[0]) for x in linhas if f'--user-data-dir={self.tmp}/captura-chrome-' in x and 'captura-chrome-vizinha' not in x]

    def matar(self):
        for pid in self.meus():
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    def abrir(self, pagina, **t):
        arq = os.path.join(self.tmp, 'trabalhos.json')
        with open(arq, 'w', encoding='utf-8') as fh:
            json.dump([{'nome': 'x', 'url': 'data:text/html,' + pagina, 'w': 400, 'h': 200, 'exemplo': False, 'sonda': False, 'espera': 1, **t}], fh)
        p = subprocess.Popen([ESTUDIO, 'captura', arq, os.path.join(self.tmp, 'fotos')], env=dict(os.environ, TMPDIR=self.tmp, CAPTURA_CHROME=self.atalho),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def limpou(self, espera, dito):
        """Nada desta captura de pé nem no disco, em até `espera` s, e o vizinho intacto."""
        ate = time.time() + espera
        while True:
            resto = self.meus(), [p for p in os.listdir(self.tmp) if p.startswith('captura-chrome-')]
            if resto == ([], []) or time.time() > ate:
                break
            time.sleep(0.2)
        self.assertEqual(resto, ([], []), dito)
        self.assertIsNone(self.vizinho.poll(), 'a captura fechou o Chrome de outra')

    def test_nada_sobra_quando_termina_e_quando_desiste(self):
        for pagina, t, saida in (('<p>oi', {}, 0), ('<p>oi', {'ate': 'document.querySelector("b")', 'limite': 1}, 1)):
            with self.subTest(saida=saida):
                p = self.abrir(pagina, **t)
                dito = p.communicate(timeout=300)[0]
                self.assertEqual(p.returncode, saida, dito)
                self.limpou(0, dito)

    def test_nada_sobra_quando_a_interrompem(self):
        for sinal, espera in ((signal.SIGTERM, 0), (signal.SIGINT, 0), (signal.SIGKILL, 20)):        # do SIGKILL quem cuida é a guarda
            with self.subTest(sinal=sinal):
                p = self.abrir('<p>oi', ate='document.querySelector("b")', limite=120)
                dito = p.stdout.readline()
                self.assertIn('DevTools em', dito)
                self.assertGreater(len(self.meus()), 2, 'não avaliado: o Chrome e o auxiliar não estavam de pé')
                p.send_signal(sinal)
                p.wait(60)
                self.limpou(espera, dito)


if __name__ == '__main__':
    unittest.main()

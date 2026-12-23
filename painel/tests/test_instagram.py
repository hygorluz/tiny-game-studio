"""a chave do Instagram. Tudo contra uma Meta de mentira em 127.0.0.1; nenhum teste fala com a de verdade."""

import contextlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlsplit

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PAINEL)
import instagram  # noqa: E402

TOKEN = 'EAA' + 'segredo0' * 12
QUATRO = ['instagram_basic', 'instagram_content_publish', 'instagram_manage_insights', 'instagram_manage_messages']
# A lista fechada, escrita outra vez aqui de propósito: endereço novo só entra se alguém mexer nos dois lugares
PERMITIDOS = {('GET', '/v27.0/me/assigned_instagram_accounts'), ('GET', '/v27.0/me/permissions'),
              ('GET', '/v27.0/{id}/content_publishing_limit'), ('POST', '/v27.0/{id}/media'),
              ('POST', '/ig-api-upload/v27.0/{id}'), ('GET', '/v27.0/{id}'), ('POST', '/v27.0/{id}/media_publish'),
              ('GET', '/v27.0/{id}/media'), ('GET', '/v27.0/{id}/insights')}


class MetaFalsa:
    def __init__(self):
        self.contas, self.escopos = ['jogo_oficial'], QUATRO
        self.erro, self.desvio, self.pedidos = None, '', []
        falsa = self

        class Pedido(BaseHTTPRequestHandler):
            def responder(self):
                corpo = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('latin-1')
                u = urlsplit(self.path)
                falsa.pedidos.append((self.command, u.path, self.path, self.headers.get('Authorization')))
                if falsa.desvio:
                    self.send_response(302)
                    self.send_header('Location', falsa.desvio)
                    self.end_headers()
                    return
                http, dado = falsa.responder(u.path, corpo)
                bruto = json.dumps(dado).encode()
                self.send_response(http)
                self.send_header('Content-Length', str(len(bruto)))
                self.end_headers()
                self.wfile.write(bruto)

            do_GET = do_POST = do_PUT = do_DELETE = responder

            def log_message(self, *_):
                pass

        self.servidor = ThreadingHTTPServer(('127.0.0.1', 0), Pedido)
        self.url = f'http://127.0.0.1:{self.servidor.server_port}'
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def responder(self, caminho, corpo):
        def erro(codigo):                                        # a Meta às vezes repete a chave no texto do erro
            return 400, {'error': {'code': codigo, 'message': f'bad token {TOKEN}'}}
        if self.erro:
            return erro(self.erro)
        if caminho.endswith('/assigned_instagram_accounts'):
            return 200, {'data': [{'id': '1', 'username': c} for c in self.contas]}
        if caminho.endswith('/permissions'):
            return 200, {'data': [{'permission': p, 'status': 'granted'} for p in self.escopos]}
        return erro(100)                                         # o que a Meta de verdade deu ao pedido do prazo

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


class TestInstagram(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix='instagram-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.config('[[jogo]]\nchave = "JOG"\nnome = "J"\ninstagram = "jogo_oficial"\n[[jogo]]\nchave = "OUT"\nnome = "O"\n')
        self.meta = MetaFalsa()
        self.addCleanup(self.meta.fechar)
        self.pasta = os.path.join(self.tmp, 'chaves')
        self.arq = os.path.join(self.pasta, 'instagram-jog.txt')
        for p in (mock.patch.dict(os.environ, ESTUDIO_INSTAGRAM_API=self.meta.url, ESTUDIO_INSTAGRAM_PASTA=self.pasta),
                  mock.patch.object(instagram, 'HOME', self.tmp)):
            p.start()
            self.addCleanup(p.stop)

    def config(self, texto):
        with open(os.path.join(self.tmp, 'estudio.toml'), 'w', encoding='utf-8') as fh:
            fh.write('[estudio]\nnome = "E"\nsigla = "EST"\n' + texto)

    def colar(self, valor=TOKEN, modo=0o600):
        os.makedirs(self.pasta, exist_ok=True)
        with open(self.arq, 'w') as fh:
            fh.write(f'token = {valor}\n')
        os.chmod(self.arq, modo)

    def rodar(self, *args):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = instagram.main(list(args))
        tudo = o.getvalue() + e.getvalue()
        self.assertNotIn('segredo0', tudo)
        for metodo, caminho, inteiro, cab in self.meta.pedidos:
            self.assertIn((metodo, re.sub(r'/\d+(?=/|$)', '/{id}', caminho)), PERMITIDOS)
            self.assertNotIn('segredo0', inteiro)
        return rc, tudo

    def test_preparar_cria_so_para_o_dono_e_nao_apaga(self):
        rc, saida = self.rodar('--preparar')
        self.assertEqual(rc, 0, saida)
        self.assertIn(f'open -e "{self.arq}"', saida)
        self.assertEqual(stat.S_IMODE(os.stat(self.arq).st_mode), 0o600)
        self.assertEqual(self.rodar('--conferir')[0], 3)
        self.colar()
        self.assertEqual(self.rodar('--preparar')[0], 0)
        self.assertEqual(self.rodar('--conferir')[0], 0)

    def test_conferir_diz_a_conta_as_permissoes_e_o_prazo(self):
        self.colar()
        rc, saida = self.rodar('--conferir')
        self.assertEqual(rc, 0, saida)
        for trecho in ('@jogo_oficial (JOG)', 'instagram_content_publish', 'prazo: não avaliado', 'mensagens: a chave as alcança'):
            self.assertIn(trecho, saida)
        self.assertNotIn('a Meta respondeu', saida)

    def test_recusa_outra_conta_e_mais_de_uma(self):
        self.colar()
        for contas in (['outra'], [], ['jogo_oficial', 'outra']):
            self.meta.contas = contas
            rc, saida = self.rodar('--conferir')
            self.assertEqual(rc, 2, saida)
            self.assertIn('recusada', saida)

    def test_permissao_que_falta_recusa_e_a_que_sobra_avisa(self):
        self.colar()
        self.meta.escopos = QUATRO[:1] + QUATRO[2:]
        rc, saida = self.rodar('--conferir')
        self.assertEqual((rc, 'falta permissão: instagram_content_publish' in saida), (2, True), saida)
        self.meta.escopos = QUATRO + ['ads_management', 'instagram_manage_comments']      # sobra não é defeito: a chave serve
        rc, saida = self.rodar('--conferir')
        self.assertEqual((rc, 'sobra: ads_management. O estúdio não usa, e a chave serve assim' in saida), (0, True), saida)
        self.assertNotIn('gere outra', saida)

    def test_o_que_falta_e_o_que_sobra_saem_na_mesma_rodada(self):
        self.colar()
        self.meta.escopos = QUATRO[:2] + ['ads_management', 'pages_show_list']
        rc, saida = self.rodar('--conferir')
        self.assertEqual(rc, 2, saida)
        for trecho in ('falta permissão: instagram_manage_insights', 'sobra: ads_management, pages_show_list', 'uma vez só', 'prazo: não avaliado'):
            self.assertIn(trecho, saida)
        self.meta.escopos = []
        self.assertIn('falta permissão: instagram_basic', self.rodar('--conferir')[1])

    def test_chave_que_nao_vale_e_erros_da_meta(self):
        self.colar()
        for codigo, trecho in ((190, 'venceu, foi revogada'), (10, 'não tem permissão'), (4, 'esperar'), (77, 'erro 77')):
            self.meta.erro = codigo
            rc, saida = self.rodar('--conferir')
            self.assertEqual((rc, trecho in saida), (2, True), saida)

    def test_recusa_a_chave_errada_e_o_arquivo_aberto_ou_no_git(self):
        for valor in ('segredo0' * 4, 'IGA' + 'segredo0' * 12, TOKEN + ' x'):      # a secreta do app, a do login antigo, a cortada
            self.colar(valor)
            self.assertEqual(self.rodar('--conferir')[0], 2)
        self.colar(modo=0o644)
        self.assertIn('chmod 600', self.rodar('--conferir')[1])
        self.colar()
        os.makedirs(os.path.join(self.tmp, '.git'))
        self.assertIn('vai para o git', self.rodar('--conferir')[1])
        self.assertEqual(self.rodar('--preparar')[0], 2)
        self.assertEqual(self.meta.pedidos, [])

    def test_nao_segue_desvio_nem_sai_desta_maquina(self):
        self.colar()
        outra = MetaFalsa()
        self.addCleanup(outra.fechar)
        self.meta.desvio = outra.url + '/x'
        self.assertEqual(self.rodar('--conferir')[0], 2)
        self.assertEqual(outra.pedidos, [])
        for fora in ('http://exemplo.com', 'https://127.0.0.1:1', self.meta.url + '.exemplo.com'):
            with mock.patch.dict(os.environ, ESTUDIO_INSTAGRAM_API=fora):
                self.assertEqual(instagram._base(), instagram.API)

    def test_o_jogo_sai_do_estudio_toml(self):
        self.assertIn('OUT não tem @', self.rodar('--conferir', 'OUT')[1])
        self.config('[[jogo]]\nchave = "JOG"\nnome = "J"\n')
        self.assertEqual(self.rodar('--preparar')[0], 2)
        self.config(''.join(f'[[jogo]]\nchave = "{k}"\nnome = "J"\ninstagram = "a"\n' for k in ('AA', 'BB')))
        self.assertIn('diga de qual jogo: AA, BB', self.rodar('--conferir')[1])

    def test_a_lista_de_enderecos_e_fechada(self):
        """Nada aqui lê nem manda mensagem: só estes endereços existem, e só o `pedir` fala com a rede."""
        lista = {(m, f'/{instagram.VERSAO}/{c}') for m, c in instagram.ENDERECOS.values() if 'upload' not in c}
        lista.add(('POST', f'/ig-api-upload/{instagram.VERSAO}/{{id}}'))
        self.assertEqual(lista, PERMITIDOS)
        with self.assertRaises(instagram.Falha):
            instagram.pedir(instagram.Chave(TOKEN), 'me/conversations')
        self.assertEqual(self.meta.pedidos, [])
        with open(instagram.__file__, encoding='utf-8') as fh:
            codigo = fh.read()
        self.assertEqual(len(re.findall(r'urllib\.request\.Request\(|\burlopen\(|http\.client|\bsocket\b|subprocess', codigo)), 1)
        self.assertEqual(re.findall(r'/messages|conversations|subscribed_apps|/comments', codigo), [])
        self.assertNotIn('segredo0', repr(instagram.Chave(TOKEN)))


if __name__ == '__main__':
    unittest.main()

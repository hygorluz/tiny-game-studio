"""Um Trello de mentira em 127.0.0.1, para os testes do `boards`. Guarda cada pedido: método, endereço e cabeçalho."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CHAVE, TOKEN = 'c' * 32, 'ATTA' + 'segredo0' * 9


class TrelloFalso:
    """`cards`, `listas` e `acoes` por id de board. `erro` responde aquele número a tudo; `desvio` manda para outro endereço."""

    def __init__(self):
        self.cards, self.listas, self.acoes, self.pedidos = {}, {}, {}, []
        self.erro, self.desvio, self.bruto = 0, '', None
        falso = self

        class Pedido(BaseHTTPRequestHandler):
            def responder(self):
                u = urlsplit(self.path)
                falso.pedidos.append((self.command, self.path, self.headers.get('Authorization')))
                if falso.desvio:
                    self.send_response(302)
                    self.send_header('Location', falso.desvio)
                    self.end_headers()
                    return
                corpo = falso.bruto if falso.bruto is not None else json.dumps(falso.dado(u.path, parse_qs(u.query))).encode()
                self.send_response(falso.erro or 200)
                self.send_header('Content-Length', str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            do_GET = do_POST = do_PUT = do_DELETE = responder

            def log_message(self, *_):
                pass

        self.servidor = ThreadingHTTPServer(('127.0.0.1', 0), Pedido)
        self.url = f'http://127.0.0.1:{self.servidor.server_port}'
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def dado(self, caminho, q):
        partes = caminho.strip('/').split('/')                       # 1/boards/<id>[/cards|lists|actions]
        board, que = partes[2], partes[3] if len(partes) > 3 else ''
        if que == 'lists':
            return self.listas.get(board, [])
        if que not in ('cards', 'actions'):
            return {'id': board, 'name': 'x'}
        itens = sorted((self.cards if que == 'cards' else self.acoes).get(board, []), key=lambda x: x['id'], reverse=True)
        if 'before' in q:
            itens = [x for x in itens if x['id'] < q['before'][0]]
        if 'since' in q:
            itens = [x for x in itens if x['date'] >= q['since'][0]]
        return itens[:int(q['limit'][0])]

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()

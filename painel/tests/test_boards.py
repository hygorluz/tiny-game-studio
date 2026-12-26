"""EST-nn: `bin/estudio boards` lê os boards por código, só leitura, e só pede uma pessoa quando há achado. Tudo contra um
Trello de mentira; nenhum teste fala com o de verdade nem usa uma chave de verdade."""

import contextlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

AQUI = os.path.dirname(os.path.abspath(__file__))
PAINEL = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, PAINEL)
import boards  # noqa: E402
import jogos  # noqa: E402
from trello_falso import CHAVE, TOKEN, TrelloFalso  # noqa: E402

LISTAS = ['Caixa de entrada', 'A fazer (marco)', 'Em produção', 'Portões e crítico', 'Bloqueado', 'Perguntas para você',
          'Na main · para você ver', 'Concluído']
ETIQUETAS = [{'name': 'Setor: Arte'}, {'name': 'Tipo: Bug'}]


def iso(**atras):
    return (datetime.now(timezone.utc) - timedelta(**atras)).strftime('%Y-%m-%dT%H:%M:%S.000Z')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix='boards-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home, self.dados = os.path.join(self.tmp, 'estudio'), os.path.join(self.tmp, 'dados')
        os.makedirs(self.home)
        shutil.copy(os.path.join(os.path.dirname(PAINEL), 'estudio', 'organograma.toml'), self.home)
        with open(os.path.join(self.home, 'estudio.toml'), 'w', encoding='utf-8') as fh:
            fh.write('[estudio]\nnome = "E"\nsigla = "EST"\n[dono]\nnome = "Dona"\n[[jogo]]\nchave = "JOG"\nnome = "J"\n'
                     '[[board]]\nchave = "JOG"\nid = "bjog"\nurl = "https://trello.com/b/AAA/j"\n[[board]]\nchave = "EST"\nid = "best"\nurl = "https://trello.com/b/BBB/e"\n')
        self.arq = os.path.join(self.tmp, 'chave.txt')
        self.escrever_chave(f'chave = {CHAVE}\ntoken = {TOKEN}\n')
        self.t = TrelloFalso()
        self.addCleanup(self.t.fechar)
        for b in ('bjog', 'best'):
            self.t.listas[b] = [{'id': f'l{i}', 'name': n, 'closed': False} for i, n in enumerate(LISTAS)]
            self.t.cards[b] = []
        env = {k: v for k, v in os.environ.items() if not k.startswith('EMPRESA_')}
        env.update(EMPRESA_HOME=self.home, EMPRESA_DADOS=self.dados, EMPRESA_PORTA='1', ESTUDIO_TRELLO_API=self.t.url,
                   ESTUDIO_TRELLO_CHAVE=self.arq)
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(boards, 'HOME', self.home),
                  mock.patch.object(boards, 'DADOS', self.dados), mock.patch.object(boards, 'ESPERAS', (0, 0))):
            p.start()
            self.addCleanup(p.stop)

    def escrever_chave(self, texto, modo=0o600):
        with open(self.arq, 'w') as fh:
            fh.write(texto)
        os.chmod(self.arq, modo)

    def card(self, n, lista, board='bjog', atras=None, **mais):
        k = 'JOG' if board == 'bjog' else 'EST'
        c = {'id': f'{n:024x}', 'idShort': n, 'name': f'{k}-{n} · Card {n}', 'idList': f'l{LISTAS.index(lista)}', 'idBoard': board,
             'url': f'https://trello.com/c/x{n}/{n}-c', 'desc': '', 'labels': ETIQUETAS, 'closed': False,
             'dateLastActivity': iso(**(atras or {'minutes': 5})), 'due': None, 'dueComplete': False, **mais}
        self.t.cards[board] = [x for x in self.t.cards[board] if x['idShort'] != n] + [c]
        return c

    def comentar(self, n, texto, board='bjog', i=1):
        self.t.acoes.setdefault(board, []).append({'id': f'a{i:023x}', 'date': iso(minutes=1),
                                                   'data': {'text': texto, 'card': {'idShort': n, 'name': f'Card {n}'}}})

    def rodar(self, *args):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = boards.main(list(args))
        tudo = o.getvalue() + e.getvalue()
        self.assertNotIn(TOKEN, tudo)
        self.assertNotIn(CHAVE, tudo)
        return rc, o.getvalue(), e.getvalue()

    def ids(self, saida):
        return re.findall(r'\[([0-9a-f]{8})\]', saida)


class TestLeitura(Base):
    def test_le_entrega_ao_painel_e_so_faz_get(self):
        self.card(1, 'Em produção')
        rc, saida, erro = self.rodar('JOG')
        self.assertEqual((rc, erro), (0, ''), saida)
        self.assertEqual([c['card'] for c in jogos.ler_retrato(self.dados, 'JOG')['cards']], ['JOG-1'])
        eventos = [f for f in os.listdir(self.dados) if f.startswith('eventos-')]
        with open(os.path.join(self.dados, eventos[0])) as fh:
            ev = json.loads(fh.readline())
        self.assertTrue(ev['reconciliar'])
        self.assertEqual({m for m, _, _ in self.t.pedidos}, {'GET'})
        for _, url, cab in self.t.pedidos:
            self.assertNotIn(TOKEN, url)
            self.assertNotIn(CHAVE, url)
            self.assertIn(TOKEN, cab)
        for raiz, _, nomes in os.walk(self.dados):
            for n in nomes:
                with open(os.path.join(raiz, n), encoding='utf-8') as fh:
                    self.assertNotIn(TOKEN, fh.read(), n)

    def test_sem_mudanca_e_uma_linha_e_nao_reenvia(self):
        self.card(1, 'Em produção')
        self.rodar()
        rc, saida, _ = self.rodar()
        self.assertEqual((rc, len(saida.splitlines())), (0, 1), saida)
        self.assertIn('Nenhum agente é preciso', saida)
        self.assertIn('conferido_em', jogos.ler_sync(self.dados)['JOG'])

    def test_diz_o_que_entrou_andou_e_saiu(self):
        self.card(1, 'Em produção')
        self.card(2, 'Em produção')
        self.rodar('JOG')
        self.card(1, 'Concluído', atras={'minutes': 1})
        self.t.cards['bjog'] = [c for c in self.t.cards['bjog'] if c['idShort'] != 2]
        self.card(3, 'Em produção')
        saida = self.rodar('JOG')[1]
        for x in ('novo: JOG-3', 'andou: JOG-1 · Card 1: Em produção → Concluído', 'saiu do board: JOG-2'):
            self.assertIn(x, saida)

    def test_board_de_mais_de_uma_pagina(self):
        for n in range(1, 8):
            self.card(n, 'Concluído')
        with mock.patch.object(boards, 'PAGINA', 3):
            self.rodar('JOG')
        self.assertEqual(len(jogos.ler_retrato(self.dados, 'JOG')['cards']), 7)

    def test_card_de_lista_arquivada_fica_fora(self):
        self.card(1, 'Em produção')
        self.card(2, 'Concluído')
        self.t.listas['bjog'][-1]['closed'] = True
        self.rodar('JOG')
        self.assertEqual([c['card'] for c in jogos.ler_retrato(self.dados, 'JOG')['cards']], ['JOG-1'])

    def test_leitura_ruim_nao_apaga_o_quadro(self):
        self.card(1, 'Em produção')
        self.rodar('JOG')
        antes = jogos.ler_retrato(self.dados, 'JOG')
        bom = self.t.cards['bjog']
        ruins = {'vazio': dict(cards=[]), 'lista desconhecida': dict(cards=[dict(bom[0], idList='zz')])}
        for nome, r in ruins.items():
            with self.subTest(nome):
                self.t.cards['bjog'] = r['cards']
                rc, _, erro = self.rodar('JOG')
                self.assertEqual(rc, 2)
                self.assertIn('leia pelo conector', erro)
        self.t.cards['bjog'] = bom
        for campo, valor in (('erro', 500), ('erro', 401), ('erro', 404), ('bruto', b'<html>'), ('bruto', b'{"a": 1}')):
            with self.subTest((campo, valor)):
                setattr(self.t, campo, valor)
                self.assertEqual(self.rodar('JOG')[0], 2)
                self.t.erro, self.t.bruto = 0, None
        self.assertEqual(jogos.ler_retrato(self.dados, 'JOG'), antes)

    def test_um_board_que_falha_nao_derruba_o_outro(self):
        self.card(1, 'Em produção')
        self.t.listas['best'] = []
        rc, saida, erro = self.rodar()
        self.assertEqual(rc, 2)
        self.assertIn('JOG', saida)
        self.assertIn('não li EST', erro)


class TestAchados(Base):
    def achar(self, *args):
        rc, saida, erro = self.rodar(*args)
        self.assertEqual(erro, '')
        return rc, saida

    def test_repete_ate_alguem_dizer_que_tratou(self):
        self.card(1, 'Caixa de entrada')
        rc, saida = self.achar('--rotina', 'entrada')
        self.assertEqual(rc, 1)
        self.assertIn('para triar', saida)
        self.assertEqual(self.ids(self.achar('--rotina', 'entrada')[1]), self.ids(saida))
        self.assertEqual(self.rodar('--feito', *self.ids(saida))[0], 0)
        self.assertEqual(self.achar('--rotina', 'entrada')[0], 0)
        self.assertEqual(self.rodar('--feito', 'JOG-1')[0], 2)

    def test_comentario_dele_e_achado_e_o_assinado_nao(self):
        nome = next(iter(boards.config.carregar(self.home)['funcionario']))['nome']
        self.card(1, 'Na main · para você ver')
        self.card(2, 'Em produção')
        self.comentar(1, f'Pronto.\n\n— {nome}, Arte (rotina registro)', i=1)
        self.assertEqual(self.achar()[0], 0)
        self.comentar(1, 'ficou escuro demais', i=2)
        self.comentar(2, 'texto\n— Fulano de Fora, Arte', i=3)
        saida = self.achar('--rotina', 'feedback')[1]
        self.assertIn('ficou escuro demais', saida)
        self.assertNotIn('Fulano', saida)
        self.assertIn('Fulano', self.achar('--rotina', 'ronda')[1])

    def test_as_formas_da_assinatura(self):
        nomes = {'sérgio', 'felix', 'krempe'}
        for texto in ('x\n\n— Sérgio, Engenharia Interna', '— Sérgio (felix), Engenharia Interna', '— Felix (Sérgio), Arte (rotina card-arte)',
                      'Movido para "Concluído". — Krempe, Engenharia Interna (rotina registro-estudio)', '**— Krempe, Arte**\n\n'):
            self.assertTrue(boards.de_setor(texto, nomes), texto)
        for texto in ('', 'não gostei', '— Sérgio (Fulano), Arte', '— Fulano (felix), Arte', '— Sérgio, Arte\nmas ficou ruim',
                      'ficou ruim, Krempe, refaz', 'o texto - Krempe, refaz isso',
                      'ficou ruim — Krempe, refaz isso', '— Krempe, refaz isso'):
            self.assertFalse(boards.de_setor(texto, nomes), texto)

    def test_comentario_no_concluido_da_casa_nao_se_perde_sem_o_feedback(self):
        self.card(1, 'Concluído', 'best')
        self.comentar(1, 'não gostei', 'best')
        self.assertIn('não gostei', self.achar('--rotina', 'operacao-estudio')[1])
        saida = self.achar('--rotina', 'operacao-estudio', '--rotina', 'feedback')[1]
        self.assertEqual(saida.count('não gostei'), 1)
        self.assertIn('feedback: 1 achado', saida)

    def test_parado_bloqueio_vencido_lista_errada_prazo_e_etiqueta(self):
        self.card(1, 'Concluído')
        self.card(2, 'Bloqueado', desc='Depende de: JOG-1 (Arte)')
        self.card(3, 'Em produção', atras={'days': 6})
        self.card(4, 'Em produção', desc='Depende de: JOG-3')
        self.card(5, 'A fazer (marco)', desc='Depende de: JOG-1')
        self.card(6, 'A fazer (marco)', labels=[], due=iso(days=1))
        saida = self.achar('--rotina', 'ronda', '--rotina', 'impedimentos')[1]
        for x in ('JOG-2 · Card 2 (Bloqueado): bloqueio vencido, JOG-1 já terminou', 'JOG-3 · Card 3 (Em produção): parado há',
                  'JOG-4 · Card 4 (Em produção): lista errada? depende de JOG-3', 'JOG-5 · Card 5 (A fazer (marco)): pronto',
                  'sem etiqueta de setor e de tipo', 'o prazo venceu'):
            self.assertIn(x, saida)
        self.assertNotIn('bloqueio vencido', self.achar('--rotina', 'ronda')[1])

    def test_card_em_pausa_nao_e_achado(self):
        self.card(1, 'Concluído')
        self.card(2, 'Bloqueado')
        self.card(3, 'Em produção', atras={'days': 6})
        self.card(5, 'A fazer (marco)', desc='Depende de: JOG-1')
        args = ('--rotina', 'ronda', '--rotina', 'impedimentos')
        self.assertEqual({x for x in re.findall(r'JOG-[235]', self.achar(*args)[1])}, {'JOG-2', 'JOG-3', 'JOG-5'})
        with open(os.path.join(self.dados, 'cards.json'), 'w', encoding='utf-8') as fh:
            json.dump({'JOG-2': {'status': 'Bloqueado', 'etapa': 'execucao', 'aguardando': 'em pausa: espera'},
                       'JOG-5': {'status': 'A fazer (marco)', 'etapa': 'entrada', 'proximo': 'Em pausa: espera'}}, fh)
        self.assertEqual({x for x in re.findall(r'JOG-[235]', self.achar(*args)[1])}, {'JOG-3'})

    def test_card_do_estudio_com_setor_de_jogo(self):
        self.card(1, 'Em produção', 'best', labels=[{'name': 'Setor: Áudio'}, {'name': 'Tipo: Bug'}])
        self.assertIn('Áudio não é dono', self.achar('--rotina', 'operacao-estudio')[1])

    def test_dias_uteis(self):
        sexta = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        self.assertEqual([boards.dias_uteis(sexta, sexta + timedelta(days=n)) for n in range(5)], [0, 0, 0, 1, 2])


class TestVigia(Base):
    def vigiar(self, ao_dormir):
        voltas = []

        def dormir(s):
            if s:                                                     # 0: a primeira tentativa de cada pedido
                voltas.append(s)
                ao_dormir(len(voltas))
        with mock.patch.object(boards.time, 'sleep', dormir):
            return (*self.rodar('--vigiar', '5', '--rotina', 'entrada'), voltas)

    def test_fica_calado_ate_haver_achado(self):
        self.card(1, 'Em produção')
        rc, saida, _, voltas = self.vigiar(lambda n: self.card(2, 'Caixa de entrada') if n == 3 else None)
        self.assertEqual((rc, voltas), (1, [300] * 3))
        self.assertIn('JOG-2', saida)
        # o achado que ainda está com alguém não acorda de novo; uma hora depois, sem ninguém marcar, acorda
        with mock.patch.object(boards, 'DE_NOVO', -1):
            self.assertEqual(self.vigiar(lambda n: self.fail('devia sair já'))[0], 1)

        class Basta(Exception):
            pass

        def basta(n):
            raise Basta
        with self.assertRaises(Basta):
            self.vigiar(basta)

    def test_a_hora_da_limpeza_e_achado_so_quando_pedida(self):
        self.assertNotIn('hora da ronda', self.rodar()[1])
        rc, saida, _ = self.rodar('--rotina', 'operacao-estudio', '--rotina', 'limpeza')
        self.assertEqual(rc, 1)
        self.assertIn('hora da ronda: nenhuma ronda registrada', saida)
        self.assertNotIn('JOG', saida)                                 # a limpeza não faz ler o board de um jogo
        os.makedirs(os.path.join(self.dados, 'limpeza'))
        with open(os.path.join(self.dados, 'limpeza', 'registro.jsonl'), 'w') as fh:
            fh.write(json.dumps({'tipo': 'lista', 'quando': datetime.now().timestamp()}) + '\n')
        self.assertEqual(self.rodar('--rotina', 'operacao-estudio', '--rotina', 'limpeza')[0], 0)

    def lista_da_limpeza(self, horas):
        """Registra uma lista da limpeza feita há `horas`."""
        os.makedirs(os.path.join(self.dados, 'limpeza'), exist_ok=True)
        with open(os.path.join(self.dados, 'limpeza', 'registro.jsonl'), 'a') as fh:
            fh.write(json.dumps({'tipo': 'lista', 'quando': datetime.now().timestamp() - horas * 3600}) + '\n')

    def test_a_ronda_tratada_volta_a_avisar_quando_vence_de_novo(self):
        limpeza = ('--rotina', 'operacao-estudio', '--rotina', 'limpeza')
        self.assertEqual(self.rodar('--feito', *self.ids(self.rodar(*limpeza)[1]))[0], 0)
        self.assertEqual(self.rodar(*limpeza)[0], 0)                   # tratada agora: calado
        self.lista_da_limpeza(24)                                      # a lista saiu, e um dia depois a ronda vence de novo
        with mock.patch.object(boards.time, 'sleep', lambda s: s and self.fail('o vigia se calou, e a ronda venceu')):
            rc, saida, _ = self.rodar('--vigiar', '5', *limpeza)
        self.assertEqual(rc, 1)
        self.assertIn('hora da ronda: a última ronda foi em', saida)
        # marcada como tratada, mas quem a abriu caiu antes de gravar a lista: volta depois de umas horas
        self.assertEqual(self.rodar('--feito', *self.ids(saida))[0], 0)
        self.assertEqual(self.rodar(*limpeza)[0], 0)
        with mock.patch.object(boards.time, 'time', return_value=time.time() + 5 * 3600):
            self.assertIn('hora da ronda', self.rodar(*limpeza)[1])

    def test_desiste_quando_a_leitura_falha_seguida(self):
        self.t.erro = 401
        rc, _, erro, voltas = self.vigiar(lambda n: None)
        self.assertEqual((rc, len(voltas)), (2, 2))
        self.assertIn('401', erro)


class TestChave(Base):
    def test_sem_chave_diz_numa_linha_e_nao_le_nada(self):
        os.remove(self.arq)
        for _ in range(2):
            rc, saida, erro = self.rodar()
            self.assertEqual((rc, len(saida.splitlines()), erro), (3, 1, ''))
            self.assertIn('pelo conector', saida)
            self.assertEqual(self.rodar('--preparar')[0], 0)          # o arquivo criado, ainda vazio, também é "sem chave"
        self.assertEqual(self.t.pedidos, [])
        self.assertFalse(os.path.exists(self.dados))
        self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(PAINEL), boards.GUIA)))

    def test_preparar_cria_so_para_o_dono_e_nao_apaga(self):
        os.remove(self.arq)
        self.rodar('--preparar')
        self.assertEqual(stat.S_IMODE(os.stat(self.arq).st_mode), 0o600)
        self.escrever_chave('chave = x\n', 0o644)
        self.rodar('--preparar')
        with open(self.arq) as fh:
            self.assertEqual(fh.read(), 'chave = x\n')
        self.assertEqual(stat.S_IMODE(os.stat(self.arq).st_mode), 0o600)

    def test_recusa_arquivo_aberto_a_outros_ou_dentro_do_git(self):
        os.chmod(self.arq, 0o644)
        rc, _, erro = self.rodar()
        self.assertEqual(rc, 2)
        self.assertIn('chmod 600', erro)
        os.chmod(self.arq, 0o600)
        os.makedirs(os.path.join(self.tmp, '.git'))
        rc, _, erro = self.rodar()
        self.assertEqual(rc, 2)
        self.assertIn('git', erro)
        self.assertEqual(self.rodar('--preparar')[0], 2)
        self.assertEqual(self.t.pedidos, [])

    def test_chave_mal_colada_e_recusada_sem_aparecer(self):
        for texto in (f'chave = {CHAVE}\n', f'chave = {CHAVE}\ntoken = {TOKEN} {TOKEN}\n', f'chave = {CHAVE}\ntoken = {TOKEN}"\n'):
            self.escrever_chave(texto)
            self.assertEqual(self.rodar()[0], 2)
        self.assertEqual(self.t.pedidos, [])
        self.assertNotIn(TOKEN, repr(boards.Chave(CHAVE, TOKEN)))

    def test_nao_segue_desvio_nem_sai_desta_maquina(self):
        outro = TrelloFalso()
        self.addCleanup(outro.fechar)
        self.t.desvio = outro.url + '/1/x'
        self.assertEqual(self.rodar('JOG')[0], 2)
        self.assertEqual(outro.pedidos, [])
        for ruim in ('http://127.0.0.1.fora.com:80', 'https://fora.com', 'http://127.0.0.1:1' + '@fora.com'):
            with mock.patch.dict(os.environ, ESTUDIO_TRELLO_API=ruim):
                self.assertEqual(boards._base(), 'https://api.trello.com')

    def test_conferir(self):
        rc, saida, _ = self.rodar('--conferir')
        self.assertEqual((rc, saida.count('a chave lê')), (0, 2))
        for corpo in (b'{}', b'[]', b'"ok"', b'{"id": "outro", "shortLink": "ZZZ"}'):
            self.t.bruto = corpo
            rc, saida, erro = self.rodar('--conferir')
            self.assertEqual((rc, saida, erro.count('não é a deste board')), (2, '', 2), corpo)
        self.t.bruto, self.t.erro = None, 401
        self.assertEqual(self.rodar('--conferir')[0], 2)

    def test_o_codigo_so_tem_get(self):
        with open(boards.__file__, encoding='utf-8') as fh:
            s = fh.read()
        self.assertEqual(re.findall(r"method='(\w+)'", s), ['GET'])
        self.assertEqual(s.count('urllib.request.Request('), 1)
        self.assertNotRegex(s, r"\b(?:POST|PUT|DELETE|PATCH)\b|data=")


if __name__ == '__main__':
    unittest.main()

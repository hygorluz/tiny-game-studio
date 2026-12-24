"""`bin/estudio limpeza`: a lista só lê, e o apagar só leva o que o dono aprovou, igual ao da lista e ainda fora de uso.

Tudo roda num estúdio de mentira em pasta temporária, com um jogo, worktrees, rascunhos e a leitura dos boards inventados. O
"agora" dos testes é daqui a dez dias: a idade de um item é a da última mudança, e a data de criação não se falsifica.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from unittest import mock

import relogio  # noqa: F401

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
sys.path.insert(0, PAINEL)
import boards  # noqa: E402
import config  # noqa: E402
import limpeza  # noqa: E402
import sistema  # noqa: E402

GIT = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', '-c', 'init.defaultBranch=main']
DAQUI_A_POUCO = 10 * 86400
COM_ATALHO = unittest.skipIf(sistema.WINDOWS, 'o Windows pede permissão para criar atalho')


def git(pasta, *args):
    return subprocess.run([*GIT, '-C', pasta, *args], check=True, capture_output=True, encoding='utf-8').stdout


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix='limpeza-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.estudio, self.jogo = os.path.join(self.tmp, 'casa'), os.path.join(self.tmp, 'jogo')
        self.claude, self.rascunhos = os.path.join(self.tmp, 'claude'), os.path.join(self.tmp, 'temp')
        self.rascunho = os.path.join(self.rascunhos, 's', '1', 'scratchpad')
        self.home, self.mockups = os.path.join(self.estudio, 'estudio'), os.path.join(self.estudio, 'estudio', 'mockups')
        for p in (self.mockups, self.jogo, self.rascunho, os.path.join(self.tmp, 'cards'), os.path.join(self.tmp, 'fora')):
            os.makedirs(p)
        shutil.copy(os.path.join(RAIZ, 'estudio', 'organograma.toml'), self.home)
        self.toml = (f'[estudio]\nsigla = "EST"\n[[jogo]]\nchave = "JOG"\nnome = "J"\nrepo = \'{self.jogo}\'\n'
                     '[[board]]\nchave = "EST"\nid = "b1"\n[[board]]\nchave = "JOG"\nid = "b2"\n')
        self.gravar(os.path.join(self.home, 'estudio.toml'), self.toml)
        self.gravar(os.path.join(self.estudio, '.gitignore'), 'estudio/dados/\nestudio/passagem/\n')
        for p in (self.estudio, self.jogo):
            self.gravar(os.path.join(p, 'LEIA.md'), 'oi')
            git(p, 'init', '-q')
            git(p, 'add', '-A')
            git(p, 'commit', '-q', '-m', 'x')
        os.makedirs(os.path.join(self.home, 'dados'))
        self.sessao(self.estudio, self.rascunho)
        self.cards = {'EST': {1: ('Concluído', []), 2: ('Em produção', []), 3: ('Na main · para você ver', [])},
                      'JOG': {1: ('Concluído', [])}}
        self.agora = time.time() + DAQUI_A_POUCO
        self.trocados = {}
        for nome in ('abertos_agora', 'comandos_dos_outros'):
            m = mock.patch.object(limpeza, nome, return_value=[])
            setattr(self, nome, m.start())
            self.addCleanup(mock.patch.stopall)
            self.trocados[nome] = m

    def gravar(self, caminho, texto='x'):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, 'wb') as fh:
            fh.write(texto if isinstance(texto, bytes) else texto.encode())
        return caminho

    def sessao(self, cwd, pasta, nome='a'):
        self.gravar(os.path.join(self.claude, 'projects', limpeza._slug(cwd), f'{nome}.jsonl'),
                    json.dumps({'env': {'scratchpadDirectory': pasta}}, separators=(',', ':')) + '\n')

    def lixo(self, nome='est-1-prova', texto='x'):
        self.gravar(os.path.join(self.rascunho, nome, 'dentro', 'a.log'), texto)
        return os.path.join(self.rascunho, nome)

    def worktree(self, nome='jog-1-coisa', repo=None):
        p = os.path.join(self.tmp, 'wts', nome)
        git(repo or self.jogo, 'worktree', 'add', '-q', '-b', nome, p)
        return p

    def casa(self):
        with mock.patch.dict(os.environ, {'KB_ENTRADAS': os.path.join(self.tmp, 'kb')}):
            return limpeza.Casa(self.home, claude=self.claude, temporaria=self.rascunhos)

    def ler_cards(self):
        pasta = os.path.join(self.tmp, 'cards')
        for k, cards in self.cards.items():
            arq = self.gravar(os.path.join(pasta, f'{k}.json'), json.dumps(
                {'cards': [{'card': f'{k}-{n}', 'lista': l, 'textos': t} for n, (l, t) in cards.items()]}))
            os.utime(arq, (self.agora, self.agora))
        return pasta

    def lista(self):
        self.agora += 1                                      # uma lista por segundo: o nome dela é a hora
        with redirect_stdout(io.StringIO()) as self.saida, redirect_stderr(io.StringIO()):
            return limpeza.listar(self.casa(), self.ler_cards(), self.agora, por='Joseph')

    def item(self, caminho, arquivo=None):
        with open(arquivo or self.lista(), encoding='utf-8') as fh:
            return next((x for x in json.load(fh)['itens'] if x['caminho'] == caminho), None)

    def balde(self, caminho):
        x = self.item(caminho)
        return x and (x['balde'], x['motivo'])

    def conferir(self, arquivo, por='Nelly', menos=()):
        with redirect_stdout(io.StringIO()):
            limpeza.conferir(self.casa(), arquivo, por, list(menos), self.agora)

    def apagar(self, arquivo, conferida=True, **k):
        self.agora += 120
        if conferida:
            try:
                self.conferir(arquivo)
            except limpeza.Recusa:
                pass                                         # a lista ruim: quem a recusa é o apagar
        k = {'palavra': 'pode apagar', 'hora': f'{datetime.fromtimestamp(self.agora):%Y-%m-%d %H:%M}', 'por': 'Fulana', **k}
        return limpeza.apagar(self.casa(), arquivo, pasta_cards=self.ler_cards(), agora=self.agora, **k)

    def recusa(self, regex, arquivo, **k):
        with self.assertRaisesRegex(limpeza.Recusa, regex):
            self.apagar(arquivo, **k)


class TestListar(Base):
    def test_so_le_e_diz_por_grupo_o_tamanho_a_idade_e_o_motivo(self):
        p = self.lixo()
        arq = self.lista()
        self.assertTrue(os.path.exists(p))
        x = self.item(p, arq)
        self.assertEqual((x['balde'], x['card'], x['dias'], x['arquivos']), ('pode', 'EST-1', 10, 1))
        self.assertGreater(x['bytes'], 0)
        self.assertIn('G1 · rascunhos · de card concluído, sem uso: 1 item(ns)', self.saida.getvalue())
        self.assertIn('o mais velho de 10 dia(s)', self.saida.getvalue())

    def test_o_que_esta_em_uso_fica(self):
        p = self.lixo()
        self.assertEqual(self.balde(p)[0], 'pode')
        self.assertEqual(self.balde(self.lixo('est2-cena')), ('fica', 'de card aberto'))
        self.assertEqual(self.balde(self.lixo('est-3')), ('fica', 'de card aberto'))              # o dono ainda não viu
        travas = self.gravar(os.path.join(self.home, 'dados', 'travas.json'), json.dumps({'card-EST-1': {'dono': 'EST-1', 'ate': self.agora + 60}}))
        self.assertEqual(self.balde(p), ('fica', 'o card tem trava viva'))
        os.remove(travas)
        self.abertos_agora.return_value = [os.path.join(p, 'dentro')]
        self.assertEqual(self.balde(p), ('fica', 'aberto por um programa'))
        self.abertos_agora.return_value = []
        self.comandos_dos_outros.return_value = [f'python3 {p}/x.py']
        self.assertEqual(self.balde(p), ('fica', 'aberto por um programa'))
        self.comandos_dos_outros.return_value = [f'python3 {p}-outro/x.py']
        self.assertEqual(self.balde(p)[0], 'pode')
        self.agora = time.time() + 60
        self.assertEqual(self.balde(p), ('fica', 'mudou há menos de 2 dias'))

    def test_citado_fica(self):
        p, citado = self.lixo('est-1-peca'), ('fica', 'citado por quem ainda o usa')
        self.assertEqual(self.balde(p)[0], 'pode')
        fontes = {
            'retomada': os.path.join(self.home, 'dados', 'retomada', 'EST-9.md'),
            'mockups': os.path.join(self.mockups, 'receita', 'cena.toml'),
            'base': os.path.join(self.tmp, 'kb', 'receita.md'),
            'rascunho de card aberto': os.path.join(self.rascunho, 'est-2-monta', 'monta.py'),
        }
        for nome, arq in fontes.items():
            with self.subTest(nome):
                self.gravar(arq, f'usa {self.rascunho}/est-1-peca/dentro/a.log')
                self.assertEqual(self.balde(p), citado)
                os.remove(arq)
        script = self.gravar(os.path.join(self.jogo, 'monta.sh'), 'cp "$S/est-1-peca/dentro/a.log" .')
        self.assertEqual(self.balde(p)[0], 'pode')                                                   # fora do git, no jogo
        git(self.jogo, 'add', script)
        self.assertEqual(self.balde(p), citado)
        git(self.jogo, 'rm', '-qf', script)
        self.cards['EST'][2] = ('Em produção', ['desc', 'a peça está em scratchpad/est-1-peca'])
        self.assertEqual(self.balde(p), citado)
        self.cards['EST'][2] = ('Em produção', ['Lista da limpeza: est-1-peca, 3 MB'])          # a lista do que sai não é uso
        self.assertEqual(self.balde(p)[0], 'pode')
        with open(self.lista(), encoding='utf-8') as fh:                                             # nem a cópia da lista
            copia = self.gravar(os.path.join(self.rascunho, 'est-2-conta', 'copia.json'), fh.read())
        self.assertEqual(self.balde(p)[0], 'pode')
        os.remove(copia)
        nomes = [self.lixo(f'est1-parte-{n}') for n in range(limpeza.INVENTARIO)] + [p]              # nem o levantamento em tabela
        for ext in ('.txt', '.tsv'):
            tabela = self.gravar(os.path.join(self.mockups, 'levantamento' + ext), '\n'.join(nomes))
            self.assertEqual(self.balde(p)[0], 'pode')
        os.remove(os.path.join(self.mockups, 'levantamento.txt'))
        self.gravar(tabela, '\n'.join(nomes[-3:]))
        self.assertEqual(self.balde(p), citado)
        os.remove(tabela)
        self.cards['EST'][2] = ('Concluído', ['a peça está em scratchpad/est-1-peca'])
        self.assertEqual(self.balde(p)[0], 'pode')

    def test_nome_comum_so_conta_com_a_pasta_na_frente(self):
        p = self.gravar(os.path.join(self.rascunho, 'base'))
        self.gravar(os.path.join(self.mockups, 'a.md'), 'a base do jogo')
        self.assertEqual(self.balde(p), ('palavra', 'sem card no nome'))
        self.gravar(os.path.join(self.mockups, 'a.md'), 'em scratchpad/base')
        self.assertEqual(self.balde(p)[0], 'fica')

    def test_na_duvida_so_com_a_palavra_do_dono(self):
        self.assertEqual(self.balde(self.lixo('solto')), ('palavra', 'sem card no nome'))
        self.assertEqual(self.balde(self.lixo('est-77')), ('palavra', 'de card que não está no board'))
        for nome, arq, texto, motivo in (
                ('est1-a', 'v.mp4', 'x', 'tem som, vídeo ou modelo 3D'), ('est1-b', 'i.png', b'\x89PNG c2pa', 'tem imagem feita por gerador'),
                ('est1-f', 'i.png', b'\x89PNG', limpeza.TEM_IMAGEM), ('est1-g', 'resposta.json', '{"b64": "iVBORw0KGgoAAA"}', limpeza.TEM_IMAGEM),
                ('est1-h', 'tudo.zip', 'x', 'tem pacote fechado: não vi o que há dentro')):
            self.gravar(os.path.join(self.rascunho, nome, arq), texto)
            self.assertEqual(self.balde(os.path.join(self.rascunho, nome)), ('palavra', motivo))
        pago = self.gravar(os.path.join(self.rascunho, 'est1-d', 'v.mp4'), b'0' * 200_000 + b'c2pa')
        self.assertEqual(self.balde(os.path.dirname(pago)), ('fica', 'tem som ou vídeo pago com crédito'))
        clone = os.path.join(self.rascunho, 'est1-e')
        git(self.tmp, 'clone', '-q', self.jogo, clone)
        self.assertEqual(self.balde(clone), ('palavra', 'tem um repositório git dentro'))
        self.gravar(os.path.join(self.mockups, 'EST-1', 'a.png'))
        self.assertEqual(self.balde(os.path.join(self.mockups, 'EST-1'))[0], 'palavra')

    def test_mockup_no_git_fica_e_o_do_jogo_desce_um_nivel(self):
        p = os.path.dirname(self.gravar(os.path.join(self.mockups, 'JOG', 'titulo', 'a.png')))
        self.assertIsNone(self.item(os.path.join(self.mockups, 'JOG')))
        self.assertEqual(self.balde(p)[0], 'palavra')
        git(self.estudio, 'add', p)
        self.assertEqual(self.balde(p), ('fica', 'está no git'))

    def test_sem_ler_os_cards_ou_os_programas_nada_pode_sair_sozinho(self):
        p = self.lixo()
        with mock.patch.object(boards, 'ler_chave', side_effect=boards.SemChave('x')):
            r = limpeza.montar(self.casa(), '', self.agora)
        self.assertEqual([x['balde'] for x in r['itens'] if x['caminho'] == p], ['palavra'])
        self.comandos_dos_outros.return_value = None
        self.assertEqual(self.balde(p), ('palavra', 'não vi que programas estão abertos'))

    def test_onde_o_sistema_nao_diz_o_que_esta_aberto_nada_sai(self):
        p = self.lixo()
        conferida = self.lista()
        self.abertos_agora.return_value = None                            # o Windows, sempre
        self.assertEqual(self.balde(p), ('palavra', 'não vi que programas estão abertos'))
        self.recusa('não vi que programas', conferida)
        self.recusa('não vi que programas', conferida, caminhos=[p])
        self.abertos_agora.side_effect = [[], None]                       # a resposta falha no meio da apagada
        with mock.patch.object(limpeza, 'PROGRAMAS_VALEM', -1):
            self.assertEqual(self.apagar(conferida, caminhos=[p])['recusado'][0]['motivo'], 'não vi que programas estão abertos')
        self.assertTrue(os.path.exists(p))

    def test_o_sistema_que_nao_responde_nao_vira_lista_vazia(self):
        self.trocados['abertos_agora'].stop()
        with mock.patch.object(sys, 'platform', 'linux'), mock.patch.object(limpeza, '_entradas', return_value=[]):
            self.assertIsNone(limpeza.abertos_agora())
        with mock.patch.object(sys, 'platform', 'win32'), mock.patch.object(sistema, 'WINDOWS', True):
            self.assertIsNone(limpeza.abertos_agora())
        with mock.patch.object(sys, 'platform', 'darwin'), mock.patch.object(shutil, 'which', return_value=None):
            self.assertIsNone(limpeza.abertos_agora())

    @unittest.skipUnless(sys.platform.startswith('linux') or sys.platform == 'darwin' and shutil.which('lsof'), 'este sistema não diz o que está aberto')
    def test_o_arquivo_aberto_de_verdade_e_visto(self):
        self.trocados['abertos_agora'].stop()
        p = self.gravar(os.path.join(self.tmp, 'fora', 'aberto.txt'))
        with open(p, encoding='utf-8'):
            self.assertIn(p, limpeza.abertos_agora())
        self.assertNotIn(p, limpeza.abertos_agora())

    def test_leitura_de_cards_velha_nao_vale(self):
        pasta = self.ler_cards()
        cards, falhas = limpeza.ler_cards(self.casa(), pasta, self.agora + 5 * 3600)
        self.assertEqual((cards, len(falhas)), ({}, 2))

    def test_rascunho_de_outro_projeto_nem_aparece(self):
        outro = os.path.join(self.rascunhos, 's', '2', 'scratchpad')
        self.gravar(os.path.join(outro, 'est-1-x', 'a'))
        self.sessao('/outro/projeto', outro)
        self.gravar(os.path.join(self.claude, 'projects', limpeza._slug(self.estudio), 'b.jsonl'), f'alguém citou {outro} na conversa\n')
        self.assertIsNone(self.item(os.path.join(outro, 'est-1-x')))

    def test_a_configuracao_nao_alcanca_o_que_e_proibido(self):
        for pasta in ('/', '~', self.estudio, self.jogo, self.tmp, self.claude, os.path.join(self.home, 'dados')):
            with self.subTest(pasta):
                self.gravar(os.path.join(self.home, 'estudio.toml'), self.toml + f"[[limpeza_pasta]]\npasta = '{pasta}'\n")
                with self.assertRaises(limpeza.Recusa):
                    limpeza.itens(self.casa())
        for tipo, pasta in (('rascunho', 'x'), ('export', '$NADA/x')):
            self.gravar(os.path.join(self.home, 'estudio.toml'), self.toml + f"[[limpeza_pasta]]\npasta = '{pasta}'\ntipo = '{tipo}'\n")
            self.assertRaises(config.Invalida, self.casa)
        self.assertRaises(limpeza.Recusa, limpeza.raiz_permitida, limpeza.Casa.__new__(limpeza.Casa), '')


    def test_o_que_tem_nome_de_chave_nem_entra_na_lista(self):
        for i, nome in enumerate(('.env', 'x.pem', 'chave-do-ouvinte', 'senha.txt', 'segredos.json', 'credencial_da_loja', 'Minha senha.md', 'api_key.txt')):
            with self.subTest(nome):
                p = os.path.join(self.rascunho, f'est1-k{i}')
                self.gravar(os.path.join(p, 'sub', nome))
                arq = self.lista()
                self.assertIsNone(self.item(p, arq))
                self.recusa('não está na lista', arq, caminhos=[p])
                with open(arq, encoding='utf-8') as fh:
                    self.assertNotIn(nome, fh.read())
        self.assertIn('fora da lista: 8 item(ns) com nome de senha ou chave', self.saida.getvalue())
        self.assertEqual(self.balde(self.lixo('est1-chaveiro'))[0], 'pode')

    def test_caminho_relativo_e_uso(self):
        texto = os.path.join(self.mockups, 'a', 'nota.md')
        p = os.path.dirname(self.gravar(os.path.join(self.mockups, 'comum', 'base.css')))
        for cita in ('href="../comum/base.css"', 'está em comum/', 'no scratchpad comum/base.css', '$S/comum/x'):
            with self.subTest(cita):
                self.gravar(texto, cita)
                self.assertEqual(self.balde(p), ('fica', 'citado por quem ainda o usa'))
        for outra in ('coisa comum', '/outro/projeto/comum/base.css'):
            with self.subTest(outra):
                self.gravar(texto, outra)
                self.assertEqual(self.balde(p)[0], 'palavra')

    def test_o_levantamento_da_limpeza_nao_e_uso(self):
        p = self.lixo('est-1-peca')
        self.gravar(os.path.join(self.mockups, 'ronda', 'ronda-1.tsv'), p)
        self.assertEqual(self.balde(p)[0], 'fica')
        self.gravar(os.path.join(self.home, 'estudio.toml'), self.toml + "[limpeza]\nlevantamentos = 'estudio/mockups/ronda'\n")
        self.assertEqual(self.balde(p)[0], 'pode')
        self.gravar(os.path.join(self.mockups, 'ronda', 'nota.md'), p)                                # só a tabela
        self.assertEqual(self.balde(p)[0], 'fica')

    def test_o_que_ja_espera_o_dono_nao_volta_a_poder_sair(self):
        espera = ('palavra', 'já esperava a palavra do dono')
        a, b = self.lixo('est1-aaa'), self.lixo('est1-bbb')
        imagem = self.gravar(os.path.join(a, 'i.png'))
        self.assertEqual(self.balde(a), ('palavra', limpeza.TEM_IMAGEM))
        os.remove(imagem)
        self.assertEqual(self.balde(a), espera)
        self.assertEqual(self.balde(b)[0], 'pode')
        limpeza.esperar(self.casa(), [b], 'Joseph', 'original de arte', self.agora)
        self.assertEqual(self.balde(b), espera)

    def test_a_falha_de_leitura_nao_prende_para_sempre(self):
        p = self.lixo()
        self.comandos_dos_outros.return_value = None
        self.assertEqual(self.balde(p)[0], 'palavra')
        self.comandos_dos_outros.return_value = []
        self.assertEqual(self.balde(p)[0], 'pode')


class TestWorktree(Base):
    def test_so_o_que_esta_na_main_e_todo_gravado(self):
        p = self.worktree()
        self.assertEqual(self.balde(p), ('pode', 'worktree com tudo na main'))
        novo = self.gravar(os.path.join(p, 'novo.txt'))
        self.assertEqual(self.balde(p), ('fica', 'worktree com mudança não gravada'))
        git(p, 'add', novo)
        git(p, 'commit', '-q', '-m', 'y')
        self.assertEqual(self.balde(p), ('fica', 'worktree com commit fora da main'))
        git(self.jogo, 'merge', '-q', 'jog-1-coisa')
        self.assertEqual(self.balde(p)[0], 'pode')
        self.assertIsNone(self.item(self.jogo))                                                        # o principal nunca é item

    def test_card_aberto_sessao_recente_retomada_e_tranca_seguram(self):
        self.assertEqual(self.balde(self.worktree('est-2-x', self.estudio)), ('fica', 'de card aberto'))
        p = self.worktree()
        ponto = self.gravar(os.path.join(self.home, 'dados', 'retomada', 'JOG-9.md'), f'pasta {p}')
        self.assertEqual(self.balde(p)[0], 'fica')
        os.remove(ponto)
        self.sessao(p, self.rascunho)
        t = os.path.join(self.claude, 'projects', limpeza._slug(p), 'a.jsonl')
        os.utime(t, (self.agora - 60,) * 2)
        self.assertEqual(self.balde(p), ('fica', 'uma sessão trabalhou nele há pouco'))
        os.utime(t, (1, 1))
        self.assertEqual(self.balde(p)[0], 'pode')
        git(self.jogo, 'worktree', 'lock', p)
        self.assertEqual(self.balde(p), ('fica', 'worktree trancado no git'))

    def test_arquivo_ignorado_que_nao_e_cache_pede_a_palavra(self):
        self.gravar(os.path.join(self.jogo, '.git', 'info', 'exclude'), '.godot/\nbuild/\n')
        p = self.worktree()
        self.gravar(os.path.join(p, '.godot', 'x'))
        self.assertEqual(self.balde(p)[0], 'pode')
        self.gravar(os.path.join(p, 'build', 'jogo.zip'))
        self.assertEqual(self.balde(p), ('palavra', 'worktree na main, com arquivo que só existe nele'))
        self.gravar(os.path.join(p, 'build', 'chave.txt'))
        self.assertIsNone(self.item(p))

    def test_sai_pelo_git_e_a_mudanca_de_depois_da_lista_segura(self):
        p, q = self.worktree(), self.worktree('jog-1-outra')
        arq = self.lista()
        self.gravar(os.path.join(q, 'trabalho.txt'))
        r = self.apagar(arq)
        self.assertEqual((r['saiu'], [x['caminho'] for x in r['recusado']]), ([p], [q]))
        self.assertTrue(os.path.exists(os.path.join(q, 'trabalho.txt')))
        self.assertNotIn(p, git(self.jogo, 'worktree', 'list'))
        self.assertIn('jog-1-coisa', git(self.jogo, 'branch'))

    def test_rascunho_com_worktree_dentro_espera_o_worktree(self):
        p = self.lixo()
        git(self.jogo, 'worktree', 'add', '-q', '--detach', os.path.join(p, 'wt'))
        self.assertEqual(self.balde(p)[0], 'fica')


class TestApagar(Base):
    def test_apaga_o_que_pode_e_registra_quem_aprovou(self):
        p, solto = self.lixo(), self.lixo('solto')
        r = self.apagar(self.lista(), palavra='pode tirar o G1')
        self.assertFalse(os.path.exists(p))
        self.assertTrue(os.path.exists(solto))
        linha = limpeza._registro(self.casa())[-1]
        self.assertEqual((linha['tipo'], linha['palavra'], linha['por'], linha['saiu'], linha['recusado']),
                         ('apagada', 'pode tirar o G1', 'Fulana', [p], []))
        self.assertEqual(linha['liberado'], linha['livre_depois'] - linha['livre_antes'])
        self.assertEqual(r['saiu'], [p])

    def test_o_da_palavra_sai_citado_e_o_que_fica_nao_se_escolhe(self):
        solto, aberto = self.lixo('solto'), self.lixo('est-2')
        arq = self.lista()
        self.recusa('em uso', arq, caminhos=[aberto])
        self.recusa('em uso', arq, grupos=[self.item(aberto, arq)['grupo']])
        self.recusa('não está na lista', arq, caminhos=[self.rascunho])
        self.recusa('não está na lista', arq, caminhos=[os.path.join(self.rascunho, '*')])
        self.recusa('não está na lista', arq, grupos=['G99'])
        self.assertEqual(self.apagar(arq, caminhos=[solto])['saiu'], [solto])

    def test_sem_a_palavra_dele_nao_apaga(self):
        p = self.lixo()
        arq = self.lista()
        self.recusa('aprovação', arq, palavra=' ')
        self.recusa('hora', arq, hora='hoje')
        self.recusa('depois da lista', arq, hora=f'{datetime.fromtimestamp(self.agora - 86400):%Y-%m-%d %H:%M}')
        self.recusa('depois da lista', arq, hora=f'{datetime.fromtimestamp(self.agora + 86400):%Y-%m-%d %H:%M}')
        self.recusa('quem apaga', arq, por='')
        self.assertTrue(os.path.exists(p))

    def test_sozinha_so_com_a_regra_da_casa(self):
        p, solto = self.lixo(), self.lixo('solto')
        arq = self.lista()
        nada = {'palavra': '', 'hora': '', 'sozinha': True}
        self.recusa('regra aprovada', arq, **nada)
        self.gravar(os.path.join(self.home, 'estudio.toml'), self.toml + '[limpeza]\nregra_aprovada = "pode, 01/02"\n')
        self.recusa('sem palavra', arq, **nada, grupos=['G2'])
        self.assertEqual(self.apagar(arq, **nada)['saiu'], [p])
        self.assertTrue(os.path.exists(solto))

    def test_o_que_mudou_ou_passou_a_ser_usado_nao_sai(self):
        a, b, c = self.lixo('est1-aaa'), self.lixo('est1-bbb'), self.lixo('est1-ccc')
        arq = self.lista()
        self.gravar(os.path.join(a, 'dentro', 'novo.txt'))
        self.gravar(os.path.join(self.home, 'dados', 'retomada', 'EST-9.md'), 'continua em scratchpad/est1-bbb')
        r = self.apagar(arq)
        self.assertEqual(r['saiu'], [c])
        self.assertEqual({x['caminho']: x['motivo'] for x in r['recusado']},
                         {a: 'mudou depois da lista', b: 'agora fica: citado por quem ainda o usa'})

    def test_o_mesmo_tamanho_com_outra_data_tambem_e_mudanca(self):
        p = self.lixo()
        arq = self.lista()
        os.utime(os.path.join(p, 'dentro', 'a.log'), ns=(1, 1))
        self.assertEqual(self.apagar(arq)['recusado'][0]['motivo'], 'mudou depois da lista')

    def test_card_reaberto_segura(self):
        p = self.lixo()
        arq = self.lista()
        self.cards['EST'][1] = ('Em produção', [])
        self.assertEqual(self.apagar(arq)['recusado'][0]['motivo'], 'agora fica: de card aberto')
        self.assertTrue(os.path.exists(p))

    def test_sem_ler_os_cards_nao_apaga_nada(self):
        p = self.lixo()
        arq = self.lista()
        self.cards['JOG'] = {}
        self.recusa('não li os cards', arq)
        self.assertTrue(os.path.exists(p))

    def test_lista_escrita_a_mao_ou_mudada_e_recusada(self):
        p = self.lixo()
        arq = self.lista()
        with open(arq, encoding='utf-8') as fh:
            d = json.load(fh)
        for alvo in ('/', self.tmp, os.path.join(self.tmp, 'fora'), self.rascunho + '/*', ''):
            d['itens'][0]['caminho'] = alvo
            self.recusa('não é uma lista', self.gravar(os.path.join(self.tmp, 'lista.json'), json.dumps(d)))
            self.recusa('mudou depois', self.gravar(os.path.join(self.home, 'dados', 'limpeza', 'lista-x.json'), json.dumps(d)))
        self.recusa('mudou depois', self.gravar(arq, json.dumps(d)))
        self.assertTrue(os.path.exists(p) and os.path.exists(os.path.join(self.tmp, 'fora')))

    def test_nem_uma_lista_registrada_alcanca_o_que_a_varredura_nao_acha(self):
        self.lixo()
        with open(self.lista(), encoding='utf-8') as fh:
            d = json.load(fh)
        fora = os.path.join(self.tmp, 'fora')
        alvos = ['/', '', fora, self.rascunho, self.estudio, self.jogo, os.path.join(self.rascunho, '..', '..', '..', 'fora'), self.rascunho + '/*']
        d['itens'] = [dict(d['itens'][0], caminho=a) for a in alvos]
        c, texto = self.casa(), json.dumps(d)
        arq = self.gravar(os.path.join(c.pasta, 'lista-f.json'), texto)
        limpeza._anotar(c, {'tipo': 'lista', 'por': 'Joseph', 'arquivo': 'lista-f.json', 'quando': d['quando'], 'sha256': hashlib.sha256(texto.encode()).hexdigest()})
        r = self.apagar(arq)
        self.assertEqual((r['saiu'], len(r['recusado'])), ([], len(alvos)))
        self.assertTrue(all(os.path.exists(x) for x in (fora, self.rascunho, self.estudio, self.jogo)))

    @COM_ATALHO
    def test_atalho_para_fora_nao_leva_o_alvo(self):
        fora = self.gravar(os.path.join(self.tmp, 'fora', 'precioso.txt'))
        os.symlink(os.path.dirname(fora), os.path.join(self.rascunho, 'est-1-atalho'))
        com = self.lixo('est-1-com')
        os.symlink(os.path.dirname(fora), os.path.join(com, 'para-fora'))
        arq = self.lista()
        self.assertEqual(self.item(os.path.join(self.rascunho, 'est-1-atalho'), arq)['motivo'], 'é um atalho')
        self.assertEqual(self.apagar(arq)['saiu'], [com])
        self.assertTrue(os.path.exists(fora))

    @COM_ATALHO
    def test_item_trocado_por_atalho_depois_da_lista(self):
        fora = self.gravar(os.path.join(self.tmp, 'fora', 'precioso.txt'))
        p = self.lixo()
        arq = self.lista()
        shutil.rmtree(p)
        os.symlink(os.path.dirname(fora), p)
        self.assertEqual(self.apagar(arq)['recusado'][0]['motivo'], 'mudou depois da lista')
        self.assertTrue(os.path.exists(fora))

    @COM_ATALHO
    def test_a_pasta_inteira_trocada_por_atalho_depois_da_lista(self):
        p = self.lixo()
        arq = self.lista()
        fora = os.path.join(self.tmp, 'fora', 'scratchpad')
        shutil.move(self.rascunho, fora)
        os.symlink(fora, self.rascunho)
        self.assertEqual(self.apagar(arq)['saiu'], [])
        self.assertTrue(os.path.exists(os.path.join(fora, os.path.basename(p), 'dentro', 'a.log')))


class TestConferencia(Base):
    def test_sem_a_conferencia_de_outra_pessoa_nada_sai(self):
        p, solto = self.lixo(), self.lixo('solto')
        arq = self.lista()
        self.recusa('conferência', arq, conferida=False)
        self.recusa('conferência', arq, conferida=False, grupos=[self.item(p, arq)['grupo']])
        for mesma in ('Joseph', ' joseph ', 'JOSEPH'):
            with self.assertRaisesRegex(limpeza.Recusa, 'outra pessoa'):
                self.conferir(arq, por=mesma)
        self.assertTrue(os.path.exists(p))
        self.recusa('conferência', arq, conferida=False, caminhos=[solto])
        self.assertTrue(os.path.exists(solto))
        self.assertEqual(self.apagar(arq, caminhos=[solto])['saiu'], [solto])
        self.assertEqual(self.apagar(arq)['saiu'], [p])

    def test_a_conferencia_vale_so_para_a_lista_conferida(self):
        self.lixo()
        velha = self.lista()
        self.conferir(velha)
        self.recusa('conferência', self.lista(), conferida=False)

    def test_o_nome_e_o_personagem_sao_a_mesma_pessoa(self):
        c = self.casa()
        f = next(x for x in c.org['funcionario'] if x.get('personagem'))
        self.assertEqual(c.pessoa(f['personagem']), c.pessoa(f['id']))

    def test_menos_deixa_o_item_e_so_ele(self):
        a, b, c = self.lixo('est1-aaa'), self.lixo('est1-bbb'), self.lixo('est1-ccc')
        arq = self.lista()
        self.recusa('não está na lista', arq, menos=[os.path.join(self.rascunho, 'errado')])
        self.conferir(arq, menos=[b])
        r = self.apagar(arq, conferida=False, menos=[a])
        self.assertEqual((r['saiu'], r['menos']), ([c], sorted([a, b])))
        self.assertEqual(self.balde(b), ('palavra', 'já esperava a palavra do dono'))


class TestHoraDaRonda(Base):
    def test_uma_vez_por_dia_e_antes_com_o_disco_cheio(self):
        c = self.casa()
        with mock.patch.object(limpeza, 'livre', return_value=int(50e9)) as livre:
            self.assertEqual(limpeza.precisa(c, self.agora), 'nenhuma ronda registrada')
            self.lista()
            self.assertEqual(limpeza.precisa(c, self.agora + 5 * 3600), '')
            self.assertIn('a última ronda', limpeza.precisa(c, self.agora + 24 * 3600))
            livre.return_value = int(8e9)
            self.assertEqual(limpeza.precisa(c, self.agora + 3600), '')
            self.assertIn('abaixo do limite de 20 GB', limpeza.precisa(c, self.agora + 5 * 3600))


if __name__ == '__main__':
    unittest.main()

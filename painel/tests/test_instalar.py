"""Testes do EST-nn: `bin/estudio instalar` faz de uma cópia limpa um estúdio.

Tudo roda numa cópia em pasta temporária, com outra pasta pessoal: nada aqui escreve nesta casa nem em ~/.claude. O painel
que abre no fim fica de fora (a prova dele, com o tempo, está no card).
Rode da raiz: python3 -m unittest discover -s painel/tests -p test_instalar.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

import relogio  # noqa: F401

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
sys.path.insert(0, PAINEL)

import config  # noqa: E402
import instalar  # noqa: E402

DO_PACOTE = ('bin', 'painel', 'skills', 'templates', 'estudio/organograma.toml')
R = {'nome': 'Estúdio Farol', 'dono': 'Alva', 'sigla': 'EST', 'jogo': ('Farol de Papel', 'FAR'), 'trello': True}


def retrato(pasta: str) -> dict:
    """caminho -> o conteúdo (ou para onde aponta) de tudo o que há em `pasta`, menos o que o Python guarda."""
    out = {}
    for onde, pastas, arquivos in os.walk(pasta):
        for nome in pastas + arquivos:
            p = os.path.join(onde, nome)
            if '__pycache__' in p:
                continue
            if os.path.islink(p):
                out[p] = os.readlink(p)
            elif os.path.isfile(p):
                with open(p, 'rb') as fh:
                    out[p] = fh.read()
            else:
                out[p] = None
    return out


class NaCopia(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.raiz, self.pessoal = os.path.join(self.tmp, 'copia'), os.path.join(self.tmp, 'pessoal')
        for parte in DO_PACOTE:
            de, para = os.path.join(RAIZ, parte), os.path.join(self.raiz, parte)
            os.makedirs(os.path.dirname(para), exist_ok=True)
            if os.path.isdir(de):
                shutil.copytree(de, para, ignore=shutil.ignore_patterns('tests', '__pycache__', 'dados', 'passagem'))
            else:
                shutil.copy(de, para)
        self.skills = os.path.join(self.pessoal, '.claude', 'skills')
        os.makedirs(os.path.join(self.skills, 'game-request'))                # uma skill dele, com o nome de uma do pacote
        with open(os.path.join(self.skills, 'game-request', 'SKILL.md'), 'w') as fh:
            fh.write('a que já estava')

    def rodar(self, *args, entrada=''):
        env = {'HOME': self.pessoal, 'PATH': os.environ['PATH'], 'ESTUDIO_PYTHON': sys.executable, 'LANG': 'pt_BR.UTF-8'}
        r = subprocess.run([os.path.join(self.raiz, 'bin', 'estudio'), 'instalar', *args], input=entrada, env=env,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def test_cinco_respostas_fazem_um_estudio(self):
        antes = retrato(self.tmp)
        rc, saida = self.rodar('--sem-painel', entrada='Estúdio Farol\nAlva\n\nFarol de Papel\nsim\n')
        self.assertEqual(rc, 0, saida)
        depois = retrato(self.tmp)
        self.assertEqual({k: depois.get(k) for k in antes}, antes, 'o instalador mudou ou apagou algo que já existia')
        novos = {os.path.relpath(k, self.tmp) for k in set(depois) - set(antes)}
        fora = {k for k in novos if not k.startswith('copia/estudio/')}
        self.assertEqual(fora, {f'pessoal/.claude/skills/{n}' for n in ('estudio', 'tarefa', 'base-de-conhecimento')})
        for k in fora | {'pessoal/.claude/skills/game-request'}:
            self.assertLess(saida.index(os.path.join(self.tmp, k)), saida.index('1. O nome do estúdio'), 'o que muda fora se diz antes')
        self.assertIn('game-request: já havia outra com o mesmo nome', saida)
        d = config.carregar(os.path.join(self.raiz, 'estudio'))
        self.assertEqual((d['empresa']['nome'], d['empresa']['ceo'], d['rastreador']['chaves']), ('Estúdio Farol', 'Alva', ['FAR', 'EST']))
        self.assertEqual([b['chave'] for b in d['boards']], ['EST', 'FAR'])
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, 'estudio', 'base', 'index.md')))

        rc, saida = self.rodar('--sem-painel', entrada='Outro\n\n\n\n\n')          # de novo: recusa, e nada muda
        self.assertEqual(rc, 1)
        self.assertIn('já é um estúdio instalado', saida)
        self.assertEqual(retrato(self.tmp), depois)

    def test_quem_chega_pelo_readme_em_ingles_responde_yes(self):
        self.assertEqual([instalar.sim_ou_depois(x) for x in ('yes', 'Y', 'sim', 'no', 'later', '')], [True] * 3 + [False] * 3)
        with self.assertRaises(ValueError):
            instalar.sim_ou_depois('talvez')

    def test_sair_no_meio_ou_responder_errado_nao_muda_nada(self):
        antes = retrato(self.tmp)
        self.assertIn('Saí antes de instalar', self.rodar(entrada='Estúdio Farol\nAlva\n')[1])
        rc, saida = self.rodar('--nome', 'Farol', '--dono', 'Alva', '--sigla', 'INT', '--jogo', '', '--trello', 'depois')
        self.assertEqual((rc, '"INT" não serve' in saida), (1, True), saida)
        self.assertEqual(retrato(self.tmp), antes)

    def test_sem_o_claude_code_ele_pula_as_skills_e_diz(self):
        shutil.rmtree(self.pessoal)
        os.makedirs(self.pessoal)
        sem_claude = ('import sys, instalar; tem = instalar.tem; instalar.tem = lambda *x: "claude" not in x and tem(*x); '
                      'sys.exit(instalar.main(sys.argv[1:]))')
        r = subprocess.run([sys.executable, '-c', sem_claude, '--sem-painel', '--nome', 'Farol', '--dono', 'Alva', '--sigla', 'FRL',
                            '--jogo', 'Horta na Lua', '--trello', 'depois'], cwd=os.path.join(self.raiz, 'painel'), capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, env={'HOME': self.pessoal, 'PATH': os.environ['PATH'], 'LANG': 'pt_BR.UTF-8'})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('nada: o Claude Code não está nesta máquina', r.stdout)
        self.assertIn('as quatro skills: puladas', r.stdout)
        self.assertEqual(os.listdir(self.pessoal), [], 'nada fora da pasta do estúdio')
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, 'estudio', 'estudio.toml')))

    def test_uma_base_que_ja_existe_fica(self):
        base = os.path.join(self.raiz, 'estudio', 'base')
        os.makedirs(base)
        with open(os.path.join(base, 'index.md'), 'w') as fh:
            fh.write('o que as sessões aprenderam')
        antes = retrato(base)
        rc, saida = self.rodar('--sem-painel', '--sem-skills', '--nome', '', '--dono', '', '--sigla', '', '--jogo', '', '--trello', '')
        self.assertEqual(rc, 0, saida)
        self.assertEqual(retrato(base), antes)
        self.assertEqual(os.listdir(self.skills), ['game-request'])


class AsRespostas(unittest.TestCase):
    def test_as_siglas(self):
        for nome, sigla in (('Farol de Papel', 'FAR'), ('Estúdio da Maré Alta', 'EMA'), ('Órbita', 'ORB'), ('7', ''), ('Int', '')):
            self.assertEqual(instalar.sigla_de(nome), sigla, nome)
        self.assertEqual(instalar.jogo_de('Farol de Papel (pap)', 'EST'), ('Farol de Papel', 'PAP'))
        self.assertIsNone(instalar.jogo_de('  ', 'EST'))
        for ruim in ('Estrela', 'Farol (F)', '7', 'x' * 61):                       # a da casa, curta demais, sem sigla, longo
            with self.assertRaises(ValueError, msg=ruim):
                instalar.jogo_de(ruim, 'EST')

    def test_os_arquivos_aguentam_qualquer_nome(self):
        nome = 'A "Casa" \\ | {dono} = #1'
        for jogo, trello in ((None, False), (None, True), ((nome, 'FAR'), False), ((nome, 'FAR'), True)):
            r = R | {'nome': nome, 'dono': nome, 'jogo': jogo, 'trello': trello}
            d = tomllib.loads(instalar.texto_do_estudio(r))
            self.assertEqual((d['estudio']['nome'], d['dono']['nome']), (nome, nome))
            self.assertEqual([j['nome'] for j in d.get('jogo', [])], [nome] if jogo else [])
            self.assertEqual(len(d.get('board', [])), trello * (2 if jogo else 1))
        self.assertEqual(tomllib.loads(instalar.TRELLO), {'workspace': ''})

    def test_as_decisoes_saem_preenchidas(self):
        with open(os.path.join(RAIZ, 'templates', 'decisoes.md'), encoding='utf-8') as fh:
            modelo = fh.read()
        com, sem = instalar.texto_das_decisoes(modelo, R), instalar.texto_das_decisoes(modelo, R | {'jogo': None})
        self.assertIn('| Farol de Papel | FAR | a definir |', com)
        self.assertNotIn('Farol de Papel', sem)
        for texto in (com, sem):
            self.assertTrue(texto.startswith('# As decisões do dono\n\nLido sempre'), texto[:80])
            self.assertNotIn('<!--', texto)
            self.assertEqual(set(instalar.re.findall(r'<[^>]+>', texto)), {'<nome>'})      # o do comando da orientação


if __name__ == '__main__':
    unittest.main()

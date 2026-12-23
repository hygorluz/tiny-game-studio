"""O merge e o push na main de um jogo só passam com o crítico aprovado naquele conteúdo.

Tudo pelo gancho e pelo comando de verdade, num jogo de mentira em pasta temporária, com um `origin` ao lado: sem laudo,
laudo de outro commit, laudo com médio, laudo certo, dispensa declarada, card da casa e o gancho que falha sozinho.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GANCHO = os.path.join(PAINEL, 'hooks', 'publicar-gate.py')
COMANDO = os.path.join(PAINEL, 'critico.py')
ORGANOGRAMA = '''[[setor]]
id = "x"
nome = "X"
coordenador = "ana"
[[funcionario]]
id = "ana"
nome = "Ana"
setor = "x"
[[funcionario]]
id = "bia"
nome = "Bia"
setor = "x"
[[funcionario]]
id = "caio"
nome = "Caio"
setor = "x"
'''


class _Jogo(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.home, self.dados, self.jogo = (os.path.join(self.dir, p) for p in ('estudio', 'dados', 'jogo'))
        os.makedirs(self.home)
        with open(os.path.join(self.home, 'estudio.toml'), 'w', encoding='utf-8') as fh:
            fh.write(f'[estudio]\nsigla = "CAS"\n\n[[jogo]]\nchave = "JOG"\nnome = "J"\nrepo = "{self.jogo}"\n')
        with open(os.path.join(self.home, 'organograma.toml'), 'w', encoding='utf-8') as fh:
            fh.write(ORGANOGRAMA)
        self.git('init', '-q', '--bare', '-b', 'main', os.path.join(self.dir, 'origin.git'), em=self.dir)
        self.git('init', '-q', '-b', 'main', self.jogo, em=self.dir)
        self.git('remote', 'add', 'origin', os.path.join(self.dir, 'origin.git'))
        self.commit('scenes/a.tscn', 'chore: o começo')
        self.git('push', '-q', 'origin', 'main')
        self.wt = os.path.join(self.dir, 'wt')                       # o worktree do card, como na casa
        self.git('worktree', 'add', '-q', '-b', 'jog-901-tela', self.wt)
        self.feito = self.commit('scenes/b.tscn', 'feat: a tela (JOG-901)', self.wt)

    def git(self, *args, em=None):
        r = subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', *args],
                           cwd=em or self.jogo, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def commit(self, arquivo, assunto, em=None):
        em = em or self.jogo
        os.makedirs(os.path.dirname(os.path.join(em, arquivo)), exist_ok=True)
        with open(os.path.join(em, arquivo), 'a', encoding='utf-8') as fh:
            fh.write(assunto + '\n')
        self.git('add', '-A', em=em)
        self.git('commit', '-q', '-m', assunto, em=em)
        return self.git('rev-parse', 'HEAD', em=em)

    def python(self, *args, entrada=''):
        env = {k: v for k, v in os.environ.items() if not k.startswith('EMPRESA_')}
        env.update(EMPRESA_HOME=self.home, EMPRESA_DADOS=self.dados, EMPRESA_PORTA='1')
        return subprocess.run([sys.executable, *args], input=entrada, env=env, cwd=self.dir, capture_output=True, text=True,
                              timeout=60)

    def gancho(self, cmd, em=None, script=GANCHO, **mais):
        return self.python(script, entrada=json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'cwd': em or self.wt,
                                                       'tool_input': {'command': cmd}, **mais}))

    def laudo(self, commit=None, graves=0, medios=0, card='JOG-901', por='ana', fez='caio', critico='bia'):
        return self.python(COMANDO, 'registrar', card, '--commit', commit or self.feito, '--rodada', '1', '--graves', str(graves),
                           '--medios', str(medios), '--critico', critico, '--fez', fez, '--por', por)

    def passa(self, cmd, em=None):
        r = self.gancho(cmd, em)
        self.assertEqual((r.returncode, r.stderr), (0, ''), cmd)
        return r.stdout

    def recusa(self, cmd, *trechos, em=None):
        r = self.gancho(cmd, em)
        self.assertEqual(r.returncode, 2, f'{cmd}\n{r.stdout}{r.stderr}')
        self.assertEqual(r.stderr.strip().count('\n'), 0, r.stderr)          # uma linha
        for t in trechos:
            self.assertIn(t, r.stderr, cmd)


PUSH = 'git push origin HEAD:main'
MERGE = 'git merge --no-ff jog-901-tela'


class TestOLaudo(_Jogo):
    def test_sem_laudo_nao_entra(self):
        self.recusa(PUSH, 'JOG-901', 'não tem laudo', 'critico registrar JOG-901')
        self.recusa(MERGE, 'JOG-901', em=self.jogo)

    def test_com_o_laudo_do_commit_entra_e_um_commit_a_mais_e_recusado_de_novo(self):
        r = self.laudo()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.passa(PUSH)
        self.passa(MERGE, self.jogo)
        self.commit('docs/nota.md', 'docs: a nota (JOG-901)', self.wt)
        self.commit('tests/t.gd', 'test: a tela (JOG-901)', self.wt)
        self.passa(PUSH)                                               # nada que o jogador vê
        self.commit('scenes/b.tscn', 'fix: a cor (JOG-901)', self.wt)
        self.recusa(PUSH, 'outro commit', 'scenes/b.tscn', 'rodada nova')
        self.recusa(MERGE, 'scenes/b.tscn', em=self.jogo)

    def test_arquivo_tirado_do_jogo_para_docs_tambem_conta(self):
        self.laudo()
        os.makedirs(os.path.join(self.wt, 'docs'))
        self.git('mv', 'scenes/a.tscn', 'docs/a.tscn', em=self.wt)
        self.git('commit', '-q', '-m', 'chore: muda de pasta (JOG-901)', em=self.wt)
        self.recusa(PUSH, 'scenes/a.tscn')

    def test_laudo_com_grave_ou_medio_nao_serve_e_a_rodada_nova_sim(self):
        for graves, medios in ((0, 1), (1, 0)):
            self.laudo(graves=graves, medios=medios)
            self.recusa(PUSH, f'{graves} grave', f'{medios} médio')
        self.laudo()
        self.passa(PUSH)

    def test_o_laudo_de_outro_card_nao_serve(self):
        self.laudo(card='JOG-902')
        self.recusa(PUSH, 'JOG-901', 'não tem laudo')

    def test_a_main_que_trouxe_coisa_do_jogo_pede_rodada_nova(self):
        self.laudo()
        self.commit('docs/x.md', 'docs: x (JOG-903)')
        self.git('push', '-q', 'origin', 'main')
        self.recusa(MERGE, 'traga a main', em=self.jogo)
        self.git('merge', '-q', '--no-edit', 'main', em=self.wt)
        self.passa(PUSH)                                               # a main só trouxe documento
        self.commit('scenes/c.tscn', 'feat: outra (JOG-903)')
        self.git('push', '-q', 'origin', 'main')
        self.git('merge', '-q', '--no-edit', 'main', em=self.wt)
        self.recusa(PUSH, 'scenes/c.tscn')

    def test_quem_fez_nao_registra_nem_julga(self):
        for nomes in ({'por': 'caio'}, {'critico': 'caio'}, {'por': 'ninguem'}):
            r = self.laudo(**nomes)
            self.assertNotEqual(r.returncode, 0, nomes)
        self.assertNotEqual(self.laudo(commit='HEAD').returncode, 0)   # o commit capturado se escreve por extenso
        self.assertNotEqual(self.laudo(commit='deadbeef').returncode, 0)
        self.assertNotEqual(self.laudo(card='CAS-901').returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.dados, 'laudos-critico.jsonl')))
        subs = os.path.join(self.dir, 's1', 'subagents')
        os.makedirs(subs)
        for desc, saida in (('card JOG-901 (Caio)', 2), ('registro JOG-901: o laudo (Ana)', 0)):
            with open(os.path.join(subs, 'agent-a1.meta.json'), 'w', encoding='utf-8') as fh:
                json.dump({'description': desc}, fh)
            r = self.gancho('/x/bin/estudio critico registrar JOG-901 --por ana', agent_id='a1',
                            transcript_path=os.path.join(self.dir, 's1.jsonl'))
            self.assertEqual(r.returncode, saida, r.stderr)


class TestADispensa(_Jogo):
    def dispensar(self, *mais, card='JOG-901', motivo='só muda o save, nada na tela'):
        return self.python(COMANDO, 'dispensar', card, '--commit', self.git('rev-parse', 'HEAD', em=self.wt), '--motivo', motivo,
                           '--por', 'caio', *mais)

    def test_a_dispensa_declarada_passa_com_o_motivo_a_vista(self):
        self.assertNotEqual(self.dispensar(motivo=' ').returncode, 0)
        r = self.dispensar()
        self.assertEqual(r.returncode, 0, r.stderr)
        aviso = json.loads(self.passa(PUSH))['systemMessage']
        self.assertIn('só muda o save', aviso)
        self.assertIn('só muda o save', self.python(COMANDO, 'listar', 'JOG').stdout)
        [ev] = [n for n in os.listdir(self.dados) if n.startswith('eventos-')]
        with open(os.path.join(self.dados, ev), encoding='utf-8') as fh:
            self.assertIn('só muda o save', fh.read())                 # no painel, na nota do card
        self.commit('scenes/b.tscn', 'fix: a cor (JOG-901)', self.wt)
        self.recusa(PUSH, 'scenes/b.tscn')

    def test_o_que_o_jogador_nao_ve_sobe_sem_laudo_e_sem_dispensa(self):
        for assunto in ('docs: a (JOG-901)', 'docs: a'):                # com e sem card
            self.git('reset', '-q', '--hard', 'main', em=self.wt)
            for arquivo in ('docs/a.md', 'tests/a.gd', 'tools/a.py', '.github/a.yml', '.claude/a.json', 'AGENTS.md', '.gitignore'):
                self.commit(arquivo, assunto, self.wt)
            self.assertEqual(self.passa(PUSH), '')
            self.assertEqual(self.passa(MERGE, self.jogo), '')
            self.commit('scenes/b.tscn', assunto, self.wt)
            self.recusa(PUSH)

    def sem_card(self):
        self.git('reset', '-q', '--hard', 'main', em=self.wt)
        self.git('branch', '-m', 'mexida', em=self.wt)
        return self.commit('scenes/b.tscn', 'fix: a cor', self.wt)

    def test_a_dispensa_sem_card_vale_com_o_motivo(self):
        c = self.sem_card()
        self.assertNotEqual(self.python(COMANDO, 'dispensar', 'JOG', '--commit', c, '--motivo', ' ').returncode, 0)
        r = self.python(COMANDO, 'dispensar', 'JOG', '--commit', c, '--motivo', 'só muda o save')
        self.assertEqual((r.returncode, r.stderr), (0, ''))
        aviso = json.loads(self.passa(PUSH))['systemMessage']
        self.assertIn('JOG sem card', aviso)
        self.assertIn('só muda o save', aviso)
        self.commit('scenes/b.tscn', 'fix: outra cor', self.wt)
        self.recusa(PUSH, 'scenes/b.tscn')
        self.git('reset', '-q', '--hard', 'main', em=self.wt)
        self.commit('scenes/b.tscn', 'feat: a tela (JOG-901)', self.wt)
        self.recusa(PUSH, 'JOG-901')                                    # a dispensa sem card não serve a um card

    def test_o_laudo_sem_card_aceita_quem_nao_e_da_equipe(self):
        c = self.sem_card()
        self.assertNotEqual(self.laudo(c, card='JOG', fez='a sessão', critico='A sessão', por='o crítico').returncode, 0)
        self.assertEqual(self.laudo(c, card='JOG', fez='a sessão', critico='o crítico', por='o crítico').returncode, 0)
        self.assertEqual(self.passa(PUSH), '')

    def test_a_recusa_traz_o_comando_pronto_com_e_sem_card(self):
        for card in ('JOG-901', 'JOG'):
            c = self.feito if card != 'JOG' else self.sem_card()
            erro = self.gancho(PUSH).stderr
            self.assertIn('`git commit` e `git push` vão em comandos separados', erro)
            [dispensar] = [x for x in erro.split('`') if ' critico dispensar ' in x]
            [registrar] = [x for x in erro.split('`') if ' critico registrar ' in x]
            for comando in (dispensar, registrar):
                args = shlex.split(comando)[2:]
                self.assertEqual(args[1:4], [card, '--commit', c[:9]])
                troca = {'QUEM FEZ': 'caio', 'QUEM JULGOU': 'bia', 'QUEM REGISTRA': 'ana', 'N': '1'}
                if comando is dispensar:
                    self.assertNotEqual(self.python(COMANDO, *args).returncode, 0)      # copiado sem escrever o motivo
                    troca[args[args.index('--motivo') + 1]] = 'só muda o save'
                r = self.python(COMANDO, *(troca.get(a, a) for a in args))
                self.assertEqual(r.returncode, 0, f'{comando}\n{r.stderr}')

    def test_a_dispensa_nao_apaga_um_laudo_reprovado(self):
        self.laudo(medios=1)
        self.assertNotEqual(self.dispensar().returncode, 0)


class TestOQueOGanchoToca(_Jogo):
    def test_as_formas_de_chegar_a_main(self):
        for cmd in ('git push origin jog-901-tela:refs/heads/main', 'git push -u origin +HEAD:main',
                    f'cd {self.wt} && git push origin HEAD:main 2>&1 | tail -3', f'WT={self.wt}; git -C "${{WT:?}}" push origin HEAD:main',
                    'bash -c "git push origin HEAD:main"', 'timeout 60 git push origin HEAD:main',
                    'git push origin "$NAO_SEI"'):
            self.recusa(cmd)
        self.git('merge', '-q', 'jog-901-tela')                         # o merge feito à mão: o push ainda confere
        for cmd in ('git push', 'git push --all', 'git push origin main'):
            self.recusa(cmd, em=self.jogo)
        self.git('reset', '-q', '--hard', 'origin/main')
        self.recusa('gh pr merge 3 --squash', 'git')
        self.recusa('git add -A && git commit -m x && git push origin HEAD:main', 'num comando só')
        self.recusa('git checkout main && git merge jog-901-tela', 'num comando só', em=self.jogo)
        self.recusa('git pull origin jog-901-tela', em=self.jogo)
        self.recusa('git push origin HEAD:main "', 'não se lê')

    def test_o_que_segue_sem_laudo(self):
        for cmd in ('git push origin jog-901-tela', 'git push -u origin HEAD', 'git push', 'git merge origin/main', 'git status',
                    'git commit -m "o git push origin main pede laudo"', 'git push --dry-run origin HEAD:main', 'git merge --abort',
                    'git fetch && git merge main', 'git commit -m x && git push origin HEAD'):
            self.passa(cmd)
        for cmd in ('git pull', 'git pull --ff-only origin main', 'git fetch && git merge --ff-only origin/main', 'git push origin main',
                    'git checkout main && git pull'):
            self.passa(cmd, self.jogo)

    def test_o_repositorio_da_casa_e_qualquer_outro_ficam_de_fora(self):
        casa = os.path.join(self.dir, 'casa')
        self.git('init', '-q', '-b', 'main', casa, em=self.dir)
        self.commit('painel/a.py', 'x (CAS-901)', casa)
        self.git('checkout', '-q', '-b', 'cas-901', em=casa)
        self.commit('painel/a.py', 'y (CAS-901)', casa)
        self.passa(PUSH, casa)
        self.git('checkout', '-q', 'main', em=casa)
        self.passa('git merge cas-901 && git push origin main', casa)

    def test_card_da_casa_no_repositorio_do_jogo_so_passa_fora_do_jogo(self):
        self.git('reset', '-q', '--hard', 'main', em=self.wt)
        self.commit('.claude/settings.json', 'chore: os ganchos (CAS-901)', self.wt)
        self.passa(PUSH)
        self.commit('scenes/b.tscn', 'chore: a cena (CAS-901)', self.wt)
        self.recusa(PUSH, 'CAS-901', 'scenes/b.tscn')

    def test_jogo_sem_git_fica_de_fora(self):
        shutil.rmtree(os.path.join(self.jogo, '.git'))
        self.passa('git push origin HEAD:main', self.jogo)


class TestOGanchoQueFalha(_Jogo):
    def test_o_defeito_do_gancho_e_dito_e_nao_vira_aprovacao(self):
        with open(os.path.join(self.home, 'estudio.toml'), 'a', encoding='utf-8') as fh:
            fh.write('[[jogo\n')
        self.recusa(PUSH, 'defeito do próprio gancho', 'não é falta de laudo')
        self.passa('git status')
        self.passa('ls')

    def test_o_modulo_que_nao_abre_tambem(self):
        casa = os.path.join(self.dir, 'casa')
        copia = os.path.join(casa, 'painel')
        shutil.copytree(PAINEL, copia, ignore=shutil.ignore_patterns('tests', 'dashboard', 'dados', '__pycache__'))
        with open(os.path.join(copia, 'critico.py'), 'w', encoding='utf-8') as fh:
            fh.write('def (\n')
        gancho = os.path.join(copia, 'hooks', 'publicar-gate.py')
        r = self.gancho(PUSH, script=gancho)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn('SyntaxError', r.stderr)
        self.assertEqual(self.gancho('git push origin', self.dir, script=gancho).returncode, 2)
        self.assertEqual(self.gancho('ls', script=gancho).returncode, 0)
        r = self.gancho('git merge conserto', casa, script=gancho)       # o conserto do próprio gancho não fica preso nele
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn('SyntaxError', r.stderr)
        self.assertEqual(self.gancho(f'git -C {self.wt} push origin HEAD:main', casa, script=gancho).returncode, 2)


if __name__ == '__main__':
    unittest.main()

"""Testes do EST-nn: a sessão do Gerente não grava arquivo do estúdio nem dos jogos, nem roda o que produz ou mede algo; ela
delega. O que ela usa para delegar passa, e na dúvida também.

As pastas são de mentira, com git de verdade. Rode da raiz: python3 -m unittest discover -s painel/tests
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

import relogio  # noqa: F401  (a hora local dos testes é meio-dia)

PAINEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(PAINEL)
sys.path.insert(0, PAINEL)

import config  # noqa: E402
import empresa  # noqa: E402
import execucao  # noqa: E402

spec = importlib.util.spec_from_file_location('execucao_gate_teste', os.path.join(PAINEL, 'hooks', 'escrita-gate.py'))
gancho = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gancho)
ORG = config.carregar(os.path.join(RAIZ, 'estudio'))
PY = 'python3 -I - <<\'EOF\'\n%s\nEOF'


@unittest.skipIf(os.name == 'nt', 'os comandos são os do bash, com caminhos do macOS e do Linux')
class TestExecucao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.dir = os.path.realpath(d.name)
        cls.casa, cls.jogo, cls.wt, cls.fora = (os.path.join(cls.dir, n) for n in ('casa', 'jogo', 'casa-wt', 'fora'))
        for pasta in (cls.casa, cls.jogo, cls.fora):
            subprocess.run(['git', 'init', '-q', pasta], check=True)
        subprocess.run(['git', '-C', cls.casa, '-c', 'user.name=a', '-c', 'user.email=a', 'commit', '-q', '--allow-empty',
                        '-m', 'x'], check=True)
        subprocess.run(['git', '-C', cls.casa, 'worktree', 'add', '-q', cls.wt], check=True, capture_output=True)
        for arq in ('casa/bin/estudio', 'casa/mede.py', 'casa/painel/boards.py', 'jogo/tools/run_tests.sh', 'fora/le.py'):
            os.makedirs(os.path.dirname(os.path.join(cls.dir, arq)), exist_ok=True)
            open(os.path.join(cls.dir, arq), 'w', encoding='utf-8').close()

    def motivo(self, tool, inp, cwd=None):
        return execucao.motivo(tool, inp, cwd or self.casa, self.casa, [self.jogo])

    def comandos(self, recusa: bool, *cmds):
        for cmd in cmds:
            cmd = cmd.replace('@', self.dir)
            with self.subTest(cmd=cmd[:200]):
                (self.assertIsNotNone if recusa else self.assertIsNone)(self.motivo('Bash', {'command': cmd}))

    def test_write_edit_e_notebook_no_estudio_no_jogo_e_no_worktree(self):
        for tool, campo in (('Write', 'file_path'), ('Edit', 'file_path'), ('NotebookEdit', 'notebook_path')):
            for onde in (self.casa, self.jogo, self.wt):
                self.assertIn(tool, self.motivo(tool, {campo: os.path.join(onde, 'novo', 'a.md')}) or '', onde)
            self.assertIsNotNone(self.motivo(tool, {campo: 'a.md'}))
            for livre in (os.path.join(self.fora, 'memory', 'a.md'), os.path.join(self.casa, 'estudio', 'passagem', 'a.md'), ''):
                self.assertIsNone(self.motivo(tool, {campo: livre}), livre)

    def test_comando_que_grava_copia_move_ou_apaga(self):
        self.comandos(True, 'echo x > a.md', 'cat >> @/jogo/a.md <<\'F\'\ntexto\nF', 'D=@/casa/x; mkdir -p "$D" && ls',
                      'cp @/fora/a.png @/casa/b.png', 'mv @/casa/a @/fora/a', 'rm -f a.md', 'cd @/jogo && touch a', "sed -i '' 's/a/b/' a.md",
                      'sed -i s/a/b/ *.md', 'cat x | tee @/casa-wt/a', 'for i in 1 2; do cp @/fora/$i.png @/casa/$i.png; done',
                      'git commit -m x', 'git -C @/jogo push', 'cd @/fora; git -C @/casa worktree add ../y', 'find @/casa -name x -delete',
                      PY % "p='a.md'\nopen(p,'w').write('x')", PY % "from pathlib import Path\n(Path('@/casa')/'a').write_text('x')",
                      "F=@/casa/a.md; python3 - \"$F\" <<'P'\nimport sys\nf=sys.argv[1]\nopen(f,'a').write('x')\nP",
                      "python3 -c \"import shutil; shutil.copy('@/fora/a', '@/jogo/a')\"")

    def test_programa_que_produz_ou_mede(self):
        self.comandos(True, 'ffmpeg -i @/fora/a.wav @/fora/b.m4a', 'cd @/fora && ffprobe a.m4a', 'sips -Z 800 a.png --out @/fora/b.png',
                      'codex ' + 'exec -m x "y" < /dev/null', 'python3 -m unittest discover', 'nice -n 10 python3 @/casa/mede.py',
                      'timeout 60 @/jogo/tools/run_tests.sh --fast', 'bash @/jogo/tools/run_tests.sh', 'E=@/casa/bin/estudio; $E suite --dono x',
                      PY % "from PIL import Image\nImage.new('RGB',(1,1)).save('@/fora/a.png')")

    def test_delegar_ler_e_escrever_no_rascunho_passa(self):
        self.comandos(False, *(f'E=@/casa/bin/estudio; $E {s}' for s in ('delegacao card | head -60', 'painel status', 'turno ronda --resumo "a > b"',
                      'gerente --sid x', 'trava ver', 'boards AAA --vigiar 10', 'ganchos AAA', 'orientacao ana')),
                      'date; cat a.md 2>/dev/null | head -3', 'ls -la @/jogo >/dev/null 2>&1', 'git log --oneline -3; git status -sb; git worktree list',
                      'git apply --check a.patch', 'cp a.png @/fora/a.png', 'echo "- 10:00 x > y; rm z" >> @/fora/fila.md', 'mkdir -p @/fora/x',
                      "cat > @/fora/brief.md <<'F'\nrm -rf x\necho a > b.md\nF", 'python3 @/fora/le.py a.md', 'python3 @/casa/painel/boards.py',
                      'sips -g pixelWidth a.png', PY % "print(open('a.md').read())", 'grep -rn "ffmpeg" . | head', 'echo "$(date) ok"',
                      'cp x estudio/passagem/ULTIMA.md')

    def test_na_duvida_passa(self):
        self.comandos(False, 'cp a "$DE_FORA/b"', 'cd "$DE_FORA" && rm x', 'echo "aspas que não fecham > a.md', 'programa-que-nao-conheco a.md',
                      PY % "import sys\nopen(sys.stdin.read(),'w')", PY % "p='a.md'\nt=open(p).read()\np='@/fora/b'\nopen(p,'w').write(t)",
                      PY % 'isto não é python (', 'rm a.md' + ' ' * execucao.LIMITE)

    # ---- a recusa, pelo gancho
    def decidir(self, sid='G', tool='Write', org=ORG, **mais):
        inp = {'file_path': os.path.join(RAIZ, 'a.md')} if tool == 'Write' else {'command': 'echo x > a.md'}
        h = {'hook_event_name': 'PreToolUse', 'session_id': sid, 'tool_name': tool, 'cwd': RAIZ, 'tool_input': inp, **mais}
        casa, gancho.HOME = gancho.HOME, os.path.join(RAIZ, 'estudio')
        try:
            return gancho.decidir(h, org, gerente='G', mapa={})
        finally:
            gancho.HOME = casa

    def test_a_recusa_diz_a_quem_delegar(self):
        for tool in ('Write', 'Bash', 'mcp__terminal__run_in_terminal'):
            dito = self.decidir(tool=tool) or ''
            self.assertIn('O Gerente não executa, delega', dito, tool)
            for onde in ('estudio', 'jogos'):
                rotina = ORG['execucao'][onde]
                d = empresa.delegacao_de(ORG, rotina)
                self.assertIn(f'`{rotina}` (model={d["modelo"]} effort={d["esforco"]}', dito)

    def test_subagente_outra_sessao_e_estudio_sem_a_secao_passam(self):
        for tool in ('Write', 'Bash'):
            self.assertIsNone(self.decidir(tool=tool, agent_id='a1'))
            self.assertIsNone(self.decidir(tool=tool, sid='outra'))
            self.assertIsNone(self.decidir(tool=tool, org={k: v for k, v in ORG.items() if k != 'execucao'}))

    def test_erro_do_leitor_deixa_passar_e_nao_solta_as_outras_recusas(self):
        antes, execucao.motivo = execucao.motivo, lambda *_: 1 / 0
        try:
            self.assertIsNone(self.decidir())
            self.assertIsNotNone(self.decidir(tool='Bash', tool_input={'command': 'bin/estudio nota "x"'}))
        finally:
            execucao.motivo = antes

    def test_o_gancho_esta_ligado_nas_ferramentas_de_arquivo(self):
        with open(os.path.join(RAIZ, '.claude', 'settings.json'), encoding='utf-8') as fh:
            pre = json.load(fh)['hooks']['PreToolUse']
        rx, = (x['matcher'] for x in pre if any('hook escrita' in h['command'] for h in x['hooks']))
        for f in ('Write', 'Edit', 'NotebookEdit', 'Bash', 'mcp__terminal__run_in_terminal'):
            self.assertTrue(re.fullmatch(rx, f), f)


if __name__ == '__main__':
    unittest.main()

"""O teste de fumaça de uma cópia nova: leva o pacote para uma pasta vazia, com espaço e acento no nome, e usa a
entrada do sistema como uma pessoa usaria. É o que o CI roda nos três sistemas; aqui, de dentro de uma cópia:

    python3 painel/tests/fumaca.py

Instala, liga as skills numa pasta pessoal vazia, faz a lista da limpeza e vê o apagar recusar, sobe e para o painel, roda um gancho e
abre e fecha a demonstração. Nada
da máquina muda: a pasta pessoal é outra e tudo fica numa pasta temporária. Sai com 0 só se todos os passos passaram.
"""
import html
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WINDOWS = os.name == 'nt'
PRAZO = 180                      # s: a máquina do CI é lenta
SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Falhou(Exception):
    pass


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def atende(porta: int) -> bool:
    try:
        with SEM_PROXY.open(f'http://127.0.0.1:{porta}/api/estado', timeout=10) as r:
            return r.status == 200 and isinstance(json.load(r), dict)
    except (OSError, ValueError):
        return False


def bash_do_git() -> str | None:
    """No Windows, o bash que vem com o Git, o que o Claude Code usa. O primeiro do PATH pode ser o do WSL, que é outro sistema."""
    git = shutil.which('git')
    pasta = os.path.dirname(git) if git else ''
    for _ in range(3):                       # o git mora em cmd/, bin/ ou mingw64/bin/, na pasta do Git
        pasta = os.path.dirname(pasta)
        bash = os.path.join(pasta, 'bin', 'bash.exe')
        if pasta and os.path.isfile(bash):
            return bash
    return None


def esperar(condicao, dito: str):
    fim = time.monotonic() + PRAZO
    while not condicao():
        if time.monotonic() > fim:
            raise Falhou(f'{dito}: não aconteceu em {PRAZO} s')
        time.sleep(0.3)


class Copia:
    def __init__(self, pasta: str):
        self.pasta, self.raiz = pasta, os.path.join(pasta, 'Meu Estúdio')
        self.pessoal, self.temporaria = os.path.join(pasta, 'pessoal'), os.path.join(pasta, 'temporária')
        shutil.copytree(RAIZ, self.raiz, ignore=shutil.ignore_patterns('.git', '__pycache__', 'dados', 'passagem'))
        os.makedirs(os.path.join(self.pessoal, '.claude'))
        os.makedirs(self.temporaria)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('EMPRESA_', 'ESTUDIO_', 'KB_', 'CLAUDE'))}
        self.env.update(HOME=self.pessoal, USERPROFILE=self.pessoal, TMPDIR=self.temporaria, TEMP=self.temporaria, TMP=self.temporaria,
                        EMPRESA_PORTA=str(porta_livre()),
                        ESTUDIO_PYTHON=sys.executable)      # a entrada roda no Python que se testa, não no que a máquina já trazia
        self.entrada = os.path.join(self.raiz, 'bin', 'estudio.cmd' if WINDOWS else 'estudio')

    def rodar(self, *args, entrada: str = '', codigo: int = 0, por: list[str] | None = None) -> str:
        # a saída vai para um arquivo: o painel que sobe não pode segurar o cano deste processo
        with tempfile.TemporaryFile('w+', encoding='utf-8', errors='replace') as saida:
            r = subprocess.run([*(por or [self.entrada]), *args], input=entrada.encode(), env=self.env, cwd=self.pasta, stdout=saida,
                               stderr=subprocess.STDOUT, timeout=PRAZO)
            saida.seek(0)
            texto = saida.read()
        if r.returncode != codigo:
            raise Falhou(f'{" ".join(args)}: saiu com {r.returncode}, esperado {codigo}\n{texto}')
        return texto


def dizer(passo: str):
    print(f'passou: {passo}', flush=True)


def conferir(certo: bool, dito: str):
    if not certo:
        raise Falhou(dito)


def limpeza(c: Copia):
    """Quem nunca leu nada sobre ela: `listar` só lê, e `apagar` recusa sem a palavra do dono e sem a conferência de outra pessoa."""
    git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', '-C', c.raiz]
    for args in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'o meu estúdio']):      # quem instala tem um clone
        subprocess.run([*git, *args], env=c.env, check=True, capture_output=True, timeout=PRAZO)
    teste = os.path.join(c.raiz, 'estudio', 'mockups', 'prova', 'nota.txt')
    os.makedirs(os.path.dirname(teste))
    with open(teste, 'w', encoding='utf-8') as fh:
        fh.write('uma nota')
    conferir('mudou há menos de 2 dias: 1 item' in c.rodar('limpeza', 'listar', '--por', 'Ana'), 'a lista não trouxe o item novo como em uso')
    pasta = os.path.join(c.raiz, 'estudio', 'dados', 'limpeza')
    lista = os.path.join(pasta, next(n for n in os.listdir(pasta) if n.startswith('lista-')))
    apagar = ['limpeza', 'apagar', lista, '--por', 'Ana']
    sim = ['--palavra', 'pode', '--hora', time.strftime('%Y-%m-%d %H:%M')]
    item = ['--item', os.path.dirname(teste)]
    for args, dito in ((['--sozinha'], 'não tem regra aprovada'), ([], 'falta a aprovação do dono'), (item, 'falta a aprovação do dono'),
                       (sim, 'conferência de outra pessoa'), ([*sim, *item], 'conferência de outra pessoa')):
        conferir(dito in c.rodar(*apagar, *args, codigo=2), f'o apagar não disse "{dito}"')
    conferir('outra pessoa' in c.rodar('limpeza', 'conferir', lista, '--por', 'ana', codigo=2), 'quem fez a lista a conferiu')
    c.rodar('limpeza', 'conferir', lista, '--por', 'Bia')
    conferir('nenhuma página' in c.rodar(*apagar, *sim, codigo=2), 'apagou sem a página que o dono viu')
    pagina = os.path.join(c.pasta, 'pagina.html')
    with open(lista, encoding='utf-8') as fh, open(pagina, 'w', encoding='utf-8') as sai:      # o caminho como a lista o escreve
        sai.writelines(f'<p>{html.escape(x["caminho"])}</p>' for x in json.load(fh)['itens'] if x['caminho'].endswith('prova'))
    conferir('mostra 1 item' in c.rodar('limpeza', 'mostrar', lista, '--pagina', pagina, '--por', 'Ana'), 'a página não mostrou o item')
    sim[-1] = time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time() + 60))      # o sim vem depois da página, e a hora não tem segundos
    conferir('não li os cards' in c.rodar(*apagar, *sim, codigo=2), 'apagou sem ler os cards')
    if WINDOWS:                                # os cards lidos (nenhum board): falta saber o que está aberto
        conferir('não vi que programas' in c.rodar(*apagar, *sim, '--cards', c.pasta, codigo=2), 'apagou sem saber o que está aberto')
    else:
        conferir('está em uso' in c.rodar(*apagar, *sim, *item, '--cards', c.pasta, codigo=2), 'o item em uso não foi recusado')
        conferir('saíram 0' in c.rodar(*apagar, *sim, '--cards', c.pasta), 'neste sistema o apagar não funciona')
    conferir(os.path.isfile(teste), 'o apagar levou um item sem poder')
    dizer('listar a limpeza e recusar apagar')


def passos(c: Copia):
    c.rodar('instalar', '--nome', 'Estúdio Farol', '--dono', 'Ana Conceição', '--sigla', 'EST', '--jogo', 'Farol de Papel (FAR)',
            '--trello', 'depois', '--sem-skills', '--sem-painel')
    conferir(c.rodar('config', 'dono.nome').strip() == 'Ana Conceição', 'o nome com acento não voltou igual da configuração')
    dizer('instalar numa pasta com espaço e acento')

    c.rodar('skills', 'instalar')
    c.rodar('skills', 'status')
    conferir(os.path.isfile(os.path.join(c.pessoal, '.claude', 'skills', 'estudio', 'SKILL.md')), 'a skill ligada não se lê')
    conferir('já ligada' in c.rodar('skills', 'instalar'), 'ligar de novo não reconheceu a skill')
    dizer('ligar as skills')

    limpeza(c)

    porta = int(c.env['EMPRESA_PORTA'])
    c.rodar('painel', 'start')
    try:
        conferir(atende(porta), 'o painel subiu e não atende')
        conferir('painel no ar' in c.rodar('painel', 'status'), 'o status não achou o painel')
        evento = json.dumps({'hook_event_name': 'PreToolUse', 'session_id': 's', 'tool_name': 'Read', 'tool_input': {'file_path': 'ação.py'}})
        entradas = [None]
        if WINDOWS and bash_do_git():
            entradas.append([bash_do_git(), os.path.join(c.raiz, 'bin', 'estudio').replace(os.sep, '/')])
        elif WINDOWS:
            print('não avaliado: o gancho pelo Git Bash, porque o Git não foi achado', flush=True)
        for por in entradas:                  # no Windows, o Claude Code chama os ganchos pelo Git Bash
            conferir(c.rodar('hook', 'registrar', entrada=evento, por=por) == '', 'o gancho escreveu na saída')
        dados = os.path.join(c.raiz, 'estudio', 'dados')
        gravados = ''.join(open(os.path.join(dados, n), encoding='utf-8').read() for n in os.listdir(dados) if n.startswith('eventos-'))
        conferir(gravados.count('ação.py') >= len(entradas), 'o gancho não gravou o evento')
        c.rodar('trava', 'pegar', 'card-EST-1', '--dono', 'EST-1')
        conferir('card-EST-1' in c.rodar('trava', 'ver'), 'a trava não ficou')
        c.rodar('trava', 'pegar', 'card-EST-1', '--dono', 'EST-2', codigo=4)
    finally:
        c.rodar('painel', 'stop')
    esperar(lambda: not atende(porta), 'o painel parar')
    c.rodar('painel', 'status', codigo=1)
    del c.env['ESTUDIO_PYTHON']                # e sem dizer qual: a entrada acha um Python sozinha
    c.rodar('config', 'dono.nome')
    dizer('subir o painel, gravar um evento, travar e parar')

    porta = porta_livre()
    # no Windows, o Ctrl-Break vai direto ao Python: o cmd pararia para perguntar se encerra o lote
    comando = [sys.executable, os.path.join(c.raiz, 'painel', 'exemplo.py')] if WINDOWS else [c.entrada, 'exemplo']
    env = {**c.env, 'PYTHONUTF8': '1'}
    grupo = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {}
    with open(os.path.join(c.pasta, 'exemplo.txt'), 'w+', encoding='utf-8', errors='replace') as saida:
        p = subprocess.Popen([*comando, '--porta', str(porta)], env=env, cwd=c.pasta, stdin=subprocess.DEVNULL, stdout=saida,
                             stderr=subprocess.STDOUT, **grupo)
        try:
            esperar(lambda: p.poll() is not None or atende(porta), 'a demonstração abrir')
            conferir(p.poll() is None, 'a demonstração caiu')
            p.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
            conferir(p.wait(PRAZO) == 0, f'a demonstração fechou com {p.returncode}')
        except Falhou as exc:
            saida.seek(0)
            raise Falhou(f'{exc}\n{saida.read()}') from None
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    esperar(lambda: not atende(porta), 'a demonstração parar')
    sobrou = [n for n in os.listdir(c.temporaria) if n.startswith('estudio-exemplo-')]
    conferir(not sobrou, f'a demonstração deixou {sobrou}')
    dizer('abrir a demonstração e fechar sem deixar nada')


def main() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding='utf-8', errors='replace')
    pasta = os.path.realpath(tempfile.mkdtemp(prefix='fumaca-'))
    try:
        passos(Copia(pasta))
    except (Falhou, OSError, subprocess.TimeoutExpired) as exc:
        print(f'FALHOU: {exc}', file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
    print('a cópia instala, abre e fecha neste sistema')
    return 0


if __name__ == '__main__':
    sys.exit(main())

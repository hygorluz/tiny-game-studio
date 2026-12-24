"""O corpo do `bin/estudio`. As entradas são finas: `bin/estudio`, em Bash, no Mac e no Linux, e `bin/estudio.cmd` no
Windows. Elas só acham o Python e chamam este arquivo; a lista dos comandos está no começo do `bin/estudio`.

O que é um programa à parte roda no lugar deste processo, com a linha de comando dele (o `ps` acha a suíte por ela): no Mac e no
Linux, pelo `exec`; no Windows, que não tem um, como filho, com a mesma saída. Os ganchos nem passam por aqui no Mac e no
Linux: a entrada chama cada um direto, porque rodam a cada ação. Só a biblioteca padrão.
"""

import os
import re
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import casa  # noqa: E402
import sistema  # noqa: E402

HOME = os.path.join(RAIZ, 'estudio')

# comando -> o programa e os primeiros argumentos dele
PROGRAMAS = {
    'instalar': ('instalar.py',),
    'exemplo': ('exemplo.py',),
    'liberar': ('liberacao.py', 'liberar'),
    'critico': ('critico.py',),
    'ganchos': ('liberacao.py', 'ganchos'),
    'config': ('config.py',),
    'exportar': ('exportar.py',),
    'licoes': ('licoes.py',),
    'boards': ('boards.py',),
    'instagram': ('instagram.py',),
    'ci': ('ci_jogos.py',),
    'suite': ('suite.py',),
    'limpeza': ('limpeza.py',),
    # as travas são da máquina: de um worktree, as da pasta principal; `suite` e `captura` têm fila
    'trava': ('suite.py', '--trava'),
}
# Os ganchos do Claude Code leem o evento da entrada padrão. A mesma tabela está no `hook` do bin/estudio.
GANCHOS = {
    'registrar': 'empresa-registrar.py',
    'tarefa': 'tarefa-gate.py',
    'falhas': 'falha-vira-tarefa.py',
    'queda': 'worker-caiu.py',
    'licoes': 'licoes-gate.py',
    'resposta': 'empresa-resposta.py',
    'retomada': 'retomada-inicio.py',
    'delegacao': 'delegacao-gate.py',
    'escrita': 'escrita-gate.py',
    'publicar': 'publicar-gate.py',
}


def dizer(texto: str):
    print(texto, flush=True)


def avisar(texto: str):
    print(texto, file=sys.stderr, flush=True)


def ambiente():
    """O que os programas do estúdio leem do ambiente; o que quem chamou já disse, fica."""
    os.environ['EMPRESA_HOME'] = HOME
    os.environ['EMPRESA_PORTA'] = os.environ.get('EMPRESA_PORTA') or '8765'
    os.environ['EMPRESA_SEM_GH'] = os.environ.get('EMPRESA_SEM_GH') or '1'      # o estúdio não acompanha PRs
    os.environ['EMPRESA_INICIAR'] = 'bin/estudio painel start'
    # a base de conhecimento do estúdio é a base de conhecimento (o painel só conta e lista as entradas). O caminho que não começa na
    # raiz é a partir da pasta do estúdio
    os.environ['KB_ENTRADAS'] = os.environ.get('KB_ENTRADAS') or os.path.join(
        RAIZ, os.path.expanduser('estudio/base'))


def trocar_por(programa: str, *args: str) -> int:
    """Este processo passa a ser o programa. No Windows ele roda como filho e a saída dele é a nossa."""
    sys.stdout.flush()
    sys.stderr.flush()
    if not sistema.WINDOWS:
        os.execv(programa, [programa, *args])
    filho = subprocess.Popen([programa, *args])
    while True:
        try:
            return filho.wait()
        except KeyboardInterrupt:          # o Ctrl-C do console já chegou ao filho: é ele quem sai
            continue


def python(arquivo: str, *args: str) -> int:
    return trocar_por(sys.executable, os.path.join(AQUI, arquivo), *args)


# ---------------------------------------------------------------- o painel
def arquivo_do_pid() -> str:
    return os.path.join(casa.dados_proprios(HOME, {}), 'painel.pid')


def url() -> str:
    return f'http://127.0.0.1:{os.environ["EMPRESA_PORTA"]}'


def url_do_ar(pid: int) -> str:
    """O endereço em que este painel subiu, que pode não ser o da EMPRESA_PORTA de agora."""
    m = re.search(r'--porta (\d+)', sistema.comando_de(pid))
    return f'http://127.0.0.1:{m.group(1)}' if m else url()


def responde() -> bool:
    """Alguém atende nesta porta? Qualquer resposta serve: quem é, o pid diz."""
    import http.client
    try:
        con = http.client.HTTPConnection('127.0.0.1', int(os.environ['EMPRESA_PORTA']), timeout=2)
        try:
            con.request('GET', '/api/estado')
            con.getresponse().read()
            return True
        finally:
            con.close()
    except (OSError, ValueError, http.client.HTTPException):
        return False


def pid_do_painel() -> int | None:
    """O pid do arquivo só vale se ainda for o servidor deste estúdio (nunca mate um processo pelo número sem conferir)."""
    try:
        with open(arquivo_do_pid(), encoding='utf-8') as fh:
            pid = fh.read().strip()
    except (OSError, ValueError):
        return None
    if not (pid.isascii() and pid.isdigit()):
        return None
    dele = f'{os.path.join(AQUI, "empresa.py")} servir'
    return int(pid) if dele in sistema.comando_de(int(pid)).replace('"', '') else None


def esquecer_pid():
    try:
        os.remove(arquivo_do_pid())
    except FileNotFoundError:
        pass


def esperar_painel(srv: subprocess.Popen, limite: int) -> str:
    """A porta do painel só abre depois de ele refazer os eventos de ontem e de hoje: com dois dias cheios, perto de 9 s de
    CPU, e de 24 a 48 s no relógio com a máquina carregada. Por isso a espera olha também o processo.
    Devolve 'no ar', 'caiu' ou 'subindo' (passou do limite, com ele vivo)."""
    avisar(f'subindo o painel (pid {srv.pid}): antes de abrir, ele relê os eventos de ontem e de hoje, e isso pode levar quase 1 min')
    desde, aviso = time.monotonic(), 10
    while not responde():
        if srv.poll() is not None:
            return 'caiu'
        passou = int(time.monotonic() - desde)
        if passou >= limite:
            return 'subindo'
        if passou >= aviso:
            avisar(f'o painel ainda está subindo, há {passou} s: relê os eventos de ontem e de hoje; espero até {limite} s')
            aviso = passou + 10
        time.sleep(0.25)
    return 'no ar'


def registrar_reinicio(srv: subprocess.Popen, commit: str, dono: str, hora: int):
    """O último reinício fica registrado: a hora em que o processo foi lançado, o pid, o commit e quem. Sai também
    quando o painel passa do limite da espera, mas não quando ele cai na partida. Falhar aqui não derruba o `start`."""
    if srv.poll() is not None:
        return
    r = subprocess.run([sys.executable, os.path.join(AQUI, 'empresa.py'), 'reinicio', '--pid', str(srv.pid), '--commit', commit,
                        '--dono', dono, '--hora', str(hora)], stdin=subprocess.DEVNULL)
    if r.returncode:
        avisar('aviso: o painel subiu, mas o reinício não ficou registrado')


def commit_atual() -> str:
    try:
        return subprocess.run(['git', '-C', RAIZ, 'rev-parse', '--short', 'HEAD'], capture_output=True, encoding='utf-8',
                              errors='replace').stdout.strip()
    except OSError:
        return ''


def subir_painel(dono: str) -> int:
    pid = pid_do_painel()
    if pid:
        dizer(f'painel já no ar (pid {pid}): {url_do_ar(pid)}')
        return 0
    porta = os.environ['EMPRESA_PORTA']
    if responde():
        avisar(f'a porta {porta} já responde e não é o painel deste estúdio: escolha outra com EMPRESA_PORTA=<porta>.')
        return 1
    dados = casa.dados_proprios(HOME, {})
    log = os.path.join(dados, 'painel.log')
    os.makedirs(dados, exist_ok=True)
    os.chmod(dados, 0o700)
    commit = commit_atual()                                   # o código que este processo vai ler
    tamanho = os.path.getsize(log) if os.path.isfile(log) else 0
    hora = int(time.time())
    with open(log, 'ab') as fh:                               # o painel segue vivo depois que o terminal fecha
        srv = subprocess.Popen([sys.executable, os.path.join(AQUI, 'empresa.py'), 'servir', '--porta', porta],
                               stdin=subprocess.DEVNULL, stdout=fh, stderr=fh, **sistema.solto())
    with open(arquivo_do_pid(), 'w', encoding='utf-8') as fh:
        fh.write(f'{srv.pid}\n')
    limite = int(os.environ.get('ESTUDIO_ESPERA_PAINEL') or 120)        # s; os testes mudam pelo ambiente
    como = esperar_painel(srv, limite)
    if como == 'caiu':
        esquecer_pid()
        avisar(f'o painel caiu antes de responder. O fim do que ele escreveu em {log}:')
        with open(log, 'rb') as fh:
            fh.seek(tamanho)
            linhas = fh.read().decode('utf-8', 'replace').splitlines()[-15:]
        if linhas:
            avisar('\n'.join(linhas))
        return 1
    registrar_reinicio(srv, commit, dono, hora)
    srv.returncode = 0                                        # ele continua: o Popen não avisa que deixou um filho vivo
    if como == 'subindo':
        avisar(f'o painel continua subindo (pid {srv.pid}) depois de {limite} s. Quando acabar, abre em {url()}')
        avisar(f'o log: {log}')
        return 1
    dizer(f'painel no ar (pid {srv.pid}): {url()}')
    return 0


def painel(args: list[str]) -> int:
    # o painel que sobe num worktree é de teste: ele, o registro do reinício e o `status` ficam com os dados da própria pasta
    os.environ.update(EMPRESA_DADOS=casa.dados_proprios(HOME))
    acao = args[0] if args and args[0] else 'status'
    if acao == 'start':
        if len(args) > 1 and (args[1] != '--dono' or len(args) < 3 or not args[2]):
            avisar('uso: bin/estudio painel start [--dono <CHAVE>]')
            return 2
        return subir_painel(args[2] if len(args) > 1 else '')
    if acao == 'stop':
        pid = pid_do_painel()
        if pid:
            sistema.encerrar(pid)
        esquecer_pid()
        dizer(f'painel parado (pid {pid})' if pid else 'o painel deste estúdio não está no ar')
        return 0
    if acao == 'status':
        pid = pid_do_painel()
        if not pid:
            dizer('painel fora do ar; suba com: bin/estudio painel start')
            return 1
        dizer(f'painel no ar (pid {pid}): {url_do_ar(pid)}')
        subprocess.run([sys.executable, os.path.join(AQUI, 'empresa.py'), 'reinicio'], stdin=subprocess.DEVNULL)
        return 0
    avisar('uso: bin/estudio painel start [--dono <CHAVE>]|stop|status')
    return 2


# ---------------------------------------------------------------- as skills
def mesma_pasta(a: str, b: str) -> bool:
    return os.path.normcase(a) == os.path.normcase(b)


def skills(args: list[str]) -> int:
    """As skills em uso são atalhos para skills/ desta pasta: mudou aqui, mudou na sessão. Nunca troca o que já existe e não é
    deste estúdio."""
    destino = os.path.join(os.path.expanduser('~'), '.claude', 'skills')
    principal = casa.pasta_principal(RAIZ)                    # o atalho fica: o de um worktree quebraria quando ele some
    nomes = ['estudio', 'tarefa']
    # a casa com a base de conhecimento dentro dela (a que o instalador cria) usa também o molde de pedidos e a base do pacote
    if os.path.isdir(os.path.join(principal, 'estudio', 'base')):
        nomes += ['game-request', 'base-de-conhecimento']
    acao, falhou = args[0] if args and args[0] else 'status', 0
    if acao not in ('instalar', 'status'):
        avisar('uso: bin/estudio skills instalar|status')
        return 2
    for nome in nomes:
        lugar, alvo = os.path.join(destino, nome), os.path.join(principal, 'skills', nome)
        atual = sistema.alvo_do_atalho(lugar)
        ligada = atual is not None and mesma_pasta(atual, alvo)
        if acao == 'status':
            dizer(f'{nome}: ligada' if ligada else f'{nome}: não ligada (bin/estudio skills instalar)')
            falhou = falhou or int(not ligada)
        elif ligada:
            dizer(f'{nome}: já ligada')
        elif atual is not None:
            avisar(f'{nome}: {lugar} já aponta para {atual}; não troquei.')
            falhou = 1
        elif os.path.lexists(lugar):
            avisar(f'{nome}: {lugar} já existe e não é um atalho deste estúdio; não troquei.')
            falhou = 1
        else:
            os.makedirs(destino, exist_ok=True)
            sistema.ligar(alvo, lugar)
            dizer(f'{nome}: ligada ({lugar} -> {alvo})')
    return falhou


# ---------------------------------------------------------------- o resto
def nova_recusada() -> int:
    """O `nova` do kit cria a tarefa interna INT, fora do Trello. No estúdio todo trabalho da casa, pequeno ou macro, é card do
    board do estúdio, e ele nunca é associado a jogo (regras do dono, 2026-12-21). Recusa sem gravar nada."""
    def valor(campo: str, senao: str) -> str:
        r = subprocess.run([sys.executable, os.path.join(AQUI, 'config.py'), campo], stdin=subprocess.DEVNULL, capture_output=True,
                           encoding='utf-8', errors='replace')
        return senao if r.returncode else r.stdout.rstrip('\n')
    sigla = valor('estudio.sigla', '<SIGLA>')
    board = valor(f'board.{sigla}.url', '')
    avisar(f'''bin/estudio nova: o estúdio não cria mais tarefa interna INT: tarefa interna é card {sigla}.
Todo trabalho do próprio estúdio, pequeno ou macro, é card {sigla}-nn no board do estúdio{f" ({board})" if board else ""}:
crie o card em "Em produção", com a etiqueta do setor e a de tipo, conte ao painel com
bin/estudio card {sigla}-nn --titulo "<título>" --status "Em produção" e trabalhe-o pela skill tarefa.
Card {sigla} nunca é associado a jogo. Nada foi gravado.''')
    return 2


def gancho(args: list[str]) -> int:
    arquivo = GANCHOS.get(args[0]) if args else None
    if arquivo is None:
        avisar(f'uso: bin/estudio hook {"|".join(GANCHOS)} [JOGO]')
        return 2
    return python(os.path.join('hooks', arquivo), *(args[1:] if args[0] == 'publicar' else []))


def captura(args: list[str]) -> int:
    node = shutil.which('node')
    if not node:
        avisar('bin/estudio captura: preciso do Node 22 ou mais novo, e não achei o `node`.')
        return 127
    return trocar_por(node, os.path.join(HOME, 'ferramentas', 'captura', 'captura.mjs'), *args)


PROPRIOS = {'painel': painel, 'skills': skills, 'captura': captura, 'hook': gancho, 'nova': lambda _: nova_recusada()}


def main(argv: list[str]) -> int:
    ambiente()
    cmd, resto = (argv[0] if argv else ''), argv[1:]
    if cmd in PROGRAMAS:
        arquivo, *fixos = PROGRAMAS[cmd]
        return python(arquivo, *fixos, *resto)
    if cmd == '':
        return python('empresa.py', 'jogos')
    return PROPRIOS[cmd](resto) if cmd in PROPRIOS else python('empresa.py', *argv)


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except OSError as exc:
        avisar(f'bin/estudio: {exc}')
        sys.exit(1)

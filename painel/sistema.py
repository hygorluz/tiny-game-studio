"""O que muda de um sistema para o outro, num lugar só: trava de arquivo, processo, atalho de pasta, abrir um arquivo.

No macOS e no Linux cada função é a chamada de sempre: o mesmo `flock` no mesmo arquivo, o mesmo `ps`, o mesmo sinal, o mesmo
atalho. Só o Windows ganha outro caminho. Os ganchos importam este módulo a cada ação: no topo, só o que eles já usam.
Só a biblioteca padrão.
"""

import os
import signal
import sys
import time

WINDOWS = os.name == 'nt'
if WINDOWS:
    import msvcrt
else:
    import fcntl

# Os sinais que pedem para sair. O Windows não tem o SIGHUP; lá, fechar o console chega como SIGBREAK.
SINAIS_DE_SAIDA = tuple(getattr(signal, n) for n in ('SIGTERM', 'SIGHUP', 'SIGBREAK') if hasattr(signal, n))
BYTE_DA_TRAVA = 0x7FFFFFFF      # a trava do Windows prende um trecho para todos: um byte longe do conteúdo não segura quem lê
ENTRE_TENTATIVAS = 0.05         # s


# ---------------------------------------------------------------- trava de arquivo
def _no_byte(fd: int, modo: int):
    """`msvcrt.locking` age onde o arquivo está posicionado: vai ao byte da trava e volta."""
    onde = os.lseek(fd, 0, os.SEEK_CUR)
    os.lseek(fd, BYTE_DA_TRAVA, os.SEEK_SET)
    try:
        msvcrt.locking(fd, modo, 1)
    finally:
        os.lseek(fd, onde, os.SEEK_SET)


def trancar(arquivo, esperar: bool = True):
    """A trava exclusiva do arquivo (o objeto ou o descritor), até `destrancar`, fechar ou o processo sair. Ocupada, espera;
    com `esperar=False`, OSError na hora."""
    if not WINDOWS:
        fcntl.flock(arquivo, fcntl.LOCK_EX if esperar else fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    fd = arquivo if isinstance(arquivo, int) else arquivo.fileno()
    while True:
        try:
            return _no_byte(fd, msvcrt.LK_NBLCK)
        except OSError:
            if not esperar:
                raise
            time.sleep(ENTRE_TENTATIVAS)


def destrancar(arquivo):
    if not WINDOWS:
        fcntl.flock(arquivo, fcntl.LOCK_UN)
        return
    _no_byte(arquivo if isinstance(arquivo, int) else arquivo.fileno(), msvcrt.LK_UNLCK)


def trocar(novo: str, destino: str):
    """`os.replace`. O Windows o recusa enquanto alguém lê o destino: tenta de novo por até 2 s."""
    fim = time.monotonic() + 2
    while True:
        try:
            return os.replace(novo, destino)
        except PermissionError:
            if not WINDOWS or time.monotonic() > fim:
                raise
            time.sleep(ENTRE_TENTATIVAS)


def so_do_dono(st: os.stat_result) -> bool:
    """O arquivo é de quem roda e ninguém mais o lê nem escreve. No Windows quem decide é a pasta do usuário: o `st_mode`
    de lá não diz nada sobre os outros."""
    return WINDOWS or (st.st_uid == os.getuid() and not st.st_mode & 0o077)


# ---------------------------------------------------------------- processos
def usuario() -> str:
    """O número de quem roda este processo; '' no Windows, que não usa número."""
    return '' if WINDOWS else str(os.getuid())


def vivo(pid: int) -> bool:
    """O processo existe? Sem tocar nele: no Windows, `os.kill(pid, 0)` manda um Ctrl-C."""
    if WINDOWS:
        return _vivo_no_windows(pid)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _vivo_no_windows(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5            # acesso negado: existe e é de outro usuário
    try:
        cod = wintypes.DWORD()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(cod))) and cod.value == 259      # STILL_ACTIVE
    finally:
        k.CloseHandle(h)


def encerrar(pid: int):
    """Pede ao processo que saia (SIGTERM). No Windows ele termina na hora, sem limpar nada."""
    os.kill(pid, signal.SIGTERM)


def _processos_do_windows(filtro: str = '') -> list[dict]:
    import json
    import subprocess
    cmd = f'[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-CimInstance Win32_Process {filtro} | ' \
          'Select-Object ProcessId,ParentProcessId,Name,CommandLine)'
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', cmd], capture_output=True,
                       encoding='utf-8', errors='replace', timeout=30, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise OSError(f'o powershell não listou os processos (saída {r.returncode})')
    return json.loads(r.stdout or '[]')


def comandos() -> list[str] | None:
    """A linha de comando de cada processo da máquina; None quando o sistema não responde."""
    import subprocess
    try:
        if WINDOWS:
            return [p.get('CommandLine') or '' for p in _processos_do_windows()]
        r = subprocess.run(['ps', '-axo', 'command'], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL, encoding='utf-8')
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None if r.returncode else r.stdout.splitlines()


def processos() -> dict[int, str] | None:
    """Cada processo da máquina: pid -> linha de comando inteira; None quando o sistema não responde."""
    import subprocess
    try:
        if WINDOWS:
            return {int(p['ProcessId']): p.get('CommandLine') or '' for p in _processos_do_windows()}
        r = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True, text=True, errors='replace', timeout=10,
                           stdin=subprocess.DEVNULL, encoding='utf-8')
    except (OSError, ValueError, LookupError, subprocess.SubprocessError):
        return None
    pares = (x.split(None, 1) for x in r.stdout.splitlines())
    return None if r.returncode else {int(x[0]): x[1].strip() for x in pares if len(x) == 2 and x[0].isdigit()}


def comando_de(pid: int) -> str:
    """A linha de comando deste processo; '' se ele não existe."""
    import subprocess
    try:
        if WINDOWS:
            return ' '.join(p.get('CommandLine') or '' for p in _processos_do_windows(f"-Filter 'ProcessId={int(pid)}'"))
        return subprocess.run(['ps', '-ww', '-p', str(pid), '-o', 'command='], capture_output=True, text=True, errors='replace',
                              timeout=10, stdin=subprocess.DEVNULL, encoding='utf-8').stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''


def pai_e_nome(pid: int) -> tuple[int, str] | None:
    """(o processo que abriu este, o programa deste); None se não achar."""
    import subprocess
    try:
        if WINDOWS:
            p = _processos_do_windows(f"-Filter 'ProcessId={int(pid)}'")[0]
            return int(p['ParentProcessId']), str(p['Name'])
        r = subprocess.run(['/bin/ps', '-o', 'ppid=,comm=', '-p', str(pid)], capture_output=True, text=True, timeout=10, encoding='utf-8')
        pai, comando = r.stdout.strip().split(None, 1)
        return int(pai), comando
    except (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError):
        return None


def linhagem(pid: int) -> list[tuple[int, str]]:
    """Este processo e os que o abriram, do mais novo ao mais velho: [(pid, linha de comando)]. No Windows, numa leitura só: cada
    uma abre um PowerShell."""
    import subprocess
    todos = {}
    if WINDOWS:
        try:
            todos = {int(p['ProcessId']): (int(p['ParentProcessId']), p.get('CommandLine') or '') for p in _processos_do_windows()}
        except (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError):
            return []
    out = {}
    while pid > 1 and pid not in out and len(out) < 20:
        pai, comando = todos.get(pid, (0, '')) if WINDOWS else ((pai_e_nome(pid) or (0,))[0], comando_de(pid))
        if not pai and not comando:
            break
        out[pid] = comando
        pid = pai
    return list(out.items())


def solto() -> dict:
    """Os argumentos do `Popen` para um processo que não recebe o Ctrl-C deste terminal e segue vivo quando ele fecha."""
    import subprocess
    if WINDOWS:
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {'start_new_session': True}


def carga() -> float | None:
    """A carga da máquina no último minuto; None onde o sistema não a diz."""
    try:
        return os.getloadavg()[0]
    except (AttributeError, OSError):
        return None


# ---------------------------------------------------------------- atalhos
def ligar(alvo: str, atalho: str):
    """`atalho` passa a dar em `alvo`. No Windows o atalho simbólico pede permissão de administrador: a pasta vira uma junção,
    que não pede, e o arquivo é copiado."""
    if not WINDOWS:
        os.symlink(alvo, atalho)
    elif os.path.isdir(alvo):
        import _winapi
        _winapi.CreateJunction(os.path.abspath(alvo), os.path.abspath(atalho))
    else:
        import shutil
        shutil.copy2(alvo, atalho)


def alvo_do_atalho(caminho: str) -> str | None:
    """Para onde o atalho aponta, como ele diz; None se não é um atalho."""
    try:
        alvo = os.readlink(caminho)
    except (OSError, ValueError):
        return None
    return alvo.removeprefix('\\\\?\\') if WINDOWS else alvo


# ---------------------------------------------------------------- abrir para a pessoa ver
def abrir(*arquivos: str) -> bool:
    """Abre os arquivos no programa de cada um. False se não conseguiu."""
    import shutil
    import subprocess
    if WINDOWS:
        try:
            for a in arquivos:
                os.startfile(a)
            return True
        except OSError:
            return False
    if sys.platform != 'darwin':                       # o xdg-open leva um arquivo por vez
        return bool(shutil.which('xdg-open')) and all(
            not subprocess.run(['xdg-open', a], capture_output=True, timeout=30, check=False).returncode for a in arquivos)
    return bool(shutil.which('open')) and not subprocess.run(['open', *arquivos], capture_output=True, timeout=30, check=False).returncode

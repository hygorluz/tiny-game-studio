"""O relógio dos testes: meio-dia, a qualquer hora do dia.

O painel conta o que é de hoje, e os testes montam eventos de "agora menos 10 minutos" ou "menos 1 hora". Rodados logo
depois da meia-noite, esses eventos caíam em ontem, e 21 testes de 5 arquivos falhavam sem defeito nenhum no painel.

Quem importa este módulo passa o processo de teste para o fuso em que agora é meio-dia. Troca-se o fuso, não o relógio:
- o teste, o motor, os subprocessos (o TZ vai no ambiente) e o node contam o mesmo "hoje", sem conta de hora em cada teste;
- time.time() segue sendo a hora de verdade, então prazos, travas e a hora dos arquivos no disco não mudam;
- "agora" dista pelo menos 11 horas da meia-noite, para trás e para a frente.

Todo arquivo de teste que lê a hora ou importa o painel começa com `import relogio`; o test_relogio.py recusa o que não
importa. O teste que é sobre a própria virada do dia põe a hora que quer com `with relogio.marcando('00:05'):`. O que lê um arquivo da casa com a hora de um fato de hoje
usa `with relogio.da_maquina():`, senão ao meio-dia a hora dele pode ainda não ter chegado."""
import os
import time
from contextlib import contextmanager


def fuso_do_meio_dia(agora: float | None = None) -> str:
    """O fuso de hora inteira em que `agora` cai entre 12:00 e 12:59. Num nome Etc/GMT o sinal é o contrário do usual:
    Etc/GMT-3 está três horas à frente de Londres."""
    return f'Etc/GMT{time.gmtime(agora).tm_hour - 12:+d}'


def fuso_em(hora: str, agora: float | None = None) -> str:
    """O fuso em que `agora` marca `hora` ("00:05"). É um TZ de POSIX, com minuto e segundo: serve ao Python e aos
    subprocessos dele, e o node não o entende."""
    h, m = map(int, hora.split(':'))
    u = time.gmtime(agora)
    falta = (h * 3600 + m * 60 - u.tm_hour * 3600 - u.tm_min * 60 - u.tm_sec + 43200) % 86400 - 43200
    d = abs(falta)
    return f"<TESTE>{'-' if falta > 0 else ''}{d // 3600}:{d % 3600 // 60:02}:{d % 60:02}"


DE_ANTES = os.environ.get('TZ')          # o fuso com que o processo começou


def _usar(fuso: str | None):
    if not hasattr(time, 'tzset'):          # o Windows não troca o fuso de um processo: lá os testes contam com a hora da máquina
        return
    if fuso is None:
        os.environ.pop('TZ', None)
    else:
        os.environ['TZ'] = fuso
    time.tzset()


@contextmanager
def marcando(hora: str):
    """Dentro do bloco, a hora local é `hora`; na saída, volta a que estava."""
    antes = os.environ['TZ']
    _usar(fuso_em(hora))
    try:
        yield
    finally:
        _usar(antes)


@contextmanager
def da_maquina():
    """Dentro do bloco, a hora local é a de verdade; na saída, volta a que estava."""
    antes = os.environ.get('TZ')
    _usar(DE_ANTES)
    try:
        yield
    finally:
        _usar(antes)


_usar(fuso_do_meio_dia())

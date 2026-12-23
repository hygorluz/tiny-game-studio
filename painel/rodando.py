"""O que roda sozinho na máquina para um card, mesmo sem subagente vivo.

O teste do jogo roda num programa de segundo plano, que segue depois que o funcionário que o abriu encerra o turno. O painel só
contava subagente vivo, e o jogo aparecia apagado com o teste aberto. A fonte aqui são as travas de uso da máquina (`captura`,
`suite` e qualquer outra que não seja de card nem de main) e a fila delas, conferidas nos processos da máquina:

- **rodando**: a trava está com o card e o programa que a pegou segue vivo. A trava guarda o pid dele e uma marca da linha de
  comando (o pid que o sistema deu a outro programa não vale). Sem pid, ou com ele morto (a trava pega num comando e o teste
  aberto no seguinte), vale um programa vivo que diga a chave do card na linha de comando, como a pasta de trabalho dele;
- **na fila**: o processo que espera a vez está vivo.

Trava com prazo longo e sem programa vivo não acende nada. Este módulo só lê: não pega, não solta e não encerra nada.
"""
import glob
import hashlib
import json
import os
import re
import time

import sistema

RX_CARD = re.compile(r'[A-Z][A-Z0-9]*-\d+')
FORA = ('card-', 'main-')      # dizem de quem é o card ou a vez na main, e não que a máquina está em uso
RX_DA_CASA = re.compile(r'bin[/\\]estudio\b|[/\\]painel[/\\]')      # comando do estúdio que cita o card não é o teste dele

# No Windows não há `exec`: entre o script e quem pega a trava ficam o comando.py e o cmd.exe do estudio.cmd, que morrem com o
# comando. Só o que é inteiro da casa: o cmd.exe que também roda o teste (`estudio.cmd trava ... && teste`) é o script.
RX_DE_PASSAGEM = re.compile(r'''("[^"]*"|\S+)\s+(-[3uIEsB]\S*\s+)*("[^"]*|\S*)[/\\]painel[/\\](comando|suite|empresa)\.py\b.*
                            |("[^"]*cmd(\.exe)?"|\S*cmd(\.exe)?)\s[^&|]*[/\\]estudio\.cmd\b[^&|]*''', re.I | re.S | re.X)


def marca(comando: str) -> str:
    """A linha de comando não se grava: pode trazer um segredo."""
    return hashlib.sha256(comando.strip().encode('utf-8', 'replace')).hexdigest()[:16]


def programa(pid: int) -> dict | None:
    """Quem fica com a trava: {'pid', 'marca'}. O `$(...)` de um script é uma cópia dele que morre logo: sobe até o script."""
    comando = sistema.comando_de(pid) if pid > 1 else ''
    if not comando:
        return None
    for _ in range(3):
        pai = (sistema.pai_e_nome(pid) or (0,))[0]
        if pai <= 1 or sistema.comando_de(pai) != comando:
            break
        pid = pai
    return {'pid': pid, 'marca': marca(comando)}


def quem_chamou() -> dict | None:
    """O programa que chamou este comando e segue com a trava."""
    if not sistema.WINDOWS:
        return programa(os.getppid())
    for pid, comando in sistema.linhagem(os.getppid()):
        if comando and not RX_DE_PASSAGEM.fullmatch(comando.strip()):
            return {'pid': pid, 'marca': marca(comando)}
    return None


def quem_fica(antes: dict | None, novo: dict | None) -> dict | None:
    """O dono que renova a trava por outro comando não tira dela o programa que segue rodando."""
    return antes if antes and marca(sistema.comando_de(antes['pid'])) == antes['marca'] else novo or antes


def vivo(p, processos: dict[int, str]) -> bool:
    return isinstance(p, dict) and p.get('pid') in processos and marca(processos[p['pid']]) == p.get('marca')


def cita(card: str, processos: dict[int, str]) -> bool:
    """Um programa vivo, que não é da casa, diz a chave na linha de comando, com ou sem o hífen, em maiúsculas ou não."""
    sigla, numero = card.split('-')
    rx = re.compile(rf'(?<![a-z0-9]){sigla}[-_]?{numero}(?!\d)', re.I)
    return any(rx.search(c) and not RX_DA_CASA.search(c) for c in processos.values())


def _json(arquivo: str, vazio):
    try:
        with open(arquivo, encoding='utf-8') as f:
            lido = json.load(f)
    except (OSError, ValueError):
        return vazio
    return lido if isinstance(lido, type(vazio)) else vazio


def ler(dados: str, agora: float | None = None, listar=sistema.processos) -> list[dict] | None:
    """[{recurso, card, estado: 'rodando' ou 'fila', desde}]: primeiro o que roda, depois a fila, na ordem dela. Só lista os
    processos quando há trava ou fila para conferir; None quando o sistema não respondeu (vale o que se sabia)."""
    agora = time.time() if agora is None else agora
    travas = {r: t for r, t in _json(os.path.join(dados, 'travas.json'), {}).items()
              if isinstance(t, dict) and t.get('ate', 0) > agora and not r.startswith(FORA) and RX_CARD.fullmatch(str(t.get('dono')))}
    filas = {os.path.basename(a)[5:-5]: [x for x in _json(a, []) if isinstance(x, dict) and RX_CARD.fullmatch(str(x.get('dono')))]
             for a in sorted(glob.glob(os.path.join(glob.escape(dados), 'fila-*.json')))}
    if not travas and not any(filas.values()):
        return []
    processos = listar()
    if processos is None:
        return None
    out = [{'recurso': r, 'card': t['dono'], 'estado': 'rodando', 'desde': t.get('desde')} for r, t in sorted(travas.items())
           if vivo(t.get('programa'), processos) or cita(t['dono'], processos)]
    for r, fila in filas.items():
        for x in sorted(fila, key=lambda x: (-x.get('prioridade', 0), x.get('pedido', 0))):
            # cada espera é o pid de um processo da casa; '' é a tentativa avulsa, que não deixa programa esperando
            if any(p.isdigit() and 'suite.py' in processos.get(int(p), '') for p in x.get('esperas') or {}):
                out.append({'recurso': r, 'card': x['dono'], 'estado': 'fila', 'desde': x.get('pedido')})
    return out

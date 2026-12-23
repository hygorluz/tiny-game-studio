"""A suíte da casa, uma por vez na máquina.

`bin/estudio suite --dono <CHAVE>` pega a trava `suite` (a mesma de `bin/estudio trava`, no mesmo arquivo), roda as
duas suítes do `AGENTS.md` na pasta em que o worker está (o worktree dele), e solta a trava no fim, também quando a
suíte falha, quando o processo recebe SIGTERM, SIGHUP ou Ctrl-C. Ocupada, tenta de novo a cada 2 s (a 15 s outras
sessões a pegam antes; a 2 s ela vem) e desiste depois de `--espera`, dizendo quem a tem.

Quem espera entra numa fila (`fila-suite.json`, ao lado das travas): quem pediu primeiro pega primeiro, e o card que o
o dono marcou (`--prioridade 1`) passa à frente. Sem a fila, quem soltava e pedia de novo, ou quem acordava primeiro,
furava a vez (2026-12-21: o EST-nn tentou de 17:56 em diante e perdeu para o EST-nn às 18:08 e às 18:24 e para o EST-nn
às 18:17). Quem está na fila e para de tentar por `FILA_VIVA` segundos (morreu) sai dela.

Worker que morreu não segura a suíte: a trava vence em `TTL` segundos e só fica viva porque o processo a renova a cada
`RENOVAR_A_CADA` segundos enquanto a suíte roda. Morto à força (SIGKILL), ela vence sozinha em até `TTL`.

Nada fica escondido: a saída do unittest passa inteira, as duas suítes rodam mesmo que a primeira falhe, o código de
saída é o da primeira que falhou, e a última linha diz o tempo de cada uma e a carga da máquina no começo e no fim.

A trava `captura` (jogo ou navegador aberto, medição, export) usa a mesma fila, em `fila-captura.json`:
`bin/estudio trava pegar captura --dono <CHAVE>` faz uma tentativa e diz quantos estão na frente; com `--espera <s>`
fica na fila até a vez chegar. A espera se renova sozinha a cada vez que a fila anda: só desiste depois de `<s>` segundos
com a fila parada. O lugar é do dono, e uma espera que desiste não o tira de outra do mesmo dono que siga viva.

A trava é uma só por máquina: chamado pelo bin/estudio de um worktree, o arquivo de travas continua sendo o da pasta
principal do estúdio (o worktree não tem `estudio/dados`). Só a biblioteca padrão.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empresa  # noqa: E402  (pegar_trava e soltar_trava: a regra da trava é uma só)
import casa  # noqa: E402
import config  # noqa: E402
import rodando  # noqa: E402
import sistema  # noqa: E402

RECURSO = 'suite'
FILAS = ('suite', 'captura')   # as travas com fila
TTL = 600              # s: a trava de um worker morto vence sozinha nesse tempo
RENOVAR_A_CADA = 60    # s: enquanto a suíte roda, o processo renova a trava
INTERVALO = 2          # s entre as tentativas de pegar a trava ocupada
ESPERA = 3600          # s com a fila parada: desiste e diz quem tem a trava
VENCE_LOGO = 60        # s: não desiste com a trava a menos que isso de vencer (o ttl e a espera costumam ser iguais)
AVISAR_A_CADA = 60     # s: enquanto espera, repete quem tem a trava
FILA_VIVA = 30         # s: quem está na fila e não tenta há mais que isso morreu e sai dela
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# o que o bin/estudio exporta para o CLI do painel: a suíte roda sem isso, como no `AGENTS.md` (com EMPRESA_HOME os
# testes do kit leem o organograma do estúdio e 9 falham: rodada de 2026-12-21 19:00 no f925f3f)
VARS_DO_BIN_ESTUDIO = ('EMPRESA_HOME', 'EMPRESA_PORTA', 'EMPRESA_SEM_GH', 'EMPRESA_INICIAR', 'KB_ENTRADAS')
SUITES = (('painel/tests', ['-I', '-m', 'unittest', 'discover', '-s', 'painel/tests']),
          ('skills/knowledge-base/scripts', ['-I', '-m', 'unittest', 'discover', '-s', 'skills/knowledge-base/scripts']))


def dono_e_sigla() -> tuple[str, str]:
    """O nome do dono e o prefixo dos cards da casa, para a ajuda. A configuração que não se lê não segura a trava: os padrões."""
    try:
        c = config.da_casa(os.environ.get('EMPRESA_HOME') or os.path.join(RAIZ, 'estudio'))
        return c['dono']['nome'], c['estudio']['sigla']
    except (OSError, ValueError):
        return config.CAMPOS['dono']['nome'][0], config.CAMPOS['estudio']['sigla'][0]


def arquivo_das_travas(raiz: str = RAIZ, env=None) -> str:
    """O travas.json da máquina: o de `casa.pasta_de_dados`, que num worktree é o da pasta principal; fora do estúdio, o
    do CLI do painel (empresa.TRAVAS)."""
    dados = casa.pasta_de_dados(os.path.join(raiz, 'estudio'), raiz, env)
    return empresa.TRAVAS if dados == os.path.join(raiz, casa.DADOS) else os.path.join(dados, 'travas.json')


@contextmanager
def travas_abertas(arquivo: str):
    """As travas vivas, com o arquivo trancado (o mesmo flock do `empresa.py trava`); grava o que ficou ao sair."""
    os.makedirs(os.path.dirname(arquivo), mode=0o700, exist_ok=True)
    with open(arquivo + '.lock', 'w', encoding='utf-8') as lk:
        sistema.trancar(lk)
        try:
            with open(arquivo, encoding='utf-8') as f:
                travas = json.load(f)
        except (OSError, ValueError):
            travas = {}
        agora = time.time()
        travas = {k: v for k, v in travas.items() if isinstance(v, dict) and v.get('ate', 0) > agora}
        yield travas, agora
        tmp = arquivo + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(travas, f, indent=1)
        sistema.trocar(tmp, arquivo)


def ambiente_da_suite(env=None) -> dict:
    """O ambiente de quem chamou, sem o que o bin/estudio exportou para o CLI do painel."""
    env = os.environ if env is None else env
    return {k: v for k, v in env.items() if k not in VARS_DO_BIN_ESTUDIO}


def _hora(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime('%H:%M:%S')


def _carga() -> float:
    c = sistema.carga()
    return -1.0 if c is None else round(c, 1)


def arquivo_da_fila(arquivo: str, recurso: str = RECURSO) -> str:
    return os.path.join(os.path.dirname(arquivo), f'fila-{recurso}.json')


def _fila_viva(arq_fila: str, agora: float) -> list[dict]:
    """Os lugares de quem segue tentando. Cada um é de um dono, e `esperas` diz quando cada processo dele tentou pela
    última vez ('' são as tentativas avulsas, sem `--espera`)."""
    try:
        with open(arq_fila, encoding='utf-8') as f:
            fila = json.load(f)
    except (OSError, ValueError):
        fila = []
    fila = [x for x in fila if isinstance(x, dict) and x.get('dono') and agora - x.get('visto', 0) <= FILA_VIVA]
    for x in fila:
        x['esperas'] = {k: v for k, v in (x.get('esperas') or {'': x['visto']}).items() if agora - v <= FILA_VIVA}
    return fila


def _gravar_fila(arq_fila: str, fila: list[dict]):
    tmp = arq_fila + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(fila, f, indent=1)
    sistema.trocar(tmp, arq_fila)


def ordem_da_fila(fila: list[dict]) -> list[dict]:
    """Quem pediu primeiro entra primeiro; o card que o dono marcou (prioridade maior) passa à frente."""
    return sorted(fila, key=lambda x: (-x.get('prioridade', 0), x.get('pedido', 0)))


def tentar(arquivo: str, dono: str, ttl: float, prioridade: int = 0, *,
           recurso: str = RECURSO, espera: str = '', programa: dict | None = None) -> tuple[bool, dict, list[dict]]:
    """Uma tentativa, com a fila: entra nela (ou diz que ainda está vivo) e só pega a trava livre quando é a vez dele.
    `espera` é o processo que tenta ('': tentativa avulsa); `programa`, quem fica com a trava. Devolve (conseguiu, a trava ou quem tem a vez, a fila em ordem)."""
    arq_fila = arquivo_da_fila(arquivo, recurso)
    with travas_abertas(arquivo) as (travas, agora):          # o flock das travas guarda a fila também
        fila = _fila_viva(arq_fila, agora)
        eu = next((x for x in fila if x['dono'] == dono), None)
        if eu is None:
            eu = {'dono': dono, 'pedido': agora, 'prioridade': prioridade, 'esperas': {}}
            fila.append(eu)
        eu['visto'], eu['prioridade'] = agora, max(prioridade, eu.get('prioridade', 0))
        eu['esperas'][espera] = agora
        ordem = ordem_da_fila(fila)
        t = travas.get(recurso)
        ok = False
        if (t and t['dono'] == dono) or (not t and ordem[0]['dono'] == dono):     # já é dele (renova) ou é a vez dele
            ok, t = empresa.pegar_trava(travas, recurso, dono, agora, ttl, programa)
            fila.remove(eu)
            ordem = ordem_da_fila(fila)
        elif not t:                                            # livre, mas a vez é de quem pediu antes
            vez = ordem[0]
            t = {'dono': vez['dono'], 'desde': vez['pedido'], 'ate': vez['visto'] + FILA_VIVA, 'vez': True}
        _gravar_fila(arq_fila, fila)
    return ok, t, ordem


def na_frente(fila: list[dict], dono: str) -> tuple[int, list[str]]:
    """O lugar de `dono` na fila em ordem (0: fora dela) e quem está na frente dele."""
    lugar = next((i for i, x in enumerate(fila, 1) if x['dono'] == dono), 0)
    return lugar, [x['dono'] for x in fila[:max(lugar - 1, 0)]]


def esta_espera() -> str:
    return str(os.getpid())


def sair_da_fila(arquivo: str, dono: str, recurso: str = RECURSO) -> bool:
    """Este processo desiste. O lugar de `dono` só sai da fila com o último que o segurava; True se outro ficou nele."""
    arq_fila = arquivo_da_fila(arquivo, recurso)
    with travas_abertas(arquivo) as (_, agora):
        fila = _fila_viva(arq_fila, agora)
        for x in fila:
            if x['dono'] == dono:
                x['esperas'].pop(esta_espera(), None)
        fila = [x for x in fila if x['dono'] != dono or x['esperas']]
        _gravar_fila(arq_fila, fila)
    return any(x['dono'] == dono for x in fila)


def pegar(arquivo: str, dono: str, ttl: float, intervalo: float, espera: float, saida, *,
          prioridade: int = 0, recurso: str = RECURSO, programa: dict | None = None) -> tuple[bool, dict, float]:
    """Tenta, pela fila, até conseguir ou até a fila passar `espera` segundos sem andar. Devolve (conseguiu, registro da
    trava, segundos esperados). Quem desiste continua na fila até sair dela (`sair_da_fila`) ou parar de tentar por
    FILA_VIVA segundos."""
    inicio = time.monotonic()
    avisado, quem_avisado = -AVISAR_A_CADA, None
    andou, lugar_antes = 0.0, 0                                 # quando a fila andou pela última vez, e o lugar até então
    while True:
        ok, t, ordem = tentar(arquivo, dono, ttl, prioridade, recurso=recurso, espera=esta_espera(), programa=programa)
        esperou = time.monotonic() - inicio
        if ok:
            return True, t, esperou
        lugar, antes = na_frente(ordem, dono)
        if lugar < lugar_antes:
            andou = esperou                                     # alguém da frente saiu: a espera recomeça
        lugar_antes = lugar
        if t['dono'] != quem_avisado or esperou - avisado >= AVISAR_A_CADA:
            frente = ', '.join(antes) or 'ninguém'
            estado = (f"livre, a vez é de {t['dono']} (pediu às {_hora(t['desde'])})" if t.get('vez') else
                      f"OCUPADA com {t['dono']} desde {_hora(t['desde'])} (vence {_hora(t['ate'])})")
            print(f"{recurso}: {estado}; na fila: {lugar}º de {len(ordem)} (antes: {frente}); "
                  f"nova tentativa a cada {intervalo:g} s, desisto se ela passar {espera:g} s sem andar"
                  + ('; outra espera sua segura o mesmo lugar, e uma basta' if len(ordem[lugar - 1]['esperas']) > 1 else ''),
                  file=saida, flush=True)
            avisado, quem_avisado = esperou, t['dono']
        vence_logo = not t.get('vez') and t['ate'] - time.time() < min(VENCE_LOGO, espera)
        if esperou - andou + intervalo > espera and not vence_logo:
            return False, t, esperou
        time.sleep(intervalo)


def soltar(arquivo: str, dono: str) -> bool:
    with travas_abertas(arquivo) as (travas, _):
        return empresa.soltar_trava(travas, RECURSO, dono)


def rodar(dono: str, comandos: list[tuple[str, list[str]]], pasta: str, *, arquivo: str | None = None,
          ttl: float = TTL, intervalo: float = INTERVALO, espera: float = ESPERA, renovar: float = RENOVAR_A_CADA,
          saida=None, prioridade: int = 0) -> int:
    """Pega a trava, roda cada comando em `pasta` (todos, mesmo depois de uma falha), solta a trava e devolve o
    código da primeira falha (0 se todas passaram; 4 se a trava não veio dentro de `espera`)."""
    saida = saida or sys.stdout
    arquivo = arquivo or arquivo_das_travas()
    try:
        ok, t, esperou = pegar(arquivo, dono, ttl, intervalo, espera, saida, prioridade=prioridade,
                               programa=rodando.programa(os.getpid()))
    finally:
        sair_da_fila(arquivo, dono)                    # desistiu, foi parado ou pegou: não fica na fila
    if not ok:
        print(f"suite: DESISTI depois de {esperou:.0f} s, os últimos {espera:g} s sem a fila andar: a trava {RECURSO} está com {t['dono']} desde "
              f"{_hora(t['desde'])}. Nada rodou. Veja `bin/estudio trava ver`.", file=saida, flush=True)
        return 4
    carga0, parar, perdida = _carga(), threading.Event(), []

    def renovar_trava():
        while not parar.wait(renovar):
            with travas_abertas(arquivo) as (travas, agora):
                ok2, t2 = empresa.pegar_trava(travas, RECURSO, dono, agora, ttl)
            if not ok2 and not perdida:
                perdida.append(t2['dono'])
                print(f"suite: AVISO: a trava {RECURSO} passou para {t2['dono']}; esta rodada segue sem ela",
                      file=saida, flush=True)

    vigia = threading.Thread(target=renovar_trava, name='renova-trava-suite', daemon=True)
    print(f"suite: trava {RECURSO} com {dono} (esperou {esperou:.0f} s; ttl {ttl:g} s, renovada a cada {renovar:g} s)"
          f" · carga {carga0} · pasta {pasta}", file=saida, flush=True)
    vigia.start()
    codigo, tempos, proc = 0, [], None
    try:
        for nome, cmd in comandos:
            t0 = time.monotonic()
            proc = subprocess.Popen(cmd, cwd=pasta, env=ambiente_da_suite())
            rc = proc.wait()
            proc = None
            tempos.append(f'{nome} saída {rc} em {time.monotonic() - t0:.1f} s')
            if rc and not codigo:
                codigo = rc
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        parar.set()
        vigia.join(5)
        solta = soltar(arquivo, dono)
        print(f"suite: {' · '.join(tempos) or 'interrompida antes de terminar'} · carga {carga0} → {_carga()} · "
              f"trava {'solta' if solta else 'já não era minha'}", file=saida, flush=True)
    return codigo


def trava(argv: list[str]) -> int:
    """`bin/estudio trava pegar|soltar|ver [recurso] --dono X [--ttl s] [--espera s]`: com a saída do CLI do painel
    (0 e "ok: ...", ou 4 e "OCUPADO: ..."), sempre sobre as travas da máquina. O `ver` e as travas sem fila
    são os do próprio CLI. Nas FILAS, sem `--espera`, uma tentativa: quem tenta de novo em até FILA_VIVA segundos guarda
    o lugar. Com `--espera`, fica na fila até a vez chegar, num processo só, que se renova enquanto a fila anda."""
    marca, sigla = dono_e_sigla()
    p = argparse.ArgumentParser(prog='bin/estudio trava', description=(
        f"Uma por vez na máquina, em qualquer worktree. As com fila ({', '.join(FILAS)}): quem pediu primeiro pega "
        'primeiro. As outras (card-<CHAVE>, main-<PREFIXO>...) não têm.'))
    p.add_argument('acao', choices=['pegar', 'soltar', 'ver'])
    p.add_argument('recurso', nargs='?', default='')
    p.add_argument('--dono', default='', help=f'a chave do card (ex. {sigla}-nn)')
    p.add_argument('--ttl', type=float, default=1800, help='segundos até vencer sozinha (padrão 30 min)')
    p.add_argument('--espera', type=float, default=0,
                   help=f'fica na fila até a vez chegar (nova tentativa a cada {INTERVALO} s); a espera se renova sozinha '
                        'quando a fila anda e só desiste depois de tantos segundos com ela parada: uma por dono basta')
    p.add_argument('--prioridade', type=int, default=0, help=f'1: o card que o {marca} marcou passa à frente')
    a = p.parse_args(argv)
    arquivo = arquivo_das_travas()
    if a.acao == 'ver' or a.recurso not in FILAS:
        if a.espera or a.prioridade:
            p.error(f"--espera e --prioridade só valem para pegar {' ou '.join(FILAS)}")
        empresa.DADOS, empresa.TRAVAS = os.path.dirname(arquivo), arquivo
        return empresa.trava(a)
    if a.acao == 'soltar':
        with travas_abertas(arquivo) as (travas, _):
            solta = empresa.soltar_trava(travas, a.recurso, a.dono)
        print('ok: solto' if solta else f'{a.recurso} não está com {a.dono}')
        return 0 if solta else 4
    programa = rodando.quem_chamou()                  # o script que segue com a trava, e não este comando
    if a.espera > 0:
        for s in sistema.SINAIS_DE_SAIDA:
            signal.signal(s, _sair_por_sinal)
        try:
            pegar(arquivo, a.dono, a.ttl, INTERVALO, a.espera, sys.stdout, prioridade=a.prioridade, recurso=a.recurso,
                  programa=programa)
        except BaseException:
            sair_da_fila(arquivo, a.dono, a.recurso)          # parado enquanto esperava: não fica na frente de ninguém
            raise
    ok, t, ordem = tentar(arquivo, a.dono, a.ttl, a.prioridade, recurso=a.recurso,    # já é dele: só renova o ttl
                          espera=esta_espera() if a.espera > 0 else '', programa=programa)
    if ok:
        print(f"ok: {a.recurso} com {a.dono} até {datetime.fromtimestamp(t['ate']).strftime('%H:%M')}")
        return 0
    outra = a.espera > 0 and sair_da_fila(arquivo, a.dono, a.recurso)
    lugar, antes = na_frente(ordem, a.dono)
    quem = f"a vez é de {t['dono']}" if t.get('vez') else f"com {t['dono']}"
    frente = f"{len(antes)} na frente: {', '.join(antes)}" if antes else 'ninguém na frente'
    dica = (f'desisti depois de {a.espera:g} s sem a fila andar'
            + ('; outra espera sua segue na fila, no mesmo lugar' if outra else ' e saí da fila') if a.espera > 0 else
            f'prefira `bin/estudio suite --dono {a.dono}`' if a.recurso == RECURSO else
            f'o lugar vale {FILA_VIVA} s sem nova tentativa; para esperar a vez: --espera 1800, em segundo plano')
    print(f"OCUPADO: {a.recurso} {quem} desde {datetime.fromtimestamp(t['desde']).strftime('%H:%M')} "
          f"(na fila: {lugar}º de {len(ordem)}, {frente}; {dica})")
    return 4


def _sair_por_sinal(sig, _frame):
    raise SystemExit(128 + sig)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['--trava']:
        return trava(argv[1:])
    marca, sigla = dono_e_sigla()
    p = argparse.ArgumentParser(prog='bin/estudio suite', description=(
        'Roda as duas suítes do AGENTS.md na pasta atual (o seu worktree), uma por vez na máquina, pela trava '
        f'`{RECURSO}`: tenta de novo a cada {INTERVALO} s, renova a trava enquanto roda e a solta no fim.'))
    p.add_argument('--dono', required=True, help=f'a chave do card (ex. {sigla}-nn)')
    p.add_argument('--pasta', default=os.getcwd(), help='onde rodar (padrão: a pasta atual)')
    p.add_argument('--ttl', type=float, default=TTL, help=f'segundos até a trava vencer sem renovação ({TTL})')
    p.add_argument('--intervalo', type=float, default=INTERVALO, help=f'segundos entre as tentativas ({INTERVALO})')
    p.add_argument('--espera', type=float, default=ESPERA, help=f'desiste depois de tantos segundos sem a fila andar ({ESPERA})')
    p.add_argument('--prioridade', type=int, default=0,
                   help=f'o card que o {marca} marcou como prioridade passa à frente na fila (1); o resto, 0')
    p.add_argument('--renovar', type=float, default=RENOVAR_A_CADA, help=argparse.SUPPRESS)
    p.add_argument('comando', nargs=argparse.REMAINDER, help='-- <comando>: roda isto no lugar das duas suítes')
    a = p.parse_args(argv)
    dono = a.dono.strip()
    if not dono:
        p.error('--dono vazio: use a chave do card')
    pasta = os.path.abspath(a.pasta)
    extra = a.comando[1:] if a.comando[:1] == ['--'] else a.comando
    if extra:
        comandos = [(os.path.basename(extra[0]), extra)]
    else:
        if not os.path.isdir(os.path.join(pasta, 'painel', 'tests')):
            print(f'bin/estudio suite: {pasta} não tem painel/tests; rode de dentro do seu worktree do estúdio '
                  'ou dê --pasta.', file=sys.stderr)
            return 2
        comandos = [(nome, [sys.executable] + args) for nome, args in SUITES]
    for s in sistema.SINAIS_DE_SAIDA:
        signal.signal(s, _sair_por_sinal)
    try:
        return rodar(dono, comandos, pasta, ttl=a.ttl, intervalo=a.intervalo, espera=a.espera, renovar=a.renovar,
                     prioridade=a.prioridade)
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())

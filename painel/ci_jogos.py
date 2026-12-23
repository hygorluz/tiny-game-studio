"""A última execução do CI de cada jogo, lida com a conta dona do repositório.

`bin/estudio ci [JOGO]` responde uma linha por jogo com as palavras dos portões: `passou`, `reprovado` ou `não avaliado`
com o motivo; no reprovado vêm abaixo o job, o passo e as linhas do erro. Não conseguir ler nunca sai como passou: o código de saída é 0 só quando todos passaram, 1 quando algum
reprovou, 3 quando algum ficou sem avaliação e 2 no uso errado.

A conta: a ativa no `gh` pode não ser a dona do repositório de um jogo, e um repositório privado responde 404 a ela. O `gh` roda
aqui com uma pasta de configuração própria e temporária (`GH_CONFIG_DIR`), que só diz o nome da conta dona, a do endereço
do `origin`. Quem busca a credencial no chaveiro é o próprio `gh`: nenhum token passa por este arquivo, a conta ativa não
troca e o `~/.config/gh` não muda. Só leitura.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import jogos  # noqa: E402

RX_ORIGIN = re.compile(r'github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$')
RX_CONTA = re.compile(r'[\w-]+')
CAMPOS = 'databaseId,status,conclusion,headSha,createdAt,workflowName,url'
REPROVA = ('failure', 'timed_out', 'startup_failure', 'action_required')
SAIDA = {'passou': 0, 'reprovado': 1, 'não avaliado': 3}
ESPERA = 30
# As linhas que anunciam uma falha. O `ERROR:` do Godot fica de fora: ele o repete dezenas de vezes ao sair, verde ou não.
RX_FALHA = re.compile(r'^(?:FAIL(?:ED)?\b|SCRIPT ERROR\b|not ok\b|Traceback \(|(?:\w*(?:Error|Exception)|error(?:\[\w+\])?): )'
                      r'|^(?!PASS|ok\b).*\b[1-9]\d* (?:failed|failures?|errors?)\b')
RX_TESTE = re.compile(r'FAIL \S+::\w+')
RX_FIM = re.compile(r'##\[error\]Process completed with exit code \d+')
RX_ENFEITE = re.compile(r'^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?|\x1b\[[\d;]*[A-Za-z]')
MAX_LINHAS, MAX_COLUNAS, FIM_DO_PASSO = 12, 300, 6


def repositorio(pasta: str) -> tuple[str, str] | None:
    """(dono, nome) do `origin` no GitHub. O endereço nunca é impresso: pode levar uma credencial antes do `@`."""
    r = subprocess.run(['git', '-C', pasta, 'remote', 'get-url', 'origin'], capture_output=True, text=True, encoding='utf-8')
    m = RX_ORIGIN.search(r.stdout.strip()) if r.returncode == 0 else None
    return (m.group(1), m.group(2)) if m and RX_CONTA.fullmatch(m.group(1)) else None


def _gh(dono: str, args: list[str]) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory(prefix='estudio-gh-') as d:
        # sem `version`, o gh toma a pasta por antiga e a migra: grava no chaveiro e troca o `user` pela conta ativa
        with open(os.path.join(d, 'config.yml'), 'w', encoding='utf-8') as fh:
            fh.write('version: "1"\n')
        with open(os.path.join(d, 'hosts.yml'), 'w', encoding='utf-8') as fh:
            fh.write(f'github.com:\n    users:\n        {dono}:\n    user: {dono}\n')
        return subprocess.run(['gh', *args], capture_output=True, text=True, timeout=ESPERA,
                              env={**os.environ, 'GH_CONFIG_DIR': d, 'GH_PROMPT_DISABLED': '1',
                                   'GH_NO_UPDATE_NOTIFIER': '1'}, encoding='utf-8')


def linhas_do_erro(log: list[str]) -> list[str]:
    """O que diz por que o passo falhou, da saída do `gh run view --log-failed`. As últimas linhas não servem: no FAR são o
    ruído do Godot ao sair, e o `FAIL` está centenas de linhas acima. Sem linha de falha, o fim de cada passo que caiu."""
    ditas, fim, desde, eco, onde = [], [], [], False, False
    for bruta in log:
        x = ''.join(c for c in RX_ENFEITE.sub('', bruta).replace('\t', '  ') if c.isprintable()).rstrip()
        if x.startswith(('##[group]', '##[endgroup]')):          # o comando do passo e o ambiente dele, não o que ele disse
            eco = x.startswith('##[group]')
            desde = []
        elif RX_FIM.match(x):
            fim += desde[-FIM_DO_PASSO:]
            desde = []
        elif x.startswith('##[error]'):
            ditas.append(x[len('##[error]'):])
        elif x and not eco:
            x = x.strip()
            if onde and x.startswith('at: '):                    # o Godot diz o arquivo e a linha na linha de baixo
                ditas[-1] += ' ' + x
            elif RX_FALHA.search(x):
                ditas.append(x)
            onde = x.startswith('SCRIPT ERROR')
            desde.append(x)
    vezes, uma = Counter(), {}
    for x in ditas or fim:                                       # um teste que falha 25 vezes não esconde os outros
        teste = RX_TESTE.match(x)
        chave = teste.group() if teste else x
        vezes[chave] += 1
        uma.setdefault(chave, x)
    mostra = [(x if len(x) <= MAX_COLUNAS else x[:MAX_COLUNAS] + '…') + (f' ({vezes[c]} vezes)' if vezes[c] > 1 else '')
              for c, x in uma.items()]
    fora = len(mostra) - MAX_LINHAS
    if fora > 1:                                                 # a última é a conta dos testes: fica
        mostra[MAX_LINHAS - 1:-1] = [f'(mais {fora} linhas de erro no endereço acima)']
    return mostra


def porque(dono: str, nome: str, numero: int) -> list[str]:
    """Por job que não passou, o passo e as linhas do erro. Quem chama já disse `reprovado`: não ler é dito, e só."""
    def gh(*args: str) -> str:
        r = _gh(dono, list(args))
        if r.returncode:
            raise ValueError((r.stderr.strip().splitlines() or ['o gh falhou sem mensagem'])[0][:200])
        return r.stdout
    ver = ('run', 'view', str(numero), '-R', f'{dono}/{nome}')
    saida = []
    try:
        ruins = [j for j in json.loads(gh(*ver, '--json', 'jobs'))['jobs'] if j['conclusion'] not in ('success', 'skipped', 'neutral')]
        log: dict[str, list[str]] = {}
        for linha in gh(*ver, '--log-failed').splitlines():
            job, _, resto = linha.partition('\t')
            log.setdefault(job, []).append(resto.partition('\t')[2])     # o nome do passo às vezes é UNKNOWN STEP: vem dos jobs
        for j in ruins:
            passos = [p['name'] for p in j['steps'] if p['conclusion'] in REPROVA]
            linhas = linhas_do_erro(log.get(j['name'], []))
            if not passos and not linhas:                                # sem máquina, cancelado: o GitHub só o diz na anotação
                linhas = gh('api', f"repos/{dono}/{nome}/check-runs/{j['databaseId']}/annotations", '--jq',
                            '.[]|select(.annotation_level=="failure").message').splitlines()[:MAX_LINHAS]
            saida.append(f"{j['name']} · " + (f"passo {', '.join(passos)}" if passos else f"{j['conclusion']}, sem passo reprovado"))
            saida += ['  ' + x for x in linhas or ['o log não traz a linha do erro']]
    except subprocess.TimeoutExpired:
        saida.append(f'não deu para ler o erro: o GitHub não respondeu em {ESPERA} s')
    except (ValueError, KeyError, TypeError) as e:
        saida.append(f'não deu para ler o erro: {e}')
    return saida


def ultima(dono: str, nome: str) -> tuple[str, str]:
    """(passou | reprovado | não avaliado, o que foi lido ou por que não deu) da última execução na main."""
    nao = 'não avaliado'
    try:
        r = _gh(dono, ['run', 'list', '-R', f'{dono}/{nome}', '--branch', 'main', '--limit', '1', '--json', CAMPOS])
    except FileNotFoundError:
        return nao, 'o gh não está instalado nesta máquina'
    except subprocess.TimeoutExpired:
        return nao, f'o GitHub não respondeu em {ESPERA} s'
    if r.returncode:
        if re.search(r'HTTP 40[134]|gh auth login', r.stderr):
            quem = config.da_casa(os.environ['EMPRESA_HOME'])['dono']['nome']
            return nao, (f'a conta {dono} não está ligada no gh desta máquina ou não enxerga {dono}/{nome}; quem liga é o '
                         f'{quem}, com `gh auth login`')
        return nao, 'o gh falhou: ' + ((r.stderr.strip().splitlines() or ['sem mensagem'])[0][:200])
    try:
        execucoes = json.loads(r.stdout)
    except ValueError:
        return nao, 'o gh respondeu algo que não é JSON'
    if not execucoes:
        return nao, f'nenhuma execução do CI na main de {dono}/{nome}'
    e = execucoes[0]
    quando = datetime.fromisoformat(e['createdAt'].replace('Z', '+00:00')).astimezone().strftime('%d/%m %H:%M')
    lido = f"{e['workflowName']} · {e['headSha'][:8]} · {quando} · {e['url']}"
    if e['status'] != 'completed':
        return nao, f"a execução ainda não terminou ({e['status']}) · {lido}"
    if e['conclusion'] == 'success':
        return 'passou', lido
    if e['conclusion'] in REPROVA:
        return 'reprovado', '\n  '.join([f"{e['conclusion']} · {lido}", *porque(dono, nome, e['databaseId'])])
    return nao, f"a execução acabou sem resultado ({e['conclusion']}) · {lido}"


def do_jogo(jogo: dict) -> tuple[str, str]:
    repo = repositorio(jogo['repo'])
    if not repo:
        return 'não avaliado', 'a pasta do jogo não tem repositório no GitHub, então não há CI'
    return ultima(*repo)


def main(argv: list[str] | None = None) -> int:
    todos = jogos.carregar(os.environ['EMPRESA_HOME'])['jogos']
    ap = argparse.ArgumentParser(prog='bin/estudio ci', description='a última execução do CI na main de cada jogo')
    ap.add_argument('jogo', nargs='?', help=f"a chave do jogo ({', '.join(j['chave'] for j in todos)}); sem ela, todos")
    a = ap.parse_args(argv)
    quais = [j for j in todos if not a.jogo or j['chave'] == a.jogo.upper()]
    if not quais:
        ap.error(f"jogo {a.jogo} não existe; os que existem: {', '.join(j['chave'] for j in todos)}")
    estados = []
    for j in quais:
        estado, texto = do_jogo(j)
        estados.append(estado)
        print(f"{j['chave']}: CI {estado}: {texto}")
    return SAIDA['reprovado'] if 'reprovado' in estados else max(SAIDA[e] for e in estados)


if __name__ == '__main__':
    sys.exit(main())

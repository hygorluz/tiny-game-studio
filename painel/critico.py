#!/usr/bin/env python3
"""O merge de um jogo só entra na main com o crítico cego aprovado naquele conteúdo.

**O livro** (`dados/laudos-critico.jsonl`, uma linha por fato, nada se apaga):

- `bin/estudio critico registrar <CHAVE> --commit <sha> --rodada N --graves N --medios N --critico <quem julgou> --fez <quem
  construiu> --por <quem registra>`: o laudo de uma rodada. Quem fez não julga nem registra.
- `bin/estudio critico dispensar <CHAVE> --commit <sha> --motivo "..." --por <quem>`: a mudança que o jogador não vê. O motivo
  fica no livro, na nota do card no painel e no aviso de cada merge que passa por ela.
- Trabalho sem card (a sessão que o dono abre direto na pasta do jogo): a sigla do jogo no lugar da <CHAVE>. Os nomes não
  precisam ser da equipe, e o `--por` da dispensa é opcional.
- `bin/estudio critico listar [JOGO ou CHAVE]`.

**A trava** roda dentro do gancho `bin/estudio hook publicar`, que os jogos já têm. Em `git merge` e `git pull` com a main
aberta, `git push` para a main e `gh pr merge`, no repositório de um jogo, o que só mexe em FORA_DO_JOGO passa sem registro
nenhum. No resto, olha os cards dos commits que entram (a chave no
assunto; sem ela, a do nome da branch). Cada card precisa de um laudo sem grave nem médio, ou de uma dispensa, **do mesmo
conteúdo**: do commit capturado até o que entra só pode ter mudado o que está em FORA_DO_JOGO. A main que trouxe outra coisa
pede rodada nova ou dispensa com motivo, como qualquer mudança. O último registro daquele conteúdo é o que vale.

Fora disto: o repositório da casa e qualquer outro que não é de um jogo, o jogo sem git, a branch que não é a main e o que o
dono roda no terminal dele (o gancho só existe nas sessões). O card da casa não muda um jogo:
o que ele põe no repositório de um só passa em FORA_DO_JOGO.

O gancho lê o comando antes de ele rodar. Por isso o merge e o push na main vão num comando só deles: depois de um commit ou
de um checkout na mesma linha, o que entraria ainda não existe. Contra um agente que erra, basta; contra um que burla de
propósito (um script, um apelido do git, um clone noutra pasta, `gh api`), não.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import liberacao as lib  # noqa: E402

ARQUIVO = 'laudos-critico.jsonl'
MAINS = ('main', 'master')
FORA_DO_JOGO = re.compile(r'(?:docs|tests|tools|\.github|\.claude)/|(?:(?:AGENTS|CLAUDE|README|LEIA-ME)\.md|\.gitignore)$')
MUDAM = ('commit', 'merge', 'pull', 'rebase', 'reset', 'cherry-pick', 'revert', 'am')      # o commit que sai ainda não existe
COM_VALOR = {'-o', '--push-option', '--repo', '--receive-pack', '--exec', '-m', '-F', '--file', '-s', '--strategy', '-X',
             '--strategy-option', '--into-name', '--cleanup'}
CONSTRUTOR = re.compile(r'\s*(?:worker|card|card-arte|emergencia)\b(?!-)', re.I)
MOTIVO = 'O QUE MUDOU E POR QUE O JOGADOR NÃO VÊ'      # o que a recusa escreve no lugar do motivo: gravado assim, não é motivo
PRAZO = 7                   # s para todos os `git` de um gancho: passar do tempo do gancho deixaria o comando seguir calado
ULTIMOS = 30                # registros de um card que se comparam


class Recusa(Exception):
    """O comando não segue; a mensagem é a linha que o agente lê."""


# ------------------------------------------------------------------ o livro
def ler(dados: str) -> list[dict]:
    try:
        with open(os.path.join(dados, ARQUIVO), encoding='utf-8') as fh:
            return [json.loads(linha) for linha in fh if linha.strip()]
    except FileNotFoundError:
        return []


def gravar(dados: str, fato: dict) -> None:
    os.makedirs(dados, mode=0o700, exist_ok=True)
    with open(os.path.join(dados, ARQUIVO), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps({'hora': datetime.now().astimezone().isoformat(timespec='seconds'), **fato}, ensure_ascii=False) + '\n')


def em_texto(r: dict) -> str:
    r = {**r, 'card': r['card'] if '-' in r['card'] else f'{r["card"]} sem card'}
    if r['tipo'] == 'dispensa':
        return f'{r["card"]} {r["commit"][:9]}: sem crítico, declarado por {r["por"]} ({r["motivo"]})'
    return (f'{r["card"]} {r["commit"][:9]}: rodada {r["rodada"]}, {r["graves"]} grave(s) e {r["medios"]} médio(s), '
            f'crítico {r["critico"]}, fez {r["fez"]}, registrou {r["por"]}')


# ------------------------------------------------------------------ o git
class Git:
    def __init__(self, pasta: str, fim: float):
        self.pasta, self.fim = pasta, fim

    def __call__(self, *args: str) -> str | None:
        """A saída, ou None quando o git diz não. Sem tempo, levanta: é defeito, e não resposta."""
        r = subprocess.run(['git', '-C', self.pasta, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=max(0.1, self.fim - time.monotonic()), encoding='utf-8')
        return r.stdout.strip() if r.returncode == 0 else None

    def commit(self, ref: str) -> str | None:
        return self('rev-parse', '--verify', '-q', ref + '^{commit}')

    def contem(self, dentro: str, commit: str) -> bool:
        return self('merge-base', '--is-ancestor', commit, dentro) is not None

    def do_jogo(self, *entre: str) -> list[str] | None:
        """Os arquivos do jogo que mudam entre dois commits; None se um deles não existe mais."""
        saida = self('diff', '--name-only', '--no-renames', '-z', *entre)
        return None if saida is None else [a for a in saida.split('\0') if a and not FORA_DO_JOGO.match(a)]


# ------------------------------------------------------------------ ler o comando
def _trocar(tok: str, nomes: dict) -> str:
    return re.sub(r'\$(?:(\w+)|\{(\w+)(?::?\?[^}]*)?\})', lambda m: nomes.get(m[1] or m[2], m[0]), tok)


def comandos(cmd: str, cwd: str, fundo: int = 0):
    """(pasta, verbo, argumentos) de cada `git` do comando, em ordem; o `gh pr merge` sai como o verbo 'pr merge'."""
    nomes = dict(os.environ)
    for seg in lib._segmentos(cmd):
        seg = [_trocar(t, nomes) for t in seg]
        dados = seg[1:] if seg[0] == 'export' else seg
        if all(re.match(r'[A-Za-z_]\w*=', t) for t in dados):
            nomes.update(t.split('=', 1) for t in dados)
            continue
        i = lib._palavra_de_comando(seg, ('git',))
        if i is None:
            continue
        b, resto = lib._base(seg[i]), seg[i + 1:]
        if b == 'cd':
            cwd = lib._caminho(cwd, resto[0]) if resto and not resto[0].startswith('-') else cwd
        elif (b == 'eval' or b in lib.SHELLS) and fundo < 3:
            corpo = ' '.join(resto) if b == 'eval' else \
                next((t for t in resto if not t.startswith('-')), '') if any(re.match(r'-\w*c', t) for t in resto) else ''
            yield from comandos(corpo, cwd, fundo + 1)
        elif b == 'gh' and 'pr' in resto and 'merge' in resto:
            yield cwd, 'pr merge', []
        elif b == 'git':
            pasta = cwd
            while resto and resto[0].startswith('-'):
                if resto[0] == '-C' and len(resto) > 1:
                    pasta = lib._caminho(pasta, resto[1])
                resto = resto[2 if resto[0] in ('-C', '-c', '--git-dir', '--work-tree') else 1:]
            if resto:
                yield pasta, resto[0], resto[1:]


def _soltos(args: list[str]) -> list[str]:
    """Os argumentos que não são opção, valor de opção nem desvio de saída (`2>&1`)."""
    soltos, pula = [], False
    for k, t in enumerate(args):
        if pula or t in COM_VALOR or t[:1] in '<>&' or (t.isdigit() and args[k + 1:k + 2] and args[k + 1][:1] in '<>'):
            pula = not pula and not t.isdigit()
        elif not t.startswith('-'):
            soltos.append(t)
    return soltos


# ------------------------------------------------------------------ a trava
def _conferir(git: Git, jogo: str, sigla: str, livro: list[dict], ref: str, base: str | None, ramo: str) -> list[str]:
    """Os avisos das dispensas que valeram; Recusa se falta o crítico no que entra de `base` até `ref`."""
    c = git.commit(ref)
    if not c:
        raise Recusa(f'não achei o commit "{ref}" em {git.pasta}: escreva a branch ou o commit por extenso')
    if base and git.contem(base, c):
        return []                                                       # já está na main: não entra nada
    mudou = git.do_jogo(base, c) if base else None
    if mudou == []:
        return []                                                       # nada que o jogador vê, com ou sem card
    assuntos = git('log', '--format=%s', *([f'{base}..{c}'] if base else ['-1', c])) or ''
    achar = lambda texto: set(re.findall(rf'\b(?:{re.escape(jogo)}|{re.escape(sigla)})-\d+\b', texto))
    cards = achar(assuntos) or achar(f'{ref} {ramo}'.upper())
    do_jogo = sorted(k for k in cards if k.startswith(jogo + '-'))
    if cards and not do_jogo:
        raise Recusa(f'{", ".join(sorted(cards))} é card da casa e muda o jogo ({_lista(mudou or ["não sei o quê"])}): o que o jogo mostra '
                     f'entra por um card {jogo}-nn, com o crítico')
    avisos = []
    for card in do_jogo or [None]:
        aviso = _do_card(git, card or jogo, [r for r in livro if r['jogo'] == jogo and card in (None, r['card'])], c)
        avisos += [aviso] if aviso else []
    return avisos


def _lista(arquivos: list[str]) -> str:
    return ', '.join(arquivos[:3]) + (f' e mais {len(arquivos) - 3}' if len(arquivos) > 3 else '')


def _do_card(git: Git, card: str, registros: list[dict], c: str) -> str | None:
    como = (f'Com a rodada do crítico neste commit aprovada, quem não construiu grava: `{lib.casa.comando()} critico registrar {card} '
            f'--commit {c[:9]} --rodada N --graves N --medios N --critico "QUEM JULGOU" --fez "QUEM FEZ" --por "QUEM REGISTRA"`. Se o '
            f'jogador não vê a mudança: `{lib.casa.comando()} critico dispensar {card} --commit {c[:9]} --motivo "{MOTIVO}"'
            + (' --por "QUEM REGISTRA"' if '-' in card else '') + '`. Depois repita o push ou o merge; `git commit` e `git push` vão em '
            'comandos separados')
    nome = card if '-' in card else f'{card} sem card'
    perto = None
    for r in registros[:-ULTIMOS - 1:-1]:
        mudou = [] if r['commit'] == c else git.do_jogo(r['commit'], c)
        if mudou:
            perto = perto or (r, mudou)
        elif mudou == []:
            if r['tipo'] == 'dispensa':
                return em_texto(r)
            if r['graves'] or r['medios']:
                raise Recusa(f'{nome}: o laudo da rodada {r["rodada"]} tem {r["graves"]} grave(s) e {r["medios"]} médio(s): conserte e peça '
                             'rodada nova')
            return None
    if perto:
        raise Recusa(f'{nome}: o último registro é de outro commit ({perto[0]["commit"][:9]}) e depois dele mudou {_lista(perto[1])}: rodada '
                     f'nova. {como}')
    raise Recusa(f'{nome}: {c[:9]} não tem laudo do crítico nem dispensa. {como}')


def _no_push(git: Git, args: list[str], ramo: str):
    """(ref, main do remoto) de cada push que chega à main."""
    soltos = _soltos(args)
    remoto, specs = (soltos or ['origin'])[0], soltos[1:]
    if {'--all', '--branches', '--mirror'} & set(args):
        specs = ['main:main']
    elif not specs:
        destino = git('rev-parse', '--abbrev-ref', '@{push}') or ''
        specs = [f'HEAD:{destino.split("/", 1)[-1] or ramo}']
    for spec in specs:
        ref, dois, para = spec.lstrip('+').partition(':')
        para = (para if dois else ramo if ref in ('HEAD', '@') else ref).removeprefix('refs/heads/')
        if '$' in para:
            raise Recusa(f'não sei para que branch vai "{spec}": escreva o destino por extenso')
        if para in MAINS or '*' in para:
            yield (ref if '*' not in para else 'main'), f'refs/remotes/{remoto}/{para if "*" not in para else "main"}'


def decidir(h: dict, dados: str = lib.DADOS, home: str = lib.HOME) -> list[str]:
    """Os avisos do que passa; Recusa no que não passa; qualquer outra exceção é defeito desta trava."""
    lido = lib.comando_do_evento(h)
    if not lido:
        return []
    cmd, cwd = lido
    if re.search(r'critico\W+registrar\b', cmd) and h.get('agent_id'):
        meta = os.path.join(os.path.splitext(str(h.get('transcript_path') or ''))[0], 'subagents', f'agent-{h["agent_id"]}.meta.json')
        try:
            with open(meta, encoding='utf-8') as fh:
                desc = str(json.load(fh).get('description') or '')
        except (OSError, ValueError):
            desc = ''
        if CONSTRUTOR.match(desc):
            raise Recusa(f'quem construiu não registra o laudo ("{desc[:60]}"): devolva-o em PRÓXIMO, e a rotina `registro` o grava')
    if not RX_BRUTO.search(cmd):
        return []
    da_casa = config.da_casa(home)                                      # a configuração que não se lê é defeito, não "sem jogo"
    conhecidos, sigla = lib.jogos(home), da_casa['estudio']['sigla']
    try:
        lista = list(comandos(cmd, cwd))
    except ValueError as e:                                             # aspas sem par
        if lib.jogo_da_pasta(cwd, conhecidos):
            raise Recusa('o comando não se lê (aspas sem par) e fala em git push ou merge: rode-o separado') from e
        return []
    fim, livro, avisos, mudou, ramos = time.monotonic() + PRAZO, None, [], False, {}
    for pasta, verbo, args in lista:
        if verbo in ('checkout', 'switch'):
            novo = _soltos(args[:args.index('--')] if '--' in args else args)
            if novo:
                ramos[pasta], mudou = novo[0], True
            continue
        if verbo not in ('push', 'merge', 'pull', 'pr merge'):
            mudou = mudou or verbo in MUDAM
            continue
        if '$' in pasta and verbo == 'push' and re.search(r':(?:refs/heads/)?(?:main|master)$', ' '.join(args)):
            raise Recusa('não sei em que pasta este push na main roda: escreva o caminho por extenso')
        jogo = next(iter(lib.jogo_da_pasta(pasta, conhecidos)), None)
        git = Git(pasta, fim)
        if not jogo or git('rev-parse', '--git-dir') is None:           # outro repositório, ou o jogo ainda sem git
            mudou = mudou or verbo != 'push'
            continue
        if verbo == 'pr merge':
            raise Recusa(f'{jogo}: o merge na main é pelo git (`git push origin <branch>:main`), onde o laudo do crítico se confere')
        ramo = ramos.get(pasta) or git('symbolic-ref', '--short', 'HEAD') or ''
        entram = []
        if verbo == 'push':
            if not {'--dry-run', '-n'} & set(args):
                entram = [(ref, git.commit(base) and base) for ref, base in _no_push(git, args, ramo)]
        elif ramo in MAINS and not {'--abort', '--continue', '--quit'} & set(args):
            soltos = _soltos(args)
            refs = soltos if verbo == 'merge' else [f'{soltos[0]}/{r}' for r in soltos[1:]]
            refs = refs or [u for u in [git('rev-parse', '--symbolic-full-name', f'{ramo}@{{upstream}}')] if u]      # sem ela, o git recusa
            for ref in refs:
                if re.fullmatch(r'refs/remotes/[^/]+/(?:main|master)', git('rev-parse', '--symbolic-full-name', ref) or ''):
                    continue                                            # a main do remoto: já passou por aqui
                entram.append((ref, 'HEAD'))
        if entram and mudou:
            raise Recusa(f'{jogo}: o {verbo} na main vai num comando só dele, depois de o commit ou o checkout ter rodado: é o commit '
                         'pronto que se confere com o laudo')
        livro = ler(dados) if entram and livro is None else livro
        for ref, base in entram:
            if verbo != 'push' and git.commit(ref) and not git.contem('HEAD', git.commit(ref)) and not git.contem(ref, 'HEAD'):
                raise Recusa(f'{jogo}: a main tem commit que {ref} não tem: traga a main para a branch antes, e confira o laudo nela')
            avisos += _conferir(git, jogo, sigla, livro, ref, base, ramo)
        mudou = mudou or verbo != 'push'
    return avisos


RX_BRUTO = re.compile(r'\bgit\b[^;&|\n]*\b(?:push|merge|pull)\b|\bgh\b[^;&|\n]*\bpr\b[^;&|\n]*\bmerge\b')


def main_gancho(h: dict) -> int:
    try:
        avisos = decidir(h)
    except Recusa as e:
        print(f'main sem o crítico não passa. {e}', file=sys.stderr)
        return 2
    if avisos:
        print(json.dumps({'systemMessage': 'Entra na main sem o crítico: ' + '; '.join(avisos)}, ensure_ascii=False))
    return 0


# ------------------------------------------------------------------ o comando
def main(argv: list[str], dados: str = lib.DADOS, home: str = lib.HOME) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio critico', description='Os laudos do crítico cego e as dispensas, por card de jogo.')
    sub = p.add_subparsers(dest='cmd')
    r = sub.add_parser('registrar', help='o laudo de uma rodada, gravado por quem não construiu')
    d = sub.add_parser('dispensar', help='a mudança que o jogador não vê, com o motivo')
    for x in (r, d):
        x.add_argument('card', help='a chave do card; sem card, a sigla do jogo')
        x.add_argument('--commit', required=True, help='o commit, pelo código (não HEAD nem branch)')
        x.add_argument('--por', required=x is r, help='quem registra')
    for nome in ('--rodada', '--graves', '--medios'):
        r.add_argument(nome, required=True, type=int)
    r.add_argument('--critico', required=True, help='quem julgou')
    r.add_argument('--fez', required=True, help='quem construiu')
    d.add_argument('--motivo', required=True)
    sub.add_parser('listar').add_argument('de', nargs='?', default='', help='um jogo ou um card')
    a = p.parse_args(argv or ['listar'])
    try:
        livro = ler(dados)
        if a.cmd == 'listar':
            achados = [x for x in livro if a.de.upper() in ('', x['jogo'], x['card'])]
            print('\n'.join(f'{x["hora"][:16]} {em_texto(x)}' for x in achados) or 'nenhum registro')
            return 0
        fato = _fato(a, livro, dados, home)
    except ValueError as e:
        print(f'nada gravado: {e}', file=sys.stderr)
        return 2
    gravar(dados, fato)
    print('gravado: ' + em_texto(fato))
    if a.cmd == 'dispensar' and '-' in fato['card']:                     # à vista também na nota do card, no painel
        nota = f'sem crítico em {fato["commit"][:9]}: {fato["motivo"]} ({fato["por"]})'
        n = subprocess.run([sys.executable, os.path.join(lib.RAIZ, 'painel', 'empresa.py'), 'card', fato['card'], '--nota', nota],
                           env={**os.environ, 'EMPRESA_HOME': home}, capture_output=True, text=True, encoding='utf-8')
        if n.returncode:
            print(f'a nota do card no painel não saiu: {n.stderr.strip()[-200:]}', file=sys.stderr)
    return 0


def _fato(a, livro: list[dict], dados: str, home: str) -> dict:
    import rh
    from motor import Org
    conhecidos, card = lib.jogos(home), a.card.upper()
    jogo, traco, numero = card.partition('-')
    if jogo not in conhecidos or (traco and not numero.isdigit()):
        raise ValueError(f'{a.card} não é card de jogo ({", ".join(sorted(conhecidos))}): card da casa não passa pelo crítico')
    if not re.fullmatch(r'[0-9a-fA-F]{7,40}', a.commit):
        raise ValueError(f'--commit leva o código do commit capturado, não "{a.commit}"')
    git = Git(conhecidos[jogo], time.monotonic() + 30)
    commit = git.commit(a.commit)
    if not commit:
        raise ValueError(f'o commit {a.commit} não existe no repositório de {jogo}')
    arquivo = os.environ.get('EMPRESA_CONFIG') or os.path.join(home, 'organograma.toml')
    org = Org(arquivo, dados)

    def pessoa(quem):
        fid = rh.achar(org, quem)
        if not fid and not traco:                                       # sem card, quem fez pode ser a sessão, e não alguém da equipe
            return ' '.join((quem or 'sessão sem card').split())
        if not fid:
            raise ValueError(f'"{quem}" não é funcionário do estúdio')
        return org.funcionarios[fid]['nome']
    fato = {'tipo': 'laudo', 'jogo': jogo, 'card': card, 'commit': commit, 'por': pessoa(a.por)}
    if a.cmd == 'registrar':
        if min(a.graves, a.medios) < 0 or a.rodada < 1:
            raise ValueError('a rodada começa em 1, e graves e médios não são negativos')
        fato.update(critico=pessoa(a.critico), fez=pessoa(a.fez), rodada=a.rodada, graves=a.graves, medios=a.medios)
        if rh.sem_acento(fato['fez']) in map(rh.sem_acento, (fato['por'], fato['critico'])):
            raise ValueError(f'{fato["fez"]} fez o card: quem fez não julga nem registra o laudo')
        return fato
    if a.motivo.strip() in ('', MOTIVO):
        raise ValueError('a dispensa leva o motivo')
    ultimo = next((x for x in reversed(livro) if x['card'] == card and x['tipo'] == 'laudo'), None)
    if ultimo and (ultimo['graves'] or ultimo['medios']):
        raise ValueError(f'o último laudo reprovou ({em_texto(ultimo)}): conserte e peça rodada nova')
    return {**fato, 'tipo': 'dispensa', 'motivo': ' '.join(a.motivo.split())}


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

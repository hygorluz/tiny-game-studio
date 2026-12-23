"""A pasta de dados do estúdio, uma por máquina.

Cada card é feito num worktree, que tem o próprio `bin/estudio` e teria a própria `estudio/dados`. O que um comando ou um
gancho grava de lá e o painel lê mora numa pasta só, a da principal. Todos a pedem a `pasta_de_dados`: nenhum outro
arquivo lê EMPRESA_DADOS nem monta o caminho (`test_dados_na_pasta_principal`). A exceção é o painel que sobe num
worktree, que é de teste e fica com os dados dele (`dados_proprios`).

O caminho do estúdio que fica gravado fora dele (o gancho de um jogo, o atalho de uma skill, o serviço) também é o da
principal, de `pasta_principal`: a pasta do worktree some com o card. Num script: `python3 casa.py <raiz>`.

Só lê arquivos do git, sem chamar o git: os ganchos passam por aqui a cada evento. Só a biblioteca padrão.
"""

from __future__ import annotations

import os
import sys

DADOS = os.path.join('estudio', 'dados')


def pasta_principal(raiz: str) -> str:
    """A pasta principal do repositório de `raiz`: num worktree, o `.git` é um arquivo `gitdir: <principal>/.git/
    worktrees/<nome>`. Fora de worktree (ou sem git), a própria `raiz`."""
    g = os.path.join(raiz, '.git')
    if os.path.isfile(g):
        try:
            with open(g, encoding='utf-8') as fh:
                txt = fh.read().strip()
        except OSError:
            return raiz
        if txt.startswith('gitdir:'):
            gitdir = txt[len('gitdir:'):].strip()
            if not os.path.isabs(gitdir):
                gitdir = os.path.normpath(os.path.join(raiz, gitdir))
            partes = os.path.normpath(gitdir).split(os.sep + '.git' + os.sep + 'worktrees' + os.sep)
            if len(partes) == 2 and partes[0]:
                return partes[0]
    return raiz


def comando() -> str:
    """O caminho inteiro do comando da casa, o da pasta principal: é o que roda de qualquer pasta, a de um jogo ou um worktree."""
    return os.path.join(pasta_principal(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'bin', 'estudio')


def _mesma(a: str, b: str) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def dados_proprios(home: str, env=None) -> str:
    """EMPRESA_DADOS ou a `dados` da própria pasta: a do painel que sobe nela."""
    env = os.environ if env is None else env
    return env.get('EMPRESA_DADOS') or os.path.join(home, 'dados')


def pasta_de_dados(home: str, raiz: str, env=None) -> str:
    """A pasta de dados de quem roda em `raiz` (a pasta acima de `painel/`) com a casa em `home`: a da pasta principal,
    quando `raiz` é um worktree do estúdio e `home` é a `estudio/` dele. EMPRESA_DADOS manda, e qualquer outra casa (a de
    um teste, a do kit) fica com a dela."""
    env = os.environ if env is None else env
    dados = dados_proprios(home, env)
    if env.get('EMPRESA_DADOS') or not _mesma(dados, os.path.join(raiz, DADOS)):
        return dados
    principal = pasta_principal(raiz)
    if _mesma(principal, raiz) or not os.path.isfile(os.path.join(principal, 'estudio', 'organograma.toml')):
        return dados
    return os.path.join(principal, DADOS)


def dados_dos_worktrees(dados: str) -> list[str]:
    """As pastas `estudio/dados` que existem nos worktrees vivos, quando `dados` é a da pasta principal; senão, []."""
    dados = os.path.abspath(dados)
    principal = os.path.dirname(os.path.dirname(dados))
    if dados != os.path.join(principal, DADOS):
        return []
    registro = os.path.join(principal, '.git', 'worktrees')
    try:
        nomes = sorted(os.listdir(registro))
    except OSError:                    # sem worktree nenhum, ou a própria pasta é um worktree
        return []
    achadas = []
    for n in nomes:
        try:
            with open(os.path.join(registro, n, 'gitdir'), encoding='utf-8') as fh:
                g = fh.read().strip()
        except OSError:
            continue
        if not g:
            continue
        pasta = os.path.join(os.path.dirname(os.path.normpath(os.path.join(registro, n, g))), DADOS)
        if os.path.isdir(pasta) and not _mesma(pasta, dados):
            achadas.append(pasta)
    return achadas


if __name__ == '__main__':
    print(pasta_principal(sys.argv[1]))

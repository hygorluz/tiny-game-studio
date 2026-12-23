"""O arquivo de uma chave que só o dono cola: o do Trello e o do Instagram.

Fica fora do git, só dele (600). Quem lê recebe os valores ou um erro que nunca os mostra. Só a biblioteca padrão.
"""

from __future__ import annotations

import os
import stat
import sys
import urllib.request

import casa
import sistema

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SemChave(Exception):
    """Não há chave: ainda não foi colada."""


class Falha(Exception):
    """A chave ou a resposta não serve; a mensagem diz por quê, sem nada da chave."""


class SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):                              # seguir levaria o cabeçalho a outro endereço
        return None


def no_git(caminho: str) -> str:
    """A pasta acima de `caminho` que é um repositório, ou a deste estúdio; '' quando não há."""
    principal = os.path.realpath(casa.pasta_principal(RAIZ))
    for pasta in {os.path.dirname(caminho), os.path.dirname(os.path.realpath(caminho))}:
        while True:
            if os.path.exists(os.path.join(pasta, '.git')) or pasta == principal:
                return pasta
            if os.path.dirname(pasta) == pasta:
                break
            pasta = os.path.dirname(pasta)
    return ''


def ler(arq: str, formas: dict) -> dict:
    """Os valores do arquivo: `formas` é nome -> expressão que o valor inteiro tem de ter."""
    try:
        fh = open(arq, encoding='utf-8')
    except FileNotFoundError:
        raise SemChave(f'falta {arq}') from None
    except OSError as exc:
        raise Falha(f'não abri {arq} ({exc.__class__.__name__})') from None
    with fh:
        onde, st = no_git(arq), os.fstat(fh.fileno())
        if onde:
            raise Falha(f'{arq} está dentro de {onde}, que vai para o git: tire a chave de lá e gere outra')
        if not stat.S_ISREG(st.st_mode) or not sistema.so_do_dono(st):
            raise Falha(f'outras pessoas desta máquina podem abrir {arq}: rode  chmod 600 "{arq}"')
        try:
            linhas = fh.read().splitlines()
        except (OSError, UnicodeDecodeError):
            raise Falha(f'{arq} não é um texto simples: rode de novo o passo a passo') from None
    achado = {}
    for linha in linhas:
        nome, igual, valor = linha.partition('=')
        if igual and nome.strip().lower() in formas:
            achado[nome.strip().lower()] = valor.strip()
    if not any(achado.values()):
        raise SemChave(f'{arq} ainda está vazio')
    for nome, rx in formas.items():
        if not rx.fullmatch(achado.get(nome, '')):
            raise Falha(f'{arq}: "{nome}" falta ou não tem a forma esperada; copie de novo, inteira e sem espaços')
    return achado


def preparar(arq: str, texto: str, comando: str, variavel: str) -> int:
    """Cria o arquivo vazio, só do dono. O que já existe não é mexido, só fechado para os outros."""
    if no_git(arq):
        print(f'{comando}: {arq} fica dentro de uma pasta com git. Escolha outra em {variavel}.', file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(arq), mode=0o700, exist_ok=True)
    try:
        fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        os.chmod(arq, 0o600)
        print(f'o arquivo já existe, e não mexi no que está nele: {arq}')
        return 0
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write(texto)
    print(f'criei o arquivo, vazio e só seu: {arq}')
    return 0

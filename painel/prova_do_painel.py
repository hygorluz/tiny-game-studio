"""Prova de origem entre o painel e o gancho de resposta, que leva a uma sessão o texto digitado no painel.

O painel guarda uma chave aleatória em `dados/chave-do-ouvinte`, que só o dono do computador lê (0600); ela nunca sai
desse arquivo. O gancho assina com ela cada consulta, e o painel só entrega texto a quem assinou; o painel assina cada
resposta, e o gancho só leva à sessão o que veio assinado. O número da vez, sorteado a cada consulta, entra nos dois selos:
uma resposta antiga não serve de novo.

O que isto prova: quem respondeu foi um programa que lê os dados do estúdio, neste computador, e não outro qualquer que
pegou a porta. O que não prova: que foi uma pessoa que digitou. Um programa que roda como o dono do computador lê a mesma
chave e abre a mesma página. Por isso o gancho entrega o texto como recado do painel, nunca como a palavra do CEO.
"""

import hashlib
import hmac
import json
import os
import secrets
import stat

import sistema

NOME = 'chave-do-ouvinte'


def ler(dados: str) -> bytes | None:
    """A chave, só de um arquivo comum, do dono deste processo e que ninguém mais lê nem escreve; senão None."""
    try:
        fd = os.open(os.path.join(dados, NOME), os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
    except OSError:
        return None
    with open(fd, 'rb') as fh:
        s = os.fstat(fh.fileno())
        if not stat.S_ISREG(s.st_mode) or not sistema.so_do_dono(s):
            return None
        chave = fh.read(200).strip()
    return chave if len(chave) >= 32 else None


def criar(dados: str) -> bytes:
    """A chave do painel: a que já existe, ou uma nova. Um arquivo que não serve (permissão aberta, vazio) é trocado."""
    chave = ler(dados)
    if chave:
        return chave
    os.makedirs(dados, mode=0o700, exist_ok=True)
    chave, tmp = secrets.token_hex(32).encode(), os.path.join(dados, f'.{NOME}-{secrets.token_hex(4)}')
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as fh:
        fh.write(chave + b'\n')
    sistema.trocar(tmp, os.path.join(dados, NOME))
    return chave


def selo(chave: bytes, *partes: str) -> str:
    return hmac.new(chave, json.dumps(partes).encode(), hashlib.sha256).hexdigest()


def confere(chave: bytes, dado, *partes: str) -> bool:
    return isinstance(dado, str) and hmac.compare_digest(dado.encode(), selo(chave, *partes).encode())


# ---------------------------------------------------------------- a consulta do gancho
def cabecalhos(chave: bytes, sid: str) -> dict:
    vez = secrets.token_hex(16)
    return {'X-Empresa-Vez': vez, 'X-Empresa-Ouvinte': selo(chave, 'consulta', sid, vez)}


def consulta_vale(chave: bytes, sid: str, cab) -> bool:
    vez = cab.get('X-Empresa-Vez') or ''
    return len(vez) >= 16 and confere(chave, cab.get('X-Empresa-Ouvinte'), 'consulta', sid, vez)


# ---------------------------------------------------------------- a resposta do painel
def _partes(sid: str, vez: str, d: dict) -> tuple:
    return 'entrega', sid, vez, str(d.get('estado') or ''), str(d.get('tipo') or ''), str(d.get('texto') or '')


def assinar(chave: bytes, sid: str, vez: str, d: dict) -> dict:
    return dict(d, selo=selo(chave, *_partes(sid, vez, d)))


def resposta_vale(chave: bytes, sid: str, vez: str, d) -> bool:
    return isinstance(d, dict) and confere(chave, d.get('selo'), *_partes(sid, vez, d))

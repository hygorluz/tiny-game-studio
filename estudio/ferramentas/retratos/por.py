#!/usr/bin/env python3
"""Põe no tema os retratos em 3D que a Arte entregou: copia cada `<chave>.webp`, refaz o `manifesto.json` e escreve ou acerta o
bloco de cada um no `origem.toml`. Confere tudo antes de copiar; com um defeito, diz qual é e não muda nada.

    python3 estudio/ferramentas/retratos/por.py <pasta com os .webp> --card <CHAVE>

A chave é o `id` da pessoa no organograma. Quem está entrando ainda não está lá, porque a contratação espera a arte: vale a
chave de quem já tem a figura de pixel no tema. A do CEO é o nome da figura dele (`figura_ceo`, no `estudio.toml`), e o retrato dele
fica fora da cópia que se exporta.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tomllib
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PASTA = 'estudio/tema/arte/retratos/'
ORIGEM = 'estudio/tema/arte/origem.toml'
FIGURAS = 'estudio/tema/arte/personagens/'
LADO, PESO = 256, 60_000


def medida(dados: bytes) -> tuple[int, int, bool]:
    """(largura, altura, tem transparência) de um WebP."""
    if dados[:4] != b'RIFF' or dados[8:12] != b'WEBP':
        raise ValueError('não é WebP')
    if dados[12:16] == b'VP8X':
        return int.from_bytes(dados[24:27], 'little') + 1, int.from_bytes(dados[27:30], 'little') + 1, bool(dados[20] & 16)
    if dados[12:16] == b'VP8L':
        n = int.from_bytes(dados[21:25], 'little')
        return (n & 0x3fff) + 1, (n >> 14 & 0x3fff) + 1, bool(n >> 28 & 1)
    return int.from_bytes(dados[26:28], 'little') & 0x3fff, int.from_bytes(dados[28:30], 'little') & 0x3fff, False


def toml(caminho: str) -> dict:
    if not os.path.isfile(caminho):
        return {}
    with open(caminho, 'rb') as fh:
        return tomllib.load(fh)


def bloco(chave: str, dono: bool, sha: str, card: str) -> str:
    como = ('o CEO desta casa' if dono else 'a pessoa da equipe com esta chave') + \
        ', em 3D: busto de fundo transparente, gerado de um pedido escrito aqui e da figura de pixel dela, sem imagem de fora'
    return (f'[[peca]]\narquivo = "{PASTA}{chave}.webp"\norigem = "estudio"\nquem = "Arte do estúdio, com o Astra 6.3 (Codex)"\n'
            f'quando = "{date.today().isoformat()}"\ncomo = "{como}"\n'
            + ('vai = false\nporque = "é o CEO desta casa: a cópia leva o rei neutro, em pixel"\n' if dono else 'vai = true\n')
            + f'card = "{card}"\nsha256 = "{sha}"\n')


def por(raiz: str, de: str, card: str) -> tuple[list[str], list[str]]:
    """(os que entraram, quem da equipe segue sem retrato). ValueError com todos os defeitos, sem mudar nada."""
    pessoas = {f['id'] for f in toml(os.path.join(raiz, 'estudio/organograma.toml')).get('funcionario') or []}
    ceo = (toml(os.path.join(raiz, 'estudio/estudio.toml')).get('estudio') or {}).get('figura_ceo') or 'rei'
    novos, ruins = {}, []
    for nome in sorted(n for n in os.listdir(de) if n.endswith('.webp')):
        chave = nome[:-5]
        with open(os.path.join(de, nome), 'rb') as fh:
            dados = fh.read()
        try:
            w, h, alfa = medida(dados)
        except ValueError as e:
            ruins.append(f'{nome}: {e}')
            continue
        if chave != ceo and chave not in pessoas and not os.path.isfile(os.path.join(raiz, FIGURAS, chave + '.png')):
            ruins.append(f'{nome}: ninguém da equipe tem esta chave, nem há figura com ela em {FIGURAS}')
        if (w, h) != (LADO, LADO):
            ruins.append(f'{nome}: {w}x{h}, e devia ser {LADO}x{LADO}')
        if not alfa:
            ruins.append(f'{nome}: sem fundo transparente')
        if len(dados) > PESO:
            ruins.append(f'{nome}: {len(dados)} bytes, e o teto é {PESO}')
        novos[chave] = dados
    if ruins or not novos:
        raise ValueError('\n'.join(ruins) or f'nenhum .webp em {de}')
    pasta, arq = os.path.join(raiz, PASTA), os.path.join(raiz, ORIGEM)
    with open(arq, encoding='utf-8') as fh:
        cabeca, *blocos = re.split(r'(?m)^(?=\[\[peca\]\])', fh.read())
    onde = {tomllib.loads(b)['peca'][0]['arquivo']: i for i, b in enumerate(blocos)}
    for chave, dados in novos.items():
        sha, i = hashlib.sha256(dados).hexdigest(), onde.get(f'{PASTA}{chave}.webp')
        if i is None:
            blocos[-1:] = [blocos[-1].rstrip('\n') + '\n\n', bloco(chave, chave == ceo, sha, card)] if blocos else [bloco(chave, chave == ceo, sha, card)]
        elif tomllib.loads(blocos[i])['peca'][0]['sha256'] != sha:      # o que não mudou guarda o dia e o card dele
            blocos[i] = bloco(chave, chave == ceo, sha, card) + ('\n' if i < len(blocos) - 1 else '')
        with open(os.path.join(pasta, chave + '.webp'), 'wb') as fh:
            fh.write(dados)
    with open(arq, 'w', encoding='utf-8') as fh:
        fh.write(cabeca + ''.join(blocos))
    tem = sorted(n[:-5] for n in os.listdir(pasta) if n.endswith('.webp'))
    with open(os.path.join(pasta, 'manifesto.json'), 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'retratos': tem}) + '\n')
    return sorted(novos), sorted((pessoas | {ceo}) - set(tem))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Põe no tema os retratos em 3D.')
    p.add_argument('pasta')
    p.add_argument('--card', required=True, metavar='CHAVE', help='o card em que a Arte os fez')
    a = p.parse_args()
    try:
        entraram, faltam = por(RAIZ, a.pasta, a.card)
    except (ValueError, OSError) as e:
        sys.exit(f'nada mudou:\n{e}')
    print(f'{len(entraram)} no tema: {", ".join(entraram)}')
    print(f'sem retrato, seguem em pixel ({len(faltam)}): {", ".join(faltam)}' if faltam else 'ninguém ficou sem retrato')

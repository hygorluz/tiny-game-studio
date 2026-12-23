#!/usr/bin/env python3
"""Faz ou refaz UM retrato em 3D: monta o que o Astra recebe e recorta o que ele devolve. O `por.py` põe o resultado no tema.
Os passos estão em "Os retratos em 3D", no `estudio/tema/LEIA-ME.md`. Precisa do Pillow (`pip install Pillow`).

    fazer.py montar <pasta> --figura <boneco.png> --estilo <retrato.webp> [--estilo ...até seis]
    fazer.py cortar <folha.png>                                    grava a régua ao lado da folha, para medir os olhos
    fazer.py cortar <folha.png> --olhos X,Y --distancia D --saida <chave>.webp
"""
import argparse
import os
import shutil
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit('falta o Pillow: python3 -m pip install Pillow')

CELULA, LADO = 512, 256
ALTURA = .43            # onde os olhos ficam, do alto do retrato
DISTANCIA = 73          # entre os olhos, em px da folha, numa janela de JANELA px
JANELA, MENOR, MAIOR = 440, 375, 465


def montar(pasta: str, figura: str, estilos: list[str]) -> None:
    """`ref.png` (o boneco ampliado), `estilo.png` (os retratos de exemplo na grade da folha) e o `pedido.txt` por preencher."""
    if len(estilos) > 6:
        raise ValueError('até seis retratos de estilo')
    im = Image.open(figura).convert('RGBA')
    im = im.crop(im.getbbox())
    vezes = max(1, 900 // max(im.size))
    im = im.resize((im.width * vezes, im.height * vezes), Image.NEAREST)
    ref = Image.new('RGB', (im.width + 120, im.height + 120), (120, 118, 132))
    ref.paste(im, (60, 60), im)
    folha = Image.new('RGBA', (CELULA * 3, CELULA * 2), (0, 0, 0, 0))
    for i, arq in enumerate(estilos):
        r = Image.open(arq).convert('RGBA').convert('RGBa').resize((440, 440), Image.LANCZOS).convert('RGBA')
        folha.paste(r, (i % 3 * CELULA + 36, i // 3 * CELULA + 36))
    os.makedirs(pasta, exist_ok=True)
    pedido = os.path.join(pasta, 'pedido.txt')
    if os.path.exists(pedido):
        raise ValueError(f'{pedido} já existe: apague-o ou use outra pasta')
    ref.save(os.path.join(pasta, 'ref.png'))
    folha.save(os.path.join(pasta, 'estilo.png'))
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pedido.txt'), pedido)


def celula(folha: str, n: int) -> Image.Image:
    im = Image.open(folha).convert('RGBA')
    if im.size != (CELULA * 3, CELULA * 2):
        raise ValueError(f'{folha}: {im.width}x{im.height}, e devia ser {CELULA * 3}x{CELULA * 2}')
    x, y = (n - 1) % 3 * CELULA, (n - 1) // 3 * CELULA
    return im.crop((x, y, x + CELULA, y + CELULA))


def regua(folha: str, n: int) -> str:
    """A célula no dobro do tamanho, com uma linha a cada 32 px e o número a cada 64: é onde se leem os olhos."""
    c = celula(folha, n).resize((CELULA * 2, CELULA * 2), Image.LANCZOS)
    f = Image.new('RGB', c.size, (74, 64, 115))
    f.paste(c, (0, 0), c)
    d = ImageDraw.Draw(f)
    for v in range(0, CELULA, 32):
        cor = (255, 255, 255) if v % 64 == 0 else (150, 140, 190)
        d.line((v * 2, 0, v * 2, f.height), fill=cor)
        d.line((0, v * 2, f.width, v * 2), fill=cor)
        if v % 64 == 0:
            d.text((v * 2 + 4, 2), str(v), fill=(255, 220, 90))
            d.text((4, v * 2 + 2), str(v), fill=(255, 220, 90))
    saida = os.path.splitext(folha)[0] + '-regua.png'
    f.save(saida)
    return saida


def cortar(folha: str, n: int, olhos: tuple[int, int], janela: int) -> Image.Image:
    """O retrato de 256x256: olhos em ALTURA, sem passar do corte de baixo do busto nem cortar o alto."""
    c = celula(folha, n)
    a = c.getchannel('A').point(lambda v: 0 if v < 28 else 255 if v >= 246 else round((v - 28) * 255 / 218))    # tira a névoa da borda
    c.putalpha(a)
    caixa = a.point(lambda v: 255 * (v > 40)).getbbox()
    if not caixa:
        raise ValueError(f'a célula {n} está vazia')
    x, y = olhos
    fim = caixa[3] - 3
    topo = min(max(-20, min(y - round(ALTURA * janela), caixa[1] - 5)), fim - janela)
    um, outro = sorted((caixa[0] - 3, caixa[2] + 3 - janela))
    z = Image.new('RGBA', (janela, janela), (0, 0, 0, 0))
    z.paste(c, (-min(max(x - janela // 2, um), outro), -topo))
    return z.convert('RGBa').resize((LADO, LADO), Image.LANCZOS).convert('RGBA')    # alfa pré-multiplicado: sem franja


def main() -> None:
    p = argparse.ArgumentParser(description='Faz ou refaz um retrato em 3D.')
    s = p.add_subparsers(dest='acao', required=True)
    m = s.add_parser('montar', help='a referência, o estilo e o pedido por preencher')
    m.add_argument('pasta')
    m.add_argument('--figura', required=True, help='o desenho de pixel da pessoa')
    m.add_argument('--estilo', required=True, action='append', help='um retrato que já está no tema; repita, até seis')
    c = s.add_parser('cortar', help='sem --olhos, grava a régua; com eles, o retrato')
    c.add_argument('folha')
    c.add_argument('--celula', type=int, default=1, choices=range(1, 7), help='1 a 6, na ordem de leitura (padrão: 1)')
    c.add_argument('--olhos', metavar='X,Y', help='o meio entre os olhos, na célula')
    g = c.add_mutually_exclusive_group()
    g.add_argument('--distancia', type=float, help='entre os olhos, em px: iguala o tamanho da cabeça')
    g.add_argument('--janela', type=int, help='o lado do recorte, no lugar da distância: criatura, ou objeto que não coube')
    c.add_argument('--saida', help='<chave>.webp')
    a = p.parse_args()
    try:
        if a.acao == 'montar':
            montar(a.pasta, a.figura, a.estilo)
            print(f'{a.pasta}: ref.png, estilo.png e pedido.txt; preencha o que está entre << e >>')
        elif not a.olhos:
            print(regua(a.folha, a.celula))
        else:
            if not a.saida or not (a.distancia or a.janela):
                raise ValueError('com --olhos vão também --saida e --distancia (ou --janela)')
            x, y = (int(v) for v in a.olhos.split(','))
            janela = a.janela or round(min(MAIOR, max(MENOR, JANELA * a.distancia / DISTANCIA)))
            cortar(a.folha, a.celula, (x, y), janela).save(a.saida, 'WEBP', quality=88, method=6)
            print(f'{a.saida}: {os.path.getsize(a.saida)} bytes, janela de {janela} px')
    except (ValueError, OSError) as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main()

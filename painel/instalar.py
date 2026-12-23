"""`bin/estudio instalar`: faz da cópia limpa do estúdio um estúdio, com cinco perguntas.

Diz antes tudo o que vai mudar e só escreve depois da quinta resposta. Na pasta do estúdio nascem `estudio/estudio.toml`,
`estudio/trello.toml`, `estudio/decisoes.md` e `estudio/base/`. Fora dela, só atalhos novos em `~/.claude/skills`, pelo `bin/estudio skills
instalar`, que nunca troca o que já existe. No fim abre o painel e lista o que está pronto e o que falta na máquina.

    bin/estudio instalar [--nome N] [--dono D] [--sigla S] [--jogo "Nome (SIG)"] [--trello sim|depois]
                         [--sem-skills] [--sem-painel]
    bin/estudio instalar --conferir         só a lista do que está pronto e do que falta

Toda pergunta tem um argumento: com os cinco, nada é perguntado, e um agente de qualquer programa instala sozinho. Sem o
Claude Code na máquina, as skills são puladas, com aviso; o resto é igual. Pasta que já tem o `estudio/estudio.toml` já é um estúdio: recusa sem escrever nada. Nenhum passo pede, lê ou grava uma
senha, uma chave ou um token, e nada é baixado. Só a biblioteca padrão.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import unicodedata
import webbrowser

import config
import sistema

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(RAIZ, 'estudio')
BIN = [sys.executable, os.path.join(RAIZ, 'painel', 'comando.py')] if sistema.WINDOWS else [os.path.join(RAIZ, 'bin', 'estudio')]
SKILLS = ('estudio', 'tarefa', 'game-request', 'base-de-conhecimento')
# O estudio/trello.toml de um estúdio novo: só o cabeçalho, que diz à sessão do Claude o formato e como se monta um identificador
TRELLO = '''# Os ids das listas e das etiquetas de cada board do Trello. Ninguém os digita: quem os grava é a sessão do Claude, ao ler o board.
# O endereço e o id de cada board ficam em estudio.toml. Tudo junto: bin/estudio config board.<CHAVE>
#
# O conector do Trello pede o identificador completo (ARI). Aqui fica só o final; o ARI se monta assim:
#   board:    ari:cloud:trello::board/workspace/<workspace>/<id>
#   lista:    ari:cloud:trello::list/workspace/<workspace>/<id>
#   etiqueta: ari:cloud:trello::label/workspace/<workspace>/<id>
#   card:     ari:cloud:trello::card/workspace/<workspace>/<id>
#
# Um bloco por board, com todas as listas e etiquetas dele (os nomes: skills/estudio/references/trello.md):
#   [[board]]
#   chave = "ABC"
#   [board.listas]
#   "Em produção" = "<id>"
#   [board.etiquetas]
#   "Tipo: Bug" = "<id>"

workspace = ""
'''
LIGACOES = {'e', 'a', 'o', 'as', 'os', 'de', 'da', 'do', 'das', 'dos', 'na', 'no', 'nas', 'nos', 'em', 'the', 'of', 'and'}
RX_JOGO = re.compile(r'(.+?)\s*\(([^()]+)\)')


class Recusa(Exception):
    """O instalador parou, e o motivo."""


# ------------------------------------------------------------------ as cinco respostas
def nome_limpo(texto: str) -> str:
    texto = ' '.join(texto.split())
    if len(texto) > 60 or any(unicodedata.category(c) == 'Cc' for c in texto):
        raise ValueError('use até 60 letras')
    return texto


def a_sigla(texto: str) -> str:
    texto = texto.strip().upper()
    if not config.RX_CHAVE.fullmatch(texto) or texto == config.INTERNA:
        raise ValueError(f'use de 2 a 10 letras e números sem acento, começando por letra, e não {config.INTERNA}')
    return texto


def sigla_de(nome: str) -> str:
    """Uma sigla para `nome`: as iniciais, com três palavras ou mais; senão, as três primeiras letras. '' se não der."""
    puro = unicodedata.normalize('NFKD', nome).encode('ascii', 'ignore').decode()
    palavras = [p for p in re.findall(r'[A-Za-z0-9]+', puro) if p.lower() not in LIGACOES]
    try:
        return a_sigla((''.join(p[0] for p in palavras) if len(palavras) > 2 else ''.join(palavras)[:3])[:10])
    except ValueError:
        return ''


def jogo_de(texto: str, da_casa: str) -> tuple[str, str] | None:
    """(nome, sigla) do primeiro jogo; None se ele pulou. "Farol de Papel (FAR)" traz a sigla escolhida."""
    texto = nome_limpo(texto)
    if not texto:
        return None
    m = RX_JOGO.fullmatch(texto)
    nome, sigla = (m.group(1), a_sigla(m.group(2))) if m else (texto, sigla_de(texto))
    if not sigla:
        raise ValueError(f'escolha a sigla dos cards dele: {nome} (ABC)')
    if sigla == da_casa:
        raise ValueError(f'{sigla} já é a sigla da casa; escolha outra para o jogo: {nome} (ABC)')
    return nome, sigla


def sim_ou_depois(texto: str) -> bool:
    t = texto.strip().lower()
    if t in ('', 'depois', 'd', 'não', 'nao', 'n', 'no', 'later'):
        return False
    if t in ('sim', 's', 'yes', 'y'):
        return True
    raise ValueError('responda sim ou depois')


def perguntar(dada, texto: str, ler):
    """A resposta `dada` na linha de comando, ou a pergunta, repetida até valer."""
    if dada is not None:
        try:
            return ler(dada)
        except ValueError as exc:
            raise Recusa(f'"{dada}" não serve: {exc}. Nada mudou.') from exc
    while True:
        try:
            return ler(input(texto))
        except ValueError as exc:
            print(f'   {exc}')


def respostas(a) -> dict:
    est, dono = config.CAMPOS['estudio'], config.CAMPOS['dono']
    nome = perguntar(a.nome, f'1. O nome do estúdio (Enter: {est["nome"][0]}): ', nome_limpo) or est['nome'][0]
    quem = perguntar(a.dono, f'2. O seu nome (Enter: {dono["nome"][0]}): ', nome_limpo) or dono['nome'][0]
    sugerida = sigla_de(nome) or est['sigla'][0]
    sigla = perguntar(a.sigla, f'3. A sigla da casa, o começo dos cards do próprio estúdio (Enter: {sugerida}): ',
                      lambda t: a_sigla(t.strip() or sugerida))
    jogo = perguntar(a.jogo, '4. O primeiro jogo (Enter pula; para escolher a sigla dos cards dele: Nome do Jogo (ABC)): ',
                     lambda t: jogo_de(t, sigla))
    trello = perguntar(a.trello, '5. Usar o Trello agora? (sim, ou Enter para depois): ', sim_ou_depois)
    return {'nome': nome, 'dono': quem, 'sigla': sigla, 'jogo': jogo, 'trello': trello}


# ------------------------------------------------------------------ os arquivos da casa
def texto_do_estudio(r: dict) -> str:
    """O estudio.toml: a casa, o primeiro jogo e os boards. O que ficou para depois vai comentado, com o lugar de cada coisa."""
    t = lambda v: json.dumps(v, ensure_ascii=False)              # a string do JSON é uma string do TOML
    bloco = lambda linhas, vale: '\n'.join(x if vale else '# ' + x for x in linhas)
    nome, chave = r['jogo'] or ('Nome do Jogo', 'ABC')
    jogo = ['[[jogo]]', f'chave = {t(chave)}', f'nome = {t(nome)}',
            'repo = ""                  # a pasta do jogo nesta máquina, com o caminho inteiro',
            'engine = ""                # ex.: "Godot 4.7"',
            'estagio = "Conceito"       # em que ponto ele está: os oito nomes estão em estudio/estagios.md',
            'marco = ""                 # o que você quer pronto agora, ex.: "Demo"',
            'produtor = "mina"          # quem lidera o jogo: mina, jonathan ou quincey; um para cada jogo',
            'cor = "#5ad1c8"            # a cor do time na tela; sem uma capa, o painel desenha uma com ela']
    board = lambda ch: ['[[board]]', f'chave = {t(ch)}', 'url = ""                   # o endereço do board no Trello',
                        'id = ""                    # quem preenche é a sessão do Claude, ao ler o board']
    return f'''# O que é só deste estúdio. A equipe, as rotinas e as etapas são o padrão e estão em organograma.toml.
# Todos os campos que cabem aqui: CAMPOS, no alto de painel/config.py. Para ver como ficou: bin/estudio config

[estudio]
nome = {t(r["nome"])}
sigla = {t(r["sigla"])}

[dono]
nome = {t(r["dono"])}

# Um bloco destes por jogo; só a chave e o nome são obrigatórios. Mais um jogo: copie o bloco e troque a chave (o começo dos cards dele) e o produtor.
{bloco(jogo, r["jogo"])}

# Os boards do Trello: o da casa e um por jogo, com a mesma chave.
{bloco(board(r["sigla"]), r["trello"])}

{bloco(board(chave), r["trello"] and r["jogo"])}
'''


def texto_das_decisoes(modelo: str, r: dict) -> str:
    """O modelo de decisões com "Esta casa" preenchida, sem o comentário de instruções e sem a linha que não se aplica."""
    na_tabela = lambda v: v.replace('|', '\\|')
    nome, chave = r['jogo'] or ('', '')
    trocas = {'<nome do estúdio>': na_tabela(r['nome']), '<nome do dono>': na_tabela(r['dono']), '<pasta do estúdio>': RAIZ,
              '<caminho do Python 3.11 ou mais novo>': sys.executable, '<as que o dono ligou, ou "nenhuma">': 'nenhuma',
              '<nome do jogo>': na_tabela(nome), '| <SIGLA> |': f'| {chave} |', '`<pasta do jogo>`': 'a definir',
              '<SIGLA DA CASA>': r['sigla']}
    linhas = [x for x in re.sub(r'<!--.*?-->\n*', '', modelo, count=1, flags=re.S).splitlines()
              if r['jogo'] or '<nome do jogo>' not in x]
    return re.sub('|'.join(map(re.escape, trocas)), lambda m: trocas[m.group(0)], '\n'.join(linhas) + '\n')


def escrever(r: dict) -> list[str]:
    """Os arquivos da casa, sem passar por cima de nenhum; o estudio.toml por último, que é ele que diz "instalado"."""
    feito = []
    with open(os.path.join(RAIZ, 'templates', 'decisoes.md'), encoding='utf-8') as fh:
        decisoes = texto_das_decisoes(fh.read(), r)
    for nome, texto in (('decisoes.md', decisoes), ('trello.toml', TRELLO)):
        destino = os.path.join(HOME, nome)
        if os.path.lexists(destino):
            feito.append(f'estudio/{nome} já existia: ficou como estava')
            continue
        with open(destino, 'x', encoding='utf-8') as fh:
            fh.write(texto)
        feito.append(f'estudio/{nome} criado')
    destino = os.path.join(HOME, 'base')
    if os.path.lexists(destino):
        feito.append('estudio/base/ já existia: ficou como estava')
    else:
        shutil.copytree(os.path.join(RAIZ, 'templates', 'base'), destino)
        feito.append('estudio/base/ criada, em branco')
    destino = os.path.join(HOME, 'estudio.toml')
    with open(destino, 'x', encoding='utf-8') as fh:
        fh.write(texto_do_estudio(r))
    try:
        config.carregar(HOME)
    except ValueError as exc:
        os.remove(destino)
        raise Recusa(f'o estudio.toml não ficou válido e foi apagado: {exc}') from exc
    return feito + ['estudio/estudio.toml criado']


# ------------------------------------------------------------------ o que muda e o que falta
def pasta_das_skills() -> str:
    return os.path.join(os.path.expanduser('~'), '.claude', 'skills')


def estado_das_skills() -> dict[str, str]:
    """nome -> 'ligada' (é a deste estúdio), 'nova' (o nome está livre) ou 'ocupada' (é de outro e fica como está)."""
    out = {}
    for nome in SKILLS:
        lugar, daqui = os.path.join(pasta_das_skills(), nome), os.path.join(RAIZ, 'skills', nome)
        out[nome] = ('nova' if not os.path.lexists(lugar) else
                     'ligada' if sistema.alvo_do_atalho(lugar) and os.path.realpath(lugar) == os.path.realpath(daqui) else 'ocupada')
    return out


def tem_claude() -> bool:
    return tem('claude', '/Applications/Claude.app') or os.path.isdir(os.path.dirname(pasta_das_skills()))


def aviso(sem_skills: bool, sem_painel: bool) -> str:
    linhas = ['Instalar o estúdio: cinco perguntas. Nada é escrito antes da quinta resposta; Ctrl-C sai sem mudar nada.',
              '', f'O que nasce nesta pasta ({RAIZ}):',
              '  estudio/estudio.toml   o nome, a sigla, os jogos e os boards',
              '  estudio/trello.toml    os ids do Trello, vazio: quem preenche é o Claude',
              '  estudio/decisoes.md    as suas decisões, para você ir preenchendo',
              '  estudio/base/          a base de conhecimento, em branco']
    if not sem_painel:
        linhas.append('  estudio/dados/         os dados do painel, que abre no fim')
    linhas += ['', 'O que muda fora desta pasta:']
    if sem_skills:
        linhas.append('  nada' + ('' if tem_claude() else ': o Claude Code não está nesta máquina, e as skills são só dele'))
    else:
        diz = {'nova': 'atalho novo', 'ligada': 'já é a deste estúdio',
               'ocupada': 'já existe outra com este nome; ela fica como está, e a daqui não é ligada'}
        linhas += [f'  {os.path.join(pasta_das_skills(), nome)}: {diz[e]}' for nome, e in estado_das_skills().items()]
    return '\n'.join(linhas + ['', 'A configuração do Claude Code não muda. Nada é baixado, e nenhuma senha ou chave é pedida.', ''])


def tem(*lugares: str) -> bool:
    return any(shutil.which(x) or os.path.exists(x) for x in lugares)


def lista() -> list[tuple[str, str, str]]:
    """(pronto, falta ou confira; o quê; o que deixa de funcionar e o que fazer). "confira": não dá para saber daqui."""
    def item(ok, nome, sem, com=''):
        return ('confira' if ok and com else 'pronto' if ok else 'falta', nome, com if ok else sem)
    chrome = os.environ.get('CAPTURA_CHROME') or '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    instalado = os.path.isfile(os.path.join(HOME, 'estudio.toml'))
    ligar = 'bin/estudio skills instalar' if instalado else 'quem as liga é o bin/estudio instalar'
    skills = estado_das_skills()
    livres, ocupadas = ([n for n, e in skills.items() if e == qual] for qual in ('nova', 'ocupada'))
    sem_skill = ' '.join(([f'não ligadas: {", ".join(livres)}. O estúdio não opera sem elas: {ligar}.'] if livres else []) +
                         ([f'{", ".join(ocupadas)}: já havia outra com o mesmo nome, e é ela que o Claude vai usar. Para usar a daqui, tire '
                           'você a outra de ~/.claude/skills e rode bin/estudio skills instalar.'] if ocupadas else []))
    com_board = instalado and any(b['url'] for b in config.carregar(HOME)['boards'])
    return [
        item(True, f'Python {sys.version_info.major}.{sys.version_info.minor}', ''),
        item(tem('claude', '/Applications/Claude.app'), 'Claude Code',
             'sem ele o painel, o exemplo e o bin/estudio funcionam, mas as skills e os ganchos, que mostram o trabalho ao vivo, não. '
             'Instale o app do Claude e entre com a sua conta, ou use outro programa: AGENTE-DE-FORA.md'),
        item(not sem_skill, 'as quatro skills', sem_skill if tem_claude() else 'puladas, porque são do Claude Code. Com ele instalado: bin/estudio skills instalar'),
        item(tem('codex'), 'Codex', 'sem ele a Arte não roda; as outras salas, sim. Instale o Codex e entre com a sua conta: codex login',
             'está instalado; sem a sua conta a Arte não roda. Para entrar: codex login'),
        item(com_board, 'Trello', 'sem ele não há cards, e o painel abre sem trabalho. O passo a passo está em "O que você preenche", no README.pt-BR.md.',
             'os boards estão no estudio.toml; veja no Claude se o conector do Trello está ligado.'),
        item(tem('node') and tem(chrome), 'Node e Chrome',
             'sem os dois, bin/estudio captura não fotografa o painel; o resto funciona. Instale o Node 22 ou mais novo e o Google Chrome.'),
        item(tem('gh'), 'gh, do GitHub', 'sem ele o estúdio não vê se os testes de cada jogo passaram no GitHub; o resto funciona. Instale o '
             'gh e entre com a sua conta: gh auth login', 'está instalado; sem a sua conta o estúdio não vê os testes dos jogos no GitHub. '
             'Para entrar: gh auth login'),
    ]


def texto_da_lista() -> str:
    return '\n'.join(f'  {estado:<8} {nome}' + (f': {resto}' if resto else '') for estado, nome, resto in lista())


# ------------------------------------------------------------------ o painel
def porta_livre(porta: int) -> int:
    for p in range(porta, porta + 20):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(('127.0.0.1', p)):
                return p
    raise Recusa(f'o estúdio está instalado, mas as portas de {porta} a {porta + 19} estão ocupadas e o painel não abriu')


def abrir_painel() -> str:
    """Sobe o painel e o abre no navegador; devolve o endereço."""
    pedida = int(os.environ.get('EMPRESA_PORTA') or 8765)
    porta = porta_livre(pedida)
    if porta != pedida:
        print(f'  a porta {pedida} já tem outro programa nesta máquina: este painel abre na {porta}. Para abri-lo de novo: '
              f'EMPRESA_PORTA={porta} bin/estudio painel start')
    r = subprocess.run([*BIN, 'painel', 'start'], env=os.environ | {'EMPRESA_PORTA': str(porta)}, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise Recusa('o estúdio está instalado, mas o painel não abriu; o motivo está acima. Para tentar de novo: bin/estudio painel start')
    url = f'http://127.0.0.1:{porta}'
    webbrowser.open(url)
    return url


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio instalar', description='Faz desta cópia um estúdio, com cinco perguntas.')
    p.add_argument('--nome', help='o nome do estúdio')
    p.add_argument('--dono', help='o seu nome')
    p.add_argument('--sigla', help='a sigla da casa')
    p.add_argument('--jogo', help='o primeiro jogo, ex.: "Nome do Jogo (ABC)"; vazio pula')
    p.add_argument('--trello', help='sim ou depois')
    p.add_argument('--sem-skills', action='store_true', help='não liga as skills: nada muda fora desta pasta')
    p.add_argument('--sem-painel', action='store_true', help='não abre o painel no fim')
    p.add_argument('--conferir', action='store_true', help='só mostra o que está pronto e o que falta')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)                   # as linhas daqui e as dos comandos que ele chama, na ordem
    instalado = os.path.join(HOME, 'estudio.toml')
    try:
        if a.conferir:
            print(texto_da_lista())
            return 0
        if os.path.lexists(instalado):
            raise Recusa('esta pasta já é um estúdio instalado: tem o estudio/estudio.toml. Nada mudou. '
                         'Para ver o que falta: bin/estudio instalar --conferir')
        falta = [x for x in ('templates/decisoes.md', 'templates/base/index.md') if not os.path.isfile(os.path.join(RAIZ, x))]
        if falta:
            raise Recusa(f'a cópia está incompleta: falta {" e ".join(falta)}. Nada mudou.')
        a.sem_skills = a.sem_skills or not tem_claude()
        print(aviso(a.sem_skills, a.sem_painel))
        r = respostas(a)
        print('\nInstalando:')
        for linha in escrever(r):
            print(f'  {linha}')
        if r['jogo']:
            print(f'  os cards de {r["jogo"][0]} começam por {r["jogo"][1]}; para trocar, mude a chave no estudio.toml antes de criar o board')
        if not a.sem_skills:
            subprocess.run([*BIN, 'skills', 'instalar'], stdin=subprocess.DEVNULL)      # a que não ligou, ele diz, e a lista repete
        url = '' if a.sem_painel else abrir_painel()
        print(f'\nO que está pronto e o que falta nesta máquina:\n{texto_da_lista()}\n')
        print((f'O painel está em {url}. ' if url else '') + 'Para ver um estúdio cheio, inventado: bin/estudio exemplo. O que preencher está no README.pt-BR.md.')
        return 0
    except (EOFError, KeyboardInterrupt):
        print('\nParei no meio. Para ver o que falta: bin/estudio instalar --conferir' if os.path.exists(instalado) else
              '\nSaí antes de instalar. Sem ninguém para responder, passe as cinco respostas: --nome, --dono, --sigla, --jogo e --trello.',
              file=sys.stderr)
    except (Recusa, OSError, ValueError) as exc:
        print(f'instalar: {exc}', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

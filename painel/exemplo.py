"""O estúdio de exemplo: `bin/estudio exemplo [--porta N]` abre o painel com um estúdio inventado e gente
trabalhando, sem conta nenhuma. É para ver o painel antes de ter Trello, jogos ou cards.

O inventado mora em estudio/exemplo/: a casa (estudio.toml), os cards de cada board (boards/<CHAVE>.json, no formato
compacto de jogos.py) e as capas (arte/jogos/). A equipe e o tema são os do pacote. Tudo se junta numa pasta temporária,
que é a casa do servidor: nada de estudio/dados é lido nem gravado, nem as sessões do Claude Code. Ctrl-C fecha o
servidor e apaga a pasta.

As pessoas trabalham por eventos do CONTRATO-DE-EVENTOS.md, os que o gancho gravaria. Só a biblioteca padrão.
"""

import argparse
import http.client
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import casa  # noqa: E402
import empresa  # noqa: E402
import jogos  # noqa: E402
import sistema  # noqa: E402
from motor import Org  # noqa: E402

ESTUDIO = os.path.join(os.path.dirname(AQUI), 'estudio')
EXEMPLO = os.path.join(ESTUDIO, 'exemplo')
PORTAS = range(8766, 8786)            # sem --porta, a primeira livre; a 8765 é a do painel da casa
PAUSA = 2.0                           # s entre uma atividade e a seguinte, de qualquer pessoa
RONDA = 20 * 60                       # s entre as rondas: sem elas, o painel avisa que a operação parou
ABERTO_HA = 40 * 60                   # s: ao abrir, o estúdio já trabalha há este tempo
SINAIS = (signal.SIGINT, *sistema.SINAIS_DE_SAIDA)

GERENTE = 'exemplo-gerente'
DO_GERENTE = ['Lendo o que a ronda trouxe', 'Conferindo o que falta para o marco', 'Escolhendo o próximo card de cada jogo']
# Quem trabalha: a descrição do subagente (a rotina, o card e a pessoa, como a delegação pede) e o que ela vai fazendo.
GENTE = [
    ('card FAR-5 (Jekyll)', ['Medindo a força do vento no barco', 'Rodando os testes do barco', 'Ajustando o leme para o vento não vencer',
                             'Comparando a rota com e sem vento']),
    ('card FAR-6 (Christine)', ['Escrevendo a melodia da primeira noite', 'Ouvindo a música junto com o mar',
                                'Baixando o volume do realejo']),
    ('critico FAR-7 r1 (Dupin)', ['Olhando as capturas da neblina', 'Comparando a neblina com a referência',
                                  'Escrevendo o que viu na captura']),
    ('card TRE-3 (Victor)', ['Desenhando a regra dos assentos', 'Testando a regra com vinte passageiros',
                             'Contando quem ficou em pé']),
    ('card TRE-5 (Griffin)', ['Medindo o tempo de cada quadro', 'Juntando os trilhos numa malha só',
                              'Repetindo a medida no trilho mais longo']),
    ('impedimentos TRE-4 (Abraham)', ['Conferindo se o bloqueio ainda vale', 'Lendo o card que segura este',
                                      'Avisando os dois lados do bloqueio']),
    ('card HOR-9 (Lenore)', ['Escrevendo a história da semente de abóbora', 'Relendo os textos em voz alta',
                             'Cortando o que não cabe na etiqueta']),
    ('card-arte HOR-10 (Sibyl)', ['Pintando a folha na luz da Terra', 'Escolhendo as cores da folha',
                                  'Vendo se a folha se lê no tamanho do jogo']),
    ('interno-painel EST-3 (Krempe)', ['Desenhando o quadro de avisos', 'Conferindo o quadro na recepção',
                                       'Acertando o texto do quadro']),
]


def montar(pasta: str):
    """A casa do exemplo em `pasta`. O tema entra por atalhos, com as capas inventadas no lugar das capas da casa."""
    def ligar(de, para, menos):
        os.makedirs(para)
        for nome in os.listdir(de):
            if nome != menos:
                sistema.ligar(os.path.join(de, nome), os.path.join(para, nome))
    shutil.copy(os.path.join(ESTUDIO, 'organograma.toml'), pasta)
    shutil.copy(os.path.join(EXEMPLO, 'estudio.toml'), pasta)
    tema, arte = os.path.join(ESTUDIO, 'tema'), os.path.join(pasta, 'tema', 'arte')
    ligar(tema, os.path.dirname(arte), 'arte')
    ligar(os.path.join(tema, 'arte'), arte, 'jogos')
    sistema.ligar(os.path.join(EXEMPLO, 'arte', 'jogos'), os.path.join(arte, 'jogos'))


class Vida:
    """O que acontece no estúdio de exemplo: cada método grava os eventos na pasta de dados dele."""

    def __init__(self, pasta: str):
        self.pasta, self.dados = pasta, casa.dados_proprios(pasta, {})
        self.org = Org(os.path.join(pasta, 'organograma.toml'), self.dados)
        self.feitas = {}              # quem -> quantas atividades já teve

    def gravar(self, t: float, ev: str, **campos):
        ts = datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='milliseconds')
        empresa.gravar({'ts': ts, 'ev': ev, **campos}, self.dados, dia=datetime.fromtimestamp(t).strftime('%Y-%m-%d'))

    def ferramenta(self, t: float, ev: str, tool: str, **campos):
        chave = self.org.chave_declarada(campos.get('desc'))
        self.gravar(t, ev, sid=GERENTE, tool=tool, cards=[chave] if chave else [], **campos)

    def boards(self, t: float):
        """Os cards de cada board, como o `bin/estudio trello` os entrega ao painel."""
        for chave in self.org.chaves:
            with open(os.path.join(EXEMPLO, 'boards', f'{chave}.json'), encoding='utf-8') as fh:
                retrato = jogos.cards_do_trello(json.load(fh), chave, self.org.rastreador, None, jogos.listas_concluidas(self.pasta))
            jogos.gravar_retrato(self.dados, retrato)
            self.gravar(t, 'empresa', op='jira', issues=retrato['issues'], prefixo=chave, reconciliar=True)

    def abrir(self):
        """O estúdio já aberto: os boards lidos, o Gerente na mesa e cada pessoa no seu card, uma depois da outra."""
        agora = time.time()
        meia_noite = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        comeco = max(agora - ABERTO_HA, meia_noite)
        passo = (agora - comeco) / (len(GENTE) + 2)
        self.boards(comeco)
        self.gravar(comeco, 'SessionStart', sid=GERENTE, origem='startup')
        self.gravar(comeco, 'empresa', op='gerente', sid=GERENTE)
        self.gravar(comeco, 'empresa', op='turno', tipo='abertura', resumo='estúdio de exemplo, tudo aqui é inventado')
        self.agir(comeco, None)
        for i, (desc, _) in enumerate(GENTE):
            t, aid = comeco + passo * (i + 1), f'exemplo-{i}'
            self.ferramenta(t, 'PreToolUse', 'Agent', resumo=f'Delegar: {desc}', desc=desc, subtipo='general-purpose', tuid=aid)
            self.gravar(t, 'SubagentStart', sid=GERENTE, aid=aid, atype='general-purpose')
            self.ferramenta(t, 'PostToolUse', 'Agent', desc=desc, aid_lancado=aid, tuid=aid, **{'async': True})
            self.agir(t, i)
        self.ronda(agora - min(passo, 60))
        for i in range(len(GENTE)):
            self.agir(agora, i)

    def agir(self, t: float, i: int | None):
        """A próxima atividade da pessoa `i` de GENTE, ou do Gerente (None)."""
        frases = DO_GERENTE if i is None else GENTE[i][1]
        n = self.feitas[i] = self.feitas.get(i, -1) + 1
        quem = {} if i is None else {'aid': f'exemplo-{i}', 'atype': 'general-purpose'}
        self.ferramenta(t, 'PreToolUse', 'Bash', resumo=frases[n % len(frases)], **quem)

    def ronda(self, t: float):
        for chave in self.org.chaves:
            self.gravar(t, 'empresa', op='conferido', prefixo=chave)
        self.gravar(t, 'empresa', op='turno', tipo='ronda', resumo='estúdio de exemplo: um card bloqueado, o resto anda')

    def seguir(self, srv: subprocess.Popen):
        """Uma pessoa de cada vez muda o que faz, até o servidor cair ou chegar o Ctrl-C."""
        ronda = time.time()
        while True:
            for i in random.sample([None, *range(len(GENTE))], len(GENTE) + 1):
                time.sleep(PAUSA)
                if srv.poll() is not None:
                    return
                self.agir(time.time(), i)
            if time.time() - ronda >= RONDA:
                ronda = time.time()
                self.ronda(ronda)


def livre(porta: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(('127.0.0.1', porta))
        except (OSError, OverflowError):
            return False
    return True


def servir(pasta: str, porta: int) -> subprocess.Popen:
    """O servidor do painel com a casa em `pasta`. Do ambiente da casa de verdade não passa nada: nem a pasta, nem a base
    de conhecimento, nem a sessão. Em sessão própria, para o Ctrl-C do terminal chegar só a este processo, que o fecha."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(('EMPRESA_', 'KB_', 'CLAUDE'))}
    env.update(EMPRESA_HOME=pasta, EMPRESA_TRANSCRIPTS=os.path.join(pasta, 'sessoes'), EMPRESA_SEM_GH='1',
               KB_DIR=os.path.join(pasta, 'kb'))
    with open(os.path.join(pasta, 'servidor.log'), 'w', encoding='utf-8') as log:
        return subprocess.Popen([sys.executable, os.path.join(AQUI, 'empresa.py'), 'servir', '--porta', str(porta)], env=env,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log, **sistema.solto())


def no_ar(srv: subprocess.Popen, porta: int, prazo: float = 60) -> bool:
    fim = time.monotonic() + prazo
    while srv.poll() is None and time.monotonic() < fim:
        try:
            con = http.client.HTTPConnection('127.0.0.1', porta, timeout=10)
            con.request('GET', '/api/estado')
            if con.getresponse().status == 200:
                return True
        except (OSError, http.client.HTTPException):
            time.sleep(0.2)
        finally:
            con.close()
    return False


def fechar(srv: subprocess.Popen | None, pasta: str | None):
    for s in SINAIS:                       # um segundo Ctrl-C não deixa a limpeza pela metade
        signal.signal(s, signal.SIG_IGN)
    if srv is not None:
        srv.terminate()
        try:
            srv.wait(10)
        except subprocess.TimeoutExpired:
            srv.kill()
            srv.wait()
    if pasta:
        shutil.rmtree(pasta)               # os atalhos do tema saem; o que eles apontam fica


def parar(*_):
    raise KeyboardInterrupt


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog='bin/estudio exemplo', description='Abre o painel com um estúdio inventado. Ctrl-C fecha e apaga tudo.')
    ap.add_argument('--porta', type=int, help=f'a porta do painel (sem ela, a primeira livre a partir da {PORTAS[0]})')
    a = ap.parse_args(argv)
    porta = next((p for p in ([a.porta] if a.porta is not None else PORTAS) if p > 0 and livre(p)), None)
    if porta is None:
        print(f'exemplo: a porta {a.porta} não serve ou está ocupada; escolha outra com --porta' if a.porta is not None else
              f'exemplo: nenhuma porta livre de {PORTAS[0]} a {PORTAS[-1]}; escolha outra com --porta', file=sys.stderr)
        return 2
    for s in SINAIS:
        signal.signal(s, parar)
    srv = pasta = None
    try:
        pasta = tempfile.mkdtemp(prefix='estudio-exemplo-')
        montar(pasta)
        vida = Vida(pasta)
        vida.abrir()
        srv = servir(pasta, porta)
        if no_ar(srv, porta):
            print(f'O estúdio de exemplo está aberto: http://127.0.0.1:{porta}\n'
                  'Os jogos, os cards e o trabalho são inventados. Ctrl-C fecha e apaga tudo.', flush=True)
            vida.seguir(srv)
        with open(os.path.join(pasta, 'servidor.log'), encoding='utf-8', errors='replace') as fh:
            print('exemplo: o painel parou.\n' + fh.read()[-2000:], file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        fechar(srv, pasta)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

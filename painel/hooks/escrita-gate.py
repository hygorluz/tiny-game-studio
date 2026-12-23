#!/usr/bin/env python3
"""PreToolUse (Bash, o terminal do app, Write e Edit, as escritas e as leituras de card do conector do Trello): o Gerente não
escreve, não lê nem executa, despacha.

Regra do estúdio (2026-12-21): toda escrita no Trello (criar, mover, comentar, etiquetar, arquivar) e toda
anotação de card no painel que nasce de uma decisão da casa ou do Gerente é de uma rotina de setor. A sessão marcada
como Gerente no painel (`bin/estudio status --json` -> `gerente.sid`) manda o texto exato à rotina, e a rotina escreve
e confere. Este gancho recusa, quando a chamada vem da própria sessão do Gerente:

- as ferramentas de escrita do conector do Trello (`trelloWriteCard`, `trelloWriteList`, `trelloWriteBoard`,
  `trelloWriteChecklist`, de qualquer servidor MCP);
- no Bash, os subcomandos de escrita do CLI (`card`, `nota`, `arquivar`, `nova`), chamados como `bin/estudio <sub>`,
  `$E <sub>` ou `painel/empresa.py <sub>` na posição de comando.

Ler card e status também é de um setor: a sessão do Gerente só delega. Dela, recusa também:

- `trelloReadCard`, `trelloReadList`, `trelloReadBoard`, `trelloReadChecklist` e `trelloSearch`;
- no Bash, `status`, `jogos` (e o CLI sem argumento, que é a mesma visão), `impedimentos`, `relatorio` e a leitura da
  `retomada` (gravar e limpar passam), e a mesma leitura pela API do painel com o curl (`/api/estado`, `/api/consumo`,
  `/api/relatorio`, `/api/passagem`, `/api/sessao`). Texto entre aspas e corpo de heredoc não contam como comando.

Executar também é de um setor: recusa Write, Edit e NotebookEdit em arquivo do estúdio e dos jogos, o comando que
grava, copia, move ou apaga arquivo nessas pastas e o que roda programa que produz ou mede algo. O que conta como cada coisa
está em `painel/execucao.py`; na dúvida, passa.

O comando dado pelo terminal do app (`mcp__terminal__run_in_terminal`) tem a mesma decisão do Bash.

A recusa diz a rotina que faz no lugar (`[escrita]`, `[leitura]` e `[execucao]` do organograma: a do estúdio, a dos
jogos), com o modelo e o esforço de `bin/estudio delegacao`.

Deixa passar: o subagente (o evento dele traz `agent_id`, mesmo com o `session_id` do Gerente), qualquer outra sessão e
o que o Gerente usa para delegar (`delegacao`, `painel`, `turno`, `gerente`, `trava`...). Sem painel no ar, sem Gerente
marcado, sem a seção no organograma, ou com qualquer erro, deixa passar: o gancho nunca derruba a sessão.

Recusa = código de saída 2 com o motivo na saída de erro (o contrato do PreToolUse do Claude Code).
Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/), EMPRESA_CONFIG (padrão: <EMPRESA_HOME>/organograma.toml),
EMPRESA_PORTA (padrão 8765; a consulta ao painel desiste em 6 s: com 1 s, a máquina carregada soltava o Gerente).
"""

import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.dirname(AQUI)))
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')
PORTA = os.environ.get('EMPRESA_PORTA', '8765')
# só espera quem já bateu numa escrita ou leitura e não é subagente; abaixo dos 10 s que o settings.json dá ao gancho
ESPERA = 6.0

RX_TRELLO = re.compile(r'(?:^|__)trelloWrite(Card|List|Board|Checklist)$')
RX_TRELLO_LER = re.compile(r'(?:^|__)trello(?:Read(?:Card|List|Board|Checklist)|Search)$')
FERRAMENTAS_DE_ARQUIVO = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
RODAM_COMANDO = ('Bash', 'mcp__terminal__run_in_terminal')
SUBCOMANDOS = ('card', 'nota', 'arquivar', 'nova')
LEITURAS = ('status', 'jogos', 'impedimentos', 'relatorio', 'retomada')
# na posição de comando: começo, depois de ; & | ( ou de $(, de do/then/else/time/env/nohup/exec/command e de
# atribuições VAR=valor (com aspas ou sem); o programa é o CLI do estúdio
POSICAO = (r'(?:^|[;&|(\n]|\$\()\s*'
           r'(?:(?:do|then|else|if|elif|while|until|!|\{|time|env|nohup|exec|command|g?timeout\s+\S+)\s+'
           r'|[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|\'[^\']*\'|\S*)\s+)*')
PROGRAMA = r'(?:\S*python3?(?:\.\d+)?\s+(?:-\S+\s+)*\S*empresa\.py|"?\$\{?E\}?|\S*bin/estudio)["\']?'
RX_CLI = re.compile(POSICAO + PROGRAMA + r'\s+(' + '|'.join(SUBCOMANDOS) + r')(?=\s|$|[;&|)])')
RX_CLI_LER = re.compile(POSICAO + PROGRAMA + r'\s+(' + '|'.join(LEITURAS) + r')(?=\s|$|[;&|)])([^;&|\n]*)')
RX_CLI_SO = re.compile(POSICAO + r'(?:"?\$\{?E\}?|["\']?[^\s=;&|"\']*bin/estudio)["\']?[ \t]*(?=$|[;&|)\n>]|\d>)')
RX_API = re.compile(r'\b(?:curl|wget)\b[^;|\n]*?(?:127\.0\.0\.1|localhost)(?::\d+)?/api/'
                    r'(estado|sessao|consumo|passagem|relatorios?(?:\.md)?)\b')
RX_HEREDOC = re.compile(r'(?<!<)<<(?!<)-?\s*(["\']?)(\w+)\1([^\n]*)\n.*?(?:^\s*\2[ \t]*$|\Z)', re.S | re.M)
RX_ASPAS = re.compile(r'\'[^\']*\'|"(?:\\.|[^"\\])*"')
RX_LINK_DO_BOARD = re.compile(r'/b/([^/?#]+)')
RX_CHAVE = re.compile(r'\b([A-Z]{2,5})-(\d+)\b')


def _config():
    """painel/config.py, só quando a decisão precisa dele."""
    sys.path.insert(0, os.path.dirname(AQUI))
    import config
    return config


def carregar(caminho=CONFIG):
    return _config().ler(caminho)


def gerente_do_painel(porta=PORTA, timeout: float = ESPERA) -> str:
    """O session id do Gerente que o painel marcou ('' sem painel, sem Gerente ou sem resposta a tempo)."""
    try:
        import http.client                      # direto em 127.0.0.1, nunca por proxy
        con = http.client.HTTPConnection('127.0.0.1', int(porta), timeout=timeout)
        try:
            con.request('GET', '/api/estado')
            r = con.getresponse()
            if r.status != 200:
                return ''
            g = json.loads(r.read()).get('gerente') or {}
        finally:
            con.close()
        return str(g.get('sid') or '') if isinstance(g, dict) else ''
    except Exception:  # noqa: BLE001 — sem painel, ninguém é Gerente
        return ''


def boards_das_listas(home=HOME) -> dict:
    """{id final da lista ou do board, ou link curto do board: chave do board}, da configuração da casa ({} se não houver)."""
    try:
        boards = _config().carregar(home)['boards']
    except Exception:  # noqa: BLE001
        return {}
    mapa = {}
    for b in boards:
        chave = str(b.get('chave') or '').upper()
        if b.get('id'):
            mapa[str(b['id'])] = chave
        curto = RX_LINK_DO_BOARD.search(str(b.get('url') or ''))
        if curto:
            mapa[curto.group(1)] = chave
        for lid in (b.get('listas') or {}).values():
            mapa[str(lid)] = chave
    return mapa


def chave_do_alvo(tool: str, inp: dict, cmd: str, mapa: dict) -> str:
    """O prefixo do board que a escrita toca ('' quando não dá para saber)."""
    if cmd:
        m = RX_CHAVE.search(cmd[RX_CLI.search(cmd).end():] if RX_CLI.search(cmd) else cmd)
        return m.group(1) if m else ''
    for campo in ('listId', 'boardId', 'idList', 'idBoard'):
        alvo = str(inp.get(campo) or '').rsplit('/', 1)[-1]
        if alvo in mapa:
            return mapa[alvo]
    return ''


def so_comandos(cmd: str) -> str:
    """O comando sem o que é só texto: o corpo dos heredocs e o que está entre aspas com espaço no meio (fica o que
    está dentro de um "$(...)", que roda)."""
    def aspas(m):
        t = m.group(0)
        if t[0] == '"' and '$(' in t:
            return ' ' + t[1:-1] + ' '
        return '""' if re.search(r'\s', t) else t
    return RX_ASPAS.sub(aspas, RX_HEREDOC.sub(lambda m: '< ' + m.group(3) + '\n', cmd))


def leitura_no_comando(cmd: str) -> tuple[str, str] | None:
    """(o que o comando lê, de quem é a leitura quando isso não depende da chave: 'jogos', 'estudio' ou '')."""
    limpo = so_comandos(cmd)
    for m in RX_CLI_LER.finditer(limpo):
        sub, args = m.group(1), m.group(2)
        if sub == 'retomada' and (re.search(r'--texto|--limpar|<', args) or re.match(r'\|(?!\|)', m.group(0))
                                  and limpo[max(0, m.start() - 1):m.start()] != '|'):
            continue                                                       # grava ou limpa o ponto, não lê
        return f'`bin/estudio {sub}`', 'jogos' if sub == 'jogos' else ''
    if RX_CLI_SO.search(limpo):
        return '`bin/estudio` (a visão dos jogos)', 'jogos'
    m = RX_API.search(limpo)
    if m:
        return f'`/api/{m.group(1)}` do painel', 'estudio' if m.group(1) == 'consumo' else ''
    return None


def quem_le(tool: str, inp: dict, cmd: str, mapa: dict, estudio: str) -> str:
    """'estudio', 'jogos' ou '' (as duas): de que board é a leitura, pelos ids e pelas chaves de card que ela cita."""
    achadas = set()
    if not cmd:
        for campo in ('listId', 'boardIdOrUrl'):
            alvo = str(inp.get(campo) or '')
            curto = RX_LINK_DO_BOARD.search(alvo)
            achadas.add(mapa.get(curto.group(1) if curto else alvo.rsplit('/', 1)[-1]))
    texto = cmd or json.dumps(inp).upper()                                 # o link de um card traz a chave em minúsculas
    achadas |= {c for c, _ in RX_CHAVE.findall(texto) if c in {estudio, *mapa.values()}}
    achadas.discard(None)
    if not achadas or (estudio in achadas and len(achadas) > 1):
        return ''
    return 'estudio' if estudio in achadas else 'jogos'


def rotinas_por_board(org: dict, secao: str) -> dict:
    """`[escrita]` ou `[leitura]` do organograma: {'estudio': rotina do board do estúdio, 'jogos': rotina dos boards dos
    jogos, 'chave_estudio': prefixo do board do estúdio}. Vazio se a casa não tem a seção."""
    e = org.get(secao) or {}
    if not e.get('estudio') and not e.get('jogos'):
        return {}
    return {'estudio': str(e.get('estudio') or e.get('jogos')), 'jogos': str(e.get('jogos') or e.get('estudio')),
            'chave_estudio': str(e.get('chave_estudio') or _config().da_casa(HOME)['estudio']['sigla']).upper()}


def _como_despachar(org: dict, rotina: str, alvo: str) -> str:
    sys.path.insert(0, os.path.dirname(AQUI))
    import empresa
    d = empresa.delegacao_de(org, rotina)
    return (f'`{rotina}` (model={d["modelo"]} effort={d["esforco"]}, de `bin/estudio delegacao {rotina}`; '
            f'descrição "{rotina}{alvo}: ...")')


def recusa_da_escrita(org: dict, acao: str, chave: str) -> str | None:
    rotinas = rotinas_por_board(org, 'escrita')
    if not rotinas:
        return None
    if chave and chave == rotinas['chave_estudio']:
        quem = _como_despachar(org, rotinas['estudio'], f' {chave}-nn')
    elif chave:
        quem = _como_despachar(org, rotinas['jogos'], f' {chave}-nn')
    elif rotinas['estudio'] == rotinas['jogos']:
        quem = _como_despachar(org, rotinas['estudio'], ' <CHAVE>')
    else:
        quem = (_como_despachar(org, rotinas['estudio'], f' {rotinas["chave_estudio"]}-nn') + ' para o board do estúdio '
                'e as notas sem jogo, ou ' + _como_despachar(org, rotinas['jogos'], ' <CHAVE>') + ' para os boards dos '
                'jogos')
    return (f'O Gerente não escreve, despacha: {acao} veio da sessão do Gerente. Toda escrita no Trello e toda '
            f'anotação de card no painel é de um setor. Abra a rotina {quem}, com o texto exato a escrever (o card, a '
            f'lista, o comentário, as etiquetas, o campo do painel); ela escreve e confere no Trello e devolve o '
            f'endereço do card.')


def recusa_da_leitura(org: dict, acao: str, onde: str) -> str | None:
    rotinas = rotinas_por_board(org, 'leitura')
    if not rotinas:
        return None
    if onde or rotinas['estudio'] == rotinas['jogos']:
        quem = _como_despachar(org, rotinas[onde or 'estudio'], '')
    else:
        quem = (_como_despachar(org, rotinas['estudio'], '') + ' para o board do estúdio e o que é da casa, ou '
                + _como_despachar(org, rotinas['jogos'], '') + ' para os boards dos jogos')
    dono = (org.get('empresa') or {}).get('ceo') or 'CEO'
    return (f'O Gerente só delega: {acao} veio da sessão do Gerente, e ler card, status, jogos, impedimentos, relatório '
            f'ou consumo é de um setor. Abra a rotina {quem}, com a pergunta do {dono} nas palavras dele; ela lê, confere '
            f'e devolve a resposta pronta para você repassar. Se o comando fazia mais alguma coisa, rode-o de novo sem '
            f'essa parte: `delegacao`, `painel`, `turno`, `gerente` e `trava` seguem livres.')


def recusa_da_execucao(org: dict, acao: str) -> str | None:
    rotinas = rotinas_por_board(org, 'execucao')
    if not rotinas:
        return None
    return (f'O Gerente não executa, delega: {acao} veio da sessão do Gerente. Gravar, copiar, mover ou apagar arquivo do '
            f'estúdio e dos jogos, e rodar programa que produz ou mede algo, é de um setor. Abra a rotina '
            + _como_despachar(org, rotinas['estudio'], f' {rotinas["chave_estudio"]}-nn') + ' para o que é do estúdio, ou '
            + _como_despachar(org, rotinas['jogos'], ' <CHAVE>') + ' para o que é de um jogo, com o pedido do dono nas '
            'palavras dele; roteiro, arte, som e medição têm quem os faça: `bin/estudio delegacao` lista todos. Seguem '
            'livres a memória da sessão, a pasta de rascunho dela, a leitura curta e os comandos de delegar: se o comando '
            'fazia mais alguma coisa, rode-o de novo sem essa parte.')


def execucao_na_chamada(tool: str, inp: dict, cwd: str) -> str | None:
    """O que a chamada executa nas pastas do estúdio e dos jogos; com qualquer erro, None: as outras recusas não dependem disto."""
    try:
        jogos = [j['repo'] for j in _config().da_casa(HOME)['jogo'] if j.get('repo')]
        import execucao
        return execucao.motivo(tool, inp, cwd, os.path.dirname(HOME), jogos)
    except Exception:  # noqa: BLE001
        return None


def decidir(h: dict, org: dict | None = None, gerente=gerente_do_painel, mapa: dict | None = None) -> str | None:
    """None se a chamada pode seguir; senão o texto da recusa. `gerente` é o sid do Gerente ou uma função que o dá."""
    if h.get('hook_event_name') not in (None, '', 'PreToolUse'):
        return None
    if h.get('agent_id'):                       # subagente: é o setor escrevendo ou lendo, mesmo na sessão do Gerente
        return None
    tool, inp = str(h.get('tool_name') or ''), h.get('tool_input')
    if not isinstance(inp, dict):
        return None
    cmd, onde, le, executa = '', '', False, False
    if tool in RODAM_COMANDO:
        cmd = str(inp.get('command') or '')
        m = RX_CLI.search(cmd)
        if m:
            acao = f'`bin/estudio {m.group(1)}` (anotação de card no painel)'
        else:
            leitura = leitura_no_comando(cmd)
            if leitura:
                (acao, onde), le = leitura, True
            else:
                executa = True
    elif tool in FERRAMENTAS_DE_ARQUIVO:
        executa = True
    elif RX_TRELLO.search(tool) or RX_TRELLO_LER.search(tool):
        acao = f'`{tool.rsplit("__", 1)[-1]}`' + (f' `{inp.get("action")}`' if inp.get('action') else '') + ' no Trello'
        le = not RX_TRELLO.search(tool)
    else:
        return None
    if executa:
        acao = execucao_na_chamada(tool, inp, str(h.get('cwd') or ''))
        if not acao:
            return None
    sid = str(h.get('session_id') or '')
    g = gerente() if callable(gerente) else str(gerente or '')
    if not sid or not g or sid != g:
        return None
    org = org if org is not None else carregar()
    if executa:
        return recusa_da_execucao(org, acao)
    mapa = mapa if mapa is not None else boards_das_listas()
    if le:
        estudio = rotinas_por_board(org, 'leitura').get('chave_estudio', '')
        return recusa_da_leitura(org, acao, onde or quem_le(tool, inp, cmd, mapa, estudio))
    return recusa_da_escrita(org, acao, chave_do_alvo(tool, inp, cmd, mapa))


def main() -> int:
    try:
        motivo = decidir(json.loads(sys.stdin.read() or '{}'))
    except Exception:  # noqa: BLE001  (o gancho nunca derruba a sessão)
        return 0
    if motivo:
        print(motivo, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""O que as sessões escrevem, pronto para o painel mostrar: texto limpo, em português e cortado em palavra inteira.

Os eventos guardam o texto da sessão como veio (o último texto do assistente, a descrição de um comando, o erro de uma
ferramenta). Nada aqui muda o evento: só o que o motor publica para a lateral, a ficha e o feed.
"""

from __future__ import annotations

import re

LIMITE_STOP = 320          # quanto do fim do último texto o gancho guarda no Stop (empresa-registrar.py)
LIMITE_SUBAGENTE = 220     # e quanto do começo, no SubagentStop

# ------------------------------------------------------------------ marcação e corte
RX_LINK = re.compile(r'!?\[([^\]]+)\]\([^)\s]*\)')
RX_REGUA = re.compile(r'\|(?:\s*:?-{2,}:?\s*\|)+')                       # a linha |---|---| de uma tabela
RX_MARCADOR = re.compile(r'(^|[.!?:;)]\s+)(?:[-*•>]|#{1,6})\s+')         # item, citação ou título, já numa linha só
RX_ITALICO = re.compile(r'(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])')
RX_TITULO_NO_MEIO = re.compile(r'\s+#{2,6}\s+')                              # "... d0661d0 ## REPROVADO": o título veio na mesma linha
RX_FRASE = re.compile(r'(?<=[.!?…])(?<!\s\d\.)(?<!\s\d\d\.)\s+(?=[^\sa-zà-ÿ])')      # "1. Item": o número da lista não fecha frase


def plural(n: int, um: str, varios: str) -> str:
    """"1 card", "2 cards": o mesmo `plural` da página, para o que o motor escreve no Feed, nos Gargalos e no relatório."""
    return f'{n} {um if n == 1 else varios}'


def limpo(texto: str | None) -> str:
    """O texto sem a marcação (negrito, crase, link, item de lista, título, tabela), numa linha só."""
    t = re.sub(r'(?m)^\s*(?:[-*•>]|#{1,6})\s+', '', str(texto or ''))
    t = RX_LINK.sub(r'\1', ' '.join(t.split()))
    t = RX_ITALICO.sub(r'\1', t.replace('**', '').replace('`', ''))
    t = re.sub(r'\s*(?:(?<=\s)|^)\|(?=\s|$)', ' ', RX_REGUA.sub(' ', t))
    t = ' '.join(t.split())
    return RX_TITULO_NO_MEIO.sub(' · ', RX_MARCADOR.sub(r'\1', t)).strip()


def comeco(texto: str | None, n: int, cortado: bool = False) -> str:
    """As frases inteiras do começo que cabem em n caracteres; nem a primeira cabe: até uma palavra inteira, com "…".
    `cortado`: o texto chegou cortado no fim (o limite do gancho), e a última frase dele não está inteira."""
    t = limpo(texto)
    if len(t) <= n and not cortado:
        return t
    frases = RX_FRASE.split(t)
    if cortado and not re.search(r'[.!?…]$', t):
        frases.pop()
    out = ''
    for f in frases:
        if len(out) + len(f) + 1 > n:
            break
        out = f'{out} {f}'.strip()
    if out:
        return out
    return t[:n].rsplit(' ', 1)[0].rstrip(' ,;:(–—-·') + '…' if ' ' in t[:n] else t[:n]


def fim(texto: str | None, n: int, cortado: bool = False) -> str:
    """As últimas frases inteiras que cabem em n caracteres; nem a última cabe: "…" e daí em diante, de uma palavra
    inteira. `cortado`: o texto chegou cortado no começo (o limite do gancho), talvez no meio de uma palavra."""
    t = limpo(texto)
    if len(t) <= n and not cortado:
        return t
    frases = RX_FRASE.split(t)
    if cortado and len(frases) > 1:
        frases = frases[1:]
        cortado = False
    out = ''
    for f in reversed(frases):
        if len(out) + len(f) + 1 > n or cortado:
            break
        out = f'{f} {out}'.strip()
    if out:
        return out
    ultima = frases[-1]
    trecho = ultima[-n:]
    return '… ' + trecho.split(' ', 1)[-1] if len(ultima) > n or cortado else trecho


# ------------------------------------------------------------------ o que veio em inglês
# Só palavras que uma língua tem e a outra não ("do", "no", "a", "as" existem nas duas e não contam).
PORTUGUES = frozenset('''da das dos de em na nas nos o e os um uma uns umas que não nao para pra com por pelo pela pelos
    pelas ao aos ou se seu sua seus suas já ja mais mas como até ate sem entre sobre foi são ser ter vai onde quem qual
    quais quando depois antes agora cada todos todas tudo só ainda também isso este esta esse essa meu minha ele ela dele
    dela deles delas num numa está estão feito nada ver ler rodar'''.split())
INGLES = frozenset('''the and of to for with in on from is are was were be been by at into onto that this these those it
    its their there not all how what which where when then than after new now against between without within while has
    have had does did will would can could should if or but just only also every any both other another per off out over
    under again still i'll i'm i've we you your his her my our they them let's an'''.split())
# o verbo que abre uma descrição de comando em inglês ("Read card brief", "Check capture lock loop")
VERBOS_INGLES = frozenset('''adapt add adjust alter amend analyze annotate append apply archive ask assemble back bring build call capture
    check clean clear close collect combine commit compare compute confirm convert copy correct count create
    crop cut debug delete deliver detect diff download draft draw drop dump edit enlarge enter extend extract
    fetch fill filter find fix gather generate get give grep identify implement inspect install keep kill launch
    let list load locate lock log look make map mark measure merge move open order outline overlay pack pad
    parse patch pause peek plan point poll post prepare print probe prove pull push put read rebuild recapture
    recheck record recount recover redo redraw refine register release remove rename render renew reorder repeat
    replace replay report rerun reset resolve restart restore resume retry return revert review rewrite run
    sample save scan search see send set show skim sort split stage start stop store summarise summarize survey
    swap switch sync take tell test tidy trace track transfer trigger try tune undo update upload upscale use
    validate verify view wait watch wire write zoom'''.split())
RX_PALAVRA = re.compile(r"[a-zà-ÿ]+(?:['’][a-z]+)?")
RX_CODIGO = re.compile(r'`[^`]*`|"[^"]*"|\S*[/_.=<>$]\S*\w\S*')


def _lingua(texto: str | None) -> int:
    """Quantas palavras só do português a mais que só do inglês (negativo: inglês; 0: sem sinal ou empate). A primeira
    palavra também conta quando é verbo: um da lista inglesa, ou um infinitivo em português ("Listar cards")."""
    ps = RX_PALAVRA.findall(RX_CODIGO.sub(' ', str(texto or '').lower().replace('’', "'")))
    if not ps:
        return 0
    pt = sum(1 for p in ps if p in PORTUGUES or re.search('[ãõçáéíóúâêôà]', p))
    en = sum(1 for p in ps if p in INGLES)
    if ps[0] in VERBOS_INGLES:
        en += 1
    elif re.search('.[aei]r$', ps[0]) and ps[0] not in PORTUGUES:
        pt += 1
    return pt - en


def em_ingles(texto: str | None) -> bool:
    return _lingua(texto) < 0


def portugues(texto: str | None) -> str:
    """O texto, ou nada quando ele veio em inglês."""
    return '' if em_ingles(texto) else str(texto or '')


# o comando, do mais específico para o mais comum: vale a primeira linha que um pedaço dele cumpre
COMANDOS = [
    (r'codex exec\b', 'Chamando o Codex'),
    (r'(\S*python\S*|\S*/py|\$PY)\s.*-m (unittest|pytest)\b|pytest\b', 'Rodando os testes'),
    (r'git\s.*\bpush\b', 'Fazendo push'),
    (r'git\s.*\bmerge\b(?!-)', 'Fazendo merge'),
    (r'git\s.*\bcommit\b', 'Fazendo commit'),
    (r'git\s.*\bworktree (add|remove)\b', 'Arrumando a pasta de trabalho'),
    (r'\S+ trava (pegar|soltar|ver)\b', 'Cuidando das travas da máquina'),
    (r'\S+ painel (start|stop)\b', 'Reiniciando o painel'),
    (r'\S+ (card|retomada|turno|trello)\b(?=.*(--|<<))', 'Anotando no painel'),
    (r'gh\s', 'Consultando o GitHub'),
    (r'\S*[Gg]odot\S*\s', 'Rodando o Godot'),
    (r'(sleep|until|wait)\b', 'Esperando outra tarefa terminar'),
    (r'node\s', 'Rodando um programa em Node'),
    (r'(\S*/)?(python[\d.]*|\$PY)\s', 'Rodando um programa em Python'),
    (r'git\s', 'Lendo o git'),
    (r'(rm|cp|mv|mkdir|touch|tee|chmod|ln|sed -i)\b', 'Mexendo em arquivos'),
    (r'(grep|rg|sed|cat|ls|head|tail|find|wc|jq|awk|diff|stat|file)\b', 'Lendo arquivos'),
]
COMANDOS = [(re.compile(rx), frase) for rx, frase in COMANDOS]
RX_PEDACO = re.compile(r'&&|\|\||[;|(\n]|\bdo\b|\bthen\b')
RX_PREFIXO = re.compile(r'^\s*(?:(?:\w+=(?:"[^"]*"|\'[^\']*\'|\S*)|time|nohup|env|exec|timeout \S+)\s+)*')
COMANDO = 'Rodando um comando no terminal'

FERRAMENTAS = {
    'ToolSearch': 'Procurando uma ferramenta', 'SendMessage': 'Falando com outro agente',
    'SubagentHandback': 'Entregando o relatório', 'SendUserFile': 'Entregando um arquivo',
    'TaskStop': 'Parando uma tarefa em segundo plano', 'Monitor': 'Esperando uma tarefa em segundo plano',
    'TaskOutput': 'Lendo uma tarefa em segundo plano', 'ListAgents': 'Listando os agentes abertos',
    'CronCreate': 'Agendando uma rotina', 'CronList': 'Lendo a agenda de rotinas', 'CronDelete': 'Cancelando um agendamento',
    'TodoWrite': 'Organizando as tarefas', 'EnterWorktree': 'Arrumando a pasta de trabalho',
    'ExitWorktree': 'Arrumando a pasta de trabalho',
}
SERVIDORES = [('trello', 'o Trello'), ('jira', 'o Jira'), ('slack', 'o Slack'), ('pixellab', 'o PixelLab'),
              ('browser', 'o navegador'), ('chrome', 'o navegador'), ('github', 'o GitHub'), ('artifact', 'os artefatos'),
              ('ccd_turn__update_plan', 'Organizando as tarefas'), ('ccd_turn__wrap_up', 'Fechando o turno'),
              ('ccd', 'o app do Claude')]
RX_LEITURA = re.compile(r'read|get|search|list|query|find|fetch|lookup', re.I)


def _comando(cmd: str) -> str:
    pedacos = [RX_PREFIXO.sub('', p) for p in RX_PEDACO.split(cmd or '')]
    for rx, frase in COMANDOS:
        if any(rx.match(p) for p in pedacos):
            return frase
    return COMANDO


def _conector(tool: str, resumo: str) -> str:
    op = tool.split('__')[-1]
    nome = next((n for k, n in SERVIDORES if k in tool.lower()), '')
    if nome[:1].isupper():                       # já é a frase inteira
        return nome
    resto = portugues(resumo.split(f'{op} ', 1)[1]).strip() if f'{op} ' in resumo else ''
    # o serviço vem primeiro: o balão da cena só mostra as primeiras palavras, umas 16 letras
    if nome in ('o Trello', 'o Jira'):
        frase = f'Lendo {nome}' if RX_LEITURA.search(op) else f'N{nome}, escrevendo'
    else:
        frase = f'N{nome or "um conector"}'
    return f'{frase}: {resto}' if resto else frase


def atividade(tool: str | None, resumo: str | None, cmd: str | None = None) -> str:
    """O que a pessoa faz agora, em português. O resumo do gancho passa como veio quando está em português; a descrição
    que a sessão deu ao comando em inglês (ou que não dá para dizer que é português) e o nome técnico da ferramenta
    viram a frase da ferramenta e do comando."""
    tool, resumo = tool or '', str(resumo or '').strip()
    if tool == 'Bash':
        cru = not resumo or (cmd and str(cmd).startswith(resumo[:60]))      # comando sem descrição
        return limpo(resumo) if _lingua(resumo) > 0 and not cru else _comando(cmd or '')
    if tool.startswith('mcp__'):
        return _conector(tool, resumo)
    if tool in FERRAMENTAS:
        return FERRAMENTAS[tool]
    if not resumo or resumo == tool:
        return f'Usando {tool}' if tool else 'Trabalhando'
    if tool in ('Agent', 'Task'):
        return resumo if not em_ingles(resumo.split(': ', 1)[-1]) else 'Delegando a um subagente'
    if tool == 'WebSearch':
        return resumo if _lingua(resumo.replace('"', '').split(' ', 1)[-1]) > 0 else 'Pesquisando na internet'
    if tool == 'Skill':
        nome, resto = ' '.join(resumo.split()[:2]), ' '.join(resumo.split()[2:])
        return resumo if not em_ingles(resto) else nome
    return resumo


def subagente(descricao: str | None) -> str:
    """O nome do que o subagente faz: a descrição que o lançou, ou "subagente" quando ela não veio ou está em inglês."""
    d = str(descricao or '').strip()
    return d if d and d not in ('general-purpose', 'claude', 'Explore', 'Plan') and not em_ingles(d) else 'subagente'


# ------------------------------------------------------------------ o trabalho em palavras de gente
# A descrição que lança um subagente é para o gancho: a rotina, a chave, a hora, um "card XXX a abrir" já cumprido e quem
# faz, entre parênteses. Quem lê o painel já vê a pessoa e o card ao lado: o que falta dizer é o que ela faz.
# A chave que não está aqui vale pela parte antes do hífen ("interno-painel" é "interno").
ROTINAS = {
    'abertura': 'Abertura', 'balance': 'Balance', 'build': 'Build', 'candidata': 'Candidata a versão', 'card': 'Trabalho no card',
    'card-arte': 'Arte', 'comunicacao': 'Comunicação', 'conhecimento': 'Base de conhecimento', 'consulta': 'Consulta',
    'critico': 'Crítico cego', 'emergencia': 'Emergência', 'entrada': 'Leitura dos quadros', 'fechamento': 'Fechamento',
    'feedback': 'Ronda do feedback', 'flow': 'Seguir o fluxo', 'gerente': 'Gerente', 'horas': 'Horas',
    'impedimentos': 'Ronda dos impedimentos', 'interno': 'Tarefa interna', 'lideranca': 'Coordenação', 'marco': 'Fechamento do marco',
    'mecanico': 'Tarefa mecânica', 'mensageira': 'Mensagens', 'metas': 'Metas', 'operacao': 'Ronda do quadro do estúdio',
    'outros': 'Outros', 'piloto': 'Piloto', 'registro': 'Registro nos quadros', 'reprovacoes': 'Reprovações', 'revisao': 'Revisão de PR',
    'revisar-time': 'Revisão do time', 'revisor': 'Revisão', 'rh': 'RH', 'rh-grau': 'Grau dos cards', 'rh-vaga': 'Vagas',
    'ronda': 'Ronda dos cards', 'seguranca': 'Segurança', 'sessao': 'Suas sessões', 'suite': 'Suíte de testes',
}
ESPECIFICO = {'integracoes': 'integrações'}               # a chave da rotina não tem acento; a tela tem
EXECUTA = ('card', 'interno', 'mecanico', 'emergencia')      # quem faz o card: o título dele já diz o trabalho


def nome_da_rotina(rotina: str | None) -> str:
    chave = str(rotina or '')
    while chave not in ROTINAS and '-' in chave:
        chave = chave.rsplit('-', 1)[0]
    nome = ROTINAS.get(chave) or str(rotina or '').replace('-', ' ')
    return nome[:1].upper() + nome[1:]


def nomes_das_rotinas(rotinas) -> dict[str, str]:
    """O nome de cada rotina para uma lista (a aba Consumo). Quando duas têm o mesmo nome ("interno" e
    "interno-painel"), a mais específica diz de quê: "Tarefa interna: painel". Nenhuma se passa pela outra."""
    nomes = {r: nome_da_rotina(r) for r in rotinas}
    todos, saida = list(nomes.values()), {}
    for r, nome in nomes.items():
        base = r
        while base not in ROTINAS and '-' in base:
            base = base.rsplit('-', 1)[0]
        resto = r[len(base) + 1:].replace('-', ' ')
        resto = resto.upper() if len(resto) < 4 else ESPECIFICO.get(resto, resto)      # "est" é uma sigla
        saida[r] = f'{nome}: {resto}' if resto and todos.count(nome) > 1 else nome
    return saida


def papel(rotina: str | None) -> str:
    """O nome da rotina de quem não é quem faz o card ("Revisão", "Crítico cego"); vazio para quem o faz."""
    return '' if not rotina or rotina.split('-', 1)[0] in EXECUTA else nome_da_rotina(rotina)


def trabalho(descricao: str | None, rotina: str | None = None, nomeado: bool = False) -> str:
    """O que o subagente faz, da descrição que o lançou: o pedido, ou a rotina com o card, a rodada e a hora dela.
    `rotina`: a que a descrição declara no começo; `nomeado`: o parêntese do fim é o nome de quem faz."""
    t = limpo(subagente(descricao))
    if nomeado:
        t = re.sub(r'\s*\((?:[^()]|\([^()]*\))+\)\s*$', '', t)
    if not rotina:
        return t
    resto = t.lstrip(' [(')[len(rotina):]
    if rotina == 'critico':
        resto = re.sub(r'^\s*cego\b', '', resto)
    resto = re.sub(r'(?:^|,)?\s*\bcard\s+[A-Z][A-Z0-9]{1,9}\s+a\s+abrir\b', '', resto)
    achado = {}
    while m := re.match(r'[\s:,·-]*(?:(?P<card>[A-Z][A-Z0-9]{1,9}-\d+)|r(?P<rodada>\d+)|(?P<hora>\d{1,2}:\d{2}))(?![\w-])', resto):
        achado.update({k: v for k, v in m.groupdict().items() if v})
        resto = resto[m.end():]
        if resto.startswith(':'):
            break
    if pedido := resto.strip(' :,·-'):
        return pedido[:1].upper() + pedido[1:]
    nome = nome_da_rotina(rotina)
    if 'card' in achado:
        nome += f' {achado["card"]}' if nome.endswith(' card') else f' do {achado["card"]}'
    if 'rodada' in achado:
        nome += f', rodada {achado["rodada"]}'
    return nome + (f' das {achado["hora"]}' if 'hora' in achado else '')


# o que o relatório de um subagente traz para o Gerente, e não para quem lê o painel: a branch, o commit
RX_DA_MAQUINA = re.compile(r'[0-9a-f]{7,40}(?:\s*\([^()]*\))?|[a-z0-9][\w./]*(?:-[\w./]+)+')


def relato(texto: str | None) -> str:
    """O começo de um relatório sem o cabeçalho que o contrato da casa pede ("[08:35 rotina]", "RESUMO:", a linha de
    integração com a branch e o commit)."""
    t = limpo(texto)
    sem = re.sub(r'^(?:\[\d{1,2}:\d{2}[^\]]{0,40}\]\s*)?(?:RESUMO\b\s*[:.—-]?\s*)?', '', t)
    if m := re.match(r'PRONTO PARA INTEGRAR\b\s*:?\s*', sem):
        return 'Pronto para integrar: ' + ' · '.join(p for p in sem[m.end():].split(' · ') if not RX_DA_MAQUINA.fullmatch(p.strip()))
    return sem if sem == t else sem[:1].upper() + sem[1:]


def tipo_subagente(tipo: str | None) -> str:
    """O tipo do subagente para a ficha ("subagente de busca: …"); o geral, que é quase todo, não diz nada."""
    tipo = str(tipo or '')
    return {'general-purpose': '', 'claude': '', 'Explore': 'de busca', 'Plan': 'de planejamento'}.get(tipo, tipo)


def ferramenta(tool: str | None) -> str:
    """O nome de uma ferramenta numa frase ("erro em …"): o conector pelo nome dele, o resto como é."""
    tool = tool or 'ferramenta'
    if not tool.startswith('mcp__'):
        return tool
    nome = next((n for k, n in SERVIDORES if k in tool.lower() and not n[:1].isupper()), '')
    return nome.split(' ', 1)[1] if nome else 'conector'


def erro(tool: str | None, texto: str | None) -> str:
    """"erro em Bash: código 1". O que a ferramenta imprimiu (rastro, JSON, saída do comando) não é frase de ninguém:
    fica fora, e o detalhe só entra quando é um que o painel conhece."""
    t = str(texto or '')
    if re.search(r'\bhit your\b.*\blimit\b|usage limit', t, re.I):
        detalhe = 'bateu no limite de uso'
    elif re.search(r'timed? ?out', t, re.I):
        detalhe = 'passou do tempo'
    elif m := re.match(r'Exit code (\d+)', t):
        detalhe = f'código {m.group(1)}'
    else:
        detalhe = '' if re.match(r'\s*[{<\[]', t) or not RX_PALAVRA.search(t.lower()) or em_ingles(t) else comeco(t, 90)
    return f'erro em {ferramenta(tool)}' + (f': {detalhe}' if detalhe else '')


def aviso(msg: str | None) -> str:
    """O aviso do Claude Code que pede uma permissão, em português."""
    m = re.search(r'permission to use (\S+)', str(msg or ''))
    if m:
        return f'O Claude pede a sua permissão para usar {ferramenta(m.group(1))}'
    return 'O Claude pede a sua permissão' if em_ingles(msg) else str(msg or '')

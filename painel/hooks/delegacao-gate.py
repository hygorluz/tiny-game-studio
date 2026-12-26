#!/usr/bin/env python3
"""PreToolUse (Agent, Task, Bash e o terminal do app): o subagente sai com o modelo e o esforço da delegação.

Regra da casa: o modelo e o esforço de todo subagente saem de `delegacao <rotina>`, nunca de cabeça. Este gancho
confere isso antes de o subagente nascer e recusa o que não bate, dizendo os valores certos:

- subagente do tipo geral (`general-purpose`, `claude` ou sem tipo): a descrição começa pelo nome de uma rotina de
  [[delegacao]] (ou cai numa pelas regras de palavra-chave do painel, como "Worker <CHAVE>") e o `model` e o
  `effort` são os da rotina (no trabalho da casa, o esforço do nível forte pode ser outro). Rotina de um setor de outro harness (a Arte, pelo Codex): os da ponte. Rotina com
  `exige_card = true` (a emergência) leva a chave de um card na descrição; rotina com `fora_do_estudio` (`true` no
  crítico, EST-nn; o nome da rotina que faz no lugar dela na `mecanico`, na `entrada`, na `consulta` e na `registro`) não roda em card do estúdio;
- `codex exec` pelo Bash: leva `-m <modelo>` e `-c model_reasoning_effort="<esforço>"` de uma rotina desse harness.
  Todo comando com as duas palavras conta como chamada, com uma exceção: o que cabe inteiro na lista curta de `so_le`, que
  só lê (o `grep` que as procura). O gancho não tenta entender o shell: fora da lista, recusa. O comando dado pelo
  terminal do app passa pela mesma decisão.

Não confere: subagente de tipo próprio (Explore, web-fetch, fork...), que roda no modelo do tipo ou de quem o abre.
Sem [[delegacao]] no organograma, ou com qualquer erro, deixa passar: o gancho nunca derruba a sessão. O erro que é só da
parte do RH (o livro estragado, o rh.py que não abre) não cala as outras regras: elas valem, e o aviso diz o que faltou.

Avisa, sem recusar, quando a pessoa que a descrição nomeia já tem worker vivo no painel, ou quando ela não
nomeia ninguém e o dono fixo da rotina já tem: o novo também é dessa pessoa, com o card e o gasto, e quem
despacha vê quem está livre na mesma rotina. Sem painel no ar, passa calado.

Recusa = código de saída 2 com o motivo na saída de erro (o contrato do PreToolUse do Claude Code).
Aviso = código 0 com `hookSpecificOutput.additionalContext`, que só o modelo lê.
Ambiente: EMPRESA_HOME (padrão: a pasta acima de hooks/), EMPRESA_CONFIG (padrão: <EMPRESA_HOME>/organograma.toml) e
EMPRESA_PORTA (padrão 8765; a consulta ao painel desiste em 1 s).
"""

import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.dirname(AQUI)))
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')
PORTA = os.environ.get('EMPRESA_PORTA', '8765')
TIPOS_GERAIS = ('general-purpose', 'claude')
RODAM_COMANDO = ('Bash', 'mcp__terminal__run_in_terminal')
# A chamada do Codex. Antes do nome, tudo menos o pedaço de outro (`x-codex`): a aspa de um `bash -c`, a crase,
# a barra e o caminho contam. No Mac `Codex` também roda, `e` é o apelido dele para `exec`, e cabem opções entre as duas palavras.
_EXEC = r"""["']?(?:exec\b|e(?=[\s"'`;|&<>)]|$))"""
RX_CODEX = re.compile(r"""(?<![\w.-])(?i:codex)["']?(?:\s|\\\n)+(?:""" + _EXEC + r"""|(?P<opcao>["']?[-$<>]))""")
RX_OPCOES_ATE_EXEC = re.compile(r"""(?:(?:"[^"]*"|'[^']*'|\\.|[^\s;|&"'\\])+(?:[^\S\n]|\\\n)+)+?""" + _EXEC)
ALCANCE_DAS_OPCOES, TETO_DE_CITACOES = 2000, 300
# O `pgrep` que espera pelo Codex: a palavra é só o padrão que ele procura, e sem `-l` e `-a` ele só devolve números. Só no
# lugar do programa, e não vale se o comando pode ter trocado o `pgrep` ou reusa o último argumento.
RX_PGREP = re.compile(r"""((?:^|[;&|(\n])[ \t]*(?:(?:while|until|if|then|do|else|!)[ \t]+)*)pgrep(?: +-[finoqx]+)* +"""
                      r"""(["'])codex[ .][^"'`$\\;|&()\n]*\2(?=[\s;|&)]|$)""")
RX_PGREP_TROCADO = re.compile(r"""pgrep(?! +[-"'\w./])|\$\{?_\b|!\$|(?i:\bpath(?:\[\w*\])?\+?=)""")

# A exceção do EST-nn: cada programa que só lê, com as opções dele que passam. A que não está aqui não passa, nem abreviada:
# `rg --pre`, `git log --output`, `sort -o` e o `--filter` do ugrep (o `grep` da ferramenta Bash) rodam ou gravam.
TETO_DA_LEITURA = 4096
SO_LEEM = {k: re.compile(v) for k, v in {
    'grep': r'-\d+|-[ABCEFHILRacehilmnoqrsvwx]+\d*|--(?:include|exclude|exclude-dir|color)=.*',
    'rg': r'-\d+|-[ABCFILNSTaceghilmnostuvwx]+\d*|--(?:hidden|no-ignore|no-heading|files)',
    'pgrep': r'-[afilnoqvx]+',
    'ps': r'-[A-Za-z]+',
    'ls': r'-[A-Za-z0-9]+',
    'wc': r'-[Lclmw]+',
    'head': r'-[cnqv]*\d+|-[cnqv]+',
    'tail': r'-[cnqrv]*\d+|-[cnqrv]+',
    'sort': r'-[MRVbcdfghiknrstuz\d.,:]+',
    'uniq': r'-[cdiu]+',
    'cut': r'-[bcdfs].*',
    # `%G` no formato confere a assinatura: roda o gpg
    'git': r'-\d+|-[MUinpsw]+\d*|-[GS].+|--(?:oneline|stat|all|name-only|name-status|no-merges|cached|staged|follow|graph|'
           r'reverse|no-color)|--(?:grep|author|since|until)(?:=.*)?|--(?:format|pretty)=[^G]*',
    'cd': r'(?!)',                                       # nenhuma opção: só um caminho escrito por extenso (RX_PASTA)
    'echo': r'--+',                                      # nenhuma opção: só texto escrito, e o traço que separa a saída
}.items()}
GIT_QUE_LE = ('log', 'show', 'diff')
RX_PASTA = re.compile(r'[\w./].*|~(?:/.*)?')
RX_PEDACO = re.compile(r'(?P<espaco> +)|(?P<entre>&&|\||;)|(?P<saida>2>(?:/dev/null|&1)(?=[ |;&]|$))|(?P<palavra>(?:'
                       r"'[^']*'" r'|"(?:[^"$`(){}<>\\!#]|\\[A-Za-z.|])*"' r'|[\w./,:=@%+~*?\[\]^-])+)')
RX_ASPAS = re.compile(r"'([^']*)'" r'|"([^"]*)"')
RX_CURINGA = re.compile(r'[*?\[^]')
RX_ANTES_DO_CURINGA = re.compile(r'[\w./]|~/|--(?:include|exclude|exclude-dir)=')


# O que a parte do RH não conseguiu fazer. Vai como aviso: um livro estragado ou um rh.py quebrado nunca cala as outras regras.
RH_FALHOU: list[str] = []


def _rh():
    """O módulo do RH; None se ele não abre. O motor também o pede: no lugar dele fica o de `rh_fora`, para as regras do
    modelo, do nome e do Codex seguirem de pé."""
    sys.path.insert(0, os.path.dirname(AQUI))
    import rh_fora
    rh = rh_fora.modulo()
    if rh.FORA:
        RH_FALHOU.append(rh.FORA)
        return None
    return rh


def _sigla() -> str:
    """O prefixo dos cards da casa, do estudio.toml ao lado do organograma que valeu."""
    sys.path.insert(0, os.path.dirname(AQUI))
    import config
    return config.da_casa(os.path.dirname(os.path.abspath(CONFIG)))['estudio']['sigla']


def _falhou(exc: Exception):
    RH_FALHOU.append(f'{type(exc).__name__}: {exc}'[:160])


def carregar(caminho=CONFIG):
    """A configuração da casa (painel/config.py), com quem saiu e quem entrou pelo livro do RH."""
    sys.path.insert(0, os.path.dirname(AQUI))
    import config
    org = config.ler(caminho)
    rh = _rh()
    if rh is None:
        return org
    try:
        import casa
        dados = casa.pasta_de_dados(HOME, os.path.dirname(os.path.dirname(AQUI)))
        if rh.ligada(org):
            RH_FALHOU.extend(rh.ler(dados).problemas())
        org = rh.do_organograma(org, dados)
        RH_FALHOU.extend(org.get('avisos_do_rh') or [])
        return org
    except Exception as exc:  # noqa: BLE001
        _falhou(exc)
        return org


def _painel():
    sys.path.insert(0, os.path.dirname(AQUI))
    import empresa
    import motor
    return empresa, motor


def conferir_agente(org: dict, inp: dict) -> str | None:
    """None se o despacho segue a delegação; senão o texto da recusa."""
    empresa, motor = _painel()
    import config
    tipo = str(inp.get('subagent_type') or 'general-purpose').split(':')[-1].lower()
    if tipo not in TIPOS_GERAIS:
        return None
    nomes = tuple(sorted({str(x['rotina']).lower() for x in org.get('delegacao') or [] if x.get('rotina')},
                         key=lambda r: (-len(r), r)))
    if not nomes:
        return None
    desc = str(inp.get('description') or '')
    chaves = [str(k).upper() for k in (org.get('rastreador') or {}).get('chaves') or []]
    rotina = motor.rotina_de(desc, chaves, nomes)
    if rotina not in nomes:
        return (f'Subagente sem rotina: a descrição "{desc[:80]}" não começa pelo nome de uma rotina do estúdio. '
                f'Comece a descrição pela rotina (ex.: "critico <CHAVE> r1", "interno <CHAVE>: ...", "mecanico: ...") e '
                f'passe o model e o effort de `bin/estudio delegacao <rotina>`. Rotinas: {", ".join(sorted(nomes))}.')
    linha = next((x for x in org.get('delegacao') or [] if str(x.get('rotina') or '').lower() == rotina), {})
    if linha.get('exige_card') and not motor.regex_card(chaves)[0].search(desc):
        return (f'Rotina "{rotina}": a descrição leva a chave do card em que a tarefa falhou ("{rotina} <CHAVE>: ..."), '
                f'e o card leva a evidência da falha. Veio "{desc[:80]}".')
    if linha.get('fora_do_estudio'):
        do_estudio = [str(k).upper() for k in (org.get('rastreador') or {}).get('chaves_do_estudio') or []]
        card = re.search(rf'\b({"|".join(map(re.escape, {*chaves, *do_estudio}))})[\s_-]*\d+\b', desc, re.I)
        da_casa, certa = bool(card) and card.group(1).upper() in do_estudio, linha['fora_do_estudio']
        if da_casa and certa is not True:
            certo = ' ou '.join(f'model={m} effort={e} ({q})' for m, e, q in empresa.pares_do_agente(org, certa))
            return (f'Rotina "{rotina}": é dos cards de jogo. Num card do estúdio ({card.group(1).upper()}) o trabalho '
                    f'dela é da Engenharia Interna, na rotina "{certa}": "{certa} <CHAVE>: ...", com {certo}. Setor de '
                    f'jogo não trabalha em tarefa interna: só a Arte, o Conhecimento e QA.')
        if da_casa:
            return (f'Rotina "{rotina}": card do estúdio ({card.group(1).upper()}) não passa pelo crítico cego, nem quando '
                    f'muda a cara do painel. Os portões dele são os testes rápidos do que a mudança toca, o painel '
                    f'reiniciado e aberto sem erro, e uma captura quando muda a tela. Card de jogo segue com o crítico.')
    # todo subagente roda como um funcionário com nome: a descrição o nomeia entre parênteses, e o par é o dele
    nomeado = bool((org.get('empresa') or {}).get('subagente_nomeado'))
    funcs = {f.get('id'): f for f in org.get('funcionario') or [] if f.get('id')} if nomeado else {}
    achada = motor.regex_card(chaves)[0].search(desc)
    pessoas = empresa.pessoas_da_rotina(org, rotina, achada.group(0) if achada else None) if nomeado else []
    lista = ', '.join(f'{funcs[p].get("nome") or p} ({"/".join(empresa.par_da_pessoa(org, rotina, p, desc))})' for p in pessoas)
    pessoa = motor.pessoa_de(desc, funcs)
    if pessoa and funcs[pessoa].get('saiu'):
        no_lugar = next((f for f in funcs.values() if (f.get('entrou') or {}).get('vaga') == pessoa), None)
        return (f'Rotina "{rotina}": {funcs[pessoa].get("personagem") or funcs[pessoa].get("nome") or pessoa} saiu do quadro '
                f'({funcs[pessoa]["saiu"].get("motivo")}). ' + (f'Na vaga agora: {no_lugar["nome"]}. ' if no_lugar else '')
                + f'Quem roda, com o model/effort de cada um: {lista}.')
    if pessoa and pessoa not in pessoas:
        return (f'Rotina "{rotina}": {funcs[pessoa].get("nome") or pessoa} não roda esta rotina. Quem roda, com o model/effort '
                f'de cada um: {lista}. Nomeie um deles entre parênteses na descrição.')
    if nomeado and not pessoa and linha.get('funcionario') not in funcs:
        return (f'Rotina "{rotina}": todo subagente roda como um funcionário com nome. Ponha quem faz entre parênteses na '
                f'descrição (ex.: "{rotina} <CHAVE> (Nome)"), com o model e o effort dele: {lista}.')
    pares = ([(*empresa.par_da_pessoa(org, rotina, pessoa, desc), pessoa)] if pessoa
             else empresa.pares_do_agente(org, rotina, desc))
    model, effort = str(inp.get('model') or ''), str(inp.get('effort') or '')
    if any(motor.mesmo_modelo(model, m) and effort == e for m, e, _ in pares):
        return leitor_a_mao(rotina, desc, inp) or falta_a_orientacao(org, linha, rotina, funcs.get(pessoa or linha.get('funcionario')), inp)
    certo = ' ou '.join(f'model={m} effort={e} ({q})' for m, e, q in pares)
    return (f'Rotina "{rotina}": o subagente tem de sair com {certo}, de `bin/estudio delegacao {rotina}`'
            f'{" (o nível forte, no trabalho da casa)" if config.esforco_da_casa(org, rotina, desc) in [e for _, e, _ in pares] else ""}. '
            f'Veio model={model or "nenhum"} effort={effort or "nenhum"}. Abra de novo com esses dois parâmetros.')


def leitor_a_mao(rotina: str, desc: str, inp: dict) -> str | None:
    """O pedido do leitor de uma imagem sai do programa, com a régua da casa. Numa cópia sem o `video.py`, nada a conferir."""
    if rotina != 'critico':
        return None
    _painel()
    try:
        import video
    except ImportError:
        return None
    return video.leitor_a_mao(desc, str(inp.get('prompt') or ''))


def falta_a_orientacao(org: dict, linha: dict, rotina: str, f: dict | None, inp: dict) -> str | None:
    """Ninguém começa um trabalho sem saber como está: o pedido manda rodar a orientação da pessoa. A rotina com
    `orientacao = false` (o crítico, que só recebe as capturas e as regras) fica de fora."""
    rh = _rh()
    if rh is None or not f or linha.get('orientacao') is False:
        return None
    try:
        if not rh.ligada(org) or rh.pede_orientacao(inp.get('prompt'), (f.get('id'), f.get('nome'), f.get('personagem'))):
            return None
    except Exception as exc:  # noqa: BLE001
        _falhou(exc)
        return None
    empresa, _ = _painel()
    return (f'Rotina "{rotina}": falta a orientação de {f.get("nome") or f["id"]} no pedido. Abra de novo com esta linha no '
            f'começo dele: {empresa.pedido_da_orientacao(f["id"])}')


def _so_le_a_parte(programa: str, resto: list) -> bool:
    opcoes = SO_LEEM.get(programa)
    if not opcoes or programa == 'git' and (not resto or resto.pop(0) not in GIT_QUE_LE):
        return False
    if programa == 'cd':
        return len(resto) == 1 and bool(RX_PASTA.fullmatch(resto[0]))
    # o segundo nome solto do uniq é o arquivo em que ele grava: com ele, só opção
    return all(opcoes.fullmatch(p) if p.startswith('-') else programa != 'uniq' for p in resto)


def so_le(cmd: str) -> bool:
    """O comando inteiro só lê: uma linha curta, sem nada que o shell troque ou rode, e cada parte entre `|`, `&&` e `;` é um
    programa de SO_LEEM com as opções dali. Qualquer outra coisa é não, e quem decide é a regra de sempre."""
    if len(cmd) > TETO_DA_LEITURA or re.search(r'[\x00-\x1f\x7f-\x9f]', cmd):
        return False
    partes, i = [[]], 0
    while i < len(cmd):
        m = RX_PEDACO.match(cmd, i)
        if not m:
            return False
        i, palavra = m.end(), m['palavra']
        if m['entre']:
            partes.append([])
        elif palavra:
            # o curinga vira nome de arquivo, e um nome pode começar por traço: só passa depois de um começo escrito, e nunca
            # no `cd` e no `echo`
            if RX_CURINGA.search(RX_ASPAS.sub('', palavra)) and (
                    partes[-1][:1] in (['cd'], ['echo']) or not RX_ANTES_DO_CURINGA.match(palavra)):
                return False
            partes[-1].append(RX_ASPAS.sub(lambda q: q[1] or q[2] or '', palavra))
    return all(p and _so_le_a_parte(p[0], p[1:]) for p in partes)


def chama_o_codex(cmd: str) -> bool:
    """O comando tem uma chamada do Codex, ou algo que se lê como uma. Na dúvida, sim."""
    if not RX_PGREP_TROCADO.search(cmd):
        cmd = RX_PGREP.sub(r'\1pgrep x', cmd)
    for n, m in enumerate(RX_CODEX.finditer(cmd)):
        i = m.start('opcao')
        if i < 0 or n >= TETO_DE_CITACOES or RX_OPCOES_ATE_EXEC.match(cmd, i, i + ALCANCE_DAS_OPCOES):
            return True
    return False


def conferir_codex(org: dict, cmd: str) -> str | None:
    """`codex exec` leva o modelo e o esforço de uma rotina de outro harness (a Arte); None se leva ou não é o caso."""
    if not chama_o_codex(cmd) or so_le(cmd):
        return None
    empresa, _ = _painel()
    rotinas = [d for d in (empresa.delegacao_de(org, x['rotina']) for x in org.get('delegacao') or [] if x.get('rotina'))
               if d.get('harness')]
    if not rotinas:
        return None
    m = re.search(r'(?:\s-m|\s--model)[\s=]+["\']?([A-Za-z0-9._-]+)', cmd)
    e = re.search(r'model_reasoning_effort\s*=\s*\\?["\']?([a-z]+)', cmd)
    modelo, esforco = (m.group(1) if m else ''), (e.group(1) if e else '')
    if any(modelo == d['modelo'] and esforco == d['esforco'] for d in rotinas):
        return None
    certo = ' ou '.join(f'`{empresa.comando_codex(d)}` ({d["rotina"]})' for d in rotinas)
    return (f'`codex exec` fora da delegação: comece o comando por {certo}, de `bin/estudio delegacao '
            f'{rotinas[0]["rotina"]}`. Veio modelo={modelo or "nenhum"} esforço={esforco or "nenhum"}. Se o comando só '
            f'procura essas palavras, ele passa numa linha só de leitura ({", ".join(SO_LEEM)}), com o texto entre aspas '
            f'simples, o curinga só depois da pasta (`./*.md`) e sem variável, parêntese solto ou arquivo de saída. Em '
            f'qualquer outra procura, escreva o padrão com um ponto no lugar do espaço: `codex.exec`. Texto que cita o Codex vai '
            f'para o arquivo pela ferramenta Write, e a mensagem de commit sai dele (`git commit -F`).')


def decidir(h: dict, org: dict | None = None) -> str | None:
    if h.get('hook_event_name') not in (None, '', 'PreToolUse'):
        return None
    tool, inp = h.get('tool_name'), h.get('tool_input')
    if not isinstance(inp, dict):
        return None
    if tool in RODAM_COMANDO:
        cmd = str(inp.get('command') or '')
        if 'codex' not in cmd.lower():
            return None
        return conferir_codex(org if org is not None else carregar(), cmd)
    if tool in ('Agent', 'Task'):
        return conferir_agente(org if org is not None else carregar(), inp)
    return None


def funcionarios_do_painel(porta=PORTA, timeout: float = 1.0) -> list:
    """Quem está em quê, do painel no ar ([] sem painel ou sem resposta a tempo)."""
    try:
        import http.client                      # direto em 127.0.0.1, nunca por proxy
        con = http.client.HTTPConnection('127.0.0.1', int(porta), timeout=timeout)
        try:
            con.request('GET', '/api/estado')
            r = con.getresponse()
            return (json.loads(r.read()).get('funcionarios') or []) if r.status == 200 else []
        finally:
            con.close()
    except Exception:  # noqa: BLE001 — sem painel, sem aviso
        return []


def avisar(h: dict, org: dict | None = None, funcionarios=funcionarios_do_painel) -> str | None:
    """O aviso do despacho que passou: a pessoa nomeada, ou o dono fixo da rotina sem nome, já tem worker vivo. None se
    não é o caso."""
    inp = h.get('tool_input')
    if h.get('hook_event_name') not in (None, '', 'PreToolUse') or h.get('tool_name') not in ('Agent', 'Task') \
            or not isinstance(inp, dict):
        return None
    if str(inp.get('subagent_type') or 'general-purpose').split(':')[-1].lower() not in TIPOS_GERAIS:
        return None
    org = org if org is not None else carregar()
    if not (org.get('empresa') or {}).get('subagente_nomeado'):
        return None
    empresa, motor = _painel()
    desc = str(inp.get('description') or '')
    funcs = {f.get('id'): f for f in org.get('funcionario') or [] if f.get('id')}
    chaves = [str(k).upper() for k in (org.get('rastreador') or {}).get('chaves') or []]
    nomes = tuple(sorted({str(x['rotina']).lower() for x in org.get('delegacao') or [] if x.get('rotina')},
                         key=lambda r: (-len(r), r)))
    rotina = motor.rotina_de(desc, chaves, nomes)
    nomeada = motor.pessoa_de(desc, funcs)
    pessoa = nomeada or next((x.get('funcionario') for x in org.get('delegacao') or []
                              if str(x.get('rotina') or '').lower() == rotina and x.get('funcionario') in funcs), None)
    if not pessoa:
        return None
    agora = {f.get('id'): f for f in (funcionarios() if callable(funcionarios) else funcionarios)}
    f = agora.get(pessoa) or {}
    vivos = [x for x in [f.get('worker'), *(f.get('outros') or [])] if x and x.get('tipo') == 'subagente']
    if not vivos:
        return None
    achada = motor.regex_card(chaves)[0].search(desc)
    livres = [funcs[p].get('nome') or p for p in empresa.pessoas_da_rotina(org, rotina, achada.group(0) if achada else None)
              if p != pessoa and p in agora and agora[p].get('estado') not in ('trabalhando', 'aguardando')]
    nome = funcs[pessoa].get('nome') or pessoa
    onde = ', '.join(x.get('card') or f'"{str(x.get("descricao") or "")[:50]}"' for x in vivos)
    return (f'Aviso, sem recusa: {nome} já tem {len(vivos)} worker{"s" if len(vivos) > 1 else ""} vivo'
            f'{"s" if len(vivos) > 1 else ""} ({onde}). '
            + (f'Este também conta para {nome}, com o card e o gasto. ' if nomeada
               else f'Este, sem nome na descrição, é do dono da rotina e também conta para {nome}, com o card e o gasto. ')
            + (f'Livres agora na rotina "{rotina}": {", ".join(livres)}.' if livres
               else f'Ninguém mais da rotina "{rotina}" está livre agora.'))


def main() -> int:
    try:
        h = json.loads(sys.stdin.read() or '{}')
        motivo = decidir(h)
    except Exception:  # noqa: BLE001  (o gancho nunca derruba a sessão)
        return 0
    if motivo:
        print(motivo, file=sys.stderr)
        return 2
    try:
        aviso = avisar(h)
    except Exception:  # noqa: BLE001
        aviso = None
    if RH_FALHOU:
        aviso = '\n'.join(x for x in (aviso, f'Aviso: a parte do RH no gancho não rodou inteira ({"; ".join(dict.fromkeys(RH_FALHOU))[:400]}). As outras '
                                               f'regras valeram. `bin/estudio rh ver` mostra o livro; registre o conserto como card {_sigla()}.') if x)
    if aviso:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': aviso}},
                         ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""A configuração do estúdio: a equipe padrão, que vem no pacote, com o que é desta casa por cima.

  <home>/organograma.toml   a equipe padrão (setores, pessoas, rotinas, etapas, estágios): tem `equipe_padrao = true`
  <home>/estudio.toml       o que é da casa, escrito por gente: os campos estão em CAMPOS, com o padrão de cada um
  <home>/trello.toml        da casa, só os ids das listas e das etiquetas de cada board: nasce da leitura do board

`carregar(home)` junta os três e devolve o dicionário na forma do organograma, mais `jogos`, `boards` e `workspace`. O livro
do RH entra depois, por cima (`rh.do_organograma`). Sem o estudio.toml, ou sem jogo nele, a casa tem 0 jogos.

Organograma sem `equipe_padrao` é um arquivo inteiro (o do kit, o de EMPRESA_CONFIG): vale como está escrito, e do
estudio.toml ao lado dele só entram os jogos e os boards.

Num texto da equipe padrão, `{estudio}`, `{dono}` e `{sigla}` saem com os valores da casa. Config inválida é
`Invalida` (um ValueError), com o nome do arquivo e o motivo.

    python3 painel/config.py [campo]        o mesmo que `bin/estudio config [campo]`: dono.nome, jogo.<CHAVE>.repo...

Só a biblioteca padrão: os ganchos passam por aqui a cada evento.
"""

import copy
import json
import os
import re
import sys
import tomllib
from functools import lru_cache

AQUI = os.path.dirname(os.path.abspath(__file__))
OBRIGATORIO = object()


class Invalida(ValueError):
    """Um arquivo da configuração que não se lê ou não vale: o nome dele e o motivo."""


# Os campos do estudio.toml: seção -> campo -> (o padrão, o que é). As seções de `[[...]]` se repetem.
CAMPOS = {
    'estudio': {
        'nome': ('Estúdio de Jogos', 'o nome que o painel mostra'),
        'lema': ('', 'a frase embaixo do nome; sem ela, a da equipe padrão'),
        'sigla': ('EST', 'o prefixo dos cards do board da casa: EST-nn'),
        'figura_ceo': ('rei', 'a figura do dono no trono'),
    },
    'dono': {
        'nome': ('CEO', 'quem decide: o nome no trono e nas recusas dos ganchos'),
    },
    'limpeza': {                    # `bin/estudio limpeza` (painel/limpeza.py)
        'dias_parado': ('2', 'quantos dias sem mudar para um item poder sair'),
        'disco_livre_gb': ('20', 'com menos que isto livre, a ronda vem antes da hora'),
        'rascunhos': ('', 'a pasta dos rascunhos das sessões; vazia, a do Claude Code neste sistema'),
        'levantamentos': ('', 'a pasta com as tabelas (.tsv, .csv) que a própria limpeza levantou: citar ali não é usar'),
        'regra_aprovada': ('', 'as palavras do dono, com a data, que deixam a ronda apagar sozinha o balde "pode apagar"; vazia, nunca'),
    },
    'modelos': {},                  # nível = "id do modelo", só o que for diferente da equipe padrão
    'jogo': {
        'chave': (OBRIGATORIO, 'o prefixo dos cards do jogo'),
        'nome': (OBRIGATORIO, 'o nome do jogo'),
        'repo': ('', 'a pasta do repositório do jogo'),
        'engine': ('', 'a engine e a versão'),
        'estagio': (None, 'um dos `estagios` da equipe padrão; sem ele, o primeiro'),
        'marco': ('', 'o marco corrente; vazio aparece como "a definir"'),
        'marco_nota': ('', 'uma nota sobre o marco'),
        'produtor': (None, 'o id de quem lidera o jogo: ganha o cargo "Liderança · <nome do jogo>"'),
        'cor': ('', 'a cor do time na tela'),
        'capa': ('', 'a imagem da capa, a partir de tema/arte'),
        'capa_grande': ('', 'a mesma capa em alta, 5:4, para a aba Jogos e os quadros; sem ela, vale a `capa`'),
        'capa_foco': ('', 'a posição da capa na faixa do time, ex.: "-133px -20px"'),
        'board': (None, 'o endereço do board; sem ele, o `url` do [[board]] de mesma chave'),
        'instagram': ('', 'a conta do Instagram do jogo, sem o @; vazia, o `bin/estudio instagram` não o conhece'),
        'regras': ('AGENTS.md', 'as regras do repositório do jogo, que vencem as do estúdio'),
    },
    'board': {
        'chave': (OBRIGATORIO, 'a chave de um jogo ou a sigla da casa'),
        'url': ('', 'o endereço do board no Trello'),
        'id': ('', 'o fim do identificador do board, como o conector o devolve'),
        'esforco_forte': ('', 'só no board da casa: o esforço do nível forte no trabalho interno; vazio, o de sempre'),
    },
    # mais pastas que a limpeza olha, além dos rascunhos, dos mockups e dos worktrees: cada filho direto é um item
    'limpeza_pasta': {
        'pasta': (OBRIGATORIO, 'o caminho, inteiro ou a partir da raiz do estúdio'),
        'tipo': ('export', 'mockup ou export: só saem com a palavra do dono'),
    },
    # `id` e só o que muda (nome, personagem, cargo, modelo, esforco, setor, skills...). Um id que a equipe padrão não tem é
    # uma pessoa nova, e aí nome, cargo e setor são obrigatórios
    'funcionario': {'id': (OBRIGATORIO, 'a pessoa')},
    # a história da casa: o id que um nível teve, e quem tinha uma rotina, até a hora `ate` (ISO 8601 com fuso)
    'modelo_anterior': {'nivel': (OBRIGATORIO, 'forte, medio...'), 'id': (OBRIGATORIO, 'o modelo de antes'), 'ate': (OBRIGATORIO, 'a hora da troca')},
    'dono_anterior': {'rotina': (OBRIGATORIO, 'a rotina'), 'funcionario': (OBRIGATORIO, 'quem a tinha'), 'ate': (OBRIGATORIO, 'a hora da troca')},
}
LISTAS = ('jogo', 'board', 'limpeza_pasta', 'funcionario', 'modelo_anterior', 'dono_anterior')
LIVRES = ('modelos', 'funcionario')          # aceitam campo fora da lista acima

# O que é desta casa e nunca vai numa cópia do estúdio, a partir da raiz (a pasta termina em "/"): a configuração, as decisões do
# dono, os dados, as passagens, os rascunhos, as capas dos jogos e a lista das peças que não saem daqui.
DA_CASA = ('estudio/estudio.toml', 'estudio/trello.toml', 'estudio/decisoes.md', 'estudio/decisoes/', 'estudio/dados/',
           'estudio/passagem/', 'estudio/mockups/', 'estudio/tema/arte/jogos/', 'estudio/ferramentas/exportar/proibidas.txt')

INTERNA = 'INT'                              # a tarefa interna do kit (motor.CHAVE_INTERNA): sempre é da casa
CARGO_DO_PRODUTOR = 'Liderança · {}'
ESFORCOS = ('low', 'medium', 'high', 'xhigh', 'max')
RX_CHAVE = re.compile(r'[A-Z][A-Z0-9]{1,9}')
RX_LUGAR = re.compile(r'\{(estudio|dono|sigla)\}')


@lru_cache(maxsize=16)
def _lido(caminho: str, marca: tuple) -> dict:
    """O TOML de `caminho`, lido uma vez por versão do arquivo: o gancho que grava cada evento pede a configuração duas vezes."""
    with open(caminho, 'rb') as fh:
        try:
            return tomllib.load(fh)
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise Invalida(f'{os.path.basename(caminho)}: {exc}') from exc


def _abrir(caminho: str) -> dict:
    st = os.stat(caminho)
    return copy.deepcopy(_lido(caminho, (st.st_ino, st.st_mtime_ns, st.st_size)))      # quem recebe pode mexer no seu


def _se_existe(caminho: str) -> dict:
    return _abrir(caminho) if os.path.isfile(caminho) else {}


def _erro(motivo: str) -> Invalida:
    return Invalida(f'estudio.toml: {motivo}')


def _chave(onde: str, valor) -> str:
    chave = str(valor).strip().upper()
    if not RX_CHAVE.fullmatch(chave) or chave == INTERNA:
        raise _erro(f'{onde} "{valor}": use de 2 a 10 letras e números, começando por letra, e não {INTERNA}')
    return chave


def _conferida(secao: str, item, nome: str) -> dict:
    """Um item do estudio.toml com o padrão de cada campo que falta."""
    campos = CAMPOS[secao]
    if not isinstance(item, dict):
        raise _erro(f'{nome} não é uma seção')
    if secao not in LIVRES:
        for k in item:
            if k not in campos:
                raise _erro(f'{nome}: não conheço o campo "{k}" ({", ".join(campos)})')
    out = {k: padrao for k, (padrao, _) in campos.items() if padrao is not OBRIGATORIO} | item
    for k, (padrao, _) in campos.items():
        if padrao is OBRIGATORIO and not str(item.get(k) or '').strip():
            raise _erro(f'{nome} sem {k}')
        if k in item and not isinstance(item[k], str) and secao not in LIVRES and k != 'ate':
            raise _erro(f'{nome}: {k} é um texto, entre aspas (veio {item[k]!r})')
    return out


def da_casa(home: str) -> dict:
    """O estudio.toml de `home`, conferido e com os padrões; as seções que se repetem são listas."""
    bruto = _se_existe(os.path.join(home, 'estudio.toml'))
    for k in bruto:
        if k not in CAMPOS:
            raise _erro(f'não conheço a seção [{k}] ({", ".join(CAMPOS)})')
    casa = {k: _conferida(k, bruto.get(k, {}), f'[{k}]') for k in CAMPOS if k not in LISTAS}
    for k in LISTAS:
        itens = bruto.get(k, [])
        if not isinstance(itens, list):
            raise _erro(f'use [[{k}]], com dois colchetes')
        casa[k] = [_conferida(k, x, f'[[{k}]]') for x in itens]
    casa['estudio']['nome'] = casa['estudio']['nome'] or CAMPOS['estudio']['nome'][0]
    casa['dono']['nome'] = casa['dono']['nome'] or CAMPOS['dono']['nome'][0]
    sigla = casa['estudio']['sigla'] = _chave('[estudio] sigla', casa['estudio']['sigla'])
    vistas = {sigla}
    for j in casa['jogo']:
        j['chave'] = _chave('[[jogo]] chave', j['chave'])
        if j['chave'] in vistas:
            raise _erro(f'[[jogo]] "{j["chave"]}" repetido' if j['chave'] != sigla else f'[[jogo]] "{sigla}" é a sigla da casa')
        vistas.add(j['chave'])
    urls = {}
    for b in casa['board']:
        b['chave'] = str(b['chave']).strip().upper()
        if b['chave'] not in vistas:
            raise _erro(f'[[board]] "{b["chave"]}" não é a sigla da casa nem a chave de um [[jogo]]')
        if b['chave'] in urls:
            raise _erro(f'[[board]] "{b["chave"]}" repetido')
        urls[b['chave']] = b['url']
        if not b['esforco_forte']:
            del b['esforco_forte']                   # opcional: o board sem ele fica como era
        elif b['chave'] != sigla or b['esforco_forte'] not in ESFORCOS:
            raise _erro(f'[[board]] "{b["chave"]}": esforco_forte "{b["esforco_forte"]}" só vale no board da casa ({sigla}), e é um '
                        f'destes: {", ".join(ESFORCOS)}')
    for x in casa['limpeza_pasta']:
        if '$' in x['pasta']:
            raise _erro(f'[[limpeza_pasta]] "{x["pasta"]}": escreva o caminho, sem variável')
        if x['tipo'] not in ('mockup', 'export'):
            raise _erro(f'[[limpeza_pasta]] "{x["pasta"]}": tipo "{x["tipo"]}" não existe (mockup, export)')
    for j in casa['jogo']:
        if j['board'] is None:
            j['board'] = urls.get(j['chave'], '')
    return casa


def _no_lugar(v, trocas: dict):
    """Uma cópia de `v` com `{estudio}`, `{dono}` e `{sigla}` trocados em todo texto."""
    if isinstance(v, str):
        return RX_LUGAR.sub(lambda m: trocas[m.group(1)], v) if '{' in v else v
    if isinstance(v, dict):
        return {k: _no_lugar(x, trocas) for k, x in v.items()}
    return [_no_lugar(x, trocas) for x in v] if isinstance(v, list) else v


def _com_a_casa(padrao: dict, casa: dict) -> dict:
    """A equipe padrão com o que é da casa: a identidade, as siglas, os modelos, quem muda na equipe e quem lidera cada jogo."""
    est, dono, sigla = casa['estudio'], casa['dono']['nome'], casa['estudio']['sigla']
    d = _no_lugar(padrao, {'estudio': est['nome'], 'dono': dono, 'sigla': sigla})
    d['empresa'] = d.get('empresa', {}) | {'nome': est['nome'], 'ceo': dono, 'figura_ceo': est['figura_ceo']}
    if est['lema']:
        d['empresa']['lema'] = est['lema']
    d['rastreador'] = d.get('rastreador', {}) | {'chaves': [j['chave'] for j in casa['jogo']] + [sigla],
                                                 'chaves_do_estudio': [sigla, INTERNA]}
    for secao in ('escrita', 'leitura', 'execucao'):
        if secao in d:
            d[secao]['chave_estudio'] = sigla
    d['modelos'] = d.get('modelos', {}) | casa['modelos']
    for secao in ('modelo_anterior', 'dono_anterior'):
        if casa[secao]:
            d[secao] = casa[secao]
    pessoas = {f['id']: f for f in d.get('funcionario', [])}
    lidera = {}
    for j in casa['jogo']:
        if j['produtor'] is not None:
            lidera.setdefault(j['produtor'], []).append(j)
    for fid, seus in lidera.items():
        if fid not in pessoas and fid not in [f['id'] for f in casa['funcionario']]:
            raise _erro(f'[[jogo]] "{seus[0]["chave"]}": produtor "{fid}" não está na equipe')
        pessoas[fid] = pessoas.get(fid, {}) | {'jogo': seus[0]['chave'],
                                               'cargo': CARGO_DO_PRODUTOR.format(' e '.join(j['nome'] for j in seus))}
    vistos = set()
    for muda in casa['funcionario']:
        fid = muda['id']
        if fid in vistos:
            raise _erro(f'[[funcionario]] "{fid}" repetido')
        vistos.add(fid)
        for campo, valem in (('setor', [s.get('id') for s in d.get('setor', [])]), ('modelo', d['modelos']), ('esforco', ESFORCOS)):
            if campo in muda and muda[campo] not in valem:
                raise _erro(f'[[funcionario]] "{fid}": {campo} "{muda[campo]}" não existe ({", ".join(map(str, valem))})')
        pessoas[fid] = pessoas.get(fid, {}) | muda
        falta = [k for k in ('nome', 'cargo', 'setor') if not pessoas[fid].get(k)]
        if falta:
            raise _erro(f'[[funcionario]] "{fid}" não está na equipe padrão: para uma pessoa nova, falta {", ".join(falta)}')
    d['funcionario'] = list(pessoas.values())
    return d


def ler(caminho: str, home: str | None = None) -> dict:
    """A configuração a partir do organograma em `caminho`, com o estudio.toml e o trello.toml de `home` (sem ela, a pasta dele)."""
    home = os.path.dirname(os.path.abspath(caminho)) if home is None else home
    d, casa = _abrir(caminho), da_casa(home)
    if d.pop('equipe_padrao', False):
        d = _com_a_casa(d, casa)
    estagios = d.get('estagios') or []
    for j in casa['jogo']:
        if j['estagio'] is None:
            j['estagio'] = estagios[0] if estagios else ''
        elif estagios and j['estagio'] not in estagios:
            raise _erro(f'[[jogo]] "{j["chave"]}": estagio "{j["estagio"]}" fora de estagios ({", ".join(estagios)})')
    trello = _se_existe(os.path.join(home, 'trello.toml'))
    ids = {str(b.get('chave') or '').upper(): b for b in trello.get('board') or []}
    sigla, nomes = casa['estudio']['sigla'], {j['chave']: j['nome'] for j in casa['jogo']}
    d['jogos'] = casa['jogo']
    d['boards'] = [dict(b, nome=nomes.get(b['chave'], casa['estudio']['nome']), tipo='estudio' if b['chave'] == sigla else 'jogo',
                        listas=dict(ids.get(b['chave'], {}).get('listas') or {}),
                        etiquetas=dict(ids.get(b['chave'], {}).get('etiquetas') or {})) for b in casa['board']]
    d['workspace'] = str(trello.get('workspace') or '')
    return d


def esforco_da_casa(org: dict, rotina: str | None, desc: str | None = '') -> str | None:
    """O esforço que o nível forte tem neste trabalho, se ele é interno e o board da casa o diz (`esforco_forte`); None: o de
    sempre. É interno o que leva a chave de um card do estúdio na descrição (com mais de uma chave, vale a primeira) e a rotina que só
    existe para a casa, com ou sem chave: a do primeiro de `setores_do_estudio`, que opera o board dela."""
    esforco = next((b.get('esforco_forte') for b in org.get('boards') or [] if b.get('tipo') == 'estudio'), None)
    if not esforco:
        return None
    rast, rotina = org.get('rastreador') or {}, str(rotina or '').lower()
    dono = next((x.get('funcionario') for x in org.get('delegacao') or [] if str(x.get('rotina') or '').lower() == rotina), None)
    setor = next((f.get('setor') for f in org.get('funcionario') or [] if f.get('id') == dono), dono)
    if setor in (rast.get('setores_do_estudio') or [])[:1]:
        return esforco
    da_casa = {str(k).upper() for k in rast.get('chaves_do_estudio') or []}
    chaves = '|'.join(re.escape(str(k)) for k in {*da_casa, *(rast.get('chaves') or [])})
    achada = re.search(rf'\b({chaves})[\s_-]*\d+\b', str(desc or ''), re.I)
    return esforco if achada and achada[1].upper() in da_casa else None


def carregar(home: str) -> dict:
    """A configuração da casa em `home`. Pasta sem organograma: o do kit, como o painel faz."""
    caminho = os.path.join(home, 'organograma.toml')
    return ler(caminho if os.path.isfile(caminho) else os.path.join(AQUI, 'organograma.toml'), home)


# ------------------------------------------------------------------ `bin/estudio config <campo>`
def valores(home: str) -> dict:
    """O que `config <campo>` alcança: os campos do estudio.toml já com os padrões, os ids do Trello e a conta da equipe."""
    d = carregar(home)
    emp = d.get('empresa', {})
    por = lambda itens, chave: {x[chave]: {k: v for k, v in x.items() if k != chave} for x in itens}
    return {
        'estudio': {k: emp.get(k, '') for k in ('nome', 'lema', 'figura_ceo')} | {'sigla': da_casa(home)['estudio']['sigla']},
        'dono': {'nome': emp.get('ceo', CAMPOS['dono']['nome'][0])},
        'chaves': list(d.get('rastreador', {}).get('chaves') or []),
        'modelos': d.get('modelos', {}),
        'jogo': por(d['jogos'], 'chave'),
        'board': por(d['boards'], 'chave'),
        'workspace': d['workspace'],
        'estagios': d.get('estagios') or [],
        'funcionario': por(d.get('funcionario', []), 'id'),
        'equipe': {'setores': len(d.get('setor', [])), 'pessoas': len(d.get('funcionario', [])), 'rotinas': len(d.get('delegacao', []))},
    }


def valor(v, campo: str):
    """O valor de `campo` ("dono.nome", "board.<CHAVE>.listas.Em produção") em `v`; KeyError com o que existe ali. A chave de um
    jogo ou de um board vale em minúsculas."""
    feito = []
    for parte in campo.split('.'):
        achado = next((p for p in (parte, parte.upper()) if isinstance(v, dict) and p in v), None)
        if achado is None:
            onde = f'"{".".join(feito)}"' if feito else 'config'
            raise KeyError(f'{onde} não tem "{parte}"' + (f': tem {", ".join(v)}' if isinstance(v, dict) else ''))
        v = v[achado]
        feito.append(parte)
    return v


def main(argv: list[str]) -> int:
    home = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.join(os.path.dirname(AQUI), 'estudio')))
    if len(argv) > 1 or argv and argv[0].startswith('-'):
        print('uso: bin/estudio config [campo], ex.: dono.nome, estudio.sigla, chaves, jogo.<CHAVE>.repo, board.<CHAVE>.id', file=sys.stderr)
        return 2
    try:
        v = valores(home)
        v = valor(v, argv[0]) if argv else v
    except KeyError as exc:
        print(f'config: {exc.args[0]}', file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f'config inválida: {exc}', file=sys.stderr)
        return 2
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        print('\n'.join(v))
    else:
        print(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

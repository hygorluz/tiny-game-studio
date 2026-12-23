"""As lições que os subagentes entregam: o bloco `LIÇÕES:` do relatório vai sozinho para uma lista, à espera de
quem grava na base de conhecimento.

- **O gancho** (`bin/estudio hook licoes`) roda em dois momentos. No SubagentStop, guarda o que há no bloco de cada relatório
  do subagente. No PreToolUse do SubagentHandback, a ferramenta que entrega o relatório, recusa uma vez o worker de card
  (`[liga] rotinas_de_card`) que o entrega sem o bloco ou com ele vazio; a segunda entrega passa sempre. Quem termina em
  texto, sem essa ferramenta, é cobrado no SubagentStop. `LIÇÕES: nada` é resposta.
- **O comando** `bin/estudio licoes` lista o que está a gravar, marca o que foi gravado e importa as transcrições de uma
  sessão.

A lista é `licoes.jsonl`, na pasta de dados: uma linha por fato (lição, gravada, cobrada, entregue), só acrescentada. O id
sai do subagente e do texto: ler a mesma transcrição de novo não duplica. Nada aqui escreve na base. Só a biblioteca padrão.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime

import casa
import sistema

PAINEL = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or PAINEL))
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')
DADOS = casa.pasta_de_dados(HOME, os.path.dirname(PAINEL))      # num worktree, a da pasta principal
ROTINAS_DE_CARD = ('card', 'interno')                           # a casa sem [liga] rotinas_de_card
COBRANCA = ('Falta o bloco `LIÇÕES:` no relatório: entregue-o de novo, inteiro, com o bloco no fim, uma linha por lição, '
            'ou `LIÇÕES: nada`.')

# o título do bloco: numa linha dele, ou depois de um ponto no meio de uma; "sem bloco LIÇÕES." não é título
RX_TITULO = re.compile(r'(?:^[ \t#*_>-]*|(?<=[.;] ))li[çc][õo]es\b[ \t*_]*(?:\([^)\n]*\))?[ \t*_]*(?::[ \t*_]*|$)', re.I | re.M)
RX_FIM = re.compile(r'^(?:[ \t]*#{1,6} |[ \t*_]*(?:RESUMO|PRECISA D[OAE]|PRÓXIMO|PRONTO PARA)\b)', re.M)
RX_ITEM = re.compile(r'^(?:[-*•]|\d{1,2}[.)])[ \t]+')
RX_NADA = re.compile(r'(?:nada|nenhuma?)\b(?:\s+(?:nov[ao]|mais|a gravar|além\b.*))?\s*(?:[.,;:(].*)?', re.I | re.S)
RX_PRONTO = re.compile(r'PRONTO PARA INTEGRAR:?\W*([A-Z][A-Z0-9]+-\d+)')
RX_SEGREDO = [
    (re.compile(r'(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASS|SENHA|PWD|KEY|AUTH|CREDENTIAL)[A-Z0-9_]*)=(?:"[^"]*"|\'[^\']*\'|\S+)'), r'\1=***'),
    (re.compile(r'(?i)(authorization:\s*(?:bearer|basic)\s+)\S+'), r'\1***'),
    (re.compile(r'\b(?=\w*\d)(?=\w*[A-Z])\w{32,}\b'), '***'),
]


# ---------------------------------------------------------------- o texto
def bloco(relatorio: str) -> str | None:
    """O que está escrito sob `LIÇÕES:`; '' com o bloco vazio, None sem ele."""
    partes = []
    for m in RX_TITULO.finditer(relatorio or ''):
        resto = relatorio[m.end():]
        fim = min((x.start() for x in (RX_FIM.search(resto), RX_TITULO.search(resto)) if x), default=len(resto))
        partes.append(resto[:fim].strip())
    return '\n'.join(p for p in partes if p) if partes else None


def licoes(texto: str | None) -> list[str]:
    """Uma por item da lista (o que vem recuado, ou sem marca, segue o item de cima); sem itens, o texto é uma só."""
    texto = (texto or '').strip()
    if not texto or (len(texto) < 200 and '\n' not in texto and RX_NADA.fullmatch(RX_ITEM.sub('', texto))):
        return []
    itens: list[list[str]] = []
    for linha in texto.splitlines():
        novo = RX_ITEM.match(linha)
        if novo or not itens:
            itens.append([])
        itens[-1].append(linha[novo.end():] if novo else linha)
    limpos = [' '.join(' '.join(i).split()) for i in itens]
    for rx, sub in RX_SEGREDO:
        limpos = [rx.sub(sub, i) for i in limpos]
    return [i for i in limpos if i.strip('-*_# ') and not re.fullmatch(r'\([^()]*\)[.:]?', i)]      # "(para a base)" não é lição


# ---------------------------------------------------------------- a transcrição
def relatorios(arquivo: str) -> tuple[list[tuple[str, str]], bool]:
    """([(hora, texto)] de cada relatório do subagente, se ele usou o SubagentHandback). Sem a ferramenta, o relatório é o
    último texto dele."""
    entregues, ultimo = [], None
    with open(arquivo, encoding='utf-8', errors='replace') as fh:
        for linha in fh:
            if '"assistant"' not in linha:
                continue
            try:
                d = json.loads(linha)
            except ValueError:                       # linha ainda sendo escrita
                continue
            conteudo = (d.get('message') or {}).get('content') if isinstance(d, dict) and d.get('type') == 'assistant' else None
            for b in conteudo if isinstance(conteudo, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback':
                    entregues.append((str(d.get('timestamp') or ''), str((b.get('input') or {}).get('message') or '')))
                elif b.get('type') == 'text' and str(b.get('text') or '').strip() and not d.get('isApiErrorMessage'):
                    ultimo = (str(d.get('timestamp') or ''), b['text'])
    return entregues or ([ultimo] if ultimo else []), bool(entregues)


def descricao(arquivo: str) -> str:
    try:
        with open(re.sub(r'\.jsonl$', '.meta.json', arquivo), encoding='utf-8') as fh:
            return str(json.load(fh).get('description') or '')
    except (OSError, ValueError, AttributeError):
        return ''


def _local(ts: str) -> str:
    try:
        quando = datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone()
    except ValueError:
        quando = datetime.now().astimezone()
    return quando.isoformat(timespec='seconds')


def do_subagente(arquivo: str, aid: str, org, lidos: list[tuple[str, str]]) -> list[dict]:
    """As lições dos relatórios de um subagente, prontas para a lista."""
    desc = descricao(arquivo)
    pessoa = org.pessoa_da_descricao(desc)
    fatos = []
    for ts, texto in lidos:
        citada = org.rx_card.search(texto)
        pronto = RX_PRONTO.search(texto)
        card = (pronto.group(1) if pronto else org.chave_declarada(desc)
                or (f'{citada.group(1).upper()}-{citada.group(2)}' if citada else ''))
        for li in licoes(bloco(texto)):
            fatos.append({'t': 'licao', 'id': hashlib.sha1(f'{aid}\n{li}'.encode()).hexdigest()[:8], 'ts': _local(ts),
                          'card': card, 'pessoa': pessoa or '', 'rotina': org.rotina(desc), 'aid': aid, 'texto': li,
                          'estado': 'a gravar'})
    return fatos


# ---------------------------------------------------------------- a lista
class Lista:
    def __init__(self, dados: str):
        self.arquivo = os.path.join(dados, 'licoes.jsonl')

    @staticmethod
    def _fatos(linhas) -> list[dict]:
        out = []
        for linha in linhas:
            try:
                f = json.loads(linha)
            except ValueError:
                continue
            if isinstance(f, dict):
                out.append(f)
        return out

    def fatos(self) -> list[dict]:
        try:
            with open(self.arquivo, encoding='utf-8') as fh:
                return self._fatos(fh)
        except FileNotFoundError:
            return []

    def acrescentar(self, escolher) -> list[dict]:
        """`escolher(fatos)` devolve o que entra, com a lista travada: dois ganchos ao mesmo tempo não duplicam."""
        os.makedirs(os.path.dirname(self.arquivo), mode=0o700, exist_ok=True)
        fd = os.open(self.arquivo, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, 'r+', encoding='utf-8') as fh:
            sistema.trancar(fh)
            novos = escolher(self._fatos(fh))
            fh.write(''.join(json.dumps(f, ensure_ascii=False) + '\n' for f in novos))
        return novos

    def guardar(self, licoes_novas: list[dict]) -> list[dict]:
        def escolher(fatos):
            vistos, out = {f.get('id') for f in fatos if f.get('t') == 'licao'}, []
            for li in licoes_novas:
                if li['id'] not in vistos:
                    vistos.add(li['id'])
                    out.append(li)
            return out
        return self.acrescentar(escolher) if licoes_novas else []

    def todas(self) -> list[dict]:
        """As lições, com o estado de agora: "a gravar", ou "gravada" e a entrada que a recebeu."""
        out = {}
        for f in self.fatos():
            if f.get('t') == 'licao':
                out.setdefault(f['id'], dict(f))
            elif f.get('t') == 'gravada' and f.get('id') in out:
                out[f['id']].update(estado='gravada', entrada=f.get('entrada'), gravada_em=f.get('ts'))
        return list(out.values())

    def a_gravar(self) -> list[dict]:
        return [li for li in self.todas() if li['estado'] == 'a gravar']


def cobrada(fatos: list[dict], aid: str) -> bool:
    """O subagente foi cobrado e ainda não terminou desde então?"""
    ultimo = next((f['t'] for f in reversed(fatos) if f.get('aid') == aid and f.get('t') in ('cobrada', 'entregue')), '')
    return ultimo == 'cobrada'


# ---------------------------------------------------------------- o gancho
def gancho(h: dict, dados: str = DADOS, config: str = CONFIG) -> dict | None:
    """O que o gancho responde ao Claude Code: a cobrança, ou None (segue)."""
    evento, aid = h.get('hook_event_name'), str(h.get('agent_id') or '')
    if evento not in ('PreToolUse', 'SubagentStop') or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', aid):
        return None
    if evento == 'PreToolUse' and h.get('tool_name') != 'SubagentHandback':
        return None
    arquivo = os.path.expanduser(str(h.get('agent_transcript_path') or os.path.join(
        os.path.splitext(str(h.get('transcript_path') or ''))[0], 'subagents', f'agent-{aid}.jsonl')))
    if evento == 'SubagentStop' and not os.path.exists(arquivo):      # execução interna do Claude Code: não é de ninguém
        return None
    from motor import Org
    org, lista = Org(config, dados), Lista(dados)
    if evento == 'PreToolUse':
        texto, cobrar = str((h.get('tool_input') or {}).get('message') or ''), True
    else:
        lidos, usou = relatorios(arquivo)
        if not usou and str(h.get('last_assistant_message') or '').strip():
            lidos = [(lidos[-1][0] if lidos else '', str(h['last_assistant_message']))]
        lista.guardar(do_subagente(arquivo, aid, org, lidos))
        texto, cobrar = lidos[-1][1] if lidos else '', bool(lidos) and not usou and not h.get('stop_hook_active')
    de_card = org.rotina(descricao(arquivo)) in (org.liga.get('rotinas_de_card') or ROTINAS_DE_CARD)
    agora = datetime.now().astimezone().isoformat(timespec='seconds')

    def escolher(fatos):
        if cobrada(fatos, aid):
            return [{'t': 'entregue', 'aid': aid, 'ts': agora}] if evento == 'SubagentStop' else []
        return [{'t': 'cobrada', 'aid': aid, 'ts': agora}] if cobrar and de_card and not bloco(texto) else []
    # a cobrança só sai depois de escrita: se não dá para lembrar dela, ninguém é cobrado
    if not any(f['t'] == 'cobrada' for f in lista.acrescentar(escolher)):
        return None
    if evento == 'SubagentStop':
        return {'decision': 'block', 'reason': COBRANCA}
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': COBRANCA}}


# ---------------------------------------------------------------- o comando
def importar(pasta: str, desde: str, ate: str, lista: Lista, org) -> tuple[int, int, int]:
    """(subagentes lidos, lições achadas, lições novas) da pasta de uma sessão, `<projeto>/<sessão>`."""
    subs = os.path.join(pasta, 'subagents')
    lidos, achadas = 0, []
    for nome in sorted(os.listdir(subs)):
        m = re.fullmatch(r'agent-([A-Za-z0-9_-]{1,80})\.jsonl', nome)
        if not m:
            continue
        lidos += 1
        arquivo = os.path.join(subs, nome)
        achadas += [li for li in do_subagente(arquivo, m.group(1), org, relatorios(arquivo)[0])
                    if (not desde or li['ts'][:10] >= desde) and (not ate or li['ts'][:10] <= ate)]
    achadas.sort(key=lambda li: li['ts'])
    return lidos, len({li['id'] for li in achadas}), len(lista.guardar(achadas))


def entrada_valida(entrada: str) -> str | None:
    """O nome da entrada da base que existe, ou `nenhuma: <motivo>`; None no resto."""
    if re.fullmatch(r'nenhuma:\s*\S.*', entrada, re.S):
        return ' '.join(entrada.split())
    nome = os.path.basename(entrada)
    nome = nome if nome.endswith('.md') else nome + '.md'
    pasta = os.path.expanduser(os.environ.get('KB_ENTRADAS') or '')
    return nome if pasta and os.path.isfile(os.path.join(pasta, nome)) else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog='bin/estudio licoes', description='As lições dos subagentes à espera da base de conhecimento.')
    p.add_argument('--conta', action='store_true', help='só quantas estão a gravar')
    p.add_argument('--card', help='só as deste card')
    p.add_argument('--json', action='store_true')
    sub = p.add_subparsers(dest='cmd')
    g = sub.add_parser('gravada', help='marca lições como gravadas')
    g.add_argument('id', nargs='+')
    g.add_argument('--entrada', required=True, help='a entrada da base que as recebeu, ou "nenhuma: <motivo>"')
    i = sub.add_parser('importar', help='põe na lista as lições das transcrições de uma sessão; de novo, não duplica')
    i.add_argument('pasta', help='a pasta da sessão, a que tem `subagents`')
    i.add_argument('--desde', default='', metavar='AAAA-MM-DD')
    i.add_argument('--ate', default='', metavar='AAAA-MM-DD')
    a = p.parse_args(argv)
    lista = Lista(DADOS)
    if a.cmd == 'importar':
        from motor import Org
        try:
            lidos, achadas, novas = importar(a.pasta, a.desde, a.ate, lista, Org(CONFIG, DADOS))
        except OSError as exc:
            print(f'bin/estudio licoes: {exc}', file=sys.stderr)
            return 2
        print(f'{lidos} subagentes lidos: {achadas} lições, {novas} novas na lista')
        return 0
    if a.cmd == 'gravada':
        entrada = entrada_valida(a.entrada)
        if not entrada:
            print(f'bin/estudio licoes: a base não tem a entrada "{a.entrada}". Use o nome de um arquivo dela, ou '
                  '"nenhuma: <motivo>". Nada foi marcado.', file=sys.stderr)
            return 2
        faltam = [x for x in a.id if x not in {li['id'] for li in lista.todas()}]
        if faltam:
            print(f'bin/estudio licoes: não há lição {", ".join(faltam)}. Nada foi marcado.', file=sys.stderr)
            return 2
        agora = datetime.now().astimezone().isoformat(timespec='seconds')
        lista.acrescentar(lambda _: [{'t': 'gravada', 'id': x, 'ts': agora, 'entrada': entrada} for x in dict.fromkeys(a.id)])
        print(f'{len(set(a.id))} marcadas em {entrada}; {len(lista.a_gravar())} a gravar')
        return 0
    todas = [li for li in lista.a_gravar() if not a.card or li['card'] == a.card.upper()]
    if a.json:
        print(json.dumps(todas, ensure_ascii=False, indent=1))
        return 0
    if not a.conta:
        for li in todas:
            print(f'{li["id"]} · {li["ts"][:16].replace("T", " ")} · {li["card"] or "sem card"} · {li["pessoa"] or "sem nome"} · {li["texto"]}')
    print(f'{len(todas)} lições a gravar')
    return 0


if __name__ == '__main__':
    sys.exit(main())

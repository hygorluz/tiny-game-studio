#!/usr/bin/env python3
"""UserPromptSubmit: o subagente desta sessão que caiu por erro vira tarefa de correção.

Toda execução mal sucedida vira tarefa de correção, e o trabalho segue sem passar pelo dono. Na casa, card só para a que
importa: a menor é uma linha na lista única, e quem recebe o texto é que decide. O gancho acha a falha e
entrega à sessão, uma vez só, a tarefa já escrita (título, etiquetas, evidência, pronto-quando) com a rotina que a cria
no board do estúdio (`[escrita].estudio` do organograma). O card nasce pela rotina: o Trello só é escrito pelo conector, que um gancho não alcança.

O que conta como falha:

- subagente cuja transcrição (`<sessão>/subagents/agent-<id>.jsonl`) termina num erro da API (`isApiErrorMessage`), nas
  últimas 24 h. Ele não dispara SubagentStop: a transcrição é o único fato. Retomado e seguindo, deixa de contar;
- o aviso de que subagentes não terminaram porque a sessão anterior caiu, quando chega como prompt.

Falhas da mesma causa (o erro e o modelo) são uma tarefa só; a causa que já virou tarefa nas últimas 24 h pede um
comentário no card dela. O que já foi dito fica em `dados/falhas.json`. O gancho nunca derruba a sessão: com qualquer
erro, sai em silêncio. Ambiente: EMPRESA_HOME, EMPRESA_CONFIG e EMPRESA_DADOS, como os outros ganchos.
"""

import glob
import json
import os
import re
import sys
import time
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.abspath(os.path.expanduser(os.environ.get('EMPRESA_HOME') or os.path.dirname(AQUI)))
CONFIG = os.environ.get('EMPRESA_CONFIG') or os.path.join(HOME, 'organograma.toml')
sys.path.insert(0, os.path.dirname(AQUI))
import casa  # noqa: E402
import config  # noqa: E402
import sistema  # noqa: E402

DADOS = casa.pasta_de_dados(HOME, os.path.dirname(os.path.dirname(AQUI)))      # num worktree, a da pasta principal
JANELA = 24 * 3600
CAUDA = 256 * 1024                       # a última linha da transcrição cabe aqui


def ultima_linha(caminho: str) -> dict:
    with open(caminho, 'rb') as fh:
        fh.seek(max(0, os.path.getsize(caminho) - CAUDA))
        linhas = fh.read().decode('utf-8', 'replace').strip().splitlines()
    try:
        o = json.loads(linhas[-1]) if linhas else {}
    except ValueError:                   # linha ainda sendo escrita
        return {}
    return o if isinstance(o, dict) else {}


def texto_de(o: dict, limite: int = 160) -> str:
    c = (o.get('message') or {}).get('content')
    partes = [x.get('text', '') for x in c if isinstance(x, dict)] if isinstance(c, list) else [str(c or '')]
    return ' '.join(' '.join(partes).split())[:limite]


def quedas_por_api(transcricao: str, desde: float, agora: float) -> list[dict]:
    achadas = []
    for arq in glob.glob(os.path.join(glob.escape(os.path.splitext(transcricao)[0]), 'subagents', 'agent-*.jsonl')):
        if os.path.getmtime(arq) < desde:
            continue
        o = ultima_linha(arq)
        if not o.get('isApiErrorMessage'):
            continue
        quando = datetime.fromisoformat(str(o.get('timestamp')).replace('Z', '+00:00')).timestamp()
        if agora - quando > JANELA:
            continue
        try:
            with open(arq[:-len('.jsonl')] + '.meta.json', encoding='utf-8') as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            meta = {}
        aid = os.path.basename(arq)[len('agent-'):-len('.jsonl')]
        achadas.append({'id': f'{aid}@{o.get("timestamp")}', 'agente': aid, 'quando': quando, 'texto': texto_de(o),
                        'desc': ' '.join(str(meta.get('description') or 'sem descrição').split())[:120],
                        'causa': f'{o.get("error") or "erro da API"} ({meta.get("model") or "modelo não dito"})'})
    return sorted(achadas, key=lambda x: x['quando'])


def quedas_com_a_sessao(prompt: str, agora: float) -> list[dict]:
    if not prompt.lstrip().startswith('<task-notification>'):
        return []
    resumo = re.search(r'<summary>(.*?)</summary>', prompt, re.S)
    if not resumo or "didn't finish before the previous session ended" not in resumo.group(1):
        return []
    nomes = re.findall(r'"([^"]+)"', resumo.group(1))
    ids = re.findall(r'<task-id>(.*?)</task-id>', prompt)
    return [{'id': f'{aid}@sessao', 'agente': aid, 'quando': agora, 'desc': nome[:120],
             'texto': 'não terminou antes de a sessão anterior acabar', 'causa': 'a sessão que os abriu acabou'}
            for aid, nome in zip(ids, nomes)]


def tarefa(causa: str, quedas: list[dict]) -> str:
    n = len(quedas)
    evidencia = '\n'.join(f'- {q["desc"]} · agente {q["agente"]} · {datetime.fromtimestamp(q["quando"]):%d/%m %H:%M} · '
                          f'"{q["texto"]}"' for q in quedas)
    return (f'Título: Execução mal sucedida: {causa} derrubou {n} subagente{"s" if n > 1 else ""}\n'
            f'Lista: "Em produção" · Etiquetas: "Setor: Engenharia Interna", "Tipo: Bug"\n'
            f'Descrição:\nEvidência:\n{evidencia}\n'
            f'Esperado: o subagente termina e devolve o relatório.\nObtido: caiu no meio, sem relatório.\n'
            f'Pronto quando: a causa está dita e tratada (ou evitada na próxima), e o trabalho de cada subagente acima foi '
            f'retomado ou saiu por outro.')


def aviso(quedas: list[dict], causas: dict, rotina: str, agora: float, dono: str) -> str:
    novas, velhas = {}, {}
    for q in quedas:
        antes = causas.get(q['causa'])
        (velhas if antes and agora - antes < JANELA else novas).setdefault(q['causa'], []).append(q)
    partes = [f'Execução mal sucedida nesta sessão. Faça agora, sem esperar o {dono}: (1) registre a falha. Da casa, só vira '
              'card a que importa (`REGRAS.md`): aparece para ele, atrapalha o trabalho (trava alguém, obriga a refazer ou dá um '
              'resultado errado que alguém usa) ou perde dados. A menor é uma linha na lista única, em "Recursos" do board do '
              'estúdio; (2) continue o subagente por '
              'mensagem, ou abra outro no nível que o organograma dá; (3) siga com o resto.']
    if novas:
        partes.append(f'Se importa, card novo no board do estúdio, pela rotina `{rotina}`, com este texto (se não, só a linha, '
                      f'pela mesma rotina):')
        partes += [tarefa(c, qs) for c, qs in novas.items()]
    for c, qs in velhas.items():
        partes.append(f'{c}: a causa já foi registrada às {datetime.fromtimestamp(causas[c]):%H:%M}. Não abra outro card; '
                      f'comente no card dela, ou acrescente à linha da lista, pela rotina `{rotina}`: '
                      + '; '.join(f'{q["desc"]} · agente {q["agente"]}' for q in qs))
    return '\n\n'.join(partes)


def main() -> None:
    h = json.loads(sys.stdin.read())
    org = config.ler(CONFIG)
    rotina = str((org.get('escrita') or {}).get('estudio') or '')
    if not rotina:
        return
    dono = (org.get('empresa') or {}).get('ceo') or 'CEO'
    agora, arq = time.time(), os.path.join(DADOS, 'falhas.json')
    try:
        with open(arq, encoding='utf-8') as fh:
            visto = json.load(fh)
    except (OSError, ValueError):
        visto = {}
    ditas = {k: v for k, v in (visto.get('ditas') or {}).items() if agora - v < 2 * JANELA}
    causas = {k: v for k, v in (visto.get('causas') or {}).items() if agora - v < JANELA}
    quedas = [q for q in quedas_por_api(str(h.get('transcript_path') or ''), agora - JANELA, agora)
              + quedas_com_a_sessao(str(h.get('prompt') or ''), agora) if q['id'] not in ditas]
    if not quedas:
        return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit',
                                             'additionalContext': aviso(quedas, causas, rotina, agora, dono)}}, ensure_ascii=False))
    ditas.update({q['id']: agora for q in quedas})
    for q in quedas:
        causas.setdefault(q['causa'], agora)
    os.makedirs(DADOS, mode=0o700, exist_ok=True)
    tmp = f'{arq}.{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'ditas': ditas, 'causas': causas}, fh, ensure_ascii=False)
    sistema.trocar(tmp, arq)


if __name__ == '__main__':
    try:
        main()
    except Exception:  # noqa: BLE001  (o gancho nunca derruba a sessão)
        pass
    sys.exit(0)

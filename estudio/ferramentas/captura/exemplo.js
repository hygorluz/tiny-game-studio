// O estado de exemplo da captura: tudo o que a foto mostra é inventado e fixo, marcado na tela como inventado.
// Do servidor só passa o cadastro da casa (pessoas, salas, etapas, nome e cor dos jogos), campo por campo. O resto é
// escrito aqui: gargalos, cards, perguntas, feed, números do topo, jogos, passagem e até a hora. Um campo novo do estado
// não entra sozinho: painel/tests/test_exemplo_da_captura.py o acusa pelo nome, e ele se inventa aqui. Duas fotos com
// estados reais diferentes saem iguais. Os dados de verdade se fotografam com "exemplo": false.
// ?jogos=n na url: a foto com n jogos (de 0 a 5). Os primeiros são os da casa, e o que faltar é inventado, sem capa.
// window.__mexer(e): uma mudança que vale para todo estado que chegar; window.__reenviar(): reaplica o último.
(() => {
  // ---- a hora: 15/01/2026, 14:30, parada (no relógio da máquina, para a tela mostrar o mesmo em qualquer uma)
  const Relogio = Date, AGORA = new Relogio(2026, 0, 15, 14, 30).getTime() / 1000, ha = min => AGORA - min * 60;
  window.Date = class extends Relogio { constructor(...a) { if (a.length) super(...a); else super(AGORA * 1000); } static now() { return AGORA * 1000; } };

  // ---- o cadastro: os únicos campos que vêm do servidor (o que ele deixar de mandar sai daqui também)
  const so = (o, ks) => Object.fromEntries(ks.split(' ').filter(k => k in (o || {})).map(k => [k, o[k]])), lista = (l, ks) => (l || []).map(x => so(x, ks));
  const EMPRESA = 'nome ceo lema skills_pontuais comando_operar subagente_nomeado freela figura_ceo', MODELOS = 'forte medio rapido astra emergencia', ETAPA = 'id nome setor dono processo';
  const SETOR = 'id nome cor icone missao sala anexo squad decoracao coordenador', SUBSETOR = 'id nome sala faz';
  const PESSOA = 'id nome nome_interno cargo setor subsetor skills freela entrou', MODELO = 'modelo id esforco rotinas', PONTE = 'modelo id esforco harness', JOGO = 'chave nome engine produtor produtor_nome cor capa capa_grande capa_foco';

  // ---- quem está em quê: 11 trabalhando, 1 à espera, 2 no café; times de 13, 8 e 5. O primeiro de cada time é o produtor
  // do jogo. O quarto e o quinto times só existem na foto com mais jogos que os da casa
  const T = [['produtor','gameplay','gameplay','design','narrativa','arte','arte','audio','tecnologia','qa','devops','arte','gameplay'],
             ['produtor','gameplay','design','arte','tecnologia','qa','pd','audio'], ['produtor','design','arte','publishing','narrativa'],
             ['pmo','design','gameplay','tecnologia'], ['pmo','arte','qa','audio','pd','publishing']];
  const TITULOS = ['Porta do porão com chave', 'Lanterna que apaga no vento', 'Mapa do farol em três andares', 'Tempo da primeira maré', 'Diálogo do faroleiro nos três idiomas',
    'Sprite do carteiro, oito direções', 'Bússola nova na mochila', 'Neblina que esconde a trilha', 'Som do remo na água', 'Entrar na partida pelo convite', 'Vela que acende sozinha'].map(t => t + ' (exemplo)');
  const INVENTADOS = [['EXA', 'Jogo de Exemplo', '#5ad1c8'], ['EXB', 'O Moinho das Marés', '#ffd27a'], ['EXC', 'Trem para Lugar Nenhum', '#7fa8ff'], ['EXD', 'Horta', '#8fd46a'], ['EXF', 'As Sete Lanternas', '#c792ff']]
    .map(([chave, nome, cor]) => ({chave, nome, engine: 'Godot 4', produtor: '', produtor_nome: '', cor, capa: ''}));
  const QUANTOS = new URL(window.location.href).searchParams.get('jogos');
  const JOGOS = [{estagio: 'Alpha', estagio_n: 5, feitos: 6, total: 14, trab: 6, para_ver: 1}, {estagio: 'Protótipo', estagio_n: 2, feitos: 3, total: 9, trab: 3, para_ver: 1}, {estagio: 'Protótipo', estagio_n: 2, feitos: 1, total: 6, trab: 2, para_ver: 0},
    {estagio: 'Conceito', estagio_n: 1, feitos: 0, total: 4, trab: 1, para_ver: 0}, {estagio: 'Beta', estagio_n: 6, feitos: 19, total: 21, trab: 3, para_ver: 1}];

  const card = (chave, titulo, status, etapa, min, mais) => ({card: chave, titulo, rotulo: titulo, status, etapa, prioridade: null, tipo: 'Feature', setor: null, proximo: 'próximo passo de exemplo',
    bloqueio: '', bloqueio_rastreador: false, aguardando: '', aguardando_rastreador: false, interno: false, primeiro: ha(min), toque: ha(min / 4), status_ts: ha(min), lista_anotada: null, lista_dita: null, etapa_desde: ha(min),
    historico: [{ts: ha(min), de: null, para: status, etapa}], horas_min: 0, horas_hoje_min: 0, quadro: true, explicito: true, em_pausa: false, encerrado: etapa === 'entregue', worklogs: {}, func: null, quem: [], prs: [], esperas: [],
    linha: {inicio: ha(min), agora: AGORA, segmentos: [{etapa, ini: ha(min), fim: null, dur: min * 60}], esperas: [], espera_aberta: null, espera_total: 0}, ...mais});

  const pergunta = (j, n, i) => ({card: `${j.chave}-EX${n}`, board: j.chave, jogo: j.nome, titulo: 'Qual caminho para a porta do porão? (exemplo)', url: `https://trello.com/#exemplo-${n}`, numero: n,
    blocos: [['texto', '', '', 'Pergunta de exemplo: nada aqui vem de um board.'], ['sobre', 'Sobre', '', 'a primeira sala do jogo, que hoje abre sem chave.'],
      ['opcao', 'Opção A', 'A', 'a chave fica com o faroleiro. O que você vê: uma conversa antes de a porta abrir.'], ['opcao', 'Opção B', 'B', 'a porta abre com a maré baixa. O que você vê: o jogador espera a água descer.'],
      ['recomendacao', 'Recomendação', '', 'A. A conversa apresenta o faroleiro logo na primeira sala.'], ['enquanto', 'Enquanto isso', '', 'o que não depende da porta continua.'],
      ['depois', 'Depois da resposta', '', 'a Engenharia de Gameplay fecha o card da porta.']].map(([tipo, rotulo, letra, texto]) => ({tipo, rotulo, letra, texto}))
      .concat(i ? [] : [{tipo: 'onde', rotulo: 'Onde ver', letra: '', texto: 'estudio/mockups/exemplo.png', arquivos: [{caminho: 'estudio/mockups/exemplo.png', nome: 'exemplo.png', tipo: 'imagem', url: '/tema/arte/estudio.png'}]}]),
    destrava: [{card: `${j.chave}-EX${20 + i}`, titulo: 'Card que espera a resposta (exemplo)', lista: 'A fazer (marco)', url: '', por: 'depende'}],
    tem_descricao: true, sincronizado: ha(4), conferido: ha(2), respondida_em: null, a_caminho: false, guardada_em: null});

  const uso = q => ({entrada: 40 * q, saida: 9000 * q, cache_escrita: 30000 * q, cache_leitura: 900000 * q, total: 939040 * q, custo: 1.2 * q, chamadas: 12 * q, modelos: {exemplo: 12 * q}, gerente: 0});

  const inventar = real => {
    const setores = (real.setores || []).map(s => ({...so(s, SETOR), subsetores: lista(s.subsetores, SUBSETOR)})), nomeDoSetor = id => setores.find(s => s.id === id)?.nome || id;
    // ---- pessoas: o freela é de um dia de verdade, não do cadastro
    const fs = (real.funcionarios || []).filter(f => !f.freela).map((f, i) => {
      const cfg = f.modelo?.configurado, coord = setores.some(s => s.coordenador === f.id), nivel = 1 + i % 3;
      return {...so(f, PESSOA), estado: 'disponivel', worker: null, card: null, atividade: '', pergunta: null, trabalhos: 0, outros: [], cards: [], desde: ha(95 + 5 * (i % 7)), pausa_ate: 0, erro_em: 0,
        concluiu_em: ha(95 + 5 * (i % 7)), ultimo_resultado: '', ultimo_card: null, hoje: {ferramentas: 0, tarefas: 0, cards: []}, historico: [], consumo: null,
        modelo: cfg ? {configurado: {...so(cfg, MODELO), ...(cfg.ponte ? {ponte: so(cfg.ponte, PONTE)} : {})}, esforco: cfg.esforco ?? null, diverge: false, nome: cfg.id ?? null, fonte: 'configurado', quando: null, em_curso: false, esforco_real: null} : null,
        liga: {nivel, nivel_xp: nivel, bonus: 0, xp: 20 * nivel, de: 20 * (nivel - 1), ate: 20 * (nivel + 2), pct: 33.3, patente: {nome: 'Aldeão', nivel_min: 1, indice: 1, total: 6, proxima: {nome: 'Escudeiro', nivel: 10}}, coordenador: coord,
          cor: setores.find(s => s.id === f.setor)?.cor ?? null, icone: setores.find(s => s.id === f.setor)?.icone ?? '', semana: 10 * nivel, hoje: null, semana_destaque: false, avaliador: null, bonus_hist: [], bonus_semana: false, rh: null}};
    });
    const usados = new Set(), pegar = alvo => { const f = fs.find(x => x.id === alvo && !usados.has(x.id)) || fs.find(x => x.setor === alvo && !usados.has(x.id)); if (f) usados.add(f.id); return f; };
    const daCasa = (real.jogos || []).map(j => so(j, JOGO)), jogos = QUANTOS === null ? daCasa : [...daCasa, ...INVENTADOS].slice(0, +QUANTOS).map(j => ({...j})), chaves = [...(real.rastreador?.chaves || []), ...jogos.map(j => j.chave)].filter((k, i, l) => l.indexOf(k) === i), times = {}, cards = [], ordem = jogos.map(j => j.chave); let n = 0;
    T.forEach((quem, i) => { if (ordem[i]) times[ordem[i]] = quem.map(q => pegar(q === 'produtor' ? jogos[i].produtor || 'pmo' : q)).filter(Boolean); });
    const trab = (f, ch, min) => { n++; const c = card(`${ch}-EX${n}`, TITULOS[n - 1] || 'Card de exemplo', 'Em produção', 'execucao', min + 60, {func: f.id, quem: [f.id]}); cards.push(c);
      Object.assign(f, {estado: 'trabalhando', card: c.card, atividade: 'card de exemplo', desde: ha(min), trabalhos: 1, ultimo_card: c.card, ultimo_resultado: 'resultado de exemplo', hoje: {ferramentas: 10 + n, tarefas: 1, cards: [c.card]},
        historico: [{ts: ha(min), tipo: 'inicio', texto: 'começou: card de exemplo', card: c.card, trabalho: 'card de exemplo', papel: ''}], consumo: {hoje: uso(1 + n % 3), periodo: uso(8 + n), dias: 14}}); };
    // ---- os jogos, na ordem do estudio.toml; os números de cada um são os de JOGOS
    jogos.forEach((j, i) => { const g = times[j.chave] || [], x = JOGOS[i] || JOGOS.at(-1), p = `${j.chave}-EX${31 + i}`, v = `${j.chave}-EX${41 + i}`, aFazer = `${j.chave}-EX${20 + i}`;
      j.time = g.map(f => f.id); if (g[0]) { j.produtor = g[0].id; j.produtor_nome = g[0].nome; }
      g.slice(0, x.trab).forEach((f, q) => trab(f, j.chave, 7 + 11 * q + 3 * i));
      const ver = x.para_ver ? [{card: v, titulo: 'Entrega para você ver (exemplo)', tipo: 'ver'}] : [], perg = {card: p, titulo: 'Qual caminho para a porta do porão? (exemplo)', tipo: 'pergunta'};
      Object.assign(j, {estagio: x.estagio, estagio_n: x.estagio_n, estagios: 8, marco: 'Marco de exemplo', marco_nota: 'Nota de exemplo sobre o marco. Nada aqui vem do jogo de verdade.', repo: '', board: '',
        progresso: {feitos: x.feitos, total: x.total, pct: Math.round(100 * x.feitos / x.total)}, listas: {'A fazer (marco)': x.total - x.feitos - x.trab, 'Em produção': x.trab, 'Concluído': x.feitos, 'Perguntas para você': 1},
        sincronizado: ha(4), conferido: ha(2), perguntas: 1, para_ver: x.para_ver, setores: [[nomeDoSetor('gameplay'), 3], [nomeDoSetor('arte'), 2], [nomeDoSetor('qa'), 1]], espera: [perg, ...ver], trabalhando: [], aguardando: [], testes: []});
      cards.push(card(aFazer, 'Card que espera a resposta (exemplo)', 'A fazer (marco)', 'entrada', 300), card(p, perg.titulo, 'Perguntas para você', 'execucao', 200, {aguardando: 'sua resposta (Perguntas para você)', aguardando_rastreador: true}));
      for (const e of ver) cards.push(card(e.card, e.titulo, 'Na main · para você ver', 'cliente', 150));
      cards.push(card(`${j.chave}-EX${51 + i}`, 'Card pronto (exemplo)', 'Concluído', 'entregue', 240)); });
    const ch = ordem[0], a = (times[ch] || [])[7], preso = `${ch}-EX60`, parado = `${ch}-EX61`;
    if (a) { Object.assign(a, {estado: 'aguardando', card: ch + '-EX90', pergunta: 'pergunta de exemplo', desde: ha(10), trabalhos: 1}); cards.push(card(a.card, 'Passos na escada (exemplo)', 'Em produção', 'execucao', 70, {func: a.id, quem: [a.id]})); }
    if (ch) cards.push(card(preso, 'Escada do porão (exemplo)', 'Bloqueado', 'execucao', 180, {bloqueio: 'espera a arte da escada (exemplo)', bloqueio_rastreador: true}), card(parado, 'Poço do jardim (exemplo)', 'Em produção', 'execucao', 3000));
    fs.filter(f => !usados.has(f.id)).slice(0, 2).forEach(f => { f.estado = 'pausa'; f.pausa_ate = AGORA + 600; });
    // ---- o que a casa mostra em volta
    const perguntas = jogos.map((j, i) => pergunta(j, 31 + i, i)), gargalos = !ch ? [] : [
      {chave: 'bloqueio:' + preso, tipo: 'bloqueio', nivel: 'critico', setor: 'pmo', card: preso, texto: `${preso} bloqueado: espera a arte da escada (exemplo)`, acao: 'destravar ou registrar quem resolve'},
      {chave: 'parado:' + parado, tipo: 'parado', nivel: 'atencao', setor: 'pmo', card: parado, texto: `${parado} parado há 2 dias úteis (exemplo)`, acao: 'retomar ou devolver à fila'}];
    const porHora = Array.from({length: 24}, (_, h) => h < 9 || h > 14 ? {} : Object.fromEntries(setores.map((s, i) => [s.id, 4 + (7 * i + 5 * h) % 23]))), soma = o => Object.values(o).reduce((x, y) => x + y, 0);
    const porSetor = Object.fromEntries(setores.map(s => [s.id, porHora.reduce((x, o) => x + (o[s.id] || 0), 0)]));
    for (const s of setores) { const g = fs.filter(f => f.setor === s.id); s.funcionarios = g.map(f => f.id); s.ferramentas_hoje = porSetor[s.id];
      s.liga = {nivel_medio: g.length ? +(g.reduce((x, f) => x + f.liga.nivel, 0) / g.length).toFixed(1) : 0, xp_semana: g.reduce((x, f) => x + f.liga.semana, 0), xp_total: g.reduce((x, f) => x + f.liga.xp, 0)}; }
    const nosCards = fs.filter(f => f.card), base = fs.find(f => f.setor === real.setor_base), FEITOS = [['inicio', 'começou: card de exemplo'], ['skill', 'consultou a base de conhecimento (exemplo)'], ['fim', 'concluiu: card de exemplo']];
    const feed = nosCards.map((f, i) => { const [tipo, texto] = f.estado === 'aguardando' ? ['aguardando', 'aguarda você: pergunta de exemplo'] : FEITOS[i % 3]; return {id: i + 1, ts: ha(5 * (nosCards.length - i)), tipo, texto, func: f.id, nome: f.nome, setor: f.setor, card: f.card, trabalho: 'card de exemplo', papel: ''}; });
    const gerente = base ? {sid: 'exemplo', nome: base.nome, estado: 'trabalhando', ouvindo: false, escuta: true, primeiro_turno: false, pergunta: null, pergunta_ts: null, pergunta_card: null, fila: [], guardada_em: null, respostas_guardadas: [], na_fila: null, entregue_em: ha(6)} : null;
    return {seq: 1, agora: AGORA, dia: '2026-01-15', ultimo_evento: ha(1), ultima_sync_jira: ha(2), sync_boards: Object.fromEntries(chaves.map(k => [k, ha(2)])), consumo_em: {gerado: ha(6), recalculando_desde: null},
      empresa: so(real.empresa, EMPRESA), rastreador: {chaves, url_card: ''}, setor_base: real.setor_base ?? null, recepcao: real.recepcao ?? null, tema: !!real.tema,
      modelos: so(real.modelos, MODELOS), etapas: lista(real.etapas, ETAPA), setores, funcionarios: fs, jogos, cards, perguntas, gargalos, feed, gerente, recados_em_espera: null, conversa: {versao: 1}, versao_pagina: 'exemplo', prs: [], prontos: [], alertas: [], revisao_time: null,
      expediente: {aberto: true, modo: 'sessao', inicio: '', fim: '', dias: [1, 2, 3, 4, 5, 6, 7], abriu: ha(270), fecha: null, proxima_abertura: null, ronda_min: 30, operacao: {ultimo: ha(20), sinal: ha(1), tipo: 'ronda', resumo: 'ronda de exemplo', abertura: ha(270), fechamento: ha(900)}},
      kb: {total: 40, hoje: 2, recentes: [{titulo: 'entrada de exemplo', ts: ha(45)}, {titulo: 'outra entrada de exemplo', ts: ha(130)}]},
      sessoes: base ? [{sid: 'exemplo', func: base.id, nome: base.nome, estado: 'trabalhando', card: null, atividade: 'ronda de exemplo', pergunta: null, espera_tipo: null, parado_em: null, ultimo: ha(1), repo: 'exemplo', pode_responder: false, gerente: true}] : [],
      liga: {ativa: true, destaque: null, dias_avaliados: 5, bonus_nome: 'Relíquia', bonus_icone: '🏆', bonus_top: 5, bonus_primeiro: 2},
      ronda: {ts: ha(20), ativos: gargalos.length, itens: gargalos.map(g => ({...g})), itens_ts: ha(20), intervalo_min: 10},
      stats: {por_hora: porHora.map(soma), por_hora_setor: porHora, por_setor: porSetor},
      kpis: {cards_ativos: cards.filter(c => !c.encerrado).length, prs_abertos: 0, prs_aprovados: 0, horas_hoje_min: 0, ativo_hoje_min: 210, subagentes_hoje: 12, decisoes_hoje: 3, alertas: 0, kb_total: 40, kb_hoje: 2}};
  };
  // O que se conta sai da gente e das perguntas que a cena vai mostrar, já com a mudança do trabalho de foto: a
  // faixa de cada jogo pela mesma regra do servidor (`ativos`, em painel/jogos.py: quem está num card do jogo), a sala e o topo.
  const contar = e => { const em = q => e.funcionarios.filter(f => f.estado === q), abertas = (e.perguntas || []).filter(p => !p.respondida_em).length;
    for (const j of e.jogos) for (const q of ['trabalhando', 'aguardando']) j[q] = em(q).filter(f => String(f.card || '').startsWith(j.chave + '-')).map(f => f.id);
    for (const s of e.setores) s.ativos = [...em('trabalhando'), ...em('aguardando')].filter(f => f.setor === s.id).length;
    Object.assign(e.kpis, {trabalhando: em('trabalhando').length, trabalhos: em('trabalhando').reduce((x, f) => x + 1 + (f.outros || []).length, 0), aguardando: em('aguardando').length + abertas + (e.gerente?.pergunta ? 1 : 0), perguntas: abertas, perguntas_respondidas: (e.perguntas || []).length - abertas});
    return e; };
  const AE = EventSource.prototype.addEventListener;
  EventSource.prototype.addEventListener = function (tipo, fn, o) {
    if (tipo === 'open' || tipo === 'error') return AE.call(this, tipo, fn, o);
    if (tipo !== 'estado') return;                                   // outro aviso do servidor também seria dado de verdade
    const w = ev => { window.__cru = ev.data; let e = inventar(JSON.parse(ev.data)); if (window.__mexer) e = window.__mexer(e) || e; window.__eUltimo = contar(e); fn({data: JSON.stringify(e)}); };
    window.__reenviar = () => w({data: window.__cru});
    return AE.call(this, tipo, w, o); };

  // ---- o que a página pede fora do estado: nada de /api/ sai daqui nem chega ao servidor; a arte do tema segue de verdade
  const FORA = 'Exemplo: esta aba não tem dado inventado. Para fotografá-la com os dados do painel, use "exemplo": false.';
  const PASSAGEM = {dia: '2026-01-14', arquivo: 'exemplo', gerado: ha(900), painel: false, texto: '# Passagem de exemplo\n\n## Feito ontem\n\n- Card de exemplo pronto\n\n## O que será feito hoje\n\n- Card de exemplo a fazer\n'};
  const API = {'/api/token': {token: 'exemplo'}, '/api/guardadas': {sessoes: {}, perguntas: {}}, '/api/consumo': {carregando: true, recalculando_desde: ha(6)}, '/api/liga': {carregando: true}, '/api/relatorios': {dias: []}, '/api/relatorio': {erro: FORA}, '/api/relatorio.md': FORA, '/api/passagem': PASSAGEM};
  const MSG = (id, min, de, texto, via = 'chat', sobre = '') => ({id, ts: ha(min), de, via, texto, sobre});
  API['/api/conversa'] = {mais: false, mensagens: [
    MSG('e6', 4, 'gerente', 'A ponte levadiça está na main. **O que mudou na tela:**\n\n- **Corrente:** desce junto com a ponte.\n- **Som:** uma batida só, no fim.\n\n| Card | Onde está |\n|---|---|\n| Ponte | pronta |\n| Sino da torre | no crítico |\n\nO card está em https://trello.com/c/exemplo. Nada espera por você.'),
    MSG('e5', 22, 'gerente', 'Ronda das 14:08: nada mudou.'), MSG('e4', 40, 'dono', 'Como está a ponte?'), MSG('e3', 65, 'gerente', 'O sino da torre voltou para a produção: o crítico viu a corda solta. Refaço e aviso.'),
    MSG('e2', 1500, 'dono', 'Pode seguir com o sino.', 'painel'), MSG('e1', 1530, 'gerente', 'Abri o card do sino da torre.')]};
  const pedir = window.fetch;
  window.fetch = function (alvo, op) {
    const rota = new URL(String(alvo?.url || alvo), window.location.href).pathname, metodo = String(op?.method || alvo?.method || 'GET').toUpperCase();
    if (!rota.startsWith('/api/')) return pedir.call(window, alvo, op);
    const responder = (corpo, status) => Promise.resolve(new Response(typeof corpo === 'string' ? corpo : JSON.stringify(corpo), {status}));
    if (metodo !== 'GET') return responder({erro: 'Exemplo: nada sai desta página para o painel.'}, 409);
    if (!(rota in API)) return responder({erro: `Exemplo: ${rota} não tem resposta inventada em exemplo.js.`}, 404);
    // a passagem já lida: o botão "Na sua mesa" aparece e a folha não cobre a cena (o perfil do Chrome da captura é descartável)
    if (rota === '/api/passagem') try { window.localStorage.setItem('empresa-passagem-lida', `${PASSAGEM.arquivo}@${Math.round(PASSAGEM.gerado)}`); } catch (_) {}
    return responder(API[rota], 200); };

  document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style');
    s.textContent = "#aovivo-t{font-size:0 !important} #aovivo-t::after{content:'EXEMPLO · dados inventados';font-size:16px;color:#ffd27a} #aovivo .ponto{display:none}";
    document.head.appendChild(s); });
})()

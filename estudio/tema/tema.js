'use strict';
/* Tema do estúdio para o painel: a direção C, o estúdio em pixel art visto de cima.
   O servidor injeta este arquivo depois do script do painel (painel/servidor.py, com_tema), então os nomes do painel
   (estado, setorDe, funcDe, esc, abrirFunc...) estão à mão. O painel só conhece o contrato de instalarTema().

   O prédio é um só e as salas são dos setores: todos os jogos as dividem. O time de um jogo é o produtor dele mais
   quem tem card aberto do jogo (estado.jogos[].time, calculado em painel/jogos.py).

   Na URL: ?tela=jogos, ?time=FAR, ?sala=arte (abre já na lente), ?parado=1 (sem caminhada), ?semente=n e ?passo=1
   (o tempo da cena só anda com temaAvancar(segundos): é como as capturas tiram quadros a passo fixo). */
(function () {
const QS = new URLSearchParams(location.search);
const PARADO = QS.has('parado') || matchMedia('(prefers-reduced-motion: reduce)').matches;
const A_PASSO = QS.has('passo');      // o relógio da cena fica parado até temaAvancar()

// ---------------------------------------------------------------- a pintura e as medidas dela
// arte/estudio.png tem 755x443 e é mostrada em dobro: tudo abaixo está nesse espaço de 1510x886.
// O corredor de cima tem 36 px de piso na frente do balcão da recepção e do canto do café: vai de y 304 a 440.
const W0 = 1510, H = 886;
// As palavras do dono sobre a cara do painel, com a data e o card, estão em estudio/decisoes/painel.md; aqui fica o motivo
// técnico, e a chave do card leva de um ao outro.
// A sala do CEO é uma ala nova, arte/ala.png (150x443), colada à direita do
// prédio: a cena cresce 300 px. Ela só aparece quando a cena com ela cabe na mesma escala inteira da cena sem ela;
// senão some, e o CEO e quem espera por ele ficam na Direção, como antes. Entra-se nela pela passagem do corredor do
// Café, até a passadeira (x 51 a 94 da ala).
const ALA = 300;
let W = W0, comAla = false;
const TRONO = [1656, 274];                 // o lugar do CEO no trono: o eixo do trono é o x 73 da ala, e a sola fica 6 px acima deste y
// No trono o CEO tem desenho próprio, de corpo inteiro: arte/<figura>-trono.png. `pe` é a sola no meio da figura, como
// nas folhas do elenco, e com o TRONO acima ela cai em (73, 134) da ala, seja qual for o tamanho do desenho.
const NO_TRONO = {quadro: [60, 72], pe: [30, 70]};
const FILA_ALA = [1656, 452];              // no eixo do trono: quem espera o CEO fica de pé na passadeira, ao pé dos degraus (a bandeira fica nos degraus, não na mesa)
const MESA_ALA = [18, 115, 111, 48, 324];  // a mesa do CEO e o que está nela (ala-frente.png): x, y, largura, altura, linha do chão
const PAPEIS = [54, 130, 58, 17];          // o livro e as folhas em cima dela, em px da ala: o clique abre o relatório
// A escala da cena num palco de w x h px, para uma cena de `larg` px: o maior número inteiro de pixels da tela por pixel
// da pintura em que o prédio cabe inteiro. Só quando nem a letra dos nomes (16 px, 1 da fonte para 1 da tela) caberia
// inteira a cena encolhe por um número quebrado, suavizada. Numa tela 2x a letra continua inteira com a cena na metade
// do desenho: é o caso de 1440x900, que até o EST-nn saía suavizado em 0,68.
function escalaDaCena(w, h, larg, dpr) {
  const cabe = Math.min(w / larg, h / H), passo = 1 / (2 * dpr), firme = Math.floor(cabe / passo + 1e-6) * passo;
  return firme >= Math.min(.75, 1 / dpr) - 1e-6 ? firme : cabe;
}
const letraInteira = (v, dpr) => v * dpr >= 1 - 1e-6 && Math.abs(v * dpr - Math.round(v * dpr)) < .01;
// As laterais do palco: numa tela de 3440 px o prédio, em escala inteira, ocupa 1810 de 3030 px, e a seguinte
// (3x) não cabe na altura. Nos 610 px de cada lado entram dois quadros na parede, os mesmos da aba Jogos em ponto menor: um
// por jogo e o "Para você". Devolve quanto cada coluna fica da borda do palco, ou null onde ela não cabe.
const LADO = 470, FOLGA_LADO = 24;
const ladoDoPalco = (sobra, base) => base >= 1 && base < 1.5 && sobra >= LADO + 2 * FOLGA_LADO ? Math.round((sobra - LADO) / 2) : null;
if (typeof instalarTema !== 'function') globalThis.temaEscala = {escalaDaCena, letraInteira, ladoDoPalco, W0, H, ALA, LADO};
const COL = [[14, 296], [314, 596], [616, 896], [916, 1196], [1218, 1498]];       // [x0, x1] de cada coluna de salas
const FIL = [[98, 206, 304], [440, 552, 636], [696, 788, 876]];                   // [alto da divisória, alto do tapete, fim do tapete]
const ZONAS = [
  ['diretoria', 0, 0], ['pmo', 0, 1], ['design', 0, 2], ['narrativa', 0, 3], ['conhecimento', 0, 4],
  ['arte', 1, 0], ['audio', 1, 1], ['gameplay', 1, 2], ['tecnologia', 1, 3], ['qa', 1, 4],
  ['devops', 2, 0], ['publishing', 2, 1], ['pd', 2, 2], ['interno', 2, 3], ['vaga', 2, 4],
];
const PISTA = [340, 682];          // onde se anda nos dois corredores (y dos pés): no piso, abaixo do pé das muretas
const PORTA = [44, 392];           // a porta de entrada, no corredor de cima: quem muda de corredor passa por ela
const PORTA_DIRECAO = 160;         // a porta dupla de vidro da Direção: só se entra e se sai da sala por ela
// O que a pintura tem NA FRENTE de quem passa por trás: o balcão da recepção, as plantas do corredor do meio e o canto
// do café. arte/frente.png são esses pixels recortados da própria pintura. Cada peça: x, y, largura e altura em pixels
// da arte, e a base em y do mundo (quem tem os pés acima da base é desenhado atrás dela).
const FRENTE = [[41, 161, 91, 39, 398], [138, 317, 22, 34, 702], [281, 317, 26, 34, 702], [433, 317, 26, 34, 702], [585, 317, 24, 31, 702], [558, 162, 50, 39, 400], [635, 160, 114, 41, 400]];
// onde fica quem está no café: no piso do corredor, ao lado do canto do café (o piso da frente dele fica livre)
const CAFE = [[1140, 402], [1310, 402], [1430, 402], [1196, 402], [1370, 402], [1476, 402]];      // dentro do café, na frente do balcão e do sofá; o caminho da porta do Conhecimento (x 1218 a 1268) fica livre
const RECEPCAO = [348, 368];
// O lugar da Recepção do Trello (a Lucy): de pé atrás do balcão, ao lado do monitor, com o rosto e os
// ombros acima do tampo. Os pés ficam acima da linha do chão do balcão (398): ele passa na frente dela. Atrás do
// monitor e da placa sobrava só a cabeça, em cima da parede da Direção, e ela parecia atravessar a parede.
const BALCAO = [158, 366];
const PLACA_REC = 352;             // o alto da placa da recepção, na frente do balcão: o tampo começa em 352, e a cabeça de quem passa na frente, em 370
// A recepção e o café são salas sem setor no corredor de cima, com o clique, o destaque e a câmera das outras:
// [id, nome, x0, x1] do mundo; as duas
// vão do fim das salas de cima (304) à parede das do meio (440).
const CANTOS = [['recepcao', 'Recepção', 14, 302], ['cafe', 'Café', 1114, 1498]];
const VEL = 80, VEL_PASSEIO = 36;  // px por segundo: quem vai a algum lugar, e quem só estica as pernas
const CORES_TIME = ['#ef4b5a', '#ff8f3c', '#ff74c8', '#4fd1b8', '#b79bff'];

const novo = (tag, cls, html, pai) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; if (pai) pai.appendChild(e); return e; };
const par = v => Math.round(v / 2) * 2;
const lim = (v, a, b) => Math.max(a, Math.min(b, v));
const curto = n => n.startsWith('Engenharia de ') ? n.slice(14) : n.startsWith('Engenharia ') ? 'Eng. ' + n.slice(11) : n.split(' e ')[0];
// As bandeiras de uma fila de mesas não passam das paredes da sala: quatro com chave de três dígitos e "+N" pedem
// 372 px, e a sala tem 286 (o anexo, 278). Sem lugar, vale a primeira destas que couber: a de quem está sem card perde palavras do fim e
// fica com a primeira; a borda de dentro aperta 2 px de cada lado; o "+N" desce para a mesa da pessoa (`naMesa`); e só então
// a de quem está sem card vira "…". A chave fica inteira.
// Cada fala traz `txt`, `mais` (o "+N") e `semCard`; `mede` é a largura do texto na letra da cena.
const FOLGA_FALA = 16, FOLGA_JUSTA = 12;
const APERTO = 6;      // o quanto o crachá justo encolhe (.cracha.justo na folha; `apertar`)
const MINIMO = 12;     // o que o crachá mínimo tem além do texto (.cracha.minimo): só as bordas, sem o ponto do estado
// De onde a onde vai a sala na pintura, em px do mundo: entre as paredes, e nas pontas do prédio entre os pilares de fora
// (px 4 a 7 e 748 a 751 da pintura). No Áudio e no QA a esquerda é a divisória do corredor de ligação.
const entreAsParedes = s => s.fixa ? [s.x0, s.x1] : [s.x0 + (LIGACAO[s.id] ? 0 : s.c ? -2 : 2), s.x1 + (s.c < 4 ? 4 : -4)];
// A frase de quem está sem card, no tamanho do balão. O corte por 16 letras parava onde caísse: de 7.731 balões de três dias,
// 46% acabavam em "Lendo o…", "Rodando um…", "Procurando uma…". Agora ele para numa palavra que diz algo e tenta, nesta ordem: a frase
// inteira; a forma curta, se ela é uma das fixas do painel; as primeiras palavras; as mesmas sem os artigos, quando sobraria uma só; e o
// começo da palavra comprida, até um hífen ou ponto. A frase inteira está na lista da sala e na ficha.
const LARGURA_FRASE = 138, LARGURA_MAXIMA = 160;      // px do texto: a maior que o corte por letras dava, e a de quem ficaria com uma palavra só
const ARTIGOS = new Set('o a os as um uma uns umas outro outra outros outras seu sua seus suas'.split(' '));
const LIGACOES = new Set(('de da do das dos em no na nos nas num numa ao aos à às por pelo pela pelos pelas para pra pro com sem sob sobre entre até ' +
  'desde contra e ou que se mas').split(' '));
const SOLTAS = new Set([...ARTIGOS, ...LIGACOES, ...('como quando onde porque nem meu minha meus minhas este esta esse essa estes estas deste desta ' +
  'neste nesta desse dessa nesse nessa aquele aquela cada todo toda todos todas qual quais quem quanto quantos não já só ainda mais menos muito tão ' +
  'dois duas três quatro cinco seis sete oito nove dez primeiro primeira segundo segunda último última próximo próxima novo nova').split(' ')]);
// as frases de painel/textos.py de que, cortadas, sobraria só o verbo
const CURTAS = {'Procurando uma ferramenta': 'Busca ferramenta', 'Entregando o relatório': 'Fazendo a entrega', 'Cuidando das travas da máquina': 'Cuida das travas',
  'Organizando as tarefas': 'Arruma as tarefas', 'Mexendo em arquivos': 'Mudando arquivos', 'Cancelando um agendamento': 'Cancelando rotina', 'Pesquisando na internet': 'Na internet'};
const semSinal = p => (p || '').toLowerCase().replace(/[^\p{L}\d]/gu, '');
// Número sem o nome do que conta ("Rodar os 21…") também é solto; o que vem depois do nome ("o lote 18…") e o "de novo", não.
const ehSolta = (ps, k) => { const p = semSinal(ps[k]), antes = semSinal(ps[k - 1]);
  return !p || SOLTAS.has(p) && !(p === 'novo' && antes === 'de') || /^\d+$/.test(p) && (SOLTAS.has(antes) || /([aei]r|ndo)$/.test(antes)); };
// O começo de um nome de arquivo só vale com uma palavra dentro: "05-sala…" diz algo; "d03a…" e "EST…", não.
const dizAlgo = (p, inteiro) => !/^[A-Z]{2,4}-\d/.test(inteiro) && p.split(/[-_.]/).some(x => /^\p{L}{3,}$/u.test(x));
// `cabe` diz se um texto cabe. Volta vazia quando nem a primeira palavra cabe, ou quando ela sozinha não diz nada ("No…").
function fraseCurta(frase, cabe) {
  if (cabe(frase)) return frase;
  if (CURTAS[frase] && cabe(CURTAS[frase])) return CURTAS[frase];
  const t = frase.replace(/\S*\/(?=[^\s/]*\.\w)/g, ''); if (cabe(t)) return t;      // do arquivo, só o nome
  const corta = ps => {
    for (let n = ps.length - 1; n > 0; n--) {
      while (n && ehSolta(ps, n - 1)) n--;
      const r = ps.slice(0, n).join(' ').replace(/[^\p{L}\d]+$/u, '') + '…'; if (n && cabe(r)) return r;
    }
    return '';
  };
  const ps = t.trim().split(/\s+/), a = corta(ps); if (a.includes(' ')) return a;
  // em "o que" e "um de cada vez" o artigo faz falta
  const sem = ps.filter((p, k) => !k || !ARTIGOS.has(p.toLowerCase()) || LIGACOES.has(semSinal(ps[k + 1]))), b = cabe(sem.join(' ')) ? sem.join(' ') : corta(sem);
  if (b.includes(' ')) return b;
  const k = a ? 1 : 0, partes = (sem[k] || '').split(/(?=[-_.])/);
  for (let n = partes.length - 1; n > 0; n--) { const p = partes.slice(0, n).join(''), r = [...sem.slice(0, k), p].join(' ') + '…'; if (dizAlgo(p, partes.join('')) && cabe(r)) return r; }
  return a;
}
const soUmaPalavra = t => /^\S*…$/.test(t);
function fraseDoBalao(frase, mede, podeCrescer) {
  const ate = px => fraseCurta(frase, t => mede(t) <= px), r = ate(LARGURA_FRASE);
  if (podeCrescer && (!r || soUmaPalavra(r))) return ate(LARGURA_MAXIMA) || r || pelasLetras(frase, mede);
  return r || pelasLetras(frase, mede);
}
// uma palavra só, maior que o balão, e sem hífen nem ponto: não há onde parar
function pelasLetras(frase, mede) { let n = frase.length - 1; while (n > 1 && mede(frase.slice(0, n) + '…') > LARGURA_FRASE) n--; return frase.slice(0, n) + '…'; }
// Diz se coube. Com `soMesa`, o "+N" vai para a mesa de qualquer jeito. O que a sala cheia tira, nesta ordem (`ate`): 0, palavras
// de frase já cortada, enquanto ficam duas; 1, até ficar uma; 2, a que não se entende com uma ("Nos…") vira "…"; 3, só então corta
// a frase que cabia inteira. Não bastou: 4, as cortadas viram "…", e 5, por fim, as inteiras. O lugar que sobrar volta para quem
// perdeu mais palavras: nenhuma cresce à custa de uma que cabia inteira.
function caberNaSala(falas, espaco, mede, podeMesa, soMesa) {
  const toda = f => f.frase || f.txt, inteira = f => f.dito === toda(f), palavras = t => t === '…' ? 0 : t.includes(' ') ? 2 : 1;
  const sobra = () => espaco - falas.reduce((a, f) => a + f.w + 4, -4);
  const tentar = (borda, naMesa, ate, soLargura) => {
    const diz = (f, t) => { f.dito = t; f.w = mede(t) + borda; };
    for (const f of falas) { diz(f, f.txt + (naMesa ? '' : f.mais || '')); f.naMesa = naMesa && !!f.mais; }
    while (sobra() < 0) {
      const menores = falas.filter(f => f.semCard && f.dito !== '…').map(f => { const t = fraseCurta(toda(f), t => mede(t) < mede(f.dito)) || '…', n = palavras(t);
        return {f, t, perde: inteira(f) ? (ate === 5 || palavras(f.dito) === 1 ? 5 : 3) : n ? 2 - n : palavras(f.dito) === 1 ? 4 : 2}; })
        .filter(m => m.perde <= ate).sort((a, b) => !soLargura && a.perde - b.perde || b.f.w - a.f.w);
      // com alguém já em "…", nenhuma inteira é cortada antes de as outras chegarem lá
      if (!menores.length || menores[0].perde === 3 && [menores[0].t, ...falas.map(f => f.dito)].includes('…')) return false;
      diz(menores[0].f, menores[0].t);
    }
    for (const f of falas.filter(f => f.semCard && f.dito !== f.txt).sort((a, b) => palavras(a.dito) - palavras(b.dito) || a.w - b.w)) {
      const max = Math.min(mede(f.txt), mede(f.dito) + sobra()), t = fraseCurta(toda(f), t => mede(t) <= max); if (mede(t) > mede(f.dito)) diz(f, t);
    }
    return true;
  };
  // o "+N" só sai da bandeira quando nem com a primeira palavra de cada um todos cabem
  const primeira = f => { const [p, ...resto] = toda(f).split(/\s+/); return resto.length ? p.replace(/[,.;:]+$/, '') + '…' : f.txt; };
  const cabemAsPrimeiras = naMesa => falas.reduce((a, f) => a + mede(f.semCard ? primeira(f) : f.txt + (naMesa ? '' : f.mais || '')) + FOLGA_JUSTA + 4, -4) <= espaco;
  const mudos = () => falas.filter(f => f.dito === '…').length, J = FOLGA_JUSTA;
  const passos = [[FOLGA_FALA, false, 0], [J, false, 0], [FOLGA_FALA, false, 1], [J, false, 1], [J, false, 3], [J, false, 5], [J, true, 0], [J, true, 1], [J, true, 3], [J, true, 5]];
  for (const [borda, naMesa, ate, fim] of [...passos, [J, false, 5, true], [J, true, 5, true]]) {
    if ((naMesa ? !podeMesa : soMesa) || !fim && !cabemAsPrimeiras(naMesa) || !tentar(borda, naMesa, ate)) continue;
    if (ate < 5) return true;
    // no aperto, tirar sempre da mais larga deixa menos gente em "…": vale quando não custa nenhuma frase inteira
    const ficaram = falas.filter(inteira), n = mudos(); tentar(borda, naMesa, ate, true);
    if (mudos() >= n || !ficaram.every(inteira)) tentar(borda, naMesa, ate);
    return true;
  }
  return false;
}
// Nem apertadas cabem (quatro chaves de três dígitos pedem 284 px, e o QA tem 220): uma sim, uma não, a bandeira sobe para
// uma segunda altura, na parede livre abaixo da placa da sala, e a ponta dela vira um fio que desce até a pessoa. As de baixo
// ficam cada uma entre dois fios, e o "+N" de todas vai para a mesa.
const SOBE_FALA = 26, MEIO_FIO = 6;       // px que ela sobe; metade do fio (4) e 2 de ar até a bandeira ao lado
function emDuasAlturas(falas, x0, x1, mede) {
  const altas = falas.filter((_, k) => k % 2);
  caberNaSala(altas, x1 - x0, mede, true, true); enfileirar(altas, x0, x1);
  for (const f of altas) { f.alta = true; f.fio = f.l + lim(f.x - f.l, 8, f.w - 12); }
  falas.forEach((f, k) => {
    if (f.alta) return;
    const a = k ? falas[k - 1].fio + MEIO_FIO : x0, b = falas[k + 1] ? falas[k + 1].fio - MEIO_FIO : x1;
    caberNaSala([f], b - a, mede, true, true); enfileirar([f], a, b);
  });
}
// A altura das placas, por fila de salas: logo abaixo da viga na de cima, em cima dela nas outras. A da sala do CEO usa a da
// fila de cima, vizinha dela. `ry` leva a linha da cena à da tela.
const topoDaPlaca = (fila, ry) => Math.round(ry(FIL[fila][0]) + (fila ? -10 : 2));
// A placa da sala do CEO com a câmera perto: o botão "afastar" ocupa o canto de cima à direita (`botao` é a borda
// esquerda dele), e a placa corre para a esquerda, sem sair da própria sala (`esq`). Sem lugar na sala ela não aparece
// (`null`): com a câmera na Direção, a sala fora da vista, ela parava em cima da parede de outra sala.
const placaDoCeo = (cx, meia, esq, botao) => cx + meia <= botao - 8 ? cx : botao - 8 - 2 * meia >= esq ? botao - 8 - meia : null;
let semente = +QS.get('semente') || 20261221;
const rnd = () => { semente = (semente * 1664525 + 1013904223) >>> 0; return semente / 4294967296; };

// ---------------------------------------------------------------- as passagens da pintura
// Onde se pode andar, em x e y do mundo: os pisos (os corredores e o chão de cada sala) e as portas que os ligam. É o
// mapa da pintura, e não do código: um piso só encosta em outro por uma porta pintada (a frente aberta de uma sala
// também conta como porta). A sonda painel/tests/test_passagens.py anda toda rota de lugar a lugar e reprova o passo
// que sai destes retângulos ou entra numa mesa, o salto e a sala sem porta. Sala nova (ala do CEO, anexo) entra aqui
// com o piso e a porta dela.
const SALAS = {};
for (const [id, r, c] of ZONAS) {
  const [x0, x1] = COL[c], [alto, tapete, fim] = FIL[r];
  SALAS[id] = {id, r, c, x0, x1, alto, tapete, fim, ret: [x0 - 10, alto - 18, x1 + 10, fim + 52], membros: [], chao: [fim, fim], linha: fim, porta: id === 'diretoria' ? PORTA_DIRECAO : null};
}
// ---------------------------------------------------------------- as paredes e as portas
// Toda sala tem parede em volta e entra-se nela só pela porta. Tudo em px da pintura, com as pontas
// incluídas; arte/paredes.png é o que passa na frente dos bonecos (as muretas da frente e as vergas das portas do fundo).
// a mureta da frente: [x0, x1, porta x0, porta x1]. No Áudio e no QA ela é inteira: a porta deles dá para o corredor ao lado
const MURETA = {
  pmo: [157, 298, 159, 180], design: [308, 448, 310, 331], narrativa: [458, 598, 460, 481], conhecimento: [609, 749, 611, 632],
  arte: [7, 148, 9, 30], audio: [185, 298], gameplay: [308, 448, 308, 329], tecnologia: [458, 598, 459, 480], qa: [637, 749],
};
const MURETA_Y = [[153, 161], [319, 327]];      // alto e pé, por fila de salas
// a porta na parede do fundo: o vão [x0, x1]. A verga (12 px) passa na frente de quem ainda está atrás da parede
const PASSAGEM = {
  arte: [9, 29], gameplay: [308, 327], tecnologia: [460, 481],
  devops: [11, 32], publishing: [160, 181], pd: [311, 332], interno: [461, 480], vaga: [610, 632],
};
const VERGA_Y = [null, [216, 227], [349, 358]];
// os dois corredores que ligam o de cima ao do meio: o piso [x0, x1], a divisória da sala ao lado e a porta dela (y0, y1)
const LIGACAO = {audio: {piso: [158, 179], divisoria: [180, 184], porta: [298, 321]}, qa: {piso: [610, 631], divisoria: [632, 636], porta: [298, 321]}};
// as divisórias do corredor de cima: a da recepção e a do café, de x0 a x1 e de y0 a y1 (abaixo delas, a passagem aberta)
const DIVISORIAS = [[151, 162, 155, 198], [552, 162, 556, 198]];
const centro = (x0, x1) => par(x0 + x1 + 1);      // o meio de um vão, em x do mundo
for (const [id, l] of Object.entries(LIGACAO)) SALAS[id].x0 = (l.divisoria[1] + 1) * 2;      // a sala começa depois do corredor
for (const s of Object.values(SALAS)) {
  const m = MURETA[s.id], v = PASSAGEM[s.id];
  if (s.porta == null) s.porta = LIGACAO[s.id] ? centro(...LIGACAO[s.id].piso) : m ? centro(m[2], m[3]) : centro(...v);
}
const MURO = [432, 694];           // onde começa o vão da porta do fundo: o alto da parede do fundo das salas do meio e das de baixo
// As pistas, em y dos pés. No corredor de cima: B (PISTA[0]), rente às salas, entre a divisória da recepção e a do café;
// C, na frente dos balcões, de ponta a ponta (o piso do); R, por trás do balcão da recepção, da porta da Direção
// até o vão ao lado dele (VAO_REC). M (PISTA[1]) é o corredor do meio.
const Y = {B: PISTA[0], C: 430, R: PISTA[0], M: PISTA[1]};
const VAO_REC = 284, FAIXA_B = [330, 1090];
const PISOS = {
  'corredor-cima': [316, 326, 1100, 436],
  'recepcao-atras-do-balcao': [70, 322, 300, 372],
  'recepcao-ao-lado-do-balcao': [268, 322, 300, 436],
  'cima-na-frente': [16, 400, 1494, 436],
  'corredor-meio': [16, 658, 1494, 694],
};
// [piso, outro piso, x0, y0, x1, y1]: o vão por onde se passa de um ao outro. 'rua' é fora do prédio.
const PORTAS = [
  ['rua', 'cima-na-frente', 18, 326, 70, 404],                                   // a porta de entrada, na recepção
  ['recepcao-atras-do-balcao', 'recepcao-ao-lado-do-balcao', 268, 322, 300, 372],
  ['recepcao-ao-lado-do-balcao', 'cima-na-frente', 268, 404, 300, 436],
  ['corredor-cima', 'cima-na-frente', 316, 404, 1100, 436],
];
const FOLGA = 8;                   // de cada lado do vão: o corpo de quem passa cabe nele
for (const s of Object.values(SALAS)) {
  const m = MURETA[s.id], v = PASSAGEM[s.id], l = LIGACAO[s.id];
  const pe = s.r < 2 ? (MURETA_Y[s.r][1] + 1) * 2 : s.fim + 10;     // o pé da parede da frente
  PISOS[s.id] = [s.x0, s.tapete, s.x1, s.id === 'diretoria' ? s.fim - 6 : pe - 8];
  if (s.id === 'diretoria') PORTAS.push([s.id, 'recepcao-atras-do-balcao', s.porta - 24, s.fim - 8, s.porta + 24, 324]);      // a porta dupla de vidro
  else if (l) {                    // Áudio e QA: o corredor de ligação, e a porta na divisória
    const nome = 'ligacao-' + s.id, x0 = l.piso[0] * 2, x1 = (l.piso[1] + 1) * 2;
    PISOS[nome] = [x0, 432, x1, 660];
    PORTAS.push([nome, 'cima-na-frente', x0 + FOLGA, 428, x1 - FOLGA, 440], [nome, 'corredor-meio', x0 + FOLGA, 652, x1 - FOLGA, 664],
      [s.id, nome, x1 - 4, l.porta[0] * 2 + 4, s.x0 + 4, l.porta[1] * 2 - 2]);
  } else if (m) {                  // as de cima e as do meio: a abertura na mureta
    const x0 = m[2] * 2 + FOLGA, x1 = (m[3] + 1) * 2 - FOLGA;
    PORTAS.push([s.id, s.r ? 'corredor-meio' : s.id === 'conhecimento' ? 'cima-na-frente' : 'corredor-cima', x0, pe - 10, x1, s.r ? pe + 4 : s.id === 'conhecimento' ? 408 : pe + 4]);
  }
  if (v) PORTAS.push([s.id, s.r === 1 ? 'cima-na-frente' : 'corredor-meio', v[0] * 2 + FOLGA, MURO[s.r - 1] - 4, (v[1] + 1) * 2 - FOLGA, s.tapete + 2]);
}
// Onde cada parede pisa, em px do mundo: [nome, x0, y0, x1, y1], sem os vãos das portas. A sonda das passagens reprova
// qualquer passo dentro de uma delas, e painel/tests/test_paredes.py confere cada uma com o que está pintado.
const PAREDES = [];
const comVao = (nome, x0, x1, y0, y1, v0, v1) => v0 == null ? PAREDES.push([nome, x0 * 2, y0, (x1 + 1) * 2, y1]) :
  PAREDES.push(...[[nome, x0 * 2, y0, v0 * 2, y1], [nome, (v1 + 1) * 2, y0, (x1 + 1) * 2, y1]].filter(p => p[3] > p[1]));
for (const [id, [x0, x1, v0, v1]] of Object.entries(MURETA)) { const pe = (MURETA_Y[SALAS[id].r][1] + 1) * 2; comVao('frente ' + id, x0, x1, pe - 6, pe, v0, v1); }
for (const s of Object.values(SALAS)) if (s.r) { const v = PASSAGEM[s.id] || []; comVao('fundo ' + s.id, s.x0 / 2, s.x1 / 2 - 1, s.tapete - 6, s.tapete, ...v); }
for (const [id, l] of Object.entries(LIGACAO)) { const [x0, x1] = l.divisoria, [y0, y1] = l.porta, pe = (MURETA_Y[1][1] + 1) * 2;
  PAREDES.push(['divisoria ' + id, x0 * 2, MURO[0], (x1 + 1) * 2, y0 * 2], ['divisoria ' + id, x0 * 2, (y1 + 1) * 2, (x1 + 1) * 2, pe]); }
for (const [x0, y0, x1, y1] of DIVISORIAS) PAREDES.push(['divisoria do corredor', x0 * 2, y0 * 2, (x1 + 1) * 2, (y1 + 1) * 2]);
for (const [xa, xb] of [[296, 314], [596, 616], [896, 916], [1196, 1218]]) for (const [a, , f] of FIL) PAREDES.push(['entre salas', xa + 4, a, xb - 4, f]);
PAREDES.push(['vidro da Direção', 14, 310, PORTA_DIRECAO - 26, 318], ['vidro da Direção', PORTA_DIRECAO + 26, 310, 296, 318], ['parede de fora', 0, H - 6, W0, H]);
// O escurecido da lente do time, o `escuro` de cada sala: cobre a sala com as paredes dela e acaba onde o piso do corredor
// começa (ele descia 24 px sobre o corredor de cima e o café, em corte reto). O `z` é o pé da parede: a sala
// escurece com quem está nela, e quem passa no corredor, as plantas, o balcão e o café ficam na frente, com a luz deles.
const PE_DIRECAO = 322;            // a frente de vidro não tem mureta: a soleira dela acaba na linha 160 da pintura
for (const s of Object.values(SALAS)) {
  const l = LIGACAO[s.id], aoLado = Object.values(SALAS).find(o => LIGACAO[o.id] && o.r === s.r && o.c === s.c + 1);      // o corredor de ligação à direita
  const divisa = c => par((COL[c][1] + COL[c + 1][0]) / 2);      // o meio da parede entre duas salas: apagadas as duas, não sobra fresta acesa
  const x0 = l ? l.divisoria[0] * 2 : s.c ? divisa(s.c - 1) : s.x0 - 8, x1 = aoLado ? LIGACAO[aoLado.id].piso[0] * 2 : s.c < COL.length - 1 ? divisa(s.c) : s.x1 + 8;
  const y0 = s.r ? VERGA_Y[s.r][0] * 2 : s.alto - 14, y1 = s.id === 'diretoria' ? PE_DIRECAO : s.r < 2 ? (MURETA_Y[s.r][1] + 1) * 2 : H;
  s.escuro = {x0, y0, x1, y1, z: y1 + 1};
}
// A sala do CEO é a ala colada à direita do prédio. Uma passagem pintada abre a parede do fim do
// corredor do Café: por ela se vai, na pista da frente (Y.C), até a passadeira (x 52 a 93 da ala), que é o chão da ala.
// arte/passagem-ala.png é a pintura do vão e arte/passagem-ala-frente.png o que passa na frente de quem anda por ele (o
// candelabro e o vaso). As duas só aparecem com a ala: sem ela, a parede do prédio fica inteira.
const PASSADEIRA = [W0 + 104, W0 + 186];
const PASSAGEM_ALA = [744, 182];                                              // o canto das duas peças, em px da pintura
const PASSAGEM_ALA_FRENTE = [[28, 14, 20, 46, 480], [10, 34, 22, 34, 498]];   // o candelabro e o vaso: x, y, largura e altura na peça, e a base em y do mundo
SALAS['sala-ceo'] = {id: 'sala-ceo', r: 2, c: 5, x0: W0 + 8, x1: W0 + ALA - 8, alto: 96, tapete: 370, fim: H - 10, ret: [W0, 76, W0 + ALA, 470],
  membros: [], chao: [380, 860], linha: FILA_ALA[1], porta: null, ala: true};
PISOS['sala-ceo'] = [PASSADEIRA[0], 404, PASSADEIRA[1], H - 30];
PORTAS.push(['cima-na-frente', 'sala-ceo', 1486, Y.C - 8, PASSADEIRA[0], Y.C + 8]);
// ---------------------------------------------------------------- a sala do corredor
// O RH fica numa sala pequena no corredor de cima, entre a Recepção e o Café. Ela só existe quando o organograma a pede
// (`sala = "corredor"` no setor `rh`): sem isso, o corredor segue livre, como na pintura. arte/sala-rh.png é a sala vazia
// e arte/sala-rh-frente.png o que passa na frente de quem está nela (a mureta e o pé da parede da porta). Medidas em px da
// pintura, a partir do canto; a porta fica na parede da esquerda.
const CAIXA_RH = [184, 174, 121, 36], PORTA_RH = [12, 29], DESVIO = [346, 632];      // DESVIO: de onde a onde, em x do mundo, não se muda de pista
const SEM_LUGAR = [...RECEPCAO], SEM_LUGAR_COM_RH = [700, 368];      // quem não tem mesa espera no corredor, fora da sala
function abrirSalaDoCorredor(abrir) {
  if (!!SALAS.rh === !!abrir) return false;
  const [cx, cy, w, h] = CAIXA_RH, x0 = cx * 2, y0 = cy * 2, x1 = (cx + w) * 2, y1 = (cy + h) * 2, cima = PISOS['corredor-cima'];
  if (!abrir) {
    delete SALAS.rh; delete PISOS.rh; delete PISOS['corredor-cima-frente']; ZONAS.splice(ZONAS.findIndex(z => z[0] === 'rh'), 1); PISOS['corredor-cima'] = INTEIRO;
    for (const l of [PORTAS, PAREDES]) for (let i = l.length; i--;) if (l[i].daSalaRh) l.splice(i, 1);
    RECEPCAO.splice(0, 2, ...SEM_LUGAR); return true;
  }
  const marca = l => Object.assign(l, {daSalaRh: true}), [p0, p1] = PORTA_RH.map(y => (cy + y) * 2);
  SALAS.rh = {id: 'rh', r: 0, c: 2, x0: x0 + 10, x1: x1 - 10, alto: y0, tapete: y0 + 20, fim: y1 - 2, ret: [x0 - 10, 286, x1 + 10, 452], membros: [], porta: x0 - 24,
    escuro: {x0, y0, x1, y1, z: y1 + 1}, placaEm: [x0 + 34, y0 + 2],
    fixa: {mesas: [x0 + 64, x1 - 4], y: y0 + 54, vao: x0 + 32, porta: x0 - 24, mureta: y0 + 56}};
  SALAS.rh.linha = SALAS.rh.fixa.y - 14; SALAS.rh.chao = [SALAS.rh.linha, SALAS.rh.linha];
  ZONAS.push(['rh', 'corredor']);
  // o corredor de cima dá a volta na sala: a faixa de trás dela, os dois lados e a frente
  INTEIRO = cima; PISOS.rh = [x0 + 10, y0 + 20, x1 - 10, y1 - 8];
  PISOS['corredor-cima'] = [cima[0], cima[1], cima[2], y0]; PISOS['corredor-cima-frente'] = [cima[0], y1, cima[2], cima[3]];
  PORTAS.push(marca(['corredor-cima', 'corredor-cima-frente', cima[0], cima[1], x0, cima[3]]), marca(['corredor-cima', 'corredor-cima-frente', x1, cima[1], cima[2], cima[3]]),
    marca(['corredor-cima-frente', 'cima-na-frente', cima[0], y1, cima[2], cima[3]]), marca(['rh', 'corredor-cima', x0 - 2, p0 + 4, x0 + 12, p1 + 2]));
  PAREDES.push(marca(['fundo rh', x0, y0, x1, y0 + 20]), marca(['porta rh', x0, y0 + 20, x0 + 10, p0]), marca(['porta rh', x0, p1 + 2, x0 + 10, y1]),
    marca(['lado rh', x1 - 10, y0, x1, y1]), marca(['frente rh', x0, y1 - 6, x1, y1]));
  RECEPCAO.splice(0, 2, ...SEM_LUGAR_COM_RH); return true;
}
let INTEIRO = null;      // o piso do corredor de cima sem a sala
// ---------------------------------------------------------------- a porta de vidro da Direção
// O vidro fica na frente de quem está na sala: arte/vidro.png é a parte fixa (caixilho, montantes, vidros dos lados e o
// trilho) e arte/porta.png as duas folhas, que correm para os lados quando alguém passa e fecham depois. A pintura do
// fundo não tem mais o vidro. As medidas são em pixels da pintura; a linha do chão é a do trilho (z das camadas).
const VIDRO = {caixa: [2, 43, 152, 115], folhas: [[35, 108, 46, 48], [81, 108, 43, 48]], z: 313,
  corre: 23,                       // px da pintura que cada folha anda: até encostar no pilar da ponta, sem passar por cima dele
  vao: [70, 248]};                 // o vão da porta em x do mundo, com as folhas abertas o bastante para um corpo
const PORTA_ANTES = 52;            // px de caminho antes do trilho em que a porta começa a abrir
const PORTA_DEPOIS = 14;           // px depois do trilho em que ela ainda fica aberta (o corpo já saiu de baixo das folhas)
const PORTA_ABRE = .3, PORTA_SEGURA = .25;      // segundos: de fechada a aberta, e quanto espera antes de fechar
// alguém em (x, y), com esta rota pela frente, precisa da porta aberta? Só quem vai passar por ela: quem anda no
// corredor ou dentro da sala, por perto, não a abre.
function precisaDaPorta(x, y, rota) {
  const noVao = v => v >= VIDRO.vao[0] && v <= VIDRO.vao[1];
  if (!rota.length) return false;
  if (noVao(x) && Math.abs(x - PORTA_DIRECAO) < 4 && Math.abs(y - VIDRO.z) <= PORTA_DEPOIS) return true;
  let falta = PORTA_ANTES;
  for (const [nx, ny] of rota) {
    const d = Math.hypot(nx - x, ny - y);
    if ((y < VIDRO.z) !== (ny < VIDRO.z)) { const k = (VIDRO.z - y) / (ny - y); return noVao(x + (nx - x) * k) && d * k <= falta; }
    falta -= d; if (falta < 0) return false;
    x = nx; y = ny;
  }
  return false;
}
// a porta: a vai de 0 (fechada) a 1 (aberta)
const novaPorta = () => ({a: 0, segura: 0});
function moverPorta(p, precisa, dt) {
  if (precisa) { p.segura = PORTA_SEGURA; p.a = Math.min(1, p.a + dt / PORTA_ABRE); }
  else if (p.segura > 0) p.segura -= dt;
  else p.a = Math.max(0, p.a - dt / PORTA_ABRE);
  return Math.round(p.a * VIDRO.corre);        // quantos px da pintura cada folha está para o lado
}
// ---------------------------------------------------------------- a porta de entrada
// Quem chega sai de trás da folha fechada, e quem vai embora some atrás dela: ninguém aparece nem some à vista. Os três
// quadros de arte/porta-entrada.png (fechada, meio aberta, aberta) ficam na frente de quem está no vão.
const ENTRADA = {caixa: [8, 163, 26, 36], quadros: 3, z: 397};
const PASSO_DA_ENTRADA = .7;       // segundos entre uma pessoa e outra que chegam juntas
const noVaoDaRua = (x, y) => Math.abs(x - PORTA[0]) < 3 && y < PORTA[1] + 10;
// alguém em (x, y), com esta rota, precisa da porta de entrada aberta? Quem está no vão e vai andar, e quem vai embora e já está perto
function precisaDaEntrada(x, y, rota, sai) {
  if (!rota.length) return false;
  if (noVaoDaRua(x, y)) return true;
  return !!sai && comprimento([x, y], rota) <= PORTA_ANTES;
}
const dentroDe = (r, x, y) => x >= r[0] && x <= r[2] && y >= r[1] && y <= r[3];
const pisoEm = (x, y) => Object.keys(PISOS).find(k => dentroDe(PISOS[k], x, y)) || PORTAS.find(p => dentroDe(p.slice(2), x, y))?.[1] || null;

// ---------------------------------------------------------------- as mesas de uma sala e os caminhos (sem tela: a sonda roda isto no Node)
// Onde fica cada mesa da sala: uma fila até 4 pessoas, duas filas acima disso. null em `lugares` é um lugar de pé
// guardado (a fila de quem espera o CEO, na Direção). As mesas começam depois do corredor da porta, que fica livre de
// ponta a ponta.
function arrumar(s, lugares) {
  if (s.fixa) return arrumarFixa(s, lugares);
  const n = lugares.length, meio = (s.x0 + s.x1) / 2, mesas = new Map(), vidro = s.id === 'diretoria', lado = !!LIGACAO[s.id];
  const filas = n > 4 ? [Math.ceil(n / 2), Math.floor(n / 2)] : [n], pe = s.r < 2 ? (MURETA_Y[s.r][0]) * 2 : s.fim + 2;      // pe: até onde se vê o chão, o tampo da mureta
  // a fila única da sala de baixo fica no fundo: na frente dela sobra chão para quem passa (não há corredor). Os 6 px a
  // mais que a fila do fundo de uma sala de duas são o vão entre a plaquinha do sub-setor e a placa da sala
  // com duas filas na sala de baixo, as duas sobem: a frente dela é a borda da cena, onde ficam os nomes da fila da
  // frente, e a bandeira do card sobre eles cobria o queixo de quem senta ali
  const ys = filas.length === 2 ? s.r === 2 ? [s.tapete + 24, s.tapete + 76] : [s.tapete + 30, Math.min(s.tapete + 88, s.r === 1 ? pe - 4 : s.fim + 2)] : [s.r === 2 ? s.tapete + 36 : Math.min(s.tapete + 56, s.fim - 30)];
  // o corredor lateral da esquerda dá na porta da sala; na Direção e nas salas de porta no lado, as mesas começam na parede
  const a0 = vidro ? s.x0 + 14 : lado ? s.x0 + 4 : s.porta + 18, esq = vidro ? s.x0 + 13 : lado ? s.x1 - 13 : s.porta;
  const baixo = vidro ? s.fim - 6 : s.r === 0 ? pe : s.r === 1 ? pe + 6 : s.fim + 2;
  // quem passa ou para na frente das mesas fica a DIANTE px delas: a cabeça de quem está de pé não cobre o rosto de quem está sentado
  s.chao = [Math.min(ys[ys.length - 1] + DIANTE, baixo), baixo]; s.espera = null;
  // a linha por onde se anda dentro da sala: o chão na frente da fila; na Direção, por dentro do vidro; com duas filas,
  // onde não sobra chão na frente, entre as filas
  s.linha = filas.length === 2 ? Math.round((ys[0] + ys[1]) / 2) : vidro ? s.fim - 8 : s.chao[0];
  if (filas.length === 2) s.chao = [s.linha, s.linha];
  s.lateral = [esq, s.x1 - 13]; s.ys = ys; s.vaos = lado ? [s.x1 - 13] : [esq, s.x1 - 13];      // vaos: onde se passa entre as mesas da fila da frente
  let i = 0;
  filas.forEach((qtd, fl) => { const passo = (s.x1 - 14 - a0) / qtd;
    for (let k = 0; k < qtd; k++, i++) {
      const x = par(a0 + passo * (k + .5)), y = ys[fl], fundoF = filas.length === 2 && fl === 0;
      if (lugares[i] == null) { s.espera = {x, y}; continue; }
      // por onde se chega à mesa: o corredor lateral da sala (fila do fundo) ou o vão ao lado da mesa (fila da frente)
      const gx = fundoF ? (x < meio ? esq : s.x1 - 13) : lim(par(x + (x < meio ? -1 : 1) * passo / 2), s.x0 + 22, s.x1 - 22);
      if (!fundoF) s.vaos.push(gx);
      mesas.set(lugares[i], {tipo: 'mesa', x, y, sala: s, fundo: fundoF, gx, sentado: true});
    } });
  return mesas;
}
const DIANTE = 32;
// A sala do corredor: uma fila rente à mureta, com o vão da porta livre à esquerda. Por ele todos entram e saem, por trás das
// cadeiras. Ela é rasa demais para alguém parar de pé (`semPasseio`).
function arrumarFixa(s, lugares) {
  const {mesas: [a, b], y, vao} = s.fixa, mesas = new Map(), passo = (b - a) / Math.max(1, lugares.length);
  s.linha = y - 14; s.chao = [s.linha, s.linha]; s.ys = [y]; s.lateral = [vao, vao]; s.vaos = [vao]; s.espera = null;
  lugares.forEach((q, k) => { if (q != null) mesas.set(q, {tipo: 'mesa', x: par(a + passo * (k + .5)), y, sala: s, fundo: false, gx: vao, sentado: true}); });
  return mesas;
}
// Rearrumar sem embaralhar: quem já tinha mesa na sala fica com o lugar novo mais perto do antigo (a fila e a ordem
// dele); quem chega fica com o que sobrou. null (o lugar de pé da Direção) e o CEO não mudam de lugar.
function manter(s, lugares, antes) {
  const pos = arrumar(s, lugares.map((q, i) => q == null ? null : i));
  const livres = lugares.map((q, i) => i).filter(i => lugares[i] != null && lugares[i] !== 'ceo');
  const velhos = livres.map(i => lugares[i]).filter(q => antes.get(q)?.sala === s);
  const pares = [];
  velhos.forEach((q, k) => { const a = antes.get(q); for (const i of livres) { const b = pos.get(i); pares.push([Math.hypot(a.x - b.x, a.y - b.y), k, i, q]); } });
  pares.sort((u, v) => u[0] - v[0] || u[1] - v[1] || u[2] - v[2]);
  const novo = [...lugares], usado = new Set(), posto = new Set();
  for (const [, , i, q] of pares) if (!usado.has(i) && !posto.has(q)) { novo[i] = q; usado.add(i); posto.add(q); }
  // em cada fila, a ordem da esquerda para a direita não muda: nenhuma mesa passa por cima de outra ao deslizar
  const porFila = new Map();
  for (const i of usado) { const y = pos.get(i).y; if (!porFila.has(y)) porFila.set(y, []); porFila.get(y).push(i); }
  for (const is of porFila.values()) {
    const qs = is.map(i => novo[i]).sort((u, v) => antes.get(u).x - antes.get(v).x || antes.get(u).y - antes.get(v).y);
    is.sort((u, v) => pos.get(u).x - pos.get(v).x).forEach((i, k) => { novo[i] = qs[k]; });
  }
  const resto = livres.map(i => lugares[i]).filter(q => !posto.has(q));
  for (const i of livres) if (!usado.has(i)) novo[i] = resto.shift();
  return novo;
}
// Os nomes de quem está no café: a linha de baixo, sob os pés, de x0 a x1, e a de cima, acima das cabeças, de
// xc (o fim da placa "Café") a x1. Um sim, um não, da esquerda para a direita; o que não cabe na de cima desce. Abaixo da
// de baixo ficam as placas das salas do meio: ali não há lugar para uma terceira.
function linhasDoCafe(nomes, x0, xc, x1) {
  const soma = l => l.reduce((a, t) => a + t.w + 4, 0) - 4, ordem = [...nomes].sort((a, b) => a.x - b.x);
  const cabeEmUma = [...ordem]; enfileirar(cabeEmUma, x0, x1);
  if (soma(ordem) <= x1 - x0 && !ordem.some(t => t.l > t.x - 6 || t.l + t.w < t.x + 6)) return [ordem, []];
  const cima = ordem.filter((_, k) => k % 2);
  while (cima.length && soma(cima) > x1 - xc) cima.pop();
  const baixo = ordem.filter(t => !cima.includes(t));
  enfileirar(baixo, x0, x1); enfileirar(cima, xc, x1);
  return [baixo, cima];
}
// Os nomes de quem espera o CEO: um bloco só, abaixo dos pés da fileira da frente, na ordem da fila. Com cada
// nome sob o próprio boneco, o de trás cairia em cima do da frente.
function linhasDaFila(nomes, x0, x1) {
  const linhas = [];
  for (const t of [...nomes].sort((a, b) => a.q.y - b.q.y || a.x - b.x)) {
    const u = linhas[linhas.length - 1];
    if (u && u.reduce((a, o) => a + o.w + 4, 0) + t.w <= x1 - x0) u.push(t); else linhas.push([t]);
  }
  for (const l of linhas) enfileirar(l, x0, x1);
  return linhas;
}
// Os crachás de uma linha que não cabe em `espaco`: primeiro justos (2 px a menos em cada borda de dentro e no vão do
// ponto); se nem assim, mínimos, sem o ponto do estado. Sentado na sala ele não faz falta: quem trabalha tem a bandeira.
// `borda` é o que o crachá comum tem além do texto.
function apertar(linha, espaco) {
  const passa = () => linha.reduce((a, t) => a + t.w + 4, -4) > espaco;
  if (passa()) for (const t of linha) { t.w -= APERTO; t.justo = true; }
  if (passa()) for (const t of linha) { t.w -= t.borda - APERTO - MINIMO; t.minimo = true; }
}
// Os nomes de uma fila de mesas, já no lugar: uma linha, ou duas (um nome sim, um não) quando não cabem numa ou
// quando um nome comprido tira outro de baixo do próprio boneco. Com `soUma` há lugar para uma só: a fila do
// fundo, acima das cabeças, e a da frente rente à parede. test_nomes_na_sala.py confere os nomes de todo o organograma.
function linhasDaSala(nomes, x0, x1, soUma) {
  if (soUma) apertar(nomes, x1 - x0);
  if (nomes.reduce((a, t) => a + t.w + 4, 0) <= x1 - x0 || soUma) {
    enfileirar(nomes, x0, x1);
    if (soUma || !nomes.some(t => t.l > t.x - 6 || t.l + t.w < t.x + 6)) return [nomes];
  }
  // um sim, um não; se assim uma das linhas não cabe (dois nomes compridos na mesma), a divisão que cabe e que menos tira os
  // nomes de baixo dos bonecos. `m` diz, bit a bit, quem desce para a segunda linha
  let melhor = null;
  const alternada = nomes.reduce((m, _, k) => m | (k % 2) << k, 0);
  for (const m of [alternada, ...Array(1 << Math.min(nomes.length, 8)).keys()]) {
    const linhas = [nomes.filter((_, k) => !(m >> k & 1)), nomes.filter((_, k) => m >> k & 1)];
    for (const l of linhas) enfileirar(l, x0, x1);
    const passa = linhas.reduce((a, l) => a + (l.length ? Math.max(0, x0 - l[0].l) : 0), 0), longe = nomes.reduce((a, t) => a + Math.abs(t.l + t.w / 2 - t.x), 0);
    if (m === alternada && !passa) return linhas;
    if (!melhor || passa < melhor.passa || passa === melhor.passa && longe < melhor.longe) melhor = {linhas, passa, longe};
  }
  for (const l of melhor.linhas) { apertar(l, x1 - x0); enfileirar(l, x0, x1); }      // nem assim: os crachás daquela linha apertam
  return melhor.linhas;
}
// A parede da frente: os nomes ficam abaixo dos pés, em linhas de 20 px, e o bloco para no alto dela (`frente`),
// subindo sobre o tampo das mesas o que faltar. Com a fila rente à parede (sala de duas filas), duas linhas subiriam até o
// rosto: só cabe uma, na frente da mesa de cada um.
const frenteDaSala = s => s.fixa ? s.fixa.mureta : s.r < 2 ? MURETA_Y[s.r][0] * 2 : s.fim + 4;
const TAMPO = 18;      // o tampo da mesa, acima dos pés de quem está sentado
const soUmaNaFrente = (pes, frente) => frente - 40 < pes - TAMPO;
const topoDaFrente = (abaixo, frente, linhas) => Math.min(abaixo, frente - 20 * linhas);
// Na fila da frente de uma sala de duas filas, a bandeira acima da cabeça cobria o corpo e a mesa de quem senta
// atrás, e a parede livre, onde o QA põe a segunda altura (`emDuasAlturas`), já é da fila do fundo. Ali ela fica rente ao nome
// do dono, abaixo dele, na faixa da parede da frente, sem a ponta: acima do nome ela subiria até o rosto, que na Arte e na
// Tecnologia está a 34 px da parede. O "+N" vai junto: não há outro lugar para ele.
const BORDA_NA_MESA = 8;
const topoRente = (s, topoDoNome) => topoDoNome + (s.r < 2 ? 18 : -18);      // na fila de salas de baixo, a parede da frente é a borda da cena
function naFrenteDaMesa(falas, x0, x1, mede) {
  if (!caberNaSala(falas, x1 - x0, mede, false)) for (const f of falas) f.w = mede(f.dito) + BORDA_NA_MESA;
  enfileirar(falas, x0, x1);
}
// Na recepção, a placa (de largura `p`) e o nome de quem atende vão lado a lado, no meio do balcão, entre a porta da
// rua e a divisória do corredor. Devolve a esquerda da placa; o nome fica 4 px depois dela.
const VAO_DO_BALCAO = [68, 300];
function placaENome(p, t, meio, x0, x1) {
  apertar([t], x1 - x0 - p - 4);
  const x = Math.round(lim(meio - (p + 4 + t.w) / 2, x0, x1 - p - 4 - t.w)); t.l = x + p + 4; return x;
}
// Quem espera o CEO sem a ala fica na Direção, no meio da equipe dela: o crachá diz de que setor a pessoa é, para
// não parecer da casa. Com gente demais (mais de `max` linhas, que cobririam os bonecos) ficam só os nomes.
// `largura(q, comSetor)` é a do crachá; devolve [linhas, comSetor].
function filaNaDirecao(nomes, largura, x0, x1, max) {
  for (const comSetor of [true, false]) {
    for (const t of nomes) t.w = largura(t.q, comSetor);
    const linhas = linhasDaFila(nomes, x0, x1); if (linhas.length <= max || !comSetor) return [linhas, comSetor];
  }
}
// Com alguém na frente das mesas da Direção, rente ao vidro, não sobra chão para os nomes, e o bloco deles cobria quem estava ali: eles vão para a parede, entre a placa da sala e as bandeiras, cada um o mais perto do dono. O setor de quem é de fora
// só entra se couber sem apertar; são duas linhas, ou três quando nem os crachás mínimos cabem em duas.
function filaNaParede(nomes, largura, x0, x1) {
  const medir = comSetor => { for (const t of nomes) { t.w = largura(t.q, comSetor); t.justo = t.minimo = false; } };
  for (const comSetor of [true, false]) {
    medir(comSetor); const linhas = linhasDaSala(nomes, x0, x1);
    if (linhas.every(l => !l.length || l[0].l >= x0) && !(comSetor && nomes.some(t => t.justo))) return linhas;
  }
  medir(false); apertar(nomes, 0); return linhasDaFila(nomes, x0, x1);
}
// O lugar do nome de quem anda: dos lugares `ops` ([esquerda, topo]), o primeiro que não encosta em outro texto nem em
// outro boneco, ou -1: aí o nome some enquanto isso, em vez de cair no vizinho e parecer dele. O vão até outro boneco (10 px) é
// maior que o vão até o dono (de 2 a 8 px), para o nome ficar sempre mais perto de quem é. O lugar de agora só se perde a menos
// de 6 px: sem essa diferença, o nome piscaria com dois andando lado a lado. Dos outros textos ele fica a
// 8 px dos lados e, em cima e embaixo, só entra com 6 e só sai com menos de 4: com 2, passava colado no nome de quem espera o
// CEO; com 8, sumia no dobro dos quadros (medido na cena). O crachá tem 20 px de alto.
function ladoDoNome(ops, w, textos, corpos, agora) {
  const livre = (i, vao, alto) => { const [l, t] = ops[i];
    return !textos.some(f => l < f.l + f.w + 8 && l + w + 8 > f.l && t < f.t + f.h + alto && t + 20 + alto > f.t) &&
      !corpos.some(c => l < c.r + vao && l + w > c.l - vao && t < c.b + vao && t + 22 > c.t - vao); };
  return agora >= 0 && livre(agora, 6, 4) ? agora : ops.findIndex((_, i) => livre(i, 10, 6));
}
if (typeof instalarTema !== 'function') globalThis.temaNomes = {linhasDaSala, filaNaDirecao, ladoDoNome, topoDaPlaca, frenteDaSala, soUmaNaFrente, topoDaFrente, naFrenteDaMesa, topoRente, placaENome, VAO_DO_BALCAO, PLACA_REC, BALCAO, TRONO, MESA_ALA};
const cafePos = i => ({tipo: 'cafe', x: CAFE[i % CAFE.length][0], y: CAFE[i % CAFE.length][1], sentado: false});
// Como se sai de uma mesa: por trás da cadeira, até o corredor lateral da sala (fila do fundo) ou até o vão ao lado da
// mesa (fila da frente). Ninguém atravessa a mesa do vizinho nem fica com o corpo enfiado na mesa ao lado.
const sair = p => p.tipo !== 'mesa' ? [] : [[p.x, p.y - 14], [p.gx, p.y - 14]];
const portaDe = p => p.tipo === 'mesa' ? [p.gx, p.y - 14] : [p.x, p.y];      // onde a saída termina
const salaEm = (x, y) => Object.values(SALAS).find(s => x >= (s.fixa ? s.fixa.porta + 2 : s.x0) && x <= s.x1 && y >= s.alto && y <= s.fim + 2) || null;      // na frente da sala já é corredor
// a pista de um ponto fora das salas: no corredor de ligação (null) vai-se para um lado ou para o outro
const naLigacao = x => Object.values(LIGACAO).some(l => x >= l.piso[0] * 2 && x <= (l.divisoria[1] + 1) * 2);
const pistaDe = (x, y) => y >= 440 && y < 652 && naLigacao(x) ? null : y >= 600 ? 'M' : y >= 390 || x > FAIXA_B[1] + 10 ? 'C' : x < 306 ? 'R' : 'B';
// de um lugar da sala até a linha dela: os nós, e o x em que chega
function aLinha(p) {
  const s = p.sala, L = s.linha;
  if (p.tipo === 'mesa') { const gx = portaDe(p)[0]; return {x: gx, nos: [...sair(p), [gx, L]]}; }
  // de pé atrás da fila do fundo (no meio de uma saída): vai por trás das cadeiras até o corredor lateral mais perto
  if (s.ys?.length === 2 && p.y < s.ys[0] + 6) {
    const xl = Math.abs(p.x - s.lateral[0]) <= Math.abs(p.x - s.lateral[1]) ? s.lateral[0] : s.lateral[1];
    return {x: xl, nos: [[xl, p.y], [xl, L]]};
  }
  // de pé atrás da fila da frente (a linha passa na frente dela): vai até o vão mais perto e desce por ele
  const yF = s.ys[s.ys.length - 1];
  if (s.linha > yF && p.y <= yF - 8) {
    const xv = s.vaos.reduce((m, v) => Math.abs(v - p.x) < Math.abs(m - p.x) ? v : m);
    return {x: xv, nos: [[xv, p.y], [xv, L]]};
  }
  return {x: p.x, nos: [[p.x, L]]};
}
// as saídas de uma sala, da linha dela até uma pista: o x da porta e a pista em que ela dá
function saidas(s) {
  const p = {x: s.porta}, m = MURETA[s.id];
  if (s.fixa) return [{...p, pista: 'B'}, {...p, pista: 'C'}];      // a porta dela dá no corredor de cima, entre as duas pistas
  if (s.id === 'diretoria') return [{...p, pista: 'R'}];
  if (s.id === 'conhecimento') return [{...p, pista: 'C'}];      // a porta dele dá no café
  if (LIGACAO[s.id]) return [{...p, pista: 'M'}, {...p, pista: 'C'}];
  return [...(m ? [{...p, pista: s.r ? 'M' : 'B'}] : []), ...(PASSAGEM[s.id] ? [{...p, x: xDoVao(s), pista: s.r === 1 ? 'C' : 'M'}] : [])];
}
const xDoVao = s => centro(...PASSAGEM[s.id]);
// de um lugar até as pistas: [{pista, xp, nos}], o último nó na pista
function ate(p) {
  if (p.sala?.ala) return [{pista: 'C', xp: p.x, nos: [[p.x, Y.C]]}];      // a ala: sobe a passadeira até a passagem
  if (!p.sala) {
    const l = pistaDe(p.x, p.y);
    if (!l) { const x = Object.keys(LIGACAO).map(id => SALAS[id].porta).reduce((a, b) => Math.abs(b - p.x) < Math.abs(a - p.x) ? b : a);
      return ['C', 'M'].map(k => ({pista: k, xp: x, nos: [[x, p.y], [x, Y[k]]]})); }
    if (l === 'R' && p.x > 268) return [{pista: 'C', xp: p.x, nos: [[p.x, Y.C]]}, {pista: 'R', xp: p.x, nos: [[p.x, Y.R]]}];      // já ao lado do balcão
    return [{pista: l, xp: p.x, nos: [[p.x, Y[l]]]}];
  }
  const h = aLinha(p), L = p.sala.linha;
  return saidas(p.sala).map(({x, pista}) => ({pista, xp: x, nos: [...h.nos, ...(x !== h.x ? [[x, L]] : []), [x, Y[pista]]]}));
}
const comprimento = (de, nos) => { let d = 0, [x, y] = de; for (const [a, b] of nos) { d += Math.hypot(a - x, b - y); x = a; y = b; } return d; };
// de (x1, pista l1) até (x2, pista l2) pelas pistas. De B a C, em qualquer ponto do corredor de cima entre a recepção e o
// café; de R (atrás do balcão da recepção) a C, pelo vão ao lado do balcão; do corredor de cima ao do meio, por um dos
// dois corredores de ligação, o que der o caminho mais curto. Ninguém corta a sala dos outros.
function pelaPista(x1, l1, x2, l2) {
  if (l1 === l2) return [[x2, Y[l2]]];
  if (l1 === 'M' || l2 === 'M') {
    let melhor = null;
    for (const id of Object.keys(LIGACAO)) {
      const xp = SALAS[id].porta;
      const nos = l1 === 'M' ? [[xp, Y.M], [xp, Y.C], ...pelaPista(xp, 'C', x2, l2)] : [...pelaPista(x1, l1, xp, 'C'), [xp, Y.M], [x2, Y.M]];
      const d = comprimento([x1, Y[l1]], nos);
      if (!melhor || d < melhor.d) melhor = {d, nos};
    }
    return melhor.nos;
  }
  if (l1 === 'R') return [[VAO_REC, Y.R], [VAO_REC, Y.C], ...pelaPista(VAO_REC, 'C', x2, l2)];
  if (l2 === 'R') return [...pelaPista(x1, l1, VAO_REC, 'C'), [VAO_REC, Y.R], [x2, Y.R]];
  const [t0, t1] = FAIXA_B, lo = Math.min(x1, x2), hi = Math.max(x1, x2);
  let xc = hi < t0 || lo > t1 ? lim(x1, t0, t1) : lim(x1, Math.max(lo, t0), Math.min(hi, t1));
  // com a sala do corredor aberta, muda-se de pista de um lado ou do outro dela, o que der o caminho mais curto
  if (SALAS.rh && xc > DESVIO[0] && xc < DESVIO[1]) { const volta = x => Math.abs(x1 - x) + Math.abs(x2 - x); xc = volta(DESVIO[0]) <= volta(DESVIO[1]) ? DESVIO[0] : DESVIO[1]; }
  return [[xc, Y[l1]], [xc, Y[l2]], [x2, Y[l2]]];
}
// O caminho de um lugar a outro: dentro da mesma sala, pela linha dela; senão, da sala até uma pista (pela frente
// aberta, pela porta da Direção ou pela passagem do fundo), pelas pistas e pela saída da outra sala, a de menor percurso.
function caminho(a, b) {
  if (a.sala?.ala && a.sala === b.sala) return [[b.x, a.y], [b.x, b.y]];      // da passagem à fila: até a passadeira, e desce por ela
  if (a.sala && a.sala === b.sala) {
    const ha = aLinha(a), hb = aLinha(b);
    return [...ha.nos, [hb.x, a.sala.linha], ...hb.nos.slice(0, -1).reverse(), [b.x, b.y]];
  }
  let melhor = null;
  for (const ra of ate(a)) for (const rb of ate(b)) {
    const nos = [...ra.nos, ...pelaPista(ra.xp, ra.pista, rb.xp, rb.pista), ...rb.nos.slice(0, -1).reverse(), [b.x, b.y]];
    const d = comprimento([a.x, a.y], nos);
    if (!melhor || d < melhor.d) melhor = {d, nos};
  }
  return melhor.nos;
}
// A sala foi rearrumada (alguém chegou ou saiu dela): quem está sentado continua sentado, na mesa que andou com ele.
// A mesa dele desliza até o lugar novo (MESA_DESLIZA s), e ele junto, sentado.
// Quem levanta para dar uma volta não passa por cima de ninguém nem para na frente de ninguém: nas salas de
// quatro mesas quem descia pelo vão cobria o vizinho, e nas de duas filas quem passeava parava entre as filas.
// `gente` são os outros da sala: {x, y, sentado}. De quem está sentado, o que se vê acaba no tampo da mesa.
const CORPO = 46;      // dois bonecos a esta distância, lado a lado, não se tocam: o mais largo tem 22 px para cada lado, 24 andando
const cobreAlguem = (x, y, gente) => gente.some(g => Math.abs(x - g.x) < CORPO && y > g.y - 60 && y - 60 < g.y - (g.sentado ? 28 : 0));
function caminhoLivre(de, nos, gente) {
  let [x, y] = de;
  for (const [a, b] of nos) {
    const n = Math.max(1, Math.ceil(Math.hypot(a - x, b - y) / 4));
    for (let i = 1; i <= n; i++) if (cobreAlguem(x + (a - x) * i / n, y + (b - y) * i / n, gente)) return false;
    x = a; y = b;
  }
  return true;
}
// Onde parar numa volta pela sala: na frente das mesas ou, com duas filas, no corredor da porta. `mesas` são as dos
// colegas, com ou sem gente: quem saiu pode voltar enquanto ele está de pé ali. Sem lugar ou sem caminho livre, null.
function lugarDePe(onde, mesas, gente, sorte) {
  if (onde.sala.fixa) return null;
  const s = onde.sala, y = par(s.chao[0] + sorte() * (s.chao[1] - s.chao[0])), xs = [];
  if (s.ys.length === 2) xs.push(...s.lateral); else for (let x = s.x0 + 24; x <= s.x1 - 24; x += 2) xs.push(x);
  const parados = [...mesas, ...gente];
  while (xs.length) {
    const p = {tipo: 'chao', sala: s, x: xs.splice(Math.floor(sorte() * xs.length), 1)[0], y, sentado: false};
    if (cobreAlguem(p.x, y, parados)) continue;
    const [cadeira, ...nos] = caminho(onde, p);      // até ficar de pé atrás da cadeira, a mesa dele o tapa
    if (caminhoLivre(cadeira, nos, gente)) return p;
  }
  return null;
}
// Quem espera a decisão do CEO, sem um tapar o outro. Na sala dele (sem `mesas`): dois a dois na passadeira, uma
// fileira atrás da outra a FILEIRA px. Na Direção: o primeiro no lugar guardado entre as mesas (`e`), os outros na frente
// delas, o mais perto dele que houver, sem parar na porta de vidro. Quem não acha lugar (do quinto em diante; com 5 mesas
// ou mais na Direção, do segundo) se junta ao primeiro, um passo à frente.
const FILEIRA = 64, FORA_DA_PORTA = 48;
function lugarNaFila(k, n, e, s, mesas) {
  const fl = Math.floor(k / 2), lado = Math.min(2, n - fl * 2);
  if (!mesas) return [par(e.x + ((k % 2) - (lado - 1) / 2) * CORPO), Math.min(e.y + fl * FILEIRA, PISOS['sala-ceo'][3])];
  const postos = [{x: e.x, y: e.y}], y = s.fim - 8;
  while (postos.length <= k) {
    let x = null;
    for (let v = s.x0 + 24; v <= s.x1 - 24; v += 2) if ((x == null || Math.abs(v - e.x) < Math.abs(x - e.x)) && Math.abs(v - s.porta) >= FORA_DA_PORTA && !cobreAlguem(v, y, [...mesas, ...postos])) x = v;
    if (x == null) return [par(e.x + (k % 2 ? 21 : -21)), Math.min(e.y + 30, s.fim - 6)];
    postos.push({x, y});
  }
  return [postos[k].x, postos[k].y];
}
const ficaSentado = (onde, rota, d) => !!onde && onde.tipo === 'mesa' && !rota.length && d.tipo === 'mesa' && d.sala === onde.sala;
const MESA_DESLIZA = .6;

// Sem o painel (a sonda, no Node), o tema só entrega o mapa e os caminhos.
if (typeof instalarTema !== 'function') {
  globalThis.temaRotas = {abrirSalaDoCorredor, CAIXA_RH, PORTA_RH, W, W0, H, FILA_ALA, PASSADEIRA, ZONAS, SALAS, PISOS, PORTAS, PASSAGEM, PISTA, PORTA, CAFE, RECEPCAO, PAREDES, MURETA, MURETA_Y, VERGA_Y, LIGACAO, DIVISORIAS, arrumar, cafePos, caminho, pisoEm, salaEm, ficaSentado, manter,
    PORTA_DIRECAO, VIDRO, VEL, VEL_PASSEIO, precisaDaPorta, novaPorta, moverPorta, ENTRADA, noVaoDaRua, precisaDaEntrada, linhasDoCafe, linhasDaFila, enfileirar, caberNaSala, emDuasAlturas, entreAsParedes, fraseCurta, fraseDoBalao, LARGURA_FRASE, LARGURA_MAXIMA, CURTAS, placaDoCeo, cobreAlguem, caminhoLivre, lugarDePe, lugarNaFila};
  return;
}

// ---------------------------------------------------------------- personagens: o boneco do painel, com contorno
const PELES_T = ['#f2d3b3', '#e5b48f', '#c68a64', '#a0674b', '#7a4b35'];
const CABELOS_T = ['#2b1d14', '#4a3020', '#7b4a2a', '#c9a24a', '#1c1c1c', '#8a3b2b', '#d9d2c5', '#3b2f5c'];
const CALCAS_T = ['#2f3650', '#3b3b3b', '#4b5a7a', '#5a4632', '#2d4a3e'];
const CONTORNO = 0x2b1f2e;
function visualT(f) {
  const h = hash(f.id);
  if (f.id === 'ceo') return {pele: PELES_T[1], cabelo: CABELOS_T[0], estilo: 0, camisa: '#5b3fb0', calca: '#24243a', coroa: true};
  return {pele: PELES_T[h % 5], cabelo: CABELOS_T[(h >>> 3) % 8], estilo: (h >>> 7) % 5, camisa: f.freela ? '#8a8fa8' : (setorDe[f.setor] || {}).cor || '#888888', calca: CALCAS_T[(h >>> 11) % 5]};
}
const tom = (hex, k) => { const n = parseInt(hex.slice(1), 16), f = x => lim(Math.round(x * k), 0, 255); return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`; };
const cacheSprite = new Map();
// Personagens de jogo: quem tem o sprite em arte/personagens/<id>.png (do jogo, do PixelLab ou do Astra)
// aparece com ele no lugar do boneco, pixel a pixel, um quadro só, com os pés na linha dos pés do boneco. A origem de
// cada arquivo está no LEIA-ME do tema. O de 22 px de largura perde 1 px de cada lado no quadro de 20.
// Não há lista de quem tem: a figura se pede pela chave quando a pessoa aparece no estado, e quem não tem arquivo fica com o
// boneco desenhado aqui, só ela.
const SPRITE = new Map(), pedidas = new Set(), responderam = new Set();
let ELENCO = false;      // a primeira leva respondeu? Até lá todos são o boneco, para a troca na tela ser uma só
const spriteDe = f => ELENCO ? SPRITE.get(f.id) : null;
function pedirFigura(f) {
  if (f.freela || f.id === 'ceo' || pedidas.has(f.id)) return; pedidas.add(f.id);      // o freela é gente de passagem, e o CEO tem o desenho dele
  const im = new Image();
  im.onload = im.onerror = () => {
    responderam.add(f.id);
    if (im.naturalWidth) { SPRITE.set(f.id, im); pedirFolha(f.id); } else console.warn(`sem arte/personagens/${f.id}.png: fica com o boneco desenhado`);
    if (responderam.size === pedidas.size) figurasChegaram();
  };
  im.src = '/tema/arte/personagens/' + f.id + '.png';
}
function figurasChegaram() {
  ELENCO = true; cacheRosto.clear();
  for (const q of P.values()) if (q.ultima) { q.cv._src = null; pose(q, ...q.ultima); }
  if (E && E.inteiro.funcionarios.length !== E.funcionarios.length) aoEstado(E.inteiro, false);      // quem esperava a figura entra na cena pela porta
  instalarTema(GANCHOS); sujo = true;      // o kit redesenha as listas, para os rostos saírem da figura também
}
// Na cena entra quem tem sala. O setor ainda sem sala no organograma fica só nas listas, e quem o RH acabou de contratar também, só até a figura dele responder.
const esperaFigura = f => !!f.entrou && !responderam.has(f.id);
const naCena = f => !(setorDe[f.setor] && setorDe[f.setor].sala == null) && !esperaFigura(f);
// De onde sai o rosto das listas: 2 px acima da figura. Quem tem chapéu ou coque alto desce estas linhas, para os olhos e a
// boca caberem na miniatura.
const DESCE = {armitage: 4, carmilla: 2, dupin: 2, erik: 2, katrina: 2, ligeia: 2, madeline: 2, margaret: 4, pickman: 3, walton: 4};
const topoT = f => { const s = spriteDe(f); return s ? Math.max(0, 26 - s.height) + (DESCE[f.id] || 0) : 2; };
// O retrato da ficha e do rodapé: [linha de cima, altura] no quadro de 20x30. São as 14 linhas do rosto das listas, menos o
// do CEO: a cabeça do primeiro desenho tinha 15, encostava no alto e perdia o queixo. A dele tem 16 linhas e
// começa 1 px acima do desenho, medido nele: uma figura nova não pede número novo.
function janelaDoRetrato(f) {
  if (f.id !== 'ceo') return [topoT(f), 14];
  const d = spriteT(f).getContext('2d').getImageData(0, 0, 20, 30).data; let i = 3; while (i < d.length && !d[i]) i += 4;
  return [lim(Math.floor(i / 80) - 1, 0, 14), 16];
}
// O CEO tem dois desenhos, e a configuração diz quais: `empresa.figura_ceo` é o nome do arquivo em arte/, sem ele, a padrão. O <nome>.png (20x30, sentado) é o da mesa da Direção, onde ele fica quando a sala dele não aparece, e o do
// retrato e das listas; no trono entra o <nome>-trono.png (o tamanho está em NO_TRONO), com o mesmo rosto. Sem o
// arquivo, o CEO é o boneco de coroa desenhado aqui.
const imgCeo = new Image(), imgTrono = new Image();
let figuraCeo = null, ceoRespondeu = false;
const nomeDaFigura = nome => nome == null ? 'rei' : /^[\w-]+$/.test(nome) ? nome : '';
function pedirCeo(nome) {
  if (nomeDaFigura(nome) === figuraCeo) return; figuraCeo = nomeDaFigura(nome);
  if (figuraCeo) { imgCeo.src = `/tema/arte/${figuraCeo}.png`; imgTrono.src = `/tema/arte/${figuraCeo}-trono.png`; }
  else { imgCeo.removeAttribute('src'); imgTrono.removeAttribute('src'); trocarCeo(); }
}
// ---------------------------------------------------------------- o passo de quem anda
// Sem arte nova: quatro tempos por par de
// passos (pisa um pé, passa, pisa o outro, passa). Ao pisar, o sprite de jogo desce 1 px do joelho para cima e a
// canela e o pé ficam na linha do chão: nunca sai do chão, para não ler como pulo (um ciclo que afundava 8 px e
// voltava foi lido como pulo e agachar). Ao passar, fica igual ao de quem está parado. A fase sai do chão que cada um
// andou, não do relógio: quem passeia dá passos do mesmo tamanho, mais lentos, e ninguém pisa junto com os outros.
const MEIO_PASSO = 10.4;       // px de chão por meio passo: a 80 px/s, os mesmos 0,13 s de antes
const faseDoPasso = chao => { const fase = Math.floor(chao / MEIO_PASSO) % 4; return {passada: [1, 0, 2, 0][fase], alto: fase % 2 === 1}; };
// O boneco antigo (os freelas) tem as pernas desenhadas e sobe 1 px no "passa" pelo CSS; o sprite de jogo não sobe:
// as duas subidas juntas (a do desenho nas passadas e a do CSS nos meios) o deixavam 1 px acima em todo tempo, parado.
const ergueCss = (jogo, alto) => alto && !jogo ? 1 : 0;
// Os sprites de perfil, de três quartos ou que miram para um lado, e para onde olham. Quem anda para o outro lado sai
// espelhado; os de frente (o resto) não viram, porque espelhar só trocaria de mão o que seguram.
const OLHA = {hyde: 'dir', jekyll: 'dir', hetty: 'dir', sibyl: 'dir', utterson: 'dir', madeline: 'esq', prendick: 'esq'};
// A linha que some quando o pé pisa: a mais parecida com a vizinha entre a metade da figura e a canela (as 2 linhas
// de baixo ficam), a que mais perto de 3/4 da altura no empate. Some uma linha que repete a vizinha: só se vê descer.
function linhaDoJoelho(px, w, h) {
  const cheia = r => { for (let x = 0; x < w; x++) if (px[(r * w + x) * 4 + 3]) return true; return false; };
  let topo = 0, fim = h - 1; while (topo < fim && !cheia(topo)) topo++; while (fim > topo && !cheia(fim)) fim--;
  const dif = (a, b) => { let n = 0; for (let x = 0; x < w; x++) for (let c = 0; c < 4; c++) if (px[(a * w + x) * 4 + c] !== px[(b * w + x) * 4 + c]) { n++; break; } return n; };
  const alvo = topo + (fim - topo + 1) * .75;
  let melhor = -1, custo = Infinity;
  for (let r = topo + Math.ceil((fim - topo + 1) / 2); r <= fim - 2; r++) {
    const c = Math.min(dif(r, r - 1), dif(r, r + 1));
    if (c < custo || (c === custo && Math.abs(r - alvo) < Math.abs(melhor - alvo))) { melhor = r; custo = c; }
  }
  return melhor < 0 ? Math.max(1, h - 3) : melhor;
}
// As faixas do sprite no quadro de 20x30 em cada tempo: [linha de origem, quantas, linha de destino].
const faixasDoPasso = (h, y, joelho, passo) => passo ? [[joelho + 1, h - joelho - 1, y + joelho + 1], [0, joelho, y + 1]] : [[0, h, y]];
const JOELHO = new WeakMap();
function joelhoDe(img) {
  if (!JOELHO.has(img)) {
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d'); g.drawImage(img, 0, 0);
    JOELHO.set(img, linhaDoJoelho(g.getImageData(0, 0, img.width, img.height).data, img.width, img.height));
  }
  return JOELHO.get(img);
}
// As folhas de quadros: quem tem a linha dele em arte/folhas/manifesto.json anda e respira pelos quadros
// desenhados em arte/folhas/<chave>.png; quem não tem segue com o passo acima. O formato está no LEIA-ME do tema.
// Sentado e o rosto das listas continuam no sprite parado de arte/personagens/.
const FOLHA = new Map();       // chave -> {img, quadro: [w, h], pe: [x, y], ciclo, anim: {nome: {linha, quadros, fps}}}
// Junta a linha do boneco com o padrão e confere com o tamanho do PNG: devolve [folha, ''] ou [null, o que está errado].
function lerFolha(manifesto, id, larg, alt) {
  const fo = {...manifesto.padrao, ...(manifesto.folhas || {})[id]}, [w, h] = fo.quadro || [], [px, py] = fo.pe || [];
  if (manifesto.versao !== 1) return [null, 'versão do manifesto ' + manifesto.versao];
  if (!(w > 0 && h > 0 && px >= 0 && px <= w && py >= 0 && py < h && fo.ciclo > 0)) return [null, 'quadro, pe ou ciclo'];
  for (const nome of ['andar_baixo', 'andar_cima', 'andar_dir', 'parado_baixo']) {
    const a = (fo.anim || {})[nome];
    if (!a || !(a.quadros > 0) || !(a.linha >= 0) || (nome === 'parado_baixo' && !(a.fps > 0))) return [null, 'sem ' + nome];
    if (a.quadros * w > larg || (a.linha + 1) * h > alt) return [null, `${nome} passa da folha de ${larg}x${alt}`];
  }
  const c = fo.anim.parado_cima;       // opcional: o parado de costas
  if (c && !(c.quadros > 0 && c.coluna >= 0 && c.linha >= 0 && (c.coluna + c.quadros) * w <= larg && (c.linha + 1) * h <= alt)) return [null, `parado_cima passa da folha de ${larg}x${alt}`];
  return [fo, ''];
}
// Que quadro mostrar: andando, sai do chão andado (px da cena; o ciclo está em px da pintura, a metade); parado, do
// relógio da cena, com a fase de cada um. A esquerda é a direita espelhada.
const quadroAndando = (fo, dir, chao) => { const nome = 'andar_' + (dir === 'esq' ? 'dir' : dir), n = fo.anim[nome].quadros;
  return {nome, coluna: Math.floor(chao / (fo.ciclo * 2 / n) + 1e-9) % n, espelho: dir === 'esq'}; };
const quadroParado = (fo, t, fase, dir) => { const nome = dir === 'cima' && fo.anim.parado_cima ? 'parado_cima' : 'parado_baixo', a = fo.anim[nome];
  return {nome, coluna: (a.coluna || 0) + Math.floor(t * (a.fps || 0) + fase) % a.quadros, espelho: false}; };
// Onde o quadro fica no boneco de 40x60 da cena: o ponto do pé cai no meio (20) e na linha dos pés dos outros (54).
const lugarDoQuadro = ({quadro: [w, h], pe: [x, y]}, espelho) => ({left: 20 - 2 * (espelho ? w - x : x), top: 54 - 2 * y, width: 2 * w, height: 2 * h});
// dir: 'baixo' (de frente), 'cima' (de costas), 'dir' e 'esq' (de perfil). passo: 0 parado, 1 e 2 as duas passadas.
function spriteT(f, dir = 'baixo', sentado = false, passo = 0) {
  const v = visualT(f), img = spriteDe(f), chave = JSON.stringify(img ? [f.id, dir, sentado, passo] : [v, dir, sentado, passo]);
  if (cacheSprite.has(chave)) return cacheSprite.get(chave);
  const c = document.createElement('canvas'); c.width = 20; c.height = 30;
  if (f.id === 'ceo' ? !ceoRespondeu : esperaFigura(f)) return c;      // vazio, e fora do cache: a figura ainda vem
  if (f.id === 'ceo' && imgCeo.naturalWidth) { c.getContext('2d').drawImage(imgCeo, 0, 0); cacheSprite.set(chave, c); return c; }
  const g = c.getContext('2d'), r = (x, y, w, h, cor) => { g.fillStyle = cor; g.fillRect(x, y, w, h); };
  if (img) {   // o do jogo: no meio, com a base na linha 27 como o boneco; ao pisar, desce 1 px do joelho para cima
    const olha = OLHA[f.id];
    if (olha && (dir === 'dir' || dir === 'esq') && dir !== olha) { g.translate(20, 0); g.scale(-1, 1); }
    // sentado, a mesa esconde as pernas: o alto da cabeça vai a 2 px do topo, para o rosto passar do monitor (r2)
    const x = Math.floor((20 - img.width) / 2), y = sentado ? Math.min(2, 28 - img.height) : Math.max(0, 28 - img.height);
    if (passo && !sentado) for (const [de, n, para] of faixasDoPasso(img.height, y, joelhoDe(img), passo)) g.drawImage(img, 0, de, img.width, n, x, para, img.width, n);
    else g.drawImage(img, x, y);
    cacheSprite.set(chave, c); return c;
  }
  if (dir === 'esq') {       // o perfil para a esquerda é o da direita espelhado
    g.translate(20, 0); g.scale(-1, 1); g.drawImage(spriteT(f, 'dir', false, passo), 0, 0); cacheSprite.set(chave, c); return c;
  }
  const ox = 3, oy = 4, yT = oy + 11 + (sentado ? 1 : 0), yH = oy + 2 + (sentado ? 1 : 0), cab = v.cabelo, sola = '#1b1b26';
  if (dir === 'dir') {
    if (passo) { r(ox + 2, oy + 18, 3, 3, tom(v.calca, .78)); r(ox + 1, oy + 21, 3, 1, sola);      // a perna de trás, no ar
      r(ox + 8, oy + 18, 3, 4, v.calca); r(ox + 8, oy + 22, 4, 1, sola); }                          // a da frente, no chão
    else { r(ox + 5, oy + 18, 4, 4, v.calca); r(ox + 5, oy + 22, 5, 1, sola); }
    r(ox + 3, yT, 8, 8, v.camisa); r(ox + 3, yT, 8, 1, tom(v.camisa, 1.15));
    const bx = ox + (passo === 1 ? 8 : passo === 2 ? 4 : 6);                                       // o braço balança
    r(bx, yT + 1, 2, 6, tom(v.camisa, .8)); r(bx, yT + 7, 2, 1, v.pele);
    r(ox + 2, yH, 10, 9, v.pele); r(ox + 2, yH + 8, 10, 1, tom(v.pele, .88));
    r(ox + 2, yH - 1, 10, 3, cab); r(ox + 2, yH, 3, 7, cab);                                       // o cabelo cobre a nuca
    if (v.estilo === 1) r(ox + 1, yH, 3, 10, cab);
    if (v.estilo === 2) r(ox + 3, yH - 3, 4, 3, cab);
    if (v.estilo === 3) for (let i = 0; i < 5; i++) r(ox + 2 + i * 2, yH - 2, 1, 1, cab);
    r(ox + 9, yH + 4, 1, 2, sola); r(ox + 10, yH + 6, 1, 1, 'rgba(230,110,120,.55)');
  } else {
    if (sentado) r(ox + 3, oy + 18, 8, 2, v.calca);
    else { const e = passo === 1 ? 2 : 0, d = passo === 2 ? 2 : 0;                                  // a perna que sobe fica mais curta
      r(ox + 3, oy + 18, 3, 4 - e, v.calca); r(ox + 3, oy + 22 - e, 3, 1, sola); r(ox + 8, oy + 18, 3, 4 - d, v.calca); r(ox + 8, oy + 22 - d, 3, 1, sola); }
    r(ox + 2, yT, 10, 8, v.camisa); r(ox + 2, yT, 10, 1, tom(v.camisa, 1.15));
    const be = passo === 2 ? 1 : 0, bd = passo === 1 ? 1 : 0;                                       // o braço do lado oposto sobe junto
    r(ox + 1, yT + 1, 1, 6 - be, tom(v.camisa, .8)); r(ox + 12, yT + 1, 1, 6 - bd, tom(v.camisa, .8));
    r(ox + 1, yT + 7 - be, 1, 1, v.pele); r(ox + 12, yT + 7 - bd, 1, 1, v.pele);
    if (dir === 'baixo') r(ox + 6, yT, 2, 2, tom(v.camisa, .75));
    r(ox + 2, yH, 10, 9, v.pele); r(ox + 2, yH + 8, 10, 1, tom(v.pele, .88));
    if (dir === 'cima') r(ox + 2, yH - 1, 10, 8, cab);
    else {
      r(ox + 2, yH - 1, 10, 3, cab);
      if (v.estilo === 1) { r(ox + 1, yH, 2, 9, cab); r(ox + 11, yH, 2, 9, cab); }
      if (v.estilo === 2) r(ox + 5, yH - 3, 4, 3, cab);
      if (v.estilo === 3) { for (let i = 0; i < 5; i++) r(ox + 2 + i * 2, yH - 2, 1, 1, cab); r(ox + 1, yH, 1, 3, cab); r(ox + 12, yH, 1, 3, cab); }
      if (v.estilo === 4) { r(ox + 1, yH, 1, 2, cab); r(ox + 12, yH, 1, 2, cab); }
      r(ox + 4, yH + 4, 1, 2, sola); r(ox + 9, yH + 4, 1, 2, sola);
      r(ox + 3, yH + 6, 1, 1, 'rgba(230,110,120,.55)'); r(ox + 10, yH + 6, 1, 1, 'rgba(230,110,120,.55)');
    }
  }
  if (v.coroa) { r(ox + 3, yH - 4, 8, 2, '#f2c230'); r(ox + 3, yH - 6, 1, 2, '#f2c230'); r(ox + 6, yH - 6, 2, 2, '#f2c230'); r(ox + 10, yH - 6, 1, 2, '#f2c230'); r(ox + 6, yH - 4, 2, 1, '#e24d8b'); }
  // contorno de 1 px
  const d = g.getImageData(0, 0, 20, 30).data, out = g.createImageData(20, 30), a = i => d[i * 4 + 3];
  for (let y = 0; y < 30; y++) for (let x = 0; x < 20; x++) {
    const i = y * 20 + x;
    if (a(i)) { for (let k = 0; k < 4; k++) out.data[i * 4 + k] = d[i * 4 + k]; continue; }
    if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => { const X = x + dx, Y = y + dy; return X >= 0 && Y >= 0 && X < 20 && Y < 30 && a(Y * 20 + X); })) {
      out.data[i * 4] = CONTORNO >> 16; out.data[i * 4 + 1] = (CONTORNO >> 8) & 255; out.data[i * 4 + 2] = CONTORNO & 255; out.data[i * 4 + 3] = 255;
    }
  }
  g.putImageData(out, 0, 0); cacheSprite.set(chave, c); return c;
}
// Toda imagem da cena é um <canvas class="bm"> que guarda a origem (_src) e é mostrada com o dobro do tamanho dela.
// Em escala inteira vai pixel a pixel. Em escala quebrada (janela menor ou maior que o desenho) a origem é ampliada
// KB vezes inteiras, sem suavizar, e o navegador só reduz a sobra, suavizando: nenhum pixel sai mais largo que o vizinho.
let KB = 1;
function pintar(c) {
  const s = c._src; if (!s) return;
  const k = c._corte, sw = k ? k[2] : s.naturalWidth || s.width, sh = k ? k[3] : s.naturalHeight || s.height;
  if (c.width !== sw * KB || c.height !== sh * KB) { c.width = sw * KB; c.height = sh * KB; }
  const g = c.getContext('2d'); g.imageSmoothingEnabled = false; g.clearRect(0, 0, c.width, c.height);
  if (k) g.drawImage(s, k[0], k[1], sw, sh, 0, 0, c.width, c.height); else g.drawImage(s, 0, 0, c.width, c.height);
}
function bitmap(src, cls, corte) {
  const c = document.createElement('canvas'); c.className = 'bm' + (cls ? ' ' + cls : ''); c._src = src; c._corte = corte || null;
  c.style.width = (corte ? corte[2] : src.naturalWidth || src.width) * 2 + 'px'; c.style.height = (corte ? corte[3] : src.naturalHeight || src.height) * 2 + 'px';
  pintar(c); return c;
}
// o rosto (16x14 do desenho) como imagem embutida, para as listas do painel
const cacheRosto = new Map();
function urlRosto(f) {
  const k = f.id + '|' + ((setorDe[f.setor] || {}).cor || '') + (f.freela ? 'f' : '') + (esperaFigura(f) ? '-' : '');
  if (!cacheRosto.has(k)) { const c = document.createElement('canvas'); c.width = 16; c.height = 14; c.getContext('2d').drawImage(spriteT(f), 2, topoT(f), 16, 14, 0, 0, 16, 14); cacheRosto.set(k, c.toDataURL()); }
  return cacheRosto.get(k);
}
// a figura inteira, em pé (20x30 do desenho), ampliada 4 vezes certas: o destaque da Liga
const cacheFigura = new Map();
function urlFigura(f) {
  const k = f.id + (esperaFigura(f) ? '-' : '') + (spriteDe(f) ? 'f' : ''); if (!cacheFigura.has(k)) cacheFigura.set(k, spriteT(f).toDataURL()); return cacheFigura.get(k);
}
// A cor da pessoa: a que mais aparece na roupa do desenho dela, com brilho e força acertados para se ler no fundo escuro. Pele
// e madeira (laranja apagado) só valem quando não há outra; desenho sem cor nenhuma dá prata. A cor só enfeita: nunca diz nada sozinha.
const cacheCor = new Map(), RETRATOS = new Map();
function corDaFigura(px, larg, de) {
  const soma = new Array(24).fill(0), forca = new Array(24).fill(0); let cinza = 0;
  for (let i = de * larg * 4; i < px.length; i += 4) {
    if (px[i + 3] < 200) continue;
    const [r, g, b] = [px[i] / 255, px[i + 1] / 255, px[i + 2] / 255], mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
    if (mx < .22) continue;
    if (d / mx < .2) { cinza++; continue; }
    const h = (mx === r ? (g - b) / d + 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4) * 60 % 360, s = d / mx;
    const p = s * (h >= 12 && h < 48 && s < .72 ? .25 : 1), k = Math.floor(h / 15); soma[k] += p; forca[k] += p * s;
  }
  const k = soma.indexOf(Math.max(...soma));
  if (soma[k] < 3 && cinza > soma[k]) return '#b9b2cc';
  return soma[k] ? `hsl(${k * 15 + 7} ${Math.round(lim(forca[k] / soma[k] * 100, 58, 82))}% 62%)` : '#b9b2cc';
}
function corDaPessoa(f) {
  const k = f.id + (esperaFigura(f) ? '-' : '') + (spriteDe(f) ? 'f' : '');
  if (!cacheCor.has(k)) { const c = spriteT(f); cacheCor.set(k, corDaFigura(c.getContext('2d').getImageData(0, 0, c.width, c.height).data, c.width, Math.min(26, topoT(f) + 11))); }
  return cacheCor.get(k);
}
const rostoHtml = f => retratoF(f, 36);      // nas faixas e nos quadros dos jogos: a peça "retrato" da página
// O retrato em 3D de alguém num lugar da tela, ou null, e aí fica o desenho de pixel. A regra é do lugar, para uma lista nunca
// misturar os dois: abaixo de 24 px (a linha curta do Gerente) o 3D vira mancha, e ali todos são de pixel. O do CEO leva o
// nome da figura dele (`figura_ceo`): casa com outra figura não mostra o rosto deste.
const MENOR_3D = 24;
// quem tem o rosto mais baixo no desenho (chapéu, coque, mochila): na etiqueta baixa dos jogos, 36x30, o corte dele desce
const ROSTO_BAIXO = new Set(['walton', 'margaret', 'armitage']);
const retratoDe = (f, tam) => f && tam >= MENOR_3D && RETRATOS.get(f.id === 'ceo' ? figuraCeo : f.id) || null;

// a mesa de trabalho: tampo de madeira, monitor de costas (aceso quando a pessoa trabalha) e a bandeirinha do time
function mesa(cor, ligada) {
  const a = document.createElement('canvas'); a.width = 22; a.height = 15; const g = a.getContext('2d');
  const r = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(x, y, w, h); };
  r(0, 5, 22, 10, '#2b1f2e'); r(1, 6, 20, 4, '#c98a4b'); r(1, 6, 20, 1, '#e3ab68'); r(1, 10, 20, 4, '#8a5a2f'); r(1, 13, 20, 1, '#6e4524');
  r(6, 0, 10, 7, '#2b1f2e'); r(7, 1, 8, 5, ligada ? '#4a4468' : '#322c46'); r(10, 7, 2, 1, '#2b1f2e');
  if (ligada) r(14, 5, 1, 1, '#6fdc8c');
  if (cor) { r(1, 1, 1, 5, '#2b1f2e'); r(2, 1, 3, 3, cor); }
  return bitmap(a, 'mesa');
}

// ---------------------------------------------------------------- a moldura: abas Estúdio e Jogos, cena, parede
const wrap = $('mapa-wrap');
document.documentElement.classList.add('tema-c');
const telas = novo('nav', '', '<button type="button" data-tela="estudio">Estúdio</button><button type="button" data-tela="jogos">Jogos</button>' +
  '<button type="button" data-tela="perguntas" class="t-perg" title="Perguntas para você: cada pergunta dos boards, inteira, para responder">Perguntas <span class="n" id="n-perguntas">0</span></button>' +
  '<button type="button" data-tela="gerente" class="t-perg" title="O que o Gerente escreveu a você, a mais nova primeiro">Gerente <span class="n" id="n-gerente">0</span></button>'); telas.id = 'telas';
const cena = novo('div'); cena.id = 'cena';
const quadro = novo('div', '', null, cena); quadro.id = 'quadro';
const mundo = novo('div', '', null, quadro); mundo.id = 'mundo';
const fundo = novo('canvas', 'bm fundo', null, mundo);
const imgFundo = new Image(); imgFundo.onload = () => { fundo._src = imgFundo; pintar(fundo); }; imgFundo.src = '/tema/arte/estudio.png';
const imgFrente = new Image();
imgFrente.onload = () => { for (const [x, y, w, h, b] of FRENTE) { const c = bitmap(imgFrente, 'frente', [x, y, w, h]); Object.assign(c.style, {left: x * 2 + 'px', top: y * 2 + 'px', zIndex: b}); mundo.appendChild(c); } };
imgFrente.src = '/tema/arte/frente.png';
// as muretas da frente das salas e as vergas das portas do fundo (arte/paredes.png), na frente de quem está atrás delas
const imgParedes = new Image();
const PECAS_DE_PAREDE = [...Object.entries(MURETA).map(([id, [x0, x1]]) => { const [a, b] = MURETA_Y[SALAS[id].r]; return [x0, a - 2, x1 - x0 + 1, b - a + 3, (b + 1) * 2]; }),      // o batente da porta sobe 2 px acima do tampo
  ...Object.entries(PASSAGEM).map(([id, [x0, x1]]) => { const [a, b] = VERGA_Y[SALAS[id].r]; return [x0 - 3, a, x1 - x0 + 7, b - a + 1, SALAS[id].tapete]; })];
imgParedes.onload = () => { for (const [x, y, w, h, b] of PECAS_DE_PAREDE) { const c = bitmap(imgParedes, 'frente parede', [x, y, w, h]); Object.assign(c.style, {left: x * 2 + 'px', top: y * 2 + 'px', zIndex: b}); mundo.appendChild(c); } };
imgParedes.src = '/tema/arte/paredes.png';
// a porta de entrada: um quadro por vez, na frente de quem está no vão
const entrada = novaPorta(), imgEntrada = new Image(), quadrosEntrada = [];
function porEntrada() { const k = Math.round(entrada.a * (ENTRADA.quadros - 1)); quadrosEntrada.forEach((c, i) => { c.style.display = i === k ? '' : 'none'; }); ambiente?.mostrar?.('recepcao-porta', k === 0); }
imgEntrada.onload = () => { const [x, y, w, h] = ENTRADA.caixa; for (let i = 0; i < ENTRADA.quadros; i++) { const c = bitmap(imgEntrada, 'frente entrada', [i * w, 0, w, h]);
  Object.assign(c.style, {left: x * 2 + 'px', top: y * 2 + 'px', zIndex: ENTRADA.z}); mundo.appendChild(c); quadrosEntrada.push(c); } porEntrada(); };
imgEntrada.src = '/tema/arte/porta-entrada.png';
// o vidro da Direção e as duas folhas da porta, na frente de quem está na sala e atrás de quem está no corredor
const porta = novaPorta(), folhas = [];
const imgVidro = new Image(), imgPorta = new Image();
imgVidro.onload = () => { const c = bitmap(imgVidro, 'frente vidro', VIDRO.caixa); Object.assign(c.style, {left: VIDRO.caixa[0] * 2 + 'px', top: VIDRO.caixa[1] * 2 + 'px', zIndex: VIDRO.z - 1}); mundo.appendChild(c); };
imgPorta.onload = () => { VIDRO.folhas.forEach((k, i) => { const c = folhas[i] = bitmap(imgPorta, 'frente folha', k); Object.assign(c.style, {top: k[1] * 2 + 'px', zIndex: VIDRO.z}); mundo.appendChild(c); }); porFolhas(); };
function porFolhas(px = Math.round(porta.a * VIDRO.corre)) { folhas.forEach((c, i) => { c.style.left = (VIDRO.folhas[i][0] + (i ? px : -px)) * 2 + 'px'; }); }
imgVidro.src = '/tema/arte/vidro.png'; imgPorta.src = '/tema/arte/porta.png';
// a ala do CEO: a pintura dela e a mesa recortada dela, que passa na frente de quem está atrás da linha do chão
const ala = novo('div', 'ala', null, mundo); ala.hidden = true;
const imgAla = new Image(), imgAlaFrente = new Image();
imgAla.onload = () => { const c = bitmap(imgAla, 'fundo-ala'); Object.assign(c.style, {position: 'absolute', left: W0 + 'px', top: '0px'}); ala.prepend(c); };
imgAlaFrente.onload = () => { const [x, y, w, h, b] = MESA_ALA, c = bitmap(imgAlaFrente, 'frente', [x, y, w, h]); Object.assign(c.style, {left: W0 + x * 2 + 'px', top: y * 2 + 'px', zIndex: b}); ala.appendChild(c); };
const imgPassagem = new Image(), imgPassagemFrente = new Image();
imgPassagem.onload = () => { const c = bitmap(imgPassagem, 'passagem-ala'); Object.assign(c.style, {position: 'absolute', left: PASSAGEM_ALA[0] * 2 + 'px', top: PASSAGEM_ALA[1] * 2 + 'px'}); ala.appendChild(c); };
imgPassagemFrente.onload = () => { for (const [x, y, w, h, b] of PASSAGEM_ALA_FRENTE) { const c = bitmap(imgPassagemFrente, 'frente', [x, y, w, h]); Object.assign(c.style, {left: (PASSAGEM_ALA[0] + x) * 2 + 'px', top: (PASSAGEM_ALA[1] + y) * 2 + 'px', zIndex: b}); ala.appendChild(c); } };
imgPassagem.src = '/tema/arte/passagem-ala.png'; imgPassagemFrente.src = '/tema/arte/passagem-ala-frente.png';
imgAla.src = '/tema/arte/ala.png'; imgAlaFrente.src = '/tema/arte/ala-frente.png';
function trocarCeo() {
  ceoRespondeu = true; cacheSprite.clear(); cacheRosto.clear(); cacheFigura.clear(); cacheCor.clear(); desenharMini($('eu-av'), {id: 'ceo'});
  const q = P.get('ceo'); if (q) { q.cv._src = null; pose(q, q.onde ? q.onde.sentado : true); }
  if (E) { lateral(); if (tela === 'gerente') pintarDono(); } sujo = true;
}
imgCeo.onload = imgCeo.onerror = trocarCeo;
imgTrono.onload = imgTrono.onerror = () => { const q = P.get('ceo'); if (q && q.ultima) pose(q, ...q.ultima); };
// a sala do corredor: a pintura dela e o que passa na frente de quem está dentro, só com ela aberta
const salaRh = novo('div', 'sala-rh-pecas', null, mundo); salaRh.hidden = true;
function pecasDaSalaRh() {      // pedidas quando a sala abre: a casa sem ela não procura uma arte que não tem
  if (salaRh.pedida) return; salaRh.pedida = true;
  for (const [arquivo, cls, z] of [['sala-rh', 'sala-rh', ''], ['sala-rh-frente', 'frente', (CAIXA_RH[1] + CAIXA_RH[3]) * 2 + 1]]) {
    const im = new Image(); im.onload = () => { const c = bitmap(im, cls); Object.assign(c.style, {position: 'absolute', left: CAIXA_RH[0] * 2 + 'px', top: CAIXA_RH[1] * 2 + 'px', zIndex: z}); salaRh.appendChild(c); };
    im.src = '/tema/arte/' + arquivo + '.png';
  }
}
const noite = novo('div', 'noite', null, mundo);
// a vida das salas: luzes, telas e fogo que se mexem, num módulo à parte (ambiente.js), no relógio da cena
let ambiente = null;
{ const s = document.createElement('script'); s.src = '/tema/ambiente.js';
  s.onload = () => { ambiente = window.TemaAmbiente ? TemaAmbiente.instalar({mundo, ala, fundo, W0, arte: {estudio: imgFundo, ala: imgAla}, pecas: {'porta-entrada': {img: imgEntrada, caixa: ENTRADA.caixa}},
    frente: {estudio: [[imgFrente, 0, 0]], ala: [[imgAlaFrente, 0, 0], [imgPassagemFrente, PASSAGEM_ALA[0] - W0 / 2, PASSAGEM_ALA[1]]]}, semente: +QS.get('semente') || 20261221}) : null; porEntrada(); };
  document.head.appendChild(s); }
const rot = novo('div', '', null, quadro); rot.id = 'rotulos';
// as faixas dos times têm uma barra própria, logo acima do prédio: ficam fora da cena (#cena e #quadro), soltas no #mapa-wrap
const hud = novo('div'); hud.id = 'times';
const afastar = novo('button', '', 'afastar: ver o estúdio inteiro', quadro); afastar.id = 'afastar'; afastar.type = 'button'; afastar.hidden = true;
const lados = ['esq', 'dir'].map(k => { const e = novo('div', 'lado-palco ' + k, null, cena); e.hidden = true; return e; });      // os quadros ao lado do prédio
const parede = novo('div'); parede.id = 'parede'; parede.hidden = true;
const mural = novo('div'); mural.id = 'mural'; mural.hidden = true;
wrap.prepend(telas, cena, parede); wrap.insertBefore(hud, cena);
const folhaGer = novo('div'); folhaGer.id = 'folha-gerente'; folhaGer.hidden = true;
parede.after(mural, folhaGer);          // a aba Perguntas ocupa o mesmo palco que a cena e a parede
const lenteEl = novo('div'); lenteEl.id = 'lente'; lenteEl.hidden = true; $('painel').appendChild(lenteEl);
const maisEl = novo('div'); maisEl.id = 'mais-abaixo'; maisEl.hidden = true; $('painel').appendChild(maisEl);

let E = null, JOGOS = [], TIMES = {};
const lente = {time: (QS.get('time') || '').toUpperCase(), sala: QS.get('sala') || ''};
let tela = [volta.tela, QS.get('tela')].find(t => ['estudio', 'jogos', 'perguntas', 'gerente'].includes(t)) || 'estudio';      // `volta`: a página se recarregou
const P = new Map(), LUGAR = new Map(), MESA = new Map(), noCafe = new Map();
let assinatura = '', sujo = false, destaque = '', destaqueAte = 0;

function porSala(s) {
  const {id, x0, x1, alto, fim} = s;
  const v = s.escuro;
  s.veu = novo('div', 'veu', null, mundo); Object.assign(s.veu.style, {left: v.x0 + 'px', top: v.y0 + 'px', width: v.x1 - v.x0 + 'px', height: v.y1 - v.y0 + 'px', zIndex: v.z}); s.veu.hidden = true;
  // 42 px do corredor da frente; na fila de baixo, até a borda da cena: além dela, o foco do Tab rolava a cena inteira
  s.alvo = novo('div', 'sala-alvo', null, mundo); Object.assign(s.alvo.style, {left: x0 - 6 + 'px', top: alto - 14 + 'px', width: x1 - x0 + 12 + 'px', height: fim - alto + (s.r < 2 ? 56 : 24) + 'px'});
  s.alvo.onclick = () => { lente.sala = lente.sala === id ? '' : id; aplicarLente(); };
  s.placa = novo('button', 'zona', '', rot); s.placa.type = 'button';
  s.placa.onclick = () => { const d = setorDe[id] || anexoDe(id); if (d) abrirSetor(d.id); };
}
for (const s of Object.values(SALAS)) if (!s.ala) porSala(s);
// A sala do corredor abre e fecha com o organograma. Quem estava no caminho dela recomeça da pista de trás.
function conferirSalaDoCorredor() {
  const velha = SALAS.rh; if (!abrirSalaDoCorredor(setorDe.rh?.sala === 'corredor')) return;
  if (velha) for (const e of [velha.veu, velha.alvo, velha.placa]) e.remove();
  if (SALAS.rh) { pecasDaSalaRh(); porSala(SALAS.rh); teclar(SALAS.rh.alvo, 'sala:rh'); }
  salaRh.hidden = !SALAS.rh;
  const [cx, cy, w, h] = CAIXA_RH;
  for (const q of P.values()) if (q.rota.length || q.onde?.tipo === 'recepcao') {
    if (q.x > cx * 2 - 20 && q.x < (cx + w) * 2 + 20 && q.y > cy * 2 && q.y < (cy + h) * 2 + 8) { q.y = Y.B; por(q); }
    q.rota = []; q.onde = q.dest = null; q.sair = false;      // quem ia embora recebe de novo o caminho, logo abaixo em aoEstado
  }
}
{ // a sala do CEO, na ala: a câmera de perto mostra o trono, a mesa e a fila; o chão é a passadeira
  const id = 'sala-ceo', x0 = W0 + 8, x1 = W0 + ALA - 8, alto = 96, fim = H - 10;
  const s = SALAS[id];      // a sala e o chão dela estão no mapa das passagens
  s.veu = novo('div', 'veu', null, ala); Object.assign(s.veu.style, {left: W0 + 'px', top: '0px', width: ALA + 'px', height: H + 'px'}); s.veu.hidden = true;
  s.alvo = novo('div', 'sala-alvo', null, ala); Object.assign(s.alvo.style, {left: x0 - 6 + 'px', top: alto - 14 + 'px', width: x1 - x0 + 12 + 'px', height: fim - alto + 14 + 'px'});
  s.alvo.onclick = () => { lente.sala = lente.sala === id ? '' : id; aplicarLente(); };
  s.placa = novo('div', 'zona', 'Sala do CEO', rot); s.placa.hidden = true;
  // os papéis em cima da mesa são o relatório: abrem a mesma folha do botão "Na sua mesa" e só respondem quando ele
  // aparece, isto é, quando há passagem gravada. No resto da sala o clique continua da câmera.
  const papeis = novo('button', 'papeis', null, ala), [px, py, pw, ph] = PAPEIS; papeis.type = 'button';
  papeis.title = 'Abrir o relatório: a passagem de turno'; papeis.setAttribute('aria-label', papeis.title);
  Object.assign(papeis.style, {left: W0 + px * 2 + 'px', top: py * 2 + 'px', width: pw * 2 + 'px', height: ph * 2 + 'px', zIndex: MESA_ALA[4] + 1});
  papeis.onclick = () => abrirMesa();
  const semPassagem = () => { papeis.hidden = $('btn-mesa').hidden; };
  new MutationObserver(semPassagem).observe($('btn-mesa'), {attributes: true, attributeFilter: ['hidden']}); semPassagem();
}
// a recepção e o café: a área clicável cobre o corredor na frente de cada uma (e fica por cima da borda de baixo da
// área das salas de cima, que entra 42 px no corredor); a câmera de perto mostra o balcão, a placa e o piso da frente.
// Sem x0, alto e fim: para quem anda, o corredor continua corredor.
for (const [id, nome, x0, x1] of CANTOS) {
  const s = SALAS[id] = {id, nome, corredor: true, ret: [x0 - 10, 286, x1 + 10, 452], membros: []};
  s.alvo = novo('div', 'sala-alvo', null, mundo); Object.assign(s.alvo.style, {left: x0 - 6 + 'px', top: '304px', width: x1 - x0 + 12 + 'px', height: '136px'});
  s.alvo.onclick = () => { lente.sala = lente.sala === id ? '' : id; aplicarLente(); };
}
// A sala vaga pode ser o anexo de um setor (`anexo = [linha, coluna]` no organograma): passa a ser dele, com a placa
// "anexo", e as mesas do setor se dividem entre as duas salas pelo sub-setor de cada pessoa.
function anexoDe(id) {
  const z = ZONAS.find(([zid]) => zid === id); if (!z || setorDe[id]) return null;
  return Object.values(setorDe).find(s => Array.isArray(s.anexo) && s.anexo[0] === z[1] && s.anexo[1] === z[2]) || null;
}
const salaDaMesa = id => (LUGAR.get(id) || {}).sala;
const placaRec = novo('div', 'zona solta', '', rot), placaCafe = novo('div', 'zona solta', 'Café', rot);

// ---------------------------------------------------------------- quem é de qual time
const corDoJogo = k => { const i = JOGOS.findIndex(j => j.chave === k); return i < 0 ? '' : (JOGOS[i].cor || CORES_TIME[i % CORES_TIME.length]); };
const timesDe = id => JOGOS.filter(j => (TIMES[j.chave] || []).includes(id)).map(j => j.chave);
// o time que a pessoa mostra na bandeirinha: o do card em que ela está agora; sem card, o primeiro time dela
function timeDe(f) {
  const ts = timesDe(f.id); if (!ts.length) return '';
  if (lente.time && ts.includes(lente.time)) return lente.time;
  const k = String(f.card || '').split('-')[0]; return ts.includes(k) ? k : ts[0];
}
const membro = (f, k) => (TIMES[k] || []).includes(f.id);
const pessoas = () => [...E.funcionarios, ceo()];
function ceo() {
  const esperando = E.funcionarios.some(f => f.estado === 'aguardando');
  return {id: 'ceo', nome: E.empresa?.ceo || 'CEO', cargo: 'CEO', setor: E.setor_base, estado: esperando ? 'aguardando-ceo' : 'disponivel'};
}

// ---------------------------------------------------------------- as mesas: uma por pessoa, na sala do setor dela
function membrosDe(id) {
  const dono = anexoDe(id), s = setorDe[id] || dono; if (!s) return [];
  const fixos = (s.funcionarios || []).filter(fid => fid !== E.recepcao && funcDe[fid] && !funcDe[fid].freela);
  // o freela em pausa está no café e não guarda mesa: a sala mostra só a mesa de quem está nela ou volta a ela
  const freelas = E.funcionarios.filter(f => f.freela && f.setor === s.id && f.estado !== 'pausa').map(f => f.id);
  if (Array.isArray(s.anexo) && (s.subsetores || []).length) return repartir(s, fixos, freelas)[dono ? 1 : 0];
  return [...fixos, ...freelas, ...(id === E.setor_base ? ['ceo'] : [])];
}
// [sala, anexo]: cada sub-setor na sala dele, na ordem do organograma; quem não tem sub-setor fica na sala; o freela
// que chega vai para a que estiver mais vazia e fica nela enquanto trabalha (ninguém troca de sala porque outro saiu);
// só quando uma sala passa a ter duas pessoas a mais que a outra o último freela dela muda para a outra. A sala da
// fila de baixo é rasa: quatro mesas numa fila é o que cabe sem os nomes e as bandeiras saírem dela. A mesa guardada
// de um sub-setor ainda sem pessoa só entra onde sobra lugar. Na sala de uma fila, as mesas com plaquinha se espalham
// pela fila, com as dos freelas entre elas: a plaquinha é mais larga que o passo das mesas e, encostada na vizinha,
// já não diz de quem é.
const MESAS_POR_SALA = 4, ladoDoFreela = new Map();
function repartir(s, fixos, freelas) {
  const duas = [[], []], guardadas = [[], []], subs = s.subsetores || [], lado = sub => sub.sala === 'anexo' ? 1 : 0;
  for (const sub of subs) {
    const deles = fixos.filter(fid => funcDe[fid].subsetor === sub.id);
    if (deles.length) duas[lado(sub)].push(...deles); else guardadas[lado(sub)].push('vago:' + sub.id);
  }
  duas[0].push(...fixos.filter(fid => !subs.some(sub => sub.id === funcDe[fid].subsetor)));
  for (const fid of [...ladoDoFreela.keys()]) if (!freelas.includes(fid)) ladoDoFreela.delete(fid);
  const n = [duas[0].length, duas[1].length], ladoDe = fid => ladoDoFreela.get(fid);
  for (const fid of freelas) if (ladoDoFreela.has(fid)) n[ladoDe(fid)]++;
  for (const fid of freelas) if (!ladoDoFreela.has(fid)) { const k = n[1] < n[0] ? 1 : 0; ladoDoFreela.set(fid, k); n[k]++; }
  for (const k of [0, 1]) while (n[k] - n[1 - k] > 1) {
    const fid = freelas.filter(f => ladoDe(f) === k).pop(); if (!fid) break;
    ladoDoFreela.set(fid, 1 - k); n[k]--; n[1 - k]++;
  }
  for (const fid of freelas) duas[ladoDe(fid)].push(fid);      // na ordem de sempre: a mesa de cada um não troca à toa
  for (const k of [0, 1]) for (const g of guardadas[k]) if (duas[k].length < MESAS_POR_SALA) duas[k].push(g);
  return duas.map(espalhar);
}
function espalhar(fila) {
  const com = fila.filter(id => id.startsWith('vago:') || funcDe[id]?.subsetor), resto = fila.filter(id => !com.includes(id));
  if (fila.length > MESAS_POR_SALA || com.length < 2 || !resto.length) return fila;
  const n = fila.length, out = new Array(n).fill(null);
  com.forEach((id, i) => { out[Math.round(i * (n - 1) / (com.length - 1))] = id; });
  let j = 0; for (let k = 0; k < n; k++) if (out[k] == null) out[k] = resto[j++];
  return out;
}
const subsetorDe = id => {
  const sid = id.startsWith('vago:') ? id.slice(5) : (funcDe[id] || {}).subsetor, sala = salaDaMesa(id);
  const s = sala && (setorDe[sala.id] || anexoDe(sala.id));
  return sid && s ? (s.subsetores || []).find(sub => sub.id === sid) || null : null;
};
function estrutura() {
  const assin = ZONAS.map(([id]) => id + ':' + membrosDe(id).join(',')).join('|') + (comAla ? '|ala' : '');
  if (assin === assinatura) return;
  assinatura = assin;
  const antes = new Map(LUGAR), velhas = new Map(MESA), novas = [];
  MESA.clear(); LUGAR.clear();
  for (const [id] of ZONAS) {
    const s = SALAS[id], ms = s.membros = membrosDe(id);
    // A sala do CEO guarda um lugar de pé na fila das mesas, entre a equipe e a mesa dele (null): ali fica quem espera
    // uma decisão dele, como no protótipo aprovado.
    const lugares = id === E.setor_base ? [...ms.filter(m => m !== 'ceo'), null, ...ms.filter(m => m === 'ceo')] : ms;
    for (const [quem, l] of arrumar(s, manter(s, lugares, antes))) {
      if (comAla && quem === 'ceo') continue;      // com a ala, a mesa dele sai da Direção; as outras ficam onde estão
      LUGAR.set(quem, l);
      const m = velhas.get(quem); velhas.delete(quem);
      // a mesa de quem continua na sala desliza até o lugar novo (em avancar); a de quem chegou aparece no lugar dela
      if (m && antes.get(quem)?.sala === s && !PARADO) MESA.set(quem, Object.assign(m, m.x === l.x && m.y === l.y ? {para: null} : {de: [m.x, m.y], para: [l.x, l.y], t: 0}));
      else { m?.el?.remove(); MESA.set(quem, {el: null, x: l.x, y: l.y, cor: null, ligada: null, para: null}); novas.push([quem, s]); }
    }
  }
  for (const m of velhas.values()) m.el?.remove();
  // a mesa de quem chegou só aparece quando as outras da sala acabaram de deslizar e abriram o lugar dela
  const abrindo = new Set([...LUGAR].filter(([q]) => MESA.get(q)?.para).map(([, l]) => l.sala));
  for (const [q, s] of novas) if (abrindo.has(s)) MESA.get(q).espera = MESA_DESLIZA;
  // com a ala, o CEO senta no trono, atrás da mesa pintada (ela vem da ala-frente.png: não há mesa desenhada pelo código)
  if (comAla) LUGAR.set('ceo', {tipo: 'mesa', x: TRONO[0], y: TRONO[1], sala: SALAS['sala-ceo'], fundo: false, gx: TRONO[0], sentado: true});
}
function atualizarMesas() {
  for (const [id, m] of MESA) {
    const guardada = id.startsWith('vago:'), f = id === 'ceo' ? ceo() : funcDe[id]; if (!f && !guardada) continue;
    const cor = guardada ? '' : corDoJogo(timeDe(f)), ligada = !guardada && f.estado === 'trabalhando';
    if (m.el && m.cor === cor && m.ligada === ligada) continue;
    m.el?.remove(); m.cor = cor; m.ligada = ligada; m.el = mesa(cor, ligada);
    Object.assign(m.el.style, {left: m.x - 22 + 'px', top: m.y - 28 + 'px', zIndex: m.y + 1, visibility: m.espera > 0 ? 'hidden' : ''}); mundo.appendChild(m.el);
  }
}

// ---------------------------------------------------------------- para onde cada um vai
// Quem espera a decisão do CEO fica de pé na sala dele ou, sem ela, na Direção (`lugarNaFila`).
function filaPos(k, n) {
  const s = comAla ? SALAS['sala-ceo'] : SALAS[E.setor_base] || SALAS.diretoria;
  const e = comAla ? {x: FILA_ALA[0], y: FILA_ALA[1]} : s.espera || {x: (s.x0 + s.x1) / 2, y: s.tapete + 56};
  const [x, y] = lugarNaFila(k, n, e, s, comAla ? null : [...LUGAR.values()].filter(l => l.sala === s));
  return {tipo: 'fila', sala: s, fundo: false, x, gx: x, y, sentado: false};
}
function destinoDe(f, idxFila, nFila) {
  if (f.id !== 'ceo' && f.estado === 'aguardando') return filaPos(Math.max(0, idxFila), nFila);
  if (f.id !== 'ceo' && f.estado === 'pausa') {
    if (!noCafe.has(f.id)) { const usados = new Set(noCafe.values()); let i = 0; while (usados.has(i)) i++; noCafe.set(f.id, i); }
    return cafePos(noCafe.get(f.id));
  }
  noCafe.delete(f.id);
  if (f.id === E.recepcao) return {tipo: 'balcao', x: BALCAO[0], y: BALCAO[1], sentado: true};
  return LUGAR.get(f.id) || {tipo: 'recepcao', x: RECEPCAO[0] + 40, y: RECEPCAO[1], sentado: false};
}
// ---------------------------------------------------------------- os bonecos
function por(q) {
  q.el.style.left = Math.round(q.x - 20) + 'px'; q.el.style.top = Math.round(q.y - 60) + 'px'; q.el.style.zIndex = Math.round(q.y);
  andou = true;
}
// O nome de quem anda vai junto, logo abaixo dos pés; se ali já há outro texto ou outro boneco, acima da cabeça ou de um dos
// lados. Nunca por cima de um texto nem de outro boneco: sem lugar, ele some até haver.
let fixos = [], andou = false;
// o corpo de um boneco, na medida dos nomes: a caixa de 40x60 sobra dos lados e em cima
const corpoDe = q => ({q, l: RX(q.x - 15), r: RX(q.x + 15), t: RY(q.y - 56), b: RY(q.y)});
// Depois de todos andarem um passo, os nomes: assim nenhum é posto contra o lugar em que o vizinho estava antes. O nome de quem
// está sentado também não fica por cima de quem passa na frente dele: some enquanto a pessoa passa.
function nomesSoltos() {
  andou = false;
  const gente = [...P.values()].filter(o => !o.saiu).map(corpoDe), passando = gente.filter(c => c.q.rota.length || c.q.vagando);
  const tapa = (q, l, t, w) => passando.some(c => c.q !== q && Math.min(c.r, l + w) - Math.max(c.l, l) > 4 && Math.min(c.b, t + 20) - Math.max(c.t, t) > 4);
  for (const {q} of gente) {
    if (q.tag && !q.tagSolto) q.tag.classList.toggle('coberto', tapa(q, q.tagX, q.tagY, q.tagW));
    if (q.rente) q.fala.classList.toggle('coberto', tapa(q, ...q.rente)); }
  const textos = fixos.filter(f => !f.e.classList.contains('coberto'));      // o nome escondido não guarda lugar: ali pode ir o de quem passa
  for (const {q} of gente) if (q.tag && q.tagSolto) porNomeSolto(q, gente, textos);
}
function porNomeSolto(q, gente, textos) {
  const cabe = l => lim(l, RX(0) + 2, RX(W) - q.tagW - 2), meio = cabe(RX(q.x) - q.tagW / 2);
  const ops = [[meio, RY(q.y + 4)], [meio, RY(q.y - 60) - 24], [cabe(RX(q.x + 24)), RY(q.y - 42)], [cabe(RX(q.x - 24) - q.tagW), RY(q.y - 42)]].map(o => o.map(Math.round));
  // o nome nunca sai pela borda de baixo da cena (quem entra ou sai por ela leva o nome acima da cabeça); 8 px dos lados
  const antes = []; for (const o of P.values()) { if (o === q) break; if (o.tag && o.tagSolto && o.tagLado >= 0) antes.push({l: o.tagX, t: o.tagY, w: o.tagW, h: 20}); }      // quem vem antes na lista escolhe primeiro
  const pe = {l: -1e6, t: RY(H), w: 2e6, h: 1e6}, outros = gente.filter(c => c.q !== q);
  q.tagLado = ladoDoNome(ops, q.tagW, [pe, ...textos, ...antes], outros, q.tagLado ?? -1);      // só muda de lugar quando o de agora deixa de caber
  const [l, t] = ops[Math.max(0, q.tagLado)]; q.tagX = l; q.tagY = t;
  q.tag.style.left = l + 'px'; q.tag.style.top = t + 'px';
  q.tag.style.visibility = q.tagLado < 0 || q.naVista === false || (noVaoDaRua(q.x, q.y) && entrada.a < .5) || !cabeNaVista(l * Lr, t * Lr, q.tagW * Lr, 22 * Lr) ? 'hidden' : '';
}
// Na câmera de uma sala, o rótulo que não cabe inteiro na vista some (a placa, o crachá e a bandeira), em vez de sair
// cortado na beira: um nome comprido virava só o fim dele
const cabeNaVista = (l, t, w, h) => !lente.sala || (l >= 2 && l + w <= qw - 2 && t >= 2 && t + h <= qh - 2);
const rotuloNaVista = e => { const w = e.offsetWidth, l = e.offsetLeft - (e.classList.contains('zona') ? w / 2 : 0);
  return cabeNaVista(l * Lr, e.offsetTop * Lr, w * Lr, e.offsetHeight * Lr); };
// Quem anda: soma o chão andado no quadro e tira dele o tempo do passo. Quem sobe ou desce continua virado
// para o último lado em que andou (um sprite de perfil não vira e desvira a cada esquina).
function andar(q, dir, chao) {
  q.chao = (q.chao ?? 3 * MEIO_PASSO) + chao;     // começa no "passa", na altura de quem estava parado
  const fo = folhaDe(q.f); if (fo) { q.ultima = [false, 'baixo']; mostrarQuadro(q, fo, quadroAndando(fo, dir, q.chao)); return; }
  if (dir === 'dir' || dir === 'esq') q.lado = dir;
  const {passada, alto} = faseDoPasso(q.chao);
  pose(q, false, spriteDe(q.f) && q.lado && (dir === 'cima' || dir === 'baixo') ? q.lado : dir, passada, alto);
}
// O quadro da folha no lugar do sprite: recortado (e espelhado) uma vez só e guardado.
const folhaDe = f => spriteDe(f) ? FOLHA.get(f.id) : null;      // sem a figura, a folha também não entra: sentado e de pé é a mesma pessoa
function mostrarQuadro(q, fo, {nome, coluna, espelho}) {
  const chave = 'folha|' + [q.id, nome, coluna, espelho], [w, h] = fo.quadro;
  let c = cacheSprite.get(chave);
  if (!c) {
    c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d');
    if (espelho) { g.translate(w, 0); g.scale(-1, 1); }
    g.drawImage(fo.img, coluna * w, fo.anim[nome].linha * h, w, h, 0, 0, w, h); cacheSprite.set(chave, c);
  }
  if (q.cv._src === c) return;
  q.cv._src = c; pintar(q.cv); q.el.classList.remove('sentado', 'alto', 'pe1', 'pe2');
  porCanvas(q.cv, lugarDoQuadro(fo, espelho));
}
// O quadro passa da caixa de 40x60 do boneco: quem recebe o clique é a caixa, para não cobrir o vizinho.
function porCanvas(cv, l) { for (const k in l) cv.style[k] = l[k] + 'px'; cv.style.pointerEvents = 'none'; cv._folha = true; }
// Para onde olha quem está parado: de frente para nós, menos na passadeira do CEO, onde a fila olha para o trono.
const viradoPara = q => q.onde?.tipo === 'fila' && q.onde.sala.ala ? 'cima' : 'baixo';
function pose(q, sentado, dir = viradoPara(q), passo = 0, alto = false) {
  const trono = q.id === 'ceo' && comAla && imgTrono.naturalWidth > 0;
  q.el.classList.toggle('com-folha', trono || !!folhaDe(q.f));      // de pé ou sentado: a cor dele é a do desenho, sem o filtro
  q.el.classList.toggle('no-trono', trono);
  if (trono) {       // maior que a caixa de 40x60, mas sem vizinho para cobrir: o clique vale na figura inteira
    q.ultima = [sentado, dir, passo, alto]; q.el.classList.add('sentado');
    if (q.cv._src !== imgTrono) { q.cv._src = imgTrono; pintar(q.cv); }
    porCanvas(q.cv, lugarDoQuadro(NO_TRONO, false)); q.cv.style.pointerEvents = ''; return;
  }
  const fo = !sentado && folhaDe(q.f);        // de pé e parado, quem tem folha respira
  if (fo) { q.ultima = [sentado, dir, passo, alto]; mostrarQuadro(q, fo, quadroParado(fo, PARADO ? 0 : T, PARADO ? 0 : hash(q.id) % 40 / 10, dir)); return; }
  if (q.cv._folha) { q.cv._folha = false; Object.assign(q.cv.style, {left: '', top: '', width: '40px', height: '60px', pointerEvents: ''}); }
  const s = spriteT(q.f, dir, !!sentado, passo); q.ultima = [sentado, dir, passo, alto];
  if (q.cv._src !== s) { q.cv._src = s; pintar(q.cv); }
  q.el.classList.toggle('sentado', !!sentado); q.el.classList.toggle('alto', !!ergueCss(!!spriteDe(q.f), alto));
  // a sombra acompanha o passo: no tempo em que um pé pisa, ela se estende 1 px do desenho para o lado dele
  q.el.classList.toggle('pe1', passo === 1 && !sentado); q.el.classList.toggle('pe2', passo === 2 && !sentado);
}
function criar(f, lugar) {
  const g = novo('div', 'gente', null, mundo); g.dataset.id = f.id;
  const cv = bitmap(spriteT(f, 'baixo', !!lugar.sentado)); g.appendChild(cv);
  const q = {id: f.id, f, el: g, cv, x: lugar.x, y: lugar.y, dest: lugar, onde: lugar, rota: [], vagando: false, vel: VEL, relogio: 4 + rnd() * 16, sair: false, tag: null, fala: null, dir: 'baixo'};
  g.onclick = ev => { ev.stopPropagation(); focar(f.id); abrirFunc(f.id); };
  g.onmousemove = ev => dica(q, ev); g.onmouseleave = () => { $('dica').style.display = 'none'; };
  P.set(f.id, q); por(q); pose(q, lugar.sentado); return q;
}
function mandar(q, d, forcar) {
  const mesmo = q.dest && q.dest.tipo === d.tipo && q.dest.x === d.x && q.dest.y === d.y;
  q.dest = d;
  if (mesmo && !forcar) return;
  q.vagando = false; q.vel = VEL;
  // o CEO não anda: só muda de lugar quando a ala aparece ou some, e aí aparece direto no lugar novo
  if (PARADO || q.id === 'ceo') { q.x = d.x; q.y = d.y; q.rota = []; q.onde = d; por(q); pose(q, d.sentado); return; }
  q.rota = caminho(q.onde || {tipo: 'chao', x: q.x, y: q.y, sala: salaEm(q.x, q.y)}, d); q.onde = null; sujo = true;
}
const andarilho = q => !PARADO && q.id !== 'ceo' && q.f.estado === 'disponivel' && hash(q.id) % 3 < 2 && q.dest?.tipo === 'mesa' && !timesDe(q.id).length;      // dois em três: na sala cheia só metade tem por onde sair
// os outros que estão na sala de q, ou a caminho de um lugar nela: onde cada um vai ficar
const outrosNaSala = (q, s) => [...P.values()].filter(o => o !== q && !o.sair).map(o => o.vagando ? o.alvoPasseio : o.onde || o.dest).filter(l => l && l.sala === s);
const mesasDosOutros = (q, s) => [...LUGAR].filter(([id, l]) => id !== q.id && l.sala === s).map(([, l]) => l);
const pontoDoChao = (q, onde) => lugarDePe(onde, mesasDosOutros(q, onde.sala), outrosNaSala(q, onde.sala), rnd);
function passear(q) {       // levanta, dá uma volta pelo chão livre da sala e volta para a mesa
  const alvo = q.onde.tipo === 'mesa' ? pontoDoChao(q, q.onde) : q.dest;
  if (!alvo) { q.relogio = 4 + rnd() * 16; return; }      // sem lugar livre, fica sentado e tenta mais tarde
  q.vagando = alvo.tipo !== 'mesa'; q.alvoPasseio = alvo; q.vel = VEL_PASSEIO; q.rota = caminho(q.onde, alvo); q.onde = null; sujo = true;
}
let ultimo = performance.now(), T = 0;       // T: o relógio da cena, em segundos
function avancar(dt) {
  T += dt;
  for (const m of MESA.values()) if (m.espera > 0 && (m.espera -= dt) <= 0 && m.el) { m.el.style.visibility = ''; sujo = true; }
  for (const m of MESA.values()) if (m.para) {      // a sala se rearrumou: a mesa desliza, e quem está sentado nela vai junto
    m.t = Math.min(1, m.t + dt / MESA_DESLIZA); const k = m.t * m.t * (3 - 2 * m.t);
    m.x = par(m.de[0] + (m.para[0] - m.de[0]) * k); m.y = par(m.de[1] + (m.para[1] - m.de[1]) * k);
    if (m.t >= 1) { [m.x, m.y] = m.para; m.para = null; }
    if (m.el) Object.assign(m.el.style, {left: m.x - 22 + 'px', top: m.y - 28 + 'px', zIndex: m.y + 1});
    sujo = true;
  }
  for (const q of P.values()) {
    const mq = !q.rota.length && q.onde?.tipo === 'mesa' && MESA.get(q.id);
    if (mq && (q.x !== mq.x || q.y !== mq.y)) { q.x = mq.x; q.y = mq.y; por(q); }
    if (q.saiu) { if (entrada.a === 0) { q.el.remove(); q.tag?.remove(); P.delete(q.id); sujo = true; } continue; }      // já atrás da folha: some quando ela fecha
    if (q.rota.length && noVaoDaRua(q.x, q.y) && !q.sair && q.y <= PORTA[1] && ((q.atraso = (q.atraso || 0) - dt) > 0 || entrada.a < 1)) continue;      // espera a porta abrir
    if (!q.rota.length) {
      if (q.onde && !q.onde.sentado && !PARADO && folhaDe(q.f)) pose(q, false);      // o parado que respira
      if (q.onde && andarilho(q) && (q.relogio -= dt) <= 0) passear(q);
      continue;
    }
    let resta = q.vel * dt, dir = q.dir;
    while (resta > 0 && q.rota.length) {
      const no = q.rota[0];
      const dx = no[0] - q.x, dy = no[1] - q.y, d = Math.hypot(dx, dy);
      if (d > .01) dir = Math.abs(dx) >= Math.abs(dy) ? (dx > 0 ? 'dir' : 'esq') : dy < 0 ? 'cima' : 'baixo';
      if (d <= resta) { q.x = no[0]; q.y = no[1]; q.rota.shift(); resta -= d; }
      else { q.x += dx / d * resta; q.y += dy / d * resta; resta = 0; }
    }
    q.dir = dir; por(q); andar(q, dir, q.vel * dt - resta);
    if (!q.rota.length) {      // chegou
      if (q.sair) { q.saiu = true; sujo = true; continue; }
      q.onde = q.vagando ? q.alvoPasseio : q.dest; q.vagando = q.onde.tipo === 'chao';
      q.relogio = q.vagando ? 1.2 + rnd() * 4 : 4 + rnd() * 16;
      q.dir = 'baixo'; pose(q, q.onde.sentado); sujo = true;
    }
  }
  if (!PARADO) {
    const antes = porta.a, px = moverPorta(porta, [...P.values()].some(q => precisaDaPorta(q.x, q.y, q.rota)), dt);
    if (porta.a !== antes) porFolhas(px);
    const eA = entrada.a; moverPorta(entrada, [...P.values()].some(q => precisaDaEntrada(q.x, q.y, q.rota, q.sair)), dt);
    if (entrada.a !== eA) { porEntrada(); sujo = true; }
  }
  if (destaque && T > destaqueAte) { P.get(destaque)?.el.classList.remove('destaque'); destaque = ''; }
  animarCamera();
  ambiente?.avancar(T);
  if (sujo && !camAnim) rotular(); else if (andou && !camAnim) nomesSoltos();
}
function quadroAnim(t) {
  const dt = Math.min(.1, (t - ultimo) / 1000); ultimo = t;
  avancar(A_PASSO ? 0 : dt);
  requestAnimationFrame(quadroAnim);
}
window.temaAvancar = seg => { for (let r = seg; r > 1e-9; r -= 1 / 60) avancar(Math.min(1 / 60, r)); return +T.toFixed(3); };

// ---------------------------------------------------------------- a câmera: o estúdio inteiro, ou uma sala de perto
const cam = {s: 1, x: 0, y: 0};
let base = 1, qw = W, qh = H, camAnim = null, medindo = false;
let yMundo = 0;                                      // onde o prédio começa dentro do quadro
const ALTO_FAIXA = 40, VAO_FAIXA = 8;                // a barra dos times: a altura de uma faixa e o vão entre ela e o prédio
const SOBE_FAIXA = 18;                               // px que a faixa cresce para cima quando sobra palco: o prédio não sai do lugar
const SX = x => x * cam.s + cam.x, SY = y => y * cam.s + cam.y;
// Os textos por cima da cena têm 16 px com a cena no tamanho do desenho. Em tela menor encolhem junto com ela; com a
// câmera perto de uma sala crescem em passos inteiros (32 px, 48 px), para a letra continuar de pixel inteiro.
let Lr = 1, Lh = 1;                                  // escala dos rótulos (segue a câmera) e das faixas dos times
const RX = x => SX(x) / Lr, RY = y => SY(y) / Lr;
const DPR = () => window.devicePixelRatio || 1;
function medir() {
  const r = cena.getBoundingClientRect(); if (!r.width || !r.height) return;
  const escala = w => escalaDaCena(r.width, r.height, w, DPR());
  // a ala do CEO só entra quando não encolhe o prédio: abaixo disso ela some e a cena fica a de antes
  const antes = comAla;
  comAla = escala(W0 + ALA) >= escala(W0) - 1e-6;
  W = comAla ? W0 + ALA : W0; base = escala(W);
  ala.hidden = !comAla; mundo.style.width = W + 'px'; SALAS['sala-ceo'].placa.hidden = !comAla;
  if (!comAla && lente.sala === 'sala-ceo') lente.sala = '';
  // a ala sumiu (a janela encolheu): quem estava nela ou na passagem continua do fim do corredor do Café
  if (antes && !comAla) for (const q of P.values()) if (q.id !== 'ceo' && q.x > 1486) { q.x = 1480; q.y = Y.C; q.onde = null; q.rota = []; por(q); }
  if (antes !== comAla && E && !medindo) { medindo = true; aoEstado(E.inteiro, false); medindo = false; }
  qw = Math.round(W * base); qh = Math.round(H * base);
  Lh = Math.min(1, base); yMundo = 0;
  // As faixas dos times ficam numa barra própria, logo acima do prédio, sem encostar nele: nunca cobrem a pintura nem
  // a encolhem. Com espaço no palco, a barra e o prédio são um bloco só, centrado, e o prédio desce o quanto a barra
  // ocupa. Sem espaço (em 1920x1080 sobram 16 px), a barra sobe para o espaço livre da linha das abas.
  const barra = JOGOS.length ? Math.round((ALTO_FAIXA + VAO_FAIXA) * Lh) : 0, acima = qh + barra <= r.height;
  const esq = Math.round((r.width - qw) / 2), topo = Math.round((r.height - qh - (acima ? barra : 0)) / 2) + (acima ? barra : 0);
  Object.assign(quadro.style, {left: esq + 'px', top: topo + 'px', width: qw + 'px', height: qh + 'px'});
  const alta = acima && barra && Lh === 1 && topo - barra >= SOBE_FAIXA + 16 ? SOBE_FAIXA : 0;
  hud.classList.toggle('alta', alta > 0);
  porLados(acima ? ladoDoPalco(Math.min(esq, r.width - esq - qw), base) : null, topo - barra - alta, qh + barra + alta);
  const rw = wrap.getBoundingClientRect(), x0 = Math.round(r.left - rw.left), y0 = Math.round(r.top - rw.top);      // o palco dentro do #mapa-wrap
  let hx = x0 + esq, hy = y0 + topo - barra;
  // A aba Perguntas fica em toda tela e em todo tamanho. Com a barra na linha das abas (em 1920x1080), ela começa
  // depois da aba, e quem sai da barra é a casa "N sem jogo agora", para as faixas dos jogos não perderem largura
  // (opção C).
  const ultimaAba = [...telas.children].filter(b => b.offsetWidth).pop() || telas;
  hy -= alta;
  if (!acima) { hx = Math.max(hx, Math.round(ultimaAba.getBoundingClientRect().right - rw.left) + 16); hy = Math.round((y0 - 2 - ALTO_FAIXA * Lh) / 2); }
  let util = (x0 + esq + qw - hx) / Lh - 2;      // 2 px: a sombra da última faixa acaba na quina do prédio
  const curta = util < 1400, casa = curta ? 150 : 186; reparte = repartirFaixas(JOGOS.length, util, acima ? casa : 0);
  const {filas, colunas} = reparte, poucas = JOGOS.length < 3, duas = filas === 2, semCasa = !acima && !poucas && !duas;
  hud.classList.toggle('poucas', poucas); hud.classList.toggle('duas', duas); hud.style.gridTemplateColumns = '';
  hud.classList.toggle('curta', curta); hud.classList.toggle('nas-abas', !acima); hud.classList.toggle('sem-casa', semCasa); hud.classList.toggle('reduzido', Lh < 1 && !letraInteira(Lh, DPR()));
  const vaos = 8 * (colunas - 1);
  if (duas) hud.style.gridTemplateColumns = `repeat(${colunas - 1}, ${Math.floor((util - vaos) / colunas)}px) 1fr`;      // a última coluna leva a sobra
  else if (semCasa) {      // as faixas saem com largura inteira: a sobra (com três, 0 a 2 px) sai do começo da barra, a ponta fica na quina
    const sobra = (Math.floor(util) - vaos) % colunas + (util - Math.floor(util));
    util -= sobra; hx += sobra * Lh;
  } else {      // a casa leva a sobra
    const sobra = Math.max(0, Math.round(util - vaos - 8 - casa)) % colunas;
    hud.style.setProperty('--casa', casa + sobra + 'px'); hud.style.setProperty('--faixa', larguraDaFaixa(JOGOS.length, util, casa) + 'px');
  }
  Object.assign(hud.style, {transform: `scale(${Lh})`, left: hx + 'px', top: hy + 'px', width: util + 'px'});
  Object.assign(afastar.style, {transform: `scale(${Lh})`, top: Math.round(10 * Lh) + 'px'});
  caberNasFaixas();
}
// Escala inteira: cada imagem vai pixel a pixel. Escala quebrada abaixo de 4 px por pixel da arte: amplia inteiro e
// deixa o navegador reduzir a sobra suavizando (ver pintar). Acima disso a diferença entre pixels vizinhos não se vê.
function nitidez(s) {
  const a = 2 * s * DPR(), liso = Math.abs(a - Math.round(a)) >= .02 && a < 4, k = liso ? Math.ceil(a) : 1;
  mundo.classList.toggle('liso', liso);
  if (k === KB) return;
  KB = k; for (const c of mundo.querySelectorAll('canvas.bm')) pintar(c);
}
function alvoDaCamera() {
  const s0 = SALAS[lente.sala]; if (!s0) return {s: base, x: 0, y: yMundo};
  const r = s0.ret;
  const z = lim(Math.floor(Math.min(qw / ((r[2] - r[0]) * base), qh / ((r[3] - r[1]) * base)) * 2) / 2, 1, 2.5), p = 1 / (2 * DPR());
  let s = base * z; if (Math.abs(base / p - Math.round(base / p)) < 1e-6) s = Math.max(base, Math.floor(s / p + 1e-6) * p);    // de perto também em passo inteiro
  const x = lim(qw / 2 - (r[0] + r[2]) / 2 * s, qw - W * s, 0);
  const y = Math.min(yMundo, Math.max(qh - H * s, qh / 2 - (r[1] + r[3]) / 2 * s));
  return {s, x: Math.round(x), y: Math.round(y)};
}
function irCamera(jaJa) {
  const a = alvoDaCamera(); nitidez(a.s);
  if (jaJa || PARADO || (Math.abs(a.s - cam.s) < .001 && a.x === cam.x && a.y === cam.y)) { Object.assign(cam, a); camAnim = null; porCamera(); rot.classList.remove('movendo'); sujo = true; return; }
  camAnim = {de: {...cam}, para: a, ini: T}; rot.classList.add('movendo');
}
function porCamera() { mundo.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`; }
function animarCamera() {
  if (!camAnim) return;
  const k = Math.min(1, (T - camAnim.ini) / .45), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2, {de, para} = camAnim;
  cam.s = de.s + (para.s - de.s) * e; cam.x = de.x + (para.x - de.x) * e; cam.y = de.y + (para.y - de.y) * e;
  if (k >= 1) { Object.assign(cam, para); camAnim = null; rot.classList.remove('movendo'); sujo = true; }
  porCamera();
}

// ---------------------------------------------------------------- nomes, balões e placas (texto sempre em 16 px, por cima da cena)
const medidor = document.createElement('canvas').getContext('2d');
const larg = (t, extra) => { medidor.font = "700 16px 'Pixel Operator'"; return Math.ceil(medidor.measureText(t).width / 2) * 2 + extra; };
function enfileirar(itens, x0, x1) {
  let fim = -1e9;
  for (const it of itens) { let l = lim(it.x - it.w / 2, x0, Math.max(x0, x1 - it.w)); if (l < fim + 4) l = fim + 4; it.l = Math.round(l); fim = it.l + it.w; }
  let ini = x1; for (let k = itens.length - 1; k >= 0; k--) { const it = itens[k]; if (it.l + it.w > ini) it.l = Math.floor(ini - it.w); ini = it.l - 4; }
}
const st = f => f.id === 'ceo' ? 'ceo' : f.estado;
const nomeado = q => (lente.time && membro(q.f, lente.time)) ||
  q.id === 'ceo' || modoNome === 'todos' || ['trabalhando', 'aguardando', 'pausa'].includes(q.f.estado) || q.dest?.tipo === 'recepcao' || q.dest?.tipo === 'balcao' ||
  (lente.sala && (q.f.setor === lente.sala || (salaDaMesa(q.id) || {}).id === lente.sala || (q.id === 'ceo' && lente.sala === E.setor_base)));
function cracha(q, w, x, y, andando) {
  const s = st(q.f), k = timeDe(q.f), e = novo('button', 'cracha' + (s === 'ceo' ? ' ceo' : s === 'aguardando' ? ' st-a' : '') + (k ? ' do-time' : ''), null, rot);
  e.type = 'button'; e.dataset.foco = 'cracha:' + q.id; if (k) e.style.setProperty('--t', corDoJogo(k));
  e.innerHTML = (s === 'ceo' ? '' : `<i class="pt st-${esc(s)}"></i>`) + esc(textoDoNome(q, andando));
  q.tagX = Math.round(x); q.tagY = Math.round(y);
  Object.assign(e.style, {left: q.tagX + 'px', top: q.tagY + 'px', width: w + 'px'});
  e.onclick = () => { focar(q.id); abrirFunc(q.id); };
  return e;
}
const duasFilas = sala => [...LUGAR.values()].some(l => l.sala === sala && l.fundo);
const textoDoNome = (q, andando) => q.id === 'ceo' ? q.f.nome + ' (CEO)' : q.f.nome + (andando && q.f.estado === 'aguardando' ? ' · aguarda você' : q.deFora ? ' · ' + curto((setorDe[q.f.setor] || {}).nome || '') : '');
const bordaDoNome = q => q.id === 'ceo' ? 14 : timeDe(q.f) ? 31 : 27;
const largDoNome = (q, andando) => larg(textoDoNome(q, andando), bordaDoNome(q));
const fraseDe = f => f.card ? '' : f.atividade || f.worker?.descricao || 'trabalhando';
function rotular() {
  sujo = false; if (!E) return;
  Lr = cam.s / Math.max(1, base); if (Lr > 1) Lr = Math.floor(Lr + .001);
  Object.assign(rot.style, {transform: `scale(${Lr})`, width: qw / Lr + 'px', height: qh / Lr + 'px'});
  quadro.classList.toggle('reduzido', [Lh, Lr].some(v => v < 1 && !letraInteira(v, DPR())));
  const lw = qw / Lr;
  for (const e of [...rot.querySelectorAll('.cracha, .fala, .placa-sub')]) e.remove();
  // a placa da recepção antes dos crachás: o de quem atende começa depois dela, pela largura de agora (EST-nn r3: com a
  // largura da rodada anterior, um nome comprido voltava para baixo da placa em 2560x1440)
  const nEntrada = (E.cards || []).filter(c => c.etapa === 'entrada' && c.status).length;
  placaRec.innerHTML = 'Recepção' + (nEntrada ? `<span class="n entrada">${nEntrada}</span>` : '');
  placaRec.classList.toggle('justa', nEntrada > 9);      // com dois algarismos, a placa aperta as bordas para o nome caber ao lado
  // na frente do balcão, logo abaixo do tampo, numa linha só com o nome de quem atende (`balcao`, abaixo): mais alta, ela
  // cobria o corpo dele; mais baixa, a cabeça de quem passa na frente
  Object.assign(placaRec.style, {left: Math.round(RX(186)) + 'px', top: Math.round(RY(PLACA_REC)) + 'px'});
  const grupos = new Map();
  for (const q of P.values()) {
    q.tag = q.fala = q.mais = q.rente = null; q.tagSolto = q.deFora = false;
    const fora = !!lente.time && !membro(q.f, lente.time);
    q.el.classList.toggle('fora', fora); q.el.classList.toggle('destaque', destaque === q.id);
    if (!q.onde || q.onde.tipo === 'chao') {              // quem anda ou passeia leva o nome consigo, logo abaixo dos pés
      // quem espera você e ainda está a caminho da Direção leva o aviso no próprio crachá (a bandeira só cabe sobre quem já chegou)
      if (nomeado(q)) { q.tagW = largDoNome(q, true); q.tag = cracha(q, q.tagW, RX(q.x) - q.tagW / 2, RY(q.y + 4), true); q.tag.classList.add('solto'); q.tagSolto = true; if (fora) q.tag.classList.add('fora'); }
      continue;
    }
    // o CEO no trono tem a linha dele: o crachá vai logo abaixo da mesa, e não disputa a largura com o da fila
    const o = q.onde, ch = o.sala ? o.sala.id + (o.tipo === 'fila' && o.sala.ala ? '|fila' : o.fundo ? '|fundo' : o.sala.ala && o.tipo === 'mesa' ? '|trono' : '|frente') : o.tipo;
    if (!grupos.has(ch)) grupos.set(ch, []); grupos.get(ch).push(q);
  }
  for (const [id, m] of MESA) { const f = id === 'ceo' ? ceo() : funcDe[id]; m.el?.classList.toggle('fora', !!lente.time && (id.startsWith('vago:') || (!!f && !membro(f, lente.time)))); }
  // a plaquinha do sub-setor, na parede sobre a mesa de quem é dele: acima da bandeira do card, sem encostar nela
  const plaquinhas = new Map();
  for (const [id, m] of MESA) {
    const sub = subsetorDe(id), sala = salaDaMesa(id); if (!sub || !sala) continue;
    if (!plaquinhas.has(sala)) plaquinhas.set(sala, []);
    plaquinhas.get(sala).push({id, m, sub, x: RX(m.x), w: larg(sub.nome, 12)});
  }
  for (const [sala, ps] of plaquinhas) {
    // sala com duas filas (mais de quatro mesas): a parede é das bandeiras e dos nomes da fila do fundo, e a plaquinha
    // não cabe sem cobrir texto; ela volta quando a sala tem uma fila só
    if (duasFilas(sala)) continue;
    ps.sort((a, b) => a.x - b.x); enfileirar(ps, RX(sala.x0 + 2), RX(sala.x1 - 2));
    for (const pq of ps) {
      const e = novo('span', 'placa-sub', esc(pq.sub.nome), rot); e.title = `${pq.sub.nome}: ${pq.sub.faz || ''}`;
      Object.assign(e.style, {left: pq.l + 'px', top: Math.round(RY(pq.m.y - 60) - 26 - 4 - 22) + 'px', width: pq.w + 'px'});
      if (lente.time) e.classList.add('fora');
    }
  }
  for (const qs of grupos.values()) {
    qs.sort((a, b) => a.x - b.x);
    const o = qs[0].onde, noFundo = !!o.fundo;
    // os nomes, como as bandeiras, ficam entre as paredes da sala; a sala do CEO não tem vizinha, e a faixa é a do desenho da ala
    const daSala = o.sala && (o.sala.ala ? [o.sala.x0 - 8, o.sala.x1 + 8] : entreAsParedes(o.sala)), faixaX = daSala ? [Math.ceil(RX(daSala[0])), Math.floor(RX(daSala[1]))] : o.tipo === 'cafe' ? [RX(960), RX(1496)] : [Math.max(2, RX(qs[0].x) - 70), Math.min(lw - 2, RX(qs[qs.length - 1].x) + 70)];
    const nomes = qs.filter(nomeado).map(q => ({q, x: RX(q.x), w: largDoNome(q), borda: bordaDoNome(q)}));
    // o nome de quem espera ao lado da recepção começa 8 px depois dela, e a faixa se estende para a direita o quanto ele
    // precisar (EST-nn r2: o nome ficava por baixo da placa)
    if (o.tipo === 'recepcao') {
      faixaX[0] = Math.max(faixaX[0], Math.round(RX(CANTOS[0][3]) + 8));
      faixaX[1] = Math.min(lw - 2, Math.max(faixaX[1], faixaX[0] + nomes.reduce((a, t) => a + t.w + 4, 0)));
    }
    const frente = o.sala && !o.sala.ala ? RY(frenteDaSala(o.sala)) : Infinity;
    const noCafeXc = o.tipo === 'cafe' ? RX(CAFE[0][0] + 26) + placaCafe.offsetWidth / 2 + 8 : 0;
    const naFila = q => q.onde.tipo === 'fila', fila = qs.filter(naFila);
    // sem a ala, a fila fica na Direção, ao lado da mesa do CEO: o nome dele e os da equipe entram no mesmo bloco
    const chaoDaFila = fila.length ? Math.max(...qs.map(q => q.y)) : 0;
    // e o crachá de quem espera diz o setor dele: sem isso, parecia alguém da Direção
    const deFora = (q, com) => { q.deFora = com && naFila(q) && q.f.setor !== o.sala.id; return largDoNome(q); };
    // quem está na frente das mesas fica rente ao vidro: os nomes vão para a parede. Com duas filas de mesas, ela já é da do fundo
    const deTras = Math.min(...qs.map(q => q.y)), naParede = chaoDaFila > deTras && !o.sala.ala && !duasFilas(o.sala) && !plaquinhas.has(o.sala);
    const linhas = noCafeXc ? linhasDoCafe(nomes, faixaX[0], noCafeXc, faixaX[1]) : naParede ? filaNaParede(nomes, deFora, faixaX[0], faixaX[1]) :
      chaoDaFila && !o.sala.ala ? filaNaDirecao(nomes, deFora, faixaX[0], faixaX[1], 2)[0] :
      chaoDaFila ? linhasDaFila(nomes, faixaX[0], faixaX[1]) : linhasDaSala(nomes, faixaX[0], faixaX[1], noFundo || soUmaNaFrente(RY(Math.max(...qs.map(q => q.y))), frente));
    // o bloco nunca desce até o rosto de quem atende na recepção: com linhas demais, ele sobe
    // na parede ele termina 2 px acima das bandeiras; com três linhas, uma borda fica sobre a outra, e elas cabem abaixo da placa
    const passo = naParede && linhas.length > 2 ? 18 : 20;
    const topoDaFila = naParede ? RY(deTras - 60) - 26 - passo * linhas.length - (passo === 20 ? 2 : 0) : chaoDaFila && Math.min(RY(chaoDaFila + 4), RY(o.sala.ala ? H : BALCAO[1] - 60) - 2 - 20 * linhas.length);
    let topoDosNomes = Infinity;
    linhas.forEach((ln, k) => { const acima = !!noCafeXc && k === 1;
      if (o.tipo === 'balcao' && ln.length) { const p = placaRec.offsetWidth; placaRec.style.left = Math.round(placaENome(p, ln[0], RX(188), RX(VAO_DO_BALCAO[0]), RX(VAO_DO_BALCAO[1])) + p / 2) + 'px'; }
      const y = t => o.sala && o.sala.ala && o.tipo === 'mesa' ? RY(MESA_ALA[4] + 4) : o.tipo === 'balcao' ? Math.round(RY(PLACA_REC)) + 1 + k * 20 : noFundo || acima ? RY(t.q.y - 60) - 22 : (chaoDaFila ? topoDaFila : topoDaFrente(RY(t.q.y + 4), frente, linhas.length)) + k * passo;
      for (const t of ln) { t.q.tagW = t.w; t.q.tag = cracha(t.q, t.w, t.l, y(t)); if (!naParede) topoDosNomes = Math.min(topoDosNomes, t.q.tagY); if (t.justo) t.q.tag.classList.add(t.minimo ? 'minimo' : 'justo'); if (t.q.el.classList.contains('fora')) t.q.tag.classList.add('fora'); } });
    // a bandeira acima da cabeça: o card de quem trabalha, ou "aguarda você" (amarela) de quem espera na Direção
    // com mais de uma fileira, a bandeira é uma só, sobre a de trás: uma por pessoa cobriria os rostos e sairia da sala
    const atras = Math.min(...fila.map(q => q.y)), umaSo = fila.some(q => q.y > atras);
    // numa sala de setor, de parede a parede; fora dela, a faixa dos nomes. Na fila do fundo o "+N" não vai
    // para a mesa: as bandeiras da fila da frente passam ali
    const vao = o.sala && !o.sala.ala && entreAsParedes(o.sala), bordas = vao ? [Math.ceil(RX(vao[0])), Math.floor(RX(vao[1]))] : faixaX;
    const falas = qs.filter(q => q.f.estado === 'trabalhando' && !naFila(q) || naFila(q) && (!umaSo || q === fila.find(o => o.y === atras)))
      .map(q => { const frase = naFila(q) ? '' : fraseDe(q.f), txt = frase ? fraseDoBalao(frase, t => larg(t, 0), !!vao) : !naFila(q) ? q.f.card : umaSo ? fila.length + ' aguardam você' : 'aguarda você';
        return {q, x: RX(naFila(q) && umaSo ? fila.filter(o => o.y === atras).reduce((a, o, _, l) => a + o.x / l.length, 0) : q.x), txt, frase, mais: !naFila(q) && q.f.card ? maisCards(q.f) : '', semCard: !!frase}; });
    // a segunda altura é a da plaquinha do sub-setor e a do rosto de quem está na fila do fundo: só onde não há nem uma nem outra
    const podeSubir = vao && !o.sala.fixa && !noFundo && !fila.length && !duasFilas(o.sala) && !plaquinhas.has(o.sala);
    const rente = vao && !noFundo && !fila.length && duasFilas(o.sala);
    if (rente) naFrenteDaMesa(falas, bordas[0], bordas[1], t => larg(t, 0));
    else if (caberNaSala(falas, vao ? bordas[1] - bordas[0] : Infinity, t => larg(t, 0), !noFundo) || !podeSubir) enfileirar(falas, bordas[0], bordas[1]);
    else emDuasAlturas(falas, bordas[0], bordas[1], t => larg(t, 0));
    for (const f of falas) {
      const k = naFila(f.q) ? '' : timeDe(f.q.f), e = novo('span', 'fala' + (naFila(f.q) ? ' espera' : k ? ' do-time' : '') + (f.w < larg(f.dito, FOLGA_FALA) ? ' justa' : ''), esc(f.dito), rot);
      if (k) e.style.setProperty('--t', corDoJogo(k)); if (f.q.el.classList.contains('fora')) e.classList.add('fora');
      // o "+N" que não coube na bandeira fica na frente da mesa de quem tem mais cards, abaixo do rosto e acima dos nomes. Com
      // alguém da fila na frente dessa mesa, ele cairia no rosto da pessoa: some até ela sair
      if (f.naMesa && !fila.some(q => q.y > f.q.y && Math.abs(q.x - f.q.x) < 30)) { const m = f.q.mais = novo('span', e.className + ' na-mesa', esc(f.mais.trim()), rot), w = larg(f.mais.trim(), 8);
        if (k) m.style.setProperty('--t', corDoJogo(k)); Object.assign(m.style, {left: Math.round(RX(f.q.x) - w / 2) + 'px', top: Math.min(Math.round(RY(f.q.y)) - TAMPO, topoDosNomes - 21) + 'px', width: w + 'px'}); }
      // no balcão, a bandeira vai ao lado do rosto, sem a ponta: acima da cabeça ela cairia nos nomes da Direção
      if (o.tipo === 'balcao') { Object.assign(e.style, {left: Math.round(RX(f.q.x + 24)) + 'px', top: Math.round(RY(f.q.y - 56)) + 'px', width: f.w + 'px'}); f.q.fala = e; continue; }
      // rente ao nome, com uma borda sobre a outra; quem passa no corredor a esconde, como esconde o nome (nomesSoltos)
      if (rente) { const t = topoRente(o.sala, Math.min(topoDosNomes, frente - 20)); e.classList.add('na-mesa'); Object.assign(e.style, {left: f.l + 'px', top: t + 'px', width: f.w + 'px'}); f.q.fala = e; f.q.rente = [f.l, t, f.w]; continue; }
      Object.assign(e.style, {left: f.l + 'px', top: Math.round(RY(f.q.y - 60) - (noFundo ? 46 : o.sala?.fixa ? 22 : 26) - (f.alta ? SOBE_FALA : 0)) + 'px', width: f.w + 'px'});
      if (f.alta) e.classList.add('alta');
      if (!noFundo) novo('i', '', null, e).style.left = lim(f.x - f.l, 8, f.w - 12) + 'px';
      f.q.fala = e;
    }
  }
  // as placas das salas
  const largPlaca = (s0) => (RX(s0.x1) - RX(s0.x0)) - 6;
  for (const [id] of ZONAS) {
    const s0 = SALAS[id], dono = anexoDe(id), setor = setorDe[id] || dono;
    const nome = setor ? setor.nome : 'Área vaga', sub = dono ? 'anexo' : setor ? '' : 'espaço para um setor novo';
    // do time, conta quem ESTÁ na sala agora (quem espera na Direção conta lá, não na sala da mesa dele)
    const doTime = lente.time ? [...P.values()].filter(q => membro(q.f, lente.time) && (q.onde || q.dest || {}).sala === s0).length : 0;
    const naSala = f => !Array.isArray(setor.anexo) || salaDaMesa(f.id) === s0;     // com anexo, cada placa conta a sua sala
    const trab = setor ? E.funcionarios.filter(f => f.setor === setor.id && naSala(f) && f.estado === 'trabalhando').length : 0;
    const prontos = (E.prontos || []).filter(g => g.setor === id).length, garg = (E.gargalos || []).filter(g => g.setor === id);
    const chips = (lente.time ? (doTime ? `<span class="n" style="background:${corDoJogo(lente.time)}">${doTime} do time</span>` : '') : trab ? `<span class="n">${trab}</span>` : '') +
      (prontos ? `<span class="n pronto">✓ ${prontos}</span>` : '') + (garg.length ? `<span class="n ${garg.some(g => g.nivel === 'critico') ? 'critico' : 'garg'}">! ${garg.length}</span>` : '');
    const cheio = (sub ? `${esc(nome)} <em>· ${esc(sub)}</em>` : esc(nome)) + chips;
    const cabeCheio = larg(nome + (sub ? ' · ' + sub : ''), 20) + (chips ? 60 : 0) <= largPlaca(s0) + 24;
    s0.placa.innerHTML = cabeCheio ? cheio : esc(curto(nome)) + chips;
    s0.placa.title = setor ? `${nome}: abrir a ficha do setor` : nome;
    Object.assign(s0.placa.style, {left: Math.round(RX((s0.x0 + s0.x1) / 2)) + 'px', top: topoDaPlaca(s0.r, RY) + 'px'});
    if (s0.placaEm) { s0.placa.textContent = nome; Object.assign(s0.placa.style, {left: Math.round(RX(s0.placaEm[0])) + 'px', top: Math.round(RY(s0.placaEm[1])) + 'px'}); }      // na sala do corredor só cabe o nome
    s0.veu.hidden = !(lente.time && !doTime); s0.alvo.classList.toggle('dentro', id === lente.sala);
    s0.alvo.title = (id === lente.sala ? 'Afastar' : 'Aproximar: ' + nome);
  }
  { const s0 = SALAS['sala-ceo'], doTime = lente.time ? [...P.values()].filter(q => q.id !== 'ceo' && membro(q.f, lente.time) && (q.onde || q.dest || {}).sala === s0).length : 0;
    // na altura das placas das salas de cima: antes ela ficava 40 px acima, na faixa das janelas, por causa da
    // ponta do trono, que agora passa por trás dela, no meio: a placa, o crachá e a fila ficam no eixo do trono
    s0.placa.innerHTML = 'Sala do CEO' + (doTime ? `<span class="n" style="background:${corDoJogo(lente.time)}">${doTime} do time</span>` : '');
    s0.placa.hidden = !comAla;      // antes de medir: escondida, ela mede 0
    let cx = RX(TRONO[0]); const meia = s0.placa.offsetWidth / 2, topo = topoDaPlaca(0, RY);
    if (comAla && !afastar.hidden) { const aL = (qw - 10 - afastar.offsetWidth * Lh) / Lr, aB = (14 + afastar.offsetHeight) * Lh / Lr;
      if (topo < aB + 4) cx = placaDoCeo(cx, meia, RX(s0.x0), aL); }
    if (cx === null) s0.placa.hidden = true;
    Object.assign(s0.placa.style, {left: Math.round(cx) + 'px', top: topo + 'px'});
    s0.veu.hidden = !(lente.time && !doTime);
    s0.alvo.classList.toggle('dentro', lente.sala === 'sala-ceo'); s0.alvo.title = lente.sala === 'sala-ceo' ? 'Afastar' : 'Aproximar: Sala do CEO'; }
  for (const [id, nome] of CANTOS) { const s0 = SALAS[id]; s0.alvo.classList.toggle('dentro', lente.sala === id); s0.alvo.title = lente.sala === id ? 'Afastar' : 'Aproximar: ' + nome + (id === 'recepcao' ? ', a entrada de cards' + (nEntrada ? ` (${nEntrada} para triar)` : '') : ''); }
  // de perto, só a sala aproximada recebe o Tab: o foco numa que está fora da vista rolaria a cena até ela
  for (const s0 of Object.values(SALAS)) if (s0.alvo) s0.alvo.tabIndex = !lente.sala || lente.sala === s0.id ? 0 : -1;
  Object.assign(placaCafe.style, {left: Math.round(RX(CAFE[0][0] + 26)) + 'px', top: Math.round(RY(312)) + 'px'});
  for (const q of P.values()) { const v = cabeNaVista(SX(q.x) - 20 * cam.s, SY(q.y - 60), 40 * cam.s, 60 * cam.s) ? '' : 'hidden'; q.naVista = !v;
    for (const e of [q.tag, q.fala, q.mais]) if (e) e.style.visibility = v || (rotuloNaVista(e) ? '' : 'hidden'); }
  for (const e of rot.querySelectorAll('.zona')) { e.style.visibility = ''; e.style.visibility = rotuloNaVista(e) ? '' : 'hidden'; }
  fixos = [...rot.querySelectorAll('.zona, .cracha:not(.solto), .fala, .placa-sub')].filter(e => e.style.visibility !== 'hidden')
    .map(e => ({e, l: e.offsetLeft - (e.classList.contains('zona') ? e.offsetWidth / 2 : 0), t: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight}));
  nomesSoltos();
}

// ---------------------------------------------------------------- a capa neutra
// O jogo sem capa, ou com o arquivo faltando, ganha uma desenhada aqui: a cor dele e a sigla, numa letra de 5x7 blocos. Sai
// no tamanho das capas de arte/jogos (180x144) e, para a faixa, no tamanho em que a faixa a mostra (45x36).
const LETRAS = Object.fromEntries(('Aehhvhhh Buhhuhhu CehgggHe Duhhhhhu Evgguggv Fvgguggg Gehgnhhf Hhhhvhhh Ie44444e J72222ic Khikokih Lggggggv Mhrllhhh Nhpljhhh Oehhhhhe Puhhuggg Qehhhlid ' +
  'Ruhhukih Sfgge11u Tv444444 Uhhhhhhe Vhhhhha4 Whhhllla Xhha4ahh Yhha4444 Zv1248gv 0ehjlphe 14c4444e 2eh1248v 3v2421he 426aiv22 5vgu11he 668guhhe 7v124888 8ehhehhe 9ehhf12c').split(' ')
  .map(l => [l[0], [...l.slice(1).toLowerCase()].map(c => parseInt(c, 32))]));
// A sigla vai numa linha; se nela a letra ficaria com menos de `minimo` px por bloco, vai em duas.
function arrumarSigla(sigla, larg, alto, minimo) {
  const cabe = linhas => { const n = Math.max(1, Math.ceil(sigla.length / linhas)); return Math.floor(Math.min(larg / (6 * n - 1), alto / (8 * linhas - 1))); };
  const linhas = cabe(1) >= minimo || cabe(2) <= cabe(1) ? 1 : 2, n = Math.ceil(sigla.length / linhas);
  return {bloco: Math.max(1, cabe(linhas)), linhas: linhas === 1 ? [sigla] : [sigla.slice(0, n), sigla.slice(n)]};
}
const cacheCapa = new Map();
function capaNeutra(j, naFaixa) {
  const cor = /^#[0-9a-f]{6}$/i.test(corDoJogo(j.chave)) ? corDoJogo(j.chave) : '#8a8fa8', chave = [j.chave, cor, !!naFaixa].join();
  if (cacheCapa.has(chave)) return cacheCapa.get(chave);
  const k = naFaixa ? 1 : 4, w = 45 * k, h = 36 * k, p = naFaixa ? 1 : 2, c = document.createElement('canvas'); c.width = w; c.height = h;      // p: o tamanho do pixel da arte
  const g = c.getContext('2d'), r = (x, y, l, a, t) => { g.fillStyle = tom(cor, t); g.fillRect(x, y, l, a); };
  r(0, 0, w, h, .2);
  for (let y = 0; y < h; y += p) for (let x = 0; x < w; x += p) { const f = y / h, X = x / p, Y = y / p; if (f > .75 || f > .5 && (X + Y) % 2 === 0 || f > .3 && X % 4 === 0 && Y % 4 === 0) r(x, y, p, p, .32); }      // o chão clareia em pontos
  if (!naFaixa) for (const [x, y, l, a] of [[8, 8, w - 16, p], [8, h - 10, w - 16, p], [8, 8, p, h - 16], [w - 10, 8, p, h - 16]]) r(x, y, l, a, .6);
  const {bloco, linhas} = arrumarSigla(String(j.chave).toUpperCase(), w - (naFaixa ? 5 : 36), h - (naFaixa ? 4 : 40), naFaixa ? 2 : 4), b = naFaixa ? bloco : bloco - bloco % 2 || 2;
  const alto = b * (8 * linhas.length - 1), y0 = Math.floor((h - alto) / 2 / p) * p;
  linhas.forEach((t, i) => [...t].forEach((l, q) => (LETRAS[l] || []).forEach((bits, y) => { for (let x = 0; x < 5; x++) if (bits >> 4 - x & 1) {
    const X = Math.floor((w - b * (6 * t.length - 1)) / 2 / p) * p + b * (6 * q + x), Y = y0 + b * (8 * i + y), s = Math.max(p, b >> 2);
    r(X + s, Y + s, b, b, .08); } })));
  linhas.forEach((t, i) => [...t].forEach((l, q) => (LETRAS[l] || []).forEach((bits, y) => { for (let x = 0; x < 5; x++) if (bits >> 4 - x & 1)
    r(Math.floor((w - b * (6 * t.length - 1)) / 2 / p) * p + b * (6 * q + x), y0 + b * (8 * i + y), b, b, 1); })));
  cacheCapa.set(chave, c.toDataURL()); return cacheCapa.get(chave);
}
// ---------------------------------------------------------------- os times numa barra acima do prédio: uma faixa por jogo
// A faixa diz quantas pessoas trabalham no jogo agora, com o rosto delas: é a conta do servidor (`trabalhando`, em
// painel/jogos.py), de quem tem um subagente ou uma sessão viva num card dele. Alocado no time e parado não conta, e card
// do estúdio não acende jogo nenhum. Sem ninguém, o quadro inteiro apaga em cinza e o texto diz o mesmo. As
// perguntas do board ficam na aba Perguntas e no topo, não na faixa.
function faixaDoTime(j) {
  const quem = ids => (ids || []).map(id => funcDe[id]).filter(Boolean), trab = quem(j.trabalhando), esp = quem(j.aguardando), testes = j.testes || [], aberto = lente.time === j.chave;
  return `<button type="button" class="time-card${aberto ? ' ativo' : ''}${trab.length || testes.length ? '' : ' parado'}" data-k="${esc(j.chave)}" data-foco="time:${esc(j.chave)}" style="--t:${corDoJogo(j.chave)}" title="${aberto ? 'Voltar ao estúdio inteiro' : 'Acender só o time de ' + esc(j.nome)}${testes.map(t => '&#10;' + esc(ditoDoTeste(t))).join('')}">` +
    `<img class="capa" ${capaDe(j, true)} alt="">` +
    `<span class="txt"><b>${esc(j.nome)}</b><small>${contaDoJogo(j)}</small></span>` +
    `<span class="caras" data-n="${trab.length}">${trab.slice(0, 5).map(f => rostoHtml(f)).join('')}${trab.length ? '<i class="mais-r"></i>' : ''}${testes.map(testeHtml).join('')}${esp.length ? `<em>${esp.length} ${esp.length === 1 ? 'aguarda' : 'aguardam'}<span> você</span></em>` : ''}</span>` +
    `</button>`;
}
// Os testes que rodam ou esperam a vez na máquina sem ninguém trabalhando neles (`testes`, em painel/jogos.py): têm conta
// própria, porque não são gente trabalhando. O ícone e o texto separam quem roda (o triângulo) de quem espera a vez (a ampulheta).
function contaDoJogo(j) {
  const trab = (j.trabalhando || []).filter(id => funcDe[id]).length, rodam = (j.testes || []).filter(t => t.estado === 'rodando').length, fila = (j.testes || []).length - rodam;
  return [trab && trab + ' trabalhando', rodam && rodam + (rodam === 1 ? ' teste rodando' : ' testes rodando'), fila && fila + ' na fila'].filter(Boolean).join(' · ') || 'Ninguém trabalhando';
}
const iconeDoTeste = t => `<svg class="ic-teste" viewBox="0 0 12 12" aria-hidden="true"><path d="${t.estado === 'fila' ? 'M2 1h8v2L7 6l3 3v2H2V9l3-3-3-3z' : 'M3 1l8 5-8 5z'}"/></svg>`;
const ditoDoTeste = t => [(funcDe[t.func] || {}).nome, t.card, t.texto].filter(Boolean).join(' · ');
const testeHtml = t => `<span class="teste ${t.estado}">${iconeDoTeste(t)}${funcDe[t.func] ? rostoHtml(funcDe[t.func]) : ''}<span>${funcDe[t.func] ? `<span class="nome">${esc(funcDe[t.func].nome)} · </span>` : ''}${esc(t.card)}<span class="frase"> · ${esc(t.texto)}</span></span></span>`;
// O `src` da capa de um jogo, na faixa ou no quadro. Capa que não carregou uma vez não se pede de novo.
const SEM_CAPA = new Set();
function capaDe(j, naFaixa) {
  if (!j.capa || SEM_CAPA.has(j.capa)) return `src="${capaNeutra(j, naFaixa)}"`;
  // `capa_foco` é o canto da capa que a faixa mostra, em px ("-133px -20px"); sem ele, a capa inteira, reduzida
  const foco = naFaixa && /^-?\d+px -?\d+px$/.test(j.capa_foco || '') ? ` style="object-fit: none; object-position: ${j.capa_foco}"` : '';
  return `src="/tema/arte/${esc(j.capa)}" data-capa="${esc(j.chave)}"${foco}`;
}
// A capa do quadro e da aba Jogos: a em alta (`capa_grande`), lisa; sem ela, ou se ela não carregou, a de sempre, em pixels
function capaGrande(j) {
  return j.capa_grande && !SEM_CAPA.has(j.capa_grande) ? `class="lisa" src="/tema/arte/${esc(j.capa_grande)}" data-capa="${esc(j.chave)}" data-grande` : capaDe(j);
}
function semCapa(img) {
  const j = JOGOS.find(x => x.chave === img.dataset.capa); if (!j) return;
  if ('grande' in img.dataset) {      // faltou só a em alta: entra a de sempre, que ainda pode faltar também
    SEM_CAPA.add(j.capa_grande); delete img.dataset.grande; img.classList.remove('lisa');
    if (j.capa && !SEM_CAPA.has(j.capa)) { img.src = '/tema/arte/' + j.capa; return; }
  }
  SEM_CAPA.add(j.capa); img.removeAttribute('data-capa'); img.removeAttribute('style'); img.src = capaNeutra(j, img.classList.contains('capa'));
}
// Quantas faixas cabem na barra, e em quantas filas. Até três jogos é uma fila só, e a faixa tem a largura que tem com três:
// com um jogo ela tomava a barra inteira. De quatro em diante a fila única vale enquanto a faixa tem FAIXA_MIN px. Abaixo
// disso são duas filas de meia altura, sem capa nem rosto, com a casa "N sem jogo agora" na última vaga. Nem assim cabem
// todas: a vaga antes da casa vira o botão que leva à aba Jogos.
const FAIXA_MIN = 300, MEIA_MIN = 230;
function repartirFaixas(n, util, casa) {
  if (n <= 3) return {filas: 1, colunas: 3, cabem: n};
  if ((util - (casa ? casa + 8 : 0) - 8 * (n - 1)) / n >= FAIXA_MIN) return {filas: 1, colunas: n, cabem: n};
  const colunas = Math.max(2, Math.min(Math.ceil((n + 1) / 2), Math.floor((util + 8) / (MEIA_MIN + 8))));
  return {filas: 2, colunas, cabem: n < 2 * colunas ? n : 2 * colunas - 2};
}
// Com um ou dois jogos a faixa tem a largura que tem com três, ou FAIXA_BOA, em que cabem a capa, o nome, quatro rostos e o
// aviso, se a barra tem esse lugar (em 1920x1080, com três, ela perde a capa para o aviso).
const FAIXA_BOA = 520;
const larguraDaFaixa = (n, util, casa) => Math.floor(Math.max((util - 24 - casa) / 3, Math.min(FAIXA_BOA, (util - 8 * n - casa) / Math.max(1, n))));
let reparte = repartirFaixas(0, 0, 0);
function desenharHud() {
  const semJogo = E.funcionarios.filter(f => !timesDe(f.id).length).length;
  hud.innerHTML = JOGOS.map(faixaDoTime).join('') + '<button type="button" class="time-mais" data-foco="times:mais" hidden></button>' +
    `<div class="casa" title="Clique num time para acender só ele, ou numa sala para aproximar."><b>${semJogo} sem jogo agora</b><small>clique num time ou sala</small></div>`;
  hud.hidden = !JOGOS.length || tela !== 'estudio'; caberNasFaixas();
  hud.classList.toggle('com-time', !!lente.time); afastar.hidden = !lente.sala;
}
// A barra é fina: em cada faixa cabe o que couber, nesta ordem. Primeiro o aviso "aguarda você", depois os rostos de
// quem trabalha agora (até cinco) e o "+N" dos que não couberam (ou nada, se nem ele cabe).
function caberNasFaixas() {
  const faixas = [...hud.querySelectorAll('.time-card')], fora = faixas.length - reparte.cabem, resto = hud.querySelector('.time-mais');
  faixas.forEach((f, i) => { f.hidden = i >= reparte.cabem; });
  if (resto) { resto.hidden = fora <= 0; resto.textContent = `mais ${fora} na aba Jogos`; }
  if (reparte.filas === 2) {      // numa linha só: o nome, quantos trabalham e quem aguarda. Não coube: sai a conta, que está na dica
    for (const f of faixas) { const conta = f.querySelector('small'), nome = f.querySelector('b'); conta.hidden = false; conta.hidden = nome.scrollWidth > nome.clientWidth; }
    return;
  }
  for (const c of hud.querySelectorAll('.time-card .caras')) {
    if (!c.clientWidth) continue;
    const rostos = [...c.querySelectorAll(':scope > .ret')], testes = [...c.querySelectorAll('.teste')].reverse(), mais = c.querySelector('.mais-r'), capa = c.parentElement.querySelector('.capa'), total = +c.dataset.n;
    const ocupa = () => [...c.children].filter(e => e.style.display !== 'none').reduce((a, e) => a + e.offsetWidth + 4, -4);
    for (const e of [...rostos, ...testes, capa]) if (e) e.style.display = '';
    // de cada teste, do último para o primeiro, sai a frase, depois o nome (o rosto fica), depois ele: a conta e a dica têm tudo
    for (const e of testes) e.classList.remove('curto', 'minimo');
    for (const e of testes) {
      for (const classe of ['curto', 'minimo']) if (ocupa() > c.clientWidth) e.classList.add(classe);
      if (ocupa() > c.clientWidth) e.style.display = 'none';
    }
    for (let n = rostos.length; ; n--) {
      if (mais) { mais.textContent = '+' + (total - n); mais.style.display = n < total ? '' : 'none'; }
      if (ocupa() <= c.clientWidth || n === 0) break;
      rostos[n - 1].style.display = 'none';
    }
    // o aviso nunca é cortado: sai o "+N", depois o "você" dele (só com quatro jogos ou mais) e, em último caso, a capa
    const estreitas = JOGOS.length > 3; if (estreitas) { c.classList.remove('breve'); c.parentElement.classList.remove('sem-capa'); }
    if (mais && ocupa() > c.clientWidth) mais.style.display = 'none';
    if (estreitas && ocupa() > c.clientWidth) c.classList.add('breve');
    if (capa && ocupa() > c.clientWidth) { capa.style.display = 'none'; if (estreitas) c.parentElement.classList.add('sem-capa'); }
  }
}
document.fonts?.ready.then(caberNasFaixas);
hud.addEventListener('click', ev => { if (ev.target.closest('.time-mais')) { tela = 'jogos'; return porTela(); } const b = ev.target.closest('.time-card'); if (!b) return; lente.time = lente.time === b.dataset.k ? '' : b.dataset.k; aplicarLente(); });
afastar.onclick = () => { lente.sala = ''; aplicarLente(); };

// ---------------------------------------------------------------- a lateral vira a lista do time aberto (ou da sala aproximada)
function lateral() {
  let gente, tit, cor, extra, onde, nota;
  const j = JOGOS.find(x => x.chave === lente.time);
  if (j) { gente = E.funcionarios.filter(f => membro(f, j.chave)); tit = 'Time · ' + j.nome; cor = corDoJogo(j.chave); extra = f => curto((setorDe[f.setor] || {}).nome || ''); onde = 'no time';
    nota = 'O time é quem produz o jogo (' + esc((funcDe[j.produtor] || {}).nome || 'a produção') + ') mais quem tem card aberto do marco.'; }
  else if (lente.sala === 'sala-ceo') { const s0 = SALAS[lente.sala];
    // na sala do CEO só fica quem espera a decisão dele, na passadeira
    gente = E.funcionarios.filter(f => (d => d && d.tipo === 'fila' && d.sala === s0)((P.get(f.id) || {}).dest)); tit = 'Sala do CEO';
    cor = (setorDe[E.setor_base] || {}).cor || '#ffd27a'; onde = 'na sala, com você';
    extra = f => curto((setorDe[f.setor] || {}).nome || '') + ' · ' + (timesDe(f.id).join(' · ') || 'sem jogo');
    nota = 'Quem espera a sua decisão fica de pé na passadeira, diante do trono.'; }
  else if (lente.sala && (setorDe[lente.sala] || anexoDe(lente.sala))) { const s = setorDe[lente.sala] || anexoDe(lente.sala), s0 = SALAS[lente.sala];
    const daSala = f => f.setor === s.id && (!Array.isArray(s.anexo) || salaDaMesa(f.id) === s0);
    // quem é do setor, mais quem veio de outra sala e espera aqui (a fila da Direção): a lista conta os mesmos bonecos que a cena mostra
    const visita = f => f.setor !== s.id && (d => d && d.tipo === 'fila' && d.sala === s0)((P.get(f.id) || {}).dest);
    gente = E.funcionarios.filter(f => daSala(f) || visita(f)); tit = (anexoDe(lente.sala) ? 'Anexo · ' : 'Sala · ') + s.nome; cor = s.cor;
    // o sub-setor vai na lista também: a sala de duas filas não tem parede para a plaquinha dele
    const sub = f => (s.subsetores || []).find(x => x.id === f.subsetor);
    extra = f => (visita(f) ? curto((setorDe[f.setor] || {}).nome || '') + ' · ' : sub(f) ? sub(f).nome + ' · ' : '') + (timesDe(f.id).join(' · ') || 'sem jogo');
    onde = lente.sala === E.setor_base && !comAla ? 'na sala, com você' : 'na sala'; nota = 'A sala é do setor: atende todos os jogos.'; }
  else if (lente.sala === 'recepcao' || lente.sala === 'cafe') {
    // os mesmos bonecos que a cena mostra ali: no café, quem está em pausa; na recepção, a Lucy no balcão e quem espera
    // lugar ao lado dele
    const cafe = lente.sala === 'cafe', ali = f => (d => !!d && (cafe ? d.tipo === 'cafe' : d.tipo === 'balcao' || d.tipo === 'recepcao'))((P.get(f.id) || {}).dest);
    gente = E.funcionarios.filter(ali); tit = cafe ? 'Café' : 'Recepção'; onde = cafe ? 'no café' : 'na recepção';
    cor = cafe ? '#ffd27a' : (setorDe[(funcDe[E.recepcao] || {}).setor] || {}).cor || '#ffd27a';
    extra = f => curto((setorDe[f.setor] || {}).nome || '') + ' · ' + (timesDe(f.id).join(' · ') || 'sem jogo');
    nota = cafe ? 'Quem está em pausa fica no café até voltar ao trabalho.' : 'A recepção é da Recepção do Trello: sincroniza os boards com o painel e tria a Caixa de entrada.'; }
  else { lenteEl.hidden = true; $('conteudo').hidden = false; return; }
  const agora = Date.now() / 1000, topo = lenteEl.scrollTop;
  // no time, a conta é a da faixa: só quem está num card deste jogo; quem trabalha em outra coisa fica embaixo, com o card dela
  const em = (f, est) => j ? (j[est] || []).includes(f.id) : f.estado === est;
  const trab = gente.filter(f => em(f, 'trabalhando')), esp = gente.filter(f => em(f, 'aguardando')), testes = j ? j.testes || [] : [], resto = gente.filter(f => !trab.includes(f) && !esp.includes(f) && !testes.some(t => t.func === f.id));
  const item = f => `<div class="item${f.estado === 'aguardando' ? ' espera' : ''}" data-func="${esc(f.id)}">${pessoaL(f, f.desde ? `<span class="dur">${dur(agora - f.desde)}</span>` : '', esc(f.nome), esc(extra(f)))}<div class="ativ">${f.card ? refCard(f.card) + ' ' : ''}<span class="oque">${esc(f.estado === 'aguardando' ? (f.pergunta || 'aguarda sua decisão') : (f.atividade || ''))}</span></div>${htmlOutros(f)}</div>`;
  const linha = f => `<div class="linha-time" data-func="${esc(f.id)}">${retratoF(f, 36)}<b>${esc(f.nome)}</b><small>${esc(extra(f))} · ${j && f.estado === 'trabalhando' ? (f.card ? 'agora no ' + esc(f.card) : 'em outro trabalho') : esc(nomeEstado(f.estado))}</small></div>`;
  const doTeste = t => { const f = funcDe[t.func]; return `<div class="item"${f ? ` data-func="${esc(f.id)}"` : ''}>${f ? pessoaL(f, t.desde ? `<span class="dur">${dur(agora - t.desde)}</span>` : '', esc(f.nome), esc(extra(f))) : ''}<div class="ativ">${refCard(t.card)} <span class="oque">${iconeDoTeste(t)} ${esc(t.texto)}</span></div></div>`; };
  const sec = (cls, t, fs, faz) => fs.length ? secao(t, fs.length, cls) + fs.map(faz).join('') : '';
  lenteEl.innerHTML = `<div class="cab-time" style="--t:${cor}"><b>${esc(tit)}</b><small>${gente.length} ${onde} · ${testes.length ? contaDoJogo(j) : trab.length + ' trabalhando'}${esp.length ? ' · ' + esp.length + ' aguarda você' : ''}</small><button type="button" data-voltar>voltar ao estúdio inteiro</button></div>` +
    sec('est-aguardando', 'Aguarda você', esp, item) + sec('est-trabalhando', 'Trabalhando agora', trab, item) +
    sec('est-trabalhando', 'Testes rodando', testes.filter(t => t.estado === 'rodando'), doTeste) + sec('est-pausa', 'Testes na fila, esperando a vez', testes.filter(t => t.estado === 'fila'), doTeste) +
    sec(lente.sala === 'cafe' ? 'est-pausa' : 'est-disponivel', j ? 'No time, sem card deste jogo agora' : lente.sala === 'cafe' ? 'No café' : 'Livres agora', resto, linha) + `<p class="vazio">${nota}</p>`;
  lenteEl.hidden = false; $('conteudo').hidden = true; lenteEl.scrollTop = topo; maisAbaixo();
}
// A lista da lateral rola. Quando sobra coisa abaixo da dobra, um aviso diz quantas linhas faltam, em vez de a
// última ficar só cortada pela barra de baixo.
const LINHAS = '.item, .linha-time, .setor-l, .sess, .garg, .lrank, .liga-f, .grafico, .etapa .card, .feed-l';
// o que nunca aparece pela metade: uma linha de texto, um cartão pequeno, uma figura
const INTEIROS = '.item, .linha-time, .sess, .garg, .lrank, .liga-f, .etapa .card, .feed-l, .rel-t, .hbar, .rank, .tab-cons tr, canvas, img, svg, button, select';
const listaAtiva = () => lenteEl.hidden ? $('conteudo') : lenteEl;
function maisAbaixoJa() {
  maisPedido = 0;
  const el = listaAtiva(), r = el.getBoundingClientRect(), pai = $('painel').getBoundingClientRect();
  const sobra = el.scrollHeight - el.clientHeight - el.scrollTop;
  if (sobra < 12 || !r.height) { maisEl.hidden = true; return; }
  // A dobra: tudo o que cruza esta linha fica escondido inteiro, e o aviso entra logo depois da última coisa inteira.
  // A tira do aviso ocupa os 34 px do pé. Acima dela nada aparece pela metade: a linha de texto, a figura ou o
  // cartão pequeno que cruzaria o corte sobe o corte até o próprio topo, e a conta se repete até nada mais cruzar.
  const peca = [], poe = (b, x) => { if (b.height && b.top > r.top + 4 && b.top < r.bottom) peca.push([b.top, b.bottom, x]); };
  // o que está dentro de um "Tabela" fechado não aparece, mas o navegador dá a medida dele mesmo assim: não conta
  const fechado = x => x.closest('details:not([open]) > :not(summary)');
  const inteiros = new Set(el.querySelectorAll(INTEIROS));
  for (const x of el.querySelectorAll(':scope > *, :scope > * > *, :scope > * > * > *')) if (parseFloat(getComputedStyle(x).borderTopWidth) > 0) inteiros.add(x);
  for (const x of inteiros) if (x.offsetHeight <= 112 && !fechado(x)) poe(x.getBoundingClientRect(), x);
  const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), rg = document.createRange();
  for (let n = tw.nextNode(); n; n = tw.nextNode()) { if (!n.nodeValue.trim() || fechado(n.parentElement)) continue; rg.selectNodeContents(n); for (const b of rg.getClientRects()) poe(b, n.parentElement); }
  let corte = r.bottom - 40, quem = null;
  const assentar = () => { for (let mudou = true, v = 0; mudou && v < 12; v++) { mudou = false; for (const [t, b, x] of peca) if (t < corte - .5 && b > corte + .5) { corte = t; quem = x; mudou = true; } } };
  assentar();
  // a caixa maior que mostraria só a borda de cima, sem nenhuma linha dela, vai inteira para baixo do aviso
  for (let p = quem && quem.parentElement; p && p !== el; p = p.parentElement) { const b = p.getBoundingClientRect(); if (b.top < corte && b.top > corte - 30 && b.top > r.top + 4) corte = b.top; }
  assentar();
  // um título que ficaria sozinho logo acima da tira (o nome do setor, o da seção) desce junto com as linhas dele
  for (let volta = 0; volta < 2; volta++) for (const x of el.querySelectorAll('h3, .cargo')) {
    if (x.closest(INTEIROS)) continue; const b = x.getBoundingClientRect();
    if (b.height && b.top > r.top + 4 && b.bottom <= corte + 1 && b.bottom > corte - 16) corte = b.top;
  }
  // o bloco de que só caberia o cabeçalho (título, nota e legenda), ou o gráfico cortado, vai inteiro para baixo do aviso
  for (const g of el.querySelectorAll('.grafico')) {
    const b = g.getBoundingClientRect(); if (b.top <= r.top + 4 || b.top >= corte || b.bottom <= corte) continue;
    const dado = [...g.children].find(x => !x.matches('.tit, .sub, .leg')), d = dado && dado.getBoundingClientRect();
    if (d && (dado instanceof SVGElement ? d.bottom > corte + 1 : d.top >= corte - 1)) corte = b.top;
  }
  assentar();
  const n = [...el.querySelectorAll(LINHAS)].filter(x => !x.parentElement.closest('.grafico, .item, .sess') && x.getBoundingClientRect().bottom > corte + 1).length;
  maisEl.firstChild.textContent = n ? `mais ${n} abaixo` : 'mais texto abaixo';
  maisEl.style.top = Math.floor(corte - pai.top) + 'px'; maisEl.hidden = false;
}
let maisPedido = 0;
function maisAbaixo() { if (!maisPedido) maisPedido = requestAnimationFrame(maisAbaixoJa); }
novo('span', '', '', maisEl); maisEl.title = 'Rolar a lista';
maisEl.onclick = () => { const el = listaAtiva(); el.scrollBy({top: Math.max(80, maisEl.offsetTop - el.offsetTop - 24)}); };
// A seção "Revisão do Time · PRs de colegas" é de um setor que o organograma do estúdio não tem: o servidor não a manda.
addEventListener('resize', maisAbaixo);
for (const el of [$('conteudo'), lenteEl]) { el.addEventListener('scroll', maisAbaixo, {passive: true}); new MutationObserver(maisAbaixo).observe(el, {childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open']}); }
lenteEl.addEventListener('click', ev => {
  if (ev.target.closest('[data-voltar]')) { lente.time = ''; lente.sala = ''; aplicarLente(); return; }
  if (ev.target.closest('a')) return;
  const f = ev.target.closest('[data-func]'); if (f) { focar(f.dataset.func); abrirFunc(f.dataset.func); }
});
$('abas').addEventListener('click', ev => { if (ev.target.closest('button') && (lente.time || lente.sala)) { lente.time = ''; lente.sala = ''; aplicarLente(); } });

function aplicarLente() {
  if (lente.time && !JOGOS.some(j => j.chave === lente.time)) lente.time = '';
  if (lente.sala && !SALAS[lente.sala]) lente.sala = '';
  desenharHud(); afastar.hidden = !lente.sala; irCamera(); lateral(); sujo = true;
}

// Conferir é perguntar ao Trello se o board mudou desde a última leitura; sem mudança, a leitura vale e só a hora da
// conferência anda. As abas dizem a conferência e, quando é outra, a leitura, sempre do board mais atrasado. Ele
// ganha o nome quando ficou mais de uma ronda (30 min) atrás dos outros.
const haQuanto = ts => { const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60)); return 'há ' + (m < 120 ? m + ' min' : Math.floor(m / 60) + ' h'); };
// `so`: uma hora só, a da última conferência (o rodapé da aba Jogos).
function horaDosBoards(boards, so) {
  const bs = boards.filter(b => b.sincronizado).map(b => ({chave: b.chave, lido: b.sincronizado, visto: b.conferido || b.sincronizado}));
  if (!bs.length) return 'boards ainda não lidos';
  const velho = bs.reduce((a, b) => b.visto < a.visto ? b : a), visto = haQuanto(velho.visto), lido = haQuanto(Math.min(...bs.map(b => b.lido)));
  const nome = Math.max(...bs.map(b => b.visto)) - velho.visto > 1800 ? ` (o mais atrasado: ${velho.chave})` : '';
  return visto === lido ? `boards lidos ${lido}${nome}` : `boards conferidos ${visto}${nome}` + (so ? '' : ` · lidos ${lido}`);
}

// ---------------------------------------------------------------- a aba Jogos: um estande por jogo na parede
// as linhas do painel de um jogo, uma a uma: a aba Jogos mostra todas, e os quadros ao lado do prédio, as que cabem
function linhasDoJogo(j) {
  const pr = j.progresso || {}, prod = funcDe[j.produtor], conta = contar([j.perguntas, 'pergunta', 'perguntas'], [j.para_ver, 'entrega para ver', 'entregas para ver']);
  const caras = ids => (ids || []).map(id => funcDe[id]).filter(Boolean).map(f => `<span class="cara">${rostoHtml(f)}${esc(f.nome)}</span>`).join(''), agora = caras(j.trabalhando);
  const trilha = Array.from({length: j.estagios || 0}, (_, i) => `<i class="${i + 1 < j.estagio_n ? 'feito' : i + 1 === j.estagio_n ? 'atual' : ''}">${i + 1}</i>`).join('');
  const espera = (j.espera || []).slice(0, (j.espera || []).length > 3 ? 2 : 3);
  return {
    luz: `<div class="luz" aria-hidden="true"><img ${capaDe(j)} alt=""></div>`,      // a própria capa, desfocada, atrás do quadro
    poster: `<div class="quadro-poster"><img ${capaGrande(j)} alt=""></div>`,
    plaqueta: `<div class="plaqueta"><b>${esc(j.nome)}</b><small>${esc(j.chave)}</small><em class="vivo${(j.trabalhando || []).some(id => funcDe[id]) || (j.testes || []).length ? '' : ' parado'}">${contaDoJogo(j)}</em></div>`,
    estagio: `<div class="lin"><span>Estágio</span><div><b>${esc(j.estagio || '?')}${j.estagio_n ? ` · ${j.estagio_n} de ${j.estagios}` : ''}</b><div class="trilha-e">${trilha}</div></div></div>`,
    marco: `<div class="lin marco"><span>Marco</span><b>${esc(j.marco || 'a definir')}</b></div>`,
    progresso: `<div class="lin progresso" title="Progresso: os cards na main, divididos pelos cards do marco"><span>Progresso</span><div><div class="vida"><i style="width:${pr.pct || 0}%"></i></div>` +
      (pr.total ? `<b>${pr.pct}%</b> · ${pr.feitos} de ${pr.total} card${pr.total === 1 ? '' : 's'} na main` : `<span class="nada">${j.sincronizado ? 'sem card no marco · 0 de 0 cards' : 'board ainda não lido'}</span>`) + `</div></div>`,
    producao: `<div class="lin"><span>${esc(prod && /^Produtora?\b/.test(prod.cargo || '') ? prod.cargo.split(/\s/)[0] : 'Produção')}</span><div class="time-j">${prod ? `<span class="cara">${rostoHtml(prod)}${esc(prod.nome)}</span>` : '<span class="nada">sem produtor</span>'}</div></div>`,
    equipe: agora ? `<div class="lin"><span>Agora</span><div class="time-j">${agora}</div></div>` : '',      // quem trabalha no jogo neste momento; sem ninguém, a linha sai
    testes: (j.testes || []).length ? `<div class="lin"><span>Testes</span><div class="time-j">${j.testes.map(testeHtml).join('')}</div></div>` : '',
    nota: j.marco_nota ? `<div class="lin"><span>Nota</span><div class="nota">${esc(j.marco_nota)}</div></div>` : '',
    recado: `<div class="recado${conta ? ' tem' : ''}"><div class="cab">Para você: ${conta || 'nada agora'}</div>` +
      (espera.length ? `<ul>${espera.map(x => `<li>${esc(semSigla(x.titulo, x.card) || x.card)}</li>`).join('')}${j.espera.length > espera.length ? `<li>mais ${j.espera.length - espera.length}</li>` : ''}</ul>` : '') + `</div>`,
  };
}
// Uma contagem só diz o que existe: "1 pergunta · 2 entregas para ver", e a parte que é zero sai.
const contar = (...partes) => partes.filter(([n]) => n).map(([n, um, varios]) => `${n} ${n === 1 ? um : varios}`).join(' · ');
// Sem jogo nenhum, a aba e o quadro ao lado do prédio dizem como criar o primeiro. O guia de instalação repete este texto.
const SEM_JOGO = 'Nenhum jogo ainda', COMO_CRIAR = '<p>Para criar o primeiro, escreva um bloco <code>[[jogo]]</code> em <code>estudio/estudio.toml</code>:</p>' +
  '<pre>[[jogo]]\nchave = "ABC"\nnome = "Nome do jogo"\nestagio = "Conceito"\nmarco = "O primeiro marco"\ncor = "#5ad1c8"</pre>' +
  '<p>Só a chave e o nome são obrigatórios. Quem lidera o jogo vai em <code>produtor</code>, com o id da pessoa em <code>estudio/organograma.toml</code>. Os cards vêm do board do Trello, num bloco <code>[[board]]</code> do mesmo arquivo.</p>' +
  '<p>A capa é opcional: sem ela, o painel desenha uma com a cor e a chave.</p>';
// Quantos estandes por fila: até três, uma fila só, enquanto cada um tem a largura mínima; de quatro em diante, os que cabem
// inteiros, em filas do mesmo tamanho.
function estandesPorFila(n, largura) {
  const cabem = Math.max(1, Math.floor((largura - 8) / ((n <= 3 ? 280 : 470) + 8)));
  return n <= cabem ? n : Math.ceil(n / Math.ceil(n / cabem));
}
// A capa cresce em passos inteiros enquanto a fila cabe na parede: 2x na tela comum, até 4x na larga, e até 6x com um jogo
// só, que fica deitado, com o painel ao lado. O painel do estande pede PAINEL_ALTO px embaixo da capa.
const PAINEL_ALTO = 490;
function ampliarCapa(n, larg, alto) {
  if (n === 1) { for (let k = 6; k > 4; k--) if (180 * k + 704 <= larg && 144 * k + 100 <= alto) return k; return 4; }
  for (const k of [4, 3]) if (n * (180 * k + 24) + 8 <= larg && 144 * k + 16 + PAINEL_ALTO <= alto) return k;
  return 2;
}
let paredeHtml = '';
function desenharParede() {
  const lw = parede.clientWidth, n = JOGOS.length, porFila = lw > 0 ? estandesPorFila(n, lw) : n, filas = n > porFila, k = ampliarCapa(n, lw, parede.clientHeight);
  const html = '<div class="muro"><div class="estandes">' + (n ? '' : `<section class="estande sem-jogo"><div class="plaqueta"><b>${SEM_JOGO}</b></div><div class="painel-jogo">${COMO_CRIAR}</div></section>`) + JOGOS.map(j => {
    const l = linhasDoJogo(j);
    return `<div class="estande" role="group" tabindex="0" data-foco="estande:${esc(j.chave)}" aria-label="${esc(j.nome)}" style="--t:${corDoJogo(j.chave)}">${l.luz}${l.poster}${l.plaqueta}<div class="painel-jogo">` + l.recado + l.estagio + l.marco + l.progresso + l.producao + l.equipe + l.testes + l.nota + `</div></div>`;
  }).join('') + `</div><div class="rodape">${n ? esc(horaDosBoards(JOGOS, true)) : ''}</div></div>`;
  if (html !== paredeHtml) {      // o estande com o foco do teclado o recebe de volta
    const foco = parede.contains(document.activeElement) && document.activeElement.dataset.foco;
    paredeHtml = parede.innerHTML = html;
    if (foco) [...parede.querySelectorAll('[data-foco]')].find(e => e.dataset.foco === foco)?.focus({preventScroll: true});
  }
  parede.style.setProperty('--fila', porFila); parede.style.setProperty('--k', k);
  for (const [classe, vale] of Object.entries({estreita: lw < 1450 && n > 0, apertada: lw < 1208 && n > 1 || filas, 'em-filas': filas, 'so-um': n === 1 && lw >= 1450, ampla: n > 1 && k > 2, vazia: !n})) parede.classList.toggle(classe, lw > 0 && vale);
}

// ---------------------------------------------------------------- os quadros ao lado do prédio, no palco largo
// Os quadros vão na mesma parede de tijolos, metade de cada lado, da altura da barra dos times ao pé do prédio: os jogos e o
// "Para você", que junta quem está parado à espera dele e as perguntas abertas dos boards. Tudo vem do mesmo estado das
// abas; clicar num jogo abre a aba Jogos, e numa pergunta, a pergunta inteira. O que não cabe sai inteiro, nunca cortado.
function quadroDoJogo(j) {
  const l = linhasDoJogo(j), so = JOGOS.length === 1, frases = String(j.marco_nota || '').split(/(?<=[.!?])\s+/).filter(Boolean);
  const nota = frases.length ? `<div class="lin nota-lado"><span>Nota</span><div class="nota">${frases.map(f => `<span class="opcional">${esc(f)} </span>`).join('')}<span class="mais-n" hidden>Mais na aba Jogos.</span></div></div>` : '';
  return `<section class="quadro-lado" data-jogo="${esc(j.chave)}" style="--t:${corDoJogo(j.chave)}" title="Abrir a aba Jogos">${l.luz}<div class="cabeca" role="button" tabindex="0" data-foco="jogo:${esc(j.chave)}" aria-label="Abrir a aba Jogos: ${esc(j.nome)}">${l.poster}${l.plaqueta}</div>` +
    `<div class="painel-jogo">${l.estagio}${l.marco}${l.progresso}${l.producao}${so ? l.equipe + l.testes : ''}${nota}</div></section>`;
}
const quadroSemJogo = () => `<section class="quadro-lado sem-jogo"><div class="plaqueta"><b>${SEM_JOGO}</b></div><div class="painel-jogo">${COMO_CRIAR}</div></section>`;
// Dois quadros por coluna, no mínimo; mais, enquanto cada um tem QUADRO_MIN px de altura. O "Para você" tem sempre a vaga dele, e
// os jogos que não couberem ficam num botão no pé dele.
const QUADRO_MIN = 290, VAO_QUADRO = 24;
function repartirQuadros(n, alto) {
  const vagas = 2 * Math.max(2, Math.floor((alto + VAO_QUADRO) / (QUADRO_MIN + VAO_QUADRO))) - 1, mostra = Math.min(n, vagas);
  return {mostra, porColuna: Math.ceil((Math.max(1, mostra) + 1) / 2)};
}
function quadroParaVoce() {
  const parados = E.funcionarios.filter(f => f.estado === 'aguardando').sort((a, b) => (a.desde || 0) - (b.desde || 0));
  const ps = (E.perguntas || []).filter(p => !p.respondida_em), ver = JOGOS.reduce((a, j) => a + (j.para_ver || 0), 0);
  const conta = contar([parados.length, 'pessoa parada', 'pessoas paradas'], [ps.length, 'pergunta', 'perguntas'], [ver, 'entrega para ver', 'entregas para ver']);
  const abre = (chave, nome, html) => `<span role="button" tabindex="0" data-foco="${esc(chave)}" aria-label="${esc(nome)}">${html}</span>`;
  const itens = parados.map(f => `<li class="opcional parado" data-quem="${esc(f.id)}">${abre('quem:' + f.id, `Abrir a ficha de ${f.nome}, que aguarda você${f.pergunta ? ': ' + f.pergunta : ''}`, `<b>${esc(f.nome)}</b>${f.card ? ` <em>${esc(f.card)}</em>` : ''} aguarda você${f.pergunta ? ': ' + esc(f.pergunta) : ''}`)}</li>`)
    .concat(ps.map(p => { const t = semSigla(p.titulo, p.card); return `<li class="opcional" data-card="${esc(p.card)}">${abre('card:' + p.card, `Abrir a pergunta ${p.card}: ${t}`, `<em>${esc(p.card)}</em> ${esc(t)}`)}</li>`; }));
  return `<section class="quadro-lado voce"><div class="plaqueta"><b>Para você</b>${conta ? `<small>${conta}</small>` : ''}</div>` +
    `<div class="painel-jogo">${itens.length ? `<ul>${itens.join('')}</ul><button type="button" class="mais-q" data-foco="mais-q" hidden></button>` : `<span class="nada">${ver ? 'Nenhuma pergunta espera você agora.' : 'Nada espera você agora.'}</span>`}</div></section>`;
}
let ladosHtml = '', altoDosLados = 0;
function porLados(margem, topo, alto) {
  const cabe = margem != null; altoDosLados = alto;
  lados.forEach((el, i) => { el.hidden = !cabe; if (cabe) Object.assign(el.style, {[i ? 'right' : 'left']: margem + 'px', top: topo + 'px', width: LADO + 'px', height: alto + 'px'}); });
  if (cabe) desenharLados(true);
}
function desenharLados(forcar) {
  if (lados[0].hidden || cena.hidden || !E) return;
  const {mostra, porColuna: meio} = repartirQuadros(JOGOS.length, altoDosLados), fora = JOGOS.length - mostra;
  const qs = [...(JOGOS.length ? JOGOS.slice(0, mostra).map(quadroDoJogo) : [quadroSemJogo()]), quadroParaVoce()], h = qs.join('') + fora;
  if (h === ladosHtml && !forcar) return;
  ladosHtml = h; lados[0].innerHTML = qs.slice(0, meio).join(''); lados[1].innerHTML = qs.slice(meio).join('') +
    (fora ? `<button type="button" class="mais-j" data-foco="mais-j">mais ${fora} ${fora === 1 ? 'jogo' : 'jogos'} na aba Jogos</button>` : '');
  for (const el of lados) { el.classList.toggle('um', meio === 1); el.classList.toggle('cheio', meio > 2); }
  for (const p of cena.querySelectorAll('.quadro-lado .painel-jogo')) {
    const ops = [...p.querySelectorAll('.opcional')], mais = p.querySelector('.mais-q'), maisN = p.querySelector('.mais-n');
    const passa = () => p.scrollHeight > p.clientHeight; let fora = 0;
    while (passa() && ops.length) { ops.pop().remove(); fora++; if (mais) { mais.hidden = false; mais.textContent = `mais ${fora} na aba Perguntas`; } if (maisN) maisN.hidden = false; }
    if (passa()) p.querySelector('.nota-lado')?.remove();      // nem o "Mais na aba Jogos" coube: a linha sai inteira, nunca pela metade
  }
}
for (const el of lados) el.addEventListener('click', ev => {
  const c = ev.target.closest('[data-card]'), quem = ev.target.closest('[data-quem]');
  if (c) return abrirPerguntas(c.dataset.card);
  if (quem) { focar(quem.dataset.quem); return abrirFunc(quem.dataset.quem); }
  if (ev.target.closest('.mais-q')) return abrirPerguntas();
  if (ev.target.closest('[data-jogo], .mais-j')) { tela = 'jogos'; porTela(); }
});
function porTela() {
  for (const b of telas.querySelectorAll('button')) b.classList.toggle('ativa', b.dataset.tela === tela);
  cena.hidden = tela !== 'estudio'; parede.hidden = tela !== 'jogos'; mural.hidden = tela !== 'perguntas'; folhaGer.hidden = tela !== 'gerente'; hud.hidden = tela !== 'estudio' || !JOGOS.length;
  document.documentElement.dataset.tela = tela;
  if (tela !== 'perguntas') midiaTocando(mural)?.pause();
  if (tela === 'jogos') { if (E) desenharParede(); } else if (tela === 'perguntas') { if (E) desenharPerguntas(true); } else if (tela === 'gerente') abrirFolha(); else { medir(); irCamera(true); }
}
telas.addEventListener('click', ev => { const b = ev.target.closest('button'); if (!b || b.dataset.tela === tela) return; tela = b.dataset.tela; porTela(); });
// As setas para os lados vão de uma faixa à outra e de um estande ao outro, e o foco traz à vista o que está fora dela
for (const [raiz, item] of [[hud, '.time-card, .time-mais'], [parede, '.estande[tabindex]']]) raiz.addEventListener('keydown', ev => {
  const passo = {ArrowRight: 1, ArrowLeft: -1}[ev.key], itens = [...raiz.querySelectorAll(item)].filter(e => !e.hidden), i = itens.indexOf(ev.target);
  if (!passo || i < 0 || ev.altKey || ev.ctrlKey || ev.metaKey || !itens[i + passo]) return;
  ev.preventDefault(); itens[i + passo].focus();
});
for (const raiz of [hud, parede, ...lados]) raiz.addEventListener('error', ev => { if (ev.target.dataset?.capa) semCapa(ev.target); }, true);      // o aviso de imagem não sobe na página: escuta-se na descida

// ---------------------------------------------------------------- a aba Perguntas: cada card de "Perguntas para você"
// inteiro (o que está na descrição do card), o que a resposta destrava e a caixa de resposta, que vai para a fila do
// Gerente. A lista sai da última leitura dos boards e do que se anotou depois dela: um card respondido sai dela
// quando sai da lista no Trello e alguém o anota, ou na leitura seguinte.
const ROT_BLOCO = {sobre: 'Sobre', recomendacao: 'Recomendação', enquanto: 'Enquanto isso', depois: 'Depois da resposta'};
// um caminho de pasta escrito na descrição vale pelo nome do fim, e a frase começa com maiúscula
const textoP = t => esc(String(t || '').replace(/^[a-zà-ú](?=[a-zà-ú]*[ ,:])/, c => c.toUpperCase()).replace(/(^|[\s("'])\/(?:[\w.-]+\/)+([\w.-]+)/g, '$1$2')).replace(/`([^`\n]+)`/g, '<code>$1</code>');
// O cartão em duas metades: a decisão (as opções, a recomendada marcada, a recomendação e a resposta) e o contexto.
// Um card com duas perguntas ("PARTE 1", "PARTE 2", ou a letra A que volta) vira uma parte para cada, com os botões dela.
function partesDaPergunta(blocos) {
  const partes = [], contexto = []; let atual = null;
  const nova = () => partes.push(atual = {titulo: '', opcoes: [], recomendacao: null});
  for (const b of blocos || []) {
    const m = b.tipo === 'texto' && /^parte\s+(\d+)\s*[·:.–—-]*\s*((?:[^.?!\n]|[.?!](?=\S))*[.?!]?)\s*([\s\S]*)$/i.exec(b.texto || '');
    if (m) { nova(); atual.titulo = m[2].trim().replace(/^./, c => c.toUpperCase()); if (m[3].trim()) contexto.push({tipo: 'texto', rotulo: 'Parte ' + m[1], texto: m[3].trim()}); }
    else if (b.tipo === 'onde') continue;      // vai no alto da decisão, pela `ondeVer` da página
    else if (b.tipo === 'opcao') { if (!atual || atual.opcoes.some(o => o.letra === b.letra) || (atual.recomendacao && atual.opcoes.length)) nova(); atual.opcoes.push(b); }
    else if (b.tipo === 'recomendacao' && !atual?.recomendacao) { if (!atual) nova(); atual.recomendacao = b; atual.escolha = (/^\s*(?:op[çc][ãa]o\s+)?([A-Z])\b(?!\s*[a-zà-ú]+\s*:)/.exec(b.texto || '') || /^\s*(?:op[çc][ãa]o\s+)?([A-Z])\b/.exec(b.texto || '') || [])[1] || ''; }
    else contexto.push(b);
  }
  return {partes, contexto};
}
let muralHtml = '', muralCab = '', muralPendente = false;
const enviandoP = new Set();
function cartaoPergunta(p, g) {
  const {partes, contexto} = partesDaPergunta(p.blocos), varias = partes.length > 1;
  const decide = partes.map((q, i) => (varias ? `<h5><span>Parte ${i + 1}</span> ${textoP(q.titulo)}</h5>` : '') +
    q.opcoes.map(o => `<div class="opc${o.letra && o.letra === q.escolha ? ' boa' : ''}"><span class="letra">${esc(o.letra)}</span><div><b>${esc(o.rotulo)}${o.letra && o.letra === q.escolha ? ' <em>recomendada</em>' : ''}</b><p>${textoP(o.texto)}</p></div></div>`).join('') +
    (q.recomendacao ? `<div class="bl recomendacao"><b>${esc(q.recomendacao.rotulo || ROT_BLOCO.recomendacao)}</b><p>${textoP(q.recomendacao.texto)}</p></div>` : '')).join('');
  const lado = contexto.map(b => b.tipo === 'texto' && !b.rotulo ? `<p class="txt">${textoP(b.texto)}</p>`
    : `<div class="bl ${b.tipo}"><b>${esc(b.rotulo || ROT_BLOCO[b.tipo] || '')}</b><p>${textoP(b.texto)}</p></div>`).join('');
  const rapidas = partes.map((q, i) => { const letras = [...new Set(q.opcoes.map(o => o.letra).filter(Boolean))];
    return letras.length ? `<div class="rapidas">${varias ? `<span>Parte ${i + 1}</span>` : ''}${letras.map(l => `<button type="button" data-opcao="${esc(l)}"${varias ? ` data-parte="${i + 1}"` : ''}>Opção ${esc(l)}</button>`).join('')}</div>` : ''; }).join('');
  // o que a resposta destrava só aparece quando há o que destravar
  const dest = (p.destrava || []).map(d => `<li>${d.url ? `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.card)}</a>` : `<b>${esc(d.card)}</b>`}${d.titulo ? ' · ' + esc(d.titulo) : ''}${d.lista ? ` <em>(${esc(d.lista)})</em>` : ''}<small>${d.por === 'depende' ? 'depende desta resposta' : 'citado no "Sobre"'}</small></li>`).join('');
  const k = 'p:' + p.card, ocupado = enviandoP.has(p.card);
  // Sem quem leve a resposta ao Gerente, a caixa guarda em vez de enviar e diz onde responder.
  const surdo = g && !g.escuta;
  const caixa = !g ? '<div class="sem-g">Nenhum Gerente aberto para receber a resposta: abra a operação (/estudio operar) ou responda no card do Trello.</div>'
    : `<div class="resp-p">${rapidas}` +
      `<textarea data-resp-p="${esc(p.card)}" aria-label="Sua resposta à ${esc(p.card)}" placeholder="${surdo ? 'Sua resposta (fica guardada no painel)' : `Sua resposta (chega ao Gerente, ${esc(g.nome)}, como recado)`}">${esc(rascunhos[k] || '')}</textarea>` +
      `<div class="acoes-p"><span>Enter ${surdo ? 'guarda' : 'envia'} · Shift+Enter quebra a linha</span>${p.guardada_em ? `<button type="button" data-copiar-p="${esc(p.card)}">Copiar</button><button type="button" data-apagar-p="${esc(p.card)}">Apagar</button>` : ''}<button type="button" class="enviar" data-enviar-p="${esc(p.card)}"${ocupado ? ' disabled' : ''}>${ocupado ? (surdo ? 'Guardando…' : 'Enviando…') : (surdo ? 'Guardar' : 'Enviar')}</button></div></div>`;
  return `<article class="perg-c${p.respondida_em ? ' respondida' : ''}" data-card="${esc(p.card)}">` +
    `<header><span class="chave">${p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.card)}</a>` : esc(p.card)}</span><span class="jogo">${esc(p.jogo)}</span>` +
    (p.url ? `<a class="trello" href="${esc(p.url)}" target="_blank" rel="noopener">abrir o card</a>` : '') + `</header>` +
    `<h4>${esc(semSigla(p.titulo, p.card))}</h4><div class="cols"><div class="col">` +
    ondeVer(p) + (p.tem_descricao ? decide || (lado || (p.blocos || []).length ? '' : '<p class="nada">o card não tem descrição</p>') : '<p class="nada">A última leitura do board não trouxe a descrição deste card: a pergunta inteira está no card do Trello.</p>') +
    (p.respondida_em ? `<div class="ja">Respondida no painel às ${hora(p.respondida_em)}: ${p.a_caminho ? 'o Gerente está ocupado e recebe o recado ao terminar o turno' : 'o recado está com o Gerente. Falta você confirmar no chat dele; o card sai daqui quando sair de "Perguntas para você"'}.</div>` : '') +
    (p.guardada_em ? `<div class="ninguem">${surdo && g.primeiro_turno ? `<b>Sua resposta das ${hora(p.guardada_em)} está guardada aqui embaixo.</b> ${NO_PRIMEIRO_TURNO}` : `<b>Ninguém recebeu sua resposta das ${hora(p.guardada_em)}.</b> Ela está guardada aqui embaixo: responda no chat do Gerente ou no card do Trello.`}</div>` : '') +
    caixa + `</div>` + (p.tem_descricao && lado || dest ? `<div class="col ctx">${p.tem_descricao ? lado : ''}${dest ? `<div class="destrava"><b>A resposta destrava</b><ul>${dest}</ul></div>` : ''}</div>` : '') + `</div></article>`;
}
function desenharPerguntas(forcar) {
  const ps = E.perguntas || [], g = E.gerente;
  const resp = ps.filter(p => p.respondida_em), guard = ps.filter(p => p.guardada_em);
  const abertas = ps.length - resp.length;      // a respondida fica na lista, marcada, mas não espera mais por ele
  const cab = `<div class="mural-cab"><b>${abertas} ${abertas === 1 ? 'pergunta espera' : 'perguntas esperam'} você</b>` +
    (resp.length ? `<em>${resp.map(p => esc(p.card)).join(', ')} ${resp.length === 1 ? 'respondida no painel: o recado está' : 'respondidas no painel: os recados estão'} com o Gerente, falta você confirmar no chat dele</em>` : '') +
    (g && !g.escuta && ps.length ? `<strong>${g.primeiro_turno ? NO_PRIMEIRO_TURNO : 'Nada leva respostas do painel ao Gerente agora: responda no chat dele ou no card do Trello. O que você escrever aqui fica guardado.'}</strong>` : '') +
    (guard.length ? `<strong>${respostasGuardadas(guard)}</strong>` : '') +
    `<span>${g && !g.escuta ? '' : `a resposta chega ao Gerente${g ? ` (${esc(g.nome)})` : ''} como recado: o que depende da sua palavra, ele confirma no chat · `}${esc(horaDosBoards(ps.map(p => ({...p, chave: p.board}))))}</span></div>`;
  const h = cab + (ps.length ? `<div class="perg-lista" style="--n:${ps.length}">${ps.map(p => cartaoPergunta(p, g)).join('')}</div><div class="mural-mais" hidden><span></span></div>` : '<div class="mural-vazio">Nenhuma pergunta espera você nos boards.</div>');
  if (h === muralHtml && !forcar) return;
  if (!forcar && (midiaTocando(mural) || mural.contains(document.activeElement) && document.activeElement.tagName === 'TEXTAREA')) {
    muralPendente = true;      // a caixa em que ele escreve não se refaz, mas o topo da aba avisa na hora
    if (cab !== muralCab) { muralCab = cab; mural.querySelector('.mural-cab').outerHTML = cab; muralMais(); }
    return; }
  muralCab = cab;
  const rolagem = mural.scrollTop; muralHtml = h; comMidia(mural, () => { mural.innerHTML = h; }); muralPendente = false;
  roCartoes.disconnect(); for (const c of mural.querySelectorAll('.perg-c')) roCartoes.observe(c);
  arrumarMural(); mural.scrollTop = rolagem; muralMais();      // a grade antes da rolagem: sem ela o mural é curto e a posição se perde
}
// Como na lateral: quando há cartão abaixo da dobra, uma tira no pé diz quantos faltam, em vez de o último só ficar
// cortado. Clicar nela rola até o primeiro que não se vê inteiro.
// A dobra é de cada cartão, não uma linha só para o mural: as colunas têm linhas em alturas diferentes, e um corte
// único que não partisse nenhuma subia até o cabeçalho (medido no r4 do EST-nn em 3440x1440). Em cada cartão cortado,
// um véu da cor do cartão cobre do topo da primeira linha, botão ou letra que cruzaria a tira até o pé; a caixa que
// mostraria só a borda de cima entra inteira no véu, e o cartão que mostraria só o cabeçalho sai da vista inteiro.
// As colunas não deixam vão sob o cartão curto (crítico r4): a grade tem linhas de 2 px, cada cartão ocupa as que a
// altura dele pede (mais os 16 px do vão), e a grade põe o seguinte no primeiro lugar livre, na ordem dos boards.
// Um cartão que muda de altura (a fonte que chega, a largura da coluna) refaz a grade e as dobras no quadro seguinte.
// Arrumar nunca desfaz a grade nem volta a observar um cartão ("a tela fica tremendo"): sem as linhas o mural
// encolhe e o navegador puxa a rolagem para cima, e um cartão recém-observado avisa sempre uma vez, o que arrumava de
// novo a cada quadro, sem fim. A altura do cartão não depende das linhas dele (align-items: start): mede-se no lugar.
let muralQuadro = 0;
const roCartoes = new ResizeObserver(() => { if (!muralQuadro) muralQuadro = requestAnimationFrame(() => { muralQuadro = 0; arrumarMural(); muralMais(); }); });
function arrumarMural() {
  const l = mural.querySelector('.perg-lista'); if (!l || mural.hidden) return;
  const cs = [...l.querySelectorAll('.perg-c')], alt = cs.map(c => c.getBoundingClientRect().height);
  cs.forEach((c, i) => { const linhas = 'span ' + Math.ceil((alt[i] + 16) / 2); if (c.style.gridRowEnd !== linhas) c.style.gridRowEnd = linhas; });
}
// O que está sob a faixa de cima ou sob a tira do pé não está à vista: a rolagem até uma pergunta, pelo clique
// ou pelo Tab, para a 16 px de cada uma. A faixa quebra em mais linhas quando o texto dela cresce, por isso se mede.
const PE_DO_MURAL = 34;
function margensDoMural() {
  const cab = mural.querySelector('.mural-cab');
  mural.style.scrollPaddingTop = (cab ? cab.offsetHeight : 0) + 16 + 'px'; mural.style.scrollPaddingBottom = PE_DO_MURAL + 16 + 'px';
}
function muralMais() {
  const m = mural.querySelector('.mural-mais'); if (!m || mural.hidden) return;
  margensDoMural();
  for (const v of mural.querySelectorAll('.perg-c .veu')) v.remove();
  for (const c of mural.querySelectorAll('.perg-c.sob-dobra')) c.classList.remove('sob-dobra');
  const r = mural.getBoundingClientRect(), fundo = r.bottom - PE_DO_MURAL, cs = [...mural.querySelectorAll('.perg-c')];
  // com as duas metades lado a lado, a dobra é de cada metade: as linhas de uma não batem com as da outra
  const metades = c => { const [a, b] = c.querySelectorAll('.col'); return a && b && a.getBoundingClientRect().right <= b.getBoundingClientRect().left && a.getBoundingClientRect().top < fundo - 30 ? [a, b] : [c]; };
  const cortadas = cs.filter(c => c.getBoundingClientRect().bottom > fundo + 1).flatMap(metades);
  if (!cortadas.length) { m.hidden = true; return; }
  const rg = document.createRange();
  for (const c of cortadas) {
    const cr = c.getBoundingClientRect(); if (cr.top >= fundo) continue;
    const pecas = [], poe = (t, b) => { if (b > t && b > cr.top && t < fundo + 40) pecas.push([t, b]); };
    for (const x of c.querySelectorAll('header, h4, .letra, button, textarea, li')) if (x.offsetHeight <= 112) { const b = x.getBoundingClientRect(); poe(b.top, b.bottom); }
    // Cada linha de texto vale pela caixa da linha (o line-height em volta do meio dela), não pela caixa das letras: as
    // de duas linhas vizinhas se sobrepõem uns pixels, e o corte no topo de uma levava a perna do "p" da de cima.
    const tw = document.createTreeWalker(c, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n; n = tw.nextNode()) {
      if (!n.nodeValue.trim()) continue; rg.selectNodeContents(n);
      const lh = parseFloat(getComputedStyle(n.parentElement).lineHeight);
      for (const b of rg.getClientRects()) { const meio = (b.top + b.bottom) / 2, a = (lh > 0 ? lh : b.height) / 2; poe(meio - a, meio + a); }
    }
    let corte = fundo;
    const assentar = () => { for (let mudou = true, v = 0; mudou && v < 50; v++) { mudou = false; for (const [t, b] of pecas) if (t < corte - .5 && b > corte + .5) { corte = t; mudou = true; } } };
    assentar();
    // a caixa da resposta (botões, campo e envio) é um bloco só: nunca os botões sem o campo
    for (const x of c.querySelectorAll('.resp-p, .sem-g')) { const b = x.getBoundingClientRect(); if (b.top < corte && b.bottom > corte + .5) corte = b.top; }
    for (const x of c.querySelectorAll('.opc, .bl, .destrava, .resp-p, .sem-g, .ja, .ninguem')) { const b = x.getBoundingClientRect(); if (b.top < corte && b.top > corte - 30) corte = b.top; }
    assentar();
    const cartao = c.closest('.perg-c'), cab = cartao.querySelector('h4') || cartao.querySelector('header');
    if (!cab || c === cartao && corte < cab.getBoundingClientRect().bottom + 4) { c.classList.add('sob-dobra'); continue; }      // só o cabeçalho: sai inteiro
    const veu = document.createElement('div'); veu.className = 'veu';
    veu.style.top = Math.max(0, Math.floor(corte - cr.top - (c === cartao ? c.clientTop : 0))) + 'px';      // o véu conta de dentro da borda do cartão
    c.appendChild(veu);
  }
  // A conta da tira fecha com a do cabeçalho: as que esperam por ele e, à parte, as que ele já respondeu. Conta o
  // cartão que não aparece: o que começa abaixo da tira e o que mostraria só o cabeçalho.
  const abaixo = cs.filter(c => c.classList.contains('sob-dobra') || c.getBoundingClientRect().top >= fundo), resp = abaixo.filter(c => c.classList.contains('respondida')).length, abertas = abaixo.length - resp;
  const partes = [];
  if (abertas) partes.push(abertas === 1 ? 'mais 1 pergunta abaixo' : `mais ${abertas} perguntas abaixo`);
  if (resp) partes.push(resp === 1 ? '1 já respondida' : `${resp} já respondidas`);
  m.firstChild.textContent = partes.length ? partes.join(' · ') : 'continua abaixo';
  m.hidden = false;
}
mural.addEventListener('scroll', muralMais, {passive: true});
// Com o Tab, o que recebe o foco aparece. O véu cobre o que o navegador julga à vista, e o cartão que saiu da
// dobra não recebe foco: ele volta antes de o foco andar, e no quadro seguinte o bloco focado sobe inteiro para a área à
// vista (na chave e no "abrir o card", o cartão). Só no Tab: num clique, a página não pode andar sob o ponteiro.
document.addEventListener('keydown', ev => {
  if (ev.key !== 'Tab' || tela !== 'perguntas') return;
  for (const c of mural.querySelectorAll('.perg-c.sob-dobra')) c.classList.remove('sob-dobra');
  requestAnimationFrame(() => {
    const a = document.activeElement, bloco = mural.contains(a) && (a.closest('.resp-p, .destrava') || a.closest('.perg-c'));
    if (bloco) bloco.scrollIntoView({block: 'nearest'});
    muralMais();
  });
});
// A aba muda de largura com o número; em 1920x1080 a barra dos times começa logo depois dela e é medida de novo.
function contarPerguntas() { const n = (E && E.perguntas || []).filter(p => !p.respondida_em).length, el = $('n-perguntas'); if (!el) return;
  const mudou = el.textContent !== String(n); el.textContent = n; el.classList.toggle('alerta', n > 0); if (mudou && tela === 'estudio') { medir(); irCamera(true); } }
// o botão escreve a escolha na resposta, sem apagar o que ele digitou; num card de duas partes, diz de qual parte é
function comAOpcao(texto, letra, parte) {
  if (!parte) { const resto = texto.replace(/^Opção [A-Z]\.\s*/, ''); return `Opção ${letra}.` + (resto ? ' ' + resto : ''); }
  const escolhas = {}, resto = texto.replace(/Parte (\d+): opção ([A-Z])\.\s*/g, (_, n, l) => { escolhas[n] = l; return ''; }).trim();
  escolhas[parte] = letra;
  return Object.keys(escolhas).sort((a, b) => a - b).map(n => `Parte ${n}: opção ${escolhas[n]}.`).join(' ') + (resto ? ' ' + resto : '');
}
async function enviarPergunta(card) {
  const texto = (rascunhos['p:' + card] || '').trim();
  if (!texto || enviandoP.has(card)) return;
  enviandoP.add(card); desenharPerguntas(true);
  try {
    const r = await postar('/api/responder', {card, texto, pergunta: true});
    const d = await r.json().catch(() => ({}));
    if (r.ok && d.recebe === false) toast(estado.gerente?.primeiro_turno ? {tipo: 'fim', texto: NO_PRIMEIRO_TURNO} : {tipo: 'erro', texto: `Ninguém recebeu: sua resposta à ${card} está guardada no painel. Responda no chat do Gerente ou no card do Trello.`});
    else if (r.ok) delete rascunhos['p:' + card];         // o aviso de que o Gerente recebe vem do próprio evento, pelo feed
    else toast({tipo: 'erro', texto: d.erro || `Não enviou (HTTP ${r.status}).`});
  } catch (err) { toast({tipo: 'erro', texto: 'Sem conexão com o servidor do estúdio.'}); }
  enviandoP.delete(card); desenharPerguntas(true);
}
mural.addEventListener('input', ev => { const t = ev.target.closest('[data-resp-p]'); if (t) rascunhos['p:' + t.dataset.respP] = t.value; });
mural.addEventListener('keydown', ev => { const t = ev.target.closest('[data-resp-p]'); if (t && ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); enviarPergunta(t.dataset.respP); } });
for (const ev of ['focusout', 'pause', 'ended']) mural.addEventListener(ev, () => { if (muralPendente) setTimeout(() => { const a = document.activeElement; if (muralPendente && !midiaTocando(mural) && (!mural.contains(a) || a.dataset.midia)) desenharPerguntas(true); }, 0); }, true);      // o som não sobe na página: escuta-se na descida
mural.addEventListener('click', ev => {
  const env = ev.target.closest('[data-enviar-p]'); if (env) return enviarPergunta(env.dataset.enviarP);
  const cp = ev.target.closest('[data-copiar-p]');
  if (cp) { const c = cp.dataset.copiarP, p = (E.perguntas || []).find(x => x.card === c); return copiarGuardada('p:' + c, `Resposta à ${c}${p ? ' · ' + p.titulo : ''}:\n`); }
  const ap = ev.target.closest('[data-apagar-p]'); if (ap) return apagarGuardada('p:' + ap.dataset.apagarP, {card: ap.dataset.apagarP, pergunta: true});
  const tira = ev.target.closest('.mural-mais');
  if (tira) { const fundo = tira.getBoundingClientRect().top, cab = (mural.querySelector('.mural-cab') || mural).getBoundingClientRect().bottom;
    const c = [...mural.querySelectorAll('.perg-c')].find(x => x.getBoundingClientRect().bottom > fundo + 1);
    if (c) mural.scrollBy({top: Math.max(80, c.getBoundingClientRect().top - cab - 16)}); return; }
  const op = ev.target.closest('[data-opcao]'); if (!op) return;
  const art = op.closest('[data-card]'), t = art && art.querySelector('textarea'); if (!t) return;
  t.value = comAOpcao(t.value, op.dataset.opcao, op.dataset.parte);
  rascunhos['p:' + art.dataset.card] = t.value; t.focus();
});
function abrirPerguntas(card) {
  tela = 'perguntas'; porTela();
  const a = card && mural.querySelector(`[data-card="${CSS.escape(card)}"]`); if (a) { a.scrollIntoView({block: 'start'}); a.classList.add('foco'); setTimeout(() => a.classList.remove('foco'), 2500); }
}
// "Aguardando você", na barra de cima, abre as perguntas
$('kpis').addEventListener('click', ev => { const k = ev.target.closest('.kpi'); if (k && /Aguardando você/.test(k.textContent) && E && (E.perguntas || []).length) abrirPerguntas(); });

// ---------------------------------------------------------------- a aba Gerente: o que ele escreveu, a mais nova
// primeiro, por dia, e no meio o que o dono disse a ele. Cada mensagem é um elemento só, que não se refaz: a nova entra em
// cima, e quem está lendo mais abaixo continua na mesma linha, com o aviso de que chegou outra.
folhaGer.innerHTML = '<div class="mural-cab"><b>Atualizações do Gerente</b><span class="diz">a mais nova primeiro</span><button type="button" class="btn" data-novas hidden></button>' +
  '<button type="button" class="btn" data-recado>Escrever ao Gerente</button></div><div class="conv"></div><div class="conv-pe"><button type="button" class="btn" data-mais hidden>Mostrar as mais antigas</button></div>';
const convEl = folhaGer.querySelector('.conv'), novasBtn = folhaGer.querySelector('[data-novas]'), maisBtn = folhaGer.querySelector('[data-mais]');
let novasDesde = conversaVista;      // o que ele ainda não tinha visto quando abriu a aba leva a etiqueta "nova"
const diaDe = ts => new Date(ts * 1000).toLocaleDateString('pt-BR');
function nomeDoDia(ts) {
  const d = new Date(ts * 1000), ontem = new Date(); ontem.setDate(ontem.getDate() - 1);
  const nome = d.toLocaleDateString('pt-BR', {weekday: 'long', day: '2-digit', month: '2-digit'});
  return d.toDateString() === new Date().toDateString() ? 'Hoje' : d.toDateString() === ontem.toDateString() ? 'Ontem' : nome[0].toUpperCase() + nome.slice(1);
}
// O recado do painel não diz "Você": o painel não prova quem digitou
// quem é o Gerente: quem está na sessão dele; com ela fechada, quem coordena a sala dele
function pessoaDoGerente() {
  const nome = E?.gerente?.nome; return nome && E.funcionarios.find(f => f.nome === nome) || funcDe[setorDe[estado?.setor_base]?.coordenador];
}
function mensagemHtml(m) {
  const g = m.de === 'gerente' && pessoaDoGerente();
  const quem = m.de === 'gerente' ? 'Gerente' : m.via === 'painel' ? 'Recado do painel' : 'Você';
  return (g ? retratoF(g, mensagemCurta(m) ? 22 : 40) : '') + `<header><b>${quem}</b><span>${hora(m.ts)}</span>${m.de === 'gerente' && m.ts > novasDesde ? '<em>nova</em>' : ''}</header>` + (m.sobre ? `<div class="sobre">resposta a: ${esc(m.sobre)}</div>` : '') +
    `<div class="corpo">${m.de === 'gerente' ? mdMensagem(m.texto) : `<p class="cru">${esc(m.texto)}</p>`}</div>`;
}
const noAlto = () => folhaGer.scrollTop <= 4, selecionando = () => { const s = getSelection(); return !s.isCollapsed && convEl.contains(s.anchorNode); };
function desenharFolha() {
  const itens = []; let dia = '';
  for (const m of conversa.lista) {
    if (diaDe(m.ts) !== dia) { dia = diaDe(m.ts); itens.push({k: 'd:' + dia, cls: 'dia', html: esc(nomeDoDia(m.ts))}); }
    itens.push({k: m.id, cls: `msg de-${m.de}${m.via === 'painel' ? ' do-painel' : ''}${mensagemCurta(m) ? ' curta' : ''}`, html: mensagemHtml(m)});
  }
  if (!itens.length) itens.push({k: 'vazio', cls: 'mural-vazio', html: 'Nenhuma mensagem ainda. O que o Gerente escrever no fim de cada turno aparece aqui sozinho.'});
  const alto = folhaGer.getBoundingClientRect().top + folhaGer.firstChild.offsetHeight, segura = !noAlto() || selecionando();
  const ancora = segura && [...convEl.children].find(e => !e.matches('.dia') && e.getBoundingClientRect().bottom > alto), antes = ancora && ancora.getBoundingClientRect().top;
  const tem = new Map([...convEl.children].map(e => [e.dataset.k, e])); let lugar = convEl.firstChild;
  for (const x of itens) {
    const e = tem.get(x.k) || novo('article'); tem.delete(x.k); e.dataset.k = x.k;
    if (e._html !== x.html) { e._html = x.html; e.innerHTML = x.html; }
    if (e.className !== x.cls) e.className = x.cls;
    if (e === lugar) lugar = lugar.nextSibling; else convEl.insertBefore(e, lugar);
  }
  for (const e of tem.values()) e.remove();
  if (ancora && ancora.isConnected) folhaGer.scrollTop += ancora.getBoundingClientRect().top - antes;
  maisBtn.hidden = !conversa.mais; verFolha();
}
function verFolha() {      // só conta como vista com a aba aberta, a página à frente e a mais nova na tela
  if (tela === 'gerente' && !document.hidden && noAlto() && conversa.lista.length) verConversa();
  const n = conversaNaoVistas(), el = $('n-gerente'), txt = n > 99 ? '99+' : String(n);
  novasBtn.hidden = !n; novasBtn.textContent = n === 1 ? 'Chegou 1 mensagem nova: ver' : `Chegaram ${txt} mensagens novas: ver`;
  if (el.textContent !== txt) { el.textContent = txt; el.classList.toggle('alerta', n > 0); if (tela === 'estudio') { medir(); irCamera(true); } }
}
// o rosto de quem escreveu entra pela folha de estilo, para não refazer a mensagem que ele está lendo quando a figura chega
function pintarDono() {
  const foto = retratoDe(ceo(), 40); folhaGer.style.setProperty('--eu', `url(${foto || urlRosto(ceo())})`); folhaGer.style.setProperty('--c-eu', corDaPessoa(ceo())); folhaGer.classList.toggle('eu-3d', !!foto);
}
function abrirFolha() { if (E) pintarDono(); novasDesde = conversaVista; folhaGer.scrollTop = 0; desenharFolha(); }
folhaGer.addEventListener('scroll', () => { if (noAlto()) verFolha(); }, {passive: true});
document.addEventListener('visibilitychange', verFolha);
folhaGer.addEventListener('click', ev => {
  if (ev.target.closest('[data-recado]')) irParaRecado();
  else if (ev.target.closest('[data-novas]')) { getSelection().removeAllRanges(); folhaGer.scrollTop = 0; verFolha(); }
  else if (ev.target.closest('[data-mais]')) trazerMaisConversa().catch(() => toast({tipo: 'erro', texto: 'Não consegui trazer as mais antigas: sem conexão com o servidor do estúdio.'}));
});

// ---------------------------------------------------------------- o teclado
// O que abre com um clique também recebe o Tab e abre com Enter e Espaço, com o mesmo contorno de foco ([data-foco] na folha).
// `teclar` faz de um elemento um botão, com a chave dele. As listas são refeitas a cada estado: `darTeclado` marca as novas,
// e quem estava com o foco o recebe de volta no elemento de mesma chave.
function teclar(e, chave) { e.tabIndex = 0; e.setAttribute('role', 'button'); e.dataset.foco = chave; }
const MARCAS = ['func', 'gfunc', 'setor', 'etapa', 'abrircard', 'card'], COM_FOCO = 'a, button, input, select, textarea';
function darTeclado(raiz) {
  const vezes = {};
  for (const e of raiz.querySelectorAll(MARCAS.map(m => `[data-${m}]`).join())) {
    const m = MARCAS.find(m => e.dataset[m]); if (!m || e.matches(COM_FOCO)) continue;
    let chave = m + ':' + e.dataset[m]; vezes[chave] = (vezes[chave] || 0) + 1; if (vezes[chave] > 1) chave += '#' + vezes[chave];
    if (e.matches('.perg-c')) { e.tabIndex = -1; e.dataset.foco = chave; continue; }      // o cartão da aba Perguntas recebe o foco de quem o abriu, e não é parada do Tab
    // o item que já tem um link dentro não vira botão inteiro: o botão é o nome da pessoa ou o título do card
    teclar(e.querySelector(COM_FOCO) && e.querySelector('.nome, .card-t, b') || e, chave);
  }
  for (const k of raiz.querySelectorAll('.kpi')) if (/Aguardando você/.test(k.textContent) && E && (E.perguntas || []).length) { teclar(k, 'perguntas'); k.title = 'Abrir a aba Perguntas'; }
}
let teclado = false, foco = null;      // a última entrada foi do teclado? e quem está com o foco: {raiz, chave}
const chaveDoFoco = e => { const c = e.closest('[data-foco]'); return !c ? '' : c === e ? c.dataset.foco : c.dataset.foco + '>' + [...c.querySelectorAll(COM_FOCO)].indexOf(e); };
const LISTAS = [lenteEl, mural, $('conteudo'), $('kpis'), $('gav-corpo')], RAIZES = [...lados, rot, hud, ...LISTAS];
document.addEventListener('pointerdown', () => { teclado = false; foco = null; }, true);
document.addEventListener('keydown', ev => {
  teclado = true; const e = ev.target;
  if (!['Enter', ' '].includes(ev.key) || ev.repeat || ev.altKey || ev.ctrlKey || ev.metaKey || e.getAttribute('role') !== 'button' || !e.dataset.foco) return;
  ev.preventDefault(); e.click();
});
// quem abriu pelo teclado continua de onde abriu: no cartão da pergunta ou, se a cena saiu da tela, na aba que se abriu
document.addEventListener('click', () => {
  if (!teclado) return;
  if (tela === 'perguntas') darTeclado(mural);      // o clique montou o mural agora, e o observador só passa depois dele
  const c = tela === 'perguntas' && mural.querySelector('.perg-c.foco'), a = document.activeElement;
  if (c && !mural.contains(a)) c.focus({preventScroll: true}); else if (tela !== 'estudio' && cena.contains(a)) telas.querySelector('.ativa').focus({preventScroll: true});
});
// a caixa de resposta fica de fora: com o foco nela o mural espera para se redesenhar, e a resposta enviada não apareceria
document.addEventListener('focusin', ev => { const raiz = teclado && !ev.target.matches('textarea') && RAIZES.find(r => r.contains(ev.target)), chave = raiz && chaveDoFoco(ev.target); foco = chave ? {raiz, chave} : null; });
for (const raiz of RAIZES) {
  const refeita = () => {
    if (LISTAS.includes(raiz)) darTeclado(raiz);
    if (foco && foco.raiz === raiz && document.activeElement === document.body) [...raiz.querySelectorAll('[data-foco], [data-foco] a, [data-foco] button')].find(e => chaveDoFoco(e) === foco.chave)?.focus({preventScroll: true});
  };
  new MutationObserver(refeita).observe(raiz, {childList: true, subtree: true}); refeita();
}
for (const s of Object.values(SALAS)) if (s.alvo) teclar(s.alvo, 'sala:' + s.id);
teclar($('eu'), 'eu'); $('eu').title = 'Abrir a sua ficha';

// ---------------------------------------------------------------- dica ao passar o mouse num boneco
function dica(q, ev) {
  const f = q.f, d = $('dica'), r = wrap.getBoundingClientRect(), agora = Date.now() / 1000, ts = timesDe(f.id);
  d.innerHTML = `<b>${esc(f.nome)}</b> <span class="cargo">${esc(f.cargo || '')}</span><br><i class="bola est-${esc(f.estado)}"></i> ${esc(nomeEstado(f.estado))}${f.desde ? ' há ' + dur(agora - f.desde) : ''}` +
    (ts.length ? `<br>time: <b>${ts.map(k => esc((JOGOS.find(j => j.chave === k) || {}).nome || k)).join(', ')}</b>` : '') +
    (f.card ? `<br>card <b>${esc(textoCard(f.card))}</b>` : '') + (f.atividade ? `<br>${esc(f.atividade)}` : '') + (f.pergunta ? `<br><span class="perg">${esc(f.pergunta)}</span>` : '');
  d.style.display = 'block';
  d.style.left = Math.min(ev.clientX - r.left + 14, r.width - 340) + 'px'; d.style.top = Math.max(4, ev.clientY - r.top - 10) + 'px';
}

// ---------------------------------------------------------------- a cada estado novo
function aoEstado(e, primeira) {
  const todos = e; e = E = {...e, funcionarios: e.funcionarios.filter(naCena), inteiro: e};
  JOGOS = e.jogos || []; TIMES = Object.fromEntries(JOGOS.map(j => [j.chave, j.time || []]));
  pedirCeo(e.empresa?.figura_ceo); todos.funcionarios.forEach(pedirFigura);
  conferirSalaDoCorredor();
  if (primeira) { medindo = true; medir(); medindo = false; }
  estrutura();
  const fila = e.funcionarios.filter(f => f.estado === 'aguardando').sort((a, b) => (a.desde || 0) - (b.desde || 0));
  const vistos = new Set();
  for (const f of pessoas()) {
    vistos.add(f.id);
    const d = destinoDe(f, fila.indexOf(f), fila.length);
    let q = P.get(f.id);
    if (!q) {
      // quem chega depois da primeira carga entra pela porta de entrada, um de cada vez; o CEO já está no lugar dele
      q = criar(f, primeira || PARADO || f.id === 'ceo' ? d : {tipo: 'chao', x: PORTA[0], y: PORTA[1], sentado: false});
      if (q.onde !== d) q.atraso = [...P.values()].filter(o => o !== q && !o.sair && noVaoDaRua(o.x, o.y)).length * PASSO_DA_ENTRADA;
      if (q.onde !== d) mandar(q, d, true);
      else if (primeira && andarilho(q) && hash(f.id + 'x') % 2 === 0) { const c = pontoDoChao(q, d); if (!c) continue; q.x = c.x; q.y = c.y; q.onde = c; q.vagando = true; q.alvoPasseio = c; q.relogio = 2.5 + rnd() * 6; por(q); pose(q, false); }
    } else {
      const voltou = q.vagando && f.estado !== 'disponivel';      // estava passeando e pegou trabalho: volta para a mesa
      q.f = f; q.sair = q.saiu = false;
      if (ficaSentado(q.onde, q.rota, d)) { const m = MESA.get(q.id) || d; q.dest = q.onde = d; q.x = m.x; q.y = m.y; por(q); pose(q, true); }
      else mandar(q, d, voltou);
    }
  }
  for (const [id, q] of P) if (!vistos.has(id) && !q.sair) { q.sair = true; mandar(q, {tipo: 'chao', x: PORTA[0], y: PORTA[1], sentado: false}, true); if (PARADO) { q.el.remove(); P.delete(id); } }
  atualizarMesas();
  // a sala se rearrumou com alguém de pé nela: quem ficou na frente de um colega volta já para a mesa
  for (const q of P.values()) if (q.vagando && !q.rota.length && q.onde && cobreAlguem(q.x, q.y, [...mesasDosOutros(q, q.onde.sala), ...outrosNaSala(q, q.onde.sala)])) q.relogio = 0;
  noite.hidden = !(e.expediente && !e.expediente.aberto);
  if (primeira) { medir(); irCamera(true); const bn = $('btn-nomes'); if (bn && modoNome === 'todos' && !QS.has('nomes')) { modoNome = 'ativos'; } rotuloDoBotao(); porTela(); }
  desenharHud(); desenharLados(); lateral(); contarPerguntas();
  if (tela === 'jogos') desenharParede();
  if (tela === 'perguntas') desenharPerguntas();
  sujo = true;
}
function rotuloDoBotao() { const bn = $('btn-nomes'); if (bn) bn.textContent = 'Nomes: ' + (modoNome === 'todos' ? 'todos' : 'quem trabalha'); }
$('btn-nomes')?.addEventListener('click', () => { rotuloDoBotao(); sujo = true; });
new ResizeObserver(() => { if (tela === 'estudio') { medir(); irCamera(true); if (E) desenharHud(); } else if (E) desenharParede(); maisAbaixo(); arrumarMural(); muralMais(); }).observe(wrap);

// O topo da gaveta: o retrato de uma pessoa, ou só a cor (da etapa do card, do setor, dos alertas). O kit pinta um
// quadrado no meio da tela do retrato; aqui ele vira a tela inteira, para não sobrar retrato vazio em volta.
let rostoNaGaveta = false;
new MutationObserver(() => {
  const cv = $('gav-av');
  if (!rostoNaGaveta) {
    const g = cv.getContext('2d'), [r, v, b] = g.getImageData(8, 10, 1, 1).data;
    cv.width = 20; cv.height = 30; g.fillStyle = `rgb(${r},${v},${b})`; g.fillRect(0, 0, 20, 30); cv.classList.remove('rosto');
  }
  rostoNaGaveta = false;
}).observe($('gav-tit'), {childList: true});

// o rodapé: o 3D entra ao lado do desenho de pixel, que some; sem o 3D, nada muda
function retratoDoDono() {
  const eu = $('eu'), dono = {id: 'ceo'}, tem = !!retratoDe(dono, 38); eu.querySelector('.ret')?.remove(); $('eu-av').hidden = tem;
  if (tem) eu.insertAdjacentHTML('afterbegin', retratoF(dono, 38));
}

const GANCHOS = {
  cena: true,
  fora: 'Fora do estúdio',
  kb: 'Base de conhecimento',      // o indicador do topo e o título da aba Empresa (sem isso, o nome do kit, em inglês)
  estado: aoEstado,
  avatar: (f, tam) => `<img class="rosto avatar" src="${urlRosto(f)}" alt="" style="width:${tam}px;height:${Math.round(tam * 14 / 16)}px">`,
  retrato: retratoDe,
  rostoBaixo: f => ROSTO_BAIXO.has(f.id),
  figura: f => `<img class="rosto figura" src="${urlFigura(f)}" alt="">`,
  cor: f => f && f.id ? corDaPessoa(f) : null,
  mini: (canvas, f) => { if (canvas.id === 'gav-av') rostoNaGaveta = true; const [y, h] = janelaDoRetrato(f); canvas.width = 16; canvas.height = h; const g = canvas.getContext('2d'); g.clearRect(0, 0, 16, h); g.drawImage(spriteT(f), 2, y, 16, h, 0, 0, 16, h); canvas.classList.add('rosto'); canvas.classList.toggle('inteiro', h === 16); if (canvas.id === 'eu-av') retratoDoDono(); return true; },
  focar: id => { P.get(destaque)?.el.classList.remove('destaque'); destaque = id; destaqueAte = T + 4; P.get(id)?.el.classList.add('destaque'); },
  perguntas: card => abrirPerguntas(card),
  gerente: () => { tela = 'gerente'; porTela(); },
  tela: () => tela,
  conversa: () => { novasDesde ||= conversaVista; if (tela === 'gerente') desenharFolha(); else verFolha(); },
  guardadas: () => { if (tela === 'perguntas' && E) desenharPerguntas(); },
  // na aba Perguntas o próprio cartão já diz "Você respondeu às HH:MM": o aviso flutuante só cobriria o cabeçalho
  semAviso: f => tela === 'perguntas' && f.tipo === 'ceo' && /resposta à pergunta/.test(f.texto || '') && (E?.perguntas || []).some(p => p.card === f.card),
};
instalarTema(GANCHOS);
// Os retratos em 3D: arte/retratos/manifesto.json diz quem tem ({"retratos": ["<chave>"]}), e o arquivo é
// arte/retratos/<chave>.webp, 256x256, de fundo transparente. Cada um se pede uma vez e fica na memória da página; a troca na
// tela é uma só, quando o último responde, e não toca na cena. O arquivo que falta deixa a pessoa com o desenho de pixel.
const abrirRetrato = async id => {
  const r = await fetch('/tema/arte/retratos/' + encodeURIComponent(id) + '.webp'); if (!r.ok) throw new Error(r.status);
  const im = new Image(), src = URL.createObjectURL(await r.blob()); im.src = src; await im.decode(); RETRATOS.set(id, src);
};
fetch('/tema/arte/retratos/manifesto.json').then(r => r.ok ? r.json() : {}).then(m =>
  Promise.all((m.retratos || []).map(id => abrirRetrato(id).catch(e => console.warn(`retrato de ${id} não abriu: ${e.message}`))))).then(retratosChegaram)
  .catch(e => console.warn('manifesto dos retratos: ' + e.message));
function retratosChegaram() {
  if (!RETRATOS.size || !E) return;      // sem estado ainda, a primeira tela já sai com eles
  renderPainel(); atualizarFicha(); desenharHud(); desenharLados(true); lateral(); retratoDoDono();
  if (tela === 'jogos') desenharParede();
  if (tela === 'gerente') { pintarDono(); desenharFolha(); }
}
// As folhas de quadros: o manifesto diz quem tem; a folha com erro fica de fora, com o motivo no console, e o
// boneco segue com o sprite parado.
let MANIFESTO = null;
function pedirFolha(id) {
  const m = MANIFESTO; if (!m || !(m.folhas || {})[id] || FOLHA.has(id)) return;
  const im = new Image();
  im.onload = () => {
    const [fo, erro] = lerFolha(m, id, im.naturalWidth, im.naturalHeight);
    if (!fo) { console.warn('folha de ' + id + ': ' + erro); return; }
    FOLHA.set(id, {...fo, img: im}); const q = P.get(id); if (q && q.ultima) pose(q, ...q.ultima);
  };
  im.src = '/tema/arte/folhas/' + id + '.png';
}
fetch('/tema/arte/folhas/manifesto.json').then(r => r.ok ? r.json() : {folhas: {}}).then(m => {
  MANIFESTO = m; for (const id of Object.keys(m.folhas || {})) if (SPRITE.has(id)) pedirFolha(id);      // a de quem ainda espera a figura vem com ela
}).catch(e => console.warn('manifesto das folhas: ' + e.message));
// os botões do rodapé vêm do kit com um emoji na frente: aqui ficam só com o texto, na letra do tema
for (const id of ['btn-alertas', 'btn-mesa']) {
  const b = $(id); if (!b) continue;
  const limpar = () => { const t = b.textContent.replace(/^[^0-9A-Za-zÀ-ú(]+/, ''); if (t !== b.textContent) b.textContent = t; };
  new MutationObserver(limpar).observe(b, {childList: true, characterData: true, subtree: true}); limpar();
}
desenharMini($('eu-av'), {id: 'ceo'});
// Os textos do kit trazem emoji (ícone do setor, coroa, troféu, cérebro): num painel em pixel art eles destoam.
// O tema tira o desenho e deixa a palavra; o aviso vira "!".
const EMOJI = /[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}][\uFE0F\u200D\p{Extended_Pictographic}]*\s?/gu;
function semEmoji(raiz) {
  const tw = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    if (!/\p{Extended_Pictographic}/u.test(n.nodeValue)) continue;
    const limpo = n.nodeValue.replace(/\u26A0\uFE0F?\s?/g, '! ').replace(EMOJI, '');
    if (limpo !== n.nodeValue) n.nodeValue = limpo;
  }
}
// O kit fala "gate" e marca abre-e-fecha com um triângulo de fonte. No estúdio a palavra é "portão".
function vocabulario(raiz) {
  const tw = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    let v = n.nodeValue; for (const [de, para] of PALAVRAS) if (v.includes(de)) v = v.split(de).join(para);
    if (v !== n.nodeValue) n.nodeValue = v;
  }
}
const PALAVRAS = [['Gate pulado', 'Portão pulado'],
  ['Esta sessão não está ouvindo o dashboard (claude -p, ou o hook ainda subindo): responda no terminal.', 'Esta sessão não recebe a resposta pelo painel: responda nela mesma.'],
  ['ouvindo o dashboard', 'ouvindo o painel'], ['ou o hook ainda subindo', 'ou o gancho ainda subindo'], ['sem status do Jira', 'sem status no quadro'], [' (Gerente)', ''], ['general-purpose', 'subagente geral'],
  ['Resumo para a daily', 'Resumo do dia'], ['Relíquia: nenhum ainda', 'Relíquia: nenhuma ainda']];
for (const id of ['conteudo', 'gaveta', 'toasts', 'dica', 'dica-graf', 'mesa', 'dock', 'mural', 'folha-gerente']) {
  const el = $(id); if (!el) continue;
  new MutationObserver(() => { semEmoji(el); vocabulario(el); }).observe(el, {childList: true, subtree: true}); semEmoji(el); vocabulario(el);
}
// A folha de passagem já tem o título no cabeçalho: o do documento, quando repete "Passagem de turno", não aparece de novo.
new MutationObserver(() => { const h = $('mesa-corpo').firstElementChild; if (h && /^H[12]$/.test(h.tagName) && /^\s*passagem de turno/i.test(h.textContent)) h.hidden = true; })
  .observe($('mesa-corpo'), {childList: true});
// Com a fonte de pixel, as abas mudam de largura: a barra dos times na linha das abas é medida de novo (sem isso ela
// ficava 23 px mais curta quando o primeiro medir() vinha antes da fonte, em 1920x1080).
document.fonts.load("700 16px 'Pixel Operator'").then(() => { sujo = true; if (tela === 'estudio') medir(); if (tela === 'perguntas') { arrumarMural(); muralMais(); } }).catch(() => 0);
requestAnimationFrame(quadroAnim);
})();

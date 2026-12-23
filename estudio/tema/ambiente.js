'use strict';
/* A vida das salas do painel: luzes, telas e fogo que se mexem um pouco. O pedido, com as palavras do dono, está em
   estudio/decisoes/painel.md.

   Nada aqui é arte nova: cada efeito lê os pixels da própria pintura (arte/estudio.png e arte/ala.png) numa caixa e
   desenha por cima, pixel a pixel, nas cores da pintura ou nas mesmas cores um pouco mais claras ou mais escuras. A
   pintura em si não balança (base de conhecimento, art-living-scenes: só luz, fogo, fumaça e telas se mexem).

   - luz: o brilho da lâmpada pulsa devagar (2 a 6 s por ciclo, até 10% mais claro), cada uma na sua fase; de vez em
     quando UMA lâmpada pisca (nunca duas ao mesmo tempo);
   - telas: código que se digita e rola, notebook com texto, gráfico que anda, barras que sobem e descem, nuvens e
     estrelas que correm na TV, a onda do monitor, a caneta na mesa digitalizadora;
   - fogo: cada chama das velas da sala do CEO descansa 0,25 a 0,92 s e muda por 0,08 a 0,25 s, no seu tempo: baixa um
     degrau na rampa das chamas, sobe um pixel ou pende para um lado; uma faísca rara sobe e some, e o brilho na
     parede em volta acompanha a soma das chamas;
   - o resto: LEDs dos racks, a cidade nas janelas (janelas que apagam e acendem, luz vermelha no alto dos prédios),
     estrelas do quadro da Direção, vapor do café, bolhas no frasco do Design, poeira no ar do anexo, o bico da
     impressora 3D e a caixa de som do Áudio.

   Tudo anda no relógio da cena do tema.js (o T de avancar, que só anda com temaAvancar quando a URL tem ?passo=1),
   em quadros de 1/12 s, e o estado de cada efeito é uma conta sobre T: a mesma hora dá o mesmo quadro. Com
   prefers-reduced-motion a cena fica parada (nada é desenhado); com a aba escondida nada é desenhado.
   O tema.js só carrega este arquivo e chama TemaAmbiente.instalar(...) e ambiente.avancar(T). */
(function () {
const raiz = typeof window !== 'undefined' ? window : globalThis;

// Cada efeito: id, sala (a zona do tema.js, "corredor" ou "fachada"), tipo, arte (estudio ou ala) e a caixa em pixels
// da arte [x0, y0, x1, y1], com as pontas incluídas. "z" põe o efeito na altura de uma peça da frente (a linha do chão
// da peça, como na tabela FRENTE do tema.js): é o que fica em cima do balcão, do café e da mesa do CEO. "solto": o
// efeito inteiro fica nessa altura, até fora da peça (o vapor sobe na frente da mureta que está atrás do café). "peca": os
// pixels vêm de uma peça à parte (arte/<peca>.png, em o.pecas), e não da pintura, e o efeito só existe em cima dela.
// O teste painel/tests/test_ambiente.py lê esta lista entre as marcas.
const EFEITOS = /*efeitos*/[
  {"id": "direcao-arandela-e", "sala": "diretoria", "tipo": "luz", "arte": "estudio", "caixa": [33, 51, 49, 72]},
  {"id": "direcao-arandela-d", "sala": "diretoria", "tipo": "luz", "arte": "estudio", "caixa": [111, 51, 127, 72]},
  {"id": "direcao-quadro", "sala": "diretoria", "tipo": "brilho", "arte": "estudio", "caixa": [53, 54, 107, 74]},
  {"id": "pmo-luminaria-e", "sala": "pmo", "tipo": "luz", "arte": "estudio", "caixa": [166, 52, 186, 76]},
  {"id": "pmo-luminaria-d", "sala": "pmo", "tipo": "luz", "arte": "estudio", "caixa": [268, 52, 290, 76]},
  {"id": "pmo-notebook-e", "sala": "pmo", "tipo": "codigo", "arte": "estudio", "caixa": [188, 79, 203, 85], "recuo": false},
  {"id": "pmo-notebook-d", "sala": "pmo", "tipo": "codigo", "arte": "estudio", "caixa": [254, 79, 269, 85], "recuo": false},
  {"id": "design-frasco", "sala": "design", "tipo": "bolhas", "arte": "estudio", "caixa": [399, 87, 404, 91]},
  {"id": "narrativa-luminaria", "sala": "narrativa", "tipo": "luz", "arte": "estudio", "caixa": [548, 60, 580, 82]},
  {"id": "conhecimento-luminaria", "sala": "conhecimento", "tipo": "luz", "arte": "estudio", "caixa": [722, 54, 748, 72]},
  {"id": "fachada-cidade-1", "sala": "fachada", "tipo": "cidade", "arte": "estudio", "caixa": [38, 8, 164, 34]},
  {"id": "fachada-cidade-2", "sala": "fachada", "tipo": "cidade", "arte": "estudio", "caixa": [216, 8, 352, 34]},
  {"id": "fachada-cidade-3", "sala": "fachada", "tipo": "cidade", "arte": "estudio", "caixa": [403, 8, 539, 34]},
  {"id": "fachada-cidade-4", "sala": "fachada", "tipo": "cidade", "arte": "estudio", "caixa": [592, 8, 720, 34]},
  {"id": "fachada-quadro-1", "sala": "fachada", "tipo": "luz", "arte": "estudio", "caixa": [180, 3, 200, 10], "amp": 0.08},
  {"id": "fachada-quadro-2", "sala": "fachada", "tipo": "luz", "arte": "estudio", "caixa": [367, 3, 388, 10], "amp": 0.08},
  {"id": "fachada-quadro-3", "sala": "fachada", "tipo": "luz", "arte": "estudio", "caixa": [556, 3, 576, 10], "amp": 0.08},
  {"id": "recepcao-porta", "sala": "corredor", "tipo": "luz", "arte": "estudio", "caixa": [13, 167, 29, 184], "amp": 0.06, "z": 397, "peca": "porta-entrada"},
  {"id": "recepcao-luminaria", "sala": "corredor", "tipo": "luz", "arte": "estudio", "caixa": [110, 161, 130, 181], "z": 398},
  {"id": "cafe-abajur", "sala": "corredor", "tipo": "luz", "arte": "estudio", "caixa": [714, 160, 736, 182], "z": 400},
  {"id": "cafe-vapor", "sala": "corredor", "tipo": "vapor", "arte": "estudio", "caixa": [582, 151, 598, 165], "fonte": [590, 165], "z": 400, "solto": true},
  {"id": "arte-mesa-e", "sala": "arte", "tipo": "caneta", "arte": "estudio", "caixa": [54, 248, 75, 257]},
  {"id": "arte-mesa-d", "sala": "arte", "tipo": "caneta", "arte": "estudio", "caixa": [106, 248, 127, 257]},
  {"id": "audio-caixa", "sala": "audio", "tipo": "som", "arte": "estudio", "caixa": [277, 248, 292, 262]},
  {"id": "gameplay-monitor-1", "sala": "gameplay", "tipo": "codigo", "arte": "estudio", "fundo": "1f2e8f", "caixa": [341, 244, 356, 254]},
  {"id": "gameplay-monitor-2", "sala": "gameplay", "tipo": "codigo", "arte": "estudio", "fundo": "304998", "caixa": [398, 244, 411, 255]},
  {"id": "gameplay-monitor-3", "sala": "gameplay", "tipo": "codigo", "arte": "estudio", "fundo": "304998", "caixa": [422, 244, 435, 255]},
  {"id": "tecnologia-grafico", "sala": "tecnologia", "tipo": "grafico", "arte": "estudio", "caixa": [514, 242, 541, 255]},
  {"id": "tecnologia-barras", "sala": "tecnologia", "tipo": "barras", "arte": "estudio", "caixa": [558, 242, 587, 255]},
  {"id": "qa-tv-nuvens", "sala": "qa", "tipo": "rolar", "arte": "estudio", "caixa": [638, 234, 664, 241], "vel": 2},
  {"id": "qa-tv-nave", "sala": "qa", "tipo": "estrelas", "arte": "estudio", "caixa": [673, 235, 706, 255], "protege": [681, 240, 699, 253], "vel": 5},
  {"id": "qa-fliperama", "sala": "qa", "tipo": "luz", "arte": "estudio", "caixa": [721, 231, 747, 239]},
  {"id": "devops-rack", "sala": "devops", "tipo": "leds", "arte": "estudio", "caixa": [56, 365, 80, 373], "forte": 1.5},
  {"id": "publishing-onda", "sala": "publishing", "tipo": "rolar", "arte": "estudio", "caixa": [201, 363, 228, 377], "vel": 4},
  {"id": "pd-impressao", "sala": "pd", "tipo": "luz", "arte": "estudio", "caixa": [356, 366, 369, 382]},
  {"id": "pd-bico", "sala": "pd", "tipo": "bico", "arte": "estudio", "caixa": [350, 364, 372, 365]},
  {"id": "interno-caixa", "sala": "interno", "tipo": "leds", "arte": "estudio", "caixa": [530, 366, 556, 387]},
  {"id": "anexo-poeira", "sala": "vaga", "tipo": "poeira", "arte": "estudio", "caixa": [639, 356, 746, 430]},
  {"id": "ceo-cidade", "sala": "sala-ceo", "tipo": "cidade", "arte": "ala", "caixa": [3, 8, 143, 34]},
  {"id": "ceo-velas-mesa-e", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [15, 106, 40, 128], "pontas": [[27, 116], [22, 120], [33, 119]], "z": 324},
  {"id": "ceo-velas-mesa-d", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [105, 106, 130, 128], "pontas": [[117, 116], [113, 120], [122, 120]], "z": 324},
  {"id": "ceo-velas-1", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [14, 189, 40, 213], "pontas": [[25, 199], [20, 204], [31, 204]], "z": 480},
  {"id": "ceo-velas-2", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [107, 189, 135, 213], "pontas": [[120, 199], [115, 204], [125, 204]]},
  {"id": "ceo-velas-3", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [9, 324, 37, 348], "pontas": [[23, 334], [18, 339], [28, 339]]},
  {"id": "ceo-velas-4", "sala": "sala-ceo", "tipo": "fogo", "arte": "ala", "caixa": [108, 324, 136, 348], "pontas": [[122, 334], [117, 338], [127, 339]]}
]/*fim*/;

const QPS = 12;                        // quadros por segundo da animação (pixel art: passo de 1/12 s)
// a rampa das chamas, do mais escuro ao mais claro: cores da própria pintura da ala (velas e o brilho delas na parede)
const RAMPA_FOGO = ['a54929', 'b44e2a', 'b45833', 'c56634', 'd16936', 'd07c37', 'e57f3b', 'f99c41', 'fdc35a', 'fdec78', 'fdefd7'];
const PISCA_SLOT = 2.5;                // a cada 2,5 s no máximo uma lâmpada pisca, e só uma
const NIVEIS = 4;                      // degraus do pulso da luz (pixel art: o brilho sobe em degraus, não em degradê)

// ---------------------------------------------------------------- contas puras (sem tela)
let SEMENTE = 20261221;
function h(a, b = 0, c = 0, d = 0) {   // um número de 0 a 1, sempre o mesmo para os mesmos argumentos
  let x = Math.imul(a | 0, 0x27d4eb2d) ^ Math.imul(b | 0, 0x165667b1) ^ Math.imul(c | 0, 0x9e3779b1) ^ Math.imul(d | 0, 0x85ebca77) ^ SEMENTE;
  x = Math.imul(x ^ (x >>> 15), 0x2c1b3c6d); x = Math.imul(x ^ (x >>> 12), 0x297a2d39); x ^= x >>> 15;
  return (x >>> 0) / 4294967296;
}
const lum = c => .299 * c[0] + .587 * c[1] + .114 * c[2];
const hex = s => [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
const quente = c => c[0] >= 150 && c[0] >= c[1] && c[1] >= c[2] - 12 && c[0] - c[2] >= 50;
const vivo = c => { const M = Math.max(c[0], c[1], c[2]), m = Math.min(c[0], c[1], c[2]); return M >= 120 && (M - m) / M >= .35; };
const clara = (c, k) => [Math.min(255, Math.round(c[0] * k)), Math.min(255, Math.round(c[1] * k)), Math.min(255, Math.round(c[2] * k))];
// mais escura puxando para o vermelho, nunca para o cinza (base de conhecimento: a vela que baixa fica mais vermelha)
const escura = (c, k) => [Math.round(c[0] * k), Math.round(c[1] * k * k), Math.round(c[2] * k * k)];
const mistura = (a, b, t) => [Math.round(a[0] + (b[0] - a[0]) * t), Math.round(a[1] + (b[1] - a[1]) * t), Math.round(a[2] + (b[2] - a[2]) * t)];
const igual = (a, b) => a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
const dist2 = (a, b) => (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2;

// a lâmpada que pisca agora (índice na lista das luzes) e o nível dela, ou null: uma por vez, por construção
function piscada(T, nLuzes) {
  if (!nLuzes) return null;
  const k = Math.floor(T / PISCA_SLOT);
  if (h(k, 7001) >= .35) return null;
  const qual = Math.floor(h(k, 7002) * nLuzes), ini = k * PISCA_SLOT + h(k, 7003) * 1.4;
  const d1 = .1 + .12 * h(k, 7004), vao = .1 + .1 * h(k, 7005), d2 = h(k, 7006) < .5 ? .1 + .08 * h(k, 7007) : 0;
  if (T >= ini && T < ini + d1) return {qual, k: .84};
  if (d2 && T >= ini + d1 + vao && T < ini + d1 + vao + d2) return {qual, k: .7};
  return null;
}

// a cor do fundo de uma tela e as cores mais claras que ela, das mais comuns às menos
function cores(px, forcado) {
  const conta = new Map();
  for (const p of px) { const k = p.c.join(','); conta.set(k, (conta.get(k) || 0) + 1); }
  const lista = [...conta].sort((a, b) => b[1] - a[1]).map(([k]) => k.split(',').map(Number));
  const fundo = forcado ? hex(forcado) : lista.find(c => lum(c) < 110) || lista[0];   // o fundo de uma tela é escuro
  return {fundo, tintas: lista.filter(c => lum(c) > lum(fundo) + 25), lista};
}
// apaga o conteúdo de uma tela e deixa o fundo dela como a pintura o fez (o reflexo, as linhas de grade): o que é mais
// claro que o fundo vira fundo, o resto fica
function apagarTela(px, fundo, por) { const L = lum(fundo) + 25; for (const p of px) por(p.x, p.y, lum(p.c) > L ? fundo : p.c); }
// grupos de pixels vizinhos (8 vizinhos) que passam no teste
function grupos(px, w, teste) {
  const em = new Map(px.filter(p => teste(p.c)).map(p => [p.x + ',' + p.y, p])), feitos = new Set(), saida = [];
  for (const [k, p] of em) {
    if (feitos.has(k)) continue;
    const g = [], fila = [p]; feitos.add(k);
    while (fila.length) {
      const q = fila.pop(); g.push(q);
      for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
        const kk = (q.x + dx) + ',' + (q.y + dy); if (!feitos.has(kk) && em.has(kk)) { feitos.add(kk); fila.push(em.get(kk)); }
      }
    }
    saida.push(g);
  }
  return saida;
}

// ---------------------------------------------------------------- os tipos de efeito
// Cada tipo recebe a definição e os pixels da caixa ({x, y, c} em coordenadas da arte) e devolve {chave(T), pintar(T, por)}.
// chave(T) muda só quando o desenho muda; pintar(T, por) põe pixel a pixel (por(x, y, cor) em coordenadas da arte).
// O que pintar não põe fica transparente: ali aparece a pintura.
const TIPOS = {
  luz(d, px, i, ctx) {
    const sel = px.filter(p => quente(p.c) && lum(p.c) >= (d.min || 110));
    const fortes = [...sel].sort((a, b) => lum(b.c) - lum(a.c)).slice(0, Math.max(1, Math.ceil(sel.length * .12)));
    const cx = fortes.reduce((s, p) => s + p.x, 0) / fortes.length, cy = fortes.reduce((s, p) => s + p.y, 0) / fortes.length;
    const dmax = Math.max(1, ...sel.map(p => Math.hypot(p.x - cx, p.y - cy)));
    for (const p of sel) p.w = 1 - .55 * Math.hypot(p.x - cx, p.y - cy) / dmax;      // perto da lâmpada brilha mais
    const periodo = d.periodo || 2 + 4 * h(i, 1), fase = h(i, 2), amp = d.amp || .1, nLuz = ctx.luzes.indexOf(d.id);
    const nivel = T => Math.round((.5 - .5 * Math.cos(2 * Math.PI * (T / periodo + fase))) * (NIVEIS - 1));
    const pisca = T => { const p = piscada(T, ctx.luzes.length); return p && p.qual === nLuz ? p.k : 0; };
    return {
      n: sel.length, nivel, pisca,
      chave: T => nivel(T) + 10 * pisca(T),
      pintar(T, por) {
        const L = nivel(T), k = pisca(T);
        if (!L && !k) return;
        for (const p of sel) por(p.x, p.y, k ? escura(p.c, 1 - (1 - k) * p.w) : clara(p.c, 1 + amp * L / (NIVEIS - 1) * p.w));
      },
    };
  },

  codigo(d, px, i) {      // linhas de código (ou de texto, sem recuo) que se digitam e sobem, com o cursor piscando
    const [x0, y0, x1, y1] = d.caixa, w = x1 - x0 + 1, linhas = Math.floor((y1 - y0 + 2) / 2);
    const {fundo, tintas} = cores(px, d.fundo), tinta = tintas.length ? tintas.slice(0, 3) : [clara(fundo, 1.6)];
    const cursor = [...tinta].sort((a, b) => lum(b) - lum(a))[0];
    const passo = d.passo || 1.6 + .9 * h(i, 3), fase = h(i, 4) * 9;
    const linha = n => {      // os trechos da linha n: [x, comprimento, cor]
      if (h(i, n, 1) < .12) return [];
      const t = [], recuo = d.recuo === false ? 0 : 2 * Math.floor(h(i, n, 2) * 3);
      let x = recuo;
      for (let s = 0; s < 4 && x < w - 1; s++) {
        const c = Math.min(w - x, 2 + Math.floor(h(i, n, 10 + s) * 6));
        t.push([x, c, tinta[Math.floor(h(i, n, 20 + s) * tinta.length * .999)]]); x += c + 1;
        if (s && h(i, n, 30 + s) < .35) break;
      }
      return t;
    };
    const total = t => t.reduce((s, [, c]) => s + c, 0);
    const agora = T => { const v = T / passo + fase, n = Math.floor(v), ln = linha(n); return {n, ln, dig: Math.min(total(ln), Math.floor(total(ln) * Math.min(1, (v - n) / .6))), pisca: Math.floor(T / .53) % 2}; };
    return {
      n: px.length,
      chave: T => { const a = agora(T); return a.n * 4096 + a.dig * 2 + a.pisca; },
      pintar(T, por) {
        const a = agora(T);
        apagarTela(px, fundo, por);
        for (let r = 0; r < linhas; r++) {
          const n = a.n - (linhas - 1) + r, ln = n === a.n ? a.ln : linha(n), y = y0 + 2 * r;
          let resta = n === a.n ? a.dig : Infinity, fim = 0;
          for (const [x, c, cor] of ln) { const k = Math.min(c, resta); for (let j = 0; j < k; j++) por(x0 + x + j, y, cor); resta -= k; if (k > 0) fim = x + k; if (resta <= 0) break; }
          if (n === a.n && a.pisca && fim + 1 < w) por(x0 + fim + (fim ? 1 : 0), y, cursor);
        }
      },
    };
  },

  grafico(d, px, i) {     // a linha do gráfico anda para a esquerda, um ponto novo a cada passo
    const [x0, y0, x1, y1] = d.caixa, w = x1 - x0 + 1, alt = y1 - y0 + 1;
    const {fundo, tintas} = cores(px, d.fundo), linhaCor = tintas[0] || clara(fundo, 1.8), ponta = [...tintas].sort((a, b) => lum(b) - lum(a))[0] || linhaCor;
    const passo = d.passo || .45, f1 = h(i, 5) * 9, f2 = h(i, 6) * 9;
    const val = c => Math.max(1, Math.min(alt - 2, Math.round(alt / 2 - alt * .32 * (.6 * Math.sin(c * .45 + f1) + .4 * Math.sin(c * 1.13 + f2)) + (h(i, c, 5) - .5) * 1.6)));
    return {
      n: px.length,
      chave: T => Math.floor(T / passo),
      pintar(T, por) {
        const b = Math.floor(T / passo);
        apagarTela(px, fundo, por);
        for (let x = 0; x < w; x++) {
          const ya = val(b + x - 1), yb = val(b + x);
          for (let y = Math.min(ya, yb); y <= Math.max(ya, yb); y++) por(x0 + x, y0 + y, x === w - 1 && y === yb ? ponta : linhaCor);
        }
      },
    };
  },

  barras(d, px, i) {      // as barras sobem e descem para alturas novas, uma por vez, um pixel por quadro
    const [x0, y0, x1, y1] = d.caixa, w = x1 - x0 + 1, alt = y1 - y0 + 1;
    const {fundo, tintas} = cores(px, d.fundo), cor = tintas[0] || clara(fundo, 1.8), topo = [...tintas].sort((a, b) => lum(b) - lum(a))[0] || cor;
    const n = Math.floor((w + 1) / 3), alvo = (j, k) => 2 + Math.floor(h(i, j, k) * (alt - 3));
    const altura = (j, T) => {
      const v = T / (1.2 + .8 * h(i, j, 99)) + h(i, j, 98), k = Math.floor(v), f = Math.max(0, Math.min(1, (v - k - .5) * 2.5));
      return Math.round(alvo(j, k) + (alvo(j, k + 1) - alvo(j, k)) * f);
    };
    return {
      n: px.length,
      chave: T => { let s = ''; for (let j = 0; j < n; j++) s += altura(j, T) + ','; return s; },
      pintar(T, por) {
        apagarTela(px, fundo, por);
        for (let j = 0; j < n; j++) {
          const a = altura(j, T);
          for (let y = 0; y < a; y++) for (let x = 0; x < 2; x++) por(x0 + j * 3 + x, y1 - y, y === a - 1 ? topo : cor);
        }
      },
    };
  },

  rolar(d, px, i) {       // o conteúdo da tela corre para a esquerda e dá a volta (as nuvens do jogo, a onda do monitor)
    const [x0, y0, x1] = d.caixa, w = x1 - x0 + 1, mapa = new Map(px.map(p => [p.x + ',' + p.y, p.c]));
    const vel = d.vel || 2, fase = Math.floor(h(i, 7) * w);
    const desloc = T => (Math.floor(T * vel) + fase) % w;
    return {
      n: px.length,
      chave: desloc,
      pintar(T, por) { const o = desloc(T); for (const p of px) por(p.x, p.y, mapa.get((x0 + (p.x - x0 + o) % w) + ',' + p.y)); },
    };
  },

  estrelas(d, px, i) {    // as estrelas da TV descem atrás da nave (as mais claras mais depressa)
    const [x0, y0, , y1] = d.caixa, alt = y1 - y0 + 1, pr = d.protege || [0, 0, -1, -1];
    const dentro = p => p.x >= pr[0] && p.x <= pr[2] && p.y >= pr[1] && p.y <= pr[3];
    const {fundo} = cores(px), estrela = p => !dentro(p) && Math.abs(lum(p.c) - lum(fundo)) > 35;
    const estrelas = px.filter(estrela), nave = new Set(px.filter(p => dentro(p) && !igual(p.c, fundo)).map(p => p.x + ',' + p.y));
    const vel = d.vel || 5;
    return {
      n: estrelas.length,
      chave: T => Math.floor(T * vel),
      pintar(T, por) {
        const o = Math.floor(T * vel);
        for (const p of px) por(p.x, p.y, estrela(p) ? fundo : p.c);
        for (const p of estrelas) {
          const y = y0 + (p.y - y0 + (lum(p.c) > 170 ? o : o >> 1)) % alt;
          if (!nave.has(p.x + ',' + y)) por(p.x, y, p.c);
        }
      },
    };
  },

  leds(d, px, i) {        // os LEDs apagam e acendem, cada um no seu tempo (com d.forte, às vezes acendem mais: rack de luz fraca)
    const leds = grupos(px, 0, c => vivo(c) && lum(c) >= 90).filter(g => g.length <= 6);
    const tempo = leds.map((g, j) => ({P: h(i, j, 1) < .25 ? .25 + .25 * h(i, j, 2) : .8 + 3.2 * h(i, j, 2), f: h(i, j, 3)}));
    const nivel = (j, T) => { const r = h(i, j, Math.floor(T / tempo[j].P + tempo[j].f)); return r < .22 ? '0' : d.forte && r > .6 ? '2' : '1'; };
    return {
      n: leds.length,
      chave: T => { let s = ''; for (let j = 0; j < leds.length; j++) s += nivel(j, T); return s; },
      pintar(T, por) { leds.forEach((g, j) => { const v = nivel(j, T); if (v !== '1') for (const p of g) por(p.x, p.y, v === '0' ? escura(p.c, .45) : clara(p.c, d.forte)); }); },
    };
  },

  brilho(d, px, i) {      // estrelas pequenas (1 ou 2 pixels claros) que piscam devagar; a lua (grande) fica
    const es = grupos(px, 0, c => lum(c) >= (d.min || 170)).filter(g => g.length <= 2);
    const tempo = es.map((g, j) => ({P: 2 + 3 * h(i, j, 1), f: h(i, j, 2)}));
    const fraca = (j, T) => { const v = T / tempo[j].P + tempo[j].f, k = Math.floor(v); return h(i, j, k) < .4 && v - k < .35 / tempo[j].P * 2; };
    return {
      n: es.length,
      chave: T => { let s = ''; for (let j = 0; j < es.length; j++) s += fraca(j, T) ? '0' : '1'; return s; },
      pintar(T, por) { es.forEach((g, j) => { if (fraca(j, T)) for (const p of g) por(p.x, p.y, escura(p.c, .6)); }); },
    };
  },

  cidade(d, px, i) {      // janelas que apagam e acendem e a luz vermelha no alto dos prédios
    const janelas = grupos(px, 0, c => c[0] >= 170 && c[1] >= 140 && lum(c) >= 150);
    const balizas = grupos(px, 0, c => c[0] >= 170 && c[1] <= 120 && c[2] <= 160).filter(g => g.length <= 4);
    const escuros = px.filter(p => lum(p.c) < 70), predio = escuros.length ? cores(escuros).fundo : [20, 20, 50];
    const tj = janelas.map((g, j) => ({P: 9 + 12 * h(i, j, 1), f: h(i, j, 2)})), tb = balizas.map((g, j) => ({P: 2.2 + 1.2 * h(i, j, 41), f: h(i, j, 42)}));
    const apagada = (j, T) => h(i, j, Math.floor(T / tj[j].P + tj[j].f)) < .14;
    const baixa = (j, T) => { const v = T / tb[j].P + tb[j].f; return v - Math.floor(v) >= .45; };
    return {
      n: janelas.length + balizas.length,
      chave: T => { let s = ''; janelas.forEach((g, j) => { s += apagada(j, T) ? '0' : '1'; }); s += '|'; balizas.forEach((g, j) => { s += baixa(j, T) ? '0' : '1'; }); return s; },
      pintar(T, por) {
        janelas.forEach((g, j) => { if (apagada(j, T)) for (const p of g) por(p.x, p.y, mistura(p.c, predio, .8)); });
        balizas.forEach((g, j) => { if (baixa(j, T)) for (const p of g) por(p.x, p.y, escura(p.c, .5)); });
      },
    };
  },

  caneta(d, px, i) {      // a ponta da caneta risca a tela da mesa digitalizadora: um traço, levanta, outro traço
    const [x0, y0, x1, y1] = d.caixa, w = x1 - x0, alt = y1 - y0, mapa = new Map(px.map(p => [p.x + ',' + p.y, p.c]));
    const ponta = [...px].sort((a, b) => lum(b.c) - lum(a.c))[0].c, S = 2.4 + .6 * h(i, 8), fase = h(i, 9);
    const onde = (k, f) => [x0 + Math.round(w * (h(i, k, 1) + (h(i, k, 3) - h(i, k, 1)) * f)), y0 + Math.round(alt * (h(i, k, 2) + (h(i, k, 4) - h(i, k, 2)) * f))];
    const agora = T => { const v = T / S + fase, k = Math.floor(v), f = (v - k) / .67; return f > 1 ? null : {k, f}; };
    return {
      n: px.length,
      chave: T => { const a = agora(T); return a ? onde(a.k, a.f).join(',') : '-'; },
      pintar(T, por) {
        const a = agora(T); if (!a) return;
        for (const df of [.16, .08]) if (a.f - df >= 0) { const [x, y] = onde(a.k, a.f - df); const c = mapa.get(x + ',' + y); if (c) por(x, y, clara(c, 1.3)); }
        const [x, y] = onde(a.k, a.f); por(x, y, ponta);
      },
    };
  },

  som(d, px, i) {         // o cone da caixa de som acende no tempo da música, com uma batida que falta de vez em quando
    const sel = px.filter(p => quente(p.c) && lum(p.c) >= 120), B = .75;
    const bate = T => { const v = T / B, b = Math.floor(v); return h(9000, b) < .75 && v - b < .2; };
    return {
      n: sel.length,
      chave: T => bate(T) ? 1 : 0,
      pintar(T, por) { if (bate(T)) for (const p of sel) por(p.x, p.y, clara(p.c, 1.12)); },
    };
  },

  bico(d, px, i) {        // o bico da impressora 3D vai e volta em cima da peça
    const [x0, y0, x1] = d.caixa, w = x1 - x0 - 1, quente_ = hex('fdec78'), brasa = hex('f99c41'), vel = 6;
    const pos = T => { const v = (T * vel / w + h(i, 11)) % 2; return x0 + Math.round((v < 1 ? v : 2 - v) * w); };
    return {
      n: px.length,
      chave: pos,
      pintar(T, por) { const x = pos(T); por(x, y0, brasa); por(x + 1, y0, brasa); por(x, y0 + 1, quente_); por(x + 1, y0 + 1, quente_); },
    };
  },

  bolhas(d, px, i) {      // uma bolha sobe no líquido do frasco e some
    const [x0, y0, x1, y1] = d.caixa, cor = hex('fdefd7'), P = 1.1, vida = .75;
    const agora = T => { const k = Math.floor(T / P), t = T - k * P; return t < vida ? {x: x0 + Math.floor(h(i, k, 1) * (x1 - x0 + 1)), y: y1 - Math.floor(t / vida * (y1 - y0 + 1))} : null; };
    return {
      n: px.length,
      chave: T => { const a = agora(T); return a ? a.x + ',' + a.y : '-'; },
      pintar(T, por) { const a = agora(T); if (a) por(a.x, a.y, cor); },
    };
  },

  vapor(d, px, i) {       // fiapos de vapor sobem da máquina de café, de lado a lado, e somem
    const [sx, sy] = d.fonte, [, y0] = d.caixa, c1 = hex('fdefd7'), c2 = hex('f9c6a2'), P = .55, vida = 2.2, sobe = sy - y0;
    const fiapos = T => {
      const s = [];
      for (let k = Math.floor((T - vida) / P) + 1; k <= Math.floor(T / P); k++) {
        if (h(i, k, 1) >= .7) continue;
        const t = (T - k * P) / vida; if (t < 0 || t >= .85) continue;
        s.push([sx - 1 + Math.floor(h(i, k, 2) * 3) + Math.round(Math.sin(t * 5 + h(i, k, 3) * 6)), sy - 1 - Math.floor(t * sobe), t < .45 ? c1 : c2]);
      }
      return s;
    };
    return {
      n: px.length,
      chave: T => fiapos(T).map(f => f[0] + ',' + f[1] + (f[2] === c1 ? 'a' : 'b')).join(';'),
      pintar(T, por) { for (const [x, y, c] of fiapos(T)) por(x, y, c); },
    };
  },

  poeira(d, px, i) {      // poeira no ar da sala vaga: quatro grãos que aparecem, sobem devagar e somem
    const [x0, y0, x1, y1] = d.caixa, forte = hex('f9c6a2'), fraca = hex('c8a474');
    const graos = T => {
      const s = [];
      for (let m = 0; m < 4; m++) {
        const C = 7 + 4 * h(i, m, 1), v = T / C + h(i, m, 2), n = Math.floor(v), t = v - n;
        if (t < .1 || t > .9) continue;
        s.push([Math.round(x0 + h(i, m, n + 10) * (x1 - x0) + Math.sin(t * 6.3) * 3), Math.round(y0 + 6 + h(i, m, n + 20) * (y1 - y0 - 6) - t * 6), t > .3 && t < .7 ? forte : fraca]);
      }
      return s;
    };
    return {
      n: px.length,
      chave: T => graos(T).map(g => g.join(',')).join(';'),
      pintar(T, por) { for (const [x, y, c] of graos(T)) por(x, y, c); },
    };
  },

  fogo(d, px, i) {        // velas: cada chama descansa e muda no seu tempo (baixa, alta ou pende), a faísca sobe, a parede acompanha
    const rampa = RAMPA_FOGO.map(hex), em = k => RAMPA_FOGO.indexOf(k), idx = c => { let m = -1, md = 1e9; rampa.forEach((r, j) => { const dd = dist2(r, c); if (dd < md) { md = dd; m = j; } }); return md <= 300 ? m : -1; };
    const mapa = new Map(px.map(p => [p.x + ',' + p.y, p.c])), pontas = d.pontas;
    const dona = p => pontas.findIndex(([tx, ty]) => p.x >= tx - 1 && p.x <= tx + 2 && p.y > ty && p.y <= ty + 3);
    const chamas = pontas.map(() => []), brilho = [];
    for (const p of px) {
      const j = idx(p.c); if (j < 0) continue;
      const t = dona(p);
      if (t >= 0) chamas[t].push({...p, j});
      else if (j <= em('d16936') && !pontas.some(([tx, ty]) => p.x === tx && p.y === ty) && pontas.some(([tx, ty]) => Math.hypot(p.x - tx, p.y - ty - 3) <= 9)) brilho.push(p);
    }
    const de = (j, k) => rampa[Math.max(0, Math.min(rampa.length - 1, j + k))];
    // o tempo de cada chama, em quadros de 1/12 s: uma mudança por ciclo de 7 ou 8 quadros, que dura 1 a 3 (0,08 a
    // 0,25 s) e começa a partir do 3º; entre duas mudanças ela descansa 3 a 11 quadros (0,25 a 0,92 s), como na pintura
    const ritmo = pontas.map((_, t) => ({C: 7 + Math.floor(h(i, t, 60) * 2), f: Math.floor(h(i, t, 61) * 96)}));
    const estado = (t, q) => {                                   // 0 descanso, 1 baixa, 2 alta, 3 pende à esquerda, 4 à direita
      const {C, f} = ritmo[t], v = q + f, k = Math.floor(v / C), u = v - k * C;
      const dura = 1 + Math.floor(h(i, t, k, 62) * 3), ini = 3 + Math.floor(h(i, t, k, 63) * (C - dura - 2));
      if (u < ini || u >= ini + dura) return 0;
      const r = h(i, t, k, 64); return r < .4 ? 1 : r < .7 ? 2 : r < .85 ? 3 : 4;
    };
    const quadro = T => Math.floor(T * QPS + 1e-6), estados = T => pontas.map((_, t) => estado(t, quadro(T)));
    const faisca = T => {                                        // rara: em 35% das janelas de 3 s
      const P = 3, k = Math.floor(T / P); if (h(i, k, 50) >= .35) return null;
      const ini = k * P + h(i, k, 51) * (P - 1), dur = .7 + .3 * h(i, k, 52), t = (T - ini) / dur; if (t < 0 || t >= 1) return null;
      const [tx, ty] = pontas[Math.floor(h(i, k, 53) * pontas.length)];
      return [tx + (t > .5 ? (h(i, k, 54) < .5 ? -1 : 1) : 0), ty - 2 - Math.floor(t * 5), rampa[em(t < .35 ? 'fdc35a' : t < .7 ? 'f99c41' : 'd16936')]];
    };
    return {
      n: chamas.reduce((s, c) => s + c.length, 0), estados, faisca,
      chave: T => estados(T).join('') + '|' + (faisca(T) || []).slice(0, 2).join(','),
      pintar(T, por) {
        const es = estados(T), soma = es.reduce((s, e) => s + (e === 1 ? -1 : e === 2 ? 1 : 0), 0);
        if (soma) for (const p of brilho) por(p.x, p.y, soma > 0 ? clara(p.c, 1 + .04 * soma) : escura(p.c, 1 + .04 * soma));
        es.forEach((e, t) => {
          if (!e) return;
          const [tx, ty] = pontas[t], tirar = () => { const c = mapa.get((tx - 1) + ',' + ty); if (c) por(tx, ty, c); };   // no lugar da ponta, o brilho ao lado dela
          if (e === 1) { for (const p of chamas[t]) por(p.x, p.y, de(p.j, p.y === ty + 1 ? -2 : -1)); tirar(); }           // baixa: perde a ponta e um degrau
          else if (e === 2) { for (const p of chamas[t]) if (p.j >= em('d16936')) por(p.x, p.y, de(p.j, 1)); por(tx, ty, rampa[em('fdc35a')]); por(tx, ty - 1, rampa[em('f99c41')]); }   // alta: um pixel a mais
          else { tirar(); por(tx + (e === 3 ? -1 : 1), ty, rampa[em('f99c41')]); }                                      // pende: a ponta vai para o lado
        });
        const f = faisca(T); if (f) por(f[0], f[1], f[2]);
      },
    };
  },
};

// ---------------------------------------------------------------- a tela
// Uma camada por pintura (z 1: logo acima dela, abaixo de mesas, bonecos e peças da frente) e uma camada pequena por
// efeito que fica em cima de uma peça da frente (z da peça mais 1). Nela só entram os pixels que são da peça: o brilho na
// parede atrás dela fica na camada da parede, senão passaria na frente de quem anda por trás da peça. Cada camada é um canvas na resolução da arte,
// mostrado em dobro como os outros (classe bm: o tema.js o redesenha inteiro quando muda a nitidez).
function instalar(o) {
  const doc = o.documento || raiz.document, mq = (o.matchMedia || raiz.matchMedia)?.('(prefers-reduced-motion: reduce)');
  if (o.semente) SEMENTE = o.semente | 0;
  const stats = {desenhos: 0, quadros: 0, porEfeito: {}};
  const luzes = EFEITOS.filter(d => d.tipo === 'luz').map(d => d.id);
  const ativos = [], camadas = [], prontas = {}, ocultos = new Set();
  let parado = !!mq?.matches, ultimo = -1;

  function canvas(arte, x0, y0, w, h, z, pai) {
    const vis = doc.createElement('canvas'), off = doc.createElement('canvas');
    off.width = w; off.height = h; vis.width = w; vis.height = h;
    vis.className = 'bm ambiente'; vis._src = off; vis._corte = null;
    const esq = (arte === 'ala' ? o.W0 : 0) + x0 * 2;
    Object.assign(vis.style, {position: 'absolute', left: esq + 'px', top: y0 * 2 + 'px', width: w * 2 + 'px', height: h * 2 + 'px', zIndex: String(z), pointerEvents: 'none'});
    const c = {arte, x0, y0, w, h, vis, off, g: off.getContext('2d'), sujo: []};
    if (pai === o.mundo && o.fundo && o.fundo.after) o.fundo.after(vis); else pai.appendChild(vis);
    camadas.push(c);
    return c;
  }
  function lerArte(img) {
    const c = doc.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight;
    const g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(img, 0, 0);
    return {w: c.width, h: c.height, d: g.getImageData(0, 0, c.width, c.height).data};
  }
  function montar(arte) {
    const img = o.arte[arte]; if (!img || prontas[arte]) return;
    const pecas = (o.frente && o.frente[arte]) || [], soltas = EFEITOS.filter(d => d.arte === arte && d.peca && o.pecas && o.pecas[d.peca]).map(d => o.pecas[d.peca].img);
    for (const i of [img, ...pecas.map(p => p[0]), ...soltas]) if (!(i.complete && i.naturalWidth)) { i.addEventListener('load', () => montar(arte), {once: true}); return; }
    const A = prontas[arte] = lerArte(img), F = pecas.map(([i, x, y]) => ({...lerArte(i), x, y}));
    const daFrente = (x, y) => F.some(f => { const fx = x - f.x, fy = y - f.y; return fx >= 0 && fy >= 0 && fx < f.w && fy < f.h && f.d[(fy * f.w + fx) * 4 + 3] > 0; });
    const base = canvas(arte, 0, 0, A.w, A.h, 1, arte === 'ala' ? o.ala : o.mundo);
    EFEITOS.forEach((d, i) => {
      if (d.arte !== arte || !TIPOS[d.tipo]) return;
      const [x0, y0, x1, y1] = d.caixa, w = x1 - x0 + 1, hh = y1 - y0 + 1, px = [], P = d.peca && o.pecas && o.pecas[d.peca];
      if (d.peca && !P) return;                                         // sem a peça não há o que acender
      const B = P ? lerArte(P.img) : A, [bx, by, bw, bh] = P ? P.caixa : [0, 0, A.w, A.h];      // de onde se leem os pixels: a pintura, ou o primeiro quadro da peça
      for (let y = Math.max(y0, by); y <= Math.min(y1, by + bh - 1); y++) for (let x = Math.max(x0, bx); x <= Math.min(x1, bx + bw - 1); x++) { const k = ((y - by) * B.w + x - bx) * 4; if (B.d[k + 3]) px.push({x, y, c: [B.d[k], B.d[k + 1], B.d[k + 2]]}); }
      const e = TIPOS[d.tipo](d, px, i + 1, {luzes});
      const a = {d, e, cam: base, x0, y0, w, h: hh, buf: base.g.createImageData(w, hh), k: null};
      if (d.z) {
        a.camF = canvas(arte, x0, y0, w, hh, d.z + 1, arte === 'ala' ? o.ala : o.mundo); a.bufF = a.camF.g.createImageData(w, hh);
        a.peca = new Uint8ClampedArray(w * hh); for (let y = 0; y < hh; y++) for (let x = 0; x < w; x++) a.peca[y * w + x] = d.solto || d.peca || daFrente(x0 + x, y0 + y) ? 1 : 0;
      }
      ativos.push(a);
      stats.porEfeito[d.id] = 0;
    });
    ultimo = -1;
  }
  function limpar() {
    for (const c of camadas) { c.g.clearRect(0, 0, c.w, c.h); c.vis.getContext('2d').clearRect(0, 0, c.vis.width, c.vis.height); }
    for (const a of ativos) a.k = null;
  }
  if (mq && mq.addEventListener) mq.addEventListener('change', () => { parado = mq.matches; if (parado) limpar(); ultimo = -1; });
  montar('estudio'); montar('ala');

  function avancar(T) {
    if (parado || doc.hidden) return;
    const q = Math.floor(T * QPS); if (q === ultimo) return; ultimo = q;
    const t = q / QPS;
    for (const a of ativos) {
      if (a.d.arte === 'ala' && o.ala && o.ala.hidden) continue;       // a ala só aparece em tela larga
      if (ocultos.has(a.d.id)) continue;
      const k = a.e.chave(t); if (k === a.k) continue;
      a.k = k;
      const dd = a.buf.data, df = a.bufF && a.bufF.data; dd.fill(0); if (df) df.fill(0);
      a.e.pintar(t, (x, y, c) => {
        const lx = x - a.x0, ly = y - a.y0; if (lx < 0 || ly < 0 || lx >= a.w || ly >= a.h) return;
        const n = ly * a.w + lx, j = n * 4, b = df && a.peca[n] ? df : dd; b[j] = c[0]; b[j + 1] = c[1]; b[j + 2] = c[2]; b[j + 3] = 255;
      });
      guardar(a);
      stats.desenhos++; stats.porEfeito[a.d.id]++;
    }
    levar();
  }
  function guardar(a) {      // do efeito para a camada dele (e para a da frente, se ele tem uma)
    for (const [cam, buf] of a.camF ? [[a.cam, a.buf], [a.camF, a.bufF]] : [[a.cam, a.buf]]) {
      cam.g.putImageData(buf, a.x0 - cam.x0, a.y0 - cam.y0);
      cam.sujo.push([a.x0 - cam.x0, a.y0 - cam.y0, a.w, a.h]);
    }
  }
  function levar() {         // das camadas para a tela, só o que mudou
    for (const c of camadas) {
      if (!c.sujo.length) continue;
      const g = c.vis.getContext('2d'), s = c.vis.width / c.w; g.imageSmoothingEnabled = false;
      for (const [x, y, w, h] of c.sujo) { g.clearRect(x * s, y * s, w * s, h * s); g.drawImage(c.off, x, y, w, h, x * s, y * s, w * s, h * s); }
      c.sujo.length = 0; stats.quadros++;
    }
  }
  // esconde ou mostra um efeito na hora: o brilho da porta de entrada só existe com ela fechada. Vale também
  // para um efeito que ainda não montou
  function mostrar(id, sim) {
    if (!!sim === !ocultos.has(id)) return;
    ultimo = -1;
    if (sim) { ocultos.delete(id); return; }
    ocultos.add(id);
    for (const a of ativos) if (a.d.id === id && a.k !== null) { a.k = null; a.buf.data.fill(0); if (a.bufF) a.bufF.data.fill(0); guardar(a); }
    levar();
  }
  const api = {avancar, mostrar, stats, camadas, get ligado() { return !parado; }, efeitos: () => ativos.map(a => a.d.id),
               piscando: T => ativos.filter(a => a.e.pisca && a.e.pisca(T)).map(a => a.d.id),      // as lâmpadas piscando em T
               chamas: (id, T) => { const a = ativos.find(x => x.d.id === id); return a && a.e.estados ? a.e.estados(T) : null; },
               nivel: (id, T) => { const a = ativos.find(x => x.d.id === id); return a && a.e.nivel ? a.e.nivel(T) : null; }};
  raiz.temaAmbiente = api;
  return api;
}

raiz.TemaAmbiente = {EFEITOS, QPS, RAMPA_FOGO, instalar, piscada, h: (...a) => h(...a), semente: s => { SEMENTE = s | 0; }};
})();

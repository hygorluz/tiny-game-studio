// Capturas do painel pelo DevTools (Chrome sem janela), feitas para a máquina carregada. Só o que o Node traz.
//
//   bin/estudio captura <trabalhos.json> <pasta de saída>
//   bin/estudio captura comparar <antes> <agora>        dois PNG, ou duas pastas (casa pelo nome do arquivo)
//
// O que ela garante: espera o Chrome abrir, com repetição, e diz quanto esperou; espera a página, as
// fontes, as imagens, a rede e o primeiro estado do painel; segura o relógio e os dados ao vivo (e a animação, se ela não
// parar em 3 s); e só aceita a foto quando duas seguidas saem iguais. Foto que não ficou parada sai como <nome>.instavel.png, com a saída 1.
//
// trabalhos.json é uma lista. Cada trabalho:
//   nome, url           obrigatórios; o arquivo é <nome>.png. A url que começa com / vale no painel da porta EMPRESA_PORTA (8765)
//   w, h, dpr           a janela (3440, 1440 e 1)
//   exemplo             false usa os dados do painel; sem ele, o estado de exemplo (exemplo.js), marcado na tela
//   espera              ms depois de abrir a página (2500)
//   antes, depois       JS a rodar na página, e os ms depois dele (900)
//   mouse               [{js: "[x, y]", tipo: "passar" ou clique, depois}]
//   ate                 JS que tem de dar verdadeiro antes da foto
//   clip, escala        [x, y, w, h] ou JS que o devolve; a escala do recorte
//   recortes            [{nome, clip, escala (2)}]; dois arquivos da lista com o mesmo nome: a captura recusa antes de abrir
//   quadros, passo      n fotos <nome>-q1.., avançando a cena com temaAvancar(passo) (com ?passo=1 na url);
//                       pular (segundos antes da 1ª), primeiroSemPasso, acao: [quadro, JS]
//   limite              s até desistir da página que não fica pronta ou da tela que não para (120)
//   movel               true: a tela se mexe de propósito; uma foto só, dita "não avaliada"
//   sonda, medir        false desliga a sonda (sonda.js); JS cujo valor entra no sonda.json como "medida"
import {spawn, spawnSync} from 'node:child_process';
import {readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync, readdirSync, statSync, existsSync} from 'node:fs';
import {loadavg, tmpdir} from 'node:os';
import {basename, dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {inflateSync} from 'node:zlib';
import {setTimeout as dormir} from 'node:timers/promises';

const AQUI = dirname(fileURLToPath(import.meta.url));
const CHROME = process.env.CAPTURA_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const ESPERA_CHROME = +(process.env.CAPTURA_ESPERA_CHROME || 60);   // s na 1ª tentativa; a 2ª espera o dobro, a 3ª o triplo
const PAINEL = `http://127.0.0.1:${process.env.EMPRESA_PORTA || 8765}`;
const TENTATIVAS = +(process.env.CAPTURA_TENTATIVAS || 3);
const ESPERA_TELA = +(process.env.CAPTURA_ESPERA_TELA || 120);      // s para a página ficar pronta, e para a foto parar
const carga = () => +loadavg()[0].toFixed(0);
const desde = t0 => +((Date.now() - t0) / 1000).toFixed(1);

// ---------------------------------------------------------------- comparar, pixel a pixel
function lerPng(buf) {
  if (buf.readUInt32BE(0) !== 0x89504e47) throw new Error('não é PNG');
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20), canais = {0: 1, 2: 3, 4: 2, 6: 4}[buf[25]];
  if (buf[24] !== 8 || !canais || buf[28]) throw new Error('PNG fora do formato da captura (8 bits, sem paleta nem entrelaçado)');
  const partes = [];
  for (let i = 8; i < buf.length;) { const n = buf.readUInt32BE(i); if (buf.toString('latin1', i + 4, i + 8) === 'IDAT') partes.push(buf.subarray(i + 8, i + 8 + n)); i += n + 12; }
  const cru = inflateSync(Buffer.concat(partes)), linha = w * canais, px = Buffer.alloc(linha * h);
  for (let y = 0; y < h; y++) {
    const filtro = cru[y * (linha + 1)], de = y * (linha + 1) + 1, para = y * linha;
    for (let x = 0; x < linha; x++) {
      const a = x >= canais ? px[para + x - canais] : 0, b = y ? px[para + x - linha] : 0, c = x >= canais && y ? px[para + x - linha - canais] : 0;
      let soma = 0;
      if (filtro === 1) soma = a; else if (filtro === 2) soma = b; else if (filtro === 3) soma = (a + b) >> 1;
      else if (filtro === 4) { const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c); soma = pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
      px[para + x] = cru[de + x] + soma;
    }
  }
  return {w, h, canais, px};
}
const cor = (p, i) => { const q = i * p.canais; return p.canais < 3 ? [p.px[q], p.px[q], p.px[q], p.canais === 2 ? p.px[q + 1] : 255] : [p.px[q], p.px[q + 1], p.px[q + 2], p.canais === 4 ? p.px[q + 3] : 255]; };
// {pixels, total, caixa: [x, y, w, h]}, ou {tamanho: 'LxA contra LxA'} quando nem o tamanho é o mesmo
function diferenca(bufA, bufB) {
  const a = lerPng(bufA), b = lerPng(bufB);
  if (a.w !== b.w || a.h !== b.h) return {tamanho: `${a.w}x${a.h} contra ${b.w}x${b.h}`};
  let pixels = 0, x0 = a.w, y0 = a.h, x1 = -1, y1 = -1;
  for (let i = 0; i < a.w * a.h; i++) { const p = cor(a, i), q = cor(b, i);
    if (p[0] !== q[0] || p[1] !== q[1] || p[2] !== q[2] || p[3] !== q[3]) { const x = i % a.w, y = (i - x) / a.w; pixels++; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
  return {pixels, total: a.w * a.h, caixa: pixels ? [x0, y0, x1 - x0 + 1, y1 - y0 + 1] : null};
}
const dizer = d => d.tamanho ? `tamanhos diferentes: ${d.tamanho}` : `${d.pixels} de ${d.total} pixels, na caixa x ${d.caixa[0]}, y ${d.caixa[1]}, ${d.caixa[2]}x${d.caixa[3]}`;

function comparar(antes, agora) {
  for (const p of [antes, agora]) if (!existsSync(p)) { console.error(`captura comparar: ${p} não existe`); return 2; }
  const pasta = p => statSync(p).isDirectory(), fotos = p => readdirSync(p).filter(f => f.endsWith('.png') && !f.endsWith('.instavel.png')).sort();
  if (pasta(antes) !== pasta(agora)) { console.error('captura comparar: dois arquivos ou duas pastas'); return 2; }
  let pares = [['', antes, agora]], sos = [];
  if (pasta(antes)) { const A = fotos(antes), B = fotos(agora);
    pares = A.filter(f => B.includes(f)).map(f => [f + ': ', join(antes, f), join(agora, f)]);
    sos = [...A.filter(f => !B.includes(f)).map(f => `${f}: só em ${antes}`), ...B.filter(f => !A.includes(f)).map(f => `${f}: só em ${agora}`)]; }
  if (!pares.length) { console.error('captura comparar: não avaliado, nenhum par de fotos com o mesmo nome'); return 2; }
  let iguais = 0;
  for (const [rotulo, a, b] of pares) {
    const A = readFileSync(a), B = readFileSync(b), d = A.equals(B) ? {pixels: 0} : diferenca(A, B);
    if (d.pixels === 0) { iguais++; console.log(`${rotulo}iguais`); } else console.log(`${rotulo}DIFERENTES, ${dizer(d)}`);
  }
  for (const s of sos) console.log(s);
  console.log(`${iguais} de ${pares.length} pares iguais${sos.length ? `, ${sos.length} foto(s) sem par` : ''}`);
  return iguais === pares.length && !sos.length ? 0 : 1;
}

// ---------------------------------------------------------------- o Chrome
let chrome = null, perfil = '', guarda = null;
const saiu = c => c.exitCode !== null || c.signalCode !== null;
function apagarPerfil() { if (perfil) try { rmSync(perfil, {recursive: true, force: true, maxRetries: 5, retryDelay: 200}); } catch {} perfil = ''; }
// O Chrome são vários processos, e fechar o principal não basta: com a máquina carregada um auxiliar fica para trás,
// sem pai. Todos levam na linha de comando a pasta de perfil, que é só desta captura: é por ela que se acham,
// nunca pelo nome do aplicativo. O [-] é para o padrão não achar a linha de quem o procura.
const doPerfil = () => `[-]-user-data-dir=.*/${basename(perfil)}( |$)`;
function matarSobras() { if (perfil) for (let i = 0; i < 50 && spawnSync('pkill', ['-9', '-f', doPerfil()]).status === 0; i++) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100); }
// Se esta captura morre sem poder limpar (SIGKILL), quem limpa é a guarda: um sh à parte, que espera o cano dela fechar.
const GUARDA = 'read _; n=0; while [ $n -lt 50 ] && pkill -9 -f "$1"; do n=$((n+1)); sleep 0.1; done; rm -rf -- "${2:?}"';
function porGuarda() { guarda = spawn('/bin/sh', ['-c', GUARDA, 'guarda-da-captura', doPerfil(), perfil], {detached: true, stdio: ['pipe', 'ignore', 'ignore']}); guarda.on('error', () => {}); guarda.stdin.on('error', () => {}); guarda.unref(); guarda.stdin.unref(); }
// fecha só o Chrome que esta captura abriu: pede ao principal, pelo pid, espera 5 s e força; depois, o que sobrou dele
async function fechar() {
  const c = chrome; chrome = null;
  if (c?.pid && !saiu(c)) { c.kill('SIGTERM'); for (let i = 0; i < 50 && !saiu(c); i++) await dormir(100); if (!saiu(c)) { c.kill('SIGKILL'); for (let i = 0; i < 50 && !saiu(c); i++) await dormir(100); } }
  c?.stderr?.destroy(); c?.unref();      // um filho do Chrome que segure o cano não prende este processo
  matarSobras(); apagarPerfil(); guarda?.stdin.destroy(); guarda = null;
}
for (const [sinal, codigo] of [['SIGTERM', 143], ['SIGINT', 130], ['SIGHUP', 129]])
  process.on(sinal, () => { if (chrome && !saiu(chrome)) chrome.kill('SIGKILL'); matarSobras(); apagarPerfil(); process.exit(codigo); });

// O perfil é descartável e não guarda senha: o Chrome não toca nas chaves do Mac nem no cofre do Linux. Sem isto, com outra
// pasta pessoal, ele abre na tela "Não foi possível encontrar as chaves para armazenar 'Chrome'".
const SEM_CHAVES = ['--use-mock-keychain', '--password-store=basic'];
async function abrirChrome() {
  const inicio = Date.now();
  for (let n = 1; n <= TENTATIVAS; n++) {
    const t0 = Date.now(), limite = ESPERA_CHROME * n;
    perfil = mkdtempSync(join(tmpdir(), 'captura-chrome-')); porGuarda();
    const c = chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + perfil, '--no-first-run', '--no-default-browser-check',
      '--hide-scrollbars', '--force-color-profile=srgb', '--disable-gpu', ...SEM_CHAVES, 'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
    let dito = '', url = '', falha = '';
    c.on('error', e => { falha = e.message; });
    c.stderr.on('data', d => { if (url) return; dito += d; url = /DevTools listening on (ws:\S+)\s/.exec(dito)?.[1] || ''; });
    while (!url && !falha && !saiu(c) && desde(t0) < limite) await dormir(100);
    if (url) { console.log(`chrome pid ${c.pid}: DevTools em ${desde(t0)} s (tentativa ${n} de ${TENTATIVAS}, carga ${carga()})`); return url; }
    if (falha) { await fechar(); throw new Error(`o Chrome não abre: ${falha}`); }
    console.log(`tentativa ${n} de ${TENTATIVAS}: ${saiu(c) ? 'o Chrome saiu sem abrir o DevTools' : 'nada do DevTools'} em ${desde(t0)} s (carga ${carga()})`);
    await fechar();
  }
  throw new Error(`o Chrome não abriu o DevTools: ${TENTATIVAS} tentativas, ${desde(inicio)} s ao todo, carga ${carga()}`);
}

async function ligar(url) {
  const ws = new WebSocket(url), pend = new Map(), ouvintes = new Set(); let seq = 0;
  await new Promise((ok, erro) => { ws.onopen = ok; ws.onerror = () => erro(new Error('o DevTools recusou a conexão')); });
  ws.onmessage = ev => { const m = JSON.parse(ev.data), p = m.id && pend.get(m.id); if (p) { pend.delete(m.id); clearTimeout(p.relogio); m.error ? p.erro(new Error(m.error.message)) : p.ok(m.result); } else for (const o of ouvintes) o(m); };
  const cdp = (method, params = {}, sessionId) => new Promise((ok, erro) => {
    if (ws.readyState !== WebSocket.OPEN) return erro(new Error('o Chrome caiu'));
    const id = ++seq, relogio = setTimeout(() => { pend.delete(id); erro(new Error(`${method} sem resposta em ${ESPERA_TELA} s (carga ${carga()})`)); }, ESPERA_TELA * 1000);
    pend.set(id, {ok, erro, relogio}); ws.send(JSON.stringify({id, method, params, sessionId})); });
  ws.onclose = () => { for (const p of pend.values()) { clearTimeout(p.relogio); p.erro(new Error('o Chrome caiu')); } pend.clear(); };
  return {cdp, ouvintes, ws};
}

// ---------------------------------------------------------------- dentro da página
// O relógio (setInterval) e os dados ao vivo (EventSource) esperam enquanto se fotografa: sem isso o "há 5 s" do topo
// muda entre duas fotos e a tela nunca fica parada. O desenho (requestAnimationFrame) continua. Se em SEGURA_EM s a
// tela ainda se mexe (as luzes da cena, com ?parado=1), congelar() para também o tempo da animação: a página segue
// desenhando, sempre no mesmo instante. Antes disso não, para uma transição não ficar presa no meio.
const SEGURA_EM = 3;
const SEGURAR = `(() => {
  const c = window.__captura = {parada: false, presas: [], abertas: 0, chegaram: 0, gelo: null, css: []};
  c.congelar = () => { c.gelo = performance.now(); c.css = document.getAnimations().filter(a => a.playState === 'running'); for (const a of c.css) a.pause(); };
  c.soltar = () => { c.parada = false; c.gelo = null; for (const a of c.css.splice(0)) a.play(); for (const f of c.presas.splice(0)) f(); };
  const RAF = window.requestAnimationFrame; window.requestAnimationFrame = f => RAF.call(window, t => f(c.gelo === null ? t : Math.min(t, c.gelo)));
  const SI = window.setInterval; window.setInterval = (f, ...r) => SI(typeof f === 'function' ? (...a) => { if (!c.parada) f(...a); } : f, ...r);
  const ES = window.EventSource; if (!ES) return;
  window.EventSource = class EventSource extends ES { constructor(...a) { super(...a); c.abertas++; } };
  const AE = ES.prototype.addEventListener;
  ES.prototype.addEventListener = function (tipo, f, o) { return AE.call(this, tipo, typeof f !== 'function' ? f : ev => {
    const faz = () => { f.call(this, ev); c.chegaram++; }; c.parada ? c.presas.push(faz) : faz(); }, o); };
})()`;
const FALTA = `(() => { const c = window.__captura || {}, f = [];
  if (document.readyState !== 'complete') f.push('a página carregar');
  if (document.fonts.status === 'loading') f.push('as fontes');
  if ([...document.images].some(i => !i.complete && i.loading !== 'lazy')) f.push('as imagens');
  if (c.abertas && !c.chegaram) f.push('o primeiro estado do painel');
  return f; })()`;
const FONTES = `document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'error').map(f => f.family))`;
const QUADRO = `new Promise(ok => { const t = setTimeout(ok, 5000); requestAnimationFrame(() => requestAnimationFrame(() => { clearTimeout(t); ok(); })); })`;

async function capturar({cdp, ouvintes}, t, saida) {
  const {targetId} = await cdp('Target.createTarget', {url: 'about:blank'});
  const {sessionId} = await cdp('Target.attachToTarget', {targetId, flatten: true});
  const S = (m, p) => cdp(m, p, sessionId), erros = [], fotos = {}, noAr = new Map(), instavel = nome => `${saida}/${nome}.instavel.png`;
  // Um pedido acabou quando o Chrome diz (loadingFinished) ou quando chegaram todos os bytes que a resposta prometeu: com
  // `Cache-Control: no-store`, que o painel manda, ele não diz nada enquanto a página não lê o corpo. Corpo
  // comprimido fica com o aviso do Chrome: o tamanho prometido é o do comprimido, e os bytes contados são os já abertos.
  const prometido = r => { const h = Object.fromEntries(Object.entries(r.headers).map(([k, v]) => [k.toLowerCase(), v])); return h['content-encoding'] ? NaN : parseInt(h['content-length'], 10); };
  const ouvir = m => { if (m.sessionId !== sessionId) return; const p = m.params, pedido = noAr.get(p?.requestId);
    if (m.method === 'Network.requestWillBeSent' && p.type !== 'EventSource') noAr.set(p.requestId, {url: p.request.url, chegou: 0, total: NaN});
    if (m.method === 'Network.responseReceived' && pedido) pedido.total = prometido(p.response);
    if (m.method === 'Network.dataReceived' && pedido && (pedido.chegou += p.dataLength) >= pedido.total) noAr.delete(p.requestId);
    if (m.method === 'Runtime.exceptionThrown') erros.push('exceção: ' + (p.exceptionDetails.exception?.description || p.exceptionDetails.text).slice(0, 200));
    if (m.method === 'Runtime.consoleAPICalled' && p.type === 'error') erros.push('console: ' + p.args.map(a => a.value || a.description || '').join(' ').slice(0, 200));
    if (m.method === 'Network.loadingFailed' && !p.canceled) erros.push(`rede: ${p.errorText} ${pedido?.url || ''}`.trim());
    if (m.method === 'Network.responseReceived' && p.response.status >= 400) erros.push('rede ' + p.response.status + ': ' + p.response.url);
    if (m.method === 'Network.loadingFinished' || m.method === 'Network.loadingFailed') noAr.delete(p.requestId); };
  const ev = async js => { const x = await S('Runtime.evaluate', {expression: js, returnByValue: true, awaitPromise: true}); if (x.exceptionDetails) erros.push('eval: ' + (x.exceptionDetails.exception?.description || x.exceptionDetails.text)); return x.result?.value; };
  const fotografar = async p => Buffer.from((await S('Page.captureScreenshot', p)).data, 'base64');
  // a foto de uma rodada antiga não passa por nova
  const limpar = nome => { for (const a of [`${saida}/${nome}.png`, instavel(nome)]) rmSync(a, {force: true}); };
  // pronta: nada falta em duas olhadas seguidas (o primeiro desenho costuma pedir mais uma leva de imagens)
  const pronta = async ate => {
    const t0 = Date.now(); let limpas = 0, falta = [];
    while (limpas < 2) {
      falta = [...(await ev(FALTA) || ['a página responder']), ...(noAr.size ? [`${noAr.size} pedido(s) de rede`] : [])];
      if (ate && !falta.length && !await ev(`!!(${ate})`)) falta.push(`"${ate}"`);
      limpas = falta.length ? 0 : limpas + 1;
      if (falta.length && desde(t0) > (t.limite || ESPERA_TELA)) { writeFileSync(instavel(t.nome), await fotografar({format: 'png'})); throw new Error(`a página não ficou pronta em ${desde(t0)} s (carga ${carga()}): falta ${falta.join(', ')}`); }
      await dormir(300);
    }
    const semFonte = await ev(FONTES); if (semFonte?.length) throw new Error('fonte que não carregou: ' + semFonte.join(', '));
  };
  const foto = async (nome, clip, escala) => {
    const p = {format: 'png', captureBeyondViewport: false}, arq = `${saida}/${nome}.png`, t0 = Date.now(); let n = 0, dif = null;
    if (clip) p.clip = {x: clip[0], y: clip[1], width: clip[2], height: clip[3], scale: escala || 1};
    const tirar = async () => { await ev(QUADRO); n++; return fotografar(p); };
    limpar(nome);
    let antes = await tirar();
    if (t.movel) { writeFileSync(arq, antes); fotos[nome] = {estavel: null, fotos: 1, carga: carga()}; return; }
    for (;;) {
      await dormir(250);
      const agora = await tirar();
      if (agora.equals(antes)) { writeFileSync(arq, agora); fotos[nome] = {estavel: true, congelada: gelada, fotos: n, segundos: desde(t0), carga: carga()}; return; }
      dif = diferenca(antes, agora); antes = agora;
      if (!gelada && n >= 4 && desde(t0) > SEGURA_EM) { gelada = true; await ev('window.__captura.congelar()'); antes = await tirar(); continue; }
      if (n >= 6 && desde(t0) > (t.limite || ESPERA_TELA)) break;
    }
    writeFileSync(instavel(nome), antes);
    fotos[nome] = {estavel: false, fotos: n, segundos: desde(t0), carga: carga(), mudou: dizer(dif)};
  };
  const medidas = {}; let falha = '', gelada = false;
  ouvintes.add(ouvir); limpar(t.nome);
  try {
    await S('Page.enable'); await S('Runtime.enable'); await S('Network.enable');
    await S('Emulation.setDeviceMetricsOverride', {width: t.w || 3440, height: t.h || 1440, deviceScaleFactor: t.dpr || 1, mobile: false});
    await S('Page.addScriptToEvaluateOnNewDocument', {source: SEGURAR});
    if (t.exemplo !== false) await S('Page.addScriptToEvaluateOnNewDocument', {source: readFileSync(join(AQUI, 'exemplo.js'), 'utf8')});
    const url = t.url.startsWith('/') ? PAINEL + t.url : t.url, aberta = await S('Page.navigate', {url});
    if (aberta.errorText) throw new Error(`a página não abriu: ${url} (${aberta.errorText})`);
    await dormir(t.espera || 2500); await pronta();
    if (t.antes) { await ev(t.antes); await dormir(t.depois || 900); }
    for (const c of t.mouse || []) { const pt = await ev(c.js); if (!pt) { erros.push('mouse: ponto não achado ' + c.js.slice(0, 60)); continue; }
      const [x, y] = pt; await S('Input.dispatchMouseEvent', {type: 'mouseMoved', x, y});
      if (c.tipo !== 'passar') for (const type of ['mousePressed', 'mouseReleased']) await S('Input.dispatchMouseEvent', {type, x, y, button: 'left', clickCount: 1});
      await dormir(c.depois || 900); }
    await dormir(300); await pronta(t.ate);
    await ev('window.__captura.parada = true');
    const recorte = async c => typeof c === 'string' ? ev(c) : c, clip = await recorte(t.clip);
    if (t.pular) await ev(`temaAvancar(${t.pular})`);
    if (t.quadros) for (let i = 1; i <= t.quadros; i++) { if (t.acao && i === t.acao[0]) await ev(t.acao[1]);
      if (i > 1 || !t.primeiroSemPasso) await ev(`temaAvancar(${t.passo || 1 / 60})`); await dormir(150); await foto(`${t.nome}-q${i}`, clip, t.escala); }
    else await foto(t.nome, clip, t.escala);
    for (const x of t.recortes || []) await foto(x.nome, await recorte(x.clip), x.escala || 2);
    await ev('window.__captura.soltar()');
    if (t.sonda !== false) Object.assign(medidas, await ev(readFileSync(join(AQUI, 'sonda.js'), 'utf8')));
    if (t.medir) medidas.medida = await ev(t.medir);
  } catch (e) { falha = e.message; }
  ouvintes.delete(ouvir); cdp('Target.closeTarget', {targetId}).catch(() => {});
  return {...medidas, fotos, ...(falha ? {falha} : {}), erros: [...(medidas.erros || []), ...erros]};
}

// Os nomes que se repetem, com o dono de cada um: a última foto gravada apagaria as outras. Maiúscula e
// minúscula contam como iguais, porque no disco do Mac também são. Dois trabalhos nunca têm o mesmo nome, nem quando só
// tiram quadros: ele é a chave do trabalho no sonda.json.
function repetidas(trabalhos) {
  const donos = new Map(), por = (nome, dono) => { const k = String(nome).normalize().toLowerCase(); donos.set(k, [...(donos.get(k) || []), {nome, dono}]); };
  for (const t of trabalhos) {
    por(t.nome, t.quadros ? 'trabalho, só quadros' : 'trabalho');
    for (let i = 1; i <= (t.quadros || 0); i++) por(`${t.nome}-q${i}`, `quadro de ${t.nome}`);
    for (const x of t.recortes || []) por(x.nome, `recorte de ${t.nome}`);
  }
  const bate = v => v.filter(d => d.dono !== 'trabalho, só quadros').length > 1 || v.filter(d => d.dono.startsWith('trabalho')).length > 1;
  return [...donos.values()].filter(bate).map(v => `"${v[0].nome}" (${v.map(d => d.dono).join(', ')})`);
}

async function principal(arqTrabalhos, saida) {
  const trabalhos = JSON.parse(readFileSync(arqTrabalhos, 'utf8'));
  const ruim = !Array.isArray(trabalhos) || !trabalhos.length || trabalhos.find(t => !t.nome || !t.url);
  if (ruim) { console.error('captura: trabalhos.json é uma lista com pelo menos um trabalho, cada um com nome e url'); return 2; }
  const iguais = repetidas(trabalhos);
  if (iguais.length) { console.error(`captura: nada foi fotografado, porque fotos com o mesmo nome gravam o mesmo arquivo. Dê um nome a cada uma: ${iguais.join('; ')}`); return 2; }
  mkdirSync(saida, {recursive: true}); rmSync(join(saida, 'sonda.json'), {force: true});
  const devtools = await ligar(await abrirChrome()), relato = {};
  for (const t of trabalhos) {
    const r = relato[t.nome] = await capturar(devtools, t, saida);
    for (const [nome, f] of Object.entries(r.fotos)) console.log(`${nome}: ` + (f.estavel ? `${f.fotos} fotos, as 2 últimas iguais${f.congelada ? ', com a animação congelada' : ''}, ${f.segundos} s, carga ${f.carga}`
      : f.estavel === null ? `não avaliada (movel), 1 foto, carga ${f.carga}`
        : `REPROVADA, a tela não parou em ${f.fotos} fotos e ${f.segundos} s: ${f.mudou}`));
    if (r.falha) console.log(`${t.nome}: REPROVADA, ${r.falha}`);
    if (r.erros.length) console.log('ERROS', t.nome, r.erros);
  }
  writeFileSync(join(saida, 'sonda.json'), JSON.stringify(relato, null, 1));
  const rs = Object.values(relato), todas = rs.flatMap(r => Object.values(r.fotos)), boas = todas.filter(f => f.estavel).length;
  const reprovados = rs.filter(r => r.falha || Object.values(r.fotos).some(f => f.estavel === false)).length;
  console.log(`${rs.length} trabalhos, ${boas} de ${todas.length} fotos paradas, ${reprovados} trabalho(s) reprovado(s), ${rs.filter(r => r.erros.length).length} com erro na sonda`);
  devtools.ws.close();
  return reprovados ? 1 : 0;
}

const [a, b, c] = process.argv.slice(2);
if (a === 'comparar' && b && c) process.exitCode = comparar(b, c);
else if (!a || !b || a === 'comparar') { console.error('uso: bin/estudio captura <trabalhos.json> <pasta de saída>\n     bin/estudio captura comparar <antes> <agora>'); process.exitCode = 2; }
else {
  try { process.exitCode = await principal(a, b); } catch (e) { console.error('captura: ' + e.message); process.exitCode = 1; }
  await fechar();
  setTimeout(() => process.exit(), 2000).unref();      // nada do Chrome segura a saída
}

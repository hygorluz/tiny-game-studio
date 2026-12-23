// A sonda da captura: texto cortado, rótulo fora da cena ou por cima de outro, imagem quebrada, faixa sobre a cena.
(() => {
  const r = e => e.getBoundingClientRect(), vis = e => e && !e.hidden && e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden';
  const o = {erros: []};
  const cena = document.getElementById('cena'), quadro = document.getElementById('quadro'), times = document.getElementById('times'), mundo = document.getElementById('mundo');
  if (!vis(cena)) return {semCena: true, erros: []};
  const q = r(quadro), c = r(cena), m = r(mundo);
  o.cena = [c.left, c.top, c.width, c.height].map(Math.round); o.quadro = [q.left, q.top, q.width, q.height].map(Math.round); o.mundo = [m.left, m.top, m.width, m.height].map(v => +v.toFixed(2));
  o.liso = mundo.classList.contains('liso'); o.reduzido = quadro.classList.contains('reduzido');
  if (times && vis(times)) { const t = r(times); o.times = [t.left, t.top, t.width, t.height].map(v => +v.toFixed(1)); o.timesDentroDaCena = cena.contains(times);
    const pecas = [...times.children].map(r);
    o.faixasSobreACena = pecas.filter(p => p.bottom > q.top + .5 && p.top < q.bottom - .5 && p.right > q.left && p.left < q.right).length;
    o.faixasSobreOCena = pecas.filter(p => p.bottom > c.top + .5 && p.top < c.bottom - .5).length;
    o.folgaAteACena = +(c.top - Math.max(...pecas.map(p => p.bottom))).toFixed(1);
    for (const e of times.querySelectorAll('b, small, em')) if (vis(e) && e.scrollWidth > e.clientWidth + 1) o.erros.push('texto cortado na faixa: ' + e.textContent.slice(0, 40));
    for (const e of times.children) if (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1) o.erros.push('faixa com conteúdo maior que a caixa: ' + e.textContent.slice(0, 30) + ' ' + e.scrollWidth + 'x' + e.scrollHeight + ' em ' + e.clientWidth + 'x' + e.clientHeight);
    o.pecas = pecas.map(p => [p.left, p.top, p.width, p.height].map(v => +v.toFixed(1)));
  }
  const rots = [...document.querySelectorAll('#rotulos .zona, #rotulos .cracha, #rotulos .fala, #rotulos .placa-sub')].filter(e => vis(e) && e.style.visibility !== 'hidden').map(e => ({e, b: r(e), t: e.textContent.trim().slice(0, 30), placa: e.classList.contains('zona')}));
  o.rotulos = rots.length; o.sobrepostos = []; o.colados = [];
  for (let i = 0; i < rots.length; i++) for (let j = i + 1; j < rots.length; j++) { const A = rots[i], B = rots[j], a = A.b, b = B.b;
    const dx = Math.min(a.right, b.right) - Math.max(a.left, b.left), dy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (dx > .5 && dy > .5) o.sobrepostos.push(A.t + ' x ' + B.t);
    else if (A.placa !== B.placa && dx > -4 && dy > -4) o.colados.push(A.t + ' ~ ' + B.t + ' (' + Math.round(Math.max(-dx, -dy)) + ' px)'); }
  const cab = document.querySelector('#lente:not([hidden]) .cab-time'); o.lente = cab ? cab.textContent.replace('voltar ao estúdio inteiro', '').trim() : '';
  o.lenteNomes = [...document.querySelectorAll('#lente:not([hidden]) [data-func] .nome, #lente:not([hidden]) [data-func] b')].map(e => e.textContent);
  o.camera = mundo.style.transform;
  o.zonas = [...document.querySelectorAll('#rotulos .zona')].filter(vis).length;
  o.zonasEscondidas = [...document.querySelectorAll('#rotulos .zona')].filter(e => e.style.visibility === 'hidden').map(e => e.textContent);
  for (const e of document.querySelectorAll('#rotulos .zona, #rotulos .cracha, #rotulos .fala')) { if (!vis(e) || e.style.visibility === 'hidden') continue; const b = r(e);
    if (b.left < q.left - 1 || b.right > q.right + 1 || b.top < q.top - 1 || b.bottom > q.bottom + 1) o.erros.push('rótulo fora da cena: ' + e.textContent.slice(0, 30)); }
  for (const i of document.images) if (vis(i) && i.complete && !i.naturalWidth) o.erros.push('imagem quebrada: ' + i.src);
  const de = document.documentElement; if (de.scrollWidth > de.clientWidth + 1 || de.scrollHeight > de.clientHeight + 1) o.erros.push('a página rola: ' + de.scrollWidth + 'x' + de.scrollHeight);
  if (cena.scrollHeight > cena.clientHeight + 1 || cena.scrollWidth > cena.clientWidth + 1) o.erros.push('a cena rola');
  return o;
})()

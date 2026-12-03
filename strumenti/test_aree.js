// Nessun percorso attorno al Cimitero Monumentale deve passarci dentro.
// Nasce da un giro vero di Vladimir: il navigatore lo mandava fra le tombe.
// Prima della correzione: 4 percorsi su 12. La prova gira anche con le strade
// di servizio non penalizzate, per controllare che sia l'area a tenere fuori.
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');
const DIR = '/home/claude/bici-torino', PORT = 8733;
const AREE = JSON.parse(fs.readFileSync(path.join(DIR, 'aree-torino.json'), 'utf8'));
const POLI = AREE.find(x => x.g.name === 'Cimitero Monumentale').p;
function dentro(p, poly) {
  let [y, x] = p, inside = false;
  for (let i = 0; i < poly.length; i++) {
    const [y1, x1] = poly[i], [y2, x2] = poly[(i + 1) % poly.length];
    if ((y1 > y) !== (y2 > y)) {
      const xx = x1 + (y - y1) / (y2 - y1) * (x2 - x1);
      if (x < xx) inside = !inside;
    }
  }
  return inside;
}
// corona di punti intorno al cimitero, a ~350 m dal bordo
const lats = POLI.map(p => p[0]), lons = POLI.map(p => p[1]);
const c = [(Math.min(...lats)+Math.max(...lats))/2, (Math.min(...lons)+Math.max(...lons))/2];
const RLAT = (Math.max(...lats)-Math.min(...lats))/2 + 0.0032;
const RLON = (Math.max(...lons)-Math.min(...lons))/2 + 0.0045;
const CORONA = [];
for (let k = 0; k < 12; k++) {
  const a = k / 12 * 2 * Math.PI;
  CORONA.push([+(c[0] + RLAT*Math.cos(a)).toFixed(6), +(c[1] + RLON*Math.sin(a)).toFixed(6)]);
}
const COPPIE = [];
for (let i = 0; i < 12; i++) COPPIE.push([CORONA[i], CORONA[(i + 6) % 12]]);

function wrap(body) {
  return `<!doctype html><html><head><meta charset="utf8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;font:14px system-ui,sans-serif}[hidden]{display:none!important}</style>
</head><body>${body}</body></html>`;
}
(async () => {
  const esiti = {};
  for (const quale of ['grafo.b64.txt']) {
   for (const serv of [true, false]) {
    const server = http.createServer((req, res) => {
      let p = req.url.split('?')[0].replace(/^\//, '') || 'index.html';
      if (p === 'index.html') {
        res.writeHead(200, {'Content-Type': 'text/html;charset=utf-8'});
        return res.end(wrap(fs.readFileSync(path.join(DIR, 'index.html'), 'utf8')));
      }
      const f = path.join(DIR, p);
      if (!fs.existsSync(f)) { res.writeHead(404); return res.end('no'); }
      res.writeHead(200, {'Content-Type': 'text/plain;charset=utf-8'});
      res.end(fs.readFileSync(f));
    });
    await new Promise(r => server.listen(PORT, r));
    const browser = await chromium.launch();
    const page = await (await browser.newContext({viewport: {width: 390, height: 844}})).newPage();
    await page.goto(`http://127.0.0.1:${PORT}/`, {waitUntil: 'load'});
    await page.waitForFunction(() => typeof S !== 'undefined' && S.G, null, {timeout: 90000});
    if (!serv) await page.evaluate(() => {
      const m = ~(F.SERV_PRIVATO | F.SERV_INTERNO);
      for (let i = 0; i < S.G.eFlag.length; i++) S.G.eFlag[i] &= m;
    });
    let dentroN = 0, fatti = 0;
    for (const [A, B] of COPPIE) {
      const r = await page.evaluate(({A, B}) => {
        S.prefs.profile = 'fast';
        S.from = {lat: A[0], lon: A[1]};
        S.to = {lat: B[0], lon: B[1], name: 'arrivo'};
        computeRoute();
        if (!S.route) return null;
        return {pts: S.route.pts, dist: Math.round(S.route.dist)};
      }, {A, B});
      if (!r) continue;
      fatti++;
      if (r.pts.some(p => dentro(p, POLI))) dentroN++;
    }
    const k = `strade di servizio ${serv ? 'penalizzate' : 'neutre'}`;
    esiti[k] = `${dentroN} su ${fatti} passano dentro`;
    console.log(`  ${k}: ${esiti[k]}`);
    await browser.close();
    await new Promise(r => server.close(r));
   }
  }
  const brutti = Object.values(esiti).filter(v => !v.startsWith('0 su'));
  console.log(brutti.length
    ? `\n${brutti.length} CONTROLLI FALLITI: qualche percorso passa dentro il cimitero`
    : '\nTUTTI I CONTROLLI OK: nessun percorso passa dentro il cimitero');
  process.exit(brutti.length ? 1 : 0);
})();

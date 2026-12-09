// Simula un giro col GPS finto: la mappa deve inseguire il puntino, il
// ricalcolo fuori rotta non deve ne' spostare la vista altrove ne' far
// uscire dalla navigazione. Nasce da un giro vero: la vista si "resettava".
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');
const DIR = __dirname, PORT = 8751;

function wrap(b) {
  return `<!doctype html><html><head><meta charset="utf8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>:root{color-scheme:light}body{margin:0;font:14px system-ui,sans-serif}
[hidden]{display:none!important}</style></head><body>${b}</body></html>`;
}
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

(async () => {
  await new Promise(r => server.listen(PORT, r));
  const browser = await chromium.launch();
  const page = await (await browser.newContext({viewport: {width: 390, height: 844}})).newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${PORT}/`, {waitUntil: 'load'});
  await page.waitForFunction(() => typeof S !== 'undefined' && S.G, null, {timeout: 90000});

  let fails = 0;
  const check = (c, m, x) => { console.log((c ? 'ok       ' : 'FALLITO  ') + m + (x ? '  [' + x + ']' : '')); if (!c) fails++; };

  // GPS finto: al posto di watchPosition, una funzione che chiamo io
  await page.evaluate(() => {
    // dtSec: quanti secondi sono passati dalla lettura precedente. Serve perche'
    // l'app scarta i salti impossibili: camminando sul percorso a tappe larghe
    // bisogna dire che il tempo e' passato davvero.
    window.__finto = (lat, lon, acc, speed, dtSec) => {
      if (S.gps) S.gps.ts = Date.now() - (dtSec == null ? 20 : dtSec) * 1000;
      onPos({coords: {latitude: lat, longitude: lon, accuracy: acc == null ? 8 : acc,
                      speed: speed == null ? 4 : speed, heading: null}});
    };
    S.gpsState = 'on';
  });

  // percorso vero: Piazza Castello -> Parco del Valentino
  const r0 = await page.evaluate(() => {
    S.from = {lat: 45.0703, lon: 7.6855};
    S.to = {lat: 45.0540, lon: 7.6870, name: 'Valentino'};
    computeRoute();
    return S.route ? {n: S.route.pts.length, dist: Math.round(S.route.dist)} : null;
  });
  check(!!r0, 'percorso di prova calcolato', r0 && (r0.dist / 1000).toFixed(2) + ' km');

  await page.evaluate(() => { startNav(); });

  // 1. la vista insegue il puntino lungo il percorso
  const seg = await page.evaluate(() => {
    const out = [];
    const pts = S.route.pts;
    for (let i = 0; i < pts.length; i += Math.ceil(pts.length / 12)) {
      window.__finto(pts[i][0], pts[i][1]);
      out.push({
        dLat: Math.abs(S.view.lat - pts[i][0]) * 111132,
        dLon: Math.abs(S.view.lon - pts[i][1]) * 78700,
        navOn: S.navOn, follow: S.follow, mpp: +S.view.mpp.toFixed(2),
        idx: S.navIdx,
      });
    }
    return out;
  });
  const lontano = seg.filter(x => x.dLat > 5 || x.dLon > 5).length;
  check(lontano === 0, 'la vista resta sul puntino lungo tutto il percorso', `${seg.length} tappe, ${lontano} fuori`);
  check(seg.every(x => x.navOn), 'la navigazione non si interrompe');
  check(seg.every(x => x.mpp <= 0.6), 'lo zoom resta quello di navigazione', 'max ' + Math.max(...seg.map(x => x.mpp)));
  check(seg[seg.length - 1].idx > seg[0].idx, 'avanza lungo il percorso', `da ${seg[0].idx} a ${seg[seg.length-1].idx}`);

  // 2. fuori rotta: 300 m di lato, poi il tempo passa -> ricalcolo
  const fuori = await page.evaluate(async () => {
    const p = S.route.pts[Math.floor(S.route.pts.length / 3)];
    const lat = p[0] + 0.0027, lon = p[1] + 0.0027;   // ~300 m di lato
    const primaId = S.route;
    S.gpsScartati = 0;
    // 300 s: un salto del genere e' plausibile solo se e' passato molto tempo
    window.__finto(lat, lon, 8, 4, 300);
    S.navIdx = Math.floor(S.route.pts.length / 3);   // come se fossimo arrivati li'
    window.__finto(lat, lon, 8, 4, 5);
    const subito = {fuoriRotta: S.fuoriRotta, navOn: S.navOn, stessoPercorso: S.route === primaId};
    // finge che siano passati 13 s fuori rotta
    S.offRouteSince = Date.now() - 13000;
    window.__finto(lat + 0.00001, lon, 8, 4, 5);
    return {subito, dopo: {
      navOn: S.navOn, follow: S.follow, mpp: +S.view.mpp.toFixed(2),
      nuovoPercorso: S.route !== primaId,
      dLat: Math.abs(S.view.lat - lat) * 111132,
      dLon: Math.abs(S.view.lon - lon) * 78700,
      foglio: document.getElementById('sheet').innerHTML.includes('Avvia'),
      fuoriRotta: S.fuoriRotta,
      distanzaDaRotta: (() => {
        const ml = mlon(S.gps.lat); let m = Infinity;
        for (const q of S.route.pts)
          m = Math.min(m, Math.hypot((q[1]-S.gps.lon)*ml, (q[0]-S.gps.lat)*MLAT));
        return Math.round(m);
      })(),
      soglia: Math.round(Math.max(45, Math.min(120, (S.gps.acc || 20) * 1.5))),
    }};
  });
  check(fuori.subito.fuoriRotta > 100, 'si accorge di essere fuori rotta', fuori.subito.fuoriRotta + ' m');
  check(fuori.dopo.nuovoPercorso, 'dopo 12 s ricalcola il percorso');
  check(fuori.dopo.navOn, 'la navigazione resta attiva dopo il ricalcolo');
  check(fuori.dopo.follow, 'continua a inseguire il puntino dopo il ricalcolo');
  check(fuori.dopo.dLat < 3 && fuori.dopo.dLon < 3, 'la vista non salta altrove',
        `${Math.round(fuori.dopo.dLat)} m, ${Math.round(fuori.dopo.dLon)} m`);
  check(fuori.dopo.mpp <= 0.6, 'lo zoom non si allarga sul percorso intero', fuori.dopo.mpp);
  check(!fuori.dopo.foglio, 'non ricompare il pulsante Avvia');
  console.log(`         (dopo il ricalcolo: ${fuori.dopo.distanzaDaRotta} m dal percorso nuovo, soglia ${fuori.dopo.soglia} m)`);
  check(fuori.dopo.fuoriRotta === 0, 'torna in rotta sul percorso nuovo');

  // 3. una lettura GPS impossibile non sposta la vista
  const salto = await page.evaluate(() => {
    const prima = {lat: S.view.lat, lon: S.view.lon};
    S.gpsScartati = 0;
    window.__finto(45.2000, 7.9000, 1500, 0, 1);  // 15 km in un secondo, molto imprecisa
    const dopo = {lat: S.view.lat, lon: S.view.lon};
    return Math.round(Math.hypot((dopo.lon - prima.lon) * 78700, (dopo.lat - prima.lat) * 111132));
  });
  check(salto < 50, 'una lettura GPS impossibile viene scartata', salto + ' m di spostamento');

  // ...ma se insiste, la accetta
  const insiste = await page.evaluate(() => {
    for (let i = 0; i < 3; i++) window.__finto(45.1000, 7.7200, 20, 0, 1);
    return Math.round(Math.hypot((S.view.lon - 7.7200) * 78700, (S.view.lat - 45.1000) * 111132));
  });
  check(insiste < 50, 'se il salto si ripete, la posizione nuova viene accettata', insiste + ' m');

  // 4. un tocco sulla mappa stacca la vista, che si riaggancia da sola
  const tocco = await page.evaluate(() => {
    S.follow = false; S.riaggancia = Date.now() - 1;   // come dopo un tocco, 8 s dopo
    S.gpsScartati = 0;
    const p = S.route.pts[2];
    window.__finto(p[0], p[1], 8, 4, 600);
    return {follow: S.follow, dLat: Math.abs(S.view.lat - p[0]) * 111132,
            scartati: S.gpsScartati};
  });
  check(tocco.follow && tocco.dLat < 5, 'dopo un tocco la vista si riaggancia da sola',
        `follow ${tocco.follow}, ${Math.round(tocco.dLat)} m`);

  // 5. il pulsante Ricalcola esiste durante la navigazione
  const bottone = await page.evaluate(() => !!document.getElementById('shRicalc'));
  check(bottone, 'c\'e\' il pulsante Ricalcola nel foglio di navigazione');

  // 6. contromano: consentito, ma non gratis. Da Strada di Settimo 7 a
  //    Salita Garove 24 il percorso passava 599 m contromano, 284 dei quali
  //    sul controviale sbagliato di Piazza Sofia.
  const contro = await page.evaluate(() => {
    const G = S.G;
    S.navOn = false;
    S.from = {lat: 45.0960518, lon: 7.7181499, name: 'Strada di Settimo 7'};
    S.to = {lat: 45.0877349, lon: 7.6683351, name: 'Salita Garove 24'};
    computeRoute();
    const rt = S.route;
    let m = 0, sofia = 0, sofiaRotaie = 0, corsi = 0;
    for (let i = 0; i < rt.edges.length; i++) {
      const e = rt.edges[i], fl = G.eFlag[e], avanti = rt.nodes[i] === G.eA[e];
      const no = (fl & F.ONEWAY_FW) ? !avanti : (fl & F.ONEWAY_BW) ? avanti : false;
      if (no) { m += G.eLen[e];
        if (fl & F.MAIN_ROAD) corsi += G.eLen[e];
        if (G.nameOf(G.eName[e]) === 'Piazza Sofia') sofia += G.eLen[e]; }
      if (G.nameOf(G.eName[e]) === 'Piazza Sofia' && (fl & (F.TRAM_LIVE | F.TRAM_DEAD)))
        sofiaRotaie += G.eLen[e];
    }
    // il controviale di destra: lato nord-ovest rispetto all'asse della piazza
    let destraArchi = 0, destraConRotaie = 0;
    const ASSE = Math.PI / 4, cx = 45.094555, cy = 7.71641;
    for (let e = 0; e < G.nE; e++) {
      if (G.nameOf(G.eName[e]) !== 'Piazza Sofia') continue;
      const o = G.ePts[e], k = G.ePtN[e];
      const la = G.pLat[o + (k >> 1)], lo = G.pLon[o + (k >> 1)];
      const x = (lo - cy) * 78700, y = (la - cx) * 111132;
      const perp = -x * Math.sin(ASSE) + y * Math.cos(ASSE);
      if (perp < 25) continue;                 // non e' il lato di destra
      destraArchi++;
      if (G.eFlag[e] & (F.TRAM_LIVE | F.TRAM_DEAD)) destraConRotaie++;
    }
    return {m: Math.round(m), corsi: Math.round(corsi), sofia: Math.round(sofia), sofiaRotaie: Math.round(sofiaRotaie),
            dist: Math.round(rt.dist), destraArchi, destraConRotaie,
            destraPulita: destraArchi > 4 && destraConRotaie === 0};
  });
  // Sulle vie di quartiere qualche metro contromano e' quello che si fa
  // davvero in bici; su una strada di scorrimento no, mai.
  check(contro.corsi === 0, 'niente contromano sulle strade di scorrimento',
        contro.corsi + ' m');
  check(contro.m < 80, 'poco contromano anche sulle vie minori',
        contro.m + ' m su ' + contro.dist);
  check(contro.sofia === 0, 'a Piazza Sofia prende il controviale giusto', contro.sofia + ' m contromano');
  // Vladimir ha confermato il 2026-12-04 che il controviale di destra della
  // piazza e' pulito: nessuna rotaia per tutta la lunghezza.
  check(contro.sofiaRotaie === 0, 'a Piazza Sofia il percorso non tocca rotaie',
        contro.sofiaRotaie + ' m accanto a rotaie');
  check(contro.destraPulita, 'il controviale di destra e\' senza rotaie nei dati',
        contro.destraConRotaie + ' archi con rotaie su ' + contro.destraArchi);

  // 7. Stando esattamente sulla linea del percorso non si deve mai risultare
  //    fuori rotta, nemmeno in mezzo a un rettilineo lungo. Nasce da un giro
  //    vero: su un percorso breve l'app dava "fuori percorso" tre volte,
  //    perche' misurava la distanza dai vertici e fra due vertici ci possono
  //    essere oltre 300 m.
  const linea = await page.evaluate(() => {
    const prova = (A, B) => {
      S.navOn = false;
      S.from = {lat: A[0], lon: A[1]}; S.to = {lat: B[0], lon: B[1], name: 'x'};
      computeRoute();
      if (!S.route) return null;
      const pts = S.route.pts, ml = mlon(A[0]);
      // il punto di partenza del finto GPS: in mezzo al percorso
      window.__finto(pts[0][0], pts[0][1], 8, 4, 600);
      startNav();
      let allarmi = 0, maxD = 0, salti = 0, passi = 0;
      for (let i = 0; i + 1 < pts.length; i++) {
        const a = pts[i], b = pts[i + 1];
        const len = Math.hypot((b[1]-a[1])*ml, (b[0]-a[0])*MLAT);
        if (len > 90) salti++;
        // mi metto a meta' del segmento, esattamente sulla linea
        const q = [(a[0]+b[0])/2, (a[1]+b[1])/2];
        window.__finto(q[0], q[1], 8, 4, 120);
        passi++;
        if (S.fuoriRotta) { allarmi++; maxD = Math.max(maxD, S.fuoriRotta); }
      }
      const r = {allarmi, maxD, salti, passi, dist: Math.round(S.route.dist)};
      stopNav();
      return r;
    };
    return {
      breve: prova([45.0703, 7.6855], [45.0680, 7.6920]),
      lungo: prova([45.0703, 7.6855], [45.0210, 7.6260]),
      giro:  prova([45.0960518, 7.7181499], [45.0877349, 7.6683351]),
    };
  });
  for (const k in linea) {
    const r = linea[k];
    check(r && r.allarmi === 0,
      `sulla linea del percorso (${k}) non risulta mai fuori rotta`,
      r ? `${r.passi} punti, ${r.salti} rettilinei oltre 90 m, ${r.allarmi} allarmi` +
          (r.maxD ? `, fino a ${r.maxD} m` : '') : 'nessun percorso');
  }

  // 8. Il puntino non deve finire sotto il foglio in fondo allo schermo.
  const ancora = await page.evaluate(() => {
    S.from = {lat: 45.0703, lon: 7.6855}; S.to = {lat: 45.0540, lon: 7.6870, name: 'x'};
    computeRoute();
    window.__finto(45.0703, 7.6855, 8, 4, 600);
    startNav();
    const misura = () => {
      const hf = document.getElementById('sheet').getBoundingClientRect().height;
      return {y: H * S.anchorY, cimaFoglio: H - hf, H, hf: Math.round(hf)};
    };
    const normale = misura();
    // con l'avviso di fuori rotta il foglio cresce
    S.fuoriRotta = 180; showNavSheet({acc: 100, cur: S.route.steps[0], hill: null, rest: 1000});
    const conAvviso = misura();
    S.fuoriRotta = 0;
    return {normale, conAvviso};
  });
  for (const [eti, m] of [['foglio normale', ancora.normale], ['foglio con avviso', ancora.conAvviso]])
    check(m.y < m.cimaFoglio - 20,
      `il puntino resta sopra il foglio (${eti})`,
      `puntino a ${Math.round(m.y)} px, foglio alto ${m.hf} px e comincia a ${Math.round(m.cimaFoglio)} px`);

  // 9. La valvola sui sensi unici: di norma il contromano si evita, ma se
  //    evitarlo costasse piu' della soglia dell'utente si passa comunque e
  //    lo si dice. Con la soglia a zero la valvola deve scattare sempre che
  //    il percorso libero sia piu' rapido.
  const valvola = await page.evaluate(() => {
    const A = {lat: 45.0960518, lon: 7.7181499}, B = {lat: 45.0877349, lon: 7.6683351};
    S.navOn = false;
    const conSoglia = (tol) => {
      S.prefs.tol = tol;
      S.from = {lat: A.lat, lon: A.lon}; S.to = {lat: B.lat, lon: B.lon, name: 'x'};
      computeRoute();
      return {m: Math.round(metriContromano(S.route).m),
              tempo: Math.round(S.route.time), dist: Math.round(S.route.dist),
              nota: S.routeContro ? S.routeContro.costo : 'nessuna',
              why: S.routeWhy};
    };
    const normale = conSoglia(10);
    const stretta = conSoglia(0);
    S.prefs.tol = 10;
    return {normale, stretta};
  });
  check(valvola.normale.m === 0, 'con la soglia normale il percorso non va contromano',
        `${valvola.normale.m} m, ${valvola.normale.dist} m totali`);
  check(valvola.stretta.m > 0 && valvola.stretta.tempo <= valvola.normale.tempo,
        'con soglia zero cede e passa contromano, ma piu rapido',
        `${valvola.stretta.m} m contromano, ${valvola.stretta.tempo} s contro ${valvola.normale.tempo} s`);
  check(valvola.stretta.nota !== 'nessuna' && /contromano/.test(valvola.stretta.why || ''),
        'quando cede, lo dice nel riepilogo',
        String(valvola.stretta.why).slice(0, 80));

  const real = errors.filter(e => !/fonts\.googleapis|ERR_|Failed to load/.test(e));
  check(real.length === 0, 'nessun errore di script', real.slice(0, 2).join(' | '));

  await browser.close(); server.close();
  console.log(fails ? `\n${fails} CONTROLLI FALLITI` : '\nTUTTI I CONTROLLI OK');
  process.exit(fails ? 1 : 0);
})();

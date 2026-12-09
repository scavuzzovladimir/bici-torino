// Ricerca delle attivita': per nome ("Museo Egizio") e per genere ("poste",
// "supermercato"), senza dover sapere il numero civico. Le vie non devono
// perdere il loro posto quando si cerca un indirizzo.
const { chromium } = require('playwright');
const http = require('http'); const fs = require('fs'); const path = require('path');
const DIR = __dirname, PORT = 8795;
function wrap(b){return `<!doctype html><html><head><meta charset="utf8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0;font:14px system-ui,sans-serif}[hidden]{display:none!important}</style></head><body>${b}</body></html>`;}
const server = http.createServer((req,res)=>{
  let p = req.url.split('?')[0].replace(/^\//,'') || 'index.html';
  if (p==='index.html'){res.writeHead(200,{'Content-Type':'text/html;charset=utf-8'});
    return res.end(wrap(fs.readFileSync(path.join(DIR,'index.html'),'utf8')));}
  // le attivita' vere non stanno nel repository: per la prova si usa il file di prova
  if (p === 'attivita.b64.txt') p = 'prova/attivita.b64.txt';
  const f = path.join(DIR,p);
  if(!fs.existsSync(f)){res.writeHead(404);return res.end('no');}
  res.writeHead(200,{'Content-Type':'text/plain;charset=utf-8'});res.end(fs.readFileSync(f));
});
let fails = 0;
const check = (c, m, x) => { console.log((c ? 'ok       ' : 'FALLITO  ') + m + (x ? `  [${x}]` : '')); if (!c) fails++; };

(async()=>{
  await new Promise(r=>server.listen(PORT,r));
  const browser = await chromium.launch();
  const page = await (await browser.newContext({viewport:{width:390,height:844}})).newPage();
  const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${PORT}/`,{waitUntil:'load'});
  await page.waitForFunction(()=>typeof S!=='undefined'&&S.G,null,{timeout:90000});
  await page.waitForFunction(()=>S.att,null,{timeout:90000});
  await page.waitForFunction(()=>S.civici,null,{timeout:90000});

  const n = await page.evaluate(() => S.att.n);
  check(n === 18, 'le attivita di prova si caricano', n + ' caricate');

  // la ricerca parte dal centro di Torino, come se fossi li'
  const cerca = (q) => page.evaluate(({q}) => {
    S.gps = null; S.view.lat = 45.0700; S.view.lon = 7.6860;
    const vie = searchPlaces(q);
    const {num} = splitQuery(q);
    const indirizzo = !!num || PREFIX.test(normName(q));
    const att = cercaAttivita(q, indirizzo ? 3 : 8);
    for (const v of vie) v.score += 40;
    if (indirizzo) for (const a of att) a.score -= 700;
    return [...vie, ...att].sort((a,b)=>b.score-a.score).slice(0,9)
      .map(r => ({nome: r.name, att: !!r.att,
                  cat: r.att ? CAT_ATT[r.cat] ? CAT_ATT[r.cat].n : '?' : null,
                  d: r.att ? Math.round(r.dist) : null}));
  }, {q});

  const prove = [
    ['museo egizio', 'Museo Egizio', true, 'il nome esatto di un posto'],
    ['egizio', 'Museo Egizio', true, 'una parola del nome'],
    ['poste', 'Poste Italiane', true, 'il genere: ufficio postale'],
    ['cinema', null, true, 'il genere: cinema'],
    ['supermercato', 'Carrefour Market', true, 'il genere, con un nome che non lo contiene'],
    ['farmacia', 'Farmacia Boniscontro', true, 'la farmacia piu vicina'],
    ['ospedale', 'Ospedale Mauriziano', true, 'il genere: ospedale'],
    ['biblioteca', 'Biblioteca Nazionale Universitaria di Torino', true, 'il genere: biblioteca'],
    ['negozio bici', 'Bike Lab', true, 'il genere: negozio di bici'],
  ];
  for (const [q, atteso, deveEssereAtt, eti] of prove) {
    const r = await cerca(q);
    const primo = r[0];
    const ok = primo && primo.att === deveEssereAtt && (!atteso || primo.nome === atteso);
    check(ok, `"${q}" -> ${eti}`,
      primo ? `${primo.nome}${primo.cat ? ' ('+primo.cat+')' : ' [via]'}${primo.d != null ? ', '+primo.d+' m' : ''}` : 'nessun risultato');
  }

  // le due Poste: deve venire prima la vicina
  const poste = (await cerca('poste')).filter(x => x.nome === 'Poste Italiane');
  check(poste.length === 2 && poste[0].d < poste[1].d,
    'fra due posti con lo stesso nome viene prima il piu vicino',
    poste.map(x => x.d + ' m').join(' poi '));

  // i cinema: entrambi, il piu vicino per primo
  const cine = (await cerca('cinema')).filter(x => x.cat === 'Cinema');
  check(cine.length === 2 && cine[0].nome === 'Cinema Massimo',
    'cercando "cinema" escono tutti i cinema, dal piu vicino',
    cine.map(x => `${x.nome} ${x.d} m`).join(' | '));

  // una via non deve essere scavalcata da un locale omonimo
  const gari = await cerca('garibaldi');
  check(gari[0] && !gari[0].att, 'una via batte un locale con lo stesso nome',
    gari.slice(0,2).map(x => x.nome + (x.att ? ' [attivita]' : ' [via]')).join(' poi '));

  // indirizzo con civico: le attivita' non devono intralciare
  const civ = await cerca('strada di settimo 7');
  check(civ[0] && !civ[0].att, 'un indirizzo con civico resta una via',
    civ[0] ? civ[0].nome : 'nessuno');
  const viaRoma = await cerca('via roma');
  check(viaRoma[0] && !viaRoma[0].att, 'scrivendo "via" vengono prima le vie',
    viaRoma[0] ? viaRoma[0].nome : 'nessuno');

  // l'app senza il file delle attivita' deve funzionare comunque
  const senza = await page.evaluate(() => {
    const salva = S.att; S.att = null;
    const vie = searchPlaces('garibaldi').length;
    const att = cercaAttivita('cinema').length;
    S.att = salva;
    return {vie, att};
  });
  check(senza.vie > 0 && senza.att === 0,
    'senza il file delle attivita la ricerca delle vie funziona comunque',
    senza.vie + ' vie, ' + senza.att + ' attivita');

  const real = errors.filter(e => !/fonts\.googleapis|ERR_|Failed to load/.test(e));
  check(real.length === 0, 'nessun errore di script', real.slice(0,2).join(' | '));

  await browser.close(); server.close();
  console.log(fails ? `\n${fails} CONTROLLI FALLITI` : '\nTUTTI I CONTROLLI OK');
  process.exit(fails ? 1 : 0);
})();

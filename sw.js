// Tiene l'app e i suoi dati sul telefono, cosi' funziona anche senza campo.
// I file dei dati non cambiano mai: si servono dalla cache senza chiedere.
// La pagina invece si prova prima dalla rete, per ricevere gli aggiornamenti.
const CACHE = 'bici-torino-v13';
const FILES = ['./', './index.html', './manifest.json', './icon.svg',
               './dem.b64.txt', './grafo.b64.txt', './civici.b64.txt',
               './attivita.b64.txt'];

self.addEventListener('install', ev => {
  ev.waitUntil((async () => {
    const c = await caches.open(CACHE);
    // uno alla volta: se un file manca, gli altri si salvano comunque
    await Promise.all(FILES.map(f => c.add(new Request(f, {cache: 'reload'})).catch(() => {})));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', ev => {
  ev.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', ev => {
  const req = ev.request;
  if (req.method !== 'GET') return;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== location.origin) return;

  // dati: prima la cache, sono immutabili
  if (/\.b64\.txt$/.test(url.pathname)) {
    ev.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const resp = await fetch(req);
      if (resp.ok) (await caches.open(CACHE)).put(req, resp.clone());
      return resp;
    })());
    return;
  }

  // pagina e resto: prima la rete, in mancanza la copia salvata
  ev.respondWith((async () => {
    try {
      const resp = await fetch(req);
      if (resp.ok) (await caches.open(CACHE)).put(req, resp.clone());
      return resp;
    } catch (e) {
      return (await caches.match(req)) || (await caches.match('./index.html')) ||
             new Response('Non disponibile offline', {status: 503});
    }
  })());
});

// Quanto e' pronto per l'uso offline: lo chiede la pagina.
self.addEventListener('message', async ev => {
  if (ev.data !== 'stato') return;
  const c = await caches.open(CACHE);
  const presenti = (await Promise.all(FILES.map(async f => !!(await c.match(f))))).filter(Boolean).length;
  ev.source?.postMessage({tipo: 'stato', presenti, totale: FILES.length});
});

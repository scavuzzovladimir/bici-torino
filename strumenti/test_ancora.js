// Il puntino non deve mai finire sotto il foglio in fondo allo schermo, su
// nessun formato di telefono e con nessuna altezza del foglio. Nasce da un
// giro vero: con l'avviso di fuori rotta il puntino spariva 21 px sotto.
const { chromium } = require('playwright');
const http = require('http'); const fs = require('fs'); const path = require('path');
const DIR = '/home/claude/bici-torino', PORT = 8793;
function wrap(b){return `<!doctype html><html><head><meta charset="utf8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0;font:14px system-ui,sans-serif}[hidden]{display:none!important}</style></head><body>${b}</body></html>`;}
const server = http.createServer((req,res)=>{
  let p = req.url.split('?')[0].replace(/^\//,'') || 'index.html';
  if (p==='index.html'){res.writeHead(200,{'Content-Type':'text/html;charset=utf-8'});
    return res.end(wrap(fs.readFileSync(path.join(DIR,'index.html'),'utf8')));}
  const f = path.join(DIR,p);
  if(!fs.existsSync(f)){res.writeHead(404);return res.end('no');}
  res.writeHead(200,{'Content-Type':'text/plain;charset=utf-8'});res.end(fs.readFileSync(f));
});
let fails = 0;
(async()=>{
  await new Promise(r=>server.listen(PORT,r));
  const browser = await chromium.launch();
  for (const vp of [{width:390,height:844,n:'telefono alto'},{width:360,height:640,n:'telefono piccolo'},{width:412,height:915,n:'android grande'}]) {
    const page = await (await browser.newContext({viewport:{width:vp.width,height:vp.height}})).newPage();
    await page.goto(`http://127.0.0.1:${PORT}/`,{waitUntil:'load'});
    await page.waitForFunction(()=>typeof S!=='undefined'&&S.G,null,{timeout:90000});
    const r = await page.evaluate(() => {
      S.from = {lat: 45.0703, lon: 7.6855}; S.to = {lat: 45.0540, lon: 7.6870, name: 'x'};
      computeRoute();
      onPos({coords:{latitude:45.0703, longitude:7.6855, accuracy:8, speed:4, heading:null}});
      startNav();
      const prova = (eti, html) => {
        if (html) openSheet(html);
        const hf = document.getElementById('sheet').getBoundingClientRect().height;
        return {eti, y: Math.round(H*S.anchorY), cima: Math.round(H-hf), hf: Math.round(hf),
                anchor: +S.anchorY.toFixed(3), H};
      };
      const out = [];
      out.push(prova('foglio di navigazione', null));
      S.fuoriRotta = 200;
      showNavSheet({acc:100, cur:S.route.steps[0], hill:{at:400,grade:7,len:200,hard:true}, rest:1000});
      out.push(prova('con avviso + salita', null));
      out.push(prova('foglio enorme', '<div style="height:3000px">tanto testo</div>'));
      S.fuoriRotta = 0;
      return out;
    });
    console.log(`\n=== ${vp.n} ${vp.width}x${vp.height} ===`);
    for (const x of r) {
      const buono = x.y < x.cima - 20;
      if (!buono) fails++;
      const ok = buono ? 'ok      ' : 'COPERTO ';
      console.log(`  ${ok} ${x.eti.padEnd(24)} puntino ${String(x.y).padStart(4)} px, foglio da ${String(x.cima).padStart(4)} px (alto ${x.hf}), ancora ${x.anchor}`);
    }
    await page.close();
  }
  await browser.close(); server.close();
  console.log(fails ? `\n${fails} CONTROLLI FALLITI` : '\nTUTTI I CONTROLLI OK');
  process.exit(fails ? 1 : 0);
})();

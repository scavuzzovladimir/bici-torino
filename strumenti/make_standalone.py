#!/usr/bin/env python3
"""Prepara la cartella 'pages/': la stessa app, ma come sito autonomo.

Serve per metterla su un indirizzo HTTPS (GitHub Pages o simili), dove il
browser concede il GPS: dentro una pagina pubblicata su claude.ai le API di
posizione sono bloccate, quindi la navigazione in tempo reale funziona solo qui.
"""
import os, shutil, json, re

SRC = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SRC, 'pages')
os.makedirs(OUT, exist_ok=True)

body = open(os.path.join(SRC, 'index.html'), encoding='utf-8').read()

# Lo scheletro che su claude.ai viene aggiunto in automatico, qui va scritto.
head_extra = '''<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,maximum-scale=1">
<meta name="theme-color" content="#0b8d7d" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d1316" media="(prefers-color-scheme: dark)">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="manifest" href="manifest.json">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<style>
  :root { color-scheme: light;
    padding-top: env(safe-area-inset-top, 0px);
    padding-bottom: env(safe-area-inset-bottom, 0px); }
  body { margin: 0; font: 14px system-ui, sans-serif; }
  img { max-width: 100%; }
  [hidden] { display: none !important; }
</style>
</head>
<body>
'''
tail = '\n</body>\n</html>\n'

open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(head_extra + body + tail)

manifest = {
    "name": "Bici Torino",
    "short_name": "Bici Torino",
    "description": "Navigatore per la bici a Torino: ciclabili, dislivelli e binari del tram.",
    "start_url": "./index.html",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#eef1f3",
    "theme_color": "#0b8d7d",
    "icons": [{"src": "icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}],
}
json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w'), indent=2, ensure_ascii=False)

icon = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192">
  <rect width="192" height="192" rx="40" fill="#0b8d7d"/>
  <g fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="56" cy="124" r="28"/>
    <circle cx="136" cy="124" r="28"/>
    <path d="M56 124 L84 72 L120 72 M84 72 L104 124 L136 124 M104 124 L130 76"/>
    <path d="M74 62 h22"/>
  </g>
  <path d="M26 158 h140" stroke="#ffd166" stroke-width="7" stroke-linecap="round" opacity=".9"/>
  <path d="M26 170 h140" stroke="#ffd166" stroke-width="7" stroke-linecap="round" opacity=".9"/>
</svg>'''
open(os.path.join(OUT, 'icon.svg'), 'w', encoding='utf-8').write(icon)

for f in ('dem.b64.txt', 'grafo.b64.txt', 'civici.b64.txt', 'attivita.b64.txt', 'sw.js'):
    src = os.path.join(SRC, f)
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(OUT, f))

readme = '''# Bici Torino

Navigatore per la bici a Torino. Tiene conto di piste ciclabili, dislivelli,
binari del tram, pavé e sterrato.

## Come metterlo online (serve per il GPS)

Il GPS funziona solo su un indirizzo **https**. Un file aperto dal telefono
(`file://`) non basta: i browser non danno la posizione a una pagina locale.

Con GitHub Pages, gratis:

1. Crea un repository su github.com (anche privato non va: per Pages gratuito
   serve pubblico, oppure un account Pro).
2. Carica i file di questa cartella nella radice del repository.
3. Settings → Pages → Source: "Deploy from a branch", branch `main`, cartella `/`.
4. Dopo un minuto l'indirizzo è `https://<utente>.github.io/<repository>/`.
5. Aprilo dal telefono, concedi la posizione e aggiungilo alla schermata Home
   ("Aggiungi a schermata Home" dal menu di Chrome): si apre a tutto schermo.

## I file

- `index.html` — l'app (nessuna libreria esterna, nessuna richiesta di rete)
- `grafo.bin` — la rete stradale di Torino, già classificata
- `dem.bin` — le quote del terreno
- `manifest.json`, `icon.svg` — per l'installazione sulla schermata Home

## Aggiornare i dati

I dati vengono da OpenStreetMap. Per rigenerarli servono gli script
`build_graph.py` (conversione) e un estratto OSM della città.
'''
open(os.path.join(OUT, 'README.md'), 'w', encoding='utf-8').write(readme)

tot = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
print('pages/ pronta:', ', '.join(sorted(os.listdir(OUT))))
print(f'totale {tot/1e6:.2f} MB')

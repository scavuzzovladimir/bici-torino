#!/usr/bin/env python3
"""Le categorie delle attivita' vivono in due meta': i tag OpenStreetMap stanno
nel convertitore, le etichette italiane e le parole di ricerca stanno nell'app.
Se una meta' cambia e l'altra no, un posto resta senza etichetta. Qui si
controlla che combacino.
"""
import importlib.util, re, sys

spec = importlib.util.spec_from_file_location('ba', 'build_attivita.py')
ba = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ba)
codici_py = {c for c, _, _ in ba.CATEGORIE} | {ba.ALTRO}

html = open('index.html', encoding='utf-8').read()
i = html.index('const CAT_ATT = {')
blocco = html[i:html.index('\n};', i)]
voci = re.findall(r'^\s*(\d+):\s*\{n:\s*\'([^\']*)\',\s*s:\s*\'([^\']*)\'\}', blocco, re.M)
codici_js = {int(c) for c, _, _ in voci}

ok = True
mancano = sorted(codici_py - codici_js)
if mancano:
    print(f'FALLITO  categorie emesse dal convertitore senza etichetta: {mancano}'); ok = False
else:
    print(f'ok       tutte le {len(codici_py)} categorie hanno l etichetta')

extra = sorted(codici_js - codici_py)
if extra:
    print(f'FALLITO  etichette senza categoria corrispondente: {extra}'); ok = False
else:
    print('ok       nessuna etichetta orfana')

# nessuna etichetta vuota, e parole di ricerca su tutte tranne "Altro"
for c, n, s in voci:
    if not n.strip():
        print(f'FALLITO  categoria {c} senza nome'); ok = False
    if not s.strip() and n != 'Altro':
        print(f'FALLITO  categoria {c} ({n}) senza parole di ricerca'); ok = False
print(f'ok       nomi e parole di ricerca presenti')

# una parola non deve puntare a troppe categorie: diventa inutile
from collections import Counter
dove = Counter()
for c, n, s in voci:
    for w in set((n + ' ' + s).lower().split()):
        if len(w) > 2: dove[w] += 1
sparse = [w for w, k in dove.items() if k > 3]
if sparse:
    print(f'FALLITO  parole in troppe categorie: {sparse}'); ok = False
else:
    print('ok       nessuna parola di ricerca sparsa su troppe categorie')

print('TUTTO OK' if ok else 'CI SONO ERRORI')
sys.exit(0 if ok else 1)

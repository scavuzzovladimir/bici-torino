#!/usr/bin/env python3
"""Unisce le aree compatte scaricate da Overpass a quelle gia' presenti.

Il formato compatto nasce da un vincolo pratico: il download passa dal browser
dell'utente e i dati tornano a pezzi, quindi vanno tenuti piccoli. Una riga per
poligono:

    <lettera><~nome opzionale>|<lat0>,<lon0>,<dlat>,<dlon>,...

Le coordinate sono in decimillesimi di grado (circa 11 m), la prima assoluta e
le altre come differenze dalla precedente.
"""
import base64, gzip, json, sys

LETTERE = {
    'c': {'landuse': 'cemetery'},
    'k': {'landuse': 'construction'},
    'q': {'landuse': 'quarry'},
    'd': {'landuse': 'landfill'},
    'm': {'landuse': 'military'},
    'p': {'amenity': 'prison'},
}

def leggi_compatto(path):
    testo = gzip.decompress(base64.b64decode(open(path).read().strip())).decode()
    out = []
    for riga in testo.splitlines():
        if not riga.strip():
            continue
        testa, numeri = riga.split('|', 1)
        lettera, _, nome = testa.partition('~')
        tags = dict(LETTERE[lettera])
        if nome:
            tags['name'] = nome
        n = [int(x) for x in numeri.split(',')]
        lat, lon = n[0], n[1]
        pts = [[lat / 1e4, lon / 1e4]]
        for i in range(2, len(n) - 1, 2):
            lat += n[i]; lon += n[i + 1]
            pts.append([round(lat / 1e4, 6), round(lon / 1e4, 6)])
        if len(pts) >= 4:
            out.append({'t': 'w', 'g': tags, 'p': pts})
    return out

def main():
    compatto, esistente, uscita = sys.argv[1], sys.argv[2], sys.argv[3]
    nuove = leggi_compatto(compatto)
    vecchie = json.load(open(esistente))
    # I cimiteri li abbiamo gia' a piena precisione: quelli del file compatto
    # sono gli stessi, arrotondati, quindi si scartano.
    gia = {x['g'].get('name') for x in vecchie if x['g'].get('landuse') == 'cemetery'}
    tenute, scartate = [], 0
    for x in nuove:
        if x['g'].get('landuse') == 'cemetery':
            scartate += 1
            continue
        tenute.append(x)
    tutte = vecchie + tenute
    json.dump(tutte, open(uscita, 'w'))
    import collections
    c = collections.Counter(
        x['g'].get('landuse') or x['g'].get('amenity') for x in tutte)
    print(f'{len(vecchie)} gia presenti + {len(tenute)} nuove = {len(tutte)}'
          f'  ({scartate} cimiteri compatti scartati, li abbiamo piu precisi)')
    for k, v in sorted(c.items(), key=lambda kv: -kv[1]):
        print(f'  {k:14s} {v:4d}')
    print(f'vertici totali: {sum(len(x["p"]) for x in tutte)}')

main()

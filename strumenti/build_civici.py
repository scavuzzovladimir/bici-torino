#!/usr/bin/env python3
"""Converte il CSV dei numeri civici del Comune di Torino nel formato dell'app.

Fonte: aperTO, "Numerazione civica geolocalizzata", licenza CC BY 4.0.
Coordinate gia' in WGS84; il separatore decimale e' la virgola.
"""
import csv, struct, sys, re, unicodedata
from collections import Counter

def norm(s):
    s = unicodedata.normalize('NFD', s.lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()

def varianti(n):
    """Il Comune e OSM scrivono alcuni nomi in modo diverso:
    'VIA S SECONDO' sta per 'Via San Secondo', e 'VIA BRUNO GIORDANO'
    inverte nome e cognome rispetto a 'Via Giordano Bruno'."""
    base = {n}
    for m in list(base):
        if re.search(r'\bs\b', m):
            for rep in ('san', 'santa', 'santo', 'sant', 'santi'):
                base.add(re.sub(r'\bs\b', rep, m))
    out = set(base)
    for m in base:
        w = m.split()
        if len(w) >= 3:
            out.add(' '.join(w[:-2] + [w[-1], w[-2]]))      # scambia le ultime due
        if len(w) >= 4:
            out.add(' '.join(w[:1] + w[2:] + [w[1]]))        # sposta la prima in fondo
    return out

def carica_nomi_osm(path='grafo.bin'):
    try:
        f = open(path, 'rb').read()
    except OSError:
        return {}
    _, _, _, nN, nE, nP, nNames, namesLen, nPoi = struct.unpack_from('<4sHHIIIIII', f, 0)
    o = 68 + nN * 10
    idx = [struct.unpack_from('<IIIHHBxHI', f, o + i * 24)[7] for i in range(nE)]
    o += nE * 24 + nP * 8
    nb = f[o:o + namesLen]
    out = {}
    for i in set(idx):
        if i == 0xFFFFFFFF:
            continue
        nm = nb[i:nb.find(b'\0', i)].decode('utf-8', 'replace')
        out[norm(nm)] = nm
    return out

SRC = sys.argv[1] if len(sys.argv) > 1 else 'civici.csv'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'civici.bin'

def num(s):
    return float(s.replace(',', '.'))

def pulisci_civico(c):
    c = c.strip()
    # "63 scala B" -> "63";  "59/A" resta
    c = re.sub(r'\s+(scala|SCALA|int\.?|interno)\s+\S+$', '', c)
    return c.strip()

rows = []
streets = {}
nums = {}
sblob = bytearray()
nblob = bytearray()

def off(d, blob, s):
    if s not in d:
        d[s] = len(blob)
        blob.extend(s.encode('utf-8') + b'\0')
    return d[s]

OSM = carica_nomi_osm()
print(f'nomi di via da OpenStreetMap: {len(OSM)}')
cache = {}
def allinea(via):
    """Riporta il nome del Comune alla forma usata in OpenStreetMap."""
    if via in cache:
        return cache[via]
    n = norm(via)
    scelto = OSM.get(n)
    if not scelto:
        for v in varianti(n):
            if v in OSM:
                scelto = OSM[v]
                break
    cache[via] = scelto or via
    return cache[via]

allineati = 0
skipped = 0
with open(SRC, encoding='utf-8', errors='replace') as fh:
    for r in csv.DictReader(fh):
        try:
            lat, lon = num(r['COORDINATA_Y']), num(r['COORDINATA_X'])
        except (ValueError, KeyError, TypeError):
            skipped += 1
            continue
        if not (44.9 < lat < 45.3 and 7.3 < lon < 8.0):
            skipped += 1
            continue
        via = (r.get('VIA') or '').strip()
        civ = pulisci_civico(r.get('CIVICO') or '')
        if not via or not civ:
            skipped += 1
            continue
        via2 = allinea(via)
        if via2 != via:
            allineati += 1
        rows.append((lat, lon, off(streets, sblob, via2), off(nums, nblob, civ)))

print(f'civici: {len(rows)}   scartati: {skipped}   nomi riallineati a OSM: {allineati}')
senza = sum(1 for v in cache.values() if norm(v) not in OSM)
print(f'vie del Comune senza corrispondenza in OSM: {senza} su {len(cache)}')
print(f'vie distinte: {len(streets)}   numeri distinti: {len(nums)}')

with open(OUT, 'wb') as fh:
    fh.write(struct.pack('<4sIII', b'BTC1', len(rows), len(sblob), len(nblob)))
    for lat, lon, so, no in rows:
        fh.write(struct.pack('<iiII', int(round(lat * 1e7)), int(round(lon * 1e7)), so, no))
    fh.write(sblob)
    fh.write(nblob)

import os
print(f'scritto {OUT}: {os.path.getsize(OUT)/1e6:.2f} MB')

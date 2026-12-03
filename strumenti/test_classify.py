#!/usr/bin/env python3
"""Casi costruiti a mano per controllare la classificazione dei tracciati.
Il punto delicato e' il tram: le rotaie parallele nella carreggiata devono
dare classe 5, gli attraversamenti perpendicolari no.
"""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_graph as bg

# ~7 m in gradi alla latitudine di Torino
M_LAT = 1 / 111132.0
M_LON = 1 / 78700.0

def w(tags, pts):
    return {"t": "w", "g": tags, "p": [[round(a, 7), round(b, 7)] for a, b in pts]}

LAT, LON = 45.0690, 7.6900

data = []

# 1 - via asfaltata normale, est-ovest
data.append(w({"highway": "residential", "name": "Via Verdi"},
              [(LAT, LON), (LAT, LON + 0.0050)]))

# 2 - pista ciclabile in sede propria
data.append(w({"highway": "cycleway", "name": "Ciclabile Dora"},
              [(LAT + 0.0030, LON), (LAT + 0.0030, LON + 0.0050)]))

# 3 - corso con rotaie attive parallele a 3 m, nessuna ciclabile
data.append(w({"highway": "secondary", "name": "Via Po"},
              [(LAT - 0.0030, LON), (LAT - 0.0030, LON + 0.0050)]))
data.append(w({"railway": "tram"},
              [(LAT - 0.0030 + 3 * M_LAT, LON), (LAT - 0.0030 + 3 * M_LAT, LON + 0.0050)]))

# 4 - via perpendicolare che attraversa quelle rotaie
data.append(w({"highway": "residential", "name": "Via Trasversale"},
              [(LAT - 0.0050, LON + 0.0025), (LAT - 0.0010, LON + 0.0025)]))

# 5 - corso con rotaie parallele MA con ciclabile protetta a fianco
data.append(w({"highway": "secondary", "name": "Corso Protetto",
               "cycleway": "track"},
              [(LAT - 0.0060, LON), (LAT - 0.0060, LON + 0.0050)]))
data.append(w({"railway": "tram"},
              [(LAT - 0.0060 + 4 * M_LAT, LON), (LAT - 0.0060 + 4 * M_LAT, LON + 0.0050)]))

# 6 - via in pave'
data.append(w({"highway": "residential", "name": "Via Pave", "surface": "sett"},
              [(LAT + 0.0060, LON), (LAT + 0.0060, LON + 0.0050)]))

# 7 - viale di parco in ghiaia, dentro un parco
data.append(w({"highway": "path", "surface": "gravel", "bicycle": "yes",
               "name": "Viale del Parco"},
              [(LAT + 0.0090, LON + 0.0005), (LAT + 0.0090, LON + 0.0045)]))
data.append(w({"leisure": "park", "name": "Parco Prova"},
              [(LAT + 0.0085, LON), (LAT + 0.0085, LON + 0.0050),
               (LAT + 0.0095, LON + 0.0050), (LAT + 0.0095, LON),
               (LAT + 0.0085, LON)]))

# 8 - rotaie in sede propria, lontane da ogni strada
data.append(w({"railway": "tram"},
              [(LAT + 0.0120, LON), (LAT + 0.0120, LON + 0.0050)]))

# 9 - rotaie dismesse parallele a una via
data.append(w({"highway": "residential", "name": "Via Rotaie Vecchie"},
              [(LAT - 0.0090, LON), (LAT - 0.0090, LON + 0.0050)]))
data.append(w({"railway": "abandoned"},
              [(LAT - 0.0090 + 2 * M_LAT, LON), (LAT - 0.0090 + 2 * M_LAT, LON + 0.0050)]))

# 10 - due vie che si incrociano. In OSM un incrocio e' un nodo condiviso,
#      quindi entrambe le vie hanno un vertice nello stesso punto.
data.append(w({"highway": "residential", "name": "Via Alfa"},
              [(LAT + 0.0150, LON), (LAT + 0.0150, LON + 0.0025),
               (LAT + 0.0150, LON + 0.0050)]))
data.append(w({"highway": "residential", "name": "Via Beta"},
              [(LAT + 0.0130, LON + 0.0025), (LAT + 0.0150, LON + 0.0025),
               (LAT + 0.0170, LON + 0.0025)]))

# 11 - tangenziale: vietata alla bici, va scartata
data.append(w({"highway": "motorway", "name": "Tangenziale"},
              [(LAT - 0.0150, LON), (LAT - 0.0150, LON + 0.0050)]))

# 12 - corso largo con rotaie: a lato ci passa una bici
data.append(w({"highway": "secondary", "name": "Corso Largo", "width": "14"},
              [(LAT - 0.0120, LON), (LAT - 0.0120, LON + 0.0050)]))
data.append(w({"railway": "tram"},
              [(LAT - 0.0120 + 2 * M_LAT, LON), (LAT - 0.0120 + 2 * M_LAT, LON + 0.0050)]))

# 13 - via stretta con rotaie: non ci si passa
data.append(w({"highway": "residential", "name": "Via Stretta", "width": "6.5"},
              [(LAT - 0.0135, LON), (LAT - 0.0135, LON + 0.0050)]))
data.append(w({"railway": "tram"},
              [(LAT - 0.0135 + 2 * M_LAT, LON), (LAT - 0.0135 + 2 * M_LAT, LON + 0.0050)]))

# 14 - viale interno di un cimitero: non deve entrare nei percorsi
data.append(w({"landuse": "cemetery", "name": "Cimitero di Prova"},
              [(LAT + 0.0180, LON), (LAT + 0.0180, LON + 0.0040),
               (LAT + 0.0210, LON + 0.0040), (LAT + 0.0210, LON), (LAT + 0.0180, LON)]))
data.append(w({"highway": "service", "name": "Viale del Cimitero"},
              [(LAT + 0.0195, LON + 0.0005), (LAT + 0.0195, LON + 0.0035)]))

# 15 - via con rotaie da correggere a mano: la nota dice che ci si passa
data.append(w({"highway": "residential", "name": "Via Corretta", "width": "7"},
              [(LAT - 0.0160, LON), (LAT - 0.0160, LON + 0.0050)]))
data.append(w({"railway": "tram"},
              [(LAT - 0.0160 + 2 * M_LAT, LON), (LAT - 0.0160 + 2 * M_LAT, LON + 0.0050)]))

# 16 - ex cimitero: oggi e' un giardino, il percorso ci puo' passare
data.append(w({"landuse": "cemetery", "name": "Ex cimitero di Prova"},
              [(LAT + 0.0230, LON), (LAT + 0.0230, LON + 0.0040),
               (LAT + 0.0260, LON + 0.0040), (LAT + 0.0260, LON), (LAT + 0.0230, LON)]))
data.append(w({"highway": "residential", "name": "Via dell Ex Cimitero"},
              [(LAT + 0.0245, LON + 0.0005), (LAT + 0.0245, LON + 0.0035)]))

json.dump(data, open('/tmp/test_osm.json', 'w'))
json.dump({"tratti": [{"via": "Via Corretta", "spazio": True,
                       "nota": "provata in bici"}]},
          open('/tmp/test_corr.json', 'w'))

ways, nodes = bg.parse_input('/tmp/test_osm.json')
parks = bg.collect_parks(ways)
vietate, riservate = bg.collect_aree(ways)
correzioni = bg.carica_correzioni('/tmp/test_corr.json')
dem = bg.Dem('dem.bin') if os.path.exists('dem.bin') else None
nodes_out, eles, edges, pois = bg.build(ways, nodes, dem, parks, verbose=False,
                                        vietate=vietate, riservate=riservate,
                                        correzioni=correzioni)

LBL = {1: 'ciclabile', 2: 'asfalto', 3: 'sterrato', 4: "pave'",
       5: 'binari in carreggiata'}

print(f'{"nome":24s} {"classe":24s} {"m":>5s} {"quota A":>8s} flag')
print('-' * 78)
by_name = {}
for (a, b, seg, flags, cls, name, spazio) in edges:
    mlat, mlon = bg.m_per_deg(seg[0][0])
    L = sum(bg.seg_len_m(seg[i], seg[i+1], mlat, mlon) for i in range(len(seg)-1))
    fl = []
    if flags & bg.F_TRAM_LIVE:  fl.append('tram-attivo')
    if flags & bg.F_TRAM_DEAD:  fl.append('tram-dismesso')
    if flags & bg.F_TRAM_OWN:   fl.append('tram-separato')
    if flags & bg.F_CYCLE_TRACK:fl.append('pista-protetta')
    if flags & bg.F_CYCLE_LANE: fl.append('corsia-dipinta')
    if flags & bg.F_PARK:       fl.append('parco')
    if flags & bg.F_SIDEWALK:   fl.append('pedonale')
    if flags & bg.F_AREA_VIETATA: fl.append('AREA VIETATA')
    if flags & bg.F_CONFERMATO: fl.append('verificato')
    if spazio: fl.append({1:'ci passa', 2:'stretto', 3:'non ci passa'}[spazio])
    print(f'{name[:24]:24s} {str(cls)+" "+LBL[cls]:24s} {L:5.0f} {eles[a]:8d} {",".join(fl)}')
    by_name.setdefault(name, []).append((cls, flags, spazio))

print()
ok = True
def check(name, want_cls, msg, want_flag=None, want_count=None):
    global ok
    got = by_name.get(name)
    if not got:
        print(f'FALLITO  {name}: assente'); ok = False; return
    if want_count is not None and len(got) != want_count:
        print(f'FALLITO  {name}: {len(got)} archi, attesi {want_count}'); ok = False
    cls = got[0][0]
    if cls != want_cls:
        print(f'FALLITO  {name}: classe {cls}, attesa {want_cls} ({msg})'); ok = False
    elif want_flag is not None and not (got[0][1] & want_flag):
        print(f'FALLITO  {name}: manca il flag atteso ({msg})'); ok = False
    else:
        print(f'ok       {name}: classe {cls} - {msg}')

check('Via Verdi', 2, 'asfalto senza binari')
check('Ciclabile Dora', 1, 'pista ciclabile')
check('Via Po', 5, 'rotaie attive parallele nella carreggiata', bg.F_TRAM_LIVE)
check('Via Trasversale', 2, 'attraversa i binari di traverso: non penalizzata')
check('Corso Protetto', 1, 'rotaie presenti ma pista protetta a fianco')
check('Via Pave', 4, "pave'")
check('Viale del Parco', 3, 'ghiaia dentro un parco', bg.F_PARK)
check('Via Rotaie Vecchie', 5, 'rotaie dismesse ancora nell asfalto', bg.F_TRAM_DEAD)
check('Via Alfa', 2, 'spezzata in due archi all incrocio', None, 2)
check('Via Beta', 2, 'spezzata in due archi all incrocio', None, 2)
check('Corso Largo', 2, 'corso largo: a lato delle rotaie ci passa una bici')
check('Via Stretta', 5, 'via stretta: accanto alle rotaie non ci si passa')
check('Viale del Cimitero', 2, 'viale interno al cimitero, da escludere', bg.F_AREA_VIETATA)
check('Via Corretta', 2, 'la nota di fine giro prevale sulla stima', bg.F_CONFERMATO)
check('Via dell Ex Cimitero', 2, 'un ex cimitero non va chiuso')
if by_name.get('Via dell Ex Cimitero', [(0, 0, 0)])[0][1] & bg.F_AREA_VIETATA:
    print('FALLITO  Via dell Ex Cimitero: marcata come area vietata'); ok = False
if 'Tangenziale' in by_name:
    print('FALLITO  Tangenziale: dovrebbe essere esclusa'); ok = False
else:
    print('ok       Tangenziale: esclusa correttamente')

sp = {n: v[0][2] for n, v in by_name.items()}
if sp.get('Corso Largo') != 1:
    print(f'FALLITO  Corso Largo: spazio {sp.get("Corso Largo")}, atteso 1 (ci passa)'); ok = False
if sp.get('Via Stretta') != 3:
    print(f'FALLITO  Via Stretta: spazio {sp.get("Via Stretta")}, atteso 3 (non ci passa)'); ok = False

size = bg.write_binary('/tmp/test_grafo.bin', nodes_out, eles, edges, pois)
print(f'\nbinario di prova: {size} byte')
print('TUTTO OK' if ok else 'CI SONO ERRORI')
sys.exit(0 if ok else 1)

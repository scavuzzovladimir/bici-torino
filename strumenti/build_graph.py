#!/usr/bin/env python3
"""
Converte un estratto OpenStreetMap di Torino nel formato binario dell'app bici.

Input accettati (rilevati automaticamente):
  - JSON "slim":     [{"t":"w"|"n", "g":{tag...}, "p":[[lat,lon],...]}, ...]
  - JSON Overpass:   {"elements":[{"type":"way","tags":{...},"geometry":[{"lat","lon"},...]}]}
  - OSM XML:         .osm / .xml (anche .gz, .bz2)

Output: grafo.bin  (formato BTG1, vedi write_binary)

Classi di percorribilita' (ordine stabilito dall'utente):
  1 pista ciclabile
  2 asfalto senza binari, o con binari separati / con spazio sufficiente
  3 ghiaia / sterrato
  4 pave'
  5 asfalto con binari nella carreggiata senza spazio sufficiente
"""

import sys, os, json, gzip, bz2, struct, math, argparse, re
from collections import defaultdict, Counter

# ---------------------------------------------------------------- costanti

# Tipi di strada che una bici puo' usare. I marciapiedi restano inclusi:
# l'utente li usa quando la carreggiata e' peggio (sua indicazione esplicita).
HW_OK = {
    'primary', 'primary_link', 'secondary', 'secondary_link', 'tertiary',
    'tertiary_link', 'residential', 'unclassified', 'living_street',
    'pedestrian', 'service', 'cycleway', 'footway', 'path', 'track', 'steps',
    'bridleway', 'road', 'busway',
}
# Escluse: strade dove la bici non puo' andare per legge.
HW_NO = {'motorway', 'motorway_link', 'trunk', 'trunk_link', 'construction',
         'proposed', 'raceway', 'escape', 'corridor', 'elevator', 'platform'}

HW_MAIN = {'primary', 'primary_link', 'secondary', 'secondary_link',
           'tertiary', 'tertiary_link', 'busway'}

SURF_PAVE = {'sett', 'cobblestone', 'unhewn_cobblestone',
             'cobblestone:flattened', 'stone'}
SURF_LOOSE = {'gravel', 'fine_gravel', 'compacted', 'ground', 'dirt', 'earth',
              'unpaved', 'sand', 'grass', 'mud', 'pebblestone', 'woodchips',
              'rock', 'shells', 'salt'}
SURF_SMOOTH = {'asphalt', 'paved', 'concrete', 'concrete:plates',
               'concrete:lanes', 'paving_stones', 'metal', 'wood', 'bricks',
               'chipseal', 'tartan', 'acrylic'}

# Rotaie: attive, e quelle dismesse ma probabilmente ancora nell'asfalto.
RAIL_LIVE = {'tram', 'light_rail'}
RAIL_DEAD = {'disused', 'abandoned', 'razed', 'dismantled'}

POI_TYPES = {
    'traffic_signals': 1, 'crossing': 2, 'drinking_water': 3,
    'bicycle_parking': 4, 'bicycle_repair_station': 5, 'barrier': 6,
    'stop': 7, 'give_way': 7, 'bicycle_shop': 8, 'fountain': 3,
}

# Flag per arco (uint16)
F_ONEWAY_FW   = 1 << 0   # percorribile solo A->B
F_ONEWAY_BW   = 1 << 1   # percorribile solo B->A
F_CYCLE_TRACK = 1 << 2   # ciclabile in sede propria / protetta
F_CYCLE_LANE  = 1 << 3   # corsia ciclabile dipinta
F_TRAM_LIVE   = 1 << 4   # rotaie attive nella carreggiata, parallele
F_TRAM_DEAD   = 1 << 5   # rotaie dismesse, forse ancora presenti
F_STEPS       = 1 << 6
F_SIDEWALK    = 1 << 7   # marciapiede o percorso pedonale
F_PEDESTRIAN  = 1 << 8   # area pedonale / ZTL pedonale
F_TUNNEL      = 1 << 9
F_BRIDGE      = 1 << 10
F_MAIN_ROAD   = 1 << 11  # strada di scorrimento: piu' traffico
F_TRAM_OWN    = 1 << 12  # binari vicini ma in sede propria (informativo)
F_PARK        = 1 << 13  # dentro un parco (per la domanda sui lampioni)
F_LIT_YES     = 1 << 14
F_LIT_NO      = 1 << 15
F_AREA_VIETATA = 1 << 16   # cimitero, ospedale, scuola, zona militare
F_ACCESSO_PRIV = 1 << 17   # access=private/no
F_STIMA_SPAZIO = 1 << 18   # lo spazio accanto alle rotaie e' stimato, non verificato
F_CONFERMATO   = 1 << 19   # verificato in bici: la stima non si applica
F_SERV_PRIVATO = 1 << 20   # accesso, corsia di parcheggio, uscita di emergenza
F_SERV_INTERNO = 1 << 21   # strada di servizio senza nome: cortile, viale interno

# Sottotipi di strada di servizio che non sono vie di passaggio.
SERV_PRIVATO = {'driveway', 'parking_aisle', 'emergency_access', 'drive-through',
                'fuel', 'service_station'}

# Spazio accanto alle rotaie (campo a parte, 0-3)
SP_NON_PERTINENTE = 0
SP_SI = 1          # ci passa una bici
SP_STRETTO = 2     # si passa a fatica
SP_NO = 3          # non c'e' spazio

# Larghezza tipica della carreggiata quando OSM non la dichiara, in metri.
LARGHEZZA_TIPO = {
    'primary': 11.0, 'primary_link': 7.0, 'secondary': 10.0, 'secondary_link': 7.0,
    'tertiary': 8.5, 'tertiary_link': 6.5, 'residential': 7.0, 'unclassified': 7.0,
    'living_street': 6.0, 'service': 4.5, 'pedestrian': 8.0, 'busway': 7.0, 'road': 7.0,
}
# Ingombro di un binario tranviario: scartamento piu' margine di sicurezza,
# perche' la ruota non deve avvicinarsi alla rotaia.
INGOMBRO_BINARIO = 2.6
BICI_MINIMO = 1.7      # larghezza in cui una bici passa tranquilla
BICI_STRETTO = 1.15    # sotto, non ci si passa

R_EARTH = 6371000.0


def m_per_deg(lat):
    """Metri per grado di latitudine e longitudine a questa latitudine."""
    return 111132.0, 111320.0 * math.cos(math.radians(lat))


def seg_len_m(a, b, mlat, mlon):
    dy = (b[0] - a[0]) * mlat
    dx = (b[1] - a[1]) * mlon
    return math.hypot(dx, dy)


# ---------------------------------------------------------------- parsing

def open_maybe_compressed(path):
    if path.endswith('.gz'):
        return gzip.open(path, 'rb')
    if path.endswith('.bz2'):
        return bz2.open(path, 'rb')
    return open(path, 'rb')


def parse_input(path):
    """Restituisce (ways, nodes) dove ways = [(tags, [[lat,lon],...])]
    e nodes = [(tags, lat, lon)]."""
    with open_maybe_compressed(path) as fh:
        head = fh.read(4096)
        fh.seek(0)
        txt_head = head.lstrip()[:1].decode('utf-8', 'replace')
        if txt_head in '[{':
            data = json.loads(fh.read().decode('utf-8'))
            return parse_json(data)
        return parse_xml(fh)


def parse_json(data):
    ways, nodes = [], []
    if isinstance(data, dict) and 'elements' in data:
        # Overpass standard
        node_pos = {}
        for e in data['elements']:
            if e.get('type') == 'node':
                node_pos[e['id']] = (e['lat'], e['lon'])
        for e in data['elements']:
            t = e.get('type')
            tags = e.get('tags') or {}
            if t == 'way':
                if 'geometry' in e:
                    pts = [(g['lat'], g['lon']) for g in e['geometry'] if g]
                else:
                    pts = [node_pos[n] for n in e.get('nodes', []) if n in node_pos]
                if len(pts) >= 2:
                    ways.append((tags, pts))
            elif t == 'node' and tags:
                nodes.append((tags, e['lat'], e['lon']))
    else:
        # formato slim
        for e in data:
            tags = e.get('g') or {}
            pts = [(p[0], p[1]) for p in (e.get('p') or [])]
            if e.get('t') == 'w' and len(pts) >= 2:
                ways.append((tags, pts))
            elif e.get('t') == 'n' and pts and tags:
                nodes.append((tags, pts[0][0], pts[0][1]))
    return ways, nodes


def parse_xml(fh):
    import xml.etree.ElementTree as ET
    node_pos, node_tags = {}, {}
    ways, nodes = [], []
    cur_way = None
    for event, el in ET.iterparse(fh, events=('start', 'end')):
        if event == 'start':
            if el.tag == 'way':
                cur_way = {'refs': [], 'tags': {}}
            continue
        if el.tag == 'node':
            nid = int(el.get('id'))
            node_pos[nid] = (float(el.get('lat')), float(el.get('lon')))
            tg = {c.get('k'): c.get('v') for c in el if c.tag == 'tag'}
            if tg:
                node_tags[nid] = tg
            el.clear()
        elif el.tag == 'nd' and cur_way is not None:
            cur_way['refs'].append(int(el.get('ref')))
        elif el.tag == 'tag' and cur_way is not None:
            cur_way['tags'][el.get('k')] = el.get('v')
        elif el.tag == 'way':
            pts = [node_pos[r] for r in cur_way['refs'] if r in node_pos]
            if len(pts) >= 2:
                ways.append((cur_way['tags'], pts))
            cur_way = None
            el.clear()
    for nid, tg in node_tags.items():
        if nid in node_pos:
            nodes.append((tg, node_pos[nid][0], node_pos[nid][1]))
    return ways, nodes


# ---------------------------------------------------------- classificazione

def cycle_kind(tags):
    """'track' = ciclabile protetta, 'lane' = corsia dipinta, None = nessuna."""
    hw = tags.get('highway')
    if hw == 'cycleway':
        return 'track'
    if tags.get('bicycle_road') == 'yes' or tags.get('cyclestreet') == 'yes':
        return 'lane'
    for k in ('cycleway', 'cycleway:both', 'cycleway:left', 'cycleway:right'):
        v = tags.get(k)
        if v in ('track', 'opposite_track', 'sidepath'):
            return 'track'
        if v in ('lane', 'opposite_lane', 'shared_lane', 'share_busway',
                 'opposite_share_busway', 'crossing'):
            return 'lane'
    # Un percorso ciclopedonale segnalato conta come ciclabile; il semplice
    # permesso di passare in bici (bicycle=yes) no: resta la strada che e'.
    if hw in ('path', 'footway', 'track', 'pedestrian') and \
            tags.get('bicycle') == 'designated':
        return 'track' if tags.get('segregated') == 'yes' else 'lane'
    return None


def surface_class(tags):
    """2 = liscio, 3 = sterrato, 4 = pave'. Se il tag manca, si deduce."""
    s = tags.get('surface')
    if s:
        s = s.split(';')[0].strip().lower()
        if s in SURF_PAVE:
            return 4
        if s in SURF_LOOSE:
            return 3
        if s in SURF_SMOOTH:
            return 2
    hw = tags.get('highway')
    if hw in ('path', 'track', 'bridleway'):
        tt = tags.get('tracktype')
        if tt in ('grade1',):
            return 2
        return 3
    # smoothness come indizio secondario
    sm = tags.get('smoothness')
    if sm in ('bad', 'very_bad', 'horrible', 'very_horrible', 'impassable'):
        return 3
    return 2  # in citta' l'asfalto e' il caso normale


def way_flags(tags):
    f = 0
    hw = tags.get('highway')
    ck = cycle_kind(tags)
    if ck == 'track':
        f |= F_CYCLE_TRACK
    elif ck == 'lane':
        f |= F_CYCLE_LANE
    ow = tags.get('oneway')
    owb = tags.get('oneway:bicycle')
    # Per la bici i sensi unici contano solo dove vietano davvero il contromano.
    if owb == 'no':
        pass
    elif ow in ('yes', 'true', '1'):
        f |= F_ONEWAY_FW
    elif ow in ('-1', 'reverse'):
        f |= F_ONEWAY_BW
    if hw == 'steps':
        f |= F_STEPS
    if hw == 'footway' or (hw == 'path' and not ck):
        f |= F_SIDEWALK
    if hw == 'pedestrian':
        f |= F_PEDESTRIAN
    if tags.get('tunnel') not in (None, 'no'):
        f |= F_TUNNEL
    if tags.get('bridge') not in (None, 'no'):
        f |= F_BRIDGE
    if hw in HW_MAIN:
        f |= F_MAIN_ROAD
    lit = tags.get('lit')
    if lit in ('yes', '24/7', 'automatic', 'dusk-dawn'):
        f |= F_LIT_YES
    elif lit == 'no':
        f |= F_LIT_NO
    return f


# ------------------------------------------------------------- griglia tram

class TramIndex:
    """Indice spaziale dei segmenti di rotaia, per cercare paralleli vicini."""

    CELL = 0.0006  # ~65 m

    def __init__(self):
        self.cells = defaultdict(list)
        self.segs = []
        self.n_ways = 0

    def add_way(self, pts, live):
        wid = self.n_ways
        self.n_ways += 1
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if a == b:
                continue
            idx = len(self.segs)
            self.segs.append((a, b, live, wid))
            for key in self._keys(a, b):
                self.cells[key].append(idx)

    def _keys(self, a, b):
        c = self.CELL
        i0, i1 = sorted((int(a[0] / c), int(b[0] / c)))
        j0, j1 = sorted((int(a[1] / c), int(b[1] / c)))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                yield (i, j)

    def near(self, a, b):
        out = set()
        for key in self._keys(a, b):
            i, j = key
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    out.update(self.cells.get((i + di, j + dj), ()))
        return out


def point_seg_dist_m(p, a, b, mlat, mlon):
    """Distanza in metri dal punto p al segmento a-b, in proiezione locale."""
    px, py = (p[1] - a[1]) * mlon, (p[0] - a[0]) * mlat
    bx, by = (b[1] - a[1]) * mlon, (b[0] - a[0]) * mlat
    L2 = bx * bx + by * by
    if L2 <= 1e-9:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / L2))
    return math.hypot(px - t * bx, py - t * by)


def seg_angle_deg(a, b, mlat, mlon):
    return math.degrees(math.atan2((b[0] - a[0]) * mlat, (b[1] - a[1]) * mlon))


# Strade dove la bici divide la carreggiata con i veicoli: solo queste possono
# avere le rotaie "dentro". Un marciapiede o una pista in sede propria che corre
# accanto ai binari non espone il ciclista alle rotaie.
HW_CARRIAGEWAY = {
    'primary', 'primary_link', 'secondary', 'secondary_link', 'tertiary',
    'tertiary_link', 'residential', 'unclassified', 'living_street',
    'service', 'pedestrian', 'busway', 'road',
}


def larghezza_stimata(tags):
    """Larghezza della carreggiata in metri, e se e' dichiarata o dedotta."""
    w = tags.get('width') or tags.get('est_width')
    if w:
        m = re.match(r'([\d.,]+)', str(w).strip())
        if m:
            try:
                v = float(m.group(1).replace(',', '.'))
                if 1.0 < v < 60.0:
                    return v, True
            except ValueError:
                pass
    lanes = tags.get('lanes')
    if lanes:
        m = re.match(r'(\d+)', str(lanes).strip())
        if m:
            n = int(m.group(1))
            if 1 <= n <= 8:
                # le corsie dichiarate non comprendono la sosta: un margine ci vuole
                return n * 3.1 + 0.8, False
    return LARGHEZZA_TIPO.get(tags.get('highway'), 7.0), False


def spazio_accanto_rotaie(tags, n_binari, offset_m, senso_unico=False):
    """Stima se tra le rotaie e il bordo resta spazio per una bici.

    offset_m dice quanto il binario e' spostato dall'asse della strada: se le
    rotaie sono di lato, da una parte resta piu' posto. Su una strada a doppio
    senso conta il lato peggiore, perche' in bici devi stare sulla tua destra
    e non puoi scegliere il lato comodo; a senso unico vale il lato migliore.

    Restituisce (codice, larghezza usata, spazio libero, larghezza dichiarata).
    """
    larg, dichiarata = larghezza_stimata(tags)
    ingombro = INGOMBRO_BINARIO * (2 if n_binari >= 2 else 1)
    off = abs(offset_m)
    sinistra = larg / 2 + off - ingombro / 2
    destra = larg / 2 - off - ingombro / 2
    spazio = max(sinistra, destra) if senso_unico else min(sinistra, destra)
    if spazio >= BICI_MINIMO:
        code = SP_SI
    elif spazio >= BICI_STRETTO:
        code = SP_STRETTO
    else:
        code = SP_NO
    return code, larg, spazio, dichiarata


def assign_tram_to_roads(road_ways, tram, max_dist=12.0, par_deg=25.0):
    """Assegna ogni segmento di rotaia alla carreggiata che lo contiene.

    Ogni pezzo di binario appartiene a UNA strada sola: la carreggiata piu'
    vicina e parallela. Cosi' il controviale accanto al corso, il marciapiede
    e la pista ciclabile non ereditano i binari della carreggiata centrale.
    Gli attraversamenti (quasi perpendicolari) non vengono assegnati a nessuno.

    Restituisce {indice della way: [metri di rotaia attiva, metri dismessa]}.
    """
    CELL = TramIndex.CELL
    cells = defaultdict(list)
    segs = []
    for wi, (tags, pts) in enumerate(road_ways):
        if tags.get('highway') not in HW_CARRIAGEWAY:
            continue
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if a == b:
                continue
            si = len(segs)
            segs.append((wi, a, b))
            c = CELL
            i0, i1 = sorted((int(a[0] / c), int(b[0] / c)))
            j0, j1 = sorted((int(a[1] / c), int(b[1] / c)))
            for ii in range(i0, i1 + 1):
                for jj in range(j0, j1 + 1):
                    cells[(ii, jj)].append(si)

    out = defaultdict(lambda: [0.0, 0.0])
    linee = defaultdict(set)      # quante linee di rotaie tocca la strada
    scarti = defaultdict(list)    # quanto sono spostate dall'asse, in metri
    for (ta, tb, live, _wid) in tram.segs:
        mlat, mlon = m_per_deg(ta[0])
        L = seg_len_m(ta, tb, mlat, mlon)
        if L <= 0:
            continue
        tang = seg_angle_deg(ta, tb, mlat, mlon)
        mid = ((ta[0] + tb[0]) / 2, (ta[1] + tb[1]) / 2)
        c = CELL
        i0, i1 = sorted((int(ta[0] / c), int(tb[0] / c)))
        j0, j1 = sorted((int(ta[1] / c), int(tb[1] / c)))
        seen, best = set(), None
        for ii in range(i0 - 1, i1 + 2):
            for jj in range(j0 - 1, j1 + 2):
                for si in cells.get((ii, jj), ()):
                    if si in seen:
                        continue
                    seen.add(si)
                    wi, a, b = segs[si]
                    ang = seg_angle_deg(a, b, mlat, mlon)
                    if abs((tang - ang + 90) % 180 - 90) > par_deg:
                        continue
                    d = min(point_seg_dist_m(mid, a, b, mlat, mlon),
                            point_seg_dist_m(ta, a, b, mlat, mlon),
                            point_seg_dist_m(tb, a, b, mlat, mlon))
                    if d <= max_dist and (best is None or d < best[0]):
                        best = (d, wi)
        if best:
            out[best[1]][0 if live else 1] += L
            linee[best[1]].add(_wid)
            scarti[best[1]].append(best[0])
    info = {}
    for wi in out:
        sc = scarti[wi]
        info[wi] = {'live': out[wi][0], 'dead': out[wi][1],
                    'n_linee': len(linee[wi]),
                    'scarto': sum(sc) / len(sc) if sc else 0.0}
    return info


def tram_relation(pts, tram, max_dist=7.0, par_deg=25.0, cross_deg=55.0):
    """Quanta parte di questa polilinea corre parallela a rotaie vicine.

    Restituisce (frazione_parallela_attiva, frazione_parallela_dismessa,
                 ha_rotaie_in_sede_propria_vicine).
    Gli attraversamenti quasi perpendicolari sono ignorati: su indicazione
    dell'utente non sono un problema per la bici.
    """
    tot = par_live = par_dead = 0.0
    own = False
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        mlat, mlon = m_per_deg(a[0])
        L = seg_len_m(a, b, mlat, mlon)
        if L <= 0:
            continue
        tot += L
        ang = seg_angle_deg(a, b, mlat, mlon)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        best = None  # (dist, live)
        for si in tram.near(a, b):
            ta, tb, live, _w = tram.segs[si]
            d = min(point_seg_dist_m(mid, ta, tb, mlat, mlon),
                    point_seg_dist_m(a, ta, tb, mlat, mlon),
                    point_seg_dist_m(b, ta, tb, mlat, mlon))
            if d > max_dist * 4:
                continue
            tang = seg_angle_deg(ta, tb, mlat, mlon)
            diff = abs((ang - tang + 90) % 180 - 90)   # 0 = parallelo, 90 = perpendicolare
            if diff >= cross_deg:
                continue                                # attraversamento: ignorato
            if diff > par_deg:
                continue                                # obliquo: non conta
            if d <= max_dist:
                if best is None or d < best[0]:
                    best = (d, live)
            elif d <= max_dist * 4:
                own = True                              # vicino ma separato
        if best:
            if best[1]:
                par_live += L
            else:
                par_dead += L
    if tot <= 0:
        return 0.0, 0.0, own
    return par_live / tot, par_dead / tot, own


# ---------------------------------------------------------------- elevazione

class Dem:
    def __init__(self, path, rows=165, cols=173,
                 s=45.000, w=7.565, dlat=0.0009, dlon=0.00128):
        raw = open(path, 'rb').read()
        import array
        a = array.array('h')
        a.frombytes(raw[:rows * cols * 2])
        self.g = []
        for i in range(rows):
            prev = 0
            row = []
            for j in range(cols):
                prev += a[i * cols + j]
                row.append(prev)
            self.g.append(row)
        self.rows, self.cols = rows, cols
        self.s, self.w, self.dlat, self.dlon = s, w, dlat, dlon

    def at(self, lat, lon):
        """Quota interpolata bilinearmente, in metri."""
        fi = (lat - self.s) / self.dlat
        fj = (lon - self.w) / self.dlon
        i0 = max(0, min(self.rows - 2, int(math.floor(fi))))
        j0 = max(0, min(self.cols - 2, int(math.floor(fj))))
        ti, tj = max(0.0, min(1.0, fi - i0)), max(0.0, min(1.0, fj - j0))
        g = self.g
        v = (g[i0][j0] * (1 - ti) * (1 - tj) + g[i0 + 1][j0] * ti * (1 - tj) +
             g[i0][j0 + 1] * (1 - ti) * tj + g[i0 + 1][j0 + 1] * ti * tj)
        return v


# ---------------------------------------------------------------- costruzione

def build(ways, nodes, dem=None, parks=None, verbose=True,
          vietate=None, riservate=None, correzioni=None):
    road_ways, tram = [], TramIndex()
    n_rail = 0
    for tags, pts in ways:
        hw = tags.get('highway')
        rw = tags.get('railway')
        dis = (tags.get('disused:railway') or tags.get('abandoned:railway')
               or tags.get('razed:railway'))
        if rw in RAIL_LIVE or (rw == 'construction' and
                               tags.get('construction:railway') in RAIL_LIVE):
            if tags.get('service') in ('yard', 'spur', 'siding'):
                continue
            tram.add_way(pts, True)
            n_rail += 1
            continue
        if rw in RAIL_DEAD or dis in RAIL_LIVE:
            tram.add_way(pts, False)
            n_rail += 1
            continue
        if not hw or hw in HW_NO or hw not in HW_OK:
            continue
        # divieti espliciti alla bici
        if tags.get('bicycle') in ('no', 'dismount') and \
                tags.get('highway') != 'steps':
            if tags.get('foot') not in ('yes', 'designated'):
                continue
        if tags.get('access') in ('private', 'no') and \
                tags.get('bicycle') not in ('yes', 'designated', 'permissive'):
            continue
        road_ways.append((tags, pts))

    if verbose:
        print(f'  strade utili: {len(road_ways)}   rotaie: {n_rail} tratti')

    # ogni pezzo di rotaia va alla carreggiata che lo contiene, e a una sola
    tram_on = assign_tram_to_roads(road_ways, tram)
    if verbose:
        print(f'  carreggiate con rotaie assegnate: {len(tram_on)}')

    # --- nodi condivisi: stesse coordinate = stesso nodo OSM
    def key(p):
        return (round(p[0], 7), round(p[1], 7))

    use = defaultdict(int)
    for _, pts in road_ways:
        for p in pts:
            use[key(p)] += 1

    node_id = {}
    nodes_out = []

    def get_node(p):
        k = key(p)
        if k not in node_id:
            node_id[k] = len(nodes_out)
            nodes_out.append(k)
        return node_id[k]

    # --- spezza ogni way negli archi tra incroci
    edges = []            # (a, b, pts, flags, cls, name, spazio)
    stats = Counter()
    for wi, (tags, pts) in enumerate(road_ways):
        # togli punti ripetuti
        clean = [pts[0]]
        for p in pts[1:]:
            if key(p) != key(clean[-1]):
                clean.append(p)
        if len(clean) < 2:
            continue
        flags = way_flags(tags)
        base_cls = surface_class(tags)
        ck_track = bool(flags & F_CYCLE_TRACK)
        ck_lane = bool(flags & F_CYCLE_LANE)

        # quanta parte di questa strada ha le rotaie dentro
        mlat, mlon = m_per_deg(clean[0][0])
        wlen = sum(seg_len_m(clean[i], clean[i + 1], mlat, mlon)
                   for i in range(len(clean) - 1)) or 1.0
        ti = tram_on.get(wi)
        rail_live = ti['live'] if ti else 0.0
        rail_dead = ti['dead'] if ti else 0.0
        if rail_live / wlen > 0.25:
            flags |= F_TRAM_LIVE
        if rail_dead / wlen > 0.25:
            flags |= F_TRAM_DEAD
        # rotaie vicine ma di un'altra carreggiata: informazione, non penalita'
        if not (flags & (F_TRAM_LIVE | F_TRAM_DEAD)):
            _l, _d, own = tram_relation(clean, tram)
            if own or _l > 0 or _d > 0:
                flags |= F_TRAM_OWN

        # Spazio accanto alle rotaie: stimato dalla larghezza della carreggiata
        # e da quanto i binari sono spostati dall'asse. Serve a non evitare
        # per principio ogni strada con le rotaie.
        spazio = SP_NON_PERTINENTE
        if flags & (F_TRAM_LIVE | F_TRAM_DEAD):
            spazio, larg, libero, dichiarata = spazio_accanto_rotaie(
                tags, ti['n_linee'] if ti else 1, ti['scarto'] if ti else 0.0,
                senso_unico=bool(flags & (F_ONEWAY_FW | F_ONEWAY_BW)))
            flags |= F_STIMA_SPAZIO
            if dichiarata:
                stats['larghezza_dichiarata'] += 1

        # classe finale
        if base_cls == 4:
            cls = 4                      # il pave' pesa piu' della ciclabile
        elif base_cls == 3:
            cls = 3
        elif flags & (F_TRAM_LIVE | F_TRAM_DEAD):
            if ck_track:
                cls = 1                  # pista protetta: i binari non ti toccano
            elif spazio == SP_SI:
                cls = 2                  # si passa a lato delle rotaie
            else:
                cls = 5
        elif ck_track or ck_lane:
            cls = 1
        else:
            cls = 2
        name = tags.get('name') or ''

        # dentro un parco?
        if parks and polyline_in_parks(clean, parks):
            flags |= F_PARK
        # aree in cui non si passa: cimiteri, zone militari, cantieri
        if vietate:
            nome_area = dentro_area(clean, vietate)
            if nome_area:
                flags |= F_AREA_VIETATA
                stats['in_area_vietata'] += 1
                stats['area:' + nome_area[:40]] += 1
        if riservate and not (flags & F_AREA_VIETATA):
            if dentro_area(clean, riservate):
                flags |= F_ACCESSO_PRIV
                stats['in_area_riservata'] += 1
        if tags.get('access') in ('private', 'no', 'permit', 'customers'):
            flags |= F_ACCESSO_PRIV
        # Le strade di servizio non sono vie di passaggio: senza questo, il
        # percorso taglia per cortili, parcheggi e viali interni (e' cosi' che
        # era finito dentro il cimitero).
        if tags.get('highway') == 'service':
            sv = tags.get('service')
            if sv in SERV_PRIVATO:
                flags |= F_SERV_PRIVATO
                stats['servizio_privato'] += 1
            elif not tags.get('name'):
                flags |= F_SERV_INTERNO
                stats['servizio_interno'] += 1

        # correzioni verificate in bici: valgono piu' di ogni stima
        if correzioni:
            corr = cerca_correzione(correzioni, name, clean)
            if corr:
                cambiato = False
                if corr.get('spazio') is True:
                    if spazio and spazio != SP_SI:
                        spazio = SP_SI
                        if cls == 5:
                            cls = 2
                        cambiato = True
                        stats['corretto_spazio_si'] += 1
                elif corr.get('spazio') is False:
                    if spazio and spazio != SP_NO:
                        spazio = SP_NO
                        cls = 5
                        cambiato = True
                        stats['corretto_spazio_no'] += 1
                if corr.get('fondo'):
                    solo = corr.get('solo_se')
                    if solo is None or cls == int(solo):
                        cls = int(corr['fondo'])
                        cambiato = True
                        stats['corretto_fondo'] += 1
                if cambiato:
                    flags |= F_CONFERMATO
                    flags &= ~F_STIMA_SPAZIO

        cut = [0]
        for i in range(1, len(clean) - 1):
            if use[key(clean[i])] > 1:
                cut.append(i)
        cut.append(len(clean) - 1)
        for ci in range(len(cut) - 1):
            seg = clean[cut[ci]:cut[ci + 1] + 1]
            if len(seg) < 2:
                continue
            a, b = get_node(seg[0]), get_node(seg[-1])
            if a == b and len(seg) == 2:
                continue
            edges.append((a, b, seg, flags, cls, name, spazio))

    if verbose:
        print(f'  nodi: {len(nodes_out)}   archi: {len(edges)}')

    # --- quote
    eles = []
    for (lat, lon) in nodes_out:
        eles.append(int(round(dem.at(lat, lon))) if dem else 0)

    # --- POI
    pois = []
    for tags, lat, lon in nodes:
        t = None
        hw, am = tags.get('highway'), tags.get('amenity')
        if hw in POI_TYPES:
            t = POI_TYPES[hw]
        elif am in POI_TYPES:
            t = POI_TYPES[am]
        elif tags.get('shop') == 'bicycle':
            t = POI_TYPES['bicycle_shop']
        elif tags.get('barrier'):
            if tags.get('barrier') in ('gate', 'bollard', 'cycle_barrier',
                                       'block', 'lift_gate', 'chain'):
                t = POI_TYPES['barrier']
        if t:
            pois.append((lat, lon, t))

    if verbose:
        print(f'  punti utili (semafori, fontanelle, ecc.): {len(pois)}')
        c = Counter(e[4] for e in edges)
        tot = sum(c.values()) or 1
        lbl = {1: 'ciclabile', 2: 'asfalto', 3: 'sterrato', 4: "pave'",
               5: 'binari in carreggiata'}
        for k in sorted(c):
            print(f'    classe {k} {lbl[k]:22s} {c[k]:6d}  {100*c[k]/tot:5.1f}%')
        nt = sum(1 for e in edges if e[3] & F_TRAM_LIVE)
        nd = sum(1 for e in edges if e[3] & F_TRAM_DEAD)
        print(f'    archi con rotaie attive parallele: {nt}, dismesse: {nd}')
        sp = Counter(e[6] for e in edges if len(e) > 6 and e[6])
        et = {SP_SI: 'ci passa una bici', SP_STRETTO: 'stretto', SP_NO: 'non ci passa'}
        for k in sorted(sp):
            print(f'    spazio accanto alle rotaie, {et.get(k, k):22s} {sp[k]:5d}')
        if stats:
            print('    note:')
            for k, v in sorted(stats.items()):
                if not k.startswith('area:'):
                    print(f'      {k}: {v}')
            aree_n = [(k[5:], v) for k, v in stats.items() if k.startswith('area:')]
            for k, v in sorted(aree_n, key=lambda x: -x[1])[:6]:
                print(f'      dentro {k}: {v} tratti')

    return nodes_out, eles, edges, pois


def polyline_in_parks(pts, parks):
    """Vero se la polilinea passa dentro un parco.

    Prova piu' punti e non solo quello centrale: un tratto che finisce sul
    bordo del poligono altrimenti sfuggirebbe.
    """
    n = len(pts)
    probes = {pts[n // 2]}
    for f in (0.25, 0.5, 0.75):
        probes.add(pts[min(n - 1, int(f * n))])
    # anche i punti a meta' dei segmenti centrali, per tratti di soli 2 vertici
    if n >= 2:
        a, b = pts[0], pts[-1]
        probes.add(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    for p in probes:
        for bbox, poly in parks:
            if not (bbox[0] <= p[0] <= bbox[2] and bbox[1] <= p[1] <= bbox[3]):
                continue
            if point_in_poly(p, poly):
                return True
    return False


def point_in_poly(p, poly):
    y, x = p
    inside = False
    n = len(poly)
    for i in range(n):
        y1, x1 = poly[i]
        y2, x2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xx = x1 + (y - y1) / (y2 - y1) * (x2 - x1)
            if x < xx:
                inside = not inside
    return inside


AREE_VIETATE = {
    ('landuse', 'cemetery'), ('landuse', 'military'), ('landuse', 'quarry'),
    ('landuse', 'landfill'), ('landuse', 'construction'),
    ('amenity', 'grave_yard'), ('amenity', 'prison'),
}
AREE_RISERVATE = {
    ('amenity', 'hospital'), ('amenity', 'school'), ('amenity', 'university'),
    ('amenity', 'kindergarten'), ('amenity', 'college'),
}


def collect_aree(ways):
    """Poligoni in cui il percorso non deve entrare, o solo se e' la meta.

    Nasce da un errore vero: il navigatore proponeva i viali interni del
    Cimitero Monumentale, chiusi di notte e non fatti per passare.
    """
    vietate, riservate = [], []
    for tags, pts in ways:
        if len(pts) < 4:
            continue
        coppie = {(k, v) for k, v in tags.items()}
        dove = None
        if coppie & AREE_VIETATE:
            dove = vietate
        elif coppie & AREE_RISERVATE:
            dove = riservate
        if dove is None:
            continue
        # un ex cimitero oggi e' spesso un giardino: non va chiuso
        nome_l = (tags.get('name') or '').strip().lower()
        if nome_l.startswith('ex ') or nome_l.startswith('ex-'):
            continue
        lats = [p[0] for p in pts]
        lons = [p[1] for p in pts]
        dove.append(((min(lats), min(lons), max(lats), max(lons)), pts,
                     tags.get('name') or ''))
    return vietate, riservate


def dentro_area(pts, aree):
    """Nome dell'area che contiene la polilinea, altrimenti None."""
    n = len(pts)
    probes = [pts[n // 2]]
    for f in (0.3, 0.7):
        probes.append(pts[min(n - 1, int(f * n))])
    for p in probes:
        for bbox, poly, nome in aree:
            if not (bbox[0] <= p[0] <= bbox[2] and bbox[1] <= p[1] <= bbox[3]):
                continue
            if point_in_poly(p, poly):
                return nome or '(area senza nome)'
    return None


def collect_parks(ways):
    out = []
    for tags, pts in ways:
        if tags.get('leisure') in ('park', 'garden', 'nature_reserve') or \
                tags.get('landuse') in ('forest', 'grass', 'village_green') or \
                tags.get('natural') == 'wood':
            if len(pts) >= 4:
                lats = [p[0] for p in pts]
                lons = [p[1] for p in pts]
                out.append(((min(lats), min(lons), max(lats), max(lons)), pts))
    return out


# ---------------------------------------------------------------- scrittura

def carica_correzioni(path='correzioni.json'):
    """Le note di fine giro: com'era la strada davvero."""
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return json.load(fh).get('tratti', [])


def cerca_correzione(correzioni, name, pts):
    """La correzione che riguarda questo tratto, se c'e'.

    Un tratto si indica col nome della via piu' un riquadro, oppure col nome
    piu' un centro e un raggio.
    """
    nn = (name or '').lower()
    mid = pts[len(pts) // 2]
    for c in correzioni:
        via = (c.get('via') or '').lower()
        if via and via not in nn and nn not in via:
            continue
        bb = c.get('bbox')
        if bb and not (bb[0] <= mid[0] <= bb[2] and bb[1] <= mid[1] <= bb[3]):
            continue
        centro = c.get('centro')
        if centro:
            mlat, mlon = m_per_deg(mid[0])
            if math.hypot((mid[1] - centro[1]) * mlon,
                          (mid[0] - centro[0]) * mlat) > c.get('raggio_m', 300):
                continue
        return c
    return None


MAGIC = b"BTG2"


def write_binary(path, nodes, eles, edges, pois):
    """Formato BTG2: come BTG1 ma con i flag a 32 bit e, per ogni tratto, il
    codice dello spazio accanto alle rotaie."""
    name_off, names_blob = {}, bytearray()

    def name_index(s):
        if not s:
            return 0xFFFFFFFF
        if s not in name_off:
            name_off[s] = len(names_blob)
            names_blob.extend(s.encode('utf-8') + b'\0')
        return name_off[s]

    pts_blob = bytearray()
    edge_rows = []
    for row in edges:
        a, b, seg, flags, cls, name = row[:6]
        spazio = row[6] if len(row) > 6 else 0
        off = len(pts_blob) // 8
        mlat, mlon = m_per_deg(seg[0][0])
        L = 0.0
        for i in range(len(seg) - 1):
            L += seg_len_m(seg[i], seg[i + 1], mlat, mlon)
        for p in seg:
            pts_blob.extend(struct.pack('<ii', int(round(p[0] * 1e7)),
                                        int(round(p[1] * 1e7))))
        edge_rows.append((a, b, off, name_index(name), flags & 0xFFFFFFFF,
                          len(seg), min(65535, int(round(L))), cls, spazio))

    lats = [n[0] for n in nodes] or [45.07]
    lons = [n[1] for n in nodes] or [7.68]
    header = struct.pack('<4sHHIIIIIIiiii20x', MAGIC, 2, 0,
                         len(nodes), len(edge_rows), len(pts_blob) // 8,
                         len(name_off), len(names_blob), len(pois),
                         int(min(lats) * 1e7), int(min(lons) * 1e7),
                         int(max(lats) * 1e7), int(max(lons) * 1e7))
    with open(path, 'wb') as fh:
        fh.write(header)
        for (lat, lon), e in zip(nodes, eles):
            fh.write(struct.pack('<iih', int(round(lat * 1e7)),
                                 int(round(lon * 1e7)),
                                 max(-32000, min(32000, e))))
        for r in edge_rows:
            # a, b, pts, nome, flag, numero punti, lunghezza, classe, spazio
            fh.write(struct.pack('<IIIIIHHBB2x', *r))
        fh.write(pts_blob)
        fh.write(names_blob)
        for (lat, lon, t) in pois:
            fh.write(struct.pack('<iiB', int(round(lat * 1e7)),
                                 int(round(lon * 1e7)), t))
    return os.path.getsize(path)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input', nargs='+', help='estratti OSM (json/xml, anche .gz)')
    ap.add_argument('-o', '--output', default='grafo.bin')
    ap.add_argument('--dem', default='dem.bin')
    ap.add_argument('--aree', default=None, help='estratto con cimiteri, ospedali, scuole')
    ap.add_argument('--correzioni', default='correzioni.json')
    args = ap.parse_args()

    all_ways, all_nodes = [], []
    for p in args.input:
        print(f'leggo {p} ...')
        w, n = parse_input(p)
        print(f'  way: {len(w)}  nodi con tag: {len(n)}')
        all_ways += w
        all_nodes += n

    aree_ways = []
    if args.aree and os.path.exists(args.aree):
        print(f'leggo {args.aree} ...')
        aree_ways, _ = parse_input(args.aree)
        print(f'  poligoni e strade: {len(aree_ways)}')
        all_ways += [(t, p) for t, p in aree_ways if t.get('highway')]

    dem = Dem(args.dem) if os.path.exists(args.dem) else None
    if not dem:
        print('ATTENZIONE: dem.bin assente, quote a zero')

    parks = collect_parks(all_ways + aree_ways)
    vietate, riservate = collect_aree(aree_ways or all_ways)
    print(f'parchi: {len(parks)}   aree vietate: {len(vietate)}   '
          f'aree riservate: {len(riservate)}')

    correzioni = carica_correzioni(args.correzioni)
    if correzioni:
        print(f'correzioni verificate in bici: {len(correzioni)}')

    print('costruisco il grafo ...')
    nodes, eles, edges, pois = build(all_ways, all_nodes, dem, parks,
                                     vietate=vietate, riservate=riservate,
                                     correzioni=correzioni)
    size = write_binary(args.output, nodes, eles, edges, pois)
    print(f'scritto {args.output}: {size/1e6:.2f} MB')


if __name__ == '__main__':
    main()

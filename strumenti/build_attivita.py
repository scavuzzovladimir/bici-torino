#!/usr/bin/env python3
"""Da CSV di OpenStreetMap al file binario delle attivita' (BTP1).

Il CSV arriva da Overpass in questa forma, separata da tabulazioni e senza
intestazione:

    tipo  id  lat  lon  nome  amenity  shop  tourism  leisure  office
    healthcare  craft

Di ogni attivita' al telefono servono tre cose: come si chiama, dove sta, e di
che genere e'. Il genere si riduce a un codice, perche' l'app ci attacca
l'etichetta italiana, i sinonimi per la ricerca e l'icona: la tabella delle
etichette sta solo nell'app, quella dei tag solo qui.
"""
import collections, struct, sys, unicodedata

# codice: (chiave OSM, valori). L'ordine conta: il primo che combacia vince.
CATEGORIE = [
    ( 1, 'amenity',    {'restaurant'}),
    ( 2, 'amenity',    {'bar', 'pub', 'biergarten'}),
    ( 3, 'amenity',    {'cafe'}),
    ( 4, 'amenity',    {'fast_food', 'food_court'}),
    ( 5, 'amenity',    {'ice_cream'}),
    ( 6, 'shop',       {'bakery', 'pastry', 'confectionery'}),
    ( 7, 'shop',       {'supermarket', 'convenience', 'food', 'frozen_food',
                        'health_food', 'organic', 'discount'}),
    (50, 'shop',       {'greengrocer', 'butcher', 'deli', 'cheese', 'seafood',
                        'alcohol', 'beverages', 'wine', 'coffee', 'chocolate',
                        'pasta', 'tea', 'farm', 'spices', 'nuts', 'honey',
                        'dairy', 'confectionery_shop'}),
    ( 8, 'amenity',    {'pharmacy'}),
    ( 9, 'amenity',    {'hospital'}),
    (10, 'amenity',    {'doctors', 'clinic', 'dentist'}),
    (11, 'healthcare',  None),          # qualunque valore
    (12, 'amenity',    {'veterinary'}),
    (13, 'amenity',    {'bank'}),
    (14, 'amenity',    {'atm', 'bureau_de_change'}),
    (15, 'amenity',    {'post_office'}),
    (16, 'amenity',    {'police'}),
    (17, 'amenity',    {'fire_station'}),
    (18, 'amenity',    {'townhall', 'public_building', 'courthouse',
                        'embassy', 'prison'}),
    (19, 'amenity',    {'library'}),
    (20, 'amenity',    {'cinema'}),
    (21, 'amenity',    {'theatre', 'music_venue', 'arts_centre',
                        'concert_hall', 'nightclub', 'casino'}),
    (22, 'tourism',    {'museum', 'gallery'}),
    (23, 'tourism',    {'attraction', 'viewpoint', 'artwork', 'information'}),
    (24, 'tourism',    {'hotel', 'hostel', 'guest_house', 'motel',
                        'apartment', 'bed_and_breakfast', 'camp_site'}),
    (25, 'amenity',    {'place_of_worship'}),
    (26, 'amenity',    {'school', 'kindergarten', 'childcare'}),
    (27, 'amenity',    {'university', 'college', 'language_school',
                        'driving_school', 'music_school', 'research_institute'}),
    (28, 'leisure',    {'park', 'garden', 'dog_park', 'nature_reserve',
                        'common', 'village_green'}),
    (29, 'leisure',    {'playground'}),
    (30, 'leisure',    {'sports_centre', 'fitness_centre', 'fitness_station',
                        'pitch', 'stadium', 'track', 'horse_riding',
                        'golf_course', 'sports_hall'}),
    (31, 'leisure',    {'swimming_pool', 'water_park'}),
    (32, 'amenity',    {'bicycle_parking', 'bicycle_rental',
                        'bicycle_repair_station'}),
    (33, 'shop',       {'bicycle'}),
    (34, 'amenity',    {'parking', 'parking_space', 'motorcycle_parking',
                        'parking_entrance'}),
    (35, 'amenity',    {'fuel', 'charging_station'}),
    (36, 'amenity',    {'bus_station', 'ferry_terminal', 'taxi', 'car_rental',
                        'car_sharing'}),
    (37, 'shop',       {'hairdresser', 'beauty', 'massage', 'tattoo',
                        'cosmetics', 'optician', 'hearing_aids', 'perfumery',
                        'chemist', 'herbalist', 'nail_salon', 'barber',
                        'medical_supply'}),
    (38, 'shop',       {'clothes', 'shoes', 'bag', 'jewelry', 'watches',
                        'boutique', 'fabric', 'sewing', 'leather',
                        'second_hand', 'charity', 'tailor', 'sports',
                        'outdoor', 'fashion_accessories', 'underwear',
                        'baby_goods', 'wool'}),
    (39, 'shop',       {'books', 'newsagent', 'stationery', 'art',
                        'musical_instrument', 'music', 'video', 'games',
                        'toys', 'photo', 'gift', 'antiques', 'collector',
                        'video_games', 'craft', 'party'}),
    (40, 'shop',       {'hardware', 'doityourself', 'paint', 'trade',
                        'electrical', 'garden_centre', 'florist', 'doors',
                        'window_blind', 'glaziery', 'fireplace', 'tiles',
                        'building_materials', 'energy'}),
    (41, 'shop',       {'furniture', 'houseware', 'interior_decoration',
                        'kitchen', 'bed', 'curtain', 'carpet', 'lighting',
                        'appliance', 'bathroom_furnishing', 'furnishing'}),
    (42, 'shop',       {'electronics', 'computer', 'mobile_phone', 'hifi',
                        'telecommunication'}),
    (43, 'shop',       {'car', 'car_repair', 'car_parts', 'motorcycle',
                        'tyres', 'motorcycle_repair', 'bicycle_repair',
                        'car_service', 'truck'}),
    (43, 'amenity',    {'car_wash', 'vehicle_inspection', 'driving_school_car'}),
    (44, 'shop',       {'laundry', 'dry_cleaning', 'copyshop', 'funeral_directors',
                        'locksmith', 'travel_agency', 'pet', 'pet_grooming',
                        'tobacco', 'e-cigarette', 'vacant', 'kiosk',
                        'bookmaker', 'money_lender', 'pawnbroker', 'storage_rental',
                        'rental', 'erotic', 'ticket', 'funeral_hall'}),
    (44, 'amenity',    {'parcel_locker', 'gambling', 'post_depot', 'luggage_locker',
                        'vending_machine', 'internet_cafe', 'photo_booth'}),
    (45, 'craft',      None),
    (46, 'office',     None),
    (47, 'amenity',    {'drinking_water', 'fountain', 'toilets', 'shelter',
                        'bench', 'waste_basket', 'recycling'}),
    (48, 'amenity',    {'marketplace', 'community_centre', 'social_facility',
                        'social_centre', 'events_venue', 'conference_centre',
                        'exhibition_centre', 'studio'}),
    (48, 'shop',       {'mall', 'department_store', 'variety_store', 'general',
                        'wholesale', 'supermarket_mall'}),
    (30, 'leisure',    {'dance', 'escape_game', 'bowling_alley', 'amusement_arcade',
                        'adult_gaming_centre', 'sauna', 'beach_resort',
                        'miniature_golf', 'ice_rink', 'trampoline_park'}),
]
ALTRO = 51
COL = {'tipo': 0, 'id': 1, 'lat': 2, 'lon': 3, 'nome': 4,
       'amenity': 5, 'shop': 6, 'tourism': 7, 'leisure': 8,
       'office': 9, 'healthcare': 10, 'craft': 11}

def categoria(c):
    for code, chiave, valori in CATEGORIE:
        v = c[COL[chiave]]
        if v and (valori is None or v in valori):
            return code
    return ALTRO

def pulisci(nome):
    nome = unicodedata.normalize('NFC', nome).strip()
    # qualche nome in OSM ha virgolette o spazi doppi
    nome = ' '.join(nome.replace('"', '').split())
    return nome[:80]

def leggi(path):
    fuori, visti = [], {}
    salti = collections.Counter()
    for riga in open(path, encoding='utf-8', errors='replace'):
        c = riga.rstrip('\n').split('\t')
        if len(c) < 12:
            salti['riga corta'] += 1; continue
        nome = pulisci(c[COL['nome']])
        if not nome or len(nome) < 2:
            salti['senza nome'] += 1; continue
        try:
            lat, lon = float(c[COL['lat']]), float(c[COL['lon']])
        except ValueError:
            salti['coordinate illeggibili'] += 1; continue
        if not (44.9 < lat < 45.3 and 7.4 < lon < 7.95):
            salti['fuori Torino'] += 1; continue
        cat = categoria(c)
        # Lo stesso posto compare spesso due volte: il nodo e il poligono
        # dell'edificio. Tengo il primo e scarto chi ha nome e categoria
        # uguali a meno di 60 m.
        k = (nome.lower(), cat)
        vicino = False
        for (la, lo) in visti.get(k, ()):
            if abs(la - lat) < 0.00055 and abs(lo - lon) < 0.00077:
                vicino = True; break
        if vicino:
            salti['doppione'] += 1; continue
        visti.setdefault(k, []).append((lat, lon))
        fuori.append((nome, lat, lon, cat))
    return fuori, salti

MAGIC = b'BTP1'
def scrivi(path, righe):
    # i nomi uguali condividono lo spazio nel blob
    off, blob = {}, bytearray()
    for (nome, _, _, _) in righe:
        if nome not in off:
            off[nome] = len(blob)
            blob += nome.encode('utf-8') + b'\0'
    # 24 byte di intestazione: magic, versione, riserva, numero, lunghezza blob
    testa = struct.pack('<4sHHII8x', MAGIC, 1, 0, len(righe), len(blob))
    assert len(testa) == 24, len(testa)
    corpo = bytearray()
    for (nome, lat, lon, cat) in righe:
        corpo += struct.pack('<iiIB3x', round(lat * 1e7), round(lon * 1e7),
                             off[nome], cat)
    open(path, 'wb').write(testa + bytes(corpo) + bytes(blob))
    return len(testa) + len(corpo) + len(blob)

def main():
    csv, uscita = sys.argv[1], sys.argv[2]
    righe, salti = leggi(csv)
    righe.sort(key=lambda r: (r[0].lower(), r[3]))
    n = scrivi(uscita, righe)
    print(f'{len(righe)} attivita in {n/1e6:.2f} MB')
    for k, v in salti.most_common():
        print(f'  scartate, {k}: {v}')
    c = collections.Counter(r[3] for r in righe)
    print(f'  categorie usate: {len(c)} su {ALTRO}')
    print(f'  senza categoria precisa: {c.get(ALTRO, 0)}')

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""CSV di prova per collaudare la ricerca delle attivita'.

Non sono i dati veri: sono pochi posti di Torino con le coordinate giuste,
piu' qualche caso costruito per mettere alla prova la ricerca (due posti con
lo stesso nome a distanze diverse, un nome che somiglia a una via).
"""
import sys

# tipo id lat lon nome amenity shop tourism leisure office healthcare craft
RIGHE = [
    # posti veri, coordinate da OpenStreetMap
    ('node', 1, 45.0684350, 7.6843506, 'Museo Egizio',            '', '', 'museum', '', '', '', ''),
    ('node', 2, 45.0687565, 7.6858770, 'Museo nazionale del Risorgimento italiano', '', '', 'museum', '', '', '', ''),
    ('node', 3, 45.0721817, 7.6865120, 'Armeria Reale',           '', '', 'museum', '', '', '', ''),
    ('node', 4, 45.0682769, 7.6823079, 'Intesa Sanpaolo',         'bank', '', '', '', '', '', ''),
    ('node', 5, 45.0710499, 7.6842380, 'Banca Sella',             'bank', '', '', '', '', '', ''),
    ('node', 6, 45.0689192, 7.6870089, 'Caffetteria Carlo Alberto','cafe', '', '', '', '', '', ''),
    ('way',  7, 45.0724492, 7.6892704, 'Giardini Reali',          '', '', '', 'park', '', '', ''),
    ('relation', 8, 45.0683758, 7.6870802, 'Biblioteca Nazionale Universitaria di Torino', 'library', '', '', '', '', '', ''),
    # casi costruiti
    ('node', 10, 45.0705, 7.6860, 'Poste Italiane',               'post_office', '', '', '', '', '', ''),
    ('node', 11, 45.0920, 7.7100, 'Poste Italiane',               'post_office', '', '', '', '', '', ''),
    ('node', 12, 45.0690, 7.6800, 'Cinema Massimo',               'cinema', '', '', '', '', '', ''),
    ('node', 13, 45.0580, 7.6700, 'Cinema Centrale',              'cinema', '', '', '', '', '', ''),
    ('node', 14, 45.0700, 7.6880, 'Farmacia Boniscontro',         'pharmacy', '', '', '', '', '', ''),
    ('node', 15, 45.0960, 7.7180, 'Farmacia della Stura',         'pharmacy', '', '', '', '', '', ''),
    ('node', 16, 45.0710, 7.6790, 'Carrefour Market',             '', 'supermarket', '', '', '', '', ''),
    ('node', 17, 45.0670, 7.6830, 'Bike Lab',                     '', 'bicycle', '', '', '', '', ''),
    ('node', 18, 45.0730, 7.6900, 'Ospedale Mauriziano',          'hospital', '', '', '', '', '', ''),
    # un nome che somiglia a una via: la via deve restare prima
    ('node', 19, 45.0650, 7.6770, 'Garibaldi',                    'bar', '', '', '', '', '', ''),
    # doppione: stesso nome e categoria a 20 m, va scartato
    ('way',  20, 45.0684400, 7.6843600, 'Museo Egizio',           '', '', 'museum', '', '', '', ''),
    # senza nome, va scartato
    ('node', 21, 45.0600, 7.6600, '',                             'bar', '', '', '', '', '', ''),
    # fuori Torino, va scartato
    ('node', 22, 45.4600, 9.1900, 'Duomo di Milano',              'place_of_worship', '', '', '', '', '', ''),
]

with open(sys.argv[1], 'w', encoding='utf-8') as f:
    for r in RIGHE:
        f.write('\t'.join(str(x) for x in r) + '\n')
print(f'{len(RIGHE)} righe di prova in {sys.argv[1]}')

# Come aggiornare i dati della mappa

I dati vengono da OpenStreetMap e non scadono in fretta: le piste ciclabili
nuove e i cantieri compaiono dopo qualche settimana. Rifarli ha senso una o due
volte l'anno, o quando noti che manca una via.

## 1. Scaricare l'estratto di Torino

I server pubblici di Overpass sono spesso saturi, quindi conviene procedere a
riquadri e insistere. Il modo piu' semplice e' chiedere a Claude di rifarlo:
lo script che ho usato scarica la citta' in 16 riquadri, salva ogni riquadro in
IndexedDB e alla fine produce un unico file `.json.gz`.

In alternativa, a mano su https://overpass-turbo.eu con questa query
(cambiando i quattro numeri del riquadro):

    [out:json][timeout:180];
    (
      way["highway"](45.000,7.565,45.148,7.785);
      way["railway"](45.000,7.565,45.148,7.785);
      way["disused:railway"](45.000,7.565,45.148,7.785);
      way["leisure"~"^(park|garden|nature_reserve)$"](45.000,7.565,45.148,7.785);
      node["highway"~"^(traffic_signals|crossing|stop|give_way)$"](45.000,7.565,45.148,7.785);
      node["amenity"~"^(drinking_water|bicycle_parking|bicycle_repair_station)$"](45.000,7.565,45.148,7.785);
      node["shop"="bicycle"](45.000,7.565,45.148,7.785);
    );
    out tags geom;

## 2. Convertire

    python3 build_graph.py torino.json.gz -o grafo.bin --dem dem.bin
    python3 -c "import base64; open('grafo.b64.txt','wb').write(base64.b64encode(open('grafo.bin','rb').read()))"

Lo script stampa quante strade finiscono in ogni classe: se i numeri cambiano
molto rispetto a prima, conviene guardare perche'.

## 3. Rimettere i file al loro posto

Sostituisci `grafo.b64.txt` nella cartella `sito/` e, se l'app e' pubblicata
online, ricarica quel file.

## Le quote (dem.b64.txt)

Non cambiano mai: sono il profilo del terreno, preso dal modello di elevazione
Terrarium (AWS Open Data) a circa 100 m di risoluzione, dal Po alla collina.
Non serve rifarle.

## Come vengono decise le classi

1. **pista ciclabile** - percorso ciclabile segnalato, su fondo liscio
2. **asfalto** - carreggiata normale, o con binari che hanno spazio a lato
3. **ghiaia o sterrato** - viali dei parchi, sentieri della collina
4. **pave'** - selciato (`surface=sett` e simili)
5. **binari in carreggiata** - rotaie dentro la corsia, parallele

Il punto delicato e' il 5. Le rotaie in OpenStreetMap sono mappate come linee a
parte, quindi la strada non dice "qui ci sono i binari": lo si deduce dalla
geometria. Ogni pezzo di rotaia viene assegnato alla **sola** carreggiata piu'
vicina e parallela (entro 12 m, meno di 25 gradi di scarto). Cosi' il
controviale accanto al corso, il marciapiede e la pista ciclabile non ereditano
i binari della carreggiata centrale. Gli attraversamenti quasi perpendicolari
non contano: in bici non sono un problema.

Resta fuori dalla portata dei dati una cosa, che va detta dall'uso: se tra le
rotaie e il marciapiede ci sia spazio per passare. La larghezza della strada da'
una stima; le correzioni verificate pedalando stanno in `correzioni.json` e
prevalgono sempre sulla stima.


## Le aree da non attraversare

`aree-torino.json` tiene i confini delle aree in cui il percorso non deve
entrare (cimiteri, zone militari, cantieri, cave, discariche, carceri) e di
quelle in cui si entra solo se sono la meta (ospedali, scuole, universita',
materne). Nasce da un errore vero: il navigatore proponeva i viali interni del
Cimitero Monumentale.

Il file si ricostruisce con Overpass. I server sono spesso saturi (502) o in
ricarica del database: conviene **una richiesta per categoria**, una alla volta,
provando i tre specchi in fila. Le richieste con piu' valori in un'unica regex
falliscono piu' spesso di quelle con un valore solo.

Specchi, in ordine di fortuna:

    https://overpass-api.de/api/interpreter
    https://overpass.kumi.systems/api/interpreter
    https://overpass.private.coffee/api/interpreter

Controllare sempre `osm3s.timestamp_osm_base` nella risposta: kumi e
private.coffee possono servire dati vecchi di mesi.

Riquadro di Torino e dintorni: `(45.000,7.565,45.148,7.785)`.

Una richiesta per categoria, nella forma:

    [out:json][timeout:120];
    (way["landuse"="cemetery"](45.000,7.565,45.148,7.785);
     relation["landuse"="cemetery"](45.000,7.565,45.148,7.785);
     way["amenity"="grave_yard"](45.000,7.565,45.148,7.785););
    out tags geom;

Le categorie, con quanto hanno dato il 2026-12-04:

| categoria | chiave | poligoni |
|---|---|---|
| cimiteri | `landuse=cemetery`, `amenity=grave_yard` | 21 |
| cantieri | `landuse=construction` | 66 |
| cave | `landuse=quarry` | 14 |
| discariche | `landuse=landfill` | 7 |
| zone militari | `landuse=military` | 37 |
| carceri | `amenity=prison` | 4 |
| ospedali | `amenity=hospital` | 26 |
| scuole | `amenity=school` | 304 |
| materne | `amenity=kindergarten` | 94 |
| universita' | `amenity=university`, `amenity=college` | 20 |

Di ogni elemento servono solo i tag `landuse`, `amenity`, `name`, `access`,
`barrier`, `opening_hours` e la geometria, arrotondata a sei decimali. Il
risultato va messo in un unico elenco di `{"t":"w","g":{tag},"p":[[lat,lon],...]}`,
lo stesso formato degli estratti OSM che legge `build_graph.py`.

Un ex cimitero oggi e' spesso un giardino: `collect_aree` scarta i nomi che
cominciano con "Ex ".

Poi si ricostruisce il grafo:

    python3 build_graph.py torino-completo.json.gz \
        --aree aree-torino.json --correzioni correzioni.json -o grafo.bin

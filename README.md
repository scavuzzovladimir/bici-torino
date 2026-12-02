# Bici Torino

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

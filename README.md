# Investigații de teren – Parc eolian Românești, lotul 1 (T5–T8), jud. Iași

Raport web static (GitHub Pages) pentru penetrările statice CPT/CPTu și forajele geotehnice ale lotului 1
(turbinele T5, T6, T7, T8). **Raport în lucru** – se completează pe măsura execuției CPT-urilor (3 / turbină).

## Structura
```
index.html              aplicația (HTML + CSS + JS, un singur fișier; Leaflet din cdnjs)
data.json               sinteza: turbine, foraje (fișe transcrise), CPT (sumar), CPT proiectate, surse  (scripts/build_data.py)
cpt.json                seriile CPT la pas 5 cm + straturi SBT + benzi de 1 m + corecții               (scripts/build_cpt.py)
date/CPT x-y.txt        datele corectate la pas 1 cm (Depth / qc / fs / u2 – format import CPeT-IT)
anim/                   animația 3D randată în QGIS 4.2.3 (MP4) + poster
fise/                   scanurile fișelor de foraj (T5–T8)
photos/                 fotografiile de teren (eticheta cu coordonatele GPS)
scripts/                build_cpt.py, build_data.py, build_gis.py, teste.csv, foraje.json, turbine.csv, cpt_proiectate.csv, poze.json
```

## Adăugarea unui CPT nou
1. Exportul Geo-Explorer `82-NN.csv` → folderul `raw/` (local, în afara repo-ului).
2. Un rând nou în `scripts/teste.csv` (fișier; CPT t/n; turbină; nr; lat/lon GPS de pe etichetă; sursa; motiv oprire; observații).
3. Fotografiile → `photos/` (scripts/poze.json).
4. `python3 scripts/build_cpt.py ...`, apoi `python3 scripts/build_data.py ...` (comenzile complete sunt în antetul scripturilor); commit + push → Pages se republică automat.

Corecția citirilor de la schimbarea tijelor, ipotezele interpretării (Robertson 2009/2010, γ din I_c, NH din fișa forajului)
și sursele coordonatelor / cotelor sunt descrise în secțiunea „Note și ipoteze” a paginii.

Executant: SC BBCGEOTECHNIC SRL.

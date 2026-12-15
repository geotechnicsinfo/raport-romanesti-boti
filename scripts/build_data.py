#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Construiește data.json (sinteza raportului web) pentru Parcul eolian Românești – jud. Iași, lotul 1 (T5–T8):
turbine (centru KML + cotă DEM), foraje (fișele transcrise), CPT proiectate / executate (sumar din cpt.json), poze, stadiu.
Rulare (după build_cpt.py și build_gis.py):
  python3 scripts/build_data.py --cpt cpt.json --foraje scripts/foraje.json --turbine scripts/turbine.csv \
          --plan scripts/cpt_proiectate.csv --poze scripts/poze.json --scena ../gis/scena.json --out .
"""
import argparse, csv, json, os, datetime
from pyproj import Transformer

LIGHT = ('id', 'turbina', 'nr', 'tip', 'fisier', 'test_nr', 'con', 'con_arie', 'con_tip', 'data', 'ora_start', 'ora_final',
         'operator', 'adancime', 'motiv_oprire', 'lat', 'lon', 'stereo70', 'coord_sursa', 'fata_de_centru', 'nota', 'gwl',
         'zero_dupa', 'n_pauze', 'corectii', 'date_txt', 'sumar', 'straturi_sbt', 'benzi_1m')


def slug(i):
    return i.replace('CPT ', '').replace('/', '-')


def main():
    ap = argparse.ArgumentParser()
    for k in ('cpt', 'foraje', 'turbine', 'plan', 'poze', 'scena', 'out'): ap.add_argument('--' + k, required=True)
    a = ap.parse_args()
    tr = Transformer.from_crs('EPSG:4326', 'EPSG:3844', always_xy=True)
    J = json.load(open(a.cpt, encoding='utf-8'))
    F = json.load(open(a.foraje, encoding='utf-8'))
    P = json.load(open(a.poze, encoding='utf-8'))
    SC = json.load(open(a.scena, encoding='utf-8'))
    plan = list(csv.DictReader(open(a.plan, encoding='utf-8-sig'), delimiter=';'))
    turb = list(csv.DictReader(open(a.turbine, encoding='utf-8-sig'), delimiter=';'))
    cpt = []
    for t in J['teste']:
        x = {k: t.get(k) for k in LIGHT}
        x['slug'] = slug(t['id'])
        x['poze'] = P.get(t['id'], [])
        cpt.append(x)
    exe = {t['id'] for t in cpt}
    proiectate = []
    for p in plan:
        E, N = tr.transform(float(p['lon']), float(p['lat']))
        proiectate.append({'id': p['id'], 'turbina': p['turbina'], 'azimut': float(p['azimut']), 'raza': float(p['raza_m']),
                           'lat': float(p['lat']), 'lon': float(p['lon']), 'stereo70': {'E': round(E, 2), 'N': round(N, 2)},
                           'executat': p['id'] in exe})
    foraje = []
    for f in F['foraje']:
        g = dict(f)
        g['slug'] = f['id']
        foraje.append(g)
    turbine = []
    for r in turb:
        tid = r['id']; E, N = tr.transform(float(r['lon']), float(r['lat']))
        cp = [t for t in cpt if t['turbina'] == tid]
        pp = [p for p in proiectate if p['turbina'] == tid]
        f = next((x for x in foraje if x['turbina'] == tid), None)
        turbine.append({'id': tid, 'lat': float(r['lat']), 'lon': float(r['lon']), 'stereo70': {'E': round(E, 2), 'N': round(N, 2)},
                        'cota_dem': SC['turbine'][tid]['teren'], 'sursa': r['sursa'],
                        'foraj': f['id'] if f else None, 'cpt_executate': [t['id'] for t in cp], 'cpt_proiectate': len(pp),
                        'ml_cpt': round(sum(t['adancime'] for t in cp), 2)})
    data = {
        'proiect': {
            'titlu': 'Investigații de teren – Parc eolian Românești, lotul 1',
            'proiect': 'Parc eolian Românești – jud. Iași, lotul 1 (turbinele T5, T6, T7, T8)',
            'amplasament': 'jud. Iași (etichetele de teren: „Lețcani, jud. Iași”)',
            'beneficiar': 'GEOSOND S.A.',
            'executant': 'SC BBCGEOTECHNIC SRL',
            'tip_lucrari': 'Penetrări statice CPT / CPTu (3 în jurul fiecărei turbine, la ~12 m de centru, la 120°) și foraje geotehnice de 30 m în centrul turbinelor',
            'stare': 'Raport în lucru – se completează pe măsura execuției penetrărilor.',
            'generat': datetime.date.today().isoformat(),
            'perioada_cpt': J['meta']['perioada'],
            'perioada_foraje': {'de_la': min(f['data'] for f in foraje), 'pana_la': max(f['data'] for f in foraje)},
        },
        'turbine': turbine,
        'foraje': foraje,
        'litologie': F['litologie'],
        'cpt': {'meta': J['meta'], 'teste': cpt},
        'cpt_proiectate': proiectate,
        'surse': {
            'foraje': F['_sursa'],
            'turbine': 'Centrele turbinelor: „Lot1 T5, T6, T7, T8.kml” (Proiect Eolian Iași – loturi implementare, AC 76 – 22 turbine).',
            'cpt_proiectate': 'Pozițiile proiectate: 3 CPT / turbină la 12 m de centru, azimut 0° / 120° / 240° (KMZ „Romanesti Iasi – Lot 1 – CPT”).',
            'cpt_pozitii': 'Pozițiile CPT executate: coordonatele GPS scrise pe eticheta de teren (fotografii), rotunjite la 0,1″ (≈ 3 m N–S, ≈ 2 m E–V).',
            'cote': 'Cote teren aproximative din Copernicus GLO-30 (model digital de suprafață, pas 30 m, interpolat; precizie ±2–4 m) – orientative, de înlocuit cu cotele topografice.',
            'animatie': 'Animație randată în QGIS 4.2.3 (vedere 3D: teren Copernicus GLO-30 drapat cu ortofoto Esri World Imagery; coloanele CPT și foraje construite din datele acestui raport).',
        },
    }
    with open(os.path.join(a.out, 'data.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(',', ':'))
    print('scris data.json', os.path.getsize(os.path.join(a.out, 'data.json')) // 1024, 'kB;', len(cpt), 'CPT,', len(foraje), 'foraje')


if __name__ == '__main__':
    main()

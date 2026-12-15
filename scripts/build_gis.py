#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pachet GIS (EPSG:3844 – Stereo 70) pentru animația 3D QGIS a lotului 1 Românești (T5–T8):
  romanesti_3d.gpkg  – turbine, cpt_proiectate, cpt_executate, foraje, coloane_3d (prisme pentru vederea 3D),
                       tije_3d, nh_3d, cerc_12m, etichete
  dem_cop30_3844.tif – Copernicus GLO-30 (DSM, cote elipsoid→geoid EGM2008), reproiectat Stereo 70, pas 5 m (biliniar)

Coloanele 3D sunt „ridicate” deasupra terenului (reprezentare uzuală pentru profile de teren în 3D):
pentru fiecare turbină, adâncimea 0 a tuturor coloanelor ei este la aceeași cotă Z_T = teren(centru) + 32 m,
iar adâncimea d se află la Z_T − d (scara adâncimii 1:1, fără exagerare). O tijă subțire leagă baza fiecărei
coloane de punctul real de pe teren. CPT: secțiuni de 0,25 m colorate după zona SBT (Robertson), cu raza
proporțională cu q_c (r = 0,6 + 0,25·q_c [m], max. 3 m). Forajele: coloana litologică din fișă (r = 1,8 m).
Rulare: python3 scripts/build_gis.py --cpt cpt.json --foraje scripts/foraje.json --turbine scripts/turbine.csv \
        --plan scripts/cpt_proiectate.csv --dem cop30.tif --out gis
"""
import argparse, csv, json, math, os
import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
from pyproj import Transformer
from shapely.geometry import Point, Polygon
import geopandas as gpd

LIFT = 32.0       # m – cota „adâncimii 0” deasupra terenului de la centrul turbinei
SLICE = 0.25      # m – grosimea secțiunilor CPT
NSEG = 20


def circle(x, y, r, n=NSEG):
    return Polygon([(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)])


def ring(x, y, r, w):
    return circle(x, y, r + w / 2, 72).difference(circle(x, y, r - w / 2, 72))


def main():
    ap = argparse.ArgumentParser()
    for k in ('cpt', 'foraje', 'turbine', 'plan', 'dem', 'out'): ap.add_argument('--' + k, required=True)
    ap.add_argument('--gpkg', default='romanesti_3d.gpkg')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tr = Transformer.from_crs('EPSG:4326', 'EPSG:3844', always_xy=True)
    J = json.load(open(a.cpt, encoding='utf-8'))
    F = json.load(open(a.foraje, encoding='utf-8'))
    turb = {r['id']: tr.transform(float(r['lon']), float(r['lat'])) for r in csv.DictReader(open(a.turbine, encoding='utf-8-sig'), delimiter=';')}
    plan = list(csv.DictReader(open(a.plan, encoding='utf-8-sig'), delimiter=';'))

    # ---------- DEM ----------
    xs = [p[0] for p in turb.values()]; ys = [p[1] for p in turb.values()]
    pad = 900.0
    x0, x1 = math.floor((min(xs) - pad) / 5) * 5, math.ceil((max(xs) + pad) / 5) * 5
    y0, y1 = math.floor((min(ys) - pad) / 5) * 5, math.ceil((max(ys) + pad) / 5) * 5
    W, H = int((x1 - x0) / 5), int((y1 - y0) / 5)
    dst_tr = from_origin(x0, y1, 5, 5)
    dem = np.zeros((H, W), dtype='float32')
    with rasterio.open(a.dem) as s:
        reproject(rasterio.band(s, 1), dem, src_transform=s.transform, src_crs=s.crs, dst_transform=dst_tr,
                  dst_crs='EPSG:3844', resampling=Resampling.bilinear)
    prof = dict(driver='GTiff', height=H, width=W, count=1, dtype='float32', crs='EPSG:3844', transform=dst_tr,
                compress='deflate', predictor=3, tiled=True, blockxsize=256, blockysize=256, nodata=-9999)
    demp = os.path.join(a.out, 'dem_cop30_3844.tif')
    with rasterio.open(demp, 'w', **prof) as d:
        d.write(dem, 1)
        d.update_tags(SURSA='Copernicus GLO-30 DEM (DSM), tile N47 E027; reproiectat EPSG:3844 pas 5 m, biliniar')
    print('DEM', W, 'x', H, 'extent', x0, y0, x1, y1, 'cote', float(dem.min()), float(dem.max()))

    def z_at(x, y):
        c = (x - x0) / 5 - 0.5; r = (y1 - y) / 5 - 0.5
        c0, r0 = int(math.floor(c)), int(math.floor(r)); fc, fr = c - c0, r - r0
        v = dem[r0:r0 + 2, c0:c0 + 2]
        return float(v[0, 0] * (1 - fc) * (1 - fr) + v[0, 1] * fc * (1 - fr) + v[1, 0] * (1 - fc) * fr + v[1, 1] * fc * fr)

    gT = {t: z_at(*p) for t, p in turb.items()}
    ZT = {t: g + LIFT for t, g in gT.items()}
    crs = 'EPSG:3844'
    gp = os.path.join(a.out, a.gpkg)
    if os.path.exists(gp): os.remove(gp)

    # ---------- puncte ----------
    exec_ids = {t['id'] for t in J['teste']}
    rows = [{'id': t, 'cota_teren': round(gT[t], 1), 'geometry': Point(*turb[t])} for t in sorted(turb)]
    gpd.GeoDataFrame(rows, crs=crs).to_file(gp, layer='turbine', driver='GPKG')
    rows = []
    for p in plan:
        x, y = tr.transform(float(p['lon']), float(p['lat']))
        st = 'executat' if (p['id'] in exec_ids) else 'de executat'
        rows.append({'id': p['id'], 'turbina': p['turbina'], 'azimut': float(p['azimut']), 'stare': st, 'geometry': Point(x, y)})
    gpd.GeoDataFrame(rows, crs=crs).to_file(gp, layer='cpt_proiectate', driver='GPKG')
    rows = [{'id': t['id'], 'turbina': t['turbina'], 'tip': t['tip'], 'con_cm2': t['con_arie'], 'data': t['data'],
             'adancime': t['adancime'], 'qc_med': t['sumar']['qc_med'], 'cota_teren': round(z_at(t['stereo70']['E'], t['stereo70']['N']), 1),
             'geometry': Point(t['stereo70']['E'], t['stereo70']['N'])} for t in J['teste']]
    gpd.GeoDataFrame(rows, crs=crs).to_file(gp, layer='cpt_executate', driver='GPKG')
    rows = [{'id': 'F ' + f['id'], 'turbina': f['turbina'], 'data': f['data'], 'adancime': f['adancime'],
             'nh': f['nh'], 'geometry': Point(*turb[f['turbina']])} for f in F['foraje']]
    gpd.GeoDataFrame(rows, crs=crs).to_file(gp, layer='foraje', driver='GPKG')

    # ---------- coloane 3D ----------
    col, tije = [], []
    lit = F['litologie']
    for f in F['foraje']:
        x, y = turb[f['turbina']]; Z = ZT[f['turbina']]
        for de, la, k, desc in f['strate']:
            col.append({'obiect': 'foraj', 'id': 'F ' + f['id'], 'turbina': f['turbina'], 'de': de, 'la': la, 'clasa': 'L_' + k,
                        'descriere': desc, 'culoare': lit[k]['culoare'], 'z_base': round(Z - la, 3), 'h': round(la - de, 3),
                        'geometry': circle(x, y, 1.8)})
        tije.append({'id': 'F ' + f['id'], 'z_base': round(gT[f['turbina']] - 1.0, 3), 'h': round(Z - f['adancime'] - gT[f['turbina']] + 1.0, 3),
                     'geometry': circle(x, y, 0.35, 12)})
    cols = J['meta']['sbt_culori']
    for t in J['teste']:
        x, y = t['stereo70']['E'], t['stereo70']['N']; Z = ZT[t['turbina']]; g = z_at(x, y)
        z, qc, ic = t['z'], t['qc'], t['Ic']
        dep = t['adancime']; d = 0.0
        while d < dep - 1e-6:
            d2 = min(d + SLICE, dep)
            idx = [i for i, zz in enumerate(z) if d < zz <= d2 + 1e-9]
            q = [qc[i] for i in idx if qc[i] is not None]; c = [ic[i] for i in idx if ic[i] is not None]
            qm = sum(q) / len(q) if q else 0.5
            zone = next((s['zona'] for s in t['straturi_sbt'] if s['de'] <= (d + d2) / 2 < s['la'] + 1e-9), t['straturi_sbt'][-1]['zona'])
            r = min(3.0, 0.6 + 0.25 * max(qm, 0))
            col.append({'obiect': 'cpt', 'id': t['id'], 'turbina': t['turbina'], 'de': round(d, 2), 'la': round(d2, 2), 'clasa': f'S{zone}',
                        'descriere': J['meta']['sbt'][str(zone)], 'culoare': cols[str(zone)], 'qc': round(qm, 2),
                        'z_base': round(Z - d2, 3), 'h': round(d2 - d, 3), 'geometry': circle(x, y, r)})
            d = d2
        tije.append({'id': t['id'], 'z_base': round(g - 1.0, 3), 'h': round(Z - dep - g + 1.0, 3), 'geometry': circle(x, y, 0.3, 12)})
    gpd.GeoDataFrame(col, crs=crs).to_file(gp, layer='coloane_3d', driver='GPKG')
    gpd.GeoDataFrame(tije, crs=crs).to_file(gp, layer='tije_3d', driver='GPKG')
    # pinii CPT-urilor neexecutate (pe teren)
    pins = []
    for p in plan:
        if p['id'] in exec_ids or p['turbina'] == 'T6': continue
        x, y = tr.transform(float(p['lon']), float(p['lat'])); g = z_at(x, y)
        pins.append({'id': p['id'], 'z_base': round(g - 0.5, 3), 'h': 5.0, 'geometry': circle(x, y, 0.7, 12)})
    gpd.GeoDataFrame(pins, crs=crs).to_file(gp, layer='cpt_de_executat_3d', driver='GPKG')
    # nivelul apei (doar unde fișa îl consemnează) – placă subțire la Z_T − NH
    nh = []
    for f in F['foraje']:
        if f.get('nh'):
            x, y = turb[f['turbina']]
            nh.append({'id': 'NH ' + f['id'], 'nh': f['nh'], 'z_base': round(ZT[f['turbina']] - f['nh'] - 0.1, 3), 'h': 0.2,
                       'geometry': circle(x, y, 17.0, 72)})
    gpd.GeoDataFrame(nh, crs=crs).to_file(gp, layer='nh_3d', driver='GPKG')
    # ---------- 2D (drapate pe teren) ----------
    gpd.GeoDataFrame([{'turbina': t, 'geometry': ring(*turb[t], 12.0, 0.5)} for t in sorted(turb)], crs=crs).to_file(gp, layer='cerc_12m', driver='GPKG')
    et = []
    for t in sorted(turb):
        x, y = turb[t]; et.append({'text': t, 'tip': 'turbina', 'geometry': Point(x - 26, y + 26)})
    for t in J['teste']:
        x, y = t['stereo70']['E'], t['stereo70']['N']; cx, cy = turb[t['turbina']]
        ux, uy = (x - cx), (y - cy); n = math.hypot(ux, uy) or 1
        et.append({'text': t['id'], 'tip': 'cpt', 'geometry': Point(x + ux / n * 6, y + uy / n * 6)})
    for p in plan:
        if p['id'] in exec_ids or p['turbina'] == 'T6': continue
        x, y = tr.transform(float(p['lon']), float(p['lat'])); cx, cy = turb[p['turbina']]
        ux, uy = (x - cx), (y - cy); n = math.hypot(ux, uy) or 1
        et.append({'text': p['id'], 'tip': 'proiectat', 'geometry': Point(x + ux / n * 6, y + uy / n * 6)})
    gpd.GeoDataFrame(et, crs=crs).to_file(gp, layer='etichete', driver='GPKG')

    meta = {'extent': [x0, y0, x1, y1], 'turbine': {t: {'x': turb[t][0], 'y': turb[t][1], 'teren': round(gT[t], 2), 'Z0': round(ZT[t], 2)} for t in turb},
            'lift': LIFT, 'dem': os.path.basename(demp), 'gpkg': a.gpkg}
    json.dump(meta, open(os.path.join(a.out, 'scena.json'), 'w'), indent=1)
    print('scris', gp, len(col), 'prisme;', 'teren turbine:', {t: round(v, 1) for t, v in gT.items()})


if __name__ == '__main__':
    main()

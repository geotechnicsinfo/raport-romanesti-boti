#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Construiește cpt.json (+ date/<CPT>.txt corectate) din exporturile Geo-Explorer v2.0 (JJ-NN.csv)
ale penetrărilor statice executate la Parcul eolian Românești – jud. Iași, lotul 1 (T5–T8).

Intrări:
  --raw     folder cu exporturile Geo-Explorer JJ-NN.csv (antet + tabel Depth/qc/fs/u2/Ix/Iy/.../Speed)
  --map     scripts/teste.csv – fișier → denumire CPT, turbină, coordonate GPS teren, observații
  --plan    scripts/cpt_proiectate.csv – pozițiile proiectate (3 CPT / turbină, la ~12 m de centru, la 120°)
  --foraje  scripts/foraje.json – fișele forajelor (NH pe turbină)
Rulare:  python3 scripts/build_cpt.py --raw raw --map scripts/teste.csv --plan scripts/cpt_proiectate.csv \
                                       --foraje scripts/foraje.json \\
                                       --turbine scripts/turbine.csv --out .

Corecția citirilor de la schimbarea tijelor (spike-uri):
  pauză = viteza citirii < 0,05 cm/s (1 cm în > 20 s); se verifică ultima citire dinainte și prima de după pauză;
  citirea e marcată dacă qc < 95 % sau fs < 88 % din valoarea extrapolată liniar din 4 citiri vecine de pe aceeași
  parte; citirea marcată se înlocuiește (qc, fs, u2) prin interpolare liniară între vecinii nemarcați.
Derivate (Robertson 2009/2010):
  Rf = fs/qc·100 [%]; qt = qc + u2(1−a), a = 0,80 (doar la piezocon); Ic iterativ (n = f(Ic));
  γ estimat din Ic (Robertson & Cabal 2010); NA din fișa forajului turbinei (T6: 18,00 m), altfel „fără apă”.
"""
import argparse, csv, json, math, os, datetime

A_NET = 0.80
GW = 9.81
PA = 100.0
DZ_OUT = 0.05
GWL_DEFAULT = 60.0

SBT = {1: 'sensibil, fin', 2: 'organic / turbă', 3: 'argilă – argilă prăfoasă', 4: 'praf argilos – argilă prăfoasă',
       5: 'nisip prăfos – praf nisipos', 6: 'nisip – nisip prăfos', 7: 'nisip îndesat – nisip cu pietriș',
       8: 'nisip foarte îndesat / cimentat', 9: 'fin, foarte rigid (supraconsolidat)'}
SBT_COL = {1: '#B5B5B5', 2: '#8B6B4E', 3: '#A8814D', 4: '#C9A46B', 5: '#E4C27C', 6: '#F3D36B', 7: '#F0B35B', 8: '#D98F3E', 9: '#9C8C78'}
CON = {'C15-CFIP.2194': {'arie': 15, 'tip': 'piezocon (con electric cu filtru u2)'},
       'S10-CFI.2030': {'arie': 10, 'tip': 'con electric (fără canal u2)'}}


def ic_zone(ic):
    if ic is None: return 0
    if ic > 3.6: return 2
    if ic > 2.95: return 3
    if ic > 2.6: return 4
    if ic > 2.05: return 5
    if ic > 1.31: return 6
    return 7


def parse_csv(path):
    L = open(path, 'rb').read().decode('latin-1').split('\r\n')
    i0 = next(i for i, l in enumerate(L) if l.startswith('"m (Meter)"'))
    hdr, zero_after = {}, {}
    for l in L[:i0]:
        if ':' in l and not l.startswith('"'):
            k, v = l.split(':', 1); k = k.strip(); v = v.strip()
            if 'zeroshift after test' in v:
                q = v.split('(=')[1].split()[0]; nm = v.split()[-4] if len(v.split()) > 4 else ''
                zero_after[k] = float(q)
            hdr.setdefault(k, v)
    num = lambda s: None if s in ('Disabled', '') else float(s)
    rows = [[x.strip('"') for x in l.split('\t')] for l in L[i0 + 1:] if l.strip()]
    z = [float(r[0]) for r in rows]; qc = [float(r[1]) for r in rows]; fs = [float(r[2]) for r in rows]
    u2 = [num(r[3]) for r in rows]; ix = [num(r[4]) for r in rows]; iy = [num(r[5]) for r in rows]; sp = [float(r[9]) for r in rows]
    if all(v is None for v in u2): u2 = None
    return hdr, zero_after, z, qc, fs, u2, ix, iy, sp


def despike(z, qc, fs, u2, sp):
    n = len(z)
    first_after = {i for i in range(1, n) if sp[i] < 0.05}
    last_before = {i - 1 for i in first_after}
    flagged = {}

    def pred(y, r, side):
        idx = []; k = r + side
        while len(idx) < 4 and 0 <= k < n:
            if k not in first_after and k not in flagged: idx.append(k)
            k += side
        if len(idx) < 2:
            nb = [k for k in (r - 1, r + 1) if 0 <= k < n]; return sum(y[k] for k in nb) / len(nb)
        mx = sum(idx) / len(idx); my = sum(y[k] for k in idx) / len(idx)
        sxx = sum((k - mx) ** 2 for k in idx); sxy = sum((k - mx) * (y[k] - my) for k in idx)
        a = sxy / sxx; return my + a * (r - mx)

    for r in sorted(last_before | first_after):
        side = -1 if (r in last_before and r not in first_after) else +1
        if qc[r] < 0.95 * pred(qc, r, side) or fs[r] < 0.88 * pred(fs, r, side):
            flagged[r] = 'ultima înainte de pauză' if side < 0 else 'prima după pauză'
    good = [i for i in range(n) if i not in flagged]

    def interp(y, r):
        lo = max(g for g in good if g < r) if any(g < r for g in good) else None
        hi = min(g for g in good if g > r) if any(g > r for g in good) else None
        if lo is None: return y[hi]
        if hi is None: return y[lo]
        return y[lo] + (y[hi] - y[lo]) * (r - lo) / (hi - lo)

    qc2, fs2 = list(qc), list(fs); u22 = list(u2) if u2 else None
    corr = []
    for r in sorted(flagged):
        qc2[r] = interp(qc, r); fs2[r] = interp(fs, r)
        if u2: u22[r] = interp(u2, r)
        corr.append({'z': round(z[r], 2), 'pozitie': flagged[r], 'qc': [round(qc[r], 2), round(qc2[r], 2)], 'fs': [round(fs[r], 1), round(fs2[r], 1)]})
    return qc2, fs2, u22, corr, len(first_after)


def derive(z, qc, fs, u2, gwl):
    n = len(z)
    rf, ic, zone = [None] * n, [None] * n, [0] * n
    sv = 0.0; zprev = 0.0; gam = 18.0
    for i in range(n):
        qci = max(qc[i], 0.01) * 1000.0
        fsi = max(fs[i], 0.0)
        qt = qci + (u2[i] * (1 - A_NET) if (u2 and u2[i] is not None) else 0.0)
        if i > 0 and ic[i - 1] is not None:
            gam = GW * (0.27 * math.log10(max(rf[i - 1], 0.01)) + 0.36 * math.log10(qt / PA) + 1.236)
            gam = min(max(gam, 15.0), 22.0)
        sv += gam * (z[i] - zprev); zprev = z[i]
        svp = max(sv - GW * max(z[i] - gwl, 0.0), 1.0)
        rf[i] = fsi / qci * 100.0
        if z[i] < 0.05: continue
        fr = max(fsi / max(qt - sv, 1.0) * 100.0, 0.01)
        nn = 1.0; ici = None
        for _ in range(8):
            Q = max((qt - sv) / PA * (PA / svp) ** nn, 0.01)
            ici = math.sqrt((3.47 - math.log10(Q)) ** 2 + (math.log10(fr) + 1.22) ** 2)
            n_new = min(0.381 * ici + 0.05 * (svp / PA) - 0.15, 1.0)
            if abs(n_new - nn) < 0.01: break
            nn = n_new
        ic[i] = ici; zone[i] = ic_zone(ici)
    return rf, ic, zone


def layers_from_zone(z, zone, min_th=0.40):
    segs = []
    for zi, zo in zip(z, zone):
        if zo == 0: continue
        if segs and segs[-1]['zona'] == zo: segs[-1]['la'] = zi
        else: segs.append({'de': segs[-1]['la'] if segs else 0.0, 'la': zi, 'zona': zo})
    changed = True
    while changed and len(segs) > 1:
        changed = False
        for k, s in enumerate(segs):
            if s['la'] - s['de'] < min_th:
                nb = [q for q in (k - 1, k + 1) if 0 <= q < len(segs)]
                j = max(nb, key=lambda q: segs[q]['la'] - segs[q]['de'])
                lo, hi = (j, k) if j < k else (k, j)
                segs[lo]['la'] = segs[hi]['la']; segs[lo]['zona'] = segs[j]['zona']
                del segs[hi]; changed = True; break
    out = []
    for s in segs:
        if out and out[-1]['zona'] == s['zona']: out[-1]['la'] = s['la']
        else: out.append(dict(s))
    for s in out:
        s['de'] = round(s['de'], 2); s['la'] = round(s['la'], 2); s['sbt'] = SBT[s['zona']]; s['culoare'] = SBT_COL[s['zona']]
    return out


def stats(z, qc, fs, rf, ic, de, la):
    idx = [i for i in range(len(z)) if de <= z[i] < la]
    if not idx: return None
    q = [qc[i] for i in idx]; f = [fs[i] for i in idx]; r = [rf[i] for i in idx]; c = [ic[i] for i in idx if ic[i] is not None]
    return {'de': de, 'la': round(la, 2), 'qc_med': round(sum(q) / len(q), 2), 'qc_min': round(min(q), 2), 'qc_max': round(max(q), 2),
            'fs_med': round(sum(f) / len(f), 1), 'Rf_med': round(sum(r) / len(r), 2), 'Ic_med': round(sum(c) / len(c), 2) if c else None}


def decimate(z, series, dz=DZ_OUT):
    nb = int(math.ceil(z[-1] / dz + 1e-9))
    zo = [round((k + 1) * dz, 2) for k in range(nb)]
    out = []
    for ser in series:
        if ser is None: out.append(None); continue
        b = [[] for _ in range(nb)]
        for i, zi in enumerate(z):
            if ser[i] is None: continue
            b[min(nb - 1, max(0, int(math.ceil(zi / dz - 1e-9)) - 1))].append(ser[i])
        out.append([(sum(x) / len(x)) if x else None for x in b])
    return zo, out


def dist_az(a, b):
    """distanța [m] și azimutul [°] de la a la b (lat, lon) – aproximare locală."""
    t = math.pi / 180; dn = (b[0] - a[0]) * 111320.0; de = (b[1] - a[1]) * 111320.0 * math.cos(a[0] * t)
    return math.hypot(dn, de), (math.degrees(math.atan2(de, dn)) + 360) % 360


def main():
    ap = argparse.ArgumentParser()
    for k in ('raw', 'map', 'plan', 'foraje', 'turbine', 'out'): ap.add_argument('--' + k, required=True)
    a = ap.parse_args()
    from pyproj import Transformer
    to_st = Transformer.from_crs('EPSG:4326', 'EPSG:3844', always_xy=True)
    foraje = {f['turbina']: f for f in json.load(open(a.foraje, encoding='utf-8'))['foraje']}
    plan = {r['id']: r for r in csv.DictReader(open(a.plan, encoding='utf-8-sig'), delimiter=';')}
    turb = {r['id']: (float(r['lat']), float(r['lon'])) for r in csv.DictReader(open(a.turbine, encoding='utf-8-sig'), delimiter=';')}
    os.makedirs(os.path.join(a.out, 'date'), exist_ok=True)
    tests = []
    for m in csv.DictReader(open(a.map, encoding='utf-8-sig'), delimiter=';'):
        f = os.path.join(a.raw, m['fisier'])
        hdr, zaft, z, qc, fs, u2, ix, iy, sp = parse_csv(f)
        # rândul 0 (0,00 m, citire de zero) nu intră în prelucrare
        z, qc, fs, sp, ix, iy = z[1:], qc[1:], fs[1:], sp[1:], ix[1:], iy[1:]
        u2 = u2[1:] if u2 else None
        qc2, fs2, u22, corr, n_pauze = despike(z, qc, fs, u2, sp)
        forj = foraje.get(m['turbina'])
        gwl = forj['nh'] if forj and forj.get('nh') else GWL_DEFAULT
        rf, ic, zone = derive(z, qc2, fs2, u22, gwl)
        depth = z[-1]
        cone = hdr.get('ConeNumber'); ci = CON.get(cone, {'arie': None, 'tip': 'con electric'})
        lat, lon = float(m['lat_gps']), float(m['lon_gps'])
        E, N = to_st.transform(lon, lat)
        p = plan.get(m['id'])
        dev = None
        if p:
            d_, az_ = dist_az((float(p['lat']), float(p['lon'])), (lat, lon)); dev = round(d_, 1)
        dc, azc = dist_az(turb[m['turbina']], (lat, lon))
        inc = [math.hypot(x, y) for x, y in zip(ix, iy) if x is not None and y is not None]
        stop = m.get('motiv_oprire') or None
        drift = None
        vals = [v for k, v in sorted(zaft.items())]
        if stop and 'blocat' in stop:
            drift = 'nu există citire de zero după test (conul a rămas în teren)'
        elif len(vals) >= 2:
            drift = f'qc {vals[0]:+.3f} MPa, fs {vals[1]*1000:+.0f} kPa'.replace('.', ',')
        band = [b for b in (stats(z, qc2, fs2, rf, ic, d, min(d + 1.0, depth + 1e-9)) for d in range(0, int(math.ceil(depth)))) if b]
        allq = qc2[5:]
        zo, (qc_o, fs_o, u2_o, rf_o, ic_o) = decimate(z, [qc2, fs2, u22, rf, ic])
        safe = m['id'].replace('/', '-')
        with open(os.path.join(a.out, 'date', f'{safe}.txt'), 'w', newline='') as fh:
            fh.write('Depth (m)\tqc (MPa)\tfs (kPa)\tu2 (kPa)\r\n')
            for i in range(len(z)):
                fh.write(f'{z[i]:.2f}\t{qc2[i]:.3f}\t{fs2[i]:.2f}\t{(u22[i] if u22 and u22[i] is not None else 0.0):.2f}\r\n')
        d = hdr.get('Date', '')
        tests.append({
            'id': m['id'], 'turbina': m['turbina'], 'nr': int(m['nr']), 'tip': 'CPTu' if u2 else 'CPT',
            'fisier': m['fisier'], 'test_nr': f"{hdr.get('Job Number')}-{hdr.get('TestNumber')}",
            'con': cone, 'con_arie': ci['arie'], 'con_tip': ci['tip'],
            'data': f'{d[6:10]}-{d[3:5]}-{d[0:2]}' if len(d) == 10 else None,
            'ora_start': hdr.get('Time Start'), 'ora_final': None if (stop and 'blocat' in stop) else hdr.get('End of Test'),
            'operator': hdr.get('Operator'), 'adancime': round(depth, 2), 'motiv_oprire': stop,
            'lat': lat, 'lon': lon, 'stereo70': {'E': round(E, 2), 'N': round(N, 2)}, 'coord_sursa': m['sursa_coord'],
            'abatere_plan_m': dev, 'fata_de_centru': {'d': round(dc, 1), 'az': round(azc)}, 'nota': m.get('obs') or None, 'gwl': gwl if gwl < 50 else None,
            'zero_dupa': drift, 'n_pauze': n_pauze, 'corectii': corr,
            'poze': [], 'date_txt': f'date/{safe}.txt',
            'sumar': {'qc_med': round(sum(allq) / len(allq), 2), 'qc_max': round(max(allq), 2), 'qc_min': round(min(allq), 2),
                      'fs_med': round(sum(fs2[5:]) / len(fs2[5:]), 1), 'Rf_med': round(sum(rf[5:]) / len(rf[5:]), 2),
                      'u2_max': round(max(v for v in u22 if v is not None), 1) if u22 else None,
                      'incl_max': round(max(inc), 1) if inc else None, 'n_puncte': len(z)},
            'straturi_sbt': layers_from_zone(z, zone), 'benzi_1m': band,
            'dz': DZ_OUT, 'z': zo,
            'qc': [None if v is None else round(v, 2) for v in qc_o], 'fs': [None if v is None else round(v, 1) for v in fs_o],
            'u2': ([None if v is None else round(v, 1) for v in u2_o] if u2_o else None),
            'Rf': [None if v is None else round(v, 2) for v in rf_o], 'Ic': [None if v is None else round(v, 2) for v in ic_o],
        })
        t = tests[-1]
        print(f"{t['id']} {t['tip']} {t['con']} {t['data']} {depth:.2f} m | pauze {n_pauze}, corectate {len(corr)} | qc_med {t['sumar']['qc_med']} | centru {dc:.1f} m az {azc:.0f} | plan {dev} m | zero: {drift}")
    tests.sort(key=lambda t: (int(t['turbina'][1:]), t['nr']))
    out = {'meta': {'generat': datetime.date.today().isoformat(), 'nr': len(tests),
                    'nr_cptu': sum(1 for t in tests if t['tip'] == 'CPTu'), 'ml': round(sum(t['adancime'] for t in tests), 2),
                    'perioada': {'de_la': min(t['data'] for t in tests), 'pana_la': max(t['data'] for t in tests)},
                    'echipament': 'Geo-Explorer v2.0 (Geomil); piezocon C15-CFIP.2194 (15 cm², cu u2) și con electric S10-CFI.2030 (10 cm², fără u2)',
                    'ipoteze': 'Ic după Robertson (2009), γ estimat din Ic (Robertson & Cabal 2010), a = 0,80 doar pentru piezocon (la conul fără u2, qt = qc); '
                               'apă subterană din fișa forajului turbinei (T6: NH 18,00 m după 12 h); unde fișa nu consemnează apă, nivelul e presupus sub adâncimea testului. '
                               'Interpretare indicativă – nu înlocuiește prelucrarea din studiul geotehnic.',
                    'dz': DZ_OUT, 'sbt': SBT, 'sbt_culori': SBT_COL},
           'teste': tests}
    with open(os.path.join(a.out, 'cpt.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(',', ':'))
    print('scris cpt.json', len(tests), 'teste', os.path.getsize(os.path.join(a.out, 'cpt.json')) // 1024, 'kB')


if __name__ == '__main__':
    main()

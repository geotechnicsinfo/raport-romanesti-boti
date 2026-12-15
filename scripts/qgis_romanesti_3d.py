# -*- coding: utf-8 -*-
"""
Românești Iași – lotul 1 (T5–T8): scenă 3D QGIS + animație.
Rulare: lansat de „Ruleaza QGIS 3D.bat” (qgis-bin.exe --code <acest fișier>) sau din consola Python QGIS:
    exec(open(r'<folder>\\romanesti_3d.py', encoding='utf-8').read())
Mod de lucru: fișierul mod.txt din același folder – „preview” (5 cadre de control, apoi închide QGIS)
sau „full” (animația completă, cadre JPG în anim_frames\\; QGIS rămâne deschis cu proiectul).
Jurnal: romanesti_3d_log.txt.
"""
import os, json, math, time, traceback

BASE = r'D:\Google Drive office Geotehnica\GoogleDriveLive\Work\2026\Geosond\Romanesti Iasi\GIS 3D'
LOGF = os.path.join(BASE, 'romanesti_3d_log.txt')


def log(*a):
    with open(LOGF, 'a', encoding='utf-8') as f:
        f.write(time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')


def en(root, *names):
    """primul atribut existent dintre variantele de nume (API QGIS 3.x / 4.x)"""
    for n in names:
        v = root
        try:
            for p in n.split('.'):
                v = getattr(v, p)
            return v
        except AttributeError:
            continue
    raise AttributeError('niciuna din: ' + ', '.join(names))


def run():
    open(LOGF, 'w', encoding='utf-8').close()
    mode = 'preview'
    try:
        mode = open(os.path.join(BASE, 'mod.txt'), encoding='utf-8').read().strip() or 'preview'
    except Exception:
        pass
    log('start, mod =', mode)
    from qgis.core import (Qgis, QgsProject, QgsCoordinateReferenceSystem, QgsVectorLayer, QgsRasterLayer, QgsRectangle,
                           QgsVector3D, QgsProperty, QgsPropertyCollection, QgsPalLayerSettings, QgsTextFormat,
                           QgsTextBufferSettings, QgsVectorLayerSimpleLabeling, QgsFillSymbol, QgsMarkerSymbol,
                           QgsSingleSymbolRenderer, QgsNullSymbolRenderer, QgsFeedback, QgsApplication)
    from qgis.PyQt.QtCore import QSize, QTimer
    from qgis.PyQt.QtGui import QColor, QFont
    try:
        from qgis.PyQt.QtCore import QEasingCurve
    except Exception:
        QEasingCurve = None
    import qgis._3d as q3
    log('QGIS', Qgis.version(), '| modul 3D:', ', '.join(n for n in ('QgsDemTerrainSettings', 'QgsDemTerrainGenerator', 'QgsRuleBased3DRenderer',
                                                                      'Qgs3DAnimationSettings', 'QgsDirectionalLightSettings') if hasattr(q3, n)))
    try:
        from qgis.utils import iface
    except Exception:
        iface = None
    import qgis.core as qc

    def C(name):
        o = getattr(q3, name, None) or getattr(qc, name, None)
        if o is None:
            raise AttributeError('clasa lipsă: ' + name)
        return o
    try:
        with open(os.path.join(BASE, 'diag_api.txt'), 'w', encoding='utf-8') as f:
            f.write('qgis._3d: ' + ' '.join(sorted(n for n in dir(q3) if n.startswith('Qgs'))) + '\n\n')
            f.write('qgis.core 3D: ' + ' '.join(sorted(n for n in dir(qc) if '3D' in n or 'Anim' in n or 'Terrain' in n)) + '\n\n')
            for cls in ('Qgs3DUtils', 'Qgs3DMapSettings', 'Qgs3DMapScene', 'QgsOffscreen3DEngine', 'QgsCameraController', 'QgsDemTerrainSettings', 'Qgs3DAnimationSettings'):
                o = getattr(q3, cls, None) or getattr(qc, cls, None)
                f.write(cls + ': ' + (' '.join(n for n in dir(o) if not n.startswith('_')) if o else 'LIPSĂ') + '\n\n')
            try:
                import qgis.gui as qg
                f.write('qgis.gui 3D: ' + ' '.join(n for n in dir(qg) if '3D' in n or 'Anim' in n) + '\n')
            except Exception as e:
                f.write('gui: %s\n' % e)
            if iface is not None:
                f.write('iface 3D: ' + ' '.join(n for n in dir(iface) if '3D' in n or '3d' in n) + '\n')
    except Exception as e:
        log('diag:', e)

    sc = json.load(open(os.path.join(BASE, 'scena.json'), encoding='utf-8'))
    x0, y0, x1, y1 = sc['extent']
    T = sc['turbine']
    prj = QgsProject.instance()
    prj.clear()
    crs = QgsCoordinateReferenceSystem('EPSG:3844')
    prj.setCrs(crs)
    gpkg = os.path.join(BASE, sc.get('gpkg', 'romanesti_3d.gpkg'))

    def vl(name, title=None, subset=None):
        lyr = QgsVectorLayer(f'{gpkg}|layername={name}', title or name, 'ogr')
        if not lyr.isValid():
            raise RuntimeError('strat invalid: ' + name)
        if subset:
            lyr.setSubsetString(subset)
        prj.addMapLayer(lyr)
        return lyr

    sat = QgsRasterLayer('type=xyz&url=https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/%7Bz%7D/%7By%7D/%7Bx%7D&zmax=19&zmin=0',
                         'Esri World Imagery', 'wms')
    log('satelit valid:', sat.isValid())
    dem = QgsRasterLayer(os.path.join(BASE, sc['dem']), 'DEM Copernicus GLO-30 (pas 5 m)')
    log('DEM valid:', dem.isValid())
    prj.addMapLayer(sat)
    prj.addMapLayer(dem)

    try:
        MU = Qgis.RenderUnit.MapUnits
    except AttributeError:
        from qgis.core import QgsUnitTypes
        MU = QgsUnitTypes.RenderMapUnits

    # ---------- straturi 2D (drapate pe teren) ----------
    cerc = vl('cerc_12m', 'Cerc 12 m (poziții CPT)')
    cerc.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '255,255,255,170', 'outline_style': 'no'})))

    def labels(lyr, size, color, bold=True, buf=0.25):
        s = QgsPalLayerSettings()
        s.fieldName = 'text'
        try:
            s.placement = Qgis.LabelPlacement.OverPoint
        except AttributeError:
            s.placement = QgsPalLayerSettings.OverPoint
        fmt = QgsTextFormat()
        f = QFont('Segoe UI'); f.setBold(bold)
        fmt.setFont(f); fmt.setSize(size); fmt.setSizeUnit(MU); fmt.setColor(QColor(color))
        b = QgsTextBufferSettings(); b.setEnabled(True); b.setSize(buf * size); b.setSizeUnit(MU); b.setColor(QColor(20, 28, 38, 220))
        fmt.setBuffer(b)
        s.setFormat(fmt)
        try:
            s.priority = 10
        except Exception:
            pass
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
        lyr.setLabelsEnabled(True)
        lyr.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '0', 'color': '0,0,0,0', 'outline_style': 'no'})))

    lt = vl('etichete', 'Etichete turbine', "\"tip\" = 'turbina'"); labels(lt, 22, '#FFFFFF')
    lc = vl('etichete', 'Etichete CPT executate', "\"tip\" = 'cpt'"); labels(lc, 3.6, '#FFC266')
    lp = vl('etichete', 'Etichete CPT de executat', "\"tip\" = 'proiectat'"); labels(lp, 3.0, '#E6ECF2', bold=False)
    for n, t in (('turbine', 'Turbine (centru)'), ('cpt_proiectate', 'CPT proiectate'), ('cpt_executate', 'CPT executate'), ('foraje', 'Foraje')):
        vl(n, t)

    # ---------- straturi 3D ----------
    ALT_ABS = en(Qgis, 'AltitudeClamping.Absolute')
    A3S = getattr(q3, 'QgsAbstract3DSymbol', None) or getattr(qc, 'QgsAbstract3DSymbol')
    P_H = en(A3S, 'Property.Height', 'PropertyHeight')
    P_E = en(A3S, 'Property.ExtrusionHeight', 'PropertyExtrusionHeight')

    def psym(color, opacity=1.0, shin=8.0):
        s = C('QgsPolygon3DSymbol')()
        s.setAltitudeClamping(ALT_ABS)
        m = C('QgsPhongMaterialSettings')()
        c = QColor(color)
        m.setDiffuse(c); m.setAmbient(c.darker(170)); m.setSpecular(QColor(50, 50, 50)); m.setShininess(shin)
        if opacity < 1:
            try:
                m.setOpacity(opacity)
            except Exception as e:
                log('opacitate indisponibilă:', e)
        try:
            s.setMaterialSettings(m)
        except AttributeError:
            s.setMaterial(m)
        dd = QgsPropertyCollection()
        dd.setProperty(P_H, QgsProperty.fromField('z_base'))
        dd.setProperty(P_E, QgsProperty.fromField('h'))
        s.setDataDefinedProperties(dd)
        s.setExtrusionHeight(1.0)
        return s

    def hide2d(lyr):
        lyr.setRenderer(QgsNullSymbolRenderer())

    col = vl('coloane_3d', 'Coloane 3D (CPT – SBT, foraje – litologie)')
    classes = {}
    for f in col.getFeatures():
        classes[f['clasa']] = f['culoare']
    root = C('QgsRuleBased3DRenderer').Rule(None)
    for k, c in sorted(classes.items()):
        root.appendChild(C('QgsRuleBased3DRenderer').Rule(psym(c), f"\"clasa\" = '{k}'", k))
    col.setRenderer3D(C('QgsRuleBased3DRenderer')(root))
    hide2d(col)
    log('coloane:', col.featureCount(), 'prisme,', len(classes), 'clase')

    def single3d(name, title, color, opacity=1.0):
        lyr = vl(name, title)
        lyr.setRenderer3D(C('QgsVectorLayer3DRenderer')(psym(color, opacity)))
        hide2d(lyr)
        return lyr

    tij = single3d('tije_3d', 'Tije (legătura cu terenul)', '#3A4652')
    pins = single3d('cpt_de_executat_3d', 'CPT de executat (pini)', '#F28C00')
    nh = single3d('nh_3d', 'Nivel apă (fișa forajului)', '#1F8FD8', 0.55)

    # ---------- setări 3D ----------
    S = C('Qgs3DMapSettings')()
    S.setCrs(crs)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    try:
        S.setExtent(QgsRectangle(x0, y0, x1, y1))
    except Exception as e:
        log('setExtent:', e)
    S.setOrigin(QgsVector3D(cx, cy, 0))
    S.setLayers([lt, lc, lp, col, tij, pins, nh, cerc, sat])
    S.setBackgroundColor(QColor('#DCE6EF'))
    try:
        S.setTransformContext(prj.transformContext())
    except Exception:
        pass
    for fn, v in (('setPathResolver', prj.pathResolver()), ('setMapThemeCollection', prj.mapThemeCollection())):
        try:
            getattr(S, fn)(v)
        except Exception as e:
            log(fn, e)
    ok_t = False
    if hasattr(q3, 'QgsDemTerrainSettings') or hasattr(qc, 'QgsDemTerrainSettings'):
        try:
            ts = C('QgsDemTerrainSettings')()
            ts.setLayer(dem); ts.setResolution(32); ts.setSkirtHeight(4.0)
            for fn, v in (('setVerticalScale', 1.0), ('setMapTileResolution', 1024), ('setMaximumScreenError', 2.0), ('setMaximumGroundError', 0.5)):
                try:
                    getattr(ts, fn)(v)
                except Exception as e:
                    log(fn, e)
            S.setTerrainSettings(ts)
            ok_t = True; log('teren: QgsDemTerrainSettings')
        except Exception as e:
            log('QgsDemTerrainSettings eșuat:', e)
    if not ok_t:
        gen = C('QgsDemTerrainGenerator')()
        gen.setCrs(crs, prj.transformContext())
        gen.setLayer(dem); gen.setResolution(32); gen.setSkirtHeight(4.0)
        S.setTerrainGenerator(gen)
        for fn, v in (('setTerrainVerticalScale', 1.0), ('setMapTileResolution', 1024), ('setMaxTerrainScreenError', 2.0), ('setMaxTerrainGroundError', 0.5)):
            try:
                getattr(S, fn)(v)
            except Exception as e:
                log(fn, e)
        log('teren: QgsDemTerrainGenerator')
    try:
        S.setShowLabels(True)
    except Exception as e:
        log('setShowLabels:', e)
    try:
        S.setFieldOfView(38)
    except Exception:
        pass
    try:
        dl = C('QgsDirectionalLightSettings')()
        dl.setDirection(QgsVector3D(0.45, -1.0, 0.6))
        dl.setIntensity(0.85)
        S.setLightSources([dl])
        log('lumină direcțională setată')
    except Exception as e:
        log('lumini:', e)

    # ---------- cadre cheie ----------
    def W(x, y, z):
        try:
            return S.mapToWorldCoordinates(QgsVector3D(x, y, z))
        except AttributeError:
            o = S.origin()
            return QgsVector3D(x - o.x(), y - o.y(), z - o.z())

    c_all = (sum(t['x'] for t in T.values()) / 4, sum(t['y'] for t in T.values()) / 4, 165.0)
    t6 = (T['T6']['x'], T['T6']['y'], T['T6']['Z0'] - 17.0)
    t78 = ((T['T7']['x'] + T['T8']['x']) / 2, (T['T7']['y'] + T['T8']['y']) / 2, 160.0)
    KF = [(0.0, c_all, 1250, 45, -15), (5.0, c_all, 900, 58, 20), (10.0, t6, 170, 62, 60), (14.5, t6, 105, 66, 140),
          (19.0, t6, 100, 70, 225), (23.0, t6, 140, 64, 300), (27.0, t78, 380, 62, 345), (31.0, c_all, 1150, 50, 390)]
    try:
        extra = json.load(open(os.path.join(BASE, 'cadre.json'), encoding='utf-8'))
        KF = [(k[0], {'all': c_all, 't6': t6, 't78': t78}.get(k[1], k[1]) if isinstance(k[1], str) else tuple(k[1]), k[2], k[3], k[4]) for k in extra]
        log('cadre cheie din cadre.json:', len(KF))
    except FileNotFoundError:
        pass

    def pose_at(t):
        if t <= KF[0][0]:
            return KF[0][1:]
        for a, b in zip(KF, KF[1:]):
            if a[0] <= t <= b[0]:
                u = (t - a[0]) / (b[0] - a[0]); u = 0.5 - 0.5 * math.cos(math.pi * u)
                p = tuple(a[1][i] + (b[1][i] - a[1][i]) * u for i in range(3))
                return (p,) + tuple(a[j] + (b[j] - a[j]) * u for j in (2, 3, 4))
        return KF[-1][1:]

    # ---------- proiect ----------
    qgz = os.path.join(BASE, 'Romanesti Iasi - Lot 1 - 3D.qgz')
    try:
        prj.write(qgz); log('proiect salvat:', qgz)
    except Exception as e:
        log('salvare proiect:', e)

    outdir = os.path.join(BASE, 'anim_frames' if mode == 'full' else 'preview')
    os.makedirs(outdir, exist_ok=True)
    for fn in os.listdir(outdir):
        if fn.lower().endswith('.jpg'):
            try:
                os.remove(os.path.join(outdir, fn))
            except Exception:
                pass
    fps = 24
    size = QSize(1600, 900) if mode == 'full' else QSize(1280, 720)
    if mode == 'full':
        times = [i / fps for i in range(int(round(KF[-1][0] * fps)) + 1)]
    else:
        times = [k[0] for k in KF]
    log('randare:', len(times), 'cadre', size.width(), 'x', size.height())
    from qgis.core import QgsPrintLayout, QgsLayoutExporter, QgsLayoutSize, QgsLayoutPoint
    try:
        from qgis.core import QgsUnitTypes
        MM = QgsUnitTypes.LayoutMillimeters
    except Exception:
        MM = Qgis.LayoutUnit.Millimeters
    try:
        MM = Qgis.LayoutUnit.Millimeters
    except AttributeError:
        pass
    lm = prj.layoutManager()
    old = lm.layoutByName('Românești 3D')
    if old:
        lm.removeLayout(old)
    lay = QgsPrintLayout(prj)
    lay.initializeDefaults()
    lay.setName('Românești 3D')
    wmm, hmm = 320.0, 180.0
    lay.pageCollection().page(0).setPageSize(QgsLayoutSize(wmm, hmm, MM))
    item = C('QgsLayoutItem3DMap')(lay)
    lay.addLayoutItem(item)
    item.attemptMove(QgsLayoutPoint(0, 0, MM))
    item.attemptResize(QgsLayoutSize(wmm, hmm, MM))
    item.setFrameEnabled(False)
    item.setMapSettings(S)
    lm.addLayout(lay)
    exp = QgsLayoutExporter(lay)
    dpi = size.width() / (wmm / 25.4)

    def pose(p, d, pi, ya):
        cp = C('QgsCameraPose')()
        cp.setCenterPoint(W(*p)); cp.setDistanceFromCenterPoint(d); cp.setPitchAngle(pi); cp.setHeadingAngle(ya)
        return cp
    t0 = time.time()
    for i, t in enumerate(times):
        item.setCameraPose(pose(*pose_at(t)))
        try:
            item.refresh()
        except Exception:
            pass
        img = exp.renderPageToImage(0, size, dpi)
        fn = os.path.join(outdir, f'frame_{i:04d}.jpg')
        img.save(fn, 'JPG', 90)
        if i < 3 or i % 24 == 0 or i == len(times) - 1:
            log(f'cadru {i + 1}/{len(times)} t={t:.2f}s  {time.time() - t0:.0f} s  ({img.width()}x{img.height()})')
    item.setCameraPose(pose(*pose_at(KF[2][0])))
    log('randare terminată', f'{time.time() - t0:.0f} s')

    try:
        prj.write(qgz); log('proiect salvat (cu layout-ul 3D „Românești 3D”)')
    except Exception as e:
        log('salvare proiect:', e)
    log('GATA')
    if mode != 'full' and iface is not None and os.environ.get('ROM3D_EXIT') == '1':
        prj.setDirty(False)
        QTimer.singleShot(1500, iface.actionExit().trigger)


try:
    run()
except Exception:
    log('EROARE\n' + traceback.format_exc())
    log('GATA (cu eroare)')
    try:
        if os.environ.get('ROM3D_EXIT') == '1' and open(os.path.join(BASE, 'mod.txt'), encoding='utf-8').read().strip() != 'full':
            from qgis.utils import iface as _if
            from qgis.core import QgsProject as _P
            from qgis.PyQt.QtCore import QTimer as _T
            _P.instance().setDirty(False)
            _T.singleShot(1500, _if.actionExit().trigger)
    except Exception:
        pass

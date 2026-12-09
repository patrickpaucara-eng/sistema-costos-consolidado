"""M34 / C39-1.1: predicción separada de los hechos REAL.

R-1 conserva su esquema de intercambio. La predicción individual de A usa
los estadísticos de diseño publicados en costo_estocastico.prediccion.
"""
from datetime import date
from math import isfinite, sqrt
import json
import numpy as np
from . import fundamento, historia_actividades, inductores
from .estocastico import uniformes, triangular, resumir, resumen
from .student import cuantil_t

NIVELES = {'sin datos suficientes', 'débil', 'moderado', 'sustentado'}
METODO_RHO = ('promedio de correlaciones de residuos estandarizados entre '
              'actividades con método REGRESION, acotado a [0, 0.9]')
CAMPOS = {'actividad', 'inductor', 'metodo', 'n', 'fijo', 'variable_por_unidad',
          'se_residual', 'r2_ajustado', 'nivel', 'triangular'}


def _mes(x):
    try:
        return isinstance(x, str) and date.fromisoformat(x + '-01').isoformat()[:7] == x
    except ValueError:
        return False


def _numero(v):
    return isinstance(v, (float, int)) and not isinstance(v, bool) and isfinite(v)


def _meses(desde, hasta):
    return (int(hasta[:4]) - int(desde[:4])) * 12 + int(hasta[5:]) - int(desde[5:]) + 1


def _vigentes(params, emp, periodo):
    valores = {}
    claves = {}
    for f in params:
        k = str(f.get('PAR_COD') or '')
        if not k.startswith('RIESGO_') or f.get('PAR_EMP') not in (None, '', '*', emp):
            continue
        d = str(f.get('PAR_DESDE') or '19000101').replace('-', '')[:8]
        if not d.isdigit() or len(d) != 8 or d[:6] > periodo.replace('-', ''):
            continue
        key = (d, f.get('PAR_EMP') == emp)
        if k in claves and key == claves[k]:
            raise ValueError('Riesgo: parámetro vigente duplicado ' + k)
        if k not in claves or key > claves[k]:
            claves[k] = key
            valores[k] = f.get('PAR_VAL')
    return valores


def _mapa_tarifas(rt):
    if rt is None:
        return {}
    recursos = json.loads(rt) if isinstance(rt, str) else rt
    if not isinstance(recursos, dict) or not recursos:
        raise ValueError('M34: mapa de recursos tarifados inválido')
    for k, a in recursos.items():
        if not isinstance(k, str) or not isinstance(a, str):
            raise ValueError('M34: mapa de recursos tarifados inválido')
        if a not in recursos or recursos[a] != a:
            raise ValueError('M34: mapa de recursos tarifados inválido')
    return recursos


def configuracion(params, emp, periodo):
    """Parámetros optativos y vigentes; no altera libros anteriores."""
    if not _mes(periodo):
        raise ValueError('Riesgo: período inválido')
    v = _vigentes(params, emp, periodo)
    if not any(k in v for k in ('RIESGO_DESDE', 'RIESGO_HASTA')):
        return None
    desde, hasta = v.get('RIESGO_DESDE'), v.get('RIESGO_HASTA')
    if not _mes(desde) or not _mes(hasta) or desde > hasta:
        raise ValueError('Riesgo: ventana de calibración inválida')
    if periodo < desde:
        return None
    juicios = {k[len('RIESGO_JUICIO_'):]: x for k, x in v.items()
               if k.startswith('RIESGO_JUICIO_')}
    return dict(desde=desde, hasta=min(periodo, hasta),
                recursos_tarifa=_mapa_tarifas(v.get('RIESGO_RECURSOS_TARIFA')),
                rho_juicio=v.get('RIESGO_RHO_JUICIO'), juicios=juicios)


def _inductor(a, c):
    """N/H/P/HP se publica sin prefijo; otros criterios conservan su código."""
    def quitar(x):
        if x.startswith(a + '_') and x[len(a) + 1:] in ('N', 'H', 'P', 'HP'):
            return x[len(a) + 1:]
        return x
    return '*'.join(quitar(x) for x in c.split('*'))


def criterio(a, c):
    return '*'.join(a + '_' + x if x in ('N', 'H', 'P', 'HP') else x
                    for x in c.split('*'))


def serie_inductor(s, c):
    if c in s:
        return s[c]
    ks = c.split('*')
    if len(ks) > 1 and all(k in s for k in ks):
        return np.prod([s[k] for k in ks], axis=0).tolist()
    return None


def _costos_cierre(s, desde, hasta, recursos_tarifa):
    if any(not desde <= p <= hasta for p in s['periodos']):
        raise ValueError('Riesgo: observación fuera de calibración')
    nominales = np.asarray(s['costos'], dtype=float)
    if not np.isfinite(nominales).all():
        raise ValueError('Riesgo: costo histórico no finito')
    if recursos_tarifa and 'costos_precios_cierre' not in s:
        raise ValueError('M34: falta serie a precios de cierre')
    costos = np.asarray(s.get('costos_precios_cierre', nominales), dtype=float)
    if costos.shape != nominales.shape or not np.isfinite(costos).all():
        raise ValueError('M34: serie a precios de cierre inválida')
    if (costos < 0).any() or len(costos) != len(s['periodos']):
        raise ValueError('M34: serie a precios de cierre inválida')
    return costos


def _juicio(a, juicios):
    j = juicios.get(a)
    if j is None:
        return None
    try:
        j = json.loads(j) if isinstance(j, str) else j
        lo, mo, hi = [j[k] for k in ('a', 'm', 'b')]
        if not all(_numero(v) for v in (lo, mo, hi)) or not lo <= mo <= hi:
            raise ValueError
        if not str(j['fuente']).strip():
            raise ValueError
        return dict(a=lo, m=mo, b=hi, fuente='Juicio declarado en PARAMETRO: ' + str(j['fuente']).strip())
    except (ValueError, TypeError, KeyError) as e:
        raise ValueError(a + ': juicio triangular inválido') from e


def _triangular(a, s, costos, hasta, juicios):
    if len(costos) < 6:
        return _juicio(a, juicios)
    lo, mo, hi = map(float, np.quantile(costos, [.05, .5, .95]))
    fuente = 'P5/P50/P95 del costo mensual histórico'
    if 'costos_precios_cierre' in s:
        fuente += (' a precios del cierre ' + hasta +
                   ' (sueldos y energía documentados; sin ajuste por volumen)')
    return dict(a=lo, m=mo, b=hi, fuente=fuente)


def _fila(a, n, mejor):
    return dict(actividad=a, inductor=None, metodo='TRIANGULAR', n=n,
                fijo=None, variable_por_unidad=None, se_residual=None,
                r2_ajustado=mejor['r2_ajustado'] if mejor else None,
                nivel=mejor['evidencia'] if mejor else 'sin datos suficientes',
                triangular=None)


def _ajuste_regresion(a, s, costos, f):
    prop = s['propuesta']
    x = serie_inductor(s['series'], prop) if prop else None
    reg = fundamento.regresion(zip(x, costos)) if x is not None else None
    if not reg or fundamento.nivel(reg) != 'sustentado':
        return None
    x = np.asarray(x, dtype=float)
    r = costos - reg['a'] - reg['b'] * x
    n = len(x)
    se = sqrt(float(r @ r) / (n - 2))
    if not isfinite(se) or se <= 0:
        return False
    media = float(x.mean())
    sxx = float((x - media) @ (x - media))
    f.update(inductor=_inductor(a, prop), metodo='REGRESION', fijo=reg['a'],
             variable_por_unidad=reg['b'], se_residual=se,
             r2_ajustado=reg['r2_ajustado'], nivel='sustentado')
    diseno = dict(n=n, media_x=media, sxx=sxx)
    residuos = {p: float(e / se) for p, e in zip(s['periodos'], r)}
    return residuos, float(x[-1]), diseno


def _seleccion(a, s, costos):
    # K9 REAL conserva su decisión original. M34 vuelve a evaluar candidatos
    # sobre la variable monetaria que efectivamente se predice.
    if 'costos_precios_cierre' not in s:
        return s
    compuestos = a + '_HP' not in s['series']
    prop = inductores.comparar_inductores(
        costos, s['series'], s.get('unidades'), actual=s.get('actual'),
        probar_compuestos=compuestos,
        intensidades_validadas=set(s.get('intensidades_validadas') or ()))
    return dict(s, **prop)


def _calibrar_fila(a, s, desde, hasta, juicios, recursos_tarifa):
    costos = _costos_cierre(s, desde, hasta, recursos_tarifa)
    if not len(costos):
        return None, None, None
    s = _seleccion(a, s, costos)
    mejor = s['candidatos'][0] if s['candidatos'] else None
    f = _fila(a, len(costos), mejor)
    reg = _ajuste_regresion(a, s, costos, f)
    if reg is False:
        msg = ': regresión exacta sin error residual positivo; no publicada (R-1 exige se_residual > 0)'
        return None, None, a + msg
    if reg is None:
        f['triangular'] = _triangular(a, s, costos, hasta, juicios)
        if f['triangular'] is None:
            return None, None, a + ': menos de 6 meses, falta juicio explícito a/m/b'
    return f, reg, None


def _correlaciones(residuos, faltantes):
    pares = []
    acts = sorted(residuos)
    for i, a in enumerate(acts):
        for b in acts[i + 1:]:
            ps = sorted(residuos[a].keys() & residuos[b].keys())
            x = np.array([residuos[a][p] for p in ps])
            y = np.array([residuos[b][p] for p in ps])
            if len(ps) >= 2 and x.std() > 0 and y.std() > 0:
                pares.append(float(np.corrcoef(x, y)[0, 1]))
            else:
                faltantes.append(f'{a}/{b}: residuos sin solape o variación suficiente')
    return pares


def _rho(residuos, faltantes, rho_juicio):
    if len(residuos) >= 3:
        pares = _correlaciones(residuos, faltantes)
        if not pares:
            raise ValueError('Riesgo: no se puede estimar rho con regresiones sin residuos comparables')
        return float(np.clip(np.mean(pares), 0, .9)), METODO_RHO
    rho = 0.0 if rho_juicio is None else float(rho_juicio)
    if not _numero(rho) or not 0 <= rho <= .9:
        raise ValueError('Riesgo: rho de juicio fuera de [0,0.9]')
    metodo = 'juicio: independencia como referencia neutral'
    if rho_juicio is not None:
        metodo = 'juicio declarado en PARAMETRO'
    faltantes.append(f'rho: solo {len(residuos)} actividades con REGRESION; {metodo}, no estimación empírica')
    return rho, metodo


def calibrar_prediccion(series, desde, hasta, *, rho_juicio=None, juicios=None,
                        recursos_tarifa=None):
    """Devuelve R-1, referencias y diseño predictivo A."""
    if not _mes(desde) or not _mes(hasta) or desde > hasta:
        raise ValueError('Riesgo: ventana inválida')
    actividades, faltantes = [], []
    residuos, ref, disenos = {}, {}, {}
    for a, s in sorted(series.items()):
        f, reg, falta = _calibrar_fila(a, s, desde, hasta, juicios or {}, recursos_tarifa)
        if falta:
            faltantes.append(falta)
        if f is not None:
            actividades.append(f)
        if reg:
            residuos[a], ref[a], disenos[a] = reg
    rho, metodo = _rho(residuos, faltantes, rho_juicio)
    cal = dict(desde=desde, hasta=hasta, meses=_meses(desde, hasta))
    b = dict(version='R-1', calibracion=cal, rho_comun=rho, metodo_rho=metodo,
             actividades=actividades, faltantes=faltantes)
    err = validar(b, hasta)
    if err:
        raise ValueError('; '.join(err))
    validar_prediccion(b, disenos)
    return b, ref, disenos


def calibrar(series, desde, hasta, *, rho_juicio=None, juicios=None, recursos_tarifa=None):
    """API R-1 de dos valores; para simular Student usar calibrar_prediccion."""
    b, ref, _ = calibrar_prediccion(series, desde, hasta, rho_juicio=rho_juicio,
                                    juicios=juicios, recursos_tarifa=recursos_tarifa)
    return b, ref


def _calibracion_valida(c, periodo_base):
    if not isinstance(c, dict) or set(c) != {'desde', 'hasta', 'meses'}:
        return False
    if not _mes(c['desde']) or not _mes(c['hasta']) or c['desde'] > c['hasta']:
        return False
    if periodo_base and c['hasta'] > periodo_base:
        return False
    return type(c['meses']) is int and c['meses'] >= 1


def _regresion_valida(a):
    if a['nivel'] != 'sustentado' or a['n'] < 6 or a['triangular'] is not None:
        return False
    if not isinstance(a['inductor'], str) or not a['inductor'].strip():
        return False
    campos = ('fijo', 'variable_por_unidad', 'se_residual', 'r2_ajustado')
    if not all(_numero(a[k]) for k in campos):
        return False
    return a['variable_por_unidad'] > 0 and a['se_residual'] > 0 and a['r2_ajustado'] >= .70


def _triangular_valida(a):
    t = a['triangular']
    if any(a[k] is not None for k in ('inductor', 'fijo', 'variable_por_unidad', 'se_residual')):
        return False
    if not isinstance(t, dict) or set(t) != {'a', 'm', 'b', 'fuente'}:
        return False
    if not all(_numero(t[k]) for k in ('a', 'm', 'b')) or not t['a'] <= t['m'] <= t['b']:
        return False
    if not isinstance(t['fuente'], str) or not t['fuente'].strip():
        return False
    return a['n'] >= 6 or 'juicio' in t['fuente'].casefold()


def _validar_fila(a, vistos, meses, e):
    if not isinstance(a, dict) or set(a) != CAMPOS:
        e.append('riesgo: fila de actividad inválida')
        return 0
    cod = a['actividad']
    if not isinstance(cod, str) or not cod.strip() or cod in vistos:
        e.append('riesgo: actividad duplicada o inválida')
        return 0
    vistos.add(cod)
    if type(a['n']) is not int or not 1 <= a['n'] <= meses:
        e.append(f'riesgo {cod}: n inválido')
        return 0
    if not isinstance(a['nivel'], str) or a['nivel'] not in NIVELES:
        e.append(f'riesgo {cod}: nivel inválido')
    r2 = a['r2_ajustado']
    if r2 is not None and (not _numero(r2) or r2 > 1 + 1e-10):
        e.append(f'riesgo {cod}: R2 inválido')
    if a['metodo'] == 'REGRESION':
        if not _regresion_valida(a):
            e.append(f'riesgo {cod}: regresión no sustentada o inválida')
        return 1
    if a['metodo'] == 'TRIANGULAR':
        if not _triangular_valida(a):
            e.append(f'riesgo {cod}: triangular inválida o sin juicio')
    else:
        e.append(f'riesgo {cod}: método inválido')
    return 0


def _validar_rho(b, regs, e):
    metodo = b['metodo_rho']
    if isinstance(metodo, str) and 'juicio' in metodo.casefold():
        if regs >= 3:
            e.append('riesgo: rho de juicio con tres o más regresiones')
        f = b['faltantes']
        if not isinstance(f, list) or not any(isinstance(x, str) and 'rho' in x.casefold() for x in f):
            e.append('riesgo: rho de juicio no declarado en faltantes')
    elif regs < 3:
        e.append('riesgo: menos de tres regresiones requiere rho de juicio declarado')


def validar(b, periodo_base=None):
    """Validación estructural R-1; no consulta archivos ni recalibra."""
    campos = {'version', 'calibracion', 'rho_comun', 'metodo_rho', 'actividades', 'faltantes'}
    if not isinstance(b, dict) or set(b) != campos or b.get('version') != 'R-1':
        return ['riesgo: estructura o versión inválida']
    c = b['calibracion']
    if not _calibracion_valida(c, periodo_base):
        return ['riesgo: calibración inválida o posterior a la base']
    meses = _meses(c['desde'], c['hasta'])
    e = []
    if c['meses'] != meses:
        e.append('riesgo: número de meses no coincide con ventana')
    if not _numero(b['rho_comun']) or not 0 <= b['rho_comun'] <= .9:
        e.append('riesgo: rho fuera de [0,0.9]')
    if not isinstance(b['metodo_rho'], str) or not b['metodo_rho'].strip():
        e.append('riesgo: falta método rho')
    if not isinstance(b['faltantes'], list) or any(not isinstance(x, str) for x in b['faltantes']):
        e.append('riesgo: faltantes inválidos')
    if not isinstance(b['actividades'], list):
        return e + ['riesgo: actividades inválidas']
    vistos = set()
    regs = sum(_validar_fila(a, vistos, meses, e) for a in b['actividades'])
    _validar_rho(b, regs, e)
    return e


def validar_prediccion(b, disenos):
    """Diseño completo por regresión: no hay sustitución silenciosa de sxx."""
    regs = {a['actividad']: a for a in b['actividades'] if a['metodo'] == 'REGRESION'}
    if not isinstance(disenos, dict) or set(disenos) != set(regs):
        raise ValueError('M34: diseño predictivo incompleto')
    for cod, d in disenos.items():
        if not isinstance(d, dict) or set(d) != {'n', 'media_x', 'sxx'}:
            raise ValueError(cod + ': diseño predictivo inválido')
        if type(d['n']) is not int or d['n'] != regs[cod]['n']:
            raise ValueError(cod + ': n del diseño no coincide')
        if not _numero(d['media_x']) or not _numero(d['sxx']) or d['sxx'] <= 0:
            raise ValueError(cod + ': diseño predictivo inválido')


def escala_prediccion(a, q, d):
    """Escala de Student para una observación individual (no de la media)."""
    return a['se_residual'] * sqrt(1 + 1 / d['n'] + (q - d['media_x']) ** 2 / d['sxx'])


def intervalo_prediccion(a, q, d, probabilidades=(.1, .9)):
    media = a['fijo'] + a['variable_por_unidad'] * q
    return media + escala_prediccion(a, q, d) * cuantil_t(probabilidades, d['n'] - 2)


def _muestra_fila(a, cantidades, z, u, prediccion):
    if a['metodo'] == 'TRIANGULAR':
        t = a['triangular']
        return triangular(u, t['a'], t['m'], t['b'])
    cod = a['actividad']
    q = cantidades.get(cod)
    if not _numero(q) or q < 0:
        raise ValueError(cod + ': falta cantidad en inductor ' + a['inductor'])
    if prediccion is None:
        # Compatibilidad explícita con bloques R-1 históricos sin diseño.
        return a['fijo'] + a['variable_por_unidad'] * q + a['se_residual'] * z
    return intervalo_prediccion(a, q, prediccion[cod], u)


def muestras(b, cantidades, *, seleccionar=None, rho=None, n=10000,
             semilla=20261201, prediccion=None):
    """R-1 legado sin diseño; para M34 segunda enmienda pasar prediccion.

    La cópula gaussiana conserva U y transforma sus marginales por Student.
    """
    if prediccion is not None:
        validar_prediccion(b, prediccion)
    filas = [a for a in b['actividades'] if seleccionar is None or a['actividad'] in seleccionar]
    if not filas:
        raise ValueError('Riesgo: sin actividades para simular')
    z, u = uniformes(n, len(filas), semilla, b['rho_comun'] if rho is None else rho)
    x = np.empty_like(z)
    for i, a in enumerate(filas):
        x[:, i] = _muestra_fila(a, cantidades, z[:, i], u[:, i], prediccion)
    return filas, x


def admisibilidad(muestras_actividad, total=None):
    """Diagnóstico, no reparación: conservar las muestras negativas para auditoría."""
    x = np.asarray(muestras_actividad, dtype=float)
    if x.ndim != 2 or len(x) < 2 or not x.size or not np.isfinite(x).all():
        raise ValueError('Riesgo: muestras de actividad inválidas')
    negativos = int(np.sum(x < 0))
    trayectorias = int(np.sum(np.any(x < 0, axis=1)))
    negativos_total = 0
    if total is not None:
        t = np.asarray(total, dtype=float)
        if t.shape != (len(x),) or not np.isfinite(t).all():
            raise ValueError('Riesgo: muestras totales inválidas')
        negativos_total = int(np.sum(t < 0))
    apto = negativos == negativos_total == 0
    return dict(estado='CONDICIONADO' if apto else 'ABSTENCION',
                simulaciones=len(x), negativos_actividad=negativos,
                trayectorias_negativas=trayectorias, negativos_total=negativos_total,
                motivo=None if apto else 'Costos negativos simulados: no recomendar ni certificar riesgo.')


def _sensibilidad_vista(b, ref, prediccion):
    filas = []
    for rho in (0, b['rho_comun'], .6):
        _, x = muestras(b, ref, rho=rho, prediccion=prediccion)
        total = x.sum(axis=1)
        filas.append(dict(rho=rho, **resumen(total), admisibilidad=admisibilidad(x, total)))
    return filas


def _interpretacion_rho(b, componentes, prediccion=None):
    """Metadatos de lectura; no intervienen en estimación ni simulación R-1."""
    actividades = {a['actividad']: a for a in b['actividades']}
    cubiertos = sorted(set(componentes) & set(actividades))
    omitidos = sorted(set(actividades) - set(cubiertos))
    regresiones = sorted(a for a, f in actividades.items() if f['metodo'] == 'REGRESION')
    empirico = b['metodo_rho'] == METODO_RHO
    candidatas = regresiones if empirico else []
    if empirico:
        estimacion = ('Proxy: media aritmética no ponderada de correlaciones de Pearson entre pares de residuos '
                      'estandarizados de actividades REGRESION, usando meses solapados con variación; pares con menos de 2 meses o sin variación se omiten; se recorta a [0, 0.9].')
        formula = 'rho = clip(media_pares(corr(e_i/se_i, e_j/se_j)), 0, 0.9)'
    else:
        estimacion = 'Juicio declarado en PARAMETRO o rho=0 como referencia neutral de independencia; no es una estimación empírica de dependencia.'
        formula = 'rho = valor de juicio declarado; si no existe, rho = 0'
    marginales = []
    metodos = {actividades[a]['metodo'] for a in cubiertos}
    if 'REGRESION' in metodos:
        marginales.append('REGRESION: Student individual con diseño/apalancamiento' if prediccion is not None
                          else 'REGRESION: normal histórica R-1 sin diseño predictivo')
    if 'TRIANGULAR' in metodos:
        marginales.append('TRIANGULAR: cuantiles históricos o juicio declarado')
    return dict(
        parametro=float(b['rho_comun']), metodo=b['metodo_rho'], limite='[0, 0.9]',
        modelo=('Factor normal latente compartido: Z_i=sqrt(rho)·Z_0 + sqrt(1-rho)·epsilon_i; '
                'Phi(Z_i) pasa por la marginal propia de cada actividad.'),
        estimacion=estimacion, formula_estimacion=formula,
        actividades_regresion_calibradas=regresiones,
        actividades_regresion_candidatas_en_estimacion=candidatas,
        componentes_cubiertos=cubiertos, componentes_omitidos=omitidos,
        componentes_fuera_modelo=['materiales', 'actividades sin riesgo publicado', 'otros costos no asignados'],
        incertidumbre_parametro=('Estimación puntual: no se calcula error estándar ni intervalo para rho. '
                                 'La sensibilidad 0/rho/0.6 representa escenarios, no un intervalo de confianza.'),
        incertidumbre_marginal='; '.join(marginales) or 'sin marginal de actividad incluida',
        dependencia_causal_acreditada=False,
        limitacion_dependencia=('La asociación residual sirve de proxy para el parámetro latente; no prueba causa '
                                'común ni valida la dependencia futura o la cópula.'),
        implicacion=('Representa co-movimiento latente entre las actividades cubiertas. No se extiende a materiales '
                     'ni a componentes omitidos; cambia la distribución conjunta y sus colas, no las marginales ni '
                     'una garantía del costo total de la OT.'))


def vista(b, ref, prediccion=None):
    if not b['actividades']:
        return None
    filas, x = muestras(b, ref, prediccion=prediccion)
    r = resumir(x, [a['actividad'] for a in filas])
    info = {a['actividad']: a for a in filas}
    for a in r['actividades']:
        f = info[a['actividad']]
        a.update(metodo=f['metodo'], inductor=f['inductor'], cantidad_referencia=ref.get(a['actividad']))
    r['admisibilidad'] = admisibilidad(x, x.sum(axis=1))
    r['sensibilidad'] = _sensibilidad_vista(b, ref, prediccion)
    r['lectura'] = ('Escenario mensual de actividades cubiertas, con cantidades del último mes activo '
                    'de calibración; no es costo total de empresa ni pronóstico de demanda. ')
    if prediccion is not None:
        r['prediccion'] = prediccion
        r['metodo_prediccion'] = 'STUDENT_INDIVIDUAL'
        r['lectura'] += 'Student individual con apalancamiento (sin truncar); precios del cierre si hay tarifas documentadas.'
    else:
        r['lectura'] += 'Normal histórica R-1 sin diseño predictivo.'
    r['calibracion'] = b['calibracion']
    r['faltantes'] = b['faltantes']
    r['rho_interpretacion'] = _interpretacion_rho(
        b, [a['actividad'] for a in filas], prediccion)
    return r


def publicar(libro, h, prev, emp, per, reglas, medidas, params):
    config = configuracion(params, emp, per)
    if config is None:
        return None, None
    s = historia_actividades.extraer(libro, h, prev, emp, config['desde'],
                                    config['hasta'], reglas, medidas, config['recursos_tarifa'])
    b, ref, disenos = calibrar_prediccion(s, **config)
    return b, vista(b, ref, disenos)


def _medidas_calibracion(resultado, medidas, b):
    emp = resultado.get('empresa', {}).get('codigo')
    c = b['calibracion']
    med = [m for m in medidas if m.get('MED_NIVEL') == 'OBJ'
           and m.get('MED_EMP') in (None, '', emp)
           and c['desde'] <= str(m.get('MED_PER')) <= c['hasta']]
    ps = sorted({str(m['MED_PER']) for m in med}, reverse=True)
    return [(p, inductores.series_desde_medidas(med, [p], emp)) for p in ps]


def _participacion(a, q, vigente, meses):
    cod = a['actividad']
    elegido = criterio(cod, a['inductor']) if a['metodo'] == 'REGRESION' else None
    for p, ss in meses:
        v = serie_inductor(ss, vigente) if vigente else None
        x = serie_inductor(ss, elegido) if elegido else None
        if not v or v[0] <= 0 or (elegido and (not x or x[0] < 0)):
            continue
        if q > v[0] + 1e-9:
            return None, cod + ': pedido excede volumen mensual de referencia; sin extrapolación'
        ref = float(x[0]) if elegido else 0.
        part = dict(fraccion=float(q / v[0]), periodo=p, criterio=vigente,
                    cantidad_pedido=float(q), cantidad_mensual=float(v[0]))
        if elegido:
            esperanza = a['fijo'] + a['variable_por_unidad'] * ref
        else:
            t = a['triangular']
            esperanza = (t['a'] + t['m'] + t['b']) / 3
        return (ref, part, esperanza), None
    return None, cod + ': no hay medida mensual comparable en calibración'


def _participaciones(resultado, medidas, cantidades, b):
    reglas = {f['actividad']: f['inductor'] for f in resultado['planeamiento']['tasas']}
    meses = _medidas_calibracion(resultado, medidas, b)
    refs, parts, esperanzas, omisiones = {}, {}, {}, []
    for a in b['actividades']:
        cod = a['actividad']
        q = cantidades.get(cod, 0)
        if not q:
            continue
        if not _numero(q) or q < 0:
            raise ValueError('Riesgo: cantidad del pedido inválida')
        datos, falta = _participacion(a, q, reglas.get(cod), meses)
        if falta:
            omisiones.append(falta)
        else:
            refs[cod], parts[cod], esperanzas[cod] = datos
    cubiertas = {f['actividad'] for f in b['actividades']}
    omisiones.extend(a + ': sin riesgo publicado' for a, q in sorted(cantidades.items())
                     if q and a not in cubiertas)
    return refs, parts, esperanzas, omisiones


def cotizar(resultado, medidas, cantidades, costo):
    """Imputa desviaciones mensuales; no calibra riesgo individual por OT."""
    b = (resultado.get('planeamiento') or {}).get('riesgo')
    if not b:
        return None
    refs, parts, esperanzas, omisiones = _participaciones(resultado, medidas, cantidades, b)
    if not parts:
        return None
    disenos = (resultado.get('costo_estocastico') or {}).get('prediccion')
    requiere = any(a['metodo'] == 'REGRESION' and a['actividad'] in parts
                   for a in b['actividades'])
    if requiere and disenos is None:
        raise ValueError('M34: recalcular REAL para obtener el diseño de Student')
    filas, x = muestras(b, refs, seleccionar=parts, prediccion=disenos)
    cods = [a['actividad'] for a in filas]
    desv = x - np.array([esperanzas[a] for a in cods])
    total = float(costo) + desv @ np.array([parts[a]['fraccion'] for a in cods])
    s = resumen(total, float(costo))
    traza = _traza_cotizacion(filas, refs, parts, esperanzas, x, costo, total, disenos)
    interpretacion_rho = _interpretacion_rho(b, parts, disenos)
    return dict(traza=traza, costo_p50=round(s['p50'], 2), costo_p90=round(s['p90'], 2),
                prob_superar_cotizado=s['prob_superar'], rho_comun=b['rho_comun'],
                rho_interpretacion=interpretacion_rho,
                actividades=parts, faltantes=omisiones, simulaciones=len(total),
                escenarios_negativos=int(np.sum(total < 0)),
                admisibilidad=admisibilidad(x, total),
                metodo=('Costo ABC cotizado + desviaciones de bolsas mensuales R-1 asignadas por '
                        'fracción del criterio vigente respecto al último mes comparable. '
                        'La triangular mensual no escala por volumen. Supuesto de imputación, '
                        'no intervalo calibrado por pedido; materiales y actividades no cubiertas quedan deterministas.'))


def _traza_cotizacion(filas, refs, parts, esperanzas, x, costo, total, disenos):
    """Primera muestra efectiva; no genera otra secuencia aleatoria."""
    detalle = []
    for i, a in enumerate(filas):
        cod = a['actividad']
        esperado = esperanzas[cod]
        muestra = float(x[0, i])
        fraccion = parts[cod]['fraccion']
        detalle.append(dict(actividad=cod, referencia=refs[cod], esperado=esperado,
                            simulado=muestra, desviacion=muestra-esperado,
                            fraccion=fraccion, ajuste=(muestra-esperado)*fraccion,
                            marginal=a))
    return dict(semilla=20261201, indice=0, costo_base=float(costo),
                filas=detalle, total=float(total[0]), disenos=disenos,
                formula='Costo base + suma[(costo simulado mensual − esperanza mensual) × fracción]')


def aplicar_riesgo_ot_local(cotizacion, libro, empresa, resultado, meses, periodo_objetivo,
                            config_servidor, *, now=None):
    """Opt-in consultivo; no modifica R-1 ni acepta fuente del body."""
    from .riesgo_ot_local import aplicar_desde_servidor
    return aplicar_desde_servidor(cotizacion, libro, empresa, resultado, meses,
                                 periodo_objetivo, config_servidor, now=now)

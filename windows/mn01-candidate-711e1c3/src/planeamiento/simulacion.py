"""N11: Monte Carlo reproducible; función evaluadora inyectada (no usa recosteo)."""
import random, math


def _numero(v):
    """Rechaza booleanos y valores no finitos antes de simular."""
    return type(v) in (int, float) and math.isfinite(v)


def _validar_simulacion(factores, n, colchon):
    """Valida todos los factores aun si una corrida no llega a ejecutarse."""
    if type(n) is not int or n < 1 or not _numero(colchon):
        raise ValueError('parámetros de simulación inválidos')
    if not isinstance(factores, dict):
        raise ValueError('factores deben ser un mapa')
    for k, v in factores.items():
        if (not isinstance(k, str) or not k.strip() or not isinstance(v, (tuple, list))
                or len(v) != 3 or not all(_numero(x) for x in v) or not v[0] <= v[1] <= v[2]):
            raise ValueError('distribución triangular inválida: ' + str(k))


def percentil(xs, p):
    """Calcula un percentil de una muestra."""
    a = list(xs)
    if not a or not _numero(p) or not 0 <= p <= 1 or not all(_numero(x) for x in a):
        raise ValueError('percentil inválido')
    a.sort()
    i = (len(a) - 1) * p
    j = int(i)
    return a[j] + (a[min(j + 1, len(a) - 1)] - a[j]) * (i - j)

def simular(evaluar, factores, n, semilla, colchon):
    """Evalúa escenarios reproducibles con la semilla indicada."""
    _validar_simulacion(factores, n, colchon)
    r = random.Random(semilla)
    cajas = []
    util = []
    perfora = 0
    for _ in range(n):
        valores = {}
        for k, (a, m, b) in sorted(factores.items()):
            valores[k] = a if a == b else r.triangular(a, b, m)
        s = evaluar(valores)
        c = list(s['cajas'])
        u = s['utilidad_neta']
        if not c or not all(_numero(x) for x in c + [u]):
            raise ValueError('corrida inválida')
        if cajas and len(c) != len(cajas[0]):
            raise ValueError('horizonte inconsistente')
        cajas.append(c)
        util.append(u)
        perfora += min(c) < colchon - 1e-07
    p = lambda xs: dict(p05=percentil(xs, 0.05), p50=percentil(xs, 0.5), p95=percentil(xs, 0.95))
    return dict(n=n, semilla=semilla, utilidad=p(util), caja=[p(x) for x in zip(*cajas)],
        probabilidad_perforacion=perfora / n)

def simular_riesgo(evaluar, factores, n, semilla, colchon, *, correlacion=None, calibrado=None):
    """Reporta factibilidad incondicional y cuantiles condicionados explícitos.
    Captura solo CajaInfactible; errores de programación/datos no se convierten en riesgo.
    La evaluación puede incluir cajas_pre_financiar y saldo_deuda.
    """
    if calibrado is not None:
        if not _numero(colchon) or colchon!=calibrado['plan']['caja_min'] or factores or correlacion is not None:
            raise ValueError('Parámetros de riesgo calibrado contradictorios')
        from .montecarlo_calibrado import simular_calibrado
        return simular_calibrado(**calibrado,n=n,semilla=semilla)
    from .finanzas import CajaInfactible
    _validar_simulacion(factores, n, colchon)
    siguiente = _generador(factores, semilla, correlacion)
    cajas = []
    util = []
    previas = []
    deuda = []
    inviables = {}
    perfora = 0
    con_pre = 0
    pre_perfora = 0
    for _ in range(n):
        v = siguiente()
        try:
            s = evaluar(v)
        except CajaInfactible as exc:
            k = str(exc.periodo) if exc.periodo is not None else 'desconocido'
            inviables[k] = inviables.get(k, 0) + 1
            if exc.previa is not None:
                if not _numero(exc.previa):
                    raise ValueError('caja previa infactible inválida') from exc
                con_pre += 1
                pre_perfora += int(exc.previa < colchon - 1e-07)
            continue
        con_pre, pre_perfora, perfora = _agregar_simulacion(s, cajas, util, previas, deuda, con_pre, pre_perfora, perfora, colchon)
    resultado = _resumir_riesgo(n, semilla, cajas, util, previas, deuda, inviables,
                                perfora, con_pre, pre_perfora)
    if correlacion is not None:
        resultado['dependencia'] = 'Cópula gaussiana; correlación latente declarada, no calibrada'
    return resultado


def _agregar_simulacion(s, cajas, util, previas, deuda, con_pre, pre_perfora, perfora, colchon):
    """Valida y agrega una simulación factible."""
    c = list(s['cajas'])
    u = s['utilidad_neta']
    pre = s.get('cajas_pre_financiar')
    sd = s.get('saldo_deuda')
    if not c or not all(_numero(x) for x in c + [u]):
        raise ValueError('corrida inválida')
    if cajas and len(c) != len(cajas[0]):
        raise ValueError('horizonte inconsistente')
    if pre is not None:
        if len(pre) != len(c) or not all(_numero(x) for x in pre):
            raise ValueError('cajas previas inválidas')
        con_pre += 1
        pre_perfora += int(min(pre) < colchon - 1e-07)
        previas.append(pre)
    if sd is not None:
        if len(sd) != len(c) or not all(_numero(x) and x >= 0 for x in sd):
            raise ValueError('deuda inválida')
        deuda.append(sd)
    cajas.append(c)
    util.append(u)
    perfora += int(min(c) < colchon - 1e-07)
    return con_pre, pre_perfora, perfora


def _resumir_riesgo(n, semilla, cajas, util, previas, deuda, inviables,
                     perfora, con_pre, pre_perfora):
    """Resume probabilidades y cuantiles con denominadores explícitos."""
    nf = len(cajas)
    ni = n - nf

    def p(xs):
        """Resume la distribución por percentiles."""
        return dict(p05=percentil(xs, 0.05), p50=percentil(xs, 0.5), p95=percentil(xs, 0.95)) if xs else None

    def por_periodo(xs):
        """Agrupa los resultados simulados por período."""
        return [p(x) for x in zip(*xs)] if xs else []
    # El indicador incondicional considera tanto perforaciones observadas como infactibilidades.
    # Para la métrica previa, reportar cobertura: los escenarios truncados pueden no observar toda la trayectoria.
    return dict(n=n, semilla=semilla, factibles=nf, infactibles=ni, infactibles_por_periodo=inviables,
        probabilidad_infactibilidad=ni / n, probabilidad_perforacion_o_infactibilidad=(ni + perfora) / n,
        probabilidad_perforacion_condicional=perfora / nf if nf else None, utilidad_condicional=p(util),
        caja_condicional=por_periodo(cajas), caja_previa_condicional=por_periodo(previas),
        deuda_condicional=por_periodo(deuda), cobertura_previa=con_pre / n,
        cobertura_deuda_condicional=len(deuda) / nf if nf else None,
        cobertura_caja_previa_condicional=len(previas) / nf if nf else None,
        probabilidad_previa_observada=pre_perfora / con_pre if con_pre else None,
        nota='Cuantiles condicionados a factibilidad; riesgo de caja previo observado puede estar truncado en corridas inviables.')


def _generador(factores, semilla, correlacion):
    """Conserva la secuencia histórica si no se declara dependencia."""
    if correlacion is not None:
        from .correlacion import generador_correlacion
        return generador_correlacion(factores, correlacion, semilla)
    r = random.Random(semilla)
    def siguiente():
        """Marginales independientes como en S9."""
        return {k: a if a == b else r.triangular(a, b, m) for k, (a,m,b) in sorted(factores.items())}
    return siguiente


def _sensibilidad_evaluar(evaluar, valores):
    """No convierte un error del evaluador en una cifra de sensibilidad."""
    from .finanzas import CajaInfactible
    try:
        r = evaluar(valores)
    except CajaInfactible as e:
        return dict(factible=False, periodo=e.periodo)
    c = list(r['cajas'])
    u = r['utilidad_neta']
    if not c or not all(_numero(x) for x in c+[u]):
        raise ValueError('Evaluación de sensibilidad inválida')
    return dict(factible=True, caja_min=min(c), utilidad=u)


def sensibilidad(evaluar, factores):
    """Variación uno-a-la-vez en extremos, con los demás factores en su moda.

    No atribuye causalidad ni sustituye la simulación correlacionada.
    Las evaluaciones inviables no se transforman en resultados cero.
    """
    _validar_simulacion(factores, 1, 0)
    base = {k:v[1] for k,v in factores.items()}
    referencia = _sensibilidad_evaluar(evaluar, dict(base))
    filas = []
    for k,(a,m,b) in sorted(factores.items()):
        extremos = [_sensibilidad_evaluar(evaluar, base | {k:v}) for v in (a,b)]
        diferencias = None
        if all(x['factible'] for x in extremos):
            diferencias = {c: extremos[1][c]-extremos[0][c] for c in ('caja_min','utilidad')}
        filas.append(dict(factor=k, bajo=extremos[0], alto=extremos[1], diferencia=diferencias))
    return dict(base=referencia, factores=filas, metodo='Un factor a la vez; los otros en su moda')

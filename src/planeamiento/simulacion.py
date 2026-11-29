"""N11: Monte Carlo reproducible; función evaluadora inyectada (no usa recosteo)."""
import random, math

def percentil(xs, p):
    """Calcula un percentil de una muestra."""
    a = sorted(xs)
    i = (len(a) - 1) * p
    j = int(i)
    return a[j] + (a[min(j + 1, len(a) - 1)] - a[j]) * (i - j)

def simular(evaluar, factores, n, semilla, colchon):
    """Evalúa escenarios reproducibles con la semilla indicada."""
    if type(n) is not int or n < 1:
        raise ValueError('corridas inválidas')
    r = random.Random(semilla)
    cajas = []
    util = []
    perfora = 0
    for _ in range(n):
        valores = {}
        for k, (a, m, b) in factores.items():
            if not a <= m <= b:
                raise ValueError('distribución triangular inválida')
            valores[k] = a if a == b else r.triangular(a, b, m)
        s = evaluar(valores)
        c = list(s['cajas'])
        u = s['utilidad_neta']
        if not c or not all((math.isfinite(x) for x in c + [u])):
            raise ValueError('corrida inválida')
        if cajas and len(c) != len(cajas[0]):
            raise ValueError('horizonte inconsistente')
        cajas.append(c)
        util.append(u)
        perfora += min(c) < colchon - 1e-07
    p = lambda xs: dict(p05=percentil(xs, 0.05), p50=percentil(xs, 0.5), p95=percentil(xs, 0.95))
    return dict(n=n, semilla=semilla, utilidad=p(util), caja=[p(x) for x in zip(*cajas)],
        probabilidad_perforacion=perfora / n)

def simular_riesgo(evaluar, factores, n, semilla, colchon):
    """Reporta factibilidad incondicional y cuantiles condicionados explícitos.
    Captura solo CajaInfactible; errores de programación/datos no se convierten en riesgo.
    La evaluación puede incluir cajas_pre_financiar y saldo_deuda.
    """
    from .finanzas import CajaInfactible
    if type(n) is not int or n < 1 or (not math.isfinite(colchon)):
        raise ValueError('parámetros de simulación inválidos')
    for k, (a, m, b) in factores.items():
        if not all((math.isfinite(x) for x in (a, m, b))) or not a <= m <= b:
            raise ValueError('distribución triangular inválida: ' + k)
    r = random.Random(semilla)
    cajas = []
    util = []
    previas = []
    deuda = []
    inviables = {}
    perfora = 0
    con_pre = 0
    pre_perfora = 0
    for _ in range(n):
        v = {k: a if a == b else r.triangular(a, b, m) for k, (a, m, b) in sorted(factores.items())}
        try:
            s = evaluar(v)
        except CajaInfactible as exc:
            k = str(exc.periodo) if exc.periodo is not None else 'desconocido'
            inviables[k] = inviables.get(k, 0) + 1
            if exc.previa is not None:
                con_pre += 1
                pre_perfora += int(exc.previa < colchon - 1e-07)
            continue
        con_pre, pre_perfora, perfora = _agregar_simulacion(s, cajas, util, previas, deuda, con_pre, pre_perfora, perfora, colchon)
    return _resumir_riesgo(n, semilla, cajas, util, previas, deuda, inviables,
                          perfora, con_pre, pre_perfora)


def _agregar_simulacion(s, cajas, util, previas, deuda, con_pre, pre_perfora, perfora, colchon):
    """Valida y agrega una simulación factible."""
    c = list(s['cajas'])
    u = s['utilidad_neta']
    pre = s.get('cajas_pre_financiar')
    sd = s.get('saldo_deuda')
    if not c or not all((math.isfinite(x) for x in c + [u])):
        raise ValueError('corrida inválida')
    if cajas and len(c) != len(cajas[0]):
        raise ValueError('horizonte inconsistente')
    if pre is not None:
        if len(pre) != len(c) or not all((math.isfinite(x) for x in pre)):
            raise ValueError('cajas previas inválidas')
        con_pre += 1
        pre_perfora += int(min(pre) < colchon - 1e-07)
        previas.append(pre)
    if sd is not None:
        if len(sd) != len(c) or not all((math.isfinite(x) and x >= 0 for x in sd)):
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
        probabilidad_previa_observada=pre_perfora / con_pre if con_pre else None,
        nota='Cuantiles condicionados a factibilidad; riesgo de caja previo observado puede estar truncado en corridas inviables.')

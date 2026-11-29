"""N8: prueba de dominancia de política Marbell en la misma matriz que el óptimo.
Fixture de verificación, NO plan operativo. Ventas, aperturas y cierres fijos del caso;
precios y costos A constantes emulados; capacidad HH no publicada, opcional explícita.
No confundir la comparación restringida con certificación de C39.
"""
from .optimizador import Modelo, sumar, term, esc, total
from .marbell import DATOS, calcular, estados_replica, calcular_flujos
from math import ceil
from time import monotonic
PDF_L = [38000, 228000, 80000, 0, 109000, 0, 0, 0, 0, 0, 0, 0]

def _reconstruir(d, P, xo, pt, q, mp, b, L, A, I, C, mul, un, io):
    """Reconstruye el libro y verifica el óptimo con tolerancia del coordinador."""
    # Reconstrucción de cantidades y caja para comprobar libros, no solo objetivo.
    prod = {}
    materiales = {}
    for p, vs in d['ventas'].items():
        prod[p] = [dict(inicial=d['pt_inicial'][p] if t == 0 else float(xo[pt[p, t - 1]]),
            produccion=float(xo[q[p, t]]), ventas=vs[t], final=float(xo[pt[p, t]])) for t in P]
    for k, rec in d['receta'].items():
        materiales[k] = [dict(inicial=d['mp_inicial'][k] if t == 0 else float(xo[mp[k, t - 1]]),
            uso=sum((v * float(xo[q[p, t]]) for p, v in rec.items())), compra=float(xo[b[k, t]]),
            final=float(xo[mp[k, t]]), importe=float(xo[b[k, t]]) * d['precio_mp'][k]) for t in P]
    # Calcular flujos con hechos de financiación del óptimo, verificación independiente de la matriz.
    reales = [dict(prestamo=round(float(xo[L[t]])) * mul, amortizacion=max(0, float(xo[A[t]])),
        interes=max(0, float(xo[I[t]]))) for t in P]
    flujos = calcular_flujos(d, prod, materiales, caja_real=reales)
    e = estados_replica(d, flujos=flujos)
    err = max((abs(f['final'] - float(xo[C[t]])) for t, f in enumerate(flujos['caja'])))
    # CBC devuelve la solución con ~8 dígitos significativos; al reconstruir la caja mes a mes el
    # residuo se acumula (S5: 0.033 en 12 meses con saldos de ~S/ 900,000). Tolerancia = 1e-4 más
    # 1e-8 por la mayor cifra de caja y por el número de meses; con HiGHS sigue rigiendo ~1e-4.
    escala = max([1.0] + [abs(v) for f in flujos['caja'] for v in f.values() if isinstance(v, (int, float))])
    tol_caja = 0.0001 + 1e-08 * escala * len(P)
    if err > tol_caja or abs(e['utilidad_neta'] - un(io)) > 0.0001 or max((abs(f['diferencia']) for f in e['estados'])) > 0.0001:
        raise ArithmeticError('reconstrucción no concilia con la matriz')
    return flujos, e


def comparar(d=DATOS, *, backend='pulp', tiempo=30, capacidad_hh=None):
    """Contrasta el plan de política y el óptimo con la misma matriz."""
    base = calcular(d, PDF_L)
    libros = estados_replica(d, PDF_L)
    P = range(12)
    m, q, pt, b, mp, L, D, A, C, I, Y, fix, r, mul, interes_p, cota, up = _preparar_comparacion(d, base, libros)
    _produccion_comparable(d, P, m, q, pt, fix, base)
    _materiales_comparables(d, P, m, q, b, mp, fix, base, capacidad_hh)
    _finanzas_comparables(d, P, m, L, D, A, C, I, Y, q, b, fix, base, cota, mul, r)
    ob = {v: 1 for v in I.values()}
    m.restr(ob, u=interes_p + 1e-06)
    if not m.verificar([fix[i] for i in range(len(m.nombres))]):
        raise ValueError('política no satisface las mismas restricciones')
    desde = monotonic()
    n = len(m.filas)
    for j, v in fix.items():
        m.restr(term(j), v, v)
    ep, xp = m.resolver(ob, backend, tiempo)
    m.filas = m.filas[:n]
    if xp is None:
        return dict(estado='Política no certificada', solver=ep)
    saldo = tiempo - (monotonic() - desde)
    if saldo <= 0:
        return dict(estado='Límite')
    eo, xo = m.resolver(ob, backend, saldo)
    if xo is None:
        return dict(estado=eo, politica_factible=True)
    ip = float(total(ob, xp))
    io = float(total(ob, xo))
    un = lambda i: up - i - max(0, up - i) * d['ir']
    flujos, e = _reconstruir(d, P, xo, pt, q, mp, b, L, A, I, C, mul, un, io)
    return dict(estado='Optimal', backend=backend, politica_factible=True, utilidad_politica=un(ip),
        utilidad_optima=un(io), dominancia=un(io) >= un(ip) - 1e-06, interes_politica=ip, interes_optimo=io,
        flujos=flujos, estados=e, capacidad_certificada=capacidad_hh is not None,
        nota='[SUPUESTO] sin capacidad publicada no se impone límite HH; A emulado; ventas y stock final fijos; prueba fixture, no certificación operativa', segundos=monotonic() - desde)


def _preparar_comparacion(d, base, libros):
    """Prepara variables, cota de deuda y utilidad previa a intereses."""
    m = Modelo()
    q = {}
    pt = {}
    b = {}
    mp = {}
    L = {}
    D = {}
    A = {}
    C = {}
    I = {}
    Y = {}
    fix = {}
    r = d['tasa_anual'] / 12
    mul = d['multiplo']
    # Con demanda anual y cierre fijos, la utilidad antes de interés es constante
    # bajo la publicación A del fixture. Cota que no excluye ningún plan que domine
    # a la política: saldo sujeto a interés <= interés total de política / tasa.
    interes_p = sum((f['interes'] for f in base['caja']))
    if r <= 0:
        raise ValueError('comparación Marbell requiere tasa positiva del caso')
    cota = ceil(interes_p / r + 1e-06)
    up = sum((f['resultado'] for f in libros['estados'])) + interes_p
    return m, q, pt, b, mp, L, D, A, C, I, Y, fix, r, mul, interes_p, cota, up


def _produccion_comparable(d, P, m, q, pt, fix, base):
    """Construye el inventario de productos y fija la política de referencia."""
    for p, vs in d['ventas'].items():
        total_q = sum(vs) + d['pt_final'][p] - d['pt_inicial'][p]
        for t in P:
            j = q[p, t] = m.var(f'q:{p}:{t}', 0, total_q, True)
            k = pt[p, t] = m.var(f'pt:{p}:{t}', d['pt_final'][p] if t == 11 else 0,
                d['pt_final'][p] if t == 11 else d['pt_inicial'][p] + total_q, True)
            rhs = (d['pt_inicial'][p] if t == 0 else 0) - vs[t]
            m.restr(sumar(term(k), term(j, -1), term(pt[p, t - 1], -1) if t else {}), rhs, rhs)
            fix[j] = base['produccion'][p][t]['produccion']
            fix[k] = base['produccion'][p][t]['final']


def _materiales_comparables(d, P, m, q, b, mp, fix, base, capacidad_hh):
    """Construye balances de material y capacidad publicada o de sensibilidad."""
    for mat, rec in d['receta'].items():
        total_b = sum((rec[p] * (sum(d['ventas'][p]) + d['pt_final'][p] - d['pt_inicial'][p]) for p in rec)) + d['mp_final'][mat] - d['mp_inicial'][mat]
        for t in P:
            j = b[mat, t] = m.var(f'b:{mat}:{t}', 0, total_b, True)
            k = mp[mat, t] = m.var(f'mp:{mat}:{t}', d['mp_final'][mat] if t == 11 else 0,
                d['mp_final'][mat] if t == 11 else d['mp_inicial'][mat] + total_b, True)
            rhs = d['mp_inicial'][mat] if t == 0 else 0
            m.restr(sumar(term(k), term(j, -1), term(mp[mat, t - 1], -1) if t else {},
                {q[p, t]: v for p, v in rec.items()}), rhs, rhs)
            fix[j] = base['materiales'][mat][t]['compra']
            fix[k] = base['materiales'][mat][t]['final']
    if capacidad_hh is not None:
        if len(capacidad_hh) != 12 or min(capacidad_hh) < 0:
            raise ValueError('capacidad inválida')
        for t in P:
            m.restr({q[p, t]: v for p, v in d['hh'].items()}, u=capacidad_hh[t])


def _finanzas_comparables(d, P, m, L, D, A, C, I, Y, q, b, fix, base, cota, mul, r):
    """Construye deuda, intereses y caja con la misma matriz de referencia."""
    for t in P:
        L[t] = m.var(f'loan:{t}', 0, cota // mul, True)
        D[t] = m.var(f'debt:{t}', 0, 0 if t == 11 else cota)
        A[t] = m.var(f'amort:{t}', 0, cota)
        C[t] = m.var(f'cash:{t}', d['caja_min'])
        I[t] = m.var(f'int:{t}', 0, cota * r)
        Y[t] = m.var(f'draw:{t}', 0, 1, True)
        prev = term(D[t - 1], -1) if t else {}
        m.restr(sumar(term(D[t]), term(L[t], -mul), term(A[t]), prev), 0, 0)
        m.restr(sumar(term(I[t]), term(L[t], -mul * r), esc(prev, r)), 0, 0)
        m.restr({L[t]: mul, Y[t]: -cota}, u=0)
        m.restr({A[t]: 1, Y[t]: cota}, u=cota)
        # Caja: pagos variables a 30 días, resto de pagos y cobros del mismo fixture.
        var = {}
        const = base['pagos'][t]
        if t:
            var = sumar({q[p, t - 1]: v * (d['mod_hh'] + d['tasa_cif_replica']) for p, v in d['hh'].items()},
                {b[k, t - 1]: v for k, v in d['precio_mp'].items()})
            const -= base['mod'][t - 1] + base['cif'][t - 1] + base['compras'][t - 1]
        rhs = base['cobros'][t] - const + (d['apertura']['caja'] if t == 0 else 0)
        m.restr(sumar(term(C[t]), term(C[t - 1], -1) if t else {}, term(L[t], -mul), term(A[t]), term(I[t]),
            var), rhs, rhs)
        f = base['caja'][t]
        fix.update({L[t]: f['prestamo'] / mul, D[t]: f['saldo'], A[t]: f['amortizacion'], C[t]: f['final'],
            I[t]: f['interes'], Y[t]: int(f['prestamo'] > 0)})

"""N5/N9/N10: proyección genérica por rubros de ESTADO-PROYECTADO.
No genera asientos reales ni recostea. Las partidas de detalle deben publicarse
por el adaptador de A/B; el óptimo es la referencia independiente de caja y ER.
El catálogo es una vista de RUBRO-ESTADO, no entidad persistente nueva.
"""
from decimal import Decimal, InvalidOperation
TIPOS = {'ACTIVO', 'PASIVO', 'PATRIMONIO', 'INGRESO', 'GASTO'}

def _d(v):
    """Convierte importes a Decimal con validación."""
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal, str)):
        raise ValueError('importe contable inválido')
    try:
        r = Decimal(str(v))
    except InvalidOperation as e:
        raise ValueError('importe contable inválido') from e
    if not r.is_finite():
        raise ValueError('importe contable no finito')
    return r

def proyectar_optimo(resultado, *, catalogo, apertura, movimientos, tolerancia='0.01'):
    """Saldos débito positivos/crédito negativos. Cada movimiento tiene ID, fuente,
    período y partidas {cuenta,debe,haber}. Debe/Haber son magnitudes no negativas.
    Los movimientos no son inventados por B: si faltan, no se certifica el balance.
    """
    if resultado['estado'] != 'Optimal':
        raise ValueError('resultado no óptimo')
    tol = _d(tolerancia)
    if not 0 < tol <= Decimal('0.01'):
        raise ValueError('tolerancia contable inválida')
    if not catalogo or any((x.get('tipo') not in TIPOS or (x.get('caja',
        False) and x['tipo'] != 'ACTIVO') for x in catalogo.values())):
        raise ValueError('rubros inválidos')
    caja = {k for k, v in catalogo.items() if v.get('caja', False)}
    if not caja or set(apertura) != set(catalogo):
        raise ValueError('apertura/cuentas de caja incompletas')
    s = {k: _d(v) for k, v in apertura.items()}
    zero = Decimal(0)
    if abs(sum(s.values(), zero)) > tol or any((s[k] for k,
        v in catalogo.items() if v['tipo'] in ('INGRESO', 'GASTO'))):
        raise ValueError('apertura descuadrada o con resultados sin cerrar')
    T = len(resultado['flujos'])
    por = _asientos_por_periodo(movimientos, T, s, zero, tol)
    return _conciliar_periodos(resultado, por, s, zero, caja, catalogo, tol)


def _asientos_por_periodo(movimientos, T, s, zero, tol):
    """Valida y agrupa movimientos contables por período."""
    por = [[] for _ in range(T)]
    ids = set()
    for m in movimientos:
        i = m.get('id')
        t = m.get('periodo')
        f = m.get('fuente')
        if not isinstance(i,
            str) or not i or i in ids or (type(t) is not int) or (not 0 <= t < T) or (not isinstance(f,
            str)) or (not f.strip()):
            raise ValueError('movimiento sin identificación, período o fuente')
        ids.add(i)
        part = m.get('partidas', [])
        dif = zero
        asiento = {}
        if len(part) < 2:
            raise ValueError('movimiento sin contrapartida')
        for p in part:
            k = p['cuenta']
            d = _d(p['debe'])
            h = _d(p['haber'])
            if k not in s or min(d, h) < 0 or bool(d) == bool(h):
                raise ValueError('partida inválida')
            asiento[k] = asiento.get(k, zero) + d - h
            dif += d - h
        if abs(dif) > tol:
            raise ValueError('movimiento descuadrado: ' + i)
        por[t].append(asiento)
    return por


def _conciliar_periodos(resultado, por, s, zero, caja, catalogo, tol):
    """Reconcilia caja, resultado y patrimonio para cada período."""
    out = []
    acum = zero
    for t, (fl, asientos) in enumerate(zip(resultado['flujos'], por)):
        ini = sum((s[k] for k in caja))
        mov = {k: zero for k in s}
        for a in asientos:
            for k, v in a.items():
                mov[k] += v
                s[k] += v
        tipo = lambda p, vals: sum((vals[k] for k, v in catalogo.items() if v['tipo'] == p), zero)
        ingresos = -tipo('INGRESO', mov)
        gastos = tipo('GASTO', mov)
        neto = ingresos - gastos
        acum += neto
        ingresos_esperados = sum((_d(fl[k]) for k in ('ventas', 'ingresos_externos')), zero)
        gastos_esperados = sum((_d(fl[k]) for k in ('costos_y_gastos', 'depreciacion', 'interes_devengado', 'ir_devengado')), zero)
        cf = sum((s[k] for k in caja))
        activo = tipo('ACTIVO', s)
        pasivo = -tipo('PASIVO', s)
        patrimonio = -tipo('PATRIMONIO', s) + acum
        delta = sum((_d(fl[k]) for k in ('cobros', 'desembolsos', 'aportes')),
            zero) - sum((_d(fl[k]) for k in ('pagos', 'amortizacion', 'interes', 'igv', 'ir', 'dividendos')),
            zero)
        if abs(cf - _d(fl['caja_final'])) > tol or abs(cf - ini - delta) > tol or abs(ingresos - ingresos_esperados) > tol or abs(gastos - gastos_esperados) > tol or (abs(activo - pasivo - patrimonio) > tol):
            raise ValueError(f'estado del período {t} no concilia con óptimo/caja/ER')
        out.append(dict(periodo=t, ingresos=float(ingresos), gastos=float(gastos), neto=float(neto),
            caja=float(cf), activo=float(activo), pasivo=float(pasivo), patrimonio=float(patrimonio),
            diferencia=float(activo - pasivo - patrimonio), saldos={k: float(v) for k, v in s.items()}))
    return out

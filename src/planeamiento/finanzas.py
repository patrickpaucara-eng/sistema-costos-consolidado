"""N4–N6b: cálculos financieros puros; importes de costos llegan de A."""
from math import ceil, isfinite

class CajaInfactible(ValueError):
    """La política no satisface el colchón con el crédito disponible."""

    def __init__(self, mensaje, *, periodo=None, previa=None):
        """Conserva el período y la caja previa de la infactibilidad."""
        super().__init__(mensaje)
        self.periodo = periodo
        self.previa = previa

def deuda(capital, tasa, n, esquema='frances'):
    """Construye el cronograma de un préstamo con el esquema indicado."""
    if not isfinite(capital) or not isfinite(tasa) or capital < 0 or (tasa < 0) or (type(n) is not int) or (n < 1):
        raise ValueError('perfil inválido')
    if esquema not in ('frances', 'constante', 'bullet'):
        raise ValueError('esquema no soportado')
    cuota = capital / n if tasa == 0 else capital * tasa / (1 - (1 + tasa) ** (-n))
    saldo = capital
    out = []
    for j in range(1, n + 1):
        i = saldo * tasa
        a = saldo if j == n else cuota - i if esquema == 'frances' else capital / n if esquema == 'constante' else 0
        saldo -= a
        out.append(dict(periodo=j, amortizacion=a, interes=i, cuota=a + i, saldo=saldo))
    return out

def caja_revolvente(inicial, minimo, tasa, multiplo, cobros, pagos, limite=None, desembolsos_fijados=None,
    real=None):
    """Réplica Marbell: interés sobre saldo tras nuevo desembolso y antes de amortizar."""
    if any((isinstance(v, bool) or not isinstance(v, (int, float)) or (not isfinite(v)) for v in (inicial,
        minimo, tasa, multiplo, *cobros,
        *pagos))) or not 0 <= tasa < 1 or multiplo <= 0 or (minimo < 0) or (len(cobros) != len(pagos)) or (min([*cobros, *pagos, 0]) < 0):
        raise ValueError('parámetros de caja inválidos')
    if limite is not None and (isinstance(limite, bool) or not isfinite(limite) or limite < 0):
        raise ValueError('límite inválido')
    if desembolsos_fijados is not None and len(desembolsos_fijados) != len(cobros):
        raise ValueError('desembolsos incompletos')
    if real is not None and len(real) > len(cobros):
        raise ValueError('historia excede horizonte')
    caja = inicial
    saldo = 0
    out = []
    for t, (c, p) in enumerate(zip(cobros, pagos)):
        previa = caja + c - p
        l = max(0, ceil((minimo - previa + tasa * saldo) / (multiplo * (1 - tasa)))) * multiplo
        if real is not None and t < len(real):
            # El hecho cerrado puede violar colchón; se preservan desembolso/amortización observados.
            h = real[t]
            l = h['prestamo']
            a = h['amortizacion']
            interes = h['interes']
            if any((isinstance(v, bool) or not isfinite(v) for v in (l, a, interes))) or min(l, a,
                interes) < 0 or a > saldo + l + 1e-07:
                raise ValueError('historia de financiación incoherente')
            final = previa + l - interes - a
            saldo += l - a
            out.append(dict(inicial=caja, cobro=c, pago=p, previa=previa, prestamo=l, interes=interes,
                amortizacion=a, final=final, saldo=saldo))
            caja = final
            continue
        if desembolsos_fijados is not None and desembolsos_fijados[t] is not None:
            l = desembolsos_fijados[t]
            if l < 0 or l % multiplo:
                raise ValueError('desembolso fijado inválido')
        if limite is not None and saldo + l > limite:
            raise CajaInfactible('caja mínima infactible con límite de deuda', periodo=t, previa=previa)
        interes = (saldo + l) * tasa
        a = min(saldo, max(0, previa + l - interes - minimo)) if not l else 0
        final = previa + l - interes - a
        saldo += l - a
        if final < minimo - 1e-07:
            raise CajaInfactible('desembolso no cumple caja mínima', periodo=t, previa=previa)
        out.append(dict(inicial=caja, cobro=c, pago=p, previa=previa, prestamo=l, interes=interes,
            amortizacion=a, final=final, saldo=saldo))
        caja = final
    return out

def impuesto_anual(resultados, tasa, sistema='A'):
    """Calcula el impuesto por ejercicio y el arrastre de pérdidas."""
    if sistema not in ('A', 'B', 'SIN') or not 0 <= tasa <= 1:
        raise ValueError('régimen inválido')
    bolsa = []
    out = []
    for ano, u in enumerate(resultados):
        bolsa = [(y, p) for y, p in bolsa if sistema != 'A' or ano - y <= 4]
        limite = max(0, u) * (1 if sistema == 'A' else 0.5 if sistema == 'B' else 0)
        comp = 0
        resto = []
        for y, p in bolsa:
            c = min(p, limite - comp)
            comp += c
            if p > c:
                resto.append((y, p - c))
        if u < 0 and sistema != 'SIN':
            resto.append((ano, -u))
        bolsa = resto
        ir = tasa * (max(0, u) - comp)
        out.append(dict(resultado=u, compensacion=comp, impuesto=ir, neto=u - ir,
            perdida=sum((p for _, p in bolsa))))
    return out

def igv(ventas, compras, tasa):
    """Liquida débito, crédito y saldo a favor por período."""
    if len(ventas) != len(compras) or not 0 <= tasa <= 1:
        raise ValueError('IGV inválido')
    favor = 0
    out = []
    for v, c in zip(ventas, compras):
        if min(v, c) < 0:
            raise ValueError('base negativa')
        neto = favor + tasa * (c - v)
        favor = max(0, neto)
        out.append(dict(favor=favor, pago=max(0, -neto)))
    return out

def van(flujos, tasa):
    """Descuenta los flujos a una tasa declarada."""
    if tasa <= -1:
        raise ValueError('tasa inválida')
    return sum((v / (1 + tasa) ** i for i, v in enumerate(flujos)))

def tir(flujos):
    """Solo flujos convencionales: una inversión inicial y cobros no negativos."""
    if len(flujos) < 2 or flujos[0] >= 0 or min(flujos[1:]) < 0 or (not any(flujos[1:])):
        raise ValueError('TIR no unívoca o no definida')
    lo = -0.9999
    hi = 1.0
    while van(flujos, hi) > 0:
        hi = hi * 2 + 1
    for _ in range(100):
        m = (lo + hi) / 2
        if van(flujos, m) > 0:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2

def recuperacion(flujos, tasa=0):
    """Calcula el período de recuperación, si existe."""
    if not flujos or flujos[0] >= 0:
        raise ValueError('inversión inicial negativa requerida')
    acum = flujos[0]
    for i, v in enumerate(flujos[1:], 1):
        v = v / (1 + tasa) ** i
        if acum < 0 <= acum + v:
            return i - 1 - acum / v
        acum += v
    return None

def cppc(patrimonio, deuda_total, ke, kd):
    """Calcula el costo ponderado del capital."""
    if min(patrimonio, deuda_total) < 0 or patrimonio + deuda_total <= 0:
        raise ValueError('estructura inválida')
    return (patrimonio * ke + deuda_total * kd) / (patrimonio + deuda_total)

def superiora():
    """Reproduce los flujos del caso Superiora."""
    d = deuda(1500000, 0.05, 10)
    ingresos = [1000, 1100, 1150, 1200, 1250, 1300, 1350, 1400, 1450, 1500]
    egresos = [350, 400, 420, 450, 550, 600, 650, 700, 750, 750]
    fe = [-2000000]
    ff = [-500000]
    filas = []
    for j, (i, e) in enumerate(zip(ingresos, egresos)):
        dep = (200000 if j < 8 else 0) + (80000 if j < 5 else 0)
        margen = (i - e) * 1000
        interes = sum((x['interes'] for x in d[2 * j:2 * j + 2]))
        amort = sum((x['amortizacion'] for x in d[2 * j:2 * j + 2]))
        ie = 0.3 * max(0, margen - dep)
        iff = 0.3 * max(0, margen - dep - interes)
        fe.append(margen - ie)
        ff.append(margen - interes - amort - iff)
        filas.append(dict(ano=j + 1, interes=interes, amortizacion=amort, impuesto_e=ie, impuesto_f=iff,
            flujo_e=fe[-1], flujo_f=ff[-1]))
    kd = (1 + 0.05 * 0.7) ** 2 - 1
    ke = 40000 / 500000
    w = cppc(500000, 1500000, ke, kd)
    return dict(deuda=d, netos_deuda=[x['amortizacion'] + 0.7 * x['interes'] for x in d], kd=kd, ke=ke, cppc=w,
        flujo_e=fe, flujo_f=ff, filas=filas, tire=tir(fe), tirf=tir(ff), vane=van(fe, w), vanf=van(ff, ke),
        recuperacion_e=recuperacion(fe), recuperacion_f=recuperacion(ff),
        nota_van='[SUPUESTO] CPPC/Ke; tasa original no publicada')

def lineas_deuda(capital, perfil, fechas, *, ticket, version, centro, recurso):
    """N6: desembolso y cuotas como vistas CAJA/DEVENGADO; fechas explícitas."""
    from .lineas import linea
    if len(fechas) != len(perfil) + 1:
        raise ValueError('fechas de cronograma incompletas')

    def f(fecha, concepto, clase, base, importe, **extra):
        """Convierte el período a su fecha explícita."""
        return linea(ticket=ticket, version_plan=version, concepto=concepto, centro=centro, periodo=fecha[:7],
            recurso=recurso, base_control=base, monetario='S', monto=importe, fecha=fecha, clase=clase,
            estado='programado', **extra)
    out = [f(fechas[0], 'DESEMBOLSO', 'FINANCIAMIENTO', 'CAJA', capital, sentido='entrada')]
    for fecha, x in zip(fechas[1:], perfil):
        out.extend([f(fecha, 'AMORTIZACION', 'FINANCIAMIENTO', 'CAJA', x['amortizacion'], sentido='salida'),
            f(fecha, 'INTERES-CAJA', 'INTERES', 'CAJA', x['interes']),
            f(fecha, 'INTERES-DEVENGADO', 'INTERES', 'DEVENGADO', x['interes'])])
    return out

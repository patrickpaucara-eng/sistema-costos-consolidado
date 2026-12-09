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

def _validar_caja(inicial, minimo, tasa, multiplo, cobros, pagos, limite, desembolsos_fijados, real):
    """Rechaza entradas financieras inválidas antes de proyectar la caja."""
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


def caja_revolvente(inicial, minimo, tasa, multiplo, cobros, pagos, limite=None, desembolsos_fijados=None,
    real=None):
    """Réplica Marbell: interés sobre saldo tras nuevo desembolso y antes de amortizar."""
    _validar_caja(inicial, minimo, tasa, multiplo, cobros, pagos, limite, desembolsos_fijados, real)
    caja = inicial
    saldo = 0
    out = []
    for t, (c, p) in enumerate(zip(cobros, pagos)):
        previa = caja + c - p
        l = max(0, ceil((minimo - previa + tasa * saldo) / (multiplo * (1 - tasa)))) * multiplo
        if real is not None and t < len(real):
            # El hecho cerrado puede violar colchón; se preservan desembolso/amortización observados.
            l, a, interes, final, saldo = _financiacion_observada(real[t], saldo, previa)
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

def impuesto_anual(resultados, tasa, sistema='A', *, politica=None):
    """Calcula el impuesto por ejercicio y el arrastre de pérdidas."""
    from .politicas_vigencia import politica_arrastre
    regimen = politica_arrastre(sistema, politica)
    sistema = regimen['sistema']
    if not 0 <= tasa <= 1:
        raise ValueError('régimen inválido')
    bolsa = []
    out = []
    for ano, u in enumerate(resultados):
        bolsa = [(y, p) for y, p in bolsa if regimen['anos'] is None or ano - y <= regimen['anos']]
        limite = max(0, u) * regimen['fraccion']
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
    if isinstance(tasa, bool) or not isfinite(tasa) or tasa <= -1:
        raise ValueError('tasa inválida')
    flujos = tuple(flujos)
    if not flujos or any(isinstance(v, bool) or not isfinite(v) for v in flujos):
        raise ValueError('flujos vacíos o no finitos')
    valor = sum((v / (1 + tasa) ** i for i, v in enumerate(flujos)))
    if not isfinite(valor):
        raise ValueError('VAN no finito')
    return valor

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
    if (any(isinstance(v, bool) or not isfinite(v) for v in (patrimonio, deuda_total, ke, kd))
            or min(patrimonio, deuda_total) < 0 or patrimonio + deuda_total <= 0
            or min(ke, kd) <= -1 or not isfinite(patrimonio + deuda_total)):
        raise ValueError('estructura o tasa inválida')
    # Ponderación antes de multiplicar: evita desbordar productos grandes.
    total = patrimonio + deuda_total
    tasa = (patrimonio / total) * ke + (deuda_total / total) * kd
    if not isfinite(tasa):
        raise ValueError('CPPC no finito')
    return tasa

def superiora(*, politica_van=None):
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
    from .politicas_vigencia import validar_valor
    politica_van = validar_valor('tasa_van', politica_van or dict(modo='CPPC', tasa_usuario=None))
    tasa_usuario = politica_van['tasa_usuario']
    return dict(deuda=d, netos_deuda=[x['amortizacion'] + 0.7 * x['interes'] for x in d], kd=kd, ke=ke, cppc=w,
        flujo_e=fe, flujo_f=ff, filas=filas, tire=tir(fe), tirf=tir(ff), vane=van(fe, w), vanf=van(ff, w), tasa_van=w, vanf_ke=van(ff, ke),
        tasa_usuario=tasa_usuario, vane_usuario=van(fe, tasa_usuario) if tasa_usuario is not None else None,
        vanf_usuario=van(ff, tasa_usuario) if tasa_usuario is not None else None,
        recuperacion_e=recuperacion(fe), recuperacion_f=recuperacion(ff),
        nota_van='CPPC por decisión S6; VAN a Ke como referencia histórica; tasa original del caso no publicada')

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


def evaluar_van_plan(modelo):
    """EVALUACIÓN-PROYECTO: flujos y estructura de capital declarados en PLAN.
    La tasa principal es CPPC calculado; la tasa de usuario se presenta aparte.
    No modifica el valor terminal del MILP, que requiere flujos posteriores propios.
    """
    from .politicas_vigencia import preparar_modelo, validar_valor
    d = preparar_modelo(modelo)
    p = d['evaluacion_proyecto']
    for k in ('patrimonio', 'deuda_total', 'ke', 'kd'):
        if isinstance(p.get(k), bool) or not isinstance(p.get(k), (int, float)) or not isfinite(p[k]):
            raise ValueError('proyecto: dato no finito o ausente ' + k)
    for k in ('flujo_e', 'flujo_f'):
        if not isinstance(p.get(k), list) or not p[k] or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in p[k]):
            raise ValueError('proyecto: flujo explícito requerido ' + k)
    tasa = cppc(p['patrimonio'], p['deuda_total'], p['ke'], p['kd'])
    politica = validar_valor('tasa_van', d.get('politicas_resueltas', {}).get('tasa_van', dict(modo='CPPC', tasa_usuario=None)))
    usuario = politica['tasa_usuario']
    return dict(cppc=tasa, vane=van(p['flujo_e'], tasa), vanf=van(p['flujo_f'], tasa),
                vanf_ke=van(p['flujo_f'], p['ke']), nota_van='vanf conserva CPPC por compatibilidad S6; vanf_ke descuenta flujo financiero a Ke',
                tasa_usuario=usuario, vane_usuario=van(p['flujo_e'], usuario) if usuario is not None else None,
                vanf_usuario=van(p['flujo_f'], usuario) if usuario is not None else None)


def _financiacion_observada(h, saldo, previa):
    """Valida un hecho financiero cerrado sin modificarlo."""
    l = h['prestamo']
    a = h['amortizacion']
    interes = h['interes']
    if any((isinstance(v, bool) or not isfinite(v) for v in (l, a, interes))) or min(l, a,
        interes) < 0 or a > saldo + l + 1e-07:
        raise ValueError('historia de financiación incoherente')
    final = previa + l - interes - a
    saldo += l - a
    return l, a, interes, final, saldo


def indicadores_valor(modelo, resultado):
    """Vista mensual de estados conciliados V3; no modifica el objetivo."""
    def abstener(motivo):
        return dict(estado='ABSTENCION', motivo=motivo, filas=[], autorizable=False)
    p = modelo.get('indicadores_valor')
    c = modelo.get('contabilidad_proyectada')
    estados = resultado.get('estados_financieros')
    if not p or not c or not estados or resultado.get('estado') != 'Optimal':
        return abstener('Requiere estados conciliados y política explícita de capital y tasas')
    try:
        from .estado_optimo import proyectar_optimo, _d
        from datetime import date
        campos = {'activos_operativos','pasivos_operativos','ke_anual','cppc_anual','tasa_ir_operativa','fuente','ingresos_y_gastos_operativos_certificados'}
        if set(p) != campos or p['ingresos_y_gastos_operativos_certificados'] is not True or not isinstance(p['fuente'], str) or not p['fuente'].strip():
            raise ValueError('Falta clasificación operativa certificada o fuente')
        tasas = [p[k] for k in ('ke_anual','cppc_anual','tasa_ir_operativa')]
        if any(type(t) not in (int,float) or not isfinite(t) or t<0 for t in tasas) or tasas[2]>1:
            raise ValueError('Tasas inválidas')
        cat, apertura = c['catalogo'], c['apertura']
        activos,pasivos = p['activos_operativos'],p['pasivos_operativos']
        for xs,tipo in ((activos,'ACTIVO'),(pasivos,'PASIVO')):
            if not isinstance(xs,list) or len(set(xs))!=len(xs) or any(cat[k]['tipo']!=tipo for k in xs):
                raise ValueError('Clasificación de capital inválida')
        if not activos:
            raise ValueError('No se identificaron activos operativos')
        meses = modelo.get('periodos_c39', [])
        fechas = [date.fromisoformat(m+'-01') for m in meses]
        ordinal = [f.year*12+f.month for f in fechas]
        corte = modelo.get('fecha_corte')
        if corte and date.fromisoformat(corte).day != 1:
            raise ValueError('Corte parcial: requiere saldos iniciales de un mes completo')
        if not meses or len(meses)!=len(estados) or len(meses)!=len(resultado['flujos']) or any(b!=a+1 for a,b in zip(ordinal,ordinal[1:])) or modelo.get('desagregacion_c39'):
            raise ValueError('Indicadores disponibles solo para meses completos consecutivos')
        if proyectar_optimo(resultado, **c) != estados:
            raise ValueError('Estados no corresponden a movimientos y flujos conciliados')
        ke,w = [(1+t)**(1/12)-1 for t in tasas[:2]]
        filas=[]; prev=apertura
        eq = -sum(float(_d(apertura[k])) for k,v in cat.items() if v['tipo']=='PATRIMONIO')
        for mes,e,f in zip(meses,estados,resultado['flujos']):
            ci=sum(float(_d(prev[k])) for k in activos+pasivos)
            at=sum(float(_d(prev[k])) for k,v in cat.items() if v['tipo']=='ACTIVO')
            if not all(isfinite(v) for v in (ci,eq,at)) or min(ci,eq,at)<=0:
                raise ValueError('Capital invertido, patrimonio o activo inicial no positivo en '+mes)
            ebit=e['neto']+f['ir_devengado']+f['interes_devengado']
            nopat=ebit-max(0,ebit)*tasas[2]
            filas.append(dict(periodo=mes,capital_invertido_inicial=ci,patrimonio_inicial=eq,activo_inicial=at,
                              ebit=ebit,nopat=nopat,utilidad_neta=e['neto'],cppc_mensual=w,ke_mensual=ke,
                              eva=nopat-w*ci,ingreso_residual=e['neto']-ke*eq,roic=nopat/ci,roe=e['neto']/eq,roa=e['neto']/at))
            if any(not isfinite(v) for k,v in filas[-1].items() if k!='periodo'):
                raise ValueError('Indicador no finito en '+mes)
            prev=e['saldos'];eq=e['patrimonio']
        return dict(estado='CONDICIONADO',autorizable=False,fuente=p['fuente'],base='Saldos iniciales mensuales; tasas efectivas mensuales; NOPAT sin crédito fiscal por pérdida',filas=filas)
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return abstener(str(exc))

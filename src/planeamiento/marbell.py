"""Fixture de réplica del caso, no reglas operativas. Datos de cuadros 1–7.
La valoración anual se emula aquí como publicación A exclusivamente de prueba.
"""
from .politica import producir, materiales
from .finanzas import caja_revolvente
DATOS = {'ventas': {'plastico': [20000, 22000, 25000, 28000, 30000, 32000, 34000, 41000, 38000, 35000, 25000,
    20000], 'metal': [15000, 18000, 20000, 22000, 24000, 27000, 26000, 23000, 21000, 20000, 18000, 16000]},
    'apertura': {'caja': 24820, 'cxc': 69600, 'mp': 27000, 'pt': 162500, 'equipo': 1635500, 'seguro': 200000,
    'deuda': 129000, 'cxp': 152300, 'nomina': 50000, 'ir_interes': 53300, 'dep_acum': 600000,
    'capital': 1065000, 'superavit': 69820}, 'pt_inicial': {'plastico': 10000, 'metal': 5000},
    'pt_final': {'plastico': 40000, 'metal': 20000}, 'pt_valor_inicial': {'plastico': 100000, 'metal': 62500},
    'ratio_pt': 0.5, 'mp_inicial': {'A': 15000, 'B': 25000}, 'mp_final': {'A': 100000, 'B': 100000},
    'receta': {'A': {'plastico': 2, 'metal': 3}, 'B': {'plastico': 3, 'metal': 2}},
    'precio_mp': {'A': 0.8, 'B': 0.6}, 'hh': {'plastico': 10, 'metal': 15}, 'mod_hh': 0.5,
    'precio_venta': {'plastico': 15, 'metal': 20}, 'cif_fijo': 1084300, 'cif_variable': 365700,
    'hh_base': 7250000, 'tasa_cif_replica': 0.2, 'tasa_cif_variable': 0.05,
    'cif_detalle': {'mano_obra': 200000, 'energia': 351000, 'depreciacion': 252000, 'agua': 190000,
    'seguros': 60000, 'supervision': 152000, 'mantenimiento': 135000, 'superintendente': 110000},
    'gasto_anual': 1200000, 'contado': 0.2, 'descuento': 0.04, 'credito_1': 0.5, 'credito_2': 0.28,
    'incobrable': 0.02, 'caja_min': 18000, 'multiplo': 1000, 'tasa_anual': 0.08, 'ir': 0.3, 'dividendo': 0.2,
    'mes_dividendo': 5, 'capex': 150000, 'mes_capex': 7, 'pago_deuda_antigua_mes': 3,
    'pago_interes_antiguo': 3440, 'pago_ir_antiguo': 52440, 'mes_pago_ir_antiguo': 6,
    'cobro_apertura': [43500, 24360] + [0] * 10, 'incobrable_apertura': 1740}

def calcular(d=DATOS, desembolsos_fijados=None, *, politica_cif='pdf'):
    """Construye el plan productivo y los flujos del caso Marbell."""
    prod = {p: producir(v, d['pt_inicial'][p], [x * d['ratio_pt'] for x in v[1:]] + [d['pt_final'][p]]) for p,
        v in d['ventas'].items()}
    q = {p: [x['produccion'] for x in f] for p, f in prod.items()}
    usos = {m: [sum((co[p] * q[p][t] for p in q)) for t in range(12)] for m, co in d['receta'].items()}
    mp = materiales(q, d['receta'], d['mp_inicial'], {m: v[1:] + [d['mp_final'][m]] for m, v in usos.items()},
        {m: [v] * 12 for m, v in d['precio_mp'].items()})
    return calcular_flujos(d, prod, mp, desembolsos_fijados=desembolsos_fijados, politica_cif=politica_cif)

def calcular_flujos(d, prod, mp, *, desembolsos_fijados=None, caja_real=None, limite=None, politica_cif='pdf'):
    """Fixture: flujos a partir de cantidades explícitas, sin cambiar los hechos cerrados."""
    q = {p: [x['produccion'] for x in fs] for p, fs in prod.items()}
    hh = [sum((d['hh'][p] * q[p][t] for p in q)) for t in range(12)]
    venta = [sum((d['ventas'][p][t] * d['precio_venta'][p] for p in q)) for t in range(12)]
    compra = [sum((mp[m][t]['importe'] for m in mp)) for t in range(12)]
    mod = [v * d['mod_hh'] for v in hh]
    cif = [v * d['tasa_cif_replica'] for v in hh]
    dep = d['cif_detalle']['depreciacion'] / 12
    seguro = d['cif_detalle']['seguros'] / 12
    ga = d['gasto_anual'] / 12
    if politica_cif not in ('pdf', 'incurrido'):
        raise ValueError('política CIF desconocida')
    cif_inc = [d['cif_fijo'] / 12 + h * d['tasa_cif_variable'] for h in hh]
    cif_pago = cif if politica_cif == 'pdf' else cif_inc
    cobro = [d['cobro_apertura'][t] + venta[t] * d['contado'] * (1 - d['descuento']) + (venta[t - 1] * d['credito_1'] if t >= 1 else 0) + (venta[t - 2] * d['credito_2'] if t >= 2 else 0) for t in range(12)]
    a = d['apertura']
    pagos = []
    for t in range(12):
        pagos.append(
            (a['nomina'] + a['cxp'] if t == 0 else
             mod[t - 1] + compra[t - 1] + cif_pago[t - 1] - dep - seguro + ga)
            + (a['deuda'] + d['pago_interes_antiguo'] if t + 1 == d['pago_deuda_antigua_mes'] else 0)
            + (d['pago_ir_antiguo'] if t + 1 == d['mes_pago_ir_antiguo'] else 0)
            + (d['capex'] if t + 1 == d['mes_capex'] else 0)
            + (a['capital'] * d['dividendo'] if t + 1 == d['mes_dividendo'] else 0)
        )
    caja = caja_revolvente(a['caja'], d['caja_min'], d['tasa_anual'] / 12, d['multiplo'], cobro, pagos,
        desembolsos_fijados=desembolsos_fijados, real=caja_real, limite=limite)
    return dict(produccion=prod, materiales=mp, hh=hh, ventas=venta, compras=compra, mod=mod, cif=cif,
        cif_inc=cif_inc, cif_pago=cif_pago, politica_cif=politica_cif, cobros=cobro, pagos=pagos, caja=caja)

def estados_replica(d=DATOS, desembolsos_fijados=None, corregido=True, *, flujos=None, filas_cerradas=None):
    """N5 fixture A: promedio anual del cuadro 14; no implementa recosteo de B.
    El reparto M1 se reconoce al cierre; antes, la variación CIF de cada mes va a resultados.
    Los pagos del caso se conservan; la diferencia de CIF incurrido cambia cuentas por pagar.
    No hay oráculo mensual de ER/balance en texto, solo el anual.
    """
    from .estados import proyectar
    x = calcular(d, desembolsos_fijados) if flujos is None else flujos
    a = d['apertura']
    q, unit, promedio, delta_anual, adj_pt_anual = _valoracion_fixture(d, x, corregido)
    filas = _filas_marbell(d, x, a, q, unit, promedio, adj_pt_anual, corregido)
    # El PDF reconoce incobrable como activo. Solo la modalidad corregida es un libro válido;
    # no se introduce una cuenta de activo ficticia para simularlo.
    if not corregido:
        raise ValueError('solo se generan libros corregidos; PDF se conserva como oráculo')
    n_cerradas = len(filas_cerradas or [])
    if n_cerradas:
        from copy import deepcopy
        filas[:n_cerradas] = deepcopy(filas_cerradas)
    _asignar_impuesto_marbell(a, filas, d, n_cerradas, proyectar)
    estados = proyectar(a, filas, d['ir'])
    return dict(filas=filas, estados=estados, ajuste_cif=delta_anual, ajuste_pt=adj_pt_anual,
        ajuste_cv=delta_anual - adj_pt_anual, utilidad_neta=sum((e['neto'] for e in estados)))

def julio_menos_20(d=DATOS):
    """N9 [SUPUESTO]: ventas reales de ambos productos -20% en julio;
    producción/compras hasta julio ejecutadas como plan original. Previsiones ago–dic intactas.
    Recalcula cantidades desde apertura agosto, sin reescribir julio.
    """
    base = calcular(d)
    nuevas = {}
    apertura = {}
    for p, fs in base['produccion'].items():
        f = fs[6]
        real = f['ventas'] * 0.8
        saldo = f['inicial'] + f['produccion'] - real
        apertura[p] = saldo
        nuevas[p] = producir(d['ventas'][p][7:], saldo,
            [v * d['ratio_pt'] for v in d['ventas'][p][8:]] + [d['pt_final'][p]])
    q = {p: [x['produccion'] for x in fs] for p, fs in nuevas.items()}
    ini = {m: fs[6]['final'] for m, fs in base['materiales'].items()}
    usos = {m: [sum((co[p] * q[p][t] for p in q)) for t in range(5)] for m, co in d['receta'].items()}
    mp = materiales(q, d['receta'], ini, {m: v[1:] + [d['mp_final'][m]] for m, v in usos.items()},
        {m: [v] * 5 for m, v in d['precio_mp'].items()})
    return dict(periodos=['agosto', 'setiembre', 'octubre', 'noviembre', 'diciembre'], apertura_pt=apertura,
        apertura_mp=ini, produccion=nuevas, materiales=mp,
        nota='[SUPUESTO] reducción real de ventas de ambos productos; reprogramación posterior al cierre julio; solo cantidades')

def reproyectar_julio(d=DATOS, *, limite=None):
    """Oráculo derivado (no independiente): corte julio real -20% ventas.
    Ene-jun se conserva íntegro; julio conserva movimientos financieros del plan anterior
    como proxy de hechos, puede perforar caja. Ago-dic se vuelve a calcular.
    El cambio de promedio anual emulado por A se reconoce prospectivamente con ajuste de cierre.
    """
    from copy import deepcopy
    base = calcular(d)
    e0 = estados_replica(d)
    esc = julio_menos_20(d)
    nuevo = deepcopy(d)
    prod = {}
    mp = {}
    for p, fs in base['produccion'].items():
        nuevo['ventas'][p][6] *= 0.8
        f = deepcopy(fs[:7])
        f[6]['ventas'] = nuevo['ventas'][p][6]
        f[6]['final'] = esc['apertura_pt'][p]
        prod[p] = f + esc['produccion'][p]
    for m, fs in base['materiales'].items():
        mp[m] = deepcopy(fs[:7]) + esc['materiales'][m]
    x = calcular_flujos(nuevo, prod, mp, caja_real=base['caja'][:7], limite=limite)
    # Usar costo externo de la réplica anterior para hechos hasta julio; reconciliar
    # prospectivamente la diferencia de costo anual publicada en la emulación A.
    antiguo = deepcopy(e0['filas'][:7])
    antiguo[6]['venta'] = x['ventas'][6]
    antiguo[6]['descuento'] = x['ventas'][6] * d['contado'] * d['descuento']
    antiguo[6]['incobrable'] = x['ventas'][6] * d['incobrable']
    antiguo[6]['costo_venta'] *= 0.8
    antiguo[6]['cobro'] = x['cobros'][6]
    antiguo[6]['mov_caja'] = x['caja'][6]['final'] - x['caja'][6]['inicial']
    # Costo de julio: mismo costo unitario del plan anterior. Impuesto ya devengado ene-jun intacto;
    # se estima julio al tipo vigente; el cierre anual absorbe la diferencia en ago-dic.
    j = antiguo[6]
    u = j['venta'] - j['costo_venta'] - j['descuento'] - j['incobrable'] - j['gasto'] - j['interes'] - j['ajuste_cif_resultado']
    j['ir_devengado'] = max(0, u) * d['ir']
    e = estados_replica(nuevo, flujos=x, filas_cerradas=antiguo)
    return dict(escenario=esc, flujos=x, estados=e, desviacion_caja_julio=x['caja'][6]['final'] - d['caja_min'],
        nota='[SUPUESTO] financiación julio igual a versión anterior; costo julio de versión anterior; no hay libro real ni oráculo independiente. Los valores históricos ene-jun se preservan.')

def evaluar_riesgo_marbell(factores, *, limite):
    """Fixture N11 con precios/costos publicados por A emulado; no pronóstico calibrado."""
    from copy import deepcopy
    d = deepcopy(DATOS)
    v = factores.get('demanda', 1)
    c = factores.get('costo_compra', 1)
    if v < 0 or c < 0:
        raise ValueError('factores negativos')
    d['ventas'] = {p: [q * v for q in vs] for p, vs in d['ventas'].items()}
    d['precio_mp'] = {m: p * c for m, p in d['precio_mp'].items()}
    # Reutiliza cantidades del fixture; aplicar el límite al cálculo de caja.
    prod = {p: producir(v, d['pt_inicial'][p], [x * d['ratio_pt'] for x in v[1:]] + [d['pt_final'][p]]) for p,
        v in d['ventas'].items()}
    q = {p: [x['produccion'] for x in fs] for p, fs in prod.items()}
    usos = {m: [sum((co[p] * q[p][t] for p in q)) for t in range(12)] for m, co in d['receta'].items()}
    mp = materiales(q, d['receta'], d['mp_inicial'], {m: v[1:] + [d['mp_final'][m]] for m, v in usos.items()},
        {m: [v] * 12 for m, v in d['precio_mp'].items()})
    x = calcular_flujos(d, prod, mp, limite=limite)
    e = estados_replica(d, flujos=x)
    return dict(cajas=[f['final'] for f in x['caja']], cajas_pre_financiar=[f['previa'] for f in x['caja']],
        saldo_deuda=[f['saldo'] for f in x['caja']], utilidad_neta=e['utilidad_neta'])


def _valoracion_fixture(d, x, corregido):
    """Calcula únicamente la emulación de A para el oráculo Marbell."""
    q = {p: [f['produccion'] for f in fs] for p, fs in x['produccion'].items()}
    unit = {p: sum((d['receta'][m][p] * d['precio_mp'][m] for m in d['receta'])) + d['hh'][p] * (d['mod_hh'] + d['tasa_cif_replica']) for p in q}
    # Emulación exclusiva del emisor A, cuadros 11–14: coste anual, no método de B.
    promedio = {p: (d['pt_valor_inicial'][p] + sum(q[p]) * unit[p]) / (d['pt_inicial'][p] + sum(q[p])) for p in q}
    delta_anual = sum(x['cif']) - d['cif_fijo'] - sum(x['hh']) * d['tasa_cif_variable']
    hh_pt = sum((d['pt_final'][p] * d['hh'][p] for p in q))
    adj_pt_anual = delta_anual * hh_pt / sum(x['hh']) if corregido else 0
    return q, unit, promedio, delta_anual, adj_pt_anual


def _filas_marbell(d, x, a, q, unit, promedio, adj_pt_anual, corregido):
    """Construye las partidas mensuales de conciliación."""
    filas = []
    dep = d['cif_detalle']['depreciacion'] / 12
    seg = d['cif_detalle']['seguros'] / 12
    gasto = d['gasto_anual'] / 12
    for t in range(12):
        c = x['caja'][t]
        compra = x['compras'][t]
        cif = x['cif'][t]
        inc = d['cif_fijo'] / 12 + x['hh'][t] * d['tasa_cif_variable'] if corregido else cif
        ap = adj_pt_anual if t == 11 else 0
        old_i = d['pago_interes_antiguo'] if t + 1 == d['pago_deuda_antigua_mes'] else 0
        old_ir = d['pago_ir_antiguo'] if t + 1 == d['mes_pago_ir_antiguo'] else 0
        filas.append(dict(venta=x['ventas'][t], costo_venta=sum((d['ventas'][p][t] * promedio[p] for p in q)),
            descuento=x['ventas'][t] * d['contado'] * d['descuento'],
            incobrable=x['ventas'][t] * d['incobrable'] + (d['incobrable_apertura'] if t == 0 else 0),
            gasto=gasto, interes=c['interes'], ajuste_cif_resultado=inc - cif + ap, ajuste_cif_pt=ap,
            ir_devengado=0, mov_caja=c['final'] - c['inicial'], cobro=x['cobros'][t], compra=compra,
            consumo=sum((x['materiales'][m][t]['uso'] * d['precio_mp'][m] for m in d['receta'])),
            costo_produccion=sum((q[p][t] * unit[p] for p in q)),
            capex=d['capex'] if t + 1 == d['mes_capex'] else 0, seguro=seg, desembolso=c['prestamo'],
            amortizacion=c['amortizacion'] + (a['deuda'] if t + 1 == d['pago_deuda_antigua_mes'] else 0),
            cif_inc=inc, depreciacion=dep,
            pago_proveedor_gasto=a['cxp'] if t == 0 else x['compras'][t - 1] + gasto + x.get('cif_pago',
            x['cif'])[t - 1] - dep - seg, mod=x['mod'][t],
            pago_nomina=a['nomina'] if t == 0 else x['mod'][t - 1],
            pago_ir_interes=c['interes'] + old_i + old_ir,
            dividendo=a['capital'] * d['dividendo'] if t + 1 == d['mes_dividendo'] else 0))
    return filas


def _asignar_impuesto_marbell(a, filas, d, n_cerradas, proyectar):
    """Distribuye el impuesto anual respetando períodos cerrados."""
    prelim = proyectar(a, filas, d['ir'])
    u = sum((f['resultado'] for f in prelim))
    ir = max(0, u) * d['ir']
    por_asignar = ir - sum((f['ir_devengado'] for f in filas[:n_cerradas]))
    positivos = sum((max(0, f['resultado']) for f in prelim[n_cerradas:]))
    for f, z in zip(filas[n_cerradas:], prelim[n_cerradas:]):
        f['ir_devengado'] = por_asignar * max(0, z['resultado']) / positivos if positivos else 0
    if n_cerradas < len(filas) and (not positivos):
        filas[-1]['ir_devengado'] = por_asignar

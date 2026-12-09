"""N5: balance de apertura + movimientos; costos y valores de A son datos."""
from math import isfinite

def balance(a):
    """Calcula los totales de ambos lados del balance."""
    activo = sum((a[k] for k in ('caja', 'cxc', 'mp', 'pt', 'equipo', 'seguro')))
    pasivo_patrimonio = sum((a[k] for k in ('deuda', 'cxp', 'nomina', 'ir_interes', 'dep_acum', 'capital',
        'superavit')))
    return dict(activo=activo, pasivo_patrimonio=pasivo_patrimonio, diferencia=activo - pasivo_patrimonio)

def proyectar(apertura, filas, tasa_ir):
    """Una fila por mes. No recostea: costo de venta, consumo y CIF aplicado externos.
    ir_devengado debe venir de cálculo anual; no calcula cada mes aisladamente.
    La provisión de depreciación se presenta en el lado derecho como en cuadro 18.
    """
    a = dict(apertura)
    out = []
    if not 0 <= tasa_ir <= 1 or any((isinstance(v, bool) or not isfinite(v) for v in a.values())):
        raise ValueError('apertura/tasa inválida')
    if abs(balance(a)['diferencia']) > 0.01:
        raise ValueError('apertura descuadrada')
    for f in filas:
        if any((isinstance(v, bool) or not isfinite(v) for v in f.values())):
            raise ValueError('movimiento no finito')
        flujo = f['cobro'] + f['desembolso'] + f.get('aporte',
            0) - sum((f[k] for k in ('amortizacion', 'capex', 'pago_proveedor_gasto', 'pago_nomina',
            'pago_ir_interes', 'dividendo')))
        if abs(flujo - f['mov_caja']) > 0.01:
            raise ValueError('movimiento de caja no concilia con sus flujos')
        u = f['venta'] - f['costo_venta'] - f['descuento'] - f['incobrable'] - f['gasto'] - f['interes'] - f['ajuste_cif_resultado']
        ir = f['ir_devengado']
        neto = u - ir
        a['caja'] += f['mov_caja']
        a['cxc'] += f['venta'] - f['descuento'] - f['incobrable'] - f['cobro']
        a['mp'] += f['compra'] - f['consumo']
        a['pt'] += f['costo_produccion'] - f['costo_venta'] - f['ajuste_cif_pt']
        a['equipo'] += f['capex']
        a['seguro'] -= f['seguro']
        a['deuda'] += f['desembolso'] - f['amortizacion']
        a['cxp'] += f['compra'] + f['gasto'] + f['cif_inc'] - f['depreciacion'] - f['seguro'] - f['pago_proveedor_gasto']
        a['nomina'] += f['mod'] - f['pago_nomina']
        a['ir_interes'] += ir + f['interes'] - f['pago_ir_interes']
        a['dep_acum'] += f['depreciacion']
        a['capital'] += f.get('aporte', 0)
        a['superavit'] += neto - f['dividendo']
        b = balance(a)
        if abs(b['diferencia']) > 0.01:
            raise ValueError('balance proyectado descuadrado')
        out.append(dict(saldos=dict(a), resultado=u, impuesto=ir, neto=neto, **b))
    return out

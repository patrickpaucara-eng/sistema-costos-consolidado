"""Plazos calendario para horizontes mixtos de C39; los plazos legados son índices.
Cobros a partir del cierre del período de venta, pagos a partir de su inicio.
Plazo cero permanece en el período; no se anticipa un cobro futuro.
"""
from datetime import timedelta
from .calendario import _limites_modelo


def destino_dias(d, t, dias, *, al_cierre):
    """Devuelve índice de vencimiento o T si excede el horizonte modelado."""
    if type(dias) is not int or dias < 0:
        raise ValueError('Plazo calendario debe ser entero no negativo')
    if dias == 0:
        return t
    limites = _limites_modelo(d)
    a, b = limites[t]
    fecha = (b - timedelta(microseconds=1) if al_cierre else a) + timedelta(days=dias)
    return next((i for i, (x, y) in enumerate(limites) if x <= fecha < y), d['T'])


def tramos_orden(o):
    """Una única unidad explícita: días calendario o índices del modelo."""
    if 'cobranza_dias' in o:
        if 'cobranza' in o:
            raise ValueError('No combinar cobranza por períodos y por días')
        return o['cobranza_dias'], True
    return o.get('cobranza', [(0, 1)]), False


def destinos_cobro(d, t, plazos, dias):
    return [(destino_dias(d, t, lag, al_cierre=True) if dias else t + lag, f) for lag, f in plazos]


def destino_pago(d, t, material):
    if 'plazo_pago_dias' in material:
        if 'plazo_pago' in material:
            raise ValueError('No combinar plazo de proveedor por períodos y por días')
        return destino_dias(d, t, material['plazo_pago_dias'], al_cierre=False)
    return t + material.get('plazo_pago', 0)


def destino_igv(d, t):
    if 'igv_plazo_dias' in d:
        if 'igv_plazo' in d:
            raise ValueError('No combinar plazo IGV por períodos y por días')
        return destino_dias(d, t, d['igv_plazo_dias'], al_cierre=True)
    return t + d.get('igv_plazo', 1)


def validar_desagregacion(d):
    """No convertir tácitamente una cuota mensual en cuota por turno.
    Solo aplica a la opción nueva de desagregación C39, no a S5/S6 históricos.
    """
    if not d.get('desagregacion_c39'):
        return
    for o in d.get('ordenes', []):
        if 'cobranza_dias' not in o and any(lag for lag, _ in o.get('cobranza', [])):
            raise ValueError('Desagregación C39: cobranza diferida requiere días calendario')
    for v in d.get('materiales', {}).values():
        if v.get('plazo_pago', 0):
            raise ValueError('Desagregación C39: pago a proveedor diferido requiere días calendario')
    if d.get('igv') and 'igv_plazo_dias' not in d and d.get('igv_plazo', 1):
        raise ValueError('Desagregación C39: plazo IGV requiere días calendario')
    if any(p.get('unidad_periodo') != 'PERIODO_MODELO' for p in d.get('perfiles', [])):
        raise ValueError('Desagregación C39: perfil de préstamo debe declarar PERIODO_MODELO')
    if d.get('ir') and 'ejercicios' not in d:
        raise ValueError('Desagregación C39: declarar ejercicios fiscales explícitos')

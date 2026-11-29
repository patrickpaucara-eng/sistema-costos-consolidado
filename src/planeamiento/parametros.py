"""N1. Vigencias inclusivas; datos del catálogo PRES, no entidad nueva."""
from datetime import date, timedelta
from copy import deepcopy

def _fecha(x):
    """Valida una fecha ISO."""
    return x if type(x) is date else date.fromisoformat(x)

def validar(historial):
    """Comprueba la coherencia de un historial de parámetros."""
    prev = None
    for i, h in enumerate(historial):
        a = _fecha(h['desde'])
        b = _fecha(h['hasta']) if h['hasta'] is not None else None
        if b is not None and b < a:
            raise ValueError('vigencia invertida')
        if i and (prev is None or a <= prev):
            raise ValueError('vigencias superpuestas o desordenadas')
        prev = b
    return historial

def vigente(historial, fecha):
    """Devuelve el valor vigente en la fecha solicitada."""
    f = _fecha(fecha)
    validar(historial)
    for h in historial:
        if _fecha(h['desde']) <= f and (h['hasta'] is None or f <= _fecha(h['hasta'])):
            return deepcopy(h['valor'])
    raise LookupError('no hay valor vigente')

def cambiar(historial, valor, desde):
    """Cierra la vigencia anterior y agrega el valor nuevo."""
    f = _fecha(desde)
    h = deepcopy(validar(historial))
    if h:
        u = h[-1]
        if f <= _fecha(u['desde']):
            raise ValueError('no reescribir historia')
        if u['hasta'] is None or _fecha(u['hasta']) >= f:
            u['hasta'] = (f - timedelta(days=1)).isoformat()
    h.append(dict(desde=f.isoformat(), hasta=None, valor=deepcopy(valor)))
    return validar(h)

def cerrar_con_evidencia(historial, observaciones, desde, *, minimo, aprobador):
    """Muestra mínima y aprobación explícitas; no inventa umbral general del dueño."""
    from math import isfinite
    if not aprobador or type(minimo) is not int or minimo < 1 or (len(observaciones) < minimo) or any((isinstance(x, bool) or not isinstance(x, (float, int)) or (not isfinite(x)) for x in observaciones)):
        raise ValueError('evidencia insuficiente o no aprobada')
    out = cambiar(historial, sum(observaciones) / len(observaciones), desde)
    out[-1].update(condicion='MEDIDO', n=len(observaciones), aprobador=aprobador)
    return out

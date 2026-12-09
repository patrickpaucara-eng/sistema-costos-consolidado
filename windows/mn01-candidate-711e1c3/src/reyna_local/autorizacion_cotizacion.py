"""Vincula una cotización firme con el libro y publicación vigentes.

Solo el servidor emite autorizaciones; no es una firma legal ni permiso de usuario.
La clave efímera invalida autorizaciones pendientes al reiniciar el servidor.
"""
from hashlib import sha256
import hmac
import json
import math
import re


def _campos(body):
    fecha = str(body.get('fecha') or '')
    periodo = str(body.get('periodo') or '')
    if not re.fullmatch(r'\d{8}', fecha) or fecha[:6] != periodo.replace('-', ''):
        raise ValueError('Fecha y período de la autorización no coinciden.')
    q, m = body.get('cantidad'), body.get('monto')
    if isinstance(q, bool) or isinstance(m, bool):
        raise ValueError('Cantidad y monto inválidos.')
    q, m = float(q), float(m)
    if not all(math.isfinite(v) and v > 0 for v in (q, m)):
        raise ValueError('Cantidad y monto inválidos.')
    return [str(body.get(k) or '').strip() for k in ('producto', 'cliente')] + [fecha, periodo, q, m]


def _firma(clave, espacio, libro, publicacion, base, body):
    datos = [espacio, libro, publicacion, base, _campos(body)]
    mensaje = json.dumps(datos, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    return hmac.new(clave, mensaje, sha256).hexdigest()


def emitir(clave, espacio, libro, publicacion, base, quote):
    if not quote.get('cotizacion_firme') or quote.get('abstencion_riesgo'):
        raise ValueError('No se autoriza una cotización preliminar.')
    fecha = quote['fecha_requerida']
    body = dict(producto=quote['producto'], cliente=quote['cliente'], cantidad=quote['cantidad'],
                monto=quote['costo_pedido'], fecha=fecha.replace('-', ''), periodo=fecha[:7])
    return dict(periodo_base=base, firma=_firma(clave, espacio, libro, publicacion, base, body))


def verificar(clave, espacio, raw, carpeta, body):
    """Se ejecuta bajo el candado de escritura del espacio y antes de T09/T13."""
    a = body.get('autorizacion_cotizacion')
    if not isinstance(a, dict):
        raise ValueError('Recalcule y confirme una cotización firme en este espacio.')
    base, firma = a.get('periodo_base'), a.get('firma')
    if not isinstance(base, str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', base):
        raise ValueError('Período base de autorización inválido.')
    if not isinstance(firma, str) or not re.fullmatch(r'[0-9a-f]{64}', firma):
        raise ValueError('Autorización inválida.')
    if body.get('huella') != firma:
        raise ValueError('La huella no corresponde a la autorización.')
    p = carpeta / 'resultados' / f'esp_{espacio[:12]}_{base}_REAL.json'
    try:
        h = sha256(p.read_bytes()).hexdigest()
        esperada = _firma(clave, espacio, sha256(raw).hexdigest(), h, base, body)
    except (OSError, TypeError, ValueError):
        raise ValueError('No hay publicación vigente para la autorización.') from None
    if not hmac.compare_digest(firma, esperada):
        raise ValueError('La cotización, publicación o libro cambió. Vuelva a cotizar.')

"""Desglose de producción para cédulas: proporciones REAL publicadas, no recosteo."""
from collections import defaultdict
from math import isfinite

ELEMENTOS = ('md', 'mod', 'cif')


def _valido(v):
    """Un cero publicado es válido; None, negativos y no finitos no lo son."""
    return type(v) in (int, float) and isfinite(v) and v >= 0


def _ordenes_componente(lectura):
    """Órdenes de componente/proceso publicadas por A (bloque `componentes`, K1).

    C39 nombra los componentes por su recurso (CMP_*), y su costo de producción por elemento
    está en `componentes.ordenes` (md/mod/cif de lo que entró a existencias), no en `objetos`,
    donde la orden del componente figura con MD/MOD/CIF = 0 porque ya los transfirió.
    Un proceso con coproductos publica una fila por salida. Se agrupan por (orden, recurso).
    """
    comp = lectura.get('componentes')
    filas = comp.get('ordenes') if isinstance(comp, dict) else None
    if not isinstance(filas, list):
        return []
    salida = []
    for o in filas:
        if isinstance(o, dict) and o.get('recurso') and o.get('orden'):
            salida.append(dict(producto=o['recurso'], codigo=f"{o['orden']}·{o['recurso']}",
                               md=o.get('md'), mod=o.get('mod'), cif=o.get('cif')))
    return salida


def proporciones_real(lectura, productos):
    """Suma elementos de todas las órdenes del producto; no promedia porcentajes.

    Exige REAL del mismo mes que C39; una fila incompleta invalida el producto.
    No clasifica otros elementos (administración, financieros, ocio, etc.).
    """
    p = lectura.get('planeamiento', {})
    out, faltan = {}, []
    if lectura.get('sintesis') != 'REAL' or lectura.get('periodo') != p.get('periodo_base'):
        return {}, ['MD/MOD/CIF: requiere objetos REAL del período base C39']
    objetos = lectura.get('objetos')
    if not isinstance(objetos, list):
        return {}, ['MD/MOD/CIF: objetos REAL no publicados']
    por = defaultdict(list)
    for o in objetos:
        if isinstance(o, dict):
            por[o.get('producto')].append(o)
    for o in _ordenes_componente(lectura):
        if o['producto'] not in por:
            por[o['producto']].append(o)
    for producto in sorted(set(productos)):
        filas = por[producto]
        if not filas or any(not all(_valido(o.get(k)) for k in ELEMENTOS) for o in filas):
            faltan.append(f'{producto}: MD/MOD/CIF REAL incompleto')
            continue
        montos = {k: sum(o[k] for o in filas) for k in ELEMENTOS}
        total = sum(montos.values())
        if total <= 0 or len({o.get('codigo') for o in filas}) != len(filas) or any(not o.get('codigo') for o in filas):
            faltan.append(f'{producto}: base REAL nula o identificadores de OT inválidos')
            continue
        out[producto] = dict(proporciones={k:v/total for k,v in montos.items()},
            montos_real=montos, ordenes=[o['codigo'] for o in filas], periodo=p['periodo_base'])
    return out, faltan


def adjuntar_elementos(modelo, lectura):
    """Solo metadatos para síntesis, nunca variables ni coeficientes del MILP."""
    productos = [o['producto'] for o in modelo.get('ordenes', []) if 'producto' in o]
    datos, faltan = proporciones_real(lectura, productos)
    modelo['elementos_real_cedulas'] = datos
    modelo['faltantes_elementos_cedulas'] = faltan
    return modelo


def importes_por_producto(d, r, n):
    """Reparte costo A de la OT seleccionada; una falta deja celda sin importe."""
    datos = d.get('elementos_real_cedulas', {})
    if r.get('red'):
        return {}, ['MD/MOD/CIF multinivel: requiere desglose de producción y transferencias por lote']
    saldos = {}
    avisos = list(d.get('faltantes_elementos_cedulas', []))
    for o in d.get('ordenes', []):
        p = o.get('producto', o['id'])
        t = r['programacion'].get(o['id'])
        if t is None:
            continue
        if p not in datos:
            avisos.append(f'{p}: sin proporciones REAL para cédula monetaria')
            continue
        x = o['costo_venta_a']
        costo = x[t] if isinstance(x, (list, tuple)) else x
        s = saldos.setdefault(p, {k:[0.0]*n for k in ELEMENTOS})
        for k in ELEMENTOS:
            s[k][t] += costo*datos[p]['proporciones'][k]
    return saldos, sorted(set(avisos))

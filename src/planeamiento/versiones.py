"""N9: operaciones puras sobre VERSIÓN-PRESUPUESTO y COMPROMISO.
No persistencia ni envío al operario; la confirmación K4 es obligatoria.
"""
from copy import deepcopy

def reproyectar(vigente, nuevo_id, fecha, version_a, compromisos):
    """Construye una versión borrador y valida su linaje."""
    if vigente['estado'] != 'vigente' or not nuevo_id or nuevo_id == vigente['id']:
        raise ValueError('versión de origen o id inválido')
    if not version_a:
        raise ValueError('versión de A requerida')
    anterior = {x['id']: x for x in vigente['compromisos']}
    ids = set()
    origenes = set()
    hijos = []
    if len(anterior) != len(vigente['compromisos']):
        raise ValueError('versión de origen duplicada')
    for c in compromisos:
        c = deepcopy(c)
        origen = c.get('origen')
        ident = c['id']
        if ident in ids or ident in anterior:
            raise ValueError('identificador de compromiso duplicado')
        if origen is not None and origen not in anterior:
            raise ValueError('linaje inexistente')
        if origen is not None:
            if origen in origenes:
                raise ValueError('división de compromiso requiere regla de conservación aprobada')
            origenes.add(origen)
            o = anterior[origen]
            if o['estado'] in ('en_ejecucion',
                'terminado') and any((c.get(k) != o.get(k) for k in ('recurso', 'periodo', 'cantidad',
                'estado', 'monto', 'fecha_real'))):
                raise ValueError('operación iniciada o terminada no se modifica')
        ids.add(ident)
        hijos.append(c)
    for ident, c in anterior.items():
        if c['estado'] in ('en_ejecucion', 'terminado',
            'comprometido') and (not any((h.get('origen') == ident for h in hijos))):
            raise ValueError('compromiso existente omitido')
    return dict(id=nuevo_id, fecha=fecha, version_a=version_a, anterior=vigente['id'], tipo='REPROYECCION',
        estado='borrador', compromisos=hijos)

def aprobar(anterior, borrador, gerente):
    """Sustituye una versión vigente con confirmación K4."""
    if not gerente or anterior['estado'] != 'vigente' or borrador['estado'] != 'borrador' or (borrador['anterior'] != anterior['id']):
        raise ValueError('aprobación K4 inválida')
    a, b = (deepcopy(anterior), deepcopy(borrador))
    a['estado'] = 'sustituida'
    b['estado'] = 'vigente'
    b['aprobador'] = gerente
    for c in b['compromisos']:
        if c['estado'] == 'propuesto':
            c['estado'] = 'comprometido'
    return (a, b)


def desviacion(programado, ejecutado, umbral=.10):
    """Calcula la desviación y el disparo que exponía la antigua interfaz."""
    if min(programado, ejecutado, umbral) < 0:
        raise ValueError('magnitud o umbral inválidos')
    valor = abs(ejecutado - programado) / programado if programado else None
    return dict(desviacion=valor,
                disparo=(ejecutado != 0 if programado == 0 else valor > umbral + 1e-12),
                nota='[SUPUESTO] si base cero y real distinto de cero, dispara')

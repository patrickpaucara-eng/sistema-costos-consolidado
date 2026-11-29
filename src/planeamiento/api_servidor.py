"""Adaptador interno para el servidor único, no un servidor nuevo.
El anfitrión autentica actor, permisos, sesión y recursos; A/PLAN provienen de
un proveedor del servidor, nunca de un archivo o una identidad del navegador.
"""
from .persistencia import ConflictoEstado

PERMISOS = {
    'diagnostico': 'leer', 'gerente': 'gerencia', 'operario': 'operar',
    'cargar': 'planificar', 'inicial': 'planificar', 'reintentar': 'planificar',
    'evento': 'registrar', 'aprobar': 'decidir', 'ajustar': 'decidir',
    'rechazar': 'decidir', 'rectificar': 'decidir', 'conciliar': 'decidir',
    'excel': 'gerencia',
}
CAMPOS = {
    'diagnostico': ((), ()), 'gerente': ((), ()), 'inicial': ((), ()),
    'reintentar': ((), ()), 'cargar': ((), ()),
    'operario': (('recurso', 'turno'), ()), 'excel': ((), ('borrador',)),
    'evento': (('hecho',), ()), 'aprobar': (('id', 'revision'), ()),
    'rechazar': (('id', 'revision', 'motivo'), ()),
    'ajustar': (('id', 'revision', 'fijaciones'), ()),
    'rectificar': (('original', 'hecho', 'motivo'), ()),
    'conciliar': (('clave', 'motivo'), ('hecho_corregido',)),
}


def _respuesta(codigo, texto=None, datos=None):
    return dict(codigo=codigo, mensaje=texto, datos=datos)


def _coleccion_identidades(valores):
    """Permisos y recursos son colecciones explícitas, no cadenas ni diccionarios."""
    return isinstance(valores, (list, tuple, set, frozenset)) and all(
        isinstance(v, str) and bool(v.strip()) for v in valores)


def _validar_peticion(accion, datos, actor, permisos, recursos):
    """No acepta campos de identidad/archivos/tiempo enviados por el navegador."""
    if not isinstance(accion, str) or accion not in PERMISOS:
        return _respuesta(404, 'Operación de planeamiento no disponible')
    if (not isinstance(actor, str) or not actor.strip()
            or not _coleccion_identidades(permisos) or PERMISOS[accion] not in permisos):
        return _respuesta(403, 'No autorizado para esta operación')
    requeridos, opcionales = map(set, CAMPOS[accion])
    if not isinstance(datos, dict) or not requeridos <= datos.keys() or set(datos) - (requeridos | opcionales):
        return _respuesta(422, 'Campos de solicitud inválidos')
    if accion == 'operario' and (not _coleccion_identidades(recursos)
                                 or not isinstance(datos['recurso'], str) or datos['recurso'] not in recursos):
        return _respuesta(403, 'Recurso no autorizado')
    if 'turno' in datos and (type(datos['turno']) is not int or datos['turno'] < 0):
        return _respuesta(422, 'Turno inválido')
    if 'revision' in datos and (type(datos['revision']) is not int or datos['revision'] < 0):
        return _respuesta(422, 'Revisión inválida')
    if 'borrador' in datos and type(datos['borrador']) is not bool:
        return _respuesta(422, 'Selección de versión inválida')
    return _validar_mutacion(datos)


def _validar_mutacion(datos):
    """Rechaza datos de control mal formados antes de invocar al proveedor."""
    for campo in ('id', 'original', 'clave', 'motivo'):
        if campo in datos and (not isinstance(datos[campo], str) or not datos[campo].strip()):
            return _respuesta(422, 'Identificador o motivo inválido')
    for campo in ('hecho', 'hecho_corregido'):
        if campo in datos and datos[campo] is not None:
            h = datos[campo]
            if not isinstance(h, dict) or 'publicacion_c39' in h:
                return _respuesta(422, 'Hecho inválido; publicación corresponde al anfitrión')
    if 'hecho' in datos and datos['hecho'] is None:
        return _respuesta(422, 'Hecho requerido')
    if 'fijaciones' in datos and not isinstance(datos['fijaciones'], dict):
        return _respuesta(422, 'Fijaciones inválidas')
    return None


def _publicacion(proveedor, accion, datos):
    """El anfitrión suministra la publicación de confianza, o None si falta."""
    return proveedor(accion, datos) if proveedor else None


def _despachar(p, accion, datos, actor, proveedor):
    """Despacho sin HTTP, rutas del cliente ni credenciales en el snapshot."""
    if accion == 'diagnostico':
        from .contrato_a import leer_a_contenido
        from .preparacion_c39 import diagnosticar
        pub = _publicacion(proveedor, accion, datos)
        if pub is None:
            return _respuesta(409, 'No hay publicación C39 disponible')
        a = leer_a_contenido(pub['contenido'])
        return _respuesta(200, datos=diagnosticar(a['planeamiento']) if 'planeamiento' in a else {'faltantes': a['faltantes']})
    if accion == 'cargar':
        pub = _publicacion(proveedor, accion, datos)
        if pub is None:
            return _respuesta(409, 'No hay publicación C39 y PLAN disponibles')
        return _respuesta(200, datos=p.cargar(pub['contenido'], pub['plan'], estado=pub.get('estado'), modo_prueba=pub.get('modo_prueba', False)))
    if accion in ('gerente', 'inicial', 'reintentar'):
        return _respuesta(200, datos=getattr(p, accion)())
    if accion == 'operario':
        return _respuesta(200, datos=p.operario(datos['recurso'], datos['turno']))
    if accion == 'excel':
        return _respuesta(200, datos=dict(contenido=p.excel(borrador=datos.get('borrador', False)),
            tipo='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', nombre='planeamiento.xlsx'))
    return _despachar_escritura(p, accion, datos, actor, proveedor)


def _despachar_escritura(p, accion, d, actor, proveedor):
    """Los eventos sin C39 actualizado se conservan, pero no autorizan ejecución."""
    if accion in ('aprobar', 'rechazar', 'ajustar'):
        return _respuesta(200, datos=p.decidir(accion, d['id'], d['revision'], actor=actor,
            motivo=d.get('motivo'), fijaciones=d.get('fijaciones')))
    pub = _publicacion(proveedor, accion, d)
    if accion == 'evento':
        return _respuesta(200, datos=p.evento(d['hecho'], publicacion=pub))
    if accion == 'rectificar':
        if pub is None:
            return _respuesta(409, 'Falta publicación de rectificación')
        return _respuesta(200, datos=p.rectificar(d['original'], d['hecho'], publicacion=pub,
            actor=actor, motivo=d['motivo']))
    if accion == 'conciliar':
        if d.get('hecho_corregido') is not None and pub is None:
            return _respuesta(409, 'Falta publicación de conciliación')
        return _respuesta(200, datos=p.conciliar(d['clave'], actor=actor, motivo=d['motivo'],
            hecho_corregido=d.get('hecho_corregido'), publicacion=pub))
    raise ValueError('Operación no prevista')


def atender(puente, accion, datos, *, actor, permisos, recursos=(), proveedor=None, auditor=None):
    """Respuesta neutral para traducir a HTTP; permisos/recursos son del anfitrión.

    `proveedor` devuelve C39+PLAN para cargar/diagnóstico o paquete_publicacion
    para evento/rectificación/conciliación. `auditor` recibe excepciones internas.
    """
    rechazo = _validar_peticion(accion, datos, actor, permisos, recursos)
    if rechazo:
        return rechazo
    try:
        return _despachar(puente, accion, datos, actor, proveedor)
    except ConflictoEstado as exc:
        if auditor:
            auditor(exc)
        return _respuesta(409, 'La sesión cambió; recargue antes de continuar')
    except (ValueError, KeyError, TypeError) as exc:
        if auditor:
            auditor(exc)
        return _respuesta(422, 'La operación no es válida para los datos o la revisión actuales')
    except Exception as exc:
        if auditor:
            auditor(exc)
        return _respuesta(503, 'Planeamiento no disponible; consulte al responsable')

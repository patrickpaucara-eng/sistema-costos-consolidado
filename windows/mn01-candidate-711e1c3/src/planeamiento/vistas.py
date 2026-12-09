"""Vistas puras sobre snapshots PRES; no ejecutan solver ni escriben instrucciones.
El servidor único podrá consumir su JSON. Los turnos internos son índices desde cero.
"""
from copy import deepcopy
from datetime import datetime
from math import ceil
from decimal import Decimal
from .calendario import referencia_temporal


def _json_dato(v):
    """Convierte Decimal sin perder precisión; no altera la evidencia original."""
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, dict):
        return {k: _json_dato(x) for k, x in v.items()}
    if isinstance(v, (tuple, list)):
        return [_json_dato(x) for x in v]
    return v


def _corrida(estado, version):
    """Busca el modelo certificado asociado a una versión, nunca el borrador ajeno."""
    if version is None:
        return {}
    return next((c for c in estado.get('corridas', []) if c['id'] == version['corrida']), {})


def _riesgo(version, modelo):
    """Períodos con caja inferior al colchón; días solo si hay límites temporales."""
    flujos = version.get('flujos', []) if version else []
    minimo = modelo.get('caja_min')
    if minimo is None or not flujos:
        return minimo, [], None
    minima = [minimo] * len(flujos) if isinstance(minimo, (int, float)) else minimo
    if len(minima) != len(flujos):
        return minimo, [], None
    riesgos = [f['periodo'] for f, m in zip(flujos, minima) if f['caja_final'] < m - 1e-7]
    calendario = modelo.get('calendario_horizonte')
    if not riesgos:
        dias = 0
    elif calendario and len(calendario) == len(flujos):
        horas = sum((datetime.fromisoformat(calendario[i]['hasta']) - datetime.fromisoformat(calendario[i]['desde'])).total_seconds() / 3600 for i in riesgos)
        dias = ceil(horas / 24)
    else:
        dias = None
    return minimo, riesgos, dias


def _atrasos(estado, version, modelo):
    """Compromisos proyectados tarde; conserva fechas declaradas sin reinterpretarlas."""
    if not version:
        return []
    ordenes = {o['id']: o for o in modelo.get('ordenes', [])}
    atrasos = []
    for ident, periodo in version.get('programacion', {}).items():
        o = ordenes.get(ident, {})
        entrega = o.get('entrega')
        if entrega is not None and (periodo > entrega or o.get('vencida_al_inicio')):
            atrasos.append(dict(ot=ident, periodo=periodo, entrega=entrega,
                                atraso_periodos=max(0, periodo - entrega), fecha_compromiso=o.get('fecha_compromiso')))
    return atrasos


def vista_gerente(estado):
    """Resumen accionable y metadatos K4 para el anfitrión, sin ejecutar acciones."""
    vigente = estado.get('vigente')
    borrador = estado.get('borrador')
    version = borrador or vigente
    corrida = _corrida(estado, version)
    modelo = corrida.get('modelo_resuelto', {})
    minimo, riesgos, dias = _riesgo(version, modelo)
    from .elegibilidad import motivos_snapshot
    motivos_economicos = motivos_snapshot(estado)
    propuesta = _propuesta_gerente(borrador)
    if propuesta:
        propuesta['opciones_ajuste'] = _opciones_ajuste(modelo)
    if propuesta and motivos_economicos:
        propuesta['acciones'] = [a for a in propuesta['acciones'] if a['accion'] == 'rechazar']
    ultima = estado.get('corridas', [])
    pendientes = sum(x.get('estado', 'pendiente') == 'pendiente'
                     for x in estado.get('hechos_pendientes', {}).values())
    desactualizada, motivo = _estado_proyeccion(estado, version, ultima, pendientes)
    indicadores = _indicadores(version, corrida, modelo)
    fuente_actual = (estado.get('modelo') or {}).get('fuente_c39', {})
    return dict(indicadores=indicadores,
                revision_actual=estado.get('revision'),
                huella_publicacion_actual=fuente_actual.get('huella_publicacion'),
                huella_a_actual=estado.get('version_a'), version_vigente=vigente['id'] if vigente else None,
                version_proyectada=version['id'] if version else None,
                caja_minima=_json_dato(minimo), periodos_en_riesgo=riesgos, dias_en_riesgo=dias,
                compromisos_atrasados=_atrasos(estado, version, modelo), propuesta=propuesta,
                estado_corrida=ultima[-1]['estado'] if ultima else None,
                motivo_bloqueo=motivo, motivos_abstencion=motivos_economicos, hechos_por_conciliar=pendientes,
                proyeccion_desactualizada=desactualizada,
                solo_prueba=bool(modelo.get('fixture_c39') or (estado.get('modelo') or {}).get('fixture_c39')),
                huella_a=version.get('version_a') if version else estado.get('version_a'),
                requiere_revision_temporal=bool(borrador and borrador.get('requiere_revision_temporal')),
                requiere_revision_economica=bool(borrador and borrador.get('requiere_revision_economica')),
                faltantes_c39=_json_dato(modelo.get('faltantes_c39', [])))


def _propuesta_gerente(borrador):
    """Controles K4 únicamente para una propuesta existente."""
    if borrador is None:
        return None
    return dict(id=borrador['id'], revision=borrador['revision'],
                motivo=_json_dato(borrador.get('motivo')), cambios=_json_dato(borrador.get('cambios', [])),
                politica=_json_dato(borrador.get('politica_confirmacion')),
                acciones=[dict(accion=a, etiqueta=a.capitalize(), id=borrador['id'],
                               revision=borrador['revision']) for a in ('aprobar', 'rechazar', 'ajustar')])


def _opciones_ajuste(modelo):
    """El usuario elige OT/período sin conocer nombres de columnas MILP."""
    periodos=modelo.get('periodos_c39',modelo.get('fechas_periodos',list(range(modelo.get('T',0)))))
    return [dict(ot=o['id'],periodo=periodos[t],fijacion=f"z:{o['id']}:{t}")
            for o in modelo.get('ordenes',[]) if 'en_curso' not in o
            for t in o.get('ventana',range(modelo.get('T',0)))]


def _estado_proyeccion(estado, version, ultima, pendientes):
    """Distingue el estado de la corrida del estado de la versión mostrada."""
    desactualizada = bool(pendientes or (estado.get('publicacion_pendiente') or estado.get('plan_publicacion_pendiente')) or estado.get('hechos_fuente_pendientes') or estado.get('modelo_desactualizado')
                          or (ultima and ultima[-1]['estado'] != 'Optimal')
                          or (version and version.get('revision') != estado.get('revision')))
    motivo = ultima[-1].get('motivo') if ultima else None
    if ultima and ultima[-1]['estado'] == 'bloqueada':
        motivo = 'No se pudo certificar una nueva programación; revisar datos y capacidad de resolución'
    if version and version.get('revision') != estado.get('revision') and not motivo:
        motivo = 'La proyección corresponde a una revisión anterior; no es el plan actualizado'
    if pendientes or estado.get('hechos_fuente_pendientes') or (estado.get('publicacion_pendiente') or estado.get('plan_publicacion_pendiente')):
        motivo = 'Existen hechos por conciliar antes de autorizar instrucciones'
    elif estado.get('modelo_desactualizado'):
        motivo = 'Modelo pendiente de conciliación'
    return desactualizada, motivo


def _indicadores(version, corrida, modelo):
    """Indicadores de una sola versión, no de otra corrida ni de un borrador ajeno."""
    r = corrida.get('resultado', {})
    programacion = r.get('programacion', {})
    pendientes = [o['id'] for o in modelo.get('ordenes', []) if o['id'] not in programacion]
    slots = r.get('saldos_slots', [])
    caja = r.get('caja', [])
    return dict(utilidad_proyectada=r.get('utilidad'),
                caja_final=caja[-1] if caja else None,
                caja_minima_proyectada=min(caja) if caja else None,
                caja_minima_certificada=min(x['caja_minima_certificada'] for x in slots) if slots else None,
                ordenes_programadas=len(programacion), ordenes_no_programadas=pendientes,
                recurso_fisico_no_identificado=modelo.get('recursos_sin_identidad', []),
                moneda=(modelo.get('fuente_c39') or {}).get('moneda'))


def _texto_tarea(tarea, orden):
    """Usa la instrucción/acción declarada; si falta, describe actividad y OT sin inventar."""
    if tarea.get('instruccion'):
        return tarea['instruccion']
    actividad = tarea.get('actividad', tarea['id'])
    ot = tarea.get('ot', tarea['id'])
    cantidad = tarea.get('cantidad', orden.get('cantidad'))
    producto = tarea.get('producto', orden.get('producto'))
    detalle = f' {cantidad:g} {producto}' if isinstance(cantidad, (int, float)) and producto else ''
    return f'Realiza {actividad}{detalle} de la orden {ot}'


def _impedimento_red(estado, modelo, recurso, turno, fin):
    """Red pendiente o fuera de disponibilidad: no emite instrucciones antiguas."""
    if 'red_cercana' not in modelo:
        return None
    vigente = estado.get('vigente') or {}
    if estado.get('borrador') or vigente.get('revision') != estado.get('revision'):
        return 'Red multinivel pendiente de nueva aprobación; consulta al gerente'
    capacidad = modelo['red_cercana']['capacidad'].get(recurso,[])
    if fin>len(capacidad) or not all(capacidad[turno:fin]):
        return 'Recurso de red no disponible'
    return None


def _impedimento(estado, tarea, recurso, turno, fin):
    """Un hecho no se deshace por mantener una versión pendiente de sustitución.
    Se retiene una tarea invalidada, pero jamás se emite la propuesta como instrucción.
    """
    from .elegibilidad import motivos_snapshot
    if motivos_snapshot(estado):
        return 'Abstención económica; consulta al gerente'
    if estado.get('modelo_desactualizado'):
        return 'Modelo pendiente de conciliación'
    if any(x.get('estado', 'pendiente') == 'pendiente'
           for x in estado.get('hechos_pendientes', {}).values()):
        return 'Hay hechos por conciliar; consulta al gerente'
    modelo = estado.get('modelo') or {}
    vigente = estado.get('vigente')
    if vigente and vigente.get('revision') != estado.get('revision'):
        anterior = _corrida(estado, vigente).get('modelo_resuelto', {})
        if anterior.get('traza_restricciones_capacidad') != modelo.get('traza_restricciones_capacidad'):
            return 'Restricción de capacidad modificada; requiere nueva aprobación'
    impedimento = _impedimento_red(estado, modelo, recurso, turno, fin)
    if impedimento:
        return impedimento
    cercano = modelo.get('cercano')
    if cercano is not None:
        vigente = estado.get('vigente') or {}
        antes = vigente.get('referencia_temporal')
        if antes is None:
            antes = referencia_temporal(_corrida(estado, vigente).get('modelo_resuelto', {}))
        ahora = referencia_temporal(modelo)
        if any(antes.get(k) != v for k, v in ahora.items()):
            return 'Calendario cambiado; espera una versión aprobada para el nuevo horizonte'
        if tarea['id'] not in {t['id'] for t in cercano.get('tareas', [])}:
            return 'La tarea ya no está habilitada por los hechos'
        disponibilidad = cercano.get('capacidad', {}).get(recurso, [])
        # No iniciar una actividad que ya se sabe que no podrá completarse.
        if fin > len(disponibilidad) or not all(disponibilidad[turno:fin]):
            return 'Recurso no disponible para completar la tarea según el hecho registrado'
    corridas = estado.get('corridas', [])
    if corridas and corridas[-1]['estado'] != 'Optimal':
        return 'Reprogramación sin solución certificada; consulta al gerente'
    b = estado.get('borrador')
    if b is None:
        b = next((v for v in reversed(estado.get('versiones', [])) if v.get('estado') == 'rechazada' and v.get('revision') == estado.get('revision')), None)
    for cambio in b.get('cambios', []) if b else []:
        if (cambio.get('antes') or {}).get('tarea') == tarea['id']:
            return 'Tarea afectada por el cambio; requiere decisión del gerente'
    return None


def vista_operario(estado, recurso, turno):
    """Qué hacer según versión aprobada; un borrador nunca produce instrucción.
    `turno` es índice interno cero; la etiqueta de lectura comienza en uno.
    """
    if not isinstance(recurso, str) or not recurso or type(turno) is not int or turno < 0:
        raise ValueError('recurso y turno válidos requeridos')
    v = estado.get('vigente')
    if not v or v.get('estado') != 'vigente' or not v.get('aprobador'):
        return dict(recurso=recurso, turno=turno, version=None, instrucciones=[], texto='Sin instrucción aprobada')
    corrida = _corrida(estado, v)
    modelo = corrida.get('modelo_resuelto', {})
    tareas = {t['id']: t for t in v.get('tareas', modelo.get('cercano', {}).get('tareas', []))}
    ordenes = {o['id']: o for o in v.get('ordenes_meta', modelo.get('ordenes', []))}
    instrucciones = []
    retenidas = []
    for asignacion in v.get('programacion_fina', []):
        if asignacion['recurso'] != recurso:
            continue
        tarea = tareas.get(asignacion['id'])
        if tarea is None:
            continue  # No se inventa duración ni descripción de una versión antigua.
        inicio = asignacion['inicio']
        fin = inicio + tarea['duracion']
        if inicio <= turno < fin:
            impedimento = _impedimento(estado, tarea, recurso, turno, fin)
            if impedimento:
                retenidas.append(dict(tarea=tarea['id'], motivo=impedimento))
                continue
            texto = _texto_tarea(tarea, ordenes.get(tarea.get('ot'), {}))
            instrucciones.append(dict(tarea=tarea['id'], ot=tarea.get('ot'), actividad=tarea.get('actividad'),
                                      inicio=inicio, fin=fin, texto=texto))
    instrucciones.sort(key=lambda x: (x['inicio'], x['tarea']))
    texto = f'Turno {turno + 1}: ' + '; luego '.join(x['texto'] for x in instrucciones) if instrucciones else f'Turno {turno + 1}: sin tarea aprobada'
    # La versión anterior sigue vigente, pero un hecho de seguridad no debe ocultarse.
    if retenidas:
        texto = f'Turno {turno + 1}: tarea retenida; consulta al gerente'
    aviso = 'Hay un cambio pendiente de autorización; consulta al gerente antes de ejecutar si afecta tu recurso.' if estado.get('borrador') else None
    return dict(recurso=recurso, turno=turno, version=v['id'], instrucciones=instrucciones, texto=texto,
                aviso=aviso, tareas_retenidas=retenidas,
                solo_prueba=bool(modelo.get('fixture_c39')))

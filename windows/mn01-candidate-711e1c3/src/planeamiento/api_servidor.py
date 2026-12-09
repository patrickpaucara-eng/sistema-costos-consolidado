"""Adaptador interno para el servidor único, no un servidor nuevo.
El anfitrión autentica actor, permisos, sesión y recursos; A/PLAN provienen de
un proveedor del servidor, nunca de un archivo o una identidad del navegador.
"""
from .persistencia import ConflictoEstado
from .elegibilidad import AbstencionEconomica

PERMISOS = {
    'tesoreria_importar': 'registrar', 'tesoreria_resumen': 'gerencia', 'tesoreria_excel': 'gerencia',
    'proyecto': 'gerencia', 'seguimiento': 'gerencia',
    'aprendizaje_estado': 'gerencia', 'aprendizaje_evaluar': 'decidir', 'aprendizaje_decidir': 'decidir',
    'estado_sync':'gerencia','vigencia':'leer','plan_aprobado':'gerencia','matriz_modelo':'gerencia',
    'diagnostico': 'leer', 'gerente': 'gerencia', 'operario': 'operar',
    'cargar': 'planificar', 'inicial': 'planificar', 'reintentar': 'planificar',
    'evento': 'registrar', 'aprobar': 'decidir', 'ajustar': 'decidir',
    'rechazar': 'decidir', 'rectificar': 'decidir', 'conciliar': 'decidir',
    'comparar_dupont': 'gerencia', 'versiones_forecast': 'gerencia', 'forecast_trimestral': 'gerencia', 'comparacion_real': 'gerencia',
    'excel': 'gerencia', 'presupuesto': 'gerencia', 'pronostico': 'gerencia',
    'informe': 'gerencia', 'presentacion': 'gerencia',
    'riesgo': 'gerencia', 'riesgo_excel': 'gerencia', 'riesgo_caja': 'gerencia',
    'alternativas': 'gerencia', 'riesgo_actividad': 'gerencia', 'consulta_excel': 'gerencia', 'plantilla_analitica': 'gerencia', 'plantilla_plan': 'gerencia',
}
CAMPOS = {
    'tesoreria_importar': (('filas',), ()), 'tesoreria_resumen': ((), ('version',)),
    'tesoreria_excel': ((), ('version',)),
    'proyecto': (('proyecto',), ()), 'seguimiento': (('seguimiento',), ()),
    'aprendizaje_estado': ((),()), 'aprendizaje_evaluar': (('id','revision'),()),
    'aprendizaje_decidir': (('id','revision','propuesta','accion','desde','motivo'),()),
    'estado_sync':((),()),'vigencia':((),()),'plan_aprobado':((),()),'matriz_modelo':((),('borrador',)),
    'diagnostico': ((), ()), 'gerente': ((), ()), 'inicial': ((), ()),
    'reintentar': ((), ()), 'cargar': ((), ()),
    'comparar_dupont': (('original','revision_forecast'),()), 'versiones_forecast': ((),()), 'forecast_trimestral': (('original','revision_forecast'),()), 'comparacion_real': (('original',),()),
    'informe': ((), ('borrador','original','revision_forecast','limites')), 'presentacion': ((), ('borrador','original','revision_forecast','limites')),
    'presupuesto': ((), ('borrador',)), 'pronostico': ((), ()), 'riesgo': ((), ()),
    'riesgo_excel': ((), ()), 'riesgo_caja': ((), ('borrador','factores','correlacion')), 
    'alternativas': ((), ('limites','planes','id','revision','borrador')), 'riesgo_actividad': ((), ('borrador',)),
    'consulta_excel': (('consulta',), ('borrador','limites','factores','correlacion','proyecto','seguimiento','original','revision_forecast','planes','id','revision')), 'plantilla_analitica': (('tipo',), ()), 'plantilla_plan': ((), ()),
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
    if accion == 'alternativas':
        legado = 'limites' in datos
        planes = 'planes' in datos
        if (legado == planes or (legado and {'id','revision'} & datos.keys())
                or (planes and not {'id','revision'} <= datos.keys())):
            return _respuesta(422, 'Seleccione topes de crédito o planes con versión/revisión')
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
    if accion in ('aprendizaje_estado','aprendizaje_evaluar','aprendizaje_decidir'):
        from .aprendizaje_presupuestal import Registro
        pub = _publicacion(proveedor, accion, datos)
        if not isinstance(pub, dict):
            return _respuesta(409, 'Falta fuente de aprendizaje autorizada por el anfitrión')
        registro = Registro(p, pub)
        if accion == 'aprendizaje_estado':
            return _respuesta(200, datos=registro.estado())
        if accion == 'aprendizaje_evaluar':
            return _respuesta(200, datos=registro.proponer(pub, actor=actor, **datos))
        return _respuesta(200, datos=registro.decidir(actor=actor, **datos))
    if accion in ('informe','presentacion'):
        from .informes import generar
        snapshot=p._abrir().estado(); fc=None; escenarios=None
        if 'original' in datos or 'revision_forecast' in datos:
            if not {'original','revision_forecast'} <= datos.keys():return _respuesta(422,'Seleccione original y revisión')
            from .forecast_trimestral import comparar
            pub=_publicacion(proveedor,'forecast_trimestral',datos)
            if not isinstance(pub,dict):return _respuesta(409,'Adjunte el Excel de real mensual')
            fc=comparar(snapshot,datos['original'],datos['revision_forecast'],pub)
        if 'limites' in datos:
            from .alternativas_operativas import comparar as comparar_alternativas
            escenarios=comparar_alternativas(snapshot,datos['limites'],datos.get('borrador',False))
        return _respuesta(200,datos=dict(contenido=generar(snapshot,presentacion=accion=='presentacion',borrador=datos.get('borrador',False),forecast=fc,escenarios=escenarios),tipo='text/html; charset=utf-8',nombre=accion+'_presupuesto.html'))
    if accion == 'comparar_dupont':
        from .dupont import comparar_versiones
        return _respuesta(200,datos=comparar_versiones(p._abrir().estado(),datos['original'],datos['revision_forecast']))
    if accion in ('versiones_forecast','forecast_trimestral','comparacion_real'):
        from .forecast_trimestral import versiones_consultables, comparar, comparar_real
        s = p._abrir().estado()
        if accion=='versiones_forecast':
            return _respuesta(200,datos=versiones_consultables(s))
        pub = _publicacion(proveedor, accion, datos)
        if not isinstance(pub,dict):
            return _respuesta(409,'Adjunte el Excel de real mensual declarado')
        try:
            r = comparar(s,datos['original'],datos['revision_forecast'],pub) if accion=='forecast_trimestral' else comparar_real(s,datos['original'],pub)
        except ValueError as exc:
            return _respuesta(422,str(exc))
        return _respuesta(200,datos=r)
    if accion=='matriz_modelo':
        from .traza_modelo import consulta
        from .vistas import _json_dato
        return _respuesta(200,datos=_json_dato(consulta(p._abrir().estado(),datos.get('borrador',False))))
    if accion=='estado_sync': return _respuesta(200,datos=p.estado_sync())
    if accion in ('vigencia','plan_aprobado'):
        pub=_publicacion(proveedor,'vigencia',{})
        if not isinstance(pub,dict) or 'contenido' not in pub: return _respuesta(409,'Falta lectura vigente de fuente autorizada')
        v=p.comprobar_vigencia(pub['contenido'],identidad=pub.get('identidad'),referencias_pendientes=pub.get('referencias_pendientes'),plan=pub.get('plan'))
        if not v.get('solo_prueba') and not v.get('control_hechos'): return _respuesta(409,'Falta vigencia de hechos de las fuentes autorizadas')
        if not v.get('solo_prueba') and 'restricciones_capacidad' in p._abrir().estado()['modelo'].get('parametros_vigencia',{}) and not v.get('control_plan'):
            return _respuesta(409,'Falta lectura vigente de PLAN con restricciones de capacidad')
        if accion=='vigencia': return _respuesta(200,datos=v)
        if not v['vigente']: return _respuesta(409,'Publicación desactualizada; conciliar antes de exportar ejecución')
        return _respuesta(200,datos=p.plan_aprobado())
    # Antes de cualquier operación que pueda activar K4 (incluido AUTO),
    # consultar todas las fuentes. La recepción/conciliación puede resolver un aviso.
    if accion in ('aprobar','ajustar','operario','inicial','evento','rectificar','conciliar','reintentar') and getattr(p,'ruta',None) is not None and p.ruta.is_file():
        s=p._abrir().estado()
        if not s['modelo_apertura']['fuente_c39']['modo_prueba']:
            pub=_publicacion(proveedor,'vigencia',{})
            if not isinstance(pub,dict) or 'contenido' not in pub: return _respuesta(409,'Falta lectura vigente de fuente autorizada')
            v=p.comprobar_vigencia(pub['contenido'],identidad=pub.get('identidad'),referencias_pendientes=pub.get('referencias_pendientes'),plan=pub.get('plan'))
            if not v.get('control_hechos'): return _respuesta(409,'Falta vigencia de hechos de las fuentes autorizadas')
            if 'restricciones_capacidad' in s['modelo'].get('parametros_vigencia',{}) and not v.get('control_plan'): return _respuesta(409,'Falta lectura vigente de PLAN con restricciones de capacidad')
            if accion in ('aprobar','ajustar','operario','inicial') and not v['vigente']: return _respuesta(409,'Publicación o hechos desactualizados; conciliar')
    if accion in ('proyecto','seguimiento'):
        from . import consultas_gestion
        return _respuesta(200,datos=getattr(consultas_gestion,accion)(datos[accion]))
    if accion in ('presupuesto','pronostico','riesgo','riesgo_excel','riesgo_caja','alternativas','riesgo_actividad','consulta_excel','plantilla_analitica','plantilla_plan'):
        return _despachar_analitica(p, accion, datos, proveedor)
    if accion == 'diagnostico':
        from .contrato_a import leer_a_contenido
        from .preparacion_c39 import diagnosticar
        pub = _publicacion(proveedor, accion, datos)
        if pub is None:
            return _respuesta(409, 'No hay publicación C39 disponible')
        from .puente import comprobar_anexo
        comprobar_anexo(pub['contenido'])
        a = leer_a_contenido(pub['contenido'])
        return _respuesta(200, datos=diagnosticar(a['planeamiento']) if 'planeamiento' in a else {'faltantes': a['faltantes']})
    if accion == 'cargar':
        pub = _publicacion(proveedor, accion, datos)
        if pub is None:
            return _respuesta(409, 'No hay publicación C39 y PLAN disponibles')
        return _respuesta(200, datos=p.cargar(pub['contenido'], pub['plan'], estado=pub.get('estado'), modo_prueba=pub.get('modo_prueba', False), identidad=pub.get('identidad')))
    if accion in ('gerente', 'inicial', 'reintentar'):
        return _respuesta(200, datos=getattr(p, accion)())
    if accion == 'operario':
        return _respuesta(200, datos=p.operario(datos['recurso'], datos['turno']))
    if accion == 'excel':
        return _respuesta(200, datos=dict(contenido=p.excel(borrador=datos.get('borrador', False)),
            tipo='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', nombre='planeamiento.xlsx'))
    return _despachar_escritura(p, accion, datos, actor, proveedor)



def _despachar_analitica(p, accion, datos, proveedor):
    """Acciones de lectura: ninguna crea borrador o publica instrucciones."""
    from .analitica_operativa import pronostico, riesgo_calibrado, riesgo_excel, riesgo_caja_fijo, presupuesto
    if accion in ('alternativas','riesgo_actividad','consulta_excel','plantilla_analitica','plantilla_plan'):
        return _despachar_ampliada(p,accion,datos,proveedor)
    if accion=='presupuesto':
        return _respuesta(200,datos=presupuesto(p._abrir().estado(),datos.get('borrador',False)))
    if accion=='riesgo_caja' and 'factores' in datos:
        pub=dict(fuente='Supuesto de estrés declarado por el gerente; no es política aprobada',factores=datos['factores'],correlacion=datos.get('correlacion'))
    else:
        if accion=='riesgo_caja' and 'correlacion' in datos:raise ValueError('Correlación sin factores declarados')
        pub=_publicacion(proveedor,accion,datos)
    if pub is None:
        return _respuesta(409,'Falta publicación analítica del proveedor',{'estado':'ABSTENCION','autorizable':False})
    if accion=='pronostico':
        from .aprendizaje_presupuestal import consultar_pronostico
        return _respuesta(200,datos=consultar_pronostico(p,pub,pronostico(pub)))
    if accion=='riesgo_caja':
        return _respuesta(200,datos=riesgo_caja_fijo(p._abrir().estado(),pub,datos.get('borrador',False)))
    r=riesgo_calibrado(pub)
    if accion=='riesgo_excel':
        return _respuesta(200,datos=dict(contenido=riesgo_excel(r),tipo='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',nombre='analisis_riesgo.xlsx'))
    return _respuesta(200,datos=r)

def _archivo(contenido,nombre):
    return _respuesta(200,datos=dict(contenido=contenido,tipo='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',nombre=nombre+'.xlsx'))


def _despachar_ampliada(p,accion,datos,proveedor):
    from .alternativas_operativas import comparar
    from .riesgo_operativo import riesgo_actividad
    from .archivos_usuario import plantilla,exportar_consulta
    if accion=='plantilla_plan':
        from .plan_mensual_usuario import plantilla_mensual
        from .contrato_a import leer_a_contenido
        from .puente import comprobar_anexo
        pub=_publicacion(proveedor,accion,datos)
        if not isinstance(pub,dict):return _respuesta(409,'Seleccione C39 antes de descargar el PLAN')
        comprobar_anexo(pub['contenido'])
        b=leer_a_contenido(pub['contenido']).get('planeamiento')
        if not b:return _respuesta(409,'Falta bloque C39 operativo')
        return _archivo(plantilla_mensual(b, incluir_fuente_credito=pub.get('fuente_credito') is True),
                        'PLAN_mensual')
    if accion=='plantilla_analitica':
        return _archivo(plantilla(datos['tipo']),'plantilla_'+datos['tipo'])
    if accion=='consulta_excel':
        consulta=datos['consulta']; campos={k:v for k,v in datos.items() if k!='consulta'}
        if consulta not in ('alternativas','riesgo_actividad','pronostico','riesgo_caja','proyecto','seguimiento','matriz_modelo','presupuesto','forecast_trimestral','comparacion_real','comparar_dupont','aprendizaje_estado') or not isinstance(consulta,str):
            raise ValueError('Consulta no exportable')
        # Reuse the same validation as the JSON query; never permit a mixed
        # legacy/plan request simply because the output is XLSX.
        invalida=_validar_peticion(consulta,campos,'consulta',('gerencia',),())
        if invalida is not None:return invalida
        r=_despachar(p,consulta,campos,'consulta',proveedor)
        return _archivo(exportar_consulta(consulta,r['datos']),consulta) if r['codigo']==200 else r
    s=p._abrir().estado(); b=datos.get('borrador',False)
    if accion=='alternativas':
        if 'planes' in datos:
            from .alternativas_operativas import comparar_planes
            return _respuesta(200,datos=comparar_planes(s,datos['planes'],version=datos['id'],
                                                       revision=datos['revision'],borrador=b))
        return _respuesta(200,datos=comparar(s,datos['limites'],b))
    return _respuesta(200,datos=riesgo_actividad(s,_publicacion(proveedor,accion,datos),b))


def _despachar_escritura(p, accion, d, actor, proveedor):
    """Los eventos sin C39 actualizado se conservan, pero no autorizan ejecución."""
    if accion in ('aprobar', 'rechazar', 'ajustar'):
        return _respuesta(200, datos=p.decidir(accion, d['id'], d['revision'], actor=actor,
            motivo=d.get('motivo'), fijaciones=d.get('fijaciones')))
    pub = _publicacion(proveedor, accion, d)
    if accion == 'evento':
        from .enlace_pres import HechoAcreditado
        if isinstance(pub, HechoAcreditado):
            if d['hecho'] != {'referencia': pub.hecho['fuente_a']['clave'], 'clase': pub.hecho['fuente_a']['clase']}:
                return _respuesta(422, 'Solo se acepta referencia exacta de A')
            return _respuesta(200, datos=p.evento(pub))
        return _respuesta(200, datos=p.evento(d['hecho'], publicacion=pub))
    if accion == 'rectificar':
        from .enlace_pres import HechoAcreditado
        if isinstance(pub,HechoAcreditado):
            if d['hecho'] != {'referencia':pub.hecho['fuente_a']['clave'],'clase':pub.hecho['fuente_a']['clase']}: return _respuesta(422,'Solo referencia exacta de fuente')
            return _respuesta(200,datos=p.rectificar(d['original'],pub,publicacion=None,actor=actor,motivo=d['motivo']))
        if pub is None:
            return _respuesta(409, 'Falta publicación de rectificación')
        return _respuesta(200, datos=p.rectificar(d['original'], d['hecho'], publicacion=pub,
            actor=actor, motivo=d['motivo']))
    if accion == 'conciliar':
        from .enlace_pres import HechoAcreditado
        if isinstance(pub, HechoAcreditado):
            if d.get('hecho_corregido') != {'referencia': pub.hecho['fuente_a']['clave'], 'clase': pub.hecho['fuente_a']['clase']}:
                return _respuesta(422, 'Solo se acepta referencia exacta de A')
            return _respuesta(200, datos=p.conciliar(d['clave'],actor=actor,motivo=d['motivo'],hecho_corregido=pub))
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
        if accion in ('tesoreria_importar', 'tesoreria_resumen', 'tesoreria_excel'):
            from .tesoreria_importacion import importar, conciliar, comparar_presupuesto, exportar
            if accion == 'tesoreria_importar':
                resultado = importar(puente, datos['filas'], actor=actor, permisos=permisos, proveedor=proveedor)
                return _respuesta(200 if resultado['completo'] else 409, datos=resultado)
            s = puente._abrir().estado()
            r = conciliar(s)
            if 'version' in datos:
                r['comparacion'] = comparar_presupuesto(s, r, datos['version'])
            if accion == 'tesoreria_excel':
                return _archivo(exportar(r), 'tesoreria_conciliada.xlsx')
            from .vistas import _json_dato
            return _respuesta(200, datos=_json_dato(r))
        return _despachar(puente, accion, datos, actor, proveedor)
    except AbstencionEconomica as exc:
        d={'motivos':exc.motivos}
        if hasattr(exc,'negativos_detalle'):
            d['negativos_detalle']=exc.negativos_detalle
        return _respuesta(409, 'Abstención económica: no se autoriza la operación', d)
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

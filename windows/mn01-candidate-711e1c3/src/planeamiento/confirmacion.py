"""K4: comparación de versiones, decisiones auditables e instrucción vigente.
No crea una entidad: son atributos y vistas de VERSIÓN-PRESUPUESTO y CORRIDA.
"""
from copy import deepcopy
from datetime import datetime, timezone
from .politicas_vigencia import resolver_politicas
from .calendario import referencia_temporal, remapear


def fecha_decision():
    """Hora real de autorización; distinta de la fecha económica del hecho."""
    return datetime.now(timezone.utc).isoformat()


def posiciones(version):
    """Una posición por actividad, o por OT si no hay desglose.
    La posición fina prevalece, para no contar dos veces el mismo cambio.
    """
    if not version:
        return {}
    fine = {x['id']: x for x in version.get('programacion_fina', [])}
    tareas = {t['id']: t for t in version.get('tareas', [])}
    out = {}
    for ot, actividad, recurso, periodo in version.get('asignacion', []):
        out[(ot, actividad)] = dict(ot=ot, actividad=actividad, recurso=recurso, periodo=periodo)
    for ident, x in fine.items():
        t = tareas.get(ident)
        if t is None:
            # Versiones S4/S5 sin metadatos de tareas: no inventar correspondencias.
            out[('TAREA', ident)] = dict(tarea=ident, recurso=x['recurso'], turno=x['inicio'])
            continue
        k = (t['ot'], t['actividad'])
        out[k] = dict(out.get(k, {}), ot=t['ot'], actividad=t['actividad'],
                      tarea=ident, recurso=x['recurso'], turno=x['inicio'])
        if 'nivel' in t:
            out[k]['nivel'] = t['nivel']
    con_actividad = {v.get('ot') for v in out.values()}
    for ot, periodo in version.get('programacion', {}).items():
        if ot not in con_actividad:
            out[(ot, '')] = dict(ot=ot, periodo=periodo)
    for posicion in out.values():
        _fechar_posicion(posicion, version.get('referencia_temporal', {}))
    return out


def _fechar_posicion(posicion, referencia):
    """Adjunta fecha estable para que el índice desplazado no se confunda con un cambio."""
    for indice, serie, campo in (('periodo', 'periodos', 'periodo_fecha'), ('turno', 'slots', 'turno_fecha')):
        valores = referencia.get(serie)
        if valores is not None and indice in posicion and 0 <= posicion[indice] < len(valores):
            posicion[campo] = valores[posicion[indice]]


def _identidad(posicion):
    if posicion is None:
        return None
    return {k: v for k, v in posicion.items() if k + '_fecha' not in posicion}


def diferencias(vigente, propuesta):
    """Devuelve altas, bajas y cambios; una cancelación cuenta como cambio."""
    antes = posiciones(vigente)
    despues = posiciones(propuesta)
    cambios = []
    for k in sorted(antes.keys() | despues.keys()):
        a, b = antes.get(k), despues.get(k)
        if _identidad(a) == _identidad(b):
            continue
        tipo = 'ALTA' if a is None else 'BAJA' if b is None else 'CAMBIO'
        cambios.append(dict(tipo=tipo, antes=deepcopy(a), despues=deepcopy(b)))
    return cambios


def politica_confirmacion(modelo, hecho=None):
    """Selecciona la autorización vigente al evento, o al corte inicial de PLAN."""
    hs = modelo.get('parametros_vigencia', {})
    if 'modo_confirmacion' not in hs:
        return {'modo': 'SIEMPRE'}
    fecha = (hecho or {}).get('fecha', modelo.get('fecha_corte'))
    if not fecha:
        raise ValueError('K4: fecha de vigencia requerida')
    return resolver_politicas({'modo_confirmacion': hs['modo_confirmacion']}, fecha)['modo_confirmacion']


def aprobacion_automatica(politica, propuesta, vigente):
    """Autonomía solo con autorización; primera versión siempre requiere confirmación."""
    if vigente is None or propuesta.get('requiere_revision_temporal') or propuesta.get('requiere_revision_economica'):
        return False
    if propuesta.get('operacion_c39_real'):
        tipos = politica.get('tipos_evento_autorizados', [])
        if not isinstance(tipos, list) or (propuesta.get('motivo') or {}).get('tipo') not in tipos:
            return False
    modo = politica['modo']
    autorizado = politica.get('autorizado_por')
    if not isinstance(autorizado, str) or not autorizado.strip():
        return False
    if propuesta.get('red_integrada'):
        return type(politica.get('n')) is int and len(propuesta['cambios']) < politica['n'] and modo in ('AUTO','AUTO_SI_CAMBIOS_MENORES_A')
    if modo == 'AUTO':
        return True
    return modo == 'AUTO_SI_CAMBIOS_MENORES_A' and len(propuesta['cambios']) < politica['n']


def aplicar_comunicado(modelo, vigente):
    """Usa como referencia la última programación aprobada, no una propuesta previa.
    No sobreescribe la posición explícitamente en curso que trae el hecho/adaptador.
    """
    d = deepcopy(modelo)
    if not vigente:
        return d
    previa = vigente.get('referencia_temporal', {})
    actual = referencia_temporal(d)
    p = vigente.get('programacion', {})
    for o in d.get('ordenes', []):
        if 'en_curso' in o:
            continue
        indice = remapear(p[o['id']], previa.get('periodos'), actual['periodos']) if o['id'] in p else None
        if indice is not None and 0 <= indice < d['T']:
            o['comunicado'] = indice
        else:
            o.pop('comunicado', None)
    if 'cercano' not in d:
        return d
    anterior = {x['id']: x for x in vigente.get('programacion_fina', [])}
    capacidad = d['cercano']['capacidad']
    for t in d['cercano']['tareas']:
        x = anterior.get(t['id'])
        if t.get('en_curso'):
            continue
        if not x:
            t.pop('comunicado', None)
            continue
        recurso = x['recurso']
        inicio = remapear(x['inicio'], previa.get('slots'), actual['slots'])
        if inicio is not None and recurso in t['recursos'] and recurso in capacidad and 0 <= inicio < len(capacidad[recurso]):
            t['comunicado'] = [recurso, inicio]
        else:
            # La posición anterior dejó de pertenecer al dominio. El cambio es inevitable.
            t.pop('comunicado', None)
    return d


def revision_economica(modelo, sol, previa):
    """K4 real: conservador ante cambios de política o compromiso monetario."""
    if not previa:
        return True
    anterior = previa.get('modelo_resuelto', {})
    resultado = previa.get('resultado', {})
    claves = ('materiales', 'caja_inicial', 'caja_min', 'perfiles', 'tope_credito_nuevo', 'permitir_deuda_terminal', 'ir', 'igv',
              'arrastre', 'aportes', 'dividendos', 'pagos_externos', 'cobros_externos',
              'tasas_a', 'costos_unitarios_a', 'parametros_vigencia',
              'ir_pago', 'ejercicios', 'igv_plazo', 'igv_plazo_dias',
              'igv_favor_inicial', 'perdidas_iniciales', 'gasto_devengado',
              'ingreso_devengado_externo', 'inversiones', 'contabilidad_proyectada')
    if any(anterior.get(k) != modelo.get(k) for k in claves):
        return True
    if any(resultado.get(k) != sol.get(k) for k in ('compras', 'prestamos', 'inversiones', 'flujos', 'utilidad')):
        return True
    def economia(d):
        return {o['id']: {k: v for k, v in o.items() if k not in (
            'comunicado', 'en_curso', 'ventana')}
                for o in d.get('ordenes', [])}
    return economia(anterior) != economia(modelo)

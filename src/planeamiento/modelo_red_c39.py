"""S14: PLAN de ensayo multinivel contrastado con el mismo C39-1.
El PLAN declara el modelo V3, calendario y fichas de lotes. No modifica C39.
La operación real de la red necesita identificación física y avance certificados.
"""
from copy import deepcopy
from math import isclose
from datetime import timedelta
from collections import defaultdict
from .calendario import _intervalos
from .red_c39 import validar_red_c39
from .c39 import validar_bloque
from .acople_red import _validar_apertura
from .red_productiva import validar_red
from .validacion_datos import validar_datos


def _verificar_calendario(b,d,contexto):
    """No extrapola ni duplica horas de un mes del proveedor."""
    ps = _intervalos(d['calendario_horizonte'])
    _,slots,_ = validar_red(d['red_cercana'])
    if len(ps)!=d['T'] or ps[0]!=(slots[0][0],slots[-1][1]):
        raise ValueError('El primer período V3 debe cerrar exactamente la red cercana')
    claves = {(x['actividad'],x['recurso'],x['periodo']):x['libre_h'] for x in b['capacidad']}
    identidades = contexto['recursos']
    if set(d['capacidad'])!=set(identidades):
        raise ValueError('Capacidad V3 sin identidad C39')
    for r,serie in d['capacidad'].items():
        if not isinstance(serie,list) or len(serie)!=len(ps):
            raise ValueError('Capacidad V3 requiere series explícitas')
        a,fisico = identidades[r]
        meses = defaultdict(float)
        for (ini,fin),h in zip(ps,serie):
            mes = ini.strftime('%Y-%m')
            if mes!=(fin-timedelta(microseconds=1)).strftime('%Y-%m'):
                raise ValueError('Cortar períodos V3 por mes C39')
            meses[mes] += h
        for mes,h in meses.items():
            if (a,fisico,mes) not in claves or h>claves[a,fisico,mes]+1e-7:
                raise ValueError('Capacidad V3 supera publicación: '+r+'/'+mes)
    return [a.strftime('%Y-%m') for a,_ in ps]


def _ventas(b,d):
    """Ventas externas de inventario terminado; no duplican producción ni costeo."""
    completos = {r['producto']:r['completo'] for r in b['costos_unitarios']}
    for o in d['ordenes']:
        producto = o['producto']
        if producto not in completos:
            raise ValueError('Ensayo red: venta externa requiere producto y costo publicado')
        if o.get('cercana_red'):
            from .alternativa_red import verificar_alternativa
            verificar_alternativa(d,o)
        elif o.get('receta')!={producto:1} or o.get('actividades'):
            raise ValueError('Ensayo red: venta externa requiere producto y costo publicado')
        costos = o['costo_venta_a']
        if not isinstance(costos,list):
            costos = [costos]
        if any(not isclose(x,o['cantidad']*completos[producto],abs_tol=1e-7,rel_tol=0) for x in costos):
            raise ValueError('Costo de venta distinto al completo publicado')


def armar_red_c39(b,plan):
    """Usa C39 real sin inventar pedidos, rendimientos ni calendarios; modo ensayo."""
    b = validar_bloque(b)
    if b['ordenes_abiertas']:
        raise ValueError('Red C39: órdenes abiertas requieren asignación de avance explícita; no se omiten')
    p = plan['red_integrada']
    d = deepcopy(p['modelo'])
    d['activar_s14'] = True
    contexto = p['contexto']
    red = d['red_cercana']
    validar_red_c39(b,red,**contexto)
    validar_datos(d)
    meses = _verificar_calendario(b,d,contexto)
    _ventas(b,d)
    for k in ('parametros_vigencia','fecha_corte'):
        if k in plan:
            d[k] = deepcopy(plan[k])
    d.update(c39_huella=b['huella'],periodos_c39=meses,tasas_a=b['tasas'],costos_unitarios_a=b['costos_unitarios'],
             faltantes_c39=b['faltantes'],fixture_c39=True,
             recursos_sin_identidad=[r for r,v in contexto['recursos'].items() if v[1] is None])
    if 'riesgo' in b:
        d['riesgo_a'] = deepcopy(b['riesgo'])
    d['bloque_c39_capas'] = b
    return d

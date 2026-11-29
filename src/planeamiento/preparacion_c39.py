"""Diagnóstico de faltantes y propuestas de ensayo sin modificar C39 ni sus huellas."""
from copy import deepcopy
from datetime import date
from .c39 import _num, _texto


def fecha_declarada(valor, corte):
    """Fecha explícita de PLAN, con autor/fuente y vigencia no futura."""
    if not isinstance(valor, dict) or set(valor) != {'fecha', 'fuente', 'vigente_desde'}:
        raise ValueError('Fecha PLAN requiere fecha, fuente y vigente_desde')
    for k in ('fecha', 'vigente_desde'):
        if not isinstance(valor[k], str) or date.fromisoformat(valor[k]).isoformat() != valor[k]:
            raise ValueError('Fecha PLAN no es ISO: ' + k)
    _texto(valor['fuente'], 'fuente fecha PLAN')
    if not isinstance(corte, str) or date.fromisoformat(corte).isoformat() != corte:
        raise ValueError('Fecha de corte PLAN requerida')
    if valor['vigente_desde'] > corte:
        raise ValueError('Fecha PLAN todavía no vigente')
    return valor['fecha']


def _nueva_propuesta(b, fila, corte):
    """Solo ensayo: pendiente total se deriva de receta publicada por unidad."""
    if not isinstance(fila, dict) or set(fila) != {'ot', 'producto', 'cantidad', 'fecha_plan'}:
        raise ValueError('Propuesta de ensayo incompleta')
    ot, prod = (_texto(fila[k], k) for k in ('ot', 'producto'))
    cantidad = _num(fila['cantidad'], 'cantidad ensayo')
    if not cantidad:
        raise ValueError('Cantidad propuesta debe ser positiva')
    receta = [x for x in b['recetas'] if x['producto'] == prod]
    if not receta or prod not in {x['producto'] for x in b['costos_unitarios']}:
        raise ValueError('No programable: sin receta propia y costo publicado de ' + prod)
    return dict(ot=ot, producto=prod, cantidad=cantidad, valor_en_proceso=0,
                pendiente_h={r['insumo']: cantidad * r['cantidad'] for r in receta if r['tipo'] == 'ACTIVIDAD'},
                fecha_compromiso=fecha_declarada(fila['fecha_plan'], corte),
                fecha_origen='PLAN ensayo', fecha_evidencia=deepcopy(fila['fecha_plan']), ensayo=True)


def preparar_ordenes(b, plan):
    """Resuelve fechas declaradas sin degradar obligaciones ni alterar el original."""
    filas = deepcopy(b['ordenes_abiertas'])
    fechas = plan.get('fechas_compromiso_plan', {})
    faltan = {r['ot'] for r in filas if r['fecha_compromiso'] is None}
    if not isinstance(fechas, dict) or set(fechas) - faltan:
        raise ValueError('PLAN solo puede complementar fechas faltantes de A')
    for r in filas:
        if r['ot'] in fechas:
            evidencia = fechas[r['ot']]
            r['fecha_compromiso'] = fecha_declarada(evidencia, plan.get('fecha_corte'))
            r['fecha_origen'] = 'PLAN'
            r['fecha_evidencia'] = deepcopy(evidencia)
    propuestas = plan.get('propuestas_ensayo', [])
    if not isinstance(propuestas, list):
        raise ValueError('Propuestas ensayo debe ser lista')
    filas.extend(_nueva_propuesta(b, p, plan.get('fecha_corte')) for p in propuestas)
    if len({r['ot'] for r in filas}) != len(filas):
        raise ValueError('OT duplicada entre A y PLAN')
    return filas


def diagnosticar(b):
    """Informa faltantes de producción sin prohibir el uso de stock ya publicado."""
    from .c39 import validar_bloque
    b = validar_bloque(b)
    recetas = {r['producto'] for r in b['recetas']}
    return dict(huella=b['huella'], filas_capacidad=len(b['capacidad']),
                ordenes_abiertas=len(b['ordenes_abiertas']),
                fechas_faltantes=[r['ot'] for r in b['ordenes_abiertas'] if r['fecha_compromiso'] is None],
                sin_receta_propia=sorted({r['producto'] for r in b['costos_unitarios']} - recetas),
                faltantes=deepcopy(b['faltantes']))


def validar_inductores_horas(b, mapa):
    """PLAN identifica explícitamente qué inductor publicado mide horas."""
    if not isinstance(mapa, dict):
        raise ValueError('Mapa de inductores por horas inválido')
    pares = {(r['actividad'], r['inductor']) for r in b['tasas']}
    if any(not isinstance(a, str) or not isinstance(i, str) or (a, i) not in pares for a, i in mapa.items()):
        raise ValueError('Inductor de horas no publicado por A')
    return deepcopy(mapa)


def capacidad_reprogramable(b, periodos, plan, capacidad):
    """Libera SOLO reservas A identificadas que B volverá a asignar.

    Sin declaración, conserva libre_h. Con ella, verifica por OT y fila A;
    jamás recupera más que la capacidad práctica ni inventa reservas ajenas.
    """
    from collections import defaultdict
    liberaciones = plan.get('reservas_a_reprogramables', [])
    if not isinstance(liberaciones, list):
        raise ValueError('Reservas A reprogramables: lista requerida')
    if not liberaciones:
        return capacidad
    filas = {(r['actividad'], r['recurso'] or r['actividad'], r['periodo']): r for r in b['capacidad']}
    ots = {r['ot']: r for r in b['ordenes_abiertas']}
    por_fila, por_ot, claves = defaultdict(float), defaultdict(float), set()
    for x in liberaciones:
        if not isinstance(x, dict) or set(x) != {'ot', 'actividad', 'recurso', 'periodo', 'horas', 'fuente'}:
            raise ValueError('Reserva A reprogramable incompleta')
        ot, act, rec, mes = (x[k] for k in ('ot', 'actividad', 'recurso', 'periodo'))
        _texto(x['fuente'], 'fuente reserva A')
        h = _num(x['horas'], 'reserva A')
        k = (act, rec, mes)
        if (ot, *k) in claves or ot not in ots or k not in filas or mes not in periodos:
            raise ValueError('Reserva A desconocida o repetida')
        claves.add((ot, *k))
        por_fila[k] += h
        por_ot[ot, act] += h
    for (ot, act), h in por_ot.items():
        if h > ots[ot]['pendiente_h'].get(act, 0) + 1e-8:
            raise ValueError('Reserva A excede horas pendientes de OT')
    for k, h in por_fila.items():
        r = filas[k]
        if h > r['comprometida_h'] + 1e-8:
            raise ValueError('Reserva A excede comprometida_h')
        capacidad[k[1]][periodos.index(k[2])] = max(0, r['practica_h'] - (r['comprometida_h'] - h))
    return capacidad


def verificar_horas_pendientes(b, filas):
    """Un dato de horas ausente no equivale a una actividad completada.

    A publica avisos OT/actividad de falta EST. Además, cada actividad de una
    receta debe tener pendiente explícito (cero significa ya ejecutada).
    Se mantiene la lectura del contrato; solo se impide planificar esa OT.
    """
    for r in filas:
        acts = {x['insumo'] for x in b['recetas'] if x['producto'] == r['producto']
                and x['tipo'] == 'ACTIVIDAD'}
        ausentes = acts - r['pendiente_h'].keys()
        prefijo = r['ot'] + '/'
        avisos = [f for f in b['faltantes'] if f.startswith(prefijo)
                  and 'falta EST' in f]
        if ausentes or avisos:
            raise ValueError('C39 horas pendientes no certificadas: ' + r['ot'] + ': '
                             + ', '.join(sorted(ausentes) + avisos))


def verificar_consumo_ensayo(b, filas, plan):
    """Una OT nueva no tiene consumos previos: exige al menos receta nominal.

    Merma y conversión por rendimiento requieren política de PLAN respaldada;
    aquí solo se comprueba la cota inferior, sin recostear ni inferir rendimientos.
    """
    for r in filas:
        if not r.get('ensayo'):
            continue
        consumos = plan['ordenes'][r['ot']].get('consumo_pendiente', {})
        for x in b['recetas']:
            if x['producto'] != r['producto'] or x['tipo'] == 'ACTIVIDAD':
                continue
            m = x['insumo']
            if m not in consumos or _num(consumos[m], 'consumo ensayo') + 1e-8 < r['cantidad'] * x['cantidad']:
                raise ValueError('Ensayo nuevo: consumo inferior a receta nominal: ' + r['ot'] + '/' + m)

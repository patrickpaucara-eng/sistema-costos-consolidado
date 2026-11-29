"""Política explícita y conservadora de reserva intraperíodo (N8/N9).

No se crean movimientos contables. Reserva todo el consumo y pago operativo
pendiente de la OT antes de comenzar su primera actividad. No anticipa compras
ni cobros optimizados. Los otros egresos del período se reservan al inicio.
PLAN debe declarar llegadas y cobros externos confirmados por slot. Si no se
configura esta política, solo se certifica el agregado (comportamiento S6).
"""
from math import isfinite
from .optimizador import sumar, esc, term


def _serie(valores, n, campo):
    if not isinstance(valores, list) or len(valores) != n:
        raise ValueError('Reserva slots: dimensión inválida de ' + campo)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0 for v in valores):
        raise ValueError('Reserva slots: importes inválidos de ' + campo)
    return valores


def _validar_series(d, ctx, cercano, politica):
    """Evita contar dos veces llegadas o cobros no publicados en el agregado."""
    ps = cercano['periodos']
    vec, ext = ctx['vec'], ctx['ext']
    if sorted(set(ps)) != list(range(max(ps) + 1)):
        raise ValueError('Reserva slots: horizonte cercano debe cubrir períodos iniciales contiguos')
    llegadas = politica['llegadas_confirmadas']
    if not isinstance(llegadas, dict) or set(llegadas) != set(d.get('materiales', {})):
        raise ValueError('Reserva slots: declarar llegadas por cada material, incluso cero explícito')
    for mat, datos in d.get('materiales', {}).items():
        valores = _serie(llegadas[mat], len(ps), mat)
        _cotejar_periodos(valores, ps, vec(datos.get('llegadas', 0)), mat)
    cobros = _serie(politica['cobros_confirmados'], len(ps), 'cobros confirmados')
    _cotejar_periodos(cobros, ps, ext('cobros_externos'), 'cobros externos')


def _cotejar_periodos(serie, ps, limites, nombre):
    for p in set(ps):
        if sum(v for t, v in zip(ps, serie) if t == p) > limites[p] + 1e-8:
            raise ValueError('Reserva slots: confirmados exceden el agregado de ' + nombre)


def _ancestros(ident, tareas):
    """Grafo ya validado por programación; una reserva antecede a toda actividad."""
    pendientes = list(tareas[ident].get('predecesoras', []))
    vistos = set()
    while pendientes:
        i = pendientes.pop()
        if i not in vistos:
            vistos.add(i)
            pendientes.extend(tareas[i].get('predecesoras', []))
    return vistos


def _primeras(cercano, politica):
    """La primera actividad que activa la reserva debe preceder a las demás."""
    tareas = {t['id']: t for t in cercano['tareas']}
    por_ot = {}
    for t in tareas.values():
        por_ot.setdefault(t['ot'], []).append(t['id'])
    primera = politica['primera_actividad']
    if not isinstance(primera, dict) or set(primera) != set(por_ot):
        raise ValueError('Reserva slots: declarar primera actividad de cada OT fina')
    for ot, ids in por_ot.items():
        raiz = primera[ot]
        if raiz not in ids or any(raiz not in _ancestros(i, tareas) for i in ids if i != raiz):
            raise ValueError('Reserva slots: primera actividad sin precedencia sobre todas las demás: ' + ot)
    return primera


def _reservada(ot, p, slot, ps, primera, op, z):
    """Expresión binaria: OT ya reservada al comienzo del slot."""
    if ot not in primera:
        return term(z[ot, p])  # OT sin actividad fina: al comienzo del período.
    return {j: 1 for (i, r, s), j in op.items() if i == primera[ot] and ps[s] == p and s <= slot}


def _pago_orden(o, p, vec):
    return vec(o['pago_operativo'])[p] + o['multa'] * max(0, p - o['entrega'])


def _restriccion_materiales(d, ctx, p, reservadas, acumuladas):
    """Suma reservas de OT contra saldo anterior y llegadas confirmadas."""
    m, stock = ctx['m'], ctx['stock']
    for mat, v in d.get('materiales', {}).items():
        uso = sumar(*(esc(reservadas[o['id']], o['cantidad'] * o.get('receta', {}).get(mat, 0))
                      for o in d.get('ordenes', [])))
        if p:
            uso = sumar(uso, term(stock[mat, p - 1], -1))
        m.restr(uso, u=acumuladas[mat] + (v['inicial'] if p == 0 else 0))


def _restriccion_caja(d, ctx, p, reservadas, cobros):
    """Reserva pago de OT al inicio; otros egresos del período al comienzo.
    No se permite que el cobro de una venta futura financie su propio comienzo.
    """
    m, vec, ext, z = ctx['m'], ctx['vec'], ctx['ext'], ctx['z']
    ordenes = d.get('ordenes', [])
    otros = sumar(ctx['pag'][p], ctx['amort'][p], ctx['inter'][p], ctx['igvp'][p], ctx['irc'][p])
    otros = sumar(otros, {z[o['id'], p]: -_pago_orden(o, p, vec) for o in ordenes})
    reservas = sumar(*(esc(reservadas[o['id']], _pago_orden(o, p, vec)) for o in ordenes))
    co = sumar(otros, reservas, term(ctx['caja'][p - 1], -1) if p else {})
    rhs = ((d['caja_inicial'] if p == 0 else 0) + cobros - ext('pagos_externos')[p]
           - ext('dividendos')[p] - vec(d['caja_min'])[p])
    m.restr(co, u=rhs)


def agregar_reservas(d, ctx, fino):
    """Añade cotas por slot sin cambiar la identidad de caja/inventario agregada."""
    cercano = d['cercano']
    politica = cercano.get('reserva_intraperiodo')
    if politica is None:
        return
    if not isinstance(politica, dict):
        raise ValueError('Reserva slots: política explícita inválida')
    if politica.get('modo') == 'POR_ACTIVIDAD':
        from .reserva_temporal import agregar_temporales
        return agregar_temporales(d, ctx, fino, politica)
    if politica.get('modo', 'CONSERVADORA') != 'CONSERVADORA':
        raise ValueError('Modo de reserva desconocido')
    _validar_series(d, ctx, cercano, politica)
    primera = _primeras(cercano, politica)
    ps = cercano['periodos']
    ids = [o['id'] for o in d.get('ordenes', [])]
    acumuladas = {}
    cobros = 0
    for slot, p in enumerate(ps):
        if slot == 0 or ps[slot - 1] != p:
            acumuladas = {mat: 0 for mat in d.get('materiales', {})}
            cobros = 0
        for mat in acumuladas:
            acumuladas[mat] += politica['llegadas_confirmadas'][mat][slot]
        cobros += politica['cobros_confirmados'][slot]
        reservadas = {i: _reservada(i, p, slot, ps, primera, fino['op'], ctx['z']) for i in ids}
        _restriccion_materiales(d, ctx, p, reservadas, acumuladas)
        _restriccion_caja(d, ctx, p, reservadas, cobros)

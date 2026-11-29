"""Reserva por actividad y pagos externos fechados, extensión opcional de S7.

Los perfiles son datos de PLAN, no costos recalculados. Cada fracción del
consumo/pago de la OT se reserva al iniciar la actividad correspondiente.
Ingresos externos confirmados están disponibles ANTES del inicio de ese slot.
Los egresos externos se pagan al inicio del slot declarado. Los restantes
flujos sin hora publicada conservan la política prudente S7.
"""
from math import isclose
from .optimizador import sumar, esc, term
from .reserva_slots import _serie, _validar_series


def _fracciones(por_tarea, ids, nombre):
    """Exige una partición completa; cero explícito no se interpreta como falta."""
    if not isinstance(por_tarea, dict) or set(por_tarea) != ids:
        raise ValueError('Perfil temporal incompleto: ' + nombre)
    valores = _serie(list(por_tarea.values()), len(ids), nombre)
    if not isclose(sum(valores), 1, rel_tol=0, abs_tol=1e-10):
        raise ValueError('Perfil temporal debe sumar uno: ' + nombre)
    return por_tarea


def validar_perfiles(d, ctx, cercano, politica):
    """Cada OT fina tiene una partición de cada material y de su pago total."""
    _validar_series(d, ctx, cercano, politica)
    if set(politica) != {'modo', 'llegadas_confirmadas', 'cobros_confirmados',
                         'pagos_externos_slots', 'perfiles_actividad'}:
        raise ValueError('Política temporal: campos desconocidos o faltantes')
    perfiles = politica['perfiles_actividad']
    tareas = {}
    for t in cercano['tareas']:
        tareas.setdefault(t['ot'], set()).add(t['id'])
    if not isinstance(perfiles, dict) or set(perfiles) != set(tareas):
        raise ValueError('Perfil temporal requerido por cada OT fina')
    ordenes = {o['id']: o for o in d.get('ordenes', [])}
    for ot, ids in tareas.items():
        perfil = perfiles[ot]
        if not isinstance(perfil, dict) or set(perfil) != {'materiales', 'pago'}:
            raise ValueError('Perfil temporal inválido: ' + ot)
        mats = perfil['materiales']
        if not isinstance(mats, dict) or set(mats) != set(ordenes[ot].get('receta', {})):
            raise ValueError('Perfil temporal: materiales no concilian con OT ' + ot)
        for mat, dist in mats.items():
            _fracciones(dist, ids, ot + '/' + mat)
        _fracciones(perfil['pago'], ids, ot + '/pago')
    ps = cercano['periodos']
    pagos = _serie(politica['pagos_externos_slots'], len(ps), 'pagos externos')
    for p in set(ps):
        if not isclose(sum(v for t, v in zip(ps, pagos) if t == p),
                       ctx['ext']('pagos_externos')[p], rel_tol=0, abs_tol=1e-8):
            raise ValueError('Pagos externos temporales no concilian con agregado')
    return perfiles


def _acumulada(ot, clave, p, slot, ps, op, z, perfiles):
    """Expresión del porcentaje reservado hasta el slot inclusive."""
    if ot not in perfiles:
        return term(z[ot, p])
    perfil = perfiles[ot]
    fracciones = perfil['pago'] if clave is None else perfil['materiales'][clave]
    return {j: fracciones[i] for (i, _, s), j in op.items()
            if i in fracciones and ps[s] == p and s <= slot}


def _materiales(d, ctx, p, slot, ps, op, perfiles, llegadas):
    """Control acumulado por insumo con saldo inicial o cierre previo."""
    for mat, v in d.get('materiales', {}).items():
        co = sumar(*(esc(_acumulada(o['id'], mat, p, slot, ps, op, ctx['z'], perfiles),
                         o['cantidad'] * o['receta'][mat])
                     for o in d.get('ordenes', []) if mat in o.get('receta', {})))
        if p:
            co = sumar(co, term(ctx['stock'][mat, p - 1], -1))
        ctx['m'].restr(co, u=llegadas[mat] + (v['inicial'] if p == 0 else 0))


def _caja(d, ctx, p, slot, ps, op, perfiles, cobros, pagos):
    """Reserva por etapa; obligaciones sin fecha fina siguen anticipadas (S7)."""
    vec, ext, z = ctx['vec'], ctx['ext'], ctx['z']
    ordenes = d.get('ordenes', [])
    otros = sumar(ctx['pag'][p], ctx['amort'][p], ctx['inter'][p], ctx['igvp'][p], ctx['irc'][p])
    otros = sumar(otros, {z[o['id'], p]: -vec(o['pago_operativo'])[p] for o in ordenes})
    reservas = sumar(*(esc(_acumulada(o['id'], None, p, slot, ps, op, z, perfiles),
                           vec(o['pago_operativo'])[p]) for o in ordenes))
    co = sumar(otros, reservas, term(ctx['caja'][p - 1], -1) if p else {})
    rhs = ((d['caja_inicial'] if p == 0 else 0) + cobros - pagos
           - ext('dividendos')[p] - vec(d['caja_min'])[p])
    ctx['m'].restr(co, u=rhs)


def agregar_temporales(d, ctx, fino, politica):
    """Agrega cotas causales sin modificar caja ni inventario del agregado."""
    cercano = d['cercano']
    perfiles = validar_perfiles(d, ctx, cercano, politica)
    ps = cercano['periodos']
    for slot, p in enumerate(ps):
        if not slot or ps[slot - 1] != p:
            llegadas = {m: 0 for m in d.get('materiales', {})}
            cobros = pagos = 0
        for mat in llegadas:
            llegadas[mat] += politica['llegadas_confirmadas'][mat][slot]
        cobros += politica['cobros_confirmados'][slot]
        pagos += politica['pagos_externos_slots'][slot]
        _materiales(d, ctx, p, slot, ps, fino['op'], perfiles, llegadas)
        _caja(d, ctx, p, slot, ps, fino['op'], perfiles, cobros, pagos)

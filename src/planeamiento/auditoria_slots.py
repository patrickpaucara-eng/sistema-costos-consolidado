"""Reproduce saldos prudentes por slot a partir de la programación seleccionada.
No usa los coeficientes de la matriz. No certifica llegadas no confirmadas.
"""
from math import isfinite


def _periodo(valor, p):
    return valor if isinstance(valor, (int, float)) else valor[p]


def _fraccion(politica, ot, clave, slot, p, inicios, ps):
    if politica.get('modo') == 'POR_ACTIVIDAD':
        perfil = politica['perfiles_actividad'].get(ot)
        if perfil is None:
            return 1
        dist = perfil['pago'] if clave is None else perfil['materiales'][clave]
        return sum(v for tarea, v in dist.items()
                   if tarea in inicios and ps[inicios[tarea]] == p and inicios[tarea] <= slot)
    tarea = politica['primera_actividad'].get(ot)
    return int(tarea is None or (tarea in inicios and ps[inicios[tarea]] == p and inicios[tarea] <= slot))


def _uso(o, mat, politica, slot, p, inicios, ps):
    cantidad = o['cantidad'] * o.get('receta', {}).get(mat, 0)
    if not cantidad:
        return 0.0
    return cantidad * _fraccion(politica, o['id'], mat, slot, p, inicios, ps)


def _pago(o, p):
    return _periodo(o['pago_operativo'], p) + o['multa'] * max(0, p - o['entrega'])


def _saldo(d, resultado, politica, p, slot, indices, inicios):
    """Saldo inferior certificado: omite entradas no confirmadas del agregado."""
    ps = d['cercano']['periodos']
    os = [o for o in d.get('ordenes', []) if resultado['programacion'].get(o['id']) == p]
    materiales = {}
    for mat, v in d.get('materiales', {}).items():
        ini = v['inicial'] if not p else resultado['inventario'][f'{mat}:{p-1}']
        entradas = sum(politica['llegadas_confirmadas'][mat][i] for i in indices)
        consumo = sum(_uso(o, mat, politica, slot, p, inicios, ps) for o in os)
        materiales[mat] = ini + entradas - consumo
    f = resultado['flujos'][p]
    externos = _periodo(d.get('pagos_externos', 0), p)
    pagos_ext = sum(politica['pagos_externos_slots'][i] for i in indices) if politica.get('modo') == 'POR_ACTIVIDAD' else externos
    otros = sum(f[k] for k in ('pagos', 'amortizacion', 'interes', 'igv', 'ir', 'dividendos'))
    por_actividad = politica.get('modo') == 'POR_ACTIVIDAD'
    importe = lambda o: _periodo(o['pago_operativo'], p) if por_actividad else _pago(o, p)
    otros -= externos + sum(importe(o) for o in os)
    pagos = sum(importe(o) * _fraccion(politica, o['id'], None, slot, p, inicios, ps) for o in os)
    ini = d['caja_inicial'] if not p else resultado['caja'][p-1]
    caja = ini + sum(politica['cobros_confirmados'][i] for i in indices) - otros - pagos_ext - pagos
    return dict(slot=slot, periodo=p, stock_minimo=materiales, caja_minima_certificada=caja,
                colchon=_periodo(d['caja_min'], p))


def auditar_slots(d, resultado, tolerancia=1e-5):
    """Certifica el saldo inferior en cada slot, no el saldo real del negocio."""
    politica = d.get('cercano', {}).get('reserva_intraperiodo')
    if politica is None:
        return []
    if resultado.get('estado') != 'Optimal':
        raise ValueError('No hay resultado óptimo para auditar slots')
    ps = d['cercano']['periodos']
    inicios = {x['id']: x['inicio'] for x in resultado['programacion_fina']}
    filas = []
    for slot, p in enumerate(ps):
        indices = [i for i in range(slot + 1) if ps[i] == p]
        fila = _saldo(d, resultado, politica, p, slot, indices, inicios)
        valores = list(fila['stock_minimo'].values()) + [fila['caja_minima_certificada'] - fila['colchon']]
        if any(not isfinite(v) or v < -tolerancia for v in valores):
            raise ValueError(f'Saldo temporal independiente no concilia: slot {slot}')
        filas.append(fila)
    return filas

"""Referencias temporales de PLAN y reparto explícito de capacidad C39.
Los índices internos no son fechas; nunca se trasladan horas por interpolación.
"""
from datetime import date, datetime, timedelta
from math import isfinite
from copy import deepcopy


def _instante(texto):
    """Calendarios internos en hora local declarada, sin mezclar zonas."""
    if not isinstance(texto, str) or 'T' not in texto:
        raise ValueError('Calendario: fecha y hora ISO requeridas')
    valor = datetime.fromisoformat(texto)
    if valor.tzinfo is not None:
        raise ValueError('Calendario: usar hora local uniforme sin offsets')
    return valor


def _intervalos(calendario, *, exigir_nivel=True):
    """Intervalos positivos, contiguos y sin superposición."""
    if not isinstance(calendario, list) or not calendario:
        raise ValueError('Calendario explícito requerido')
    salida = []
    for fila in calendario:
        if not isinstance(fila, dict) or (exigir_nivel and fila.get('nivel') not in ('TURNO', 'DIA', 'SEMANA', 'MES')):
            raise ValueError('Nivel de calendario inválido')
        a, b = _instante(fila['desde']), _instante(fila['hasta'])
        if a >= b or (salida and salida[-1][1] != a):
            raise ValueError('Calendario debe ser contiguo y creciente')
        salida.append((a, b))
    return salida


def _mes(a):
    return a.strftime('%Y-%m')


def _mes_siguiente(a):
    return a.replace(year=a.year + (a.month == 12), month=a.month % 12 + 1,
                     day=1, hour=0, minute=0, second=0, microsecond=0)


def cortar_por_mes(calendario):
    """Corta únicamente los períodos que cruzan frontera mensual C39."""
    salida = []
    for fila, (a, b) in zip(calendario, _intervalos(calendario)):
        while a < b:
            fin = min(b, _mes_siguiente(a))
            salida.append(dict(nivel=fila['nivel'], desde=a.isoformat(), hasta=fin.isoformat()))
            a = fin
    return salida


def _reparto(capacidad, asignada, meses, periodos):
    """Prueba de no duplicación: suma de horas asignadas <= libre_h por mes."""
    if not isinstance(asignada, dict) or set(asignada) != set(capacidad):
        raise ValueError('Desagregación debe declarar todos los recursos de C39')
    for recurso, serie in asignada.items():
        if not isinstance(serie, list) or len(serie) != len(meses):
            raise ValueError('Desagregación: dimensión incorrecta de ' + recurso)
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not isfinite(x) or x < 0 for x in serie):
            raise ValueError('Desagregación: horas inválidas en ' + recurso)
        for mes, limite in zip(periodos, capacidad[recurso]):
            if sum(v for m, v in zip(meses, serie) if m == mes) > limite + 1e-8:
                raise ValueError(f'Desagregación excede libre_h de {recurso}/{mes}')
    return deepcopy(asignada)


def desagregar_c39(capacidad, periodos, plan):
    """PLAN declara la asignación fina; C39 sigue siendo el techo mensual.

    No se inventa una capacidad por turno a partir de la capacidad práctica mensual.
    """
    datos = plan.get('desagregacion')
    if datos is None:
        return capacidad, periodos, None
    calendario = datos['calendario']
    intervalos = _intervalos(calendario)
    meses = [_mes(a) for a, b in intervalos]
    if any(_mes(b - timedelta(microseconds=1)) != mes for (_, b), mes in zip(intervalos, meses)):
        raise ValueError('Desagregación debe cortar los períodos en frontera mensual')
    if list(dict.fromkeys(meses)) != periodos:
        raise ValueError('Desagregación no coincide con los meses publicados elegidos')
    _verificar_vigencia(calendario, plan)
    return _reparto(capacidad, datos['capacidad'], meses, periodos), meses, deepcopy(calendario)


def _verificar_vigencia(calendario, plan):
    """Si PLAN declara horizonte vigente, la desagregación debe respetarlo."""
    hs = plan.get('parametros_vigencia', {})
    if 'horizonte' not in hs:
        return
    from .politicas_vigencia import resolver_politicas, periodos_horizonte
    p = resolver_politicas({'horizonte': hs['horizonte']}, plan['fecha_corte'])['horizonte']
    esperado = cortar_por_mes(periodos_horizonte(calendario[0]['desde'], calendario[-1]['hasta'], p))
    if _intervalos(esperado) != _intervalos(calendario) or [x['nivel'] for x in esperado] != [x['nivel'] for x in calendario]:
        raise ValueError('Desagregación incompatible con horizonte vigente')


def entrega_periodo(fecha, meses, calendario=None):
    """Una fecha compromiso es inclusiva; no trunca a fin del horizonte."""
    if calendario is None:
        mes = fecha[:7]
        return len(meses) if mes > meses[-1] else sum(p <= mes for p in meses) - 1
    limite = datetime.combine(date.fromisoformat(fecha) + timedelta(days=1), datetime.min.time())
    intervalos = _intervalos(calendario)
    if limite <= intervalos[0][0]:
        return -1
    return next((i for i, (_, fin) in enumerate(intervalos) if fin >= limite), len(intervalos))


def referencia_temporal(modelo):
    """Claves absolutas para comparar versiones con índices desplazados."""
    if modelo.get('calendario_horizonte'):
        periodos = [f'{a.isoformat()}/{b.isoformat()}' for a, b in _intervalos(modelo['calendario_horizonte'], exigir_nivel=False)]
    else:
        periodos = modelo.get('periodos_c39')
    slots = modelo.get('cercano', {}).get('fechas_slots')
    if slots is not None:
        fechas = [_instante(s) for s in slots]
        if len(fechas) != len(modelo['cercano']['periodos']) or fechas != sorted(set(fechas)):
            raise ValueError('Fechas de slots incompletas o duplicadas')
        slots = [s.isoformat() for s in fechas]
    if 'red_cercana' in modelo:
        slots = [a.isoformat() for a,b in _intervalos(modelo['red_cercana']['slots'], exigir_nivel=False)]
    return dict(periodos=periodos, slots=slots)


def remapear(indice, antes, ahora):
    """Remapea por fecha exacta; no conserva un índice si cambió su significado."""
    if antes is None and ahora is None:
        return indice
    if antes is None or ahora is None or not 0 <= indice < len(antes):
        return None
    valor = antes[indice]
    return ahora.index(valor) if ahora.count(valor) == 1 else None


def _limites_modelo(modelo):
    """Intervalos reales de los períodos de la corrida, sin inferir capacidad."""
    if modelo.get('calendario_horizonte'):
        return _intervalos(modelo['calendario_horizonte'], exigir_nivel=False)
    meses = modelo.get('periodos_c39')
    if meses is None:
        raise ValueError('Slots fechados requieren calendario agregado explícito')
    inicios = [datetime.fromisoformat(m + '-01T00:00:00') for m in meses]
    return [(a, _mes_siguiente(a)) for a in inicios]


def validar_slots_fechados(modelo):
    """Certifica la escala de slots declarada en PLAN, no la deduce de C39."""
    cercano = modelo.get('cercano', {})
    if 'fechas_slots' not in cercano and 'duracion_slot_h' not in cercano:
        return False
    fechas = referencia_temporal(modelo)['slots']
    horas = cercano.get('duracion_slot_h')
    if fechas is None or isinstance(horas, bool) or not isinstance(horas, (int, float)) or not isfinite(horas) or horas <= 0:
        raise ValueError('Slots fechados requieren duración positiva explícita')
    tiempos = [_instante(f) for f in fechas]
    delta = timedelta(hours=horas)
    if not delta or any(b != a + delta for a, b in zip(tiempos, tiempos[1:])):
        raise ValueError('Slots fechados discontinuos: declarar huecos como slots no disponibles')
    limites = _limites_modelo(modelo)
    if len(limites) != modelo['T']:
        raise ValueError('Calendario agregado no coincide con T')
    ps = cercano['periodos']
    for a, p in zip(tiempos, ps):
        if type(p) is not int or not 0 <= p < len(limites) or not (limites[p][0] <= a < a + delta <= limites[p][1]):
            raise ValueError('Slot no pertenece al período agregado declarado')
    _validar_horas_slots(modelo, cercano, horas)
    return True


def _validar_horas_slots(modelo, cercano, horas):
    """Comprueba unidades físicas, capacidad y duración redondeada de actividad."""
    ps = cercano['periodos']
    for r, slots in cercano['capacidad'].items():
        if r not in modelo.get('capacidad', {}) or len(slots) != len(ps):
            raise ValueError('Slots sin recurso/capacidad agregada')
        cap = modelo['capacidad'][r]
        cap = [cap] * modelo['T'] if isinstance(cap, (int, float)) else cap
        for p in set(ps):
            if sum(v for t, v in zip(ps, slots) if t == p) * horas > cap[p] + 1e-8:
                raise ValueError(f'Slots exceden horas libres de {r}/{p}')
    ordenes = {o['id']: o for o in modelo['ordenes']}
    for tarea in cercano['tareas']:
        o = ordenes[tarea['ot']]
        for r in tarea['recursos']:
            if tarea['duracion'] * horas + 1e-8 < o['cantidad'] * o['actividades'][tarea['actividad']][r]:
                raise ValueError('Duración de slots insuficiente para horas pendientes: ' + tarea['id'])


def validar_corte_operativo(modelo, corte):
    """Un plan real no emite slots anteriores a su día de corte.

    El saldo de apertura corresponde al corte; no se reconstruye historia
    desplazando los índices. Mes parcial permitido si slots futuros explícitos.
    """
    dia = date.fromisoformat(corte)
    if any(p < corte[:7] for p in modelo.get('periodos_c39', [])):
        raise ValueError('Período operativo anterior al corte')
    calendario = modelo.get('calendario_horizonte')
    if calendario and _intervalos(calendario)[0][0].date() < dia:
        raise ValueError('Calendario operativo anterior al corte')
    slots = modelo.get('cercano', {}).get('fechas_slots') or []
    if any(_instante(s).date() < dia for s in slots):
        raise ValueError('Slot operativo anterior al corte')

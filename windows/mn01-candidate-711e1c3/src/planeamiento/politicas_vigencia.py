"""Valores con vigencia de TITULAR, NIVEL-PROGRAMACIÓN y PARÁMETRO-CAJA.
Los valores iniciales se materializan en PLAN; no son límites del motor.
"""
from calendar import monthrange
from copy import deepcopy
from datetime import date, datetime, timedelta
from math import isfinite
from .parametros import cambiar, vigente, validar


def parametros_arranque(desde, *, horas_turno):
    """Crea historial inicial editable; la duración de turno la declara la empresa."""
    valores = {
        'horizonte': dict(horas_cercano=48, dias_diario=14, meses_semanal=3,
                         horas_turno=horas_turno),
        'arrastre': dict(sistema='A', fraccion=1.0, anos=4),
        'tasa_van': dict(modo='CPPC', tasa_usuario=None),
        'modo_confirmacion': dict(modo='SIEMPRE'),
    }
    for nombre, valor in valores.items():
        validar_valor(nombre, valor)
    return {nombre: cambiar([], valor, desde) for nombre, valor in valores.items()}


def _positivo(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) and v > 0


def validar_valor(nombre, v):
    """Rechaza políticas inválidas, sin adivinar valores faltantes."""
    if not isinstance(v, dict):
        raise ValueError(f'{nombre}: se requiere objeto')
    if nombre == 'horizonte':
        if not all(_positivo(v.get(k)) for k in ('horas_cercano', 'horas_turno', 'dias_diario', 'meses_semanal')):
            raise ValueError('horizonte: límites positivos requeridos')
        if type(v['dias_diario']) is not int or type(v['meses_semanal']) is not int:
            raise ValueError('horizonte: días y meses enteros')
        if timedelta(hours=v['horas_turno']) <= timedelta(0):
            raise ValueError('duración de turno menor a la resolución del calendario')
        if v['horas_turno'] > v['horas_cercano'] or v['horas_cercano'] > 24 * v['dias_diario']:
            raise ValueError('horizonte: ventanas desordenadas')
    elif nombre == 'arrastre':
        sistema = v.get('sistema')
        fraccion = v.get('fraccion')
        anos = v.get('anos')
        if sistema not in ('A', 'B', 'SIN') or isinstance(fraccion, bool) or not isinstance(fraccion, (int, float)) or not 0 <= fraccion <= 1:
            raise ValueError('arrastre: régimen o fracción inválida')
        if anos is not None and (type(anos) is not int or anos < 1):
            raise ValueError('arrastre: vencimiento inválido')
        if sistema == 'SIN' and fraccion != 0:
            raise ValueError('arrastre SIN: fracción debe ser cero')
    elif nombre == 'tasa_van':
        tasa = v.get('tasa_usuario')
        if v.get('modo') != 'CPPC' or (tasa is not None and (isinstance(tasa, bool) or not isinstance(tasa, (int, float)) or not isfinite(tasa) or tasa <= -1)):
            raise ValueError('tasa VAN inválida')
    elif nombre == 'restricciones_capacidad':
        # Techo físico mensual total, no una tarifa ni capacidad adicional.
        from .c39 import _periodo, _num, _texto
        if set(v) != {'filas'} or not isinstance(v['filas'], list):
            raise ValueError('restricciones_capacidad: filas explícitas requeridas')
        vistos = set()
        for r in v['filas']:
            if not isinstance(r, dict) or set(r) != {'actividad','recurso','periodo','limite_h','ejecutadas_h','fuente'}:
                raise ValueError('Restricción de capacidad incompleta')
            clave = (_texto(r['actividad'],'actividad'), _texto(r['recurso'],'recurso'), _periodo(r['periodo']))
            if clave in vistos:
                raise ValueError('Restricción de capacidad duplicada')
            vistos.add(clave)
            _texto(r['fuente'],'fuente restricción')
            _num(r['limite_h'],'límite de horas')
            _num(r['ejecutadas_h'],'horas ejecutadas')
    elif nombre == 'modo_confirmacion':
        modo = v.get('modo')
        if modo not in ('SIEMPRE', 'AUTO_SI_CAMBIOS_MENORES_A', 'AUTO'):
            raise ValueError('modo K4 inválido')
        if modo != 'SIEMPRE' and not (isinstance(v.get('autorizado_por'), str) and v['autorizado_por'].strip()):
            raise ValueError('K4 automático requiere autorización escrita identificada')
        _validar_tipos_autorizados(v)
        if modo == 'AUTO_SI_CAMBIOS_MENORES_A' and (type(v.get('n')) is not int or v['n'] < 1):
            raise ValueError('K4: n entero positivo requerido')
    else:
        raise ValueError('parámetro no reconocido: ' + nombre)
    return deepcopy(v)


def _validar_tipos_autorizados(v):
    """No autorizar tipos implícitos, vacíos ni duplicados."""
    tipos = v.get('tipos_evento_autorizados', [])
    if not isinstance(tipos, list) or any(not isinstance(t, str) or not t.strip() for t in tipos) or len(set(tipos)) != len(tipos):
        raise ValueError('K4: tipos de evento autorizados inválidos')


def resolver_politicas(historiales, fecha):
    """Valida todas las vigencias y selecciona la foto de parámetros al corte."""
    if not isinstance(historiales, dict):
        raise ValueError('historiales de parámetros inválidos')
    out = {}
    for nombre, historia in historiales.items():
        for h in validar(historia):
            validar_valor(nombre, h['valor'])
        out[nombre] = validar_valor(nombre, vigente(historia, fecha))
    return out


def politica_arrastre(sistema='A', politica=None):
    """Compatibilidad de datos históricos A/B/SIN; política vigente tiene precedencia."""
    if politica is None:
        iniciales = {'A': (1.0, 4), 'B': (0.5, None), 'SIN': (0.0, None)}
        if sistema not in iniciales:
            raise ValueError('régimen inválido')
        fraccion, anos = iniciales[sistema]
        politica = dict(sistema=sistema, fraccion=fraccion, anos=anos)
    return validar_valor('arrastre', politica)


def _meses(fecha, n):
    mes = fecha.year * 12 + fecha.month - 1 + n
    ano, mes = divmod(mes, 12)
    return fecha.replace(year=ano, month=mes + 1, day=min(fecha.day, monthrange(ano, mes + 1)[1]))


def periodos_horizonte(inicio, fin, politica):
    """Intervalos contiguos [inicio, fin), sin extrapolar capacidades entre unidades."""
    p = validar_valor('horizonte', politica)
    a = datetime.fromisoformat(inicio) if isinstance(inicio, str) else inicio
    b = datetime.fromisoformat(fin) if isinstance(fin, str) else fin
    if not isinstance(a, datetime) or not isinstance(b, datetime) or a >= b:
        raise ValueError('horizonte: fechas inválidas')
    cercano = a + timedelta(hours=p['horas_cercano'])
    diario = a + timedelta(days=p['dias_diario'])
    semanal = _meses(a, p['meses_semanal'])
    if diario > semanal:
        raise ValueError('horizonte: límite diario posterior al semanal')
    out = []
    cursor = a
    while cursor < b:
        if cursor < cercano:
            unidad, siguiente = 'TURNO', min(cercano, cursor + timedelta(hours=p['horas_turno']))
        elif cursor < diario:
            unidad, siguiente = 'DIA', min(diario, cursor + timedelta(days=1))
        elif cursor < semanal:
            unidad, siguiente = 'SEMANA', min(semanal, cursor + timedelta(weeks=1))
        else:
            unidad, siguiente = 'MES', _meses(cursor, 1)
        siguiente = min(siguiente, b)
        out.append(dict(nivel=unidad, desde=cursor.isoformat(), hasta=siguiente.isoformat()))
        cursor = siguiente
    return out


def preparar_modelo(modelo):
    """Resuelve parámetros de PLAN al corte, conservando la historia de entrada."""
    d = deepcopy(modelo)
    if 'parametros_vigencia' not in d:
        return d
    ps = resolver_politicas(d['parametros_vigencia'], d['fecha_corte'])
    d['politicas_resueltas'] = ps
    if 'restricciones_capacidad' in ps and d.get('restricciones_capacidad_aplicadas') != ps['restricciones_capacidad']:
        raise ValueError('Restricciones de capacidad requieren reconstruir desde C39 y PLAN al corte')
    if 'arrastre' in ps:
        d['arrastre'] = ps['arrastre']['sistema']
        d['politica_arrastre'] = ps['arrastre']
    limites = {'inicio_horizonte', 'fin_horizonte'} & d.keys()
    if 'horizonte' in ps and limites and len(limites) != 2:
        raise ValueError('horizonte: inicio y fin deben declararse juntos')
    if 'horizonte' in ps and len(limites) == 2:
        calendario = periodos_horizonte(d['inicio_horizonte'], d['fin_horizonte'], ps['horizonte'])
        if len(calendario) != d['T']:
            raise ValueError('horizonte vigente no coincide con series; recargar capacidad, demanda y flujos sin extrapolar')
        d['calendario_horizonte'] = calendario
    return d

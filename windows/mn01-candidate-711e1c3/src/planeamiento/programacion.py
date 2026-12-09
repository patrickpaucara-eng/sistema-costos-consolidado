"""N9: construcción de programación discreta, autónoma o integrada al MILP agregado.
La integración respeta B1: todas las actividades de la OT dentro de su período agregado.
No presume disponibilidad intraperíodo de materiales ni caja; se certifican por período.
"""
from .optimizador import Modelo, sumar, total, term
from math import isfinite
from time import monotonic

def _validar_taller(tareas, capacidad):
    """Comprueba calendario, identidad y grafo de precedencias antes de crear variables."""
    if not capacidad:
        raise ValueError('capacidad de slots vacía')
    horizonte = len(next(iter(capacidad.values())))
    if not horizonte or any((len(a) != horizonte or any((k not in (0,
        1) for k in a)) for a in capacidad.values())):
        raise ValueError('capacidad de slot inválida')
    ids = {t['id'] for t in tareas}
    dur = {t['id']: t['duracion'] for t in tareas}
    if len(ids) != len(tareas) or any((not isinstance(i, str) or not i for i in ids)):
        raise ValueError('tarea duplicada o inválida')
    # Validar precedencias incluso cuando no existen ventanas factibles.
    deps = {t['id']: set(t.get('predecesoras', [])) for t in tareas}
    if any((ds - ids for ds in deps.values())):
        raise ValueError('predecesora desconocida')
    pendientes = {i: ds.copy() for i, ds in deps.items()}
    while pendientes:
        listos = {i for i, ds in pendientes.items() if not ds}
        if not listos:
            raise ValueError('precedencia cíclica')
        pendientes = {i: ds - listos for i, ds in pendientes.items() if i not in listos}
    return horizonte, deps


def _restricciones_taller(m, tareas, capacidad, ocupa, deps, z, fins, starts):
    """Impone ocupación y precedencia sobre variables ya creadas."""
    for (r, s), co in ocupa.items():
        m.restr(co, u=capacidad[r][s])
    por_id = {t['id']: t for t in tareas}
    for i, ds in deps.items():
        for prev in ds:
            if z is not None and por_id[i]['ot'] != por_id[prev]['ot']:
                raise ValueError('precedencia entre OT no soportada en horizonte integrado')
            m.restr(sumar(fins[prev], {j: -v for j, v in starts[i].items()}), u=0)


def _construir(m, tareas, capacidad, *, periodos=None, z=None):
    """Construye asignaciones, ocupación y precedencias de los slots."""
    horizonte, deps = _validar_taller(tareas, capacidad)
    op = {}
    starts = {}
    fins = {}
    costo = {}
    cambio = {}
    ocupa = {}
    por_periodo = {}
    for t in tareas:
        i, d, cs, rs, a, b = _validar_tarea(t, horizonte, capacidad, starts, fins)
        _opciones_tarea(m, t, rs, a, b, d, capacidad, periodos, op, i, cs, starts, fins, costo, cambio, ocupa, por_periodo)
        _elegir_posicion(m, z, cs, t, periodos, i, por_periodo)
    _restricciones_taller(m, tareas, capacidad, ocupa, deps, z, fins, starts)
    return dict(op=op, cambio=cambio, fin=costo)

def validar_ruta_cercana(cercano, T, ordenes=None):
    """Valida la ruta explícita de PLAN sin resolver ni emitir instrucciones."""
    ps, cap, ts = cercano['periodos'], cercano['capacidad'], cercano['tareas']
    if not cap or len(ps) != len(next(iter(cap.values()))) or not ps or any(type(p) is not int or not 0 <= p < T for p in ps) or ps != sorted(ps):
        raise ValueError('mapeo slots/períodos inválido')
    horizonte, deps = _validar_taller(ts, cap)
    for t in ts:
        _validar_tarea(t, horizonte, cap, {}, {})
    if ordenes is not None:
        por_ot = {o['id']: o for o in ordenes}
        esperadas = {(o['id'], a) for o in ordenes for a in o.get('actividades', {})}
        recibidas = {(t['ot'], t['actividad']) for t in ts}
        if esperadas != recibidas or len(ts) != len(recibidas):
            raise ValueError('cada actividad agregada requiere exactamente una tarea fina')
        por_id = {t['id']: t for t in ts}
        for t in ts:
            if set(t['recursos']) - set(por_ot[t['ot']]['actividades'][t['actividad']]):
                raise ValueError('recurso fino no autorizado en receta A')
            if any(por_id[i]['ot'] != t['ot'] for i in deps[t['id']]):
                raise ValueError('precedencia entre OT no soportada en horizonte integrado')
    return deps


def agregar_cercano(m, cercano, z, T, *, asignacion=None, ordenes=None):
    """Vincula las tareas finas a las asignaciones del modelo agregado."""
    validar_ruta_cercana(cercano, T, ordenes)
    ps, cap, ts = cercano['periodos'], cercano['capacidad'], cercano['tareas']
    f = _construir(m, ts, cap, periodos=ps, z=z)
    if asignacion is not None:
        for t in ts:
            ot, a = (t['ot'], t['actividad'])
            i = t['id']
            for p in set(ps):
                for r in t['recursos']:
                    if (ot, a, r, p) not in asignacion:
                        raise ValueError('recurso fino no autorizado en receta A')
                for (oo, aa, r, pp), j in asignacion.items():
                    if (oo, aa, pp) == (ot, a, p):
                        co = {k: 1 for (ii, rr, s),
                            k in f['op'].items() if ii == i and rr == r and (ps[s] == p)}
                        m.restr(sumar(co, term(j, -1)), 0, 0)
    return f

def programar(tareas, capacidad, *, backend='pulp', tiempo=10):
    """Minimiza cambios comunicados y después tiempos de terminación."""
    if not isfinite(tiempo) or tiempo <= 0:
        raise ValueError('tiempo inválido')
    fin = monotonic() + tiempo
    m = Modelo()
    f = _construir(m, tareas, capacidad)
    restante = fin - monotonic()
    if restante <= 0:
        return dict(estado='Límite')
    estado, x = m.resolver(f['cambio'], backend, restante)
    if x is None:
        return dict(estado=estado)
    n = round(total(f['cambio'], x))
    m.restr(f['cambio'], n, n)
    restante = fin - monotonic()
    if restante <= 0:
        return dict(estado='Límite')
    estado, x = m.resolver(f['fin'], backend, restante)
    if x is None:
        return dict(estado=estado)
    return dict(estado=estado,
        programacion=[dict(id=i, recurso=r, inicio=s) for (i, r, s), j in f['op'].items() if x[j] > 0.5],
        cambios=n, pendiente='confirmación K4; no emisión automática')


def _validar_tarea(t, horizonte, capacidad, starts, fins):
    """Valida una actividad y su dominio temporal."""
    i = t['id']
    d = t['duracion']
    starts[i] = {}
    fins[i] = {}
    cs = {}
    if type(d) is not int or d < 1:
        raise ValueError('duración inválida')
    rs = t['recursos']
    a = t.get('inicio_min', 0)
    b = t.get('fin_max', horizonte)
    if not rs or len(set(rs)) != len(rs) or set(rs) - set(capacidad):
        raise ValueError('recursos de tarea inválidos')
    if type(a) is not int or type(b) is not int or (not 0 <= a <= b <= horizonte):
        raise ValueError('ventana de tarea inválida')
    if 'comunicado' in t:
        cr, cs0 = t['comunicado']
        if cr not in rs or type(cs0) is not int or (not 0 <= cs0 < horizonte):
            raise ValueError('comunicación inválida')
    if t.get('en_curso') and 'comunicado' not in t:
        raise ValueError('operación iniciada sin posición comunicada')
    return i, d, cs, rs, a, b


def _opciones_tarea(m, t, rs, a, b, d, capacidad, periodos, op, i, cs, starts, fins, costo, cambio, ocupa, por_periodo):
    """Declara las posiciones factibles y su ocupación."""
    for r in rs:
        for s in range(a, b - d + 1):
            if not all(capacidad[r][s:s + d]):
                continue
            if t.get('en_curso') and list(t['comunicado']) != [r, s]:
                continue
            if periodos is not None and periodos[s] != periodos[s + d - 1]:
                continue
            j = op[i, r, s] = m.var(f'fino:{i}:{r}:{s}', 0, 1, True)
            cs[j] = 1
            starts[i][j] = s
            fins[i][j] = s + d
            costo[j] = s + d
            cambio[j] = int('comunicado' in t and list(t['comunicado']) != [r, s])
            for slot in range(s, s + d):
                ocupa.setdefault((r, slot), {})[j] = 1
            if periodos is not None:
                por_periodo.setdefault((i, periodos[s]), {})[j] = 1


def _elegir_posicion(m, z, cs, t, periodos, i, por_periodo):
    """Vincula las posiciones finas con la elección agregada."""
    if z is None:
        m.restr(cs, 1, 1)
    else:
        # Tareas de OTs fuera del horizonte cercano no se programan finamente.
        # Si la OT se elige en período cubierto, todas sus actividades son obligatorias.
        ot = t['ot']
        ps = set(periodos)
        if any(((ot, p) not in z for p in ps)):
            raise ValueError('OT fina sin OT agregada')
        for p in ps:
            m.restr(sumar(por_periodo.get((i, p), {}), term(z[ot, p], -1)), 0, 0)
        if t.get('en_curso'):
            m.restr(cs, 1, 1)

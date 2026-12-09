"""N0: vista de CUENTA-PARTIDA + CAJA-PROGRAMADA (PRES V3).
No es una entidad persistente. No calcula costos ni inventario.
Cada fila pertenece a una sola base de control y a una versión.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from .especificacion import CLASES, LINEA_TICKET
ESTADOS = ('programado', 'comprometido', 'ejecutado')
BASES = ('DEVENGADO', 'CAJA')
SIGNOS = dict.fromkeys(CLASES, -1)
SIGNOS.update(INGRESO=1, COBRANZA=1, FINANCIAMIENTO=1, APORTE=1)
CATALOGO = {'Presupuesto operativo': ('DEVENGADO', ('INGRESO', 'EGRESO-ORDINARIO', 'EGRESO-DISCRECIONAL'),
    ('centro', 'periodo')), 'Presupuesto de efectivo': ('CAJA', None, ('periodo',)),
    'Presupuesto de inversiones': ('DEVENGADO', ('INVERSION',), ('recurso', 'periodo')),
    'Presupuesto financiero': ('CAJA', ('FINANCIAMIENTO', 'INTERES', 'APORTE', 'DIVIDENDO', 'IMPUESTO'),
    ('recurso', 'periodo'))}

class LineaInvalida(ValueError):
    pass

def monto(v):
    """Valida y convierte un importe a Decimal."""
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)):
        raise LineaInvalida('monto debe ser numérico')
    try:
        d = Decimal(str(v))
    except InvalidOperation as e:
        raise LineaInvalida('monto inválido') from e
    if not d.is_finite() or d < 0:
        raise LineaInvalida('monto debe ser finito y >= 0')
    return d

def validar(l):
    """Comprueba los campos y relojes de una línea PRES."""
    for k in LINEA_TICKET:
        if k not in l:
            raise LineaInvalida(f'falta {k}')
    for k in ('ticket', 'version_plan', 'concepto', 'centro', 'periodo', 'recurso'):
        if not isinstance(l[k], str) or not l[k].strip():
            raise LineaInvalida(f'{k} obligatorio')
    if l['base_control'] not in BASES:
        raise LineaInvalida('base_control inválida')
    if l['monetario'] not in ('S', 'N'):
        raise LineaInvalida('monetario debe ser S o N')
    if l['clase'] not in CLASES:
        raise LineaInvalida('clase fuera de PRES')
    if l['estado'] not in ESTADOS:
        raise LineaInvalida('estado inválido')
    monto(l['monto'])
    base = l['base_control']
    activa = 'fecha_devengo' if base == 'DEVENGADO' else 'fecha_caja'
    otra = 'fecha_caja' if base == 'DEVENGADO' else 'fecha_devengo'
    f = l[activa]
    try:
        if not isinstance(f, str) or date.fromisoformat(f).isoformat() != f:
            raise ValueError()
    except ValueError as e:
        raise LineaInvalida(f'{activa} debe ser AAAA-MM-DD') from e
    if l[otra] is not None:
        raise LineaInvalida('la vista no mezcla relojes: use una fila por base')
    if base == 'CAJA' and l['monetario'] == 'N':
        raise LineaInvalida('concepto no monetario no mueve caja')
    if l.get('sentido') is not None and (l['clase'] not in ('FINANCIAMIENTO',
        'APORTE') or l['sentido'] not in ('entrada', 'salida')):
        raise LineaInvalida('sentido solo permitido en financiamiento/aporte')
    return l

def signo(l):
    """Determina el signo de una línea de síntesis."""
    return {'entrada': 1, 'salida': -1}.get(l.get('sentido'), SIGNOS[l['clase']])

def _seleccion(lineas, version):
    """Valida y selecciona las líneas de una versión."""
    ls = list(map(validar, lineas))
    versiones = {l['version_plan'] for l in ls}
    if version is None and len(versiones) > 1:
        raise LineaInvalida('seleccione una versión del plan')
    if version is not None:
        if versiones and version not in versiones:
            raise LineaInvalida('versión no encontrada')
        ls = [l for l in ls if l['version_plan'] == version]
    conceptos = {}
    for l in ls:
        firma = (l['base_control'], l['monetario'], l['clase'])
        clave = (l['version_plan'], l['concepto'])
        if clave in conceptos and conceptos[clave] != firma:
            raise LineaInvalida('un concepto tiene una sola base, clase y condición monetaria por versión')
        conceptos[clave] = firma
    return ls

def sintetizar(lineas, nombre, catalogo=CATALOGO, *, version=None):
    """Agrupa las líneas de una sola base según el catálogo."""
    base, clases, grupo = catalogo[nombre]
    if base not in BASES:
        raise LineaInvalida('una síntesis usa una sola base')
    if clases is not None and (not set(clases) <= set(CLASES)):
        raise LineaInvalida('clase de consulta inválida')
    out = defaultdict(Decimal)
    for l in _seleccion(lineas, version):
        if l['base_control'] != base or (clases is not None and l['clase'] not in clases):
            continue
        out[tuple((l[g] for g in grupo))] += signo(l) * monto(l['monto'])
    return dict(sorted(out.items()))

def control_ejecucion(lineas, asignado, *, base, version=None):
    """Asignado por (concepto, centro, periodo); una sola base por consulta."""
    if base not in BASES:
        raise LineaInvalida('base inválida')
    uso = defaultdict(lambda: dict(comprometido=Decimal(0), ejecutado=Decimal(0)))
    for l in _seleccion(lineas, version):
        if l['base_control'] == base and l['estado'] != 'programado':
            uso[l['concepto'], l['centro'], l['periodo']][l['estado']] += monto(l['monto'])
    out = {}
    for k in sorted(set(asignado) | set(uso)):
        a = monto(asignado.get(k, 0))
        c = uso[k]['comprometido']
        e = uso[k]['ejecutado']
        out[k] = dict(asignado=a, comprometido=c, ejecutado=e, disponible=a - c - e)
    return out

def autorizar_compromiso(partida, importe):
    """Control previo, sin persistencia ni efectos secundarios."""
    if monto(importe) > partida['disponible']:
        raise LineaInvalida('disponible insuficiente')
    return True

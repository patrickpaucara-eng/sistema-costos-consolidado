"""N2: adaptador PLAN.xlsx del caso Marbell, con campos explícitos y catálogo PT21.
openpyxl es la dependencia del sistema pedida por LEEME. No ejecuta fórmulas de Excel.
"""
from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from .marbell import DATOS
from .sintesis import CATALOGO
from .especificacion import CLASES, LINEA_TICKET
from math import isfinite

# Cada hoja contiene una tabla de clave y valor; se conserva el tipo y el camino de dato.
def _flatten(obj, path=()):
    """Convierte los parámetros del caso a filas de intercambio."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _flatten(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _flatten(v, path + (i,))
    else:
        yield (path, obj)

def _hoja(k):
    """Crea y formatea una hoja."""
    if k == 'apertura':
        return 'APERTURA'
    if k == 'ventas':
        return 'PREVISION'
    if k in ('receta', 'hh', 'precio_mp', 'mod_hh', 'precio_venta', 'cif_fijo', 'cif_variable', 'hh_base',
        'tasa_cif_replica', 'tasa_cif_variable', 'cif_detalle'):
        return 'DATOS_A_REPLICA'
    if k.startswith(('mp_', 'pt_')) or k == 'ratio_pt':
        return 'INVENTARIOS_UNIDADES'
    return 'POLITICAS'

def escribir(ruta, d=DATOS):
    """Genera la plantilla Excel del caso."""
    import json
    w = Workbook()
    w.remove(w.active)
    for name in ('APERTURA', 'PREVISION', 'DATOS_A_REPLICA', 'INVENTARIOS_UNIDADES', 'POLITICAS'):
        s = w.create_sheet(name)
        s.append(['Ruta de dato (JSON)', 'Valor', 'Origen / condición'])
    for p, v in _flatten(d):
        s = w[_hoja(p[0])]
        s.append([json.dumps(p, ensure_ascii=False), v,
            'Marbell cuadros 1–7/13/15; réplica, no política por defecto'])
    s = w.create_sheet('SINTESIS')
    s.append(['Nombre', 'Base', 'Clases (vacío=todas)', 'Agrupación'])
    for k, (b, c, g) in CATALOGO.items():
        s.append([k, b, ','.join(c or ()), ','.join(g)])
    for s in w:
        s.freeze_panes = 'B2'
        s.auto_filter.ref = s.dimensions
        for c in s[1]:
            c.fill = PatternFill('solid', fgColor='17365D')
            c.font = Font(color='FFFFFF', bold=True)
        for col, width in [('A', 45), ('B', 19), ('C', 65), ('D', 25)]:
            s.column_dimensions[col].width = width
        for cell in list(s.columns)[1][1:]:
            cell.font = Font(color='005BBB')
    w.save(ruta)

def leer(ruta):
    """Lee la plantilla y reconstruye los datos del caso."""
    import json
    from copy import deepcopy
    w = load_workbook(ruta, data_only=False, read_only=True)
    d = deepcopy(DATOS)
    esperadas = dict(_flatten(DATOS))
    vistas = set()
    try:
        for name in ('APERTURA', 'PREVISION', 'DATOS_A_REPLICA', 'INVENTARIOS_UNIDADES', 'POLITICAS'):
            for p, v, *_ in w[name].iter_rows(min_row=2, values_only=True):
                path = tuple(json.loads(p))
                if path not in esperadas or path in vistas or _hoja(path[0]) != name:
                    raise ValueError('ruta inesperada/duplicada')
                if isinstance(v, bool) or not isinstance(v, (float, int)) or (not isfinite(v)) or (v < 0):
                    raise ValueError(f'valor no numérico o negativo: {path}')
                if isinstance(esperadas[path], int) and v != int(v):
                    raise ValueError(f'valor entero requerido: {path}')
                nodo = d
                for k in path[:-1]:
                    nodo = nodo[k]
                nodo[path[-1]] = v
                vistas.add(path)
        if vistas != set(esperadas):
            raise ValueError('faltan datos de entrada')
        catalogo = {}
        for n, b, c, g in w['SINTESIS'].iter_rows(min_row=2, values_only=True):
            if not n or n in catalogo or b not in ('DEVENGADO', 'CAJA') or (not g):
                raise ValueError('síntesis inválida')
            clases = tuple(c.split(',')) if c else None
            grupo = tuple(g.split(','))
            if clases is not None and (len(set(clases)) != len(clases) or not set(clases) <= set(CLASES)) or len(set(grupo)) != len(grupo) or (not set(grupo) <= set(LINEA_TICKET)):
                raise ValueError('catálogo con clase/agrupación desconocida')
            catalogo[n] = (b, clases, grupo)
        return (d, catalogo)
    finally:
        w.close()

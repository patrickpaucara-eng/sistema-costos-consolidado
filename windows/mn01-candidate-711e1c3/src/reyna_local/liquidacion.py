"""Liquidación explicable de bolsas: no cambia REAL, inventarios ni PLAN.
Entrada explícita por centro/actividad; importes no clasificados no se inventan.
"""
import csv
from decimal import Decimal as D, ROUND_HALF_UP
from io import StringIO
from .absorcion import _importe

CENT = D('.01')
CAMPOS = ('empresa', 'periodo', 'centro', 'actividad', 'fuente', 'politica',
          'total', 'fijo_cif', 'variable_productivo', 'pendiente_naturaleza',
          'mixto', 'uso_est', 'normal_est', 'trabajo_H', 'fuente_normal')
MONTOS = ('total', 'fijo_cif', 'variable_productivo', 'pendiente_naturaleza', 'mixto')
SALIDAS = ('fijo_absorbido', 'variable_absorbido', 'gasto_sin_actividad',
           'fijo_no_absorbido', 'pendiente', 'diferencia')


def _moneda(v, campo):
    n = _importe(v, campo)
    if n != n.quantize(CENT):
        raise ValueError(f'{campo}: use importes al céntimo')
    return n


def _validar(fila):
    if set(fila) != set(CAMPOS):
        raise ValueError('Columnas de liquidación incorrectas')
    for k in CAMPOS[:6]:
        if not isinstance(fila[k], str) or not fila[k].strip():
            raise ValueError(f'Falta {k}')
    if fila['politica'] not in ('SUPUESTO', 'DECLARADA'):
        raise ValueError('Política: SUPUESTO o DECLARADA (no certificada)')
    v = {k: _moneda(fila[k], k) for k in MONTOS}
    if v['total'] != sum(v[k] for k in MONTOS[1:]):
        raise ValueError('La clasificación no conserva el total')
    u = _importe(fila['uso_est'], 'uso estándar')
    h = _importe(fila['trabajo_H'], 'trabajo H')
    n = None if fila['normal_est'] in ('', None) else _importe(fila['normal_est'], 'normal')
    if bool(u) != bool(h):
        raise ValueError('Inconsistencia entre actividad estándar y trabajo H')
    if n and not str(fila['fuente_normal'] or '').strip():
        raise ValueError('Falta fuente de capacidad normal')
    return v, u, h, n


def liquidar(fila):
    v, u, h, n = _validar(fila)
    f, var = v['fijo_cif'], v['variable_productivo']
    den = max(u, n or D(0))
    a = (f*u/den).quantize(CENT, rounding=ROUND_HALF_UP) if u and n else D(0)
    no = f-a if n or not h else D(0)
    gasto = var if not h else D(0)
    va = var-gasto
    # Sin trabajo: se segrega también lo no clasificado, sin imputar inventario.
    otro = v['pendiente_naturaleza']+v['mixto']
    gasto += otro if not h else D(0)
    pendiente = (otro if h else D(0)) + (f if h and not n else D(0))
    out = dict(fijo_absorbido=a, variable_absorbido=va, gasto_sin_actividad=gasto,
               fijo_no_absorbido=no, pendiente=pendiente)
    diferencia = v['total']-sum(out.values())
    return dict(fila, **v, **out, diferencia=diferencia, denominador=den,
                tasa_fija=(f/den if n and den else None),
                estado='PARCIAL' if pendiente else 'CONDICIONADO',
                formula='fijo CIF x uso estándar / max(normal; uso); residuo al gasto')


def leer_csv(texto):
    if not isinstance(texto, str):
        raise ValueError('Adjunte CSV UTF-8')
    r = csv.DictReader(StringIO(texto.lstrip('\ufeff')))
    if tuple(r.fieldnames or ()) != CAMPOS:
        raise ValueError('Use la plantilla de liquidación sin cambiar columnas')
    filas = list(r)
    if not filas or len(filas) > 3000:
        raise ValueError('Se requieren entre 1 y 3000 bolsas')
    return filas


def lote(filas):
    vistos, resultados = set(), []
    for fila in filas:
        r = liquidar(fila)
        clave = tuple(r[k] for k in CAMPOS[:4])
        if clave in vistos:
            raise ValueError('Bolsa duplicada por empresa, periodo, centro y actividad')
        vistos.add(clave)
        resultados.append(r)
    if not resultados:
        raise ValueError('Sin bolsas')
    return resultados


def _seguro(v):
    if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')):
        return "'"+v
    return v


def exportar_csv(filas):
    s = StringIO(newline='')
    campos = (*CAMPOS, 'denominador', 'tasa_fija', *SALIDAS, 'estado', 'formula')
    w = csv.DictWriter(s, fieldnames=campos)
    w.writeheader()
    for fila in filas:
        w.writerow({k: _seguro(fila[k]) for k in campos})
    return '\ufeff'+s.getvalue()


def plantilla():
    s = StringIO(newline='')
    w = csv.writer(s)
    w.writerow(CAMPOS)
    w.writerow(('EJEMPLO', '2025-06', 'C1', 'A1', 'Ejemplo no real', 'SUPUESTO',
                1300, 800, 300, 100, 100, 60, 100, 60, 'Estudio supuesto'))
    return '\ufeff'+s.getvalue()

BASE_CAMPOS = (*CAMPOS[:4], 'objeto', 'base_H', 'fuente_base')
MATRIZ_CAMPOS = (*BASE_CAMPOS, 'politica', 'fuente_bolsa', 'denominador_H',
                 'peso', 'fijo_bolsa', 'variable_bolsa', 'fijo_asignado',
                 'variable_asignado', 'total_asignado')


def plantilla_bases():
    s = StringIO(newline='')
    w = csv.writer(s)
    w.writerow(BASE_CAMPOS)
    w.writerow(('EJEMPLO', '2025-06', 'C1', 'A1', 'OT1', 20, 'Parte supuesto'))
    w.writerow(('EJEMPLO', '2025-06', 'C1', 'A1', 'OT2', 40, 'Parte supuesto'))
    return '\ufeff'+s.getvalue()


def leer_bases(texto):
    if not isinstance(texto, str):
        raise ValueError('Adjunte CSV de bases por objeto')
    r = csv.DictReader(StringIO(texto.lstrip('\ufeff')))
    if tuple(r.fieldnames or ()) != BASE_CAMPOS:
        raise ValueError('Use la plantilla de bases por objeto')
    filas = list(r)
    if len(filas) > 12000:
        raise ValueError('Máximo 12000 bases por archivo')
    return filas


def _repartir_centimos(importe, bases):
    from fractions import Fraction
    den = sum((Fraction(v) for _, v in bases), Fraction(0))
    if not den:
        raise ValueError('No hay base positiva para repartir')
    cent = int(importe/CENT)
    cuotas = [(k, Fraction(cent)*Fraction(v)/den) for k, v in bases]
    enteros = {k: int(v) for k, v in cuotas}
    resto = cent-sum(enteros.values())
    orden = sorted(cuotas, key=lambda x: (-(x[1]-int(x[1])), x[0]))
    for k, _ in orden[:resto]:
        enteros[k] += 1
    return {k: D(v)*CENT for k, v in enteros.items()}


def matriz_objetos(bolsas, bases):
    grupos, vistas, vistos = {}, [], set()
    origenes = {tuple(b[k] for k in CAMPOS[:4]): b for b in bolsas}
    for f in bases:
        if set(f) != set(BASE_CAMPOS) or any(not isinstance(f[k],str) or not f[k].strip() for k in BASE_CAMPOS):
            raise ValueError('Base incompleta')
        clave = tuple(f[k] for k in BASE_CAMPOS[:4])
        idobj = (*clave, f['objeto'])
        if clave not in origenes or idobj in vistos:
            raise ValueError('Base de bolsa inexistente o objeto duplicado')
        vistos.add(idobj)
        h = _importe(f['base_H'], 'base H')
        grupos.setdefault(clave, []).append((f, h))
    for clave, b in origenes.items():
        items = grupos.get(clave, [])
        if sum((h for _, h in items), D(0)) != D(str(b['trabajo_H'])):
            raise ValueError('Bases H por objeto no concilian con trabajo H de la bolsa: '+str(clave))
        if not b['trabajo_H'] or not items or not sum(h for _,h in items):
            continue
        den = sum(h for _,h in items)
        pares = [(f['objeto'],h) for f,h in items]
        fijo = _repartir_centimos(b['fijo_absorbido'], pares)
        var = _repartir_centimos(b['variable_absorbido'], pares)
        for f,h in items:
            k = f['objeto']
            vistas.append(dict(f, politica=b['politica'], fuente_bolsa=b['fuente'],
                denominador_H=den, peso=h/den, fijo_bolsa=b['fijo_absorbido'],
                variable_bolsa=b['variable_absorbido'], fijo_asignado=fijo[k],
                variable_asignado=var[k], total_asignado=fijo[k]+var[k]))
    total = sum((r['total_asignado'] for r in vistas),D(0))
    absorbido = sum((b['fijo_absorbido']+b['variable_absorbido'] for b in bolsas),D(0))
    if total != absorbido:
        raise ValueError('Matriz no conserva el absorbido')
    return vistas, dict(absorbido=absorbido, asignado=total, diferencia=absorbido-total)


def exportar_matriz(filas):
    s = StringIO(newline='')
    w = csv.DictWriter(s, fieldnames=MATRIZ_CAMPOS)
    w.writeheader()
    for r in filas:
        w.writerow({k: _seguro(r[k]) for k in MATRIZ_CAMPOS})
    return '\ufeff'+s.getvalue()

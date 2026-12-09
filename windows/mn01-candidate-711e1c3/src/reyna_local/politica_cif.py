"""Política contable explícita para CIF en P4C; no es una publicación REAL.
Solo bolsas completas con clasificación y denominador declarados. La base de
reparto del motor no se sustituye por las horas estándar de absorción.
"""
from .absorcion import _importe
from decimal import Decimal as D

CAMPOS = ('empresa', 'periodo', 'tipo', 'origen', 'total', 'fijo', 'variable',
          'uso_est', 'normal_est', 'base_motor', 'fuente', 'politica')


def preparar(filas):
    salida = {}
    for f in filas:
        if set(f) not in (set(CAMPOS), set(CAMPOS) | {'elemento'}):
            raise ValueError('Columnas de política CIF incorrectas')
        if any(not isinstance(f[k], str) or not f[k].strip() for k in (*CAMPOS[:4], 'fuente')):
            raise ValueError('Identificación o fuente CIF incompleta')
        if f['tipo'] not in ('ACT', 'CEN') or f['politica'] not in ('SUPUESTO', 'DECLARADA', 'SUPUESTO_REAL', 'DECLARADA_REAL'):
            raise ValueError('Tipo o política CIF inválida')
        elemento = f.get('elemento', 'CIF')
        if elemento not in ('CIF', 'PD', 'SD'):
            raise ValueError('Elemento de liquidación no admitido')
        k = (*[f[c] for c in CAMPOS[:4]], elemento)
        if k in salida:
            raise ValueError('Política CIF duplicada')
        v = {c: _importe(f[c], c) for c in CAMPOS[4:10]}
        if v['fijo'] + v['variable'] != v['total'] or not v['total']:
            raise ValueError('Clasificación CIF no conserva la bolsa')
        if (elemento == 'CIF' and v['normal_est'] <= 0) or (v['uso_est'] == 0) != (v['base_motor'] == 0):
            raise ValueError('Capacidad normal positiva y coherencia entre uso y base de reparto requeridas')
        if elemento != 'CIF' and any(v[c] != 0 for c in ('uso_est', 'base_motor', 'normal_est')):
            raise ValueError('PD/SD: esta política solo segrega gasto sin actividad, no aplica capacidad normal CIF')
        salida[k] = dict(f, **v, elemento=elemento)
    if not salida:
        raise ValueError('Sin políticas CIF')
    return salida


def aplicar(f, saldo, base, tiene_estandar):
    e = f.get('elemento', 'CIF')
    if abs(saldo.get(e, D(0))-f['total']) > D('1e-9') or base != f['base_motor']:
        raise ValueError('Política CIF no concilia con saldo o base real P4C')
    if any(v for k,v in saldo.items() if k.startswith(e+'|')) or (tiene_estandar and not f['politica'].endswith('_REAL')):
        raise ValueError('Política CIF incompatible con naturaleza previa o estándar activo en P4C')
    den = max(f['normal_est'], f['uso_est'])
    ocio = f['fijo']*(den-f['uso_est'])/den if e == 'CIF' else D(0)
    return dict(f, denominador=den if e=='CIF' else None, tasa_fija=f['fijo']/den if e=='CIF' else None,
                no_absorbido=ocio, absorbido=saldo[e]-ocio if base else D(0),
                variable_sin_actividad=f['variable'] if not base and e=='CIF' else D(0),
                directo_sin_actividad=f['total'] if e!='CIF' else D(0),
                criterio_estandar='CIF real; estándar no aplicado a esta bolsa' if tiene_estandar else 'Sin estándar')


def plantilla():
    import csv
    from io import StringIO
    s = StringIO(newline='')
    w = csv.writer(s)
    w.writerow((*CAMPOS, 'elemento'))
    w.writerow(('EJEMPLO', '2025-06', 'ACT', 'A1', 400, 200, 200, 40, 80, 40,
                'Ejemplo supuesto; uso y normal en h estándar', 'SUPUESTO', 'CIF'))
    return '\ufeff'+s.getvalue()


def leer_csv(texto):
    import csv
    from io import StringIO
    if not isinstance(texto, str):
        raise ValueError('Adjunte CSV UTF-8')
    r = csv.DictReader(StringIO(texto.lstrip('\ufeff')))
    if tuple(r.fieldnames or ()) not in (CAMPOS, (*CAMPOS, 'elemento')):
        raise ValueError('Use la plantilla de política CIF')
    filas = list(r)
    if len(filas) > 3000:
        raise ValueError('Máximo 3000 políticas CIF')
    return preparar(filas)


def consultar(libro, periodo, politicas):
    """Recalcula el mismo flujo CONTABLE, sin emitir publicación ni modificar el libro."""
    from . import libro_dbd as B, flujo, resultados as R
    h = B.huella(libro)
    if any(k[1] > periodo for k in politicas):
        raise ValueError('Política posterior al período consultado')
    errores = B.validar(libro)
    if errores:
        raise ValueError('Libro inválido: '+'; '.join(errores[:3]))
    copia = flujo.preparar(libro, 'CONTABLE')
    if periodo not in {str(r['PER_COD']) for r in R.P.leer(copia, ['PERIODO'])['PERIODO']}:
        raise ValueError('Período no registrado en el libro')
    nuevo = R.construir(copia, periodo=periodo, sintesis='CONTABLE', politica_cif=politicas)
    error_anterior = None
    try:
        anterior = R.construir(copia, periodo=periodo, sintesis='CONTABLE')
    except R.R.Rechazo as exc:
        if not str(exc).startswith('I8:') or not any(f['base_motor']==0 for f in politicas.values()):
            raise
        anterior = {}; error_anterior = str(exc)
    if B.huella(libro) != h:
        raise ValueError('Libro cambió durante la consulta')
    campos = ('objetos', 'inventarios', 'componentes', 'estado_resultados', 'kpi', 'control', 'capacidad_ociosa', 'procesos', 'kardex')
    return dict(alcance='CONTABLE_CONDICIONADO_P4C_NO_PUBLICABLE', huella_libro=h,
                periodo=periodo, politicas=list(politicas.values()), error_anterior=error_anterior,
                anterior={k: anterior.get(k) for k in campos},
                condicionado={k: nuevo.get(k) for k in (*campos, 'absorcion_cif_condicionada', 'trazas')})

"""Validación semántica de entradas del MILP. No infiere datos de A."""
from math import isfinite

def validar_datos(d):
    """Valida dimensiones, dominios y relaciones del modelo."""
    T = d['T']
    if type(T) is not int or T < 1:
        raise ValueError('T debe ser entero positivo')

    def num(v, k, lo=0, hi=float('inf')):
        """Comprueba un valor numérico dentro de sus límites."""
        if isinstance(v, bool) or not isinstance(v, (float, int)) or (not isfinite(v)) or (not lo <= v <= hi):
            raise ValueError(f'{k}: número fuera de dominio')

    def vector(v, k, lo=0):
        """Valida una serie con el horizonte del modelo."""
        vs = [v] * T if isinstance(v, (int, float)) else v
        if not isinstance(vs, (tuple, list)) or len(vs) != T:
            raise ValueError(f'{k}: se requieren {T} períodos')
        for x in vs:
            num(x, k, lo)

    def entero(v, k, lo=0, hi=None):
        """Valida un índice o cantidad entera."""
        if type(v) is not int or v < lo or (hi is not None and v > hi):
            raise ValueError(f'{k}: índice/entero inválido')

    def ids(xs, k):
        """Valida la unicidad de identificadores."""
        vs = [x['id'] for x in xs]
        if any((not isinstance(v, str) or not v.strip() for v in vs)) or len(vs) != len(set(vs)):
            raise ValueError(f'{k}: identificadores inválidos/duplicados')
    _validar_parametros_generales(d, num, vector, entero)
    _validar_ordenes(d, T, num, vector, entero, ids)
    _validar_materiales(d, num, vector, entero)
    _validar_financiamiento(d, num, vector, ids)
    _validar_inversiones(d, T, num, entero, ids)
    _validar_ejercicios(d, T, entero)
    from .plazos import validar_desagregacion
    validar_desagregacion(d)


def _validar_ordenes(d, T, num, vector, entero, ids):
    """Valida el grupo de datos ordenes."""
    os = d.get('ordenes', [])
    ids(os, 'ordenes')
    for o in os:
        if 'comprometida' in o and type(o['comprometida']) is not bool:
            raise ValueError('comprometida debe ser booleano')
        for k in ('cantidad', 'multa'):
            num(o[k], k, 1e-12 if k == 'cantidad' else 0)
        for k in ('precio_total', 'costo_venta_a', 'pago_operativo'):
            vector(o[k], k)
        entero(o['entrega'], 'entrega', 0)
        for k in ('en_curso', 'comunicado'):
            if k in o:
                entero(o[k], k, 0, T - 1)
        for t in o.get('ventana', range(T)):
            entero(t, 'ventana', 0, T - 1)
        for k in ('descuento', 'incobrable'):
            num(o.get(k, 0), k, 0, 1)
        from .plazos import tramos_orden
        tramos, _ = tramos_orden(o)
        for lag, f in tramos:
            entero(lag, 'cobranza')
            num(f, 'fracción', 0, 1)
        for mat, v in o.get('receta', {}).items():
            num(v, mat)
        for a, rh in o.get('actividades', {}).items():
            if not rh:
                raise ValueError('actividad sin recurso')
            for r, h in rh.items():
                num(h, r)


def _validar_materiales(d, num, vector, entero):
    """Valida el grupo de datos materiales."""
    for mat, v in d.get('materiales', {}).items():
        num(v['inicial'], mat)
        vector(v['limite_compra'], mat)
        vector(v['precio_compra_a'], mat)
        vector(v.get('llegadas', 0), mat)
        entero(v.get('plazo_pago', 0), 'plazo_pago')
        if 'plazo_pago_dias' in v:
            if 'plazo_pago' in v:
                raise ValueError('Plazo de proveedor ambiguo')
            entero(v['plazo_pago_dias'], 'plazo_pago_dias')


def _validar_financiamiento(d, num, vector, ids):
    """Valida el grupo de datos financiamiento."""
    if 'permitir_deuda_terminal' in d and type(d['permitir_deuda_terminal']) is not bool:
        raise ValueError('permitir_deuda_terminal debe ser booleano')
    if 'tope_credito_nuevo' in d:
        num(d['tope_credito_nuevo'], 'tope_credito_nuevo')
    ps = d.get('perfiles', [])
    ids(ps, 'perfiles')
    for p in ps:
        num(p.get('multiplo', 1000), 'multiplo', 1e-12)
        vector(p['limite'], 'limite')
        coef = p['coef']
        if not coef:
            raise ValueError('perfil sin cuotas')
        for a, i in coef:
            num(a, 'amortización', 0, 1)
            num(i, 'interés')
        if abs(sum((a for a, i in coef)) - 1) > 1e-08:
            raise ValueError('perfil no amortiza el capital completo')


def _validar_inversiones(d, T, num, entero, ids):
    """Valida el grupo de datos inversiones."""
    ks = d.get('inversiones', [])
    ids(ks, 'inversiones')
    for k in ks:
        num(k['costo'], 'inversión')
        num(k.get('valor_terminal', 0), 'valor_terminal', -float('inf'))
        entero(k['pago'], 'pago', 0, T - 1)
        entero(k['inicio'], 'inicio')
        entero(k['vida'], 'vida', 1)
        for r, v in k.get('capacidad', {}).items():
            num(v, r)


def _validar_ejercicios(d, T, entero):
    """Valida el grupo de datos ejercicios."""
    es = d.get('ejercicios', [list(range(T))])
    flat = [t for e in es for t in e]
    if flat != list(range(T)) or any((not e for e in es)):
        raise ValueError('ejercicios deben ser contiguos y cronológicos')
    for k, v in d.get('ir_pago', {}).items():
        if isinstance(k, str) and k.isdecimal():
            k = int(k)
        entero(k, 'ejercicio', 0, len(es) - 1)
        if v is not None:
            entero(v, 'ir_pago', es[k][-1])


def _validar_parametros_generales(d, num, vector, entero):
    """Valida caja, impuestos, flujos y capacidades."""
    num(d['M'], 'M', 1e-09)
    num(d['caja_inicial'], 'caja_inicial', -float('inf'))
    vector(d['caja_min'], 'caja_min')
    for k in ('igv', 'ir'):
        num(d.get(k, 0), k, 0, 1)
    for k in ('cobros_externos', 'pagos_externos', 'aportes', 'dividendos', 'gasto_devengado',
        'ingreso_devengado_externo'):
        vector(d.get(k, 0), k)
    num(d.get('penalizacion_cambio', 0), 'penalizacion_cambio')
    num(d.get('igv_favor_inicial', 0), 'igv_favor_inicial')
    entero(d.get('igv_plazo', 1), 'igv_plazo')
    if 'igv_plazo_dias' in d:
        if 'igv_plazo' in d:
            raise ValueError('Plazo IGV ambiguo')
        entero(d['igv_plazo_dias'], 'igv_plazo_dias')
    if d.get('arrastre', 'A') not in ('A', 'B', 'SIN'):
        raise ValueError('régimen de arrastre inválido')
    for r, cap in d.get('capacidad', {}).items():
        vector(cap, r)

"""P-04: avance físico de componentes incorporados ≠ origen elemental del costo.

Solo con política explícita AVANCE_COMP_INCORPORADO (por producto). No se
cambia el DBD ni el valor real de un insumo; se conservan las bolsas internas
por origen de incorporación y por elemento heredado. El agregado no pretende
representar una sola producción equivalente cuando los avances difieren.
"""
import json
from datetime import date
from math import isclose

from . import procesos

CODIGO = 'AVANCE_COMP_INCORPORADO'
ELEMENTOS = ('PD', 'SD', 'CIF')
SUFIJO = '__INCORPORADO'


def productos_declarados(filas, emp, periodos, objetos):
    seleccion = [f for f in filas if f.get('PAR_COD') == CODIGO
                 and f.get('PAR_EMP') in (None, '', emp)]
    if not seleccion:
        return set()
    if len(seleccion) != 1 or not periodos:
        raise ValueError(f'{CODIGO}: política única por libro y empresa')
    f = seleccion[0]
    d = str(f.get('PAR_DESDE') or '').replace('-', '')[:8]
    try:
        fecha = date(int(d[:4]), int(d[4:6]), int(d[6:8]))
        if len(d) != 8 or fecha.isoformat() > min(periodos) + '-01':
            raise ValueError
        productos = json.loads(f['PAR_VAL'])
    except (ValueError, TypeError, KeyError):
        raise ValueError(f'{CODIGO}: fecha válida desde inicio y lista JSON requerida') from None
    if (not isinstance(productos, list) or not productos
            or not all(isinstance(x, str) and x for x in productos)
            or len(productos) != len(set(productos))):
        raise ValueError(f'{CODIGO}: productos únicos requeridos')
    if not set(productos) <= set(objetos):
        raise ValueError(f'{CODIGO}: producto no identificado como PROCESO')
    if not str(f.get('PAR_DES') or '').strip():
        raise ValueError(f'{CODIGO}: falta fuente o justificación de incorporación')
    return set(productos)


def _separar(montos, inicial, trasladados, apertura_trasladados):
    m = dict(montos)
    filas = [dict(f) for f in inicial]
    for e in ELEMENTOS:
        x = float(trasladados.get(e, 0))
        y = float(apertura_trasladados.get(e, 0))
        total = m.get(e, 0)
        if x < -1e-8 or x > total + 1e-8:
            raise ValueError(f'P1: incorporación {e} fuera de costo del período')
        if x > 0:
            m[e] = max(0., total-x)
            m[e+SUFIJO] = x
        prev = next((f for f in filas if f['IPR_ELE']==e), None)
        if y < -1e-8 or y > (float(prev['IPR_VAL']) if prev else 0.) + 1e-8:
            raise ValueError(f'P1: incorporación {e} fuera de WIP inicial')
        if y > 0:
            prev['IPR_VAL'] = max(0., float(prev['IPR_VAL'])-y)
            filas.append(dict(prev, IPR_ELE=e+SUFIJO, IPR_VAL=y))
    return m, filas


def _agrupar(elementos):
    incorporado_final = {}
    for e in ELEMENTOS:
        inc = elementos.pop(e+SUFIJO, None)
        if inc is None:
            continue
        local = elementos.get(e)
        incorporado_final[e] = inc['final']
        if local is None:
            local = {k: 0. for k in inc}
        # Todas las magnitudes monetarias suman; PEQ no suma magnitudes físicas.
        combinado = {k: local[k]+inc[k] for k in inc if k != 'peq'}
        combinado['peq'] = (local['peq'] if not inc['costo_total'] else inc['peq']
                            if not local['costo_total'] else local['peq']
                            if isclose(local['peq'], inc['peq']) else None)
        combinado['subbolsas'] = {'conversion_local': local, 'componente_incorporado': inc}
        elementos[e] = combinado
    return incorporado_final


def costear(montos, inicial, avances, config, incorporados):
    anterior = config.get('incorporado_inicial', {})
    m, filas = _separar(montos, inicial, incorporados, anterior)
    av = dict(avances)
    for e in ELEMENTOS:
        if e+SUFIJO not in m and not any(f['IPR_ELE']==e+SUFIJO for f in filas):
            continue
        av[e+SUFIJO] = {
            'avance_inicial': float(config['avances_inicial'].get('MD') or 0),
            'avance_final': float(config['avances_final'].get('MD') or 0),
        }
    c = config['conjuntos']
    res = procesos.costear_objeto_proceso(config['objeto'], config['periodo'], m,
        filas, config['flujo'], av, metodo=config['metodo'],
        recurso=c[0]['codigo'] if c else config['objeto'].get('OBJ_PRO'),
        conjuntos=c if len(c)>1 else None, base=config['base'])
    elementos = res['resultado']['elementos']
    res['incorporado_final'] = _agrupar(elementos)
    # Se conserva el formato IPR existente. La separación monetaria se arrastra
    # en memoria y no se interpreta como una apertura externa acreditada.
    res['inv_proceso'] = [dict(IPR_PER=config['periodo'], IPR_OBJ=config['objeto']['OBJ_NUM'],
        IPR_VAL=v['final'], IPR_EMP=config['objeto']['OBJ_EMP'], IPR_ELE=e)
        for e,v in sorted(elementos.items()) if v['final']]
    return res

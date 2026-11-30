"""S20-6: alternativa agregada derivada de una red de una sola venta externa.
No inventa fechas, crédito, capacidad ni demanda. El PLAN debe habilitar período lejano.
Para redes compartidas o salidas excedentes se necesita una asignación explícita distinta.
"""
from collections import defaultdict
from copy import deepcopy


def _cerca(a,b):
    return abs(a-b)<=1e-5+1e-7*max(1,abs(a),abs(b))


def alternativa(red,orden):
    """Balance neto físico y horas de un conjunto de lotes completo, sin recosteo."""
    neto=defaultdict(float); horas=defaultdict(float)
    for l in red['lotes']:
        if len(l['recursos'])!=1 or l.get('en_curso') or l['obligatorio']:
            raise ValueError('Alternativa requiere lotes opcionales aún no iniciados y recurso único')
        for k,v in l['insumos'].items(): neto[k]+=v
        for k,v in l['salidas'].items(): neto[k]-=v
        horas[l['recursos'][0]]+=l['duracion']
    q=orden['cantidad']; neto[orden['producto']]+=q
    if any(v<0 and not _cerca(v,0) for v in neto.values()):
        raise ValueError('Alternativa con excedente de coproductos requiere balance explícito')
    from .calendario import _intervalos
    slots=_intervalos(red['slots'],exigir_nivel=False)
    unidad=(slots[0][1]-slots[0][0]).total_seconds()/3600
    return dict(receta={k:v/q for k,v in neto.items() if v>0 and not _cerca(v,0)},
                actividades={r:{r:h*unidad/q} for r,h in horas.items()},pago=sum(l['pago'] for l in red['lotes']))


def habilitar_alternativa(d):
    """Conserva el modelo; PLAN declara ventanas, capacidades y períodos ya existentes."""
    d=deepcopy(d)
    if len(d['ordenes'])!=1 or d['T']<2:
        raise ValueError('Alternativa automática limitada a una venta y horizonte explícito')
    o=d['ordenes'][0]
    if 0 not in o['ventana'] or not any(t>0 for t in o['ventana']):
        raise ValueError('PLAN no autoriza alternativa lejana')
    a=alternativa(d['red_cercana'],o)
    o.update(cercana_red=True,receta=a['receta'],actividades=a['actividades'],pago_operativo=[0]+[a['pago']]*(d['T']-1))
    return d


def verificar_alternativa(d,o):
    """Verifica que la alternativa agregada conserve el mismo requerimiento físico."""
    if len(d['ordenes'])!=1 or not any(t>0 for t in o.get('ventana',[])):
        raise ValueError('Alternativa C39 requiere venta única y ventana lejana explícita')
    a=alternativa(d['red_cercana'],o)
    if set(o['receta'])!=set(a['receta']) or any(not _cerca(v,a['receta'][k]) for k,v in o['receta'].items()):
        raise ValueError('Alternativa C39 no concilia consumo neto')
    # Claves de actividad pueden variar, pero deben sumar las mismas horas por recurso.
    hrs=defaultdict(float)
    for rh in o['actividades'].values():
        if len(rh)!=1: raise ValueError('Alternativa requiere un recurso por actividad')
        for r,v in rh.items(): hrs[r]+=v
    if set(hrs)!=set(a['actividades']) or any(not _cerca(v,a['actividades'][r][r]) for r,v in hrs.items()):
        raise ValueError('Alternativa C39 no concilia horas')
    pagos=o['pago_operativo']
    if not isinstance(pagos,list) or len(pagos)!=d['T'] or not _cerca(pagos[0],0) or any(not _cerca(v,a['pago']) for v in pagos[1:]):
        raise ValueError('Alternativa C39 no concilia pagos')

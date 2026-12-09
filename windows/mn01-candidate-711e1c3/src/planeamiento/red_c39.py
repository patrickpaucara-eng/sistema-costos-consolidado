"""Ensayo multinivel contrastado con C39-1, sin extender el esquema de A.

La validación es deliberadamente restrictiva: sin rendimiento de coproductos,
no habilita su fabricación a partir de C39. Agrupa operaciones por producto
simple. Calendarios, demanda, orden de actividades, mermas efectivas y caja
son datos declarados de PLAN de ensayo, nunca hechos operativos.
"""
from collections import defaultdict
from datetime import timedelta
from math import isclose
from .c39 import validar_bloque
from .red_productiva import validar_red, planificar_red


def _stock(b,d,almacenes,aperturas_ensayo):
    """No inventa stock de A; excepciones explícitas de ensayo solo para salidas."""
    if (not isinstance(almacenes,list) or not almacenes or not all(isinstance(a,str) and a for a in almacenes)
            or len(set(almacenes))!=len(almacenes) or set(almacenes)-{r['almacen'] for r in b['stock']}):
        raise ValueError('Almacenes explícitos requeridos')
    total = defaultdict(float)
    publicados = set()
    for x in b['stock']:
        if x['almacen'] in almacenes:
            total[x['recurso']]+=x['cantidad']
            publicados.add(x['recurso'])
    salidas = {k for l in d['lotes'] for k,q in l['salidas'].items() if q}
    for k,v in d['stock'].items():
        if k in publicados:
            if not isclose(v,total[k],rel_tol=0,abs_tol=1e-7):
                raise ValueError('Stock distinto al publicado: '+k)
        elif k not in salidas or v!=0 or aperturas_ensayo.get(k)!=v:
            raise ValueError('Apertura sin stock publicado ni cero explícito de ensayo: '+k)
    if set(aperturas_ensayo)!=set(d['stock'])-publicados:
        raise ValueError('Aperturas de ensayo inconsistentes')


def _capacidad(b,d,slots,recursos):
    """Capacidad declarada de slots nunca supera libre_h publicada por actividad."""
    claves = {(r['actividad'],r['recurso'],r['periodo']):r['libre_h'] for r in b['capacidad']}
    if not isinstance(recursos,dict) or set(recursos)!=set(d['capacidad']):
        raise ValueError('Identificación de recursos de ensayo incompleta')
    if any(not isinstance(v,list) or len(v)!=2 or not isinstance(v[0],str) or (v[1] is not None and not isinstance(v[1],str)) for v in recursos.values()):
        raise ValueError('Identidad actividad/recurso inválida')
    if len({tuple(v) for v in recursos.values()})!=len(recursos):
        raise ValueError('Duplicación de grupo de capacidad C39')
    fisicos=[v[1] for v in recursos.values() if v[1] is not None]
    if len(set(fisicos))!=len(fisicos) or any(v[1] is None and any(w[0]==v[0] and w[1] is not None for w in recursos.values()) for v in recursos.values()):
        raise ValueError('Capacidad de recurso físico o grupo duplicada')
    for r,(a,fisico) in recursos.items():
        horas = defaultdict(float)
        for (s,e),activo in zip(slots,d['capacidad'][r]):
            mes=s.strftime('%Y-%m')
            if mes!=(e-timedelta(microseconds=1)).strftime('%Y-%m'):
                raise ValueError('Slot cruza frontera de publicación C39')
            horas[mes]+=activo*(e-s).total_seconds()/3600
        for mes,h in horas.items():
            if (a,fisico,mes) not in claves or h>claves[a,fisico,mes]+1e-7:
                raise ValueError('Capacidad sin publicación o superior a libre_h: '+r)


def _receta(b, d, grupos, recursos, horas_slot):
    """Exige todas las actividades e insumos nominales por producto y lote."""
    operaciones = defaultdict(list)
    for l in d['lotes']:
        operaciones[l.get('grupo',l['id'])].append(l)
    if not isinstance(grupos,dict) or set(grupos)!=set(operaciones):
        raise ValueError('Producto y cantidad requeridos por grupo')
    for g,ls in operaciones.items():
        dato=grupos[g]
        if not isinstance(dato,dict) or set(dato)!={'producto','cantidad'}:
            raise ValueError('Ficha de grupo incompleta')
        prod,q=dato['producto'],dato['cantidad']
        from .red_productiva import _num
        if not _num(q) or q<=0:
            raise ValueError('Cantidad de grupo inválida')
        rs=[r for r in b['recetas'] if r['producto']==prod]
        if not rs or prod not in {r['producto'] for r in b['costos_unitarios']}:
            raise ValueError('Producto sin receta independiente/costo publicado: '+prod)
        _comprobar_grupo(ls,rs,prod,q,recursos,horas_slot)


def _comprobar_grupo(ls,rs,prod,q,recursos,horas_slot):
    """Rechaza salidas conjuntas no publicadas y actividades omitidas."""
    sal = defaultdict(float)
    ins = defaultdict(float)
    hrs = defaultdict(float)
    for l in ls:
        for k,v in l['salidas'].items():
            sal[k]+=v
        for k,v in l['insumos'].items():
            ins[k]+=v
        aa={recursos[r][0] for r in l['recursos']}
        if len(aa)!=1:
            raise ValueError('Alternativas deben realizar la misma actividad')
        hrs[next(iter(aa))]+=l['duracion']*horas_slot
    if set(sal)!={prod} or not isclose(sal[prod],q,rel_tol=0,abs_tol=1e-7):
        raise ValueError('Salida conjunta o cantidad no publicada para grupo '+prod)
    actos={r['insumo']:r['cantidad']*q for r in rs if r['tipo']=='ACTIVIDAD'}
    materiales={r['insumo']:r['cantidad']*q for r in rs if r['tipo']!='ACTIVIDAD'}
    if set(hrs)!=set(actos) or any(hrs[k]+1e-7<v for k,v in actos.items()):
        raise ValueError('Horas/actividades inferiores o distintas a receta: '+prod)
    if set(ins)!=set(materiales) or any(ins[k]+1e-7<v for k,v in materiales.items()):
        raise ValueError('Consumo nominal omitido o distinto a receta: '+prod)


def validar_red_c39(b,d,*,grupos,recursos,almacenes,aperturas_ensayo):
    """Vincula el ensayo a huella exacta de A; no autoriza ninguna instrucción."""
    b=validar_bloque(b)
    _,slots,_=validar_red(d)
    if not d['fuente'].startswith('[SUPUESTO:'):
        raise ValueError('Red C39 solo como ensayo identificado')
    if not isinstance(aperturas_ensayo,dict) or any(type(v) not in (int,float) or v!=0 for v in aperturas_ensayo.values()):
        raise ValueError('Aperturas de ensayo explícitas requeridas')
    _stock(b,d,almacenes,aperturas_ensayo)
    _capacidad(b,d,slots,recursos)
    _receta(b,d,grupos,recursos,(slots[0][1]-slots[0][0]).total_seconds()/3600)
    return dict(huella=b['huella'],faltantes=list(b['faltantes']),operativo=False,
                advertencia='No permite fabricar coproductos sin receta/rendimientos publicados; precios y pagos no certificados')


def ensayar_red_c39(b,d,*,grupos,recursos,almacenes,aperturas_ensayo,backend='pulp',tiempo=10):
    """Frontera preparada para Claude: validación física y propuesta no operativa."""
    origen=validar_red_c39(b,d,grupos=grupos,recursos=recursos,almacenes=almacenes,aperturas_ensayo=aperturas_ensayo)
    return planificar_red(d,backend=backend,tiempo=tiempo) | {'origen_c39':origen}

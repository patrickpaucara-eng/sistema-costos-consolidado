"""Consultas B6/B7: datos explícitos de gerencia; no decisión automática."""
from math import isfinite
from .analitica_operativa import _exigir
from .finanzas import cppc,van,tir,recuperacion
from .versiones import desviacion


def proyecto(d):
    """Flujo económico sin deuda y flujo financiero del titular, misma unidad temporal.
    kd ya neta de impuestos; no se deriva de una tasa bancaria sin régimen.
    """
    claves={'patrimonio','deuda','ke','kd','flujo_e','flujo_f','periodicidad'}
    _exigir(isinstance(d,dict) and set(d)==claves,'Proyecto: datos incompletos')
    _exigir(d['periodicidad'] in ('mensual','anual'),'Periodicidad explícita requerida')
    _exigir(all(type(d[k]) in (int,float) and isfinite(d[k]) and d[k]>=0 for k in ('patrimonio','deuda','ke','kd')),'Capital o tasa inválida')
    _exigir(d['patrimonio']+d['deuda']>0,'Estructura de capital vacía')
    _exigir(all(isinstance(d[k],list) and 2<=len(d[k])<=120 and all(type(x) in (float,int) and isfinite(x) for x in d[k]) and d[k][0]<0 for k in ('flujo_e','flujo_f')) and len(d['flujo_e'])==len(d['flujo_f']),'Flujos incompletos o inversión inicial inválida')
    tasa=cppc(d['patrimonio'],d['deuda'],d['ke'],d['kd']); filas=[]
    for k,t in [('flujo_e',tasa),('flujo_f',d['ke'])]:
        f=d[k]
        try: i=tir(f)
        except ValueError:i=None
        filas.append(dict(flujo=k,tasa=t,van=van(f,t),tir=i,recuperacion=recuperacion(f),recuperacion_descontada=recuperacion(f,t)))
    return dict(estado='CONDICIONADO',autorizable=False,cppc=tasa,periodicidad=d['periodicidad'],filas=filas,limites=['Tasas efectivas de la misma periodicidad; kd después de impuesto declarado','VAN económico a CPPC; VAN financiero a ke; no reemplaza política histórica Superiora','TIR no disponible para flujos no convencionales; no aprueba inversiones'])


def seguimiento(d):
    _exigir(set(d)=={'tipo','programado','ejecutado','umbral'} and d['tipo'] in ('volumen','precio','eficiencia','oportunidad'),'Magnitud no válida')
    _exigir(all(type(d[k]) in (int,float) and isfinite(d[k]) and d[k]>=0 for k in ('programado','ejecutado','umbral')),'Magnitudes no válidas')
    return dict(estado='CONDICIONADO',autorizable=False,**d,**desviacion(d['programado'],d['ejecutado'],d['umbral']),limites=['Comparación declarada en la misma unidad; para reproyectar registre un hecho validado por el anfitrión'])

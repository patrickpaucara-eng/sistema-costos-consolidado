"""Series del motor, no de verdad.json. Una observación por mes activo.
Las cantidades N/H/P/HP son las MEDIDA OBJ de la propia actividad.
No se imputan ceros antes del lanzamiento de una actividad.
"""
from collections import defaultdict
from . import fundamento, inductores


def desde_corridas(medidas, costos, empresa, desde, hasta, reglas, ajustes=None, unidades=None):
    """costos: {actividad: {periodo: costo recibido por actividad}}."""
    out={}
    for a, meses in sorted(costos.items()):
        ps=sorted(p for p,c in meses.items() if desde<=p<=hasta and c>0)
        if not ps: continue
        m=[f for f in medidas if f.get('MED_NIVEL')=='OBJ' and f.get('MED_EMP') in (None,'',empresa)]
        propios, unidades_propias, intensidades_validadas = inductores.series_actividad(
            m, ps, empresa, a, unidades or {}, criterio_actual=reglas.get(a))
        cs=[meses[p] for p in ps]
        prop=inductores.comparar_inductores(
            cs, propios, unidades_propias, actual=reglas.get(a),
            probar_compuestos=(a+'_HP' not in propios), intensidades_validadas=intensidades_validadas)
        out[a]=dict(periodos=ps,costos=cs,series=propios,unidades=unidades_propias,
                    intensidades_validadas=sorted(intensidades_validadas),**prop)
        if ajustes is not None:
            out[a]["costos_precios_cierre"]=[c+ajustes.get(a,{}).get(p,0.) for p,c in zip(ps,cs)]
    return out


def tarifas_cierre(libro, empresa, desde, hasta, recursos):
    """Tarifa documental por recurso y mes, nunca usa observaciones posteriores al cierre.
    El mapa recurso -> recurso de referencia es declarado en PARAMETRO. Permite
    anclar horas extra/eventuales a la tarifa de nómina fija, aunque no se usen al cierre.
    """
    import puerto_lectura as P
    from math import isfinite
    t=P.leer(libro,['EVENTO','LINEA'])
    ev={x['EVE_NUM']:str(x['EVE_PER']) for x in t['EVENTO'] if x.get('EVE_EMP')==empresa and desde<=str(x['EVE_PER'])<=hasta}
    rates=defaultdict(set)
    for l in t['LINEA']:
        p=ev.get(l['LIN_EVE']); r=l['LIN_REC']
        if p is None or r not in recursos or not l.get('LIN_MTO'): continue
        q=l.get('LIN_CU_DOC')
        if not isinstance(q,(int,float)) or not isfinite(q) or q<=0: raise ValueError(f'M34: falta tarifa positiva {r}/{p}')
        rates[r,p].add(float(q))
    if any(len(v)!=1 for v in rates.values()): raise ValueError('M34: tarifas documentales contradictorias en un mes')
    factores={}
    for (r,p),v in rates.items():
        ancla=recursos[r]; ref=rates.get((ancla,hasta)); origen=rates.get((ancla,p))
        if not ref or not origen or v!=origen: raise ValueError(f'M34: tarifa de referencia no acreditada {r}/{p}/{hasta}')
        factores[r,p]=next(iter(ref))/next(iter(v))
    return factores


def ajustes_aristas(aristas, periodo, factores, recursos):
    """Solo cambia el precio de recursos directos declarados; no escala volumen ni REAL."""
    out=defaultdict(float)
    for x in aristas:
        if x['org_tipo']!='REC' or x['origen'] not in recursos: continue
        if x['nivel']!='ACT': raise ValueError('M34: recurso tarifado debe asignarse directamente a actividad')
        k=(x['origen'],periodo)
        if k not in factores: raise ValueError(f'M34: falta tarifa para {k}')
        out[x['destino']]+=float(x['monto'])*(factores[k]-1)
    return out


def extraer(libro,h,prev,empresa,desde,hasta,reglas,medidas,recursos_tarifa=None):
    from metodos import reparto_etapas as R
    costos=defaultdict(dict); ajustes=defaultdict(dict) if recursos_tarifa else None
    factores=tarifas_cierre(libro,empresa,desde,hasta,recursos_tarifa) if recursos_tarifa else None
    for p in sorted(str(x['CODIGO']) for x in h['PERIODO'] if desde<=str(x['CODIGO'])<=hasta):
        _,ar,_=R.correr(h,dict(PER=p,EMP=empresa),prev)
        c=defaultdict(float)
        for x in ar:
            if x['nivel']=='ACT': c[x['destino']]+=float(x['monto'])
        for a,v in c.items(): costos[a][p]=v
        if factores is not None:
            for a,v in ajustes_aristas(ar,p,factores,recursos_tarifa).items(): ajustes[a][p]=v
    from .niveles import _leer
    criterios = _leer(libro, ['CRITERIO'])['CRITERIO']
    unidades = {str(c['CRI_COD']): c.get('CRI_UNI') for c in criterios}
    return desde_corridas(medidas,costos,empresa,desde,hasta,reglas,ajustes,unidades)

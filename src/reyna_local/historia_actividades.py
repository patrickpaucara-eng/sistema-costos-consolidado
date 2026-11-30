"""Series del motor, no de verdad.json. Una observación por mes activo.
Las cantidades N/H/P/HP son las MEDIDA OBJ de la propia actividad.
No se imputan ceros antes del lanzamiento de una actividad.
"""
from collections import defaultdict
from . import fundamento, inductores


def desde_corridas(medidas, costos, empresa, desde, hasta, reglas):
    """costos: {actividad: {periodo: costo recibido por actividad}}."""
    out={}
    for a, meses in sorted(costos.items()):
        ps=sorted(p for p,c in meses.items() if desde<=p<=hasta and c>0)
        if not ps: continue
        m=[f for f in medidas if f.get('MED_NIVEL')=='OBJ' and f.get('MED_EMP') in (None,'',empresa)]
        ss=inductores.series_desde_medidas(m,ps,empresa)
        # Convención explícita de los criterios de la actividad; si no existe,
        # conservar únicamente el criterio vigente, no correlaciones de otras actividades.
        propios={k:v for k,v in ss.items() if k in {a+'_'+i for i in ('N','H','P','HP')} or k==reglas.get(a)}
        cs=[meses[p] for p in ps]
        prop=inductores.comparar_inductores(cs,propios,actual=reglas.get(a), probar_compuestos=(a+'_HP' not in propios))
        out[a]=dict(periodos=ps,costos=cs,series=propios,**prop)
    return out


def extraer(libro,h,prev,empresa,desde,hasta,reglas,medidas):
    from metodos import reparto_etapas as R
    costos=defaultdict(dict)
    for p in sorted(str(x['CODIGO']) for x in h['PERIODO'] if desde<=str(x['CODIGO'])<=hasta):
        _,ar,_=R.correr(h,dict(PER=p,EMP=empresa),prev)
        c=defaultdict(float)
        for x in ar:
            if x['nivel']=='ACT': c[x['destino']]+=float(x['monto'])
        for a,v in c.items(): costos[a][p]=v
    return desde_corridas(medidas,costos,empresa,desde,hasta,reglas)

"""K7: publicar propuestas, nunca modificar criterios. Familias inferidas del prefijo de variante."""
from collections import defaultdict
from math import isfinite
from . import niveles, variantes, inductores, fundamento


def publicar(libro,h,emp,per,prev,r, *, contexto_medicion=None):
    from .medicion_local_dt import actual, etiquetar
    local = actual() if contexto_medicion is None else None
    if local is not None:
        contexto_medicion, estado_fuente = local
    t=niveles._leer(libro,['OBJETO','MEDIDA','CRITERIO']); objs={str(o['OBJ_NUM']):o for o in t['OBJETO']}
    reglas={x['origen']:x['inductor'] for x in r['modelo']['reglas'] if x['etapa']=='P4C'}
    grupos=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    ms=[m for m in t['MEDIDA'] if m['MED_NIVEL']=='OBJ' and str(m['MED_PER'])<=per and m.get('MED_EMP') in (None,'',emp)]
    for m in ms:
        o=objs.get(str(m['MED_DEST']));
        if not o or not o['OBJ_CAN'] or '_' not in o['OBJ_PRO']: continue
        for act,i in reglas.items():
            if i==m['MED_CRIT'] and float(m['MED_CAN'])>0:
                grupos[o['OBJ_PRO'].rsplit('_',1)[0]][o['OBJ_PRO']][act].append(float(m['MED_CAN'])/float(o['OBJ_CAN']))
    vs=[]
    for fam,g in sorted(grupos.items()):
        if len(g)<2: continue
        res=variantes.comparar(dict(sorted(g.items())))
        vs.append(dict(familia=fam,fuente='SUPUESTO: prefijo de OBJ_PRO; medidas reales unitarias',**res))
    un={x['CRI_COD']:x['CRI_UNI'] for x in t['CRITERIO']}; pers=sorted({str(m['MED_PER']) for m in ms}); serie=fundamento._serie_actividades(h,emp,prev,pers)
    ins=[]
    ventana=(r.get("planeamiento",{}).get("riesgo") or {}).get("calibracion")
    for a,i in sorted(reglas.items()):
        s=serie.get(a,[])
        if ventana: s=[x for x in s if ventana["desde"]<=x[0]<=ventana["hasta"] and x[2]>0]
        ps=[x[0] for x in s]; costs=[x[2] for x in s]
        if not ps: continue
        ss, unidades_serie, intensidades_validadas = inductores.series_actividad(
            ms, ps, emp, a, un, criterio_actual=i)
        if ventana: ss={k:v for k,v in ss.items() if k==i or k in {a+"_"+z for z in ("N","H","P","HP")}}
        unidades_serie = {k: v for k, v in unidades_serie.items() if k in ss}
        intensidades_validadas &= set(ss)
        x=inductores.comparar_inductores(
            costs, ss, unidades_serie,
            {k:'intensidad' for k,v in unidades_serie.items() if v=='h·pers'},
            actual=i, probar_compuestos=not ventana or a+"_HP" not in ss,
            intensidades_validadas=intensidades_validadas)
        exploratorios=[{k:v.get(k) for k in ('criterio','r2_ajustado','evidencia','motivo')}
                       for v in x['candidatos'] if v.get('estado')=='EXPLORATORIO_AGREGADO']
        ins.append(dict(actividad=a,actual=next((v for v in x['candidatos'] if v['criterio']==i),None),
                        propuesto=next((v for v in x['candidatos'] if v['criterio']==x['propuesta']),None),
                        candidatos_exploratorios=exploratorios,decision=x['decision'],cambia_el_libro=False))
        if contexto_medicion is not None:
            from .medicion_consumidor import evaluar, _fin_mes
            from datetime import date
            # G01 conserva la comparación y la propuesta originales. La consulta
            # monetaria local requiere una comparación física anterior al cierre
            # declarado, sin reutilizar observaciones posteriores a la congelación.
            xm, psm = x, ps
            if local is not None:
                doc = contexto_medicion[0](emp,per,a)
                if doc is not None:
                    corte = date.fromisoformat(doc["congelado_en"])
                    sm = [fila for fila in s if _fin_mes(fila[0]) <= corte]
                    psm = [fila[0] for fila in sm]
                    if psm and psm != ps:
                        ssm, um, vm = inductores.series_actividad(
                            ms, psm, emp, a, un, criterio_actual=i)
                        if ventana:
                            ssm = {k:v for k,v in ssm.items() if k==i or k in {a+"_"+z for z in ("N","H","P","HP")}}
                        um = {k:v for k,v in um.items() if k in ssm}
                        vm &= set(ssm)
                        xm = inductores.comparar_inductores(
                            [fila[2] for fila in sm], ssm, um,
                            {k:'intensidad' for k,v in um.items() if v=='h·pers'},
                            actual=i, probar_compuestos=not ventana or a+"_HP" not in ssm,
                            intensidades_validadas=vm)
            valor = evaluar(xm,r,emp,per,a,psm,contexto_medicion)
            if local is not None:
                valor = etiquetar(valor, estado_fuente)
                valor["periodos_fisicos_consulta"] = list(psm)
            ins[-1]["valor_medicion"] = valor
    def limpio(x):
        if isinstance(x,float) and not isfinite(x): return None
        if isinstance(x,dict): return {k:limpio(v) for k,v in x.items()}
        if isinstance(x,(list,tuple)): return [limpio(v) for v in x]
        return x
    return limpio(vs),limpio(ins)

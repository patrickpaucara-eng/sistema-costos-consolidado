"""K7: publicar propuestas, nunca modificar criterios. Familias inferidas del prefijo de variante."""
from collections import defaultdict
from math import isfinite
from . import niveles, variantes, inductores, fundamento


def publicar(libro,h,emp,per,prev,r):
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
        ss=inductores.series_desde_medidas(ms,ps,emp)
        if ventana: ss={k:v for k,v in ss.items() if k==i or k in {a+"_"+z for z in ("N","H","P","HP")}}
        x=inductores.comparar_inductores(costs,ss,un,{k:'intensidad' for k,v in un.items() if v=='h·pers'},actual=i,probar_compuestos=not ventana or a+"_HP" not in ss)
        ins.append(dict(actividad=a,actual=next((v for v in x['candidatos'] if v['criterio']==i),None),propuesto=next((v for v in x['candidatos'] if v['criterio']==x['propuesta']),None),decision=x['decision'],cambia_el_libro=False))
    def limpio(x):
        if isinstance(x,float) and not isfinite(x): return None
        if isinstance(x,dict): return {k:limpio(v) for k,v in x.items()}
        if isinstance(x,(list,tuple)): return [limpio(v) for v in x]
        return x
    return limpio(vs),limpio(ins)

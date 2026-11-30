"""M34 / C39-1.1: predicción separada de los hechos REAL.
Calibración con costos de actividad del motor; nunca lee el oráculo sintético.
"""
from collections import defaultdict
from datetime import date
from math import isfinite, sqrt
import json
import numpy as np
from . import fundamento, historia_actividades, inductores
from .estocastico import uniformes, triangular, resumir, resumen

NIVELES={'sin datos suficientes','débil','moderado','sustentado'}
METODO_RHO='promedio de correlaciones de residuos estandarizados entre actividades con método REGRESION, acotado a [0, 0.9]'


def _mes(x):
    try: return isinstance(x,str) and date.fromisoformat(x+'-01').isoformat()[:7]==x
    except ValueError: return False


def _numero(v): return isinstance(v,(float,int)) and not isinstance(v,bool) and isfinite(v)


def configuracion(params,emp,periodo):
    """Parámetros optativos y vigentes por empresa; no altera libros anteriores."""
    if not _mes(periodo): raise ValueError('Riesgo: período inválido')
    v={}; claves={}
    for f in params:
        k=str(f.get('PAR_COD') or '')
        if not k.startswith('RIESGO_') or f.get('PAR_EMP') not in (None,'','*',emp): continue
        d=str(f.get('PAR_DESDE') or '19000101').replace('-','')[:8]
        if not d.isdigit() or len(d)!=8 or d[:6]>periodo.replace('-',''): continue
        key=(d,f.get('PAR_EMP')==emp)
        if k in claves and key==claves[k]: raise ValueError('Riesgo: parámetro vigente duplicado '+k)
        if k not in claves or key>claves[k]: claves[k]=key; v[k]=f.get('PAR_VAL')
    if not any(k in v for k in ('RIESGO_DESDE','RIESGO_HASTA')): return None
    desde,hasta=v.get('RIESGO_DESDE'),v.get('RIESGO_HASTA')
    if not _mes(desde) or not _mes(hasta) or desde>hasta: raise ValueError('Riesgo: ventana de calibración inválida')
    if periodo<desde: return None
    rt=v.get('RIESGO_RECURSOS_TARIFA'); recursos={}
    if rt is not None:
        recursos=json.loads(rt) if isinstance(rt,str) else rt
        if not isinstance(recursos,dict) or not recursos or any(not isinstance(k,str) or not isinstance(a,str) or a not in recursos or recursos[a]!=a for k,a in recursos.items()): raise ValueError('M34: mapa de recursos tarifados inválido')
    return dict(desde=desde,hasta=min(periodo,hasta),recursos_tarifa=recursos,rho_juicio=v.get('RIESGO_RHO_JUICIO'),juicios={k[len('RIESGO_JUICIO_'):]:x for k,x in v.items() if k.startswith('RIESGO_JUICIO_')})


def _inductor(a,c):
    """La convención N/H/P/HP se publica sin prefijo; los demás criterios conservan su código."""
    return '*'.join(x[len(a)+1:] if x.startswith(a+'_') and x[len(a)+1:] in ('N','H','P','HP') else x for x in c.split('*'))


def criterio(a,c):
    return '*'.join(a+'_'+x if x in ('N','H','P','HP') else x for x in c.split('*'))


def serie_inductor(s,c):
    if c in s: return s[c]
    ks=c.split('*')
    if len(ks)>1 and all(k in s for k in ks): return np.prod([s[k] for k in ks],axis=0).tolist()
    return None


def calibrar(series, desde, hasta, *, rho_juicio=None, juicios=None, recursos_tarifa=None):
    """series de historia_actividades; devuelve bloque exacto y cantidades de referencia.
    Con <6 observaciones solo acepta juicio explícito de la instancia. Sin él omite la actividad.
    """
    if not _mes(desde) or not _mes(hasta) or desde>hasta: raise ValueError('Riesgo: ventana inválida')
    juicios=juicios or {}; actividades=[]; faltantes=[]; residuos={}; ref={}
    meses=(int(hasta[:4])-int(desde[:4]))*12+int(hasta[5:])-int(desde[5:])+1
    for a,s in sorted(series.items()):
        if any(not desde<=p<=hasta for p in s['periodos']): raise ValueError('Riesgo: observación fuera de calibración')
        costos=np.asarray(s['costos'],dtype=float); n=len(costos)
        if not n: continue
        if not np.isfinite(costos).all(): raise ValueError('Riesgo: costo histórico no finito')
        prop=s['propuesta']; mejor=s['candidatos'][0] if s['candidatos'] else None
        nivel=mejor['evidencia'] if mejor else 'sin datos suficientes'; r2=mejor['r2_ajustado'] if mejor else None
        x=serie_inductor(s['series'],prop) if prop else None
        reg=fundamento.regresion(zip(x,costos)) if x is not None else None
        f=dict(actividad=a,inductor=None,metodo='TRIANGULAR',n=n,fijo=None,variable_por_unidad=None,se_residual=None,r2_ajustado=r2,nivel=nivel,triangular=None)
        if reg and fundamento.nivel(reg)=='sustentado':
            r=costos-reg['a']-reg['b']*np.asarray(x); se=sqrt(float(r@r)/(n-2))
            if se>0 and isfinite(se):
                f.update(inductor=_inductor(a,prop),metodo='REGRESION',fijo=reg['a'],variable_por_unidad=reg['b'],se_residual=se,r2_ajustado=reg['r2_ajustado'],nivel='sustentado')
                residuos[a]={p:float(e/se) for p,e in zip(s['periodos'],r)}; ref[a]=float(x[-1])
            else:
                faltantes.append(a+': regresión exacta sin error residual positivo; no publicada (R-1 exige se_residual > 0)'); continue
        else:
            if n>=6:
                ajustados=np.asarray(s.get('costos_precios_cierre',costos),dtype=float)
                if len(ajustados)!=n or not np.isfinite(ajustados).all() or (ajustados<0).any(): raise ValueError('M34: serie a precios de cierre inválida')
                if recursos_tarifa and 'costos_precios_cierre' not in s: raise ValueError('M34: falta serie a precios de cierre')
                lo,mo,hi=map(float,np.quantile(ajustados,[.05,.5,.95])); fuente='P5/P50/P95 del costo mensual histórico'
                if 'costos_precios_cierre' in s: fuente+=' a precios del cierre '+hasta+' (sueldos y energía documentados; sin ajuste por volumen)'
            else:
                j=juicios.get(a)
                if j is None:
                    faltantes.append(a+': menos de 6 meses, falta juicio explícito a/m/b'); continue
                try:
                    j=json.loads(j) if isinstance(j,str) else j; lo,mo,hi=[j[k] for k in ('a','m','b')]
                    if not all(_numero(v) for v in (lo,mo,hi)) or not lo<=mo<=hi: raise ValueError
                    fuente='Juicio declarado en PARAMETRO: '+str(j['fuente']).strip()
                    if not str(j['fuente']).strip(): raise ValueError
                except (ValueError,TypeError,KeyError) as e: raise ValueError(a+': juicio triangular inválido') from e
            f['triangular']=dict(a=lo,m=mo,b=hi,fuente=fuente)
        actividades.append(f)
    pares=[]; acts=sorted(residuos)
    if len(acts)>=3:
        for i,a in enumerate(acts):
            for b in acts[i+1:]:
                ps=sorted(residuos[a].keys() & residuos[b].keys()); x=np.array([residuos[a][p] for p in ps]); y=np.array([residuos[b][p] for p in ps])
                if len(ps)>=2 and x.std()>0 and y.std()>0: pares.append(float(np.corrcoef(x,y)[0,1]))
                else: faltantes.append(f'{a}/{b}: residuos sin solape o variación suficiente')
        if not pares: raise ValueError('Riesgo: no se puede estimar rho con regresiones sin residuos comparables')
        rho=float(np.clip(np.mean(pares),0,.9)); metodo=METODO_RHO
    else:
        rho=0.0 if rho_juicio is None else float(rho_juicio)
        if not _numero(rho) or not 0<=rho<=.9: raise ValueError('Riesgo: rho de juicio fuera de [0,0.9]')
        metodo='juicio: independencia como referencia neutral' if rho_juicio is None else 'juicio declarado en PARAMETRO'
        faltantes.append(f'rho: solo {len(acts)} actividades con REGRESION; {metodo}, no estimación empírica')
    b=dict(version='R-1',calibracion=dict(desde=desde,hasta=hasta,meses=meses),rho_comun=rho,metodo_rho=metodo,actividades=actividades,faltantes=faltantes)
    err=validar(b,hasta)
    if err: raise ValueError('; '.join(err))
    return b,ref


def validar(b,periodo_base=None):
    """Validación estructural M34. No consulta archivos ni recalibra."""
    if not isinstance(b,dict) or set(b)!= {'version','calibracion','rho_comun','metodo_rho','actividades','faltantes'} or b.get('version')!='R-1': return ['riesgo: estructura o versión inválida']
    c=b['calibracion']; e=[]
    if not isinstance(c,dict) or set(c)!={'desde','hasta','meses'} or not _mes(c.get('desde')) or not _mes(c.get('hasta')) or c['desde']>c['hasta'] or (periodo_base and c['hasta']>periodo_base) or type(c.get('meses')) is not int or c['meses']<1:
        return ['riesgo: calibración inválida o posterior a la base']
    meses=(int(c['hasta'][:4])-int(c['desde'][:4]))*12+int(c['hasta'][5:])-int(c['desde'][5:])+1
    if c['meses']!=meses: e.append('riesgo: número de meses no coincide con ventana')
    if not _numero(b['rho_comun']) or not 0<=b['rho_comun']<=.9: e.append('riesgo: rho fuera de [0,0.9]')
    if not isinstance(b['metodo_rho'],str) or not b['metodo_rho'].strip(): e.append('riesgo: falta método rho')
    if not isinstance(b['faltantes'],list) or any(not isinstance(x,str) for x in b['faltantes']): e.append('riesgo: faltantes inválidos')
    if not isinstance(b['actividades'],list): return e+['riesgo: actividades inválidas']
    vistos=set(); regs=0
    for a in b['actividades']:
        if not isinstance(a,dict) or set(a)!={'actividad','inductor','metodo','n','fijo','variable_por_unidad','se_residual','r2_ajustado','nivel','triangular'}: e.append('riesgo: fila de actividad inválida'); continue
        cod=a['actividad']
        if not isinstance(cod,str) or not cod.strip() or cod in vistos: e.append('riesgo: actividad duplicada o inválida'); continue
        vistos.add(cod)
        if type(a['n']) is not int or not 1<=a['n']<=meses: e.append(f'riesgo {cod}: n inválido'); continue
        if not isinstance(a['nivel'],str) or a['nivel'] not in NIVELES: e.append(f'riesgo {cod}: nivel inválido')
        if a['r2_ajustado'] is not None and (not _numero(a['r2_ajustado']) or a['r2_ajustado']>1+1e-10): e.append(f'riesgo {cod}: R2 inválido')
        if a['metodo']=='REGRESION':
            regs+=1
            if a['nivel']!='sustentado' or a['n']<6 or not isinstance(a['inductor'],str) or not a['inductor'].strip() or a['triangular'] is not None or not all(_numero(a[k]) for k in ('fijo','variable_por_unidad','se_residual','r2_ajustado')) or a['variable_por_unidad']<=0 or a['se_residual']<=0 or a['r2_ajustado']<.70: e.append(f'riesgo {cod}: regresión no sustentada o inválida')
        elif a['metodo']=='TRIANGULAR':
            t=a['triangular']
            if any(a[k] is not None for k in ('inductor','fijo','variable_por_unidad','se_residual')) or not isinstance(t,dict) or set(t)!={'a','m','b','fuente'} or not all(_numero(t[k]) for k in ('a','m','b')) or not t['a']<=t['m']<=t['b'] or not isinstance(t['fuente'],str) or not t['fuente'].strip() or (a['n']<6 and 'juicio' not in t['fuente'].casefold()): e.append(f'riesgo {cod}: triangular inválida o sin juicio')
        else: e.append(f'riesgo {cod}: método inválido')
    if isinstance(b['metodo_rho'],str) and 'juicio' in b['metodo_rho'].casefold():
        if regs>=3: e.append('riesgo: rho de juicio con tres o más regresiones')
        if not isinstance(b['faltantes'],list) or not any(isinstance(x,str) and 'rho' in x.casefold() for x in b['faltantes']): e.append('riesgo: rho de juicio no declarado en faltantes')
    elif regs<3: e.append('riesgo: menos de tres regresiones requiere rho de juicio declarado')
    return e


def muestras(b, cantidades, *, seleccionar=None, rho=None, n=10000, semilla=20261201):
    """Una fila por actividad. X solo en el inductor publicado; triangular no escala por X."""
    filas=[x for x in b['actividades'] if seleccionar is None or x['actividad'] in seleccionar]
    if not filas: raise ValueError('Riesgo: sin actividades para simular')
    z,u=uniformes(n,len(filas),semilla,b['rho_comun'] if rho is None else rho)
    x=np.empty_like(z)
    for i,a in enumerate(filas):
        if a['metodo']=='REGRESION':
            q=cantidades.get(a['actividad']);
            if not _numero(q) or q<0: raise ValueError(a['actividad']+': falta cantidad en inductor '+a['inductor'])
            x[:,i]=a['fijo']+a['variable_por_unidad']*q+a['se_residual']*z[:,i]
        else:
            t=a['triangular']; x[:,i]=triangular(u[:,i],t['a'],t['m'],t['b'])
    return filas,x


def vista(b,ref):
    if not b['actividades']: return None
    filas,x=muestras(b,ref); r=resumir(x,[a['actividad'] for a in filas]); info={a['actividad']:a for a in filas}
    for a in r['actividades']:
        f=info[a['actividad']]; a.update(metodo=f['metodo'],inductor=f['inductor'],cantidad_referencia=ref.get(a['actividad']))
    r['sensibilidad']=[dict(rho=rho,**resumen(muestras(b,ref,rho=rho)[1].sum(axis=1))) for rho in (0,b['rho_comun'],.6)]
    r['lectura']='Escenario mensual de actividades cubiertas, con cantidades del último mes activo de calibración; no es costo total de empresa ni pronóstico de demanda. Normal sin truncar según M34.'
    r['calibracion']=b['calibracion']; r['faltantes']=b['faltantes']; return r


def publicar(libro,h,prev,emp,per,reglas,medidas,params):
    config=configuracion(params,emp,per)
    if config is None: return None,None
    s=historia_actividades.extraer(libro,h,prev,emp,config['desde'],config['hasta'],reglas,medidas,config['recursos_tarifa'])
    b,ref=calibrar(s,**config)
    return b,vista(b,ref)


def cotizar(resultado, medidas, cantidades, costo):
    """Asignación de incertidumbre mensual a un pedido, no una calibración por OT.

    El costo ABC ya incluye las actividades. Se añade solo la desviación de su
    bolsa mensual simulada respecto de su esperanza, imputando la fracción del
    criterio vigente que ocupa el pedido respecto al último mes comparable.
    La triangular de la bolsa no depende del volumen. No extrapola fracciones >1.
    """
    b=(resultado.get('planeamiento') or {}).get('riesgo')
    if not b: return None
    reglas={f['actividad']:f['inductor'] for f in resultado['planeamiento']['tasas']}
    emp=resultado.get('empresa',{}).get('codigo'); c=b['calibracion']
    med=[m for m in medidas if m.get('MED_NIVEL')=='OBJ' and m.get('MED_EMP') in (None,'',emp) and c['desde']<=str(m.get('MED_PER'))<=c['hasta']]
    ps=sorted({str(m['MED_PER']) for m in med},reverse=True)
    refs={}; participaciones={}; omisiones=[]; esperanzas={}
    for a in b['actividades']:
        cod=a['actividad']; q=cantidades.get(cod,0)
        if not q: continue
        if not _numero(q) or q<0: raise ValueError('Riesgo: cantidad del pedido inválida')
        vigente=reglas.get(cod)
        elegido=criterio(cod,a['inductor']) if a['metodo']=='REGRESION' else None
        for p in ps:
            ss=inductores.series_desde_medidas(med,[p],emp)
            v=serie_inductor(ss,vigente) if vigente else None
            x=serie_inductor(ss,elegido) if elegido else None
            if not v or v[0]<=0 or (elegido and (not x or x[0]<0)): continue
            if q>v[0]+1e-9:
                omisiones.append(cod+': pedido excede volumen mensual de referencia; sin extrapolación'); break
            refs[cod]=float(x[0]) if elegido else 0.
            participaciones[cod]=dict(fraccion=float(q/v[0]),periodo=p,criterio=vigente,cantidad_pedido=float(q),cantidad_mensual=float(v[0]))
            if elegido: esperanzas[cod]=a['fijo']+a['variable_por_unidad']*refs[cod]
            else:
                t=a['triangular']; esperanzas[cod]=(t['a']+t['m']+t['b'])/3
            break
        else: omisiones.append(cod+': no hay medida mensual comparable en calibración')
    omisiones.extend(a+': sin riesgo publicado' for a,q in sorted(cantidades.items()) if q and a not in {f['actividad'] for f in b['actividades']})
    if not participaciones: return None
    filas,x=muestras(b,refs,seleccionar=participaciones)
    cods=[a['actividad'] for a in filas]
    total=float(costo)+(x-np.array([esperanzas[a] for a in cods]))@np.array([participaciones[a]['fraccion'] for a in cods])
    s=resumen(total,float(costo))
    return dict(costo_p50=round(s['p50'],2),costo_p90=round(s['p90'],2),prob_superar_cotizado=s['prob_superar'],
                rho_comun=b['rho_comun'],actividades=participaciones,faltantes=omisiones,simulaciones=len(total),
                escenarios_negativos=int(np.sum(total<0)),
                metodo='Costo ABC cotizado + desviaciones de bolsas mensuales R-1 asignadas por fracción del criterio vigente respecto al último mes comparable. La triangular mensual no escala por volumen. Supuesto de imputación, no intervalo calibrado por pedido; materiales y actividades no cubiertas quedan deterministas.')

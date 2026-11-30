"""C39-1: publicación de hechos cerrados. Esquema acordado 29-nov-2026."""
from collections import defaultdict
from hashlib import sha256
import json
import math
import re
from . import niveles
from metodos import valuacion as V


def huella(b):
    return sha256(json.dumps({k:v for k,v in b.items() if k!='huella'},sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def publicar(libro,r,prev,h=None):
    t=niveles._leer(libro,['OBJETO','MEDIDA','COMPONENTE','PRODUCTO_PT','RECURSO','CRITERIO','KARDEX','EVENTO','PARAMETRO'])
    per=r['periodo_actual']; emp=r['empresa']['codigo']; c=r['costos_relevantes']; faltantes=list(c['faltantes'])
    alias=c['aliases']; prod=lambda x:alias.get(x,x)
    objs={str(o['OBJ_NUM']):o for o in t['OBJETO'] if o.get('OBJ_EMP')==emp}
    recs={x['REC_COD'] for x in t['RECURSO']}; comp=set(niveles.recursos_componente(libro))
    medidas=[m for m in t['MEDIDA'] if m.get('MED_EMP') in (None,'',emp) and str(m['MED_PER'])<=per]
    eventos={str(e['EVE_OBJ']) for e in t['EVENTO'] if str(e.get('EVE_PER'))<=per and e.get('EVE_OBJ')}
    reglas={x['origen']:x['inductor'] for x in r['modelo']['reglas'] if x['etapa']=='P4C'}
    unidades={x['CRI_COD']:str(x.get('CRI_UNI') or '').lower() for x in t['CRITERIO']}
    hacts={a:i for a,i in reglas.items() if unidades.get(i) in ('h','hora','horas','hr','hrs')}
    recetas=[]
    for f in t['COMPONENTE']:
        if f.get('CMP_EMP') not in (None,'',emp): continue
        rec=f['CMP_REC']; recetas.append(dict(producto=prod(f['CMP_PRO']),insumo=rec,tipo='COMPONENTE' if rec in comp else 'MATERIAL',cantidad=float(f['CMP_CAN_EST']),merma=float(f.get('CMP_MERMA') or 0)/100,fuente='COMPONENTE'))
    copro=defaultdict(set)
    for f in t['PRODUCTO_PT']: copro[f['PPT_PRO']].add(f['PPT_REC'])
    for p,rs in sorted(copro.items()):
        if len(rs)>1: faltantes.append(f'{p}: coproductos {", ".join(sorted(rs))}; no hay receta independiente de cada salida')
    ultimos=sorted({str(m['MED_PER']) for m in medidas})[-6:]
    for a,i in sorted(reglas.items()):
        grupos=defaultdict(list)
        for m in medidas:
            o=objs.get(str(m['MED_DEST'])); pm=str(m['MED_PER']); n=m['MED_NIVEL']
            if o and m['MED_CRIT']==i and (n=='EST' and pm==per or n=='OBJ' and pm in ultimos):
                grupos[prod(o['OBJ_PRO'])].append((pm,n,str(m['MED_DEST']),float(m['MED_CAN'])))
        for p,filas in sorted(grupos.items()):
            est=[f for f in filas if f[1]=='EST']; fs=est or [f for f in filas if f[1]=='OBJ']
            can=sum(float(objs[o]['OBJ_CAN']) for _,o in {(f[0],f[2]) for f in fs})
            if can>0: recetas.append(dict(producto=p,insumo=a,tipo='ACTIVIDAD',cantidad=round(sum(f[3] for f in fs)/can,8),merma=0.,fuente='MEDIDA EST' if est else f'HISTORIA {len({f[0] for f in fs})} meses'))
    abiertas=[]; faltantes.append('fecha_compromiso: no registrada en el libro')
    for ot,o in sorted(objs.items()):
        if ot not in eventos: continue
        fin=str(o.get('OBJ_FEC_TER') or ''); cerrado=o.get('OBJ_EST')=='T' and (not fin or fin[:6]<=per.replace('-',''))
        if cerrado: continue
        h={}
        for a,i in hacts.items():
            ms=[m for m in medidas if m['MED_CRIT']==i and str(m['MED_DEST'])==ot]
            if not ms: continue
            est=[float(m['MED_CAN']) for m in ms if m['MED_NIVEL']=='EST']
            if not est: faltantes.append(f'{ot}/{a}: falta EST de horas pendientes'); continue
            real=sum(float(m['MED_CAN']) for m in ms if m['MED_NIVEL']=='OBJ')
            h[a]=max(0,est[-1]-real)
        valor=next((x['costo_total'] for x in r['objetos'] if x['codigo']==ot),None)
        if valor is None: faltantes.append(f'{ot}: valor en proceso no disponible; orden no publicada'); continue
        abiertas.append(dict(ot=ot,producto=prod(o['OBJ_PRO']),cantidad=float(o['OBJ_CAN']),valor_en_proceso=valor,pendiente_h=h,fecha_compromiso=None))
    capacidad=[]; tasas=[]
    for a in r['fundamento']['actividades']:
        cod=a['codigo']; i=reglas.get(cod)
        if a.get('tasa') is not None and i: tasas.append(dict(actividad=cod,periodo=per,tasa=a['tasa'],base='REAL',inductor=i))
        if cod not in hacts: continue
        cap=a.get('capacidad_practica')
        if cap is None: faltantes.append(f'{cod}: falta MEDIDA CAP'); continue
        comprometida=sum(o['pendiente_h'].get(cod,0) for o in abiertas)
        if comprometida>cap: faltantes.append(f'sobrecompromiso en {cod}')
        capacidad.append(dict(actividad=cod,recurso=None,periodo=per,practica_h=cap,comprometida_h=comprometida,libre_h=max(0,cap-comprometida),ocio_h=max(0,a.get('ocio_horas') or 0),fuente='MEDIDA CAP'))
    ent=prev['COMPONENTES']['ENTRADAS']; movs=[]
    for x in t['KARDEX']:
        if str(x['KDX_PER'])>per: continue
        e,l,alm=x['KDX_EVE'],x['KDX_LIN'],x['KDX_ALM']; v=ent.get(f'{e}-{l}-{alm}',{}).get('valor')
        movs.append(dict(KDX_EVE=e,KDX_LIN=l,ALMACEN=alm,RECURSO=x['KDX_REC'],KDX_CAN=x['KDX_CAN'],KDX_VAL=x['KDX_VAL'] if v is None else v,KDX_TRX=x['KDX_TRX'],FECHA=x['KDX_FEC']))
    stock=[]
    for (rec,alm),g in V._simular({'(sin MCD) KARDEX':movs}).items():
        q,v=g['can'],g['val']; stock.append(dict(recurso=rec,almacen=alm,cantidad=round(float(q),8),valor=round(float(v),2),costo_unitario=round(float(v/q),6) if q else 0.))
    b=dict(version='C39-1',periodo_base=per,capacidad=sorted(capacidad,key=lambda x:x['actividad']),recetas=sorted(recetas,key=lambda x:(x['producto'],x['tipo'],x['insumo'])),ordenes_abiertas=abiertas,stock=stock,tasas=sorted(tasas,key=lambda x:x['actividad']),costos_unitarios=c['costos_unitarios'],faltantes=sorted(set(faltantes)))
    if r.get('sintesis')=='REAL':
        from . import riesgo
        cfg=riesgo.configuracion(t['PARAMETRO'],emp,per)
        if cfg is not None:
            if h is None:
                import puerto_lectura as P
                from metodos import reparto_etapas as R
                h=P.leer_conceptos(libro,R.CONSUME)
            bloque,vista=riesgo.publicar(libro,h,prev,emp,per,reglas,medidas,t['PARAMETRO'])
            b['riesgo']=bloque
            if vista is not None: r['costo_estocastico']=vista
    b['huella']=huella(b); return b


def validar(b,modelo=None):
    e=[]
    campos={'capacidad':('actividad','recurso','periodo','practica_h','comprometida_h','libre_h','ocio_h','fuente'),'recetas':('producto','insumo','tipo','cantidad','merma','fuente'),'ordenes_abiertas':('ot','producto','cantidad','valor_en_proceso','pendiente_h','fecha_compromiso'),'stock':('recurso','almacen','cantidad','valor','costo_unitario'),'tasas':('actividad','periodo','tasa','base','inductor'),'costos_unitarios':('producto','variable','fijo_especifico','completo')}
    if not isinstance(b,dict) or b.get('version')!='C39-1' or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',str(b.get('periodo_base'))): return ['C39: versión o periodo inválido']
    for k,ks in campos.items():
        if not isinstance(b.get(k),list) or any(not isinstance(x,dict) or set(x)!=set(ks) for x in b[k]): e.append(f'C39: estructura {k}')
    if not isinstance(b.get('faltantes'),list) or any(not isinstance(x,str) for x in b['faltantes']): e.append('C39: faltantes')
    if e: return e
    def num(x): return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>=0
    ns={'capacidad':('practica_h','comprometida_h','libre_h','ocio_h'),'recetas':('cantidad','merma'),'ordenes_abiertas':('cantidad','valor_en_proceso'),'stock':('cantidad','valor','costo_unitario'),'tasas':('tasa',),'costos_unitarios':('variable','fijo_especifico','completo')}
    for k,ks in ns.items():
        if any(not num(x[j]) for x in b[k] for j in ks): e.append(f'C39: número inválido en {k}')
    if e: return e
    for x in b['capacidad']:
        if abs(x['libre_h']-max(0,x['practica_h']-x['comprometida_h']))>.01000001 or x['fuente']!='MEDIDA CAP': e.append('C39: capacidad incoherente')
        if x['comprometida_h']>x['practica_h'] and not any('sobrecompromiso' in f and x['actividad'] in f for f in b['faltantes']): e.append('C39: sobrecompromiso sin aviso')
    for x in b['ordenes_abiertas']:
        if not isinstance(x['pendiente_h'],dict) or any(not num(q) for q in x['pendiente_h'].values()): e.append('C39: pendiente_h inválido')
    grafo=defaultdict(set)
    for x in b['recetas']:
        if x['tipo'] not in ('MATERIAL','COMPONENTE','ACTIVIDAD'): e.append('C39: tipo inválido')
        elif x['tipo']=='COMPONENTE': grafo[x['producto']].add(x['insumo'])
        elif x['tipo']=='ACTIVIDAD' and not (x['fuente']=='MEDIDA EST' or re.fullmatch(r'HISTORIA [1-6] meses',x['fuente'])): e.append('C39: fuente actividad inválida')
    def visita(n,camino):
        if n in camino: return True
        return any(visita(h,camino|{n}) for h in grafo.get(n,()))
    if any(visita(n,set()) for n in grafo): e.append('C39: ciclo de recetas')
    if any(x['base'] not in ('REAL','PROYECTADA') for x in b['tasas']): e.append('C39: base de tasa inválida')
    if modelo:
        recursos={x['codigo'] for x in modelo.get('recursos',[]) if 'codigo' in x}; actividades={x['codigo'] for x in modelo.get('actividades',[]) if 'codigo' in x}
        for x in b['recetas']:
            universo=actividades if x['tipo']=='ACTIVIDAD' else recursos
            if universo and x['insumo'] not in universo: e.append(f"C39: insumo desconocido {x['insumo']}")
    if 'riesgo' in b:
        from .riesgo import validar as validar_riesgo
        e.extend(validar_riesgo(b['riesgo'],b['periodo_base']))
        if modelo and isinstance(b['riesgo'],dict) and isinstance(b['riesgo'].get('actividades'),list):
            universo={x['codigo'] for x in modelo.get('actividades',[]) if 'codigo' in x}
            if universo and any(isinstance(x,dict) and x.get('actividad') not in universo for x in b['riesgo']['actividades']): e.append('C39: riesgo de actividad desconocida')
    if b.get('huella')!=huella(b): e.append('C39: huella inválida')
    return e

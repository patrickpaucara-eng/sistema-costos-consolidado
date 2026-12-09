"""A04.3: reconcile declared physical decomposition of native mixed quote.
No quantities are inferred from amounts; shared occurrences counted once.
Current-period scenario only; never certifies firm price or empirical coverage.
"""
from decimal import Decimal, InvalidOperation
import json

SCHEMA = 'REYNA_A04_MIXTO_QT_v1'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def number(x):
    require(type(x) in (int,float), 'Magnitud física no numérica')
    try: d=Decimal(str(x))
    except InvalidOperation: raise ValueError('Magnitud inválida') from None
    require(d.is_finite() and 0 <= d <= Decimal('1e18'), 'Magnitud fuera de límite')
    return d

def cents(x):
    v=number(x)*100
    require(v==v.to_integral_value(), 'Importe no expresado en céntimos exactos')
    return int(v)

def centint(x):
    require(type(x) is int and 0 <= x <= 10**20, 'Céntimos inválidos')
    return x

def txt(x):
    require(isinstance(x,str) and bool(x.strip()) and len(x)<=250, 'Identidad/procedencia ausente')
    return x

def es_mixto(q):
    return any(isinstance(x,dict) and x.get('tipo')=='componente' for x in q.get('lineas',[]))

def fuente_nativa(q,ctx):
    base=ctx['periodo_base']
    require(ctx['moneda']=='PEN' and ctx['periodos_objetivo']==[base] and q['periodo_base']==base, 'Mixto sin valoración física futura nativa: no extrapolar')
    require(q.get('producto')==ctx['producto'] and q.get('cotizacion_firme') is False, 'Producto o estado incompatible')
    z=q['cargos_incluidos']; require(z['estado']=='PRELIMINAR_FUENTE_COTEJADA' and z['autorizable'] is False, 'Cargos nativos no conciliados')
    trace=z['traza']; require(trace['autoridad']=='CONFIG_LOCAL_VERIFICADA_NO_AUTENTICA_ACTOR', 'Falta fuente local de cargos')
    d=trace['desglose']; require(d['empresa']==ctx['empresa'] and d['periodo']==base and d['moneda']=='PEN', 'Ámbito nativo incompatible')
    require(trace['alcance']=={k:d[k] for k in ('empresa','periodo','moneda','version','ot')},'Alcance de traza incompatible')
    require(d['modo']=='DESGLOSE_STANDALONE' and d.get('adicionales',[])==[], 'Modalidad incompatible')
    ids={}; sources=set()
    for c in d['cotizaciones']:
        k=txt(c['id']); require(k not in ids and c['desglose_completo'] is True, 'Componente ambiguo/incompleto')
        require(all(c.get(n)==d.get(n) for n in ('empresa','periodo','moneda','version','ot')), 'Versión componente incompatible')
        for s in [c['fuente_base']]+[l['fuente'] for l in c['cargos']]:
            s=txt(s); require(s not in sources,'Fuente monetaria repetida');sources.add(s)
        b=centint(c['base_sin_cargos']); total=centint(c['total'])
        require(b+sum(centint(l['importe']) for l in c['cargos'])==total,'Standalone no concilia')
        ids[k]=c
    lines=q['lineas']; require(isinstance(lines,list) and len(lines)==len(ids)>0,'Líneas nativas incompletas')
    seen=set()
    for l in lines:
        k=l['id_linea']; require(l['tipo']=='componente' and k in ids and k not in seen,'Identidad componente incompatible');seen.add(k)
        require(cents(l['importe'])==ids[k]['total'] and number(l['cantidad'])>0,'Componente nativo no concilia')
    groups={}; members={}; executions=trace['ejecuciones']
    occ={};physical=set()
    for row in trace['ocurrencias']:
        g=txt(row['grupo']);fid=txt(row['id_fisico']);require(g not in occ and fid not in physical,'Ocurrencia física repetida');physical.add(fid);occ[g]=row
    for c in ids.values():
        for l in c['cargos']:
            lid=txt(l['id']);require(lid not in members,'Cargo duplicado');members[lid]=l
    all_members=set()
    for g in d['grupos']:
        k=txt(g['id']);require(k not in groups and k in executions and k in occ and g.get('autorizado') is not False,'Ocurrencia incompatible')
        e=executions[k]; ms=g['miembros'];o=occ[k];require(all(o[a]==g[a] for a in ('tipo','operacion','clase','miembros')) and o['fuente']==g['fuente_compatibilidad'],'Ocurrencia física ajena'); require(isinstance(ms,list) and ms and len(ms)==len(set(ms)) and not all_members.intersection(ms),'Miembros duplicados')
        require(set(ms)==set(e['miembros']) and all(m in members for m in ms),'Partición incompleta')
        require(all(members[m]['grupo']==k and all(members[m][a]==g[a] for a in ('tipo','operacion','clase','importe')) for m in ms),'Cargo y grupo incompatibles')
        require(centint(g['importe'])==centint(e['tasa_cent']) and number(e['capacidad'])>0 and sum((number(x) for x in e['miembros'].values()),Decimal(0))<=number(e['capacidad']),'Tarifa o capacidad incompatible')
        txt(e['unidad']);txt(e['fuente']);all_members.update(ms);groups[k]=g
    require(set(groups)==set(executions)==set(occ) and all_members==set(members),'Ocurrencias omitidas')
    bruto=sum(c['total'] for c in ids.values()); base_cent=sum(c['base_sin_cargos'] for c in ids.values()); fijo=sum(g['importe'] for g in groups.values())
    neto=base_cent+fijo
    require((bruto,base_cent,fijo,neto,bruto-neto)==tuple(centint(z[k]) for k in ('bruto','base','cargos_unicos','neto','eliminado')),'Conservación monetaria fallida')
    require(cents(q['costo_pedido'])==cents(q['total'])==neto and cents(q['costo_standalone_bruto'])==bruto,'Total nativo distinto')
    return d,ids,groups,fijo

def universe(quote,context,evidence):
    d,components,groups,fixed=fuente_nativa(quote,context)
    require(isinstance(evidence,dict) and set(evidence)=={'schema','empresa','periodo','version','ot','moneda','componentes'} and evidence['schema']==SCHEMA,'Descomposición física requerida')
    require(all(evidence[k]==d[k] for k in ('empresa','periodo','version','ot','moneda')),'Descomposición ajena al ámbito nativo')
    nominal={}; seen=set(); sources=set(); period=d['periodo']
    require(isinstance(evidence['componentes'],list) and len(evidence['componentes'])==len(components),'Cobertura de componentes incompleta')
    for c in evidence['componentes']:
        require(isinstance(c,dict) and set(c)=={'id_linea','fuente_base','lineas'},'Detalle físico incompleto')
        cid=txt(c['id_linea']);require(cid in components and cid not in seen,'Componente desconocido/duplicado');seen.add(cid)
        orig=components[cid];require(c['fuente_base']==orig['fuente_base'],'Fuente base no coincide')
        rows=c['lineas'];require(isinstance(rows,list) and len(rows)<=500,'Filas físicas inválidas')
        subtotal=0
        for r in rows:
            require(isinstance(r,dict) and set(r)=={'id','tipo','codigo','unidad','cantidad','tasa','importe','fuente'},'Línea física incompleta')
            rid=txt(r['id']);src=txt(r['fuente']);require(src not in sources,'Hecho físico duplicado');sources.add(src)
            kind=r['tipo'];require(kind in ('actividad','material'),'No usar costo agregado o cargo como Q/T')
            unit=txt(r['unidad']);require('%' not in unit and unit.lower() not in ('pen','soles','s/','importe'),'Unidad no física')
            code=txt(r['codigo']);q,t=number(r['cantidad']),number(r['tasa']);value=cents(r['importe'])
            require(q*t*100==value,'Q×T no concilia importe físico')
            key=json.dumps(['componente',cid,rid,kind,code,period,period],ensure_ascii=False,separators=(',',':'))
            require(key not in nominal,'Ocurrencia física duplicada')
            nominal[key]={'codigo':code,'tipo':kind,'unidad':unit,'cantidad':float(q),'tasa':float(t),'desde':period,'hasta':period,'id_linea':cid,'fuente':src}
            subtotal+=value
        require(subtotal==orig['base_sin_cargos'],'Base física no concilia standalone sin cargos')
    require(nominal and len(nominal)<=500,'Universo físico vacío o fuera de límite')
    # Shared prep/transport are fixed only under the existing law's explicit fijo_constante flag.
    # They are not inserted again into component bases or simulated as independent copies.
    return nominal,fixed/100

def borrador(quote,context):
    d,components,groups,fixed=fuente_nativa(quote,context)
    return {'schema':SCHEMA,**{k:d[k] for k in ('empresa','periodo','version','ot','moneda')},'componentes':[{'id_linea':k,'fuente_base':c['fuente_base'],'lineas':[]} for k,c in components.items()]},fixed/100

"""Proyección granular: clona hechos y ejecuta el motor sin modificar el libro."""
from collections import defaultdict
from copy import deepcopy
from math import ceil, isfinite
from pathlib import Path

from metodos import reparto_etapas as R
from .flujo import valor_linea


def _es_num(v):
    try: float(v); return v not in (None, '') and not isinstance(v, bool)
    except (TypeError, ValueError): return False
from .analisis import pronostico_puntual


def _mes(per, delta):
    year, month = map(int, per.split('-'))
    n = year*12 + month - 1 + delta
    return f'{n//12:04d}-{n%12+1:02d}'


def _factor(value, h, periodo):
    if isinstance(value, list):
        if not value: raise ValueError('La lista de factores no puede estar vacía')
        value = value[h-1] if h <= len(value) else value[-1]
    if isinstance(value, dict): value = value.get(periodo, value.get(str(h), value.get(h, 1)))
    value = float(value)
    if not isfinite(value) or value < 0: raise ValueError('Los factores deben ser finitos y no negativos')
    return value


def _pronosticar(serie, meses):
    if not serie or not serie[-1]: return [1.0]*meses
    forecast, _ = pronostico_puntual(serie, meses)
    return [max(0.0, float(x)/float(serie[-1])) for x in forecast]


def proyectar_hechos(hechos, previos, empresa, periodo_base, objetos, recursos, criterios, ventas, factores, h=1, bloques=(), estandares=None):
    """Proyecta un mes desde hechos y retorna los resultados del motor; no altera los argumentos."""
    future = _mes(periodo_base,h); source = deepcopy(hechos); previous = deepcopy(previos)
    obj_info = {str(o['OBJ_NUM']):o for o in objetos}
    base_result = R.interno(hechos, {'PER':periodo_base,'EMP':empresa}, previos)
    base_orders = {str(k):v for k,v in base_result.items() if str(k) in obj_info}
    ids = {oid:f'{oid}@{future}' for oid in base_orders}
    products = {oid:str(obj_info[oid]['OBJ_PRO']) for oid in ids}
    allf = {}
    for kind in ('vol','pre','pv'):
        allf[kind] = {str(k):_factor(v,h,future) for k,v in (factores.get(kind) or {}).items()}
    vol = lambda p: allf['vol'].get(p,1.0)
    pre = lambda r: allf['pre'].get(r,1.0)
    weights = {oid:sum(float(x) for x in values.values()) for oid,values in base_orders.items()}
    denom = sum(weights.values()); g = sum(weights[o]*vol(products[o]) for o in ids)/denom if denom else 1.0
    recs = {str(x['REC_COD']):x for x in recursos}
    types = {str(x['CODIGO']):str(x.get('ELEMENTO_COSTO') or '') for x in hechos['(sin MCD) TIPO_RECURSO']}
    rec_types = {str(x['CODIGO']):types.get(str(x['TIPO_RECURSO']),'') for x in hechos['RECURSO']}
    def frac(code):
        row = recs.get(code,{}); mode = str(row.get('REC_COMPORT') or '').strip().upper()
        if mode == 'V': return 1.0
        if mode == 'F': return 0.0
        if mode == 'M':
            try: pct = float(row.get('REC_PCT_VAR'))
            except (TypeError, ValueError): raise ValueError(f'Porcentaje variable inválido de {code}') from None
            if not isfinite(pct) or not 0 <= pct <= 100: raise ValueError(f'Porcentaje variable inválido de {code}')
            return pct/100
        if mode: raise ValueError(f'Comportamiento inválido de {code}')
        return 1.0 if rec_types.get(code) in ('MAT','MD') else 0.0
    events = {str(e['NUMERO']):e for e in hechos['EVENTO'] if str(e.get('PERIODO'))==periodo_base and e.get('EMPRESA')==empresa}
    eid = {key:f'P{h}-{key}' for key in events}
    for key, e in events.items():
        new=deepcopy(e); new['NUMERO']=eid[key];new['PERIODO']=future
        if new.get('OBJETO') is not None:
            oid=str(new['OBJETO'])
            if oid not in ids: continue
            new['OBJETO']=ids[oid]
        source['EVENTO'].append(new)
    clone_lines=[]; factors_line={}; q_tot=defaultdict(float)          # consumo base por (orden, recurso), para el estándar aprendido
    for line in hechos['(sin MCD) LINEA']:
        ev=events.get(str(line['EVENTO']))
        if ev and ev.get('OBJETO') is not None: q_tot[(str(ev['OBJETO']),str(line['RECURSO']))]+=float(line.get('CANTIDAD') or 0)
    for line in hechos['(sin MCD) LINEA']:
        old=str(line['EVENTO'])
        if old not in eid: continue
        ev=events[old]; oid=str(ev['OBJETO']) if ev.get('OBJETO') is not None else None
        if oid is not None and oid not in ids: continue
        rec=str(line['RECURSO']); mix=frac(rec); scale=1-mix+mix*(vol(products[oid]) if oid else g)
        std=(estandares or {}).get((products[oid],rec)) if oid else None      # C22: consumo aprendido (APLICADO y vigente) por unidad buena
        q0=q_tot.get((oid,rec),0.0) if oid else 0.0
        if std and q0: scale=float(std)*float(obj_info[oid].get('OBJ_CAN') or 0)*vol(products[oid])/q0
        new=deepcopy(line);new['EVENTO']=eid[old];new['CANTIDAD']=float(line.get('CANTIDAD') or 0)*scale
        if line.get('COSTO_UNITARIO_DOCUMENTO') is not None: new['COSTO_UNITARIO_DOCUMENTO']=float(line['COSTO_UNITARIO_DOCUMENTO'])*pre(rec)
        if _es_num(line.get('LIN_MTO')):                 # C38-2: el monto escala igual que cantidad × costo unitario
            new['LIN_MTO']=float(line['LIN_MTO'])*scale*pre(rec)
            if new.get('COSTO_UNITARIO_DOCUMENTO') is not None and new['CANTIDAD']: new['COSTO_UNITARIO_DOCUMENTO']=new['LIN_MTO']/new['CANTIDAD']
        clone_lines.append(new); factors_line[(old,str(line['NUMERO']))]=(scale*pre(rec),rec)
    units={str(c['CRI_COD']):str(c.get('CRI_UNI') or '') for c in criterios}
    for row in hechos['(sin MCD) MEDIDA']:
        if str(row.get('PERIODO')) != periodo_base or row.get('EMPRESA') != empresa: continue
        new=deepcopy(row);new['PERIODO']=future;level=str(row.get('NIVEL')); dest=str(row.get('DESTINO'))
        if level in ('OBJ',)+R.NIVELES_ESTANDAR:          # K8: el estándar de la orden se proyecta con ella
            if dest not in ids: continue
            new['DESTINO']=ids[dest];new['CANTIDAD']=float(row['CANTIDAD'])*vol(products[dest])
        elif level != 'CAP' and '%' not in units.get(str(row.get('CRITERIO')),''):
            new['CANTIDAD']=float(row['CANTIDAD'])*g
        source['(sin MCD) MEDIDA'].append(new)
    for row in hechos['(sin MCD) OBJETO']:
        if str(row.get('NUMERO')) in ids and row.get('EMPRESA')==empresa:
            new=deepcopy(row);new['NUMERO']=ids[str(row['NUMERO'])];source['(sin MCD) OBJETO'].append(new)
    source['PERIODO'].append({'CODIGO':future,'EMPRESA':empresa,'INICIO':int(future.replace('-','')+'01')})
    cloned_valuation=[]
    for typ,key,concept,value in previos.get('VALUACION_PROMEDIO',[]):
        key=str(key)
        for (old,num),(mult,rec) in factors_line.items():
            prefix=f'{old}-{num}-'
            if key.startswith(prefix):
                cloned_valuation.append((typ,f'{eid[old]}-{num}-'+key[len(prefix):],concept,float(value)*mult if concept=='MONTO' else value));break
    block_info=[]
    chosen={}
    for b in bloques:
        rec=str(b['BLQ_REC']);start=int(b['BLQ_DESDE'])
        if start <= int(future.replace('-','')+'01') and (rec not in chosen or start>int(chosen[rec]['BLQ_DESDE'])): chosen[rec]=b
    for rec,b in chosen.items():
        capacity=float(b['BLQ_CAP']); cost=float(b['BLQ_COSTO'])
        if capacity<=0 or cost<0: raise ValueError(f'Bloque inválido de {rec}')
        rows=[m for m in source['(sin MCD) MEDIDA'] if m.get('PERIODO')==future and m.get('EMPRESA')==empresa and m.get('NIVEL')=='OBJ' and m.get('CRITERIO')==b['BLQ_UNI']]
        if not rows: raise ValueError(f'El bloque {rec} no tiene medidas del inductor')
        required=sum(float(m.get('CANTIDAD') or 0) for m in rows)
        count=ceil(required/capacity);target=count*cost
        selected=[line for line in clone_lines if str(line['RECURSO'])==rec]
        prefixes = [R._clave(line['EVENTO'],line['NUMERO'])+'-' for line in selected]
        is_material = rec_types.get(rec) in ('MAT','MD')
        if is_material:
            current=sum(float(v) for typ,key,concept,v in cloned_valuation if typ=='SALIDA' and concept=='MONTO' and any(key.startswith(p) for p in prefixes))
        else:
            current=sum(float(valor_linea(x, mto='LIN_MTO', can='CANTIDAD', cu='COSTO_UNITARIO_DOCUMENTO', eve='EVENTO', num='NUMERO', contraste=False)) for x in selected)
        if target and current<=0: raise ValueError(f'El bloque {rec} no tiene líneas base valorizadas')
        ratio=target/current if current else 0
        for line in selected:
            if line.get('COSTO_UNITARIO_DOCUMENTO') is not None: line['COSTO_UNITARIO_DOCUMENTO']*=ratio
            if _es_num(line.get('LIN_MTO')): line['LIN_MTO']=float(line['LIN_MTO'])*ratio
        if is_material:
            cloned_valuation = [(typ,key,concept,float(v)*ratio if typ=='SALIDA' and concept=='MONTO' and any(key.startswith(p) for p in prefixes) else v) for typ,key,concept,v in cloned_valuation]
        block_info.append({'recurso':rec,'requerido':required,'bloques':count,'monto':round(target,2)})
    source['(sin MCD) LINEA'].extend(clone_lines)
    previous['VALUACION_PROMEDIO']=list(previos.get('VALUACION_PROMEDIO',[]))+cloned_valuation
    comp=previous.get('COMPONENTES')
    if comp:    # K1: la orden del componente y su consumo se proyectan como en el mes base (el consumo, al costo unitario del mes base)
        comp['LINEAS_ENTRADA']=sorted(set(comp.get('LINEAS_ENTRADA') or ())|{R._clave(eid[old],num) for (old,num) in factors_line
                                                                           if R._clave(old,num) in set(comp.get('LINEAS_ENTRADA') or ())})
        for clave in ('SALIDAS','ORIGEN_SALIDA'):
            extra={}
            for key,v in (comp.get(clave) or {}).items():
                for (old,num) in factors_line:
                    prefix=f'{old}-{num}-'
                    if str(key).startswith(prefix): extra[f'{eid[old]}-{num}-'+str(key)[len(prefix):]]=v; break
            comp[clave]={**(comp.get(clave) or {}),**extra}
        base_prod=(comp.get('PRODUCTORES') or {}).get(periodo_base) or {}
        comp['PRODUCTORES']={**(comp.get('PRODUCTORES') or {})}
        comp.setdefault('PRODUCTORES',{})[future]={ids[o]:v for o,v in base_prod.items() if o in ids}
    if previous.get('CAUSAS'):    # K8 · M33: las paradas con causa de la orden base se proyectan con su volumen
        previous['CAUSAS']={**previous['CAUSAS'],**{(future,c,ids[o]):v*vol(products[o]) for (p_,c,o),v in previos['CAUSAS'].items()
                                                    if p_==periodo_base and o in ids}}
    # La merma en exceso pasada no se proyecta.
    result, aristas, estado = R.correr(source, {'PER':future,'EMP':empresa}, previous)
    output={}
    for old,new in ids.items():
        prod=products[old]; out=output.setdefault(prod,{'producto':prod,'cantidad':0.0,'costo_total':0.0,'ingreso':0.0,'elementos':defaultdict(float)})
        out['cantidad'] += float(obj_info[old].get('OBJ_CAN') or 0)*vol(prod)
        for element,amount in result.get(new,{}).items():
            out['elementos'][element] += float(amount)
    for row in ventas:
        if str(row.get('VTA_PER'))==periodo_base and row.get('VTA_EMP') in (None,'',empresa):
            prod=str(row.get('VTA_REC'));out=output.get(prod)
            if out is not None:out['ingreso'] += float(row.get('VTA_ING') or 0)*vol(prod)*allf['pv'].get(prod,1.0)
    for o in output.values():
        o['elementos']={k:round(v,2) for k,v in o['elementos'].items()};o['costo_total']=round(sum(o['elementos'].values()),2)
        o['cantidad']=round(o['cantidad'],4);o['ingreso']=round(o['ingreso'],2);o['margen']=round(o['ingreso']-o['costo_total'],2)
    items=sorted(output.values(),key=lambda x:x['producto'])
    inverso={new:old for old,new in ids.items()}
    return {'periodo':future,'factores':allf,'productos':items,'desglose':desglose(result,aristas,estado,inverso,products),'total':{'costo_total':round(sum(x['costo_total'] for x in items),2),'ingreso':round(sum(x['ingreso'] for x in items),2),'margen':round(sum(x['margen'] for x in items),2)},'bloques':block_info}


def desglose(final, aristas, estado, nombres=None, productos=None):
    """Costo por recurso, centro, actividad y OT de un mes, desde lo que entregó el motor (A1, decisión 25-nov:
    se pronostican los recursos y el motor arma el resto). Sirve igual para un mes real que para uno proyectado."""
    nombres = nombres or {}; productos = productos or {}
    rec, act = defaultdict(float), defaultdict(float)
    for a in aristas:
        if a.get('org_tipo') == 'REC': rec[str(a['origen'])] += float(a['monto'])
        if a.get('nivel') == 'ACT': act[str(a['destino'])] += float(a['monto'])
    cen = {}
    for clave in ('propio', 'recibido', 'distribuido'):
        for c, v in (estado.get(clave) or {}).items():
            cen.setdefault(str(c), {'propio': 0.0, 'recibido': 0.0, 'distribuido': 0.0})[clave] = round(float(sum(v.values()) if hasattr(v, 'values') else v), 2)
    ots = []
    for o, el in final.items():
        cod = nombres.get(o, o); elementos = {k: round(float(v), 2) for k, v in el.items()}
        ots.append({'orden': cod, 'producto': productos.get(cod), 'elementos': elementos, 'costo_total': round(sum(elementos.values()), 2)})
    return {'recursos': [{'recurso': k, 'monto': round(v, 2)} for k, v in sorted(rec.items())],
            'centros': [{'centro': k, **v} for k, v in sorted(cen.items())],
            'actividades': [{'actividad': k, 'monto': round(v, 2)} for k, v in sorted(act.items())],
            'ordenes': sorted(ots, key=lambda x: x['orden'])}


def proyectar_granular(libro, emp, meses=6, factores=None, carpeta_aprendizaje=None, hasta=None, _cache=None):
    """Calcula escenarios futuros sobre copias temporales en memoria del último periodo."""
    import puerto_lectura as P
    from openpyxl import load_workbook
    from .resultados import calcular_periodos, previos
    if isinstance(meses,bool) or not isinstance(meses,int) or not 1 <= meses <= 24: raise ValueError('Meses debe estar entre 1 y 24')
    book=Path(libro)
    data=P.leer(book,['RECURSO','CRITERIO','OBJETO','VENTA','PERIODO'])
    wb=load_workbook(book,read_only=True,data_only=True)
    try:
        if 'BLOQUE' in wb.sheetnames:
            rows=list(wb['BLOQUE'].values); blocks=[dict(zip(rows[0],row)) for row in rows[1:] if row and row[0]] if rows else []
        else: blocks=[]
    finally: wb.close()
    per=sorted(str(p['PER_COD']) for p in data['PERIODO'] if p.get('PER_EMP') in (None,'',emp))
    if not per: raise ValueError('La empresa no tiene periodos')
    if hasta is not None: per=[x for x in per if x<=hasta]          # A2: proyectar como si estuviéramos en «hasta»
    if not per: raise ValueError('No hay historia hasta ese periodo')
    last=per[-1]; por,h=_cache or calcular_periodos(book,emp); prev=previos(book)
    objects={str(o['OBJ_NUM']):o for o in data['OBJETO'] if o.get('OBJ_EMP') in (None,'',emp)}
    vol_hist=defaultdict(lambda:defaultdict(float)); price_hist=defaultdict(lambda:defaultdict(list)); sale_hist=defaultdict(lambda:defaultdict(lambda:[0.0,0.0]))
    for p in per:
        for oid in por.get(p,{}):
            o=objects.get(str(oid))
            if o: vol_hist[str(o['OBJ_PRO'])][p]+=float(o.get('OBJ_CAN') or 0)
    events={str(e['NUMERO']):e for e in h['EVENTO'] if e.get('EMPRESA')==emp and str(e.get('PERIODO')) in per}
    valuation={str(k):float(v) for typ,k,c,v in prev.get('VALUACION_PROMEDIO',[]) if typ=='SALIDA' and c=='MONTO'}
    for line in h['(sin MCD) LINEA']:
        event=events.get(str(line['EVENTO']))
        if not event:continue
        p=str(event['PERIODO']);rec=str(line['RECURSO']);qty=float(line.get('CANTIDAD') or 0)
        if qty<=0:continue
        if event.get('OBJETO'):
            prefix=R._clave(line['EVENTO'],line['NUMERO'])+'-'
            v=next((x for k,x in valuation.items() if k.startswith(prefix)),None)
            if v is not None:price_hist[rec][p].append(v/qty);continue
        if line.get('COSTO_UNITARIO_DOCUMENTO') is not None:price_hist[rec][p].append(float(line['COSTO_UNITARIO_DOCUMENTO']))
    for v in data['VENTA']:
        p=str(v.get('VTA_PER'));prod=str(v.get('VTA_REC'))
        if p in per and v.get('VTA_EMP') in (None,'',emp):
            sale_hist[prod][p][0]+=float(v.get('VTA_CAN') or 0);sale_hist[prod][p][1]+=float(v.get('VTA_ING') or 0)
    defaults={'vol':{},'pre':{},'pv':{}}
    for prod, vals in vol_hist.items():defaults['vol'][prod]=_pronosticar([vals[p] for p in per if p in vals],meses)
    for rec, vals in price_hist.items():defaults['pre'][rec]=_pronosticar([sum(vals[p])/len(vals[p]) for p in per if vals.get(p)],meses)
    for prod, vals in sale_hist.items():defaults['pv'][prod]=_pronosticar([vals[p][1]/vals[p][0] for p in per if p in vals and vals[p][0]],meses)
    for kind,rows in (factores or {}).items():
        if kind not in defaults or not isinstance(rows,dict):raise ValueError('Factores inválidos')
        defaults[kind].update(rows)
    from .aprendizaje import estandar_vigente, mes_siguiente
    stds={}
    for prod in {str(o['OBJ_PRO']) for o in objects.values()}:
        for rec in price_hist:
            try: x=estandar_vigente(emp,prod,rec,mes_siguiente(last),carpeta_aprendizaje)
            except (OSError,ValueError): x=None
            if x and x[0] is not None: stds[(prod,rec)]=x[0]
    def run(factors,h):return proyectar_hechos(hh,prev,emp,last,data['OBJETO'],data['RECURSO'],data['CRITERIO'],data['VENTA'],factors,h,blocks,stds)
    hh=h
    outputs=[run(defaults,i) for i in range(1,meses+1)]
    base=outputs[0]['total']['margen']; sensitivity=[]
    for kind, entries in defaults.items():
        for name,val in entries.items():
            current=_factor(val,1,outputs[0]['periodo']);delta=[]
            for mult in (1.1,.9):
                f=deepcopy(defaults);f[kind][name]=current*mult
                delta.append(round(run(f,1)['total']['margen']-base,2))
            sensitivity.append({'factor':f'{kind}:{name}','mas':delta[0],'menos':delta[1]})
    sensitivity.sort(key=lambda x:max(abs(x['mas']),abs(x['menos'])),reverse=True)
    return {'base':last,'meses':outputs,'sensibilidad':sensitivity,'bloques':outputs[0]['bloques']}


MODELOS = ('sistema', 'ultimo_valor', 'promedio_3')
_NOMBRE = {'sistema': 'el sistema', 'ultimo_valor': 'el último valor real', 'promedio_3': 'el promedio de los 3 últimos reales'}


def _medidas(pares):
    """MAE, WAPE y sesgo de pares (real, proyectado). Sesgo = promedio(real − proyectado): positivo = subestima."""
    if not pares:
        return {'n': 0, 'mae': None, 'wape_pct': None, 'sesgo': None, 'motivo': 'No hay meses comparables.'}
    err = [r - p for r, p in pares]; base = sum(abs(r) for r, _ in pares)
    out = {'n': len(pares), 'mae': round(sum(abs(e) for e in err)/len(err), 2), 'wape_pct': None,
           'sesgo': round(sum(err)/len(err), 2), 'motivo': None}
    if base: out['wape_pct'] = round(sum(abs(e) for e in err)/base*100, 2)
    else: out['motivo'] = 'WAPE indefinido: la suma de los costos reales es 0.'
    return out


def _ganador(modelos):
    """Modelo de menor WAPE y por cuánto le gana al siguiente; empate o falta de dato dicho con texto."""
    w = {k: v['wape_pct'] for k, v in modelos.items() if v['wape_pct'] is not None}
    if not w:
        motivo = next((v['motivo'] for v in modelos.values() if v['motivo']), 'No hay meses comparables.')
        return {'modelo': None, 'ganadores': [], 'ventaja_puntos': None, 'sistema_gana': None, 'texto': f'No se puede decidir: {motivo}'}
    mejor = min(w.values()); ganadores = [k for k in MODELOS if k in w and abs(w[k]-mejor) < 1e-9]
    resto = sorted(v for k, v in w.items() if k not in ganadores)
    ventaja = round(resto[0]-mejor, 2) if resto else None
    ing = [w[k] for k in ('ultimo_valor', 'promedio_3') if k in w]
    gana_sis = None if 'sistema' not in w or not ing else w['sistema'] < min(ing) - 1e-9
    if len(ganadores) > 1:
        texto = 'Empate en WAPE ' + f'{mejor:.2f} %' + ' entre ' + ' y '.join(_NOMBRE[k] for k in ganadores) + '.'
    else:
        texto = f'Gana {_NOMBRE[ganadores[0]]}: WAPE {mejor:.2f} %' + (f', {ventaja:.2f} puntos menos que el siguiente.' if ventaja is not None else '.')
    if gana_sis is False: texto += ' El sistema no le gana al modelo ingenuo.'
    return {'modelo': ganadores[0] if len(ganadores) == 1 else 'empate', 'ganadores': ganadores, 'wape_pct': mejor,
            'ventaja_puntos': ventaja, 'sistema_gana': gana_sis, 'texto': texto}


def _comparar(filas):
    """Evalúa los tres modelos sobre las MISMAS filas (las que tienen pronóstico de los tres)."""
    comunes = [f for f in filas if all(f.get(k) is not None for k in ('proyectado', 'ingenuo_ultimo', 'ingenuo_prom3'))]
    faltan = [f"{f['periodo']}{' ' + f['producto'] if f.get('producto') else ''}: {f.get('motivo_ingenuo') or 'sin pronóstico'}"
              for f in filas if f not in comunes]
    modelos = {'sistema': _medidas([(f['real'], f['proyectado']) for f in comunes]),
               'ultimo_valor': _medidas([(f['real'], f['ingenuo_ultimo']) for f in comunes]),
               'promedio_3': _medidas([(f['real'], f['ingenuo_prom3']) for f in comunes])}
    return {'comparables': len(comunes), 'sin_historia': faltan, 'modelos': modelos, 'gana': _ganador(modelos),
            'sistema_todas_las_filas': _medidas([(f['real'], f['proyectado']) for f in filas if f.get('proyectado') is not None])}


def medir_contra_ingenuos(filas, reales):
    """K1 de CONTRASTE_CLEIN (criterio de Oria): MAE, WAPE y sesgo del sistema y de dos modelos ingenuos con el mismo
    origen móvil (solo historia hasta t−1). `filas`: [{periodo, producto, proyectado, real}] del sistema; `reales`:
    {periodo: {producto: costo real}} de todos los meses. Ingenuos por producto: (a) último real observado antes de t,
    (b) promedio de los 3 últimos reales observados antes de t. Un mes sin dato del producto no cuenta como 0.
    Completa cada fila con `ingenuo_ultimo`, `ingenuo_prom3` y `motivo_ingenuo` y devuelve el resumen."""
    meses = sorted(set(reales) | {f['periodo'] for f in filas})
    for f in filas:
        hist = [reales[m][f['producto']] for m in meses if m < f['periodo'] and f['producto'] in reales.get(m, {})]
        f['ingenuo_ultimo'] = round(hist[-1], 2) if hist else None
        f['ingenuo_prom3'] = round(sum(hist[-3:])/3, 2) if len(hist) >= 3 else None
        f['motivo_ingenuo'] = None if len(hist) >= 3 else (
            f"{f['producto']} tiene {len(hist)} mes(es) real(es) antes de {f['periodo']}; el promedio de 3 necesita 3." if hist
            else f"{f['producto']} no tiene costo real antes de {f['periodo']}.")
    por_mes = []
    for m in sorted({f['periodo'] for f in filas}):
        fm = [f for f in filas if f['periodo'] == m]; fila = {'periodo': m, 'real': round(sum(f['real'] for f in fm), 2),
              'proyectado': round(sum(f['proyectado'] for f in fm), 2), 'motivo_ingenuo': None}
        for k in ('ingenuo_ultimo', 'ingenuo_prom3'):
            fila[k] = None if any(f[k] is None for f in fm) else round(sum(f[k] for f in fm), 2)
        if fila['ingenuo_ultimo'] is None or fila['ingenuo_prom3'] is None:
            fila['motivo_ingenuo'] = ' '.join(f['motivo_ingenuo'] for f in fm if f['motivo_ingenuo'])
        por_mes.append(fila)
    productos = sorted({f['producto'] for f in filas})
    return {'mes_total': _comparar(por_mes), 'producto': _comparar(filas),
            'por_cada_producto': {p: _comparar([f for f in filas if f['producto'] == p]) for p in productos},
            'ingenuo_por_mes': [{k: x[k] for k in ('periodo', 'ingenuo_ultimo', 'ingenuo_prom3', 'motivo_ingenuo')} for x in por_mes],
            'definiciones': {'mae': 'promedio de |real − proyectado| (S/)', 'wape_pct': 'Σ|real − proyectado| / Σ|real| × 100',
                             'sesgo': 'promedio de (real − proyectado) (S/); positivo = el modelo subestima',
                             'ultimo_valor': 'costo real del último mes observado del producto', 'promedio_3': 'promedio de los 3 últimos meses reales observados del producto',
                             'comparacion': 'los tres modelos se miden sobre las mismas filas, con historia solo hasta el mes anterior'}}


def precision(libro, emp, minimo=4, _cache=None):
    """A2 (decisión 25-nov, reemplaza la síntesis ESTIMADO): para cada mes pasado t, lo que el sistema habría proyectado con la
    historia hasta t−1 (mismo motor, recursos pronosticados) contra el costo real de t, por producto y total.
    Mide qué tan bien proyecta el sistema; es la base del aprendizaje."""
    from .resultados import calcular_periodos
    book=Path(libro); cache=_cache or calcular_periodos(book,emp)
    reales=_reales(book,cache); per=sorted(reales); filas=[]
    for i in range(minimo, len(per)):
        t=per[i]; pr=proyectar_granular(book, emp, 1, hasta=per[i-1], _cache=cache)['meses'][0]
        real=reales[t]
        for p in pr['productos']:
            r=real.get(p['producto'],0.0)
            filas.append({'periodo':t,'producto':p['producto'],'proyectado':p['costo_total'],'real':round(r,2),
                          'error_pct':round((p['costo_total']-r)/r*100,2) if r else None})
    tot=defaultdict(lambda:[0.0,0.0])
    for f in filas: tot[f['periodo']][0]+=f['proyectado']; tot[f['periodo']][1]+=f['real']
    resumen=[{'periodo':k,'proyectado':round(a,2),'real':round(b,2),'error_pct':round((a-b)/b*100,2) if b else None} for k,(a,b) in sorted(tot.items())]
    errs=[abs(x['error_pct']) for x in resumen if x['error_pct'] is not None]
    medidas=medir_contra_ingenuos(filas,{k:dict(v) for k,v in reales.items()})
    for fila,ing in zip(resumen,medidas['ingenuo_por_mes']): fila.update({k:v for k,v in ing.items() if k!='periodo'})
    return {'medidas':medidas,'gana':medidas['mes_total']['gana'],'por_producto':filas,'por_mes':resumen,'error_medio_abs_pct':round(sum(errs)/len(errs),2) if errs else None,
            'metodo':'proyección de un mes con la historia hasta el mes anterior, por el mismo motor ABC'}


def _reales(book, cache):
    """{periodo: {producto: costo real total}} del motor (los siete elementos)."""
    import puerto_lectura as P
    objs={str(o['OBJ_NUM']):str(o['OBJ_PRO']) for o in P.leer(book,['OBJETO'])['OBJETO']}
    reales={}
    for t in sorted(cache[0]):
        real=reales[t]=defaultdict(float)
        for o,v in cache[0][t].items():
            real[objs.get(str(o),str(o))]+=sum(float(x) for k,x in v.items() if k.split('|')[0] in ('MD','PD','SD','CIF','GAD','GVT','GFI'))
    return {k:dict(v) for k,v in reales.items()}


CRITERIO_METODO = 'menor WAPE fuera de muestra del costo total mensual entre el sistema, el último valor y el promedio de 3 (C41-5)'


def metodo_vigente(medidas, periodo_base):
    """C41-5 (decisión del dueño 28-nov): el método vigente es el de menor WAPE fuera de muestra del costo total del mes.
    Empate: se respeta el orden sistema → último valor → promedio de 3. Sin WAPE medible: el sistema, dicho con texto.
    Vigente desde el mes siguiente a `periodo_base` hasta la próxima reevaluación (cada cálculo la repite)."""
    comp = medidas['mes_total'] if medidas else None
    modelos = comp['modelos'] if comp else {}
    w = {k: modelos[k]['wape_pct'] for k in MODELOS if k in modelos and modelos[k]['wape_pct'] is not None}
    if w:
        mejor = min(w.values()); metodo = next(k for k in MODELOS if k in w and abs(w[k] - mejor) < 1e-9)
        otros = ', '.join(f"{_NOMBRE[k]} {w[k]:.2f} %" for k in MODELOS if k in w and k != metodo)
        motivo = f"Se usa {_NOMBRE[metodo]}: WAPE fuera de muestra {mejor:.2f} % en {comp['comparables']} mes(es)" + (f" (frente a {otros})." if otros else ".")
        if metodo != 'sistema': motivo += ' El sistema no le gana al modelo ingenuo; la proyección usa el ingenuo hasta que el sistema lo supere.'
    else:
        metodo = 'sistema'; mejor = None
        motivo = 'Se usa el sistema: no hay meses comparables para medir el WAPE (' + ((comp or {}).get('gana') or {}).get('texto', 'historia insuficiente') + ').'
    return {'metodo': metodo, 'nombre': _NOMBRE[metodo], 'wape_pct': mejor, 'wape_por_metodo': w,
            'comparables': comp['comparables'] if comp else 0, 'criterio': CRITERIO_METODO, 'motivo': motivo,
            'evaluado_con_historia_hasta': periodo_base, 'vigente_desde': _mes(periodo_base, 1),
            'vigente_hasta': 'próxima reevaluación (cada cálculo vuelve a medir)'}


def _valor_ingenuo(metodo, hist):
    if metodo == 'ultimo_valor': return hist[-1] if hist else None
    if metodo == 'promedio_3': return sum(hist[-3:]) / 3 if len(hist) >= 3 else None
    return None


def aplicar_metodo(proy, reales, vigente):
    """Reemplaza el costo total de cada producto y mes por el del método vigente cuando no es el sistema.
    El ingreso no cambia; el margen se recalcula. El desglose por recurso, centro y actividad sigue siendo el del sistema."""
    proy['metodo_vigente'] = vigente
    if vigente['metodo'] == 'sistema':
        return proy
    meses = sorted(reales)
    for m in proy['meses']:
        for p in m['productos']:
            hist = [reales[t][p['producto']] for t in meses if p['producto'] in reales[t]]
            v = _valor_ingenuo(vigente['metodo'], hist)
            p['costo_total_sistema'] = p['costo_total']
            if v is None:
                p['metodo'] = 'sistema'; p['motivo_metodo'] = f"{p['producto']} no tiene historia para {_NOMBRE[vigente['metodo']]}; se usa el sistema."
                continue
            p['costo_total'] = round(v, 2); p['margen'] = round(p['ingreso'] - p['costo_total'], 2); p['metodo'] = vigente['metodo']
        it = m['productos']
        m['total_sistema'] = m['total']
        m['total'] = {'costo_total': round(sum(x['costo_total'] for x in it), 2), 'ingreso': round(sum(x['ingreso'] for x in it), 2),
                      'margen': round(sum(x['margen'] for x in it), 2)}
        m['desglose_metodo'] = 'sistema (el desglose ABC no aplica a un modelo ingenuo)'
    return proy


def registrar_metodo(carpeta, empresa, vigente):
    """Registro con vigencia: se agrega una fila solo cuando cambia el método. Devuelve el historial."""
    import json
    ruta = Path(carpeta) / 'metodo_proyeccion.jsonl'
    hist = []
    if ruta.exists():
        hist = [json.loads(x) for x in ruta.read_text(encoding='utf-8').splitlines() if x.strip()]
    propios = [x for x in hist if x.get('empresa') == empresa]
    if not propios or propios[-1]['metodo'] != vigente['metodo']:
        fila = {'empresa': empresa, 'metodo': vigente['metodo'], 'vigente_desde': vigente['vigente_desde'],
                'wape_pct': vigente['wape_pct'], 'motivo': vigente['motivo']}
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open('a', encoding='utf-8') as f: f.write(json.dumps(fila, ensure_ascii=False) + '\n')
        propios.append(fila)
    return propios


def proyectar_vigente(libro, emp, meses=6, carpeta_registro=None, minimo=4):
    """C41-5: reevalúa el método (precisión fuera de muestra), proyecta con el motor y aplica el método vigente."""
    from .resultados import calcular_periodos
    book = Path(libro); cache = calcular_periodos(book, emp)
    prec = precision(book, emp, minimo, _cache=cache)
    proy = proyectar_granular(book, emp, meses, _cache=cache)
    vigente = metodo_vigente(prec['medidas'], proy['base'])
    aplicar_metodo(proy, _reales(book, cache), vigente)
    if carpeta_registro is not None:
        proy['historial_metodo'] = registrar_metodo(carpeta_registro, emp, vigente)
    return proy

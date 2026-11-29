"""K2-3 / Oria: costo relevante desde transferencias reales, sin volver a costear el libro.
Los fijos específicos son la porción fija de actividades exclusivas del producto.
"""
from collections import defaultdict
from decimal import Decimal as D
from math import isfinite
from metodos import reparto_etapas as R
from . import niveles, variable


def publicar(libro, r, hechos, par, previo, corrida):
    tablas = niveles._leer(libro, ['RECURSO', 'OBJETO', 'MEDIDA', 'CRITERIO', 'PRODUCTO_PT', 'PARAMETRO'])
    aristas = corrida[1]; per, emp = par['PER'], par['EMP']
    objs = {str(o['OBJ_NUM']):o for o in tablas['OBJETO']}
    producto = {o:str(v['OBJ_PRO']) for o,v in objs.items()}
    regs = {x['recurso']:x for x in r['costeo_variable']['regresiones']}
    fracciones, faltantes = variable.fracciones_publicadas(tablas['RECURSO'], regs)
    corridas = {per:corrida}
    def variable_de(lineas):
        return sum(float(l['monto_atribuido'])*fracciones.get(l['origen'],0) for l in lineas if l['raiz'])
    def raices(nodo, e, proporcion=D(1)):
        return niveles.heredar(R.trazar_aristas(aristas, {(nodo,e):proporcion}), previo, hechos, emp, per, corridas)
    # Costo de actividad, proporción variable a partir de sus recursos de origen.
    actividades = {}; usos = defaultdict(dict); destinos = defaultdict(set)
    for a in aristas:
        if a['etapa'] != 'P4C' or a['nivel'] != 'OBJ' or a['org_tipo'] != 'ACT': continue
        if a['naturaleza'] in ('NORMAL','INEF'):
            # El estándar divide la medida entre normal e ineficiencia; se suman una vez por criterio/elemento.
            destinos[a['origen']].add(producto.get(a['destino'],a['destino']))
            k=(a['origen'],a['destino'],a['criterio'],a['naturaleza'])
            usos[a['origen']][k]=float(a['medida'])
    for act in r['actividades']:
        c=act['codigo']; entrantes=defaultdict(D)
        for a in aristas:
            if a['nivel']=='ACT' and a['destino']==c: entrantes[a['elemento']]+=a['monto']
        bruto=sum(entrantes.values(),D(0)); cv=sum(variable_de(raices(('ACT',c),e)) for e in entrantes)
        frac=max(0,min(1,cv/float(bruto))) if bruto else 0
        actividades[c]={'fraccion_variable':frac,'exclusivo':next(iter(destinos[c])) if len(destinos[c])==1 else None}
    # Carga medida real (horas exclusivamente, no transacciones ni intensidad).
    crit={x['CRI_COD']:str(x.get('CRI_UNI') or '').lower() for x in tablas['CRITERIO']}
    reglas={x['origen']:x['inductor'] for x in r['modelo']['reglas'] if x['etapa']=='P4C'}
    horas=defaultdict(lambda:defaultdict(float))
    for m in tablas['MEDIDA']:
        if str(m['MED_PER'])!=per or m['MED_NIVEL']!='OBJ' or m.get('MED_EMP') not in (None,'',emp): continue
        for act,ind in reglas.items():
            if m['MED_CRIT']==ind and crit.get(ind) in ('h','hora','horas','hr','hrs'):
                horas[str(m['MED_DEST'])][act]+=float(m['MED_CAN'])
    # Componentes: solo las terminadas, no el residuo de la orden ni la merma anormal.
    agregados=defaultdict(lambda:dict(cantidad=0.,completo=0.,variable=0.,fijo_especifico=0.,horas=defaultdict(float)))
    componentes=r['componentes']['ordenes']; por_orden=defaultdict(list)
    for c in componentes: por_orden[c['orden']].append(c)
    def agregar(codigo,q,completo,cv,fijo,hs):
        x=agregados[codigo]; x['cantidad']+=q; x['completo']+=completo; x['variable']+=cv; x['fijo_especifico']+=fijo
        for a,h in hs.items(): x['horas'][a]+=h
    for orden, salidas in por_orden.items():
        entradas=defaultdict(D)
        for a in aristas:
            if a['nivel']=='OBJ' and a['destino']==orden and a['elemento'] in R.PROD_BASE: entradas[a['elemento']]+=a['monto']
        for salida in salidas:
            rec=salida['recurso']; transfer=defaultdict(D)
            # Una misma OT puede tener varias entradas del mismo recurso; prorratear por cantidad física.
            qtotal=sum(x['cantidad'] for x in salidas if x['recurso']==rec)
            for a in aristas:
                if a['etapa']=='K1' and a['origen']==orden and a['destino']==rec: transfer[a['elemento']]+=a['monto']*D(str(salida['cantidad']))/D(str(qtotal))
            cv=sum(variable_de(raices(('OBJ',orden),e,m/entradas[e])) for e,m in transfer.items() if entradas[e])
            completo=float(sum(transfer.values(),D(0)))
            # En coproductos el costo fijo/horas comunes se asigna con la misma participación de la salida.
            total_orden=sum(x['costo'] for x in salidas); peso=salida['costo']/total_orden if total_orden else 0
            fijo=sum(float(a['monto'])*(1-actividades[a['origen']]['fraccion_variable']) for a in aristas
                     if a['etapa']=='P4C' and a['destino']==orden and a['naturaleza']=='NORMAL' and a['origen'] in actividades
                     and actividades[a['origen']]['exclusivo']==producto[orden])*peso
            agregar(rec,salida['cantidad'],completo,cv,fijo,{a:h*peso for a,h in horas[orden].items()})
    # Productos vendidos: el costo completo ABC de producción, no gastos comerciales ni pérdida.
    costo_ot={}
    for o in r['objetos']:
        orden=o['codigo']; prod=o['producto']; q=o['cantidad']
        if orden in por_orden or not q: continue
        trazas=[t for t in r['trazas'] if t['objeto']==orden and t['raiz'] and t['elemento'] in R.PROD_BASE]
        cv=sum(t['monto']*fracciones.get(t['origen'],0) for t in trazas)
        completo=o['md']+o['mod']+o['cif']
        fijo=sum(float(a['monto'])*(1-actividades[a['origen']]['fraccion_variable']) for a in aristas
                  if a['etapa']=='P4C' and a['destino']==orden and a['naturaleza']=='NORMAL' and a['origen'] in actividades
                  and actividades[a['origen']]['exclusivo']==prod)
        agregar(prod,q,completo,cv,fijo,horas[orden]); costo_ot[orden]={'variable':cv,'ingreso':o['ingreso']}
    unitarios=[]; horas_unitarias={}; totales={}
    for prod,x in sorted(agregados.items()):
        q=x['cantidad']
        if q<=0: continue
        unitarios.append(dict(producto=prod,variable=round(max(0,x['variable'])/q,6),fijo_especifico=round(max(0,x['fijo_especifico'])/q,6),completo=round(max(0,x['completo'])/q,6)))
        horas_unitarias[prod]={a:round(h/q,8) for a,h in sorted(x['horas'].items())}
        totales[prod]={'cantidad':q,'fijo_especifico':round(x['fijo_especifico'],2)}
    # Alias de la variante cuando PRODUCTO_PT tiene una sola salida inequívoca.
    alias=defaultdict(set)
    for f in tablas['PRODUCTO_PT']: alias[str(f['PPT_PRO'])].add(str(f['PPT_REC']))
    aliases={p:next(iter(v)) for p,v in alias.items() if len(v)==1}
    # Umbral monetario unitario de indiferencia: cero por defecto (igualdad exacta).
    umbral=next((float(x['PAR_VAL']) for x in tablas['PARAMETRO'] if x['PAR_COD']=='UMBRAL_HACER_COMPRAR'),0.)
    if not isfinite(umbral) or umbral<0: raise ValueError('UMBRAL_HACER_COMPRAR inválido')
    return dict(costos_unitarios=unitarios, horas_unitarias=horas_unitarias, totales=totales, aliases=aliases,
                actividades=actividades, fracciones_recursos=fracciones, faltantes=faltantes, umbral=umbral, costo_ot=costo_ot)

"""Comparaciones V3 de financiación: lectura, sin K4 ni modificación de PLAN."""
from copy import deepcopy
from .analitica_operativa import presupuesto, _exigir
from .coordinador import _huella


def corrida_vigente(snapshot,borrador=False):
    p=presupuesto(snapshot,borrador)
    _exigir(not p['desactualizada'], 'Versión desactualizada o bloqueada')
    v=snapshot['borrador' if borrador else 'vigente']
    c=next(x for x in snapshot['corridas'] if x['id']==v['corrida'])
    d,r=c['modelo_resuelto'],c['resultado']
    _exigir(not d.get('activar_s14') and not d.get('red_cercana'), 'S14 experimental no disponible')
    return p,v,d,r


def _indicadores(r,limite,n):
    out=dict(limite=limite,estado=r['estado'],backend=r.get('backend'), niveles=r.get('niveles'),autorizable=False)
    if r['estado']!='Optimal':
        out['diagnostico']=r.get('diagnostico') or r.get('motivos_abstencion') or 'Sin prueba de optimalidad; no se afirma infactibilidad'
        return out
    f=r['flujos']; desembolsos=sum(x['desembolsos'] for x in f)
    _exigir(len(f)==n and (limite is None or desembolsos<=limite+1e-5+1e-7*limite), 'Desembolso excede tope')
    out.update(utilidad=r['utilidad'],caja_minima=min(r['caja']),caja_final=r['caja'][-1],
        desembolsos=desembolsos,ordenes=len(r['programacion']),deuda_terminal=r['deuda_terminal'],
        caja=r['caja'],resultado_neto=sum(x['ventas']+x['ingresos_externos']-sum(x[k] for k in ('costos_y_gastos','depreciacion','interes_devengado','ir_devengado')) for x in f))
    return out


def comparar(snapshot,limites,borrador=False,*,backend='pulp'):
    """Un tope total de desembolsos nuevos, no saldo de deuda ni línea renovable.
    Conserva las prioridades V3, compromisos y perfiles del mismo modelo.
    """
    from math import isfinite
    from .optimizador import optimizar
    _exigir(isinstance(limites,list) and 1<=len(limites)<=3 and all(type(x) in (int,float) and isfinite(x) and 0<=x<=1e12 for x in limites), 'Indique de uno a tres topes de crédito no negativos')
    _exigir(len(set(limites))==len(limites), 'Topes repetidos')
    p,v,d,r=corrida_vigente(snapshot,borrador); antes=_huella(snapshot)
    base=_indicadores(r,d.get('tope_credito_nuevo'),d['T'])
    alternativas=[]
    for cap in limites:
        m=deepcopy(d); m['tope_credito_nuevo']=min(cap,m.get('tope_credito_nuevo',cap))
        s=optimizar(m,backend=backend,tiempo=10)
        a=_indicadores(s,m['tope_credito_nuevo'],d['T']); a['tope_solicitado']=cap
        a['diferencia_objetivo']=s['utilidad']-r['utilidad'] if s['estado']=='Optimal' and s['niveles'][:2]==r['niveles'][:2] else None
        alternativas.append(a)
    _exigir(_huella(snapshot)==antes,'La consulta alteró el plan')
    return dict(estado='CONDICIONADO',autorizable=False,version=v['id'],revision=v['revision'],periodos=p['periodos'],moneda=p['moneda'],solo_prueba=p['solo_prueba'],base=base,alternativas=alternativas,
        limites=['Tope de desembolsos nuevos acumulados; no saldo de deuda ni crédito garantizado','Mismas prioridades lexicográficas V3; utilidad objetivo no equivale necesariamente al resultado contable','Si cambian las dos primeras prioridades, no se informa brecha de utilidad comparable','No crea propuesta K4; para aplicar una política el proveedor debe publicar PLAN actualizado'])


def comparar_escenarios_pareados(pares):
    """Contrasta resultados ya resueltos por el mismo optimizador, con shocks comunes.

    Cada par: id, factores, referencia y alternativa (salidas del optimizador).
    No asigna probabilidades ni supone que factibilidad de una alternativa implica la otra.
    """
    from .simulacion import percentil
    _exigir(isinstance(pares, list) and pares, 'Se requieren escenarios pareados')
    ids = [p['id'] for p in pares]
    _exigir(len(set(ids))==len(ids), 'Identificadores de escenario repetidos')
    filas = []
    for p in pares:
        a,b = p['referencia'],p['alternativa']
        _exigir(a.get('backend')==b.get('backend'), 'Backend diferente en el par')
        ar,br = a['estado']=='Optimal',b['estado']=='Optimal'
        pri = ar and br and a.get('niveles') is not None and b.get('niveles') is not None and a['niveles'][:2]==b['niveles'][:2]
        fila = dict(id=p['id'],factores=p['factores'],estado_referencia=a['estado'],estado_alternativa=b['estado'],
                    prioridades_comparables=bool(pri),delta_utilidad=b['utilidad']-a['utilidad'] if pri else None)
        for nombre,r,ok in [('referencia',a,ar),('alternativa',b,br)]:
            fila[nombre] = dict(utilidad=r['utilidad'],caja_final=r['caja'][-1],caja_minima=min(r['caja']),
                                deuda_terminal=r.get('deuda_terminal'),cxc_terminal=r.get('cxc_terminal'),
                                ordenes=len(r['programacion'])) if ok else None
        fila['delta_caja_final'] = b['caja'][-1]-a['caja'][-1] if ar and br else None
        fila['delta_caja_minima'] = min(b['caja'])-min(a['caja']) if ar and br else None
        filas.append(fila)
    def resumen(campo):
        xs=[f[campo] for f in filas if f[campo] is not None]
        return dict(n=len(xs),minimo=min(xs),mediana=percentil(xs,.5),maximo=max(xs)) if xs else None
    return dict(filas=filas, n=len(filas), metodo='Escenarios hipotéticos comunes; sin pesos ni probabilidades',
        delta_utilidad=resumen('delta_utilidad'),delta_caja_final=resumen('delta_caja_final'),delta_caja_minima=resumen('delta_caja_minima'),
        perdida_objetivo={k:sum(f[k] is not None and f[k]['utilidad']<0 for f in filas) for k in ('referencia','alternativa')},
        sin_optimo={k:sum(f[k] is None for f in filas) for k in ('referencia','alternativa')},
        autorizable=False, nota='Utilidad objetivo sólo comparable con mismas prioridades; diferencias de caja no son ahorro efectivo ni VAN.')


def comparar_planes(snapshot, planes, *, version, revision, borrador=False):
    """Contraste consultivo de calendarios y compras fijados sobre la misma corrida.
    No admite importes, capacidad, costos, identidad o aprobación del cliente.
    Un diferimiento solo traslada la fracción de cobro inmediato al mes indicado;
    es estrés declarado, no publicación PLAN, cambio REAL ni autorización K4.
    """
    from math import isfinite
    from .optimizador import optimizar
    from .politicas_vigencia import preparar_modelo

    def vector(x,n):
        return list(x) if isinstance(x,(list,tuple)) else [x]*n

    def texto(x):
        return isinstance(x,str) and bool(x.strip()) and x==x.strip() and ':' not in x

    def numero(x):
        return type(x) in (int,float) and isfinite(x) and 0<=x<=1e12

    antes=_huella(snapshot)
    p,v,original,r=corrida_vigente(snapshot,borrador)
    _exigir(version==v['id'] and type(revision) is int and revision==v['revision'],
             'Versión o revisión de consulta desactualizada')
    d=preparar_modelo(original)
    fuente=d.get('fuente_c39') or {}
    _exigir(all(isinstance(fuente.get(k),str) and fuente[k].strip()
                for k in ('empresa','moneda','huella_publicacion','corte')),
             'Falta identidad/fuente C39 de la versión')
    _exigir('cercano' not in d and 'red_cercana' not in d,
             'Comparación agregada: no representa programación fina ni red experimental')
    n=d['T']
    ordenes={o['id']:o for o in d['ordenes']}
    materiales=d.get('materiales',{})
    _exigir(ordenes and len(ordenes)==len(d['ordenes']) and
             all(texto(k) and o.get('comprometida',True) is True for k,o in ordenes.items()) and
             all(texto(k) for k in materiales), 'Se requieren OT comprometidas identificables')
    _exigir(isinstance(planes,list) and 2<=len(planes)<=5,
             'Indique de dos a cinco alternativas')
    backend=r.get('backend')
    _exigir(backend=='pulp' or (backend=='scipy' and p['solo_prueba']),
             'Backend de corrida no admisible; SciPy solo ensayo explícito')
    ids=set()
    preparados=[]
    # Validar todo el lote antes de consumir solver.
    for a in planes:
        _exigir(isinstance(a,dict) and {'id','programacion','compras'}<=a.keys() and
                 not set(a)-{'id','programacion','compras','diferir_inmediato'},
                 'Campos de alternativa inválidos')
        k=a['id']
        _exigir(texto(k) and len(k)<=64 and k not in ids,'Alternativa duplicada o inválida')
        ids.add(k)
        fechas,compras=a['programacion'],a['compras']
        _exigir(isinstance(fechas,dict) and set(fechas)==set(ordenes) and
                 all(type(t) is int and 0<=t<n for t in fechas.values()),
                 'Fijar un período por cada OT comprometida')
        _exigir(isinstance(compras,dict) and set(compras)==set(materiales) and
                 all(isinstance(q,list) and len(q)==n and all(numero(x) for x in q)
                     for q in compras.values()), 'Fijar compras por material y período')
        m=deepcopy(d)
        dem=a.get('diferir_inmediato',{})
        _exigir(isinstance(dem,dict) and set(dem)<=set(ordenes) and
                 all(type(x) is int and 1<=x<n for x in dem.values()),
                 'Diferimiento mensual hipotético inválido')
        for o in m['ordenes']:
            if o['id'] not in dem: continue
            _exigir('cobranza' in o and 'cobranza_dias' not in o,
                     'Solo tramos de cobranza mensual explícitos')
            tramos=o['cobranza']; mov=dem[o['id']]
            _exigir(isinstance(tramos,(list,tuple)) and all(
                isinstance(z,(list,tuple)) and len(z)==2 and type(z[0]) is int and
                z[0]>=0 and numero(z[1]) for z in tramos)
                and any(t==0 and f>0 for t,f in tramos),'No hay fracción inmediata válida')
            nuevos={}
            for t,f in tramos:
                t=mov if t==0 else t
                nuevos[t]=nuevos.get(t,0)+f
            o['cobranza']=[[t,f] for t,f in sorted(nuevos.items())]
        f={f'z:{ot}:{t}':1 for ot,t in fechas.items()}
        f.update({f'compra:{mat}:{t}':q for mat,qs in compras.items() for t,q in enumerate(qs)})
        preparados.append((deepcopy(a),m,f))

    def restricciones(m,a,sol=None):
        """Necesarias en V3 agregado. En solución usar asignación del motor;
        sin solución solo cargas forzosas de recurso único (cota inferior)."""
        horas={k:[0.0]*n for k in m.get('capacidad',{})}
        if sol is not None:
            for ot,act,rec,t in sol['asignacion']:
                o=ordenes[ot]
                horas[rec][t]+=o['cantidad']*o['actividades'][act][rec]
        else:
            for ot,t in a['programacion'].items():
                o=ordenes[ot]
                for rh in o.get('actividades',{}).values():
                    if len(rh)==1:
                        rec,h=next(iter(rh.items()))
                        horas[rec][t]+=o['cantidad']*h
        capacidad=[]
        for rec,hs in horas.items():
            for t,(h,lim) in enumerate(zip(hs,vector(m['capacidad'][rec],n))):
                capacidad.append(dict(recurso=rec,periodo=t,horas=h,limite_base=lim,
                    cota_inferior=sol is None))
        stock=[]
        for mat,pol in materiales.items():
            saldo=pol['inicial']
            for t,(compra,llegada,lim) in enumerate(zip(a['compras'][mat],vector(pol.get('llegadas',0),n),vector(pol['limite_compra'],n))):
                uso=sum(o['cantidad']*o.get('receta',{}).get(mat,0)
                        for ot,o in ordenes.items() if a['programacion'][ot]==t)
                saldo+=compra+llegada-uso
                stock.append(dict(material=mat,periodo=t,compra=compra,llegada=llegada,
                                  consumo=uso,stock=saldo,limite_compra=lim))
        return capacidad,stock

    filas=[]; resueltos=[]
    for a,m,f in preparados:
        s=optimizar(m,backend=backend,tiempo=10,fijaciones=f)
        ok=s['estado']=='Optimal'
        cap,stock=restricciones(m,a,s if ok else None)
        fila=_indicadores(s,m.get('tope_credito_nuevo'),n)
        fila.update(id=a['id'],supuestos=a,capacidad=cap,materiales=stock,
                    estado_comparacion='FACTIBLE' if ok else 'INFACTIBLE' if s['estado']=='Infeasible' else 'NO_CERTIFICADA')
        if ok:
            aud=s.get('auditoria_caja_solver') or {}
            _exigir(aud.get('restricciones_reverificadas') is True,'Falta reverificación de restricciones')
            fila.update(flujos=deepcopy(s['flujos']),cxc_terminal=s['cxc_terminal'],
                        auditoria_caja_solver=deepcopy(aud),
                        programacion=deepcopy(s['programacion']),compras=deepcopy(s['compras']),
                        inventario=deepcopy(s['inventario']),diferencia_objetivo=None)
        elif s['estado']=='Infeasible':
            motivos=[]
            if not m.get('inversiones'):
                motivos.extend(dict(tipo='CAPACIDAD',**x) for x in cap if x['horas']>x['limite_base']+1e-7)
            motivos.extend(dict(tipo='STOCK',**x) for x in stock if x['stock'] < -1e-7)
            motivos.extend(dict(tipo='COMPRA',**x) for x in stock if x['compra']>x['limite_compra']+1e-7)
            # Si no hay testigo físico, relajar solo el mínimo de caja para
            # obtener una contraprueba, nunca autorizarla ni persistirla.
            if not motivos and any(x>0 for x in vector(m['caja_min'],n)):
                relajado=deepcopy(m); relajado['caja_min']=0
                sr=optimizar(relajado,backend=backend,tiempo=10,fijaciones=f)
                if sr['estado']=='Optimal':
                    motivos.extend(dict(tipo='LIQUIDEZ',periodo=t,caja=x,minimo=y,
                        alcance='Contraprueba: solo se relajó el mínimo de caja; no es IIS ni plan admisible')
                        for t,(x,y) in enumerate(zip(sr['caja'],vector(m['caja_min'],n))) if x<y-1e-7)
            fila['restricciones_demostradas']=motivos
            if not motivos:
                fila['nota_rechazo']='Solver infactible; sin causa aislada acreditada'
        filas.append(fila); resueltos.append(s)
    comparaciones=[]
    for i in range(1,len(filas)):
        a,b=filas[0],filas[i]
        misma=a['supuestos'].get('diferir_inmediato',{})==b['supuestos'].get('diferir_inmediato',{})
        if misma:
            par=comparar_escenarios_pareados([dict(id=a['id']+' / '+b['id'],factores={},
                referencia=resueltos[0],alternativa=resueltos[i])])['filas'][0]
            comparaciones.append(par)
        else:
            comparaciones.append(dict(id=a['id']+' / '+b['id'],prioridades_comparables=False,
                delta_utilidad=None,delta_caja_final=None,nota='Diferente estrés de cobro; no comparar como mismo escenario'))
    # Compare only feasible plans under exactly the same collection stress.
    # Respect the native minimization priorities; close numerical ties do not
    # manufacture a unique recommendation or a decision authorization.
    grupos={}
    for fila in filas:
        clave=tuple(sorted(fila['supuestos'].get('diferir_inmediato',{}).items()))
        grupos.setdefault(clave,[]).append(fila)
    seleccion=[]
    for clave,grupo in grupos.items():
        factibles=[f for f in grupo if f['estado']=='Optimal']
        entrada=dict(diferir_inmediato=dict(clave),evaluados=[f['id'] for f in grupo],
                      factibles=[f['id'] for f in factibles],autorizable=False,
                      metodo='Mismas hipótesis; mínimos lexicográficos del optimizador, tolerancia 1e-7')
        if len(factibles)<2:
            seleccion.append(dict(**entrada,estado='SIN_COMPARACION',seleccion=None,impactos=[]));continue
        candidatos=list(factibles)
        for j in range(len(candidatos[0]['niveles'])):
            minimo=min(f['niveles'][j] for f in candidatos)
            candidatos=[f for f in candidatos if f['niveles'][j]<=minimo+1e-7]
            if len(candidatos)==1:break
        if len(candidatos)!=1:
            seleccion.append(dict(**entrada,estado='EMPATE',seleccion=None,impactos=[]));continue
        mejor=candidatos[0];impactos=[]
        for f in factibles:
            if f is mejor:continue
            indicadores={}
            for k in ('resultado_neto','caja_final','caja_minima'):
                delta=mejor[k]-f[k]
                indicadores[k]=dict(delta_um=delta,delta_pct=100*delta/abs(f[k]) if f[k]!=0 else None)
            impactos.append(dict(referencia=f['id'],indicadores=indicadores,
                                 niveles_seleccion=mejor['niveles'],niveles_referencia=f['niveles']))
        seleccion.append(dict(**entrada,estado='PREFERENCIA_CONDICIONADA',seleccion=mejor['id'],impactos=impactos))
    _exigir(_huella(snapshot)==antes,'La consulta alteró el plan')
    return dict(estado='CONDICIONADO',autorizable=False,version=v['id'],revision=v['revision'],
        empresa=fuente['empresa'],moneda=fuente['moneda'],periodos=p['periodos'],solo_prueba=p['solo_prueba'],
        fuente=dict(huella_publicacion=fuente['huella_publicacion'],corte=fuente['corte'],
                    huella_modelo=_huella(original),huella_resultado=v['huella_resultado']),
        base=_indicadores(r,d.get('tope_credito_nuevo'),n),alternativas=filas,
        comparaciones=comparaciones,seleccion_consultiva=seleccion,limites=['Comparación mensual agregada V3; no certifica secuenciación intraperíodo',
        'Supuestos declarados de calendario, compras y diferimiento; no modifica PLAN/PRES/REAL ni aprueba K4',
        'Priorizar atraso y multa antes del objetivo neto; caja final no equivale a utilidad',
        'El estado del solver y sus restricciones reverificadas prevalecen sobre testigos diagnósticos'])

"""S20 reproducible. Ajuste exclusivo con historia.xlsx; verdad se abre al evaluar."""
import argparse,json,sys
from pathlib import Path
from collections import defaultdict
from itertools import combinations
import numpy as np
from openpyxl import load_workbook,Workbook
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from planeamiento.pronostico import PRODUCTOS,evaluar
from planeamiento.calibracion_riesgo import demanda,intervalos_ar,precios
from planeamiento.simulacion import simular_riesgo
from planeamiento.riesgo_c39 import validar_riesgo
from planeamiento.montecarlo_calibrado import simular_calibrado

MESES=[f'{2023+t//12}-{t%12+1:02}' for t in range(36)]
CAL=set(MESES[:30]); PRUEBA=MESES[30:]


def leer(path):
    w=load_workbook(path,read_only=True,data_only=True)
    out={}
    for s in w:
        it=iter(s.values); campos=next(it)
        out[s.title]=[dict(zip(campos,r)) for r in it]
    w.close(); return out


def serie(filas,codigo,campo,valor,meses):
    d={(r['mes'],r[campo]):r[valor] for r in filas}
    return np.array([d.get((m,codigo),0) for m in meses],float)


def ventas(h,meses):
    return np.array([serie(h['DEMANDA'],p,'producto','unidades_vendidas',meses)*serie(h['DEMANDA'],p,'producto','precio_unitario',meses) for p in PRODUCTOS]).T


def _ajuste_intensidad(x,y):
    """Coeficientes físicos de planificación, no asignación de costos. Ridge no negativo aproximado."""
    a=np.linalg.solve(x.T@x+np.eye(x.shape[1]),x.T@y)
    return np.maximum(0,a)


def _fixture(h,actividades):
    """La historia no contiene costo por actividad; juicio explícito, no verdad ni reparto ABC."""
    total=sum(r['monto'] for k in ('PLANILLA','RECURSOS_INDIRECTOS') for r in h[k] if r['mes'] in CAL)/30
    m=total/len(actividades)
    acts=[dict(actividad=k,inductor=None,metodo='TRIANGULAR',n=1,fijo=None,variable_por_unidad=None,se_residual=None,r2_ajustado=None,nivel='sin datos suficientes',triangular=dict(a=.8*m,m=m,b=1.2*m,fuente='juicio: fixture B, escala global histórica; no costo histórico por actividad')) for k in actividades]
    return dict(version='R-1',calibracion=dict(desde=MESES[0],hasta=MESES[29],meses=30),rho_comun=.3,metodo_rho='juicio [SUPUESTO: fixture B]',actividades=acts,faltantes=['[SUPUESTO: fixture B] no se publican costos mensuales por actividad en Excel; reemplazar por R-1 de A', 'rho de juicio por ausencia de regresiones'])


def _deuda(h):
    """Cuotas desde desembolsos observados hasta corte; política explícita de v3."""
    out=[]; tem=.012
    for r in h['CAJA']:
        if r['mes'] not in CAL or r['tipo_movimiento']!='PRESTAMO': continue
        edad=29-MESES.index(r['mes']); saldo=r['prestamo']; cuota=round(saldo*tem/(1-(1+tem)**-12),2)
        for _ in range(min(edad,12)):
            saldo-=min(saldo,cuota-round(saldo*tem,2))
        if edad<12: out.append((saldo,cuota,12-edad))
    return out


def planificar(h,pr,r):
    """PLAN ensayo: demanda servida, compras=consumo, costos suministrados; no inventario valorizado."""
    x=np.array([serie(h['DEMANDA'],p,'producto','unidades_vendidas',MESES[:30]) for p in PRODUCTOS]).T
    q=defaultdict(float)
    for f in h['CONSUMO_MATERIAL']:
        if f['mes'] in CAL: q[f['mes'],f['material_o_componente']]+=f['cantidad_real']
    mat=np.array([[q[m,k] for k in pr['nombres']] for m in MESES[:30]])
    vs=ventas(h,MESES[:30]); c=[f for f in h['CAJA'] if f['mes']==MESES[29] and f['tipo_movimiento']=='OPERACION'][0]
    px=[next(f['precio_unitario'] for f in reversed(h['DEMANDA']) if f['mes'] in CAL and f['producto']==k) for k in PRODUCTOS]
    compra=sum(f['cantidad']*f['precio_unitario'] for f in h['COMPRAS'] if f['mes']==MESES[29])
    dep=sum(f['monto'] for f in h['RECURSOS_INDIRECTOS'] if f['mes']==MESES[29] and f['recurso']=='DEPRECIACION')
    ind,fijos=_inductores(h,r,x)
    return dict(precios_venta=px,material_por_unidad=_ajuste_intensidad(x,mat).tolist(),inductor_por_unidad=ind,inductor_fijo=fijos,
        caja_inicial=c['saldo'],caja_min=150000,cxp_apertura=compra,cobros_apertura=[.6*vs[-1,:2].sum()+.4*vs[-2,:2].sum()+.99*vs[-1,2:].sum(),.4*vs[-1,:2].sum()],
        depreciacion=dep,deuda=_deuda(h),tem=.012,fuente='[SUPUESTO] compras=consumo; demanda atendida; crédito automático francés supuesto sin límite; utilidad antes IR; intensidades ajustadas 30m')


def _inductores(h,r,x):
    out={}; fijos={}
    for a in r['actividades']:
        if a['metodo']!='REGRESION': continue
        k=a['actividad']; ind=a['inductor']; filas=[f for f in h['ACTIVIDAD'] if f['mes'] in CAL and f['actividad']==k]
        if ind not in ('N','H','P','HP'): raise ValueError('Inductor compuesto requiere volumen PLAN explícito: '+str(ind))
        y=np.array([sum(f[ind] for f in filas if f['mes']==m) if ind!='P' else max((f[ind] for f in filas if f['mes']==m),default=0) for m in MESES[:30]])
        if ind=='P':
            fijos[k]=float(np.median(y[y>0])) if (y>0).any() else 0.
        else:
            out[k]=_ajuste_intensidad(x,y).tolist()
    return out,fijos


def _precio_ic(pr,truth):
    rng=np.random.default_rng(20270104); a=pr['residuos']; bs=a[rng.integers(0,len(a),(1500,len(a)))]
    ic=np.quantile(bs.std(axis=1,ddof=1),[.025,.975],axis=0); filas=[]
    for j,k in enumerate(pr['nombres']):
        filas.append(dict(parametro='sigma precio '+k,estimado=float(pr['sigma'][j]),verdadero=truth['materiales'][k]['sigma'],ic=ic[:,j].tolist(),n=len(a)))
    c=[pr['nombres'].index(k) for k in ('ACERO','ALUMINIO','CABLE')]
    v=[np.mean([np.corrcoef(z[:,i],z[:,j])[0,1] for i,j in combinations(c,2)]) for z in bs]
    filas.append(dict(parametro='rho commodities (carga²)',estimado=pr['rho_commodities'],verdadero=truth['carga_commodities']**2,ic=np.quantile(v,[.025,.975]).tolist(),n=len(a)))
    filas.append(dict(parametro='carga commodities',estimado=float(np.sqrt(max(0,pr['rho_commodities']))),verdadero=truth['carga_commodities'],ic=np.sqrt(np.maximum(0,np.quantile(v,[.025,.975]))).tolist(),n=len(a)))
    return filas


def evaluar_verdad(h,y,fs,pr,filas,truth,sim):
    """Se abre verdad solo después de todas las corridas; no retroalimenta el ajuste."""
    td=truth['demanda']; indices={p:i for i,p in enumerate(td['orden_productos'])}
    for f in filas:
        if f['parametro'].startswith('rho '):
            a,b=f['parametro'][4:].split('/')
            f['verdadero']=td['correlacion'][indices[a]][indices[b]]
        else:
            f['verdadero']=td[f['parametro'].split()[0]]
    pares=[f for f in filas if 'grupo' in f]
    entre=[f for f in pares if f['grupo']=='entre']
    # IC envolvente conservador de los IC por par; no presume independencia.
    filas.append(dict(parametro='rho entre líneas (media de 4 pares)',estimado=float(np.mean([f['estimado'] for f in entre])),verdadero=float(np.mean([f['verdadero'] for f in entre])),ic=[min(f['ic'][0] for f in entre),max(f['ic'][1] for f in entre)],n='pares 4; 11/29 meses'))
    filas+=_precio_ic(pr,truth['precios'])
    for f in filas: f['dentro']=f['ic'][0]<=f['verdadero']<=f['ic'][1]
    real_c=[next(r['saldo'] for r in h['CAJA'] if r['mes']==m and r['tipo_movimiento']=='OPERACION') for m in PRUEBA]
    real_u=[truth['valoracion_centimos'][m]['utilidad_antes_IR_centimos']/100 for m in PRUEBA]
    def cobertura(k,real):
        a=np.asarray(real); lo=np.array(sim[k]['p10']); hi=np.array(sim[k]['p90']); return dict(real=real,cobertura=float(((a>=lo)&(a<=hi)).mean()))
    return dict(pronostico={k:evaluar(y[k],fs[k]) for k in PRODUCTOS},parametros=filas,
                backtest=dict(caja=cobertura('caja',real_c),utilidad=cobertura('utilidad',real_u),demanda=cobertura('demanda',np.array([y[k][30:] for k in PRODUCTOS]).T.tolist())))


def generar(historia,verdad,destino,riesgo_path=None,cedulas_base=None,*,parcial=False):
    h=leer(historia)
    hc={k:[f for f in filas if f['mes'] in CAL] for k,filas in h.items()}
    y={k:serie(h['DEMANDA'],k,'producto','unidades_pedidas',MESES) for k in PRODUCTOS}
    fs,raw,corr,filas=demanda(y); filas+=intervalos_ar(fs)
    ms=sorted({r['material'] for r in hc['PRECIOS']}); p={k:serie(h['PRECIOS'],k,'material','precio',MESES) for k in ms}
    pr=precios(p,serie(h['PRECIOS'],ms[0],'material','tipo_cambio_PEN_USD',MESES))
    r=_fixture(hc,sorted({f['actividad'] for f in hc['ACTIVIDAD']})) if riesgo_path is None else json.loads(Path(riesgo_path).read_text())
    r=r.get('planeamiento',r)
    if r.get('version')=='C39-1':
        from planeamiento.c39 import validar_bloque
        r=validar_bloque(r)['riesgo']
    r=validar_riesgo(r.get('riesgo',r))
    if r['calibracion']!=dict(desde=MESES[0],hasta=MESES[29],meses=30): raise ValueError('R-1 fuera del corte de calibración')
    if {a['actividad'] for a in r['actividades']}!={f['actividad'] for f in hc['ACTIVIDAD']}:
        raise ValueError('R-1 no cubre todas las actividades observadas; no sumar costos parciales como total')
    plan=planificar(hc,pr,r); args=dict(fs=list(fs.values()),corr=corr,precios=pr,riesgo=r,plan=plan)
    sim=simular_riesgo(None,{},10000,20270103,plan['caja_min'],calibrado=args)
    sim['sensibilidad_rho']=[dict(rho=rho,prob_caja=z['prob_caja'],reserva=z['reserva_horizonte_p95']) for rho in (0,.3,.6,.9) for z in [simular_calibrado(**args,rho=rho)]]
    # No leer la verdad antes de cerrar la predicción y simulación.
    result=evaluar_verdad(h,y,fs,pr,filas,json.loads(Path(verdad).read_text()),sim)
    result.update(simulacion=sim,plan=plan,riesgo=r,fuentes={'historia_sha256':__import__('hashlib').sha256(Path(historia).read_bytes()).hexdigest(),'verdad_sha256':__import__('hashlib').sha256(Path(verdad).read_bytes()).hexdigest(),'riesgo':Path(riesgo_path).name if riesgo_path else '[SUPUESTO: fixture B]'},correlacion_original=raw.tolist(),correlacion_usada=corr.tolist(),lambdas={k:f['lam'] for k,f in fs.items()})
    if parcial:
        result.pop('backtest',None)
    destino.mkdir(parents=True,exist_ok=True)
    (destino/'CIFRAS_S20.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    (destino/('RIESGO_FIXTURE_B.json' if riesgo_path is None else 'RIESGO_CONSUMIDO.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    if parcial:
        return result
    from planeamiento.cedulas import agregar_bandas_riesgo
    w=load_workbook(cedulas_base) if cedulas_base else Workbook()
    if not cedulas_base:
        w.active.title='LEEME'; w.active.append(['SUPUESTO S20 · bandas prospectivas; no costeo ni presupuesto certificado']); w.active.append([plan['fuente']])
    agregar_bandas_riesgo(w,sim,PRUEBA); w.save(destino/'PRESUPUESTO_BANDAS_S20.xlsx')
    return result


def capitulo(r,ruta):
    s=r['simulacion']; lineas=['# MN02_7 · Bloque estocástico y predictivo','', 'Marco SIC-ABCDIEP de Oria: se conserva el presupuesto determinista como referencia, se agrega la predicción y el riesgo estocástico; la decisión queda gobernada por K4. La validación temporal de ALPROSA (hoja Validacion) utiliza orígenes expansivos. Aquí ridge logarítmico con tendencia, armónicos anual y semestral; lanzamiento E1 desde julio 2024.','', '## Pronóstico fuera de muestra (jul–dic 2025)','| Producto | λ | WAPE ridge | Ingenuo | Cobertura P10–P90 |','|---|---:|---:|---:|---:|']
    for k,f in r['pronostico'].items(): lineas.append(f"| {k} | {r['lambdas'][k]} | {f['wape_ridge']:.2%} | {f['wape_ingenuo']:.2%} | {f['cobertura']:.2%} |")
    lineas+=['','## Recuperación de parámetros (IC aproximados)','| Parámetro | Estimado | Verdad | IC 95% | Dentro |','|---|---:|---:|---|---|']
    for f in r['parametros']: lineas.append(f"| {f['parametro']} | {f['estimado']:.4f} | {f['verdadero']:.4f} | [{f['ic'][0]:.4f}, {f['ic'][1]:.4f}] | {f['dentro']} |")
    lineas+=['','## Simulación de 10 000 escenarios PCG64','| Mes | Caja P50 | Utilidad antes IR P50 | P(caja sin crédito bajo mínimo) | Reserva P95 |','|---|---:|---:|---:|---:|']
    for i,m in enumerate(PRUEBA): lineas.append(f"| {m} | {s['caja']['p50'][i]:,.2f} | {s['utilidad']['p50'][i]:,.2f} | {s['prob_caja'][i]:.2%} | {s['reserva_p95'][i]:,.2f} |")
    lineas+=tablas_riesgo(s)
    lineas+=['','## Backtest',*[f"- {k}: {v['cobertura']:.2%} dentro de P10–P90." for k,v in r['backtest'].items()], '', '## Límites', 'Caso íntegramente sintético. No se ajusta con verdad ni prueba. IC AR condicionales y Fisher aproximados (envolvente de los pares para la media entre líneas, no IC exacto), muestra corta E1; no corrigen sesgo de selección ridge. R-1 fixture de juicio hasta publicación A. Sin inventario valorizado ni costeo paralelo, utilidad antes IR aproximada, compras=consumo, demanda atendida, crédito automático francés supuesto sin límite (cuotas desde el siguiente mes), IR a cuenta; el riesgo de caja se mide sin crédito adicional, el backtest usa caja financiada. No sustituye un presupuesto de inventarios y estados contables completos. No implica cobertura garantizada. El JSON contiene sensibilidad, convergencia y Cov/Var. No se activa S14 por defecto.']
    ruta.write_text('\n'.join(lineas)+'\n')


def tablas_riesgo(s):
    """Tablas de decisión y riesgo, con los números de la corrida, no texto fijo."""
    out=[]
    for k,titulo in [('utilidad','Utilidad antes IR'),('caja','Caja con crédito supuesto'),('ventas','Ventas')]:
        out+=['',f'### {titulo} · soles','| Mes | Media | P10 | P50 | P90 | P95 |','|---|---:|---:|---:|---:|---:|']
        for i,m in enumerate(PRUEBA): out.append('| '+m+' | '+' | '.join(f"{s[k][q][i]:,.2f}" for q in ('media','p10','p50','p90','p95'))+' |')
    out+=['','### Sensibilidad al factor común de actividades','| ρ | P(perforar julio, sin nuevo crédito) | Reserva P95 horizonte |','|---:|---:|---:|']
    for f in s['sensibilidad_rho']: out.append(f"| {f['rho']:.2f} | {f['prob_caja'][0]:.2%} | {f['reserva']:,.2f} |")
    out+=['','### Convergencia · diciembre (media y error estándar)','| N | Utilidad media | EE utilidad | Caja sin crédito media | EE caja |','|---:|---:|---:|---:|---:|']
    for f in s['convergencia']: out.append(f"| {f['n']} | {f['media_utilidad'][-1]:,.2f} | {f['se_utilidad'][-1]:,.2f} | {f['media_caja'][-1]:,.2f} | {f['se_caja'][-1]:,.2f} |")
    out+=['','### Aportes Cov/Var a utilidad (media de seis meses; no causalidad)','| Fuente | Aporte |','|---|---:|']
    for k,v in s['aporte'].items(): out.append(f"| {k} | {np.mean(v):.2%} |")
    out+=['',f"Reserva de liquidez P95 del déficit máximo de trayectoria: S/ {s['reserva_horizonte_p95']:,.2f}. No sumar percentiles mensuales."]
    return out

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--historia',type=Path,required=True); ap.add_argument('--verdad',type=Path,required=True); ap.add_argument('--riesgo',type=Path); ap.add_argument('--cedulas-base',type=Path); ap.add_argument('--parcial',action='store_true'); ap.add_argument('--destino',type=Path,default=ROOT/'docs/planeamiento/evidencias/sesion20'); a=ap.parse_args()
    r=generar(a.historia,a.verdad,a.destino,a.riesgo,a.cedulas_base,parcial=a.parcial)
    if not a.parcial: capitulo(r,ROOT/'docs/entrega/contenido/MN02_7_estocastico_predictivo.md')
    print(json.dumps({'pronostico':r['pronostico'],'backtest':r.get('backtest'),'reserva':r['simulacion']['reserva_horizonte_p95']},ensure_ascii=False,indent=2))

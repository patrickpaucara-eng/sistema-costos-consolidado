"""Salidas MN02 de solo lectura: B5/B8/S20. No generan versiones ni autorizan K4.
El anfitrión selecciona datos de confianza; nunca se leen archivos del navegador.
D5/D6 siguen siendo experimentos y no son proveedores de esta interfaz.
"""
from datetime import date
from hashlib import sha256
from math import isfinite
from io import BytesIO
import json
from .elegibilidad import AbstencionEconomica, motivos_snapshot


def _exigir(cond, motivo):
    if not cond:
        raise AbstencionEconomica([motivo])


def _meses(corte, n, adelante=False):
    _exigir(isinstance(corte, str) and date.fromisoformat(corte+'-01').isoformat()[:7]==corte, 'Corte mensual requerido')
    t=int(corte[:4])*12+int(corte[5:])-1
    return [f'{i//12:04d}-{i%12+1:02d}' for i in (range(t+1,t+n+1) if adelante else range(t-n+1,t+1))]


def _numeros(x, forma, nombre, minimo=0, estricto=False):
    import numpy as np
    # Rechazar bool, texto y null antes de que NumPy los convierta en cifras.
    def hojas(v):
        if isinstance(v, (list,tuple)):
            return all(hojas(z) for z in v)
        return type(v) in (int,float) and isfinite(v)
    _exigir(hojas(x), nombre+': dato ausente o no numérico')
    a=np.asarray(x,dtype=float)
    _exigir(a.shape==forma and np.isfinite(a).all() and (a>minimo if estricto else a>=minimo).all(), nombre+': forma o dominio inválido')
    return a


def _fuente(pub):
    _exigir(isinstance(pub,dict), 'Falta publicación analítica del proveedor')
    _exigir(isinstance(pub.get('fuente'),str) and pub['fuente'].strip(), 'Procedencia analítica requerida')
    _exigir(isinstance(pub.get('empresa'),str) and pub['empresa'].strip(), 'Empresa analítica requerida')
    _exigir(type(pub.get('solo_prueba')) is bool, 'Declarar si la fuente es de prueba')
    return dict(empresa=pub['empresa'],fuente=pub['fuente'],corte=pub['corte'],solo_prueba=pub['solo_prueba'],
                huella_entrada=sha256(json.dumps({k:v for k,v in pub.items() if not isinstance(v,bytes)},sort_keys=True,allow_nan=False).encode()).hexdigest())


def _historia(pub):
    _fuente(pub)
    meses=_meses(pub['corte'],30)
    _exigir(pub.get('meses')==meses, 'Se requieren exactamente 30 meses consecutivos hasta el corte; no se admite evaluación')
    series=pub.get('series')
    _exigir(isinstance(series,dict) and series, 'Falta historia de pedidos')
    return series


def _pronosticar_series(pub):
    from .pronostico import calibrar, intervalos
    series=_historia(pub); fs={}; filas=[]
    for k,s in sorted(series.items()):
        _exigir(isinstance(k,str) and k.strip() and isinstance(s,dict) and set(s)=={'pedidos','lanzamiento'}, 'Producto o serie inválidos')
        inicio=s.get('lanzamiento')
        _exigir(type(inicio) is int and 0<=inicio<=23, k+': lanzamiento sin historia suficiente')
        y=_numeros(s.get('pedidos'),(30,),k+' pedidos')
        _exigir((y[:inicio]==0).all() and (y[inicio:]>0).sum()>=6, k+': pedidos insuficientes o anteriores al lanzamiento')
        f=calibrar(y,inicio); fs[k]=f
        lo,med,hi=intervalos(f)
        import numpy as np
        _exigir(np.isfinite([lo,med,hi]).all(), k+': predicción no finita')
        filas.append(dict(producto=k,lambda_ridge=f['lam'],origenes=f['origenes'],
                          p10=lo.tolist(),p50=med.tolist(),p90=hi.tolist(),ingenuo=[float(y[i] if i>=inicio else y[-1]) for i in range(18,24)]))
    return fs,filas


CAMPOS_HISTORIA={'empresa','fuente','solo_prueba','corte','meses','series'}
CAMPOS_RIESGO={'contenido','modo_costos','diseno_student','historia_inductores','precios_materiales','tipo_cambio','plan','politica','orden_productos','orden_materiales'}


def pronostico(pub):
    _exigir(isinstance(pub,dict) and set(pub)==CAMPOS_HISTORIA, 'Publicación de pronóstico incompleta o con campos ajenos')
    _,filas=_pronosticar_series(pub)
    from .pronostico import validar_temporal
    diagnostico={k:validar_temporal(v['pedidos'],v['lanzamiento']) for k,v in pub['series'].items()}
    return dict(estado='CONDICIONADO', autorizable=False, procedencia=_fuente(pub),
                periodos=_meses(pub['corte'],6,True), productos=filas, diagnostico_temporal=diagnostico,
                limites=['Ridge AR(1): intervalo condicional sin incertidumbre completa de parámetros',
                         'Pronóstico de pedidos, no ventas ni capacidad; sin evaluación futura'])


def _riesgo_s20(pub):
    from .contrato_a import leer_a_contenido
    from .puente import comprobar_anexo
    from .diseno_student import NORMAL, STUDENT, cargar_diseno_contenido, validar_historia
    raw=pub.get('contenido'); comprobar_anexo(raw)
    _exigir(isinstance(raw,bytes), 'Falta C39-1 publicado')
    b=leer_a_contenido(raw).get('planeamiento',{})
    r=b.get('riesgo'); _exigir(r and r['actividades'], 'Falta R-1 de MN01')
    _exigir(not any('fixture B' in x for x in b['faltantes']+r['faltantes']), 'Fixture de costos no admisible como insumo operativo')
    _exigir(r['calibracion']==dict(desde=pub['meses'][0],hasta=pub['corte'],meses=30) and b['periodo_base']==pub['corte'], 'R-1 fuera del corte declarado')
    filas=pub.get('historia_inductores')
    _exigir(isinstance(filas,list) and filas and all(isinstance(x,dict) and x['mes'] in pub['meses'] for x in filas), 'Historia de inductores fuera de calibración o ausente')
    acts={a['actividad'] for a in r['actividades']}
    _exigir(acts=={x['actividad'] for x in filas} and {x['actividad'] for x in b['capacidad']}<=acts, 'R-1 no cubre las actividades declaradas')
    modo=pub.get('modo_costos'); diseno=None
    if modo==STUDENT:
        diseno=cargar_diseno_contenido(raw,pub.get('diseno_student'))
        validar_historia(r,diseno,filas)
    else:
        _exigir(modo==NORMAL and 'diseno_student' not in pub, 'Modo de costos explícito; no se sustituye Student por Normal')
    return b,r,modo,diseno


def _plan_s20(pub, riesgo, nombres):
    from .pronostico import PRODUCTOS
    p=pub.get('plan'); _exigir(isinstance(p,dict), 'Falta PLAN prospectivo declarado')
    _exigir(pub.get('politica')=='S20_COBRO_60_40_FLOTA_99_CREDITO_FRANCES_12_SIN_TOPE' and isinstance(p.get('fuente'),str) and p['fuente'].strip(), 'Política S20 no acreditada; no se aplican condiciones por defecto')
    _exigir(pub.get('orden_productos')==list(PRODUCTOS) and pub.get('orden_materiales')==nombres, 'Orden de productos/materiales no conciliado')
    for k,forma in [('precios_venta',(4,)),('material_por_unidad',(4,len(nombres))),('cobros_apertura',(2,))]:
        _numeros(p.get(k),forma,k)
    for k in ('caja_inicial','caja_min','cxp_apertura','depreciacion','tem'):
        _numeros(p.get(k),(),k)
    deuda=p.get('deuda'); _exigir(isinstance(deuda,list), 'Deuda inicial no declarada')
    for fila in deuda:
        _numeros(fila,(3,),'cuota'); _exigir(type(fila[2]) is int and 1<=fila[2]<=12,'Cuotas restantes inválidas')
    v,f=p.get('inductor_por_unidad'),p.get('inductor_fijo')
    regs={a['actividad'] for a in riesgo['actividades'] if a['metodo']=='REGRESION'}
    _exigir(isinstance(v,dict) and isinstance(f,dict) and not v.keys()&f.keys() and v.keys()|f.keys()==regs, 'Inductores incompletos o duplicados')
    for k,x in v.items(): _numeros(x,(4,),k)
    for k,x in f.items(): _numeros(x,(),k)
    return p


def _precios_s20(pub):
    from .calibracion_riesgo import precios
    ps=pub.get('precios_materiales')
    _exigir(isinstance(ps,dict) and {'ACERO','ALUMINIO','CABLE'}<=ps.keys(), 'Faltan precios para perfil S20')
    for k,v in ps.items(): _numeros(v,(30,),k,estricto=True)
    tc=_numeros(pub.get('tipo_cambio'),(30,),'TC',estricto=True)
    import numpy as np
    _exigir(np.var(np.diff(np.log(tc)))>1e-20, 'Tipo de cambio sin variación para calibrar exposición')
    _exigir(all(np.std(np.diff(np.log(v)))>0 for v in ps.values()), 'Precio sin variación para calibrar correlación')
    pr=precios(ps,tc)
    _exigir(all(np.isfinite(pr[k]).all() for k in ('ultimo','deriva','sigma','correlacion','beta_tc')), 'Calibración de precios no finita')
    return pr


def riesgo_calibrado(pub):
    """Perfil explícito S20 (cuatro productos, seis meses). No reemplaza V3 ni ER contable."""
    from .pronostico import PRODUCTOS, LANZAMIENTO
    from .calibracion_riesgo import demanda
    from .montecarlo_calibrado import simular_calibrado
    _exigir(isinstance(pub,dict), 'Falta publicación analítica')
    _exigir(set(pub)<=CAMPOS_HISTORIA|CAMPOS_RIESGO, 'Campos de riesgo ajenos al perfil S20')
    series=_historia(pub)
    _exigir(set(series)==set(PRODUCTOS) and all(series[k].get('lanzamiento')==LANZAMIENTO[k] for k in PRODUCTOS), 'Perfil S20 requiere sus cuatro productos/lanzamientos; otro giro necesita modelo declarado')
    _pronosticar_series(pub)
    b,r,modo,diseno=_riesgo_s20(pub); pr=_precios_s20(pub); p=_plan_s20(pub,r,pr['nombres'])
    fs,raw,corr,_=demanda({k:s['pedidos'] for k,s in series.items()})
    args=dict(fs=list(fs.values()),corr=corr,precios=pr,riesgo=r,plan=p,modo_costos=modo,diseno_student=diseno)
    sim=simular_calibrado(**args)
    sim.update(autorizable=False, estado='ABSTENCION' if sim.get('estado')=='Abstencion' else 'CONDICIONADO',
               procedencia=_fuente(pub)|{'c39_huella':b['huella'],'c39_archivo_sha256':sha256(pub['contenido']).hexdigest(),'diseno_student_sha256':diseno.diseno_sha256 if diseno else None},
               periodos=_meses(pub['corte'],6,True), modo_costos=modo, politica=pub['politica'], faltantes=r['faltantes'],
               limites=['Perfil S20: toda demanda atendida; compras=consumo; sin inventario valorizado ni IR',
                        'Crédito francés supuesto sin tope; no demuestra viabilidad financiera',
                        'Análisis independiente del plan V3/K4; no es una propuesta aprobable'])
    if sim['estado']=='CONDICIONADO':
        sim['sensibilidad_rho']=[_sensibilidad(args,x) for x in (0,.3,.6,.9)]
    json.dumps(sim,allow_nan=False)  # no publicar bandas no finitas
    return sim


def _sensibilidad(args,rho):
    from .montecarlo_calibrado import simular_calibrado
    s=simular_calibrado(**args,rho=rho)
    return dict(rho=rho,estado=s.get('estado','CONDICIONADO'),reserva=s.get('reserva_horizonte_p95'),
                prob_caja=s.get('prob_caja'),negativos_detalle=s.get('negativos_detalle',[]))


def presupuesto(snapshot,borrador=False):
    """Cédulas de la misma corrida y metadatos; no vuelve a resolver ni valora."""
    from .coordinador import _huella
    from .cedulas import cedulas_optimo
    from .vistas import _json_dato, _estado_proyeccion
    v=snapshot.get('borrador' if borrador else 'vigente')
    _exigir(v is not None,'No existe versión del presupuesto solicitada')
    c=next((x for x in snapshot['corridas'] if x['id']==v['corrida']),{})
    r,d=c.get('resultado'),c.get('modelo_resuelto')
    _exigir(c.get('estado')=='Optimal' and isinstance(r,dict) and _huella(r)==v['huella_resultado'], 'Resultado de versión no verificable')
    _exigir(isinstance(d,dict) and {'T','caja_inicial'}<=d.keys() and _huella(d)==c.get('huella_modelo'), 'Falta modelo conciliado para cédulas')
    motivos=motivos_snapshot(snapshot)
    pendientes=sum(x.get('estado','pendiente')=='pendiente' for x in snapshot.get('hechos_pendientes',{}).values())
    desactualizada,motivo=_estado_proyeccion(snapshot,v,snapshot['corridas'],pendientes)
    estados=r.get('estados_financieros') or r.get('capas_proyectadas',{}).get('estados')
    from .horizonte import resumen
    return _json_dato(dict(estado='PROYECCION',autorizable=False,version=v['id'],revision=v['revision'],
        desactualizada=bool(desactualizada or motivos), motivos=motivos, motivo_bloqueo=motivo,
        periodos=d.get('periodos_c39',d.get('fechas_periodos',list(range(d['T'])))),cedulas=cedulas_optimo(d,r),
        moneda=(d.get('fuente_c39') or {}).get('moneda'),solo_prueba=bool(d.get('fixture_c39')),
        estados_financieros=estados, balance_disponible=bool(estados), horizonte_12_3=resumen(d,r),
        nota='Proyección de versión almacenada; no es orden de ejecución ni balance real'))


def riesgo_excel(sim):
    """Libro de análisis aislado; ningún texto de recomendación en una abstención."""
    from openpyxl import Workbook
    from .plan_operativo import _tabla
    from .cedulas import agregar_bandas_riesgo
    w=Workbook(); w.remove(w.active)
    _tabla(w,'CONDICION',('Campo','Valor'), [('Estado',sim['estado']),('Autorizable','NO'),('Procedencia',json.dumps(sim['procedencia'],ensure_ascii=False)),('Límites','; '.join(sim['limites']))])
    if sim['estado']=='CONDICIONADO':
        agregar_bandas_riesgo(w,sim,sim['periodos'])
        s=w['DECISION_RIESGO']; s.title='ANALISIS_RIESGO'
        s.cell(s.max_row-1,1,'P50 y reserva P95 son referencias condicionadas, no una recomendación ni una línea de crédito.')
    if sim.get('negativos_detalle'):
        _tabla(w,'INADMISIBLES',('Actividad','Índice','Importe','Tipo'),[(x['actividad'],str(x['indice']),x['importe'],x['tipo']) for x in sim['negativos_detalle']])
    out=BytesIO(); w.save(out); return out.getvalue()


def riesgo_caja_fijo(snapshot,pub,borrador=False):
    """N11: estrés de calendario de cobros/pagos sobre el mismo plan V3.
    Los desembolsos, amortizaciones e impuestos se conservan; no recalcula costos,
    no introduce crédito ni reoptimiza. Factores de caja, no cambios de devengo.
    """
    from .simulacion import simular_riesgo
    import numpy as np
    _exigir(isinstance(pub,dict) and set(pub)=={'fuente','factores','correlacion'}, 'Faltan factores de caja declarados')
    _exigir(isinstance(pub['fuente'],str) and pub['fuente'].strip(), 'Procedencia de factores requerida')
    p=presupuesto(snapshot,borrador)
    _exigir(not p['desactualizada'], 'Versión desactualizada o bloqueada; no simular como vigente')
    v=snapshot['borrador' if borrador else 'vigente']; c=next(x for x in snapshot['corridas'] if x['id']==v['corrida'])
    d,r=c['modelo_resuelto'],c['resultado']; f=r['flujos']; n=len(f)
    minimo=d['caja_min']; _exigir(type(minimo) in (int,float) or (len(minimo)==n and len(set(minimo))==1), 'N11 de caja requiere colchón uniforme')
    minimo=float(minimo if type(minimo) in (int,float) else minimo[0])
    factores=pub['factores']; _exigir(isinstance(factores,dict) and 0<len(factores)<=2 and set(factores)<={'cobros','pagos'}, 'Solo factores de oportunidad de cobros y pagos')
    for k,x in factores.items(): _numeros(x,(3,),k)
    base=np.array([x['caja_final'] for x in f]); cob=np.array([x['cobros'] for x in f]); pag=np.array([x['pagos'] for x in f])
    u=sum(x['ventas']+x['ingresos_externos']-sum(x[k] for k in ('costos_y_gastos','depreciacion','interes_devengado','ir_devengado')) for x in f)
    muestras=[]
    def evaluar(valores):
        cajas=base+np.cumsum((valores.get('cobros',1)-1)*cob-(valores.get('pagos',1)-1)*pag)
        muestras.append(cajas); return dict(cajas=cajas.tolist(),utilidad_neta=u)
    s=simular_riesgo(evaluar,factores,10000,20270103,minimo,correlacion=pub['correlacion'])
    a=np.array(muestras); deficit=np.maximum(0,minimo-a)
    s.update(estado='CONDICIONADO',autorizable=False,version=v['id'],revision=v['revision'],periodos=p['periodos'],fuente=pub['fuente'],
             prob_caja=(a<minimo-1e-7).mean(axis=0).tolist(),reserva_horizonte_p95=float(np.quantile(deficit.max(axis=1),.95)),
             solo_prueba=p['solo_prueba'],moneda=p['moneda'],
             control_economico=dict(estado='CONDICIONADO',motivos=['Estrés de caja con plan fijo; no habilita K4'],datos_suficientes=False,finanzas_viables=False,costos_admisibles=True),
             limites=['Crédito y plan fijos; solo oportunidad de cobros/pagos; utilidad devengada no varía','No es recomendación, ni simulación de precios o costos; no autoriza K4'])
    return s

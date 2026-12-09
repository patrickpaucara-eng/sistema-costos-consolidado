"""S20: simulación de presupuesto declarado, PCG64; no valora el kardex ni recostea."""
import numpy as np
from math import erf
from .riesgo_c39 import validar_riesgo
from .calibracion_riesgo import matriz_psd
from .diseno_student import NORMAL, STUDENT, validar_modo, error_student


def _normcdf(z):
    return .5*(1+np.fromiter((erf(x/np.sqrt(2)) for x in z.flat),float,count=z.size).reshape(z.shape))


def _triangular(u,t):
    a,m,b=(t[k] for k in ('a','m','b'))
    if a==b:
        return np.full_like(u,a)
    f=(m-a)/(b-a)
    return np.where(u<f,a+np.sqrt(u*(b-a)*(m-a)),b-np.sqrt((1-u)*(b-a)*(b-m)))


def costos_actividad(riesgo,volumen,rng,n,h,rho=None,*,modo_costos=NORMAL,diseno_student=None,traza=None):
    """M34 legado Normal o propuesta Student; triangulares y cópula conservadas."""
    r=validar_riesgo(riesgo); rho=r['rho_comun'] if rho is None else rho
    validar_modo(r,modo_costos,diseno_student)
    if not 0<=rho<=.9:
        raise ValueError('rho fuera de [0,.9]')
    comun=rng.normal(size=(n,h)); out={}
    for a in sorted(r['actividades'],key=lambda x:x['actividad']):
        k=a['actividad']; z=np.sqrt(rho)*comun+np.sqrt(1-rho)*rng.normal(size=(n,h))
        if a['metodo']=='REGRESION':
            x=np.asarray(volumen[k],dtype=float)
            if not np.isfinite(x).all() or (x<0).any():
                raise ValueError('Volumen de inductor inválido: '+k)
            error=error_student(z,x,a,diseno_student.prediccion[k]) if modo_costos==STUDENT else a['se_residual']*z
            out[k]=a['fijo']+a['variable_por_unidad']*x+error
        else:
            out[k]=_triangular(_normcdf(z),a['triangular'])
        if traza is not None:
            from .traza_riesgo import detalle
            traza.extend(detalle(a, volumen.get(k), z[0], out[k][0], modo_costos, diseno_student))
    return out


def escenarios_demanda(fs,corr,rng,n):
    """Innovaciones multivariantes AR(1) condicionales a junio de 2025."""
    h=len(fs[0]['log_media']); eps=rng.multivariate_normal(np.zeros(len(fs)),matriz_psd(corr),size=(n,h))
    e=np.zeros((n,len(fs))); out=[]
    for t in range(h):
        e=e*np.array([f['phi'] for f in fs])+eps[:,t,:]*np.array([f['sigma'] for f in fs])
        out.append(np.maximum(0,np.rint(np.exp(np.array([f['log_media'][t] for f in fs])+e))))
    return np.stack(out,axis=1)


def escenarios_precios(p,rng,n,h):
    """Caminata con correlación residual y factor TC estimado para kits."""
    k=len(p['nombres']); z=rng.multivariate_normal(np.zeros(k),p['correlacion'],size=(n,h))
    fx=rng.normal(p['tc_deriva'],p['tc_sigma'],(n,h,1))
    ret=p['deriva']+z*p['sigma']+fx*p['beta_tc']
    return p['ultimo']*np.exp(np.cumsum(ret,axis=1))


def resumen(a):
    q=np.quantile(a,[.1,.5,.9,.95],axis=0)
    return {k:v.tolist() for k,v in zip(('media','p10','p50','p90','p95'),[a.mean(axis=0),*q])}


def _cuotas(deuda,tem,h):
    """Cada saldo de apertura identifica cuotas restantes y cuota pactada."""
    intereses=np.zeros(h); capital=np.zeros(h)
    for saldo,cuota,restan in deuda:
        for t in range(min(restan,h)):
            i=saldo*tem; a=saldo if t==restan-1 else min(saldo,max(0,cuota-i))
            intereses[t]+=i; capital[t]+=a; saldo-=a
    return intereses,capital


def _financiar(flujo,plan):
    """Crédito francés desde el período siguiente, con coeficientes del motor N6."""
    from .finanzas import deuda
    n,h=flujo.shape; perfil=deuda(1,plan['tem'],12)
    caja=np.full(n,plan['caja_inicial'],dtype=float)
    previa=np.zeros_like(flujo); final=np.zeros_like(flujo); prestamos=np.zeros_like(flujo); interes=np.zeros_like(flujo)
    for t in range(h):
        capital=sum((prestamos[:,s]*perfil[t-s-1]['amortizacion'] for s in range(t)),start=np.zeros(n))
        interes[:,t]=sum((prestamos[:,s]*perfil[t-s-1]['interes'] for s in range(t)),start=np.zeros(n))
        previa[:,t]=caja+flujo[:,t]-capital-interes[:,t]
        prestamos[:,t]=1000*np.ceil(np.maximum(0,plan['caja_min']-previa[:,t])/1000)
        caja=previa[:,t]+prestamos[:,t]; final[:,t]=caja
    return previa,final,prestamos,interes


def evaluar_plan(ventas,material,conversion,plan):
    """Política declarada de cobros/pagos; financiación escenario por escenario."""
    from .elegibilidad import negativos_muestras, AbstencionEconomica
    invalidos = negativos_muestras({'conversion': conversion, 'material': material})
    if invalidos:
        exc = AbstencionEconomica(['Conversión o material inadmisible'])
        exc.negativos_detalle = invalidos
        raise exc
    n,h,_=ventas.shape; v=ventas.sum(axis=2)
    conc=ventas[:,:,:2].sum(axis=2); flota=ventas[:,:,2:].sum(axis=2)
    cob=np.zeros((n,h)); pago=np.zeros_like(cob)
    cob[:,:2]+=np.array(plan['cobros_apertura'])
    cob[:,1:]+=.6*conc[:,:-1]+.99*flota[:,:-1]; cob[:,2:]+=.4*conc[:,:-2]
    pago[:,0]=plan['cxp_apertura']; pago[:,1:]=material[:,:-1]
    intereses,capital=_cuotas(plan['deuda'],plan['tem'],h)
    flujo=cob-pago-conversion+plan['depreciacion']-intereses-capital-.015*v
    utilidad=v-material-conversion-.01*flota-intereses
    sin_credito=plan['caja_inicial']+np.cumsum(flujo,axis=1)
    previa,caja,prestamos,int_nuevo=_financiar(flujo,plan)
    return v,utilidad-int_nuevo,caja,sin_credito,previa,prestamos,int_nuevo


def _muestras(fs,corr,precios,riesgo,plan,n,semilla,rho,modo_costos=NORMAL,diseno_student=None):
    rng=np.random.Generator(np.random.PCG64(semilla)); h=6
    d=escenarios_demanda(fs,corr,rng,n); p=escenarios_precios(precios,rng,n,h)
    ventas=d*np.asarray(plan['precios_venta']); cantidades=d@np.asarray(plan['material_por_unidad'])
    mat=(cantidades*p).sum(axis=2)
    vol={k:d@np.asarray(v) for k,v in plan['inductor_por_unidad'].items()}
    for k,v in plan.get('inductor_fijo',{}).items():
        if k in vol:
            raise ValueError('Inductor fijo y variable duplicado: '+k)
        vol[k]=np.broadcast_to(v,(n,h))
    acts=costos_actividad(riesgo,vol,rng,n,h,rho,modo_costos=modo_costos,diseno_student=diseno_student); conv=sum(acts.values())
    esperado=sum(a['fijo']+a['variable_por_unidad']*vol[a['actividad']] if a['metodo']=='REGRESION' else sum(a['triangular'][k] for k in ('a','m','b'))/3 for a in riesgo['actividades'])
    mat_ref=(cantidades*precios['ultimo']).sum(axis=2)
    return d,ventas,mat,conv,mat_ref,esperado,acts


def simular_calibrado(fs,corr,precios,riesgo,plan,*,n=10000,semilla=20270103,rho=None,detalle=False,modo_costos=NORMAL,diseno_student=None):
    """Presupuesto condicional: riesgo sin nuevo crédito y caja con crédito declarado."""
    if type(n) is not int or n<1:
        raise ValueError('n debe ser entero positivo')
    d,ventas,mat,conv,mat_ref,esperado,acts=_muestras(fs,corr,precios,riesgo,plan,n,semilla,rho,modo_costos,diseno_student)
    from .elegibilidad import negativos_muestras
    negativos = negativos_muestras(acts)
    if negativos:
        control = dict(estado='ABSTENCION', motivos=['Costos de actividad simulados inadmisibles'],
                       costos_admisibles=False, negativos_detalle=negativos)
        return dict(estado='Abstencion', n=n, semilla=semilla, control_economico=control,
                    negativos_actividad={k:int((a<0).sum()) for k,a in acts.items()},
                    negativos_detalle=negativos, demanda=resumen(d))
    v,u,c,sin,prev,prestamos,int_nuevo=evaluar_plan(ventas,mat,conv,plan)
    deficit=np.maximum(0,plan['caja_min']-sin)
    out=dict(n=n,semilla=semilla,ventas=resumen(v),utilidad=resumen(u),caja=resumen(c),demanda=resumen(d),
             caja_sin_credito=resumen(sin),caja_pre_desembolso=resumen(prev),prestamos=resumen(prestamos),
             prob_caja=(sin<plan['caja_min']).mean(axis=0).tolist(),prob_prestamo=(prestamos>0).mean(axis=0).tolist(),
             reserva_p95=np.quantile(deficit,.95,axis=0).tolist(),reserva_horizonte_p95=float(np.quantile(deficit.max(axis=1),.95)),
             aporte=aportes(u,v,mat,conv,ventas,mat_ref,esperado,int_nuevo),
             convergencia=convergencia(u,sin,plan['caja_min']),negativos_actividad={k:int((a<0).sum()) for k,a in acts.items()})
    if modo_costos==STUDENT:
        out.update(modo_costos=modo_costos, prob_utilidad_negativa=(u<0).mean(axis=0).tolist(),
                   utilidad_horizonte=resumen(u.sum(axis=1)), prob_utilidad_horizonte_negativa=float((u.sum(axis=1)<0).mean()))
    out['control_economico'] = dict(estado='CONDICIONADO', motivos=['Simulación con financiación supuesta; no autoriza K4'],
        datos_suficientes=False, finanzas_viables=False, costos_admisibles=True)
    if detalle:
        out['muestras']=(d,v,u,c)
    return out


def aportes(u,v,mat,conv,ventas,mat_ref,esperado,int_nuevo):
    """Cov/Var por fuente, descomposición aditiva; no atribución causal."""
    grupos={'demanda':v-.01*ventas[:,:,2:].sum(axis=2)-mat_ref-esperado,
            'precios':-(mat-mat_ref),'actividad':-(conv-esperado),'financiacion':-int_nuevo}
    var=u.var(axis=0); delta=u-u.mean(axis=0)
    return {k:np.divide((delta*(a-a.mean(axis=0))).mean(axis=0),var,out=np.zeros_like(var),where=var>0).tolist() for k,a in grupos.items()}


def convergencia(u,c,minimo):
    """Prefijos de la misma muestra; SE de media y de probabilidad mensual."""
    out=[]
    for k in (2000,5000,10000):
        if k>len(u):
            continue
        p=(c[:k]<minimo).mean(axis=0)
        out.append(dict(n=k,media_utilidad=u[:k].mean(axis=0).tolist(),se_utilidad=(u[:k].std(axis=0,ddof=1)/np.sqrt(k)).tolist(),media_caja=c[:k].mean(axis=0).tolist(),se_caja=(c[:k].std(axis=0,ddof=1)/np.sqrt(k)).tolist(),prob_caja=p.tolist(),se_prob=np.sqrt(p*(1-p)/k).tolist()))
    return out

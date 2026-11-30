"""Pronóstico de demanda S20: corte fijo, ridge y orígenes expansivos."""
import numpy as np

PRODUCTOS = ('CARRO_D1', 'CARRO_D2', 'MOTOTAXI_D1', 'MOTOTAXI_E1')
CORTE = 30
LANZAMIENTO = dict(zip(PRODUCTOS, (0, 0, 0, 18)))
LAMBDAS = (.01, .1, 1., 10., 100.)


def diseno(t, lanzamiento):
    """Tendencia desde lanzamiento, dos armónicos, intercepto no penalizado."""
    t = np.asarray(t, dtype=float)
    return np.column_stack([np.ones(len(t)), (t-lanzamiento)/12,
        np.sin(2*np.pi*t/12), np.cos(2*np.pi*t/12),
        np.sin(4*np.pi*t/12), np.cos(4*np.pi*t/12)])


def ridge(t, y, inicio, lam):
    x = diseno(t, inicio)
    p = np.diag([0, lam, lam, lam, lam, lam])
    return np.linalg.solve(x.T@x+p, x.T@np.log(np.maximum(y, .5)))


def ar1(e):
    """AR(1) sin intercepto; residuos del modelo ya tienen intercepto."""
    a,b = e[:-1],e[1:]
    den = a@a
    phi = float(np.clip(a@b/den, -.95, .95)) if den else 0.
    u = b-phi*a
    return phi, float(np.sqrt(np.mean(u*u))), u


def _pred(t,y,inicio,lam,h):
    beta = ridge(t,y,inicio,lam)
    e = np.log(np.maximum(y,.5))-diseno(t,inicio)@beta
    phi,sigma,u = ar1(e)
    f = diseno(np.arange(t[-1]+1,t[-1]+1+h),inicio)@beta
    f += phi**np.arange(1,h+1)*e[-1]
    return f,phi,sigma,u,beta,e


def calibrar(y, inicio=0):
    """Solo 30 meses. Selección por WAPE de un paso en origen expansivo."""
    y=np.asarray(y,dtype=float)
    if y.shape!=(CORTE,) or not np.isfinite(y).all() or (y<0).any():
        raise ValueError('Se requieren 30 observaciones no negativas')
    t=np.arange(inicio,CORTE)
    origenes=range(max(inicio+6, 18), CORTE)
    errores={}
    for lam in LAMBDAS:
        errores[lam]=float(sum(abs(np.exp(_pred(t[t<o],y[inicio:o],inicio,lam,1)[0][0])-y[o]) for o in origenes))
    lam=min(errores,key=errores.get)
    f,phi,sigma,u,beta,e=_pred(t,y[inicio:],inicio,lam,6)
    return dict(lam=lam,cv=errores,origenes=list(origenes),log_media=f,phi=phi,
                sigma=sigma,innovaciones=u,residuos=e,beta=beta,inicio=inicio)


def intervalos(f):
    """Intervalo predictivo condicional lognormal AR(1), sin error de parámetros."""
    h=np.arange(1,len(f['log_media'])+1)
    sd=f['sigma']*np.sqrt(np.array([sum(f['phi']**(2*j) for j in range(k)) for k in h]))
    return np.exp(f['log_media']-1.2815515655*sd),np.exp(f['log_media']),np.exp(f['log_media']+1.2815515655*sd)


def wape(real,estimado):
    real=np.asarray(real); estimado=np.asarray(estimado)
    return float(np.abs(real-estimado).sum()/real.sum()) if real.sum()>0 else None


def evaluar(y,f):
    """Único contacto con la ventana de prueba, posterior al ajuste."""
    y=np.asarray(y); real=y[30:36]; naive=y[18:24]
    lo,med,hi=intervalos(f)
    return dict(real=real.tolist(),ingenuo=naive.tolist(),p10=lo.tolist(),p50=med.tolist(),p90=hi.tolist(),
                wape_ridge=wape(real,med),wape_ingenuo=wape(real,naive),cobertura=float(np.mean((real>=lo)&(real<=hi))))

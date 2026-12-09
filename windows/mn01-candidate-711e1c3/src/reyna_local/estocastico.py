"""Monte Carlo ABC, factor gaussiano común. Sin efectos sobre costos REAL."""
import math
import numpy as np


def uniformes(n, k, semilla, rho):
    if not isinstance(n, int) or n < 2 or not isinstance(k, int) or k < 1 or not 0 <= rho <= 1:
        raise ValueError('N, k o rho inválidos')
    rng = np.random.default_rng(semilla)
    z = math.sqrt(rho)*rng.standard_normal((n,1)) + math.sqrt(1-rho)*rng.standard_normal((n,k))
    return z, np.fromiter((0.5*math.erfc(-v/math.sqrt(2)) for v in z.flat), dtype=float, count=z.size).reshape(z.shape)


def triangular(u, a, m, b):
    u, a, m, b = map(lambda x: np.asarray(x,dtype=float), (u,a,m,b))
    if not all(np.isfinite(x).all() for x in (u,a,m,b)) or np.any(a>m) or np.any(m>b) or np.any((u<0)|(u>1)):
        raise ValueError('Parámetros triangulares inválidos')
    corte=np.divide(m-a,b-a,out=np.zeros_like(b-a),where=b!=a)
    return np.where(u<=corte, a+np.sqrt(u*(b-a)*(m-a)), b-np.sqrt((1-u)*(b-a)*(b-m)))


def resumen(x, base=None):
    x=np.asarray(x,dtype=float)
    if x.ndim != 1 or len(x)<2 or not np.isfinite(x).all(): raise ValueError('Muestra inválida')
    q=np.quantile(x,[.10,.50,.90,.95]); r=dict(media=float(x.mean()),**{k:float(v) for k,v in zip(('p10','p50','p90','p95'),q)},error_estandar=float(x.std(ddof=1)/math.sqrt(len(x))))
    if base is not None:
        r.update(prob_superar=float(np.mean(x>base)),prob_superar_110=float(np.mean(x>1.1*base)),prob_mas_menos_5=float(np.mean((x>=.95*base)&(x<=1.05*base))))
    return r


def resumir(muestras, nombres, bases=None):
    x=np.asarray(muestras,dtype=float); total=x.sum(axis=1); v=total.var(); base=None if bases is None else sum(bases)
    aportes=((x-x.mean(axis=0))*(total-total.mean())[:,None]).mean(axis=0)/v if v>0 else np.zeros(x.shape[1])
    return dict(total=resumen(total,base),actividades=[dict(actividad=a,aporte_varianza=float(aportes[i]),**resumen(x[:,i],None if bases is None else bases[i])) for i,a in enumerate(nombres)])


def montecarlo(actividades, *, n=10000, semilla=20261201, rho=.35, u=None):
    """actividades: lista de {actividad,a,m,b,base}; U opcional observado."""
    if not actividades: raise ValueError('Sin actividades')
    if u is None: _,u=uniformes(n,len(actividades),semilla,rho)
    else:
        u=np.asarray(u,dtype=float)
        if u.ndim!=2 or u.shape[1]!=len(actividades): raise ValueError('Dimensiones U inválidas')
    x=triangular(u,*([a[k] for a in actividades] for k in ('a','m','b')))
    return resumir(x,[a['actividad'] for a in actividades],[a['base'] for a in actividades])


def sensibilidad(actividades, *, rho, n=10000, semilla=20261201):
    return [dict(rho=r,**montecarlo(actividades,n=n,semilla=semilla,rho=r)['total']) for r in (0,rho,.6)]

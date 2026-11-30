"""Estimación sobre observaciones, jamás sobre verdad.json."""
from itertools import combinations
import numpy as np
from .pronostico import PRODUCTOS, LANZAMIENTO, calibrar, ar1


def matriz_psd(a):
    """Proyección espectral y renormalización; reportar diferencia al usarla."""
    v,q=np.linalg.eigh(a)
    b=(q*np.maximum(v,1e-9))@q.T
    s=np.sqrt(np.diag(b))
    return b/np.outer(s,s)


def _ic_corr(r,n):
    if n<=3:
        return [-1.,1.]
    z=np.arctanh(np.clip(r,-.999999,.999999)); s=1.96/np.sqrt(n-3)
    return [float(np.tanh(z-s)),float(np.tanh(z+s))]


def demanda(y):
    """Innovaciones alineadas; E1 tiene solo once pares coexistentes."""
    fs={p:calibrar(y[p][:30],LANZAMIENTO[p]) for p in PRODUCTOS}
    es={p:np.pad(f['innovaciones'],(f['inicio'],0),constant_values=np.nan) for p,f in fs.items()}
    a=np.eye(4); filas=[]
    for i,j in combinations(range(4),2):
        x,z=es[PRODUCTOS[i]],es[PRODUCTOS[j]]; mask=np.isfinite(x)&np.isfinite(z)
        r=float(np.corrcoef(x[mask],z[mask])[0,1]) if np.std(x[mask])*np.std(z[mask]) else 0.
        a[i,j]=a[j,i]=r
        filas.append(dict(parametro='rho '+PRODUCTOS[i]+'/'+PRODUCTOS[j],estimado=r,ic=_ic_corr(r,int(mask.sum())),n=int(mask.sum()),grupo='dentro' if PRODUCTOS[i].split('_')[0]==PRODUCTOS[j].split('_')[0] else 'entre'))
    return fs,a,matriz_psd(a),filas


def intervalos_ar(fs, semilla=20270102, n=1500):
    """Bootstrap paramétrico AR(1) condicional al ridge, IC aproximados."""
    rng=np.random.default_rng(semilla); filas=[]
    for p,f in fs.items():
        e=f['residuos']; ph=f['phi']; sig=f['sigma']; sims=np.empty((n,len(e)))
        sims[:,0]=rng.normal(0,sig/np.sqrt(1-ph*ph),n)
        for t in range(1,len(e)):
            sims[:,t]=ph*sims[:,t-1]+rng.normal(0,sig,n)
        vals=np.array([ar1(x)[:2] for x in sims])
        for j,(k,v) in enumerate([('phi',ph),('sigma',sig)]):
            filas.append(dict(parametro=k+' '+p,estimado=v,ic=np.quantile(vals[:,j],[.025,.975]).tolist(),n=len(e)-1))
    return filas


def precios(series,tc):
    """Log retornos; KIT con exposición observada al TC, sin usar verdad."""
    nombres=sorted(series); x=np.diff(np.log(np.array([series[k][:30] for k in nombres])),axis=1).T
    fx=np.diff(np.log(np.asarray(tc[:30])))
    betas=np.array([np.cov(x[:,i],fx,ddof=1)[0,1]/np.var(fx,ddof=1) if k.startswith('KIT') else 0 for i,k in enumerate(nombres)])
    res=x-fx[:,None]*betas; sig=res.std(axis=0,ddof=1)
    corr=matriz_psd(np.corrcoef(res,rowvar=False)); c=[nombres.index(k) for k in ('ACERO','ALUMINIO','CABLE')]
    rho=float(np.mean([corr[i,j] for i,j in combinations(c,2)]))
    return dict(nombres=nombres,ultimo=np.array([series[k][29] for k in nombres]),deriva=res.mean(axis=0),sigma=sig,correlacion=corr,beta_tc=betas,tc_sigma=float(fx.std(ddof=1)),tc_deriva=float(fx.mean()),rho_commodities=rho,residuos=res)

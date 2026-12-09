"""Evidencia de la primera trayectoria real; no vuelve a sortear ni autoriza."""
from math import sqrt, erf
from .diseno_student import STUDENT

CAMPOS = ('actividad','mes_indice','metodo','x','fijo','variable','se','n',
          'media_x','sxx','gl','escala','z','u','cuantil','a','m','b',
          'media_condicional','error','costo','formula')


def _regresion(a, x, z, costo, modo, diseno):
    base = a['fijo'] + a['variable_por_unidad']*x
    se = a['se_residual']
    fila = dict(x=x, fijo=a['fijo'], variable=a['variable_por_unidad'],
                se=se, media_condicional=base, error=costo-base)
    if modo == STUDENT:
        import numpy as np
        from scipy.special import ndtr, stdtrit
        d = diseno.prediccion[a['actividad']]
        n, media, sxx = (d[k] for k in ('n','media_x','sxx'))
        escala = se*sqrt(1+1/n+(x-media)**2/sxx)
        u = float(np.clip(ndtr(z),np.nextafter(0.,1.),np.nextafter(1.,0.)))
        fila.update(n=n,media_x=media,sxx=sxx,gl=n-2,escala=escala,u=u,
                    cuantil=float(stdtrit(n-2,u)),formula='fijo + variable*x + escala*t_inv(u,gl)')
    else:
        fila.update(escala=se,cuantil=z,formula='fijo + variable*x + se*z')
    return fila


def _triangular(a, z):
    lo,m,hi = (a['triangular'][k] for k in ('a','m','b'))
    u = .5*(1+erf(z/sqrt(2)))
    formula = 'a' if lo==hi else ('a+sqrt(u*(b-a)*(m-a))' if u<(m-lo)/(hi-lo)
                                  else 'b-sqrt((1-u)*(b-a)*(b-m))')
    return dict(a=lo,m=m,b=hi,u=u,formula=formula)


def detalle(a, cargas, z, costos, modo, diseno):
    filas = []
    for i,(zi,ci) in enumerate(zip(z,costos)):
        zi,ci = float(zi),float(ci)
        f = dict.fromkeys(CAMPOS)
        f.update(actividad=a['actividad'],mes_indice=i,metodo=a['metodo'],z=zi,costo=ci)
        extra = (_regresion(a,float(cargas[i]),zi,ci,modo,diseno)
                 if a['metodo']=='REGRESION' else _triangular(a,zi))
        f.update(extra)
        filas.append(f)
    return filas

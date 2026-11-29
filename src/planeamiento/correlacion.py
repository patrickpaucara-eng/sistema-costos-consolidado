"""S11: cópula gaussiana explícita para marginales triangulares de N11.
No calibra ni presupone correlaciones; la matriz corresponde a las normales
latentes, no a la correlación Pearson de los factores transformados.
"""
from math import sqrt, erf, isfinite
from random import Random


def _val(v):
    """Coeficiente de correlación finito y no booleano."""
    return type(v) in (int,float) and isfinite(v) and -1 <= v <= 1


def _matriz(factores, correlacion):
    """Mapa cuadrado por nombres; orden independiente de JSON."""
    ks = sorted(factores)
    if not isinstance(correlacion,dict) or set(correlacion)!=set(ks):
        raise ValueError('Correlación debe incluir todos los factores')
    a = []
    for k in ks:
        fila = correlacion[k]
        if not isinstance(fila,dict) or set(fila)!=set(ks) or not all(_val(x) for x in fila.values()) or fila[k]!=1:
            raise ValueError('Matriz de correlación inválida')
        a.append([fila[j] for j in ks])
    if any(abs(a[i][j]-a[j][i])>1e-12 for i in range(len(a)) for j in range(len(a))):
        raise ValueError('Matriz no simétrica')
    return ks,a


def _cholesky(a):
    """Factor semidefinido positivo, incluidas dependencias perfectas."""
    n = len(a)
    l = [[0.0]*n for _ in a]
    for i in range(n):
        for j in range(i+1):
            v = a[i][j]-sum(l[i][k]*l[j][k] for k in range(j))
            if i==j:
                if v < -1e-12:
                    raise ValueError('Correlación no semidefinida positiva')
                l[i][j]=sqrt(max(v,0))
            elif l[j][j]>1e-12:
                l[i][j]=v/l[j][j]
            elif abs(v)>1e-12:
                raise ValueError('Correlación no semidefinida positiva')
    return l


def _triangular(u,a,m,b):
    """Inversa de la CDF triangular, incluidos límites degenerados."""
    if a==b:
        return a
    f=(m-a)/(b-a)
    if u <= f:
        return a+sqrt(u*(b-a)*(m-a))
    return b-sqrt((1-u)*(b-a)*(b-m))


def generador_correlacion(factores, correlacion, semilla):
    """Devuelve un generador reproducible de vectores de factores."""
    ks,a=_matriz(factores,correlacion)
    l=_cholesky(a)
    r=Random(semilla)
    def siguiente():
        """Una realización de la cópula con marginales triangulares."""
        z=[r.gauss(0,1) for _ in ks]
        u=[(1+erf(sum(v*w for v,w in zip(f,z))/sqrt(2)))/2 for f in l]
        return {k:_triangular(p,*factores[k]) for k,p in zip(ks,u)}
    return siguiente

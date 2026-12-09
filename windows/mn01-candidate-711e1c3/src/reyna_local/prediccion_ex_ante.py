"""P05, candidato experimental. No se publica por C39 ni sustituye M34.
Selección prequential por error absoluto y propagación de incertidumbre del X.
Los errores de cantidad se estiman solo con realizaciones ya disponibles.
"""
import numpy as np

METODOS = ('ULTIMO', 'MEDIANA3', 'ESTACIONAL12')
MIN_ERRORES = 6


def pronostico(serie, origen, destino, metodo):
    """Serie indexada por mes entero. Se exige al menos un dato al origen."""
    if destino <= origen or metodo not in METODOS:
        raise ValueError('horizonte o método inválido')
    historia = {p: float(v) for p,v in serie.items() if p <= origen}
    if not historia:
        raise ValueError('sin historia al origen')
    if any(not np.isfinite(v) or v < 0 for v in historia.values()):
        raise ValueError('inductor fuera de soporte')
    valores = [historia[p] for p in sorted(historia)]
    if metodo == 'MEDIANA3':
        return float(np.median(valores[-3:]))
    if metodo == 'ESTACIONAL12' and destino - 12 in historia:
        return historia[destino - 12]
    return valores[-1]


def elegir(registros, origen):
    """Pseudopredicciones cuyo resultado ya se conocía al origen."""
    disponibles = [r for r in registros if r['destino'] <= origen]
    if len(disponibles) < MIN_ERRORES:
        return 'ULTIMO'
    return min(METODOS, key=lambda m: sum(abs(r['real']-r[m]) for r in disponibles))


def errores_historicos(serie, origen, horizonte):
    """Pronósticos de h pasos, selección anidada y errores disponibles.
    Los errores usados para elegir una política en t ya se observaron en t.
    """
    if horizonte < 1:
        raise ValueError('horizonte inválido')
    historia = {p: float(v) for p,v in serie.items() if p <= origen}
    if any(not np.isfinite(v) or v < 0 for v in historia.values()):
        raise ValueError('inductor fuera de soporte')
    registros = []
    for p in sorted(historia):
        destino = p + horizonte
        if destino not in historia or sum(q <= p for q in historia) < MIN_ERRORES:
            continue
        metodo = elegir(registros, p)
        r = {m: pronostico(historia,p,destino,m) for m in METODOS}
        r.update(origen=p,destino=destino,real=float(historia[destino]),metodo=metodo)
        registros.append(r)
    return registros


def distribucion_x(serie, origen, horizonte, n, rng):
    """Error multiplicativo empírico: no se recortan cantidades negativas.
    No estima una distribución si hay predicciones nulas no identificables.
    """
    registros = errores_historicos(serie,origen,horizonte)
    metodo = elegir(registros,origen)
    punto = pronostico(serie,origen,origen+horizonte,metodo)
    razones = [r['real']/r[r['metodo']] for r in registros if r[r['metodo']] > 0]
    if len(razones) < MIN_ERRORES or len(razones) != len(registros) or punto <= 0:
        return None,dict(metodo=metodo,punto=punto,n_errores=len(razones),motivo='muestra insuficiente o base no positiva')
    x = punto * rng.choice(razones,size=n,replace=True)
    return x,dict(metodo=metodo,punto=punto,n_errores=len(razones),motivo=None)


def mezcla_student(fila, diseno, cantidades, rng):
    """M34 individual condicionada a X, más incertidumbre de X.
    Hipótesis: independencia entre error de X y Student condicional.
    Se conservan las muestras imposibles; el consumidor debe abstenerse.
    """
    q = np.asarray(cantidades,dtype=float)
    if q.ndim != 1 or not np.isfinite(q).all() or np.any(q < 0):
        raise ValueError('cantidades simuladas inválidas')
    m = fila['fijo'] + fila['variable_por_unidad']*q
    escala = fila['se_residual']*np.sqrt(1+1/diseno['n']+(q-diseno['media_x'])**2/diseno['sxx'])
    return m + escala*rng.standard_t(diseno['n']-2,size=len(q))


def ajuste_lineal(x,y):
    x,y = np.asarray(x,dtype=float),np.asarray(y,dtype=float)
    if x.ndim != 1 or x.shape != y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('serie de ajuste inválida')
    if len(x)<MIN_ERRORES or np.ptp(x)<=0:
        return None
    centro = x.mean()
    X = np.column_stack((np.ones(len(x)),x-centro))
    b = np.linalg.lstsq(X,y,rcond=None)[0]
    return np.array([b[0]-b[1]*centro,b[1]])


def razones_costo(x,y):
    """Residuos multiplicativos de verdaderas predicciones rodantes de Y|X.
    X observado se usa para el error condicional, no para pronosticar el futuro.
    """
    x,y = np.asarray(x,dtype=float),np.asarray(y,dtype=float)
    if x.ndim != 1 or x.shape != y.shape or not np.isfinite(x).all() or not np.isfinite(y).all() or np.any(y<0):
        raise ValueError('historia de costo inválida')
    razones = []
    for i in range(MIN_ERRORES,len(x)):
        b = ajuste_lineal(x[:i],y[:i])
        if b is None:
            continue
        estimado = float(b[0]+b[1]*x[i])
        if estimado<=0 or y[i]<0:
            return None
        razones.append(float(y[i]/estimado))
    return razones if len(razones)>=MIN_ERRORES else None


def mezcla_positiva(x,y,fila,cantidades,rng):
    """Candidato de soporte no negativo sin truncación ni rechazo de draws.
    Error condicional empírico, no es Student ni certificación de colas.
    """
    q = np.asarray(cantidades,dtype=float)
    if not np.isfinite(q).all() or np.any(q<0):
        raise ValueError('cantidades simuladas inválidas')
    r = razones_costo(x,y)
    media = fila['fijo']+fila['variable_por_unidad']*q
    if r is None or np.any(media<=0):
        return None
    return media*rng.choice(r,size=len(q),replace=True)


def resumen_muestras(muestras):
    y = np.asarray(muestras,dtype=float)
    if y.ndim != 1 or not len(y) or not np.isfinite(y).all():
        raise ValueError('muestras no finitas o vacías')
    negativas = int(np.count_nonzero(y<0))
    return dict(intervalo=np.quantile(y,[.1,.5,.9]).tolist(),negativas=negativas,
                n=len(y),apto_soporte_muestral=negativas==0)

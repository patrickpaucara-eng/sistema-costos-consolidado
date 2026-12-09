"""Matriz exacta V3 desde la corrida guardada; no resuelve ni aprueba de nuevo."""
from math import isfinite
from .optimizador import _preparar_corrida, total
from .alternativas_operativas import corrida_vigente
from .coordinador import _huella


def _cota(v):
    return v if isfinite(v) else None


def construir(modelo, resultado, fijaciones=None, vector=None):
    _, ctx, _, objetivos, motivos = _preparar_corrida(
        modelo, resultado.get('criterio','lexicografico'), fijaciones)
    if motivos or resultado['estado'] != 'Optimal':
        raise ValueError('Corrida sin solución óptima registrada')
    m = ctx['m']
    if ctx['fino']:
        objetivos.append(ctx['fino']['fin'])
    niveles = resultado['niveles']
    if len(niveles) != len(objetivos):
        raise ValueError('Niveles registrados no concilian con matriz')
    grupos = {i:k for k,vs in ctx.get('grupos_restricciones',{}).items() for i in vs}
    filas_base = len(m.filas)
    for ob, v in zip(objetivos, niveles):
        m.restr(ob, v-1e-7, v+1e-7)
    x = vector['valores'] if vector is not None else None
    if vector is not None and (vector['variables']!=m.nombres or not m.verificar(x)):
        raise ValueError('Vector no concilia con la matriz')
    variables = [dict(variable=n, inferior=_cota(l), superior=_cota(u), entero=bool(e),
                     valor=x[i] if x is not None else None)
                 for i,(n,l,u,e) in enumerate(zip(m.nombres,m.lb,m.ub,m.ent))]
    restricciones, coeficientes = [], []
    for i,(a,l,u) in enumerate(m.filas):
        grupo = grupos.get(i,'fijaciones u otras') if i < filas_base else 'nivel lexicográfico fijado'
        lhs=total(a,x) if x is not None else None
        restricciones.append(dict(fila=i+1, familia=grupo, inferior=_cota(l), superior=_cota(u),
            evaluado=lhs, holgura_inferior=lhs-l if lhs is not None and isfinite(l) else None,
            holgura_superior=u-lhs if lhs is not None and isfinite(u) else None))
        coeficientes.extend(dict(fila=i+1, variable=m.nombres[j], coeficiente=k) for j,k in sorted(a.items()))
    metas = [dict(nivel=i+1, valor=v, sentido='MIN') for i,v in enumerate(niveles)]
    coef_obj = [dict(nivel=i+1, variable=m.nombres[j], coeficiente=k)
                for i,ob in enumerate(objetivos) for j,k in sorted(ob.items())]
    return dict(variables=variables, restricciones=restricciones, coeficientes=coeficientes,
                objetivos=metas, coef_objetivo=coef_obj)


def consulta(snapshot, borrador=False):
    p,v,d,r = corrida_vigente(snapshot,borrador)
    c = next(x for x in snapshot['corridas'] if x['id']==v['corrida'])
    if c.get('huella_modelo') != _huella(d) or v.get('huella_resultado') != _huella(r):
        raise ValueError('Corrida alterada')
    vector = c.get('vector_solver')
    if vector is not None and _huella(vector)!=c.get('huella_vector_solver'):
        raise ValueError('Vector del solver alterado')
    a = construir(d,r,c.get('ajuste'),vector)
    return dict(a, estado='CONDICIONADO', version=v['id'], revision=v['revision'],
        backend=r['backend'], moneda=p['moneda'], solo_prueba=p['solo_prueba'],
        huella_modelo=c['huella_modelo'], autorizable=False,
        limites=['Matriz reconstruida con el mismo constructor V3; coeficientes dispersos; vacío significa sin cota.',
                 'Niveles de minimización registrados y sus restricciones sucesivas; no son el ER.',
                 ('Vector registrado: se verifican las filas con la tolerancia del solver; no prueba causalidad ni factibilidad real.' if vector is not None else 'No se conserva el vector completo de solución histórico: no se certifican holguras individuales.')])

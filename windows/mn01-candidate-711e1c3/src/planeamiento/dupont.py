"""DuPont de lectura sobre la misma corrida contable conciliada.
No presupone ventas, activo, patrimonio ni causalidad. No modifica K4.
"""
from math import isfinite, isclose


def descomponer(ventas, utilidad, activo, patrimonio):
    """Ventas y utilidad del intervalo; activos y patrimonio medios del intervalo."""
    valores = (ventas, utilidad, activo, patrimonio)
    if any(type(v) not in (float, int) or not isfinite(v) for v in valores):
        raise ValueError('Importes DuPont no finitos')
    if min(ventas, activo, patrimonio) <= 0:
        raise ValueError('DuPont requiere ventas, activo y patrimonio positivos')
    margen = utilidad / ventas
    rotacion = ventas / activo
    multiplicador = activo / patrimonio
    roe = utilidad / patrimonio
    if not all(isfinite(v) for v in (margen, rotacion, multiplicador, roe)):
        raise ValueError('Razón DuPont no finita')
    if not isclose(margen * rotacion * multiplicador, roe, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError('Identidad DuPont no concilia')
    return dict(margen=margen, rotacion=rotacion, multiplicador=multiplicador, roe=roe)


def _apertura(contabilidad):
    from .estado_optimo import _d
    cat, a = contabilidad['catalogo'], contabilidad['apertura']
    activo = sum(_d(a[k]) for k, v in cat.items() if v['tipo'] == 'ACTIVO')
    patrimonio = -sum(_d(a[k]) for k, v in cat.items() if v['tipo'] == 'PATRIMONIO')
    return float(activo), float(patrimonio)


def _intervalo(flujos, estados, inicial, etiqueta):
    activo = (inicial[0] + estados[-1]['activo']) / 2
    patrimonio = (inicial[1] + estados[-1]['patrimonio']) / 2
    ventas = sum(f['ventas'] for f in flujos)
    utilidad = sum(e['neto'] for e in estados)
    base = dict(periodo=etiqueta, ventas=ventas, utilidad=utilidad,
                activo_medio=activo, patrimonio_medio=patrimonio)
    try:
        return dict(**base, estado='CALCULADO', **descomponer(ventas, utilidad, activo, patrimonio))
    except ValueError as exc:
        return dict(**base, estado='ABSTENCION', motivo=str(exc), margen=None,
                    rotacion=None, multiplicador=None, roe=None)


def analizar(modelo, resultado):
    """Mensual y acumulado: razón recalculada, no promedio de ratios mensuales."""
    base = ('Ventas devengadas de la corrida; utilidad neta total; '
            'activo y patrimonio medios (apertura/cierre); no anualizado.')
    def abstener(motivo):
        return dict(estado='ABSTENCION', motivo=motivo, base=base, filas=[], acumulado=None)
    c = modelo.get('contabilidad_proyectada')
    es = resultado.get('estados_financieros')
    if not c or not es or resultado.get('estado') != 'Optimal':
        return abstener('Requiere balance de apertura y estados financieros conciliados de la misma corrida')
    try:
        from .estado_optimo import proyectar_optimo
        if proyectar_optimo(resultado, **c) != es:
            return abstener('Estados no coinciden con los movimientos conciliados')
        from .horizonte import meses_completos
        if len(resultado['flujos']) != len(es) or not es:
            return abstener('Flujos y estados deben cubrir el mismo horizonte')
        meses = meses_completos(modelo, len(es))
        apertura = _apertura(c)
        previo = apertura
        filas = []
        for m, f, e in zip(meses, resultado['flujos'], es):
            filas.append(_intervalo([f], [e], previo, m[:7]))
            previo = (e['activo'], e['patrimonio'])
        total = _intervalo(resultado['flujos'], es, apertura, 'Horizonte')
        estado = 'CALCULADO' if total['estado']=='CALCULADO' and all(f['estado']=='CALCULADO' for f in filas) else 'PARCIAL'
        return dict(estado=estado, base=base, filas=filas, acumulado=total)
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        return abstener(str(exc))


def cedula(modelo, resultado):
    """Cédula de lectura: None conserva la distinción entre ausencia y cero."""
    d = analizar(modelo, resultado)
    n = len(resultado['flujos'])
    if not d['filas']:
        return [(d['motivo'], 'No disponible', *([None]*n), None)]
    campos = [('Ventas devengadas','UM','ventas'), ('Utilidad neta','UM','utilidad'),
              ('Activo medio','UM','activo_medio'), ('Patrimonio medio','UM','patrimonio_medio'),
              ('Margen neto (%)','%','margen'), ('Rotación de activos','veces','rotacion'),
              ('Multiplicador patrimonial','veces','multiplicador'), ('ROE (%)','%','roe')]
    def valor(f, k, u):
        x = f[k]
        return x*100 if x is not None and u=='%' else x
    out = [(nombre, u, *(valor(f,k,u) for f in d['filas']), valor(d['acumulado'],k,u))
           for nombre,u,k in campos]
    out.append((d['base'],'Método',*([None]*n),None))
    for f in [*d['filas'],d['acumulado']]:
        if f['estado']=='ABSTENCION':
            out.append((f"{f['periodo']}: {f['motivo']}",'No disponible',*([None]*n),None))
    return out


def comparar_versiones(snapshot, original, alternativa):
    """Comparación de alternativas con igual ámbito, apertura y horizonte.
    Descomposición exacta por promedio de las seis secuencias de sustitución.
    No interpreta una asociación contable como causalidad ni autoriza una versión.
    """
    from itertools import permutations
    from math import prod
    from .forecast_trimestral import _version, _identidad
    if original == alternativa:
        raise ValueError('Seleccione dos versiones distintas')
    v,d,ms = _version(snapshot, original)
    w,e,ns = _version(snapshot, alternativa)
    if v['estado'] not in ('vigente','sustituida'):
        raise ValueError('La referencia debe ser un presupuesto aprobado')
    if _identidad(d) != _identidad(e) or list(ms) != list(ns):
        raise ValueError('Empresa, moneda y horizonte deben coincidir')
    empresa, moneda = _identidad(d)
    res = dict(estado='ABSTENCION', autorizable=False, original=original,
               revision=alternativa, empresa=empresa, moneda=moneda,
               periodos=list(ms), solo_prueba=bool(d.get('fixture_c39') or e.get('fixture_c39')),
               filas=[], nota='Efecto aritmético simétrico, no causalidad. No aprueba ni garantiza ahorros.')
    if not d.get('contabilidad_proyectada') or not e.get('contabilidad_proyectada'):
        return res | dict(motivo='Falta balance de apertura o movimientos conciliados de alguna alternativa')
    cd,ce=d['contabilidad_proyectada'],e['contabilidad_proyectada']
    if cd['catalogo']!=ce['catalogo'] or cd['apertura']!=ce['apertura']:
        return res | dict(motivo='Catálogo y saldos iniciales distintos; no es una comparación homogénea')
    corridas={c['id']:c['resultado'] for c in snapshot['corridas']}
    a,b=analizar(d,corridas[v['corrida']]),analizar(e,corridas[w['corrida']])
    if a['estado']!='CALCULADO' or b['estado']!='CALCULADO':
        return res | dict(motivo='DuPont no disponible en todos los meses: '+str(a.get('motivo','denominadores inválidos'))+' / '+str(b.get('motivo','denominadores inválidos')))
    factores=('margen','rotacion','multiplicador')
    x,y=a['acumulado'],b['acumulado']; efectos={k:0. for k in factores}
    for sec in permutations(factores):
        z={k:x[k] for k in factores}
        for k in sec:
            previo=prod(z.values()); z[k]=y[k]; efectos[k]+=(prod(z.values())-previo)/6
    delta=y['roe']-x['roe']
    if not isclose(sum(efectos.values()),delta,rel_tol=1e-10,abs_tol=1e-12):
        raise ValueError('La descomposición de ROE no concilia')
    filas=[dict(factor=k,base=x[k],alternativa=y[k],efecto_roe_pp=100*efectos[k]) for k in factores]
    filas.append(dict(factor='roe',base=x['roe'],alternativa=y['roe'],efecto_roe_pp=100*delta))
    for k in ('ventas','utilidad','activo_medio','patrimonio_medio'):
        filas.append(dict(factor=k,base=x[k],alternativa=y[k],efecto_roe_pp=None))
    return res | dict(estado='CONDICIONADO',filas=filas,delta_roe_pp=100*delta,
                      delta_utilidad=y['utilidad']-x['utilidad'],
                      delta_caja_final=corridas[w['corrida']]['flujos'][-1]['caja_final']-corridas[v['corrida']]['flujos'][-1]['caja_final'])

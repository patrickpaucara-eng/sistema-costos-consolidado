"""Cotas necesarias de factibilidad; no confunde indicios con un IIS.
No resuelve un segundo MILP ni autoriza relajar compromisos. Las propuestas
opcionales se excluyen del mínimo obligatorio. No supone transferencias.
"""
from collections import defaultdict


def _serie(v, T):
    """Normaliza un escalar/serie ya validado por el modelo."""
    return [v] * T if isinstance(v, (float, int)) else v


def _materiales(d, ordenes):
    """Cota superior de oferta compartida frente a demanda obligatoria total."""
    T = d['T']
    demanda = defaultdict(float)
    responsables = defaultdict(list)
    for o in ordenes:
        for m, v in o.get('receta', {}).items():
            if v:
                demanda[m] += v * o['cantidad']
                responsables[m].append(o['id'])
    filas = []
    for m, q in sorted(demanda.items()):
        v = d['materiales'][m]
        maximo = v['inicial'] + sum(_serie(v.get('llegadas', 0), T)) + sum(_serie(v['limite_compra'], T))
        if q > maximo + 1e-7:
            filas.append(dict(tipo='MATERIAL', material=m, requerido=q, maximo=maximo,
                              deficit=q-maximo, ordenes=responsables[m],
                              accion='Confirmar llegadas, compras autorizadas o transferencias de A; no duplicar stock'))
    return filas


def _capacidad(d, ordenes):
    """Cota de actividades que solo pueden emplear un recurso."""
    T = d['T']
    uso = defaultdict(float)
    responsables = defaultdict(list)
    for o in ordenes:
        for act, recursos in o.get('actividades', {}).items():
            if len(recursos) == 1:
                r, h = next(iter(recursos.items()))
                uso[r] += h * o['cantidad']
                responsables[r].append(o['id'] + '/' + act)
    filas = []
    for r, h in sorted(uso.items()):
        maximo = sum(_serie(d['capacidad'][r], T))
        for k in d.get('inversiones', []):
            maximo += sum(k.get('capacidad', {}).get(r, 0) for t in range(T)
                          if k['inicio'] <= t < k['inicio'] + k['vida'])
        if h > maximo + 1e-7:
            filas.append(dict(tipo='CAPACIDAD', recurso=r, requerido=h, maximo=maximo,
                              deficit=h-maximo, ordenes=responsables[r],
                              accion='Confirmar capacidad o alternativas autorizadas por A/gerente'))
    return filas


def diagnosticar_infactibilidad(d):
    """Emite causas suficientes cuando hay cotas violadas; no diagnóstico completo."""
    os = [o for o in d.get('ordenes', []) if o.get('comprometida', True) or 'en_curso' in o]
    filas = _materiales(d, os) + _capacidad(d, os)
    filas += [dict(tipo='VENTANA', orden=o['id'], accion='Confirmar ventana permitida')
              for o in os if not o.get('ventana', list(range(d['T'])))]
    return dict(cotas_violadas=filas, completo=False,
                aviso='Cotas necesarias, no IIS. Sin causa por cotas, revisar caja, plazos, precedencias y reservas con el gerente; no se relajan restricciones.')


def diagnosticar_modelo(d, *, backend='pulp', tiempo=10, fijaciones=None):
    """Diagnóstico bajo demanda del MILP agregado, sin relajar ni publicar un plan.

    Las familias identifican restricciones, no una causa económica única.
    Conserva las mismas políticas y matriz que optimizar().
    """
    from .optimizador import _componentes_modelo, _armar_matriz, term
    from .politicas_vigencia import preparar_modelo
    from .validacion_datos import validar_datos
    from .calendario import validar_slots_fechados
    from .conflictos import nucleo_conflicto
    d = preparar_modelo(d)
    validar_datos(d)
    validar_slots_fechados(d)
    ctx = _componentes_modelo(d)
    _armar_matriz(d,ctx)
    m = ctx['m']
    grupos = ctx['grupos_restricciones']
    inicio = len(m.filas)
    for nombre, val in (fijaciones or {}).items():
        m.restr(term(m.nombres.index(nombre)),val,val)
    if fijaciones:
        grupos['fijaciones'] = list(range(inicio,len(m.filas)))
    resultado = nucleo_conflicto(m,grupos,backend=backend,tiempo=tiempo)
    resultado['cotas'] = diagnosticar_infactibilidad(d)
    return resultado

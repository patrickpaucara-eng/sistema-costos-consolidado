"""S16: posiciones, niveles y K4 de la misma corrida integrada."""
from copy import deepcopy
from .red_productiva import validar_red, _validar_cambios


def aplicar_red_vigente(modelo, anterior, vigente):
    """Remapea el aprobado, no un borrador; no audita con caja sin préstamos."""
    if not vigente or 'red_cercana' not in modelo:
        return modelo
    if not anterior or 'red_cercana' not in anterior:
        raise ValueError('Cambio de modelo productivo requiere apertura conciliada')
    d = deepcopy(modelo)
    previo = anterior['red_cercana']
    red = d['red_cercana']
    programa = vigente['programacion_fina']
    _,viejos,_ = validar_red(previo)
    _,actuales,_ = validar_red(red)
    iniciadas = d.get('iniciadas_red',[])
    activas,_ = _validar_cambios(previo,programa,red,iniciadas,d.get('cancelaciones_red'))
    por_fecha = {a:i for i,(a,b) in enumerate(actuales)}
    posiciones = {p['id']:p for p in programa}
    for l in red['lotes']:
        if l['id'] not in posiciones:
            continue
        p = posiciones[l['id']]
        s = por_fecha.get(viejos[p['inicio']][0])
        if s is None or p['recurso'] not in l['recursos']:
            if l['id'] in activas:
                raise ValueError('Operación iniciada requiere saldo de avance certificado')
            l.pop('comunicado',None)
            continue
        l['comunicado'] = [p['recurso'],s]
        if l['id'] in activas:
            l['en_curso'] = True
    validar_red(red)
    return d


def niveles_red(red):
    """Nivel de grupo por dependencias físicas; un ciclo no inventa jerarquía."""
    grupos = {l.get('grupo',l['id']) for l in red['lotes']}
    salida = {g:set() for g in grupos}
    consumo = {g:set() for g in grupos}
    for l in red['lotes']:
        g = l.get('grupo',l['id'])
        salida[g].update(k for k,q in l['salidas'].items() if q)
        consumo[g].update(k for k,q in l['insumos'].items() if q)
    deps = {g:{h for h in grupos-{g} if salida[h]&consumo[g]} for g in grupos}
    n = {}
    while deps:
        listos = sorted(g for g,hs in deps.items() if hs<=n.keys())
        if not listos:
            n.update({g:None for g in deps})
            break
        for g in listos:
            ns = [n[h] for h in deps.pop(g)]
            n[g] = 1+max(ns,default=0)
    return n


def tareas_red(modelo):
    """Vista de COMPROMISO por operación y grupo, no entidad persistente nueva."""
    red = modelo['red_cercana']
    niveles = niveles_red(red)
    return [dict(id=l['id'],ot=l.get('grupo',l['id']),actividad=l['id'],duracion=l['duracion'],
                 nivel=niveles[l.get('grupo',l['id'])]) for l in red['lotes']]


def cambio_economico_red(modelo,sol,previa):
    """Cambios de pagos/consumos/salidas o caja no pueden aprobarse automáticamente."""
    if not previa:
        return True
    antes = previa['modelo_resuelto']['red_cercana']
    ahora = modelo['red_cercana']
    campos = ('stock','llegadas','entregas','caja_inicial','caja_min','cobros','pagos')
    if any(antes[k]!=ahora[k] for k in campos):
        return True
    def economia(red):
        return {l['id']:{k:l[k] for k in ('insumos','salidas','pago','costo_incremental','obligatorio')} for l in red['lotes']}
    return economia(antes)!=economia(ahora) or previa['resultado'].get('flujos')!=sol.get('flujos')

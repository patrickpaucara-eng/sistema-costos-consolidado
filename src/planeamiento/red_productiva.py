"""S10: ensayo físico de lotes y coproductos sobre la matriz común de B.

No es un contrato nuevo de A ni emite compromisos/instrucciones. Los lotes,
calendarios, salidas, pagos y costos incrementales son datos explícitos del
escenario. Una transferencia no es venta. Sin coeficientes publicados no se
habilita la operación real; este análisis no sustituye estados de N5.
"""
from collections import defaultdict
from copy import deepcopy
from math import isfinite, inf
from time import monotonic
from .calendario import _intervalos
from .optimizador import Modelo, total


def _num(x):
    """Cantidad real finita no negativa, no booleana."""
    return type(x) in (int, float) and isfinite(x) and x >= 0


def _id(x):
    """Identificador no vacío."""
    return isinstance(x, str) and bool(x.strip())


def _cantidades(m, claves):
    """Cantidades explícitas de recursos conocidos."""
    if not isinstance(m, dict) or set(m) - claves or not all(_num(x) for x in m.values()):
        raise ValueError('Cantidades de insumos/salidas inválidas')


def _serie(a, n):
    """Serie con una cifra explícita por frontera temporal."""
    if not isinstance(a, list) or len(a) != n or not all(_num(x) for x in a):
        raise ValueError('Serie incompleta o inválida')


def _campos(d, requeridos, opcionales=()):
    """No descarta campos desconocidos o requeridos ausentes."""
    if not isinstance(d, dict) or not set(requeridos) <= d.keys() or set(d) - set(requeridos) - set(opcionales):
        raise ValueError('Campos de escenario productivo inválidos')


def _validar_lote(l, d, n):
    """Valida una instancia de lote (indivisible); no infiere rendimientos."""
    _campos(l, ('id', 'fuente', 'duracion', 'recursos', 'insumos', 'salidas', 'pago', 'costo_incremental', 'obligatorio'),
            ('inicio_min', 'fin_max', 'comunicado', 'en_curso', 'grupo', 'predecesoras'))
    if not _id(l['id']) or not _id(l['fuente']) or type(l['obligatorio']) is not bool:
        raise ValueError('Identidad, fuente u obligatoriedad inválida')
    if type(l['duracion']) is not int or not 1 <= l['duracion'] <= n:
        raise ValueError('Duración de lote inválida')
    rs = l['recursos']
    if not isinstance(rs, list) or not rs or not all(_id(r) and r in d['capacidad'] for r in rs) or len(set(rs)) != len(rs):
        raise ValueError('Recursos de lote inválidos')
    for k in ('insumos', 'salidas'):
        _cantidades(l[k], set(d['stock']))
    if not _num(l['pago']) or not _num(l['costo_incremental']):
        raise ValueError('Pago o costo incremental ausente/inválido')
    if 'grupo' in l and not _id(l['grupo']):
        raise ValueError('Grupo de operaciones inválido')
    ps = l.get('predecesoras',[])
    if not isinstance(ps,list) or not all(_id(x) for x in ps) or len(set(ps))!=len(ps):
        raise ValueError('Predecesoras inválidas')
    a, b = l.get('inicio_min', 0), l.get('fin_max', n)
    if type(a) is not int or type(b) is not int or not 0 <= a <= b <= n:
        raise ValueError('Ventana inválida')
    c = l.get('comunicado')
    if c is not None and (not isinstance(c, (tuple, list)) or len(c) != 2 or c[0] not in rs or type(c[1]) is not int or not 0 <= c[1] < n):
        raise ValueError('Posición comunicada inválida')
    if type(l.get('en_curso', False)) is not bool or (l.get('en_curso') and (not l['obligatorio'] or c is None)):
        raise ValueError('Operación iniciada debe ser obligatoria y fija')


def validar_red(d):
    """Valida calendario de slots, horizonte, oferta, demanda y pagos explícitos."""
    _campos(d, ('fuente', 'slots', 'periodos', 'capacidad', 'stock', 'llegadas', 'entregas', 'caja_inicial', 'caja_min', 'cobros', 'pagos', 'lotes'))
    if not _id(d['fuente']):
        raise ValueError('Fuente del escenario requerida')
    intervalos = _intervalos(d['slots'], exigir_nivel=False)
    n = len(intervalos)
    if len({b-a for a,b in intervalos}) != 1:
        raise ValueError('Slots de duración uniforme requeridos')
    ps = _intervalos(d['periodos'])
    if ps[0][0] != intervalos[0][0] or ps[-1][1] != intervalos[-1][1]:
        raise ValueError('Horizontes no coinciden')
    if any(sum(a <= s < e <= b for a,b in ps) != 1 for s,e in intervalos):
        raise ValueError('Slot cruza límite de período')
    if not isinstance(d['capacidad'], dict) or not d['capacidad'] or any(not _id(r) or not isinstance(v, list) or len(v) != n or any(type(x) is not int or x not in (0, 1) for x in v) for r,v in d['capacidad'].items()):
        raise ValueError('Capacidad de slots inválida')
    _validar_flujos(d, n)
    if not isinstance(d['lotes'], list):
        raise ValueError('Lotes explícitos requeridos')
    for l in d['lotes']:
        _validar_lote(l, d, n)
    if len({l['id'] for l in d['lotes']}) != len(d['lotes']):
        raise ValueError('Lote duplicado')
    _validar_grupos(d['lotes'])
    return n, intervalos, ps


def _validar_grupos(lotes):
    """Cada grupo es indivisible y tiene una operación terminal única con salidas."""
    por_id = {l['id']:l for l in lotes}
    grupos = defaultdict(list)
    for l in lotes:
        if 'grupo' not in l:
            if l.get('predecesoras') or not any(l['salidas'].values()):
                raise ValueError('Operación sin salida o precedencia requiere grupo de lote')
            continue
        grupos[l['grupo']].append(l)
        if any(p not in por_id or por_id[p].get('grupo')!=l['grupo'] for p in l.get('predecesoras',[])):
            raise ValueError('Precedencia debe pertenecer al mismo lote')
    for ls in grupos.values():
        deps = {l['id']:set(l.get('predecesoras',[])) for l in ls}
        terminales = set(deps)-set().union(*deps.values())
        if len(terminales)!=1:
            raise ValueError('Grupo requiere una operación terminal única')
        for l in ls:
            if (l['id'] in terminales)!=any(l['salidas'].values()):
                raise ValueError('Solo la operación terminal publica las salidas')
        while deps:
            listos = {i for i,ps in deps.items() if not ps}
            if not listos:
                raise ValueError('Precedencia cíclica en lote')
            deps = {i:ps-listos for i,ps in deps.items() if i not in listos}


def _validar_flujos(d, n):
    """Los movimientos externos ocurren en fronteras 0..n (n es cierre)."""
    if not isinstance(d['stock'], dict) or not d['stock'] or not all(_id(k) for k in d['stock']):
        raise ValueError('Stock de apertura requerido')
    _cantidades(d['stock'], set(d['stock']))
    for campo in ('llegadas', 'entregas'):
        if not isinstance(d[campo], dict) or set(d[campo]) != set(d['stock']):
            raise ValueError('Serie explícita por cada insumo/salida')
        for a in d[campo].values():
            _serie(a, n+1)
    if not _num(d['caja_inicial']):
        raise ValueError('Caja de apertura inválida')
    for campo in ('caja_min', 'cobros', 'pagos'):
        _serie(d[campo], n+1)


def _posiciones(m, d, n):
    """Una posición por lote; la producción conjunta usa una sola variable."""
    op = {}
    cambios = {}
    costo = {}
    fin = {}
    for l in d['lotes']:
        i, dur = l['id'], l['duracion']
        opciones = {}
        for r in l['recursos']:
            for s in range(l.get('inicio_min', 0), l.get('fin_max', n)-dur+1):
                if not all(d['capacidad'][r][s:s+dur]):
                    continue
                if l.get('en_curso') and list(l['comunicado']) != [r,s]:
                    continue
                j = m.var(f'lote:{len(op)}', 0, 1, True)
                op[i,r,s] = j
                opciones[j] = 1
                # Cancelar un lote comunicado cuenta también como cambio: 1 - conservar.
                cambios[j] = -int(l.get('comunicado') is not None and list(l['comunicado']) == [r,s])
                costo[j] = l['costo_incremental']
                fin[j] = s+dur
        m.restr(opciones, 1 if l['obligatorio'] else 0, 1)
    return op, cambios, costo, fin


def _enlazar_operaciones(m,d,op):
    """Selección común y precedencia temporal dentro de un lote indivisible."""
    from .optimizador import sumar
    lotes = {l['id']:l for l in d['lotes']}
    sel = defaultdict(dict)
    starts = defaultdict(dict)
    fins = defaultdict(dict)
    base = {}
    for (i,r,s),j in op.items():
        sel[i][j]=1
        starts[i][j]=-s
        fins[i][j]=s+lotes[i]['duracion']
    for l in d['lotes']:
        i = l['id']
        g = l.get('grupo')
        if g is None:
            continue
        if g in base:
            m.restr(sumar(sel[i],{j:-v for j,v in sel[base[g]].items()}),0,0)
        else:
            base[g]=i
        for p in l.get('predecesoras',[]):
            m.restr(sumar(fins[p],starts[i]),u=0)


def _ocupacion(m, d, op):
    """No solapar actividades de un recurso, incluso al cruzar períodos."""
    por_id = {l['id']: l for l in d['lotes']}
    filas = defaultdict(dict)
    for (i,r,s), j in op.items():
        for t in range(s,s+por_id[i]['duracion']):
            filas[r,t][j] = 1
    for (r,t), co in filas.items():
        m.restr(co, u=d['capacidad'][r][t])


def _balances(m, d, op, n):
    """Consumo al inicio, salidas al finalizar; no se crean cobros por transferir."""
    lotes = {l['id']: l for l in d['lotes']}
    for t in range(n+1):
        for k, inicial in d['stock'].items():
            co = {j: (lotes[i]['salidas'].get(k,0) if s+lotes[i]['duracion'] <= t else 0)
                   - (lotes[i]['insumos'].get(k,0) if s <= t else 0) for (i,r,s),j in op.items()}
            saldo = inicial + sum(d['llegadas'][k][:t+1]) - sum(d['entregas'][k][:t+1])
            m.restr(co, l=-saldo)
        caja = d['caja_inicial'] + sum(d['cobros'][:t+1]) - sum(d['pagos'][:t+1])
        co = {j:-lotes[i]['pago'] for (i,r,s),j in op.items() if s <= t}
        m.restr(co, l=d['caja_min'][t]-caja)


def _modelo(d,n):
    """Matriz de lotes, recursos y balances temporales con grupos auditables."""
    m = Modelo()
    grupos = {}
    op, cambios, costo, fin = _posiciones(m,d,n)
    _enlazar_operaciones(m,d,op)
    grupos['lotes'] = list(range(len(m.filas)))
    a = len(m.filas)
    _ocupacion(m,d,op)
    grupos['capacidad'] = list(range(a,len(m.filas)))
    a = len(m.filas)
    _balances(m,d,op,n)
    grupos['disponibilidad'] = list(range(a,len(m.filas)))
    return m,op,(cambios,costo,fin),grupos


def _resolver_lexico(m, objetivos, backend, tiempo):
    """No publica un incumbente; tiempo compartido por todas las prioridades."""
    limite = monotonic()+tiempo
    x = None
    for obj in objetivos:
        restante = limite-monotonic()
        if restante <= 0:
            return 'Límite', None
        estado,x = m.resolver(obj,backend,restante)
        if estado != 'Optimal' or x is None:
            return estado,None
        v = total(obj,x)
        # Costos decimales: igualdad a la cifra del incumbente certificado.
        m.restr(obj,v,v)
    return 'Optimal',x


def auditar_red(d, programacion):
    """Reconstrucción independiente por movimientos, no lee variables MILP."""
    n, _, _ = validar_red(d)
    lotes = {l['id']:l for l in d['lotes']}
    elegidas = _auditar_posiciones(d,programacion,lotes,n)
    stock = deepcopy(d['stock'])
    caja = d['caja_inicial']
    filas = []
    for t in range(n+1):
        for k in stock:
            stock[k] += d['llegadas'][k][t] - d['entregas'][k][t]
        caja += d['cobros'][t] - d['pagos'][t]
        for i,(r,s) in elegidas.items():
            l = lotes[i]
            if s+l['duracion'] == t:
                for k,q in l['salidas'].items():
                    stock[k] += q
            if s == t:
                for k,q in l['insumos'].items():
                    stock[k] -= q
                caja -= l['pago']
        if min(stock.values()) < -1e-7 or caja < d['caja_min'][t]-1e-7:
            raise ValueError('Saldo intraperíodo inválido en frontera '+str(t))
        filas.append(dict(frontera=t, stock=deepcopy(stock), caja=caja))
    return filas


def _auditar_posiciones(d, programa, lotes,n):
    """Verifica dominio, unicidad, ventanas, recursos y compromisos fijos."""
    elegidas = {}
    ocupadas = set()
    for p in programa:
        i,r,s = p['id'],p['recurso'],p['inicio']
        if i not in lotes or i in elegidas or type(s) is not int:
            raise ValueError('Lote desconocido/duplicado')
        l = lotes[i]
        fin = s+l['duracion']
        if r not in l['recursos'] or not l.get('inicio_min',0) <= s < fin <= l.get('fin_max',n):
            raise ValueError('Asignación fuera de dominio')
        if l.get('en_curso') and list(l['comunicado']) != [r,s]:
            raise ValueError('Se movió operación iniciada')
        for t in range(s,fin):
            if not d['capacidad'][r][t] or (r,t) in ocupadas:
                raise ValueError('Capacidad de recurso excedida')
            ocupadas.add((r,t))
        elegidas[i] = (r,s)
    if any(l['obligatorio'] and i not in elegidas for i,l in lotes.items()):
        raise ValueError('Lote obligatorio omitido')
    _auditar_grupos(lotes,elegidas)
    return elegidas


def _auditar_grupos(lotes,elegidas):
    """No permite selección parcial ni terminar antes de la predecesora."""
    estados = {}
    for i,l in lotes.items():
        g = l.get('grupo')
        if g is not None and estados.setdefault(g,i in elegidas)!=(i in elegidas):
            raise ValueError('Selección parcial de lote')
        if i in elegidas:
            for p in l.get('predecesoras',[]):
                if p not in elegidas or elegidas[p][1]+lotes[p]['duracion']>elegidas[i][1]:
                    raise ValueError('Precedencia de lote incumplida')


def _resumen(d, programa, filas, slots, periodos):
    """Conserva saldos de corte y asigna horas a cada período sin duplicar."""
    lotes = {l['id']:l for l in d['lotes']}
    salida = []
    for (a,b), p in zip(periodos,d['periodos']):
        s = next(i for i,(x,y) in enumerate(slots) if x == a)
        f = next(i+1 for i,(x,y) in enumerate(slots) if y == b)
        horas = defaultdict(float)
        for op in programa:
            l = lotes[op['id']]
            for t in range(max(s,op['inicio']),min(f,op['inicio']+l['duracion'])):
                horas[op['recurso']] += (slots[t][1]-slots[t][0]).total_seconds()/3600
        salida.append(dict(periodo=deepcopy(p),horas=dict(horas),
                           apertura_frontera=deepcopy(filas[s]), cierre_frontera=deepcopy(filas[f])))
    return salida


def movimientos_red(d, programa):
    """Movimientos físicos por lote/frontera, sin valorización ni venta interna.

    Las salidas se incorporan en fin; los consumos al inicio. Cobros/pagos
    externos son series independientes, no se generan por una salida de lote.
    """
    n,_,_ = validar_red(d)
    lotes = {l['id']:l for l in d['lotes']}
    elegidas = _auditar_posiciones(d,programa,lotes,n)
    mov = []
    for i,(r,s) in elegidas.items():
        l = lotes[i]
        for k,q in l['insumos'].items():
            if q:
                mov.append(dict(frontera=s,lote=i,recurso=k,tipo='CONSUMO',cantidad=q))
        for k,q in l['salidas'].items():
            if q:
                mov.append(dict(frontera=s+l['duracion'],lote=i,recurso=k,tipo='SALIDA_INTERNA',cantidad=q))
    for k in d['stock']:
        for t in range(n+1):
            for tipo,campo in (('LLEGADA_EXTERNA','llegadas'),('ENTREGA_EXTERNA','entregas')):
                q=d[campo][k][t]
                if q:
                    mov.append(dict(frontera=t,lote=None,recurso=k,tipo=tipo,cantidad=q))
    return sorted(mov,key=lambda x:(x['frontera'],x['tipo'],x['recurso'],x['lote'] or ''))


def planificar_red(d, *, backend='pulp', tiempo=10):
    """Propuesta de ensayo; objetivo estabilidad, costo incremental, terminación.

    No emite instrucción ni calcula utilidad contable: pagos/costos de lotes
    son explícitos, no se suman costos completos de padre e hijos.
    """
    if not _num(tiempo) or tiempo == 0:
        raise ValueError('Tiempo inválido')
    n,slots,periodos = validar_red(d)
    m,op,objetivos,_ = _modelo(d,n)
    estado,x = _resolver_lexico(m,objetivos,backend,tiempo)
    if x is None:
        return dict(estado=estado, programacion=[], operativo=False)
    programa = [dict(id=i,recurso=r,inicio=s) for (i,r,s),j in op.items() if x[j]>.5]
    filas = auditar_red(d,programa)
    comunicados = sum(l.get('comunicado') is not None for l in d['lotes'])
    return dict(estado=estado,programacion=programa,saldos=filas,operativo=False,
                cambios=comunicados+round(total(objetivos[0],x)),
                costo_incremental=total(objetivos[1],x), movimientos=movimientos_red(d,programa),
                periodos=_resumen(d,programa,filas,slots,periodos),
                aviso='Ensayo físico: K4 y conciliación A/PLAN requeridos antes de operación')


def _validar_cambios(anterior, programa, nuevo, iniciadas, cancelaciones):
    """No permite retirar compromisos ni cambiar una operación iniciada en silencio."""
    viejos = {l['id']:l for l in anterior['lotes']}
    actuales = {l['id']:l for l in nuevo['lotes']}
    previos = {p['id']:p for p in programa}
    if not isinstance(iniciadas,(list,tuple,set,frozenset)) or not set(iniciadas) <= previos.keys():
        raise ValueError('Operaciones iniciadas desconocidas')
    activas = set(iniciadas) | {i for i in previos if viejos[i].get('en_curso')}
    if activas-actuales.keys():
        raise ValueError('No se puede retirar un lote iniciado')
    cancelaciones = {} if cancelaciones is None else cancelaciones
    if not isinstance(cancelaciones,dict) or not all(i in previos and _id(m) for i,m in cancelaciones.items()):
        raise ValueError('Cancelaciones requieren identidad y motivo explícitos')
    retiradas = previos.keys()-actuales.keys()
    degradadas = {i for i in previos.keys() & actuales.keys() if viejos[i]['obligatorio'] and not actuales[i]['obligatorio']}
    if set(cancelaciones) != retiradas | degradadas or activas & set(cancelaciones):
        raise ValueError('Retirar un lote comunicado o compromiso exige cancelación explícita')
    campos = ('duracion','insumos','salidas','pago','costo_incremental')
    for i in activas:
        if (any(viejos[i][k]!=actuales[i][k] for k in campos) or not actuales[i]['obligatorio']
                or viejos[i].get('grupo')!=actuales[i].get('grupo')
                or viejos[i].get('predecesoras',[])!=actuales[i].get('predecesoras',[])):
            raise ValueError('Lote iniciado requiere conciliación de cambios/avance certificado')
    return activas, cancelaciones


def preparar_reprogramacion(anterior, programa, nuevo, iniciadas=(), *, cancelaciones=None):
    """Remapea comunicación por fecha absoluta; hechos/faltantes los aporta PLAN.

    No deduce avance ni traslada automáticamente una operación iniciada cuyo
    comienzo quedó antes del nuevo corte; se exige saldo pendiente certificado.
    No convierte motivos declarados de ensayo en autorizaciones reales K4.
    """
    _, viejos, _ = validar_red(anterior)
    _, actuales, _ = validar_red(nuevo)
    auditar_red(anterior, programa)
    activas, canceladas = _validar_cambios(anterior,programa,nuevo,iniciadas,cancelaciones)
    por_fecha = {a:i for i,(a,b) in enumerate(actuales)}
    previos = {p['id']:p for p in programa}
    d = deepcopy(nuevo)
    fuera = []
    for l in d['lotes']:
        if l['id'] not in previos:
            continue
        p = previos[l['id']]
        s = por_fecha.get(viejos[p['inicio']][0])
        if s is None or p['recurso'] not in l['recursos']:
            if l['id'] in activas:
                raise ValueError('Lote iniciado fuera de nuevo horizonte: requiere saldo pendiente certificado')
            l.pop('comunicado',None)
            fuera.append(l['id'])
            continue
        l['comunicado'] = [p['recurso'],s]
        if l['id'] in activas:
            l['en_curso'] = True
    validar_red(d)
    return dict(modelo=d, canceladas=sorted(canceladas), motivos_cancelacion=deepcopy(canceladas),
                comunicaciones_fuera_de_dominio=sorted(fuera))


def diagnosticar_red(d, *, backend='pulp', tiempo=10):
    """Diagnóstico de grupos del ensayo físico, sin cambiar su solución."""
    from .conflictos import nucleo_conflicto
    n,_,_ = validar_red(d)
    m,_,_,grupos = _modelo(d,n)
    return nucleo_conflicto(m,grupos,backend=backend,tiempo=tiempo)

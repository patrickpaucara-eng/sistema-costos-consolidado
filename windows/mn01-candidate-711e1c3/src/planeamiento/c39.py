"""Consumidor C39-1: valida el bloque publicado y proyecta datos a la matriz B.
C39 no trae precios de venta, plazos, multa ni saldos de caja: PLAN los declara.
No se valora nuevamente el inventario, ni se extrapola capacidad medida.
"""
from collections import defaultdict
from copy import deepcopy
from datetime import date
from hashlib import sha256
from json import dumps
from math import isfinite


SECCIONES = ('capacidad', 'recetas', 'ordenes_abiertas', 'stock', 'tasas', 'costos_unitarios', 'faltantes')


def huella(bloque):
    """Serialización exacta convenida en C39_ESQUEMA.md (sin huella)."""
    datos = {k: v for k, v in bloque.items() if k != 'huella'}
    return sha256(dumps(datos, sort_keys=True, ensure_ascii=False, allow_nan=False).encode('utf-8')).hexdigest()


def _num(v, campo):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0:
        raise ValueError(f'C39 {campo}: número finito no negativo requerido')
    return v


def _texto(v, campo):
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f'C39 {campo}: texto requerido')
    return v


def _periodo(v):
    try:
        if not isinstance(v, str) or date.fromisoformat(v + '-01').isoformat()[:7] != v:
            raise ValueError
    except (TypeError, ValueError) as e:
        raise ValueError('C39 período mensual inválido') from e
    return v


def _filas(b, nombre, campos, clave):
    """Exige filas completas y claves únicas; informa campo y sección."""
    vistos = set()
    for i, r in enumerate(b[nombre]):
        if not isinstance(r, dict) or not set(campos) <= r.keys():
            raise ValueError(f'C39 {nombre}[{i}]: fila incompleta')
        k = tuple(r[x] for x in clave)
        try:
            if k in vistos:
                raise ValueError(f'C39 {nombre}: fila duplicada {k}')
            vistos.add(k)
        except TypeError as e:
            raise ValueError(f'C39 {nombre}: clave inválida') from e
        yield r


def _validar_capacidad(b):
    actividades = set()
    for r in _filas(b, 'capacidad', ('actividad', 'recurso', 'periodo', 'practica_h', 'comprometida_h', 'libre_h', 'ocio_h', 'fuente'), ('actividad', 'recurso', 'periodo')):
        a = _texto(r['actividad'], 'actividad')
        actividades.add(a)
        if r['recurso'] is not None:
            _texto(r['recurso'], 'recurso')
        _periodo(r['periodo'])
        _texto(r['fuente'], 'fuente capacidad')
        for k in ('practica_h', 'comprometida_h', 'libre_h', 'ocio_h'):
            _num(r[k], k)
        diferencia = r['practica_h'] - r['comprometida_h']
        if abs(r['libre_h'] - max(0, diferencia)) > 0.01 + 1e-10:
            raise ValueError('C39 libre_h no concilia: ' + a)
        if diferencia < 0 and not (r['libre_h'] == 0 and any('sobrecompromiso' in f.casefold() and a.casefold() in f.casefold() for f in b['faltantes'])):
            raise ValueError('C39 sobrecompromiso sin aviso: ' + a)
    return actividades


def _validar_stock_costos(b):
    recursos = set()
    for r in _filas(b, 'stock', ('recurso', 'almacen', 'cantidad', 'valor', 'costo_unitario'), ('recurso', 'almacen')):
        recursos.add(_texto(r['recurso'], 'recurso stock'))
        _texto(r['almacen'], 'almacén')
        for k in ('cantidad', 'valor', 'costo_unitario'):
            _num(r[k], k)
    for r in _filas(b, 'costos_unitarios', ('producto', 'variable', 'fijo_especifico', 'completo'), ('producto',)):
        recursos.add(_texto(r['producto'], 'producto costo'))
        for k in ('variable', 'fijo_especifico', 'completo'):
            _num(r[k], k)
    return recursos


def _validar_tasas(b, actividades):
    for r in _filas(b, 'tasas', ('actividad', 'periodo', 'tasa', 'base', 'inductor'), ('actividad', 'periodo', 'base', 'inductor')):
        _texto(r['actividad'], 'actividad tasa')
        _periodo(r['periodo'])
        _num(r['tasa'], 'tasa')
        _texto(r['inductor'], 'inductor')
        if r['base'] not in ('REAL', 'PROYECTADA'):
            raise ValueError('C39 base de tasa inválida')
        actividades.add(r['actividad'])


def _sin_ciclos(grafo):
    pendientes = {k: set(v) for k, v in grafo.items()}
    while pendientes:
        libres = {k for k, v in pendientes.items() if not v.intersection(pendientes)}
        if not libres:
            raise ValueError('C39 ciclo entre recetas')
        pendientes = {k: v for k, v in pendientes.items() if k not in libres}


def _validar_recetas(b, actividades, recursos):
    grafo = defaultdict(set)
    productos = {_texto(r.get('producto'), 'producto receta') for r in b['recetas'] if isinstance(r, dict)}
    recursos = recursos | productos
    for r in _filas(b, 'recetas', ('producto', 'insumo', 'tipo', 'cantidad', 'merma', 'fuente'), ('producto', 'insumo', 'tipo')):
        producto = _texto(r['producto'], 'producto')
        insumo = _texto(r['insumo'], 'insumo')
        _num(r['cantidad'], 'cantidad receta')
        _num(r['merma'], 'merma')
        fuente = _texto(r['fuente'], 'fuente receta')
        if r['tipo'] == 'ACTIVIDAD':
            if insumo not in actividades:
                raise ValueError('C39 actividad no publicada: ' + insumo)
            if fuente != 'MEDIDA EST':
                partes = fuente.split()
                if len(partes) != 3 or partes[0] != 'HISTORIA' or partes[2] != 'meses' or not partes[1].isdigit() or not 1 <= int(partes[1]) <= 6:
                    raise ValueError('C39 origen de horas no autorizado: ' + fuente)
        elif r['tipo'] in ('MATERIAL', 'COMPONENTE'):
            if insumo not in recursos:
                raise ValueError('C39 insumo no publicado: ' + insumo)
            grafo[producto].add(insumo)
        else:
            raise ValueError('C39 tipo de receta inválido')
    _sin_ciclos(grafo)
    return productos


def _validar_ordenes(b, productos, actividades):
    for r in _filas(b, 'ordenes_abiertas', ('ot', 'producto', 'cantidad', 'valor_en_proceso', 'pendiente_h', 'fecha_compromiso'), ('ot',)):
        ot = _texto(r['ot'], 'OT')
        if r['producto'] not in productos:
            raise ValueError('C39 OT sin receta: ' + ot)
        if not _num(r['cantidad'], 'cantidad OT'):
            raise ValueError('C39 cantidad OT debe ser positiva')
        _num(r['valor_en_proceso'], 'valor en proceso')
        receta_acts = {x['insumo'] for x in b['recetas'] if x['producto'] == r['producto'] and x['tipo'] == 'ACTIVIDAD'}
        if not isinstance(r['pendiente_h'], dict) or set(r['pendiente_h']) - (actividades & receta_acts):
            raise ValueError('C39 horas pendientes inválidas: ' + ot)
        for k, v in r['pendiente_h'].items():
            _num(v, 'pendiente_h ' + k)
        f = r['fecha_compromiso']
        if f is None:
            if not any('fecha_compromiso' in x for x in b['faltantes']):
                raise ValueError('C39 fecha faltante no declarada: ' + ot)
        elif not isinstance(f, str) or date.fromisoformat(f).isoformat() != f:
            raise ValueError('C39 fecha_compromiso inválida: ' + ot)


def validar_bloque(b):
    """Verifica C39-1, huella, dominios, claves y relaciones antes de construir."""
    if not isinstance(b, dict) or b.get('version') != 'C39-1':
        raise ValueError('C39 versión no soportada')
    _periodo(b.get('periodo_base'))
    if any(not isinstance(b.get(k), list) for k in SECCIONES):
        raise ValueError('C39 secciones faltantes o inválidas')
    for aviso in b['faltantes']:
        _texto(aviso, 'faltante')
    if b.get('huella') != huella(b):
        raise ValueError('C39 huella no coincide')
    actividades = _validar_capacidad(b)
    recursos = _validar_stock_costos(b)
    _validar_tasas(b, actividades)
    productos = _validar_recetas(b, actividades, recursos)
    _validar_ordenes(b, productos, actividades)
    if "riesgo" in b:
        from .riesgo_c39 import validar_riesgo
        validar_riesgo(b["riesgo"])
    return deepcopy(b)


def _capacidad(b, periodos):
    """Solo libre_h publicado; rechaza la doble contabilización de recurso físico."""
    capacidad = {}
    por_actividad = defaultdict(set)
    propietario = {}
    filas = set()
    for r in b['capacidad']:
        if r['periodo'] not in periodos:
            continue
        actividad = r['actividad']
        recurso = r['recurso'] or actividad
        if recurso in propietario and propietario[recurso] != actividad:
            raise ValueError('C39 recurso compartido sin capacidad conjunta: ' + recurso)
        propietario[recurso] = actividad
        clave = (recurso, r['periodo'])
        if clave in filas:
            raise ValueError('C39 capacidad duplicada de recurso: ' + recurso)
        filas.add(clave)
        por_actividad[actividad].add(recurso)
        serie = capacidad.setdefault(recurso, [0.0] * len(periodos))
        serie[periodos.index(r['periodo'])] = r['libre_h']
    for recurso in capacidad:
        for periodo in periodos:
            if (recurso, periodo) not in filas:
                raise ValueError(f'C39 capacidad no publicada: {recurso}/{periodo}; cero debe publicarse explícitamente')
    return capacidad, por_actividad


def _materiales(b, plan, ordenes):
    """Solo consumo pendiente directo; no inventa stock ni condiciones de compra.

    Los insumos de una receta de componente no se vuelven a consumir si la OT
    compra/usa el componente. Los costos publicados por A no se recalculan.
    """
    almacenes = plan.get('almacenes')
    if not isinstance(almacenes, list) or not almacenes or any(not isinstance(a, str) or not a for a in almacenes) or len(set(almacenes)) != len(almacenes):
        raise ValueError('PLAN: almacenes disponibles explícitos requeridos')
    saldos = defaultdict(float)
    for r in b['stock']:
        if r['almacen'] in almacenes:
            saldos[r['recurso']] += r['cantidad']
    recursos = {mat for o in ordenes for mat in o['receta']}
    if recursos - saldos.keys():
        raise ValueError('C39 stock no publicado en almacenes autorizados: ' + ', '.join(sorted(recursos - saldos.keys())))
    politicas = plan.get('politica_compras', {})
    if not isinstance(politicas, dict) or set(politicas) - recursos:
        raise ValueError('PLAN política de compras sin consumo pendiente declarado')
    return {mat: _material(saldos[mat], politicas.get(mat)) for mat in sorted(recursos)}


def _material(inicial, politica):
    """Compra prohibida por defecto; si PLAN autoriza, usa precio de oferta explícito."""
    if politica is None:
        return dict(inicial=inicial, limite_compra=0, precio_compra_a=0)
    permitidos = {'limite_compra', 'precio_compra_a', 'plazo_pago', 'plazo_pago_dias', 'llegadas'}
    if not isinstance(politica, dict) or not {'limite_compra', 'precio_compra_a'} <= politica.keys() or set(politica) - permitidos:
        raise ValueError('PLAN política de compras incompleta o intenta reemplazar stock A')
    return dict(inicial=inicial, **deepcopy(politica))


def _orden(r, config, periodos, actividades, recetas, costos, tasas, calendario=None):
    """Horas pendientes totales (no EST completo); venta y caja vienen de PLAN."""
    ot = r['ot']
    cantidad = r['cantidad']
    if r['fecha_compromiso'] is None:
        raise ValueError('C39 OT sin fecha: ' + ot)
    if r['producto'] not in costos:
        raise ValueError('C39 OT sin costo unitario completo: ' + ot)
    if not isinstance(config, dict) or not {'precio_total', 'pago_operativo', 'multa'} <= config.keys():
        raise ValueError('PLAN: precio, pago operativo y multa requeridos para ' + ot)
    acts = {}
    for a, horas in r['pendiente_h'].items():
        if horas == 0:
            continue
        if a not in actividades or not any(t['actividad'] == a and t['periodo'] in periodos for t in tasas):
            raise ValueError('C39 OT sin capacidad/tasa publicada: ' + ot + '/' + a)
        acts[a] = {rec: horas / cantidad for rec in sorted(actividades[a])}
    materiales = {x['insumo'] for x in recetas if x['producto'] == r['producto'] and x['tipo'] != 'ACTIVIDAD'}
    consumos = config.get('consumo_pendiente', {})
    if not isinstance(consumos, dict) or set(consumos) != materiales:
        raise ValueError('PLAN: consumo pendiente total por insumo requerido para ' + ot)
    receta = {k: _num(v, 'consumo pendiente') / cantidad for k, v in consumos.items()}
    receta = {k: v for k, v in receta.items() if v > 0}
    from .calendario import entrega_periodo
    entrega = entrega_periodo(r['fecha_compromiso'], periodos, calendario)
    out = dict(id=ot, producto=r['producto'], cantidad=cantidad, entrega=max(0, entrega),
               fecha_compromiso=r['fecha_compromiso'], vencida_al_inicio=entrega < 0,
               actividades=acts, receta=receta, valor_en_proceso=r['valor_en_proceso'],
               costo_venta_a=costos[r['producto']]['completo'] * cantidad,
               precio_total=config['precio_total'], pago_operativo=config['pago_operativo'],
               multa=config['multa'], comprometida=True)
    _politica_cobranza(config, out, ot)
    if 'fecha_origen' in r:
        out['fecha_origen'] = r['fecha_origen']
        out['fecha_evidencia'] = deepcopy(r['fecha_evidencia'])
    if r.get('ensayo'):
        out['comprometida'] = False
        out['ensayo'] = True
    return out


def _politica_cobranza(config, out, ot):
    """PLAN declara una sola unidad de plazo y las mermas de cobro."""
    claves = {'cobranza', 'cobranza_dias'} & config.keys()
    if len(claves) != 1:
        raise ValueError('PLAN: cobranza explícita de una sola unidad requerida para ' + ot)
    for k in claves | ({'descuento', 'incobrable'} & config.keys()):
        out[k] = deepcopy(config[k])


def _periodos_publicados(plan, b, *, exigir_capacidad=True):
    """Valida continuidad y, para actividad física, capacidad publicada por A."""
    periodos = plan['periodos']
    if not isinstance(periodos, list) or not periodos or periodos != sorted(set(periodos)):
        raise ValueError('PLAN: períodos únicos y cronológicos requeridos')
    for p in periodos:
        _periodo(p)
        if exigir_capacidad and p not in {x['periodo'] for x in b['capacidad']}:
            raise ValueError('C39 capacidad no publicada en ' + p)
    meses = [int(p[:4]) * 12 + int(p[5:]) for p in periodos]
    if any(y != x + 1 for x, y in zip(meses, meses[1:])):
        raise ValueError('PLAN: períodos mensuales deben ser contiguos')
    return periodos


def armar_modelo(bloque, plan):
    """Combina publicación A y políticas B explícitas; no habilita ejecución sin K4."""
    b = validar_bloque(bloque)
    if isinstance(plan, dict) and 'red_integrada' in plan:
        if plan.get('activar_s14') is not True:
            raise ValueError('S14 experimental desactivada: usar PLAN V3 o activar_s14=True')
        if 'restricciones_capacidad' in plan.get('parametros_vigencia', {}):
            raise ValueError('Restricciones vigentes: S14 experimental no admite este techo')
        from .modelo_red_c39 import armar_red_c39
        return armar_red_c39(b, plan)
    if not isinstance(plan, dict) or not {'periodos', 'caja_inicial', 'caja_min', 'M', 'ordenes'} <= plan.keys():
        raise ValueError('PLAN: períodos, caja inicial/mínima, cota y datos por OT requeridos')
    requiere_capacidad = bool(
        b['ordenes_abiertas'] or plan['ordenes'] or plan.get('propuestas_ensayo')
        or plan.get('politica_compras') or plan.get('cercano') or plan.get('inversiones')
        or plan.get('reservas_a_reprogramables') or plan.get('desagregacion')
        or 'restricciones_capacidad' in plan.get('parametros_vigencia', {})
    )
    periodos = _periodos_publicados(plan, b, exigir_capacidad=requiere_capacidad)
    if requiere_capacidad:
        cap, acts = _capacidad(b, periodos)
        from .preparacion_c39 import capacidad_reprogramable
        cap = capacidad_reprogramable(b, periodos, plan, cap)
        from .preparacion_c39 import restringir_capacidad
        cap, restricciones, traza = restringir_capacidad(b, periodos, plan, cap)
        from .calendario import desagregar_c39
        cap, periodos, calendario = desagregar_c39(cap, periodos, plan)
    else:
        # Un PLAN financiero sin órdenes ni otra operación física no consume
        # capacidad. Mantén un mapa vacío; nunca extrapoles ni inventes horas.
        cap, acts, restricciones, traza, calendario = {}, {}, None, [], None
    costos = {x['producto']: x for x in b['costos_unitarios']}
    from .preparacion_c39 import preparar_ordenes
    filas = preparar_ordenes(b, plan)
    if set(plan['ordenes']) != {r['ot'] for r in filas}:
        raise ValueError('PLAN: datos de OT no coinciden con C39')
    from .preparacion_c39 import verificar_horas_pendientes, verificar_consumo_ensayo
    verificar_horas_pendientes(b, filas)
    verificar_consumo_ensayo(b, filas, plan)
    ordenes = [_orden(r, plan['ordenes'][r['ot']], periodos, acts, b['recetas'], costos, b['tasas'], calendario) for r in filas]
    d = dict(T=len(periodos), M=plan['M'], caja_inicial=plan['caja_inicial'], caja_min=plan['caja_min'],
             capacidad=cap, materiales=_materiales(b, plan, ordenes), ordenes=ordenes,
             periodos_c39=periodos, c39_huella=b['huella'], tasas_a=b['tasas'], costos_unitarios_a=b['costos_unitarios'],
             faltantes_c39=b['faltantes'], estado_c39='C39-1 validado; requiere K4',
             fixture_c39=bool(plan.get('propuestas_ensayo')) or any('[SUPUESTO: fixture B]' in f for f in b['faltantes']))
    if 'riesgo' in b:
        d['riesgo_a'] = deepcopy(b['riesgo'])
    if restricciones is not None:
        d['restricciones_capacidad_aplicadas'] = restricciones
        d['traza_restricciones_capacidad'] = traza
    _metadatos_plan(b, plan, d)
    if calendario is not None:
        d['calendario_horizonte'] = calendario
        d['desagregacion_c39'] = True
    return _validar_modelo_plan(d, plan)


def _metadatos_plan(b, plan, d):
    """Conserva el origen de reservas e identidad de recursos."""
    if plan.get('reservas_a_reprogramables'):
        d['reservas_a_reprogramables'] = deepcopy(plan['reservas_a_reprogramables'])
    d['recursos_sin_identidad'] = sorted({r['actividad'] for r in b['capacidad'] if r['recurso'] is None})
    if 'inductores_horas' in plan:
        from .preparacion_c39 import validar_inductores_horas
        d['inductores_horas'] = validar_inductores_horas(b, plan['inductores_horas'])


def _validar_modelo_plan(d, plan):
    """Aplica políticas explícitas sin reemplazar valores de A."""
    for k in ('parametros_vigencia', 'fecha_corte', 'ir', 'igv', 'igv_plazo', 'igv_plazo_dias', 'arrastre', 'ejercicios', 'ir_pago', 'cobros_externos', 'pagos_externos', 'aportes', 'dividendos', 'perfiles', 'tope_credito_nuevo', 'permitir_deuda_terminal', 'gasto_devengado', 'ingreso_devengado_externo', 'penalizacion_cambio', 'cercano', 'fechas_periodos', 'centro_pres', 'recurso_pres', 'contabilidad_proyectada', 'inversiones', 'evaluacion_proyecto', 'indicadores_valor'):
        if k in plan:
            d[k] = deepcopy(plan[k])
    if any(set(k.get('capacidad',{}))-set(d['capacidad']) for k in d.get('inversiones',[])):
        raise ValueError('Inversión con recurso no publicado')
    from .validacion_datos import validar_datos
    from .politicas_vigencia import preparar_modelo
    preparado = preparar_modelo(d)
    validar_datos(preparado)
    from .calendario import validar_slots_fechados
    if "cercano" in preparado:
        from .programacion import validar_ruta_cercana
        validar_ruta_cercana(preparado["cercano"], preparado["T"], preparado["ordenes"])
    validar_slots_fechados(preparado)
    return d


def valorizar_actividades(modelo, asignacion):
    """Vista de horas × tasa publicada (no se agrega de nuevo al costo de venta).
    PROYECTADA tiene prioridad; sin horas como inductor no se inventa una base.
    """
    ordenes = {o['id']: o for o in modelo['ordenes']}
    tasas = modelo['tasas_a']
    periodos = modelo['periodos_c39']
    out = []
    for ot, act, recurso, t in asignacion:
        o = ordenes[ot]
        horas = o['cantidad'] * o['actividades'][act][recurso]
        candidatas = [r for r in tasas if r['actividad'] == act and r['periodo'] == periodos[t]
                      and r['inductor'] == modelo.get('inductores_horas', {}).get(act, 'HORAS')]
        candidatas.sort(key=lambda r: r['base'] != 'PROYECTADA')
        tasa = candidatas[0] if candidatas else None
        out.append(dict(ot=ot, actividad=act, recurso=recurso, periodo=periodos[t], horas=horas,
                        tasa=tasa['tasa'] if tasa else None, base=tasa['base'] if tasa else None,
                        valor=horas * tasa['tasa'] if tasa else None,
                        aviso=None if tasa else 'Sin tasa por horas publicada para el período'))
    return out

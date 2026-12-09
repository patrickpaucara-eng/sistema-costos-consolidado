# -*- coding: utf-8 -*-
"""Panel «Decidir» (sección H de docs/diseno/OLA2_REVISION_DUENO.md; criterios de Oria vistos en clase, 25-nov).
Solo lee el resultado REAL publicado (trazas raíz por recurso) y los atributos del recurso; nunca recalcula el costo.

Clasificación por recurso (rango relevante: el mes):
- REC_COMPORT F/V/M (+ REC_PCT_VAR) si el usuario lo declaró (MEDIDO); si no, por defecto según el elemento (SUPUESTO):
  material y servicios directos variables; el resto fijo.
- REC_CTRL S/N: controlable por el responsable del centro (vacío = S).
- REC_EVIT S/N: fijo evitable (desaparece si se elimina la línea o se terceriza). Vacío = N (SUPUESTO, conservador)."""
from collections import defaultdict
from math import isfinite

VARIABLES_POR_DEFECTO = {"MD", "MAT", "SD"}


def _clasificacion(recursos):
    out = {}
    for r in recursos:
        cod = str(r.get("REC_COD") or r.get("codigo")); ele = str(r.get("elemento") or r.get("REC_ELE") or "")
        modo = str(r.get("REC_COMPORT") or "").strip().upper()
        if modo == "V": v, fuente = 1.0, "MEDIDO"
        elif modo == "F": v, fuente = 0.0, "MEDIDO"
        elif modo == "M": v, fuente = float(r.get("REC_PCT_VAR") or 0) / 100, "MEDIDO"
        else: v, fuente = (1.0 if ele in VARIABLES_POR_DEFECTO else 0.0), "SUPUESTO"
        out[cod] = dict(variable=v, fuente=fuente, controlable=str(r.get("REC_CTRL") or "S").strip().upper() != "N",
                        evitable=str(r.get("REC_EVIT") or "N").strip().upper() == "S")
    return out


def estructura(resultado, recursos):
    """Por producto: ventas, cantidad, CV, CF controlable / no controlable / evitable, MC, utilidad (ER gerencial)."""
    cls = _clasificacion(recursos); prod = {o["codigo"]: o["producto"] for o in resultado["objetos"]}
    p = defaultdict(lambda: dict(ventas=0.0, cantidad=0.0, cv=0.0, cf_controlable=0.0, cf_no_controlable=0.0, cf_evitable=0.0))
    for o in resultado["objetos"]:
        x = p[o["producto"]]; x["ventas"] += float(o.get("ingreso") or 0); x["cantidad"] += float(o.get("cantidad") or 0)
    supuestos = set()
    for t in resultado.get("trazas") or []:
        if not t.get("raiz") or "|" in str(t.get("elemento")): continue
        c = cls.get(str(t["origen"])) or dict(variable=0.0, fuente="SUPUESTO", controlable=True, evitable=False)
        if c["fuente"] == "SUPUESTO": supuestos.add(str(t["origen"]))
        x = p[prod.get(t["objeto"], t["objeto"])]; m = float(t["monto"]); v = m * c["variable"]; f = m - v
        x["cv"] += v; x["cf_controlable" if c["controlable"] else "cf_no_controlable"] += f
        if c["evitable"]: x["cf_evitable"] += f
    filas = []
    for k, x in sorted(p.items()):
        cf = x["cf_controlable"] + x["cf_no_controlable"]; mc = x["ventas"] - x["cv"]
        filas.append({"producto": k, **{a: round(b, 2) for a, b in x.items()}, "margen_contribucion": round(mc, 2), "cf_total": round(cf, 2),
                      "utilidad_operativa": round(mc - cf, 2), "cv_unitario": round(x["cv"] / x["cantidad"], 6) if x["cantidad"] else None,
                      "precio_unitario": round(x["ventas"] / x["cantidad"], 6) if x["cantidad"] else None})
    return filas, sorted(supuestos)


def punto_equilibrio(filas):
    """Preciso: el CF de cada producto (asignado por ABC) entre su MC unitario. Ponderado (Oria: solo si falta información):
    CF total / (Σ MC / Σ ventas)."""
    pre = []
    for f in filas:
        mcu = (f["precio_unitario"] or 0) - (f["cv_unitario"] or 0)
        u = f["cf_total"] / mcu if mcu > 0 else None
        pre.append({"producto": f["producto"], "unidades": round(u, 2) if u is not None else None,
                    "soles": round(u * f["precio_unitario"], 2) if u is not None else None, "mc_unitario": round(mcu, 6)})
    ventas = sum(f["ventas"] for f in filas); mc = sum(f["margen_contribucion"] for f in filas); cf = sum(f["cf_total"] for f in filas)
    pond = round(cf / (mc / ventas), 2) if ventas > 0 and mc > 0 else None
    return {"preciso": pre, "ponderado_soles": pond, "mc_pct": round(mc / ventas, 6) if ventas else None}


def relevancia_10(resultado, umbral=0.10):
    """Regla de Oria: todo elemento que supera el 10 % del costo total es relevante; ordenado por prioridad."""
    nombres = {"md": "Material directo", "mod": "Mano de obra", "cif": "CIF", "admin": "Administración", "gasto_venta": "Ventas", "financiero": "Financiero"}
    tot = {k: sum(float(o.get(k) or 0) for o in resultado["objetos"]) for k in nombres}; T = sum(tot.values()) or 1.0
    return [{"elemento": nombres[k], "importe": round(v, 2), "porcentaje": round(v / T, 4), "relevante": v / T > umbral}
            for k, v in sorted(tot.items(), key=lambda x: -x[1])]


def producir_o_tercerizar(f, unidades, precio_compra, costo_mantener=0.0, costo_transicion=0.0, componente=None, umbral=None, *, fraccion_fijo_evitable=1., oportunidad_total=0.):
    """Caso 1. Costo de producir relevante = CV × unidades + CF evitable del producto; costo de comprar = (precio + mantener) ×
    unidades + transición. Ahorro de tercerizar = producir − comprar (positivo: conviene tercerizar)."""
    if componente is not None:
        return consultar_componente(f, componente, unidades, precio_compra, umbral, costo_mantener, costo_transicion,
                                    fraccion_fijo_evitable=fraccion_fijo_evitable, oportunidad_total=oportunidad_total)
    from math import isfinite
    if not isfinite(fraccion_fijo_evitable) or not 0 <= fraccion_fijo_evitable <= 1 or not isfinite(oportunidad_total) or oportunidad_total < 0:
        raise ValueError("SUPUESTO: fracción evitable entre 0 y 1 y oportunidad total no negativa")
    producir = (f["cv_unitario"] or 0) * unidades + f["cf_evitable"] * fraccion_fijo_evitable + oportunidad_total
    comprar = (precio_compra + costo_mantener) * unidades + costo_transicion
    return {"costo_producir": round(producir, 2), "costo_comprar": round(comprar, 2), "ahorro_tercerizar": round(producir - comprar, 2),
            "decision": "TERCERIZAR" if comprar < producir else "PRODUCIR",
            "otros_factores": "calidad, rendimiento, dependencia del proveedor y tiempo de transición"}


def eliminar_linea(f):
    """Caso 2. Impacto en la utilidad de eliminar = − MC + CF evitable (los fijos comunes se quedan)."""
    impacto = -f["margen_contribucion"] + f["cf_evitable"]
    return {"impacto_utilidad": round(impacto, 2), "decision": "ELIMINAR" if impacto > 0 else "MANTENER",
            "cf_que_se_queda": round(f["cf_total"] - f["cf_evitable"], 2)}


def pedido_especial(f, unidades, precio, cf_incremental=0.0, capacidad_ociosa=True, unidades_desplazadas=0.0):
    """Caso 3. Con capacidad ociosa: utilidad incremental = (precio − CV) × unidades − CF incremental.
    3.2 sin capacidad: además se resta el costo de oportunidad = MC unitario × unidades normales desplazadas."""
    mcu = (f["precio_unitario"] or 0) - (f["cv_unitario"] or 0)
    oportunidad = 0.0 if capacidad_ociosa else mcu * unidades_desplazadas
    inc = (precio - (f["cv_unitario"] or 0)) * unidades - cf_incremental - oportunidad
    minimo = (f["cv_unitario"] or 0) + (cf_incremental + oportunidad) / unidades if unidades else None
    return {"utilidad_incremental": round(inc, 2), "costo_oportunidad": round(oportunidad, 2),
            "precio_minimo": round(minimo, 4) if minimo is not None and isfinite(minimo) else None,
            "decision": "ACEPTAR" if inc > 0 else "RECHAZAR"}


def asignar_recurso(resultado, criterio, destino, demanda_maxima=None):
    """Asigna una capacidad a la mezcla con mayor MC por unidad del recurso.

    Solo usa el resultado REAL publicado: MC de `decidir`, medidas CAP y medidas OBJ
    por orden. Las trazas deben enlazar el inductor con el recurso/actividad elegido.
    """
    if resultado.get('sintesis') != 'REAL':
        raise ValueError('La asignación de capacidad requiere un resultado REAL.')
    criterio, destino = str(criterio or ''), str(destino or '')
    medidas = (resultado.get('datos_libro') or {}).get('medidas') or []
    capacidades = [m for m in medidas if str(m.get('nivel') or '').upper() == 'CAP'
                    and str(m.get('inductor') or '') == criterio and str(m.get('destino') or '') == destino]
    if len(capacidades) != 1:
        raise ValueError('No existe una capacidad CAP única para el recurso elegido.')
    capacidad = float(capacidades[0].get('cantidad') or 0.0)
    if not isfinite(capacidad) or capacidad < 0:
        raise ValueError('La capacidad debe ser un número finito mayor o igual a cero.')
    relacionada = any(str(t.get('criterio') or '') == criterio and
                      destino in (str(t.get('origen') or ''), str(t.get('destino') or ''))
                      for t in resultado.get('trazas') or [])
    if not relacionada:
        raise ValueError('No hay una traza que relacione ese recurso con el costo del periodo.')

    objetos = resultado.get('objetos') or []
    objeto_producto = {str(o.get('codigo')): str(o.get('producto')) for o in objetos if o.get('codigo') and o.get('producto')}
    cantidad_producto = defaultdict(float)
    for objeto in objetos:
        producto = str(objeto.get('producto') or '')
        cantidad_producto[producto] += float(objeto.get('cantidad') or 0.0)
    consumo_objeto = {}
    for medida in medidas:
        if str(medida.get('nivel') or '').upper() != 'OBJ' or str(medida.get('inductor') or '') != criterio:
            continue
        clave = str(medida.get('destino') or '')
        consumo_objeto[clave] = consumo_objeto.get(clave, 0.0) + float(medida.get('cantidad') or 0.0)
    if not objeto_producto or any(codigo not in consumo_objeto for codigo in objeto_producto):
        raise ValueError('Faltan medidas OBJ por orden para calcular el consumo del recurso.')

    ventas = defaultdict(float)
    for fila in (resultado.get('datos_libro') or {}).get('ventas') or []:
        ventas[str(fila.get('producto') or '')] += float(fila.get('cantidad') or 0.0)
    maximos = demanda_maxima or {}
    filas = []
    productos_resultado = ((resultado.get('decidir') or {}).get('er_gerencial') or {}).get('productos') or []
    for fila in productos_resultado:
        producto = str(fila.get('producto') or '')
        cantidad = float(fila.get('cantidad') or cantidad_producto.get(producto, 0.0))
        cantidad_producida = cantidad_producto.get(producto, cantidad)
        if not producto or cantidad <= 0 or cantidad_producida <= 0:
            continue
        if maximos.get(producto) in (None, ''):          # C38-12: sin factor inventado (antes venta × 1.5)
            raise ValueError(f'Falta demanda por producto: indique la demanda máxima de {producto}.')
        try: maximo = float(maximos[producto])
        except (TypeError, ValueError): raise ValueError(f'La demanda máxima de {producto} debe ser un número.') from None
        if not isfinite(maximo) or maximo < 0:
            raise ValueError(f'La demanda máxima de {producto} debe ser finita y no negativa.')
        mc_unitario = float(fila.get('margen_contribucion') or 0.0) / cantidad
        consumo = sum(consumo_objeto[codigo] for codigo, prod in objeto_producto.items() if prod == producto)
        consumo_unitario = consumo / cantidad_producida
        if not isfinite(mc_unitario) or not isfinite(consumo_unitario) or consumo_unitario < 0:
            raise ValueError(f'Los datos de margen o consumo de {producto} no son válidos.')
        filas.append({'producto': producto, 'mc_unitario': mc_unitario,
                      'consumo_unitario': consumo_unitario, 'demanda_maxima': maximo})

    def prioridad(fila):
        if fila['consumo_unitario'] == 0 and fila['mc_unitario'] > 0:
            return (0, 0.0)  # no consume la capacidad escasa
        if fila['consumo_unitario'] == 0:
            return (2, 0.0)
        return (1, -(fila['mc_unitario'] / fila['consumo_unitario']))

    filas.sort(key=lambda x: (prioridad(x), x['producto']))
    restante = capacidad
    for fila in filas:
        if fila['mc_unitario'] <= 0 or fila['demanda_maxima'] <= 0:
            unidades = 0.0
        elif fila['consumo_unitario'] == 0:
            unidades = fila['demanda_maxima']
        else:
            unidades = min(fila['demanda_maxima'], restante / fila['consumo_unitario'])
        usada = unidades * fila['consumo_unitario']
        restante = max(0.0, restante - usada)
        ratio = (fila['mc_unitario'] / fila['consumo_unitario']) if fila['consumo_unitario'] else None
        fila.update({'mc_por_unidad_recurso': round(ratio, 6) if ratio is not None else None,
                     'unidades_sugeridas': round(unidades, 6), 'capacidad_usada': round(usada, 6),
                     'contribucion_total': round(unidades * fila['mc_unitario'], 2)})
    return {'inductor': criterio, 'recurso': capacidades[0].get('destino_nombre') or destino,
            'capacidad': capacidad, 'capacidad_utilizada': round(capacidad - restante, 6),
            'capacidad_restante': round(restante, 6), 'margen_contribucion_total': round(sum(f['contribucion_total'] for f in filas), 2),
            'productos': filas,
            'nota': 'Ordena por margen de contribución unitario del recurso; máximos editables, sin costo de oportunidad de otros recursos.'}


def vender_o_procesar(precio_venta_actual, precio_venta_procesado, costo_procesamiento):
    """Compara ingreso adicional con costo posterior al punto de separación, por unidad."""
    actual = float(precio_venta_actual)
    procesado = float(precio_venta_procesado)
    costo = float(costo_procesamiento)
    if any(not isfinite(x) or x < 0 for x in (actual, procesado, costo)):
        raise ValueError('Los precios y el costo incremental deben ser finitos y no negativos.')
    ingreso_incremental = procesado - actual
    beneficio = ingreso_incremental - costo
    return {'precio_venta_actual': round(actual, 4), 'precio_venta_procesado': round(procesado, 4),
            'ingreso_incremental_unitario': round(ingreso_incremental, 4),
            'costo_incremental_unitario': round(costo, 4),
            'beneficio_incremental_unitario': round(beneficio, 4),
            'decision': 'PROCESAR' if beneficio > 0 else 'VENDER',
            'regla': 'Procesar solo cuando ingreso incremental − costo incremental > 0.'}


def panel(resultado, recursos):
    filas, sup = estructura(resultado, recursos)
    tot = {k: round(sum(f[k] for f in filas), 2) for k in ("ventas", "cv", "margen_contribucion", "cf_controlable", "cf_no_controlable", "utilidad_operativa")}
    return {"er_gerencial": {"productos": filas, "total": tot}, "punto_equilibrio": punto_equilibrio(filas),
            "relevancia": relevancia_10(resultado), "recursos_supuestos": sup,
            "nota": "Clasificación SUPUESTA en los recursos listados: declara REC_COMPORT, REC_CTRL y REC_EVIT en el libro para precisarla."}


def producir_o_tercerizar_componente(resultado, recursos, componente, precio_compra, unidades=None, costo_mantener=0.0, costo_transicion=0.0):
    """K5. Fabricar o comprar un COMPONENTE (OBJ_TIPO=COMPONENTE): alimenta `producir_o_tercerizar` con el costo variable unitario
    y el costo fijo evitable del componente, leídos del resultado REAL (trazas raíz de la OT del componente). `unidades` por defecto
    = lo producido en el periodo. No recalcula costos."""
    filas, supuestos = estructura(resultado, recursos)
    f = next((x for x in filas if x["producto"] == componente), None)
    if f is None: raise ValueError(f"No hay costo del componente {componente} en el resultado.")
    if not f["cantidad"]: raise ValueError(f"El componente {componente} no tiene unidades producidas en el periodo.")
    u = float(f["cantidad"] if unidades in (None, "") else unidades)
    r = producir_o_tercerizar(f, u, precio_compra, costo_mantener, costo_transicion)
    return {"componente": componente, "unidades": u, "cv_unitario": f["cv_unitario"], "cf_evitable": f["cf_evitable"], **r,
            "recursos_supuestos": supuestos,
            "nota": "Variable = recursos V/M (o por defecto materiales y servicios directos, SUPUESTO); fijo evitable = REC_EVIT = S. Declare REC_COMPORT y REC_EVIT para precisarlo."}


def consultar_componente(resultado, componente, unidades, precio_compra, umbral=None, costo_mantener=0., costo_transicion=0., *, fraccion_fijo_evitable=1., oportunidad_total=0.):
    """K2-3: consulta de decisión a partir del contrato REAL, sin leer el libro."""
    datos = resultado.get('costos_relevantes') or {}
    codigo = datos.get('aliases', {}).get(componente, componente)
    filas = (resultado.get('planeamiento') or {}).get('costos_unitarios', datos.get('costos_unitarios', []))
    f = next((x for x in filas if x['producto'] == codigo), None)
    if not f: raise ValueError(f'No hay costo publicado de {componente}')
    if umbral is None: umbral = datos.get('umbral', 0.)
    valores = (unidades, precio_compra, umbral, costo_mantener, costo_transicion, fraccion_fijo_evitable, oportunidad_total)
    if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not isfinite(x) or x<0 for x in valores) or not unidades:
        raise ValueError('K5: unidades positivas y precios/umbral finitos no negativos')
    if fraccion_fijo_evitable > 1:
        raise ValueError('K5: fracción fija evitable entre 0 y 1')
    # El fijo específico del período no crece con el número de unidades de la consulta.
    fijo = datos.get('totales', {}).get(codigo, {}).get('fijo_especifico')
    if fijo is None: raise ValueError('Falta el costo fijo específico del período')
    fijo_evitable = fijo * fraccion_fijo_evitable
    fabricar = f['variable']*unidades + fijo_evitable + oportunidad_total
    comprar = (precio_compra+costo_mantener)*unidades+costo_transicion
    ahorro = fabricar-comprar; unitario=ahorro/unidades
    decision = 'indiferente' if abs(unitario)<=umbral else 'tercerizar' if unitario>0 else 'producir'
    return dict(componente=codigo, unidades=unidades, variable=f['variable'], fijo_especifico=fijo, completo=f['completo'],
                fijo_evitable=round(fijo_evitable,2), fijo_inevitable=round(fijo-fijo_evitable,2),
                oportunidad_total=round(oportunidad_total,2), supuesto_evitabilidad=fraccion_fijo_evitable,
                costo_producir=round(fabricar,2), costo_comprar=round(comprar,2), ahorro_tercerizar=round(ahorro,2),
                ahorro_unitario=round(unitario,2), decision=decision, umbral=umbral,
                horas_liberadas={a:round(h*unidades,4) for a,h in datos.get('horas_unitarias',{}).get(codigo,{}).items()},
                estado='PRELIMINAR' if datos.get('faltantes') else 'CALCULADA',
                faltantes=datos.get('faltantes',[]))


def optimizar_mezcla_componente(resultado, componente, unidades, precio_compra, *, max_fabricar=None,
                                max_comprar=None, fraccion_fijo_evitable=0., costo_mantener=0.,
                                costo_transicion=0., oportunidad_unitaria=0., horas_disponibles=None):
    """K4: mezcla de un componente, unidades enteras, costos relevantes lineales.

    El fijo evitable solo desaparece si se deja de fabricar por completo;
    transición se incurre una vez si se compra algo. Sin confirmación de
    evitabilidad se conserva todo el fijo. La oportunidad es marginal por unidad
    fabricada y debe ser declarada por el gerente, no inferida del costo ABC.
    Las horas son capacidades residuales declaradas (no capacidad total).
    No optimiza una cartera de componentes que comparten recursos.
    """
    from decimal import Decimal, ROUND_FLOOR
    def no_negativo(x, nombre):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not isfinite(x) or x < 0:
            raise ValueError(f'K5: {nombre} debe ser finito y no negativo')
        return Decimal(str(x))
    def entero(x, nombre):
        n = no_negativo(x, nombre)
        if n != n.to_integral_value(): raise ValueError(f'K5: {nombre} debe ser entero')
        return int(n)
    n = entero(unidades, 'unidades')
    if not n: raise ValueError('K5: unidades positivas requeridas')
    precio = no_negativo(precio_compra, 'precio_compra') + no_negativo(costo_mantener, 'costo_mantener')
    trans = no_negativo(costo_transicion, 'costo_transicion')
    op = no_negativo(oportunidad_unitaria, 'oportunidad_unitaria')
    fr = no_negativo(fraccion_fijo_evitable, 'fraccion_fijo_evitable')
    if fr > 1: raise ValueError('K5: fracción fija evitable entre 0 y 1')
    datos = resultado.get('costos_relevantes') or {}
    codigo = datos.get('aliases', {}).get(componente, componente)
    filas = (resultado.get('planeamiento') or {}).get('costos_unitarios', datos.get('costos_unitarios', []))
    f = next((x for x in filas if x['producto'] == codigo), None)
    if f is None: raise ValueError(f'K5: sin costo de {componente}')
    cv = no_negativo(f.get('variable'), 'costo variable')
    fijo = no_negativo(datos.get('totales', {}).get(codigo, {}).get('fijo_especifico'), 'fijo específico')
    horas = {a:no_negativo(h, f'horas unitarias {a}') for a,h in datos.get('horas_unitarias', {}).get(codigo, {}).items()}
    hi = min(n, entero(max_fabricar, 'max_fabricar') if max_fabricar is not None else n)
    lo = max(0, n - (entero(max_comprar, 'max_comprar') if max_comprar is not None else n))
    faltantes = list(datos.get('faltantes') or [])
    if horas_disponibles is not None:
        if not isinstance(horas_disponibles, dict): raise ValueError('K5: horas_disponibles debe ser un mapa')
        disp = {a:no_negativo(h, f'horas disponibles {a}') for a,h in horas_disponibles.items()}
        if not horas: faltantes.append('No hay ruta de horas unitarias publicada')
        for a,h in horas.items():
            if h and a not in disp: faltantes.append(f'{a}: falta capacidad residual')
            elif h: hi = min(hi, int((disp[a]/h).to_integral_value(rounding=ROUND_FLOOR)))
    else:
        faltantes.append('Capacidad residual no confirmada; escenario sin restricciones de horas')
    if lo > hi:
        return dict(componente=codigo, estado='INFACTIBLE', fabricar=None, comprar=None, faltantes=faltantes)
    # En cada tramo (todo compra, mezcla, todo fabricación) el objetivo es
    # afín; solo los extremos enteros y sus vecinos pueden ser óptimos.
    candidatos = sorted({x for x in (lo, hi, 1, n-1, 0, n) if lo <= x <= hi})
    def costo(x):
        return (cv+op)*x + precio*(n-x) + (fijo*fr if x else 0) + (trans if x<n else 0)
    mejor = min(candidatos, key=lambda x:(costo(x), -x))
    return dict(componente=codigo, estado='PRELIMINAR' if faltantes else 'CALCULADA',
                fabricar=mejor, comprar=n-mejor, costo_relevante=float(round(costo(mejor),2)),
                fijo_inevitable=float(round(fijo*(1-fr),2)),
                horas_fabricacion={a:float(h*mejor) for a,h in horas.items()},
                horas_liberadas={a:float(h*(n-mejor)) for a,h in horas.items()},
                alternativas=[dict(fabricar=x, comprar=n-x,costo=float(round(costo(x),2))) for x in candidatos],
                faltantes=faltantes)

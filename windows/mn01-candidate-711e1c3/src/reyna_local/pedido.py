"""Orquestación del pedido: receta, costo, rango, adicionales, plazo y precio."""
from __future__ import annotations

from datetime import date
import math

from .conceptos_pedido import comparar_tamanos_lote, cotizar_lote, cotizar_grupos_preparacion
from .plazo_pedido import calcular_plazo_actividades
from .recetas_pedido import calcular_cantidades, intervalo_prediccion


def _number(value, label, allow_zero=True):
    if isinstance(value, bool):
        raise ValueError(f"{label} debe ser numérico")
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} debe ser numérico") from None
    if not math.isfinite(value) or value < 0 or (not allow_zero and value == 0):
        raise ValueError(f"{label} debe ser finito y {'positivo' if not allow_zero else 'no negativo'}")
    return value


def _mapear_inductores(cantidades, resultado):
    actividades_disponibles = {str(fila.get("codigo")) for fila in resultado.get("actividades", [])}
    materiales_disponibles = {str(fila.get("material")) for fila in resultado.get("kardex", []) if fila.get("material")}
    reglas = (resultado.get("modelo") or {}).get("reglas", [])
    actividades = {}
    materiales = {}
    for codigo, cantidad in cantidades.items():
        if codigo in actividades_disponibles and codigo in materiales_disponibles:
            raise ValueError(f"El código {codigo} aparece como actividad y material; el costo del inductor es ambiguo")
        if codigo in actividades_disponibles:
            actividades[codigo] = cantidad
        elif codigo in materiales_disponibles:
            materiales[codigo] = cantidad
        else:
            asociadas = sorted({str(regla.get("origen")) for regla in reglas
                                if regla.get("etapa") == "P4C" and str(regla.get("inductor")) == codigo
                                and str(regla.get("origen")) in actividades_disponibles})
            if len(asociadas) != 1:
                detalle = "no tiene" if not asociadas else "tiene más de una"
                raise ValueError(f"El inductor {codigo} {detalle} actividad de costo única en el resultado REAL")
            actividades[asociadas[0]] = actividades.get(asociadas[0], 0.0) + cantidad
    return actividades, materiales


def _cotizar_base(libro, empresa, resultado, medidas, actividades, materiales,
                  precio, margen, meses, intervalo, curva, contrato, producto):
    if meses:
        from .cotizador import cotizar_proyectado
        return cotizar_proyectado(libro, empresa, resultado, medidas, actividades, materiales,
                                  precio, margen, meses, intervalo, curva, contrato)
    from .cotizador import cotizar
    from .tramos_cantidad import leer_tramos_de_libro
    from openpyxl import load_workbook
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        tablas = leer_tramos_de_libro(wb)
    finally:
        wb.close()
    return cotizar(resultado, medidas, actividades, materiales, precio, margen, producto=producto,
                   tramos={k:v for k,v in tablas.items() if k in actividades or k in materiales})


def _costo_con_adicionales(costo_abc, cantidad, pedido):
    unidades_lote = pedido.get("unidades_por_lote")
    if 'grupos_preparacion' in pedido:
        if unidades_lote not in (None, '') or _preparacion_por_lote(pedido) > 0:
            raise ValueError('No combinar preparación global con grupos explícitos')
        return cotizar_grupos_preparacion(cantidad, costo_abc,
            pedido['grupos_preparacion'], pedido.get('conceptos_adicionales') or [])
    if unidades_lote in (None, ""):
        unidades_lote = cantidad
    return cotizar_lote(cantidad, unidades_lote,
                        _preparacion_por_lote(pedido),
                        costo_abc / cantidad,
                        pedido.get("conceptos_adicionales") or [])


def _preparacion_por_lote(pedido):
    """El campo opcional vacío equivale a cero, como en el formulario de pedido."""
    valor = pedido.get("preparacion_por_lote", 0)
    return 0 if valor in (None, "") else _number(valor, "Preparación por lote")


def _plazo(cargas, pedido):
    capacidad = pedido.get("capacidad_practica_diaria") or {}
    comprometidas = pedido.get("ot_comprometidas_por_dia") or {}
    codigos = set(cargas)
    if not codigos or codigos - set(capacidad) or codigos - set(comprometidas):
        return {"estado": "NO_DISPONIBLE", "dias_earliest": None, "dias_tarde": None,
                "motivo": "Indica capacidad práctica y carga diaria ya comprometida para cada inductor."}
    estimado = calcular_plazo_actividades(cargas, capacidad, comprometidas,
                                      pedido.get("dias_solicitados"))
    estimado['alcance'] = 'COTA_INFERIOR_SIN_PRECEDENCIAS'
    estimado['certifica_entrega'] = False
    return estimado


def _lineas_atributos(estimacion, resultado, base, costo_abc):
    """Desglose por inductor: cantidad, origen (ingeniería/historia), R², relevancia y avisos."""
    from .atributos import recomendar
    lineas_base = base.get("lineas") or []
    importe_por_codigo = {}
    cantidad_por_codigo = {}
    for fila in lineas_base:
        codigo = str(fila.get("codigo"))
        importe_por_codigo[codigo] = importe_por_codigo.get(codigo, 0.0) + float(fila.get("importe") or 0)
        cantidad_por_codigo[codigo] = cantidad_por_codigo.get(codigo, 0.0) + float(fila.get("cantidad") or 0)
    salida = []
    for ind, linea in estimacion["lineas"].items():
        act, mat = _mapear_inductores({ind: linea["cantidad"]}, resultado)
        destino = next(iter(act or mat))
        importe = None
        if destino in importe_por_codigo and cantidad_por_codigo.get(destino):
            importe = round(importe_por_codigo[destino] * linea["cantidad"] / cantidad_por_codigo[destino], 2)
        relevancia = (importe / costo_abc) if importe is not None and costo_abc > 0 else None
        historia = linea.get("historia") or {}
        salida.append({
            "inductor": ind, "costea_en": destino, "tipo": "actividad" if act else "material",
            "cantidad": round(linea["cantidad"], 4), "importe": importe,
            "relevancia": None if relevancia is None else round(relevancia, 4),
            "origen": linea["origen"], "w_historia": round(linea["w"], 4), "n": linea["n"], "k": linea["k"],
            "cantidad_ingenieria": None if linea["ingenieria"] is None else round(linea["ingenieria"]["cantidad"], 4),
            "cantidad_historia": None if not historia else round(historia["cantidad"], 4),
            "r2": historia.get("r2"), "r2_ajustado": historia.get("r2_ajustado"),
            "regla_ingenieria": linea["ingenieria"], "regla_historia": linea.get("historia"),
            "comparacion": linea.get("comparacion"), "recomendacion": recomendar(linea, relevancia),
            "extrapolacion": linea["extrapolacion"], "avisos": linea["avisos"], "notas": linea.get("notas", []),
        })
    return salida


def cotizar_pedido(libro, empresa, resultado, medidas, modelo, pedido, estimacion=None):
    """Calcula el pedido completo y conserva separados el costo y sus supuestos.

    Las cantidades de la receta son por unidad de producto; se multiplican por
    la cantidad solicitada. Los extremos por inductor se conservan como
    escenario de sensibilidad; no se publican como percentiles del costo total
    sin validar una distribución completa para esta OT.

    Con ``estimacion`` (costeo por atributos, ``atributos.estimar``) las
    cantidades ya son del pedido completo (atributos aditivos) y cada línea
    lleva su origen ingeniería/historia; no hay intervalo de costo completo porque la regla de
    ingeniería no tiene error medido.
    """
    if not isinstance(pedido, dict):
        raise ValueError("El pedido debe ser un mapa")
    producto = str(pedido.get("producto") or "").strip()
    cliente = str(pedido.get("cliente") or "").strip()
    fecha_requerida = str(pedido.get("fecha_requerida") or "").strip()
    if not producto or not cliente:
        raise ValueError("Indica producto y cliente")
    try:
        date.fromisoformat(fecha_requerida)
    except ValueError:
        raise ValueError("La fecha requerida debe tener formato AAAA-MM-DD") from None
    cantidad = _number(pedido.get("cantidad"), "Cantidad", allow_zero=False)
    precio = _number(pedido.get("precio_mercado"), "Precio de mercado")
    margen = _number(pedido.get("margen_objetivo"), "Margen objetivo")
    if margen >= 1:
        raise ValueError("El margen objetivo debe ser menor que 100 %")
    contrato = str(pedido.get("contrato") or "CERRADO").upper()
    if contrato not in {"CERRADO", "REAJUSTE"}:
        raise ValueError("El contrato debe ser CERRADO o REAJUSTE")
    meses = pedido.get("meses", 0)
    if isinstance(meses, bool) or not isinstance(meses, int) or not 0 <= meses <= 24:
        raise ValueError("La duración proyectada debe estar entre 0 y 24 meses")
    intervalo = pedido.get("intervalo", 3)
    if isinstance(intervalo, bool) or not isinstance(intervalo, int) or intervalo <= 0:
        raise ValueError("El intervalo debe ser entero positivo")
    curva = str(pedido.get("curva") or "s")
    if meses and curva not in {"pareja", "inicio", "final", "s"}:
        raise ValueError("Curva de proyección inválida")
    if estimacion is None:
        cantidades_unidad = calcular_cantidades(modelo, pedido.get("parametros") or {})
        cantidades = {codigo: valor * cantidad for codigo, valor in cantidades_unidad.items()}
    else:
        cantidades = {codigo: float(valor) for codigo, valor in estimacion["cantidades"].items()}
    actividades, materiales = _mapear_inductores(cantidades, resultado)
    base = _cotizar_base(libro, empresa, resultado, medidas, actividades, materiales,
                         precio, margen, meses, intervalo, curva, contrato, producto)
    costo_abc = float(base.get("total", base.get("costo_pedido", 0)))
    costo = _costo_con_adicionales(costo_abc, cantidad, pedido)
    comparar_lote = pedido.get("comparar_unidades_por_lote")
    comparacion_lotes = None
    if comparar_lote not in (None, ""):
        comparar_lote = _number(comparar_lote, "Tamaño de lote alternativo", allow_zero=False)
        actual = pedido.get("unidades_por_lote")
        actual = cantidad if actual in (None, "") else _number(actual, "Unidades por lote", allow_zero=False)
        comparacion_lotes = comparar_tamanos_lote(
            cantidad, [actual, comparar_lote], _preparacion_por_lote(pedido),
            costo_abc / cantidad, pedido.get("conceptos_adicionales") or [],
        )

    intervalos = ({} if estimacion is not None else
                  {codigo: intervalo_prediccion(modelo, codigo, pedido.get("parametros") or {})
                   for codigo in modelo.get("inductores", {})})
    escenario_sensibilidad = None
    if intervalos and all(x.get("estimable") for x in intervalos.values()):
        totales = []
        for extremo in ("p05", "p95"):
            cantidades_extremo = {codigo: fila[extremo] * cantidad for codigo, fila in intervalos.items()}
            act_extremo, mat_extremo = _mapear_inductores(cantidades_extremo, resultado)
            quote_extremo = _cotizar_base(libro, empresa, resultado, medidas, act_extremo, mat_extremo,
                                           precio, margen, meses, intervalo, curva, contrato, producto)
            abc_extremo = float(quote_extremo.get("total", quote_extremo.get("costo_pedido", 0)))
            totales.append(_costo_con_adicionales(abc_extremo, cantidad, pedido)["costo_pedido"])
        escenario_sensibilidad = {
            "estado": "ESCENARIO_SENSIBILIDAD",
            "costo_bajo": min(totales), "costo_alto": max(totales),
            "metodo": "Suma de extremos t por inductor; supone errores independientes.",
            "interpretacion": "Extremos para explorar sensibilidad; no son percentiles del costo completo de esta OT.",
        }

    plazo = _plazo(cantidades, pedido)
    sugerido = round(costo["costo_pedido"] / (1 - margen), 2)
    brecha_mercado = round(precio - sugerido, 2)
    decision = ("REVISAR: el precio de mercado está por debajo del sugerido para el margen objetivo."
                if brecha_mercado < 0 else "El precio de mercado alcanza el sugerido; confirma plazo y supuestos.")
    if contrato == "CERRADO":
        recomendacion = "Precio cerrado: el proveedor asume el riesgo de costos durante la ejecución."
    else:
        recomendacion = "Con reajuste: el contrato debe definir cómo se actualizan los cambios de costo."
    avisos = list(base.get("avisos") or [])
    if estimacion is not None:
        avisos.extend(estimacion["avisos"])
        for linea in estimacion["lineas"].values():
            avisos.extend(linea["avisos"])
        avisos.append("P05–P95 no estimable: la regla de ingeniería no tiene error medido; la cotización queda preliminar.")
    elif escenario_sensibilidad is None:
        avisos.append("Escenario de sensibilidad no disponible: faltan OTs reales suficientes por inductor.")
    if plazo.get("estado") == "NO_DISPONIBLE":
        avisos.append(plazo["motivo"])
    salida = {
        "producto": producto, "cliente": cliente, "fecha_requerida": fecha_requerida,
        "familia": modelo.get("familia"), "parametros": pedido.get("parametros"), "cantidad": cantidad,
        "costo_esperado": costo["costo_pedido"], "costo_pedido": costo["costo_pedido"],
        "total": costo["costo_pedido"], "costo_abc": round(costo_abc, 2),
        "rango_p05_p95": None,
        "escenario_sensibilidad": escenario_sensibilidad,
        "intervalo_costo_ot": {"estado": "NO_ESTIMABLE",
                                "motivo": "No existe un cálculo validado de percentiles para el costo completo de esta OT."},
        "plazo": plazo, "costo_lote": costo,
        "comparacion_lotes": comparacion_lotes,
        "traza_costo": {"periodo_base":base.get("periodo_base"), "lineas":base.get("lineas",base.get("lineas_base",[])), "intervalos":base.get("intervalos",[]), "adicionales":costo, "costo_abc":round(costo_abc,2)},
        "precio_mercado": precio, "precio_sugerido": sugerido,
        "margen_objetivo": margen, "brecha_mercado": brecha_mercado,
        "contrato": contrato, "decision": decision, "recomendacion": recomendacion,
        "avisos": avisos,
        "fundamento": {
            "formula": "Costo esperado = tarifa REAL × cantidad de inductores + preparación por lote + conceptos adicionales; precio sugerido = costo / (1 − margen objetivo).",
            "supuesto": "La receta es lineal en los parámetros declarados; la tarifa usa el último resultado REAL disponible y el contrato indicado.",
            "dato_usado": f"Familia {modelo.get('familia')}; cantidad {cantidad:g}; parámetros {pedido.get('parametros')}; precio de mercado S/ {precio:g}.",
            "limite": "Los extremos t por inductor son un escenario de sensibilidad, no percentiles del costo total de la OT. Plazo son días de capacidad; la fuente debe confirmar calendario y carga de OTs abiertas.",
        },
        "recomendacion_precio": recomendacion,
    }
    if "planeamiento" in resultado and not meses:
        from .capacidad import escenario,piso_lineas
        salida["capacidad"] = escenario(resultado,actividades,piso_lineas(resultado,base["lineas"],producto),costo_abc,pedido.get("recurrente",False))
    if estimacion is not None:
        salida["metodo_cantidades"] = "ATRIBUTOS"
        salida["atributos"] = estimacion["atributos"]
        salida["lineas_atributos"] = _lineas_atributos(estimacion, resultado, base, costo_abc)
        salida["credibilidad"] = {"k": estimacion["k"], "n_historia": estimacion["n_historia"],
                                  "formula": "cantidad = w·historia + (1−w)·ingeniería; w = n/(n+k)",
                                  "supuesto": "k es un parámetro de política (M21), no un dato medido."}
        salida["fundamento"] = {
            "formula": "Cantidad por inductor = w·historia + (1−w)·ingeniería, w = n/(n+k); costo = tarifa REAL × cantidad + adicionales; precio sugerido = costo / (1 − margen).",
            "supuesto": f"Reglas de ingeniería declaradas en FAMILIA_REGLA; k = {estimacion['k']:g} (política). Atributos aditivos del pedido.",
            "dato_usado": f"Familia {modelo.get('familia')}; atributos {estimacion['atributos']}; {estimacion['n_historia']} OT históricas.",
            "limite": "Sin P05–P95: la regla de ingeniería no tiene error medido. Fuera del rango de la historia la regla aprendida extrapola.",
        }
    from .riesgo import cotizar as cotizar_riesgo
    if not meses:
        riesgo = cotizar_riesgo(resultado, medidas, actividades, salida['costo_pedido'])
        aplicar_riesgo_publicado(salida, riesgo, resultado, actividades)
    elif (resultado.get('planeamiento') or {}).get('riesgo'):
        abstener_riesgo(salida, 'Riesgo mensual R-1: no extrapolado a pedidos multiperíodo.')
    if base.get('tramos_aplicados'):
        salida['tramos_aplicados'] = base['tramos_aplicados']
        salida['costo_abc_lineal_referencia'] = base['costo_abc_lineal_referencia']
        salida['fundamento']['formula'] = 'Cantidades físicas × tarifas marginales por tramo (COSTO_TRAMO) + preparación y adicionales.'
        salida['fundamento']['supuesto'] = 'Escenario tarifario declarado en el libro; la tasa ABC histórica se conserva como referencia.'
        abstener_riesgo(salida, 'Escenario tarifario por tramos: no autoriza venta ni sustituye el costo REAL publicado.')
    return salida


def abstener_riesgo(salida, motivo):
    salida.update(estado='PRELIMINAR', cotizacion_firme=False,
                  abstencion_riesgo=motivo, decision=motivo,
                  recomendacion=motivo, recomendacion_precio=motivo)
    salida.setdefault('avisos', []).append(motivo)
    if 'precio_sugerido' in salida:
        salida['precio_sugerido'] = None
        salida['brecha_mercado'] = None
    if 'capacidad' in salida:
        salida['capacidad'].update(escenario='NO_DISPONIBLE', precio_minimo=None,
                                   margen_sacrificado=None)
        salida['capacidad'].setdefault('faltantes', []).append(motivo)
    return salida


def aplicar_admisibilidad(salida, riesgo):
    """Mantener costo determinista y evidencia; impedir una recomendación firme."""
    salida['riesgo'] = riesgo
    adm = riesgo.get('admisibilidad', {})
    if adm.get('estado') != 'CONDICIONADO':
        return abstener_riesgo(salida, adm.get('motivo') or 'Riesgo no acreditado.')
    if riesgo.get('faltantes'):
        return abstener_riesgo(salida, 'Riesgo parcial: ' + '; '.join(riesgo['faltantes']))
    return salida


def aplicar_riesgo_publicado(salida, riesgo, resultado, cantidades):
    if riesgo is not None:
        return aplicar_admisibilidad(salida, riesgo)
    if (resultado.get('planeamiento') or {}).get('riesgo') and any(cantidades.values()):
        return abstener_riesgo(salida, 'Riesgo publicado sin actividades comparables para el pedido.')
    return salida


def _cotizar_componentes_proyectado(libro, resultado, medidas, pedido):
    """Proyecta un conjunto ATR usando el cotizador existente por actividad/material."""
    from collections import defaultdict
    from .cotizador import cotizar_proyectado
    from .capacidad import escenario, piso_lineas

    periodo_objetivo = pedido.get('periodo')
    if periodo_objetivo not in (None, ''):
        meses_pedido = pedido.get('meses')
        if meses_pedido not in (None, '', 0, 1):
            raise ValueError('El período calendario exacto es una cotización de un mes; no combines meses > 1.')
        meses = 1
    else:
        meses = pedido.get('meses')
    if isinstance(meses, bool) or not isinstance(meses, int) or not 1 <= meses <= 24:
        raise ValueError('La duración proyectada debe ser un entero entre 1 y 24 meses')
    items = pedido.get('componentes')
    if not isinstance(items, list) or not items:
        raise ValueError('Indica componentes y cantidades')
    planeamiento = resultado.get('planeamiento') or {}
    if not planeamiento:
        raise ValueError('Falta C39 para cotizar componentes')
    costos = resultado.get('costos_relevantes') or {}
    unitarios = {x['producto']: x for x in planeamiento['costos_unitarios']}
    alias = costos['aliases']
    actividades, materiales = defaultdict(float), defaultdict(float)
    minimo_actividad, maximo_actividad = defaultdict(float), defaultdict(float)
    minimo_material, maximo_material = defaultdict(float), defaultdict(float)
    horas, lineas, avisos = defaultdict(float), [], []

    from openpyxl import load_workbook
    from .atributos import leer_modelos, leer_historia, resolver_atributos, estimar, K_CREDIBILIDAD
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        modelos = leer_modelos(wb)
        for item in items:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                item = {'componente': item[0], 'cantidad': item[1]}
            if not isinstance(item, dict):
                raise ValueError('Componente inválido')
            nombre = item.get('componente') or item.get('variante')
            codigo = alias.get(nombre, nombre)
            cantidad = _number(item.get('cantidad'), 'Cantidad de componente', False)
            if codigo in unitarios:
                raise ValueError(
                    f'No se puede proyectar el componente C39 {codigo}: cotizar_proyectado requiere cantidades '
                    'por actividad/material y el costo unitario REAL no contiene una descomposición proyectable.'
                )
            familia = item.get('familia') or nombre
            if familia not in modelos:
                raise ValueError(f'{nombre}: sin familia ATR para proyección')
            modelo = modelos[familia]
            atributos, _ = resolver_atributos(modelo, item.get('atributos') or {}, item.get('items') or [])
            historia = leer_historia(wb, modelo, resultado['periodo_actual'])
            estimacion = estimar(modelo, historia, atributos,
                                 item.get('credibilidad_k', K_CREDIBILIDAD))
            if item.get('items') and len(item['items']) != cantidad:
                raise ValueError('Cantidad no coincide con ítems ATR')
            escala = 1 if item.get('items') else cantidad
            propias, insumos = _mapear_inductores(
                {codigo: valor * escala for codigo, valor in estimacion['cantidades'].items()}, resultado)
            cantidades_minimas, cantidades_maximas = {}, {}
            for codigo, detalle in estimacion['lineas'].items():
                candidatos = []
                if detalle.get('ingenieria') is not None:
                    candidatos.append(detalle['ingenieria']['cantidad'])
                if detalle.get('w', 0) > 0 and detalle.get('historia') is not None:
                    candidatos.append(detalle['historia']['cantidad'])
                if not candidatos:
                    candidatos.append(detalle['cantidad'])
                cantidades_minimas[codigo] = min(candidatos) * escala
                cantidades_maximas[codigo] = max(candidatos) * escala
            act_min, mat_min = _mapear_inductores(cantidades_minimas, resultado)
            act_max, mat_max = _mapear_inductores(cantidades_maximas, resultado)
            for codigo, valor in propias.items():
                actividades[codigo] += valor
                if item.get('fabricar', True):
                    horas[codigo] += valor
            for codigo, valor in act_min.items():
                minimo_actividad[codigo] += valor
            for codigo, valor in act_max.items():
                maximo_actividad[codigo] += valor
            for codigo, valor in insumos.items():
                materiales[codigo] += valor
            for codigo, valor in mat_min.items():
                minimo_material[codigo] += valor
            for codigo, valor in mat_max.items():
                maximo_material[codigo] += valor
            avisos.extend(estimacion['avisos'])
            for detalle in estimacion['lineas'].values():
                avisos.extend(detalle['avisos'])
            lineas.append({
                'tipo': 'componente', 'codigo': nombre, 'familia': familia,
                'atributos': atributos,
                'unidades_atributos': {codigo: modelo['parametros'][codigo]['unidad'] for codigo in atributos},
                'cantidad': cantidad, 'fuente': 'PRELIMINAR ATR',
                'cantidades_inductores': {**propias, **insumos},
                'detalle': estimacion['lineas'],
            })
    finally:
        wb.close()

    propias = pedido.get('actividades') or {}
    insumos = pedido.get('materiales') or {}
    if not isinstance(propias, dict) or not isinstance(insumos, dict):
        raise ValueError('Las actividades y materiales deben ser mapas de cantidades')
    for codigo, cantidad in propias.items():
        valor = _number(cantidad, codigo)
        actividades[codigo] += valor
        horas[codigo] += valor
        minimo_actividad[codigo] += valor
        maximo_actividad[codigo] += valor
    for codigo, cantidad in insumos.items():
        valor = _number(cantidad, codigo)
        materiales[codigo] += valor
        minimo_material[codigo] += valor
        maximo_material[codigo] += valor

    if set(actividades) & set(materiales):
        raise ValueError('Código ambiguo entre actividad y material en proyección')
    familia_sensibilidad = None
    if periodo_objetivo not in (None, ''):
        familia_sensibilidad = {
            **{codigo: {'media': cantidad, 'minimo': minimo_actividad[codigo],
                        'maximo': maximo_actividad[codigo]} for codigo, cantidad in actividades.items()},
            **{codigo: {'media': cantidad, 'minimo': minimo_material[codigo],
                        'maximo': maximo_material[codigo]} for codigo, cantidad in materiales.items()},
        }

    proyeccion = cotizar_proyectado(
        libro, resultado['empresa']['codigo'], resultado, medidas,
        dict(actividades), dict(materiales),
        pedido.get('precio_mercado') or 0, pedido.get('margen_objetivo') or 0,
        meses, pedido.get('intervalo', 3), pedido.get('curva') or 'pareja',
        pedido.get('contrato') or 'CERRADO', familia=familia_sensibilidad,
        unidades=1 if familia_sensibilidad is not None else None,
        periodo_objetivo=periodo_objetivo or None)
    sensibilidad = proyeccion.get('escenario_sensibilidad')
    if sensibilidad is not None and periodo_objetivo not in (None, ''):
        sensibilidad['metodo'] = 'Extremos de las cantidades de ingeniería e historia; escenario de sensibilidad, no percentiles.'
        sensibilidad['interpretacion'] = 'Comparación de recetas para el período objetivo; no es un intervalo probabilístico del costo completo.'
    costo_abc = float(proyeccion['total'])
    conceptos = pedido.get('conceptos_adicionales') or []
    unidades_lote = pedido.get('unidades_por_lote')
    preparacion = _preparacion_por_lote(pedido)
    lote_configurado = (unidades_lote not in (None, '') or preparacion > 0 or bool(conceptos)
                        or 'grupos_preparacion' in pedido)
    lote = None
    costo_pedido = costo_abc
    if lote_configurado:
        if pedido.get('cantidad') in (None, ''):
            raise ValueError('Indica la cantidad total del pedido para calcular sus lotes')
        lote = _costo_con_adicionales(
            costo_abc, _number(pedido['cantidad'], 'Cantidad total del pedido', False), pedido)
        costo_pedido = lote['costo_pedido']

    piso = piso_lineas(resultado, proyeccion['lineas_base'], pedido.get('producto'))
    capacidad = escenario(resultado, dict(horas), piso, costo_abc,
                          pedido.get('recurrente', False))
    if costos.get('faltantes'):
        capacidad['avisos_clasificacion'] = costos['faltantes']
        if not pedido.get('recurrente', False):
            capacidad.update(escenario='NO_DISPONIBLE', precio_minimo=None, margen_sacrificado=None)
            capacidad['faltantes'] += costos['faltantes']
    if avisos and not pedido.get('recurrente', False):
        capacidad.update(escenario='NO_DISPONIBLE', precio_minimo=None, margen_sacrificado=None)
        capacidad['faltantes'] += avisos
    salida = {
        'estado': 'PRELIMINAR', 'cotizacion_firme': False,
        'periodo_base': proyeccion['periodo_base'], 'producto': pedido.get('producto'),
        'costo_abc': round(costo_abc, 2), 'costo_pedido': round(costo_pedido, 2),
        'total': round(costo_pedido, 2), 'costo_base_mes_actual': proyeccion['costo_base_mes_actual'],
        'meses_proyectados': meses, 'intervalos': proyeccion['intervalos'],
        'rango_95': proyeccion['rango_95'],
        'periodo_objetivo': proyeccion.get('periodo_objetivo'),
        'indice_periodo_objetivo': proyeccion.get('indice_periodo_objetivo'),
        'intervalo_meses': proyeccion['intervalo_meses'], 'curva': proyeccion['curva'],
        'intervalo_costo_ot': proyeccion['intervalo_costo_ot'],
        'escenario_sensibilidad': proyeccion['escenario_sensibilidad'],
        'lineas': lineas, 'lineas_base': proyeccion['lineas_base'],
        'traza_costo': {'periodo_base': proyeccion['periodo_base'],
                        'lineas_base': proyeccion['lineas_base'],
                        'intervalos': proyeccion['intervalos'],
                        'costo_proyectado': round(costo_abc, 2),
                        'adicionales': lote},
        'horas': dict(horas), 'capacidad': capacidad,
        'avisos': avisos + proyeccion['avisos'],
        'recomendacion': proyeccion['recomendacion'],
    }
    if lote is not None:
        salida['costo_lote'] = lote
    if (resultado.get('planeamiento') or {}).get('riesgo'):
        abstener_riesgo(salida, 'Riesgo mensual R-1: no extrapolado a pedidos multiperíodo.')
    return salida


def cotizar_componentes(libro, resultado, medidas, pedido):
    """K4: cantidades totales solicitadas; componentes valorizados una sola vez.
    Carga de fabricación explota las recetas, sin sumar sus costos nuevamente.
    Si el pedido declara cantidad y preparación por lote, esta se suma una sola
    vez al costo ABC del conjunto, no a cada componente.
    """
    if not isinstance(pedido, dict):
        raise ValueError('El pedido debe ser un mapa')
    standalone = 'expediente_cargos' in pedido
    version_inicial = None
    if standalone:
        from . import cargos_pedido_local as cargos
        cargos.validar_solicitud(pedido)
        try:
            version_inicial = cargos.version_fuente(libro, resultado)
        except (ValueError, TypeError, OSError, KeyError, AttributeError):
            pass
    meses = pedido.get('meses', 0)
    if meses in (None, ''):
        meses = 0
    if isinstance(meses, bool) or not isinstance(meses, int) or meses < 0:
        raise ValueError('La duración proyectada debe ser un entero no negativo')
    periodo = pedido.get('periodo')
    periodo_base = str(resultado.get('periodo_actual') or '')
    periodo_futuro = False
    if periodo not in (None, ''):
        import re
        if not isinstance(periodo, str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periodo):
            raise ValueError('El período objetivo debe tener formato AAAA-MM.')
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periodo_base):
            raise ValueError('El resultado REAL no tiene un período base calendario válido.')
        if periodo < periodo_base:
            raise ValueError('No se puede cotizar un período anterior al resultado REAL vigente.')
        periodo_futuro = periodo > periodo_base
        if periodo == periodo_base and meses > 0:
            raise ValueError(
                "El período REAL vigente no puede combinarse con un horizonte. "
                "Quita 'periodo' para cotizar un horizonte relativo o indica un período objetivo futuro exacto.")
    if meses > 0 or periodo_futuro:
        if standalone:
            from .cargos_futuro import resolver as resolver_futuro
            return resolver_futuro(libro, resultado, pedido, version_inicial)
        return _cotizar_componentes_proyectado(libro, resultado, medidas, pedido)
    from collections import defaultdict
    from .cotizador import cotizar
    from .capacidad import escenario, piso_lineas
    c=resultado.get('costos_relevantes') or {}; p=resultado.get('planeamiento') or {}
    if not p: raise ValueError('Falta C39 para cotizar componentes')
    items=pedido.get('componentes');
    if not isinstance(items,list) or not items: raise ValueError('Indica componentes y cantidades')
    unit={x['producto']:x for x in p['costos_unitarios']}; alias=c['aliases']; recetas=defaultdict(list)
    for x in p['recetas']: recetas[x['producto']].append(x)
    from .niveles import _leer
    from .carga_conjunta import ratios_conjuntos, explotar
    conjuntos = ratios_conjuntos(_leer(libro,['PRODUCTO_PT'])['PRODUCTO_PT'],
                                  resultado.get('empresa',{}).get('codigo'))
    demanda = defaultdict(float)
    horas=defaultdict(float); avisos=[]; lineas=[]; piso=0.; completo=0.; preliminar=False; piso_conocido=True
    for it in items:
        if isinstance(it,(list,tuple)) and len(it)==2: it={'componente':it[0],'cantidad':it[1]}
        if not isinstance(it,dict): raise ValueError('Componente inválido')
        nombre=it.get('componente') or it.get('variante'); cod=alias.get(nombre,nombre); q=_number(it.get('cantidad'),'Cantidad de componente',False)
        if cod in unit:
            u=unit[cod]; monto=q*u['completo']; piso+=q*(u['variable']+u['fijo_especifico']); completo+=monto
            lineas.append(dict(tipo='componente',codigo=cod,cantidad=q,tasa=u['completo'],importe=round(monto,2),fuente='REAL'))
            if it.get('fabricar',True):
                demanda[cod] += q
        else:
            from openpyxl import load_workbook
            from .atributos import leer_modelos, leer_historia, resolver_atributos, estimar, K_CREDIBILIDAD
            wb=load_workbook(libro,read_only=True,data_only=True)
            try:
                modelos=leer_modelos(wb); fam=it.get('familia') or nombre
                if fam not in modelos: raise ValueError(f'{nombre}: sin costo REAL ni familia ATR')
                mod=modelos[fam]; at,_=resolver_atributos(mod,it.get('atributos') or {},it.get('items') or []); est=estimar(mod,leer_historia(wb,mod,resultado['periodo_actual']),at,it.get('credibilidad_k',K_CREDIBILIDAD))
            finally: wb.close()
            # ATR con ítems explícitos ya devuelve cantidades agregadas. Sin ítems,
            # los atributos describen una unidad y se escalan a la cantidad pedida.
            if it.get('items') and len(it['items'])!=q: raise ValueError('Cantidad no coincide con ítems ATR')
            escala=1 if it.get('items') else q
            aa,mm=_mapear_inductores({k:v*escala for k,v in est['cantidades'].items()},resultado)
            base=cotizar(resultado,medidas,aa,mm,0,0,producto=nombre); monto=base['costo_pedido']; completo+=monto
            pi=piso_lineas(resultado,base['lineas'],nombre); piso_conocido=piso_conocido and pi is not None; piso+=pi or 0
            if it.get('fabricar', True):
                for a,v in aa.items(): horas[a]+=v
            avisos.extend(est['avisos'])
            unidades_atributos={codigo: mod['parametros'][codigo]['unidad'] for codigo in at}
            lineas.append(dict(tipo='componente',codigo=nombre,familia=fam,atributos=at,
                               unidades_atributos=unidades_atributos,cantidad=q,tasa=monto/q,
                               importe=monto,fuente='PRELIMINAR ATR',credibilidad=est['k'],
                               detalle=est['lineas'],traza_costo=base['lineas'])); preliminar=True
    traza_conjunta = []
    carga, faltantes_carga, _ = explotar(recetas, conjuntos, demanda, traza=traza_conjunta)
    for actividad, q in carga.items():
        horas[actividad] += q
    avisos.extend(faltantes_carga)
    propias=pedido.get('actividades') or {}; mat=pedido.get('materiales') or {}
    base=cotizar(resultado,medidas,propias,mat,pedido.get('precio_mercado') or 0,pedido.get('margen_objetivo') or 0,producto=pedido.get('producto'))
    completo+=base['costo_pedido']; lineas+=base['lineas']; pi=piso_lineas(resultado,base['lineas'],pedido.get('producto')); piso_conocido=piso_conocido and pi is not None; piso+=pi or 0
    for a,v in propias.items(): horas[a]+=_number(v,a)
    if standalone:
        return cargos.resolver(libro, resultado, pedido, version_inicial, lineas,
                               horas, completo, traza_conjunta, avisos+base['avisos'])
    lote = None
    costo_pedido = completo
    conceptos_adicionales = pedido.get('conceptos_adicionales') or []
    unidades_lote = pedido.get('unidades_por_lote')
    preparacion_lote = _preparacion_por_lote(pedido)
    lote_configurado = (unidades_lote not in (None, '') or preparacion_lote > 0
                        or bool(conceptos_adicionales) or 'grupos_preparacion' in pedido)
    if lote_configurado:
        if pedido.get('cantidad') in (None, ''):
            raise ValueError('Indica la cantidad total del pedido para calcular sus lotes')
        cantidad_pedido = _number(pedido['cantidad'], 'Cantidad total del pedido', False)
        lote = _costo_con_adicionales(completo, cantidad_pedido, pedido)
        costo_pedido = lote['costo_pedido']
    cap=escenario(resultado,horas,piso if piso_conocido else None,completo,pedido.get('recurrente',False))
    if c.get('faltantes'):
        cap['avisos_clasificacion']=c['faltantes']
        if not pedido.get('recurrente',False):
            cap.update(escenario='NO_DISPONIBLE',precio_minimo=None,margen_sacrificado=None)
            cap['faltantes']+=c['faltantes']
    if avisos and not pedido.get('recurrente',False): cap.update(escenario='NO_DISPONIBLE',precio_minimo=None,margen_sacrificado=None); cap['faltantes']+=avisos
    salida = dict(estado='PRELIMINAR' if preliminar or avisos or cap['precio_minimo'] is None else 'CALCULADA',cotizacion_firme=False,periodo_base=resultado['periodo_actual'],producto=pedido.get('producto'),costo_abc=round(completo,2),costo_pedido=round(costo_pedido,2),lineas=lineas,horas= dict(horas),capacidad=cap,avisos=avisos+base['avisos'])
    salida['traza_carga_conjunta'] = traza_conjunta
    if lote is not None:
        salida['costo_lote'] = lote

    from .riesgo import cotizar as cotizar_riesgo
    riesgo = cotizar_riesgo(resultado, medidas, dict(horas), salida['costo_pedido'])
    aplicar_riesgo_publicado(salida, riesgo, resultado, dict(horas))
    return salida

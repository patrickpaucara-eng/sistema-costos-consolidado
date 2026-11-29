"""Orquestación del pedido: receta, costo, rango, adicionales, plazo y precio."""
from __future__ import annotations

from datetime import date
import math

from .conceptos_pedido import comparar_tamanos_lote, cotizar_lote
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
    return cotizar(resultado, medidas, actividades, materiales, precio, margen, producto=producto)


def _costo_con_adicionales(costo_abc, cantidad, pedido):
    unidades_lote = pedido.get("unidades_por_lote")
    if unidades_lote in (None, ""):
        unidades_lote = cantidad
    return cotizar_lote(cantidad, unidades_lote,
                        pedido.get("preparacion_por_lote", 0),
                        costo_abc / cantidad,
                        pedido.get("conceptos_adicionales") or [])


def _plazo(cargas, pedido):
    capacidad = pedido.get("capacidad_practica_diaria") or {}
    comprometidas = pedido.get("ot_comprometidas_por_dia") or {}
    codigos = set(cargas)
    if not codigos or codigos - set(capacidad) or codigos - set(comprometidas):
        return {"estado": "NO_DISPONIBLE", "dias_earliest": None, "dias_tarde": None,
                "motivo": "Indica capacidad práctica y carga diaria ya comprometida para cada inductor."}
    return calcular_plazo_actividades(cargas, capacidad, comprometidas,
                                      pedido.get("dias_solicitados"))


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
    la cantidad solicitada. P05/P95 se estiman por inductor mediante OLS t y se
    suman como aproximación independiente de recursos.

    Con ``estimacion`` (costeo por atributos, ``atributos.estimar``) las
    cantidades ya son del pedido completo (atributos aditivos) y cada línea
    lleva su origen ingeniería/historia; no hay P05–P95 porque la regla de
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
            cantidad, [actual, comparar_lote], pedido.get("preparacion_por_lote", 0),
            costo_abc / cantidad, pedido.get("conceptos_adicionales") or [],
        )

    intervalos = ({} if estimacion is not None else
                  {codigo: intervalo_prediccion(modelo, codigo, pedido.get("parametros") or {})
                   for codigo in modelo.get("inductores", {})})
    rango = None
    if intervalos and all(x.get("estimable") for x in intervalos.values()):
        totales = []
        for extremo in ("p05", "p95"):
            cantidades_extremo = {codigo: fila[extremo] * cantidad for codigo, fila in intervalos.items()}
            act_extremo, mat_extremo = _mapear_inductores(cantidades_extremo, resultado)
            quote_extremo = _cotizar_base(libro, empresa, resultado, medidas, act_extremo, mat_extremo,
                                           precio, margen, meses, intervalo, curva, contrato, producto)
            abc_extremo = float(quote_extremo.get("total", quote_extremo.get("costo_pedido", 0)))
            totales.append(_costo_con_adicionales(abc_extremo, cantidad, pedido)["costo_pedido"])
        rango = {"p05": min(totales), "p95": max(totales),
                 "metodo": "Suma de intervalos t por inductor; supone errores independientes."}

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
    elif rango is None:
        avisos.append("P05–P95 no estimable: faltan OTs reales suficientes para medir la variación.")
    if plazo.get("estado") == "NO_DISPONIBLE":
        avisos.append(plazo["motivo"])
    salida = {
        "producto": producto, "cliente": cliente, "fecha_requerida": fecha_requerida,
        "familia": modelo.get("familia"), "parametros": pedido.get("parametros"), "cantidad": cantidad,
        "costo_esperado": costo["costo_pedido"], "costo_pedido": costo["costo_pedido"],
        "total": costo["costo_pedido"], "costo_abc": round(costo_abc, 2),
        "rango_p05_p95": rango, "plazo": plazo, "costo_lote": costo,
        "comparacion_lotes": comparacion_lotes,
        "precio_mercado": precio, "precio_sugerido": sugerido,
        "margen_objetivo": margen, "brecha_mercado": brecha_mercado,
        "contrato": contrato, "decision": decision, "recomendacion": recomendacion,
        "avisos": avisos,
        "fundamento": {
            "formula": "Costo esperado = tarifa REAL × cantidad de inductores + preparación por lote + conceptos adicionales; precio sugerido = costo / (1 − margen objetivo).",
            "supuesto": "La receta es lineal en los parámetros declarados; la tarifa usa el último resultado REAL disponible y el contrato indicado.",
            "dato_usado": f"Familia {modelo.get('familia')}; cantidad {cantidad:g}; parámetros {pedido.get('parametros')}; precio de mercado S/ {precio:g}.",
            "limite": "P05/P95 suma intervalos t por inductor y supone independencia; plazo son días de capacidad. La fuente debe confirmar calendario y carga de OTs abiertas.",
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
    return salida


def cotizar_componentes(libro, resultado, medidas, pedido):
    """K4: cantidades totales solicitadas; componentes valorizados una sola vez.
    Carga de fabricación explota las recetas, sin sumar sus costos nuevamente.
    """
    from collections import defaultdict
    from .cotizador import cotizar
    from .capacidad import escenario, piso_lineas
    c=resultado.get('costos_relevantes') or {}; p=resultado.get('planeamiento') or {}
    if not p: raise ValueError('Falta C39 para cotizar componentes')
    items=pedido.get('componentes');
    if not isinstance(items,list) or not items: raise ValueError('Indica componentes y cantidades')
    unit={x['producto']:x for x in p['costos_unitarios']}; alias=c['aliases']; recetas=defaultdict(list)
    for x in p['recetas']: recetas[x['producto']].append(x)
    # Los coproductos de una colada comparten horas: el lote necesario es el máximo
    # de las demandas/ratios, no la suma de dos recetas de fundición.
    from .niveles import _leer
    salidas=defaultdict(dict)
    for f in _leer(libro,['PRODUCTO_PT'])['PRODUCTO_PT']:
        salidas[f['PPT_PRO']][f['PPT_REC']]=float(f.get('PPT_UPT') or 1)
    conjuntos={rec:(prod,ratio) for prod,rs in salidas.items() if len(rs)>1 for rec,ratio in rs.items()}
    demanda_conjunta=defaultdict(lambda:defaultdict(float))
    horas=defaultdict(float); avisos=[]; lineas=[]; piso=0.; completo=0.; preliminar=False; piso_conocido=True
    def carga(cod,q,camino):
        if cod in camino: raise ValueError('Ciclo de receta')
        for x in recetas[cod]:
            n=q*x['cantidad']*(1+x['merma'])
            if x['tipo']=='ACTIVIDAD': horas[x['insumo']]+=n
            elif x['tipo']=='COMPONENTE':
                if x['insumo'] in recetas: carga(x['insumo'],n,camino|{cod})
                elif x['insumo'] in conjuntos:
                    pr,ratio=conjuntos[x['insumo']]; demanda_conjunta[pr][x['insumo']]+=n/ratio
                else: avisos.append(f"{x['insumo']}: falta receta independiente para carga interna")
    for it in items:
        if isinstance(it,(list,tuple)) and len(it)==2: it={'componente':it[0],'cantidad':it[1]}
        if not isinstance(it,dict): raise ValueError('Componente inválido')
        nombre=it.get('componente') or it.get('variante'); cod=alias.get(nombre,nombre); q=_number(it.get('cantidad'),'Cantidad de componente',False)
        if cod in unit:
            u=unit[cod]; monto=q*u['completo']; piso+=q*(u['variable']+u['fijo_especifico']); completo+=monto
            lineas.append(dict(tipo='componente',codigo=cod,cantidad=q,tasa=u['completo'],importe=round(monto,2),fuente='REAL'))
            if it.get('fabricar',True):
                if cod in recetas: carga(cod,q,set())
                elif cod in conjuntos:
                    pr,ratio=conjuntos[cod]; demanda_conjunta[pr][cod]+=q/ratio
                else: avisos.append(f'{cod}: sin receta de fabricación interna')
        else:
            from openpyxl import load_workbook
            from .atributos import leer_modelos, leer_historia, resolver_atributos, estimar, K_CREDIBILIDAD
            wb=load_workbook(libro,read_only=True,data_only=True)
            try:
                modelos=leer_modelos(wb); fam=it.get('familia') or nombre
                if fam not in modelos: raise ValueError(f'{nombre}: sin costo REAL ni familia ATR')
                mod=modelos[fam]; at,_=resolver_atributos(mod,it.get('atributos') or {},it.get('items') or []); est=estimar(mod,leer_historia(wb,mod),at,it.get('credibilidad_k',K_CREDIBILIDAD))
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
            lineas.append(dict(tipo='componente',codigo=nombre,cantidad=q,tasa=monto/q,importe=monto,fuente='PRELIMINAR ATR',credibilidad=est['k'],detalle=est['lineas'])); preliminar=True
    for pr,dem in list(demanda_conjunta.items()):
        if pr in recetas: carga(pr,max(dem.values()),set())
        else: avisos.append(f'{pr}: sin receta de proceso conjunto')
    propias=pedido.get('actividades') or {}; mat=pedido.get('materiales') or {}
    base=cotizar(resultado,medidas,propias,mat,pedido.get('precio_mercado') or 0,pedido.get('margen_objetivo') or 0,producto=pedido.get('producto'))
    completo+=base['costo_pedido']; lineas+=base['lineas']; pi=piso_lineas(resultado,base['lineas'],pedido.get('producto')); piso_conocido=piso_conocido and pi is not None; piso+=pi or 0
    for a,v in propias.items(): horas[a]+=_number(v,a)
    cap=escenario(resultado,horas,piso if piso_conocido else None,completo,pedido.get('recurrente',False))
    if c.get('faltantes'):
        cap['avisos_clasificacion']=c['faltantes']
        if not pedido.get('recurrente',False):
            cap.update(escenario='NO_DISPONIBLE',precio_minimo=None,margen_sacrificado=None)
            cap['faltantes']+=c['faltantes']
    if avisos and not pedido.get('recurrente',False): cap.update(escenario='NO_DISPONIBLE',precio_minimo=None,margen_sacrificado=None); cap['faltantes']+=avisos
    return dict(estado='PRELIMINAR' if preliminar or avisos or cap['precio_minimo'] is None else 'CALCULADA',cotizacion_firme=False,periodo_base=resultado['periodo_actual'],producto=pedido.get('producto'),costo_abc=round(completo,2),costo_pedido=round(completo,2),lineas=lineas,horas= dict(horas),capacidad=cap,avisos=avisos+base['avisos'])

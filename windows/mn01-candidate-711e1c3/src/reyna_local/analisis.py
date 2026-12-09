"""Etapa 3 · Analítica sobre los resultados PUBLICADOS (nunca recalcula costos; lee lo que entregó el ABC por periodo).
- Descriptivo: qué pasó (serie mensual por producto y elemento).
- Diagnóstico: contribución contable de cada elemento a la variación; no acredita causas físicas.
- Relevancia: Pareto de la estructura de costos; «crítico» = lo que acumula hasta el 80 %.
- Predictivo: 6 meses. Determinístico = el método que menos se equivoca fuera de muestra (proveedor PRONÓSTICO existente);
  estocástico = Monte Carlo con semilla remuestreando los errores fuera de muestra del MARGEN → P05 / P50 / P95.
- ESTIMADO (D-8): costo más fiel según la historia, por estadística (pronóstico con banda), NO un estándar.
- Escenarios (qué pasa si) y Monte Carlo de margen, sobre una COPIA de los resultados (la base nunca cambia).
- Prescriptivo: propuestas con impacto en S/ calculado desde la brecha contra la propia historia."""
import math, random
from analitica.proveedores import pronostico as PR

ELEMENTOS = [("MD", "Material directo"), ("PD", "Mano de obra directa"), ("SD", "Servicios directos"), ("CIF", "Costos indirectos de fabricación"),
             ("GAD", "Gastos de administración"), ("GVT", "Gastos de ventas"), ("GFI", "Gastos financieros")]
PARAM_PRON = dict(PR.PARAMETROS)


def _producto(ot):
    """OT-FRENOSA-SW50-2010-07 → SW50 (la orden es mensual; el producto se repite)."""
    partes = str(ot).split("-")
    return partes[2] if len(partes) >= 5 else str(ot)


def serie_producto(por_per, cantidades, productos=None):
    """{producto: [(periodo, {elemento: total}, cantidad)]} en orden de periodo. El producto de cada orden viene del libro
    (OBJETO.OBJ_PRO); sin él se deduce del código (compatibilidad)."""
    out = {}
    for p in sorted(por_per):
        for o, v in por_per[p].items():
            out.setdefault((productos or {}).get(o) or _producto(o), []).append((p, {e: float(v.get(e, 0)) for e, _ in ELEMENTOS}, cantidades.get(o, 0.0)))
    return out


def relevancia(totales, umbral=0.80):
    """Pareto: elementos ordenados por importe; crítico mientras el acumulado anterior no supere el umbral."""
    t = sum(v for v in totales.values() if v > 0)
    filas, acum = [], 0.0
    for e, nom in sorted(((e, n) for e, n in ELEMENTOS if totales.get(e, 0) > 0), key=lambda x: -totales[x[0]]):
        pct = totales[e] / t; critico = acum < umbral; acum += pct
        filas.append(dict(elemento=nom, importe=round(totales[e], 2), porcentaje=round(pct, 4), acumulado=round(acum, 4), critico=critico))
    return filas


def _mensual(pts):
    """Una observación por mes y producto, sumando órdenes; no cambia series predictivas congeladas."""
    meses = {}
    for periodo, elementos, q in pts:
        total, cantidad = meses.setdefault(periodo, ({e: 0.0 for e, _ in ELEMENTOS}, 0.0))
        for e in total:
            total[e] += float(elementos.get(e, 0))
        meses[periodo] = total, cantidad + float(q)
    return [(p, el, q) for p, (el, q) in sorted(meses.items())]


def _comparacion_cu(pts, periodo, ventana, *, ponderado=False):
    meses = _mensual(pts)
    actual = next((x for x in meses if x[0] == periodo), None)
    prev = [x for x in meses if x[0] < periodo][-ventana:]
    validos = [x for x in prev if x[2] > 0]
    if not actual or actual[2] <= 0 or not validos:
        return None
    _, el, q = actual
    cu = {e: v / q for e, v in el.items()}
    base = ({e: sum(x[1][e] for x in validos) / sum(x[2] for x in validos) for e in el}
            if ponderado else {e: sum(x[1][e] / x[2] for x in validos) / len(validos) for e in el})
    return cu, base, q, [x[0] for x in validos]


# Preguntas de comprobación, no inferencias causales ni acciones autorizadas.
HIPOTESIS_DIAGNOSTICO = {
    "MD": "¿Cambió el precio, la mezcla o el consumo? Contrastar kardex, compras, receta y merma registrada.",
    "PD": "¿Cambió la tarifa o el tiempo por unidad? Contrastar partes de trabajo y producción.",
    "SD": "¿Cambió la tarifa o la cantidad del servicio? Contrastar comprobantes y medida del servicio.",
    "CIF": "¿Cambió el gasto, el inductor o la capacidad utilizada? Contrastar trazas y medidas de actividad.",
    "GAD": "¿Cambió el gasto o la base de reparto? Contrastar comprobantes e inductores de administración.",
    "GVT": "¿Cambió el gasto comercial o su base de reparto? Contrastar comprobantes e inductores de ventas.",
    "GFI": "¿Cambió el gasto financiero o su base de reparto? Contrastar comprobantes e inductores de financiación.",
}


def diagnostico(series, periodo, umbral=0.05, ventana=6, *, cobertura=None):
    """Desviación de costo unitario y conciliación por elemento; no inferencia causal."""
    hall = []
    for prod, pts in sorted(series.items()):
        if not any(p <= periodo for p, _, _ in pts):
            continue  # no exponer productos que aún no existían al corte
        comp = _comparacion_cu(pts, periodo, ventana)
        if comp is None:
            if cobertura is not None:
                cobertura.append(dict(referencia=prod, estado="NO_EVALUABLE", motivo="Sin producción actual positiva o referencia histórica con producción."))
            continue
        cu, base, q, meses = comp
        tot, tb = sum(cu.values()), sum(base.values())
        if not tb:
            if cobertura is not None:
                cobertura.append(dict(referencia=prod, estado="NO_EVALUABLE", motivo="Costo unitario de referencia cero: variación relativa no definida.", meses_referencia=meses))
            continue
        var = (tot - tb) / tb
        if cobertura is not None:
            cobertura.append(dict(referencia=prod, estado="HALLAZGO" if abs(var) >= umbral else "BAJO_UMBRAL",
                                  variacion=round(var, 4), umbral=umbral, meses_referencia=meses))
        contrib = {e: cu[e] - base[e] for e in cu}
        causa = max(contrib, key=lambda e: abs(contrib[e]))
        nom = dict(ELEMENTOS)[causa]
        impacto = round((tot - tb) * q, 2)
        if abs(var) >= umbral:
            hall.append(dict(tipo="VARIACION_CU", referencia=prod,
                             mensaje=f"El costo unitario de {prod} varió {var:+.1%} frente a {len(meses)} meses con producción "
                                     f"(S/ {tot:,.4f} vs S/ {tb:,.4f}). Mayor contribución contable: {nom} "
                                     f"({contrib[causa]:+,.4f} por unidad). La causa física no está confirmada.",
                             impacto=impacto, causa=causa, variacion=round(var, 4),
                             estado_causal="NO_CONFIRMADA", meses_referencia=meses,
                             hipotesis_verificar=HIPOTESIS_DIAGNOSTICO[causa],
                             evidencia=dict(periodo=periodo, fuente="Costos publicados por producto y elemento",
                                            cantidad_actual=q, costo_unitario_actual=tot, costo_unitario_referencia=tb,
                                            metodo_referencia="Promedio mensual de costos unitarios con producción positiva"),
                             contribuciones_unitarias=contrib, contribuciones_monto={e: v*q for e,v in contrib.items()},
                             diferencia_redondeo=round(impacto-sum(v*q for v in contrib.values()), 8)))
    return hall


def adjuntar_evidencia_diagnostico(hallazgos, variaciones, productos, trazas=()):
    """Contrasta una hipótesis de material con las variaciones y trazas publicadas.

    La receta y el precio independiente (STD o saldo inicial) son una
    referencia distinta del promedio histórico. No se suma su efecto al
    impacto del hallazgo. En transferencias, el efecto pertenece a la orden
    componente, no se imputa íntegramente a cada producto consumidor.
    """
    for h in hallazgos:
        prod = h["referencia"]
        periodo = h.get("evidencia", {}).get("periodo")
        raices = [t for t in trazas if t.get("raiz") and t.get("elemento") == h["causa"]
                  and productos.get(t.get("objeto")) == prod]
        vinculos = {}
        for t in raices:
            if t.get("heredada") and t.get("periodo_componente") == periodo:
                vinculos.setdefault((t.get("orden_componente"), t.get("origen")), set()).add(t["objeto"])
        filas = []
        for v in variaciones:
            if v.get("referencia_precio_acreditada") is not True:
                continue
            orden, material = v.get("orden"), v.get("material")
            vinculo = vinculos.get((orden, material))
            if productos.get(orden) != prod and not vinculo:
                continue
            fila = {k: v.get(k) for k in ("orden", "material", "q_estandar", "q_real", "p_estandar", "p_real",
                                         "var_cantidad", "var_precio", "var_total", "fuente_precio")}
            fila["alcance"] = "ORDEN_COMPONENTE_NO_IMPUTADO" if vinculo and productos.get(orden) != prod else "ORDEN_PRODUCTO"
            if vinculo:
                fila["ordenes_consumidoras"] = sorted(vinculo)
            filas.append(fila)
        h["contraste_material"] = dict(
            estado="EFECTOS_CONTABLES" if filas else "NO_EVALUABLE",
            referencia="Receta y precio independiente (tarifa STD o saldo inicial); salidas brutas del kardex",
            limite="Referencia distinta del promedio histórico; no sumar ambos impactos ni confirmar una causa física. Los efectos de componentes no se imputan íntegros al consumidor.",
            filas=filas,
            motivo=None if filas else "Sin variaciones de material con referencia de precio independiente para este producto.")
        # Raíces vigentes, no una reconstrucción del puente histórico. Mostrar
        # las cinco de mayor monto absoluto sin modificar asignaciones.
        h["trazas_diagnostico"] = dict(alcance="Composición del costo actual del elemento; no contribución histórica",
            total_filas=len(raices), filas=[{k:t.get(k) for k in ("objeto", "origen", "etapa", "monto", "orden_componente", "periodo_componente")}
                  for t in sorted(raices, key=lambda t: -abs(t["monto"]))[:5]])


def _rutas(y, horizonte, par, n, semilla):
    """Determinístico (pronóstico recursivo con el método elegido) y rutas Monte Carlo (errores fuera de muestra remuestreados)."""
    r = PR._pronosticar_serie(list(y), par)
    modelo = r["usado"]
    pares = PR.origen_movil(list(y), modelo, par)
    errores = [a - b for a, b in pares] or [0.0]
    det, yy = [], list(y)
    for _ in range(horizonte):
        _, v = PR.ajustar(modelo, yy, par); det.append(v); yy.append(v)
    return det, errores, modelo, r


def pronostico_puntual(y, horizonte, par=None):
    """Pronóstico determinístico de una serie (factores de la proyección granular 2.4). Con historia insuficiente para
    validar fuera de muestra: INGENUO (repite el último valor). Devuelve (valores, modelo)."""
    par = dict(PARAM_PRON, **(par or {})); y = [float(x) for x in y]
    if not y: return [], None
    if len(y) <= par.get("min_validacion", 6): return [y[-1]] * horizonte, "INGENUO"
    det, _, modelo, _ = _rutas(y, horizonte, par, 1, 0)
    return det, modelo


MIN_ERRORES = 3      # errores reales mínimos para estimar la banda de un horizonte


def _errores_horizonte(y, par, h, m0):
    """Errores reales a h meses: para cada origen t ≥ m0, el MODELO SE ELIGE solo con y[:t] (R02: sin mirar el futuro; con historia
    insuficiente para elegir, ingenuo), se pronostica recursivamente h pasos y se compara con y[t+h-1]."""
    out = []
    for t in range(m0, len(y) - h + 1):
        try: modelo = PR._pronosticar_serie(list(y[:t]), par)["usado"]
        except Exception: modelo = "INGENUO"
        yy = list(y[:t])
        for _ in range(h):
            _, f = PR.ajustar(modelo, yy, par); yy.append(f)
        out.append(y[t + h - 1] - yy[-1])
    return out


def proyectar(serie_meses, horizonte=6, n=2000, semilla=2010, par=None):
    """serie_meses: [(periodo, ventas, costo_total)] históricos → filas PROYECTADO_DET y PROYECTADO_EST del contrato.
    Determinístico: ventas y costo con el método que menos se equivoca fuera de muestra (cada uno el suyo).
    Estocástico: la banda se calcula sobre el MARGEN con los errores fuera de muestra de su propio pronóstico,
    remuestreados con semilla y acumulados en el horizonte (la incertidumbre crece mes a mes). Así no se rompe la
    correlación natural entre ventas y costo (error de la versión anterior: errores de series distintas desalineados)."""
    par = dict(PARAM_PRON, **(par or {}))
    pers = [p for p, _, _ in serie_meses]
    if len(pers) <= par.get("min_validacion", 6):                  # sin historia suficiente no se valida fuera de muestra: no se inventa
        return [], dict(aviso=f"Historia insuficiente para proyectar ({len(pers)} meses; se requieren al menos 7)")
    v = [x for _, x, _ in serie_meses]; c = [x for _, _, x in serie_meses]; mg = [a - b for a, b in zip(v, c)]
    dv, _, mv, _ = _rutas(v, horizonte, par, n, semilla); dc, _, mc, _ = _rutas(c, horizonte, par, n, semilla)
    _, _, mm_, rm = _rutas(mg, horizonte, par, n, semilla)
    # Banda calibrada por horizonte (tarea 1.4): para cada h, errores reales del pronóstico del MARGEN hecho h meses antes
    # (origen móvil, recursivo). Intervalo conformal: margen ± el error absoluto de rango ⌈(n+1)·0.9⌉ (incluye el sesgo real del
    # modelo; centrarlo subestimaba: 0 de 5 meses cubiertos). Con menos de MIN_ERRORES errores: «no estimable», no se publica.
    # La incertidumbre no disminuye con el horizonte: cada banda contiene a la anterior.
    m0 = max(3, par["min_entrenamiento"] - 2)
    lo_prev = hi_prev = 0.0; errores_h, no_est = [], []
    a, mm = map(int, pers[-1].split("-"))
    filas = []
    for h in range(1, horizonte + 1):
        mm += 1
        if mm > 12: a, mm = a + 1, 1
        per = f"{a}-{mm:02d}"
        det = dv[h - 1] - dc[h - 1]
        filas.append(dict(periodo=per, tipo="PROYECTADO_DET", ventas=round(dv[h - 1], 2), costo_total=round(dc[h - 1], 2), margen=round(det, 2)))
        e = _errores_horizonte(mg, par, h, m0); errores_h.append(len(e))
        if len(e) < MIN_ERRORES or not any(abs(x) > 1e-9 for x in e):   # R02: sin variación histórica tampoco se estima
            no_est.append(per); continue
        ab = sorted(abs(x) for x in e); k = math.ceil((len(ab) + 1) * 0.90)       # conformal: rango finito-muestral del 90 %
        q = ab[min(k, len(ab)) - 1]                                               # con pocos errores, el mayor observado
        lo, hi = min(-q, lo_prev), max(q, hi_prev); lo_prev, hi_prev = lo, hi
        filas.append(dict(periodo=per, tipo="PROYECTADO_EST", ventas=round(dv[h - 1], 2), costo_total=round(dc[h - 1], 2), margen=round(det, 2),
                          p05=round(det + lo, 2), p50=round(det, 2), p95=round(det + hi, 2)))
    info = dict(modelo_ventas=mv, modelo_costo=mc, modelo_margen=mm_, mase_margen=None if rm["mase"] in (None, math.inf) else round(rm["mase"], 3),
                semilla=semilla, simulaciones=n, metodo_banda="conformal por horizonte (origen móvil, 90 %)",
                errores_por_horizonte=errores_h, banda_no_estimable=no_est)
    return filas, info


def estimado(series, periodo, par=None):
    """Síntesis ESTIMADO: para cada producto, costo unitario por elemento estimado con datos HASTA el mes anterior
    (fuera de muestra), con banda P05–P95 del total. Sirve para medir la variación real − estimado."""
    def mes_ordinal(valor):
        if (not isinstance(valor, str) or len(valor) != 7 or valor[4] != "-"
                or not valor[:4].isdigit() or not valor[5:].isdigit()):
            return None
        ano, mes = int(valor[:4]), int(valor[5:])
        return ano * 12 + mes if ano > 0 and 1 <= mes <= 12 else None

    par = dict(PARAM_PRON, **(par or {}))
    out = {}
    for prod, pts in series.items():
        # Una observación por mes y producto; una orden no es un mes.
        # El corte excluye el periodo objetivo y todo periodo posterior, aun si
        # la entrada llega desordenada. Solo meses con producción positiva
        # proporcionan un costo unitario mensual validable.
        meses = _mensual(pts)
        if not any(p == periodo for p, _, _ in meses):
            continue
        hist = [x for x in meses if x[0] < periodo and x[2] > 0]
        if len(hist) < max(7, par["min_entrenamiento"] + 1):
            continue
        # PRONOSTICO recibe solo valores, no fechas. No comprimir meses sin
        # observación ni presentar un pronóstico de otro horizonte como actual.
        objetivo = mes_ordinal(periodo)
        indices = [mes_ordinal(x[0]) for x in hist]
        if (objetivo is None or any(x is None for x in indices)
                or indices[-1] != objetivo - 1
                or any(b != a + 1 for a, b in zip(indices, indices[1:]))):
            continue
        el = {}
        for e, _ in ELEMENTOS:
            y = [x[1][e] / x[2] for x in hist if x[2]]
            el[e] = PR._pronosticar_serie(y, par)["valor"] if any(y) else 0.0
        tot = [sum(x[1].values()) / x[2] for x in hist if x[2]]
        r = PR._pronosticar_serie(tot, par)
        out[prod] = dict(cu_elementos=el, cu_total=sum(el.values()), p05=r["p05"] * (sum(el.values()) / r["valor"]) if r["valor"] else r["p05"],
                         p95=r["p95"] * (sum(el.values()) / r["valor"]) if r["valor"] else r["p95"], metodo=r["usado"], mase=r["mase"])
    return out


ESCENARIOS = [("Base", {}), ("Precio del material +10 %", {"precio_material": 1.10}), ("Volumen −10 %", {"volumen": 0.90}),
              ("Salarios +5 %", {"salario": 1.05}), ("Precio de venta +3 %", {"precio_venta": 1.03})]
RANGOS_SUPUESTOS = {"precio_material": (0.95, 1.08, 1.0), "volumen": (0.85, 1.10, 1.0), "precio_venta": (0.97, 1.03, 1.0)}
AVISO_ESCENARIOS = "simula el margen, no recalcula toda la red ABC"


def _ventas_costo_escenario(t, f):
    """t: totales del periodo {ventas, MD, PD, SD, CIF, GAD, GVT, GFI}. Reglas: MD y comisiones variables con el volumen;
    MOD, CIF, administración y financieros fijos en el mes (salvo el factor salario sobre MOD); ventas por volumen × precio."""
    vol, pm, pv, sal = f.get("volumen", 1), f.get("precio_material", 1), f.get("precio_venta", 1), f.get("salario", 1)
    ventas = t["ventas"] * vol * pv
    costo = t["MD"] * vol * pm + t["PD"] * sal + t["SD"] * vol + t["CIF"] + t["GAD"] + t["GVT"] * vol * pv + t["GFI"]
    return ventas, costo


def margen_escenario(t, f):
    """Margen determinístico bajo los factores del escenario."""
    ventas, costo = _ventas_costo_escenario(t, f)
    return ventas - costo


def _errores_escenarios(historia, par):
    if len(historia) - par["min_entrenamiento"] < MIN_ERRORES:
        return []
    _, ventas, costos = zip(*historia)
    m0 = par["min_entrenamiento"]
    return list(zip(_errores_horizonte(ventas, par, 1, m0), _errores_horizonte(costos, par, 1, m0)))


def escenarios(t, n=2000, semilla=2010, *, historia=(), presupuesto=None, par=None):
    """Monte Carlo del margen y del costo total de cada escenario.

    historia: (periodo, ventas, costo_total) de meses observados, una fila por periodo y en la
    misma base monetaria que t. Se remuestrean juntos los errores a un paso de ventas y costo
    del mismo mes y se suman al escenario. Con menos de MIN_ERRORES pares o sin variación
    observada en los errores, se usan las perturbaciones triangulares marcadas SUPUESTO.
    El presupuesto es un límite de costo total. La cola promedia costos estrictamente
    mayores al P90 muestral y queda sin valor cuando ninguna réplica lo supera.
    """
    if n <= 0:
        raise ValueError("Se necesita al menos una simulación")
    if presupuesto is not None and not math.isfinite(presupuesto):
        raise ValueError("El presupuesto debe ser un importe finito")
    historia = sorted(historia, key=lambda fila: fila[0])
    periodos = [periodo for periodo, _, _ in historia]
    if len(set(periodos)) != len(periodos):
        raise ValueError("La historia de escenarios tiene periodos duplicados")
    if any(not math.isfinite(v) or not math.isfinite(c) for _, v, c in historia):
        raise ValueError("La historia de escenarios debe contener importes finitos")
    errores = _errores_escenarios(historia, dict(PARAM_PRON, **(par or {})))
    medido = any(abs(ev) > 1e-9 or abs(ec) > 1e-9 for ev, ec in errores)
    out = []
    for nombre, f in ESCENARIOS:
        # Comparar alternativas sobre las mismas realizaciones aleatorias.
        # Se preserva la secuencia de Base y la fuente MEDIDO/SUPUESTO.
        rng = random.Random(semilla)
        ventas_base, costo_base = _ventas_costo_escenario(t, f)
        margenes, costos = [], []
        for _ in range(n):
            if medido:
                error_ventas, error_costo = rng.choice(errores)
                ventas, costo = ventas_base + error_ventas, costo_base + error_costo
            else:
                g = dict(f)
                for factor, rango in RANGOS_SUPUESTOS.items():
                    g[factor] = f.get(factor, 1) * rng.triangular(*rango)
                ventas, costo = _ventas_costo_escenario(t, g)
            margenes.append(ventas - costo)
            costos.append(costo)
        costo_p90 = PR.cuantil(costos, 0.90)
        cola = [costo for costo in costos if costo > costo_p90]
        prob_superar = None if presupuesto is None else round(sum(costo > presupuesto for costo in costos) / n, 4)
        out.append(dict(nombre=nombre, supuestos=dict(f), margen=round(ventas_base - costo_base, 2),
                        margen_p05=round(PR.cuantil(margenes, 0.05), 2), margen_p50=round(PR.cuantil(margenes, 0.50), 2),
                        margen_p95=round(PR.cuantil(margenes, 0.95), 2), prob_perdida=round(sum(margen < 0 for margen in margenes) / n, 4),
                        presupuesto=presupuesto, prob_superar_presupuesto=prob_superar, costo_p90=round(costo_p90, 2),
                        costo_medio_cola_p90=round(sum(cola) / len(cola), 2) if cola else None,
                        fuente_incertidumbre="MEDIDO" if medido else "SUPUESTO", errores_fuera_muestra=len(errores),
                        semilla=semilla, simulaciones=n, aviso=AVISO_ESCENARIOS))
    return out


def propuestas(series, periodo, hallazgos, rel):
    """Oportunidad contable mensual; proyección anual condicional (no flujo de caja).
    Conserva los campos históricos consumidos por aprendizaje/exportación.
    """
    out = []
    candidatos = {(prod, "MD") for prod in series}
    candidatos.update((h["referencia"], h["causa"]) for h in hallazgos if h["causa"] in ("CIF", "PD"))
    for prod, e in sorted(candidatos):
        comp = _comparacion_cu(series.get(prod, []), periodo, 6)
        if comp is None:
            continue
        actual, referencia, q, meses = comp
        base, ref = actual[e], referencia[e]
        brecha = (base-ref)*q
        if brecha <= 0:
            continue
        responsable = "Compras" if e == "MD" else "Producción"
        out.append(dict(codigo=f"P-{e}-{prod}",
                        descripcion=f"{prod}: investigar la brecha de {dict(ELEMENTOS)[e]} frente al costo unitario histórico "
                        f"(S/ {ref:,.4f}); validar precio, consumo, carga y pagos antes de decidir.",
                        impacto_anual=round(brecha*12,2), impacto_mensual_potencial=round(brecha,2),
                        tipo_impacto="POTENCIAL_CONTABLE_ANUALIZADO", supuesto_anualizacion="12 meses a volumen y brecha constantes; no pronóstico",
                        ahorro_efectivo_caja=None, capacidad_liberada_h=None, costo_oportunidad=None,
                        estado_causal="NO_CONFIRMADA", meses_referencia=meses,
                        plazo="Por validar", responsable=responsable, producto=prod, elemento=e,
                        cu_base=round(base,6), cu_objetivo=round(ref,6), cantidad_mes=q))
    return sorted(out, key=lambda p: -p["impacto_anual"])

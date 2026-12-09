"""Construye el CONTRATO de resultados (contrato.py) desde el cálculo publicado del caso. Las pantallas solo leen esto.
Etapa 1: síntesis REAL, ABC de producción (MD, MOD, CIF) y serie histórica. Etapas 2-3 agregan admin/ventas/financieros
(NIIF 18), relevancia, hallazgos, proyección, escenarios y propuestas sin cambiar la forma."""
import csv, math, os
from decimal import Decimal as D
import puerto_lectura as P
from metodos import reparto_etapas as R
from integra_env import valuacion_alg01

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _f(x): return float(round(D(x), 2))


def previos(libro, base_conjuntos="VNR", metodo_proceso=None, politica_cif=None):
    """Entradas previas del reparto: valuación del kardex (ALG-01) y merma en exceso registrada por el motor operativo
    (LINEA.LIN_EXC, NIC 2 §16 a): esa parte no va a la orden, es pérdida del periodo."""
    exc = {}
    for l in P.leer(libro, ["LINEA"]).get("LINEA", []):
        donde = f"LINEA evento {R._clave(l.get('LIN_EVE'), l.get('LIN_NUM'))}"
        try: x = float(l.get("LIN_EXC") or 0)             # C38-6: un texto no se vuelve 0
        except (TypeError, ValueError): raise R.Rechazo(f"{donde}: LIN_EXC = «{l.get('LIN_EXC')}» no es un número") from None
        try: q = float(l.get("LIN_CAN") or 0)
        except (TypeError, ValueError): q = 0.0
        if x < 0 or x > q and x > 0:                      # C38-4: nunca material normal negativo
            raise R.Rechazo(f"{donde}: exceso mayor que lo consumido (LIN_EXC = {x:g}, LIN_CAN = {q:g})" if x > 0 else
                            f"{donde}: LIN_EXC = {x:g} es negativo")
        if x > 0: exc[R._clave(l["LIN_EVE"], l["LIN_NUM"])] = x
    from reyna_local import niveles as NIV                # K1/K8: componentes por niveles y causas registradas (sin ellos, igual que antes)
    if metodo_proceso is None:
        parametros = P.leer(libro, ["PARAMETRO"])["PARAMETRO"]
        declarados = {str(x["PAR_VAL"]).strip().upper() for x in parametros if str(x.get("PAR_COD") or "").strip().upper() == "METODO_PROCESO"}
        if declarados - {"PROMEDIO"}:
            raise R.Rechazo("METODO_PROCESO: solo PROMEDIO está autorizado en operación; PEPS queda archivado. Corrija PARAMETRO.")
        metodo_proceso = "PROMEDIO"
    # El argumento explícito conserva únicamente el ensayo histórico de PEPS;
    # ninguna ruta de operación ni de publicación lo proporciona.
    base = {"VALUACION_PROMEDIO": valuacion_alg01(libro), "EXCESO": exc}
    if politica_cif:
        base["ABSORCION_CIF"] = politica_cif
    return NIV.aplicar(libro, base, base_conjuntos=base_conjuntos, metodo_proceso=metodo_proceso)


def cuadre_proceso(resultado):
    """Presentación: mismo redondeo que inventarios/ER, con residuo explícito no contabilizado.
    No reasigna un céntimo a WIP, terminadas ni pérdida y no modifica kardex ni tasas.
    """
    claves = ("costo_terminadas", "costo_final", "perdida_anormal")
    importes = {k: D(str(round(float(resultado[k]), 2))) for k in claves}
    total = R.red(D(str(resultado["costo_a_distribuir"])))
    ajuste = total - sum(importes.values(), D(0))
    if abs(ajuste) > D("0.02"):
        raise R.Rechazo("P1: diferencia de presentación mayor que el residuo de redondeo")
    return dict(costo_a_distribuir=float(total), **{k: float(v) for k,v in importes.items()},
                ajuste_redondeo=float(ajuste))


def calcular_periodos(libro, emp, base_conjuntos="VNR", politica_cif=None):
    prev = previos(libro, base_conjuntos, politica_cif=politica_cif); h = P.leer_conceptos(libro, R.CONSUME)
    pers = sorted({str(r["CODIGO"]) for r in h.get("PERIODO", [])})
    if politica_cif and any(k[0] != emp or k[1] not in pers for k in politica_cif):
        raise ValueError("Política CIF fuera de empresa o períodos del libro")
    por = _PorPeriodo({p: R.interno(h, dict(PER=p, EMP=emp), prev) for p in pers})
    por.rechazos = _rechazos_a_perdida(libro, emp, por)
    return por, h


class _PorPeriodo(dict):
    """{periodo: {orden: {clave: monto}}} con el detalle de rechazos reclasificados (para el estado de resultados y las trazas)."""
    rechazos = ()


def rechazos(libro, emp):
    """{(periodo, orden): fracción rechazada sin reproceso} desde RECHAZO (T18.7). Fracción = rechazadas / (buenas + rechazadas);
    OBJ_CAN son las unidades buenas. Con reproceso = S no hay pérdida: el costo del reproceso ya está en la orden."""
    t = P.leer(libro, ["RECHAZO", "OBJETO", "CAUSA_INEF"]) if "RECHAZO" in _hojas(libro) else {}
    can = {r["OBJ_NUM"]: float(r.get("OBJ_CAN") or 0) for r in t.get("OBJETO", [])}
    cif = {str(c["CIN_COD"]) for c in t.get("CAUSA_INEF", []) if str(c.get("CIN_DESTINO") or "").upper() == "CIF"}
    rz = {}
    for r in t.get("RECHAZO", []):
        if r.get("RCZ_EMP") not in (None, emp) or str(r.get("RCZ_REPROCESA") or "N").upper().startswith("S"): continue
        if str(r.get("RCZ_CIN") or "") in cif: continue          # causa tipificada como normal del proceso: queda en el costo
        k = (str(r["RCZ_PER"]), str(r["RCZ_OBJ"])); rz[k] = rz.get(k, 0.0) + float(r.get("RCZ_CAN") or 0)
    return {k: q / (can.get(k[1], 0.0) + q) for k, q in rz.items() if q > 0 and can.get(k[1], 0.0) + q > 0}


def _hojas(libro):
    from openpyxl import load_workbook
    wb = load_workbook(libro, read_only=True)
    try: return set(wb.sheetnames)
    finally: wb.close()


def _rechazos_a_perdida(libro, emp, por):
    """Decisión 24-nov: el rechazo sin reproceso es costo de no calidad (falla interna). La parte rechazada del costo NORMAL de
    producción de la orden pasa a naturaleza PERDIDA; no se crea ni se pierde dinero. Devuelve el detalle por orden."""
    out = []
    for (p, o), f in sorted(rechazos(libro, emp).items()):
        v = por.get(p, {}).get(o)
        if not v: continue
        mov = {}
        for k in [k for k in v if "|" not in k and k in PROD]:
            m = v[k] * R.D(repr(f)); v[k] -= m; v[R.etiqueta(k, "PERDIDA")] = v.get(R.etiqueta(k, "PERDIDA"), R.D(0)) + m; mov[k] = m
        out.append(dict(periodo=p, orden=o, fraccion=f, por_elemento=mov))
    return out


PROD = ("MD", "PD", "SD", "CIF"); OPER = ("GAD", "GVT"); FIN = ("GFI",)
# Qué naturalezas del costo de PRODUCCIÓN entran al costo del objeto en cada síntesis (punto 1 del plan, decisión del dueño 22-nov).
# Pérdida (merma en exceso) y ocio (capacidad no usada) siempre viajan hasta la orden; la síntesis decide:
#   REAL     → dentro del costo de la orden, en columnas propias (la gerencia ve todo).
#   CONTABLE → fuera del inventario: gasto del periodo (NIC 2 §13 y §16 a).
#   ESTIMADO → solo lo normal (la estimación estadística no modela pérdidas eventuales).
# El ocio de administración, ventas o financieros sigue siendo gasto de su propio elemento (nunca columna «ocio» ni línea aparte).
# Ejemplo (MOD 1,000 con capacidad 125 % del uso; ocio 200; administración 500 con ocio 100):
#   REAL     orden: mod 800 + ocio 200 + admin 500 → 1,500      ER: costo de ventas 800, ocio 200, administración 500
#   CONTABLE orden: mod 800 (inventario)                         ER: costo de ventas 800, ocio 200, administración 500
#   El resultado operativo es el mismo; solo cambia qué se carga al costo del objeto.
# K8 (M31): la ineficiencia (real − estándar) viaja como la pérdida: REAL la muestra en su columna; CONTABLE la saca del inventario.
POLITICA_NATURALEZA = {"REAL": {"NORMAL", "PERDIDA", "OCIO", "INEF"}, "CONTABLE": {"NORMAL"}, "ESTIMADO": {"NORMAL"}}


def _por_naturaleza(v):
    """{clave del motor: monto} → ({elemento base: monto normal}, pérdida, ocio e ineficiencia (K8) de producción)."""
    norm, perd, ocio, inef = {}, 0.0, 0.0, 0.0
    for k, x in v.items():
        b, n = R.separar(k); x = _f(x)                     # céntimos por clave, como siempre se publicó
        if n == "NORMAL" or b not in PROD: norm[b] = norm.get(b, 0.0) + x
        elif n == "PERDIDA": perd += x
        elif n == "INEF": inef += x
        else: ocio += x
    return norm, perd, ocio, inef


def _incluidos(sintesis):
    """Reglas por tipo de síntesis (D-8/D-9): qué elementos forman el costo del objeto."""
    return PROD + OPER + FIN if sintesis in ("REAL", "ESTIMADO") else PROD


def construir(libro, emp=None, nombre=None, periodo=None, ventas_csv=None, sintesis="REAL", _cache=None, base_conjuntos="VNR", politica_cif=None):
    """REAL     costo integral = MD + MOD + CIF + administración + ventas + financieros (gerencial, precio objetivo).
    CONTABLE costo del inventario = MD + MOD + CIF (NIC 2 §10-16); el resto es gasto del periodo; estado de resultados NIIF 18.
    ESTIMADO costo más fiel según la historia (estadística, fuera de muestra), con banda; no es un estándar.
    En las tres: descriptivo, diagnóstico, relevancia, proyección 6 meses (determinística y estocástica), escenarios y propuestas."""
    from reyna_local import analisis as A
    if sintesis not in ("REAL", "CONTABLE", "ESTIMADO"): raise ValueError("síntesis desconocida")
    empresas = P.leer(libro, ["EMPRESA"]).get("EMPRESA") or []
    emp = emp or (empresas[0].get("EMP_COD") if empresas else None)
    seleccion = [e for e in empresas if e.get("EMP_COD") == emp]
    if len(seleccion) != 1:
        raise ValueError("EMPRESA: identidad de empresa no acreditada")
    e0 = seleccion[0]
    moneda = str(e0.get("EMP_MON_FUN") or "").strip()
    if not moneda:
        raise ValueError("EMPRESA: falta EMP_MON_FUN para publicar importes")
    nombre = nombre or e0.get("EMP_NOM") or emp
    if politica_cif and (sintesis != "CONTABLE" or _cache is not None):
        raise ValueError("Política CIF solo en CONTABLE condicionado, sin caché compartida")
    por_per, h = _cache or calcular_periodos(libro, emp, base_conjuntos, politica_cif)
    pers = sorted(por_per); periodo = periodo or pers[-1]
    objs = P.leer(libro, ["OBJETO"])["OBJETO"]
    prev = previos(libro, base_conjuntos, politica_cif=politica_cif)                  # K1: con componentes, el kardex ya valuado por niveles
    comp = prev.get("COMPONENTES") or {}
    productoras = {x["orden"] for x in (comp.get("ENTRADAS") or {}).values()}   # órdenes que producen componentes (no se venden)
    can = {r["OBJ_NUM"]: float(r["OBJ_CAN"] or 0) for r in objs}; pro = {r["OBJ_NUM"]: str(r["OBJ_PRO"] or r["OBJ_NUM"]) for r in objs}
    # ingresos: tabla VENTA del DBD (periodo, producto, ingreso neto); se reparten entre las órdenes del producto por cantidad
    ventas, ventas_q, devol = {}, {}, {}
    for v in P.leer(libro, ["VENTA"]).get("VENTA", []):
        if v.get("VTA_PER") and (v.get("VTA_EMP") in (None, emp)):
            k = (str(v["VTA_PER"]), str(v["VTA_REC"])); ventas[k] = ventas.get(k, 0.0) + float(v.get("VTA_ING") or 0)
            qv = float(v.get("VTA_CAN") or 0)
            if qv < 0: devol[k] = devol.get(k, 0.0) - qv            # devolución de cliente
            else: ventas_q[k] = ventas_q.get(k, 0.0) + qv
    def ingreso(p, o):
        hermanas = [x for x in por_per.get(p, {}) if pro.get(x) == pro.get(o)]; q = sum(can.get(x, 0) for x in hermanas)
        return round(ventas.get((p, pro.get(o)), 0.0) * (can.get(o, 0) / q if q else 1 / max(1, len(hermanas))), 2)
    inc = _incluidos(sintesis)
    series = A.serie_producto(por_per, can, pro)
    est = A.estimado(series, periodo) if sintesis == "ESTIMADO" else {}
    objetos = []
    nats = POLITICA_NATURALEZA[sintesis]
    for o, v in sorted(por_per[periodo].items()):
        norm, perd, ocio, inef = _por_naturaleza(v)
        el = {e: round(norm.get(e, 0.0), 2) for e in PROD + OPER + FIN}
        if sintesis == "ESTIMADO" and pro.get(o) in est:
            el = {e: round(est[pro[o]]["cu_elementos"][e] * can[o], 2) for e in el}
        el = {e: (x if e in inc else 0.0) for e, x in el.items()}
        perd = round(perd, 2) if "PERDIDA" in nats else 0.0; ocio = round(ocio, 2) if "OCIO" in nats else 0.0
        inef = round(inef, 2) if "INEF" in nats else 0.0
        ct = round(sum(el.values()) + perd + ocio + inef, 2); ing = ingreso(periodo, o)
        objetos.append(dict(codigo=o, producto=pro.get(o, o), cantidad=can.get(o, 0), md=el["MD"], mod=round(el["PD"] + el["SD"], 2), cif=el["CIF"],
                            admin=el["GAD"], gasto_venta=el["GVT"], financiero=el["GFI"], perdida=perd, ocio=ocio, ineficiencia=inef, costo_total=ct,
                            costo_unitario=round(ct / can[o], 4) if can.get(o) else 0, ingreso=ing, margen=round(ing - ct, 2)))
        if o in productoras:                              # K1: su costo de producción pasó a existencias del componente
            objetos[-1].update(tipo="COMPONENTE", transferido=round(sum(float(x_.get("valor") or 0) for x_ in (comp.get("ENTRADAS") or {}).values()
                                                                     if x_["orden"] == o and x_["periodo"] == periodo), 2))
    def tot_per(p):
        t = {e: 0.0 for e in PROD + OPER + FIN}; t["PERDIDA"] = t["OCIO"] = t["INEF"] = 0.0
        for v in por_per[p].values():
            norm, pe, oc, ie = _por_naturaleza(v)
            for e in PROD + OPER + FIN: t[e] += norm.get(e, 0.0)
            t["PERDIDA"] += pe; t["OCIO"] += oc; t["INEF"] += ie
        return {k: round(x, 2) for k, x in t.items()}
    extra = [k for k in ("PERDIDA", "OCIO", "INEF") if k in nats]       # naturalezas que la síntesis suma al costo
    def vta_per(p): return round(sum(ingreso(p, o) for o in por_per[p]), 2)
    serie = []
    for p in [x for x in pers if x <= periodo]:
        t = tot_per(p); ct = round(sum(t[e] for e in inc) + sum(t[k] for k in extra), 2); vt = vta_per(p)
        serie.append(dict(periodo=p, tipo="ACTUAL" if p == periodo else "HISTORICO", ventas=vt, costo_total=ct, margen=round(vt - ct, 2)))
    proy, info = A.proyectar([(x["periodo"], x["ventas"], x["costo_total"]) for x in serie])
    serie += proy
    t = tot_per(periodo); vt = vta_per(periodo)
    from reyna_local import inventarios as INV
    sal18 = _salidas_t18(libro)
    precios = {k: ventas[k] / q for k, q in ventas_q.items() if q and ventas.get(k, 0) > 0}
    if productoras:                                       # K1: la salida de una orden de componente va al kardex del componente, no a PT
        sal18 = {o: v for o, v in sal18.items() if o not in productoras}
    por_inv = {p: {o: v for o, v in x.items() if o not in productoras} for p, x in por_per.items()} if productoras else por_per
    inv = INV.calcular(por_inv, {r["OBJ_NUM"]: r for r in objs if r["OBJ_NUM"] not in productoras}, pro, can, ventas_q, periodo, salidas=sal18, precios=precios,
                       base="VVR" if sintesis == "CONTABLE" else "FISICA", devoluciones=devol) if any(ventas_q.values()) or sal18 else None
    # costo de ventas: salidas del producto terminado (NIC 2). Sin cantidades vendidas se asume vendido lo producido.
    cventas = inv["costo_ventas"] if inv else round(sum(t[e] for e in PROD), 2)
    er = [dict(categoria="OPERACION", concepto="Ventas netas", importe=vt),
          dict(categoria="OPERACION", concepto="Costo de ventas (MD + MOD + CIF de lo vendido)", importe=-cventas),
          dict(categoria="OPERACION", concepto="Gastos de administración", importe=-t["GAD"]),
          dict(categoria="OPERACION", concepto="Gastos de ventas", importe=-t["GVT"]),
          dict(categoria="FINANCIACION", concepto="Gastos financieros", importe=-t["GFI"])]
    perd = _perdidas(libro, periodo, prev)
    corrida = R.correr(h, dict(PER=periodo, EMP=emp), prev)    # una sola corrida del periodo: la usan ocio, trazas y controles
    _, ar_, res_ = corrida
    # revisión R01-4: el ocio de administración, ventas o financieros ya está en su propio gasto; la línea «capacidad ociosa»
    # del estado de resultados lleva solo el ocio de PRODUCCIÓN (el que NIC 2 §13 saca del inventario)
    ocio = [dict(origen=g["origen"], etapa=g["etapa"], criterio=g["criterio"], capacidad_no_usada=float(g["capacidad"] - g["usado"]),
                 capacidad=float(g["capacidad"]), importe=round(float(g["monto"]), 2),
                 importe_produccion=round(float(sum((v for b, v in g["por_elemento"].items() if b in PROD), D(0))), 2)) for g in res_["ocio"]]
    to = round(sum(x["importe_produccion"] for x in ocio), 2)
    if to: er.insert(4, dict(categoria="OPERACION", concepto="Costo de capacidad ociosa (NIC 2 §13)", importe=-to))
    gasto_sin_actividad = 0.0
    for elemento, nombre_gasto in [('CIF','CIF variable'), ('PD','Personal directo'), ('SD','Servicios directos')]:
        monto = round(float(sum((x['monto'] for x in res_.get('gasto_sin_actividad', []) if x['elemento']==elemento), D(0))), 2)
        if monto:
            er.insert(4, dict(categoria='OPERACION', concepto=nombre_gasto+' sin actividad productiva', importe=-monto))
            gasto_sin_actividad += monto
    tp = round(sum(x["importe"] for x in perd), 2)
    if tp: er.insert(4, dict(categoria="OPERACION", concepto="Pérdidas anormales: merma en exceso (NIC 2 §16 a)", importe=-tp))
    detalle_procesos = res_.get("procesos", {})
    perdida_proceso = round(sum(x["resultado"]["perdida_anormal"] for x in detalle_procesos.values()), 2)
    if perdida_proceso: er.insert(4, dict(categoria="OPERACION", concepto="Pérdida anormal de proceso (Horngren cap. 18)", importe=-perdida_proceso))
    rcz = [dict(orden=x["orden"], fraccion=round(x["fraccion"], 6), importe=round(float(sum(x["por_elemento"].values(), D(0))), 2))
           for x in getattr(por_per, "rechazos", ()) if x["periodo"] == periodo]
    tr = round(sum(x["importe"] for x in rcz), 2)
    if tr: er.insert(4, dict(categoria="OPERACION", concepto="Pérdidas anormales: rechazos sin reproceso (falla interna)", importe=-tr))
    ajg = _ajustes_gasto(libro, periodo); ta = round(sum(x["importe"] for x in ajg), 2)
    if ta: er.insert(4, dict(categoria="OPERACION", concepto="Ajustes de compra de material ya consumido (T14.2)", importe=-ta))
    ti = round(t["INEF"], 2)                             # K8 (M31): trabajo sobre el estándar sustentado o con causa registrada
    if ti: er.insert(4, dict(categoria="OPERACION", concepto="Ineficiencia: trabajo sobre el estándar (M31, NIC 2 §16)", importe=-ti))
    r_oper = round(vt - cventas - t["GAD"] - t["GVT"] - tp - tr - to - ta - ti - perdida_proceso - gasto_sin_actividad, 2)
    cobertura_diagnostico = []
    hall = A.diagnostico(series, periodo, cobertura=cobertura_diagnostico)
    rel = A.relevancia({e: t[e] for e in inc})
    esc = A.escenarios(dict(ventas=vt, **t), historia=[(x["periodo"], x["ventas"], x["costo_total"]) for x in serie if x["tipo"] in ("HISTORICO", "ACTUAL")])
    prop = A.propuestas(series, periodo, hall, rel)
    val = prev["VALUACION_PROMEDIO"]; par = dict(PER=periodo, EMP=emp)
    nom = _nombres(libro)
    _, aristas, resumen_reparto = corrida
    acts, ind = [], {}
    for a in aristas:                                   # inductor de cada actividad hacia los objetos (P4C)
        if a["etapa"] in ("P4C", "P4E"): ind[a["origen"]] = (a["criterio"], a["total"])
    for (tipo, clave, conc, v_) in R.calcular(h, par, prev)[0]:
        if tipo == "ACTIVIDAD":
            cri, tot = ind.get(clave, ("", 0))
            acts.append(dict(codigo=clave, nombre=nom.get(clave, clave), costo=round(v_, 2), inductor=nom.get(cri, cri),
                             tasa=round(float(v_) / float(tot), 6) if tot and float(tot) > 1.5 else 0.0))   # con pesos (%) no hay tasa unitaria
    ct = sum(o["costo_total"] for o in objetos); q = sum(o["cantidad"] for o in objetos)
    r = dict(empresa=dict(codigo=emp, nombre=nombre), periodo_actual=periodo, sintesis=sintesis, moneda=moneda,
             kpi=dict(ventas=vt, costo_total=round(ct, 2), margen_operativo=r_oper, rentabilidad=round(r_oper / vt, 4) if vt else 0,
                      costo_unitario_prom=round(ct / q, 4) if q else 0, resultado_antes_impuestos=round(r_oper - t["GFI"], 2)),
             objetos=objetos, actividades=acts, serie=serie, estado_resultados=er, relevancia=rel, hallazgos=hall, cobertura_diagnostico=cobertura_diagnostico, propuestas=prop,
             escenarios=esc, proyeccion_info=info)
    if detalle_procesos:
        r["procesos"] = [dict(orden=o, **v["resultado"], supuestos=v["supuestos"], inv_proceso=v["inv_proceso"],
                              importes_presentacion=cuadre_proceso(v["resultado"])) for o,v in sorted(detalle_procesos.items())]
    if politica_cif:
        r["absorcion_cif_condicionada"] = dict(alcance="P4C_CIF_SELECCIONADO_NO_ASIENTO",
            filas=res_.get("absorcion_cif", []), gastos_directos=res_.get("gasto_sin_actividad", []),
            aristas_gasto=[a for a in aristas if a["nivel"] == "GASTO"], advertencia="Resto de bolsas conserva política histórica; no certifica liquidación integral")
    r["perdidas"] = perd; r["rechazos"] = rcz; r["capacidad_ociosa"] = ocio; r["ajustes_compra"] = ajg
    if inv:
        for o,v in detalle_procesos.items():
            if v["resultado"]["costo_final"] > 0:
                inv["en_proceso"].append(dict(orden=o, producto=pro.get(o,o), costo_acumulado=round(v["resultado"]["costo_final"],2)))
        inv["total_proceso"] = round(sum(x["costo_acumulado"] for x in inv["en_proceso"]),2)
        r["inventarios"] = inv
    fr = {x["orden"]: x["fraccion"] for x in getattr(por_per, "rechazos", ()) if x["periodo"] == periodo}
    r["trazas"] = _trazas(h, par, prev, objetos, list(inc) + sorted({k for v in por_per[periodo].values() for k in v
                                                              if "|" in k and R.separar(k)[0] in inc and (R.separar(k)[1] in nats or R.separar(k)[0] not in PROD)}), nom, fr,
                          corrida=corrida) \
        if sintesis != "ESTIMADO" else []
    r["kardex"] = _kardex(libro, val, periodo, nom, {x["linea"]: x["valor"] for x in (comp.get("ENTRADAS") or {}).values() if x.get("valor") is not None})
    if comp:                                             # K1: órdenes de componente, consumos abiertos y existencias
        from reyna_local import niveles as NIV
        r["componentes"] = NIV.publicar(prev, periodo, corrida, r["kardex"], nom, {x["OBJ_NUM"]: x for x in objs}, h, emp)
    if resumen_reparto.get("estandar"):                  # K8: estándar, ineficiencia e identidad por actividad
        from reyna_local import niveles as NIV
        r["estandar"] = dict(ordenes=NIV.estandar(corrida), identidad=NIV.identidad_estandar(corrida))
    r["modelo"] = _modelo(libro)
    if resumen_reparto.get("reciproco"): r["reciproco"] = resumen_reparto["reciproco"]     # C38-11 (E46): recíproco publicado
    rc_ = set(comp.get("RECURSOS") or ())
    r["control"] = _control(aristas, r, nom, _registrado(libro, periodo, emp, rc_), rc_)
    r["datos_libro"] = _datos_libro(libro, periodo, nom)
    from reyna_local import normal as N
    cn = N.costeo_normal(por_per, periodo, libro, P, emp)
    if cn: r["costeo_normal"] = cn
    r["variaciones"] = N.variaciones_material(r["kardex"], periodo, libro, P, val)
    _propuesta_por_causa(r["propuestas"], r["variaciones"], pro)
    if est:
        r["estimacion"] = {k: dict(cu_total=round(v["cu_total"], 4), p05=round(v["p05"], 4), p95=round(v["p95"], 4), metodo=v["metodo"],
                                   mase=None if v["mase"] in (None, math.inf) else round(v["mase"], 3)) for k, v in est.items()}
    if sintesis == "REAL":                               # panel Decidir (sección H): estructura de costos para decidir
        from reyna_local import decidir as DEC
        t_ = P.leer(libro, ["RECURSO", "TIPO_RECURSO"]); ele_ = {str(x["TRE_COD"]): str(x.get("TRE_ELE") or "") for x in t_.get("TIPO_RECURSO", [])}
        r["decidir"] = DEC.panel(r, [dict(x, elemento=ele_.get(str(x.get("REC_TRE")), "")) for x in t_.get("RECURSO", [])])
    from reyna_local import variable as CV
    r['costeo_variable'], r['propuestas'] = CV.analizar_libro(libro, r, h, par, prev, por_per, est, inc, nats)
    if comp and sintesis == "REAL":
        from reyna_local import costos_componentes
        r["costos_relevantes"] = costos_componentes.publicar(libro, r, h, par, prev, corrida)
    from reyna_local import estrategico as E
    r['estrategico'] = E.desde_libro(r, libro)
    try:                                                   # R1: ficha de fundamento (solo lectura; no cambia costos)
        from reyna_local import fundamento as FUN
        r['fundamento'] = FUN.construir(libro, h, emp, periodo, prev, r)
    except Exception as e:
        r['fundamento'] = dict(error=str(e), actividades=[], materiales=[])
    if "costos_relevantes" in r:
        from reyna_local import c39
        r["planeamiento"] = c39.publicar(libro,r,prev,h=h)
        from .contrato import validar
        from . import estadistica_componentes
        r["variantes"], r["inductores_propuestos"] = estadistica_componentes.publicar(libro,h,emp,periodo,prev,r)
        errores = validar(r)
        if errores: raise ValueError("; ".join(errores))
    elif sintesis == "REAL":
        from .medicion_local_dt import actual as contexto_medicion_local
        if contexto_medicion_local() is not None:
            from . import estadistica_componentes
            r["variantes"], r["inductores_propuestos"] = estadistica_componentes.publicar(libro,h,emp,periodo,prev,r)
    from reyna_local.aprendizaje import aplicar as aplicar_aprendizaje
    r = aplicar_aprendizaje(r, libro, series, pro, h, par, prev, por_per, est, inc, nats)
    A.adjuntar_evidencia_diagnostico(r["hallazgos"], r.get("variaciones", []), pro, r.get("trazas", []))
    return r


ELEMENTO_NOMBRE = {"MD": "Material directo", "PD": "Mano de obra directa", "SD": "Servicios directos", "CIF": "Costos indirectos de fabricación",
                   "GAD": "Gastos de administración", "GVT": "Gastos de ventas", "GFI": "Gastos financieros"}
ETAPA_NOMBRE = {"P1": "Material directo por kardex", "P2": "Mano de obra a actividades", "P3": "Servicios directos",
                "P4A": "Recursos indirectos a centros y actividades", "P4B": "Apoyo a productivos",
                "P4D": "Centros de actividad a actividades", "P4E": "Actividades estratégicas y de apoyo a operativas (escalonado)",
                "P4C": "Actividades a órdenes",
                "OCIO": "Criterio propio del ocio de un origen", "P5": "Administración a órdenes", "P6": "Ventas a órdenes", "P7": "Financieros a órdenes"}


def _nombres(libro):
    """Código → descripción, leídos del libro DBD (recursos, actividades, centros, criterios)."""
    t = P.leer(libro, ["RECURSO", "ACTIVIDAD", "CENTRO", "CRITERIO"]); n = {}
    for r in t.get("RECURSO", []): n[r["REC_COD"]] = r.get("REC_DES") or r["REC_COD"]
    for r in t.get("ACTIVIDAD", []): n[r["ACT_COD"]] = r.get("ACT_DES") or r["ACT_COD"]
    for r in t.get("CENTRO", []): n.setdefault(r["CEN_COD"], f"Centro {r['CEN_COD']} ({r.get('CEN_TIPO') or r.get('CEN_FUN') or ''})")
    for r in t.get("CRITERIO", []): n.setdefault(r["CRI_COD"], r.get("CRI_DES") or r["CRI_COD"])
    return n


def _propuesta_por_causa(propuestas, variaciones, pro):
    """Precio/cantidad son efectos contables frente a la referencia; no prueban causa operacional."""
    vp, vq = {}, {}
    for v in variaciones or []:
        p = pro.get(v["orden"], v["orden"])
        vp[p] = vp.get(p, 0.0) + v["var_precio"]
        vq[p] = vq.get(p, 0.0) + v["var_cantidad"]
    for x in propuestas:
        if x.get("elemento") != "MD":
            continue
        producto = x["producto"]
        p, q = vp.get(producto, 0.0), vq.get(producto, 0.0)
        x["efectos_material_mes"] = {"precio": round(p,2), "cantidad": round(q,2)}
        if p > 0 and p >= q:
            x.update(causa="PRECIO", responsable="Compras", descripcion=f"Material de {producto}: efecto precio desfavorable S/ {p:,.2f}. "
                     "Revisar cotizaciones, flete y condiciones; validar ahorro en pagos antes de decidir.")
        elif q > 0:
            x.update(causa="CANTIDAD", responsable="Producción", descripcion=f"Material de {producto}: efecto cantidad desfavorable S/ {q:,.2f}. "
                     "Verificar receta, consumo, merma y mezcla; no se acredita una causa física.")
        else:
            x["causa"] = "SIN_VARIACION_DEL_MES"
        x["estado_causal"] = "NO_CONFIRMADA"


def _trazas(h, par, prev, objetos, inc, nom, rechazo=None, corrida=None):
    """Ruta del costo (ALG-11): por objeto y elemento, cada tramo recurso → centro/actividad → objeto con su inductor,
    tasa y monto atribuido. Los tramos raíz (desde un recurso) suman exactamente el elemento del objeto.
    K2: el tramo que viene de un componente se abre en los tramos de la orden que lo produjo (traza heredada)."""
    from reyna_local import niveles as NIV
    out = []; corrida = corrida or R.correr(h, par, prev); corridas = {par["PER"]: corrida}
    for o in objetos:
        for e in inc:
            f = (rechazo or {}).get(o["codigo"]) if e in PROD else None
            lineas = NIV.heredar(R.trazar(h, par, prev, "OBJETO", o["codigo"], e, corrida=corrida), prev, h, par["EMP"], par["PER"], corridas)
            # K2-2: redondear los grupos de consumo y, dentro de cada grupo, sus raíces.
            if prev.get("COMPONENTES") and lineas:
                grupos = {}
                for i,l in enumerate(lineas):
                    if l["raiz"]:
                        grupos.setdefault(l.get("via") or "", {})[i] = l["monto_atribuido"]
                bruto = {k: sum(v.values(), D(0)) for k,v in grupos.items()}
                grupos_pub = NIV.mayor_residuo(bruto)
                for grupo, raices in grupos.items():
                    for i,v in NIV.mayor_residuo(raices, grupos_pub[grupo]).items():
                        lineas[i] = dict(lineas[i], monto_atribuido=v)
            for l in lineas:
                if f:
                    k = R.D(repr(f)); out.append(_tramo(o, R.etiqueta(e, "PERDIDA"), l, nom, k)); out.append(_tramo(o, e, l, nom, 1 - k))
                else: out.append(_tramo(o, e, l, nom, 1))
    return out


def _tramo(o, e, l, nom, k):
    return dict(objeto=o["codigo"], elemento=e, etapa=l["etapa"], origen=l["origen"], origen_nombre=nom.get(l["origen"], l["origen"]),
                                destino=l["destino"], destino_nombre=nom.get(l["destino"], l["destino"]), criterio=l["criterio"],
                                criterio_nombre=nom.get(l["criterio"], l["criterio"]), cantidad_destino=float(l["cantidad_destino"]),
                                total_criterio=float(l["total_criterio"]), tasa=round(float(l["tasa"]), 6),
                monto=round(float(l["monto_atribuido"] * k), 2), raiz=bool(l["raiz"]),
                monto_tramo=round(float(l["tasa"] * l["cantidad_destino"]), 2),   # E21: lo que fluye por el tramo completo (todas las órdenes)
                **{x: l[x] for x in ("heredada", "componente", "orden_componente", "periodo_componente", "consumido_en", "via") if x in l})   # K2


def _kardex(libro, val, periodo, nom, entradas_comp=None):
    """Kardex continuo (promedio ponderado, ALG-01) de los materiales; filas del periodo con saldo corrido.
    entradas_comp (K1): {«evento-línea»: valor} de las entradas de producción de componentes, ya costeadas por niveles."""
    cu = {(k[1], k[2]): v for k in val for v in [k[3]]} if val and len(val[0]) == 4 else {}
    # Los libros guardados por formularios anteriores pueden tener AAAAMMDD como texto.
    rows = sorted(P.leer(libro, ["KARDEX"]).get("KARDEX", []),
                  key=lambda r: (int(r["KDX_FEC"]), r["KDX_EVE"], r["KDX_LIN"]))
    saldo, out = {}, []
    for r in rows:
        rec = r["KDX_REC"]; q, v = saldo.get(rec, (0.0, 0.0)); can = float(r["KDX_CAN"] or 0)
        clave = f"{r['KDX_EVE']}-{r['KDX_LIN']}-{r['KDX_ALM']}"
        if can == 0 and r["KDX_VAL"] is not None:
            monto = float(r["KDX_VAL"]) if q > 0 else 0.0; c = 0.0; mov = "AJUSTE DE VALOR"
        elif can >= 0 and r["KDX_VAL"] is not None:
            monto = float(r["KDX_VAL"]); mov = "ENTRADA" if r["KDX_CPB"] != "SALDO" else "SALDO INICIAL"
            if entradas_comp and R._clave(r["KDX_EVE"], r["KDX_LIN"]) in entradas_comp:
                monto = float(entradas_comp[R._clave(r["KDX_EVE"], r["KDX_LIN"])]); mov = "ENTRADA DE PRODUCCIÓN (componente)"
            c = monto / can if can else 0.0
        else:
            monto = -float(cu.get((clave, "MONTO"), 0.0)); c = float(cu.get((clave, "CU"), 0.0))
            mov = "DEVOLUCION" if r["KDX_TRX"] == "T14.1" else "SALIDA"
        q, v = q + can, v + monto; saldo[rec] = (q, v)
        if r["KDX_PER"] == periodo:
            f = str(r["KDX_FEC"]); out.append(dict(evento=R._clave(r["KDX_EVE"], r["KDX_LIN"]), fecha=f"{f[:4]}-{f[4:6]}-{f[6:8]}" if len(f) == 8 else f, material=rec, material_nombre=nom.get(rec, rec), movimiento=mov, comprobante=r["KDX_CPB"],
                            cantidad=can, costo_unitario=round(c, 6), importe=round(monto, 2), saldo_cantidad=round(q, 4), saldo_importe=round(v, 2)))
    return out


def _modelo(libro):
    """El modelo ABC tal como está definido en el libro DBD: es dato, no código (los «N modelos» de cualquier empresa)."""
    t = P.leer(libro, ["RECURSO", "TIPO_RECURSO", "ACTIVIDAD", "CENTRO", "CRITERIO", "REGLA_REPARTO"])
    ele = {r["TRE_COD"]: r.get("TRE_ELE") for r in t.get("TIPO_RECURSO", [])}
    return dict(
        recursos=[dict(codigo=r["REC_COD"], nombre=r.get("REC_DES"), tipo=r.get("REC_TRE"), elemento=ele.get(r.get("REC_TRE")), unidad=r.get("REC_UNI"))
                  for r in t.get("RECURSO", [])],
        actividades=[dict(codigo=r["ACT_COD"], nombre=r.get("ACT_DES"), unidad=r.get("ACT_UNI"),
                          nivel={"E": "Estratégica", "A": "Apoyo"}.get(str(r.get("ACT_NIVEL") or "O").strip().upper(), "Operativa"))
                     for r in t.get("ACTIVIDAD", [])],
        centros=[dict(codigo=r["CEN_COD"], tipo=r.get("CEN_TIPO") or r.get("CEN_FUN"), inductor=r.get("CEN_INDUCTOR")) for r in t.get("CENTRO", [])],
        inductores=[dict(codigo=r["CRI_COD"], nombre=r.get("CRI_DES"), unidad=r.get("CRI_UNI")) for r in t.get("CRITERIO", [])],
        reglas=[dict(etapa=r["RRE_ETAPA"], etapa_nombre=ETAPA_NOMBRE.get(r["RRE_ETAPA"], r["RRE_ETAPA"]), origen=r["RRE_ORIGEN"],
                     inductor=r["RRE_CRIT"], fuente=r.get("RRE_FUENTE")) for r in t.get("REGLA_REPARTO", [])])


def _registrado(libro, periodo, emp, componentes=()):
    """C38-5: lo REGISTRADO en el libro por elemento, calculado sin pasar por el reparto. MD = salidas a órdenes valorizadas
    con un kardex cuyas entradas se valúan desde LINEA (valor_linea), no desde la hoja KARDEX; PD, SD, IND y cualquier otro
    elemento (incluso uno que el motor no reconozca) = Σ valor_linea de las líneas del periodo. No cuentan CAP (va al
    inventario por el kardex) ni PT (productos de salida)."""
    from metodos import valuacion as V
    from reyna_local.flujo import valor_linea, LineaSinValor
    t = P.leer(libro, ["TIPO_RECURSO", "RECURSO", "EVENTO", "LINEA"])
    tre = {x["TRE_COD"]: str(x.get("TRE_ELE") or "").strip().upper() for x in t.get("TIPO_RECURSO", [])}
    ele = {x["REC_COD"]: tre.get(x.get("REC_TRE"), "") for x in t.get("RECURSO", [])}
    lin = {(R._clave(l["LIN_EVE"], 0).split("-")[0], R._clave(l["LIN_NUM"], 0).split("-")[0]): l for l in t.get("LINEA", [])}
    h = P.leer_conceptos(libro, V.CONSUME)
    for k in h.get("(sin MCD) KARDEX", []):              # kardex valuado desde LINEA
        l = lin.get((R._clave(k.get("KDX_EVE"), 0).split("-")[0], R._clave(k.get("KDX_LIN"), 0).split("-")[0]))
        try: q = float(k.get("KDX_CAN") or 0)
        except (TypeError, ValueError): q = 0.0
        if l is not None and q > 0:
            try: k["KDX_VAL"] = float(valor_linea(l, contraste=False))
            except LineaSinValor: pass                   # sin valor en LINEA: lo rechaza validar(); aquí queda el del kardex
    val = {}
    for tipo, clave, conc, v in V.calcular(h, {}, {})[0]:
        if tipo == "SALIDA" and conc == "MONTO": val["-".join(str(clave).split("-")[:2])] = val.get("-".join(str(clave).split("-")[:2]), 0.0) + float(v)
    ev = {R._clave(e["EVE_NUM"], 0).split("-")[0]: e for e in t.get("EVENTO", [])
          if str(e.get("EVE_PER")) == periodo and e.get("EVE_EMP") in (None, "", emp)}
    out = {}
    for l in t.get("LINEA", []):
        e = ev.get(R._clave(l["LIN_EVE"], 0).split("-")[0])
        if not e or l.get("LIN_REC") not in ele: continue
        if l.get("LIN_REC") in componentes: continue     # K1: el componente no es un hecho nuevo; su costo ya está en sus recursos
        crudo = ele[l["LIN_REC"]]; base = R.ELEM.get(crudo, crudo or "SIN ELEMENTO")
        if base in ("CAP", "PT"): continue
        if base == "MD":
            if not e.get("EVE_OBJ"): continue            # entradas al almacén: llegan a las órdenes por sus salidas
            m = val.get(R._clave(l["LIN_EVE"], l["LIN_NUM"]), 0.0)
        else:
            m = float(valor_linea(l, contraste=False))
        out[base] = out.get(base, 0.0) + m
    return out


def _control(aristas, r, nom, registrado=None, componentes=()):
    """Panel de calidad: verificaciones calculadas sobre el propio resultado (no declaraciones)."""
    from reyna_local.contrato import validar
    chk = []
    def add(nombre, esperado, obtenido, tol=0.05, detalle=""):
        dif = round(obtenido - esperado, 2); chk.append(dict(control=nombre, esperado=round(esperado, 2), obtenido=round(obtenido, 2),
                                                               diferencia=dif, ok=abs(dif) <= tol, detalle=detalle))
    # 0. C38-5: registrado en el libro (independiente del reparto) = entrado al reparto, por elemento
    if registrado is not None:
        entrado = {}
        for a in aristas:
            if a["org_tipo"] == "REC" and a["origen"] not in componentes:
                b = R.separar(a.get("org_ele") or a["elemento"])[0]; entrado[b] = entrado.get(b, 0.0) + float(a["monto"])
        for b in sorted(set(registrado) | set(entrado)):
            add(f"Registrado en el libro = entrado al reparto ({dict(ELEMENTO_NOMBRE, IND='Recursos indirectos').get(b, b)})", registrado.get(b, 0.0), entrado.get(b, 0.0),
                detalle="Compara los hechos del libro (LINEA y kardex valuado desde LINEA) con lo que entró a repartirse: "
                        "detecta lo que se pierde a la entrada (elemento no reconocido, línea sin valor, compra a 0).")
    # 1. Conservación: lo que entra como recurso termina íntegro en las órdenes (P1..P7)
    entra = sum(float(a["monto"]) for a in aristas if a["org_tipo"] in ("REC", "IPR"))
    llega = sum(float(a["monto"]) for a in aristas if a["nivel"] in ("OBJ", "GASTO") and a["etapa"] != "K1_PERDIDA")
    sale_int = sum(float(a["monto"]) for a in aristas if a["org_tipo"] not in ("REC", "IPR") and a["etapa"] != "K1_PERDIDA")
    llega_int = sum(float(a["monto"]) for a in aristas if a["nivel"] not in ("OBJ", "GASTO"))
    terminal_gasto = any(a["nivel"] == "GASTO" for a in aristas)
    nombre = "Conservación: recursos = órdenes + gasto directo acreditado" if terminal_gasto else "Conservación del reparto: recursos del periodo = costo llegado a las órdenes (normal + pérdida + ocio)"
    add(nombre, entra, llega,
        detalle="Ningún sol se pierde ni se crea al repartir por etapas (I9).")
    ocio_gen = sum(x["importe"] for x in r.get("capacidad_ociosa") or [])
    ocio_lleg = sum(float(a["monto"]) for a in aristas if a["nivel"] in ("OBJ", "GASTO") and a.get("naturaleza") == "OCIO")
    add("Ocio: conciliación de órdenes y gasto directo" if terminal_gasto else "Ocio: la capacidad no usada llega íntegra a las órdenes con su etiqueta", ocio_gen, ocio_lleg, tol=0.05 * max(1, len(r.get("capacidad_ociosa") or [])))
    add("Centros y actividades quedan en cero (todo lo recibido se reparte)", llega_int, sale_int)
    # 2. Ruta del costo: los tramos raíz explican cada elemento de cada orden
    if r.get("trazas"):
        for o in r["objetos"]:
            raiz = sum(t["monto"] for t in r["trazas"] if t["objeto"] == o["codigo"] and t["raiz"])
            add(f"Ruta del costo explica toda la orden {o['producto']}", o["costo_total"], raiz, tol=0.05 * 7)
    # 3. Kardex: saldo inicial + entradas − salidas = saldo final; nunca negativo
    k = r.get("kardex") or []
    for mat in sorted({x["material"] for x in k}):
        fil = [x for x in k if x["material"] == mat]; ini = fil[0]["saldo_importe"] - fil[0]["importe"]
        add(f"Kardex {nom.get(mat, mat)}: saldo inicial + movimientos = saldo final", ini + sum(x["importe"] for x in fil), fil[-1]["saldo_importe"])
        neg = min(x["saldo_cantidad"] for x in fil)
        chk.append(dict(control=f"Kardex {nom.get(mat, mat)}: sin saldos negativos", esperado=0, obtenido=round(neg, 4), diferencia=0, ok=neg >= -1e-6, detalle=""))
    # 3b. Lo que salió del almacén hacia órdenes = material de las órdenes + merma en exceso (pérdida del periodo)
    if k:
        sal = -sum(x["importe"] for x in k if x["movimiento"] == "SALIDA" and x["material"] not in componentes)
        md = sum(o["md"] for o in r["objetos"]) if r["sintesis"] != "ESTIMADO" else None
        if md is not None:
            if componentes:                              # K1: el MD de los componentes llega abierto al padre y sale de la orden productora
                md -= sum(float(a["monto"]) for a in aristas if a["etapa"] == "P1" and a["org_tipo"] == "REC" and a["origen"] in componentes
                          and a["nivel"] == "OBJ" and a["elemento"] == "MD")
                md += sum(float(a["monto"]) for a in aristas if a["etapa"] == "K1" and a["elemento"] == "MD")
                md += sum(float(a["monto"]) for a in aristas if a["etapa"] == "K1_PERDIDA" and a["org_ele"] == "MD")
                md -= sum(float(a["monto"]) for a in aristas if a["org_tipo"] == "IPR" and a["elemento"] == "MD")
            add("Salidas del kardex = material de las órdenes + merma en exceso", sal,
                md + sum(p["importe"] for p in r.get("perdidas") or [] if p.get("recurso") not in componentes),
                tol=0.05 * max(1, len(k)), detalle="La merma que excede el estándar (COMPONENTE) se separa como pérdida del periodo (NIC 2 §16 a)."
                + (" El material de los componentes cuenta en la orden que los produjo (K1)." if componentes else ""))
    if componentes and r["sintesis"] == "REAL":          # K1: recursos = órdenes + lo que entró a existencias de componentes − lo consumido de ellas
        raw = sum(float(a["monto"]) for a in aristas if a["org_tipo"] == "REC" and a["origen"] not in componentes)
        cons = sum(float(a["monto"]) for a in aristas if a["org_tipo"] == "REC" and a["origen"] in componentes)
        k1 = sum(float(a["monto"]) for a in aristas if a["etapa"] == "K1")
        add("Componentes (K1): recursos del periodo = costo de las órdenes + entrada a existencias de componentes − consumo de componentes",
            raw + sum(float(a["monto"]) for a in aristas if a["org_tipo"] == "IPR"), sum(o["costo_total"] for o in r["objetos"]) + k1 - cons, tol=0.05 * max(1, len(r["objetos"])),
            detalle="La orden del componente se costea completa; su costo de producción entra a existencias y el padre lo consume del kardex.")
    for g in (r.get("estandar") or {}).get("identidad") or []:   # K8 · M31
        add(f"Estándar (K8) {nom.get(g['origen'], g['origen'])}: tasa × capacidad = producto + ineficiencia + ocio", g["tasa_x_capacidad"],
            g["producto"] + g["ineficiencia"] + g["ocio"], detalle="M31: el inductor mide trabajo efectivo; lo que pasa del estándar es ineficiencia.")
    # 4. Inductores en % deben sumar 100 %
    tot = {}
    for a in aristas:
        if a["etapa"] in ("P4A", "P4B", "P4D", "P4E", "P4C"): tot[(a["origen"], a["criterio"])] = float(a["total"])
    for (org, cri), v in sorted(tot.items()):
        if 0.5 < v < 1.5 and abs(v - 1) > 0.0005:
            chk.append(dict(control=f"{nom.get(cri, cri)} (recurso «{nom.get(org, org)}») suma {v * 100:.0f} %, no 100 %", esperado=1, obtenido=v,
                            diferencia=round(v - 1, 4), ok=False,
                            detalle="Deficiencia del dato fuente. El sistema reparte en proporción (Σ medidas) y conserva el costo; "
                                    "un reparto por porcentaje directo habría perdido o creado dinero."))
    # 5. Reglas de la síntesis
    if r["sintesis"] == "CONTABLE":
        fin = sum(o["financiero"] + o["admin"] + o["gasto_venta"] for o in r["objetos"])
        add("CONTABLE: el inventario no incluye administración, ventas ni financieros (NIC 2 §16)", 0, fin)
    add("Contrato de resultados válido (errores encontrados)", 0, len(validar({**r, "control": []})), tol=0)
    return chk


def _datos_libro(libro, periodo, nom):
    """DBD p. 24: todo dato guardado debe verse en alguna interfaz. Tablas del libro del periodo que no tienen otra pantalla."""
    t = P.leer(libro, ["VENTA", "MEDIDA", "CENTRO", "CLIENTE", "OBJETO"])
    return dict(
        ventas=[dict(producto=v.get("VTA_REC"), cliente=v.get("VTA_CLI"), canal=v.get("VTA_CANAL"), cantidad=v.get("VTA_CAN"),
                     ingreso=v.get("VTA_ING")) for v in t.get("VENTA", []) if str(v.get("VTA_PER")) == periodo],
        medidas=[dict(inductor=m.get("MED_CRIT"), inductor_nombre=nom.get(m.get("MED_CRIT"), m.get("MED_CRIT")), nivel=m.get("MED_NIVEL"),
                      destino=m.get("MED_DEST"), destino_nombre=nom.get(m.get("MED_DEST"), m.get("MED_DEST")), cantidad=m.get("MED_CAN"))
                 for m in t.get("MEDIDA", []) if str(m.get("MED_PER")) == periodo],
        ordenes=[dict(orden=o.get("OBJ_NUM"), producto=o.get("OBJ_PRO"), cantidad=o.get("OBJ_CAN"), estado=o.get("OBJ_EST"))
                 for o in t.get("OBJETO", [])][:1000],
        centros=[dict(codigo=c.get("CEN_COD"), tipo=c.get("CEN_TIPO") or c.get("CEN_FUN"), inductor=c.get("CEN_INDUCTOR")) for c in t.get("CENTRO", [])],
        clientes=[dict(codigo=c.get("CLI_COD"), nombre=c.get("CLI_NOM"), canal=c.get("CLI_CANAL"), region=c.get("CLI_REGION")) for c in t.get("CLIENTE", [])])


def _perdidas(libro, periodo, prev=None):
    """Merma en exceso del estándar (COMPONENTE: estándar × unidades × (1 + merma normal)) que el motor operativo separó al
    registrar el consumo: es gasto del periodo, nunca costo del producto (NIC 2 §16 a), en REAL y en CONTABLE."""
    prev = prev if prev is not None else previos(libro); val = {}
    for t, k, c, v in prev["VALUACION_PROMEDIO"]:
        if c == "MONTO": val["-".join(str(k).split("-")[:2])] = float(v)
    t = P.leer(libro, ["EVENTO", "LINEA"]); ev = {R._clave(e["EVE_NUM"], 0).split("-")[0]: e for e in t.get("EVENTO", [])}
    out = []
    for l in t.get("LINEA", []):
        k = R._clave(l["LIN_EVE"], l["LIN_NUM"]); x = prev["EXCESO"].get(k)
        e = ev.get(k.split("-")[0])
        if not x or not e or str(e.get("EVE_PER")) != periodo: continue
        q = float(l.get("LIN_CAN") or 0); v = val.get(k)
        if v is None: v = float(l.get("LIN_MTO") or 0)
        out.append(dict(orden=e.get("EVE_OBJ"), recurso=l["LIN_REC"], cantidad_exceso=x, cantidad_total=q,
                        importe=round(v * x / q, 2) if q else 0.0, evento=k))
    return out


def _salidas_t18(libro):
    """Productos de salida de cada orden (T18: resultado del objeto). Varias salidas = coproductos (D-9)."""
    t = P.leer(libro, ["EVENTO", "LINEA"]); ev = {}
    for e in t.get("EVENTO", []):
        if str(e.get("EVE_TRX")) == "T18" and e.get("EVE_OBJ"): ev[R._clave(e["EVE_NUM"], 0).split("-")[0]] = e["EVE_OBJ"]
    out = {}
    for l in t.get("LINEA", []):
        o = ev.get(R._clave(l["LIN_EVE"], 0).split("-")[0])
        if o and l.get("LIN_REC"):
            d = dict(out.get(o, [])); d[str(l["LIN_REC"])] = d.get(str(l["LIN_REC"]), 0.0) + float(l.get("LIN_CAN") or 0); out[o] = list(d.items())
    return out


def _ajustes_gasto(libro, periodo):
    from openpyxl import load_workbook
    wb = load_workbook(libro, read_only=True)
    try:
        if "_AJUSTES_GASTO" not in wb.sheetnames: return []
        f = list(wb["_AJUSTES_GASTO"].iter_rows(values_only=True))
    finally:
        wb.close()
    return [dict(zip(f[0], x)) for x in f[1:] if x and x[0] == periodo]

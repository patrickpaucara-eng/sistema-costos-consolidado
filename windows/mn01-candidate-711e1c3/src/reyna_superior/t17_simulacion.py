"""T17 — Simulación estocástica conjunta sobre el ABC granular (MN01).

Cada trayectoria conserva la identidad, el universo físico, las vigencias y los compromisos sellados; solo se
perturban las variables con incertidumbre EVIDENCIADA (series de T16 con errores fuera de muestra suficientes).
Dependencia: remuestreo CONJUNTO de vectores de error alineados por el mismo origen calendario (bloques sobre el
horizonte), así se preserva la dependencia entre productos y entre horizontes sin inventar correlaciones ni
distribuciones. Errores multiplicativos en series positivas (prediccion_ex_ante.py nativo); una muestra imposible
en el dominio ⇒ abstención, no recorte.

Cada trayectoria recorre T16/T13: plan → requerimiento físico por objeto → carga conjunta → bloques/tramos/contratos
C(X) → tasas por periodo → reparto ABC → conciliación (por trayectoria). Control determinístico (incertidumbre
desactivada) = T16 al céntimo. Percentiles de totales sobre trayectorias reales (no se suman percentiles marginales);
trayectorias representativas coherentes. Base vs alternativa con los mismos shocks (números aleatorios comunes).
Ingresos solo con precios de venta declarados. Nada escribe REAL; la recomendación no es autorización.
"""
from __future__ import annotations

import copy
import random
from fractions import Fraction

from .nucleo.fechas import fecha, indice_mes, periodo_de, sumar_meses, periodo
from .nucleo.numeros import ErrorValidacion, a_json, codigo, num, salida, texto, centimos
from .nucleo.servidor import Ruta
from . import t13_abc as T13
from . import t16_prediccion as T16

VERSION = "T17-2.2.0"
N_DEF, N_MAX, BLOQUE_DEF = 200, 2000, 3


def _cuantil(xs, q):
    """Cuantil tipo 7 exacto sobre racionales (interpolación lineal)."""
    s = sorted(xs)
    h = Fraction(len(s) - 1) * Fraction(q)
    lo = int(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])


def _resumen(xs):
    if not xs:
        return None
    return {"n": len(xs), "P05": _cuantil(xs, "0.05"), "P50": _cuantil(xs, "0.5"), "P95": _cuantil(xs, "0.95"),
            "media": sum(xs, Fraction(0)) / len(xs), "min": min(xs), "max": max(xs)}


# =============================================================================== errores alineados por origen
def errores_por_clave(s, periodos):
    """Factores de error del modelo elegido en T16, por origen calendario (mes del último dato conocido)."""
    if s["estado"] != "ESTIMABLE":
        return {"simulable": False, "motivo": f"serie {s['estado']}: {s.get('motivo') or 'sin selección con respaldo'}"}
    ev = s["_eval"]
    E = T16.errores_alineados(ev["y"], ev["S"], s["modelo"], ev["dominio"], ev["x_hist"], ev["x_fut"])
    ini = indice_mes(ev["ultimo"]) - len(ev["y"]) + 1
    pasos = {p: indice_mes(p) - indice_mes(ev["ultimo"]) for p in periodos}
    mult = ev["dominio"] != "REAL" and all(pr > 0 for hs in E.values() for (_, pr) in hs.values())
    por = {}
    for o, hs in E.items():
        if all(h in hs for h in pasos.values()):
            por[ini + o - 1] = {p: (Fraction(str(hs[h][0])) / Fraction(str(hs[h][1])) if mult
                                    else Fraction(str(hs[h][0])) - Fraction(str(hs[h][1]))) for p, h in pasos.items()}
    if len(por) < T16.MIN_ERRORES:
        return {"simulable": False, "motivo": f"{len(por)} < {T16.MIN_ERRORES} vectores de error completos para el horizonte"}
    return {"simulable": True, "tipo": "MULTIPLICATIVO" if mult else "ADITIVO", "por_clave": por, "modelo": s["modelo"],
            "dominio": ev["dominio"]}


def _valores(series, errs, claves_por_p, neutro=False):
    """Valores de cada serie en la trayectoria: punto T16 ⊗ error del origen elegido para el bloque del periodo."""
    out, imposibles = {}, []
    for cod, e in errs.items():
        if not e["simulable"]:
            continue
        s = series[cod]
        out[cod] = {}
        for p, pt in s["puntos"].items():
            if pt is None:
                continue
            if neutro:
                out[cod][p] = pt              # control: el punto T16 exacto
                continue
            f = e["por_clave"][claves_por_p[cod][p]][p]
            v = pt * f if e["tipo"] == "MULTIPLICATIVO" else pt + f
            if e["dominio"] != "REAL" and v < 0:
                imposibles.append(f"{cod} {p}: {salida(v)} < 0")
            out[cod][p] = T16._q(float(v), s.get("redondeo"))
    return out, imposibles


# =============================================================================== una trayectoria
def _metricas(proy, spec, periodos):
    per = {}
    tot, completo, restr, concilia = Fraction(0), True, [], True
    ventas, produccion, objetos, bloques = {}, {}, {}, {}
    for x in proy["periodos"]:
        p = x["periodo"]
        abc = x.get("abc") or {}
        c = abc.get("conciliacion")
        if x["estado"] == "NO_ESTIMABLE" or c is None:
            completo = False
            mot = "; ".join(x.get("motivos") or abc.get("motivos") or [])
            if "INFACTIBLE" in mot:
                restr.append(f"{p}: {mot}")
            per[p] = {"estado": "NO_ESTIMABLE", "motivo": mot}
            continue
        if x["estado"] != "ESTIMABLE":
            completo = False
        concilia = concilia and c["cuadra_exacto"] and c["publicado"]["cuadra_al_centimo"]
        tot += c["origen"]
        for o, d in (x.get("plan") or {}).items():
            if d and d.get("ventas") is not None:
                ventas.setdefault(o, {})[p] = d["ventas"]
        for o, d in x["fisico"]["objetos"].items():
            produccion.setdefault(o, {})[p] = d["buenas"]
        for o in abc.get("objetos") or []:
            if o.get("costo") is not None:
                objetos[o["obj"]] = objetos.get(o["obj"], Fraction(0)) + o["costo"]
        for r, l in (x.get("leyes") or {}).items():
            if l.get("bloques") is not None:
                bloques.setdefault(r, {})[p] = l["bloques"]
            if l.get("estado") == "INFACTIBLE":
                restr.append(f"{p}: {r} {l.get('motivo')}")
        per[p] = {"estado": x["estado"], "origen": c["origen"], "ocioso": c["ocioso"], "no_asignado": c["no_asignado"]}
    pv = spec.get("precios_venta") or {}
    ingresos = None
    if pv and ventas and all(o in pv for o in ventas):
        try:
            ingresos = sum((v * num(pv[o][p], f"precios_venta.{o}.{p}", 0) for o, s in ventas.items() for p, v in s.items()), Fraction(0))
        except (KeyError, TypeError):
            ingresos = None
    costo = tot if completo else None
    return {"costo_total": costo, "costo_parcial": tot, "completo": completo, "restricciones": restr, "concilia": concilia,
            "ingresos": ingresos, "margen": (ingresos - costo) if (ingresos is not None and costo is not None) else None,
            "objetos": objetos, "bloques": bloques, "ventas": ventas, "produccion": produccion, "periodos": per}


def simular(alm, emp, b, corte):
    sim = b.get("simulacion") or {}
    n = int(num(sim.get("n", N_DEF), "simulacion.n", 1, N_MAX))
    semilla = int(num(sim.get("semilla"), "simulacion.semilla", 0))
    L = int(num(sim.get("bloque", BLOQUE_DEF), "simulacion.bloque", 1, T16.H_MAX))
    con_inc = sim.get("incertidumbre", True) is not False
    indep = sim.get("independencia_declarada")
    if indep is not None:
        indep = texto(indep.get("fuente") if isinstance(indep, dict) else None, "simulacion.independencia_declarada.fuente", 200)
    mcod = codigo(b.get("modelo"), "modelo")
    fm = T13.cargar(alm, emp, mcod)
    esc = codigo(b.get("escenario", "BASE"), "escenario")
    desde = periodo(b["desde"], "desde") if b.get("desde") else sumar_meses(periodo_de(corte), 1)
    if indice_mes(desde) <= indice_mes(periodo_de(corte)):
        raise ErrorValidacion("HORIZONTE_INVALIDO", "desde debe ser posterior al mes del corte (sin fuga temporal)")
    H = int(num(b.get("horizonte", T16.H_MAX), "horizonte", 1, T16.H_MAX))
    periodos = [sumar_meses(desde, i) for i in range(H)]
    pron = T16.pronosticos_de(alm, emp, b, corte, periodos)
    series, por_rol = pron
    # control determinístico = T16 (misma especificación, mismos pronósticos)
    t16 = T16.prediccion_fisica(alm, emp, b, corte, pron=pron)
    m, _ = T16.aplicar_inductores(fm["datos"], T16.inductores_activos(alm, emp, mcod))
    cache = {}
    alt_spec = None
    if b.get("alternativa") is not None:
        aj = (b["alternativa"] or {}).get("ajustes_ventas") or {}
        alt_spec = dict(b, ajustes_ventas=aj)
        if b["alternativa"].get("precios_venta"):
            alt_spec["precios_venta"] = b["alternativa"]["precios_venta"]

    def correr(spec, valores):
        return _metricas(T16.proyectar(alm, emp, m, spec, corte, periodos, esc, series, por_rol, valores, b.get("montos"), cache),
                         spec, periodos)
    errs = {cod: (errores_por_clave(s, periodos) if con_inc else {"simulable": False, "motivo": "incertidumbre desactivada"})
            for cod, s in series.items()}
    simulables = sorted(c for c, e in errs.items() if e["simulable"])
    comunes = None
    estado_sto, motivo_sto = "ESTOCASTICO", None
    if not simulables:
        estado_sto, motivo_sto = "DETERMINISTICO", "ninguna variable con incertidumbre evidenciada: trayectorias idénticas al control"
    elif indep is None:
        comunes = sorted(set.intersection(*[set(errs[c]["por_clave"]) for c in simulables]))
        if len(comunes) < T16.MIN_ERRORES:
            estado_sto = "ABSTENCION"
            motivo_sto = (f"{len(comunes)} orígenes comunes < {T16.MIN_ERRORES}: no se puede preservar la dependencia conjunta "
                          "y no se declara independencia")
    ctrl_v, _ = _valores(series, errs, {}, neutro=True)
    control = correr(b, ctrl_v)
    control_alt = correr(alt_spec, ctrl_v) if alt_spec else None
    igual_t16 = control["costo_parcial"] == (t16["costo_total_parcial"]) and all(
        control["periodos"].get(x["periodo"], {}).get("origen") == ((x.get("abc") or {}).get("conciliacion") or {}).get("origen")
        for x in t16["proyeccion"]["periodos"])
    if estado_sto == "ABSTENCION":
        return {"version": VERSION, "emp": emp, "modelo": mcod, "corte": corte.isoformat(), "periodos": periodos, "estado": "ABSTENCION",
                "motivo": motivo_sto, "control": control, "control_igual_T16": igual_t16, "series": _info_series(series, errs)}
    rng = random.Random(semilla)
    bloques_h = [periodos[i:i + L] for i in range(0, len(periodos), L)]
    tray, imposibles = [], []
    for k in range(n):
        if estado_sto == "DETERMINISTICO":
            claves, valores = {}, ctrl_v
        else:
            claves = {}
            if indep is None:
                elegidas = [rng.choice(comunes) for _ in bloques_h]
                for c in simulables:
                    claves[c] = {p: elegidas[i] for i, bl in enumerate(bloques_h) for p in bl}
            else:
                for c in simulables:
                    ks = sorted(errs[c]["por_clave"])
                    claves[c] = {p: kk for bl in bloques_h for kk in [rng.choice(ks)] for p in bl}
            valores, imp = _valores(series, errs, claves)
            if imp:
                imposibles.append({"trayectoria": k, "muestras": imp})
                tray.append({"k": k, "imposible": True})
                continue
        r = correr(b, valores)
        t = {"k": k, "claves": {c: sorted(set(v.values())) for c, v in claves.items()}, "valores": valores, "base": r}
        if alt_spec:
            ra = correr(alt_spec, valores)          # mismos shocks: números aleatorios comunes
            t["alt"] = ra
            t["delta_costo"] = (ra["costo_total"] - r["costo_total"]) if (ra["costo_total"] is not None and r["costo_total"] is not None) else None
            t["delta_ingresos"] = (ra["ingresos"] - r["ingresos"]) if (ra["ingresos"] is not None and r["ingresos"] is not None) else None
            t["delta_margen"] = (t["delta_ingresos"] - t["delta_costo"]) if (t["delta_ingresos"] is not None and t["delta_costo"] is not None) else None
        tray.append(t)
    if imposibles:
        return {"version": VERSION, "emp": emp, "modelo": mcod, "corte": corte.isoformat(), "periodos": periodos, "estado": "ABSTENCION",
                "motivo": f"{len(imposibles)} trayectorias con muestras imposibles en el dominio: el modelo de error no es válido "
                          "(se conservan y se abstiene; no se recortan)", "imposibles": imposibles[:20], "control": control,
                "control_igual_T16": igual_t16, "series": _info_series(series, errs)}
    return _agregar(emp, mcod, fm, corte, periodos, n, semilla, L, estado_sto, motivo_sto, indep, series, errs, control, control_alt,
                    igual_t16, tray, t16, b)


def _info_series(series, errs):
    return {c: {"modelo": s.get("modelo"), "estado": s["estado"], "simulable": errs[c]["simulable"], "motivo": errs[c].get("motivo"),
                "tipo_error": errs[c].get("tipo"), "vectores_error": len(errs[c].get("por_clave") or {}),
                "cobertura_anidada_T16": ((s.get("seleccion") or {}).get("cobertura_anidada"))} for c, s in series.items()}


def _agregar(emp, mcod, fm, corte, periodos, n, semilla, L, estado, motivo, indep, series, errs, control, control_alt, igual_t16,
             tray, t16, b):
    ok = [t for t in tray if t["base"]["costo_total"] is not None]
    costos = [t["base"]["costo_total"] for t in ok]
    res = {"costo_total": _resumen(costos)}
    ing = [t["base"]["ingresos"] for t in tray if t["base"]["ingresos"] is not None]
    res["ingresos"] = _resumen(ing) if ing else {"estado": "NO_ESTIMABLE", "motivo": "sin precios de venta declarados: no se inventan ingresos"}
    mg = [t["base"]["margen"] for t in tray if t["base"]["margen"] is not None]
    res["margen"] = _resumen(mg) if mg else None
    res["probabilidad_perdida"] = (Fraction(sum(1 for v in mg if v < 0), len(mg))) if mg else None
    res["probabilidad_restriccion"] = Fraction(sum(1 for t in tray if t["base"]["restricciones"]), len(tray))
    res["probabilidad_no_estimable"] = Fraction(sum(1 for t in tray if not t["base"]["completo"]), len(tray))
    # por objeto (marginales) y prueba de no aditividad de percentiles
    objs = sorted({o for t in ok for o in t["base"]["objetos"]})
    por_obj = {o: _resumen([t["base"]["objetos"].get(o, Fraction(0)) for t in ok]) for o in objs}
    asign = [sum(t["base"]["objetos"].values(), Fraction(0)) for t in ok]
    p95_asign = _cuantil(asign, "0.95") if asign else None
    res["por_objeto"] = por_obj
    res["no_aditividad"] = {"suma_P95_por_objeto": sum((v["P95"] for v in por_obj.values()), Fraction(0)) if por_obj else None,
                            "P95_del_total_asignado": p95_asign,
                            "nota": "los percentiles no se suman: el P95 del total se calcula sobre trayectorias completas"}
    # bloques: probabilidad de superar los bloques del control
    pb = {}
    for r, s in control["bloques"].items():
        for p, b0 in s.items():
            pb.setdefault(r, {})[p] = Fraction(sum(1 for t in ok if t["base"]["bloques"].get(r, {}).get(p, b0) > b0), len(ok)) if ok else None
    res["probabilidad_bloque_adicional"] = pb
    # trayectorias representativas reales (no percentiles sumados)
    rep = {}
    if costos:
        for et in ("P05", "P50", "P95"):
            obj = res["costo_total"][et]
            t = min(ok, key=lambda t: (abs(t["base"]["costo_total"] - obj), t["k"]))
            rep[et] = {"k": t["k"], "claves": t["claves"], "valores": t["valores"], "costo_total": t["base"]["costo_total"],
                       "periodos": t["base"]["periodos"], "objetos": t["base"]["objetos"], "ventas": t["base"]["ventas"],
                       "produccion": t["base"]["produccion"], "bloques": t["base"]["bloques"]}
    out = {"version": VERSION, "emp": emp, "modelo": mcod, "version_modelo": fm["ver"], "huella_modelo": fm["huella"],
           "corte": corte.isoformat(), "periodos": periodos, "escenario": b.get("escenario", "BASE"), "estado": estado, "motivo": motivo,
           "metodo": {"n": n, "semilla": semilla, "bloque_horizonte": L,
                      "dependencia": "independencia declarada: " + indep if indep else
                      "remuestreo conjunto de vectores de error alineados por origen calendario (dependencia empírica entre series y horizontes)",
                      "errores": "fuera de muestra del modelo elegido en T16; multiplicativos en series positivas",
                      "trayectorias_distintas": len({tuple(sorted((c, tuple(v)) for c, v in t["claves"].items())) for t in tray if "claves" in t})},
           "series": _info_series(series, errs),
           "control": {"costo_total": control["costo_total"], "costo_parcial": control["costo_parcial"], "objetos": control["objetos"],
                       "bloques": control["bloques"], "periodos": control["periodos"], "ingresos": control["ingresos"], "margen": control["margen"]},
           "control_igual_T16": igual_t16, "conciliacion_por_trayectoria": {"n": len(tray), "concilian": sum(1 for t in tray if t["base"]["concilia"])},
           "resultados": res, "representativas": rep,
           "limites": [f"soporte empírico: {min((len(e.get('por_clave') or {}) for e in errs.values() if e['simulable']), default=0)} orígenes por serie; "
                       "P05/P95 no extrapolan más allá de los errores observados",
                       "variables sin evidencia (respaldo/NO_ESTIMABLE) permanecen determinísticas y se informan",
                       "escenario declarado del ambiente (T01) no es una distribución calibrada"],
           "trayectorias": [{"k": t["k"], "claves": t.get("claves"), "costo_total": t["base"]["costo_total"], "ingresos": t["base"]["ingresos"],
                             "produccion": t["base"]["produccion"], "delta_costo": t.get("delta_costo"), "delta_margen": t.get("delta_margen"),
                             "restricciones": t["base"]["restricciones"]} for t in tray],
           "autoridad": "Simulación, no autorización; nada escribe REAL."}
    if control_alt is not None:
        dc = [t["delta_costo"] for t in tray if t.get("delta_costo") is not None]
        dm = [t["delta_margen"] for t in tray if t.get("delta_margen") is not None]
        out["comparacion"] = {
            "metodo": "base y alternativa con los mismos shocks en cada trayectoria (números aleatorios comunes)",
            "ajustes_ventas": (b.get("alternativa") or {}).get("ajustes_ventas"),
            "control": {"delta_costo": (control_alt["costo_total"] - control["costo_total"]) if (control_alt["costo_total"] is not None and control["costo_total"] is not None) else None,
                        "delta_ingresos": (control_alt["ingresos"] - control["ingresos"]) if (control_alt["ingresos"] is not None and control["ingresos"] is not None) else None},
            "delta_costo": _resumen(dc), "delta_margen": _resumen(dm) if dm else {"estado": "NO_ESTIMABLE", "motivo": "sin precios de venta declarados"},
            "probabilidad_delta_margen_negativo": Fraction(sum(1 for v in dm if v < 0), len(dm)) if dm else None,
            "probabilidad_bloque_por_decision": {r: {p: Fraction(sum(1 for t in tray if t.get("alt") and t["alt"]["bloques"].get(r, {}).get(p, 0) >
                                                                   t["base"]["bloques"].get(r, {}).get(p, 0)), len(tray)) for p in periodos}
                                                 for r in control["bloques"]}}
        c = out["comparacion"]["control"]
        if c["delta_ingresos"] is not None and c["delta_costo"] is not None:
            c["delta_margen"] = c["delta_ingresos"] - c["delta_costo"]
    return out


# =============================================================================== adaptador de riesgo para T12
def _riesgo_t12(alm, emp, rs, alternativas, periodos, corte, esc):
    """Δresultado de cada alternativa T11/T12 sobre las trayectorias de producción de una simulación T17 sellada,
    con NO_INTERVENIR y la alternativa evaluados sobre la MISMA trayectoria (shocks comunes)."""
    from . import t12_impacto as T12
    from . import t02_perfil as T02
    s = alm.leer_sello(rs.get("sello") or "")
    if s is None or s["tipo"] != "SIMULACION_T17" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "simulación T17 sellada inexistente para la empresa", campo="riesgo")
    c = s["contenido"]
    if c["corte"] != corte.isoformat():
        raise ErrorValidacion("FUTUROS_NO_COMPARABLES", f"simulación con corte {c['corte']} ≠ {corte.isoformat()}", campo="riesgo")
    if c.get("estado") not in ("ESTOCASTICO", "DETERMINISTICO"):
        return {"tipo": "TRAYECTORIA_T17", "estado": "ABSTENCION", "motivo": c.get("motivo")}
    faltan = [p for p in periodos if p not in c["periodos"]]
    if faltan:
        raise ErrorValidacion("FUERA_DE_HORIZONTE", f"{faltan} fuera del horizonte simulado", campo="riesgo")
    maxk = int(num(rs.get("max_trayectorias", 40), "riesgo.max_trayectorias", 1, 400))
    mapa = rs.get("objetos") or {}
    ctx = rs.get("_contexto") or {}
    base_m = T02.cargar_modelo(alm, emp)
    trs = [t for t in c["trayectorias"] if t.get("produccion")][:maxk]
    out = {"tipo": "TRAYECTORIA_T17", "estado": "CALCULADO", "simulacion": s["huella"], "n_trayectorias": len(trs),
           "metodo": "cada trayectoria de producción T17 reemplaza la demanda física del perfil T02; NO_INTERVENIR y la alternativa "
                     "se evalúan con T12 sobre la misma trayectoria", "alternativas": {}}
    # la dispersión solo cubre las variables con evidencia: las demás quedan fijas en su punto T16 y se declaran,
    # para que P05 = P95 no se lea como certeza
    fijas = [{"serie": k, "motivo": v.get("motivo")} for k, v in sorted((c.get("series") or {}).items()) if not v.get("simulable")]
    out["variables_deterministicas"] = fijas
    if fijas:
        out["advertencia"] = ("dispersión subestimada: " + ", ".join(f["serie"] for f in fijas) +
                              " fija(s) en su punto T16 por falta de evidencia de error; no equivale a certeza")
    for a in alternativas:
        impl = T12._implementacion(a, ctx.get("implementacion") or {}, periodos)
        deltas = []
        for t in trs:
            m = copy.deepcopy(base_m)
            for obj in m["objetos"]:
                prod = (t["produccion"] or {}).get(mapa.get(obj, obj))
                if prod is None:
                    continue
                for p in periodos:
                    if p in prod:
                        m["objetos"][obj]["OBJ_DEM"][p] = salida(Fraction(str(prod[p])))
            r = T12._corrida(alm, emp, a["eventos"], periodos, esc, corte, m, impl, ctx.get("flujos") or {}, ctx.get("oportunidad") or ({}, []))
            d = r["totales"]["delta_resultado"] if r["totales"]["estado"] != "NO_ESTIMABLE" else None
            deltas.append(None if d is None else Fraction(str(d)))
        val = [d for d in deltas if d is not None]
        out["alternativas"][a["cod"]] = {"delta_resultado": _resumen(val), "no_estimables": len(deltas) - len(val),
                                         "probabilidad_delta_negativo": Fraction(sum(1 for d in val if d < 0), len(val)) if val else None}
    return out


def iniciar(app):
    try:
        from . import t12_impacto as T12
    except ImportError:
        return
    T12.registrar_riesgo("TRAYECTORIA_T17", _riesgo_t12)


# =============================================================================== rutas
def r_simular(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("SIMULAR", emp)
    corte = fecha(ctx.body.get("corte"), "corte")
    if (ctx.body.get("simulacion") or {}).get("semilla") is None:
        raise ErrorValidacion("CAMPO_REQUERIDO", "simulacion.semilla: la reproducibilidad exige semilla declarada", campo="simulacion")
    res = a_json(simular(ctx.almacen, emp, ctx.body, corte))
    return dict(res, sello=ctx.almacen.sellar("SIMULACION_T17", emp, res, actor.cod))


def r_leer(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    s = ctx.almacen.leer_sello(ctx.params["huella"])
    if s is None or s["tipo"] != "SIMULACION_T17" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "simulación inexistente para la empresa")
    return dict(s["contenido"], sello=s["huella"])


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    s = ctx.almacen.leer_sello(ctx.q("sello") or "")
    if s is None or s["tipo"] != "SIMULACION_T17" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "simulación inexistente para la empresa")
    import csv
    import io
    c = s["contenido"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# REYNA_SUP_SIMULACION-17 · emp {emp} · modelo {c['modelo']} · corte {c['corte']} · semilla {c.get('metodo', {}).get('semilla')} · sello {s['huella']}"])
    w.writerow(["k", "claves", "costo_total", "ingresos", "delta_costo", "delta_margen", "restricciones"])
    for t in c.get("trayectorias") or []:
        w.writerow([t["k"], t.get("claves"), t.get("costo_total"), t.get("ingresos"), t.get("delta_costo"), t.get("delta_margen"),
                    "; ".join(t.get("restricciones") or [])])
    ctx.almacen.sellar("EXPORTACION", emp, {"simulacion": s["huella"], "formato": "csv"}, actor.cod)
    return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}


RUTAS = [
    Ruta("POST", "/api/superior/simulacion/conjunta", r_simular, "SIMULAR", "Simulación conjunta sobre T16/T13 (sellada)"),
    Ruta("GET", "/api/superior/simulacion/exportar", r_exportar, "EXPORTAR", "Trayectorias de una simulación (csv)"),
    Ruta("GET", "/api/superior/simulacion/{huella}", r_leer, "LEER", "Lee una simulación sellada"),
]

PANEL = {"id": "simulacion", "orden": "17", "titulo": "Simulación conjunta",
         "descripcion": "Trayectorias con errores alineados; percentiles de totales reales; shocks comunes.",
         "acciones": []}

"""T02 — Perfil económico y evitabilidad automática (MN01).

Simula consecuencias físicas y económicas de decisiones sin pedir C1 ni fracción evitable:
  objeto → actividad → recurso (demanda física conjunta por periodo) → valoración futura con
  las condiciones de T01 (contratos, mínimos, bloques, tramos, spot/escenario) o con la función
  económica declarada del recurso (FIJO, MIXTO, ESCALONADO, ACTIVACION, PROPORCIONAL), cada
  una con fundamento. Compara BASE FUTURA (sin intervención) y ALTERNATIVA FUTURA (con eventos)
  al mismo corte, horizonte y escenario; descompone ΔC por concepto (persistente, eliminado,
  nuevo, aumento, reducción, transición) y clasifica comportamiento y evitabilidad como
  dimensiones distintas y contextuales. Los recursos compartidos se valoran una sola vez con la
  demanda total y la reducción conjunta se atribuye a objetos con regla declarada, conciliando.
  Costo asignado (ABC) ≠ costo liberado; ahorro devengado ≠ caja (sin cláusula de pago: caja
  NO_ESTIMABLE).
"""
from __future__ import annotations

import copy
from datetime import date
from fractions import Fraction

from .nucleo.numeros import ErrorValidacion, num, num_opt, texto, codigo, opcion, ceil_frac, salida, a_json
from .nucleo.fechas import fecha, fecha_opt, periodo, rango_periodos, indice_mes, sumar_meses
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_guardar, crud_listar, crud_anular, crud_revertir
from . import t01_ambiente as T01

T_OBJ, T_ACT, T_FUN, T_ALT = "PERF_OBJETO", "PERF_ACTIVIDAD", "PERF_FUNCION", "PERF_ALTERNATIVA"
TIPOS_FUN = {"CONDICION_T01", "FIJO", "MIXTO", "PROPORCIONAL", "ESCALONADO", "ACTIVACION"}
OPERACIONES = {"CREAR", "ELIMINAR", "AUMENTAR", "DISMINUIR", "SUSTITUIR", "REASIGNAR", "SUSPENDER", "REACTIVAR",
               "RENEGOCIAR", "POSTERGAR", "COMPRAR_EXTERNO"}
BASES_RUTA = {"UNIDAD", "LOTE", "PEDIDO"}


# ---------------------------------------------------------------------------- validación del modelo
def _val_ruta(ruta, campo):
    if not isinstance(ruta, list):
        raise ErrorValidacion("RUTA_INVALIDA", f"{campo}: lista de consumos de actividad")
    out = []
    for i, r in enumerate(ruta):
        base = opcion(r.get("base", "UNIDAD"), f"{campo}[{i}].base", BASES_RUTA)
        x = {"act": codigo(r.get("act"), f"{campo}[{i}].act"), "cant": salida(num(r.get("cant"), f"{campo}[{i}].cant", 0)),
             "base": base}
        if base == "LOTE":
            x["lote"] = salida(num(r.get("lote"), f"{campo}[{i}].lote", 0, permitir_cero=False))
        out.append(x)
    return out


def _val_serie(d, campo, minimo=0):
    if d is None:
        return None
    if not isinstance(d, dict):
        raise ErrorValidacion("SERIE_INVALIDA", f"{campo}: objeto {{periodo: valor}}")
    return {periodo(k, campo): salida(num(v, f"{campo}[{k}]", minimo)) for k, v in sorted(d.items())}


def _val_objeto(ctx, emp, cod, d):
    out = {"OBJ_TIPO": opcion(d.get("OBJ_TIPO", "PRODUCTO"), "OBJ_TIPO", {"PRODUCTO", "PEDIDO", "SERVICIO", "COMPONENTE", "CARTERA"}),
           "OBJ_DES": texto(d.get("OBJ_DES"), "OBJ_DES", 80),
           "OBJ_UNI": codigo(d.get("OBJ_UNI", "u"), "OBJ_UNI", 10),
           "OBJ_DEM": _val_serie(d.get("OBJ_DEM"), "OBJ_DEM") or {},
           "OBJ_PRECIO": _val_serie(d.get("OBJ_PRECIO"), "OBJ_PRECIO"),
           "OBJ_RUTA": _val_ruta(d.get("OBJ_RUTA", []), "OBJ_RUTA"),
           "OBJ_FUENTE": texto(d.get("OBJ_FUENTE"), "OBJ_FUENTE", 200)}
    for r in out["OBJ_RUTA"]:
        if ctx.almacen.vigente(T_ACT, emp, r["act"]) is None:
            raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", f"actividad {r['act']}")
    return out


def _val_actividad(ctx, emp, cod, d):
    recs = d.get("ACT_RECURSOS")
    if not isinstance(recs, list) or not recs:
        raise ErrorValidacion("RECURSOS_REQUERIDOS", "ACT_RECURSOS: lista [{rec, cant}] (consumo por unidad de actividad)")
    out = {"ACT_DES": texto(d.get("ACT_DES"), "ACT_DES", 80), "ACT_UNI": codigo(d.get("ACT_UNI"), "ACT_UNI", 10),
           "ACT_RECURSOS": [], "ACT_FUENTE": texto(d.get("ACT_FUENTE"), "ACT_FUENTE", 200)}
    vistos = set()
    for i, r in enumerate(recs):
        rec = codigo(r.get("rec"), f"ACT_RECURSOS[{i}].rec")
        if rec in vistos:
            raise ErrorValidacion("DUPLICADO", f"recurso {rec} repetido en la actividad")
        vistos.add(rec)
        if ctx.almacen.vigente(T01.TABLA_REC, emp, rec) is None:
            raise ErrorValidacion("RECURSO_INEXISTENTE", rec)
        out["ACT_RECURSOS"].append({"rec": rec, "cant": salida(num(r.get("cant"), f"ACT_RECURSOS[{i}].cant", 0))})
    return out


def _val_funcion(ctx, emp, cod, d):
    if ctx.almacen.vigente(T01.TABLA_REC, emp, cod) is None:
        raise ErrorValidacion("RECURSO_INEXISTENTE", f"la función se declara por recurso (cod={cod})")
    tipo = opcion(d.get("FUN_TIPO"), "FUN_TIPO", TIPOS_FUN)
    out = {"FUN_TIPO": tipo, "FUN_FUNDAMENTO": texto(d.get("FUN_FUNDAMENTO"), "FUN_FUNDAMENTO", 300),
           "FUN_FEC_CON": fecha(d.get("FUN_FEC_CON"), "FUN_FEC_CON").isoformat(),
           "FUN_RANGO_MIN": salida(num_opt(d.get("FUN_RANGO_MIN"), "FUN_RANGO_MIN", minimo=0)),
           "FUN_RANGO_MAX": salida(num_opt(d.get("FUN_RANGO_MAX"), "FUN_RANGO_MAX", minimo=0)),
           "FUN_CANCELABLE": bool(d.get("FUN_CANCELABLE", False)),
           "FUN_ORIGEN": opcion(d.get("FUN_ORIGEN", "DECLARADA"), "FUN_ORIGEN", {"DECLARADA", "INGENIERIA", "ESTIMACION_HISTORICA"})}
    if tipo in ("FIJO", "MIXTO", "ACTIVACION"):
        out["FUN_F"] = salida(num(d.get("FUN_F"), "FUN_F", 0))
    if tipo in ("MIXTO", "PROPORCIONAL", "ACTIVACION"):
        v = d.get("FUN_V")
        out["FUN_V"] = "T01" if v == "T01" else salida(num(v, "FUN_V", 0))
    if tipo == "ESCALONADO":
        out["FUN_K"] = salida(num(d.get("FUN_K"), "FUN_K", 0))
        out["FUN_CAP"] = salida(num(d.get("FUN_CAP"), "FUN_CAP", 0, permitir_cero=False))
    if out["FUN_ORIGEN"] == "ESTIMACION_HISTORICA" and out["FUN_CANCELABLE"]:
        raise ErrorValidacion("CANCELABILIDAD_NO_INFERIBLE", "una regresión no demuestra derecho a cancelar: declarar fuente contractual")
    return out


# ---------------------------------------------------------------------------- modelo y eventos
def cargar_modelo(alm, emp):
    objs = {f["cod"]: copy.deepcopy(f["datos"]) for f in alm.listar(T_OBJ, emp)}
    acts = {f["cod"]: copy.deepcopy(f["datos"]) for f in alm.listar(T_ACT, emp)}
    return {"objetos": objs, "actividades": acts, "renegociaciones": [], "transiciones": [], "compras": {}}


def _rango(ev, periodos):
    desde = ev.get("desde", periodos[0])
    hasta = ev.get("hasta", periodos[-1])
    return [p for p in periodos if indice_mes(desde) <= indice_mes(p) <= indice_mes(hasta)]


def aplicar_eventos(modelo, eventos, periodos, alm, emp):
    """Aplica operaciones elementales sobre una copia del modelo; valida alcance, unidades y ciclos."""
    m = copy.deepcopy(modelo)
    traza = []
    for i, ev in enumerate(eventos or []):
        op = opcion(ev.get("op"), f"eventos[{i}].op", OPERACIONES)
        if ev.get("desde"):
            periodo(ev["desde"], f"eventos[{i}].desde")
        if ev.get("hasta"):
            periodo(ev["hasta"], f"eventos[{i}].hasta")
        rng = _rango(ev, periodos)
        if op == "CREAR":
            o = ev.get("objeto") or {}
            cod = codigo(ev.get("obj"), f"eventos[{i}].obj")
            if cod in m["objetos"]:
                raise ErrorValidacion("OBJETO_EXISTE", f"CREAR {cod}: ya existe")
            ruta = _val_ruta(o.get("OBJ_RUTA", []), f"eventos[{i}].objeto.OBJ_RUTA")
            for r in ruta:
                if r["act"] not in m["actividades"]:
                    raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", f"CREAR {cod}: actividad {r['act']}")
            m["objetos"][cod] = {"OBJ_TIPO": o.get("OBJ_TIPO", "PEDIDO"), "OBJ_DES": o.get("OBJ_DES", cod),
                                 "OBJ_UNI": o.get("OBJ_UNI", "u"), "OBJ_DEM": _val_serie(o.get("OBJ_DEM"), "OBJ_DEM") or {},
                                 "OBJ_PRECIO": _val_serie(o.get("OBJ_PRECIO"), "OBJ_PRECIO"), "OBJ_RUTA": ruta,
                                 "OBJ_FUENTE": o.get("OBJ_FUENTE", "evento CREAR"), "_nuevo": True}
            for act_cod, act in (ev.get("actividades_nuevas") or {}).items():
                if act_cod in m["actividades"]:
                    raise ErrorValidacion("ACTIVIDAD_EXISTE", act_cod)
                m["actividades"][act_cod] = act
            traza.append(f"CREAR {cod}")
            continue
        if op == "RENEGOCIAR":
            rec = codigo(ev.get("rec"), f"eventos[{i}].rec")
            cond = ev.get("condicion") or {}
            m["renegociaciones"].append({"rec": rec, "periodos": rng,
                                         "tarifa": num_opt(cond.get("tarifa"), "condicion.tarifa", minimo=0),
                                         "minimo": num_opt(cond.get("minimo"), "condicion.minimo", minimo=0),
                                         "bloque_min": None if cond.get("minimo_bloques") is None else int(num(cond["minimo_bloques"], "minimo_bloques", 0)),
                                         "liberable": cond.get("liberable"),
                                         "fuente": texto(ev.get("fuente"), f"eventos[{i}].fuente", 200)})
            if ev.get("costo_transicion") is not None:
                m["transiciones"].append({"concepto": f"RENEGOCIAR {rec}", "monto": num(ev["costo_transicion"], "costo_transicion", 0),
                                          "periodo": rng[0] if rng else None, "pago": ev.get("pago")})
            traza.append(f"RENEGOCIAR {rec} en {rng[:1]}..")
            continue
        cod = codigo(ev.get("obj"), f"eventos[{i}].obj")
        if cod not in m["objetos"]:
            raise ErrorValidacion("OBJETO_INEXISTENTE", f"{op} {cod}")
        o = m["objetos"][cod]
        dem = o["OBJ_DEM"]
        if op in ("ELIMINAR", "SUSPENDER"):
            o.setdefault("_suspendido", set()).update(rng)
            if op == "ELIMINAR" and ev.get("costo_transicion") is not None:
                m["transiciones"].append({"concepto": f"ELIMINAR {cod}", "monto": num(ev["costo_transicion"], "costo_transicion", 0),
                                          "periodo": rng[0] if rng else None, "pago": ev.get("pago")})
        elif op == "REACTIVAR":
            o.setdefault("_suspendido", set()).difference_update(rng)
        elif op in ("AUMENTAR", "DISMINUIR"):
            if ev.get("factor") is not None:
                f = num(ev["factor"], "factor", 0)
                for p in rng:
                    dem[p] = salida(Fraction(str(dem.get(p, 0))) * f)
            else:
                delta = num(ev.get("delta"), "delta", 0) * (1 if op == "AUMENTAR" else -1)
                for p in rng:
                    nv = Fraction(str(dem.get(p, 0))) + delta
                    if nv < 0:
                        raise ErrorValidacion("DEMANDA_NEGATIVA", f"{op} {cod} {p}")
                    dem[p] = salida(nv)
        elif op == "POSTERGAR":
            n = int(num(ev.get("meses"), "meses", 1))
            nueva = {}
            for p, q in dem.items():
                np_ = sumar_meses(p, n) if p in rng else p
                nueva[np_] = salida(Fraction(str(nueva.get(np_, 0))) + Fraction(str(q)))
            o["OBJ_DEM"] = nueva
        elif op == "REASIGNAR":
            a1, a2 = codigo(ev.get("act_origen"), "act_origen"), codigo(ev.get("act_destino"), "act_destino")
            if a2 not in m["actividades"]:
                raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", a2)
            if m["actividades"][a2]["ACT_UNI"] != m["actividades"].get(a1, {}).get("ACT_UNI"):
                raise ErrorValidacion("UNIDAD_INCONSISTENTE", f"REASIGNAR {a1}→{a2}: unidades distintas")
            if not any(r["act"] == a1 for r in o["OBJ_RUTA"]):
                raise ErrorValidacion("ALCANCE_INVALIDO", f"{cod} no usa {a1}")
            for r in o["OBJ_RUTA"]:
                if r["act"] == a1:
                    r["act"] = a2
        elif op == "SUSTITUIR":
            act = codigo(ev.get("act"), "act")
            r1, r2 = codigo(ev.get("rec_origen"), "rec_origen"), codigo(ev.get("rec_destino"), "rec_destino")
            ratio = num(ev.get("ratio", 1), "ratio", 0, permitir_cero=False)
            if alm.vigente(T01.TABLA_REC, emp, r2) is None:
                raise ErrorValidacion("RECURSO_INEXISTENTE", r2)
            if act not in m["actividades"]:
                raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", act)
            # sustitución solo para este objeto: clonar actividad
            nueva = f"{act}@{cod}"
            if nueva in m["actividades"]:
                base_act = m["actividades"][nueva]
            else:
                base_act = copy.deepcopy(m["actividades"][act])
            recs = []
            hallado = False
            for x in base_act["ACT_RECURSOS"]:
                if x["rec"] == r1:
                    hallado = True
                    recs.append({"rec": r2, "cant": salida(Fraction(str(x["cant"])) * ratio)})
                else:
                    recs.append(x)
            if not hallado:
                raise ErrorValidacion("ALCANCE_INVALIDO", f"{act} no consume {r1}")
            base_act["ACT_RECURSOS"] = recs
            m["actividades"][nueva] = base_act
            for r in o["OBJ_RUTA"]:
                if r["act"] == act:
                    r["act"] = nueva
        elif op == "COMPRAR_EXTERNO":
            precio = num(ev.get("precio_unitario"), "precio_unitario", 0)
            m["compras"][cod] = {"precio": precio, "periodos": set(rng), "fuente": texto(ev.get("fuente"), "fuente", 200),
                                 "costo_mantener": num(ev.get("costo_mantener_unitario", 0), "costo_mantener_unitario", 0)}
        traza.append(f"{op} {cod}")
    _verificar_ciclos(m)
    return m, traza


def _verificar_ciclos(m):
    """Las actividades derivadas (act@obj) no pueden referirse circularmente; las rutas deben existir."""
    for cod, o in m["objetos"].items():
        for r in o["OBJ_RUTA"]:
            seen, a = set(), r["act"]
            while "@" in a:
                if a in seen:
                    raise ErrorValidacion("CICLO_DETECTADO", f"ruta de {cod}: {a}")
                seen.add(a)
                a = a.split("@", 1)[0]
            if r["act"] not in m["actividades"]:
                raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", r["act"])


def demanda_fisica(m, periodos):
    """Demanda por recurso×periodo y por recurso×objeto×periodo (unidad/lote/pedido)."""
    por_rec = {p: {} for p in periodos}
    por_obj = {p: {} for p in periodos}
    por_act = {p: {} for p in periodos}
    for cod, o in m["objetos"].items():
        for p in periodos:
            if p in o.get("_suspendido", set()):
                continue
            q = Fraction(str(o["OBJ_DEM"].get(p, 0)))
            if q == 0:
                continue
            if cod in m["compras"] and p in m["compras"][cod]["periodos"]:
                rec = f"COMPRA:{cod}"
                c = m["compras"][cod]
                por_rec[p][rec] = por_rec[p].get(rec, 0) + q
                por_obj[p].setdefault(rec, {})[cod] = q
                continue
            for r in o["OBJ_RUTA"]:
                cant = Fraction(str(r["cant"]))
                if r["base"] == "UNIDAD":
                    qa = q * cant
                elif r["base"] == "LOTE":
                    qa = ceil_frac(q / Fraction(str(r["lote"]))) * cant
                else:
                    qa = cant
                por_act[p][r["act"]] = por_act[p].get(r["act"], 0) + qa
                for x in m["actividades"][r["act"]]["ACT_RECURSOS"]:
                    qr = qa * Fraction(str(x["cant"]))
                    por_rec[p][x["rec"]] = por_rec[p].get(x["rec"], 0) + qr
                    por_obj[p].setdefault(x["rec"], {})
                    por_obj[p][x["rec"]][cod] = por_obj[p][x["rec"]].get(cod, 0) + qr
    return por_rec, por_obj, por_act


# ---------------------------------------------------------------------------- valoración
def _funcion_vigente(alm, emp, rec, corte):
    vig, _ = T01.conocido_al_corte(alm, T_FUN, emp, corte, "FUN_FEC_CON")
    for f in vig:
        if f["cod"] == rec:
            return f
    return None


def valorar_recurso(alm, emp, rec, q, p, esc, corte, reneg=None, piso_bloques=None, compras=None):
    """Costo del recurso con demanda total q (una sola vez por recurso compartido)."""
    q = Fraction(q)
    if rec.startswith("COMPRA:"):
        c = compras[rec.split(":", 1)[1]]
        m = q * (c["precio"] + c["costo_mantener"])
        return {"estado": "ESTIMABLE", "costo": m, "regimen": "COMPRA_EXTERNA", "fuentes": [{"fuente": c["fuente"]}],
                "detalle": [{"concepto": "compra_externa", "cantidad": q, "monto": m}], "funcion": "PROPORCIONAL"}
    fun = _funcion_vigente(alm, emp, rec, corte)
    cond = T01.resolver_condicion(alm, emp, rec, p, esc, corte)
    if reneg:
        cond = copy.deepcopy(cond)
        for rn in reneg:
            if rn["rec"] == rec and p in rn["periodos"]:
                if cond["estado"] != "ESTIMABLE" and rn["tarifa"] is None:
                    continue
                if rn["tarifa"] is not None:
                    cond.update(estado="ESTIMABLE", tarifa=rn["tarifa"], regimen="CONTRATO_RENEGOCIADO", motivo=None)
                if rn["minimo"] is not None:
                    cond["minimo"] = rn["minimo"]
                if cond.get("bloque") and rn["bloque_min"] is not None:
                    cond["bloque"]["minimo_bloques"] = rn["bloque_min"]
                if cond.get("bloque") and rn["liberable"] is not None:
                    cond["bloque"]["liberable"] = bool(rn["liberable"])
                cond["traza"] = cond["traza"] + [f"renegociación supuesta del evento ({rn['fuente']})"]
                cond["fuentes"] = cond["fuentes"] + [{"fuente": rn["fuente"], "tabla": "EVENTO"}]
    tipo = fun["datos"]["FUN_TIPO"] if fun else "CONDICION_T01"
    if tipo == "CONDICION_T01":
        if cond.get("bloque") and piso_bloques is not None and not cond["bloque"]["liberable"]:
            cond = copy.deepcopy(cond)
            cond["bloque"]["minimo_bloques"] = max(cond["bloque"]["minimo_bloques"], piso_bloques)
            cond["traza"] = cond["traza"] + [f"bloques no liberables en el horizonte: piso {piso_bloques}"]
        v = T01.costo_condicion(cond, q)
        return {"estado": v["estado"], "costo": v.get("costo"), "detalle": v.get("detalle", []), "regimen": cond["regimen"],
                "motivo": v.get("motivo") or cond.get("motivo"), "fuentes": cond["fuentes"], "funcion": "CONDICION_T01",
                "traza": cond["traza"], "cond": cond}
    d = fun["datos"]
    if d.get("FUN_RANGO_MAX") is not None and q > Fraction(str(d["FUN_RANGO_MAX"])) or \
            d.get("FUN_RANGO_MIN") is not None and q < Fraction(str(d["FUN_RANGO_MIN"])) and q > 0:
        return {"estado": "NO_ESTIMABLE", "costo": None, "motivo": f"q={salida(q)} fuera del rango declarado de la función",
                "funcion": tipo, "fuentes": [], "detalle": []}
    v_rate = None
    if d.get("FUN_V") == "T01":
        if cond["estado"] != "ESTIMABLE" or cond.get("tarifa") is None:
            return {"estado": "NO_ESTIMABLE", "costo": None, "motivo": cond.get("motivo") or "sin tarifa T01", "funcion": tipo,
                    "fuentes": cond["fuentes"], "detalle": []}
        v_rate = cond["tarifa"]
    elif d.get("FUN_V") is not None:
        v_rate = Fraction(str(d["FUN_V"]))
    det = []
    F = Fraction(str(d.get("FUN_F", 0)))
    if tipo == "FIJO":
        total = F
        det.append({"concepto": "fijo", "monto": F})
    elif tipo == "PROPORCIONAL":
        total = v_rate * q
        det.append({"concepto": "variable", "cantidad": q, "tarifa": v_rate, "monto": total})
    elif tipo == "MIXTO":
        total = F + v_rate * q
        det += [{"concepto": "fijo", "monto": F}, {"concepto": "variable", "cantidad": q, "tarifa": v_rate, "monto": v_rate * q}]
    elif tipo == "ACTIVACION":
        act = F if q > 0 else Fraction(0)
        total = act + v_rate * q
        det += [{"concepto": "activacion", "monto": act}, {"concepto": "variable", "cantidad": q, "tarifa": v_rate, "monto": v_rate * q}]
    else:  # ESCALONADO
        n = ceil_frac(q / Fraction(str(d["FUN_CAP"]))) if q > 0 else 0
        total = n * Fraction(str(d["FUN_K"]))
        det.append({"concepto": "escalones", "escalones": n, "monto": total})
    fuentes = [{"tabla": T_FUN, "cod": fun["cod"], "ver": fun["ver"], "huella": fun["huella"], "fuente": d["FUN_FUNDAMENTO"],
                "clase_dato": fun["clase_dato"]}]
    return {"estado": "ESTIMABLE", "costo": total, "detalle": det, "regimen": f"FUNCION_{tipo}", "fuentes": fuentes,
            "funcion": tipo, "cancelable": d["FUN_CANCELABLE"]}


def _comportamiento(alm, emp, rec, qa, qb, p, esc, corte, compras, reneg, piso):
    """Clasifica la forma de C(q) en el rango [min(qa,qb), max(qa,qb)] evaluando la función real."""
    lo, hi = min(qa, qb), max(qa, qb)
    if hi == 0:
        return "SIN_DEMANDA"
    pts = [lo, lo + (hi - lo) / 3, lo + 2 * (hi - lo) / 3, hi] if hi > lo else [hi * Fraction(1, 2), hi]
    vals = []
    for x in pts:
        v = valorar_recurso(alm, emp, rec, x, p, esc, corte, reneg, piso, compras)
        if v["estado"] != "ESTIMABLE":
            return "NO_ESTIMABLE"
        vals.append(v["costo"])
    if len(set(vals)) == 1:
        return "FIJO_EN_RANGO"
    pend = [(vals[i + 1] - vals[i]) / (pts[i + 1] - pts[i]) for i in range(len(pts) - 1)]
    if len(set(pend)) == 1:
        intercepto = vals[0] - pend[0] * pts[0]
        return "VARIABLE_EN_RANGO" if intercepto == 0 else "MIXTO_EN_RANGO"
    return "ESCALONADO_O_NO_LINEAL_EN_RANGO"


def _descomponer(det_b, det_a):
    """Partidas comparables (persistentes), eliminadas, nuevas, aumentos y reducciones por concepto."""
    def agg(det):
        d = {}
        for x in det or []:
            d[x["concepto"]] = d.get(x["concepto"], 0) + x["monto"]
        return d
    b, a = agg(det_b), agg(det_a)
    out = {"persistente": Fraction(0), "eliminado": Fraction(0), "nuevo": Fraction(0), "aumento": Fraction(0),
           "reduccion": Fraction(0), "por_concepto": []}
    for c in sorted(set(b) | set(a)):
        vb, va = Fraction(b.get(c, 0)), Fraction(a.get(c, 0))
        fila = {"concepto": c, "base": vb, "alternativa": va}
        if c in b and c in a:
            out["persistente"] += min(vb, va)
            out["aumento"] += max(0, va - vb)
            out["reduccion"] += max(0, vb - va)
            fila["tipo"] = "COMPARABLE"
        elif c in b:
            out["eliminado"] += vb
            fila["tipo"] = "ELIMINADO"
        else:
            out["nuevo"] += va
            fila["tipo"] = "NUEVO"
        out["por_concepto"].append(fila)
    return out


def evaluar(alm, emp, eventos, periodos, escenario, corte, regla_atribucion="PROPORCIONAL_DEMANDA", recursos=None,
            modelo_base=None):
    """Base futura vs alternativa futura con iguales corte, horizonte y escenario."""
    base_m = modelo_base or cargar_modelo(alm, emp)
    alt_m, traza_ev = aplicar_eventos(base_m, eventos, periodos, alm, emp)
    rb, ob, ab = demanda_fisica(base_m, periodos)
    ra, oa, aa = demanda_fisica(alt_m, periodos)
    universo = set(recursos or [])
    if not recursos:
        universo = {f["cod"] for f in alm.listar(T01.TABLA_REC, emp)}
    for p in periodos:
        universo |= set(rb[p]) | set(ra[p])
    filas, obj_filas, abstenciones = [], [], []
    tot = {"base": Fraction(0), "alternativa": Fraction(0)}
    for p in periodos:
        for rec in sorted(universo):
            qb, qa = Fraction(rb[p].get(rec, 0)), Fraction(ra[p].get(rec, 0))
            compras = {**base_m["compras"], **alt_m["compras"]}
            vb = valorar_recurso(alm, emp, rec, qb, p, escenario, corte, base_m["renegociaciones"], None, compras)
            piso = None
            if vb.get("cond") and vb["cond"].get("bloque") and vb["estado"] == "ESTIMABLE":
                piso = next((x["bloques"] for x in vb["detalle"] if x["concepto"] == "bloques"), None)
            va = valorar_recurso(alm, emp, rec, qa, p, escenario, corte, alt_m["renegociaciones"], piso, compras)
            if qb == 0 and qa == 0 and vb["estado"] != "ESTIMABLE" and va["estado"] != "ESTIMABLE":
                continue  # recurso sin demanda ni compromiso en el periodo
            if vb["estado"] != "ESTIMABLE" or va["estado"] != "ESTIMABLE":
                abstenciones.append({"rec": rec, "periodo": p, "base": vb["estado"], "alternativa": va["estado"],
                                     "motivo": vb.get("motivo") or va.get("motivo")})
                filas.append({"rec": rec, "periodo": p, "q_base": qb, "q_alt": qa, "estado": "NO_ESTIMABLE",
                              "motivo": vb.get("motivo") or va.get("motivo")})
                continue
            cb, ca = vb["costo"], va["costo"]
            dc = ca - cb
            desc = _descomponer(vb["detalle"], va["detalle"])
            comp = _comportamiento(alm, emp, rec, qa, qb, p, escenario, corte, compras,
                                   alt_m["renegociaciones"], piso)
            if cb == 0 and ca == 0:
                evit = "SIN_COSTO"
            elif dc > 0:
                evit = "AUMENTA"
            elif dc == 0:
                evit = "NO_EVITABLE_EN_HORIZONTE" if qa < qb else "SIN_CAMBIO"
            elif ca == 0:
                evit = "EVITABLE_TOTAL"
            else:
                evit = "EVITABLE_PARCIAL"
            tot["base"] += cb
            tot["alternativa"] += ca
            filas.append({"rec": rec, "periodo": p, "q_base": qb, "q_alt": qa, "costo_base": cb, "costo_alt": ca,
                          "delta": dc, "reduccion": max(Fraction(0), -dc), "aumento": max(Fraction(0), dc),
                          "comportamiento": comp, "evitabilidad": evit, "regimen_base": vb["regimen"],
                          "regimen_alt": va["regimen"], "descomposicion": desc, "estado": "ESTIMABLE",
                          "fuentes": vb["fuentes"] + [f for f in va["fuentes"] if f not in vb["fuentes"]],
                          "detalle_base": vb["detalle"], "detalle_alt": va["detalle"]})
            # atribución a objetos: costo asignado (base) vs liberado (conjunto)
            dem_obj_b = ob[p].get(rec, {})
            dem_obj_a = oa[p].get(rec, {})
            for o in sorted(set(dem_obj_b) | set(dem_obj_a)):
                asig = cb * dem_obj_b.get(o, 0) / qb if qb else Fraction(0)
                obj_filas.append({"rec": rec, "periodo": p, "obj": o, "q_base": dem_obj_b.get(o, 0), "q_alt": dem_obj_a.get(o, 0),
                                  "asignado_base": asig,
                                  "asignado_alt": ca * dem_obj_a.get(o, 0) / qa if qa else Fraction(0)})
    # Atribución de la variación conjunta por recurso×periodo con regla declarada (conciliada)
    for f in filas:
        if f.get("estado") != "ESTIMABLE":
            continue
        objs = [x for x in obj_filas if x["rec"] == f["rec"] and x["periodo"] == f["periodo"]]
        cambian = [x for x in objs if x["q_alt"] != x["q_base"]]
        if regla_atribucion != "PROPORCIONAL_DEMANDA":
            raise ErrorValidacion("REGLA_NO_SOPORTADA", regla_atribucion)
        den = sum(abs(x["q_alt"] - x["q_base"]) for x in cambian)
        resto = f["delta"]
        for j, x in enumerate(cambian):
            parte = f["delta"] * abs(x["q_alt"] - x["q_base"]) / den if den else Fraction(0)
            if j == len(cambian) - 1:
                parte = resto
            resto -= parte
            x["delta_atribuido"] = parte
            x["liberado"] = max(Fraction(0), -parte)
            x["asignado_no_liberado"] = x["asignado_base"] - x["liberado"] if x["q_alt"] < x["q_base"] else None
        for x in objs:
            x.setdefault("delta_atribuido", Fraction(0))
        if den == 0 and f["delta"] != 0:
            f["delta_no_atribuible_a_objetos"] = f["delta"]  # p.ej. renegociación o cambio de escenario
    transiciones = [{"concepto": t["concepto"], "monto": t["monto"], "periodo": t["periodo"],
                     "caja": ("SEGUN_CLAUSULA:" + str(t["pago"])) if t.get("pago") else "NO_ESTIMABLE_SIN_CLAUSULA_DE_PAGO"}
                    for t in alt_m["transiciones"]]
    t_trans = sum((t["monto"] for t in transiciones), Fraction(0))
    estimables = [f for f in filas if f.get("estado") == "ESTIMABLE"]
    resumen = {
        "costo_base": tot["base"], "costo_alternativa": tot["alternativa"], "transicion": t_trans,
        "delta_recurrente": tot["alternativa"] - tot["base"], "delta_total": tot["alternativa"] - tot["base"] + t_trans,
        "reduccion_economica": sum((f["reduccion"] for f in estimables), Fraction(0)),
        "aumento_economico": sum((f["aumento"] for f in estimables), Fraction(0)),
        "persistente_comparable": sum((f["descomposicion"]["persistente"] for f in estimables), Fraction(0)),
        "partidas_nuevas": sum((f["descomposicion"]["nuevo"] for f in estimables), Fraction(0)),
        "partidas_eliminadas": sum((f["descomposicion"]["eliminado"] for f in estimables), Fraction(0)),
        "caja": "NO_ESTIMABLE: el ahorro devengado no es flujo de caja sin cláusulas de pago/cobro explícitas",
        "estado": "NO_ESTIMABLE_PARCIAL" if abstenciones else "ESTIMABLE",
    }
    # conciliación: Σ delta atribuido + no atribuible = delta recurrente
    s_attr = sum((x.get("delta_atribuido", 0) for x in obj_filas), Fraction(0)) + \
        sum((f.get("delta_no_atribuible_a_objetos", 0) for f in estimables), Fraction(0))
    resumen["conciliacion_atribucion"] = {"suma_atribuida": s_attr, "delta_recurrente": resumen["delta_recurrente"],
                                          "cuadra": s_attr == resumen["delta_recurrente"]}
    return {"periodos": periodos, "escenario": escenario, "corte": corte.isoformat(), "eventos": eventos, "traza_eventos": traza_ev,
            "recursos": filas, "objetos": obj_filas, "transiciones": transiciones, "abstenciones": abstenciones,
            "resumen": resumen, "demanda_actividad_base": ab, "demanda_actividad_alt": aa,
            "regla_atribucion": regla_atribucion}


# ---------------------------------------------------------------------------- rutas
def _contexto_eval(ctx):
    b = ctx.body
    corte = fecha(b.get("corte"), "corte")
    esc = codigo(b.get("escenario", "BASE"), "escenario")
    periodos = b.get("periodos") or rango_periodos(periodo(b.get("desde"), "desde"), periodo(b.get("hasta"), "hasta"))
    for p in periodos:
        periodo(p)
    return corte, esc, periodos


def r_evaluar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PERFIL_CALCULAR", emp)
    corte, esc, periodos = _contexto_eval(ctx)
    escenarios = ctx.body.get("escenarios")
    if escenarios:
        res = {}
        for e in escenarios:
            res[codigo(e, "escenario")] = evaluar(ctx.almacen, emp, ctx.body.get("eventos"), periodos, e, corte,
                                                   ctx.body.get("regla_atribucion", "PROPORCIONAL_DEMANDA"), ctx.body.get("recursos"))
        signos = {k: (v["resumen"]["delta_total"] > 0) - (v["resumen"]["delta_total"] < 0) for k, v in res.items()}
        out = {"por_escenario": {k: v["resumen"] for k, v in res.items()},
               "consistencia": "CONSISTENTE" if len(set(signos.values())) == 1 else "CONFLICTO_ENTRE_ESCENARIOS",
               "detalle": res}
    else:
        out = evaluar(ctx.almacen, emp, ctx.body.get("eventos"), periodos, esc, corte,
                      ctx.body.get("regla_atribucion", "PROPORCIONAL_DEMANDA"), ctx.body.get("recursos"))
    contenido = a_json(out)
    h = ctx.almacen.sellar("PERF_EVALUACION", emp, contenido, actor.cod)
    if ctx.body.get("guardar_como"):
        ctx.almacen.guardar(T_ALT, emp, codigo(ctx.body["guardar_como"], "guardar_como"),
                            {"eventos": ctx.body.get("eventos"), "corte": corte.isoformat(), "periodos": periodos,
                             "escenario": esc, "sello": h}, actor.cod, motivo="alternativa evaluada", clase_dato="ESCENARIO")
    return dict(contenido, sello=h)


def r_tabla(ctx):
    """Salida plana recurso×objeto×alternativa×periodo (para T10 relevancia, T11, export)."""
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    s = ctx.almacen.leer_sello(ctx.q("sello") or "")
    if s is None or s["tipo"] != "PERF_EVALUACION" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "sello PERF_EVALUACION inexistente para la empresa")
    c = s["contenido"]
    alt = ctx.q("alternativa", "ALTERNATIVA")
    filas = []
    for x in c["objetos"]:
        filas.append({"recurso": x["rec"], "objeto": x["obj"], "alternativa": alt, "periodo": x["periodo"],
                      "q_base": x["q_base"], "q_alt": x["q_alt"], "asignado_base": x["asignado_base"],
                      "delta_atribuido": x.get("delta_atribuido"), "liberado": x.get("liberado"),
                      "asignado_no_liberado": x.get("asignado_no_liberado")})
    return {"sello_origen": s["huella"], "filas": filas}


def _decision_base(ctx, eventos, extra):
    emp = ctx.emp()
    actor = ctx.exigir("PERFIL_CALCULAR", emp)
    corte, esc, periodos = _contexto_eval(ctx)
    ev = evaluar(ctx.almacen, emp, eventos, periodos, esc, corte)
    out = {"evaluacion": ev, **extra(ev, periodos)}
    contenido = a_json(out)
    return dict(contenido, sello=ctx.almacen.sellar("PERF_DECISION", emp, contenido, actor.cod),
                nota="Recomendación económica; no autoriza ni ejecuta la decisión (autoridad humana).")


def _ingresos(alm, emp, obj, periodos, modelo=None):
    o = (modelo or cargar_modelo(alm, emp))["objetos"].get(obj)
    if o is None:
        raise ErrorValidacion("OBJETO_INEXISTENTE", obj)
    if not o.get("OBJ_PRECIO"):
        return None
    tot = Fraction(0)
    for p in periodos:
        q = Fraction(str(o["OBJ_DEM"].get(p, 0)))
        if q and p not in o["OBJ_PRECIO"]:
            return None
        tot += q * Fraction(str(o["OBJ_PRECIO"].get(p, 0)))
    return tot


def r_eliminar(ctx):
    obj = codigo(ctx.body.get("obj"), "obj")

    def extra(ev, periodos):
        ing = _ingresos(ctx.almacen, ctx.emp(), obj, periodos)
        r = ev["resumen"]
        if ing is None or r["estado"] != "ESTIMABLE":
            return {"impacto_utilidad": None, "estado": "NO_ESTIMABLE",
                    "motivo": "precio/ventas del objeto no declarados" if ing is None else "costos no estimables"}
        impacto = -ing - r["delta_total"]
        return {"ingresos_perdidos": ing, "costo_evitado": -r["delta_recurrente"], "transicion": r["transicion"],
                "impacto_utilidad": impacto,
                "recomendacion": "ELIMINAR_MEJORA_RESULTADO" if impacto > 0 else "MANTENER",
                "asignado_no_liberado": sum((x.get("asignado_no_liberado") or 0) for x in ev["objetos"] if x["obj"] == obj),
                "estado": "ESTIMABLE"}
    return _decision_base(ctx, [{"op": "ELIMINAR", "obj": obj, **({"costo_transicion": ctx.body["costo_transicion"]}
                                                                  if ctx.body.get("costo_transicion") is not None else {})}], extra)


def r_fabricar_comprar(ctx):
    obj = codigo(ctx.body.get("obj"), "obj")
    ev_ = {"op": "COMPRAR_EXTERNO", "obj": obj, "precio_unitario": ctx.body.get("precio_unitario"),
           "costo_mantener_unitario": ctx.body.get("costo_mantener_unitario", 0), "fuente": ctx.body.get("fuente")}

    def extra(ev, periodos):
        r = ev["resumen"]
        if r["estado"] != "ESTIMABLE":
            return {"estado": "NO_ESTIMABLE", "recomendacion": None}
        return {"costo_relevante_fabricar_vs_comprar": r["delta_total"],
                "recomendacion": "COMPRAR" if r["delta_total"] < 0 else "FABRICAR", "estado": "ESTIMABLE"}
    return _decision_base(ctx, [ev_], extra)


def r_pedido_especial(ctx):
    obj = codigo(ctx.body.get("obj"), "obj")
    o = ctx.body.get("objeto") or {}

    def extra(ev, periodos):
        r = ev["resumen"]
        precio = o.get("OBJ_PRECIO") or {}
        dem = o.get("OBJ_DEM") or {}
        try:
            ing = sum(Fraction(str(dem[p])) * Fraction(str(precio[p])) for p in dem)
        except KeyError:
            ing = None
        if ing is None or r["estado"] != "ESTIMABLE":
            return {"estado": "NO_ESTIMABLE", "recomendacion": None}
        contrib = ing - r["delta_total"]
        return {"ingreso": ing, "costo_incremental": r["delta_total"], "contribucion_incremental": contrib,
                "recomendacion": "EVALUAR_ACEPTACION" if contrib > 0 else "RECHAZAR_O_RENEGOCIAR", "estado": "ESTIMABLE"}
    return _decision_base(ctx, [{"op": "CREAR", "obj": obj, "objeto": o}], extra)


def r_estimar_funcion(ctx):
    """OLS C = F + v q sobre historia declarada; resultado SUPUESTO, no persiste cancelabilidad."""
    emp = ctx.emp()
    ctx.exigir("PERFIL_CALCULAR", emp)
    hist = ctx.body.get("historia") or []
    pts = [(num(h.get("q"), "q", 0), num(h.get("costo"), "costo", 0)) for h in hist]
    n = len(pts)
    if n < 6:
        return {"estado": "NO_ESTIMABLE", "motivo": f"historia insuficiente (n={n} < 6)", "n": n}
    mq = sum(q for q, _ in pts) / n
    mc = sum(c for _, c in pts) / n
    sxx = sum((q - mq) ** 2 for q, _ in pts)
    if sxx == 0:
        return {"estado": "NO_ESTIMABLE", "motivo": "sin variación de q", "n": n}
    v = sum((q - mq) * (c - mc) for q, c in pts) / sxx
    F = mc - v * mq
    sst = sum((c - mc) ** 2 for _, c in pts)
    sse = sum((c - F - v * q) ** 2 for q, c in pts)
    r2 = 1 - sse / sst if sst else Fraction(1)
    return {"estado": "ESTIMADO", "F": F, "v": v, "r2": r2, "n": n, "rango_q": [min(q for q, _ in pts), max(q for q, _ in pts)],
            "clase_dato": "SUPUESTO", "advertencias": [
                "La regresión describe covariación histórica en el rango observado; no demuestra liberabilidad ni derecho a cancelar.",
                "F estimado no es costo fijo contractual; extrapolar fuera del rango exige fundamento técnico."]}


RUTAS = [
    Ruta("POST", "/api/superior/perfil/objeto", lambda c: crud_guardar(c, T_OBJ, _val_objeto, "PERFIL_CALCULAR"), "PERFIL_CALCULAR",
         "Objeto de costo con demanda futura y ruta de actividades"),
    Ruta("POST", "/api/superior/perfil/actividad", lambda c: crud_guardar(c, T_ACT, _val_actividad, "PERFIL_CALCULAR", "CONFIGURACION"),
         "PERFIL_CALCULAR", "Actividad con consumo de recursos por unidad"),
    Ruta("POST", "/api/superior/perfil/funcion", lambda c: crud_guardar(c, T_FUN, _val_funcion, "PERFIL_CALCULAR"),
         "PERFIL_CALCULAR", "Función económica por recurso con fundamento"),
    Ruta("POST", "/api/superior/perfil/anular", lambda c: crud_anular(c, {T_OBJ, T_ACT, T_FUN}, "PERFIL_CALCULAR"), "PERFIL_CALCULAR",
         "Anular elemento del modelo"),
    Ruta("POST", "/api/superior/perfil/revertir", lambda c: crud_revertir(c, {T_OBJ, T_ACT, T_FUN}, "PERFIL_CALCULAR"),
         "PERFIL_CALCULAR", "Revertir elemento del modelo"),
    Ruta("GET", "/api/superior/perfil/modelo", lambda c: crud_listar(c, c.q("tabla", T_OBJ)) if c.q("tabla", T_OBJ) in
         (T_OBJ, T_ACT, T_FUN, T_ALT) else (_ for _ in ()).throw(ErrorValidacion("TABLA_NO_PERMITIDA", "tabla")), "LEER",
         "Consultar modelo"),
    Ruta("POST", "/api/superior/perfil/evaluar", r_evaluar, "PERFIL_CALCULAR", "Base futura vs alternativa futura (sellada)"),
    Ruta("GET", "/api/superior/perfil/tabla", r_tabla, "LEER", "Salida recurso×objeto×alternativa×periodo"),
    Ruta("POST", "/api/superior/perfil/decidir/eliminar", r_eliminar, "PERFIL_CALCULAR", "Decidir: eliminar línea"),
    Ruta("POST", "/api/superior/perfil/decidir/fabricar_comprar", r_fabricar_comprar, "PERFIL_CALCULAR", "Decidir: fabricar o comprar"),
    Ruta("POST", "/api/superior/perfil/decidir/pedido_especial", r_pedido_especial, "PERFIL_CALCULAR", "Decidir: pedido especial"),
    Ruta("POST", "/api/superior/perfil/estimar_funcion", r_estimar_funcion, "PERFIL_CALCULAR", "Estimar F+vq desde historia (SUPUESTO)"),
]

PANEL = {
    "id": "perfil", "orden": "02", "titulo": "Perfil económico y evitabilidad",
    "descripcion": "Simule eventos (eliminar, aumentar, sustituir, renegociar…) y compare base futura vs alternativa futura por recurso, objeto y periodo.",
    "acciones": [
        {"titulo": "Evaluar alternativa", "metodo": "POST", "ruta": "/api/superior/perfil/evaluar",
         "ejemplo": {"emp": "SYN-METAL", "corte": "2026-01-01", "escenario": "SHOCK", "periodos": ["2026-02"],
                     "eventos": [{"op": "ELIMINAR", "obj": "PROD-A"}]}},
        {"titulo": "Decidir: eliminar línea", "metodo": "POST", "ruta": "/api/superior/perfil/decidir/eliminar",
         "ejemplo": {"emp": "SYN-METAL", "corte": "2026-01-01", "escenario": "BASE", "periodos": ["2026-02"], "obj": "PROD-A"}},
        {"titulo": "Consultar objetos", "metodo": "GET", "ruta": "/api/superior/perfil/modelo?tabla=PERF_OBJETO"},
    ],
}

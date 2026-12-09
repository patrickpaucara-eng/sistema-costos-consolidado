"""T09 — Diagnóstico de causa raíz de variaciones de costo.

Compara dos estados sellados (base y actual) de la misma empresa: dos periodos de una evaluación,
base vs alternativa, o dos sellos distintos (otro corte/escenario). Por recurso descompone la
variación en efectos exactos a partir del detalle de valorización de T01/T02:

  * volumen   = (Q1 − Q0) × t0              (conceptos con tarifa)
  * precio    = (t1 − t0) × Q1              (cambio de tarifa efectiva)
  * estructura= M1 − M0                     (montos fijos, mínimos no consumidos, bloques, escalones)
  * regimen   = concepto que aparece o desaparece (p. ej., excedente spot, contrato vencido)
  * residual  = ΔC − Σ efectos              (explícito; ≠ 0 delata detalle incompleto)

Cada causa lleva su nivel de evidencia (OBSERVACION, ASOCIACION_MODELO, MECANISMO_DOCUMENTADO,
HIPOTESIS_NO_CONFIRMADA, DATO_FALTANTE) y la medición que permitiría contrastarla. Ninguna
asociación se presenta como causalidad. El resultado se sella (DIAGNOSTICO) y se exporta tal cual.
"""
from __future__ import annotations

import csv
import io
import json
from fractions import Fraction

from .nucleo.fechas import periodo
from .nucleo.numeros import ErrorValidacion, a_json, codigo, opcion, texto
from .nucleo.servidor import Ruta

T_DIAG = "DIAGNOSTICO"
LADOS = ("BASE", "ALTERNATIVA")
EVIDENCIA_ORDEN = ["OBSERVACION", "MECANISMO_DOCUMENTADO", "ASOCIACION_MODELO", "ASOCIACION_ESTADISTICA",
                   "HIPOTESIS_NO_CONFIRMADA", "DATO_FALTANTE"]
FIJOS = {"monto_fijo", "fijo", "activacion", "bloques", "escalones", "minimo_no_consumido"}
MEDICION = {
    "volumen": "Medir el consumo real de {rec} por objeto/orden en {per} (partes de horas, consumos de almacén) y compararlo con la demanda del modelo.",
    "precio": "Contrastar la tarifa efectiva de {rec} con facturas/órdenes de compra de {per} y la vigencia del contrato a esa fecha.",
    "estructura": "Verificar en el contrato o acta la capacidad contratada, mínimos y montos fijos de {rec} vigentes en {per}.",
    "regimen": "Confirmar con el documento fuente el cambio de régimen de {rec} (vencimiento, excedente, nueva condición) en {per}.",
    "residual": "Revisar el detalle de valorización de {rec}: hay variación no explicada por conceptos comparables.",
    "faltante": "Registrar el dato que falta para valorar {rec} en {per} (tarifa, función o condición vigente).",
}


def _F(x):
    return None if x is None else (x if isinstance(x, Fraction) else Fraction(str(x)))


# ----------------------------------------------------------------------------- extracción de un lado
def _lado(alm, emp, spec, campo):
    if not isinstance(spec, dict):
        raise ErrorValidacion("CAMPO_REQUERIDO", f"{campo}: objeto {{sello, periodo, lado}}", campo=campo)
    h = spec.get("sello")
    s = alm.leer_sello(h) if isinstance(h, str) else None
    if s is None or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", f"{campo}: sello inexistente para la empresa", campo=campo)
    if s["tipo"] not in ("PERF_EVALUACION", "COTIZACION"):
        raise ErrorValidacion("FUENTE_NO_SOPORTADA", f"{campo}: tipo {s['tipo']} no comparable", campo=campo)
    per = periodo(spec.get("periodo"), f"{campo}.periodo")
    lado = opcion(spec.get("lado", "BASE"), f"{campo}.lado", LADOS)
    c = s["contenido"]
    if "detalle" in c:  # evaluación multi-escenario
        esc = codigo(spec.get("escenario"), f"{campo}.escenario")
        if esc not in c["detalle"]:
            raise ErrorValidacion("NO_EXISTE", f"{campo}: escenario {esc} no evaluado", campo=campo)
        c = c["detalle"][esc]
    suf = "base" if lado == "BASE" else "alt"
    recursos = {}
    for f in c.get("recursos", []):
        if f["periodo"] != per:
            continue
        if f.get("estado", "ESTIMABLE") != "ESTIMABLE":
            recursos[f["rec"]] = {"estado": "NO_ESTIMABLE", "motivo": f.get("motivo")}
            continue
        recursos[f["rec"]] = {"estado": "ESTIMABLE", "costo": _F(f[f"costo_{suf}"]), "q": _F(f[f"q_{suf}"]),
                              "detalle": f.get(f"detalle_{suf}"), "regimen": f.get(f"regimen_{suf}"),
                              "fuentes": f.get("fuentes", []), "objetos": {}}
    for x in c.get("objetos", []):
        if x["periodo"] == per and x["rec"] in recursos and recursos[x["rec"]]["estado"] == "ESTIMABLE":
            recursos[x["rec"]]["objetos"][x["obj"]] = _F(x[f"q_{suf}"])
    if not recursos:
        raise ErrorValidacion("SIN_DATOS", f"{campo}: el sello no tiene recursos en {per}", campo=campo)
    return {"sello": h, "tipo": s["tipo"], "periodo": per, "lado": lado, "corte": c.get("corte"),
            "escenario": c.get("escenario"), "recursos": recursos}


def _partes(det):
    """concepto → {tipo TASA|FIJO, q, m}; separa el mínimo no consumido de la tarifa."""
    out = {}

    def add(c, tipo, m, q=None):
        p = out.setdefault(c, {"tipo": tipo, "q": Fraction(0), "m": Fraction(0)})
        p["m"] += m
        if q is not None:
            p["q"] += q
    for x in det or []:
        c, m = x["concepto"], _F(x["monto"])
        if c == "tarifa":
            cons, t = _F(x.get("consumo", 0)), _F(x["tarifa"])
            add("tarifa", "TASA", cons * t, cons)
            if m != cons * t:
                add("minimo_no_consumido", "FIJO", m - cons * t)
        elif c in FIJOS or "tarifa" not in x and "cantidad" not in x:
            add(c, "FIJO", m)
        else:
            add(c, "TASA", m, _F(x.get("cantidad", 0)))
    return out


def _efectos_recurso(rec, b, a):
    """Efectos exactos por concepto; si falta detalle, descomposición por costo unitario medio."""
    efs = []
    dC = a["costo"] - b["costo"]
    if b.get("detalle") is not None and a.get("detalle") is not None:
        pb, pa = _partes(b["detalle"]), _partes(a["detalle"])
        for c in sorted(set(pb) | set(pa)):
            x0, x1 = pb.get(c), pa.get(c)
            if x0 and x1 and x0["tipo"] == x1["tipo"] == "TASA":
                if x0["q"] > 0:
                    t0 = x0["m"] / x0["q"]
                    vol = (x1["q"] - x0["q"]) * t0
                    efs.append({"efecto": "volumen", "concepto": c, "aporte": vol, "q0": x0["q"], "q1": x1["q"], "t0": t0})
                    efs.append({"efecto": "precio", "concepto": c, "aporte": x1["m"] - x0["m"] - vol,
                                "t0": t0, "t1": x1["m"] / x1["q"] if x1["q"] else None, "q1": x1["q"]})
                else:
                    efs.append({"efecto": "volumen", "concepto": c, "aporte": x1["m"] - x0["m"], "q0": x0["q"], "q1": x1["q"]})
            elif x0 and x1:
                efs.append({"efecto": "estructura", "concepto": c, "aporte": x1["m"] - x0["m"], "m0": x0["m"], "m1": x1["m"]})
            else:
                x = x0 or x1
                efs.append({"efecto": "estructura" if x["tipo"] == "FIJO" else "regimen", "concepto": c,
                            "aporte": (x1["m"] if x1 else 0) - (x0["m"] if x0 else 0),
                            "cambio": "NUEVO" if x1 else "ELIMINADO"})
        metodo = "DETALLE_POR_CONCEPTO"
    else:
        q0, q1 = b["q"], a["q"]
        if q0 > 0:
            u0 = b["costo"] / q0
            efs.append({"efecto": "volumen", "concepto": "unitario_medio", "aporte": (q1 - q0) * u0, "q0": q0, "q1": q1, "t0": u0})
            efs.append({"efecto": "precio", "concepto": "unitario_medio", "aporte": dC - (q1 - q0) * u0,
                        "nota": "mezcla tarifa y absorción de fijos: la fuente no trae detalle por concepto"})
        else:
            efs.append({"efecto": "volumen", "concepto": "unitario_medio", "aporte": dC, "q0": q0, "q1": q1})
        metodo = "COSTO_UNITARIO_MEDIO"
    efs = [e for e in efs if e["aporte"] != 0 or e["efecto"] in ("volumen",) and e.get("q0") != e.get("q1")]
    residual = dC - sum((e["aporte"] for e in efs), Fraction(0))
    return efs, residual, metodo


def _objetos_volumen(rec, b, a, aporte_vol):
    """Asociación (modelo) del efecto volumen a objetos según su cambio de demanda del recurso."""
    objs = sorted(set(b["objetos"]) | set(a["objetos"]))
    deltas = {o: a["objetos"].get(o, 0) - b["objetos"].get(o, 0) for o in objs}
    dq = sum(deltas.values(), Fraction(0))
    out = []
    for o, d in deltas.items():
        if d == 0:
            continue
        out.append({"objeto": o, "delta_q": d,
                    "aporte": aporte_vol * d / dq if dq != 0 and all((x >= 0) == (dq >= 0) for x in deltas.values() if x) else None})
    if out and any(x["aporte"] is None for x in out):
        for x in out:
            x["aporte"] = None
            x["nota"] = "cambios de demanda de signo opuesto: efecto mezcla, sin reparto monetario aditivo"
    return out


def _pearson(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return float(sxy) / (float(sxx) ** 0.5 * float(syy) ** 0.5)


def diagnosticar(alm, emp, b, recursos=None, hipotesis=None, series=None):
    base, act = _lado(alm, emp, b.get("base"), "base"), _lado(alm, emp, b.get("actual"), "actual")
    if (base["sello"], base["periodo"], base["lado"]) == (act["sello"], act["periodo"], act["lado"]):
        raise ErrorValidacion("COMPARACION_VACIA", "base y actual son el mismo estado", campo="actual")
    universo = sorted(set(base["recursos"]) | set(act["recursos"]))
    if recursos:
        for r in recursos:
            if r not in universo:
                raise ErrorValidacion("AMBITO_INVALIDO", f"recurso {r} sin datos en base ni actual", campo="recursos")
        universo = [r for r in universo if r in recursos]
    causas, faltantes, por_recurso, adv = [], [], [], []
    tot_b = tot_a = Fraction(0)
    residual_total = Fraction(0)
    for rec in universo:
        rb, ra = base["recursos"].get(rec), act["recursos"].get(rec)
        if rb is None or ra is None or rb["estado"] != "ESTIMABLE" or ra["estado"] != "ESTIMABLE":
            motivo = (rb or {}).get("motivo") or (ra or {}).get("motivo") or "recurso ausente en uno de los estados"
            faltantes.append({"recurso": rec, "base": (rb or {}).get("estado", "AUSENTE"), "actual": (ra or {}).get("estado", "AUSENTE"),
                              "motivo": motivo, "evidencia": "DATO_FALTANTE",
                              "medicion_contraste": MEDICION["faltante"].format(rec=rec, per=act["periodo"])})
            continue
        tot_b += rb["costo"]
        tot_a += ra["costo"]
        efs, res, metodo = _efectos_recurso(rec, rb, ra)
        residual_total += res
        por_recurso.append({"recurso": rec, "base": rb["costo"], "actual": ra["costo"], "variacion": ra["costo"] - rb["costo"],
                            "q_base": rb["q"], "q_actual": ra["q"], "regimen_base": rb["regimen"], "regimen_actual": ra["regimen"],
                            "metodo": metodo, "residual": res})
        fuentes = sorted({json.dumps(f, sort_keys=True, ensure_ascii=False) for f in (rb["fuentes"] or []) + (ra["fuentes"] or [])})
        fuentes = [json.loads(f) for f in fuentes]
        for e in efs:
            ef = e["efecto"]
            if ef == "volumen":
                evid = "ASOCIACION_MODELO"
                causa = f"Cambio de cantidad de {rec} ({e.get('q0')}→{e.get('q1')}) en {e['concepto']}"
                mec = "propagación de demanda de objetos/actividades del modelo; no medido"
            elif ef == "precio":
                doc = bool(fuentes) and rb["regimen"] != ra["regimen"] or bool(fuentes) and e.get("t0") != e.get("t1")
                evid = "MECANISMO_DOCUMENTADO" if doc and e["concepto"] != "unitario_medio" else "HIPOTESIS_NO_CONFIRMADA"
                causa = f"Cambio de tarifa efectiva de {rec} en {e['concepto']}" + (
                    f" (régimen {rb['regimen']}→{ra['regimen']})" if rb["regimen"] != ra["regimen"] else "")
                mec = "condición/contrato vigente a la fecha según fuentes registradas" if evid == "MECANISMO_DOCUMENTADO" \
                    else "tarifa media sin detalle por concepto: puede ocultar absorción de fijos"
            elif ef == "estructura":
                evid = "MECANISMO_DOCUMENTADO" if fuentes else "HIPOTESIS_NO_CONFIRMADA"
                causa = f"Cambio en componente fijo/escalonado de {rec}: {e['concepto']}" + (f" ({e['cambio']})" if e.get("cambio") else "")
                mec = "términos contractuales de capacidad, mínimos o montos fijos"
            else:
                evid = "MECANISMO_DOCUMENTADO" if fuentes else "HIPOTESIS_NO_CONFIRMADA"
                causa = f"Cambio de régimen de {rec}: concepto {e['concepto']} {e['cambio']}"
                mec = "aparición/desaparición de condición (vencimiento, excedente, nueva tarifa)"
            causas.append({"cod": f"{rec}:{ef}:{e['concepto']}", "recurso": rec, "efecto": ef, "concepto": e["concepto"],
                           "aporte": e["aporte"], "evidencia": evid, "causa": causa, "mecanismo": mec,
                           "fuentes": fuentes if ef != "volumen" else [],
                           "objetos": _objetos_volumen(rec, rb, ra, e["aporte"]) if ef == "volumen" else [],
                           "medicion_contraste": MEDICION[ef].format(rec=rec, per=act["periodo"]),
                           "datos": {k: v for k, v in e.items() if k not in ("efecto", "concepto", "aporte")}})
        if res != 0:
            causas.append({"cod": f"{rec}:residual", "recurso": rec, "efecto": "residual", "concepto": None, "aporte": res,
                           "evidencia": "HIPOTESIS_NO_CONFIRMADA", "causa": f"Variación no explicada de {rec}",
                           "mecanismo": "sin concepto comparable", "fuentes": [], "objetos": [],
                           "medicion_contraste": MEDICION["residual"].format(rec=rec, per=act["periodo"]), "datos": {}})
    variacion = tot_a - tot_b
    suma = sum((c["aporte"] for c in causas if c["efecto"] != "residual"), Fraction(0))
    abs_tot = sum((abs(c["aporte"]) for c in causas), Fraction(0))
    causas.sort(key=lambda c: (-abs(c["aporte"]), EVIDENCIA_ORDEN.index(c["evidencia"]), c["cod"]))
    for i, c in enumerate(causas, 1):
        c["posicion"] = i
        c["participacion_abs"] = abs(c["aporte"]) / abs_tot if abs_tot else None
        c["signo"] = "AUMENTO" if c["aporte"] > 0 else ("REDUCCION" if c["aporte"] < 0 else "MEZCLA")
    # hipótesis declaradas por el usuario: no cuantificadas, no ordenadas por dinero
    hips = []
    for i, h in enumerate(hipotesis or []):
        if not isinstance(h, dict):
            raise ErrorValidacion("HIPOTESIS_INVALIDA", "hipótesis debe ser objeto", campo="hipotesis")
        rec = h.get("recurso")
        hips.append({"cod": codigo(h.get("cod", f"H{i + 1}"), "hipotesis.cod"),
                     "descripcion": texto(h.get("descripcion"), "hipotesis.descripcion", 300), "recurso": rec,
                     "fuente": texto(h.get("fuente"), "hipotesis.fuente", 200, False),
                     "evidencia": "HIPOTESIS_NO_CONFIRMADA", "aporte": None,
                     "relacion_con_variacion": next((c["cod"] for c in causas if c["recurso"] == rec), None) if rec else None,
                     "medicion_contraste": texto(h.get("medicion"), "hipotesis.medicion", 300, False) or
                     "Definir indicador observable antes/después y, si es posible, grupo de comparación no expuesto."})
    # asociaciones estadísticas declaradas (series inductor-costo): nunca causalidad
    asocs = []
    for s in series or []:
        xs = [_F(v) for v in s.get("inductor", [])]
        ys = [_F(v) for v in s.get("costo", [])]
        if len(xs) != len(ys) or len(xs) < 3:
            raise ErrorValidacion("SERIE_INVALIDA", "series inductor/costo de igual longitud ≥ 3", campo="series")
        r = _pearson(xs, ys)
        asocs.append({"cod": codigo(s.get("cod", "SERIE"), "series.cod"), "n": len(xs), "r": r,
                      "evidencia": "ASOCIACION_ESTADISTICA",
                      "lectura": "asociación lineal; no establece causalidad (posibles terceros factores, causalidad inversa, selección)",
                      "contraste": "cambio exógeno o experimento controlado; comparación con grupo no expuesto; "
                                   "medición directa del mecanismo",
                      "estado": "NO_DEFINIDA_VARIANZA_CERO" if r is None else ("INSUFICIENTE_N" if len(xs) < 6 else "CALCULADA")})
    explicado = sum((c["aporte"] for c in causas if c["evidencia"] != "HIPOTESIS_NO_CONFIRMADA"), Fraction(0))
    conc = _conclusion(base, act, variacion, causas, residual_total, faltantes, hips)
    return {"base": {k: base[k] for k in ("sello", "tipo", "periodo", "lado", "corte", "escenario")},
            "actual": {k: act[k] for k in ("sello", "tipo", "periodo", "lado", "corte", "escenario")},
            "ambito": universo, "total": {"base": tot_b, "actual": tot_a, "variacion": variacion},
            "conciliacion": {"suma_efectos": suma, "residual": residual_total, "variacion": variacion,
                             "cuadra": suma + residual_total == variacion,
                             "explicado_con_evidencia": explicado,
                             "regla": "variación = Σ efectos por concepto + residual explícito; recursos con datos faltantes excluidos y listados"},
            "ranking": causas, "por_recurso": por_recurso, "faltantes": faltantes, "hipotesis": hips,
            "asociaciones": asocs, "conclusion": conc, "advertencias": adv,
            "lectura_evidencia": {"OBSERVACION": "hecho medido", "MECANISMO_DOCUMENTADO": "efecto calculado con fuente contractual registrada; no confirmado con medición posterior",
                                  "ASOCIACION_MODELO": "derivado de la propagación del modelo; requiere medición",
                                  "ASOCIACION_ESTADISTICA": "co-movimiento; no causal",
                                  "HIPOTESIS_NO_CONFIRMADA": "explicación candidata sin respaldo suficiente",
                                  "DATO_FALTANTE": "no evaluable sin el dato indicado"}}


def _conclusion(base, act, var, causas, residual, faltantes, hips):
    from .nucleo.numeros import salida
    if not causas and not faltantes:
        return "Sin variación entre los estados comparados en el ámbito."
    top = [c for c in causas if c["efecto"] != "residual"][:3]
    partes = [f"Variación {salida(var)} entre {base['periodo']}/{base['lado']} y {act['periodo']}/{act['lado']}."]
    if top:
        partes.append("Principales efectos: " + "; ".join(
            f"{c['causa']} ({'+' if c['aporte'] > 0 else ''}{salida(c['aporte'])}, {c['evidencia']})" for c in top) + ".")
    partes.append(f"Residual no explicado: {salida(residual)}.")
    if faltantes:
        partes.append(f"Datos faltantes en {len(faltantes)} recurso(s): " + ", ".join(f["recurso"] for f in faltantes) + ".")
    if hips:
        partes.append(f"{len(hips)} hipótesis declaradas sin confirmar (no cuantificadas).")
    partes.append("Ningún efecto calculado es causalidad confirmada: contraste con la medición indicada.")
    return " ".join(partes)


# ----------------------------------------------------------------------------- rutas
def r_causas(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("CALCULAR", emp)
    b = ctx.body
    recs = b.get("recursos")
    if recs is not None and (not isinstance(recs, list) or not all(isinstance(r, str) for r in recs)):
        raise ErrorValidacion("AMBITO_INVALIDO", "recursos debe ser lista de códigos", campo="recursos")
    out = diagnosticar(ctx.almacen, emp, b, recs, b.get("hipotesis"), b.get("series"))
    if b.get("origen_relevancia"):
        out["origen_relevancia"] = b["origen_relevancia"]
    contenido = a_json(out)
    h = ctx.almacen.sellar(T_DIAG, emp, contenido, actor.cod)
    return dict(contenido, sello=h)


def _diag(ctx, emp, h):
    s = ctx.almacen.leer_sello(h or "")
    if s is None or s["tipo"] != T_DIAG or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "diagnóstico inexistente para la empresa", campo="sello")
    return dict(s["contenido"], sello=h)


def r_leer(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return _diag(ctx, emp, ctx.params["huella"])


CAB = ["posicion", "cod", "recurso", "efecto", "concepto", "aporte", "participacion_abs", "signo", "evidencia", "causa",
       "medicion_contraste"]


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    d = _diag(ctx, emp, ctx.q("sello"))
    fmt = opcion(ctx.q("formato", "csv"), "formato", {"csv", "xlsx", "json"})
    filas = [[c.get(k) for k in CAB] for c in d["ranking"]]
    ctx.almacen.sellar("EXPORTACION", emp, {"diagnostico": d["sello"], "formato": fmt, "filas": len(filas)}, actor.cod)
    meta = [("sello", d["sello"]), ("base", json.dumps(d["base"], ensure_ascii=False)), ("actual", json.dumps(d["actual"], ensure_ascii=False)),
            ("variacion", d["total"]["variacion"]), ("suma_efectos", d["conciliacion"]["suma_efectos"]),
            ("residual", d["conciliacion"]["residual"]), ("cuadra", d["conciliacion"]["cuadra"]), ("conclusion", d["conclusion"])]
    if fmt == "json":
        return {"meta": dict(meta), "cabecera": CAB, "filas": filas, "faltantes": d["faltantes"], "hipotesis": d["hipotesis"]}
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        for k, v in meta:
            w.writerow([f"# {k}", v])
        w.writerow(CAB)
        for f in filas:
            w.writerow(["" if x is None else x for x in f])
        for f in d["faltantes"]:
            w.writerow(["", f"{f['recurso']}:faltante", f["recurso"], "faltante", "", "", "", "", "DATO_FALTANTE", f["motivo"], f["medicion_contraste"]])
        for h in d["hipotesis"]:
            w.writerow(["", h["cod"], h.get("recurso") or "", "hipotesis", "", "", "", "", h["evidencia"], h["descripcion"], h["medicion_contraste"]])
        return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "CONCLUSION"
    for k, v in meta:
        ws.append([k, v])
    w = wb.create_sheet("RANKING")
    w.append(CAB)
    for f in filas:
        w.append(f)
    w = wb.create_sheet("FALTANTES_HIPOTESIS")
    w.append(["tipo", "cod", "recurso", "descripcion", "medicion_contraste"])
    for f in d["faltantes"]:
        w.append(["DATO_FALTANTE", f"{f['recurso']}:faltante", f["recurso"], f["motivo"], f["medicion_contraste"]])
    for h in d["hipotesis"]:
        w.append(["HIPOTESIS_NO_CONFIRMADA", h["cod"], h.get("recurso"), h["descripcion"], h["medicion_contraste"]])
    buf = io.BytesIO()
    wb.save(buf)
    return {"_binario": buf.getvalue(), "_ctype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


RUTAS = [
    Ruta("POST", "/api/superior/diagnostico/causas", r_causas, "CALCULAR", "Descompone y clasifica causas de variación (sellado)"),
    Ruta("GET", "/api/superior/diagnostico/exportar", r_exportar, "EXPORTAR", "Exporta ranking y conclusión del diagnóstico"),
    Ruta("GET", "/api/superior/diagnostico/{huella}", r_leer, "LEER", "Lee un diagnóstico sellado"),
]

PANEL = {
    "id": "diagnostico", "orden": "09", "titulo": "Diagnóstico de causas",
    "descripcion": "Base vs actual: efectos de volumen, precio, estructura y régimen con conciliación y residual; "
                   "evidencia y medición para contrastar. Asociación ≠ causalidad.",
    "acciones": [{"titulo": "Diagnosticar", "metodo": "POST", "ruta": "/api/superior/diagnostico/causas",
                  "ejemplo": {"emp": "SYN-METAL", "base": {"sello": "<sello PERF_EVALUACION>", "periodo": "2026-02", "lado": "BASE"},
                              "actual": {"sello": "<mismo sello>", "periodo": "2026-02", "lado": "ALTERNATIVA"},
                              "hipotesis": [{"descripcion": "rotación de soldadores", "recurso": "SOLDADOR"}]}}],
}

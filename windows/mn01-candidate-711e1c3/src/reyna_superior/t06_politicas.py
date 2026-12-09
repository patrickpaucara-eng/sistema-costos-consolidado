"""T06 — Políticas dinámicas y universalidad adaptativa (SUP01+SUP04).

Política = objeto versionado y contextual: propósito, alcance (contexto en que aplica), criterio, parámetros,
fuente, vigencia, condiciones de activación, evidencia de evaluación, plan de reversa y estado
(PROPUESTA → VALIDADA → APROBADA [vigente] → DEGRADADA / REEMPLAZADA / REVERTIDA).
  * Inventario de reglas existentes: adaptables (k ATR=5, umbral de relevancia 10%, ventanas N5 12+6+6/5%,
    n mínimo ATR 6) vs restricciones inviolables (REAL, permisos/host, segregación, sellos, guardas contables,
    C39/MN02, P1, DBD/MCD): estas no se proponen ni se cambian aquí (POLITICA_PROTEGIDA).
  * Evaluación con información conocida al corte (sin fuga) y error fuera de muestra con origen móvil sobre
    los mismos puntos para la política actual y la candidata; criterio económico/pérdida declarada; margen de
    mejora (histéresis) y ventana de estabilidad contra oscilación; detección de cambio de régimen; el R² es
    solo informativo. Con datos insuficientes: CONSERVAR_ACTUAL. Con resultados no observados (pedidos
    rechazados): NO_CONCLUYENTE_SESGO_SELECCION.
  * Activación automática solo dentro de una delegación documentada y sus límites; cambios materiales o sin
    evidencia exigen aprobación humana (segregada). Monitoreo de degradación y reversa a la política anterior.
  * Selección contextual: la política vigente más específica cuyo alcance coincide con el contexto; T04 la
    consume mediante su punto de extensión (PROVEEDORES_POLITICA). Las decisiones previas conservan la política
    con la que se emitieron.
"""
from __future__ import annotations

import json
from datetime import date
from fractions import Fraction

from .nucleo.numeros import ErrorValidacion, num, num_opt, texto, codigo, opcion, salida, a_json
from .nucleo.fechas import fecha, fecha_opt, periodo, indice_mes
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_listar
from .nucleo.huella import huella
from . import t01_ambiente as T01

T_POL, T_DEL, T_EVA = "POLITICA", "DELEGACION", "EVALUACION_POLITICA"
PROPOSITOS = {"ADMISION_PEDIDO", "ATR_K", "RELEVANCIA_UMBRAL", "PRONOSTICO_REGLA", "MEDICION_VENTANA", "COTIZACION_MARGEN"}
PROTEGIDOS = {"REAL", "PERMISOS", "SEGREGACION", "SELLOS", "GUARDA_CONTABLE", "C39", "MN02", "P1", "DBD_MCD", "AUTORIZACION"}
VIGENTES = {"APROBADA", "DEGRADADA"}

INVENTARIO = [
    {"regla": "k ATR (mezcla w=n/(n+k))", "valor": 5, "proposito": "ATR_K", "tipo": "ADAPTABLE", "origen": "T03 K_POLITICA_DEFECTO (ID01/ATR)"},
    {"regla": "n mínimo de historia ATR", "valor": 6, "proposito": "ATR_K", "tipo": "ADAPTABLE", "origen": "T03 FAM_N_MIN"},
    {"regla": "umbral de relevancia económica", "valor": 0.10, "proposito": "RELEVANCIA_UMBRAL", "tipo": "ADAPTABLE", "origen": "T10 / inventario V2.1"},
    {"regla": "ventanas N5 base+validación+prueba / tolerancia", "valor": "12+6+6 / 5%", "proposito": "MEDICION_VENTANA",
     "tipo": "ADAPTABLE", "origen": "N5 (inventario V2.1)"},
    {"regla": "margen de mejora para cambiar de política", "valor": 0.05, "proposito": "*", "tipo": "ADAPTABLE", "origen": "T06"},
    {"regla": "políticas DBD y PLAN con vigencia", "valor": None, "proposito": "*", "tipo": "EXTERNA_PENDIENTE_C0",
     "origen": "planeamiento/politicas_vigencia.py (no materializado)"},
] + [{"regla": r, "valor": None, "proposito": p, "tipo": "INVIOLABLE", "origen": "contrato V2.1"} for r, p in (
    ("el overlay no publica REAL", "REAL"), ("actor/permiso resueltos por el host", "PERMISOS"),
    ("segregación de funciones (registra ≠ valida/decide)", "SEGREGACION"), ("sellos inmutables", "SELLOS"),
    ("guardas contables", "GUARDA_CONTABLE"), ("contrato C39 y MN02 protegido", "C39"), ("P1 y DBD/MCD", "P1"))]


# ---------------------------------------------------------------------------- validación
def _params(prop, p):
    if not isinstance(p, dict):
        raise ErrorValidacion("PARAMETROS_INVALIDOS", "POL_PARAMETROS: objeto")
    if prop == "ADMISION_PEDIDO":
        out = {"contribucion_minima": salida(num_opt(p.get("contribucion_minima"), "contribucion_minima", minimo=0)),
               "margen_contribucion_minimo": salida(num_opt(p.get("margen_contribucion_minimo"), "margen_contribucion_minimo", minimo=0, maximo=1))}
        if p.get("margen"):
            m = p["margen"]
            out["margen"] = {"tipo": opcion(m.get("tipo"), "margen.tipo", {"SOBRE_VENTAS", "SOBRE_COSTO"}),
                             "valor": salida(num(m.get("valor"), "margen.valor", 0, 1)),
                             "base_costo": opcion(m.get("base_costo", "COMPLETO"), "margen.base_costo", {"COMPLETO", "RELEVANTE"}),
                             "fuente": texto(m.get("fuente", "política"), "margen.fuente", 200)}
        return out
    if prop == "ATR_K":
        return {"k": salida(num(p.get("k"), "k", 0))}
    if prop == "RELEVANCIA_UMBRAL":
        return {"umbral": salida(num(p.get("umbral"), "umbral", 0, 1))}
    if prop == "PRONOSTICO_REGLA":
        met = opcion(p.get("metodo"), "metodo", {"ULTIMO", "MEDIA_MOVIL", "SUAVIZADO"})
        out = {"metodo": met}
        if met == "MEDIA_MOVIL":
            out["ventana"] = int(num(p.get("ventana"), "ventana", 1, 60))
        if met == "SUAVIZADO":
            out["alfa"] = salida(num(p.get("alfa"), "alfa", 0, 1, permitir_cero=False))
        return out
    if prop == "MEDICION_VENTANA":
        return {k: int(num(p.get(k), k, 1, 120)) for k in ("base", "validacion", "prueba")} | \
               {"tolerancia": salida(num(p.get("tolerancia"), "tolerancia", 0, 1))}
    return {"tipo": opcion(p.get("tipo"), "tipo", {"SOBRE_VENTAS", "SOBRE_COSTO"}), "valor": salida(num(p.get("valor"), "valor", 0, 1))}


def _val_politica(ctx, emp, cod, d):
    prop = texto(d.get("POL_PROPOSITO"), "POL_PROPOSITO", 40)
    if prop in PROTEGIDOS:
        raise ErrorValidacion("POLITICA_PROTEGIDA", f"{prop} es una restricción inviolable: no se adapta desde el overlay")
    prop = opcion(prop, "POL_PROPOSITO", PROPOSITOS)
    previa = ctx.almacen.vigente(T_POL, emp, cod)
    if previa and previa["datos"]["POL_ESTADO"] not in ("PROPUESTA", "RECHAZADA"):
        raise ErrorValidacion("POLITICA_NO_EDITABLE", f"{cod} está {previa['datos']['POL_ESTADO']}: proponga una nueva política (se conserva la original)")
    alc = d.get("POL_ALCANCE") or {}
    if not isinstance(alc, dict):
        raise ErrorValidacion("ALCANCE_INVALIDO", "POL_ALCANCE: objeto {clave: valor}")
    desde = fecha(d.get("POL_DESDE"), "POL_DESDE")
    hasta = fecha_opt(d.get("POL_HASTA"), "POL_HASTA")
    if hasta and hasta < desde:
        raise ErrorValidacion("RANGO_INVALIDO", "POL_HASTA < POL_DESDE")
    return {"POL_PROPOSITO": prop, "POL_ALCANCE": {codigo(k, "alcance.clave", 30): texto(str(v), "alcance.valor", 60) for k, v in alc.items()},
            "POL_CRITERIO": texto(d.get("POL_CRITERIO"), "POL_CRITERIO", 300), "POL_PARAMETROS": _params(prop, d.get("POL_PARAMETROS")),
            "POL_FUENTE": texto(d.get("POL_FUENTE"), "POL_FUENTE", 200), "POL_DESDE": desde.isoformat(),
            "POL_HASTA": hasta.isoformat() if hasta else None, "POL_FEC_CON": fecha(d.get("POL_FEC_CON"), "POL_FEC_CON").isoformat(),
            "POL_ACTIVACION": d.get("POL_ACTIVACION") or {}, "POL_MATERIAL": bool(d.get("POL_MATERIAL", False)),
            "POL_REVERSA": texto(d.get("POL_REVERSA"), "POL_REVERSA", 300), "POL_ESTADO": "PROPUESTA",
            "POL_PROPUESTA_POR": ctx.actor.cod, "POL_EVIDENCIA": None, "POL_ANTERIOR": None, "POL_ACTIVADA_POR": None}


def r_proponer(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_PROPONER", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    if not isinstance(b.get("datos"), dict):
        raise ErrorValidacion("DATOS_REQUERIDOS", "datos")
    d = _val_politica(ctx, emp, cod, b["datos"])
    return ctx.almacen.guardar(T_POL, emp, cod, d, actor.cod, motivo=texto(b.get("motivo", "propuesta"), "motivo", 300),
                               clase_dato="CONFIGURACION")


# ---------------------------------------------------------------------------- evaluadores
def _pron(params, ys):
    m = params["metodo"]
    if m == "ULTIMO":
        return ys[-1]
    if m == "MEDIA_MOVIL":
        w = params["ventana"]
        return sum(ys[-w:]) / len(ys[-w:])
    a = Fraction(str(params["alfa"]))
    lv = ys[0]
    for y in ys[1:]:
        lv = a * y + (1 - a) * lv
    return lv


def _req(params):
    return {"ULTIMO": 1, "MEDIA_MOVIL": params.get("ventana", 1), "SUAVIZADO": 2}[params["metodo"]]


def _serie(datos, corte):
    pts, exc = [], 0
    for i, x in enumerate(datos.get("serie") or []):
        t = periodo(x.get("t"), f"serie[{i}].t")
        fc = fecha(x.get("fec_con"), f"serie[{i}].fec_con")
        if fc > corte:
            exc += 1
            continue
        pts.append((t, num(x.get("y"), f"serie[{i}].y")))
    pts.sort(key=lambda p: indice_mes(p[0]))
    return pts, exc


def _r2(y, yh):
    my = sum(y) / len(y)
    sst = sum((v - my) ** 2 for v in y)
    return None if not sst else 1 - sum((a - b) ** 2 for a, b in zip(y, yh)) / sst


def evaluar_pronostico(p_act, p_cand, pts, desde_t=None):
    t0 = max(_req(p_act), _req(p_cand))
    ys = [y for _, y in pts]
    filas = []
    for i in range(t0, len(pts)):
        if desde_t and indice_mes(pts[i][0]) <= indice_mes(desde_t):
            continue
        fa, fc = _pron(p_act, ys[:i]), _pron(p_cand, ys[:i])
        filas.append({"t": pts[i][0], "y": ys[i], "pred_actual": fa, "pred_candidata": fc,
                      "perdida_actual": abs(ys[i] - fa), "perdida_candidata": abs(ys[i] - fc)})
    return filas


def evaluar_atr_k(alm, emp, datos, k_act, k_cand, corte):
    from . import t03_ingenieria as T03
    fam = alm.vigente(T03.T_FAM, emp, codigo(datos.get("fam"), "datos.fam"))
    if fam is None:
        raise ErrorValidacion("FAMILIA_INEXISTENTE", datos.get("fam"))
    regla = next((r for r in fam["datos"]["FAM_REGLAS"] if r["cod"] == datos.get("regla")), None)
    if regla is None:
        raise ErrorValidacion("REGLA_INEXISTENTE", str(datos.get("regla")))
    fam_atr = {a["cod"]: a for a in fam["datos"]["FAM_ATRIBUTOS"]}
    hist, _ = T01.conocido_al_corte(alm, T03.T_HIS, emp, corte, "HAT_FEC_CON")
    obs = sorted([h for h in hist if h["datos"]["HAT_FAM"] == fam["cod"] and regla["cod"] in h["datos"]["HAT_REAL"]],
                 key=lambda h: h["datos"]["HAT_FEC_CIERRE"])
    n_min = fam["datos"]["FAM_N_MIN"]
    filas = []
    for i in range(n_min, len(obs)):
        h = obs[i]["datos"]
        u = h.get("HAT_CANTIDAD", 1)
        q_ing = T03.ingenieria_regla(regla, fam_atr, h["HAT_ITEMS"], h["HAT_ATR_PEDIDO"], u)["neto"]
        y = Fraction(str(h["HAT_REAL"][regla["cod"]]))
        pred = {}
        for nombre, k in (("actual", k_act), ("candidata", k_cand)):
            apr = T03.aprender_regla(regla, fam_atr, obs[:i], k, n_min)
            if apr["estado"] != "AJUSTADA":
                pred[nombre] = q_ing
                continue
            f = T03._formas_candidatas(regla, fam_atr)[apr["elegida"]]
            xs = T03.regresores(f, fam_atr, h["HAT_ITEMS"], h["HAT_ATR_PEDIDO"], u)
            qh = sum(b * x for b, x in zip(apr["formas"][apr["elegida"]]["beta"], xs))
            pred[nombre] = apr["w"] * qh + (1 - apr["w"]) * q_ing
        filas.append({"t": h["HAT_FEC_CIERRE"], "y": y, "pred_actual": pred["actual"], "pred_candidata": pred["candidata"],
                      "perdida_actual": abs(y - pred["actual"]), "perdida_candidata": abs(y - pred["candidata"])})
    return filas


def evaluar_admision(alm, emp, p_act, p_cand):
    from . import t05_conocimiento as T05
    obs = T05.salida_conocimiento(alm, emp, "COTIZACION")
    res = {"actual": Fraction(0), "candidata": Fraction(0)}
    no_obs = 0
    filas = []
    for o in obs:
        esp = Fraction(str(o["esperado"])) if o["elegida"] == "ACEPTAR" else None
        fila = {"t": o["corte"], "cod": o["cod"], "elegida": o["elegida"], "medido": o["medido"]}
        for nombre, p in (("actual", p_act), ("candidata", p_cand)):
            cmin = Fraction(str(p.get("contribucion_minima") or 0))
            # contribución esperada del pedido (de la alternativa ACEPTAR) no disponible si fue rechazado:
            if o["elegida"] != "ACEPTAR":
                fila[f"acepta_{nombre}"] = None
                continue
            acepta = esp >= cmin
            fila[f"acepta_{nombre}"] = acepta
            res[nombre] += Fraction(str(o["medido"])) if acepta else 0
        if o["elegida"] != "ACEPTAR":
            no_obs += 1
        filas.append(fila)
    return filas, res, no_obs


def r_evaluar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_PROPONER", emp)
    b = ctx.body
    alm = ctx.almacen
    cand = alm.vigente(T_POL, emp, codigo(b.get("candidata"), "candidata"))
    if cand is None:
        raise ErrorValidacion("NO_EXISTE", "política candidata")
    cd = cand["datos"]
    prop = cd["POL_PROPOSITO"]
    corte = fecha(b.get("corte"), "corte")
    act_ref = None
    if b.get("actual"):
        act = alm.vigente(T_POL, emp, codigo(b["actual"], "actual"))
        if act is None or act["datos"]["POL_PROPOSITO"] != prop:
            raise ErrorValidacion("POLITICA_ACTUAL_INVALIDA", "la política actual debe existir y tener el mismo propósito")
        p_act, act_ref = act["datos"]["POL_PARAMETROS"], {"cod": act["cod"], "ver": act["ver"]}
    else:
        p_act = _params(prop, b.get("actual_parametros") or {})
    margen = num(b.get("margen_mejora", "0.05"), "margen_mejora", 0, 1)
    datos = b.get("datos") or {}
    fuente = opcion(datos.get("fuente"), "datos.fuente", {"SERIE", "HISTORIA_ATR", "DIARIO"})
    out = {"candidata": {"cod": cand["cod"], "ver": cand["ver"]}, "actual": act_ref or {"parametros": p_act},
           "proposito": prop, "corte": corte.isoformat(), "fuente_datos": fuente, "margen_mejora": margen}
    n_min = int(num(b.get("n_min", 8), "n_min", 3))
    if fuente == "DIARIO":
        if prop != "ADMISION_PEDIDO":
            raise ErrorValidacion("FUENTE_NO_APLICABLE", "DIARIO evalúa políticas de admisión")
        filas, res, no_obs = evaluar_admision(alm, emp, p_act, cd["POL_PARAMETROS"])
        out.update(filas=filas, resultado_economico=res, no_observados=no_obs, n=len(filas))
        if len(filas) < n_min:
            out["recomendacion"] = "INSUFICIENTE_CONSERVAR_ACTUAL"
        elif no_obs:
            out["recomendacion"] = "NO_CONCLUYENTE_SESGO_SELECCION"
            out["motivo"] = f"{no_obs} pedidos rechazados sin resultado observado: no se infiere su contrafactual"
        else:
            mejor = res["candidata"] > res["actual"] * (1 + margen) if res["actual"] > 0 else res["candidata"] > res["actual"]
            out["recomendacion"] = "CAMBIAR" if mejor else "MANTENER"
    else:
        if fuente == "SERIE":
            if prop != "PRONOSTICO_REGLA":
                raise ErrorValidacion("FUENTE_NO_APLICABLE", "SERIE evalúa reglas de pronóstico")
            pts, exc = _serie(datos, corte)
            out["excluidos_por_fec_con_posterior"] = exc
            filas = evaluar_pronostico(p_act, cd["POL_PARAMETROS"], pts)
        else:
            if prop != "ATR_K":
                raise ErrorValidacion("FUENTE_NO_APLICABLE", "HISTORIA_ATR evalúa k ATR")
            filas = evaluar_atr_k(alm, emp, datos, Fraction(str(p_act["k"])), Fraction(str(cd["POL_PARAMETROS"]["k"])), corte)
        n = len(filas)
        out["n"] = n
        out["filas"] = filas
        if n:
            ma = sum(f["perdida_actual"] for f in filas) / n
            mc = sum(f["perdida_candidata"] for f in filas) / n
            tercio = max(3, n // 3)
            rec = filas[-tercio:]
            ma_r = sum(f["perdida_actual"] for f in rec) / len(rec)
            mc_r = sum(f["perdida_candidata"] for f in rec) / len(rec)
            prev = filas[:-tercio]
            ma_p = sum(f["perdida_actual"] for f in prev) / len(prev) if len(prev) >= 3 else None
            out.update(mae_actual=ma, mae_candidata=mc, mae_actual_reciente=ma_r, mae_candidata_reciente=mc_r,
                       r2_informativo={"actual": _r2([f["y"] for f in filas], [f["pred_actual"] for f in filas]),
                                       "candidata": _r2([f["y"] for f in filas], [f["pred_candidata"] for f in filas])},
                       cambio_regimen={"detectado": bool(ma_p and ma_r >= Fraction(3, 2) * ma_p),
                                       "mae_previo": ma_p, "mae_reciente": ma_r,
                                       "criterio": "MAE reciente ≥ 1.5 × MAE previo de la política actual (n ≥ 3 por ventana)"})
        if n < n_min:
            out["recomendacion"] = "INSUFICIENTE_CONSERVAR_ACTUAL"
        elif out["mae_candidata"] < out["mae_actual"] * (1 - margen) and out["mae_candidata_reciente"] <= out["mae_actual_reciente"]:
            out["recomendacion"] = "CAMBIAR"
        else:
            out["recomendacion"] = "MANTENER"
    # estabilidad: no oscilar si la actual se activó hace poco (salvo degradación)
    if out["recomendacion"] == "CAMBIAR" and act_ref:
        act = alm.vigente(T_POL, emp, act_ref["cod"])
        dias = int(num(b.get("ventana_estabilidad_dias", 90), "ventana_estabilidad_dias", 0))
        act_desde = date.fromisoformat(act["datos"]["POL_DESDE"])
        if act["datos"]["POL_ESTADO"] == "APROBADA" and (corte - act_desde).days < dias:
            out["recomendacion"] = "MANTENER_POR_ESTABILIDAD"
    out["criterio"] = "error/resultado fuera de muestra con datos conocidos al corte; R² solo informativo"
    res_json = a_json(out)
    ev_cod = f"EVA-{cand['cod']}-{huella(res_json)[:10]}"
    alm.guardar(T_EVA, emp, ev_cod, res_json, actor.cod, motivo="evaluación de política", clase_dato="ESCENARIO")
    sello = alm.sellar("EVALUACION_POLITICA", emp, res_json, actor.cod)
    evid = {"evaluacion": ev_cod, "sello": sello, "recomendacion": out["recomendacion"],
            "mae_candidata": res_json.get("mae_candidata"), "corte": corte.isoformat()}
    nd = dict(cd, POL_EVIDENCIA=evid, POL_ESTADO="VALIDADA" if out["recomendacion"] == "CAMBIAR" else cd["POL_ESTADO"])
    if cd["POL_ESTADO"] in ("PROPUESTA", "VALIDADA"):
        alm.guardar(T_POL, emp, cand["cod"], nd, actor.cod, motivo=f"evaluación: {out['recomendacion']}", clase_dato="CONFIGURACION",
                    esperado_ver=cand["ver"])
    return dict(res_json, evaluacion=ev_cod, sello=sello)


# ---------------------------------------------------------------------------- activación, delegación, monitoreo, reversa
def r_delegacion(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_APROBAR", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    d = b.get("datos") or {}
    prop = opcion(d.get("DEL_PROPOSITO"), "DEL_PROPOSITO", PROPOSITOS)
    lim = {}
    for k, v in (d.get("DEL_LIMITES") or {}).items():
        if not isinstance(v, list) or len(v) != 2:
            raise ErrorValidacion("LIMITES_INVALIDOS", f"{k}: [min, max]")
        lim[codigo(k, "limite")] = [salida(num(v[0], f"{k}.min")), salida(num(v[1], f"{k}.max"))]
    datos = {"DEL_PROPOSITO": prop, "DEL_LIMITES": lim, "DEL_METODOS": d.get("DEL_METODOS"),
             "DEL_CAMBIO_MAX_REL": salida(num(d.get("DEL_CAMBIO_MAX_REL", 1), "DEL_CAMBIO_MAX_REL", 0)),
             "DEL_DESDE": fecha(d.get("DEL_DESDE"), "DEL_DESDE").isoformat(), "DEL_HASTA": fecha(d.get("DEL_HASTA"), "DEL_HASTA").isoformat(),
             "DEL_FUENTE": texto(d.get("DEL_FUENTE"), "DEL_FUENTE", 200), "DEL_OTORGADA_POR": actor.cod}
    return ctx.almacen.guardar(T_DEL, emp, cod, datos, actor.cod, motivo=texto(b.get("motivo"), "motivo", 300), clase_dato="CONFIGURACION")


def _delegacion_cubre(alm, emp, pd, previa, hoy):
    for f in alm.listar(T_DEL, emp):
        d = f["datos"]
        if d["DEL_PROPOSITO"] != pd["POL_PROPOSITO"] or not (d["DEL_DESDE"] <= hoy <= d["DEL_HASTA"]) or pd["POL_MATERIAL"]:
            continue
        p = pd["POL_PARAMETROS"]
        if d.get("DEL_METODOS") and p.get("metodo") not in d["DEL_METODOS"]:
            continue
        ok = True
        for k, (lo, hi) in d["DEL_LIMITES"].items():
            if k in p and p[k] is not None and not (Fraction(str(lo)) <= Fraction(str(p[k])) <= Fraction(str(hi))):
                ok = False
        if previa is not None:
            for k, v in p.items():
                pv = previa["datos"]["POL_PARAMETROS"].get(k)
                if isinstance(v, (int, float)) and isinstance(pv, (int, float)) and pv:
                    if abs(Fraction(str(v)) - Fraction(str(pv))) / abs(Fraction(str(pv))) > Fraction(str(d["DEL_CAMBIO_MAX_REL"])):
                        ok = False
        if ok:
            return f
    return None


def _vigente_mismo_alcance(alm, emp, pd, excluir):
    for f in alm.listar(T_POL, emp):
        d = f["datos"]
        if f["cod"] != excluir and d["POL_ESTADO"] in VIGENTES and d["POL_PROPOSITO"] == pd["POL_PROPOSITO"] \
                and d["POL_ALCANCE"] == pd["POL_ALCANCE"]:
            return f
    return None


def r_activar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_PROPONER" if not ctx.actor or not ctx.actor.puede("POL_APROBAR", emp) else "POL_APROBAR", emp)
    b = ctx.body
    alm = ctx.almacen
    f = alm.vigente(T_POL, emp, codigo(b.get("cod"), "cod"))
    if f is None:
        raise ErrorValidacion("NO_EXISTE", "política")
    d = dict(f["datos"])
    if d["POL_ESTADO"] not in ("PROPUESTA", "VALIDADA"):
        raise ErrorValidacion("ESTADO_INVALIDO", f"estado {d['POL_ESTADO']}")
    previa = _vigente_mismo_alcance(alm, emp, d, f["cod"])
    hoy = alm.reloj()[:10]
    humano = actor.puede("POL_APROBAR", emp)
    if humano:
        if d["POL_PROPUESTA_POR"] == actor.cod:
            raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien propone no aprueba")
        just = None
        if d["POL_ESTADO"] != "VALIDADA":
            just = texto(b.get("justificacion"), "justificacion", 400)  # aprobación humana sin evidencia suficiente
        modo = {"modo": "APROBACION_HUMANA", "actor": actor.cod, "actor_origen": actor.origen,
                "sin_evidencia_suficiente": d["POL_ESTADO"] != "VALIDADA", "justificacion": just}
    else:
        if d["POL_ESTADO"] != "VALIDADA":
            raise ErrorValidacion("POLITICA_NO_VALIDADA", "la activación delegada exige evaluación favorable (CAMBIAR)")
        dl = _delegacion_cubre(alm, emp, d, previa, hoy)
        if dl is None:
            raise ErrorValidacion("APROBACION_HUMANA_REQUERIDA",
                                  "sin delegación documentada que cubra propósito, límites y materialidad: se conserva la política previa")
        modo = {"modo": "AUTOMATICA_DENTRO_DE_DELEGACION", "delegacion": {"cod": dl["cod"], "ver": dl["ver"],
                                                                         "otorgada_por": dl["datos"]["DEL_OTORGADA_POR"]},
                "ejecutada_por": actor.cod}
    if previa is not None:
        pdat = dict(previa["datos"], POL_ESTADO="REEMPLAZADA")
        alm.guardar(T_POL, emp, previa["cod"], pdat, actor.cod, motivo=f"reemplazada por {f['cod']}", clase_dato="CONFIGURACION",
                    esperado_ver=previa["ver"])
    d.update(POL_ESTADO="APROBADA", POL_ACTIVADA_POR=modo, POL_ANTERIOR=previa["cod"] if previa else None)
    reg = alm.guardar(T_POL, emp, f["cod"], d, actor.cod, motivo=texto(b.get("motivo", "activación"), "motivo", 300),
                      clase_dato="CONFIGURACION", esperado_ver=f["ver"])
    sello = alm.sellar("ACTIVACION_POLITICA", emp, {"cod": f["cod"], "ver": reg["ver"], "activacion": modo, "anterior": d["POL_ANTERIOR"]},
                       actor.cod)
    return dict(reg, sello=sello)


def r_monitorear(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_PROPONER", emp)
    b = ctx.body
    alm = ctx.almacen
    f = alm.vigente(T_POL, emp, codigo(b.get("cod"), "cod"))
    if f is None or f["datos"]["POL_ESTADO"] not in VIGENTES:
        raise ErrorValidacion("ESTADO_INVALIDO", "solo se monitorean políticas vigentes")
    d = f["datos"]
    if d["POL_PROPOSITO"] != "PRONOSTICO_REGLA":
        raise ErrorValidacion("FUENTE_NO_APLICABLE", "monitoreo en overlay implementado para reglas de pronóstico")
    corte = fecha(b.get("corte"), "corte")
    pts, _ = _serie(b.get("datos") or {}, corte)
    desde = periodo(b.get("desde"), "desde")
    filas = evaluar_pronostico(d["POL_PARAMETROS"], d["POL_PARAMETROS"], pts, desde_t=desde)
    base = (d.get("POL_EVIDENCIA") or {}).get("mae_candidata")
    umbral = num(b.get("umbral_degradacion", "1.5"), "umbral_degradacion", 1)
    n = len(filas)
    mae = sum(x["perdida_actual"] for x in filas) / n if n else None
    out = {"cod": f["cod"], "n_posterior": n, "mae_posterior": mae, "mae_evaluacion": base, "umbral": umbral}
    if n < 3 or base in (None, 0):
        out["estado"] = "INSUFICIENTE"
    elif mae >= umbral * Fraction(str(base)):
        out["estado"] = "DEGRADADA"
        out["recomendacion"] = "REVERTIR_O_REEVALUAR"
        if d["POL_ESTADO"] != "DEGRADADA":
            alm.guardar(T_POL, emp, f["cod"], dict(d, POL_ESTADO="DEGRADADA", POL_MONITOREO=a_json(out)), actor.cod,
                        motivo="degradación detectada", clase_dato="CONFIGURACION", esperado_ver=f["ver"])
    else:
        out["estado"] = "VIGENTE_OK"
    res = a_json(out)
    alm.guardar(T_EVA, emp, f"MON-{f['cod']}-{huella(res)[:10]}", res, actor.cod, motivo="monitoreo", clase_dato="ESCENARIO")
    return res


def r_revertir(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_APROBAR", emp)
    b = ctx.body
    alm = ctx.almacen
    f = alm.vigente(T_POL, emp, codigo(b.get("cod"), "cod"))
    if f is None or f["datos"]["POL_ESTADO"] not in VIGENTES:
        raise ErrorValidacion("ESTADO_INVALIDO", "solo se revierten políticas vigentes")
    motivo = texto(b.get("motivo"), "motivo", 300)
    d = f["datos"]
    alm.guardar(T_POL, emp, f["cod"], dict(d, POL_ESTADO="REVERTIDA"), actor.cod, motivo=motivo, clase_dato="CONFIGURACION",
                esperado_ver=f["ver"])
    restaurada = None
    if d.get("POL_ANTERIOR"):
        a = alm.vigente(T_POL, emp, d["POL_ANTERIOR"])
        if a and a["datos"]["POL_ESTADO"] == "REEMPLAZADA":
            alm.guardar(T_POL, emp, a["cod"], dict(a["datos"], POL_ESTADO="APROBADA"), actor.cod,
                        motivo=f"restaurada por reversa de {f['cod']}", clase_dato="CONFIGURACION", esperado_ver=a["ver"])
            restaurada = a["cod"]
    sello = alm.sellar("REVERSA_POLITICA", emp, {"cod": f["cod"], "restaurada": restaurada, "motivo": motivo}, actor.cod)
    return {"revertida": f["cod"], "restaurada": restaurada, "sello": sello,
            "nota": "efecto prospectivo: decisiones y cotizaciones previas conservan la política con la que se emitieron"}


# ---------------------------------------------------------------------------- selección contextual
def seleccionar(alm, emp, proposito, contexto, corte):
    corte_s = corte.isoformat() if isinstance(corte, date) else str(corte)
    cands = []
    for f in alm.listar(T_POL, emp):
        d = f["datos"]
        if d["POL_PROPOSITO"] != proposito or d["POL_ESTADO"] not in VIGENTES or d["POL_FEC_CON"] > corte_s:
            continue
        if d["POL_DESDE"] > corte_s or (d.get("POL_HASTA") and d["POL_HASTA"] < corte_s):
            continue
        if all(str(contexto.get(k)) == v for k, v in d["POL_ALCANCE"].items()):
            cands.append(f)
    if not cands:
        return None
    f = max(cands, key=lambda x: (len(x["datos"]["POL_ALCANCE"]), x["ts"]))
    d = f["datos"]
    return dict(d["POL_PARAMETROS"], origen="POLITICA_APROBADA", alcance=d["POL_ALCANCE"], estado_politica=d["POL_ESTADO"],
                fuente={"tabla": T_POL, "cod": f["cod"], "ver": f["ver"], "huella": f["huella"]})


def r_seleccionar(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    prop = opcion(ctx.q("proposito"), "proposito", PROPOSITOS)
    try:
        contexto = json.loads(ctx.q("contexto", "{}"))
    except ValueError:
        raise ErrorValidacion("CONTEXTO_INVALIDO", "contexto JSON") from None
    corte = fecha(ctx.q("corte"), "corte")
    s = seleccionar(ctx.almacen, emp, prop, contexto, corte)
    if s is None:
        defecto = [x for x in INVENTARIO if x["proposito"] == prop]
        return {"estado": "SIN_POLITICA_VIGENTE", "defecto_inventario": defecto,
                "nota": "se conserva la regla vigente del inventario; no se crea política por disponer de datos nuevos"}
    return {"estado": "SELECCIONADA", "politica": s}


def r_inventario(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return {"reglas": INVENTARIO, "politicas": [{"cod": f["cod"], "ver": f["ver"], "proposito": f["datos"]["POL_PROPOSITO"],
                                                 "alcance": f["datos"]["POL_ALCANCE"], "estado": f["datos"]["POL_ESTADO"]}
                                                for f in ctx.almacen.listar(T_POL, emp)]}


def iniciar(app):
    try:
        from . import t04_cotizador as T04
    except ImportError:  # T04 no aplicado: la selección queda disponible por su propia ruta
        return
    if not any(getattr(p, "__name__", "") == "_proveedor_t06" for p in T04.PROVEEDORES_POLITICA):
        T04.PROVEEDORES_POLITICA.append(_proveedor_t06)


def _proveedor_t06(alm, emp, proposito, contexto, corte):
    return seleccionar(alm, emp, proposito, contexto, corte)


RUTAS = [
    Ruta("GET", "/api/superior/politicas/inventario", r_inventario, "LEER", "Reglas existentes: adaptables vs inviolables"),
    Ruta("POST", "/api/superior/politicas/proponer", r_proponer, "POL_PROPONER", "Proponer política versionada y contextual"),
    Ruta("POST", "/api/superior/politicas/evaluar", r_evaluar, "POL_PROPONER", "Evaluar candidata vs actual fuera de muestra"),
    Ruta("POST", "/api/superior/politicas/delegacion", r_delegacion, "POL_APROBAR", "Delegación documentada con límites"),
    Ruta("POST", "/api/superior/politicas/activar", r_activar, "POL_PROPONER", "Activar (delegación) o aprobar (humano)"),
    Ruta("POST", "/api/superior/politicas/monitorear", r_monitorear, "POL_PROPONER", "Monitorear degradación"),
    Ruta("POST", "/api/superior/politicas/revertir", r_revertir, "POL_APROBAR", "Revertir y restaurar la anterior"),
    Ruta("GET", "/api/superior/politicas/seleccionar", r_seleccionar, "LEER", "Política vigente para un contexto"),
    Ruta("GET", "/api/superior/politicas/listar", lambda c: crud_listar(c, T_POL), "LEER", "Listar políticas"),
]

PANEL = {
    "id": "politicas", "orden": "06", "titulo": "Políticas dinámicas",
    "descripcion": "Inventario, propuesta, evaluación fuera de muestra, activación (delegada o humana), monitoreo y reversa.",
    "acciones": [
        {"titulo": "Inventario", "metodo": "GET", "ruta": "/api/superior/politicas/inventario"},
        {"titulo": "Listar políticas", "metodo": "GET", "ruta": "/api/superior/politicas/listar"},
    ],
}

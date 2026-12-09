"""T12 — Impacto económico futuro de alternativas frente a NO_INTERVENIR (MN01).

Cierra T11: para cada alternativa de intervención de una PROPUESTA sellada se cuantifica, mes a mes
durante seis meses y en BASE/ESTRES/OPTIMISTA, el efecto incremental contra NO_INTERVENIR en el mismo
escenario, con iguales corte, horizonte, alcance (objetos y recursos), moneda funcional y evidencia.

Separaciones económicas (ninguna se confunde con otra):
  * costo ABC asignado (reparto proporcional de T02 o, si el host lo registra, ABC T13) ≠ costo
    incremental/evitable (ΔC con la ley de respuesta C(X) de T01/T02: contratos, mínimos, bloques,
    tramos, spot, TC);
  * reducción del costo asignado a los objetos afectados = ahorro económico + reasignación contable a
    otros objetos + costo comprometido que queda sin absorber (identidad exacta, sin redondeo);
  * contribución (Δventas − Δcosto) ≠ ahorro devengado ≠ caja (solo con cláusulas de cobro/pago) ≠
    inversión (capitalizable con vida y fuente) ≠ capital de trabajo (días declarados) ≠ impuestos
    (tasa con fuente) ≠ valor temporal (tasa de descuento con fuente, solo sobre caja estimable);
  * costo de oportunidad: solo declarado con fuente o derivado de restricciones activas; si una
    restricción de capacidad se activa sin uso alternativo declarado => NO_ESTIMABLE, nunca cero.
La evitabilidad la determina la ley de respuesta en el horizonte (compromisos, mínimos, bloques no
liberables, transición), no la etiqueta fijo/variable. Sin datos: NO_ESTIMABLE, no cero ficticio.

Fuentes del futuro (enchufables sin dependencia circular): DECLARADA (escenario del ambiente + ajustes
de demanda con fuente) y las que registren T16 (PREDICCION_T16) y T17 (TRAYECTORIA_T17) mediante
``registrar_fuente_futuro``. La recomendación no es autorización; nada escribe REAL.
"""
from __future__ import annotations

import copy
import io
import json
from fractions import Fraction

from .nucleo.fechas import fecha, periodo, periodo_de, sumar_meses, indice_mes
from .nucleo.numeros import ErrorValidacion, a_json, codigo, num, opcion, salida, texto
from .nucleo.servidor import Ruta
from . import t01_ambiente as T01
from . import t02_perfil as T02
from . import t11_prescriptiva as T11

T_IMP = "IMPACTO"
ETIQUETAS = ("BASE", "ESTRES", "OPTIMISTA")
MESES = 6
SENS = ("IMPLEMENTACION", "DEMANDA")
VERSION = "T12-2.2.1"  # 2.2.1: reevaluación con futuros T16 (PREDICCION_T16) y riesgo T17 (TRAYECTORIA_T17)

# --------------------------------------------------------------------------- registro de fuentes del futuro
FUENTES_FUTURO = {}
RIESGO_FUTURO = {}


def registrar_fuente_futuro(tipo, adaptador):
    """adaptador(alm, emp, spec, base_m, periodos, corte, escenario_t01) -> (modelo, meta)."""
    FUENTES_FUTURO[tipo] = adaptador


def registrar_riesgo(tipo, adaptador):
    """adaptador(alm, emp, spec, alternativas, periodos, corte, escenario_t01) -> dict (distribución con shocks comunes)."""
    RIESGO_FUTURO[tipo] = adaptador


def _sum(xs):
    return sum(xs, Fraction(0))


def _F(x):
    return None if x is None else Fraction(str(x))


def _fuente_declarada(alm, emp, spec, base_m, periodos, corte, esc):
    """Ajustes de demanda declarados por objeto (factor o serie absoluta), con fuente. Sin ajuste: modelo base."""
    m = copy.deepcopy(base_m)
    traza = []
    for obj, f in sorted((spec.get("factores") or {}).items()):
        if obj not in m["objetos"]:
            raise ErrorValidacion("OBJETO_INEXISTENTE", f"factor de demanda para {obj}", campo="escenarios")
        f = num(f, f"factores.{obj}", 0)
        for p in periodos:
            q = _F(m["objetos"][obj]["OBJ_DEM"].get(p, 0))
            m["objetos"][obj]["OBJ_DEM"][p] = salida(q * f)
        traza.append(f"{obj}: demanda × {salida(f)} (declarado)")
    for obj, serie in sorted((spec.get("series") or {}).items()):
        if obj not in m["objetos"]:
            raise ErrorValidacion("OBJETO_INEXISTENTE", f"serie de demanda para {obj}", campo="escenarios")
        if not isinstance(serie, dict):
            raise ErrorValidacion("SERIE_INVALIDA", f"series.{obj}: objeto {{periodo: cantidad}}", campo="escenarios")
        for p, q in serie.items():
            periodo(p, f"series.{obj}")
            if p not in periodos:
                raise ErrorValidacion("FUERA_DE_HORIZONTE", f"series.{obj}.{p} fuera del horizonte", campo="escenarios")
            m["objetos"][obj]["OBJ_DEM"][p] = salida(num(q, f"series.{obj}.{p}", 0))
        traza.append(f"{obj}: serie declarada de {len(serie)} meses")
    return m, {"tipo": "DECLARADA", "traza": traza, "clase": "SUPUESTO_DECLARADO",
               "probabilidad": "NO_DECLARADA: escenario declarado, no distribución calibrada"}


registrar_fuente_futuro("DECLARADA", _fuente_declarada)


# --------------------------------------------------------------------------- núcleo de cálculo
def _costos_por_periodo(ev, periodos):
    out = {}
    for p in periodos:
        filas = [f for f in ev["recursos"] if f["periodo"] == p]
        out[p] = None if any(f.get("estado") != "ESTIMABLE" for f in filas) else _sum(f["costo_alt"] for f in filas)
    return out


def vencimientos(ev, periodos):
    """Recursos con costo comprometido (fijo, mínimo, bloque) en algún mes del horizonte que en otro mes quedan sin
    condición vigente: su costo es desconocido (ausencia ≠ cero) salvo terminación o renovación declarada en T01."""
    presentes = {}
    comprometido = set()
    for f in ev["recursos"]:
        presentes.setdefault(f["rec"], set()).add(f["periodo"])
        if f.get("estado") != "ESTIMABLE":
            continue
        det = (f.get("detalle_base") or []) + (f.get("detalle_alt") or [])
        if any(x["concepto"] in ("monto_fijo", "bloques", "fijo", "activacion", "escalones") for x in det) or \
                any(x.get("minimo_no_consumido") for x in det if x["concepto"] == "tarifa"):
            comprometido.add(f["rec"])
    out = {}
    for rec in sorted(comprometido):
        for p in periodos:
            if p not in presentes.get(rec, set()):
                out.setdefault(p, []).append(rec)
    return out


def _afectados(eventos, m):
    """Objetos que la alternativa toca explícitamente (las renegociaciones afectan recursos, no objetos)."""
    return {e["obj"] for e in eventos or [] if e.get("obj")}


def _q_efectiva(o, p):
    return Fraction(0) if p in o.get("_suspendido", set()) else _F(o.get("OBJ_DEM", {}).get(p, 0))


def delta_ventas(m_ni, m_p, periodos):
    """Δventas por periodo usando solo objetos cuya cantidad cambia; None si alguno de ellos carece de precio."""
    out = {}
    for p in periodos:
        d = Fraction(0)
        for o in sorted(set(m_ni["objetos"]) | set(m_p["objetos"])):
            a, b = m_ni["objetos"].get(o), m_p["objetos"].get(o)
            qa = _q_efectiva(a, p) if a else Fraction(0)
            qb = _q_efectiva(b, p) if b else Fraction(0)
            if qa == qb:
                continue
            for q, x, s in ((qa, a, -1), (qb, b, 1)):
                if q == 0:
                    continue
                pr = (x.get("OBJ_PRECIO") or {}).get(p)
                if pr is None:
                    return None, f"objeto {o} cambia su cantidad en {p} y no tiene precio declarado"
                d += s * q * _F(pr)
        out[p] = d
    return out, None


def descomponer_asignado(ev_alt, afectados, periodos):
    """Identidad exacta: reducción del costo ABC asignado a los objetos afectados = ahorro económico
    + reasignación contable a otros objetos + incremento de costo comprometido no absorbido.

    Usa el reparto ABC de T02 (costo del recurso × demanda del objeto / demanda total; si la demanda total es
    cero el costo comprometido queda NO ABSORBIDO, no se fuerza a objetos)."""
    por_p = {}
    for p in periodos:
        filas = [f for f in ev_alt["recursos"] if f["periodo"] == p and f.get("estado") == "ESTIMABLE"]
        objs = [x for x in ev_alt["objetos"] if x["periodo"] == p]
        cb = _sum(f["costo_base"] for f in filas)
        ca = _sum(f["costo_alt"] for f in filas)
        AS_b = _sum(x["asignado_base"] for x in objs if x["obj"] in afectados)
        AS_a = _sum(x["asignado_alt"] for x in objs if x["obj"] in afectados)
        AO_b = _sum(x["asignado_base"] for x in objs if x["obj"] not in afectados)
        AO_a = _sum(x["asignado_alt"] for x in objs if x["obj"] not in afectados)
        Nb, Na = cb - AS_b - AO_b, ca - AS_a - AO_a
        fila = {"periodo": p, "asignado_afectados_ni": AS_b, "asignado_afectados_alt": AS_a,
                "reduccion_asignado_afectados": AS_b - AS_a, "ahorro_economico": cb - ca,
                "reasignacion_a_otros": AO_a - AO_b, "no_absorbido_adicional": Na - Nb,
                "no_absorbido_ni": Nb, "no_absorbido_alt": Na}
        fila["cuadra"] = fila["reduccion_asignado_afectados"] == fila["ahorro_economico"] + fila["reasignacion_a_otros"] + \
            fila["no_absorbido_adicional"]
        por_p[p] = fila
    tot = {k: _sum(v[k] for v in por_p.values()) for k in ("asignado_afectados_ni", "asignado_afectados_alt",
                                                             "reduccion_asignado_afectados", "ahorro_economico",
                                                             "reasignacion_a_otros", "no_absorbido_adicional")}
    tot["cuadra"] = all(v["cuadra"] for v in por_p.values())
    tot["lectura"] = ("La reducción del costo asignado a los objetos afectados no es ahorro: solo 'ahorro_economico' cambia el "
                      "costo total; 'reasignacion_a_otros' y 'no_absorbido_adicional' son redistribución contable del "
                      "costo comprometido que persiste en el horizonte.")
    return {"por_periodo": list(por_p.values()), "total": tot, "objetos_afectados": sorted(afectados),
            "asignador": "T02_PROPORCIONAL_DEMANDA"}


def _evitabilidad(ev_alt):
    out = {}
    for f in ev_alt["recursos"]:
        if f.get("estado") != "ESTIMABLE" or f["q_base"] == f["q_alt"] and f["delta"] == 0:
            continue
        d = out.setdefault(f["rec"], {"rec": f["rec"], "delta": Fraction(0), "clases": set(), "comportamiento": set(),
                                      "regimen": set()})
        d["delta"] += f["delta"]
        d["clases"].add(f["evitabilidad"])
        d["comportamiento"].add(f["comportamiento"])
        d["regimen"].add(f"{f['regimen_base']}→{f['regimen_alt']}")
    res = []
    for d in out.values():
        res.append({"rec": d["rec"], "delta": d["delta"], "evitabilidad": sorted(d["clases"]),
                    "comportamiento": sorted(d["comportamiento"]), "regimen": sorted(d["regimen"]),
                    "fundamento": "ley de respuesta en el horizonte (contratos/mínimos/bloques/tramos), no etiqueta fijo/variable"})
    return sorted(res, key=lambda x: x["rec"])


def _restricciones_capacidad(ev_ni, ev_p, oportunidad):
    """Restricción activa: la alternativa demanda más de lo que el recurso deja libre en NO_INTERVENIR."""
    out = []
    for fa in ev_p["recursos"]:
        if fa.get("estado") != "ESTIMABLE":
            continue
        cond = None
        for x in fa.get("detalle_alt") or []:
            if x["concepto"] == "bloques":
                cond = x
        fb = next((f for f in ev_ni["recursos"] if f["rec"] == fa["rec"] and f["periodo"] == fa["periodo"]
                   and f.get("estado") == "ESTIMABLE"), None)
        if fb is None or cond is None:
            continue
        hol_b = next((x["holgura"] for x in fb.get("detalle_alt") or [] if x["concepto"] == "bloques"), None)
        uso_extra = fa["q_alt"] - fb["q_alt"]
        if hol_b is not None and uso_extra > hol_b:
            dec = next((o for o in oportunidad if o.get("rec") == fa["rec"]), None)
            out.append({"rec": fa["rec"], "periodo": fa["periodo"], "holgura_ni": hol_b, "uso_adicional": uso_extra,
                        "resolucion": "BLOQUES_ADICIONALES_VALORADOS_EN_DELTA_COSTO",
                        "oportunidad_declarada": bool(dec)})
    return out


def _oportunidad(spec_op, periodos):
    """Costo de oportunidad solo declarado con fuente: monto mensual o (cantidad × margen unitario)."""
    por_p = {p: Fraction(0) for p in periodos}
    items = []
    for i, o in enumerate(spec_op or []):
        fuente = texto(o.get("fuente"), f"oportunidad[{i}].fuente", 200)
        concepto = texto(o.get("concepto"), f"oportunidad[{i}].concepto", 120)
        rng = [p for p in periodos if indice_mes(o.get("desde", periodos[0])) <= indice_mes(p) <= indice_mes(o.get("hasta", periodos[-1]))]
        if o.get("monto_mensual") is not None:
            m = num(o["monto_mensual"], f"oportunidad[{i}].monto_mensual", 0)
        else:
            m = num(o.get("cantidad"), f"oportunidad[{i}].cantidad", 0) * num(o.get("margen_unitario"),
                                                                               f"oportunidad[{i}].margen_unitario", 0)
        for p in rng:
            por_p[p] += m
        items.append({"concepto": concepto, "monto_mensual": m, "periodos": rng, "fuente": fuente,
                      "rec": o.get("rec")})
    return por_p, items


def _corrida(alm, emp, alt_eventos, periodos, esc, corte, modelo_esc, impl, flujos, oportunidad):
    e_ni = T02.evaluar(alm, emp, [], periodos, esc, corte, modelo_base=modelo_esc)
    e_p = T02.evaluar(alm, emp, alt_eventos, periodos, esc, corte, modelo_base=modelo_esc)
    m_p, _ = T02.aplicar_eventos(modelo_esc, alt_eventos, periodos, alm, emp)
    v_ni, mv_ni = T11._ingresos_modelo(modelo_esc, periodos)
    v_p, mv_p = T11._ingresos_modelo(m_p, periodos)
    c_ni, c_p = _costos_por_periodo(e_ni, periodos), _costos_por_periodo(e_p, periodos)
    venc = vencimientos(e_ni, periodos)
    for p, recs in vencimientos(e_p, periodos).items():
        venc[p] = sorted(set(venc.get(p, [])) | set(recs))
    trans = {}
    for t in e_p["transiciones"]:
        if t.get("periodo"):
            trans[t["periodo"]] = trans.get(t["periodo"], Fraction(0)) + _F(t["monto"])
    imp_dev = {p: Fraction(0) for p in periodos}
    fuera = Fraction(0)
    if impl["tratamiento"] == "GASTO":
        if impl["periodo"] in imp_dev:
            imp_dev[impl["periodo"]] += impl["monto"]
        else:
            fuera += impl["monto"]
    else:
        cuota = impl["monto"] / impl["vida_meses"]
        for k in range(impl["vida_meses"]):
            p = sumar_meses(impl["periodo"], k)
            if p in imp_dev:
                imp_dev[p] += cuota
            else:
                fuera += cuota
    op_p, op_items = oportunidad
    restr = _restricciones_capacidad(e_ni, e_p, op_items)
    dv, mdv = delta_ventas(modelo_esc, m_p, periodos)
    mensual = []
    for p in periodos:
        fila = {"periodo": p}
        if c_ni[p] is None or c_p[p] is None or venc.get(p):
            mot = [f"{f['rec']}: {f.get('motivo')}" for f in e_ni["recursos"] + e_p["recursos"]
                   if f["periodo"] == p and f.get("estado") != "ESTIMABLE"]
            mot += [f"{r}: compromiso sin condición vigente en {p} (renovación o terminación no declarada)" for r in venc.get(p, [])]
            fila.update(estado="NO_ESTIMABLE", motivo="costo no estimable: " + "; ".join(dict.fromkeys(mot))[:400])
            mensual.append(fila)
            continue
        ahorro = c_ni[p] - c_p[p]
        tr = trans.get(p, Fraction(0))
        efv = None if dv is None else dv[p]
        if v_ni is not None and v_p is not None:
            vn, vp = v_ni.get(p, Fraction(0)), v_p.get(p, Fraction(0))
        else:
            vn = vp = None
        op = op_p[p]
        dres = None if efv is None else ahorro + efv - imp_dev[p] - tr - op
        fila.update(estado="ESTIMABLE" if efv is not None else "PARCIAL_VENTAS_NO_ESTIMABLES",
                    costo_ni=c_ni[p], costo_p=c_p[p], ahorro_devengado=ahorro, ventas_ni=vn, ventas_p=vp, efecto_ventas=efv,
                    contribucion_incremental=None if efv is None else efv + ahorro,
                    implementacion=imp_dev[p], transicion=tr, oportunidad=op, delta_resultado=dres,
                    margen_ni=(vn - c_ni[p]) if vn is not None else None,
                    margen_p=(vp - c_p[p] - imp_dev[p] - tr - op) if vp is not None else None)
        if efv is None:
            fila["motivo"] = f"Δventas no estimable: {mdv}"
        elif vn is None:
            fila["nota_ventas"] = f"ventas totales no estimables ({mv_ni or mv_p}); Δventas sí: los objetos sin precio no cambian"
        mensual.append(fila)
    imp = flujos.get("impuesto")
    for f in mensual:
        if f.get("delta_resultado") is None:
            continue
        f["impuesto"] = f["delta_resultado"] * imp["tasa"] if imp else None
        f["delta_resultado_despues_impuesto"] = f["delta_resultado"] - f["impuesto"] if imp else None
    est = [f for f in mensual if f.get("delta_resultado") is not None]
    tot = {k: _sum(f[k] for f in est) for k in ("ahorro_devengado", "efecto_ventas", "implementacion", "transicion",
                                                "oportunidad", "delta_resultado", "contribucion_incremental", "costo_ni", "costo_p")}
    con_v = [f for f in est if f.get("ventas_ni") is not None]
    tot["ventas_ni"] = _sum(f["ventas_ni"] for f in con_v) if con_v else None
    tot["ventas_p"] = _sum(f["ventas_p"] for f in con_v) if con_v else None
    tot["margen_ni"] = (tot["ventas_ni"] - tot["costo_ni"]) if con_v else None
    tot["margen_p"] = (tot["ventas_p"] - tot["costo_p"] - tot["implementacion"] - tot["transicion"] - tot["oportunidad"]) if con_v else None
    tot["impuesto"] = _sum(f["impuesto"] for f in est) if imp else None
    tot["implementacion_fuera_de_horizonte"] = fuera
    tot["estado"] = "COMPLETO" if len(est) == len(mensual) else ("NO_ESTIMABLE" if not est else "PARCIAL")
    conc = {"suma_mensual_delta_resultado": tot["delta_resultado"],
            "componentes": tot["ahorro_devengado"] + tot["efecto_ventas"] - tot["implementacion"] - tot["transicion"] - tot["oportunidad"]}
    if con_v and len(con_v) == len(est):
        conc["delta_margen"] = tot["margen_p"] - tot["margen_ni"]
        conc["cuadra"] = conc["delta_margen"] == conc["componentes"] == conc["suma_mensual_delta_resultado"]
    else:
        conc["cuadra"] = conc["componentes"] == conc["suma_mensual_delta_resultado"]
    afect = _afectados(alt_eventos, m_p)
    return {"mensual": mensual, "totales": tot, "conciliacion": conc, "asignado_vs_economico": descomponer_asignado(e_p, afect, periodos),
            "evitabilidad": _evitabilidad(e_p), "restricciones_activas": restr,
            "abstenciones": e_ni["abstenciones"] + e_p["abstenciones"],
            "fuentes": _fuentes(e_ni, e_p)}


def _fuentes(*evs):
    vistos, out = set(), []
    for ev in evs:
        for f in ev["recursos"]:
            for x in f.get("fuentes") or []:
                k = (x.get("tabla"), x.get("cod"), x.get("ver"), x.get("fuente"))
                if k not in vistos:
                    vistos.add(k)
                    out.append({kk: x.get(kk) for kk in ("tabla", "cod", "ver", "fuente", "clase_dato")})
    return out


def _caja(mensual, periodos, flujos, impl):
    c = flujos.get("caja")
    if not c:
        return {"estado": "NO_ESTIMABLE", "motivo": "sin cláusulas explícitas de cobro/pago: el ahorro devengado no es caja"}
    flujo = {p: Fraction(0) for p in periodos}
    fuera = Fraction(0)

    def poner(p, v):
        nonlocal fuera
        if p in flujo:
            flujo[p] += v
        else:
            fuera += v
    for f in mensual:
        if f.get("delta_resultado") is None:
            return {"estado": "NO_ESTIMABLE", "motivo": f"mes {f['periodo']} no estimable"}
        poner(sumar_meses(f["periodo"], c["cobro_meses"]), f["efecto_ventas"])
        poner(sumar_meses(f["periodo"], c["pago_meses"]), f["ahorro_devengado"] - f["transicion"] - f["oportunidad"])
        if impl["tratamiento"] == "GASTO" and f["implementacion"]:
            pass  # el gasto de implementación sale de caja en la fecha de pago declarada (abajo)
        if f.get("impuesto") is not None and c.get("impuesto_meses") is not None:
            poner(sumar_meses(f["periodo"], c["impuesto_meses"]), -f["impuesto"])
    poner(impl["pago_periodo"], -impl["monto"])
    acum, serie = Fraction(0), []
    for p in periodos:
        acum += flujo[p]
        serie.append({"periodo": p, "flujo": flujo[p], "acumulado": acum})
    out = {"estado": "ESTIMADO_CON_CONDICIONES_DECLARADAS", "fuente": c["fuente"], "serie": serie, "fuera_de_horizonte": fuera,
           "regla": f"cobro +{c['cobro_meses']} m, pago +{c['pago_meses']} m, implementación pagada en {impl['pago_periodo']}"}
    d = flujos.get("descuento")
    if d:
        i = d["tasa_mensual"]
        van = _sum(x["flujo"] / (1 + i) ** (k + 1) for k, x in enumerate(serie))
        out["valor_temporal"] = {"estado": "ESTIMADO", "tasa_mensual": i, "fuente": d["fuente"], "van_horizonte": van,
                                 "convencion": "flujo al cierre de cada mes, descontado desde el inicio del horizonte",
                                 "excluye": "flujos fuera del horizonte (informados aparte)"}
    else:
        out["valor_temporal"] = {"estado": "NO_ESTIMABLE", "motivo": "sin tasa de descuento con fuente: no se inventa"}
    return out


def _capital_trabajo(r, flujos):
    ct = flujos.get("capital_trabajo")
    if not ct or r["totales"]["estado"] != "COMPLETO":
        return {"estado": "NO_ESTIMABLE", "motivo": "sin días de cobro/pago con fuente" if not ct else "meses no estimables"}
    ult = r["mensual"][-1]
    out = {"estado": "ESTIMADO_CON_DIAS_DECLARADOS", "fuente": ct["fuente"],
           "delta_cxc": ult["efecto_ventas"] * ct["dias_cobro"] / 30,
           "delta_cxp": -ult["ahorro_devengado"] * ct["dias_pago"] / 30,
           "regla": "saldo al cierre del horizonte = flujo del último mes × días/30 (mes comercial)"}
    out["delta_capital_trabajo"] = out["delta_cxc"] - out["delta_cxp"]
    return out


def _horizonte(b, d_corte):
    corte = fecha(b.get("corte") or d_corte, "corte")
    desde = periodo(b.get("desde") or sumar_meses(periodo_de(corte), 1), "desde")
    if indice_mes(desde) <= indice_mes(periodo_de(corte)):
        raise ErrorValidacion("HORIZONTE_INVALIDO", "el horizonte futuro empieza después del mes de corte", campo="desde")
    return corte, [sumar_meses(desde, k) for k in range(MESES)]


def _validar_escenarios(mapa):
    if not isinstance(mapa, dict) or set(mapa) != set(ETIQUETAS):
        raise ErrorValidacion("ESCENARIOS_REQUERIDOS", "escenarios {BASE, ESTRES, OPTIMISTA} → {escenario, futuro?, fuente}",
                              campo="escenarios")
    out = {}
    for L in ETIQUETAS:
        x = mapa[L]
        if not isinstance(x, dict):
            raise ErrorValidacion("ESCENARIOS_REQUERIDOS", f"{L}: objeto", campo="escenarios")
        fut = x.get("futuro") or {"tipo": "DECLARADA"}
        if not isinstance(fut, dict):
            raise ErrorValidacion("FUTURO_INVALIDO", f"{L}.futuro: objeto", campo="escenarios")
        tipo = opcion(fut.get("tipo", "DECLARADA"), f"escenarios.{L}.futuro.tipo", set(FUENTES_FUTURO))
        out[L] = {"escenario": codigo(x.get("escenario"), f"escenarios.{L}.escenario"), "futuro": dict(fut, tipo=tipo),
                  "fuente": texto(x.get("fuente"), f"escenarios.{L}.fuente", 200)}
    return out


def _validar_flujos(fl):
    flujos = {}
    if fl.get("impuesto"):
        flujos["impuesto"] = {"tasa": num(fl["impuesto"].get("tasa"), "flujos.impuesto.tasa", 0, 1),
                              "fuente": texto(fl["impuesto"].get("fuente"), "flujos.impuesto.fuente", 200)}
    if fl.get("caja"):
        c = fl["caja"]
        flujos["caja"] = {"cobro_meses": int(num(c.get("cobro_meses", 0), "flujos.caja.cobro_meses", 0, 24)),
                          "pago_meses": int(num(c.get("pago_meses", 0), "flujos.caja.pago_meses", 0, 24)),
                          "impuesto_meses": int(num(c["impuesto_meses"], "flujos.caja.impuesto_meses", 0, 24))
                          if c.get("impuesto_meses") is not None else None,
                          "fuente": texto(c.get("fuente"), "flujos.caja.fuente", 200)}
    if fl.get("capital_trabajo"):
        ct = fl["capital_trabajo"]
        flujos["capital_trabajo"] = {"dias_cobro": num(ct.get("dias_cobro"), "dias_cobro", 0, 365),
                                     "dias_pago": num(ct.get("dias_pago"), "dias_pago", 0, 365),
                                     "fuente": texto(ct.get("fuente"), "flujos.capital_trabajo.fuente", 200)}
    if fl.get("descuento"):
        d = fl["descuento"]
        flujos["descuento"] = {"tasa_mensual": num(d.get("tasa_mensual"), "flujos.descuento.tasa_mensual", 0, 1),
                               "fuente": texto(d.get("fuente"), "flujos.descuento.fuente", 200)}
    return flujos


def _implementacion(a, ii, periodos):
    ci = a["costo_implementacion"]
    trat = opcion(ii.get("tratamiento", "GASTO"), "implementacion.tratamiento", {"GASTO", "CAPITALIZABLE"})
    impl = {"monto": _F(ci["monto"]), "fuente": ci["fuente"], "periodo": periodo(ci.get("periodo") or periodos[0], "periodo"),
            "tratamiento": trat,
            "vida_meses": int(num(ii.get("vida_meses"), "implementacion.vida_meses", 1, 600)) if trat == "CAPITALIZABLE" else None,
            "pago_periodo": periodo(ii.get("pago_periodo") or ci.get("periodo") or periodos[0], "pago_periodo"),
            "fuente_tratamiento": texto(ii.get("fuente"), "implementacion.fuente", 200, trat == "CAPITALIZABLE")}
    if indice_mes(impl["periodo"]) < indice_mes(periodos[0]):
        impl["periodo"] = periodos[0]
    impl["inversion"] = impl["monto"] if trat == "CAPITALIZABLE" else Fraction(0)
    return impl


def calcular(alm, emp, b):
    cod = codigo(b.get("propuesta"), "propuesta")
    f = alm.vigente(T11.T_PRO, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"propuesta {cod}", campo="propuesta")
    d = f["datos"]
    corte, periodos = _horizonte(b, d["corte"])
    esc_def = _validar_escenarios(b.get("escenarios"))
    flujos = _validar_flujos(b.get("flujos") or {})
    oportunidad = _oportunidad(b.get("oportunidad"), periodos)
    pedidas = b.get("alternativas")
    intervenciones = [x for x in d["alternativas"] if x["cod"] != T11.NO_INTERVENIR]
    if pedidas:
        faltan = set(pedidas) - {x["cod"] for x in intervenciones}
        if faltan:
            raise ErrorValidacion("ALTERNATIVA_NO_CUANTIFICABLE", f"{sorted(faltan)} no son intervenciones de la propuesta",
                                  campo="alternativas")
        intervenciones = [x for x in intervenciones if x["cod"] in pedidas]
    base_m = T02.cargar_modelo(alm, emp)
    modelos, metas = {}, {}
    for L in ETIQUETAS:
        e = esc_def[L]
        m, meta = FUENTES_FUTURO[e["futuro"]["tipo"]](alm, emp, e["futuro"], base_m, periodos, corte, e["escenario"])
        if meta.get("corte") and meta["corte"] != corte.isoformat():
            raise ErrorValidacion("FUTUROS_NO_COMPARABLES", f"{L}: futuro con corte {meta['corte']} ≠ {corte.isoformat()}",
                                  campo="escenarios")
        if meta.get("moneda") and meta["moneda"] != _moneda(alm, emp):
            raise ErrorValidacion("FUTUROS_NO_COMPARABLES", f"{L}: moneda {meta['moneda']}", campo="escenarios")
        modelos[L], metas[L] = m, meta
    adv = []
    firmas = {L: (esc_def[L]["escenario"], json.dumps({o: x["OBJ_DEM"] for o, x in modelos[L]["objetos"].items()}, sort_keys=True,
                                                    default=str)) for L in ETIQUETAS}
    for L in ("ESTRES", "OPTIMISTA"):
        if firmas[L] == firmas["BASE"]:
            adv.append(f"{L} coincide con BASE (mismo escenario del ambiente y misma demanda): no aporta información de riesgo")
    resultados = []
    for a in intervenciones:
        r_alt = {"cod": a["cod"], "accion": a["accion"], "estado_t11": a["estado"], "veredicto_t11": a.get("veredicto"),
                 "restricciones": a.get("restricciones_eval", [])}
        if a["costo_implementacion"] is None:
            r_alt.update(estado="NO_ESTIMABLE", motivo="la alternativa no declara costo de implementación (no se supone cero)")
            resultados.append(r_alt)
            continue
        impl = _implementacion(a, b.get("implementacion") or {}, periodos)
        res = {}
        for L in ETIQUETAS:
            e = esc_def[L]
            r = _corrida(alm, emp, a["eventos"], periodos, e["escenario"], corte, modelos[L], impl, flujos, oportunidad)
            r["definicion"] = {"escenario": e["escenario"], "fuente": e["fuente"], "futuro": metas[L]}
            r["caja"] = _caja(r["mensual"], periodos, flujos, impl)
            r["capital_trabajo"] = _capital_trabajo(r, flujos)
            if r["restricciones_activas"] and not oportunidad[1]:
                r["oportunidad_estado"] = ("NO_DECLARADA: la alternativa usa capacidad por encima de la holgura de NO_INTERVENIR; "
                                           "los bloques adicionales están en ΔC, el uso alternativo de esa capacidad no está declarado")
            res[L] = r
        signos = {L: (None if res[L]["totales"]["estado"] == "NO_ESTIMABLE" else
                      (res[L]["totales"]["delta_resultado"] > 0) - (res[L]["totales"]["delta_resultado"] < 0)) for L in ETIQUETAS}
        cons = "CONSISTENTE" if len({s for s in signos.values() if s is not None}) <= 1 else "SIGNO_CAMBIA_ENTRE_ESCENARIOS"
        sens = _sensibilidad(alm, emp, b, a, impl, res, esc_def, modelos, periodos, corte, flujos, oportunidad)
        r_alt.update(estado="CALCULADA", implementacion={k: v for k, v in impl.items()}, escenarios=res, consistencia=cons,
                     sensibilidad=sens,
                     comparacion={L: {"estado": res[L]["totales"]["estado"], "delta_resultado": res[L]["totales"]["delta_resultado"],
                                      "ahorro_devengado": res[L]["totales"]["ahorro_devengado"],
                                      "ahorro_economico_vs_reduccion_asignada": {
                                          "ahorro_economico": res[L]["asignado_vs_economico"]["total"]["ahorro_economico"],
                                          "reduccion_asignado_afectados": res[L]["asignado_vs_economico"]["total"]["reduccion_asignado_afectados"]}}
                                 for L in ETIQUETAS})
        resultados.append(r_alt)
    riesgo = None
    if b.get("riesgo"):
        rs = b["riesgo"]
        tipo = opcion(rs.get("tipo"), "riesgo.tipo", set(RIESGO_FUTURO) or {"(sin proveedor registrado)"})
        # el proveedor recibe el mismo contexto económico de la corrida (implementación, flujos, oportunidad) para que
        # NO_INTERVENIR y cada alternativa se evalúen con las mismas reglas en cada trayectoria
        rs = dict(rs, _contexto={"implementacion": b.get("implementacion") or {}, "flujos": flujos, "oportunidad": oportunidad})
        riesgo = RIESGO_FUTURO[tipo](alm, emp, rs, [x for x in intervenciones if x["costo_implementacion"] is not None],
                                     periodos, corte, esc_def["BASE"]["escenario"])
        if riesgo and riesgo.get("advertencia"):
            adv.append(f"riesgo {tipo}: {riesgo['advertencia']}")
    ranking = _ranking(resultados)
    moneda = _moneda(alm, emp)
    supuestos = [{"tipo": "ESCENARIO", "etiqueta": L, "escenario_t01": esc_def[L]["escenario"], "fuente": esc_def[L]["fuente"],
                  "futuro": metas[L]} for L in ETIQUETAS]
    for k, v in flujos.items():
        supuestos.append({"tipo": k.upper(), **v})
    for it in oportunidad[1]:
        supuestos.append({"tipo": "OPORTUNIDAD", **it})
    return {
        "version": VERSION,
        "identidad": {"emp": emp, "propuesta": cod, "version_propuesta": f["ver"], "sello_propuesta": d["sello"],
                      "estado_propuesta": d["estado"], "problema": d["problema"]["descripcion"], "recomendacion_t11": d["recomendacion"],
                      "corte": corte.isoformat(), "horizonte": periodos, "moneda": moneda, "unidad": f"{moneda} por mes (devengado)",
                      "alcance": {"objetos": sorted(base_m["objetos"]), "comparacion": "cada alternativa vs NO_INTERVENIR en el mismo escenario"}},
        "supuestos": supuestos, "alternativas": resultados, "ranking": ranking, "riesgo": riesgo, "advertencias": adv,
        "autoridad": "Cuantificación, no autorización: la aprobación es humana (T11) y nada publica REAL.",
        "lectura": "Δresultado = ahorro devengado + efecto en ventas − implementación devengada − transición − oportunidad declarada, "
                   "frente a NO_INTERVENIR en el mismo escenario. Caja, impuestos, capital de trabajo y VAN solo con fuentes declaradas.",
    }


def _moneda(alm, emp):
    e = alm.vigente(T01.TABLA_EMP, emp, emp)
    return (e or {}).get("datos", {}).get("EMP_MON_FUN") or "NO_DECLARADA"


def _ranking(resultados):
    """Ordena por Δresultado mínimo entre escenarios (maximin, igual criterio que T11); no autoriza nada."""
    filas = []
    for r in resultados:
        if r.get("estado") != "CALCULADA":
            filas.append({"alternativa": r["cod"], "estado": r.get("estado"), "minimo": None, "maximo": None})
            continue
        vals = [r["escenarios"][L]["totales"]["delta_resultado"] for L in ETIQUETAS
                if r["escenarios"][L]["totales"]["estado"] == "COMPLETO"]
        completo = len(vals) == len(ETIQUETAS)
        infact = r.get("estado_t11") == "INFACTIBLE"
        filas.append({"alternativa": r["cod"], "estado": ("INFACTIBLE_T11" if infact else "COMPLETO") if completo else "PARCIAL",
                      "minimo": min(vals) if completo else None, "maximo": max(vals) if completo else None,
                      "domina_no_intervenir": completo and not infact and min(vals) > 0,
                      "motivo": "restricción incumplida en T11 (no elegible aunque se cuantifique)" if infact else None})
    filas.sort(key=lambda x: (x["minimo"] is None, x["estado"] != "COMPLETO", -(x["minimo"] or 0), x["alternativa"]))
    return filas


def _sensibilidad(alm, emp, b, a, impl, res, esc_def, modelos, periodos, corte, flujos, oportunidad):
    out = []
    for s in b.get("sensibilidad") or []:
        par = opcion(s.get("parametro"), "sensibilidad.parametro", set(SENS))
        v = num(s.get("variacion"), "sensibilidad.variacion", 0, 1, permitir_cero=False)
        base_tot = res["BASE"]["totales"]["delta_resultado"]
        if res["BASE"]["totales"]["estado"] != "COMPLETO":
            out.append({"parametro": par, "variacion": v, "estado": "NO_ESTIMABLE"})
            continue
        if par == "IMPLEMENTACION":
            imp_h = res["BASE"]["totales"]["implementacion"]
            bajo, alto = base_tot - imp_h * v, base_tot + imp_h * v
            objs = None
        else:
            objs = s.get("objetos") or sorted(_afectados(a["eventos"], modelos["BASE"]) or modelos["BASE"]["objetos"])
            sal = []
            for k in (-1, 1):
                m = copy.deepcopy(modelos["BASE"])
                for o in objs:
                    if o not in m["objetos"]:
                        raise ErrorValidacion("OBJETO_INEXISTENTE", o, campo="sensibilidad")
                    for p in periodos:
                        m["objetos"][o]["OBJ_DEM"][p] = salida(_F(m["objetos"][o]["OBJ_DEM"].get(p, 0)) * (1 + k * v))
                r = _corrida(alm, emp, a["eventos"], periodos, esc_def["BASE"]["escenario"], corte, m, impl, flujos, oportunidad)
                sal.append(r["totales"]["delta_resultado"] if r["totales"]["estado"] == "COMPLETO" else None)
            bajo, alto = sal
        fila = {"parametro": par, "variacion": v, "objetos": objs, "escenario": "BASE", "delta_resultado_bajo": bajo,
                "delta_resultado_central": base_tot, "delta_resultado_alto": alto}
        fila["rango"] = None if bajo is None or alto is None else abs(alto - bajo)
        fila["cambia_signo"] = None if fila["rango"] is None else (min(bajo, alto) < 0 < max(bajo, alto))
        out.append(fila)
    out.sort(key=lambda x: -(x.get("rango") or 0))
    return out


# --------------------------------------------------------------------------- rutas y exportación
def r_calcular(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("SIMULAR", emp)
    out = a_json(calcular(ctx.almacen, emp, ctx.body))
    h = ctx.almacen.sellar(T_IMP, emp, out, actor.cod)
    return dict(out, sello=h)


def _imp(ctx, emp, h):
    s = ctx.almacen.leer_sello(h or "")
    if s is None or s["tipo"] != T_IMP or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "corrida de impacto inexistente para la empresa", campo="sello")
    return dict(s["contenido"], sello=h)


def r_leer(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return _imp(ctx, emp, ctx.params["huella"])


COLS = ["periodo", "estado", "costo_ni", "costo_p", "ahorro_devengado", "ventas_ni", "ventas_p", "efecto_ventas",
        "contribucion_incremental", "implementacion", "transicion", "oportunidad", "delta_resultado", "impuesto",
        "delta_resultado_despues_impuesto", "margen_ni", "margen_p"]
RES_CAB = ["alternativa", "etiqueta", "escenario_t01", "estado", "ahorro_devengado", "efecto_ventas", "implementacion",
           "transicion", "oportunidad", "delta_resultado", "ahorro_economico", "reduccion_asignado_afectados", "caja", "van"]


def resumen_filas(d):
    """Filas del resumen: idénticas en Excel, Word y PowerPoint (misma corrida sellada)."""
    out = []
    for a in d["alternativas"]:
        if a.get("estado") != "CALCULADA":
            out.append([a["cod"], "-", "-", a.get("estado"), None, None, None, None, None, None, None, None, None, None])
            continue
        for L in ETIQUETAS:
            r = a["escenarios"][L]
            t = r["totales"]
            ae = r["asignado_vs_economico"]["total"]
            out.append([a["cod"], L, r["definicion"]["escenario"], t["estado"], t["ahorro_devengado"], t["efecto_ventas"],
                        t["implementacion"], t["transicion"], t["oportunidad"], t["delta_resultado"], ae["ahorro_economico"],
                        ae["reduccion_asignado_afectados"], r["caja"]["estado"],
                        r["caja"].get("valor_temporal", {}).get("van_horizonte")])
    return out


def _fmt(x):
    if x is None:
        return "NO_ESTIMABLE"
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return f"{x:,.2f}"
    return str(x)


def _ident_txt(d):
    i = d["identidad"]
    return (f"REYNA_SUP_IMPACTO-2 · emp {i['emp']} · propuesta {i['propuesta']} v{i['version_propuesta']} ({i['estado_propuesta']}) · "
            f"corte {i['corte']} · {i['horizonte'][0]}–{i['horizonte'][-1]} · {i['unidad']} · sello {d['sello']}")


def _xlsx(d):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "IDENTIDAD"
    ws.append(["identidad", _ident_txt(d)])
    for k, v in d["identidad"].items():
        ws.append([k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v])
    w = wb.create_sheet("RESUMEN")
    w.append(RES_CAB)
    for r in resumen_filas(d):
        w.append(r)
    w = wb.create_sheet("RANKING")
    w.append(["alternativa", "estado", "minimo", "maximo", "domina_no_intervenir"])
    for r in d["ranking"]:
        w.append([r["alternativa"], r["estado"], r["minimo"], r["maximo"], r.get("domina_no_intervenir")])
    for a in d["alternativas"]:
        if a.get("estado") != "CALCULADA":
            continue
        for L in ETIQUETAS:
            w = wb.create_sheet(f"{a['cod'][:20]}_{L[:3]}")
            w.append(COLS)
            for f in a["escenarios"][L]["mensual"]:
                w.append([f.get(c) for c in COLS])
    w = wb.create_sheet("SUPUESTOS")
    w.append(["tipo", "detalle"])
    for s in d["supuestos"]:
        w.append([s["tipo"], json.dumps(s, ensure_ascii=False)])
    for a in d["advertencias"]:
        w.append(["ADVERTENCIA", a])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _docx(d):
    from docx import Document
    doc = Document()
    i = d["identidad"]
    doc.add_heading(f"Impacto económico futuro — propuesta {i['propuesta']}", 1)
    doc.add_paragraph(_ident_txt(d))
    doc.add_paragraph(f"Problema: {i['problema']}. Recomendación T11: {i['recomendacion_t11']}.")
    doc.add_heading("Resumen por alternativa y escenario (vs NO_INTERVENIR)", 2)
    t = doc.add_table(rows=1, cols=len(RES_CAB))
    for k, c in enumerate(RES_CAB):
        t.rows[0].cells[k].text = c
    for r in resumen_filas(d):
        cells = t.add_row().cells
        for k, x in enumerate(r):
            cells[k].text = _fmt(x)
    doc.add_paragraph(d["lectura"])
    doc.add_paragraph(d["autoridad"])
    doc.add_heading("Supuestos, unidades y fechas", 2)
    for s in d["supuestos"]:
        doc.add_paragraph(json.dumps(s, ensure_ascii=False)[:400], style="List Bullet")
    for a in d["advertencias"]:
        doc.add_paragraph("Advertencia: " + a, style="List Bullet")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _pptx(d):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = f"Impacto a 6 meses — propuesta {d['identidad']['propuesta']}"
    tb = s.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(12.3), Inches(1.0)).text_frame
    tb.word_wrap = True
    tb.text = _ident_txt(d)
    filas = resumen_filas(d)
    cab = ["alternativa", "etiqueta", "estado", "ahorro_devengado", "efecto_ventas", "delta_resultado", "ahorro_economico"]
    idx = [RES_CAB.index(c) for c in cab]
    tbl = s.shapes.add_table(len(filas) + 1, len(cab), Inches(0.5), Inches(2.5), Inches(12.3), Inches(0.3 * (len(filas) + 1))).table
    for k, c in enumerate(cab):
        tbl.cell(0, k).text = c
    for r, f in enumerate(filas, 1):
        for k, j in enumerate(idx):
            tbl.cell(r, k).text = _fmt(f[j])
            tbl.cell(r, k).text_frame.paragraphs[0].font.size = Pt(10)
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Lectura, supuestos y autoridad"
    tf = s.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(12.3), Inches(5.6)).text_frame
    tf.word_wrap = True
    tf.text = d["lectura"]
    tf.add_paragraph().text = d["autoridad"]
    for sp in d["supuestos"]:
        q = tf.add_paragraph()
        q.text = json.dumps(sp, ensure_ascii=False)[:160]
        q.font.size = Pt(10)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    d = _imp(ctx, emp, ctx.q("sello"))
    fmt = opcion(ctx.q("formato", "xlsx"), "formato", {"xlsx", "docx", "pptx"})
    data = {"xlsx": _xlsx, "docx": _docx, "pptx": _pptx}[fmt](d)
    ctx.almacen.sellar("EXPORTACION", emp, {"impacto": d["sello"], "formato": fmt, "bytes": len(data)}, actor.cod)
    ctype = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
             "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}[fmt]
    return {"_binario": data, "_ctype": ctype}


def r_fuentes(ctx):
    return {"fuentes_futuro": sorted(FUENTES_FUTURO), "riesgo": sorted(RIESGO_FUTURO)}


RUTAS = [
    Ruta("POST", "/api/superior/impacto/calcular", r_calcular, "SIMULAR",
         "Impacto a seis meses BASE/ESTRES/OPTIMISTA de cada alternativa vs NO_INTERVENIR (sellado)"),
    Ruta("GET", "/api/superior/impacto/exportar", r_exportar, "EXPORTAR", "Excel, Word o PowerPoint de la misma corrida sellada"),
    Ruta("GET", "/api/superior/impacto/fuentes_futuro", r_fuentes, "LEER", "Fuentes del futuro y de riesgo registradas"),
    Ruta("GET", "/api/superior/impacto/{huella}", r_leer, "LEER", "Lee una corrida sellada"),
]

PANEL = {
    "id": "impacto", "orden": "12", "titulo": "Impacto económico futuro",
    "descripcion": "Seis meses en BASE/ESTRES/OPTIMISTA frente a no intervenir; ahorro económico separado de la reasignación "
                   "contable; caja, impuestos, capital de trabajo y VAN solo con fuentes declaradas.",
    "acciones": [{"titulo": "Calcular impacto", "metodo": "POST", "ruta": "/api/superior/impacto/calcular",
                  "ejemplo": {"emp": "SYN-METAL", "propuesta": "PRO-1", "escenarios": {
                      "BASE": {"escenario": "BASE", "fuente": "ambiente base"},
                      "ESTRES": {"escenario": "SHOCK", "fuente": "escenario de shock del ambiente"},
                      "OPTIMISTA": {"escenario": "BASE", "futuro": {"tipo": "DECLARADA", "factores": {"PROD-A": 1.1}},
                                    "fuente": "SUPUESTO: demanda +10% declarada"}}}}],
}

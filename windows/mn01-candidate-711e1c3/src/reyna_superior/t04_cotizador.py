"""T04 — Cotizador técnico y admisión de pedidos (MN01+SUP06 / interfaz común MN02).

Consume el DOCUMENTO TÉCNICO ÚNICO de T03 (sin re-estimar atributos) y las condiciones/funciones de
T01–T02 para valorar, con el MISMO corte, horizonte y escenario:
  * C0  = costo futuro de la empresa SIN el pedido (incluye compromisos ya aceptados por decisión humana);
  * Cd  = C0 con el desplazamiento declarado de otros pedidos (si lo hay);
  * C2  = costo CON el pedido (y el desplazamiento): demanda conjunta por recurso, una sola valoración.
Costo incremental económico = C2 − Cd (+ componentes ya valorizados SUPUESTO + transición);
costo de oportunidad = ingreso perdido del desplazado − costo evitado por desplazarlo (C0 − Cd);
costo completo del alcance (ABC) = cantidades × tasas completas (tarifa, precio de bloque/capacidad,
promedio de tramos); recursos sin tasa de capacidad NO se asignan arbitrariamente.
Recomienda (no decide): EVALUAR_ADMISION_CON_RESTRICCIONES_Y_POLITICA, RENEGOCIAR_O_RECHAZAR,
RECHAZAR_O_DESPLAZAR_POR_CUELLO_DE_BOTELLA, NO_ACEPTAR_FECHA_O_CALIDAD_NO_FACTIBLE, REVISAR,
REVISAR_POLITICA, COTIZAR_CON_PRECIO_MINIMO_Y_SUGERIDO o NO_ESTIMABLE. La decisión humana se
registra aparte (DECIDIR_PEDIDO, segregación de funciones) y NUNCA abre OT ni publica REAL.
Emite salida MN01 (costos/margen/riesgo) y salida MN02 (demanda física, horas, lotes, precedencias,
calendario, capacidad por periodo) con la misma huella común del documento técnico. MN02 oficial y
C39-1 no se modifican: la salida MN02 es un adaptador explícito de pedido propuesto.
"""
from __future__ import annotations

import csv
import hashlib
import io
from fractions import Fraction

from .nucleo.numeros import ErrorValidacion, num, num_opt, texto, codigo, opcion, salida, a_json
from .nucleo.fechas import fecha, fecha_opt, periodo, periodo_de, sumar_meses
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_listar
from .nucleo.huella import huella
from . import t01_ambiente as T01
from . import t02_perfil as T02
from . import t03_ingenieria as T03

T_COT = "COTIZACION"
T_POL = "POLITICA"            # políticas versionadas (T06); se usan solo si están APROBADAS
POL_ADMISION = "ADMISION_PEDIDO"
DECISIONES = {"ACEPTAR", "RECHAZAR", "RENEGOCIAR", "POSTERGAR"}
REC_FAVORABLE = "EVALUAR_ADMISION_CON_RESTRICCIONES_Y_POLITICA"
NOTA_AUTORIDAD = ("La cotización es un resultado económico de ensayo: no autoriza, no abre orden de trabajo ni "
                  "modifica órdenes, inventarios o REAL. La admisión exige decisión humana registrada.")


def _F(x):
    return x if isinstance(x, Fraction) else Fraction(str(x))


# ---------------------------------------------------------------------------- documento técnico
def leer_documento(alm, emp, cod, ver=None):
    if ver is not None:
        h = [x for x in alm.historial(T03.T_DOC, emp, cod) if x["ver"] == int(num(ver, "doc_ver", 1))]
        f = h[0] if h else None
    else:
        f = alm.vigente(T03.T_DOC, emp, cod)
    if f is None:
        raise ErrorValidacion("DOCUMENTO_INEXISTENTE", f"documento técnico {cod} (T03) no existe")
    d = f["datos"]
    calc = huella({k: v for k, v in d.items() if k not in ("huella", "version", "sello")})
    if calc != d.get("huella"):
        raise ErrorValidacion("DOCUMENTO_ALTERADO", f"la huella del documento {cod} v{f['ver']} no coincide con su contenido")
    return f, d


def _distribucion(b, doc):
    if b.get("distribucion"):
        dist = {periodo(p, "distribucion"): num(v, f"distribucion[{p}]", 0, 1, permitir_cero=False)
                for p, v in b["distribucion"].items()}
        if sum(dist.values()) != 1:
            raise ErrorValidacion("DISTRIBUCION_INVALIDA", "las participaciones por periodo deben sumar 1")
        return dict(sorted(dist.items()))
    if b.get("periodo"):
        return {periodo(b["periodo"], "periodo"): Fraction(1)}
    prog = doc.get("programa") or {}
    if prog.get("fecha_entrega_estimada"):
        return {periodo_de(fecha(prog["fecha_entrega_estimada"], "fecha_entrega_estimada")): Fraction(1)}
    raise ErrorValidacion("PERIODO_REQUERIDO", "indique periodo de ejecución (AAAA-MM) o distribución por periodo")


def demanda_pedido(doc, dist):
    rv = {k: _F(v) for k, v in (doc.get("recursos_valorizar") or {}).items() if _F(v) != 0}
    return {p: {r: q * s for r, q in rv.items()} for p, s in dist.items()}


def _inyectar(m, cod, dem, precio, dist, descripcion):
    """Agrega el pedido al modelo como objetos/actividades sintéticas por periodo (consumo conjunto)."""
    for p, recs in dem.items():
        oc = f"COT:{cod}:{p}"
        m["actividades"][oc] = {"ACT_DES": f"{descripcion} {cod} ({p})", "ACT_UNI": "pedido",
                                "ACT_RECURSOS": [{"rec": r, "cant": q} for r, q in sorted(recs.items())],
                                "ACT_FUENTE": f"documento técnico T03 ({descripcion})"}
        m["objetos"][oc] = {"OBJ_TIPO": "PEDIDO", "OBJ_DES": f"{descripcion} {cod}", "OBJ_UNI": "pedido",
                            "OBJ_DEM": {p: 1},
                            "OBJ_PRECIO": None if precio is None else {p: _F(precio) * _F(dist.get(p, 1))},
                            "OBJ_RUTA": [{"act": oc, "cant": 1, "base": "PEDIDO"}], "OBJ_FUENTE": descripcion}


def modelo_con_compromisos(alm, emp, excluir):
    m = T02.cargar_modelo(alm, emp)
    comp = []
    for f in alm.listar(T_COT, emp):
        d = f["datos"]
        if f["cod"] == excluir or (d.get("decision") or {}).get("decision") != "ACEPTAR":
            continue
        dist = {p: Fraction(v) for p, v in d["distribucion_exacta"].items()}
        dem = {p: {r: Fraction(q) for r, q in recs.items()} for p, recs in d["demanda_pedido_exacta"].items()}
        _inyectar(m, f["cod"], dem, d.get("precio_ofrecido"), dist, "compromiso aceptado")
        comp.append({"cotizacion": f["cod"], "ver": f["ver"], "huella_comun": d["huella_comun"],
                     "decision_por": d["decision"]["actor"]})
    return m, comp


def _ingresos_objetos(m, periodos):
    out = {}
    for cod, o in m["objetos"].items():
        ing, sin_precio, q_tot = Fraction(0), False, Fraction(0)
        for p in periodos:
            if p in o.get("_suspendido", set()):
                continue
            q = _F(o["OBJ_DEM"].get(p, 0))
            if not q:
                continue
            q_tot += q
            pr = (o.get("OBJ_PRECIO") or {}).get(p)
            if pr is None:
                sin_precio = True
            else:
                ing += q * _F(pr)
        out[cod] = {"ingreso": ing, "cantidad": q_tot, "sin_precio": sin_precio}
    return out


# ---------------------------------------------------------------------------- tasas del costo completo
def tasa_completa(alm, emp, rec, p, esc, corte, q_alt_total):
    fun = T02._funcion_vigente(alm, emp, rec, corte)
    if fun and fun["datos"]["FUN_TIPO"] != "CONDICION_T01":
        d, t = fun["datos"], fun["datos"]["FUN_TIPO"]
        if t in ("PROPORCIONAL", "MIXTO", "ACTIVACION"):
            if d.get("FUN_V") == "T01":
                c = T01.resolver_condicion(alm, emp, rec, p, esc, corte)
                if c["estado"] != "ESTIMABLE" or c.get("tarifa") is None:
                    return None, "función con tarifa T01 no estimable"
                return c["tarifa"], f"FUNCION_{t}: tasa variable T01"
            return _F(d["FUN_V"]), f"FUNCION_{t}: tasa variable declarada"
        if t == "ESCALONADO":
            return _F(d["FUN_K"]) / _F(d["FUN_CAP"]), "FUNCION_ESCALONADO: costo del escalón / capacidad"
        return None, f"FUNCION_{t} sin capacidad práctica declarada: no se asigna al pedido"
    c = T01.resolver_condicion(alm, emp, rec, p, esc, corte)
    if c["estado"] != "ESTIMABLE":
        return None, c.get("motivo") or "condición no estimable"
    if c.get("bloque"):
        b = c["bloque"]
        return _F(b["costo"]) / _F(b["capacidad"]), "BLOQUE: precio del bloque / capacidad del bloque"
    if c.get("tramos"):
        if not q_alt_total:
            return None, "tramos sin cantidad"
        v = T01.costo_condicion(c, q_alt_total)
        if v["estado"] != "ESTIMABLE":
            return None, v.get("motivo")
        return v["costo"] / _F(q_alt_total), "TRAMOS: costo promedio a la cantidad total con pedido"
    if c.get("tarifa") is not None:
        return c["tarifa"], f"{c['regimen']}: tarifa unitaria"
    return None, "monto fijo sin capacidad práctica declarada: no se asigna arbitrariamente al pedido"


# ---------------------------------------------------------------------------- política y precio
PROVEEDORES_POLITICA = []  # selectores contextuales registrados por tandas posteriores (T06): f(alm, emp, proposito, contexto, corte)


def politica_vigente(alm, emp, corte, b, contexto=None):
    """Política APROBADA (T06) conocida al corte; si no hay, la declarada en el cuerpo como SUPUESTO."""
    for prov in PROVEEDORES_POLITICA:
        p = prov(alm, emp, POL_ADMISION, contexto or {}, corte)
        if p:
            return p
    f = alm.vigente(T_POL, emp, POL_ADMISION)
    if f and f["datos"].get("POL_ESTADO") == "APROBADA" and f["datos"].get("POL_FEC_CON", "0000") <= corte.isoformat():
        return dict(f["datos"].get("POL_PARAMETROS") or {}, origen="POLITICA_APROBADA",
                    fuente={"tabla": T_POL, "cod": POL_ADMISION, "ver": f["ver"], "huella": f["huella"]})
    if b.get("politica"):
        pol = b["politica"]
        return dict(pol, origen="SUPUESTO_DECLARADO_EN_COTIZACION",
                    fuente=texto(pol.get("fuente"), "politica.fuente", 200))
    return None


def precio_sugerido(margen, completo, relevante):
    if not margen:
        return None
    tipo = opcion(margen.get("tipo"), "margen.tipo", {"SOBRE_VENTAS", "SOBRE_COSTO"})
    m = num(margen.get("valor"), "margen.valor", 0, Fraction(99, 100) if tipo == "SOBRE_VENTAS" else None)
    base = opcion(margen.get("base_costo", "COMPLETO"), "margen.base_costo", {"COMPLETO", "RELEVANTE"})
    c = completo if base == "COMPLETO" else relevante
    if c is None:
        return {"tipo": tipo, "estado": "NO_ESTIMABLE", "motivo": f"costo {base} no estimable"}
    if tipo == "SOBRE_VENTAS":
        pr = c / (1 - m)
        return {"tipo": tipo, "margen": m, "base_costo": base, "costo": c, "precio": pr, "formula": "C / (1 − m)",
                "equivalente_recargo_sobre_costo": m / (1 - m), "fuente": margen.get("fuente")}
    pr = c * (1 + m)
    return {"tipo": tipo, "margen": m, "base_costo": base, "costo": c, "precio": pr, "formula": "C × (1 + m)",
            "equivalente_margen_sobre_ventas": m / (1 + m), "fuente": margen.get("fuente")}


# ---------------------------------------------------------------------------- variantes (riesgo)
def _deltas_recursos(alm, emp, doc, nuevas_q):
    """Variación de demanda por recurso si cada línea ATR toma la cantidad bruta indicada."""
    d = {}
    for l in doc["lineas_atr"]:
        if l["regla"] not in nuevas_q:
            continue
        delta = _F(nuevas_q[l["regla"]]) - _F(l["cantidad_bruta"])
        if l["destino_tipo"] == "ACTIVIDAD":
            for x in alm.vigente(T02.T_ACT, emp, l["destino"])["datos"]["ACT_RECURSOS"]:
                d[x["rec"]] = d.get(x["rec"], 0) + delta * _F(x["cant"])
        else:
            d[l["destino"]] = d.get(l["destino"], 0) + delta
    return d


def _costo_con(alm, emp, m, eventos, periodos, esc, corte, cod, dem, precio, dist):
    import copy
    m2 = copy.deepcopy(m)
    ev = list(eventos)
    for p, recs in dem.items():
        oc = f"COT:{cod}:{p}"
        m2["actividades"][oc] = {"ACT_DES": f"pedido {cod}", "ACT_UNI": "pedido",
                                 "ACT_RECURSOS": [{"rec": r, "cant": q} for r, q in sorted(recs.items()) if q],
                                 "ACT_FUENTE": "documento técnico T03"}
        ev.append({"op": "CREAR", "obj": oc,
                   "objeto": {"OBJ_TIPO": "PEDIDO", "OBJ_DES": f"pedido {cod}", "OBJ_DEM": {p: 1},
                              "OBJ_PRECIO": None if precio is None else {p: salida(_F(precio) * dist[p], 12)},
                              "OBJ_RUTA": [{"act": oc, "cant": 1, "base": "PEDIDO"}], "OBJ_FUENTE": "cotización"}})
    return T02.evaluar(alm, emp, ev, periodos, esc, corte, modelo_base=m2)


def _abst(ev):
    inf = [a for a in ev["abstenciones"] if a.get("alternativa") == "INFACTIBLE"]
    ne = [a for a in ev["abstenciones"] if a.get("alternativa") != "INFACTIBLE"]
    return inf, ne


# ---------------------------------------------------------------------------- cotizar
def cotizar(alm, emp, b, actor_cod):
    cod = codigo(b.get("cod"), "cod")
    previa = alm.vigente(T_COT, emp, cod)
    if previa and previa["datos"].get("decision"):
        raise ErrorValidacion("COTIZACION_DECIDIDA", f"{cod} ya tiene decisión humana; cree otra cotización")
    fdoc, doc = leer_documento(alm, emp, codigo(b.get("doc"), "doc"), b.get("doc_ver"))
    corte = fecha(b.get("corte", doc["corte"]), "corte")
    if corte.isoformat() != doc["corte"]:
        raise ErrorValidacion("CORTE_DISTINTO_DEL_DOCUMENTO", f"documento al corte {doc['corte']}; cotización {corte}")
    esc = codigo(b.get("escenario", "BASE"), "escenario")
    dist = _distribucion(b, doc)
    horizonte = sorted(set(dist) | {periodo(p, "horizonte") for p in b.get("horizonte") or []})
    precio = num_opt(b.get("precio_ofrecido"), "precio_ofrecido", minimo=0)
    precio_fuente = texto(b.get("precio_fuente"), "precio_fuente", 200) if precio is not None else None
    adv, trazas, motivos = list(doc["advertencias"]), [], []
    dem = demanda_pedido(doc, dist)
    m, compromisos = modelo_con_compromisos(alm, emp, cod)
    if compromisos:
        trazas.append(f"base incluye {len(compromisos)} compromiso(s) aceptado(s) por decisión humana")
    desplaza = b.get("desplaza") or []
    if desplaza:
        texto(b.get("desplaza_fuente"), "desplaza_fuente", 200)
        for e in desplaza:
            if e.get("op") not in ("ELIMINAR", "DISMINUIR", "POSTERGAR", "SUSPENDER"):
                raise ErrorValidacion("DESPLAZAMIENTO_INVALIDO", "solo ELIMINAR/DISMINUIR/POSTERGAR/SUSPENDER de pedidos existentes")
    out_estado = "ESTIMABLE"
    economia, filas, abst_inf, abst_ne = {}, [], [], []
    e2 = ed = None
    if doc["estado"] == "NO_ESTIMABLE":
        out_estado = "NO_ESTIMABLE"
        motivos.append("documento técnico NO_ESTIMABLE: " + "; ".join(p["pregunta"] for p in doc["preguntas"]))
    else:
        e2 = _costo_con(alm, emp, m, desplaza, horizonte, esc, corte, cod, dem, precio, dist)
        abst_inf, abst_ne = _abst(e2)
        if desplaza:
            ed = T02.evaluar(alm, emp, desplaza, horizonte, esc, corte, modelo_base=m)
            i2, n2 = _abst(ed)
            abst_inf += i2
            abst_ne += n2
        if abst_ne:
            out_estado = "NO_ESTIMABLE"
            motivos += [f"{a['rec']} {a['periodo']}: {a['motivo']}" for a in abst_ne]
        if abst_inf:
            motivos += [f"cuello de botella {a['rec']} {a['periodo']}: {a['motivo']}" for a in abst_inf]
    if e2 is not None and not abst_ne and not abst_inf:
        r2 = e2["resumen"]
        C0, C2 = r2["costo_base"], r2["costo_alternativa"]
        Cd = ed["resumen"]["costo_alternativa"] if ed else C0
        trans = r2["transicion"] - (ed["resumen"]["transicion"] if ed else 0)
        V = _F(doc["explosion"]["costo_valorizado_supuesto"])
        inc_rec = C2 - Cd
        inc = inc_rec + V + trans
        # costo de oportunidad (pedido desplazado)
        oport = {"ingreso_perdido": Fraction(0), "costo_evitado_desplazado": C0 - Cd, "costo_oportunidad": Fraction(0),
                 "desplazados": []}
        if desplaza:
            m_alt, tr = T02.aplicar_eventos(m, desplaza, horizonte, alm, emp)
            ib, ia = _ingresos_objetos(m, horizonte), _ingresos_objetos(m_alt, horizonte)
            for o in sorted(set(ib) | set(ia)):
                b0, a0 = ib.get(o), ia.get(o)
                qb_, qa_ = (b0 or {}).get("cantidad", 0), (a0 or {}).get("cantidad", 0)
                if qb_ == qa_ and (b0 or {}).get("ingreso") == (a0 or {}).get("ingreso"):
                    continue
                if (b0 or {}).get("sin_precio") or (a0 or {}).get("sin_precio"):
                    out_estado = "NO_ESTIMABLE"
                    motivos.append(f"precio del pedido desplazado {o} no declarado: costo de oportunidad NO_ESTIMABLE")
                    continue
                perd = (b0 or {}).get("ingreso", 0) - (a0 or {}).get("ingreso", 0)
                oport["ingreso_perdido"] += perd
                oport["desplazados"].append({"obj": o, "cantidad_base": qb_, "cantidad_alt": qa_, "ingreso_perdido": perd})
            oport["costo_oportunidad"] = oport["ingreso_perdido"] - oport["costo_evitado_desplazado"]
            oport["traza"] = tr
        relevante = inc + oport["costo_oportunidad"]
        # costo completo del alcance
        q_alt_tot = {}
        for f in e2["recursos"]:
            if f.get("estado") == "ESTIMABLE":
                q_alt_tot[(f["rec"], f["periodo"])] = f["q_alt"]
        comp_rec, no_asig, completo = [], [], Fraction(0)
        uni = {f["cod"]: f["datos"].get("REC_UNI") for f in alm.listar(T01.TABLA_REC, emp)}
        for p, recs in dem.items():
            for r, q in sorted(recs.items()):
                t, regla = tasa_completa(alm, emp, r, p, esc, corte, q_alt_tot.get((r, p)))
                if t is None:
                    no_asig.append({"rec": r, "periodo": p, "cantidad": q, "motivo": regla})
                    continue
                completo += q * t
                comp_rec.append({"rec": r, "periodo": p, "cantidad": q, "uni": uni.get(r), "tasa_completa": t,
                                 "regla_tasa": regla, "costo_completo": q * t})
        if no_asig:
            adv.append("recursos sin tasa de capacidad no asignados al costo completo: " +
                       ", ".join(x["rec"] for x in no_asig) + " (no se afirma costo total empresarial)")
        tasas = {(x["rec"], x["periodo"]): x["tasa_completa"] for x in comp_rec}
        comp_cte = []
        for c in doc.get("componentes") or []:
            fc = alm.vigente(T03.T_CTE, emp, c["cte"])
            if fc and fc["datos"].get("CTE_COSTO_VALORIZADO") is not None:
                q = _F(c.get("cant", 1)) * _F(doc["cantidad"])
                comp_cte.append({"cte": c["cte"], "cantidad": q, "costo_unitario": _F(fc["datos"]["CTE_COSTO_VALORIZADO"]),
                                 "costo": q * _F(fc["datos"]["CTE_COSTO_VALORIZADO"]), "fuente": fc["datos"]["CTE_FUENTE"]})
        completo_total = completo + V
        # costo completo por actividad: reparto proporcional de cada recurso según consumo de la actividad
        tot_rec = {}
        for x in doc["actividad_recurso"]:
            tot_rec[x["rec"]] = tot_rec.get(x["rec"], 0) + _F(x["cantidad"])
        mats = {k: _F(v) for k, v in doc["materiales"].items()}
        for k, v in mats.items():
            tot_rec[k] = tot_rec.get(k, 0) + v
        costo_rec_total = {}
        for x in comp_rec:
            costo_rec_total[x["rec"]] = costo_rec_total.get(x["rec"], 0) + x["costo_completo"]
        por_act = {}
        for x in doc["actividad_recurso"]:
            r = x["rec"]
            if r in costo_rec_total and tot_rec.get(r):
                por_act[x["act"]] = por_act.get(x["act"], 0) + costo_rec_total[r] * _F(x["cantidad"]) / tot_rec[r]
        for k, v in mats.items():
            if k in costo_rec_total and tot_rec.get(k):
                por_act[f"MATERIAL:{k}"] = por_act.get(f"MATERIAL:{k}", 0) + costo_rec_total[k] * v / tot_rec[k]
        conc = sum(por_act.values(), Fraction(0)) + V
        for f in e2["recursos"]:
            if f.get("estado") != "ESTIMABLE":
                continue
            fila = {k: f[k] for k in ("rec", "periodo", "q_base", "q_alt", "costo_base", "costo_alt", "delta", "comportamiento",
                                      "evitabilidad", "regimen_base", "regimen_alt", "fuentes")}
            fila["q_pedido"] = dem.get(f["periodo"], {}).get(f["rec"], 0)
            fila["uni"] = uni.get(f["rec"])
            if fila["q_pedido"]:
                c = T01.resolver_condicion(alm, emp, f["rec"], f["periodo"], esc, corte)
                fila["exposiciones"] = c.get("exposiciones", [])
            filas.append(fila)
        caja = "NO_ESTIMABLE: sin cláusulas de cobro/pago (PLAN o fuente documentada); devengo ≠ caja"
        if b.get("condiciones_caja"):
            cc = b["condiciones_caja"]
            texto(cc.get("fuente"), "condiciones_caja.fuente", 200)
            cob, pag = int(num(cc.get("cobro_meses", 0), "cobro_meses", 0)), int(num(cc.get("pago_meses", 0), "pago_meses", 0))
            flujo = {}
            for p in horizonte:
                inc_p = sum((f["delta"] for f in e2["recursos"] if f.get("estado") == "ESTIMABLE" and f["periodo"] == p), Fraction(0))
                if ed:
                    inc_p -= sum((f["delta"] for f in ed["recursos"] if f.get("estado") == "ESTIMABLE" and f["periodo"] == p), Fraction(0))
                pp = sumar_meses(p, pag)
                flujo[pp] = flujo.get(pp, 0) - inc_p
                if precio is not None and p in dist:
                    pc = sumar_meses(p, cob)
                    flujo[pc] = flujo.get(pc, 0) + precio * dist[p]
            if V:
                adv.append("caja de componentes valorizados no estimable: sin cláusulas de pago por componente")
            caja = {"supuesto": cc.get("fuente"), "flujo_por_mes": dict(sorted(flujo.items())),
                    "nota": "flujo incremental de recursos y cobro del precio; oportunidad no es caja"}
        economia = {"costo_base": C0, "costo_con_desplazamiento": Cd, "costo_con_pedido": C2,
                    "costo_incremental_recursos": inc_rec, "costo_valorizado_supuesto": V, "transicion": trans,
                    "costo_incremental": inc, "oportunidad": oport, "costo_relevante_total": relevante,
                    "costo_completo_alcance": {"total": completo_total, "por_recurso": comp_rec, "por_componente": comp_cte,
                                               "por_actividad": [{"act": a, "costo_completo": v} for a, v in sorted(por_act.items())],
                                               "no_asignados": no_asig, "conciliacion": {"suma_actividades_y_componentes": conc,
                                                                                         "total": completo_total,
                                                                                         "cuadra": conc == completo_total},
                                               "regla": "cantidades del pedido × tasa completa del recurso; recursos sin "
                                                        "vínculo/tasa se mantienen a nivel empresa"},
                    "caja": caja}
        if precio is not None:
            economia["contribucion"] = precio - relevante
            economia["utilidad_incremental"] = precio - relevante
            economia["margen_contribucion_sobre_ventas"] = (precio - relevante) / precio if precio else None
            economia["resultado_sobre_costo_completo"] = precio - completo_total
            if precio < completo_total and precio > relevante:
                adv.append("precio ofrecido < costo completo del alcance: cubre el costo relevante de corto plazo, "
                           "no el costo completo (evaluar política de largo plazo)")
        if V:
            adv.append("componentes con costo ABC ya valorizado (SUPUESTO) tratados como costo incremental: "
                       "sin descomposición por recurso no se aplican funciones económicas")
    elif e2 is not None and abst_inf and not abst_ne:
        economia = {"costo_base": e2["resumen"]["costo_base"], "costo_con_pedido": None,
                    "nota": "capacidad máxima excedida: el costo con pedido es INFACTIBLE sin desplazar o ampliar capacidad"}
    # restricciones: plazo, calidad, capacidad
    prog = doc.get("programa")
    plazo = {"estado": "NO_RESPALDADO", "factible": None}
    if prog and prog.get("estado") == "ESTIMABLE" and "fecha_factible" in prog:
        plazo = {"estado": "PROGRAMA_T03", "factible": prog["fecha_factible"], "fecha_entrega_estimada": prog["fecha_entrega_estimada"],
                 "fecha_solicitada": prog.get("fecha_solicitada"), "ruta_critica": prog["ruta_critica"], "dias_habiles": prog["dias_habiles"]}
    elif b.get("plazo_declarado"):
        pd = b["plazo_declarado"]
        plazo = {"estado": "DECLARADO", "factible": bool(pd.get("factible")),
                 "fuente": texto(pd.get("fuente"), "plazo_declarado.fuente", 200)}
    calidad = {"estado": "NO_RESPALDADA", "factible": None}
    if b.get("calidad"):
        cq = b["calidad"]
        if not isinstance(cq.get("factible"), bool):
            raise ErrorValidacion("CALIDAD_INVALIDA", "calidad.factible debe ser booleano")
        calidad = {"estado": "DECLARADA", "factible": cq["factible"], "fuente": texto(cq.get("fuente"), "calidad.fuente", 200)}
    contexto = {"escenario": esc, "periodo": horizonte[0], **{k: str(v) for k, v in (b.get("contexto") or {}).items()}}
    pol = politica_vigente(alm, emp, corte, b, contexto)
    margen = b.get("margen") or (pol or {}).get("margen")
    completo_total = (economia.get("costo_completo_alcance") or {}).get("total")
    relevante = economia.get("costo_relevante_total")
    sug = precio_sugerido(margen, completo_total, relevante)
    pol_chk = None
    if pol and economia.get("contribucion") is not None:
        cmin = num_opt(pol.get("contribucion_minima"), "politica.contribucion_minima")
        mmin = num_opt(pol.get("margen_contribucion_minimo"), "politica.margen_contribucion_minimo")
        ok = True
        if cmin is not None and economia["contribucion"] < cmin:
            ok = False
        if mmin is not None and (economia.get("margen_contribucion_sobre_ventas") or 0) < mmin:
            ok = False
        pol_chk = {"cumple": ok, "contribucion_minima": cmin, "margen_contribucion_minimo": mmin,
                   "origen": pol["origen"], "fuente": pol["fuente"]}
    # riesgo: escenarios coherentes o sensibilidad declarada (sin recargo correlacional)
    riesgo = None
    if e2 is not None and economia.get("costo_con_pedido") is not None:
        riesgo = _riesgo(alm, emp, doc, m, desplaza, horizonte, esc, corte, cod, dem, precio, dist,
                         economia, ed)
    # recomendación
    if out_estado == "NO_ESTIMABLE":
        rec = "NO_ESTIMABLE"
    elif abst_inf:
        rec = "RECHAZAR_O_DESPLAZAR_POR_CUELLO_DE_BOTELLA"
    elif doc["estado"] == "REQUIERE_DESCOMPOSICION":
        rec = "REVISAR"
        motivos.append("componente C39 sin descomposición: no alimenta horas ni capacidad")
    elif plazo["factible"] is False or calidad["factible"] is False:
        rec = "NO_ACEPTAR_FECHA_O_CALIDAD_NO_FACTIBLE"
        motivos.append("fecha solicitada no factible" if plazo["factible"] is False else "calidad no factible")
    elif precio is None:
        rec = "COTIZAR_CON_PRECIO_MINIMO_Y_SUGERIDO"
    elif economia["contribucion"] <= 0:
        rec = "RENEGOCIAR_O_RECHAZAR"
        motivos.append("precio ofrecido no cubre el costo relevante (incremental + oportunidad)")
    elif plazo["factible"] is None or calidad["factible"] is None:
        rec = "REVISAR"
        motivos.append("condición crítica no respaldada: " + ", ".join(
            n for n, x in (("plazo/capacidad", plazo), ("calidad", calidad)) if x["factible"] is None))
    elif pol_chk and not pol_chk["cumple"]:
        rec = "REVISAR_POLITICA"
        motivos.append("contribución inferior a la política vigente")
    else:
        rec = REC_FAVORABLE
    if rec != "NO_ESTIMABLE" and riesgo and riesgo.get("contribucion_negativa_en_escenarios"):
        adv.append(f"riesgo: contribución negativa en {riesgo['contribucion_negativa_en_escenarios']} de "
                   f"{riesgo.get('n_escenarios')} escenarios coherentes")
    precios = {"minimo_corto_plazo": relevante, "referencia_costo_completo": completo_total, "sugerido": sug,
               "precio_ofrecido": precio, "precio_fuente": precio_fuente,
               "precio_mercado": num_opt(b.get("precio_mercado"), "precio_mercado", minimo=0),
               "nota": "precio mínimo = costo relevante (incremental + oportunidad + transición) en el horizonte y "
                       "restricciones dados; el precio de mercado es información de demanda, no costo"}
    nucleo = {
        "cod": cod, "emp": emp, "cotizado_por": actor_cod, "doc": {"cod": fdoc["cod"], "ver": fdoc["ver"], "huella": doc["huella"]},
        "huella_comun": doc["huella"], "corte": corte.isoformat(), "escenario": esc, "periodos": horizonte,
        "distribucion": dist, "precio_ofrecido": precio, "precio_fuente": precio_fuente,
        "compromisos_en_base": compromisos, "desplaza": desplaza, "economia": economia, "recursos": filas,
        "demanda_pedido": dem, "demanda_pedido_exacta": {p: {r: str(q) for r, q in recs.items()} for p, recs in dem.items()},
        "distribucion_exacta": {p: str(v) for p, v in dist.items()}, "precios": precios, "politica": pol_chk, "riesgo": riesgo,
        "restricciones": {"plazo": plazo, "calidad": calidad,
                          "cuello_botella": [{"rec": a["rec"], "periodo": a["periodo"], "motivo": a["motivo"]} for a in abst_inf]},
        "estado": out_estado, "recomendacion": rec, "motivos": motivos, "advertencias": adv, "trazas": trazas,
        "nota_autoridad": NOTA_AUTORIDAD,
    }
    nucleo["salida_mn01"] = _salida_mn01(nucleo, doc)
    nucleo["salida_mn02"] = _salida_mn02(alm, emp, nucleo, doc, fdoc)
    out = a_json(nucleo)
    out["huella_cotizacion"] = huella(out)
    return out


def _riesgo(alm, emp, doc, m, desplaza, horizonte, esc, corte, cod, dem, precio, dist, economia, ed):
    base_ref = economia["costo_con_desplazamiento"]
    extra = economia["costo_valorizado_supuesto"] + economia["transicion"] + economia["oportunidad"]["costo_oportunidad"]

    def relevante_con(nuevas):
        d = _deltas_recursos(alm, emp, doc, nuevas)
        dem2 = {p: {r: max(Fraction(0), q + d.get(r, 0) * dist[p]) for r, q in recs.items()} for p, recs in dem.items()}
        for p in dem2:
            for r, dq in d.items():
                if r not in dem2[p]:
                    dem2[p][r] = max(Fraction(0), dq * dist[p])
        ev = _costo_con(alm, emp, m, desplaza, horizonte, esc, corte, cod, dem2, precio, dist)
        if ev["abstenciones"]:
            return None
        return ev["resumen"]["costo_alternativa"] - base_ref + extra

    dist_doc = doc.get("distribucion")
    if dist_doc:
        vals = []
        for e in dist_doc["escenarios"]:
            merma = {l["regla"]: _F(l["merma"]) for l in doc["lineas_atr"]}
            nuevas = {r: _F(q) / (1 - merma[r]) for r, q in e["cantidades"].items()}
            v = relevante_con(nuevas)
            vals.append({"ot": e["ot"], "costo_relevante": v, "contribucion": None if (v is None or precio is None) else precio - v})
        ok = [x["costo_relevante"] for x in vals if x["costo_relevante"] is not None]
        neg = sum(1 for x in vals if x["contribucion"] is not None and x["contribucion"] < 0)
        return {"metodo": "ESCENARIOS_COHERENTES_RESIDUOS_CONJUNTOS", "estado": "EMPIRICO_NO_VALIDADO",
                "n_escenarios": len(vals), "escenarios": vals,
                "minimo": min(ok) if ok else None, "maximo": max(ok) if ok else None,
                "media": sum(ok) / len(ok) if ok else None, "contribucion_negativa_en_escenarios": neg,
                "nota": "cada trayectoria se valora completa antes de agregar; sin recargo correlacional. "
                        "Validación probabilística pendiente de T16/T17."}
    lineas = [l for l in doc["lineas_atr"] if l.get("sensibilidad")]
    if not lineas:
        return {"metodo": "NINGUNO", "estado": "SIN_INCERTIDUMBRE_DECLARADA"}
    bajo = relevante_con({l["regla"]: l["sensibilidad"]["bajo"] for l in lineas})
    alto = relevante_con({l["regla"]: l["sensibilidad"]["alto"] for l in lineas})
    return {"metodo": "SENSIBILIDAD_DECLARADA", "estado": "NO_PROBABILISTICO",
            "costo_relevante_bajo": bajo, "costo_relevante_alto": alto,
            "contribucion_bajo": None if (precio is None or alto is None) else precio - alto,
            "contribucion_alto": None if (precio is None or bajo is None) else precio - bajo,
            "contribucion_negativa_en_escenarios": 0 if precio is None or alto is None or precio - alto >= 0 else 1,
            "n_escenarios": 2,
            "nota": "sin historia: rango por sensibilidad técnica declarada; no es P05–P95"}


def _salida_mn01(n, doc):
    e = n["economia"]
    return {"esquema": "REYNA_SUP_PEDIDO_MN01-1", "huella_comun": n["huella_comun"], "cotizacion": n["cod"],
            "cantidades": [{"regla": l["regla"], "destino": l["destino"], "uni": l["uni"], "cantidad_bruta": l["cantidad_bruta"],
                            "origen": l["origen"]} for l in doc["lineas_atr"]],
            "costo_incremental": e.get("costo_incremental"), "costo_oportunidad": (e.get("oportunidad") or {}).get("costo_oportunidad"),
            "costo_relevante_total": e.get("costo_relevante_total"),
            "costo_completo": (e.get("costo_completo_alcance") or {}).get("total"),
            "costo_por_recurso": (e.get("costo_completo_alcance") or {}).get("por_recurso", []),
            "costo_por_actividad": (e.get("costo_completo_alcance") or {}).get("por_actividad", []),
            "costo_por_componente": (e.get("costo_completo_alcance") or {}).get("por_componente", []),
            "incremental_por_recurso": [{"rec": f["rec"], "periodo": f["periodo"], "costo_base": f["costo_base"],
                                         "costo_con_pedido": f["costo_alt"], "incremental": f["delta"]} for f in n["recursos"]],
            "precio_minimo": n["precios"]["minimo_corto_plazo"], "precio_sugerido": n["precios"]["sugerido"],
            "contribucion": e.get("contribucion"), "riesgo": n["riesgo"], "recomendacion": n["recomendacion"],
            "trazas": n["trazas"] + doc["trazas"]}


def _salida_mn02(alm, emp, n, doc, fdoc):
    uni_act = {}
    for a in doc["actividades"]:
        f = alm.vigente(T02.T_ACT, emp, a)
        uni_act[a] = f["datos"]["ACT_UNI"] if f else None
    uni_rec = {f["cod"]: f["datos"].get("REC_UNI") for f in alm.listar(T01.TABLA_REC, emp)}
    prog = doc.get("programa") or {}
    plan_precio = ({"valor": n["precio_ofrecido"], "fuente": n["precio_fuente"]} if n["precio_ofrecido"] is not None
                   else "PENDIENTE_FUENTE_PLAN")
    return {"esquema": "REYNA_SUP_PEDIDO_MN02-1",
            "naturaleza": "ADAPTADOR_EXPLICITO_DE_PEDIDO_PROPUESTO: no es C39-1 (C39 publica hechos cerrados) ni modifica "
                          "MN02 oficial; validación contra C39/PLAN nativo PENDIENTE_C0",
            "huella_comun": n["huella_comun"], "doc": fdoc["cod"], "doc_ver": fdoc["ver"], "cotizacion": n["cod"],
            "actividades": [{"act": a, "cantidad": q, "uni": uni_act.get(a)} for a, q in sorted(doc["actividades"].items())],
            "actividad_recurso": doc["actividad_recurso"],
            "materiales": [{"rec": r, "cantidad": q, "uni": uni_rec.get(r)} for r, q in sorted(doc["materiales"].items())],
            "lotes": [t for t in doc["trazas"] if "lote" in t],
            "precedencias": doc.get("precedencias") or [], "ruta_critica": prog.get("ruta_critica"),
            "calendario": prog or "NO_ESTIMABLE: sin capacidad diaria declarada",
            "necesidades_capacidad": [{"rec": r, "periodo": p, "cantidad": q, "uni": uni_rec.get(r)}
                                      for p, recs in sorted(n["demanda_pedido"].items()) for r, q in sorted(recs.items())],
            "fecha_solicitada": doc.get("fecha_solicitada"), "fecha_entrega_estimada": prog.get("fecha_entrega_estimada"),
            "plan": {"precio": plan_precio, "cobro": "PENDIENTE_FUENTE_PLAN", "pago_operativo": "PENDIENTE_FUENTE_PLAN",
                     "multa": "PENDIENTE_FUENTE_PLAN",
                     "fecha_compromiso": doc.get("fecha_solicitada") or "AUSENTE_DECLARADA"}}


# ---------------------------------------------------------------------------- rutas
def r_cotizar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("COTIZAR", emp)
    out = cotizar(ctx.almacen, emp, ctx.body, actor.cod)
    reg = ctx.almacen.guardar(T_COT, emp, out["cod"], out, actor.cod, motivo=texto(ctx.body.get("motivo", "cotización"), "motivo", 300),
                              clase_dato="ESCENARIO")
    out["version"] = reg["ver"]
    out["sello"] = ctx.almacen.sellar("COTIZACION", emp, {k: v for k, v in out.items() if k != "version"}, actor.cod)
    return out


def r_decidir(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("DECIDIR_PEDIDO", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    alm = ctx.almacen
    f = alm.vigente(T_COT, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"cotización {cod}")
    d = f["datos"]
    if d.get("decision"):
        raise ErrorValidacion("YA_DECIDIDA", f"{cod}: {d['decision']['decision']}")
    if d.get("cotizado_por") == actor.cod:
        raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien cotiza no decide la admisión")
    dec = opcion(b.get("decision"), "decision", DECISIONES)
    motivo = texto(b.get("motivo"), "motivo", 300)
    docv = alm.vigente(T03.T_DOC, emp, d["doc"]["cod"])
    if docv is None or docv["datos"].get("huella") != d["huella_comun"]:
        raise ErrorValidacion("COTIZACION_DESACTUALIZADA", "el documento técnico cambió: vuelva a cotizar")
    just = None
    if dec == "ACEPTAR":
        if d["estado"] != "ESTIMABLE" or d["recomendacion"] in ("NO_ESTIMABLE", "RECHAZAR_O_DESPLAZAR_POR_CUELLO_DE_BOTELLA"):
            raise ErrorValidacion("DECISION_NO_ADMISIBLE", f"no se puede aceptar con recomendación {d['recomendacion']}")
        if d.get("precio_ofrecido") is None:
            raise ErrorValidacion("PRECIO_REQUERIDO", "aceptar exige precio ofrecido con fuente")
        if d["recomendacion"] != REC_FAVORABLE:
            just = texto(b.get("justificacion_desvio"), "justificacion_desvio", 500)
    reg_dec = {"decision": dec, "motivo": motivo, "justificacion_desvio": just, "actor": actor.cod, "actor_origen": actor.origen,
               "ts": alm.reloj(), "recomendacion_al_decidir": d["recomendacion"], "huella_cotizacion": d["huella_cotizacion"],
               "orden_trabajo": "NO_CREADA: la apertura de OT corresponde al flujo autorizado del aplicativo (PENDIENTE_C0)",
               "real": "NO_PUBLICADO: la decisión no crea ni modifica REAL"}
    nd = dict(d, decision=reg_dec)
    reg = alm.guardar(T_COT, emp, cod, nd, actor.cod, motivo=f"decisión {dec}", clase_dato="PLAN", esperado_ver=f["ver"])
    sello = alm.sellar("DECISION_PEDIDO", emp, {"cotizacion": cod, "ver": reg["ver"], "decision": reg_dec}, actor.cod)
    return {"cotizacion": cod, "ver": reg["ver"], "decision": reg_dec, "sello": sello,
            "orden_trabajo": reg_dec["orden_trabajo"], "real": reg_dec["real"]}


def r_get(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    cod = ctx.params["cod"]
    if ctx.q("ver"):
        h = [x for x in ctx.almacen.historial(T_COT, emp, cod) if str(x["ver"]) == ctx.q("ver")]
        if not h:
            raise ErrorValidacion("NO_EXISTE", "versión inexistente")
        return dict(h[0]["datos"], version=h[0]["ver"])
    f = ctx.almacen.vigente(T_COT, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"cotización {cod}")
    return dict(f["datos"], version=f["ver"])


def tablas_exportacion(d, salida_):
    """Tablas planas (nombre → filas) para CSV/XLSX: mismas cifras que la API."""
    t = {}
    if salida_ in ("MN01", "COMPLETA"):
        e, m1 = d.get("economia") or {}, d["salida_mn01"]
        t["MN01_RESUMEN"] = [{"concepto": k, "valor": v} for k, v in (
            ("cotizacion", d["cod"]), ("huella_comun", d["huella_comun"]), ("estado", d["estado"]),
            ("recomendacion", d["recomendacion"]), ("precio_ofrecido", d.get("precio_ofrecido")),
            ("costo_base", e.get("costo_base")), ("costo_con_pedido", e.get("costo_con_pedido")),
            ("costo_incremental", e.get("costo_incremental")),
            ("costo_oportunidad", (e.get("oportunidad") or {}).get("costo_oportunidad")),
            ("costo_relevante_total", e.get("costo_relevante_total")), ("costo_completo", m1.get("costo_completo")),
            ("contribucion", e.get("contribucion")), ("precio_minimo", m1.get("precio_minimo")),
            ("precio_sugerido", (m1.get("precio_sugerido") or {}).get("precio")))]
        t["MN01_INCREMENTAL"] = m1["incremental_por_recurso"]
        t["MN01_COSTO_RECURSO"] = [{k: v for k, v in x.items()} for x in m1["costo_por_recurso"]]
        t["MN01_COSTO_ACTIVIDAD"] = m1["costo_por_actividad"]
        t["MN01_COSTO_COMPONENTE"] = m1["costo_por_componente"]
    if salida_ in ("MN02", "COMPLETA"):
        m2 = d["salida_mn02"]
        t["MN02_ACTIVIDADES"] = m2["actividades"]
        t["MN02_MATERIALES"] = m2["materiales"]
        t["MN02_CAPACIDAD"] = m2["necesidades_capacidad"]
        t["MN02_PRECEDENCIAS"] = [{"antes": a, "despues": b_} for a, b_ in m2["precedencias"]]
        cal = m2["calendario"] if isinstance(m2["calendario"], dict) else {}
        t["MN02_PROGRAMA"] = [dict(act=a, **v) for a, v in (cal.get("actividades") or {}).items()]
        t["MN02_PLAN"] = [{"campo": k, "valor": v if not isinstance(v, dict) else f"{v.get('valor')} ({v.get('fuente')})"}
                          for k, v in m2["plan"].items()]
    return t


def _celda(v):
    if isinstance(v, (list, dict)):
        import json
        return json.dumps(v, ensure_ascii=False)
    return v


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    cod = ctx.params["cod"]
    f = ctx.almacen.vigente(T_COT, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"cotización {cod}")
    d = f["datos"]
    sal = opcion(ctx.q("salida", "MN01"), "salida", {"MN01", "MN02", "COMPLETA"})
    fmt = opcion(ctx.q("formato", "json"), "formato", {"json", "csv", "xlsx"})
    if fmt == "json":
        cont = {"MN01": d["salida_mn01"], "MN02": d["salida_mn02"]}.get(sal) or {"MN01": d["salida_mn01"], "MN02": d["salida_mn02"]}
        ctx.almacen.sellar("EXPORTACION", emp, {"cotizacion": cod, "ver": f["ver"], "salida": sal, "formato": fmt,
                                                 "sha256": hashlib.sha256(repr(cont).encode()).hexdigest()}, actor.cod)
        return {"huella_comun": d["huella_comun"], "version": f["ver"], "salida": cont}
    tablas = tablas_exportacion(d, sal)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["# REYNA Superior — cotización", cod, "v", f["ver"], "huella_comun", d["huella_comun"], "SINTETICO/ENSAYO"])
        for nombre, filas in tablas.items():
            w.writerow([])
            w.writerow([f"## {nombre}"])
            cols = sorted({k for r in filas for k in r}) if filas else []
            w.writerow(cols)
            for r in filas:
                w.writerow([_celda(r.get(c)) for c in cols])
        data = buf.getvalue().encode("utf-8-sig")
        ctype = "text/csv; charset=utf-8"
    else:
        from openpyxl import Workbook
        wb = Workbook()
        ws0 = wb.active
        ws0.title = "IDENTIDAD"
        for fila in (("cotizacion", cod), ("version", f["ver"]), ("huella_comun", d["huella_comun"]),
                     ("huella_cotizacion", d["huella_cotizacion"]), ("rotulo", "SINTETICO / ENSAYO — no es REAL"),
                     ("nota", NOTA_AUTORIDAD)):
            ws0.append(list(fila))
        for nombre, filas in tablas.items():
            ws = wb.create_sheet(nombre[:31])
            cols = sorted({k for r in filas for k in r}) if filas else ["(sin filas)"]
            ws.append(cols)
            for r in filas:
                ws.append([_celda(r.get(c)) for c in cols])
        bio = io.BytesIO()
        wb.save(bio)
        data = bio.getvalue()
        ctype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ctx.almacen.sellar("EXPORTACION", emp, {"cotizacion": cod, "ver": f["ver"], "salida": sal, "formato": fmt,
                                             "sha256": hashlib.sha256(data).hexdigest()}, actor.cod)
    return {"_binario": data, "_ctype": ctype}


RUTAS = [
    Ruta("POST", "/api/superior/cotizador/cotizar", r_cotizar, "COTIZAR",
         "Cotiza desde el documento técnico T03 con T01/T02: incremental, completo, oportunidad, precio mínimo/sugerido, recomendación"),
    Ruta("POST", "/api/superior/cotizador/decidir", r_decidir, "DECIDIR_PEDIDO",
         "Registra la decisión humana (no abre OT ni publica REAL)"),
    Ruta("GET", "/api/superior/cotizador/cotizacion/{cod}", r_get, "LEER", "Consultar cotización (versión)"),
    Ruta("GET", "/api/superior/cotizador/exportar/{cod}", r_exportar, "EXPORTAR", "Exportar MN01/MN02 en json/csv/xlsx"),
    Ruta("GET", "/api/superior/cotizador/listar", lambda c: crud_listar(c, T_COT), "LEER", "Listar cotizaciones"),
]

PANEL = {
    "id": "cotizador", "orden": "04", "titulo": "Cotizar y admitir pedido",
    "descripcion": "Desde el documento técnico: costo incremental vs completo, oportunidad, precio mínimo y sugerido, "
                   "plazo/calidad/capacidad y recomendación. La decisión la registra un gerente; no abre OT.",
    "acciones": [
        {"titulo": "Cotizar", "metodo": "POST", "ruta": "/api/superior/cotizador/cotizar",
         "ejemplo": {"emp": "SYN-CIRC", "cod": "COT-CIRCUITO-01", "doc": "ENSAYO-CIRCUITO-01", "periodo": "2026-02",
                     "escenario": "SHOCK", "precio_ofrecido": 500, "precio_fuente": "SUPUESTO: solicitud del cliente (ensayo)",
                     "calidad": {"factible": True, "fuente": "SUPUESTO: revisión de calidad (ensayo)"},
                     "margen": {"tipo": "SOBRE_VENTAS", "valor": 0.2, "base_costo": "COMPLETO", "fuente": "SUPUESTO"}}},
        {"titulo": "Decidir (gerente)", "metodo": "POST", "ruta": "/api/superior/cotizador/decidir",
         "ejemplo": {"emp": "SYN-CIRC", "cod": "COT-CIRCUITO-01", "decision": "ACEPTAR", "motivo": "contribución positiva"}},
        {"titulo": "Listar cotizaciones", "metodo": "GET", "ruta": "/api/superior/cotizador/listar"},
    ],
}

"""T11 — Analítica prescriptiva: del problema relevante a alternativas comparables y justificadas.

Un problema proviene de un sello DIAGNOSTICO (causa) o RELEVANCIA (crítico). Cada alternativa es
un conjunto de eventos del perfil (T02) con acción, responsable sugerido, horizonte, costo de implementación
(con fuente; nunca se supone cero) y restricciones. Se evalúa contra la base con iguales corte,
horizonte y escenarios; «no intervenir» siempre está presente. Si la evidencia del problema es
insuficiente se recomienda ABSTENERSE y medir. Recomendar no es aprobar: la aprobación es un acto
humano separado (APROBAR_PROPUESTA, segregación) y no ejecuta nada ni publica REAL.
"""
from __future__ import annotations

import csv
import io
from fractions import Fraction

from .nucleo.fechas import fecha, periodo, periodo_de, indice_mes
from .nucleo.numeros import ErrorValidacion, a_json, codigo, num, opcion, texto
from .nucleo.servidor import Ruta
from . import t02_perfil as T02

T_PRO = "PROPUESTA"
NO_INTERVENIR = "NO_INTERVENIR"
EVIDENCIA_INSUFICIENTE = {"HIPOTESIS_NO_CONFIRMADA", "DATO_FALTANTE"}
RESTRICCIONES = ("PRESUPUESTO_MAX", "INICIO_MAX_MESES", "DECLARADA")


def _problema(alm, emp, p):
    if not isinstance(p, dict):
        raise ErrorValidacion("CAMPO_REQUERIDO", "problema {sello, causa|clave}", campo="problema")
    s = alm.leer_sello(p.get("sello") or "")
    if s is None or s["emp"] != emp or s["tipo"] not in ("DIAGNOSTICO", "RELEVANCIA"):
        raise ErrorValidacion("NO_EXISTE", "problema: sello DIAGNOSTICO o RELEVANCIA inexistente para la empresa", campo="problema")
    c = s["contenido"]
    if s["tipo"] == "DIAGNOSTICO":
        cod = texto(p.get("causa"), "problema.causa", 120)
        x = next((r for r in c["ranking"] if r["cod"] == cod), None)
        if x is None:
            f = next((r for r in c["faltantes"] if f"{r['recurso']}:faltante" == cod), None)
            if f is None:
                raise ErrorValidacion("NO_EXISTE", f"causa {cod} no está en el diagnóstico", campo="problema")
            return {"tipo": "DIAGNOSTICO", "sello": s["huella"], "cod": cod, "descripcion": f["motivo"], "monto": None,
                    "evidencia": "DATO_FALTANTE", "recurso": f["recurso"], "medicion": f["medicion_contraste"]}
        return {"tipo": "DIAGNOSTICO", "sello": s["huella"], "cod": cod, "descripcion": x["causa"], "monto": x["aporte"],
                "evidencia": x["evidencia"], "recurso": x["recurso"], "medicion": x["medicion_contraste"]}
    clave = texto(p.get("clave"), "problema.clave", 120)
    x = next((r for r in c["ranking"] if str(r["clave"]) == clave), None)
    if x is None:
        raise ErrorValidacion("NO_EXISTE", f"clave {clave} no está en el ranking", campo="problema")
    if not x["critico"]:
        raise ErrorValidacion("PROBLEMA_NO_CRITICO", f"{clave} no es crítico según el criterio sellado ({x['motivo']})",
                              campo="problema")
    return {"tipo": "RELEVANCIA", "sello": s["huella"], "cod": clave, "monto": x["monto"],
            "descripcion": f"{c['nivel']} {clave}: {x['participacion_abs']:.1%} del {c['metrica']} (criterio {x['motivo']})",
            "evidencia": "RELEVANCIA_CRITICA", "recurso": clave if c["nivel"] == "RECURSO" else None,
            "medicion": "Diagnosticar causas (T09) antes de elegir la acción"}


def _ingresos_modelo(m, periodos):
    """Ingresos por periodo del modelo (demanda no suspendida × precio). None si falta precio con demanda."""
    tot = {}
    for cod, o in m["objetos"].items():
        susp = o.get("_suspendido", set())
        for p in periodos:
            q = Fraction(0) if p in susp else Fraction(str(o.get("OBJ_DEM", {}).get(p, 0)))
            if q == 0:
                continue
            precio = (o.get("OBJ_PRECIO") or {}).get(p)
            if precio is None:
                return None, f"objeto {cod} sin precio en {p}"
            tot[p] = tot.get(p, Fraction(0)) + q * Fraction(str(precio))
    return tot, None


def evaluar_alternativa(alm, emp, eventos, periodos, esc, corte):
    """Δcosto (T02, con transición), Δingresos y efecto en resultado; estado y motivos."""
    base_m = T02.cargar_modelo(alm, emp)
    ev = T02.evaluar(alm, emp, eventos, periodos, esc, corte, modelo_base=base_m)
    alt_m, _ = T02.aplicar_eventos(base_m, eventos, periodos, alm, emp)
    ib, mb = _ingresos_modelo(base_m, periodos)
    ia, ma = _ingresos_modelo(alt_m, periodos)
    r = ev["resumen"]
    out = {"costo_base": r["costo_base"], "costo_alternativa": r["costo_alternativa"], "transicion": r["transicion"],
           "delta_costo": r["delta_total"], "sello_eval": None, "abstenciones": ev["abstenciones"]}
    if ev["abstenciones"]:
        infact = [a for a in ev["abstenciones"] if "INFACTIBLE" in str(a.get("motivo", "")).upper() or "CAPACIDAD" in str(a.get("motivo", "")).upper()]
        out["estado"] = "INFACTIBLE" if infact else "NO_ESTIMABLE"
        out["motivo"] = "; ".join(f"{a['rec']} {a['periodo']}: {a.get('motivo')}" for a in ev["abstenciones"][:4])
        return out, ev
    if ib is None or ia is None:
        # si los objetos sin precio no cambian, la diferencia de ingresos es cero y conocida
        if (mb or ma) and any(o.get("_suspendido") or o.get("_nuevo") for o in alt_m["objetos"].values()):
            out["estado"] = "NO_ESTIMABLE"
            out["motivo"] = f"ingresos no estimables: {mb or ma}"
            return out, ev
        ib, ia = {}, {}
    d_ing = sum(ia.values(), Fraction(0)) - sum(ib.values(), Fraction(0))
    out.update(estado="ESTIMABLE", ingresos_base=sum(ib.values(), Fraction(0)), ingresos_alternativa=sum(ia.values(), Fraction(0)),
               delta_ingresos=d_ing, ingresos_por_periodo={"base": ib, "alternativa": ia})
    return out, ev


def proponer(alm, emp, b, actor_cod):
    cod = codigo(b.get("cod"), "cod")
    prob = _problema(alm, emp, b.get("problema"))
    corte = fecha(b.get("corte"), "corte")
    periodos = b.get("periodos")
    if not isinstance(periodos, list) or not periodos:
        raise ErrorValidacion("CAMPO_REQUERIDO", "periodos (horizonte) requerido", campo="periodos")
    periodos = [periodo(p, "periodos") for p in periodos]
    escenarios = [codigo(e, "escenarios") for e in (b.get("escenarios") or [b.get("escenario", "BASE")])]
    crit = b.get("criterio") or {}
    beneficio_min = num(crit.get("beneficio_minimo", 0), "criterio.beneficio_minimo")
    alts_in = b.get("alternativas")
    if not isinstance(alts_in, list) or not alts_in:
        raise ErrorValidacion("CAMPO_REQUERIDO", "al menos una alternativa de intervención", campo="alternativas")
    alts = [{"cod": NO_INTERVENIR, "accion": "Mantener la situación actual (escenario base)", "responsable_sugerido": None, "eventos": [],
             "costo_implementacion": {"monto": Fraction(0), "fuente": "por definición"}, "restricciones": [], "horizonte": periodos}]
    vistos = {NO_INTERVENIR}
    for i, a in enumerate(alts_in):
        c = codigo(a.get("cod"), f"alternativas[{i}].cod")
        if c in vistos:
            raise ErrorValidacion("ALTERNATIVA_DUPLICADA", c, campo="alternativas")
        vistos.add(c)
        ci = a.get("costo_implementacion")
        if ci is not None:
            if not isinstance(ci, dict):
                raise ErrorValidacion("COSTO_INVALIDO", "costo_implementacion {monto, fuente, periodo}", campo="alternativas")
            ci = {"monto": num(ci.get("monto"), f"alternativas[{i}].costo_implementacion.monto", 0),
                  "fuente": texto(ci.get("fuente"), f"alternativas[{i}].costo_implementacion.fuente", 200),
                  "periodo": periodo(ci.get("periodo", periodos[0]), "costo_implementacion.periodo")}
        rs = []
        for r in a.get("restricciones") or []:
            t = opcion(r.get("tipo"), "restricciones.tipo", RESTRICCIONES)
            rs.append({"tipo": t, "valor": num(r["valor"], "restricciones.valor", 0) if t != "DECLARADA" else None,
                       "descripcion": texto(r.get("descripcion", t), "restricciones.descripcion", 200)})
        ev = a.get("eventos")
        if not isinstance(ev, list) or not ev:
            raise ErrorValidacion("CAMPO_REQUERIDO", f"alternativas[{i}].eventos: la acción debe expresarse en eventos del modelo",
                                  campo="alternativas")
        alts.append({"cod": c, "accion": texto(a.get("accion"), f"alternativas[{i}].accion", 300),
                     "responsable_sugerido": texto(a.get("responsable_sugerido"), f"alternativas[{i}].responsable_sugerido", 80), "eventos": ev, "costo_implementacion": ci,
                     "restricciones": rs, "horizonte": periodos, "fuente": texto(a.get("fuente"), f"alternativas[{i}].fuente", 200, False)})
    # evaluación
    for a in alts:
        a["por_escenario"] = {}
        motivos = []
        for esc in escenarios:
            if a["cod"] == NO_INTERVENIR:
                a["por_escenario"][esc] = {"estado": "ESTIMABLE", "efecto_resultado": Fraction(0), "delta_costo": Fraction(0),
                                           "delta_ingresos": Fraction(0)}
                continue
            r, _ = evaluar_alternativa(alm, emp, a["eventos"], periodos, esc, corte)
            if r["estado"] == "ESTIMABLE":
                ci = a["costo_implementacion"]
                if ci is None:
                    r["estado"] = "NO_ESTIMABLE"
                    r["motivo"] = "costo de implementación no declarado: no se supone cero"
                else:
                    r["efecto_resultado"] = -r["delta_costo"] + r["delta_ingresos"] - ci["monto"]
            a["por_escenario"][esc] = r
        est = {x["estado"] for x in a["por_escenario"].values()}
        a["estado"] = "INFACTIBLE" if "INFACTIBLE" in est else ("NO_ESTIMABLE" if "NO_ESTIMABLE" in est else "ESTIMABLE")
        for x in a["por_escenario"].values():
            if x.get("motivo"):
                motivos.append(x["motivo"])
        # restricciones
        a["restricciones_eval"] = []
        inicio = min((indice_mes(e["desde"]) for e in a["eventos"] if e.get("desde")), default=indice_mes(periodos[0]))
        for r in a["restricciones"]:
            if r["tipo"] == "PRESUPUESTO_MAX":
                ci = a["costo_implementacion"]
                ok = None if ci is None else ci["monto"] <= r["valor"]
            elif r["tipo"] == "INICIO_MAX_MESES":
                ok = inicio - indice_mes(periodo_de(corte)) <= r["valor"]
            else:
                ok = None
            a["restricciones_eval"].append(dict(r, cumple=ok, estado="CUMPLE" if ok else ("NO_CUMPLE" if ok is False else "DECLARADA_NO_VERIFICADA")))
        if any(r["cumple"] is False for r in a["restricciones_eval"]):
            a["estado"] = "INFACTIBLE"
            motivos.append("restricción incumplida: " + ", ".join(r["descripcion"] for r in a["restricciones_eval"] if r["cumple"] is False))
        a["motivos"] = list(dict.fromkeys(motivos))
        efs = [x.get("efecto_resultado") for x in a["por_escenario"].values()]
        a["efecto_min"] = min(efs) if a["estado"] == "ESTIMABLE" else None
        a["efecto_max"] = max(efs) if a["estado"] == "ESTIMABLE" else None
        a["robusta"] = a["estado"] == "ESTIMABLE" and all(e > beneficio_min for e in efs) if a["cod"] != NO_INTERVENIR else None
    # recomendación
    intervenciones = [a for a in alts if a["cod"] != NO_INTERVENIR]
    viables = [a for a in intervenciones if a["estado"] == "ESTIMABLE" and a["robusta"]]
    if prob["evidencia"] in EVIDENCIA_INSUFICIENTE:
        rec, motivo = "ABSTENERSE", f"evidencia del problema insuficiente ({prob['evidencia']}): {prob['medicion']}"
        elegida = None
    elif viables:
        elegida = max(viables, key=lambda a: (a["efecto_min"], -a["costo_implementacion"]["monto"], a["cod"]))
        rec, motivo = elegida["cod"], (f"mayor efecto mínimo entre escenarios ({float(elegida['efecto_min']):,.2f}) "
                                       f"> beneficio mínimo {float(beneficio_min):,.2f}")
    elif intervenciones and all(a["estado"] == "NO_ESTIMABLE" for a in intervenciones):
        rec, motivo, elegida = "ABSTENERSE", "ninguna alternativa es estimable: completar datos antes de decidir", None
    else:
        rec, motivo, elegida = NO_INTERVENIR, "ninguna intervención supera a no intervenir de forma robusta", None
    for a in alts:
        if elegida is not None and a is elegida:
            a["veredicto"], a["por_que"] = "SELECCIONADA", motivo
        elif a["cod"] == NO_INTERVENIR:
            a["veredicto"] = "SELECCIONADA" if rec == NO_INTERVENIR else "REFERENCIA"
            a["por_que"] = motivo if rec == NO_INTERVENIR else "línea base de comparación (efecto 0)"
        elif a["estado"] != "ESTIMABLE":
            a["veredicto"], a["por_que"] = "DESCARTADA", f"{a['estado']}: " + "; ".join(a["motivos"])
        elif not a["robusta"]:
            neg = [e for e, x in a["por_escenario"].items() if x["efecto_resultado"] <= beneficio_min]
            a["veredicto"], a["por_que"] = "RECHAZADA", f"no supera el beneficio mínimo en {', '.join(neg)}"
        elif rec == "ABSTENERSE":
            a["veredicto"], a["por_que"] = "EN_ESPERA", motivo
        else:
            a["veredicto"] = "RECHAZADA"
            a["por_que"] = f"dominada por {elegida['cod']} (efecto mínimo {float(a['efecto_min']):,.2f} < {float(elegida['efecto_min']):,.2f})"
    return {"cod": cod, "emp": emp, "problema": prob, "corte": corte.isoformat(), "periodos": periodos, "escenarios": escenarios,
            "criterio": {"regla": "maximin: mayor efecto mínimo entre escenarios; desempate menor costo de implementación",
                         "beneficio_minimo": beneficio_min},
            "alternativas": alts, "recomendacion": rec, "motivo": motivo, "estado": "PROPUESTA", "propuesto_por": actor_cod,
            "aprobacion": None,
            "nota_autoridad": "La recomendación no aprueba ni ejecuta: la aprobación es humana y la ejecución/efectos reales "
                              "corresponden al host; el overlay no crea órdenes ni publica REAL."}


# ----------------------------------------------------------------------------- rutas
def r_proponer(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PROPONER", emp)
    out = proponer(ctx.almacen, emp, ctx.body, actor.cod)
    previo = ctx.almacen.vigente(T_PRO, emp, out["cod"])
    if previo and previo["datos"].get("aprobacion"):
        raise ErrorValidacion("PROPUESTA_DECIDIDA", "la propuesta ya fue aprobada/rechazada; cree otra versión con otro código")
    contenido = a_json(out)
    contenido["sello"] = ctx.almacen.sellar("PRESCRIPCION", emp, contenido, actor.cod)
    reg = ctx.almacen.guardar(T_PRO, emp, out["cod"], contenido, actor.cod, motivo="propuesta prescriptiva", clase_dato="ESCENARIO")
    return dict(contenido, version=reg["ver"])


def r_aprobar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("APROBAR_PROPUESTA", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    f = ctx.almacen.vigente(T_PRO, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"propuesta {cod}")
    d = f["datos"]
    if d.get("aprobacion"):
        raise ErrorValidacion("PROPUESTA_DECIDIDA", f"{cod}: {d['aprobacion']['decision']}")
    if d["propuesto_por"] == actor.cod:
        raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien propone no aprueba")
    if b.get("version_vista") is not None and b["version_vista"] != f["ver"]:
        raise ErrorValidacion("CONFLICTO_VERSION", "la propuesta cambió desde que se revisó")
    dec = opcion(b.get("decision"), "decision", {"APROBAR", "RECHAZAR"})
    alt = d["recomendacion"] if b.get("alternativa") is None else codigo(b["alternativa"], "alternativa")
    a = next((x for x in d["alternativas"] if x["cod"] == alt), None)
    if dec == "APROBAR":
        if alt == "ABSTENERSE" or a is None:
            raise ErrorValidacion("ALTERNATIVA_NO_APROBABLE", "indique una alternativa evaluada (la abstención no se aprueba)")
        if a["estado"] != "ESTIMABLE":
            raise ErrorValidacion("ALTERNATIVA_NO_APROBABLE", f"{alt} está {a['estado']}")
    desvio = dec == "APROBAR" and alt != d["recomendacion"]
    aprob = {"decision": dec, "alternativa": alt if dec == "APROBAR" else None, "por": actor.cod, "ts": ctx.almacen.reloj(),
             "motivo": texto(b.get("motivo"), "motivo", 300),
             "justificacion_desvio": texto(b.get("justificacion_desvio"), "justificacion_desvio", 400) if desvio else None,
             "ejecucion": "NO_EJECUTADA: la ejecución y sus efectos reales corresponden al host; ningún REAL publicado",
             "version_aprobada": f["ver"]}
    nuevo = dict(d, aprobacion=aprob, estado="APROBADA" if dec == "APROBAR" else "RECHAZADA")
    sello = ctx.almacen.sellar("APROBACION_PROPUESTA", emp, {"propuesta": cod, "ver": f["ver"], "aprobacion": aprob}, actor.cod)
    reg = ctx.almacen.guardar(T_PRO, emp, cod, nuevo, actor.cod, motivo=f"{dec} {alt}", clase_dato="ESCENARIO",
                              esperado_ver=f["ver"])
    return {"cod": cod, "estado": nuevo["estado"], "aprobacion": aprob, "sello": sello, "version": reg["ver"]}


def r_leer(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    ver = ctx.q("ver")
    if ver:
        h = [x for x in ctx.almacen.historial(T_PRO, emp, ctx.params["cod"]) if str(x["ver"]) == ver]
        if not h:
            raise ErrorValidacion("NO_EXISTE", "versión inexistente")
        return dict(h[0]["datos"], version=h[0]["ver"])
    f = ctx.almacen.vigente(T_PRO, emp, ctx.params["cod"])
    if f is None:
        raise ErrorValidacion("NO_EXISTE", "propuesta inexistente")
    return dict(f["datos"], version=f["ver"])


def r_listar(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return [{"cod": f["cod"], "ver": f["ver"], "estado": f["datos"]["estado"], "recomendacion": f["datos"]["recomendacion"],
             "problema": f["datos"]["problema"]["descripcion"]} for f in ctx.almacen.listar(T_PRO, emp)]


def filas_informe(d):
    out = []
    for a in d["alternativas"]:
        for esc, x in a["por_escenario"].items():
            out.append([a["cod"], a["veredicto"], esc, x.get("estado"), x.get("delta_costo"), x.get("delta_ingresos"),
                        (a["costo_implementacion"] or {}).get("monto") if a["costo_implementacion"] else None,
                        x.get("efecto_resultado"), a["responsable_sugerido"], a["accion"], a["por_que"]])
    return out


CAB = ["alternativa", "veredicto", "escenario", "estado", "delta_costo", "delta_ingresos", "costo_implementacion",
       "efecto_resultado", "responsable_sugerido", "accion", "por_que"]


def r_informe(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    f = ctx.almacen.vigente(T_PRO, emp, codigo(ctx.q("cod"), "cod"))
    if f is None:
        raise ErrorValidacion("NO_EXISTE", "propuesta inexistente")
    d = f["datos"]
    fmt = opcion(ctx.q("formato", "docx"), "formato", {"docx", "csv"})
    ident = f"REYNA_SUP_PROPUESTA-1 · emp {emp} · propuesta {d['cod']} v{f['ver']} · sello {d['sello']}"
    ctx.almacen.sellar("EXPORTACION", emp, {"propuesta": d["cod"], "ver": f["ver"], "formato": fmt}, actor.cod)
    filas = filas_informe(d)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([f"# {ident}"])
        w.writerow([f"# recomendacion={d['recomendacion']}", f"motivo={d['motivo']}", f"estado={d['estado']}"])
        w.writerow(CAB)
        for r in filas:
            w.writerow(["" if x is None else x for x in r])
        return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}
    from docx import Document
    doc = Document()
    doc.add_heading(f"Propuesta {d['cod']}: {d['problema']['descripcion'][:80]}", 1)
    doc.add_paragraph(ident)
    doc.add_paragraph(f"Problema ({d['problema']['tipo']}, evidencia {d['problema']['evidencia']}): {d['problema']['descripcion']}")
    doc.add_paragraph(f"Horizonte {d['periodos'][0]}–{d['periodos'][-1]} · corte {d['corte']} · escenarios {', '.join(d['escenarios'])}")
    doc.add_paragraph(f"Recomendación: {d['recomendacion']} — {d['motivo']}")
    doc.add_paragraph(f"Estado: {d['estado']}" + (f" · decisión {d['aprobacion']['decision']} por {d['aprobacion']['por']}: "
                                                  f"{d['aprobacion']['ejecucion']}" if d.get("aprobacion") else ""))
    t = doc.add_table(rows=1, cols=len(CAB))
    for i, c in enumerate(CAB):
        t.rows[0].cells[i].text = c
    for r in filas:
        cells = t.add_row().cells
        for i, x in enumerate(r):
            cells[i].text = "" if x is None else (f"{x:,.2f}" if isinstance(x, float) else str(x))
    doc.add_paragraph(d["nota_autoridad"])
    buf = io.BytesIO()
    doc.save(buf)
    return {"_binario": buf.getvalue(), "_ctype": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


RUTAS = [
    Ruta("POST", "/api/superior/prescriptiva/proponer", r_proponer, "PROPONER", "Alternativas comparadas contra no intervenir"),
    Ruta("POST", "/api/superior/prescriptiva/aprobar", r_aprobar, "APROBAR_PROPUESTA", "Aprobación/rechazo humano (no ejecuta)"),
    Ruta("GET", "/api/superior/prescriptiva/listar", r_listar, "LEER", "Propuestas de la empresa"),
    Ruta("GET", "/api/superior/prescriptiva/informe", r_informe, "EXPORTAR", "Informe Word/CSV de la propuesta"),
    Ruta("GET", "/api/superior/prescriptiva/{cod}", r_leer, "LEER", "Propuesta (vigente o ?ver=n)"),
]

PANEL = {
    "id": "prescriptiva", "orden": "11", "titulo": "Propuestas de mejora",
    "descripcion": "Del problema crítico a alternativas comparables (incluye no intervenir); abstención sin evidencia; "
                   "recomendación separada de la aprobación.",
    "script": "panel_prescriptiva.js",
    "acciones": [{"titulo": "Listar propuestas", "metodo": "GET", "ruta": "/api/superior/prescriptiva/listar"}],
}

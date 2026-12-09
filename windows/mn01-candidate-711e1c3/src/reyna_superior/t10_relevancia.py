"""T10 — Relevancia económica: ranking, Pareto y concentración desde un resultado sellado.

Usa los mismos hechos que el tablero (adaptadores de T07) para que el ranking concilie con la
fuente. El criterio de criticidad (umbral individual y corte de Pareto) proviene del cuerpo, de la
política vigente RELEVANCIA_UMBRAL (T06) o del valor por defecto documentado en el inventario.
Los críticos se vinculan al diagnóstico (T09) y a la propuesta (T11) sin escribir REAL.
"""
from __future__ import annotations

import csv
import io
import json
from fractions import Fraction

from .nucleo.fechas import fecha, periodo, indice_mes
from .nucleo.numeros import ErrorValidacion, a_json, num, opcion, texto
from .nucleo.servidor import Ruta
from . import t07_tablero as T07

T_REL = "RELEVANCIA"
NIVELES = {"RECURSO": "recurso", "OBJETO": "objeto", "ACTIVIDAD": "actividad", "PERIODO": "periodo", "ESCENARIO": "escenario"}
DENOMINADORES = ("TOTAL_METRICA", "TOTAL_ABSOLUTO", "DECLARADO")
UMBRAL_DEFECTO = Fraction(1, 10)   # inventario T06: umbral de relevancia económica 0.10
PARETO_DEFECTO = Fraction(8, 10)


def _criterio(alm, emp, b, corte):
    c = b.get("criterio") or {}
    if not isinstance(c, dict):
        raise ErrorValidacion("CRITERIO_INVALIDO", "criterio debe ser objeto", campo="criterio")
    pareto = num(c["pareto"], "criterio.pareto", 0, 1, permitir_cero=False) if c.get("pareto") is not None else PARETO_DEFECTO
    origen_p = "DECLARADO_EN_SOLICITUD" if c.get("pareto") is not None else "DEFECTO_DOCUMENTADO_80_20"
    if c.get("umbral") is not None:
        return {"umbral": num(c["umbral"], "criterio.umbral", 0, 1), "origen_umbral": "DECLARADO_EN_SOLICITUD",
                "pareto": pareto, "origen_pareto": origen_p}
    from . import t06_politicas as T06
    pol = T06.seleccionar(alm, emp, "RELEVANCIA_UMBRAL", b.get("contexto") or {}, corte)
    if pol:
        return {"umbral": Fraction(str(pol["umbral"])), "origen_umbral": "POLITICA_VIGENTE_T06", "politica": pol["fuente"],
                "pareto": pareto, "origen_pareto": origen_p}
    return {"umbral": UMBRAL_DEFECTO, "origen_umbral": "DEFECTO_INVENTARIO_T06", "pareto": pareto, "origen_pareto": origen_p}


def relevancia(alm, emp, b):
    h = b.get("sello")
    if not isinstance(h, str) or not h:
        raise ErrorValidacion("CAMPO_REQUERIDO", "sello de origen requerido", campo="sello")
    s = alm.leer_sello(h)
    if s is None or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "sello inexistente para la empresa", campo="sello")
    fuente = T07.FUENTES.get(s["tipo"])
    if fuente is None:
        raise ErrorValidacion("FUENTE_NO_SOPORTADA", f"tipo {s['tipo']}", soportadas=sorted(T07.FUENTES), campo="sello")
    nivel = opcion(b.get("nivel", "RECURSO"), "nivel", set(NIVELES))
    dim = NIVELES[nivel]
    if dim not in fuente["dimensiones"]:
        raise ErrorValidacion("NIVEL_NO_APLICA", f"la fuente {s['tipo']} no tiene nivel {nivel}", campo="nivel",
                              dimensiones=fuente["dimensiones"])
    metrica = opcion(b.get("metrica", "COSTO_BASE" if nivel != "OBJETO" else "ASIGNADO_OBJETO"), "metrica", set(fuente["metricas"]))
    a = fuente["adaptador"](s["contenido"])
    corte = fecha(a["corte"], "corte")
    pers = b.get("periodos")
    if pers is not None:
        if not isinstance(pers, list) or not pers:
            raise ErrorValidacion("PERIODO_INVALIDO", "periodos: lista AAAA-MM", campo="periodos")
        pers = {periodo(p, "periodos") for p in pers}
    hs = [x for x in a["hechos"] if x["metrica"] == metrica and (pers is None or x["periodo"] in pers)]
    if not hs:
        raise ErrorValidacion("SIN_DATOS", f"sin hechos de {metrica} en la selección", campo="periodos")
    unidades = {T07._unidad(x, {}) for x in hs}
    if len(unidades) > 1:
        raise ErrorValidacion("NO_AGREGABLE_UNIDADES_HETEROGENEAS", f"{metrica} mezcla unidades {sorted(unidades)}", campo="metrica")
    faltantes, grupos, sin_dim = [], {}, []
    for x in hs:
        k = x["periodo"] if dim == "periodo" else x["dim"].get(dim)
        if k is None:
            sin_dim.append(x)
            continue
        if x["valor"] is None:
            faltantes.append({"clave": k, "periodo": x["periodo"], "dim": x["dim"], "estado": x["naturaleza"]})
            continue
        grupos[k] = grupos.get(k, Fraction(0)) + x["valor"]
    if sin_dim:
        raise ErrorValidacion("NIVEL_NO_APLICA", f"{metrica} no se desagrega por {nivel}", campo="nivel")
    total = sum(grupos.values(), Fraction(0))
    total_abs = sum((abs(v) for v in grupos.values()), Fraction(0))
    # denominador
    dn = b.get("denominador") or {"tipo": "TOTAL_METRICA"}
    tipo_d = opcion(dn.get("tipo"), "denominador.tipo", DENOMINADORES)
    if tipo_d == "TOTAL_METRICA":
        den = total
        if den <= 0:
            raise ErrorValidacion("DENOMINADOR_INVALIDO",
                                  "el total con signo es ≤ 0 (hay compensaciones o reducciones): use TOTAL_ABSOLUTO o DECLARADO",
                                  campo="denominador", total=float(den))
    elif tipo_d == "TOTAL_ABSOLUTO":
        den = total_abs
        if den == 0:
            raise ErrorValidacion("DENOMINADOR_INVALIDO", "todos los montos son cero: no hay relevancia relativa", campo="denominador")
    else:
        den = num(dn.get("valor"), "denominador.valor", 0, permitir_cero=False)
        texto(dn.get("fuente"), "denominador.fuente", 200)
    crit = _criterio(alm, emp, b, corte)
    orden = sorted(grupos.items(), key=lambda kv: (-abs(kv[1]), str(kv[0])))
    filas, acum = [], Fraction(0)
    base_abs = total_abs if total_abs else Fraction(1)
    for i, (k, v) in enumerate(orden, 1):
        part = v / den
        part_abs = abs(v) / base_abs
        antes = acum
        acum += part_abs
        en_pareto = antes < crit["pareto"] and v != 0
        sobre_umbral = abs(part) >= crit["umbral"] and v != 0
        filas.append({"posicion": i, "clave": k, "monto": v, "participacion": part, "participacion_abs": part_abs,
                      "acumulado_abs": acum, "en_pareto": en_pareto, "sobre_umbral": sobre_umbral,
                      "critico": en_pareto or sobre_umbral, "signo": "POSITIVO" if v > 0 else ("NEGATIVO" if v < 0 else "CERO"),
                      "motivo": "+".join(m for m, ok in (("PARETO", en_pareto), ("UMBRAL", sobre_umbral)) if ok) or
                      ("MONTO_CERO" if v == 0 else "NO_CRITICO")})
    hhi = sum(((abs(v) / base_abs) ** 2 for _, v in orden), Fraction(0)) if total_abs else None
    # conciliación con la fuente: Σ ranking + faltantes (sin valor) = Σ hechos con valor; objetos: bolsa no asignada
    conc = {"suma_ranking": total, "suma_fuente": sum((x["valor"] for x in hs if x["valor"] is not None), Fraction(0))}
    conc["cuadra"] = conc["suma_ranking"] == conc["suma_fuente"]
    if nivel == "OBJETO":
        recursos = [x for x in a["hechos"] if x["metrica"] == "COSTO_BASE" and x["valor"] is not None and
                    (pers is None or x["periodo"] in pers)]
        tot_rec = sum((x["valor"] for x in recursos), Fraction(0))
        conc["costo_recursos"] = tot_rec
        conc["bolsa_no_asignada_a_objetos"] = tot_rec - total
        conc["regla"] = ("objetos reciben costo asignado por demanda; la bolsa no asignada (recursos sin vínculo) se muestra "
                         "aparte y no se reparte: no se duplica costo entre niveles")
    criticos = [f["clave"] for f in filas if f["critico"]]
    return {"sello_origen": h, "tipo_origen": s["tipo"], "nivel": nivel, "metrica": metrica, "unidad": unidades.pop(),
            "periodos": sorted(pers, key=indice_mes) if pers else sorted({x["periodo"] for x in hs if x["periodo"]}, key=indice_mes),
            "corte": a["corte"], "denominador": {"tipo": tipo_d, "valor": den, "fuente": dn.get("fuente")},
            "criterio": crit, "ranking": filas, "criticos": criticos, "faltantes": faltantes,
            "concentracion": {"n": len(filas), "hhi": hhi, "top1": filas[0]["participacion_abs"] if filas else None,
                              "top3": sum((f["participacion_abs"] for f in filas[:3]), Fraction(0)) if filas else None,
                              "n_pareto": sum(1 for f in filas if f["en_pareto"])},
            "conciliacion": conc, "estado": "PARCIAL_CON_FALTANTES" if faltantes else "COMPLETO",
            "vinculos": {"diagnostico": "POST /api/superior/relevancia/diagnosticar (nivel RECURSO)",
                         "propuesta": "T11 consume 'criticos' de este sello"}}


def r_ranking(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("CALCULAR", emp)
    out = a_json(relevancia(ctx.almacen, emp, ctx.body))
    h = ctx.almacen.sellar(T_REL, emp, out, actor.cod)
    return dict(out, sello=h)


def _rel(ctx, emp, h):
    s = ctx.almacen.leer_sello(h or "")
    if s is None or s["tipo"] != T_REL or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "relevancia inexistente para la empresa", campo="sello_relevancia")
    return dict(s["contenido"], sello=h)


def r_diagnosticar(ctx):
    """Diagnóstico T09 restringido a los recursos críticos de un ranking sellado (vínculo explícito)."""
    from . import t09_diagnostico as T09
    emp = ctx.emp()
    actor = ctx.exigir("CALCULAR", emp)
    rel = _rel(ctx, emp, ctx.body.get("sello_relevancia"))
    if rel["nivel"] != "RECURSO":
        raise ErrorValidacion("NIVEL_NO_DIAGNOSTICABLE", "el diagnóstico de causas opera por recurso", campo="sello_relevancia")
    if not rel["criticos"]:
        raise ErrorValidacion("SIN_CRITICOS", "el ranking no tiene críticos", campo="sello_relevancia")
    b = dict(ctx.body)
    out = T09.diagnosticar(ctx.almacen, emp, b, rel["criticos"], b.get("hipotesis"), b.get("series"))
    out["origen_relevancia"] = {"sello": rel["sello"], "criticos": rel["criticos"], "criterio": rel["criterio"]}
    contenido = a_json(out)
    h = ctx.almacen.sellar(T09.T_DIAG, emp, contenido, actor.cod)
    return dict(contenido, sello=h)


def r_leer(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return _rel(ctx, emp, ctx.params["huella"])


CAB = ["posicion", "clave", "monto", "participacion", "participacion_abs", "acumulado_abs", "en_pareto", "sobre_umbral",
       "critico", "signo", "motivo"]


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    r = _rel(ctx, emp, ctx.q("sello"))
    fmt = opcion(ctx.q("formato", "csv"), "formato", {"csv", "xlsx"})
    ctx.almacen.sellar("EXPORTACION", emp, {"relevancia": r["sello"], "formato": fmt}, actor.cod)
    meta = [("sello", r["sello"]), ("sello_origen", r["sello_origen"]), ("nivel", r["nivel"]), ("metrica", r["metrica"]),
            ("denominador", json.dumps(r["denominador"], ensure_ascii=False)), ("criterio", json.dumps(r["criterio"], ensure_ascii=False)),
            ("conciliacion", json.dumps(r["conciliacion"], ensure_ascii=False)), ("criticos", ",".join(map(str, r["criticos"])))]
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        for k, v in meta:
            w.writerow([f"# {k}", v])
        w.writerow(CAB)
        for f in r["ranking"]:
            w.writerow([f[k] for k in CAB])
        return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "CRITERIO"
    for k, v in meta:
        ws.append([k, v])
    w = wb.create_sheet("RANKING")
    w.append(CAB)
    for f in r["ranking"]:
        w.append([f[k] for k in CAB])
    buf = io.BytesIO()
    wb.save(buf)
    return {"_binario": buf.getvalue(), "_ctype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


RUTAS = [
    Ruta("POST", "/api/superior/relevancia/ranking", r_ranking, "CALCULAR", "Ranking/Pareto con criterio y denominador explícitos"),
    Ruta("POST", "/api/superior/relevancia/diagnosticar", r_diagnosticar, "CALCULAR", "Diagnóstico T09 de los críticos"),
    Ruta("GET", "/api/superior/relevancia/exportar", r_exportar, "EXPORTAR", "Exporta el ranking sellado"),
    Ruta("GET", "/api/superior/relevancia/{huella}", r_leer, "LEER", "Lee un ranking sellado"),
]

PANEL = {
    "id": "relevancia", "orden": "10", "titulo": "Relevancia económica",
    "descripcion": "Pareto por recurso, objeto, actividad o periodo con denominador y criterio explícitos; concentración; "
                   "críticos vinculados al diagnóstico y a la propuesta.",
    "acciones": [{"titulo": "Ranking", "metodo": "POST", "ruta": "/api/superior/relevancia/ranking",
                  "ejemplo": {"emp": "SYN-METAL", "sello": "<sello PERF_EVALUACION>", "nivel": "RECURSO", "metrica": "COSTO_BASE",
                              "periodos": ["2026-02"], "denominador": {"tipo": "TOTAL_METRICA"}}}],
}

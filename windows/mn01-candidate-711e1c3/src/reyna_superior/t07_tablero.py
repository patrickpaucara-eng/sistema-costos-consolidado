"""T07 — Tablero dinámico sobre resultados sellados.

Principio: un único resultado sellado (sello de origen) se convierte en una VISTA determinista
(KPIs, series, tabla) que se sella a su vez (TABLERO_VISTA). La UI y las exportaciones leen esa
vista sellada; ningún gráfico ni exportación recalcula por su cuenta.

Las fuentes se registran por tipo de sello mediante adaptadores (``registrar_fuente``). T07 aporta
los adaptadores de PERF_EVALUACION (T02) y COTIZACION (T04); tandas posteriores (registro directo,
pronóstico, simulación estocástica) registran los suyos. Un modo ESTOCASTICO solo se sirve si la
fuente trae bandas (cuantiles) selladas; de lo contrario se informa NO_DISPONIBLE, no se fabrica.
"""
from __future__ import annotations

import csv
import io
import json
from fractions import Fraction

from .nucleo.fechas import fecha, periodo, periodo_de, sumar_meses, indice_mes
from .nucleo.numeros import ErrorValidacion, a_json, codigo, opcion, salida
from .nucleo.servidor import Ruta

T_VISTA = "TABLERO_VISTA"
SINTESIS = ("TOTAL", "POR_PERIODO", "POR_RECURSO", "POR_OBJETO", "POR_ACTIVIDAD", "POR_ESCENARIO")
DIM_DE_SINTESIS = {"POR_PERIODO": "periodo", "POR_RECURSO": "recurso", "POR_OBJETO": "objeto",
                   "POR_ACTIVIDAD": "actividad", "POR_ESCENARIO": "escenario"}
MODOS = ("DETERMINISTICO", "ESTOCASTICO")
HORIZONTE_FUTURO_MAX = 6
NATURALEZAS = ("OBSERVADO", "ESTIMADO", "SUPUESTO", "NO_ESTIMABLE")

FUENTES: dict[str, dict] = {}


def registrar_fuente(tipo: str, adaptador, descripcion: str, dimensiones, metricas: dict):
    """metricas: cod → {etiqueta, unidad ('MON' o 'DIM:recurso' si depende del recurso), kpi(bool), serie(bool)}"""
    FUENTES[tipo] = {"tipo": tipo, "adaptador": adaptador, "descripcion": descripcion,
                     "dimensiones": list(dimensiones), "metricas": metricas}


def _F(x):
    if x is None:
        return None
    if isinstance(x, Fraction):
        return x
    if isinstance(x, bool):
        raise ErrorValidacion("VALOR_INVALIDO", "booleano no es número")
    return Fraction(str(x))


# ----------------------------------------------------------------------------- adaptadores
def _hecho(periodo_, metrica, valor, unidad, naturaleza, **dims):
    return {"periodo": periodo_, "metrica": metrica, "valor": None if valor is None else _F(valor), "unidad": unidad,
            "naturaleza": naturaleza, "dim": {k: v for k, v in dims.items() if v is not None}}


def _adaptar_perf(contenido):
    """PERF_EVALUACION (T02): costo base/alternativa por recurso×periodo y asignado por objeto. Todo es ESTIMADO
    (modelo de perfil sobre datos sintéticos/supuestos); los recursos NO_ESTIMABLE se conservan como ausencia."""
    hechos, escalares, avisos = [], [], []
    detalle = contenido.get("detalle") or {contenido.get("escenario", "BASE"): contenido}
    for esc, c in detalle.items():
        for f in c.get("recursos", []):
            if f.get("estado") != "ESTIMABLE":
                for m in ("COSTO_BASE", "COSTO_ALTERNATIVA", "DELTA"):
                    hechos.append(_hecho(f["periodo"], m, None, "MON", "NO_ESTIMABLE", recurso=f["rec"], escenario=esc))
                avisos.append(f"{esc}/{f['rec']}/{f['periodo']}: NO_ESTIMABLE ({f.get('motivo')})")
                continue
            hechos += [_hecho(f["periodo"], "COSTO_BASE", f["costo_base"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                       _hecho(f["periodo"], "COSTO_ALTERNATIVA", f["costo_alt"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                       _hecho(f["periodo"], "DELTA", f["delta"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                       _hecho(f["periodo"], "Q_BASE", f["q_base"], "DIM:recurso", "ESTIMADO", recurso=f["rec"], escenario=esc)]
        for x in c.get("objetos", []):
            hechos.append(_hecho(x["periodo"], "ASIGNADO_OBJETO", x["asignado_base"], "MON", "ESTIMADO",
                                 recurso=x["rec"], objeto=x["obj"], escenario=esc))
        r = c.get("resumen", {})
        if r.get("transicion") is not None:
            escalares.append({"cod": "TRANSICION", "etiqueta": "Costo de transición", "valor": _F(r["transicion"]),
                              "unidad": "MON", "naturaleza": "ESTIMADO", "dim": {"escenario": esc}})
    corte = contenido.get("corte") or next(iter(detalle.values())).get("corte")
    esc0 = contenido.get("escenario") or ",".join(sorted(detalle))
    return {"hechos": hechos, "escalares": escalares, "corte": corte, "escenario": esc0, "avisos": avisos,
            "riesgo": None, "bandas": None}


def _adaptar_cot(contenido):
    """COTIZACION (T04): costo de empresa sin/con pedido por recurso×periodo; escalares del pedido; riesgo empírico."""
    hechos, escalares, avisos = [], [], []
    esc = contenido.get("escenario")
    for f in contenido.get("recursos", []):
        hechos += [_hecho(f["periodo"], "COSTO_BASE", f["costo_base"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                   _hecho(f["periodo"], "COSTO_ALTERNATIVA", f["costo_alt"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                   _hecho(f["periodo"], "DELTA", f["delta"], "MON", "ESTIMADO", recurso=f["rec"], escenario=esc),
                   _hecho(f["periodo"], "Q_BASE", f["q_base"], "DIM:recurso", "ESTIMADO", recurso=f["rec"], escenario=esc)]
    for a in (contenido.get("economia", {}).get("costo_completo_alcance") or {}).get("por_actividad", []):
        hechos.append(_hecho(None, "COSTO_COMPLETO_ACT", a["costo_completo"], "MON", "ESTIMADO", actividad=a["act"], escenario=esc))
    e = contenido.get("economia", {})
    for cod, et, v in (("COSTO_INCREMENTAL", "Costo incremental del pedido", e.get("costo_incremental")),
                       ("COSTO_RELEVANTE", "Costo relevante (precio mínimo)", e.get("costo_relevante_total")),
                       ("COSTO_COMPLETO", "Costo completo del alcance", (e.get("costo_completo_alcance") or {}).get("total")),
                       ("CONTRIBUCION", "Contribución", e.get("contribucion"))):
        escalares.append({"cod": cod, "etiqueta": et, "valor": _F(v), "unidad": "MON",
                          "naturaleza": "ESTIMADO" if v is not None else "NO_ESTIMABLE", "dim": {"escenario": esc}})
    rg = contenido.get("riesgo")
    riesgo = None
    if rg and rg.get("metodo") == "ESCENARIOS_COHERENTES_RESIDUOS_CONJUNTOS":
        riesgo = {"metodo": rg["metodo"], "estado": rg.get("estado"), "n": rg.get("n_escenarios"),
                  "metrica": "COSTO_RELEVANTE", "rango": [rg.get("minimo"), rg.get("maximo")], "media": rg.get("media"),
                  "nota": "rango empírico de escenarios coherentes; no es intervalo probabilístico validado"}
    elif rg and rg.get("metodo") == "SENSIBILIDAD_DECLARADA":
        riesgo = {"metodo": rg["metodo"], "estado": rg.get("estado"), "n": 2, "metrica": "COSTO_RELEVANTE",
                  "rango": [rg.get("costo_relevante_bajo"), rg.get("costo_relevante_alto")],
                  "nota": "sensibilidad técnica declarada; no es P05–P95"}
    elif rg:
        riesgo = {"metodo": "NINGUNO", "estado": rg.get("estado") or "SIN_INCERTIDUMBRE_DECLARADA",
                  "nota": "sin incertidumbre declarada: ausencia de riesgo cuantificado, no riesgo cero"}
    return {"hechos": hechos, "escalares": escalares, "corte": contenido.get("corte"), "escenario": esc,
            "avisos": avisos, "riesgo": riesgo, "bandas": None}


METRICAS_COSTO = {
    "COSTO_BASE": {"etiqueta": "Costo base", "kpi": True, "serie": True},
    "COSTO_ALTERNATIVA": {"etiqueta": "Costo alternativa", "kpi": True, "serie": True},
    "DELTA": {"etiqueta": "Variación", "kpi": True, "serie": False},
    "Q_BASE": {"etiqueta": "Cantidad base", "kpi": False, "serie": False},
}
registrar_fuente("PERF_EVALUACION", _adaptar_perf, "Evaluación de perfil económico (T02)",
                 ["periodo", "recurso", "objeto", "escenario"],
                 dict(METRICAS_COSTO, ASIGNADO_OBJETO={"etiqueta": "Costo asignado al objeto", "kpi": False, "serie": False}))
registrar_fuente("COTIZACION", _adaptar_cot, "Cotización técnica (T04): empresa sin/con pedido",
                 ["periodo", "recurso", "actividad", "escenario"],
                 dict(METRICAS_COSTO, COSTO_COMPLETO_ACT={"etiqueta": "Costo completo por actividad", "kpi": False, "serie": False}))


# ----------------------------------------------------------------------------- vista
def _tramo(p, p_corte):
    if p is None:
        return "SIN_PERIODO"
    d = indice_mes(p) - indice_mes(p_corte)
    return "HISTORICO" if d < 0 else ("ACTUAL" if d == 0 else "FUTURO")


def _unidad(h, unidades_rec):
    u = h["unidad"]
    if u.startswith("DIM:"):
        return unidades_rec.get(h["dim"].get(u[4:])) or f"u({h['dim'].get(u[4:])})"
    return u


def _agregar(hs, unidades_rec):
    """Suma exacta; si hay ausencias o unidades heterogéneas, el agregado lo declara en lugar de ocultarlo."""
    if not hs:
        return {"valor": None, "estado": "SIN_DATOS", "unidad": None, "naturaleza": None, "n": 0}
    us = {_unidad(h, unidades_rec) for h in hs}
    nat = sorted({h["naturaleza"] for h in hs})
    nat_txt = nat[0] if len(nat) == 1 else "MIXTA:" + "+".join(nat)
    if len(us) > 1:
        return {"valor": None, "estado": "NO_AGREGABLE_UNIDADES_HETEROGENEAS", "unidad": sorted(us), "naturaleza": nat_txt,
                "n": len(hs)}
    ausentes = [h for h in hs if h["valor"] is None]
    tot = sum((h["valor"] for h in hs if h["valor"] is not None), Fraction(0))
    est = "COMPLETO" if not ausentes else ("NO_ESTIMABLE" if len(ausentes) == len(hs) else "PARCIAL_CON_AUSENCIAS")
    return {"valor": None if est == "NO_ESTIMABLE" else tot, "estado": est, "unidad": us.pop(),
            "naturaleza": nat_txt, "n": len(hs), "ausentes": len(ausentes)}


def construir_vista(tipo, contenido, sintesis="TOTAL", ambito=None, desde=None, hasta=None, modo="DETERMINISTICO",
                    horizonte=HORIZONTE_FUTURO_MAX, unidades_rec=None):
    fuente = FUENTES.get(tipo)
    if fuente is None:
        raise ErrorValidacion("FUENTE_NO_SOPORTADA", f"tipo de sello {tipo} sin adaptador de tablero",
                              soportadas=sorted(FUENTES))
    sintesis = opcion(sintesis, "sintesis", SINTESIS)
    modo = opcion(modo, "modo", MODOS)
    ambito = ambito or {}
    if not isinstance(ambito, dict):
        raise ErrorValidacion("AMBITO_INVALIDO", "ambito debe ser objeto {dimension: valor}", campo="ambito")
    dims = fuente["dimensiones"]
    for k in ambito:
        if k not in dims:
            raise ErrorValidacion("AMBITO_INVALIDO", f"dimensión {k} no existe en la fuente {tipo}", dimensiones=dims, campo="ambito")
    if sintesis != "TOTAL" and DIM_DE_SINTESIS[sintesis] not in dims:
        raise ErrorValidacion("SINTESIS_NO_APLICA", f"{sintesis} no aplica a la fuente {tipo}", dimensiones=dims, campo="sintesis")
    if not isinstance(horizonte, int) or isinstance(horizonte, bool) or not 0 <= horizonte <= HORIZONTE_FUTURO_MAX:
        raise ErrorValidacion("HORIZONTE_INVALIDO", f"horizonte futuro entero 0..{HORIZONTE_FUTURO_MAX} meses", campo="horizonte")
    unidades_rec = unidades_rec or {}
    a = fuente["adaptador"](contenido)
    if not a.get("corte"):
        raise ErrorValidacion("CORTE_AUSENTE", "la fuente sellada no declara corte")
    p_corte = periodo_de(fecha(a["corte"], "corte"))
    lim_fut = sumar_meses(p_corte, horizonte)
    desde = periodo(desde, "desde") if desde else None
    hasta = periodo(hasta, "hasta") if hasta else None
    if desde and hasta and indice_mes(desde) > indice_mes(hasta):
        raise ErrorValidacion("RANGO_INVALIDO", "desde posterior a hasta", campo="desde")
    excl = {"fuera_de_rango": 0, "fuera_de_horizonte": 0, "fuera_de_ambito": 0}
    hs = []
    valores_dim = {d: set() for d in dims}
    for h in a["hechos"]:
        for d in dims:
            v = h["periodo"] if d == "periodo" else h["dim"].get(d)
            if v is not None:
                valores_dim[d].add(v)
        p = h["periodo"]
        if p is not None:
            if (desde and indice_mes(p) < indice_mes(desde)) or (hasta and indice_mes(p) > indice_mes(hasta)):
                excl["fuera_de_rango"] += 1
                continue
            if indice_mes(p) > indice_mes(lim_fut):
                excl["fuera_de_horizonte"] += 1
                continue
        if any((p if k == "periodo" else h["dim"].get(k)) != v for k, v in ambito.items()):
            excl["fuera_de_ambito"] += 1
            continue
        hs.append(h)
    metricas = fuente["metricas"]
    # KPIs: métricas kpi agregadas sobre el ámbito + escalares (solo si el ámbito es total y el escalar coincide)
    kpis = []
    for cod, m in metricas.items():
        if not m.get("kpi"):
            continue
        ag = _agregar([h for h in hs if h["metrica"] == cod], unidades_rec)
        kpis.append({"cod": cod, "etiqueta": m["etiqueta"], **ag})
    for e in a.get("escalares", []):
        aplica = all(k in ("escenario",) and e["dim"].get(k) == v for k, v in ambito.items())
        if not aplica:
            kpis.append({"cod": e["cod"], "etiqueta": e["etiqueta"], "valor": None, "estado": "NO_APLICA_AL_AMBITO",
                         "unidad": e["unidad"], "naturaleza": e["naturaleza"], "n": 0})
        else:
            kpis.append({"cod": e["cod"], "etiqueta": e["etiqueta"], "valor": e["valor"],
                         "estado": "COMPLETO" if e["valor"] is not None else "NO_ESTIMABLE",
                         "unidad": e["unidad"], "naturaleza": e["naturaleza"], "n": 1})
    # series por periodo (gráfico): mismas cifras que la tabla POR_PERIODO
    per = sorted({h["periodo"] for h in hs if h["periodo"]}, key=indice_mes)
    series = []
    for cod, m in metricas.items():
        if not m.get("serie"):
            continue
        pts = []
        for p in per:
            ag = _agregar([h for h in hs if h["metrica"] == cod and h["periodo"] == p], unidades_rec)
            pts.append({"x": p, "y": ag["valor"], "estado": ag["estado"], "tramo": _tramo(p, p_corte),
                        "naturaleza": ag["naturaleza"]})
        series.append({"cod": cod, "etiqueta": m["etiqueta"], "unidad": "MON", "puntos": pts})
    # tabla de síntesis
    cols = [c for c in metricas]
    if sintesis == "TOTAL":
        grupos = {"TOTAL": hs}
    else:
        d = DIM_DE_SINTESIS[sintesis]
        grupos = {}
        for h in hs:
            k = h["periodo"] if d == "periodo" else h["dim"].get(d)
            if k is None:
                continue
            grupos.setdefault(k, []).append(h)
        grupos = dict(sorted(grupos.items(), key=lambda kv: (indice_mes(kv[0]) if d == "periodo" else 0, str(kv[0]))))
    filas = []
    for g, gh in grupos.items():
        fila = {"clave": g}
        if sintesis == "POR_PERIODO":
            fila["tramo"] = _tramo(g, p_corte)
        for c in cols:
            ag = _agregar([h for h in gh if h["metrica"] == c], unidades_rec)
            fila[c] = {"valor": ag["valor"], "estado": ag["estado"], "unidad": ag["unidad"], "naturaleza": ag["naturaleza"]}
        filas.append(fila)
    # naturaleza: observado vs estimado
    nat_cont = {}
    for h in hs:
        nat_cont[h["naturaleza"]] = nat_cont.get(h["naturaleza"], 0) + 1
    observado = {"n": nat_cont.get("OBSERVADO", 0),
                 "estado": "PRESENTE" if nat_cont.get("OBSERVADO") else "SIN_DATOS_OBSERVADOS",
                 "nota": None if nat_cont.get("OBSERVADO") else
                 "esta fuente no contiene datos observados: REAL proviene del cierre del host C0 o de registro directo (T14)"}
    tramos = sorted({_tramo(h["periodo"], p_corte) for h in hs if h["periodo"]})
    # riesgo y modo
    riesgo = a.get("riesgo") or {"metodo": "NINGUNO", "estado": "SIN_RIESGO_CUANTIFICADO",
                                 "nota": "la fuente no trae escenarios ni distribución: ausencia de riesgo cuantificado, no riesgo cero"}
    estocastico = None
    if modo == "ESTOCASTICO":
        if a.get("bandas"):
            estocastico = {"estado": "DISPONIBLE", "bandas": a["bandas"]}
        else:
            estocastico = {"estado": "NO_DISPONIBLE", "motivo": "FUENTE_SIN_DISTRIBUCION",
                           "nota": "la vista estocástica requiere una simulación sellada (T17) con cuantiles; no se fabrican bandas"}
    estado = "SIN_DATOS" if not hs else ("CON_AUSENCIAS" if any(h["valor"] is None for h in hs) else "COMPLETA")
    return {
        "identidad": {"tipo_origen": tipo, "corte": a["corte"], "periodo_corte": p_corte, "escenario": a.get("escenario"),
                      "sintesis": sintesis, "ambito": ambito, "desde": desde, "hasta": hasta, "modo": modo,
                      "horizonte_futuro_meses": horizonte, "limite_futuro": lim_fut},
        "estado": estado, "kpis": kpis, "series": series, "columnas": cols, "filas": filas,
        "dimensiones": {d: sorted(v, key=lambda x: (indice_mes(x) if d == "periodo" else 0, str(x))) for d, v in valores_dim.items()},
        "naturaleza": {"conteo": nat_cont, "observado": observado}, "tramos": tramos, "excluidos": excl,
        "riesgo": riesgo, "estocastico": estocastico, "avisos": a.get("avisos", []),
        "regla": "una vista = un sello de origen; KPIs, series, tabla y exportación provienen de esta misma vista sellada",
    }


def _unidades_recursos(alm, emp):
    from . import t01_ambiente as T01
    out = {}
    for f in alm.listar(T01.TABLA_REC, emp):
        d = f["datos"]
        u = d.get("REC_UNI")
        if u:
            out[f["cod"]] = u
    return out


# ----------------------------------------------------------------------------- rutas
def r_fuentes(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    out = []
    for tipo, f in sorted(FUENTES.items()):
        for s in ctx.almacen.sellos(tipo=tipo, emp=emp, limite=50):
            out.append({"sello": s["huella"], "tipo": tipo, "descripcion": f["descripcion"], "ts": s["ts"], "usr": s["usr"]})
    return {"emp": emp, "fuentes": out, "tipos_soportados": sorted(FUENTES),
            "estado": "CON_FUENTES" if out else "SIN_FUENTES_SELLADAS"}


def r_vista(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("LEER", emp)
    b = ctx.body
    h = b.get("sello")
    if not isinstance(h, str) or not h:
        raise ErrorValidacion("CAMPO_REQUERIDO", "sello de origen requerido", campo="sello")
    s = ctx.almacen.leer_sello(h)
    if s is None or s["emp"] != emp:
        # un sello de otra empresa se informa como inexistente: no se arrastran datos entre selecciones
        raise ErrorValidacion("NO_EXISTE", "sello de origen inexistente para la empresa seleccionada", campo="sello")
    vista = construir_vista(s["tipo"], s["contenido"], b.get("sintesis", "TOTAL"), b.get("ambito"), b.get("desde"),
                            b.get("hasta"), b.get("modo", "DETERMINISTICO"),
                            b.get("horizonte", HORIZONTE_FUTURO_MAX), _unidades_recursos(ctx.almacen, emp))
    vista["identidad"]["emp"] = emp
    vista["identidad"]["sello_origen"] = h
    contenido = a_json(vista)
    hv = ctx.almacen.sellar(T_VISTA, emp, contenido, actor.cod)
    contenido["identidad"]["sello_vista"] = hv
    return contenido


def _vista_sellada(ctx, emp, hv):
    s = ctx.almacen.leer_sello(hv or "")
    if s is None or s["tipo"] != T_VISTA or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "vista sellada inexistente para la empresa")
    v = s["contenido"]
    v["identidad"]["sello_vista"] = hv
    return v


def r_leer_vista(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    return _vista_sellada(ctx, emp, ctx.params["huella"])


def filas_exportacion(v):
    """Filas planas (sección, clave, métrica, valor, unidad, estado, naturaleza) desde la vista sellada."""
    out = []
    for k in v["kpis"]:
        out.append(["KPI", "TOTAL_AMBITO", k["cod"], k["valor"], _u(k["unidad"]), k["estado"], k["naturaleza"], ""])
    for s in v["series"]:
        for p in s["puntos"]:
            out.append(["SERIE", p["x"], s["cod"], p["y"], s["unidad"], p["estado"], p["naturaleza"], p["tramo"]])
    for f in v["filas"]:
        for c in v["columnas"]:
            x = f[c]
            out.append(["TABLA", f["clave"], c, x["valor"], _u(x["unidad"]), x["estado"], x["naturaleza"], f.get("tramo", "")])
    return out


def _u(u):
    return "|".join(u) if isinstance(u, list) else (u or "")


CABECERA = ["seccion", "clave", "metrica", "valor", "unidad", "estado", "naturaleza", "tramo"]


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    v = _vista_sellada(ctx, emp, ctx.q("vista"))
    fmt = opcion(ctx.q("formato", "json"), "formato", {"json", "csv", "xlsx"})
    ident = v["identidad"]
    filas = filas_exportacion(v)
    ctx.almacen.sellar("EXPORTACION", emp, {"vista": ident["sello_vista"], "formato": fmt, "filas": len(filas)}, actor.cod)
    if fmt == "json":
        return {"identidad": ident, "cabecera": CABECERA, "filas": filas}
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["# REYNA_SUP_TABLERO-1", f"emp={emp}", f"sello_vista={ident['sello_vista']}",
                    f"sello_origen={ident['sello_origen']}", f"corte={ident['corte']}", f"sintesis={ident['sintesis']}",
                    f"ambito={json.dumps(ident['ambito'], ensure_ascii=False, sort_keys=True)}", f"modo={ident['modo']}"])
        w.writerow(CABECERA)
        for f in filas:
            w.writerow(["" if x is None else x for x in f])
        return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "IDENTIDAD"
    for k, x in ident.items():
        ws.append([k, json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else x])
    for nombre, sec in (("KPI", "KPI"), ("SERIES", "SERIE"), ("TABLA", "TABLA")):
        w = wb.create_sheet(nombre)
        w.append(CABECERA)
        for f in filas:
            if f[0] == sec:
                w.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return {"_binario": buf.getvalue(), "_ctype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def r_tipos(ctx):
    return [{"tipo": t, "descripcion": f["descripcion"], "dimensiones": f["dimensiones"],
             "metricas": {k: m["etiqueta"] for k, m in f["metricas"].items()}} for t, f in sorted(FUENTES.items())]


RUTAS = [
    Ruta("GET", "/api/superior/tablero/tipos", r_tipos, publica=True, descripcion="Tipos de fuente sellada soportados"),
    Ruta("GET", "/api/superior/tablero/fuentes", r_fuentes, "LEER", "Sellos disponibles como fuente para la empresa"),
    Ruta("POST", "/api/superior/tablero/vista", r_vista, "LEER", "Construye y sella la vista (KPIs, series, tabla)"),
    Ruta("GET", "/api/superior/tablero/vista/{huella}", r_leer_vista, "LEER", "Lee una vista sellada"),
    Ruta("GET", "/api/superior/tablero/exportar", r_exportar, "EXPORTAR", "Exporta la vista sellada (json|csv|xlsx)"),
]

PANEL = {
    "id": "tablero", "orden": "07", "titulo": "Tablero dinámico",
    "descripcion": "KPIs, gráfico por periodo y tabla desde un único resultado sellado; separa observado y estimado; "
                   "histórico, actual y hasta seis meses futuros.",
    "script": "panel_tablero.js",
    "acciones": [{"titulo": "Fuentes selladas", "metodo": "GET", "ruta": "/api/superior/tablero/fuentes"}],
}

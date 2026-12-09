"""T05 — Conocimiento ambiente–decisor–resultado (SUP01; semántica del diario N5-L02 en el overlay).

Cada entrada del diario enlaza, con versiones inmutables y sellos por etapa:
  RECOMENDADA  — alternativas factibles, recomendación, resultado esperado de cada alternativa y una
                 referencia CONSULTABLE al ambiente conocido al corte (contratos, exposiciones, precios,
                 capacidad, funciones y políticas con versión, unidad, fuente y huella). Los descriptores de
                 contexto (tecnología, demanda, precios, capacidad, proveedor, régimen, contratos, políticas)
                 se declaran con fuente y fecha de conocimiento; lo ausente queda NO_DECLARADO (no se infiere).
  DECIDIDA     — decisor real resuelto por el host (actor/permiso), alternativa elegida y motivo.
  EJECUTADA    — ejecución observada con fuente única verificable (sello, documento con SHA-256, TRX host).
  CERRADA      — resultado medido después del cierre del periodo; separa coincidencia con REYNA,
                 cumplimiento, error predictivo y beneficio. Causalidad solo con diseño y control declarados.
La comparación (semántica L03/cohortes) agrupa por firma de contexto dentro de cada empresa y distingue
cambio de entorno de efectividad propia; fuera de régimen, se abstiene. La salida de conocimiento alimenta
la adaptación de políticas (T06) y N5, sin declarar acreditado L03 ni N5.
"""
from __future__ import annotations

import re
from datetime import date
from fractions import Fraction

from .nucleo.numeros import ErrorValidacion, num, num_opt, texto, codigo, opcion, salida, a_json
from .nucleo.fechas import fecha, fecha_opt
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_listar
from .nucleo.huella import huella
from . import t01_ambiente as T01
from . import t02_perfil as T02

T_DIA = "DIARIO_DECISION"
T_FUE = "FUENTE_CONOCIMIENTO"
DESCRIPTORES = ("tecnologia", "demanda", "precios", "capacidad", "proveedor", "regimen", "contratos", "politicas")
TIPOS = {"COTIZACION", "PERFIL", "POLITICA", "OPERACION", "INVERSION", "OTRA"}
DISENOS = {"NINGUNO", "ALEATORIZADO_CON_CONTROL", "DIFERENCIAS_EN_DIFERENCIAS", "CONTROL_SINTETICO"}
N_MIN_COHORTE = 3
TABLAS_AMBIENTE = ((T01.TABLA_ADF, "ADF_FEC_CON"), (T01.TABLA_AEX, "AEX_FEC_CON"), (T02.T_FUN, "FUN_FEC_CON"),
                   ("POLITICA", "POL_FEC_CON"))


# ---------------------------------------------------------------------------- ambiente al corte
def capturar_ambiente(alm, emp, corte: date, recursos=None):
    """Referencia inmutable del ambiente conocido al corte (bitemporal: FEC_CON ≤ corte)."""
    recs = set(recursos or [])
    filas, n_excl = [], 0
    for tabla, campo in TABLAS_AMBIENTE:
        try:
            vig, exc = T01.conocido_al_corte(alm, tabla, emp, corte, campo)
        except KeyError:
            continue
        n_excl += len(exc)
        for f in vig:
            d = f["datos"]
            rec = d.get("ADF_REC") or d.get("AEX_REC") or (f["cod"] if tabla == T02.T_FUN else None)
            if recs and rec is not None and rec not in recs:
                continue
            filas.append({"tabla": tabla, "cod": f["cod"], "ver": f["ver"], "huella": f["huella"], "fec_con": d.get(campo),
                          "clase": d.get("ADF_CLASE") or d.get("FUN_TIPO") or d.get("POL_PROPOSITO") or d.get("AEX_MECANISMO"),
                          "tipo": d.get("ADF_TIPO"), "rec": rec, "factor": d.get("ADF_FACTOR") or d.get("AEX_FACTOR"),
                          "escenario": d.get("ADF_ESC"), "valor": d.get("ADF_VAL"), "unidad": d.get("ADF_UNI"),
                          "moneda": d.get("ADF_MON"), "desde": d.get("ADF_DESDE") or d.get("AEX_DESDE") or d.get("POL_DESDE"),
                          "hasta": d.get("ADF_HASTA") or d.get("POL_HASTA"),
                          "fuente": d.get("ADF_FUENTE") or d.get("AEX_FUENTE") or d.get("FUN_FUNDAMENTO") or d.get("POL_FUENTE"),
                          "clase_dato": f["clase_dato"]})
    filas.sort(key=lambda x: (x["tabla"], x["cod"]))
    amb = {"corte": corte.isoformat(), "registros": filas, "conocidos_despues_del_corte_excluidos": n_excl}
    amb["huella_ambiente"] = huella(a_json(amb))
    return amb


def _contexto(b, corte):
    ctx = b.get("contexto") or {}
    if not isinstance(ctx, dict):
        raise ErrorValidacion("CONTEXTO_INVALIDO", "contexto: objeto {descriptor: {valor, fuente, fec_con}}")
    out = {}
    for k in DESCRIPTORES:
        v = ctx.get(k)
        if v is None:
            out[k] = {"valor": "NO_DECLARADO"}
            continue
        if not isinstance(v, dict):
            raise ErrorValidacion("CONTEXTO_INVALIDO", f"contexto.{k}: objeto con valor, fuente y fec_con")
        fc = fecha(v.get("fec_con"), f"contexto.{k}.fec_con")
        if fc > corte:
            raise ErrorValidacion("EVENTO_POSTERIOR_AL_CORTE", f"contexto.{k} conocido el {fc} > corte {corte}")
        out[k] = {"valor": texto(v.get("valor"), f"contexto.{k}.valor", 120), "fuente": texto(v.get("fuente"), f"contexto.{k}.fuente", 200),
                  "fec_con": fc.isoformat()}
    extra = set(ctx) - set(DESCRIPTORES)
    if extra:
        raise ErrorValidacion("DESCRIPTOR_NO_ADMITIDO", f"descriptores admitidos: {DESCRIPTORES}; recibidos {sorted(extra)}")
    return out


def firma_contexto(ctx):
    return huella({k: ctx[k]["valor"] for k in DESCRIPTORES})[:16]


def _alternativas(b):
    alts = b.get("alternativas")
    if not isinstance(alts, list) or not alts:
        raise ErrorValidacion("ALTERNATIVAS_REQUERIDAS", "alternativas: lista no vacía")
    out, cods = [], set()
    for i, a in enumerate(alts):
        c = codigo(a.get("cod"), f"alternativas[{i}].cod")
        if c in cods:
            raise ErrorValidacion("DUPLICADO", c)
        cods.add(c)
        if not isinstance(a.get("factible"), bool):
            raise ErrorValidacion("FACTIBILIDAD_REQUERIDA", f"alternativas[{i}].factible booleano")
        e = a.get("esperado")
        esp = None
        if e is not None:
            esp = {"metrica": codigo(e.get("metrica"), "esperado.metrica"), "valor": salida(num(e.get("valor"), "esperado.valor")),
                   "unidad": codigo(e.get("unidad"), "esperado.unidad", 12)}
        out.append({"cod": c, "descripcion": texto(a.get("descripcion", c), "descripcion", 200), "factible": a["factible"],
                    "esperado": esp})
    return out


# ---------------------------------------------------------------------------- etapas
def _guardar(ctx, cod, d, motivo, clase="PLAN", esperado_ver=None):
    reg = ctx.almacen.guardar(T_DIA, d["emp"], cod, d, ctx.actor.cod, motivo=motivo, clase_dato=clase, esperado_ver=esperado_ver)
    sello = ctx.almacen.sellar(f"DIARIO_{d['estado']}", d["emp"], {"cod": cod, "ver": reg["ver"], "entrada": d}, ctx.actor.cod)
    return dict(d, version=reg["ver"], sello=sello)


def crear_recomendacion(ctx, emp, b, actor):
    cod = codigo(b.get("cod"), "cod")
    if ctx.almacen.vigente(T_DIA, emp, cod):
        raise ErrorValidacion("ENTRADA_EXISTE", f"{cod}: el diario no se sobrescribe; use otro código")
    corte = fecha(b.get("corte"), "corte")
    tipo = opcion(b.get("tipo", "OTRA"), "tipo", TIPOS)
    alts = _alternativas(b)
    rec = codigo(b.get("recomendada"), "recomendada") if b.get("recomendada") is not None else None
    if rec is not None:
        a = next((x for x in alts if x["cod"] == rec), None)
        if a is None or not a["factible"]:
            raise ErrorValidacion("RECOMENDACION_INVALIDA", "la recomendación debe ser una alternativa factible")
    ref = None
    if b.get("referencia"):
        r = b["referencia"]
        f = ctx.almacen.vigente(codigo(r.get("tabla"), "referencia.tabla"), emp, codigo(r.get("cod"), "referencia.cod"))
        if f is None:
            raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"{r.get('tabla')}/{r.get('cod')}")
        ref = {"tabla": f["tabla"], "cod": f["cod"], "ver": f["ver"], "huella": f["huella"]}
    contexto = _contexto(b, corte)
    amb = capturar_ambiente(ctx.almacen, emp, corte, b.get("recursos"))
    d = {"emp": emp, "cod": cod, "tipo": tipo, "corte": corte.isoformat(), "referencia": ref, "alternativas": alts,
         "recomendada": rec, "recomendado_por": actor.cod, "contexto": contexto, "firma_contexto": firma_contexto(contexto),
         "ambiente": amb, "decision": None, "ejecucion": None, "medicion": None, "evaluacion": None, "estado": "RECOMENDADA",
         "rotulo": b.get("rotulo", "SINTETICO_DE_ENSAYO")}
    return _guardar(ctx, cod, a_json(d), "recomendación registrada", clase="ESCENARIO")


def r_recomendacion(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("CONOC_REGISTRAR", emp)
    return crear_recomendacion(ctx, emp, ctx.body, actor)


def r_desde_cotizacion(ctx):
    """Crea la entrada del diario a partir de una cotización T04 (y su decisión humana, si existe)."""
    emp = ctx.emp()
    actor = ctx.exigir("CONOC_REGISTRAR", emp)
    cot = codigo(ctx.body.get("cotizacion"), "cotizacion")
    f = ctx.almacen.vigente("COTIZACION", emp, cot)
    if f is None:
        raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"cotización {cot}")
    q = f["datos"]
    e = q.get("economia") or {}
    contrib = e.get("contribucion")
    if contrib is None:
        raise ErrorValidacion("RESULTADO_ESPERADO_NO_ESTIMABLE", "la cotización no tiene contribución esperada")
    acepta = q["recomendacion"] == "EVALUAR_ADMISION_CON_RESTRICCIONES_Y_POLITICA"
    regimen = ";".join(sorted(f"{x['rec']}={x['regimen_alt']}" for x in q["recursos"] if x.get("q_pedido")))
    ctx_in = dict(ctx.body.get("contexto") or {})
    ctx_in.setdefault("regimen", {"valor": regimen[:120], "fuente": f"COTIZACION:{cot} v{f['ver']} (regímenes T01)",
                                  "fec_con": q["corte"]})
    body = {"cod": codigo(ctx.body.get("cod", f"DIA-{cot}"), "cod"), "tipo": "COTIZACION", "corte": q["corte"],
            "referencia": {"tabla": "COTIZACION", "cod": cot},
            "alternativas": [{"cod": "ACEPTAR", "descripcion": "admitir el pedido", "factible": q["recomendacion"] not in (
                "RECHAZAR_O_DESPLAZAR_POR_CUELLO_DE_BOTELLA", "NO_ACEPTAR_FECHA_O_CALIDAD_NO_FACTIBLE", "NO_ESTIMABLE"),
                              "esperado": {"metrica": "CONTRIBUCION", "valor": contrib, "unidad": "PEN"}},
                             {"cod": "RECHAZAR", "descripcion": "no admitir", "factible": True,
                              "esperado": {"metrica": "CONTRIBUCION", "valor": 0, "unidad": "PEN"}}],
            "recomendada": "ACEPTAR" if acepta else "RECHAZAR", "contexto": ctx_in,
            "recursos": sorted({x["rec"] for x in q["recursos"]})}
    out = crear_recomendacion(ctx, emp, body, actor)
    dec = q.get("decision")
    if dec:
        elegida = "ACEPTAR" if dec["decision"] == "ACEPTAR" else "RECHAZAR"
        d = {k: v for k, v in out.items() if k not in ("version", "sello")}
        d["decision"] = {"elegida": elegida, "motivo": dec["motivo"], "decisor": dec["actor"], "decisor_origen": dec.get("actor_origen"),
                         "ts": dec["ts"], "coincide_con_reyna": elegida == d["recomendada"],
                         "fuente": f"COTIZACION:{cot} decisión humana registrada en T04"}
        d["estado"] = "DECIDIDA"
        out = _guardar(ctx, d["cod"], d, "decisión importada de T04", esperado_ver=out["version"])
    return out


def _entrada(ctx, emp, cod):
    f = ctx.almacen.vigente(T_DIA, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"entrada de diario {cod}")
    if f["datos"]["estado"] == "CERRADA":
        raise ErrorValidacion("DIARIO_CERRADO", f"{cod}: decisión y resultado originales se conservan")
    return f, dict(f["datos"])


def r_decision(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("DECIDIR", emp)
    b = ctx.body
    f, d = _entrada(ctx, emp, codigo(b.get("cod"), "cod"))
    if d["estado"] != "RECOMENDADA":
        raise ErrorValidacion("ETAPA_INVALIDA", f"estado {d['estado']}: la decisión se registra una vez")
    if d["recomendado_por"] == actor.cod:
        raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien recomienda no registra la decisión")
    el = codigo(b.get("elegida"), "elegida")
    a = next((x for x in d["alternativas"] if x["cod"] == el), None)
    if a is None:
        raise ErrorValidacion("ALTERNATIVA_INEXISTENTE", el)
    if not a["factible"]:
        raise ErrorValidacion("ALTERNATIVA_NO_FACTIBLE", el)
    d["decision"] = {"elegida": el, "motivo": texto(b.get("motivo"), "motivo", 300), "decisor": actor.cod,
                     "decisor_origen": actor.origen, "ts": ctx.almacen.reloj(), "coincide_con_reyna": el == d["recomendada"],
                     "fuente": "actor resuelto por el host (X-Reyna-Token)"}
    d["estado"] = "DECIDIDA"
    return _guardar(ctx, d["cod"], d, "decisión humana", esperado_ver=f["ver"])


HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _registrar_fuente(ctx, emp, fuente, etapa, cod_entrada):
    if not isinstance(fuente, dict):
        raise ErrorValidacion("FUENTE_REQUERIDA", "fuente {tipo, ref, sha256?}")
    tipo = opcion(fuente.get("tipo"), "fuente.tipo", {"SELLO", "DOCUMENTO", "TRX_HOST"})
    ref = texto(fuente.get("ref"), "fuente.ref", 200)
    if tipo == "SELLO":
        s = ctx.almacen.leer_sello(ref)
        if s is None or s["emp"] != emp:
            raise ErrorValidacion("FUENTE_INEXISTENTE", "el sello indicado no existe en la empresa")
    if tipo == "DOCUMENTO" and not HEX64.match(str(fuente.get("sha256") or "")):
        raise ErrorValidacion("FUENTE_INVALIDA", "documento sin SHA-256 válido (64 hex)")
    clave = huella({"tipo": tipo, "ref": ref, "sha256": fuente.get("sha256")})[:32]
    previa = ctx.almacen.vigente(T_FUE, emp, clave)
    if previa is not None:
        raise ErrorValidacion("FUENTE_REPETIDA", f"fuente ya usada en {previa['datos']['entrada']}/{previa['datos']['etapa']}")
    ctx.almacen.guardar(T_FUE, emp, clave, {"tipo": tipo, "ref": ref, "sha256": fuente.get("sha256"), "entrada": cod_entrada,
                                             "etapa": etapa}, ctx.actor.cod, motivo="fuente de conocimiento", clase_dato="PLAN")
    return {"tipo": tipo, "ref": ref, "sha256": fuente.get("sha256"), "clave": clave}


def r_ejecucion(ctx):
    emp = ctx.emp()
    ctx.exigir("CONOC_REGISTRAR", emp)
    b = ctx.body
    f, d = _entrada(ctx, emp, codigo(b.get("cod"), "cod"))
    if d["estado"] != "DECIDIDA":
        raise ErrorValidacion("ETAPA_INVALIDA", f"estado {d['estado']}: se requiere decisión previa")
    if not isinstance(b.get("ejecutada"), bool):
        raise ErrorValidacion("EJECUCION_INVALIDA", "ejecutada: booleano")
    desde, hasta = fecha(b.get("desde"), "desde"), fecha(b.get("hasta"), "hasta")
    if hasta < desde:
        raise ErrorValidacion("RANGO_INVALIDO", "hasta < desde")
    if desde < date.fromisoformat(d["corte"]):
        raise ErrorValidacion("EJECUCION_ANTERIOR_AL_CORTE", "la ejecución observada no puede preceder al corte de la recomendación")
    fu = _registrar_fuente(ctx, emp, b.get("fuente"), "EJECUCION", d["cod"])
    conforme = b.get("conforme_decision", True)
    if not isinstance(conforme, bool):
        raise ErrorValidacion("EJECUCION_INVALIDA", "conforme_decision: booleano")
    d["ejecucion"] = {"ejecutada": b["ejecutada"], "desde": desde.isoformat(), "hasta": hasta.isoformat(), "conforme_decision": conforme,
                      "desvios": texto(b.get("desvios"), "desvios", 300, False), "fuente": fu, "registrado_por": ctx.actor.cod}
    d["estado"] = "EJECUTADA"
    return _guardar(ctx, d["cod"], d, "ejecución observada", esperado_ver=f["ver"])


def r_medicion(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("MEDICION_CERRAR", emp)
    b = ctx.body
    f, d = _entrada(ctx, emp, codigo(b.get("cod"), "cod"))
    if d["estado"] != "EJECUTADA":
        raise ErrorValidacion("ETAPA_INVALIDA", f"estado {d['estado']}: se requiere ejecución observada")
    if actor.cod == d["recomendado_por"]:
        raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien recomienda no cierra la medición")
    cierre, fmed = fecha(b.get("fecha_cierre"), "fecha_cierre"), fecha(b.get("fecha_medicion"), "fecha_medicion")
    if cierre < date.fromisoformat(d["ejecucion"]["hasta"]) or fmed < cierre:
        raise ErrorValidacion("MEDICION_ANTERIOR_AL_CIERRE", "la medición exige periodo cerrado después de la ejecución")
    el = next(x for x in d["alternativas"] if x["cod"] == d["decision"]["elegida"])
    met, uni = codigo(b.get("metrica"), "metrica"), codigo(b.get("unidad"), "unidad", 12)
    if el["esperado"] and (el["esperado"]["metrica"] != met or el["esperado"]["unidad"] != uni):
        raise ErrorValidacion("METRICA_INCOMPATIBLE", f"esperado {el['esperado']['metrica']} en {el['esperado']['unidad']}")
    valor = num(b.get("valor"), "valor")
    fu = _registrar_fuente(ctx, emp, b.get("fuente"), "MEDICION", d["cod"])
    diseno = opcion(b.get("diseno_causal", "NINGUNO"), "diseno_causal", DISENOS)
    control = None
    if diseno != "NINGUNO":
        c = b.get("control") or {}
        control = {"valor": num(c.get("valor"), "control.valor"), "fuente": _registrar_fuente(ctx, emp, c.get("fuente"), "CONTROL", d["cod"]),
                   "descripcion": texto(c.get("descripcion"), "control.descripcion", 200)}
    d["medicion"] = {"metrica": met, "unidad": uni, "valor": salida(valor), "fecha_cierre": cierre.isoformat(),
                     "fecha_medicion": fmed.isoformat(), "fuente": fu, "medido_por": actor.cod, "diseno_causal": diseno,
                     "control": a_json(control)}
    esp = Fraction(str(el["esperado"]["valor"])) if el["esperado"] else None
    ev = {"coincidencia_con_reyna": d["decision"]["coincide_con_reyna"],
          "cumplimiento": bool(d["ejecucion"]["ejecutada"] and d["ejecucion"]["conforme_decision"]),
          "error_predictivo": None if esp is None else salida(valor - esp),
          "error_relativo": None if not esp else salida((valor - esp) / abs(esp)),
          "resultado_medido": salida(valor)}
    if control is None:
        ev["beneficio_causal"] = {"estado": "NO_ATRIBUIBLE", "motivo": "sin contrafactual observado ni diseño causal declarado"}
    else:
        ev["beneficio_causal"] = {"estado": "ESTIMADO_CON_DISENO", "diseno": diseno, "efecto": salida(valor - control["valor"]),
                                  "nota": "válido solo bajo los supuestos del diseño declarado"}
    ev["nota"] = ("coincidencia ≠ cumplimiento ≠ acierto predictivo ≠ beneficio; ninguna implica causalidad sin diseño")
    d["evaluacion"] = ev
    d["estado"] = "CERRADA"
    return _guardar(ctx, d["cod"], d, "medición cerrada", esperado_ver=f["ver"])


# ---------------------------------------------------------------------------- comparación y salida
def cohortes(alm, emp, tipo=None):
    grupos = {}
    for f in alm.listar(T_DIA, emp):
        d = f["datos"]
        if d["estado"] != "CERRADA" or (tipo and d["tipo"] != tipo):
            continue
        grupos.setdefault(d["firma_contexto"], []).append(d)
    out = []
    for firma, ds in sorted(grupos.items()):
        errs = [Fraction(str(x["evaluacion"]["error_predictivo"])) for x in ds if x["evaluacion"]["error_predictivo"] is not None]
        n = len(ds)
        out.append({"firma_contexto": firma, "contexto": {k: ds[0]["contexto"][k]["valor"] for k in DESCRIPTORES}, "n": n,
                    "estado": "SUFICIENTE" if n >= N_MIN_COHORTE else "INSUFICIENTE",
                    "tasa_coincidencia": Fraction(sum(1 for x in ds if x["evaluacion"]["coincidencia_con_reyna"]), n),
                    "tasa_cumplimiento": Fraction(sum(1 for x in ds if x["evaluacion"]["cumplimiento"]), n),
                    "error_medio": sum(errs) / len(errs) if errs else None,
                    "error_absoluto_medio": sum(abs(e) for e in errs) / len(errs) if errs else None,
                    "entradas": [x["cod"] for x in sorted(ds, key=lambda x: x["corte"])]})
    return out


def r_comparar(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    gs = cohortes(ctx.almacen, emp, ctx.q("tipo"))
    difs = []
    for i in range(len(gs)):
        for j in range(i + 1, len(gs)):
            a, b_ = gs[i], gs[j]
            cambia = [k for k in DESCRIPTORES if a["contexto"][k] != b_["contexto"][k]]
            difs.append({"cohortes": [a["firma_contexto"], b_["firma_contexto"]], "descriptores_que_cambian": cambia,
                         "lectura": "CAMBIO_DE_ENTORNO" if cambia else "MISMO_CONTEXTO",
                         "comparable": a["estado"] == b_["estado"] == "SUFICIENTE"})
    return {"empresa": emp, "cohortes": gs, "comparaciones": difs,
            "nota": "efectividad propia = error dentro de una misma cohorte; diferencias entre cohortes con descriptores "
                    "distintos se leen como cambio de entorno, no como mejora o deterioro de la decisión; sin pooling entre empresas"}


def r_aplicable(ctx):
    """¿Hay conocimiento aplicable a un contexto? Fuera de régimen ⇒ abstención (no se extrapola)."""
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    import json
    try:
        valores = json.loads(ctx.q("contexto", "{}"))
    except ValueError:
        raise ErrorValidacion("CONTEXTO_INVALIDO", "contexto: JSON {descriptor: valor}") from None
    c = {k: {"valor": str(valores.get(k, "NO_DECLARADO"))} for k in DESCRIPTORES}
    firma = firma_contexto(c)
    g = next((x for x in cohortes(ctx.almacen, emp, ctx.q("tipo")) if x["firma_contexto"] == firma), None)
    if g is None or g["estado"] != "SUFICIENTE":
        return {"estado": "ABSTENCION", "motivo": "CONTEXTO_FUERA_DE_REGIMEN" if g is None else "COHORTE_INSUFICIENTE",
                "firma_contexto": firma, "n": 0 if g is None else g["n"]}
    return {"estado": "APLICABLE", "cohorte": g}


def salida_conocimiento(alm, emp, tipo=None):
    """Observaciones cerradas por cohorte, ordenadas por corte: insumo de T06 (políticas) y N5."""
    out = []
    for f in alm.listar(T_DIA, emp):
        d = f["datos"]
        if d["estado"] != "CERRADA" or (tipo and d["tipo"] != tipo):
            continue
        el = next(x for x in d["alternativas"] if x["cod"] == d["decision"]["elegida"])
        out.append({"cod": d["cod"], "corte": d["corte"], "firma_contexto": d["firma_contexto"], "tipo": d["tipo"],
                    "elegida": el["cod"], "recomendada": d["recomendada"],
                    "esperado": el["esperado"]["valor"] if el["esperado"] else None, "medido": d["medicion"]["valor"],
                    "fecha_cierre": d["medicion"]["fecha_cierre"], "huella_ambiente": d["ambiente"]["huella_ambiente"]})
    return sorted(out, key=lambda x: (x["corte"], x["cod"]))


def r_salida(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    obs = salida_conocimiento(ctx.almacen, emp, ctx.q("tipo"))
    return {"empresa": emp, "observaciones": obs, "n": len(obs),
            "nota": "insumo para adaptación de políticas (T06) y N5; no acredita L03 ni N5"}


def r_get(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    cod = ctx.params["cod"]
    if ctx.q("ver"):
        h = [x for x in ctx.almacen.historial(T_DIA, emp, cod) if str(x["ver"]) == ctx.q("ver")]
        if not h:
            raise ErrorValidacion("NO_EXISTE", "versión inexistente")
        return dict(h[0]["datos"], version=h[0]["ver"])
    f = ctx.almacen.vigente(T_DIA, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", cod)
    return dict(f["datos"], version=f["ver"])


RUTAS = [
    Ruta("POST", "/api/superior/conocimiento/recomendacion", r_recomendacion, "CONOC_REGISTRAR",
         "Registrar recomendación con alternativas, resultado esperado y ambiente al corte"),
    Ruta("POST", "/api/superior/conocimiento/desde_cotizacion", r_desde_cotizacion, "CONOC_REGISTRAR",
         "Crear entrada del diario desde una cotización T04 (y su decisión)"),
    Ruta("POST", "/api/superior/conocimiento/decision", r_decision, "DECIDIR", "Decisión humana real (actor del host)"),
    Ruta("POST", "/api/superior/conocimiento/ejecucion", r_ejecucion, "CONOC_REGISTRAR", "Ejecución observada con fuente única"),
    Ruta("POST", "/api/superior/conocimiento/medicion", r_medicion, "MEDICION_CERRAR", "Resultado medido tras el cierre"),
    Ruta("GET", "/api/superior/conocimiento/diario/{cod}", r_get, "LEER", "Consultar entrada (versión)"),
    Ruta("GET", "/api/superior/conocimiento/listar", lambda c: crud_listar(c, T_DIA), "LEER", "Listar diario"),
    Ruta("GET", "/api/superior/conocimiento/comparar", r_comparar, "LEER", "Cohortes por contexto (L03)"),
    Ruta("GET", "/api/superior/conocimiento/aplicable", r_aplicable, "LEER", "Aplicabilidad del conocimiento a un contexto"),
    Ruta("GET", "/api/superior/conocimiento/salida", r_salida, "LEER", "Salida de conocimiento para políticas/N5"),
]

PANEL = {
    "id": "conocimiento", "orden": "05", "titulo": "Diario de decisiones y resultados",
    "descripcion": "Recomendación → decisión humana → ejecución → resultado medido, con el ambiente vigente al corte. "
                   "Compare contextos equivalentes sin confundir entorno con efectividad.",
    "acciones": [
        {"titulo": "Desde una cotización", "metodo": "POST", "ruta": "/api/superior/conocimiento/desde_cotizacion",
         "ejemplo": {"emp": "SYN-CIRC", "cotizacion": "COT-CIRCUITO-01"}},
        {"titulo": "Comparar contextos", "metodo": "GET", "ruta": "/api/superior/conocimiento/comparar"},
        {"titulo": "Salida para políticas", "metodo": "GET", "ruta": "/api/superior/conocimiento/salida"},
    ],
}

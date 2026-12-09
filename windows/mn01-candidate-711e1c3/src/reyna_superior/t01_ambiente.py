"""T01 — Ambiente, compromisos y vigencias (MN01 superior / frontera común MN02).

Separa cinco clases de conocimiento futuro por recurso/concepto: AMBIENTE_INCIERTO,
COMPROMISO_DOCUMENTADO, RESTRICCION_FISICA, POLITICA_VIGENTE y EVENTO_DECISION, con
identidad empresa/recurso/unidad/moneda, fuente, versión, fecha de conocimiento (ADF_FEC_CON),
vigencia (ADF_DESDE/ADF_HASTA), condiciones, prioridad explícita y auditoría (almacén versionado).

Resolución por fecha (``resolver_condicion``):
  1. Solo cuenta lo conocido al corte: por cada registro se usa la última versión con
     FEC_CON <= corte; lo conocido después se informa en ``excluidos_por_corte``.
  2. Una tarifa contratada vigente prima, en su alcance (cantidad cubierta), sobre la
     proyección spot; la exposición ambiental queda neutralizada dentro de ese alcance.
  3. Tarifa indexada = valor × I(t)/I(base) con el índice declarado (conocido o escenario).
  4. Fuera de vigencia: proyección spot respaldada × Π(1+sens·shock) de factores a los que
     el recurso está expuesto en el escenario declarado; si no hay respaldo, NO_ESTIMABLE.
  5. Solapes contradictorios (misma prioridad, términos distintos) se rechazan; unidades y
     monedas inconsistentes se rechazan; una sola conversión FX (sin doble FX).

Extensión mínima DBD (ver MAPEO_DBD): AMB_DATO_FUTURO generaliza TARIFA/BLOQUE/FACTOR/
PARAMETRO/TIPO_CAMBIO con vigencia, fecha de conocimiento y fuente; AMB_EXPOSICION vincula
factor→recurso. RECURSO/EMPRESA del overlay son espejo de lectura del libro DBD (C0 PENDIENTE).
"""
from __future__ import annotations

from datetime import date
from fractions import Fraction

from .nucleo.numeros import (ErrorValidacion, num, num_opt, texto, codigo, opcion, ceil_frac, salida, a_json)
from .nucleo.fechas import fecha, fecha_opt, periodo, inicio_periodo, fin_periodo, rango_periodos, ahora_utc
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_guardar, crud_anular, crud_revertir, crud_listar

TABLA_EMP = "EMPRESA"
TABLA_REC = "RECURSO"
TABLA_ADF = "AMB_DATO_FUTURO"
TABLA_AEX = "AMB_EXPOSICION"

CLASES = {"AMBIENTE_INCIERTO", "COMPROMISO_DOCUMENTADO", "RESTRICCION_FISICA", "POLITICA_VIGENTE", "EVENTO_DECISION"}
TIPOS = {
    "COMPROMISO_DOCUMENTADO": {"TARIFA_FIJA", "TARIFA_INDEXADA", "TARIFA_TRAMOS", "BLOQUE_CAPACIDAD",
                               "PENALIDAD_CANCELACION", "MONTO_FIJO_PERIODO"},
    "AMBIENTE_INCIERTO": {"PRECIO_SPOT", "FACTOR_ESCENARIO", "INDICE", "TIPO_CAMBIO"},
    "RESTRICCION_FISICA": {"CAPACIDAD_MAXIMA", "PLAZO_MINIMO_DIAS"},
    "POLITICA_VIGENTE": {"PARAMETRO"},
    "EVENTO_DECISION": {"RENEGOCIACION", "CANCELACION_PREVISTA", "INVERSION", "OTRO"},
}
TARIFAS_CONTRATO = {"TARIFA_FIJA", "TARIFA_INDEXADA", "TARIFA_TRAMOS"}
MECANISMOS = {"PRECIO_MULTIPLICATIVO", "PRECIO_ADITIVO", "CANTIDAD_MULTIPLICATIVA"}
MONEDAS = {"PEN", "USD", "EUR"}

MAPEO_DBD = {
    "fuente": "REYNA_DBD_v2.0.xlsx / III_Modelo_Interno (commit descriptivo dbf4886); C0 3a376227 no materializado",
    "reutilizados": {
        "EMPRESA": ["EMP_COD", "EMP_NOM", "EMP_MON_FUN"],
        "RECURSO": ["REC_COD", "REC_DES", "REC_UNI", "REC_COMPORT", "REC_PCT_VAR", "REC_CTRL"],
        "TARIFA": {"TAR_REC": "ADF_REC", "TAR_TIPO": "ADF_TIPO", "TAR_PER": "ADF_DESDE..ADF_HASTA",
                   "TAR_VAL": "ADF_VAL", "TAR_INDICE": "ADF_INDICE", "TAR_EMP": "emp"},
        "BLOQUE": {"BLQ_REC": "ADF_REC", "BLQ_DESDE": "ADF_DESDE", "BLQ_CAP": "ADF_BLQ_CAP",
                   "BLQ_COSTO": "ADF_BLQ_COSTO", "BLQ_UNI": "ADF_UNI"},
        "FACTOR": {"FAC_COD": "ADF_FACTOR", "FAC_REC": "AMB_EXPOSICION.AEX_REC",
                   "FAC_PROB": "ADF_PROB (solo con ADF_PROB_FUENTE)"},
        "PARAMETRO": {"PAR_COD": "ADF_PAR", "PAR_VAL": "ADF_VAL", "PAR_DESDE": "ADF_DESDE",
                      "PAR_DUENO": "ADF_FUENTE", "PAR_PROT": "ADF_PROT"},
        "TIPO_CAMBIO": {"TCB_MON": "ADF_MON", "TCB_FEC": "ADF_DESDE", "TCB_VAL": "ADF_VAL"},
        "BITACORA": "SUP_BITACORA (huella antes/después)",
        "PARAM_CAMBIO": "versionado SUP_REGISTRO con motivo",
    },
    "extension_minima": {
        "AMB_DATO_FUTURO": ["ADF_CLASE", "ADF_TIPO", "ADF_REC", "ADF_UNI", "ADF_MON", "ADF_VAL", "ADF_MIN_CAN",
                            "ADF_MAX_CAN", "ADF_PERIODICIDAD", "ADF_TRAMOS", "ADF_BLQ_CAP", "ADF_BLQ_COSTO",
                            "ADF_BLQ_MIN", "ADF_LIBERABLE", "ADF_INDICE", "ADF_INDICE_BASE", "ADF_FACTOR",
                            "ADF_ESC", "ADF_PROB", "ADF_PROB_FUENTE", "ADF_DESDE", "ADF_HASTA", "ADF_FEC_CON",
                            "ADF_FUENTE", "ADF_VER_DOC", "ADF_PRIOR", "ADF_COND", "ADF_PRORRATEO", "ADF_PAR",
                            "ADF_PROT"],
        "AMB_EXPOSICION": ["AEX_REC", "AEX_FACTOR", "AEX_MECANISMO", "AEX_SENS", "AEX_FUENTE", "AEX_DESDE",
                           "AEX_HASTA", "AEX_FEC_CON"],
        "RECURSO (extensión)": ["REC_MON (moneda de compra; por defecto EMP_MON_FUN)"],
    },
    "C39": "La salida /ambiente/resolver se sella y se entrega a PERFIL (T02), ATR/cotizador (T03/T04), "
           "predicción (T16), riesgo (T17) y frontera MN02 (T04) sin modificar MN02 oficial.",
}


# ---------------------------------------------------------------------------- validación
def _validar_empresa(ctx, emp, cod, d):
    if cod != emp:
        raise ErrorValidacion("IDENTIDAD_INCOHERENTE", "EMP_COD debe coincidir con emp")
    return {"EMP_COD": emp, "EMP_NOM": texto(d.get("EMP_NOM"), "EMP_NOM", 34),
            "EMP_MON_FUN": opcion(d.get("EMP_MON_FUN"), "EMP_MON_FUN", MONEDAS)}


def _validar_recurso(ctx, emp, cod, d):
    e = ctx.almacen.vigente(TABLA_EMP, emp, emp)
    if e is None:
        raise ErrorValidacion("EMPRESA_INEXISTENTE", f"registrar EMPRESA {emp} antes que sus recursos")
    out = {"REC_COD": cod, "REC_DES": texto(d.get("REC_DES"), "REC_DES", 60),
           "REC_UNI": codigo(d.get("REC_UNI"), "REC_UNI", 10),
           "REC_MON": opcion(d.get("REC_MON") or e["datos"]["EMP_MON_FUN"], "REC_MON", MONEDAS)}
    for k in ("REC_COMPORT", "REC_CTRL", "REC_EVIT"):
        if d.get(k) is not None:
            out[k] = texto(d.get(k), k, 10)  # declaraciones históricas, no prueba de cancelabilidad
    if d.get("REC_PCT_VAR") is not None:
        out["REC_PCT_VAR"] = salida(num(d["REC_PCT_VAR"], "REC_PCT_VAR", 0, 1))
    return out


def _hoy(ctx) -> date:
    return date.fromisoformat(ctx.almacen.reloj()[:10])


def _validar_tramos(tramos):
    """Tramos marginales contiguos desde cero (semántica COSTO_TRAMO de tramos_cantidad.py)."""
    if not isinstance(tramos, list) or not tramos:
        raise ErrorValidacion("TRAMOS_INVALIDOS", "ADF_TRAMOS: lista no vacía [{desde,hasta,tarifa}]")
    out, prev = [], Fraction(0)
    for i, t in enumerate(tramos):
        desde = num(t.get("desde"), f"tramo[{i}].desde", 0)
        hasta = num_opt(t.get("hasta"), f"tramo[{i}].hasta")
        tar = num(t.get("tarifa"), f"tramo[{i}].tarifa", 0)
        if desde != prev:
            raise ErrorValidacion("TRAMOS_NO_CONTIGUOS", f"tramo {i} debe iniciar en {salida(prev)}")
        if hasta is not None and hasta <= desde:
            raise ErrorValidacion("TRAMOS_INVALIDOS", f"tramo {i}: hasta <= desde")
        if hasta is None and i != len(tramos) - 1:
            raise ErrorValidacion("TRAMOS_INVALIDOS", "solo el último tramo puede ser abierto")
        out.append({"desde": salida(desde), "hasta": salida(hasta), "tarifa": salida(tar)})
        prev = hasta if hasta is not None else prev
    return out


def _validar_adf(ctx, emp, cod, d):
    clase = opcion(d.get("ADF_CLASE"), "ADF_CLASE", CLASES)
    tipo = opcion(d.get("ADF_TIPO"), "ADF_TIPO", TIPOS[clase])
    fec_con = fecha(d.get("ADF_FEC_CON"), "ADF_FEC_CON")
    if fec_con > _hoy(ctx):
        raise ErrorValidacion("FEC_CON_FUTURA", "ADF_FEC_CON posterior al reloj del host: no es conocimiento")
    desde = fecha(d.get("ADF_DESDE"), "ADF_DESDE")
    hasta = fecha_opt(d.get("ADF_HASTA"), "ADF_HASTA")
    if hasta is not None and hasta < desde:
        raise ErrorValidacion("VIGENCIA_INVALIDA", "ADF_HASTA < ADF_DESDE")
    out = {"ADF_CLASE": clase, "ADF_TIPO": tipo, "ADF_FEC_CON": fec_con.isoformat(),
           "ADF_DESDE": desde.isoformat(), "ADF_HASTA": hasta.isoformat() if hasta else None,
           "ADF_FUENTE": texto(d.get("ADF_FUENTE"), "ADF_FUENTE", 200),
           "ADF_VER_DOC": texto(d.get("ADF_VER_DOC"), "ADF_VER_DOC", 40, False),
           "ADF_PRIOR": int(num(d.get("ADF_PRIOR", 0), "ADF_PRIOR", 0, 99)),
           "ADF_COND": texto(d.get("ADF_COND"), "ADF_COND", 500, False)}
    necesita_rec = tipo not in ("FACTOR_ESCENARIO", "INDICE", "TIPO_CAMBIO", "PARAMETRO") and clase != "EVENTO_DECISION"
    rec = None
    if necesita_rec or d.get("ADF_REC"):
        out["ADF_REC"] = codigo(d.get("ADF_REC"), "ADF_REC")
        rec = ctx.almacen.vigente(TABLA_REC, emp, out["ADF_REC"])
        if rec is None:
            raise ErrorValidacion("RECURSO_INEXISTENTE", f"recurso {out['ADF_REC']} no registrado en {emp}")
    if tipo in ("TARIFA_FIJA", "TARIFA_INDEXADA", "TARIFA_TRAMOS", "PRECIO_SPOT", "BLOQUE_CAPACIDAD",
                "MONTO_FIJO_PERIODO", "PENALIDAD_CANCELACION", "CAPACIDAD_MAXIMA"):
        uni = codigo(d.get("ADF_UNI"), "ADF_UNI", 10)
        mon = opcion(d.get("ADF_MON"), "ADF_MON", MONEDAS) if tipo != "CAPACIDAD_MAXIMA" else None
        if tipo not in ("MONTO_FIJO_PERIODO", "PENALIDAD_CANCELACION") and uni != rec["datos"]["REC_UNI"]:
            raise ErrorValidacion("UNIDAD_INCONSISTENTE",
                                  f"ADF_UNI {uni} ≠ REC_UNI {rec['datos']['REC_UNI']} del recurso {out['ADF_REC']}")
        out["ADF_UNI"] = uni
        if mon:
            out["ADF_MON"] = mon
    if tipo in ("TARIFA_FIJA", "TARIFA_INDEXADA", "PRECIO_SPOT", "MONTO_FIJO_PERIODO", "PENALIDAD_CANCELACION",
                "CAPACIDAD_MAXIMA", "INDICE", "TIPO_CAMBIO", "PARAMETRO", "FACTOR_ESCENARIO"):
        out["ADF_VAL"] = salida(num(d.get("ADF_VAL"), "ADF_VAL",
                                    minimo=None if tipo == "FACTOR_ESCENARIO" else 0))
    if tipo == "FACTOR_ESCENARIO" and Fraction(str(out["ADF_VAL"])) <= -1:
        raise ErrorValidacion("FUERA_DE_DOMINIO", "shock <= -100%")
    if tipo in ("TARIFA_FIJA", "TARIFA_INDEXADA", "TARIFA_TRAMOS"):
        if d.get("ADF_MIN_CAN") is not None:
            out["ADF_MIN_CAN"] = salida(num(d["ADF_MIN_CAN"], "ADF_MIN_CAN", 0))
            out["ADF_PERIODICIDAD"] = opcion(d.get("ADF_PERIODICIDAD", "MES"), "ADF_PERIODICIDAD", {"MES"})
        if d.get("ADF_MAX_CAN") is not None:
            out["ADF_MAX_CAN"] = salida(num(d["ADF_MAX_CAN"], "ADF_MAX_CAN", 0, permitir_cero=False))
            if out.get("ADF_MIN_CAN") is not None and Fraction(str(out["ADF_MAX_CAN"])) < Fraction(str(out["ADF_MIN_CAN"])):
                raise ErrorValidacion("VIGENCIA_INVALIDA", "ADF_MAX_CAN < ADF_MIN_CAN")
        out["ADF_PRORRATEO"] = opcion(d.get("ADF_PRORRATEO", "NINGUNO"), "ADF_PRORRATEO", {"NINGUNO", "DIAS"})
    if tipo == "TARIFA_INDEXADA":
        out["ADF_INDICE"] = codigo(d.get("ADF_INDICE"), "ADF_INDICE")
        out["ADF_INDICE_BASE"] = periodo(d.get("ADF_INDICE_BASE"), "ADF_INDICE_BASE")
    if tipo == "TARIFA_TRAMOS":
        out["ADF_TRAMOS"] = _validar_tramos(d.get("ADF_TRAMOS"))
    if tipo == "BLOQUE_CAPACIDAD":
        out["ADF_BLQ_CAP"] = salida(num(d.get("ADF_BLQ_CAP"), "ADF_BLQ_CAP", 0, permitir_cero=False))
        out["ADF_BLQ_COSTO"] = salida(num(d.get("ADF_BLQ_COSTO"), "ADF_BLQ_COSTO", 0))
        out["ADF_BLQ_MIN"] = int(num(d.get("ADF_BLQ_MIN", 0), "ADF_BLQ_MIN", 0))
        lib = d.get("ADF_LIBERABLE")
        if not isinstance(lib, bool):
            raise ErrorValidacion("CAMPO_REQUERIDO", "ADF_LIBERABLE booleano explícito (no se infiere)")
        out["ADF_LIBERABLE"] = lib
    if tipo in ("FACTOR_ESCENARIO", "INDICE", "TIPO_CAMBIO"):
        out["ADF_FACTOR"] = codigo(d.get("ADF_FACTOR"), "ADF_FACTOR")
    if tipo in ("FACTOR_ESCENARIO",) or (tipo in ("PRECIO_SPOT", "INDICE", "TIPO_CAMBIO") and d.get("ADF_ESC")):
        out["ADF_ESC"] = codigo(d.get("ADF_ESC"), "ADF_ESC")
    if tipo == "PARAMETRO":
        out["ADF_PAR"] = codigo(d.get("ADF_PAR"), "ADF_PAR")
        out["ADF_PROT"] = bool(d.get("ADF_PROT", False))
    if d.get("ADF_PROB") is not None:
        if not d.get("ADF_PROB_FUENTE"):
            raise ErrorValidacion("PROBABILIDAD_SIN_FUENTE", "ADF_PROB exige ADF_PROB_FUENTE: no se admiten probabilidades ficticias")
        out["ADF_PROB"] = salida(num(d["ADF_PROB"], "ADF_PROB", 0, 1))
        out["ADF_PROB_FUENTE"] = texto(d["ADF_PROB_FUENTE"], "ADF_PROB_FUENTE", 200)
    if clase == "COMPROMISO_DOCUMENTADO" and tipo in TARIFAS_CONTRATO | {"BLOQUE_CAPACIDAD"}:
        _verificar_solape(ctx, emp, cod, out)
    return out


def _cubre(d, ini: date, fin: date) -> bool:
    desde = date.fromisoformat(d["ADF_DESDE"])
    hasta = date.fromisoformat(d["ADF_HASTA"]) if d.get("ADF_HASTA") else None
    return desde <= fin and (hasta is None or hasta >= ini)


def _terminos(d):
    claves = ("ADF_TIPO", "ADF_VAL", "ADF_MON", "ADF_UNI", "ADF_MIN_CAN", "ADF_MAX_CAN", "ADF_TRAMOS",
              "ADF_INDICE", "ADF_BLQ_CAP", "ADF_BLQ_COSTO", "ADF_BLQ_MIN", "ADF_LIBERABLE")
    return {k: d.get(k) for k in claves}


def _verificar_solape(ctx, emp, cod, nuevo):
    grupo = "BLOQUE" if nuevo["ADF_TIPO"] == "BLOQUE_CAPACIDAD" else "TARIFA"
    ini = date.fromisoformat(nuevo["ADF_DESDE"])
    fin = date.fromisoformat(nuevo["ADF_HASTA"]) if nuevo.get("ADF_HASTA") else date(9999, 12, 31)
    for f in ctx.almacen.listar(TABLA_ADF, emp):
        d = f["datos"]
        if f["cod"] == cod or d.get("ADF_CLASE") != "COMPROMISO_DOCUMENTADO" or d.get("ADF_REC") != nuevo.get("ADF_REC"):
            continue
        g = "BLOQUE" if d["ADF_TIPO"] == "BLOQUE_CAPACIDAD" else ("TARIFA" if d["ADF_TIPO"] in TARIFAS_CONTRATO else None)
        if g != grupo or not _cubre(d, ini, fin):
            continue
        if d.get("ADF_PRIOR", 0) == nuevo["ADF_PRIOR"] and _terminos(d) != _terminos(nuevo):
            raise ErrorValidacion("COMPROMISOS_CONTRADICTORIOS",
                                  f"{cod} se solapa con {f['cod']} (misma prioridad {nuevo['ADF_PRIOR']}, términos distintos); "
                                  "declarar prioridad explícita o corregir vigencia", en_conflicto=f["cod"])


def _validar_aex(ctx, emp, cod, d):
    rec = codigo(d.get("AEX_REC"), "AEX_REC")
    r = ctx.almacen.vigente(TABLA_REC, emp, rec)
    if r is None:
        raise ErrorValidacion("RECURSO_INEXISTENTE", f"recurso {rec}")
    factor = codigo(d.get("AEX_FACTOR"), "AEX_FACTOR")
    mec = opcion(d.get("AEX_MECANISMO"), "AEX_MECANISMO", MECANISMOS)
    if factor.startswith("TC_") and r["datos"]["REC_MON"] != _mon_fun(ctx, emp):
        raise ErrorValidacion("DOBLE_FX", f"{rec} se compra en {r['datos']['REC_MON']}: la conversión ya expone a TC; "
                                          "una exposición TC adicional duplicaría el efecto cambiario")
    fec_con = fecha(d.get("AEX_FEC_CON"), "AEX_FEC_CON")
    if fec_con > _hoy(ctx):
        raise ErrorValidacion("FEC_CON_FUTURA", "AEX_FEC_CON posterior al reloj del host")
    desde = fecha(d.get("AEX_DESDE"), "AEX_DESDE")
    hasta = fecha_opt(d.get("AEX_HASTA"), "AEX_HASTA")
    return {"AEX_REC": rec, "AEX_FACTOR": factor, "AEX_MECANISMO": mec,
            "AEX_SENS": salida(num(d.get("AEX_SENS", 1), "AEX_SENS")),
            "AEX_FUENTE": texto(d.get("AEX_FUENTE"), "AEX_FUENTE", 200),
            "AEX_DESDE": desde.isoformat(), "AEX_HASTA": hasta.isoformat() if hasta else None,
            "AEX_FEC_CON": fec_con.isoformat()}


def _mon_fun(ctx_or_alm, emp):
    alm = getattr(ctx_or_alm, "almacen", ctx_or_alm)
    e = alm.vigente(TABLA_EMP, emp, emp)
    if e is None:
        raise ErrorValidacion("EMPRESA_INEXISTENTE", f"empresa {emp}")
    return e["datos"]["EMP_MON_FUN"]


# ---------------------------------------------------------------------------- conocimiento al corte
def conocido_al_corte(alm, tabla, emp, corte: date, campo_fec="ADF_FEC_CON"):
    """Por registro: última versión ACTIVA con FEC_CON <= corte. Devuelve (vigentes, excluidos)."""
    vigentes, excluidos = [], []
    for f in alm.listar(tabla, emp, incluir_anulados=True):
        if f["estado"] == "ANULADO":
            continue  # anulación = corrección de error de registro: nunca fue conocimiento válido
        hist = alm.historial(tabla, emp, f["cod"])
        elegido = None
        for v in reversed(hist):
            if v["estado"] != "ACTIVO":
                continue
            if date.fromisoformat(v["datos"][campo_fec]) <= corte:
                elegido = v
                break
            excluidos.append({"cod": v["cod"], "ver": v["ver"], "fec_con": v["datos"][campo_fec],
                              "motivo": "CONOCIDO_DESPUES_DEL_CORTE"})
        if elegido:
            vigentes.append(elegido)
    return vigentes, excluidos


def _ref(f):
    return {"tabla": f["tabla"], "cod": f["cod"], "ver": f["ver"], "huella": f["huella"],
            "fuente": f["datos"].get("ADF_FUENTE") or f["datos"].get("AEX_FUENTE"),
            "clase_dato": f["clase_dato"]}


def _valor_serie(registros, tipo, factor, p: str, escenario: str | None):
    """Valor de un factor/índice/TC para el periodo: prioriza registro del escenario, luego sin escenario."""
    ini, fin = inicio_periodo(p), fin_periodo(p)
    cands = [f for f in registros if f["datos"]["ADF_TIPO"] == tipo and f["datos"].get("ADF_FACTOR") == factor
             and _cubre(f["datos"], ini, fin)]
    esc = [f for f in cands if escenario and f["datos"].get("ADF_ESC") == escenario]
    gen = [f for f in cands if not f["datos"].get("ADF_ESC")]
    for grupo in (esc, gen):
        if grupo:
            vals = {f["datos"]["ADF_VAL"] for f in grupo}
            if len(vals) > 1:
                top = max(f["datos"]["ADF_PRIOR"] for f in grupo)
                grupo = [f for f in grupo if f["datos"]["ADF_PRIOR"] == top]
                if len({f["datos"]["ADF_VAL"] for f in grupo}) > 1:
                    raise ErrorValidacion("SERIES_CONTRADICTORIAS", f"{tipo} {factor} {p}: valores distintos misma prioridad")
            return Fraction(str(grupo[0]["datos"]["ADF_VAL"])), grupo[0]
    return None, None


def resolver_condicion(alm, emp: str, rec: str, p: str, escenario: str, corte: date, moneda: str | None = None):
    """Condición económica vigente de un recurso en un periodo, escenario y corte."""
    periodo(p)
    r = alm.vigente(TABLA_REC, emp, rec)
    if r is None:
        raise ErrorValidacion("RECURSO_INEXISTENTE", f"recurso {rec} en {emp}")
    mon_fun = _mon_fun(alm, emp)
    moneda = moneda or mon_fun
    uni = r["datos"]["REC_UNI"]
    ini, fin = inicio_periodo(p), fin_periodo(p)
    adf, excl = conocido_al_corte(alm, TABLA_ADF, emp, corte)
    aex, excl2 = conocido_al_corte(alm, TABLA_AEX, emp, corte, "AEX_FEC_CON")
    propios = [f for f in adf if f["datos"].get("ADF_REC") == rec]
    globales = [f for f in adf if not f["datos"].get("ADF_REC")]
    rec_de = {f["cod"]: f["datos"].get("ADF_REC") for f in alm.listar(TABLA_ADF, emp, incluir_anulados=True)}
    rec_aex = {f["cod"]: f["datos"].get("AEX_REC") for f in alm.listar(TABLA_AEX, emp, incluir_anulados=True)}
    excl_propios = [dict(e, tabla=TABLA_ADF) for e in excl if rec_de.get(e["cod"]) in (rec, None)] + \
                   [dict(e, tabla=TABLA_AEX) for e in excl2 if rec_aex.get(e["cod"]) == rec]
    traza, fuentes, adv = [], [], []
    out = {"emp": emp, "rec": rec, "periodo": p, "escenario": escenario, "corte": corte.isoformat(),
           "unidad": uni, "moneda": moneda, "estado": "ESTIMABLE", "regimen": None, "tarifa": None,
           "minimo": None, "max_cubierto": None, "tarifa_excedente": None, "tramos": None, "bloque": None,
           "monto_fijo": None, "penalidades": [], "capacidad_maxima": None, "exposiciones": [],
           "excluidos_por_corte": excl_propios,
           "fuentes": fuentes, "traza": traza, "advertencias": adv, "clase_resultado": None}

    def conv(valor: Fraction, mon_origen: str, ref_txt: str):
        if mon_origen == moneda:
            return valor
        factor = f"TC_{mon_origen}_{moneda}"
        tc, f = _valor_serie(globales, "TIPO_CAMBIO", factor, p, escenario)
        if tc is None:
            inv, f2 = _valor_serie(globales, "TIPO_CAMBIO", f"TC_{moneda}_{mon_origen}", p, escenario)
            if inv is None or inv == 0:
                raise _NoEstimable(f"sin tipo de cambio {factor} conocido al corte para {p}")
            tc, f = 1 / inv, f2
        fuentes.append(_ref(f))
        traza.append(f"conversión única {mon_origen}→{moneda} TC={salida(tc)} ({ref_txt})")
        out.setdefault("conversiones", []).append({"de": mon_origen, "a": moneda, "tc": tc, "concepto": ref_txt})
        return valor * tc

    def exposicion_spot(base: Fraction):
        """Aplica factores de precio del escenario solo a este recurso expuesto."""
        precio = base
        for e in aex:
            d = e["datos"]
            if d["AEX_REC"] != rec or not _cubre({"ADF_DESDE": d["AEX_DESDE"], "ADF_HASTA": d["AEX_HASTA"]}, ini, fin):
                continue
            if d["AEX_MECANISMO"] == "CANTIDAD_MULTIPLICATIVA":
                continue  # afecta demanda (T02/T16), no la tarifa
            shock, fsh = _valor_serie(globales, "FACTOR_ESCENARIO", d["AEX_FACTOR"], p, escenario)
            sens = Fraction(str(d["AEX_SENS"]))
            if shock is None:
                traza.append(f"factor {d['AEX_FACTOR']} sin valor declarado en escenario {escenario}: neutro")
                out["exposiciones"].append({"factor": d["AEX_FACTOR"], "shock": None, "aplicado": False})
                continue
            fuentes.extend([_ref(e), _ref(fsh)])
            if d["AEX_MECANISMO"] == "PRECIO_MULTIPLICATIVO":
                precio = precio * (1 + sens * shock)
            else:
                precio = precio + sens * shock
            out["exposiciones"].append({"factor": d["AEX_FACTOR"], "shock": shock, "sens": sens, "aplicado": True,
                                        "mecanismo": d["AEX_MECANISMO"]})
            traza.append(f"exposición {rec}←{d['AEX_FACTOR']} ({d['AEX_MECANISMO']}, sens {salida(sens)}, "
                         f"shock {salida(shock)}) en {escenario}")
        return precio

    try:
        # Restricciones físicas y penalidades (informativas para T02/T04)
        for f in propios:
            d = f["datos"]
            if not _cubre(d, ini, fin):
                continue
            if d["ADF_TIPO"] == "CAPACIDAD_MAXIMA":
                out["capacidad_maxima"] = Fraction(str(d["ADF_VAL"]))
                fuentes.append(_ref(f))
            elif d["ADF_TIPO"] == "PENALIDAD_CANCELACION":
                out["penalidades"].append({"monto": conv(Fraction(str(d["ADF_VAL"])), d["ADF_MON"], f["cod"]),
                                           "cod": f["cod"], "condicion": d.get("ADF_COND")})
                fuentes.append(_ref(f))
            elif d["ADF_TIPO"] == "MONTO_FIJO_PERIODO":
                out["monto_fijo"] = (out["monto_fijo"] or 0) + conv(Fraction(str(d["ADF_VAL"])), d["ADF_MON"], f["cod"])
                fuentes.append(_ref(f))
                traza.append(f"monto fijo comprometido {f['cod']} {d['ADF_VAL']} {d['ADF_MON']}/periodo")
        # Bloques de capacidad contratada
        blq = [f for f in propios if f["datos"]["ADF_TIPO"] == "BLOQUE_CAPACIDAD" and _cubre(f["datos"], ini, fin)]
        if blq:
            top = max(f["datos"]["ADF_PRIOR"] for f in blq)
            blq = [f for f in blq if f["datos"]["ADF_PRIOR"] == top]
            if len({str(_terminos(f["datos"])) for f in blq}) > 1:
                raise ErrorValidacion("COMPROMISOS_CONTRADICTORIOS", f"bloques contradictorios {rec} {p}")
            d = blq[0]["datos"]
            out["bloque"] = {"capacidad": Fraction(str(d["ADF_BLQ_CAP"])),
                             "costo": conv(Fraction(str(d["ADF_BLQ_COSTO"])), d["ADF_MON"], blq[0]["cod"]),
                             "minimo_bloques": d["ADF_BLQ_MIN"], "liberable": d["ADF_LIBERABLE"], "cod": blq[0]["cod"]}
            fuentes.append(_ref(blq[0]))
            out["regimen"] = "BLOQUE_CONTRATADO"
            traza.append(f"bloque {blq[0]['cod']}: {d['ADF_BLQ_CAP']} {uni}/bloque a {d['ADF_BLQ_COSTO']} {d['ADF_MON']}, "
                         f"mínimo {d['ADF_BLQ_MIN']}, liberable={d['ADF_LIBERABLE']}")
        # Tarifas contratadas
        ctr = [f for f in propios if f["datos"]["ADF_TIPO"] in TARIFAS_CONTRATO and _cubre(f["datos"], ini, fin)]
        cobertura_total = None
        if ctr:
            top = max(f["datos"]["ADF_PRIOR"] for f in ctr)
            sel = [f for f in ctr if f["datos"]["ADF_PRIOR"] == top]
            if len({str(_terminos(f["datos"])) for f in sel}) > 1:
                raise ErrorValidacion("COMPROMISOS_CONTRADICTORIOS",
                                      f"{rec} {p}: contratos {[f['cod'] for f in sel]} con misma prioridad y términos distintos")
            if len(ctr) > len(sel):
                traza.append(f"prioridad explícita {top} desplaza {[f['cod'] for f in ctr if f not in sel]}")
            f = sel[0]
            d = f["datos"]
            desde = date.fromisoformat(d["ADF_DESDE"])
            hasta = date.fromisoformat(d["ADF_HASTA"]) if d.get("ADF_HASTA") else None
            cobertura_total = desde <= ini and (hasta is None or hasta >= fin)
            if not cobertura_total and d.get("ADF_PRORRATEO") != "DIAS":
                raise _NoEstimable(f"vigencia parcial de {f['cod']} en {p} sin regla de prorrateo declarada")
            fuentes.append(_ref(f))
            if d["ADF_TIPO"] == "TARIFA_TRAMOS":
                out["tramos"] = [{"desde": Fraction(str(t["desde"])),
                                  "hasta": None if t["hasta"] is None else Fraction(str(t["hasta"])),
                                  "tarifa": conv(Fraction(str(t["tarifa"])), d["ADF_MON"], f["cod"])} for t in d["ADF_TRAMOS"]]
                out["regimen"] = "CONTRATO_TRAMOS"
                traza.append(f"tarifa por tramos {f['cod']} prima sobre spot")
            else:
                tar = Fraction(str(d["ADF_VAL"]))
                if d["ADF_TIPO"] == "TARIFA_INDEXADA":
                    i_t, fi = _valor_serie(globales, "INDICE", d["ADF_INDICE"], p, escenario)
                    if fi is not None and fi["datos"].get("ADF_ESC"):
                        out["_usa_esc"] = True
                    i_b, fb = _valor_serie(globales, "INDICE", d["ADF_INDICE"], d["ADF_INDICE_BASE"], None)
                    if i_t is None or i_b in (None, 0):
                        raise _NoEstimable(f"índice {d['ADF_INDICE']} sin valor conocido al corte para {p} o base "
                                           f"{d['ADF_INDICE_BASE']}")
                    fuentes.extend([_ref(fi), _ref(fb)])
                    tar = tar * i_t / i_b
                    traza.append(f"reajuste por índice declarado {d['ADF_INDICE']}: {salida(i_t)}/{salida(i_b)}")
                    out["regimen"] = "CONTRATO_INDEXADO"
                else:
                    out["regimen"] = "CONTRATO"
                out["tarifa"] = conv(tar, d["ADF_MON"], f["cod"])
                traza.append(f"tarifa contratada {f['cod']} v{f['ver']} prima sobre spot en su alcance")
            if d.get("ADF_MIN_CAN") is not None:
                out["minimo"] = Fraction(str(d["ADF_MIN_CAN"]))
                if not cobertura_total:
                    dias_cub = (min(hasta or fin, fin) - max(desde, ini)).days + 1
                    out["minimo"] = out["minimo"] * dias_cub / ((fin - ini).days + 1)
                    traza.append(f"mínimo prorrateado por {dias_cub} días de vigencia")
            if d.get("ADF_MAX_CAN") is not None:
                out["max_cubierto"] = Fraction(str(d["ADF_MAX_CAN"]))
            out["contrato"] = {"cod": f["cod"], "ver": f["ver"], "desde": d["ADF_DESDE"], "hasta": d["ADF_HASTA"]}
            for e in aex:
                if e["datos"]["AEX_REC"] == rec and e["datos"]["AEX_MECANISMO"] != "CANTIDAD_MULTIPLICATIVA":
                    out["exposiciones"].append({"factor": e["datos"]["AEX_FACTOR"], "aplicado": False,
                                                "motivo": "NEUTRALIZADA_POR_CONTRATO_EN_SU_ALCANCE"})
            if not cobertura_total:
                dias_cub = (min(hasta or fin, fin) - max(desde, ini)).days + 1
                out["fraccion_cubierta"] = Fraction(dias_cub, (fin - ini).days + 1)
                adv.append("cobertura contractual parcial en el periodo: consumo uniforme supuesto, mínimo prorrateado; "
                           "días fuera de vigencia a spot/escenario")
        # Spot / escenario fuera del alcance contractual
        necesita_spot = (out["tarifa"] is None and out["tramos"] is None and out["bloque"] is None
                         and out["monto_fijo"] is None) or out["max_cubierto"] is not None or cobertura_total is False
        if necesita_spot:
            spot = [f for f in propios if f["datos"]["ADF_TIPO"] == "PRECIO_SPOT" and _cubre(f["datos"], ini, fin)]
            sp_esc = [f for f in spot if f["datos"].get("ADF_ESC") == escenario]
            sp = sp_esc or [f for f in spot if not f["datos"].get("ADF_ESC")]
            if sp_esc:
                out["_usa_esc"] = True
            if not sp:
                if out["tarifa"] is None and out["tramos"] is None and out["bloque"] is None and out["monto_fijo"] is None:
                    raise _NoEstimable(f"sin contrato vigente ni proyección spot respaldada para {rec} en {p}")
                adv.append("sin spot respaldado para cantidad fuera del alcance contractual: excedente NO_ESTIMABLE")
            else:
                if len({f["datos"]["ADF_VAL"] for f in sp}) > 1:
                    top = max(f["datos"]["ADF_PRIOR"] for f in sp)
                    sp = [f for f in sp if f["datos"]["ADF_PRIOR"] == top]
                    if len({f["datos"]["ADF_VAL"] for f in sp}) > 1:
                        raise ErrorValidacion("SERIES_CONTRADICTORIAS", f"spot {rec} {p}")
                base = Fraction(str(sp[0]["datos"]["ADF_VAL"]))
                fuentes.append(_ref(sp[0]))
                precio = conv(exposicion_spot(base), sp[0]["datos"]["ADF_MON"], sp[0]["cod"])
                if out["tarifa"] is None and out["tramos"] is None and out["bloque"] is None and out["monto_fijo"] is None:
                    out["tarifa"] = precio
                    out["regimen"] = "SPOT_ESCENARIO" if any(x.get("aplicado") for x in out["exposiciones"]) else "SPOT_PROYECCION"
                    traza.append(f"sin contrato vigente: spot {salida(base)} {sp[0]['datos']['ADF_MON']} → {salida(precio)} en {escenario}")
                else:
                    out["tarifa_excedente"] = precio
                    traza.append(f"excedente sobre alcance contractual valorado a spot {salida(precio)}")
        usa_esc = any(x.get("aplicado") for x in out["exposiciones"]) or bool(out.get("_usa_esc"))
        if usa_esc:
            out["clase_resultado"] = "ESCENARIO"
        elif out["regimen"] and out["regimen"].startswith(("CONTRATO", "BLOQUE")) and out["tarifa_excedente"] is None:
            out["clase_resultado"] = "COMPROMISO"
        else:
            out["clase_resultado"] = "SUPUESTO"
    except _NoEstimable as e:
        out["estado"] = "NO_ESTIMABLE"
        out["motivo"] = str(e)
        out["regimen"] = None
        out["tarifa"] = None
    # quitar duplicados de fuentes
    vistos, uniq = set(), []
    for x in fuentes:
        k = (x["tabla"], x["cod"], x["ver"])
        if k not in vistos:
            vistos.add(k)
            uniq.append(x)
    out["fuentes"] = uniq
    out.pop("_usa_esc", None)
    return out


class _NoEstimable(Exception):
    pass


def costo_condicion(cond: dict, q) -> dict:
    """Valora una cantidad física con la condición resuelta (contrato, mínimo, tramos, bloques, spot)."""
    q = num(q, "cantidad", 0)
    if cond["estado"] != "ESTIMABLE":
        return {"estado": "NO_ESTIMABLE", "motivo": cond.get("motivo"), "costo": None}
    det, total = [], Fraction(0)
    if cond.get("monto_fijo") is not None:
        total += cond["monto_fijo"]
        det.append({"concepto": "monto_fijo", "monto": cond["monto_fijo"]})
    if cond.get("bloque"):
        b = cond["bloque"]
        n = max(b["minimo_bloques"], ceil_frac(q / b["capacidad"]) if q > 0 else 0)
        m = n * b["costo"]
        total += m
        det.append({"concepto": "bloques", "bloques": n, "capacidad_contratada": n * b["capacidad"], "monto": m,
                    "holgura": n * b["capacidad"] - q})
    elif cond.get("tramos"):
        rest, m = q, Fraction(0)
        for t in cond["tramos"]:
            ancho = None if t["hasta"] is None else t["hasta"] - t["desde"]
            usa = rest if ancho is None else min(rest, ancho)
            if usa > 0:
                m += usa * t["tarifa"]
                det.append({"concepto": "tramo", "desde": t["desde"], "cantidad": usa, "tarifa": t["tarifa"],
                            "monto": usa * t["tarifa"]})
            rest -= usa
        total += m
    elif cond.get("tarifa") is not None:
        cubierto = q if cond.get("fraccion_cubierta") is None else q * cond["fraccion_cubierta"]
        cubierto = cubierto if cond.get("max_cubierto") is None else min(cubierto, cond["max_cubierto"])
        facturable = cubierto if cond.get("minimo") is None else max(cubierto, cond["minimo"])
        m = facturable * cond["tarifa"]
        total += m
        det.append({"concepto": "tarifa", "consumo": cubierto, "facturable": facturable, "tarifa": cond["tarifa"],
                    "monto": m, "minimo_no_consumido": facturable - cubierto})
        exced = q - cubierto
        if exced > 0:
            if cond.get("tarifa_excedente") is None:
                return {"estado": "NO_ESTIMABLE", "motivo": "excedente sobre alcance contractual sin spot", "costo": None}
            total += exced * cond["tarifa_excedente"]
            det.append({"concepto": "excedente_spot", "cantidad": exced, "tarifa": cond["tarifa_excedente"],
                        "monto": exced * cond["tarifa_excedente"]})
    if cond.get("capacidad_maxima") is not None and q > cond["capacidad_maxima"]:
        return {"estado": "INFACTIBLE", "motivo": f"cantidad {salida(q)} > capacidad máxima {salida(cond['capacidad_maxima'])}",
                "costo": None}
    return {"estado": "ESTIMABLE", "costo": total, "detalle": det}


def _corte(ctx):
    c = ctx.body.get("corte") if ctx.body else None
    return fecha(c or ctx.q("corte"), "corte")


# ---------------------------------------------------------------------------- rutas
def r_empresa(ctx):
    return crud_guardar(ctx, TABLA_EMP, _validar_empresa, "AMB_EDITAR", "CONFIGURACION")


def r_recurso(ctx):
    return crud_guardar(ctx, TABLA_REC, _validar_recurso, "AMB_EDITAR", "CONFIGURACION")


def r_dato(ctx):
    return crud_guardar(ctx, TABLA_ADF, _validar_adf, "AMB_EDITAR")


def r_exposicion(ctx):
    return crud_guardar(ctx, TABLA_AEX, _validar_aex, "AMB_EDITAR")


def r_anular(ctx):
    return crud_anular(ctx, {TABLA_ADF, TABLA_AEX, TABLA_REC}, "AMB_EDITAR")


def r_revertir(ctx):
    return crud_revertir(ctx, {TABLA_ADF, TABLA_AEX, TABLA_REC}, "AMB_EDITAR")


def r_listar(ctx):
    tabla = ctx.q("tabla", TABLA_ADF)
    if tabla not in (TABLA_ADF, TABLA_AEX, TABLA_REC, TABLA_EMP):
        raise ErrorValidacion("TABLA_NO_PERMITIDA", tabla)
    clase = ctx.q("clase")
    return crud_listar(ctx, tabla, (lambda f: f["datos"].get("ADF_CLASE") == clase) if clase else None)


def resolver_horizonte(alm, emp, recursos, periodos, escenario, corte, moneda=None):
    filas, huecos = [], []
    for rec in recursos:
        for p in periodos:
            c = resolver_condicion(alm, emp, rec, p, escenario, corte, moneda)
            filas.append(c)
            if c["estado"] != "ESTIMABLE":
                huecos.append({"rec": rec, "periodo": p, "motivo": c.get("motivo")})
    return filas, huecos


def r_resolver(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("LEER", emp)
    b = ctx.body
    corte = _corte(ctx)
    escenario = codigo(b.get("escenario", "BASE"), "escenario")
    recursos = b.get("recursos")
    if not isinstance(recursos, list) or not recursos:
        raise ErrorValidacion("RECURSOS_REQUERIDOS", "recursos: lista no vacía")
    periodos = b.get("periodos") or rango_periodos(periodo(b.get("desde"), "desde"), periodo(b.get("hasta"), "hasta"))
    filas, huecos = resolver_horizonte(ctx.almacen, emp, recursos, periodos, escenario, corte, b.get("moneda"))
    contenido = a_json({"emp": emp, "corte": corte.isoformat(), "escenario": escenario, "condiciones": filas,
                        "huecos": huecos})
    h = ctx.almacen.sellar("AMB_CONDICIONES", emp, contenido, actor.cod)
    return dict(contenido, sello=h)


def r_valorar(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    b = ctx.body
    corte = _corte(ctx)
    escenario = codigo(b.get("escenario", "BASE"), "escenario")
    out, total, no_est = [], Fraction(0), []
    for i, it in enumerate(b.get("items") or []):
        c = resolver_condicion(ctx.almacen, emp, codigo(it.get("rec"), f"items[{i}].rec"), periodo(it.get("periodo")),
                               escenario, corte, b.get("moneda"))
        v = costo_condicion(c, it.get("q"))
        out.append({"rec": c["rec"], "periodo": c["periodo"], "q": it.get("q"), "regimen": c["regimen"],
                    "tarifa": c["tarifa"], "estado": v["estado"], "costo": v.get("costo"), "detalle": v.get("detalle"),
                    "motivo": v.get("motivo") or c.get("motivo"), "fuentes": c["fuentes"], "traza": c["traza"]})
        if v["estado"] == "ESTIMABLE":
            total += v["costo"]
        else:
            no_est.append(c["rec"])
    return {"corte": corte.isoformat(), "escenario": escenario, "items": out,
            "total": None if no_est else total, "estado": "NO_ESTIMABLE" if no_est else "ESTIMABLE",
            "no_estimables": no_est}


def r_mapeo(ctx):
    return MAPEO_DBD


RUTAS = [
    Ruta("POST", "/api/superior/ambiente/empresa", r_empresa, "AMB_EDITAR", "Alta/edición EMPRESA (espejo DBD)"),
    Ruta("POST", "/api/superior/ambiente/recurso", r_recurso, "AMB_EDITAR", "Alta/edición RECURSO (espejo DBD)"),
    Ruta("POST", "/api/superior/ambiente/dato", r_dato, "AMB_EDITAR", "Alta/versión de dato futuro (5 clases)"),
    Ruta("POST", "/api/superior/ambiente/exposicion", r_exposicion, "AMB_EDITAR", "Exposición factor→recurso"),
    Ruta("POST", "/api/superior/ambiente/anular", r_anular, "AMB_EDITAR", "Anular (nueva versión, con motivo)"),
    Ruta("POST", "/api/superior/ambiente/revertir", r_revertir, "AMB_EDITAR", "Revertir a versión previa"),
    Ruta("GET", "/api/superior/ambiente/datos", r_listar, "LEER", "Consultar registros vigentes"),
    Ruta("POST", "/api/superior/ambiente/resolver", r_resolver, "LEER", "Condición por recurso×periodo×escenario×corte (sellada)"),
    Ruta("POST", "/api/superior/ambiente/valorar", r_valorar, "LEER", "Valorar cantidades con condiciones resueltas"),
    Ruta("GET", "/api/superior/ambiente/mapeo_dbd", r_mapeo, "LEER", "Inventario DBD reutilizado y extensión"),
]

PANEL = {
    "id": "ambiente", "orden": "01", "titulo": "Ambiente, compromisos y vigencias",
    "descripcion": "Registre contratos, precios spot, escenarios y exposiciones; resuelva la tarifa aplicable por fecha y corte.",
    "acciones": [
        {"titulo": "Resolver condiciones", "metodo": "POST", "ruta": "/api/superior/ambiente/resolver",
         "ejemplo": {"emp": "SYN-METAL", "corte": "2026-01-01", "escenario": "SHOCK", "recursos": ["SOLDADOR"],
                     "desde": "2026-02", "hasta": "2026-03"}},
        {"titulo": "Valorar cantidades", "metodo": "POST", "ruta": "/api/superior/ambiente/valorar",
         "ejemplo": {"emp": "SYN-METAL", "corte": "2026-01-01", "escenario": "SHOCK",
                     "items": [{"rec": "SOLDADOR", "periodo": "2026-02", "q": 350}]}},
        {"titulo": "Registrar dato futuro", "metodo": "POST", "ruta": "/api/superior/ambiente/dato",
         "ejemplo": {"emp": "SYN-METAL", "cod": "CT-NUEVO", "motivo": "alta", "datos": {
             "ADF_CLASE": "COMPROMISO_DOCUMENTADO", "ADF_TIPO": "TARIFA_FIJA", "ADF_REC": "SOLDADOR", "ADF_UNI": "h",
             "ADF_MON": "PEN", "ADF_VAL": 20, "ADF_DESDE": "2026-01-01", "ADF_HASTA": "2026-02-28",
             "ADF_FEC_CON": "2025-11-15", "ADF_FUENTE": "SUPUESTO: contrato de ensayo"}}},
        {"titulo": "Consultar registros", "metodo": "GET", "ruta": "/api/superior/ambiente/datos?emp=SYN-METAL"},
    ],
}

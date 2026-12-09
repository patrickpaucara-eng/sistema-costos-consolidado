"""P1 local: cantidades capturadas en REC_UNI; no convierte ni acredita factores externos."""
from decimal import Decimal, InvalidOperation

FIELD = "P1_UNIDAD"
VERSION = "P1-REC-UNI-1"

def filas(tables, name):
    tab = tables.get(name, {"h": [], "r": []})
    return [dict(zip(tab["h"], r)) for r in tab["r"]]

def numero(v, campo):
    if isinstance(v, bool) or v is None or not str(v).strip():
        raise ValueError(f"P1: {campo} ausente/inválido.")
    try:
        q = Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise ValueError(f"P1: {campo} inválido.") from None
    if not q.is_finite():
        raise ValueError(f"P1: {campo} no finito.")
    return q

def clave(v):
    # Identificadores numéricos de evento/línea escritos por Excel (1 y 1.0).
    if isinstance(v, bool) or v is None or str(v).strip() == "":
        raise ValueError("P1: identidad ausente.")
    try:
        n = Decimal(str(v))
        if n.is_finite() and n == n.to_integral_value():
            return str(int(n))
    except (InvalidOperation, ValueError):
        pass
    return str(v)

def recurso(recs, rec, emp):
    rr = [r for r in recs if r.get("REC_COD") == rec and r.get("REC_EMP") == emp]
    if len(rr) != 1:
        raise ValueError("P1: recurso no existe de forma única en la empresa.")
    uni = rr[0].get("REC_UNI")
    if not isinstance(uni, str) or not uni.strip() or uni.strip() != uni:
        raise ValueError("P1: REC_UNI ausente o inválida en el catálogo.")
    return uni

def preparar(tables, company, header, lines):
    """La declaración es un dato de captura, no una autorización del cliente.
    El catálogo del libro gestionado resuelve la única unidad admitida.
    Legacy explícitamente no acreditado; modo estricto opt-in de empresa.
    """
    recs = filas(tables, "RECURSO")
    # Política de captura configurada en el libro; nunca en el body.
    policies = [r for r in filas(tables, "PARAMETRO")
                if r.get("PAR_COD") == "P1_CAPTURA_REC_UNI"
                and r.get("PAR_EMP") == company]
    if len(policies) > 1 or (policies and policies[0].get("PAR_VAL") != "EXPLICITA"):
        raise ValueError("P1: política de captura local ambigua.")
    if lines and FIELD in header:
        raise ValueError("P1: declare la unidad de cada línea.")
    entradas = lines or [header]
    explicit = bool(policies) or any(FIELD in item for item in entradas)
    limpio_h = dict(header)
    limpio_l = [dict(item) for item in lines]
    expected = []
    for i, item in enumerate(entradas, 1):
        rec = item.get("REC")
        uni = recurso(recs, rec, company)
        q = numero(item.get("CANT"), "CANT")
        if q <= 0:
            raise ValueError("P1: el consumo T15 requiere cantidad positiva.")
        if explicit and item.get(FIELD) != uni:
            raise ValueError(f"P1: declare {FIELD} = {uni} para {rec}; sin conversión automática.")
        expected.append({"linea": i, "recurso": rec, "unidad": uni, "cantidad": str(q)})
    if lines:
        for item in limpio_l:
            item.pop(FIELD, None)
    else:
        limpio_h.pop(FIELD, None)
    return limpio_h, limpio_l, expected, explicit

def verificar_evento(before, after, company, user, header, expected):
    """El motor real debe producir exactamente un evento y sus líneas.
    Antes de persistir, coteja cantidades e identidad contra lo declarado.
    """
    anteriores = {clave(r["EVE_NUM"]) for r in filas(before, "EVENTO")}
    nuevos = [r for r in filas(after, "EVENTO") if clave(r["EVE_NUM"]) not in anteriores]
    if len(nuevos) != 1:
        raise ValueError("P1: el motor no produjo un único evento.")
    e = nuevos[0]
    eid = clave(e["EVE_NUM"])
    if (e.get("EVE_TRX") != "T15" or e.get("EVE_EMP") != company
            or e.get("EVE_USR") != user or not e.get("EVE_PER") or not e.get("EVE_OBJ")
            or e.get("EVE_OBJ") != header.get("OBJ") or e.get("EVE_ALM") != header.get("ALM")):
        raise ValueError("P1: identidad del evento generado no coincide.")
    ls = [r for r in filas(after, "LINEA") if clave(r["LIN_EVE"]) == eid]
    if len(ls) != len(expected):
        raise ValueError("P1: cantidad de líneas generadas incompatible.")
    for x in expected:
        found = [r for r in ls if clave(r["LIN_NUM"]) == str(x["linea"])]
        if len(found) != 1:
            raise ValueError("P1: número de línea generado incompatible.")
        l = found[0]
        if l.get("LIN_REC") != x["recurso"] or numero(l.get("LIN_CAN"), "LIN_CAN") != numero(x["cantidad"], "CANT"):
            raise ValueError("P1: el motor modificó recurso/cantidad declarados.")
        validar_cantidad(l)
    validar_movimientos(filas(after, "RECURSO"), [e], ls, filas(after, "KARDEX"), permitir_ausente=True)
    return {"version": VERSION, "empresa": company, "periodo": str(e["EVE_PER"]),
            "evento": eid, "usuario": user, "lineas": expected}

def validar_cantidad(l):
    q = numero(l.get("LIN_CAN"), "LIN_CAN")
    x = numero(l.get("LIN_EXC"), "LIN_EXC") if l.get("LIN_EXC") not in (None, "") else Decimal(0)
    if q < 0 or x < 0 or x > q:
        raise ValueError("P1: cantidad/exceso incompatible.")
    if q == 0 and l.get("LIN_MTO") not in (None, "") and numero(l["LIN_MTO"], "LIN_MTO") != 0:
        raise ValueError("P1: consumo cero con importe.")
    return q

def validar_movimientos(recs, events, lines, kardex, *, permitir_ausente=False):
    """Solo T15 ordinaria: no aplica a compras, devoluciones ni ajustes de valor."""
    es = {clave(e["EVE_NUM"]): e for e in events if e.get("EVE_TRX") == "T15"}
    ks = {}
    for k in kardex:
        if k.get("KDX_EVE") is None or clave(k["KDX_EVE"]) not in es:
            continue
        ks.setdefault((clave(k["KDX_EVE"]), clave(k["KDX_LIN"])), []).append(k)
    seen = set()
    for l in lines:
        eid = clave(l["LIN_EVE"])
        if eid not in es:
            continue
        e = es[eid]
        key = (eid, clave(l["LIN_NUM"]))
        if key in seen:
            raise ValueError("P1: línea de consumo duplicada.")
        seen.add(key)
        recurso(recs, l.get("LIN_REC"), e.get("EVE_EMP"))
        q = validar_cantidad(l)
        movements = ks.get(key, [])
        if not movements and permitir_ausente:
            continue
        if len(movements) != 1:
            raise ValueError("P1: requiere exactamente un movimiento ordinario por línea.")
        k = movements[0]
        if (k.get("KDX_REC") != l.get("LIN_REC") or k.get("KDX_PER") != e.get("EVE_PER")
                or k.get("KDX_TRX") != "T15" or not k.get("KDX_ALM")
                or (e.get("EVE_ALM") and k.get("KDX_ALM") != e["EVE_ALM"])
                or numero(k.get("KDX_CAN"), "KDX_CAN") != -q):
            raise ValueError("P1: Kardex no coincide con consumo, recurso, periodo o almacén.")
    if set(ks) - seen:
        raise ValueError("P1: Kardex T15 sin línea vinculada.")

def auditar_traza(trace, command, company):
    """Verifica forma y correspondencia con la declaración guardada; no autentica hechos externos."""
    if not isinstance(trace, dict) or set(trace) != {"version","empresa","periodo","evento","usuario","lineas"}:
        return False
    try:
        if (trace["version"] != VERSION or trace["empresa"] != company
                or trace["usuario"] != command["user"] or not trace["evento"]
                or not isinstance(trace["periodo"], str) or not trace["periodo"]):
            return False
        items = command["lines"] or [command["header"]]
        if not isinstance(trace["lineas"], list) or len(items) != len(trace["lineas"]):
            return False
        for i, (item, row) in enumerate(zip(items, trace["lineas"]), 1):
            if (set(row) != {"linea","recurso","unidad","cantidad"} or row["linea"] != i
                    or row["recurso"] != item["REC"] or row["unidad"] != item[FIELD]
                    or numero(row["cantidad"], "cantidad") != numero(item["CANT"], "CANT")):
                return False
        return True
    except (ValueError, KeyError, TypeError):
        return False


def validar_recibos(recs, events, lines, recibos):
    """Revalida una declaración explícita persistida antes de reconstruir Kardex.
    Los recibos legacy sin declaración no se elevan a captura acreditada.
    """
    import json
    from hashlib import sha256
    es = {clave(e["EVE_NUM"]): e for e in events if e.get("EVE_TRX") == "T15"}
    vistos = set()
    for r in recibos:
        try:
            cmd = json.loads(r.get("command") or "{}")
            resp = json.loads(r.get("response") or "{}")
        except (TypeError, ValueError):
            # No interpretar recibos antiguos ajenos al método. La auditoría general los detecta.
            continue
        if not isinstance(cmd, dict) or cmd.get("transaction") != "T15":
            continue
        items = cmd.get("lines") or [cmd.get("header", {})]
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise ValueError("P1: recibo T15 inválido.")
        explicit = any(FIELD in x for x in items)
        trace = resp.get("p1_captura") if isinstance(resp, dict) else None
        if not explicit and trace is None:
            continue
        if (r.get("digest") != sha256(r["command"].encode("utf-8")).hexdigest()
                or not isinstance(resp, dict) or resp.get("request_id") != r.get("request_id")):
            raise ValueError("P1: huella/identidad de recibo no coincide.")
        if resp.get("result") == "ERROR" and r.get("status") == 422 and trace is None:
            continue
        if not isinstance(trace, dict) or resp.get("result") != "OK" or r.get("status") != 200:
            raise ValueError("P1: falta traza de captura explícita.")
        eid = clave(trace.get("evento"))
        e = es.get(eid)
        if (not e or eid in vistos or not auditar_traza(trace, cmd, e.get("EVE_EMP"))
                or trace.get("periodo") != str(e.get("EVE_PER"))
                or trace.get("usuario") != e.get("EVE_USR")):
            raise ValueError("P1: traza fuera de ámbito o duplicada.")
        vistos.add(eid)
        ls = [l for l in lines if clave(l["LIN_EVE"]) == eid]
        if len(ls) != len(trace["lineas"]):
            raise ValueError("P1: traza y líneas persistidas difieren.")
        for x in trace["lineas"]:
            matches = [l for l in ls if clave(l["LIN_NUM"]) == str(x["linea"])]
            if len(matches) != 1:
                raise ValueError("P1: identidad de línea persistida distinta.")
            l = matches[0]
            if (l.get("LIN_REC") != x["recurso"]
                    or recurso(recs, x["recurso"], e.get("EVE_EMP")) != x["unidad"]
                    or numero(l["LIN_CAN"], "LIN_CAN") != numero(x["cantidad"], "cantidad")):
                raise ValueError("P1: cantidad, recurso o unidad de captura cambiaron.")

# Contrato físico recuperado de DT16.2 v1: las cantidades de estas tablas
# ya están declaradas en REC_UNI. No hay columna ni autoridad de conversión.
LINEA = frozenset("LIN_EVE LIN_NUM LIN_REC LIN_CAN LIN_CU_DOC LIN_IMP LIN_CU LIN_MTO LIN_EXC LIN_MTO_GAS LIN_LOTE LIN_ORI".split())
KARDEX = frozenset("KDX_EVE KDX_LIN KDX_ALM KDX_PER KDX_FEC KDX_TRX KDX_TOPE KDX_CPB KDX_REC KDX_CAN KDX_VAL KDX_SCAN KDX_SVAL".split())

def _extra(fila, columnas, lugar):
    extras = [str(k) for k, v in fila.items()
              if k not in columnas and k != "_fila_excel" and v not in (None, "")]
    if extras:
        raise ValueError(f"P1: {lugar}: campos fuera del DBD {', '.join(extras)}; no hay conversión autorizada. Use REC_UNI.")

def validar_importacion(recs, events, lines, kardex, reglas, periodos, *, exigir_kardex=False):
    """Frontera P1 CONSUMO de T14/T15 ordinarias, no convierte ni cambia filas.
    La regla vigente es la misma selección temporal del reparto por origen.
    No confundir AJV/AJV_IND, devoluciones ni ajustes T14.2 con consumos.
    """
    candidatos = {(r.get("RRE_EMP"), r.get("RRE_ORIGEN"))
                  for r in reglas if r.get("RRE_ETAPA") == "P1" and r.get("RRE_CRIT") == "CONSUMO"}
    if not candidatos:
        return
    periodos_por_clave = {(p.get("PER_EMP"), p.get("PER_COD")): p for p in periodos}
    por_recurso = {}
    for r in reglas:
        if r.get("RRE_ETAPA") == "P1":
            por_recurso.setdefault((r.get("RRE_EMP"), r.get("RRE_ORIGEN")), []).append(r)
    es = {clave(e["EVE_NUM"]): e for e in events if e.get("EVE_TRX") in ("T14", "T15")}
    def vigente(e, rec):
        k = (e.get("EVE_EMP"), rec)
        if k not in candidatos:
            return False
        p = periodos_por_clave.get((e.get("EVE_EMP"), e.get("EVE_PER")))
        if p is None:
            raise ValueError("P1: período del recurso sin identidad.")
        try:
            inicio = int(p["PER_INI"])
            activas = [(int(r.get("RRE_DESDE") or 0), r.get("RRE_CRIT"))
                       for r in por_recurso[k] if int(r.get("RRE_DESDE") or 0) <= inicio]
        except (KeyError, ValueError, TypeError, OverflowError):
            raise ValueError("P1: vigencia del recurso inválida.") from None
        if not activas:
            return False
        fecha = max(d for d, _ in activas)
        criterios = {c for d, c in activas if d == fecha}
        if len(criterios) != 1:
            raise ValueError("P1: regla vigente ambigua.")
        return criterios == {"CONSUMO"}
    consumos = {}
    for l in lines:
        e = es.get(clave(l["LIN_EVE"]))
        if e is None or not vigente(e, l.get("LIN_REC")):
            continue
        key = (clave(l["LIN_EVE"]), clave(l["LIN_NUM"]))
        if key in consumos:
            raise ValueError("P1: línea de importación duplicada.")
        _extra(l, LINEA, f"LINEA {key}")
        recurso(recs, l.get("LIN_REC"), e.get("EVE_EMP"))
        q = validar_cantidad(l)
        consumos[key] = (e, l, q)
    movimientos = {}
    for k in kardex:
        if k.get("KDX_TRX") not in ("T14", "T15"):
            continue
        e = es.get(clave(k["KDX_EVE"]))
        if e is None:
            continue
        key = (clave(k["KDX_EVE"]), clave(k["KDX_LIN"]))
        if key not in consumos and not vigente(e, k.get("KDX_REC")):
            continue
        _extra(k, KARDEX, f"KARDEX {key}")
        if key not in consumos:
            raise ValueError("P1: Kardex ordinario sin línea vinculada.")
        ev, l, q = consumos[key]
        if (k.get("KDX_REC") != l.get("LIN_REC") or k.get("KDX_PER") != ev.get("EVE_PER")
                or k.get("KDX_TRX") != ev.get("EVE_TRX") or not k.get("KDX_ALM")
                or (ev.get("EVE_ALM") and k.get("KDX_ALM") != ev["EVE_ALM"])):
            raise ValueError("P1: identidad del Kardex ordinario incompatible.")
        cant = numero(k.get("KDX_CAN"), "KDX_CAN")
        if (ev["EVE_TRX"] == "T14" and cant < 0) or (ev["EVE_TRX"] == "T15" and cant > 0):
            raise ValueError("P1: signo de cantidad del Kardex incompatible.")
        movimientos.setdefault(key, []).append(cant)
    for key, (e, l, q) in consumos.items():
        ks = movimientos.get(key, [])
        if not ks and not exigir_kardex:
            continue
        esperado = q if e["EVE_TRX"] == "T14" else -q
        if not ks or sum(ks, Decimal(0)) != esperado:
            raise ValueError("P1: cantidad de Kardex no coincide con la línea normalizada.")

def validar_libro_alg01(libro):
    """Rechazo antes de valoración directa; exige Kardex preparado de P1."""
    from openpyxl import load_workbook
    from .flujo import _tabla
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        datos = [_tabla(wb, n)[1] for n in
                 ("RECURSO", "EVENTO", "LINEA", "KARDEX", "REGLA_REPARTO", "PERIODO")]
    finally:
        wb.close()
    validar_importacion(*datos, exigir_kardex=True)

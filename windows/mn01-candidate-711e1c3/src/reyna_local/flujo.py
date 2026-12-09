"""Flujo único: el mismo libro DBD se OPERA (transacciones del motor operativo: T14 compra, T15 consumo…) y se COSTEA.
El motor operativo registra EVENTO/LINEA y actualiza EXISTENCIA; el kardex es DERIVADO de esos eventos (MCD: el kardex no se
digita, sale de los hechos) según TRX_KARDEX (factor de cantidad y de valor por transacción). Aquí se derivan las filas de
kardex que faltan para que el costeo (ALG-01, P1) vea cada movimiento. No modifica el libro: trabaja sobre una copia."""
import hashlib, json, shutil, tempfile
from pathlib import Path

from openpyxl import load_workbook

RECIBOS = "_ReynaRecibos"
_cache = {}


def _tabla(wb, n):
    if n not in wb.sheetnames: return [], []
    filas = list(wb[n].iter_rows(values_only=True))
    if not filas: return [], []
    cab = list(filas[0]); return cab, [dict(zip(cab, f)) for f in filas[1:] if f and any(v not in (None, "") for v in f)]


def _num(v):
    try: return float(v)
    except (TypeError, ValueError): return None


class LineaSinValor(ValueError):
    """Una línea cuyo valor no se puede determinar (o es contradictorio): se rechaza, nunca vale 0 en silencio."""


def _ent(v):
    return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)


def valor_linea(linea, mto="LIN_MTO", can="LIN_CAN", cu="LIN_CU_DOC", eve="LIN_EVE", num="LIN_NUM", decimal=False, tc=1.0, contraste=True):
    """Regla ÚNICA del valor de una línea (C38-2): LIN_MTO si es número; si no, LIN_CAN × LIN_CU_DOC; si faltan los dos,
    rechazo. Si existen monto y producto y difieren en más de 0.01, rechazo (dato contradictorio): nunca se elige uno.
    Los nombres de columna se pueden cambiar (el reparto lee conceptos). decimal=True devuelve Decimal exacto.
    LIN_CU_DOC está en la moneda del documento y LIN_MTO en la funcional: tc = EVENTO.EVE_TC. Quien no conoce el tipo de
    cambio (reparto) pasa contraste=False: usa el monto funcional y no compara monedas distintas."""
    from decimal import Decimal
    m, q, c = _num(linea.get(mto)), _num(linea.get(can)), _num(linea.get(cu))
    donde = f"LINEA evento {_ent(linea.get(eve))} número {_ent(linea.get(num))}"
    tc = _num(tc) or 1.0
    if contraste and m is not None and q is not None and c is not None and abs(q * c * tc - m) > 0.01:
        raise LineaSinValor(f"{donde}: el monto ({m:,.2f}) no coincide con cantidad × costo unitario × tipo de cambio ({q:g} × {c:g} × {tc:g} = {q * c * tc:,.2f}); "
                            "dato contradictorio, corrija uno de los dos")
    if m is not None:
        return Decimal(str(linea.get(mto)).strip()) if decimal else m
    if q is not None and c is not None:
        return Decimal(str(linea.get(can)).strip()) * Decimal(str(linea.get(cu)).strip()) * Decimal(repr(tc)) if decimal else q * c * tc
    raise LineaSinValor(f"{donde}: falta monto o costo unitario (LIN_MTO, o LIN_CAN y LIN_CU_DOC)")


def faltantes(libro):
    """Filas de KARDEX que corresponden a líneas de transacciones con efecto en almacén y aún no están en el kardex."""
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        _, trk = _tabla(wb, "TRX_KARDEX"); _, eve = _tabla(wb, "EVENTO"); _, lin = _tabla(wb, "LINEA"); _, kdx = _tabla(wb, "KARDEX")
        _, rec = _tabla(wb, "RECURSO"); _, tre = _tabla(wb, "TIPO_RECURSO"); _, exi = _tabla(wb, "EXISTENCIA"); _, rcb = _tabla(wb, RECIBOS)
        _, reglas = _tabla(wb, "REGLA_REPARTO"); _, periodos = _tabla(wb, "PERIODO")
    finally:
        wb.close()
    from .p1_captura import validar_movimientos, validar_recibos, validar_importacion
    try:
        validar_importacion(rec, eve, lin, kdx, reglas, periodos)
        validar_recibos(rec, eve, lin, rcb)
        validar_movimientos(rec, eve, lin, kdx, permitir_ausente=True)
    except ValueError as exc:
        raise LineaSinValor(str(exc)) from None
    inv_tipo = {t["TRE_COD"] for t in tre if str(t.get("TRE_INV") or "").upper() == "S"}
    inventariable = {r["REC_COD"] for r in rec if r.get("REC_TRE") in inv_tipo}
    efectos = {}
    for t in trk:
        efectos.setdefault(str(t["TKX_TRX"]), []).append(t)
    ya = {(int(_num(k["KDX_EVE"]) or 0), int(_num(k["KDX_LIN"]) or 0)) for k in kdx if _num(k.get("KDX_EVE")) is not None}
    almacen_de = {}                                      # almacén habitual de cada recurso (kardex y existencias)
    for k in kdx: almacen_de.setdefault(k.get("KDX_REC"), k.get("KDX_ALM"))
    for e in exi: almacen_de.setdefault(e.get("EXI_REC"), e.get("EXI_ALM"))
    cabeceras = {}                                       # la trama original de cada operación (trae ALM, ALM2…)
    for r in rcb:
        try:
            cmd = json.loads(r.get("command") or "{}"); resp = json.loads(r.get("response") or "{}")
            n = resp.get("event") or resp.get("evento") or resp.get("EVE_NUM")
            if n is not None: cabeceras[int(float(n))] = cmd.get("header", {})
        except (TypeError, ValueError):
            continue
    ev = {int(_num(e["EVE_NUM"])): e for e in eve if _num(e.get("EVE_NUM")) is not None}
    nuevas, sin_valor = [], []
    for l in lin:
        ne, nl = int(_num(l.get("LIN_EVE")) or 0), int(_num(l.get("LIN_NUM")) or 0)
        e = ev.get(ne)
        if not e or (ne, nl) in ya or l.get("LIN_REC") not in inventariable: continue
        for t in efectos.get(str(e.get("EVE_TRX")), []):
            fc = _num(t.get("TKX_FC")) or 0
            if fc == 0: continue
            alm = cabeceras.get(ne, {}).get(t.get("TKX_ALM")) or (
                e.get("EVE_ALM") if str(e.get("EVE_TRX")) == "T15" else None
            ) or almacen_de.get(l["LIN_REC"])
            can = fc * (_num(l.get("LIN_CAN")) or 0)
            val = None                                   # las entradas llevan su valor; las salidas se valúan (ALG-01)
            if can > 0:                                  # C38-3: una compra sin valor no entra al kardex a 0: se rechaza
                try: val = round(valor_linea(l, tc=e.get("EVE_TC")), 2)
                except LineaSinValor as ex: sin_valor.append(f"Hoja LINEA: entrada al almacén de {l['LIN_REC']}, {ex}"); continue
            nuevas.append(dict(KDX_EVE=ne, KDX_LIN=nl, KDX_ALM=alm, KDX_PER=e.get("EVE_PER"), KDX_FEC=e.get("EVE_FEC"),
                               KDX_TRX=e.get("EVE_TRX"), KDX_CPB=e.get("EVE_CPB") or f"{e.get('EVE_TRX')}-{ne}", KDX_REC=l["LIN_REC"],
                               KDX_CAN=can, KDX_VAL=val))
    if sin_valor: raise LineaSinValor("; ".join(sin_valor))
    try:
        validar_importacion(rec, eve, lin, kdx + nuevas, reglas, periodos, exigir_kardex=True)
        validar_movimientos(rec, eve, lin, kdx + nuevas)
    except ValueError as exc:
        raise LineaSinValor(str(exc)) from None
    return nuevas


def ajustes_compra(libro, sintesis="REAL"):
    """Costo de adquisición completo (D-11, punto 5). Devuelve (filas de ajuste de valor para el kardex, ajustes a gasto,
    centros de compras a excluir del reparto en esta síntesis).
    - FLETE del documento: líneas de recursos capitalizables (TIPO_RECURSO.TRE_ELE = CAP) en el mismo evento de compra se
      prorratean por valor entre sus líneas de inventario (ambas síntesis: costo directamente atribuible, NIC 2 §11).
    - T14.2 ajuste tardío (flete u otro costo que llega después): se prorratea por valor entre las líneas de inventario del
      evento de origen (LINEA.LIN_ORI); la parte del lote que sigue en existencia aumenta su valor en la fecha del ajuste; la
      parte ya consumida no reabre meses cerrados: va a gasto del periodo del ajuste.
    - Centro de COMPRAS (CENTRO tipo COM): en REAL su costo del periodo se reparte entre las compras del periodo por valor y
      queda en el inventario (se rastrea hasta las órdenes vía kardex). En CONTABLE no se capitaliza (indirecto): es gasto."""
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        _, eve = _tabla(wb, "EVENTO"); _, lin = _tabla(wb, "LINEA"); _, kdx = _tabla(wb, "KARDEX"); _, rec = _tabla(wb, "RECURSO")
        _, tre = _tabla(wb, "TIPO_RECURSO"); _, cen = _tabla(wb, "CENTRO")
    finally:
        wb.close()
    ele = {t["TRE_COD"]: str(t.get("TRE_ELE") or "").strip().upper() for t in tre}; inv_t = {t["TRE_COD"] for t in tre if str(t.get("TRE_INV") or "").upper() == "S"}
    tipo = {r["REC_COD"]: r.get("REC_TRE") for r in rec}
    es_cap = lambda r_: ele.get(tipo.get(r_)) == "CAP"; es_inv = lambda r_: tipo.get(r_) in inv_t
    ev = {int(_num(e["EVE_NUM"])): e for e in eve if _num(e.get("EVE_NUM")) is not None}
    por_ev = {}
    for l in lin: por_ev.setdefault(int(_num(l.get("LIN_EVE")) or 0), []).append(l)
    alm_de = {}
    for k in kdx: alm_de.setdefault(k.get("KDX_REC"), k.get("KDX_ALM"))
    mto = lambda l: valor_linea(l, tc=(ev.get(int(_num(l.get("LIN_EVE")) or 0)) or {}).get("EVE_TC"))   # C38-2: una sola regla
    filas, gasto = [], []
    def prorratear(n_ev, monto, fecha, periodo, motivo, n_ajuste, split=False, trx="AJV"):
        from decimal import Decimal as D, ROUND_HALF_UP
        from metodos.valuacion import _con_residuo
        dest = [l for l in por_ev.get(n_ev, []) if es_inv(l.get("LIN_REC"))]
        pesos = [D(str(mto(l) or 0)) for l in dest]
        T = sum(pesos, D(0))
        if not dest or not T: return
        # ALG-09 sobre todas las partes del mismo importe, incluso inventario/gasto.
        # La clave incluye LINEA para no colapsar recursos repetidos; el desempate
        # por recurso y línea es independiente del orden de las filas válidas.
        partes, destinos = {}, {}
        for j, (l, peso) in enumerate(zip(dest, pesos), 1):
            parte = D(str(monto)) * peso / T
            r_ = l["LIN_REC"]; alm = (ev.get(n_ev) or {}).get("EVE_ALM") or alm_de.get(r_)
            queda = D(1)
            if split:                                  # fracción del lote aún en existencia a la fecha del ajuste
                q0 = _num(l.get("LIN_CAN")) or 0
                stock = sum(_num(k.get("KDX_CAN")) or 0 for k in kdx if k.get("KDX_REC") == r_ and int(_num(k.get("KDX_FEC")) or 0) <= int(fecha))
                queda = D(str(max(0.0, min(1.0, stock / q0)))) if q0 else D(0)
            for clase, bruto in (("I", parte * queda), ("G", parte * (1 - queda))):
                if bruto and (clase == "I" or split):
                    clave = (str(r_), _ent(l.get("LIN_NUM")), j, clase)
                    partes[clave] = bruto
                    destinos[clave] = (j, r_, alm, clase)
        if not partes: return
        cent = D("0.01")
        objetivo = D(str(monto)).quantize(cent, rounding=ROUND_HALF_UP)
        red = {}
        # ALG-09 presupone partes positivas. Para abonos se aplica a magnitudes
        # absolutas y se restituye el signo; también se toleran bases mixtas.
        for signo in (1, -1):
            grupo = {k: abs(v) for k, v in partes.items() if v * signo > 0}
            if grupo:
                red.update({k: v * signo for k, v in _con_residuo(grupo).items()})
        residuo = objetivo - sum(red.values(), D(0))
        # ALG-09 puede no absorber un residuo negativo mayor que cualquier
        # parte redondeada. Repartirlo sin invertir signos, en orden estable.
        orden = sorted(partes, key=lambda k: (-abs(partes[k]), str(k)))
        if residuo:
            for k in orden:
                if red[k] * residuo < 0:
                    paso = min(abs(residuo), abs(red[k]))
                    paso = paso if residuo > 0 else -paso
                    red[k] += paso
                    residuo -= paso
                    if not residuo: break
            if residuo:
                k = next((k for k in orden if partes[k] * residuo > 0), None)
                if k is None: raise ValueError("residuo monetario incompatible")
                red[k] += residuo
        for k, (j, r_, alm, clase) in destinos.items():
            if clase == "I":
                filas.append(dict(KDX_EVE=n_ajuste, KDX_LIN=9000 + j, KDX_ALM=alm, KDX_PER=periodo, KDX_FEC=fecha, KDX_TRX=trx,
                                  KDX_CPB=motivo, KDX_REC=r_, KDX_CAN=0, KDX_VAL=float(red[k])))
            else:
                gasto.append(dict(periodo=periodo, recurso=r_, motivo=motivo, importe=float(red[k])))
    # 1) flete en el mismo documento
    for n, ls in por_ev.items():
        cap = sum(mto(l) or 0 for l in ls if es_cap(l.get("LIN_REC")))
        e = ev.get(n)
        if cap and e and str(e.get("EVE_TRX")) == "T14":
            prorratear(n, cap, e.get("EVE_FEC"), e.get("EVE_PER"), f"Flete del documento {e.get('EVE_CPB') or n}", n)
    # 2) T14.2 ajuste tardío
    for n, e in ev.items():
        if str(e.get("EVE_TRX")) != "T14.2": continue
        for l in por_ev.get(n, []):
            ori = int(_num(l.get("LIN_ORI")) or 0)
            if ori: prorratear(ori, mto(l) or 0, e.get("EVE_FEC"), e.get("EVE_PER"), f"T14.2 ajuste del documento {ori}", n, split=True)
    # 3) centro de compras
    com = {c["CEN_COD"] for c in cen if str(c.get("CEN_TIPO") or c.get("CEN_FUN")) == "COM"}
    if com and sintesis != "CONTABLE":
        from decimal import Decimal as D, ROUND_HALF_UP
        from metodos.valuacion import _con_residuo
        costo_per = {}
        for n, e in ev.items():
            if e.get("EVE_CEN") in com:
                per = e.get("EVE_PER")
                costo_per[per] = costo_per.get(per, D(0)) + sum(
                    (D(str(mto(l) or 0)) for l in por_ev.get(n, [])), D(0))
        for per, total in costo_per.items():
            compras = [(n, e) for n, e in ev.items() if str(e.get("EVE_TRX")) == "T14" and e.get("EVE_PER") == per]
            pesos = {n: sum((D(str(mto(l) or 0)) for l in por_ev.get(n, []) if es_inv(l.get("LIN_REC"))), D(0))
                     for n, _ in compras}
            T = sum(pesos.values(), D(0))
            objetivo = total.quantize(D("0.01"), rounding=ROUND_HALF_UP)
            if not T:
                # No excluir un costo del centro COM si no existe base para capitalizarlo.
                if objetivo:
                    raise LineaSinValor(f"Centro COM periodo {per}: costo {objetivo} sin base de compras para prorratear")
                continue
            # ALG-09 primero entre documentos, después CENT-01 dentro de cada documento.
            partes = {n: total * v / T for n, v in pesos.items() if v and total}
            red = {}
            for signo in (1, -1):
                grupo = {n: abs(v) for n, v in partes.items() if v * signo > 0}
                if grupo:
                    red.update({n: v * signo for n, v in _con_residuo(grupo).items()})
            residuo = objetivo - sum(red.values(), D(0))
            orden = sorted(partes, key=lambda n: (-abs(partes[n]), str(n)))
            # Igual que CENT-01: completar residuos no absorbidos sin invertir signos.
            if residuo:
                for n in orden:
                    if red[n] * residuo < 0:
                        paso = min(abs(residuo), abs(red[n]))
                        paso = paso if residuo > 0 else -paso
                        red[n] += paso
                        residuo -= paso
                        if not residuo: break
                if residuo:
                    n = next((n for n in orden if partes[n] * residuo > 0), None)
                    if n is None: raise ValueError("residuo monetario incompatible en centro COM")
                    red[n] += residuo
            for n, e in compras:
                if red.get(n):
                    prorratear(n, red[n], e.get("EVE_FEC"), per, "Costo indirecto de compras (centro COM)", n, trx="AJV_IND")
    return filas, gasto, (com if sintesis != "CONTABLE" else set())


def preparar(libro, sintesis="REAL"):
    """Ruta del libro listo para costear en la síntesis dada: kardex derivado de las transacciones, ajustes de valor del costo
    de adquisición y, en REAL, el centro de compras fuera del reparto (ya está en el inventario). Sin cambios: el mismo libro."""
    libro = Path(libro); h = hashlib.sha256(libro.read_bytes()).hexdigest() + ("C" if sintesis == "CONTABLE" else "R")
    if h in _cache and Path(_cache[h]).is_file(): return _cache[h]
    # Normalizar sobre la copia de cálculo, nunca sobre el libro del usuario.
    # El puerto de lectura, las proyecciones y los métodos reciben así la misma
    # clasificación, sin reescribir la evidencia original.
    wb_tipos = load_workbook(libro, read_only=True, data_only=True)
    try:
        _, tipos = _tabla(wb_tipos, "TIPO_RECURSO")
        normalizar = any(isinstance(t.get("TRE_ELE"), str) and t["TRE_ELE"] != t["TRE_ELE"].strip().upper() for t in tipos)
    finally:
        wb_tipos.close()
    nuevas = faltantes(libro)
    ajustes, gasto, com_fuera = ajustes_compra(libro, sintesis)
    com_todos = _centros_com(libro)
    if not nuevas and not ajustes and not gasto and not com_todos and not normalizar:
        # El origen es mutable: no asociar su ruta a una huella histórica.
        return str(libro)
    d = Path(tempfile.mkdtemp(prefix="reyna-flujo-")); copia = d / libro.name; shutil.copy(libro, copia)
    wb = load_workbook(copia); ws = wb["KARDEX"]; cab = [c.value for c in ws[1]]
    if normalizar:
        tipos_ws = wb["TIPO_RECURSO"]
        col = [c.value for c in tipos_ws[1]].index("TRE_ELE") + 1
        for fila in tipos_ws.iter_rows(min_row=2):
            celda = fila[col - 1]
            if isinstance(celda.value, str): celda.value = celda.value.strip().upper()
    for k in nuevas + ajustes: ws.append([k.get(c) for c in cab])
    if com_fuera:                                    # REAL: el costo de compras ya vive en el inventario
        ce = [c.value for c in wb["EVENTO"][1]]; fuera = set()
        for f in wb["EVENTO"].iter_rows(min_row=2):
            if f[ce.index("EVE_CEN")].value in com_fuera: fuera.add(int(_num(f[ce.index("EVE_NUM")].value) or 0))
        cl = [c.value for c in wb["LINEA"][1]]
        for f in wb["LINEA"].iter_rows(min_row=2):
            if int(_num(f[cl.index("LIN_EVE")].value) or 0) in fuera:
                f[cl.index("LIN_CAN")].value = 0; f[cl.index("LIN_MTO")].value = 0
    elif com_todos:                                  # CONTABLE: el centro de compras es gasto administrativo del periodo
        cc = [c.value for c in wb["CENTRO"][1]]
        for f in wb["CENTRO"].iter_rows(min_row=2):
            if f[cc.index("CEN_COD")].value in com_todos:
                for col in ("CEN_TIPO", "CEN_FUN"):
                    if col in cc: f[cc.index(col)].value = "ADM"
    if gasto:
        g = wb.create_sheet("_AJUSTES_GASTO"); g.append(["periodo", "recurso", "motivo", "importe"])
        for x in gasto: g.append([x["periodo"], x["recurso"], x["motivo"], x["importe"]])
    wb.save(copia); _cache[h] = str(copia); return str(copia)


def _centros_com(libro):
    wb = load_workbook(libro, read_only=True)
    try:
        _, cen = _tabla(wb, "CENTRO")
    finally:
        wb.close()
    return {c["CEN_COD"] for c in cen if str(c.get("CEN_TIPO") or c.get("CEN_FUN")) == "COM"}

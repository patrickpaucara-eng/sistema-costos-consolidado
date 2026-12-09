"""Importación por referencias de tesorería: reutiliza PRES, sin nuevo saldo.
El proveedor y actor son del anfitrión. Una fila de carga no acredita un hecho.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO

CAMPOS = set("empresa moneda ambito autoridad referencia fecha cuenta importe naturaleza documento contraparte original motivo".split())
NATURALEZAS = {"COBRAR", "PAGAR", "REVERSA_COBRAR", "REVERSA_PAGAR"}


def _texto(v):
    if not isinstance(v, str) or not v.strip() or len(v) > 512:
        raise ValueError("Texto obligatorio o demasiado largo")
    return v


def _importe(v):
    if isinstance(v, bool) or not isinstance(v, (str, int, float, Decimal)):
        raise ValueError("Importe inválido")
    try:
        n = Decimal(str(v))
    except InvalidOperation as exc:
        raise ValueError("Importe inválido") from exc
    if not n.is_finite() or n < 0 or n > Decimal("1e15"):
        raise ValueError("Importe fuera de rango")
    return n


def _clave(r):
    clase = "REVERSA_PAGO" if r["naturaleza"].startswith("REVERSA_") else "PAGO"
    return (r["ambito"], r["empresa"], r["autoridad"], clase, r["referencia"])


def _apertura(s):
    a = s["modelo_apertura"].get("pres_apertura")
    if not a or s["modelo_apertura"]["fuente_c39"]["modo_prueba"]:
        raise ValueError("Falta apertura PRES acreditada")
    return a


def prevalidar(s, filas):
    """Valida todo el lote antes de registrar. No confunde carga con autorización."""
    a = _apertura(s)
    if not isinstance(filas, list) or not 1 <= len(filas) <= 1000:
        raise ValueError("Lote debe tener 1 a 1000 filas")
    vistos = {}
    for x in filas:
        if not isinstance(x, dict) or set(x) != CAMPOS:
            raise ValueError("Campos de movimiento inválidos")
        r = dict(x)
        for k in CAMPOS - {"importe", "original", "motivo"}:
            _texto(r[k])
        if r["naturaleza"] not in NATURALEZAS:
            raise ValueError("Naturaleza no tipificada")
        if date.fromisoformat(r["fecha"]).isoformat() != r["fecha"] or r["fecha"] <= a["corte"]:
            raise ValueError("Fecha no posterior a apertura")
        if any(r[k] != a[k] for k in ("empresa", "moneda", "ambito")):
            raise ValueError("Identidad no concilia apertura")
        clave = _clave(r)
        if a["autoridades"].get(clave[3]) != r["autoridad"]:
            raise ValueError("Autoridad no admitida por apertura")
        r["importe"] = _importe(r["importe"])
        if not r["importe"]:
            raise ValueError("Importe debe ser positivo; naturaleza da el signo")
        if clave[3] == "REVERSA_PAGO":
            _texto(r["original"]); _texto(r["motivo"])
        elif r["original"] is not None or r["motivo"] is not None:
            raise ValueError("Referencia de reversa en movimiento ordinario")
        if clave in vistos and vistos[clave] != r:
            raise ValueError("Identidad repetida con datos distintos")
        vistos[clave] = r
    orden = list(vistos.values())
    if any(x["fecha"] > y["fecha"] for x, y in zip(orden, orden[1:])):
        raise ValueError("Lote no está en orden cronológico")
    return orden


def _cotejar(r, h):
    """Coteja datos contra hecho acreditado por el proveedor o registro persistido."""
    from .enlace_pres import clave_fuente
    from .coordinador import _huella
    f = h["fuente_a"]
    if clave_fuente(h) != _clave(r) or f["moneda"] != r["moneda"] or f["fecha"] != r["fecha"]:
        raise ValueError("Referencia/fecha/moneda no acreditada")
    if _huella(f["datos"]) != f["datos_sha256"]:
        raise ValueError("Datos acreditados alterados")
    d = f["datos"].get("datos", f["datos"])
    if any(d.get(k) != v for k, v in {
        "cuenta": r["cuenta"], "referencia_documento": r["documento"],
        "contraparte": r["contraparte"], "sentido": r["naturaleza"].removeprefix("REVERSA_")
    }.items()) or _importe(d.get("monto")) != r["importe"]:
        raise ValueError("Movimiento contradice documento de origen")
    if _clave(r)[3] == "REVERSA_PAGO" and (h.get("rectifica") != r["original"] or d.get("rectifica") != r["original"]):
        raise ValueError("Reversa no concilia original")
    if h.get("tesoreria", r["cuenta"]) != r["cuenta"]:
        raise ValueError("Imputación de cuenta distinta al origen")
    if h.get("rectificacion") and h["rectificacion"]["motivo"] != r["motivo"]:
        raise ValueError("Motivo de reversa distinto al registrado")


def _previos(s):
    from .enlace_pres import clave_fuente
    prev = {}
    for h in s["registro_hechos"].values():
        if h.get("fuente_a", {}).get("clase") in ("PAGO", "REVERSA_PAGO"):
            prev[clave_fuente(h)] = ("APLICADO", h)
    for p in s["hechos_pendientes"].values():
        h = p["hecho"]
        if p["estado"] == "pendiente" and h.get("fuente_a", {}).get("clase") in ("PAGO", "REVERSA_PAGO"):
            prev.setdefault(clave_fuente(h), ("PENDIENTE_PRES", h))
    return prev


def importar(puente, filas, *, actor, permisos, proveedor):
    """Registro transaccional por hecho en PuenteB/Coordinador.
    No es transacción multihecho. Detiene el lote al primer impedimento,
    identifica lo aplicado/repetido/pendiente/no intentado y permite reenvío.
    Debe llamarse con el lock de escritor del anfitrión, si existe.
    """
    from .api_servidor import atender, _coleccion_identidades
    from .enlace_pres import HechoAcreditado
    _texto(actor)
    if not _coleccion_identidades(permisos) or "registrar" not in permisos or not callable(proveedor):
        raise ValueError("Falta autoridad o proveedor del anfitrión")
    s = puente._abrir().estado()
    orden = prevalidar(s, filas)
    if any(_clave(r)[3] == "REVERSA_PAGO" for r in orden) and "decidir" not in permisos:
        raise ValueError("Reversa requiere autorización de decidir")
    prev = _previos(s)
    for r in orden:
        if _clave(r) in prev:
            _cotejar(r, prev[_clave(r)][1])
    salida = []
    detener = False
    for r in orden:
        clave = _clave(r)
        item = {"referencia": r["referencia"], "clase": clave[3]}
        if detener:
            salida.append(item | {"estado": "NO_INTENTADO"}); continue
        vigente = puente._abrir().estado()
        previo = _previos(vigente).get(clave)
        if previo:
            _cotejar(r, previo[1])
            estado = "REPETIDO" if previo[0] == "APLICADO" else previo[0]
            salida.append(item | {"estado": estado})
            detener = estado == "PENDIENTE_PRES" or vigente.get("modelo_desactualizado", False)
            continue
        accion = "rectificar" if clave[3] == "REVERSA_PAGO" else "evento"
        datos = {"hecho": item}
        if accion == "rectificar":
            datos.update(original=r["original"], motivo=r["motivo"])
        try:
            h = proveedor(accion, datos)
            if not isinstance(h, HechoAcreditado):
                raise ValueError("Falta hecho acreditado por fuente")
            _cotejar(r, h.hecho)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            salida.append(item | {"estado": "NO_ACREDITADO", "motivo": str(exc)})
            detener = True
            continue
        respuesta = atender(puente, accion, datos, actor=actor, permisos=permisos,
                            proveedor=lambda a, d: h if a == accion and d == datos else proveedor(a, d))
        nuevo = puente._abrir().estado()
        recibido = _previos(nuevo).get(clave)
        if recibido:
            _cotejar(r, recibido[1])
            estado = recibido[0]
        else:
            estado = "NO_APLICADO"
        salida.append(item | {"estado": estado, "codigo": respuesta["codigo"]})
        detener = estado != "APLICADO" or bool(nuevo.get("modelo_desactualizado")) or respuesta["codigo"] != 200
    final = puente._abrir().estado()
    return {"filas": salida, "revision": final["revision"], "modelo_desactualizado": bool(final.get("modelo_desactualizado")),
            "completo": all(x["estado"] in ("APLICADO", "REPETIDO") for x in salida) and not final.get("modelo_desactualizado", False),
            "nota": "Una fila no acreditada no es REAL. Reintente o concilie con el receptor existente."}


def conciliar(s):
    """Solo lectura; caja de apertura + movimientos acreditados = saldo PRES.
    Mantiene las contrapartidas separadas de cobro/pago y del devengo.
    """
    a = _apertura(s)
    inicial = {k: Decimal(str(v)) for k, v in s["apertura"]["tesoreria"].items()}
    saldo = dict(inicial)
    meses = {}; movimientos = []
    for ident in s["orden_hechos"]:
        h = s["registro_hechos"][ident]
        f = h.get("fuente_a", {})
        if f.get("clase") not in ("PAGO", "REVERSA_PAGO"):
            continue
        cuenta = h["tesoreria"]; n = _importe(h["monto"])
        if cuenta not in saldo or not n or h["sentido"] not in ("COBRAR", "PAGAR"):
            raise ValueError("Hecho de caja inválido en registro")
        signo = 1 if h["sentido"] == "COBRAR" else -1
        if f["clase"] == "REVERSA_PAGO":
            signo = -signo
        saldo[cuenta] += signo * n
        llave = (h["fecha"][:7], cuenta)
        m = meses.setdefault(llave, {"cobros": Decimal(0), "pagos": Decimal(0), "reversas_cobro": Decimal(0), "reversas_pago": Decimal(0)})
        campo = ("cobros" if h["sentido"] == "COBRAR" else "pagos") if f["clase"] == "PAGO" else ("reversas_cobro" if h["sentido"] == "COBRAR" else "reversas_pago")
        m[campo] += n
        movimientos.append({"id": ident, "referencia": f["clave"], "autoridad": f["autoridad"], "fecha": h["fecha"],
                            "cuenta": cuenta, "naturaleza": campo, "importe": n, "neto": signo*n})
    cuentas = []
    if saldo.keys() != s["estado"]["tesoreria"].keys():
        raise ValueError("Cambio de cuentas sin apertura conciliable")
    for k, v in saldo.items():
        real = Decimal(str(s["estado"]["tesoreria"][k]))
        cuentas.append({"cuenta": k, "apertura": inicial[k], "movimiento_neto": v-inicial[k], "cierre_calculado": v, "cierre_pres": real, "diferencia": real-v})
    documentos = [{"id": k, "tipo": d["tipo"], "original": _importe(d["importe_original"]),
                   "liquidado": _importe(d["liquidado"]), "saldo": _importe(d["saldo"])}
                  for k, d in s["estado"]["documentos"].items()]
    for d in documentos:
        d["diferencia"] = d["original"] - d["liquidado"] - d["saldo"]
    mensual = [dict(periodo=k[0], cuenta=k[1], **v, neto=v["cobros"]-v["pagos"]-v["reversas_cobro"]+v["reversas_pago"]) for k,v in sorted(meses.items())]
    acumulado = dict(inicial)
    for m in mensual:
        k = m["cuenta"]
        m["apertura_en_registro"] = acumulado[k]
        acumulado[k] += m["neto"]
        m["cierre_en_registro"] = acumulado[k]
    pendientes = [{"clave": k, "errores": v["errores"]} for k,v in s["hechos_pendientes"].items() if v["estado"] == "pendiente"]
    return {"empresa": a["empresa"], "moneda": a["moneda"], "ambito": a["ambito"], "corte": s["modelo"]["fuente_c39"]["corte"],
            "revision": s["revision"], "cuentas": cuentas, "mensual": mensual, "documentos": documentos, "movimientos": movimientos,
            "pendientes": pendientes, "avisos_fuente": s.get("hechos_fuente_pendientes", []),
            "cuadra": not any(x["diferencia"] for x in cuentas+documentos),
            "nota": "Cobertura de movimientos registrados, no certifica cierre contable ni ausencia de hechos."}


def comparar_presupuesto(s, reporte, version):
    """Comparación consultiva de versión aprobada; no transforma cobros en devengo."""
    from calendar import monthrange
    from .forecast_trimestral import _version, _identidad
    v, modelo, flujos = _version(s, version)
    if v["estado"] not in ("vigente", "sustituida") or _identidad(modelo) != (reporte["empresa"], reporte["moneda"]):
        raise ValueError("Presupuesto aprobado de la misma empresa y moneda requerido")
    a = _apertura(s)
    identidad = (reporte["empresa"], reporte["moneda"], reporte["ambito"], reporte["revision"], reporte["corte"])
    esperada = (a["empresa"], a["moneda"], a["ambito"], s["revision"], s["modelo"]["fuente_c39"]["corte"])
    if identidad != esperada:
        raise ValueError("Reporte de tesorería no corresponde al snapshot consultado")
    corte = date.fromisoformat(reporte["corte"])
    desactualizado = bool(s.get("modelo_desactualizado")) or any(
        date.fromisoformat(m["fecha"]) > corte for m in reporte["movimientos"])
    mes = corte.isoformat()[:7]
    cierre_mes = corte.day == monthrange(corte.year, corte.month)[1]
    filas = []
    for periodo, f in flujos.items():
        observados = [m for m in reporte["mensual"] if m["periodo"] == periodo]
        if periodo > mes or not observados and periodo != mes:
            continue
        cobros = sum((m["cobros"]-m["reversas_cobro"] for m in observados), Decimal(0)) if observados and not desactualizado else None
        pagos = sum((m["pagos"]-m["reversas_pago"] for m in observados), Decimal(0)) if observados and not desactualizado else None
        # Sólo caja total al corte mensual, no diferencias sobre cobertura parcial.
        cierre = sum((x["cierre_pres"] for x in reporte["cuentas"]), Decimal(0)) if periodo == mes and cierre_mes and not desactualizado and reporte["cuadra"] and not reporte["pendientes"] and not reporte["avisos_fuente"] else None
        base = Decimal(str(f["caja_final"])) if "caja_final" in f else None
        dif = cierre-base if cierre is not None and base is not None else None
        filas.append(dict(periodo=periodo, cobros_documentos_observados=cobros, pagos_documentos_observados=pagos,
                          cobros_plan=f.get("cobros"), pagos_plan=f.get("pagos"),
                          caja_pres_corte=cierre, caja_plan=base, diferencia_caja=dif,
                          diferencia_pct=dif*100/abs(base) if dif is not None and base else None,
                          estado_corte=("MODELO_O_MOVIMIENTO_FUERA_DE_CORTE" if desactualizado
                                        else "COMPARABLE" if cierre is not None and base is not None
                                        else "SIN_CIERRE_COMPARABLE")))
    return dict(version=version, filas=filas,
                nota="Cobros/pagos de documentos registrados no equivalen a todos los flujos del plan. Diferencia de caja sólo al corte fin de mes sin pendientes visibles; no certifica REAL contable. Se omite la comparación al existir un modelo desactualizado o movimientos posteriores al corte.")


def exportar(r):
    """XLSX consultivo; los textos nunca se interpretan como fórmulas."""
    from openpyxl import Workbook
    w = Workbook(); w.remove(w.active)
    for nombre, filas in (("IDENTIDAD", [{k:r[k] for k in ("empresa","moneda","ambito","corte","revision","cuadra","nota")}]),
                          ("CUENTAS",r["cuentas"]),("MENSUAL",r["mensual"]),("DOCUMENTOS",r["documentos"]),
                          ("MOVIMIENTOS",r["movimientos"]),("COMPARACION",r.get("comparacion",{}).get("filas",[])),("PENDIENTES",r["pendientes"]),
                          ("AVISOS",[{"autoridad":x[0],"clase":x[1],"referencia":x[2]} for x in r["avisos_fuente"]])):
        hoja = w.create_sheet(nombre)
        if not filas:
            hoja.append(["Sin registros en esta sección"]); continue
        claves = list(filas[0]); hoja.append(claves)
        for x in filas:
            hoja.append([str(x[k]) if isinstance(x[k], (list, dict, Decimal)) else x[k] for k in claves])
            for c in hoja[hoja.max_row]:
                if isinstance(c.value, str): c.data_type = "s"
        hoja.freeze_panes = "A2"
    b = BytesIO(); w.save(b); w.close()
    return b.getvalue()

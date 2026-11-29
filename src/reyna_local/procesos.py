"""Costeo por procesos continuos (P1, OT-K): función pura, sin libro ni motor.

Un proceso es un objeto de costo del período (OBJETO.OBJ_TIPO = 'PROCESO'). Recibe sus costos por elemento (los
que el reparto P1–P7 le cargó, más el costo transferido del proceso anterior) y al cierre se calcula:
- producción equivalente por elemento (promedio ponderado; PEPS opcional);
- merma normal (se omite de la producción equivalente y la absorben las unidades buenas, como Oria; o se valora
  a su avance y se carga a las terminadas) y merma anormal (se valora a su avance y sale del costo: NIC 2 §16);
- costo unitario, costo de las terminadas e inventario final en proceso por elemento;
- salida única o productos conjuntos repartidos por VNR o por unidades físicas.

Oráculo: Oria GE704W 2026-02, SEM 05 P02, P07 y P12; SEM 06 P05 (tests/datos/oria_procesos). Casos a mano para
PEPS, merma anormal y conjuntos (tests/test_procesos.py).

Punto de enlace para K1: `costear_objeto_proceso` recibe la fila de OBJETO, los montos del período por elemento y
las filas de INV_PROCESO del período anterior, y devuelve las filas de INV_PROCESO del período y las líneas de
liquidación (PRODUCTO_PT / T23.3). No toca el motor ni resultados.py.

Un elemento es un nombre libre (MD, MOD, CIF, TRANS, ENVASES…). El costo transferido del proceso anterior es un
elemento más con avance 1; un costo que solo reciben las terminadas (envases) es un elemento con avance final 0."""

import math

METODOS = ("PROMEDIO", "PEPS")
MERMA_NORMAL = ("OMITIR", "TERMINADAS")
_ENTRADAS = ("inicial", "iniciadas", "recibidas", "anadidas")
_SALIDAS = ("terminadas", "final", "perdida_normal", "perdida_anormal")


def _num(v, nombre):
    if isinstance(v, bool): raise ValueError(f"{nombre} no es número")
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{nombre} no es número: {v!r}") from None
    if x != x or x in (float("inf"), float("-inf")): raise ValueError(f"{nombre} no es finito")
    return x


def _avance(v, nombre, defecto):
    x = defecto if v is None else _num(v, nombre)
    if not 0 <= x <= 1: raise ValueError(f"{nombre} debe estar entre 0 y 1 (se recibió {x})")
    return x


def flujo_fisico(unidades, tol=1e-9):
    """Valida y normaliza el informe de cantidades: inicial + iniciadas + recibidas + añadidas =
    terminadas + final + pérdida normal + pérdida anormal. Devuelve el diccionario completo con totales."""
    desconocidas = set(unidades) - set(_ENTRADAS + _SALIDAS)
    if desconocidas: raise ValueError(f"Unidades desconocidas: {sorted(desconocidas)}")
    u = {k: _num(unidades.get(k), f"unidades.{k}") for k in _ENTRADAS + _SALIDAS}
    negativas = [k for k, v in u.items() if v < 0]
    if negativas: raise ValueError(f"Unidades negativas: {negativas}")
    entra = sum(u[k] for k in _ENTRADAS); sale = sum(u[k] for k in _SALIDAS)
    if not math.isfinite(entra) or not math.isfinite(sale):
        raise ValueError("Flujo físico fuera de rango")
    if abs(entra - sale) > tol * max(1.0, entra):
        raise ValueError(f"El flujo físico no cuadra: a distribuir {entra:g} ≠ distribuidas {sale:g}")
    return {**u, "a_distribuir": entra, "distribuidas": sale}


def produccion_equivalente(unidades, avance_final, avance_inicial=None, avance_perdida=1.0,
                           metodo="PROMEDIO", merma_normal="OMITIR"):
    """Unidades equivalentes de un elemento.
    PROMEDIO: terminadas + final × avance_final + pérdidas valoradas × avance_perdida.
    PEPS: (terminadas − inicial) + inicial × (1 − avance_inicial) + final × avance_final + pérdidas valoradas.
    Pérdidas valoradas: la anormal siempre; la normal solo si merma_normal = 'TERMINADAS' (Oria la omite)."""
    if metodo not in METODOS: raise ValueError(f"Método {metodo!r}: use {METODOS}")
    if merma_normal not in MERMA_NORMAL: raise ValueError(f"Merma normal {merma_normal!r}: use {MERMA_NORMAL}")
    u = unidades if "a_distribuir" in unidades else flujo_fisico(unidades)
    if avance_final is None: raise ValueError("Falta avance_final")
    af = _avance(avance_final, "avance_final", 0)
    ap = _avance(avance_perdida, "avance_perdida", 1.0)
    perdidas = u["perdida_anormal"] + (u["perdida_normal"] if merma_normal == "TERMINADAS" else 0)
    peq = u["terminadas"] + u["final"] * af + perdidas * ap
    if metodo == "PEPS" and u["inicial"]:
        if avance_inicial is None: raise ValueError("PEPS con inventario inicial necesita avance_inicial")
        ai = _avance(avance_inicial, "avance_inicial", 0)
        if u["terminadas"] < u["inicial"]: raise ValueError("PEPS: las terminadas no alcanzan a cubrir el inventario inicial")
        peq -= u["inicial"] * ai
    return peq


def costear_proceso(unidades, elementos, metodo="PROMEDIO", merma_normal="OMITIR", tol=1e-6):
    """Costea un proceso en un período.

    unidades: {inicial, iniciadas, recibidas, anadidas, terminadas, final, perdida_normal, perdida_anormal}
    elementos: {nombre: {costo_inicial, costo_periodo, avance_final, avance_inicial (PEPS), avance_perdida (def. 1)}}
    metodo: 'PROMEDIO' (Oria) o 'PEPS'. merma_normal: 'OMITIR' (Oria: la absorben las unidades buenas, terminadas y
    en proceso) o 'TERMINADAS' (se valora a su avance y se carga solo a las terminadas).

    Devuelve por elemento la producción equivalente, el costo unitario, el costo de terminadas, del inventario final,
    de la merma anormal y de la merma normal cargada, y el efecto de la merma normal en el costo unitario (Oria:
    «costo por unidad perdida» = costo unitario sin las perdidas − costo unitario con ellas). Comprueba que se conserve
    el costo: costo a distribuir = terminadas + inventario final + merma anormal."""
    if not elementos: raise ValueError("El proceso no tiene elementos de costo")
    u = flujo_fisico(unidades)
    if metodo == "PEPS" and u["terminadas"] < u["inicial"]:
        raise ValueError("PEPS: las terminadas no alcanzan a cubrir el inventario inicial")
    salida = {}
    for nombre, e in elementos.items():
        desconocidas = set(e) - {"costo_inicial", "costo_periodo", "avance_final", "avance_inicial", "avance_perdida"}
        if desconocidas: raise ValueError(f"{nombre}: campos desconocidos {sorted(desconocidas)}")
        if "avance_final" not in e: raise ValueError(f"{nombre}: falta avance_final")
        ci = _num(e.get("costo_inicial"), f"{nombre}.costo_inicial"); cp = _num(e.get("costo_periodo"), f"{nombre}.costo_periodo")
        if ci < 0 or ci + cp < 0: raise ValueError(f"{nombre}: saldo inicial o costo total negativo")
        af = _avance(e["avance_final"], f"{nombre}.avance_final", 0)
        ap = _avance(e.get("avance_perdida"), f"{nombre}.avance_perdida", 1.0)
        ai = e.get("avance_inicial")
        if metodo == "PEPS" and u["inicial"] and ai is None: raise ValueError(f"{nombre}: PEPS necesita avance_inicial")
        ai = _avance(ai, f"{nombre}.avance_inicial", 0)
        peq = produccion_equivalente(u, af, ai, ap, metodo, merma_normal)
        base = cp if metodo == "PEPS" else ci + cp  # PEPS: el inventario inicial no se promedia
        if peq <= 0:
            if abs(base) > tol: raise ValueError(f"{nombre}: costo {base:g} sin unidades equivalentes que lo reciban")
            cu = 0.0
        else:
            cu = base / peq
        final = u["final"] * af * cu
        anormal = u["perdida_anormal"] * ap * cu
        normal = u["perdida_normal"] * ap * cu if merma_normal == "TERMINADAS" else 0.0
        if metodo == "PEPS":
            terminadas = ci + (u["inicial"] * (1 - ai) + (u["terminadas"] - u["inicial"])) * cu + normal
        else:
            terminadas = u["terminadas"] * cu + normal
        # efecto de la merma normal en el costo unitario (Oria SEM 05 P02 E42 y P07 K58)
        sin_merma = peq + (u["perdida_normal"] * ap if merma_normal == "OMITIR" else 0)
        efecto = cu - base / sin_merma if merma_normal == "OMITIR" and sin_merma > 0 and peq > 0 else 0.0
        salida[nombre] = dict(peq=peq, costo_inicial=ci, costo_periodo=cp, costo_total=ci + cp, cu=cu,
                              terminadas=terminadas, final=final, perdida_anormal=anormal, merma_normal=normal,
                              efecto_merma_normal=efecto)
    tot = lambda k: sum(v[k] for v in salida.values())
    costo, term, final, anormal = tot("costo_total"), tot("terminadas"), tot("final"), tot("perdida_anormal")
    if not all(math.isfinite(v) for v in (costo, term, final, anormal)):
        raise ValueError("Costo de proceso fuera de rango")
    if abs(costo - term - final - anormal) > tol * max(1.0, abs(costo)):
        raise AssertionError(f"No conserva: {costo} ≠ {term} + {final} + {anormal}")
    return dict(metodo=metodo, merma_normal=merma_normal, unidades=u, elementos=salida,
                cu=sum(v["cu"] for v in salida.values()),
                cu_terminadas=term / u["terminadas"] if u["terminadas"] else 0.0,
                costo_a_distribuir=costo, costo_terminadas=term, costo_final=final,
                perdida_anormal=anormal, merma_normal_cargada=tot("merma_normal"))


def transferir(resultado):
    """Lo que el proceso entrega al siguiente: (unidades terminadas, costo de las terminadas)."""
    return resultado["unidades"]["terminadas"], resultado["costo_terminadas"]


def repartir_conjuntos(costo_conjunto, productos, base="VNR"):
    """Reparte el costo conjunto de un proceso entre sus productos conjuntos.
    productos: [{codigo, unidades, precio (valor de venta unitario), costo_separable (def. 0), vnr (opcional: p. ej. de
    AJUSTE_VNR)}]. base 'VNR': peso = vnr o unidades × precio − costo_separable; 'UNIDADES': peso = unidades.
    El costo del producto = parte del conjunto + su costo separable (solo con VNR)."""
    if base not in ("VNR", "UNIDADES"): raise ValueError(f"Base {base!r}: use VNR o UNIDADES")
    if not productos: raise ValueError("Sin productos conjuntos")
    costo_conjunto = _num(costo_conjunto, "costo_conjunto")
    filas = []
    for p in productos:
        cod = p.get("codigo")
        if not cod: raise ValueError("Producto conjunto sin código")
        un = _num(p.get("unidades"), f"{cod}.unidades")
        sep = _num(p.get("costo_separable"), f"{cod}.costo_separable") if base == "VNR" else 0.0
        if base == "VNR":
            peso = _num(p["vnr"], f"{cod}.vnr") if p.get("vnr") is not None else un * _num(p.get("precio"), f"{cod}.precio") - sep
            if peso <= 0: raise ValueError(f"{cod}: VNR {peso:g} ≤ 0 no puede recibir costo conjunto (trátelo como subproducto)")
        else:
            peso = un
            if peso <= 0: raise ValueError(f"{cod}: unidades {peso:g} ≤ 0")
        filas.append(dict(codigo=cod, unidades=un, peso=peso, costo_separable=sep))
    if len({f["codigo"] for f in filas}) != len(filas): raise ValueError("Productos conjuntos repetidos")
    total = sum(f["peso"] for f in filas)
    for f in filas:
        f["proporcion"] = f["peso"] / total
        f["costo_conjunto"] = costo_conjunto * f["proporcion"]
        f["costo"] = f["costo_conjunto"] + f["costo_separable"]
        f["costo_unitario"] = f["costo"] / f["unidades"] if f["unidades"] else 0.0
    return filas


def liquidar(resultado, recurso=None, conjuntos=None, base="VNR"):
    """Líneas de salida del proceso hacia existencias (PRODUCTO_PT / T23.3): una sola salida al costo de las
    terminadas, o productos conjuntos por VNR / unidades físicas."""
    if conjuntos:
        return [dict(recurso=f["codigo"], unidades=f["unidades"], costo=f["costo"], costo_unitario=f["costo_unitario"])
                for f in repartir_conjuntos(resultado["costo_terminadas"], conjuntos, base)]
    if not recurso: raise ValueError("Salida única sin recurso de destino")
    un = resultado["unidades"]["terminadas"]
    return [dict(recurso=recurso, unidades=un, costo=resultado["costo_terminadas"],
                 costo_unitario=resultado["costo_terminadas"] / un if un else 0.0)]


def costear_objeto_proceso(objeto, periodo, montos, inv_inicial, unidades, avances, metodo="PROMEDIO",
                           merma_normal="OMITIR", recurso=None, conjuntos=None, base="VNR"):
    """Punto de enlace para K1 (OBJ_TIPO = 'PROCESO'). No lee el libro: K1 le pasa
    objeto: fila de OBJETO (OBJ_NUM, OBJ_EMP, OBJ_TIPO); periodo: 'AAAA-MM';
    montos: {elemento: costo del período} (síntesis REAL del objeto, incluido el transferido como consumo T15);
    inv_inicial: filas de INV_PROCESO del período anterior (IPR_OBJ, IPR_ELE, IPR_VAL[, IPR_EMP]);
    unidades: flujo físico (ver costear_proceso); avances: {elemento: {avance_final, avance_inicial, avance_perdida}}.
    Devuelve el resultado, las filas de INV_PROCESO del período (inventario final por elemento) y la liquidación."""
    if str(objeto.get("OBJ_TIPO") or "").strip().upper() != "PROCESO":
        raise ValueError(f"{objeto.get('OBJ_NUM')}: OBJ_TIPO debe ser PROCESO")
    obj, emp = objeto.get("OBJ_NUM"), objeto.get("OBJ_EMP")
    ini = {}
    for r in inv_inicial or []:
        if r.get("IPR_OBJ") != obj or (emp is not None and r.get("IPR_EMP") not in (None, emp)): continue
        ele = r.get("IPR_ELE")
        ini[ele] = ini.get(ele, 0.0) + _num(r.get("IPR_VAL"), f"INV_PROCESO {obj}/{ele}")
    nombres = list(dict.fromkeys(list(montos) + list(ini)))
    sin_avance = [n for n in nombres if n not in avances]
    if sin_avance: raise ValueError(f"{obj}: elementos sin avance: {sin_avance}")
    elementos = {n: dict(costo_inicial=ini.get(n, 0.0), costo_periodo=montos.get(n, 0.0), **avances[n]) for n in nombres}
    res = costear_proceso(unidades, elementos, metodo, merma_normal)
    filas = [dict(IPR_PER=periodo, IPR_OBJ=obj, IPR_VAL=v["final"], IPR_EMP=emp, IPR_ELE=n)
             for n, v in res["elementos"].items() if v["final"]]
    return dict(resultado=res, inv_proceso=filas, liquidacion=liquidar(res, recurso or objeto.get("OBJ_PRO"), conjuntos, base))

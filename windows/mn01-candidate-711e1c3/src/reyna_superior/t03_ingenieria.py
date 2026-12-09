"""T03 — Ingeniería ATR no lineal y dependencias (MN01+SUP06 / frontera común MN02).

Convierte familia/componentes + atributos observables en cantidades físicas por actividad,
material, recurso, lote y pedido, con fuentes:
  * Interacción matemática por ítem: Σ_i (b0 + Σ c·term(x_i)) — nunca producto de sumas.
  * Dependencia física: BOM/explosión única de componentes (ciclos detectados), coproductos,
    actividades compartidas (base PEDIDO una vez), lotes ceil(q/lote), mermas/rendimientos,
    precedencias (DAG) y calendario: horas requeridas ≠ duración.
  * Correlación estadística: solo para la distribución del total con residuos conjuntos
    históricos (misma OT para todos los inductores), nunca como recargo monetario.
  * Función económica por recurso: se aplica en T04 con T01/T02 (no aquí).
ATR: ingeniería desde n=0; con historia suficiente y conocida al corte, mezcla w=n/(n+k)
(k es POLÍTICA, no evidencia). Selección de forma (simple vs compuesta) por error fuera de
muestra con origen móvil, plausibilidad y relevancia; R² ajustado solo se informa.
Sin historia: estimación técnica + sensibilidades declaradas; nunca P95 ficticio.
Atributo faltante, unidad incompatible o componente sin estructura técnica => NO_ESTIMABLE
con pregunta concreta. Emite el DOCUMENTO TÉCNICO ÚNICO versionado (huella común MN01/MN02).
"""
from __future__ import annotations

import copy
from datetime import date, timedelta
from fractions import Fraction

from .nucleo.numeros import ErrorValidacion, num, num_opt, texto, codigo, opcion, ceil_frac, salida, a_json
from .nucleo.fechas import fecha, fecha_opt, dias_habiles
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_guardar, crud_listar
from .nucleo.huella import huella
from . import t01_ambiente as T01
from . import t02_perfil as T02

T_FAM, T_CTE, T_HIS, T_DOC = "FAMILIA", "COMPONENTE_TEC", "HISTORIA_ATR", "DOC_TECNICO"
K_POLITICA_DEFECTO = 5  # k ATR=5 (inventario de reglas existentes, T06 lo versiona)

UNIDADES = {  # dimensión, factor a unidad canónica
    "mm": ("L", Fraction(1, 1000)), "cm": ("L", Fraction(1, 100)), "m": ("L", Fraction(1)),
    "cm2": ("A", Fraction(1, 10000)), "m2": ("A", Fraction(1)),
    "g": ("M", Fraction(1, 1000)), "kg": ("M", Fraction(1)), "t": ("M", Fraction(1000)),
    "W": ("P", Fraction(1, 1000)), "kW": ("P", Fraction(1)),
    "min": ("T", Fraction(1, 60)), "h": ("T", Fraction(1)),
    "u": ("U", Fraction(1)), "polos": ("U", Fraction(1)), "adim": ("U", Fraction(1)),
}


def convertir(valor, uni_origen, uni_destino, campo):
    if uni_origen == uni_destino:
        return valor
    a, b = UNIDADES.get(uni_origen), UNIDADES.get(uni_destino)
    if a is None or b is None or a[0] != b[0]:
        raise ErrorValidacion("UNIDADES_INCOMPATIBLES", f"{campo}: {uni_origen} no convertible a {uni_destino}",
                              campo=campo, de=uni_origen, a=uni_destino)
    return valor * a[1] / b[1]


# ---------------------------------------------------------------------------- validación catálogo
def _val_familia(ctx, emp, cod, d):
    atrs = d.get("FAM_ATRIBUTOS")
    if not isinstance(atrs, list) or not atrs:
        raise ErrorValidacion("ATRIBUTOS_REQUERIDOS", "FAM_ATRIBUTOS: lista no vacía")
    A = {}
    for i, a in enumerate(atrs):
        c = codigo(a.get("cod"), f"FAM_ATRIBUTOS[{i}].cod", 20)
        if c in A or "*" in c:
            raise ErrorValidacion("ATRIBUTO_INVALIDO", c)
        uni = opcion(a.get("uni", "adim"), f"FAM_ATRIBUTOS[{i}].uni", set(UNIDADES))
        A[c] = {"cod": c, "etiqueta": texto(a.get("etiqueta", c), "etiqueta", 80), "uni": uni,
                "nivel": opcion(a.get("nivel", "ITEM"), "nivel", {"ITEM", "PEDIDO"}),
                "min": salida(num_opt(a.get("min"), f"{c}.min")), "max": salida(num_opt(a.get("max"), f"{c}.max")),
                "requerido": bool(a.get("requerido", True)), "ayuda": texto(a.get("ayuda"), "ayuda", 200, False)}
    reglas = d.get("FAM_REGLAS")
    if not isinstance(reglas, list) or not reglas:
        raise ErrorValidacion("REGLAS_REQUERIDAS", "FAM_REGLAS: lista no vacía (ingeniería desde n=0)")
    R = []
    for i, r in enumerate(reglas):
        rc = codigo(r.get("cod"), f"FAM_REGLAS[{i}].cod")
        destino = opcion(r.get("destino_tipo"), f"{rc}.destino_tipo", {"ACTIVIDAD", "MATERIAL"})
        dest = codigo(r.get("destino"), f"{rc}.destino")
        if destino == "ACTIVIDAD" and ctx.almacen.vigente(T02.T_ACT, emp, dest) is None:
            raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", f"{rc}: {dest}")
        if destino == "MATERIAL" and ctx.almacen.vigente(T01.TABLA_REC, emp, dest) is None:
            raise ErrorValidacion("RECURSO_INEXISTENTE", f"{rc}: {dest}")
        base = opcion(r.get("base", "ITEM"), f"{rc}.base", {"ITEM", "PEDIDO", "LOTE"})
        terms = []
        for j, t in enumerate(r.get("terminos") or []):
            expr = texto(t.get("t"), f"{rc}.terminos[{j}].t", 60)
            fac = [f.strip() for f in expr.split("*")]
            for f in fac:
                if f not in A:
                    raise ErrorValidacion("TERMINO_INVALIDO", f"{rc}: atributo '{f}' no declarado en la familia")
                if base == "ITEM" and A[f]["nivel"] != "ITEM" and len(fac) > 1:
                    pass
            tr = None
            if t.get("tramos"):
                tr = []
                prev = Fraction(0)
                for k, x in enumerate(t["tramos"]):
                    de = num(x.get("desde"), "tramos.desde", 0)
                    ha = num_opt(x.get("hasta"), "tramos.hasta")
                    if de != prev:
                        raise ErrorValidacion("TRAMOS_NO_CONTIGUOS", f"{rc}.{expr}")
                    tr.append({"desde": salida(de), "hasta": salida(ha), "c": salida(num(x.get("c"), "tramos.c"))})
                    prev = ha if ha is not None else prev
            terms.append({"t": "*".join(fac), "c": salida(num(t.get("c", 0), f"{rc}.c")), "tramos": tr})
        R.append({"cod": rc, "destino_tipo": destino, "destino": dest, "base": base,
                  "uni": codigo(r.get("uni"), f"{rc}.uni", 10), "b0": salida(num(r.get("b0", 0), f"{rc}.b0")),
                  "terminos": terms, "merma": salida(num(r.get("merma", 0), f"{rc}.merma", 0, Fraction(99, 100))),
                  "lote": salida(num_opt(r.get("lote"), f"{rc}.lote", minimo=0)),
                  "monotona": bool(r.get("monotona", True)),
                  "fuente": texto(r.get("fuente"), f"{rc}.fuente", 200),
                  "sensibilidad": salida(num(r.get("sensibilidad", "0.1"), f"{rc}.sensibilidad", 0, 1))})
        if base == "LOTE" and R[-1]["lote"] in (None, 0):
            raise ErrorValidacion("LOTE_REQUERIDO", f"{rc}: base LOTE exige lote > 0")
    return {"FAM_DES": texto(d.get("FAM_DES"), "FAM_DES", 80), "FAM_ATRIBUTOS": list(A.values()), "FAM_REGLAS": R,
            "FAM_K": salida(num(d.get("FAM_K", K_POLITICA_DEFECTO), "FAM_K", 0)),
            "FAM_N_MIN": int(num(d.get("FAM_N_MIN", 6), "FAM_N_MIN", 3)),
            "FAM_FUENTE": texto(d.get("FAM_FUENTE"), "FAM_FUENTE", 200),
            "FAM_ESTADO": "BORRADOR", "FAM_VALIDADA_POR": None}


def _val_componente(ctx, emp, cod, d):
    origen = opcion(d.get("CTE_ORIGEN", "INGENIERIA"), "CTE_ORIGEN", {"INGENIERIA", "C39_SIN_DESCOMPOSICION", "C39_DESCOMPUESTO"})
    bom = d.get("CTE_BOM") or []
    if origen != "C39_SIN_DESCOMPOSICION" and not bom:
        raise ErrorValidacion("ESTRUCTURA_REQUERIDA", "CTE_BOM requerido: no se extrapolan componentes sin estructura técnica")
    B = []
    for i, x in enumerate(bom):
        tipo = opcion(x.get("tipo"), f"CTE_BOM[{i}].tipo", {"MATERIAL", "ACTIVIDAD", "COMPONENTE"})
        ref = codigo(x.get("ref"), f"CTE_BOM[{i}].ref")
        if tipo == "ACTIVIDAD" and ctx.almacen.vigente(T02.T_ACT, emp, ref) is None:
            raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", ref)
        if tipo == "MATERIAL" and ctx.almacen.vigente(T01.TABLA_REC, emp, ref) is None:
            raise ErrorValidacion("RECURSO_INEXISTENTE", ref)
        if tipo == "COMPONENTE" and ref != cod and ctx.almacen.vigente(T_CTE, emp, ref) is None:
            raise ErrorValidacion("COMPONENTE_INEXISTENTE", ref)
        e = {"tipo": tipo, "ref": ref, "cant": salida(num(x.get("cant"), f"CTE_BOM[{i}].cant", 0)),
             "base": opcion(x.get("base", "UNIDAD"), "base", {"UNIDAD", "LOTE", "PEDIDO"})}
        if e["base"] == "LOTE":
            e["lote"] = salida(num(x.get("lote"), "lote", 0, permitir_cero=False))
        B.append(e)
    out = {"CTE_DES": texto(d.get("CTE_DES"), "CTE_DES", 80), "CTE_ORIGEN": origen, "CTE_BOM": B,
           "CTE_UNI": codigo(d.get("CTE_UNI", "u"), "CTE_UNI", 10),
           "CTE_COPRODUCTOS": [{"ref": codigo(c.get("ref"), "coproducto"), "cant": salida(num(c.get("cant"), "cant", 0))}
                               for c in d.get("CTE_COPRODUCTOS") or []],
           "CTE_FUENTE": texto(d.get("CTE_FUENTE"), "CTE_FUENTE", 200)}
    if origen == "C39_SIN_DESCOMPOSICION":
        out["CTE_COSTO_UNIT_C39"] = salida(num(d.get("CTE_COSTO_UNIT_C39"), "CTE_COSTO_UNIT_C39", 0))
    if d.get("CTE_COSTO_VALORIZADO") is not None:  # SUPUESTO: costo ABC ya valorizado (p.ej. oráculo histórico)
        out["CTE_COSTO_VALORIZADO"] = salida(num(d["CTE_COSTO_VALORIZADO"], "CTE_COSTO_VALORIZADO", 0))
    return out


def _val_historia(ctx, emp, cod, d):
    fam = codigo(d.get("HAT_FAM"), "HAT_FAM")
    if ctx.almacen.vigente(T_FAM, emp, fam) is None:
        raise ErrorValidacion("FAMILIA_INEXISTENTE", fam)
    items = d.get("HAT_ITEMS")
    if not isinstance(items, list) or not items:
        raise ErrorValidacion("ITEMS_REQUERIDOS", "HAT_ITEMS")
    real = d.get("HAT_REAL")
    if not isinstance(real, dict) or not real:
        raise ErrorValidacion("REAL_REQUERIDO", "HAT_REAL {regla: cantidad observada}")
    return {"HAT_FAM": fam, "HAT_ITEMS": items, "HAT_REAL": {k: salida(num(v, k, 0)) for k, v in real.items()},
            "HAT_ATR_PEDIDO": d.get("HAT_ATR_PEDIDO") or {},
            "HAT_CANTIDAD": salida(num(d.get("HAT_CANTIDAD", 1), "HAT_CANTIDAD", 0, permitir_cero=False)),
            "HAT_FEC_CIERRE": fecha(d.get("HAT_FEC_CIERRE"), "HAT_FEC_CIERRE").isoformat(),
            "HAT_FEC_CON": fecha(d.get("HAT_FEC_CON"), "HAT_FEC_CON").isoformat(),
            "HAT_FUENTE": texto(d.get("HAT_FUENTE"), "HAT_FUENTE", 200)}


# ---------------------------------------------------------------------------- evaluación de reglas
def _valor_atributo(fam_atr, item, atr_pedido, cod_atr, idx):
    a = fam_atr[cod_atr]
    fuente = item if a["nivel"] == "ITEM" else atr_pedido
    v = fuente.get(cod_atr) if fuente else None
    donde = f"ítem {idx + 1}" if a["nivel"] == "ITEM" else "pedido"
    if v is None:
        raise _Falta(f"Indique {a['etiqueta']} ({cod_atr}, en {a['uni']}) del {donde}")
    if isinstance(v, dict):
        val = convertir(num(v.get("valor"), cod_atr), v.get("uni", a["uni"]), a["uni"], f"{donde}.{cod_atr}")
    else:
        val = num(v, f"{donde}.{cod_atr}")
    fuera = (a["min"] is not None and val < Fraction(str(a["min"]))) or (a["max"] is not None and val > Fraction(str(a["max"])))
    return val, fuera


class _Falta(Exception):
    pass


def _term(fam_atr, expr, item, atr_pedido, idx):
    v, fuera = Fraction(1), False
    for f in expr.split("*"):
        x, fu = _valor_atributo(fam_atr, item, atr_pedido, f, idx)
        v *= x
        fuera = fuera or fu
    return v, fuera


def _aplicar_tramos(x, c, tramos):
    if not tramos:
        return c * x
    tot, rest = Fraction(0), x
    for t in tramos:
        ancho = None if t["hasta"] is None else Fraction(str(t["hasta"])) - Fraction(str(t["desde"]))
        usa = rest if ancho is None else min(rest, ancho)
        if usa > 0:
            tot += usa * Fraction(str(t["c"]))
        rest -= usa
    return tot


def regresores(regla, fam_atr, items, atr_pedido, unidades=1):
    """Vector [n_items·u (o 1), u·Σ_i term_j(x_i) ...] — suma de productos por ítem, por unidad del pedido."""
    u = Fraction(unidades) if regla["base"] == "ITEM" else Fraction(1)
    n = len(items) if regla["base"] == "ITEM" else 1
    xs = [Fraction(n) * u]
    for t in regla["terminos"]:
        if regla["base"] == "ITEM":
            s = Fraction(0)
            for i, it in enumerate(items):
                v, _ = _term(fam_atr, t["t"], it, atr_pedido, i)
                s += v
            s *= u
        else:
            s, _ = _term(fam_atr, t["t"], {}, atr_pedido, 0)
        xs.append(s)
    return xs


def ingenieria_regla(regla, fam_atr, items, atr_pedido, unidades_pedido):
    """Cantidad técnica (n=0) de una regla, con traza por ítem y bandera de extrapolación."""
    detalle, fuera_dom = [], False
    if regla["base"] == "ITEM":
        total = Fraction(0)
        for i, it in enumerate(items):
            v = Fraction(str(regla["b0"]))
            for t in regla["terminos"]:
                x, fu = _term(fam_atr, t["t"], it, atr_pedido, i)
                fuera_dom = fuera_dom or fu
                v += _aplicar_tramos(x, Fraction(str(t["c"])), t["tramos"])
            detalle.append({"item": i + 1, "cantidad": v})
            total += v
        total *= Fraction(unidades_pedido)  # los ítems describen una unidad del pedido
    else:
        v = Fraction(str(regla["b0"]))
        for t in regla["terminos"]:
            x, fu = _term(fam_atr, t["t"], {}, atr_pedido, 0)
            fuera_dom = fuera_dom or fu
            v += _aplicar_tramos(x, Fraction(str(t["c"])), t["tramos"])
        if regla["base"] == "LOTE":
            lotes = ceil_frac(Fraction(unidades_pedido) / Fraction(str(regla["lote"])))
            detalle.append({"lotes": lotes, "por_lote": v})
            total = lotes * v
        else:
            detalle.append({"pedido": 1, "cantidad": v})
            total = v
    merma = Fraction(str(regla["merma"]))
    bruto = total / (1 - merma) if merma else total
    return {"neto": total, "bruto": bruto, "detalle": detalle, "extrapolacion": fuera_dom}


def _ols(X, y):
    """Mínimos cuadrados exactos (ecuaciones normales en Fraction); None si singular."""
    k = len(X[0])
    A = [[sum(X[r][i] * X[r][j] for r in range(len(X))) for j in range(k)] for i in range(k)]
    b = [sum(X[r][i] * y[r] for r in range(len(X))) for i in range(k)]
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(k):
        piv = next((r for r in range(c, k) if M[r][c] != 0), None)
        if piv is None:
            return None
        M[c], M[piv] = M[piv], M[c]
        for r in range(k):
            if r != c and M[r][c] != 0:
                f = M[r][c] / M[c][c]
                M[r] = [M[r][j] - f * M[c][j] for j in range(k + 1)]
    return [M[i][k] / M[i][i] for i in range(k)]


def _formas_candidatas(regla, fam_atr):
    """Forma de ingeniería y, si hay términos compuestos, la forma de efectos simples (aditiva)."""
    formas = {"INGENIERIA": regla}
    simples = []
    for t in regla["terminos"]:
        for f in t["t"].split("*"):
            if f not in simples:
                simples.append(f)
    if any("*" in t["t"] for t in regla["terminos"]):
        r2 = copy.deepcopy(regla)
        r2["terminos"] = [{"t": f, "c": 0, "tramos": None} for f in simples]
        formas["SIMPLE"] = r2
    return formas


def aprender_regla(regla, fam_atr, historia, k, n_min):
    """Ajuste con historia conocida al corte; selección por error fuera de muestra (origen móvil)."""
    obs = []
    for h in historia:
        if regla["cod"] not in h["datos"]["HAT_REAL"]:
            continue
        try:
            obs.append((h["datos"]["HAT_FEC_CIERRE"], h, Fraction(str(h["datos"]["HAT_REAL"][regla["cod"]]))))
        except Exception:
            continue
    obs.sort(key=lambda x: x[0])
    n = len(obs)
    res = {"n": n, "k": Fraction(str(k)), "w": Fraction(n) / (n + Fraction(str(k))) if n else Fraction(0), "formas": {},
           "elegida": None, "estado": "SIN_HISTORIA" if n == 0 else "INSUFICIENTE"}
    if n < n_min:
        res["w"] = Fraction(0)
        return res
    merma = Fraction(str(regla["merma"]))
    for nombre, f in _formas_candidatas(regla, fam_atr).items():
        try:
            X = [regresores(f, fam_atr, h["datos"]["HAT_ITEMS"], h["datos"]["HAT_ATR_PEDIDO"], h["datos"].get("HAT_CANTIDAD", 1))
                 for _, h, _ in obs]
        except (_Falta, ErrorValidacion):
            continue
        y = [v * (1 - merma) for _, _, v in obs]
        if len(X) <= len(X[0]) + 1:
            continue
        beta = _ols(X, y)
        if beta is None:
            continue
        pred = [sum(b * x for b, x in zip(beta, row)) for row in X]
        my = sum(y) / n
        sst = sum((v - my) ** 2 for v in y)
        sse = sum((v - p) ** 2 for v, p in zip(y, pred))
        p_ = len(beta) - 1
        r2 = 1 - sse / sst if sst else Fraction(1)
        r2a = 1 - (1 - r2) * (n - 1) / (n - p_ - 1) if n - p_ - 1 > 0 else None
        # error fuera de muestra: origen móvil, ajuste con las primeras t observaciones
        errs = []
        t0 = max(len(beta) + 1, n // 2)
        for t in range(t0, n):
            bt = _ols(X[:t], y[:t])
            if bt is None:
                continue
            errs.append(abs(y[t] - sum(b * x for b, x in zip(bt, X[t]))))
        mae = sum(errs) / len(errs) if errs else None
        plausible = all(b >= 0 for b in beta[1:]) if regla["monotona"] else True
        resid = [v - p for v, p in zip(y, pred)]
        res["formas"][nombre] = {"beta": beta, "r2": r2, "r2_ajustado": r2a, "mae_fuera_muestra": mae, "n_validacion": len(errs),
                                 "plausible": plausible, "residuos": resid, "fechas": [o[0] for o in obs],
                                 "ots": [o[1]["cod"] for o in obs]}
    validas = {k_: v for k_, v in res["formas"].items() if v["plausible"] and v["mae_fuera_muestra"] is not None}
    if not validas:
        res["estado"] = "SIN_FORMA_VALIDA"
        res["w"] = Fraction(0)
        return res
    eleg = min(validas, key=lambda k_: (validas[k_]["mae_fuera_muestra"], k_ != "INGENIERIA"))
    res["elegida"] = eleg
    res["estado"] = "AJUSTADA"
    res["criterio"] = "menor MAE fuera de muestra (origen móvil) entre formas plausibles; R² ajustado solo informativo"
    return res


# ---------------------------------------------------------------------------- explosión y calendario
def explotar_componentes(alm, emp, pedidos_cte, unidades):
    """Explosión única de componentes; agrega actividades/materiales compartidos; detecta ciclos."""
    acts, mats, cop, valorizado, c39, trazas = {}, {}, {}, Fraction(0), [], []
    acts_v, mats_v = {}, {}  # consumo físico de componentes ya valorizados (solo MN02, sin doble conteo)

    def visitar(cod, cant, pila, val=False):
        if cod in pila:
            raise ErrorValidacion("CICLO_BOM", " → ".join(pila + [cod]))
        f = alm.vigente(T_CTE, emp, cod)
        if f is None:
            raise ErrorValidacion("COMPONENTE_INEXISTENTE", cod)
        d = f["datos"]
        if d["CTE_ORIGEN"] == "C39_SIN_DESCOMPOSICION":
            c39.append({"cte": cod, "cant": cant, "costo_unit": Fraction(str(d["CTE_COSTO_UNIT_C39"]))})
            return
        for x in d["CTE_BOM"]:
            c = Fraction(str(x["cant"]))
            q = cant * c if x["base"] == "UNIDAD" else (ceil_frac(cant / Fraction(str(x["lote"]))) * c if x["base"] == "LOTE" else c)
            if x["tipo"] == "COMPONENTE":
                visitar(x["ref"], q, pila + [cod], val)
            elif x["tipo"] == "ACTIVIDAD":
                acts[x["ref"]] = acts.get(x["ref"], 0) + q
                if val:
                    acts_v[x["ref"]] = acts_v.get(x["ref"], 0) + q
                trazas.append(f"{cod}: {x['ref']} += {salida(q)} ({x['base']})")
            else:
                mats[x["ref"]] = mats.get(x["ref"], 0) + q
                if val:
                    mats_v[x["ref"]] = mats_v.get(x["ref"], 0) + q
        for cp in d["CTE_COPRODUCTOS"]:
            cop[cp["ref"]] = cop.get(cp["ref"], 0) + cant * Fraction(str(cp["cant"]))

    for pc in pedidos_cte:
        cte = codigo(pc.get("cte"), "componentes.cte")
        cant = num(pc.get("cant", 1), "componentes.cant", 0) * Fraction(unidades)
        f = alm.vigente(T_CTE, emp, cte)
        val = bool(f and f["datos"].get("CTE_COSTO_VALORIZADO") is not None)
        if val:
            cu = Fraction(str(f["datos"]["CTE_COSTO_VALORIZADO"]))
            valorizado += cu * cant
            trazas.append(f"{cte}: costo ABC ya valorizado (SUPUESTO) {salida(cu)} × {salida(cant)}; su BOM solo aporta cantidades físicas")
        visitar(cte, cant, [], val)
    return {"actividades": acts, "materiales": mats, "act_valorizadas": acts_v, "mat_valorizadas": mats_v,
            "coproductos": cop, "costo_valorizado_supuesto": valorizado,
            "c39_sin_descomposicion": c39, "traza": trazas}


def programar(horas_act, capacidad, precedencias, inicio: date, fecha_solicitada: date | None, dias_semana, feriados):
    """Ruta crítica con capacidad diaria por actividad: duración (días hábiles) ≠ horas requeridas."""
    nodos = set(horas_act)
    pred = {a: set() for a in nodos}
    for a, b in precedencias:
        if a not in nodos or b not in nodos:
            raise ErrorValidacion("PRECEDENCIA_INVALIDA", f"{a}→{b}: actividad sin demanda en el pedido")
        pred[b].add(a)
    orden, tmp, perm = [], set(), set()

    def dfs(x, pila):
        if x in perm:
            return
        if x in tmp:
            raise ErrorValidacion("CICLO_PRECEDENCIAS", " → ".join(pila + [x]))
        tmp.add(x)
        for p in sorted(pred[x]):
            dfs(p, pila + [x])
        tmp.discard(x)
        perm.add(x)
        orden.append(x)
    for x in sorted(nodos):
        dfs(x, [])
    filas, fin = {}, {}
    faltan = []
    for a in orden:
        h = horas_act[a]
        cap = capacidad.get(a)
        if cap is None or Fraction(str(cap)) <= 0:
            faltan.append(a)
            continue
        dur = ceil_frac(h / Fraction(str(cap))) if h > 0 else 0
        ini = max([fin[p] for p in pred[a] if p in fin] or [0])
        fin[a] = ini + dur
        filas[a] = {"horas_requeridas": h, "capacidad_h_dia": Fraction(str(cap)), "dias": dur, "inicio_dia": ini + 1, "fin_dia": ini + dur,
                    "predecesoras": sorted(pred[a])}
    if faltan:
        return {"estado": "NO_ESTIMABLE", "motivo": f"capacidad diaria no declarada para {faltan}", "actividades": filas}
    total = max(fin.values()) if fin else 0
    entrega = dias_habiles(inicio, total, frozenset(feriados), tuple(dias_semana)) if total else inicio
    critica = []
    if fin:
        a = max(fin, key=lambda x: fin[x])
        while a:
            critica.append(a)
            ps = [p for p in pred[a] if fin.get(p) == filas[a]["inicio_dia"] - 1]
            a = ps[0] if ps else None
    out = {"estado": "ESTIMABLE", "actividades": filas, "dias_habiles": total, "fecha_entrega_estimada": entrega.isoformat(),
           "ruta_critica": list(reversed(critica)), "horas_totales": sum(horas_act.values(), Fraction(0))}
    if fecha_solicitada:
        out["fecha_solicitada"] = fecha_solicitada.isoformat()
        out["fecha_factible"] = entrega <= fecha_solicitada
    return out


# ---------------------------------------------------------------------------- documento técnico
def construir_documento(alm, emp, b, actor_cod):
    corte = fecha(b.get("corte"), "corte")
    doc_cod = codigo(b.get("cod"), "cod")
    unidades = num(b.get("cantidad", 1), "cantidad", 0, permitir_cero=False)
    preguntas, adv, trazas, fuentes = [], [], [], []
    actividades, materiales = {}, {}
    lineas = []
    for fi, fp in enumerate(b.get("familias") or []):
        fam_cod = codigo(fp.get("fam"), f"familias[{fi}].fam")
        fam = alm.vigente(T_FAM, emp, fam_cod)
        if fam is None:
            raise ErrorValidacion("FAMILIA_INEXISTENTE", fam_cod)
        if fam["datos"]["FAM_ESTADO"] != "VALIDADA":
            raise ErrorValidacion("FAMILIA_NO_VALIDADA", f"{fam_cod}: un técnico debe validar las reglas iniciales")
        fuentes.append({"tabla": T_FAM, "cod": fam_cod, "ver": fam["ver"], "huella": fam["huella"], "fuente": fam["datos"]["FAM_FUENTE"]})
        fam_atr = {a["cod"]: a for a in fam["datos"]["FAM_ATRIBUTOS"]}
        items = fp.get("items") or []
        atr_ped = fp.get("atributos_pedido") or {}
        if not isinstance(items, list):
            raise ErrorValidacion("ITEMS_INVALIDOS", "items: lista")
        for i, it in enumerate(items):
            for k in it:
                if k not in fam_atr:
                    raise ErrorValidacion("ATRIBUTO_NO_DECLARADO", f"ítem {i + 1}: '{k}' no pertenece a {fam_cod}")
        hist_all, _ = T01.conocido_al_corte(alm, T_HIS, emp, corte, "HAT_FEC_CON")
        hist = [h for h in hist_all if h["datos"]["HAT_FAM"] == fam_cod]
        k = Fraction(str(b.get("k_politica", fam["datos"]["FAM_K"])))
        for regla in fam["datos"]["FAM_REGLAS"]:
            try:
                ing = ingenieria_regla(regla, fam_atr, items, atr_ped, unidades)
            except _Falta as e:
                preguntas.append({"regla": regla["cod"], "pregunta": str(e)})
                continue
            if not items and regla["base"] == "ITEM":
                preguntas.append({"regla": regla["cod"], "pregunta": f"Agregue al menos un ítem de {fam_cod}"})
                continue
            apr = aprender_regla(regla, fam_atr, hist, k, fam["datos"]["FAM_N_MIN"])
            q_ing = ing["neto"]
            origen, q = "INGENIERIA", q_ing
            if apr["estado"] == "AJUSTADA":
                forma = apr["formas"][apr["elegida"]]
                f_reg = _formas_candidatas(regla, fam_atr)[apr["elegida"]]
                xs = regresores(f_reg, fam_atr, items, atr_ped, unidades)
                q_hist = sum(bb * x for bb, x in zip(forma["beta"], xs))
                if regla["base"] == "LOTE":
                    q_hist = q_hist * ceil_frac(unidades / Fraction(str(regla["lote"])))
                w = apr["w"]
                q = w * q_hist + (1 - w) * q_ing
                origen = "MEZCLA_ATR"
                trazas.append(f"{regla['cod']}: w=n/(n+k)={apr['n']}/({apr['n']}+{salida(k)}) forma {apr['elegida']} "
                              f"q_hist={salida(q_hist)} q_ing={salida(q_ing)}")
            bruto = q / (1 - Fraction(str(regla["merma"]))) if regla["merma"] else q
            if ing["extrapolacion"]:
                adv.append(f"{regla['cod']}: atributos fuera del dominio declarado: estimación de ingeniería extrapolada, revisar")
            s = Fraction(str(regla["sensibilidad"]))
            linea = {"fam": fam_cod, "regla": regla["cod"], "destino_tipo": regla["destino_tipo"], "destino": regla["destino"],
                     "base": regla["base"], "uni": regla["uni"], "cantidad_neta": q, "cantidad_bruta": bruto,
                     "merma": regla["merma"], "origen": origen, "ingenieria": q_ing, "detalle_items": ing["detalle"],
                     "n_historia": apr["n"], "w": apr["w"], "k_politica": k, "estado_aprendizaje": apr["estado"],
                     "forma_elegida": apr.get("elegida"),
                     "comparacion_formas": {n_: {"r2": f["r2"], "r2_ajustado": f["r2_ajustado"], "mae_fuera_muestra": f["mae_fuera_muestra"],
                                                 "plausible": f["plausible"], "n_validacion": f["n_validacion"]}
                                            for n_, f in apr["formas"].items()},
                     "fuente": regla["fuente"], "extrapolacion": ing["extrapolacion"]}
            if apr["estado"] == "AJUSTADA":
                linea["_residuos"] = apr["formas"][apr["elegida"]]["residuos"]
                linea["_ots"] = apr["formas"][apr["elegida"]]["ots"]
            else:
                linea["sensibilidad"] = {"supuesto": f"±{salida(s * 100)}% sobre la regla técnica (declarado, no probabilístico)",
                                         "bajo": bruto * (1 - s), "alto": bruto * (1 + s)}
            lineas.append(linea)
            dest = actividades if regla["destino_tipo"] == "ACTIVIDAD" else materiales
            dest[regla["destino"]] = dest.get(regla["destino"], 0) + bruto
    exp = explotar_componentes(alm, emp, b.get("componentes") or [], unidades)
    for a, q in exp["actividades"].items():
        actividades[a] = actividades.get(a, 0) + q
    for m_, q in exp["materiales"].items():
        materiales[m_] = materiales.get(m_, 0) + q
    trazas += exp["traza"]
    # actividades compartidas a nivel pedido (una vez, no por ítem)
    for x in b.get("actividades_pedido") or []:
        a = codigo(x.get("act"), "actividades_pedido.act")
        if alm.vigente(T02.T_ACT, emp, a) is None:
            raise ErrorValidacion("ACTIVIDAD_INEXISTENTE", a)
        q = num(x.get("cant"), "actividades_pedido.cant", 0)
        if x.get("lote"):
            sobre = opcion(x.get("lote_sobre", "PEDIDO"), "actividades_pedido.lote_sobre", {"PEDIDO", "COMPONENTES"})
            u_lote = unidades
            if sobre == "COMPONENTES":  # unidades físicas de componentes (p.ej. kits mixtos)
                u_lote = sum((num(c.get("cant", 1), "componentes.cant", 0) for c in b.get("componentes") or []), Fraction(0)) * unidades
            lotes = ceil_frac(u_lote / num(x["lote"], "lote", 0, permitir_cero=False))
            q = q * lotes
            trazas.append(f"{a}: preparación {salida(q)} = {lotes} lotes × {x.get('cant')} (unidades {salida(u_lote)}, lote {x['lote']})")
        actividades[a] = actividades.get(a, 0) + q
    estado = "ESTIMABLE"
    if preguntas:
        estado = "NO_ESTIMABLE"
    if exp["c39_sin_descomposicion"]:
        estado = "REQUIERE_DESCOMPOSICION" if estado == "ESTIMABLE" else estado
        adv.append("componente C39 sin descomposición proyectable: costo unitario histórico no alimenta horas ni capacidad MN02")
    # recursos por actividad (dependencia física: una actividad puede demandar varios recursos)
    recursos, por_act_rec = {}, []
    for a, q in sorted(actividades.items()):
        act = alm.vigente(T02.T_ACT, emp, a)
        for x in act["datos"]["ACT_RECURSOS"]:
            qr = q * Fraction(str(x["cant"]))
            recursos[x["rec"]] = recursos.get(x["rec"], 0) + qr
            por_act_rec.append({"act": a, "rec": x["rec"], "cantidad": qr, "uni_act": act["datos"]["ACT_UNI"]})
    for m_, q in materiales.items():
        recursos[m_] = recursos.get(m_, 0) + q
    # recursos a valorizar en MN01: excluye consumo físico de componentes con costo ya valorizado
    recursos_valorizar = dict(recursos)
    for a, q in exp["act_valorizadas"].items():
        for x in alm.vigente(T02.T_ACT, emp, a)["datos"]["ACT_RECURSOS"]:
            recursos_valorizar[x["rec"]] = recursos_valorizar.get(x["rec"], 0) - q * Fraction(str(x["cant"]))
    for m_, q in exp["mat_valorizadas"].items():
        recursos_valorizar[m_] = recursos_valorizar.get(m_, 0) - q
    recursos_valorizar = {k: v for k, v in recursos_valorizar.items() if v != 0}
    # calendario/capacidad
    cal = b.get("calendario") or {}
    prog = None
    if b.get("capacidad_h_dia"):
        horas = {a: q for a, q in actividades.items()
                 if alm.vigente(T02.T_ACT, emp, a)["datos"]["ACT_UNI"] == "h"}
        prog = programar(horas, b["capacidad_h_dia"], [tuple(p) for p in b.get("precedencias") or []],
                         fecha(cal.get("inicio", b.get("corte")), "calendario.inicio"),
                         fecha_opt(b.get("fecha_solicitada"), "fecha_solicitada"),
                         cal.get("dias_semana", [0, 1, 2, 3, 4]), cal.get("feriados", []))
        if prog["estado"] != "ESTIMABLE":
            adv.append(prog["motivo"])
    else:
        adv.append("sin capacidad diaria declarada: plazo y factibilidad de fecha NO_ESTIMABLE")
    # distribución por escenarios coherentes (residuos conjuntos de la MISMA OT histórica)
    dist = None
    con_res = [l for l in lineas if "_residuos" in l]
    if con_res and len(con_res) == len(lineas):
        ots = set(con_res[0]["_ots"])
        for l in con_res[1:]:
            ots &= set(l["_ots"])
        if len(ots) >= 6:
            escen = []
            for ot in sorted(ots):
                tray = {}
                for l in con_res:
                    r = l["_residuos"][l["_ots"].index(ot)]
                    tray[l["regla"]] = max(Fraction(0), l["cantidad_neta"] + r * l["w"])
                escen.append({"ot": ot, "cantidades": tray})
            dist = {"metodo": "residuos conjuntos por OT histórica (preserva dependencia entre inductores)", "escenarios": escen,
                    "nota": "Distribución empírica de cantidades; la valoración por trayectoria se hace en T04/T17 antes de agregar."}
    for l in lineas:
        l.pop("_residuos", None)
        l.pop("_ots", None)
    nucleo = {"emp": emp, "doc": doc_cod, "corte": corte.isoformat(), "cantidad": unidades,
              "fecha_solicitada": b.get("fecha_solicitada"), "familias": b.get("familias") or [],
              "componentes": b.get("componentes") or [], "actividades_pedido": b.get("actividades_pedido") or [],
              "lineas_atr": lineas, "actividades": actividades, "materiales": materiales, "recursos": recursos,
              "actividad_recurso": por_act_rec, "recursos_valorizar": recursos_valorizar, "explosion": {"coproductos": exp["coproductos"],
                                                             "c39_sin_descomposicion": exp["c39_sin_descomposicion"],
                                                             "costo_valorizado_supuesto": exp["costo_valorizado_supuesto"]},
              "programa": prog, "precedencias": b.get("precedencias") or [], "distribucion": dist,
              "estado": estado, "preguntas": preguntas, "advertencias": adv, "trazas": trazas, "fuentes": fuentes,
              "relaciones": {"interaccion_tecnica": "Σ por ítem de términos compuestos", "dependencia_fisica": "BOM/actividades/lotes/precedencias",
                             "dependencia_estadistica": "solo distribución (residuos conjuntos), sin recargo",
                             "funcion_economica": "se aplica en T04 con condiciones T01/T02"}}
    nucleo_json = a_json(nucleo)
    h = huella(nucleo_json)
    nucleo_json["huella"] = h
    return nucleo_json


def r_documento(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("ING_EDITAR", emp)
    doc = construir_documento(ctx.almacen, emp, ctx.body, actor.cod)
    reg = ctx.almacen.guardar(T_DOC, emp, doc["doc"], doc, actor.cod, motivo="documento técnico del pedido",
                              clase_dato="SUPUESTO" if doc["estado"] == "ESTIMABLE" else "ESCENARIO")
    doc["version"] = reg["ver"]
    doc["sello"] = ctx.almacen.sellar("DOC_TECNICO", emp, {k: v for k, v in doc.items() if k != "version"}, actor.cod)
    return doc


def r_doc_get(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    if ctx.q("ver"):
        h = [x for x in ctx.almacen.historial(T_DOC, emp, ctx.params["cod"]) if str(x["ver"]) == ctx.q("ver")]
        if not h:
            raise ErrorValidacion("NO_EXISTE", "versión inexistente")
        return dict(h[0]["datos"], version=h[0]["ver"])
    f = ctx.almacen.vigente(T_DOC, emp, ctx.params["cod"])
    if f is None:
        raise ErrorValidacion("NO_EXISTE", "documento inexistente")
    return dict(f["datos"], version=f["ver"])


def r_validar_familia(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("ING_VALIDAR", emp)
    cod = codigo(ctx.body.get("cod"), "cod")
    f = ctx.almacen.vigente(T_FAM, emp, cod)
    if f is None:
        raise ErrorValidacion("FAMILIA_INEXISTENTE", cod)
    if f["usr"] == actor.cod:
        raise ErrorValidacion("SEGREGACION_FUNCIONES", "quien registra las reglas no las valida")
    d = dict(f["datos"], FAM_ESTADO="VALIDADA", FAM_VALIDADA_POR=actor.cod)
    return ctx.almacen.guardar(T_FAM, emp, cod, d, actor.cod, motivo=texto(ctx.body.get("motivo"), "motivo", 300),
                               clase_dato="CONFIGURACION", esperado_ver=f["ver"])


def r_catalogo(ctx):
    """Formulario para usuario novato: familias validadas con atributos observables y ayudas."""
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    out = []
    for f in ctx.almacen.listar(T_FAM, emp):
        d = f["datos"]
        out.append({"fam": f["cod"], "descripcion": d["FAM_DES"], "estado": d["FAM_ESTADO"],
                    "atributos": [{k: a[k] for k in ("cod", "etiqueta", "uni", "nivel", "min", "max", "requerido", "ayuda")}
                                  for a in d["FAM_ATRIBUTOS"]],
                    "reglas": [{"cod": r["cod"], "destino": r["destino"], "uni": r["uni"], "base": r["base"]} for r in d["FAM_REGLAS"]]})
    comps = [{"cte": f["cod"], "descripcion": f["datos"]["CTE_DES"], "origen": f["datos"]["CTE_ORIGEN"]}
             for f in ctx.almacen.listar(T_CTE, emp)]
    return {"familias": out, "componentes": comps}


def _val_familia_guardar(ctx, emp, cod, d):
    out = _val_familia(ctx, emp, cod, d)
    return out


RUTAS = [
    Ruta("POST", "/api/superior/ingenieria/familia", lambda c: crud_guardar(c, T_FAM, _val_familia_guardar, "ING_EDITAR", "CONFIGURACION"),
         "ING_EDITAR", "Familia con atributos observables y reglas de ingeniería (queda BORRADOR)"),
    Ruta("POST", "/api/superior/ingenieria/familia/validar", r_validar_familia, "ING_VALIDAR", "Validación técnica de reglas (otro actor)"),
    Ruta("POST", "/api/superior/ingenieria/componente", lambda c: crud_guardar(c, T_CTE, _val_componente, "ING_EDITAR", "CONFIGURACION"),
         "ING_EDITAR", "Componente con BOM/actividades/coproductos"),
    Ruta("POST", "/api/superior/ingenieria/historia", lambda c: crud_guardar(c, T_HIS, _val_historia, "ING_EDITAR", "SUPUESTO"),
         "ING_EDITAR", "OT terminada con atributos y cantidades observadas"),
    Ruta("GET", "/api/superior/ingenieria/catalogo", r_catalogo, "LEER", "Catálogo para usuario novato"),
    Ruta("POST", "/api/superior/ingenieria/documento", r_documento, "ING_EDITAR", "Documento técnico único versionado"),
    Ruta("GET", "/api/superior/ingenieria/documento/{cod}", r_doc_get, "LEER", "Consultar documento técnico (versión)"),
    Ruta("GET", "/api/superior/ingenieria/listar", lambda c: crud_listar(c, c.q("tabla", T_FAM)) if c.q("tabla", T_FAM) in
         (T_FAM, T_CTE, T_HIS, T_DOC) else (_ for _ in ()).throw(ErrorValidacion("TABLA_NO_PERMITIDA", "tabla")), "LEER", "Listar"),
]

PANEL = {
    "id": "ingenieria", "orden": "03", "titulo": "Ingeniería del pedido (ATR)",
    "descripcion": "Elija familia/componentes, complete atributos observables y obtenga el documento técnico único (cantidades, tiempos, lotes, plazo).",
    "acciones": [
        {"titulo": "Catálogo (familias y componentes)", "metodo": "GET", "ruta": "/api/superior/ingenieria/catalogo"},
        {"titulo": "Generar documento técnico", "metodo": "POST", "ruta": "/api/superior/ingenieria/documento",
         "ejemplo": {"emp": "SYN-METAL", "cod": "ENSAYO-CIRCUITO-01", "corte": "2026-01-01", "cantidad": 1,
                     "fecha_solicitada": "2026-02-20", "familias": [{"fam": "ESTRUCTURA", "items": [{"L": 2, "A": 3}, {"L": 4, "A": 5}]}],
                     "capacidad_h_dia": {"ACT-SOLD-MAQ": 8}, "calendario": {"inicio": "2026-02-02"}}},
    ],
}

"""T16 — Predicción causal granular (MN01+SUP05).

No se proyecta el costo agregado del producto: se pronostican las CAUSAS (cantidades por objeto, pedidos, inductores
externos, precios spot, TC) con identidad completa y vintages, y el costo se obtiene recorriendo el grafo físico de T13
(objeto → actividad → recurso, carga conjunta) y la ley económica C(X) de T01/T02 (fijo, mínimo, bloques
n = max(Bmin, ceil(H/K)), tramos marginales, spot, TC), para luego repartir con el ABC directo conciliado al céntimo.

Ejes separados: (1) X(t) — selección de modelo temporal por origen móvil contra el ingenuo (MAE/MASE por horizonte,
sesgo, estabilidad, cobertura, parsimonia con regla de un error estándar; admisibilidad por dominio y plausibilidad;
periodicidad solo con evidencia y ciclos completos); (2) precio/contrato/TC por vigencia y exposición; (3) C(X);
(4) incertidumbre (intervalos empíricos solo con respaldo; la simulación conjunta es T17).

Inductores: se proponen automáticamente con mecanismo físico (grafo T13) o contractual declarado, coherencia de
unidades, control de confusores (tendencia, volumen global, diferencias) y validación temporal; correlación o R² no
prueban causalidad. Una propuesta solo se ACTIVA con POL_APROBAR por un actor distinto del proponente.

Referencias nativas (preimagen C0 coincidente en REFERENCIA_NATIVA/COINCIDE_C0): prediccion_ex_ante.py (errores
multiplicativos empíricos, mínimo 6 errores, selección prequential), planeamiento/pronostico.py (origen expansivo),
comparacion_predictiva.py. Este módulo es overlay; la conexión a proyeccion*.py / inductores.py nativos queda
PENDIENTE_C0 (ver guía de integración).
"""
from __future__ import annotations

import copy
import math
from fractions import Fraction

from .nucleo.fechas import fecha, periodo, indice_mes, mes_de_indice, periodo_de, sumar_meses
from .nucleo.numeros import ErrorValidacion, a_json, codigo, num, opcion, salida, texto, centimos
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_listar
from . import t01_ambiente as T01
from . import t02_perfil as T02
from . import t13_abc as T13

T_SER, T_IND = "PRED_SERIE", "PRED_INDUCTOR"
VERSION = "T16-2.2.0"
H_MAX, PASOS_MAX, MIN_ERRORES = 6, 12, 6
ROLES = {"VENTAS", "PRODUCCION", "PEDIDOS", "INDUCTOR", "CONSUMO_RECURSO", "CANTIDAD_ACTIVIDAD", "COSTO_ACTIVIDAD",
         "PRECIO", "TIPO_CAMBIO", "RENDIMIENTO", "CAPACIDAD", "VOLUMEN_GLOBAL", "CONOCIDO_EX_ANTE", "OTRO"}
MONETARIOS = {"PEN", "USD", "EUR"}
PERIODOS_CANDIDATOS = (3, 4, 6, 12)


class _Inadmisible(Exception):
    pass


def _q(x, redondeo=None):
    """Punto pronosticado → racional exacto (6 decimales, o entero si la serie lo declara)."""
    if redondeo == "ENTERO":
        return Fraction(math.floor(x + 0.5))
    return Fraction(str(round(float(x), 6)))


# =============================================================================== series con vintages
def _val_serie(alm, emp, hoy, d):
    if not isinstance(d, dict):
        raise ErrorValidacion("ESTRUCTURA_INVALIDA", "datos de la serie: objeto")
    rol = opcion(d.get("variable"), "variable", ROLES)
    out = {"variable": rol, "unidad": codigo(d.get("unidad"), "unidad", 16), "fuente": texto(d.get("fuente"), "fuente", 200),
           "dominio": opcion(d.get("dominio", "NO_NEGATIVO"), "dominio", {"NO_NEGATIVO", "POSITIVO", "REAL"}),
           "redondeo": opcion(d["redondeo"], "redondeo", {"ENTERO"}) if d.get("redondeo") else None, "ref": {}}
    if rol in ("PRECIO", "TIPO_CAMBIO", "COSTO_ACTIVIDAD") or out["unidad"] in MONETARIOS:
        out["moneda"] = opcion(d.get("moneda"), "moneda", MONETARIOS)
    for k in ("obj", "rec", "act", "centro", "inductor"):
        if d.get("ref", {}).get(k) is not None:
            out["ref"][k] = codigo(d["ref"][k], f"ref.{k}")
    if rol in ("PRECIO", "CONSUMO_RECURSO") and "rec" not in out["ref"]:
        raise ErrorValidacion("CAMPO_REQUERIDO", f"serie {rol}: ref.rec", campo="ref")
    if rol in ("VENTAS", "PRODUCCION", "PEDIDOS") and "obj" not in out["ref"]:
        raise ErrorValidacion("CAMPO_REQUERIDO", f"serie {rol}: ref.obj", campo="ref")
    if rol == "PRECIO":
        r = alm.vigente(T01.TABLA_REC, emp, out["ref"]["rec"])
        if r is not None and r["datos"]["REC_UNI"] != out["unidad"].split("/")[-1]:
            raise ErrorValidacion("UNIDAD_INCONSISTENTE", f"precio por {out['unidad']} y recurso en {r['datos']['REC_UNI']}"
                                                          " (use moneda/unidad, p. ej. USD/kg)")
    if d.get("mecanismo") is not None:
        mc = d["mecanismo"]
        out["mecanismo"] = {"tipo": opcion(mc.get("tipo"), "mecanismo.tipo", {"CONTRACTUAL", "INGENIERIA"}),
                            "fuente": texto(mc.get("fuente"), "mecanismo.fuente", 200),
                            "recursos": [codigo(x, "mecanismo.recursos") for x in (mc.get("recursos") or [])]}
    obs, vistos = [], set()
    for i, o in enumerate(d.get("obs") or []):
        p = periodo(o.get("periodo"), f"obs[{i}].periodo")
        c = fecha(o.get("conocido"), f"obs[{i}].conocido")
        if c > hoy:
            raise ErrorValidacion("FEC_CON_FUTURA", f"obs[{i}]: conocido {c} posterior al reloj del host (no es conocimiento)")
        if (p, c) in vistos:
            raise ErrorValidacion("DUPLICADO", f"obs[{i}]: {p} ya informado con la misma fecha de conocimiento")
        vistos.add((p, c))
        v = o.get("valor")
        if v is not None:
            mn = {"NO_NEGATIVO": 0, "POSITIVO": 0, "REAL": None}[out["dominio"]]
            v = num(v, f"obs[{i}].valor", mn, permitir_cero=out["dominio"] != "POSITIVO")
            v = int(v) if v.denominator == 1 else str(v)
        obs.append({"periodo": p, "conocido": c.isoformat(), "valor": v})
    if not obs:
        raise ErrorValidacion("CAMPO_REQUERIDO", "obs: al menos una observación", campo="obs")
    out["obs"] = sorted(obs, key=lambda o: (o["periodo"], o["conocido"]))
    return out


def vista_al_corte(datos, corte):
    """Último vintage conocido al corte por periodo; None = ausencia informada (≠ cero). Sin fuga temporal."""
    v = {}
    for o in datos["obs"]:
        if fecha(o["conocido"]) <= corte:
            v[o["periodo"]] = None if o["valor"] is None else Fraction(str(o["valor"]))
    return v


def _cargar(alm, emp, cod):
    f = alm.vigente(T_SER, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"serie {cod} de {emp}", campo="serie")
    return f


# =============================================================================== estadística (float, sin dependencias)
def _media(x):
    return sum(x) / len(x)


def _sd(x):
    if len(x) < 2:
        return 0.0
    m = _media(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))


def _se_hac(d, L):
    """Error estándar de la media de diferenciales de pérdida autocorrelacionados (Newey-West, Bartlett, rezago L):
    los orígenes solapan horizontes, así que el error estándar ingenuo subestima la incertidumbre (estilo Diebold-Mariano)."""
    n = len(d)
    if n < 2:
        return None
    m = _media(d)
    g = [sum((d[t] - m) * (d[t - l] - m) for t in range(l, n)) / n for l in range(0, min(L, n - 1) + 1)]
    v = g[0] + 2 * sum((1 - l / (L + 1)) * g[l] for l in range(1, len(g)))
    v = v if v > 0 else g[0]
    return math.sqrt(v / n)


def _inv(A):
    n = len(A)
    M = [list(map(float, r)) + [1.0 if i == j else 0.0 for j in range(n)] for i, r in enumerate(A)]
    escala = max((abs(v) for r in A for v in r), default=1.0) or 1.0
    for c in range(n):
        piv = max(range(c, n), key=lambda i: abs(M[i][c]))
        if abs(M[piv][c]) < 1e-11 * escala:
            return None
        M[c], M[piv] = M[piv], M[c]
        pv = M[c][c]
        M[c] = [v / pv for v in M[c]]
        for i in range(n):
            if i != c and M[i][c] != 0:
                f = M[i][c]
                M[i] = [a - f * b for a, b in zip(M[i], M[c])]
    return [r[n:] for r in M]


def _ols(X, y):
    n, k = len(y), len(X[0])
    if n <= k - 1:
        return None
    A = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    inv = _inv(A)
    if inv is None:
        return None
    c = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    beta = [sum(inv[a][b] * c[b] for b in range(k)) for a in range(k)]
    res = [y[i] - sum(X[i][a] * beta[a] for a in range(k)) for i in range(n)]
    sse = sum(r * r for r in res)
    dof = n - k
    s2 = sse / dof if dof > 0 else float("nan")
    se = [math.sqrt(max(inv[a][a] * s2, 0.0)) if dof > 0 else float("nan") for a in range(k)]
    m = _media(y)
    sst = sum((v - m) ** 2 for v in y)
    r2 = (1 - sse / sst) if sst > 0 else None
    r2a = (1 - (1 - r2) * (n - 1) / dof) if (r2 is not None and dof > 0) else None
    return {"beta": beta, "se": se, "res": res, "sse": sse, "dof": dof, "r2": r2, "r2a": r2a, "n": n}


def _cuantil(x, q):
    """Cuantil empírico tipo 7 (interpolación lineal)."""
    s = sorted(x)
    h = (len(s) - 1) * q
    lo = math.floor(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])


def _acf_detrended(y, lag):
    n = len(y)
    f = _ols([[1.0, float(t)] for t in range(n)], y)
    r = f["res"] if f else [v - _media(y) for v in y]
    den = sum(v * v for v in r)
    if den == 0 or lag >= n:
        return 0.0
    return sum(r[t] * r[t - lag] for t in range(lag, n)) / den


# =============================================================================== familias X(t)
def _plausible(pred, y, dominio):
    lo, hi = min(y), max(y)
    rango = hi - lo
    techo = hi + 2 * rango + 0.5 * abs(_media(y)) + 1e-9
    piso = lo - 2 * rango - 0.5 * abs(_media(y)) - 1e-9
    for v in pred:
        if not math.isfinite(v):
            raise _Inadmisible("pronóstico no finito")
        if dominio in ("NO_NEGATIVO", "POSITIVO") and v < 0:
            raise _Inadmisible("extrapolación negativa en dominio no negativo")
        if dominio == "POSITIVO" and v == 0:
            raise _Inadmisible("cero en dominio positivo")
        if v > techo or v < piso:
            raise _Inadmisible("extrapolación fuera del rango plausible (curva absurda)")
    return pred


def _m_ingenuo(y, S, x=None):
    return [y[-1]] * S, {"ultimo": y[-1]}


def _m_media(y, S, x=None):
    return [_media(y)] * S, {"media": _media(y)}


def _estacional(m):
    def f(y, S, x=None):
        n = len(y)
        return [y[n - m + ((h - 1) % m)] for h in range(1, S + 1)], {"m": m}
    return f


def _m_ses(y, S, x=None):
    mejor = None
    for a in [i / 20 for i in range(1, 20)]:
        lv, sse = y[0], 0.0
        for v in y[1:]:
            sse += (v - lv) ** 2
            lv = a * v + (1 - a) * lv
        if mejor is None or sse < mejor[0] - 1e-12:
            mejor = (sse, a, lv)
    return [mejor[2]] * S, {"alfa": mejor[1], "nivel": mejor[2]}


def _m_holt(y, S, x=None):
    mejor = None
    for a in [i / 10 for i in range(1, 10)]:
        for b in [i / 10 for i in range(1, 10)]:
            lv, tr, sse = y[1], y[1] - y[0], 0.0
            for v in y[2:]:
                f = lv + tr
                sse += (v - f) ** 2
                nl = a * v + (1 - a) * (lv + tr)
                tr = b * (nl - lv) + (1 - b) * tr
                lv = nl
            if mejor is None or sse < mejor[0] - 1e-12:
                mejor = (sse, a, b, lv, tr)
    _, a, b, lv, tr = mejor
    return [lv + h * tr for h in range(1, S + 1)], {"alfa": a, "beta": b, "nivel": lv, "tendencia": tr}


def _poly(grado):
    def f(y, S, x=None):
        n = len(y)
        r = _ols([[float(t) ** g for g in range(grado + 1)] for t in range(n)], y)
        if r is None:
            raise _Inadmisible("diseño singular")
        return [sum(r["beta"][g] * float(n - 1 + h) ** g for g in range(grado + 1)) for h in range(1, S + 1)], \
            {"beta": r["beta"]}
    return f


def _m_exponencial(y, S, x=None):
    if any(v <= 0 for v in y):
        raise _Inadmisible("exponencial requiere historia positiva")
    n = len(y)
    r = _ols([[1.0, float(t)] for t in range(n)], [math.log(v) for v in y])
    if r is None:
        raise _Inadmisible("diseño singular")
    pred = [math.exp(r["beta"][0] + r["beta"][1] * (n - 1 + h)) for h in range(1, S + 1)]
    if pred[-1] > 3 * max(y):
        raise _Inadmisible("crecimiento exponencial no plausible")
    return pred, {"beta": r["beta"], "escala": "log"}


def _m_log(y, S, x=None):
    n = len(y)
    r = _ols([[1.0, math.log(t + 1.0)] for t in range(n)], y)
    if r is None:
        raise _Inadmisible("diseño singular")
    return [r["beta"][0] + r["beta"][1] * math.log(n + h) for h in range(1, S + 1)], {"beta": r["beta"]}


def _periodico(m):
    def f(y, S, x=None):
        n = len(y)
        J = 2 if (m >= 6 and n >= 3 * m) else 1

        def fila(t):
            out = [1.0, float(t)]
            for j in range(1, J + 1):
                out += [math.sin(2 * math.pi * j * t / m), math.cos(2 * math.pi * j * t / m)]
            return out
        r = _ols([fila(t) for t in range(n)], y)
        if r is None:
            raise _Inadmisible("diseño singular")
        return [sum(b * v for b, v in zip(r["beta"], fila(n - 1 + h))) for h in range(1, S + 1)], {"m": m, "armonicos": J,
                                                                                                    "beta": r["beta"]}
    return f


def _m_segmentado(y, S, x=None):
    n = len(y)
    mejor = None
    for tau in range(4, n - 3):
        a = _ols([[1.0, float(t)] for t in range(tau)], y[:tau])
        b = _ols([[1.0, float(t)] for t in range(tau, n)], y[tau:])
        if a is None or b is None:
            continue
        if mejor is None or a["sse"] + b["sse"] < mejor[0] - 1e-12:
            mejor = (a["sse"] + b["sse"], tau, b["beta"])
    if mejor is None:
        raise _Inadmisible("sin quiebre identificable")
    _, tau, beta = mejor
    return [beta[0] + beta[1] * (n - 1 + h) for h in range(1, S + 1)], {"quiebre": tau, "beta_ultimo_tramo": beta}


def _m_escalonado(y, S, x=None):
    n = len(y)
    mejor = None
    for tau in range(3, n - 2):
        ma, mb = _media(y[:tau]), _media(y[tau:])
        sse = sum((v - ma) ** 2 for v in y[:tau]) + sum((v - mb) ** 2 for v in y[tau:])
        if mejor is None or sse < mejor[0] - 1e-12:
            mejor = (sse, tau, mb)
    if mejor is None:
        raise _Inadmisible("sin escalón identificable")
    return [mejor[2]] * S, {"escalon": mejor[1], "nivel_actual": mejor[2]}


def _m_multivariable(y, S, x):
    """y = a + Σ b·x con regresores CONOCIDOS EX ANTE (plan o calendario disponible al corte, sin fuga)."""
    if not x:
        raise _Inadmisible("sin regresores conocidos ex ante")
    n = len(y)
    hist, fut = x
    r = _ols([[1.0] + [h[t] for h in hist] for t in range(n)], y)
    if r is None:
        raise _Inadmisible("diseño singular")
    return [r["beta"][0] + sum(b * f[h] for b, f in zip(r["beta"][1:], fut)) for h in range(S)], {"beta": r["beta"]}


def _catalogo(periodicos, con_x):
    """nombre → (función, n mínimo, parámetros, familia)."""
    c = {"INGENUO": (_m_ingenuo, 1, 0, "INGENUO"), "MEDIA": (_m_media, 3, 1, "MEDIA"), "SES": (_m_ses, 4, 2, "SUAVIZAMIENTO"),
         "HOLT": (_m_holt, 6, 4, "SUAVIZAMIENTO"), "LINEAL": (_poly(1), 4, 2, "TENDENCIA"),
         "CUADRATICO": (_poly(2), 8, 3, "TENDENCIA"), "EXPONENCIAL": (_m_exponencial, 5, 2, "TENDENCIA"),
         "LOGARITMICO": (_m_log, 5, 2, "TENDENCIA"), "SEGMENTADO": (_m_segmentado, 10, 5, "QUIEBRE"),
         "ESCALONADO": (_m_escalonado, 8, 3, "QUIEBRE")}
    for m in periodicos:
        c[f"INGENUO_ESTACIONAL_{m}"] = (_estacional(m), 2 * m, 1, "PERIODICO")
        c[f"PERIODICO_{m}"] = (_periodico(m), 2 * m, 4, "PERIODICO")
    if con_x:
        c["MULTIVARIABLE"] = (_m_multivariable, 3 * (1 + con_x), 1 + con_x, "MULTIVARIABLE")
    return c


def _ajustar(cat, nombre, y, S, dominio, x=None):
    f, nmin, k, fam = cat[nombre]
    if len(y) < nmin:
        raise _Inadmisible(f"historia {len(y)} < mínimo {nmin}")
    pred, par = f(y, S, x)
    return _plausible(pred, y, dominio), par


# =============================================================================== selección por origen móvil
def seleccionar(y, S, dominio, nivel=0.9, x_hist=None, x_fut=None, modelos=None):
    """Evalúa por origen móvil (h=1..S) contra el ingenuo, elige con la regla de un error estándar y construye
    intervalos empíricos (multiplicativos en series positivas) solo con ≥ MIN_ERRORES errores por horizonte."""
    n = len(y)
    periodicos = []
    acf = {}
    for m in PERIODOS_CANDIDATOS:
        if n >= 2 * m + 2:
            acf[m] = _acf_detrended(y, m)
            if acf[m] > 2 / math.sqrt(n):
                periodicos.append(m)
    cat = _catalogo(periodicos, len(x_hist) if x_hist else 0)
    if modelos:
        cat = {k: v for k, v in cat.items() if k in modelos or k == "INGENUO"}
    escala = _media([abs(y[t] - y[t - 1]) for t in range(1, n)]) if n > 1 else 0.0
    q = escala if escala > 0 else (abs(_media(y)) or 1.0)

    def xs(o, h0=0):
        if not x_hist:
            return None
        return ([h[:o] for h in x_hist], [[(h + x_fut[j])[o + k] if o + k < n else x_fut[j][o + k - n] for k in range(S)]
                                          for j, h in enumerate(x_hist)])
    errores = {}      # modelo → {o: {h: (real, pred)}}
    respaldo = {}     # modelo → orígenes en que su pronóstico era inadmisible y la política usa el ingenuo
    for nombre in ["INGENUO"] + sorted(x for x in cat if x != "INGENUO"):
        f, nmin, k, fam = cat[nombre]
        errores[nombre] = {}
        for o in range(max(nmin, 1), n):
            try:
                pred, _ = _ajustar(cat, nombre, y[:o], S, dominio, xs(o))
            except _Inadmisible as ex:
                respaldo.setdefault(nombre, []).append(f"origen {o}: {ex}")
                errores[nombre][o] = errores["INGENUO"][o]
                continue
            errores[nombre][o] = {h: (y[o + h - 1], pred[h - 1]) for h in range(1, S + 1) if o + h - 1 < n}
    filas, ref = [], errores["INGENUO"]
    for nombre, (f, nmin, k, fam) in sorted(cat.items()):
        fila = {"modelo": nombre, "familia": fam, "parametros": k, "n_minimo": nmin}
        try:
            pred, par = _ajustar(cat, nombre, y, S, dominio, (x_hist, x_fut) if x_hist else None)
            fila.update(admisible=True, pronostico=pred, ajuste=par)
        except _Inadmisible as ex:
            fila.update(admisible=False, motivo=str(ex))
        if nombre in respaldo:
            fila["origenes_con_respaldo_ingenuo"] = len(respaldo[nombre])
            fila["primer_respaldo"] = respaldo[nombre][0]
        E = errores[nombre]
        d = []
        for o, hs in sorted(E.items()):
            if o in ref and hs:
                d.append(_media([(abs(r - p) - abs(r - ref[o][h][1])) / q for h, (r, p) in hs.items()]))
        mae = {h: _media([abs(hs[h][0] - hs[h][1]) for hs in E.values() if h in hs]) for h in range(1, S + 1)
               if any(h in hs for hs in E.values())}
        ses = {h: _media([hs[h][0] - hs[h][1] for hs in E.values() if h in hs]) for h in mae}
        fila.update(n_origenes=len(d), dif_escalada_vs_ingenuo=_media(d) if d else None,
                    error_estandar=_se_hac(d, S - 1), estabilidad=_sd(d) if d else None,
                    mae_por_h=mae, sesgo_por_h=ses, mase=(_media(list(mae.values())) / q) if mae else None)
        fila["seleccionable"] = fila["admisible"] and len(d) >= MIN_ERRORES
        filas.append(fila)
    sel = [f for f in filas if f["seleccionable"]]
    ing = next(f for f in filas if f["modelo"] == "INGENUO")
    if not sel:
        return {"estado": "RESPALDO" if n >= 1 else "NO_ESTIMABLE", "modelo": "INGENUO", "pronostico": [y[-1]] * S,
                "motivo": f"sin {MIN_ERRORES} errores fuera de muestra para ningún modelo: respaldo ingenuo explícito, sin intervalos",
                "candidatos": filas, "periodicidad": {"acf": acf, "detectada": periodicos}, "escala_mase": q, "intervalos": None}
    ing["dif_escalada_vs_ingenuo"], ing["error_estandar"] = 0.0, 0.0
    best = min(sel, key=lambda f: (f["dif_escalada_vs_ingenuo"], f["parametros"], f["modelo"]))
    umbral = best["dif_escalada_vs_ingenuo"] + (best["error_estandar"] or 0.0)
    elegible = [f for f in sel if f["dif_escalada_vs_ingenuo"] <= umbral + 1e-12]
    elegido = min(elegible, key=lambda f: (f["parametros"], f["dif_escalada_vs_ingenuo"], f["modelo"]))
    E = errores[elegido["modelo"]]
    mult = dominio in ("POSITIVO", "NO_NEGATIVO") and all(p > 0 for hs in E.values() for (_, p) in hs.values()) and \
        all(v > 0 for v in elegido["pronostico"])
    a = (1 - nivel) / 2
    inter, cob_hit, cob_n = {}, 0, 0
    for h in range(1, S + 1):
        errs = [(o, (r / p) if mult else (r - p)) for o, hs in sorted(E.items()) if h in hs for (r, p) in [hs[h]]]
        if len(errs) < MIN_ERRORES:
            inter[h] = {"estado": "NO_ESTIMABLE", "motivo": f"{len(errs)} < {MIN_ERRORES} errores para h={h}"}
        else:
            lo_q, hi_q = _cuantil([e for _, e in errs], a), _cuantil([e for _, e in errs], 1 - a)
            pt = elegido["pronostico"][h - 1]
            lo, hi = (pt * lo_q, pt * hi_q) if mult else (pt + lo_q, pt + hi_q)
            trunc = dominio != "REAL" and lo < 0
            inter[h] = {"estado": "ESTIMABLE", "inferior": max(lo, 0.0) if trunc else lo, "superior": hi, "n_errores": len(errs),
                        "tipo": "MULTIPLICATIVO" if mult else "ADITIVO", "truncado_en_dominio": trunc}
        # cobertura anidada: intervalos con errores ya observados en cada origen
        for o, hs in sorted(E.items()):
            if h not in hs:
                continue
            prev = [(r / p) if mult else (r - p) for o2, hs2 in E.items() if h in hs2 and o2 + h - 1 <= o - 1
                    for (r, p) in [hs2[h]]]
            if len(prev) < MIN_ERRORES:
                continue
            r, p = hs[h]
            lo_q, hi_q = _cuantil(prev, a), _cuantil(prev, 1 - a)
            lo, hi = (p * lo_q, p * hi_q) if mult else (p + lo_q, p + hi_q)
            cob_n += 1
            cob_hit += lo - 1e-9 <= r <= hi + 1e-9
    return {"estado": "ESTIMABLE", "modelo": elegido["modelo"], "familia": elegido["familia"], "pronostico": elegido["pronostico"],
            "ajuste": elegido.get("ajuste"), "regla": "un error estándar (HAC Newey-West, rezago S−1) sobre la diferencia escalada vs ingenuo; a igualdad, menor complejidad",
            "mejor_por_error": best["modelo"], "mejora_vs_ingenuo": -best["dif_escalada_vs_ingenuo"] if best["modelo"] != "INGENUO" else 0.0,
            "promete_mejora": elegido["modelo"] != "INGENUO", "candidatos": filas, "escala_mase": q,
            "periodicidad": {"acf": acf, "umbral": 2 / math.sqrt(n), "detectada": periodicos,
                             "nota": "periodicidad solo con autocorrelación significativa y ≥ 2 ciclos completos"},
            "intervalos": inter, "nivel": nivel,
            "cobertura_anidada": {"n": cob_n, "aciertos": cob_hit, "tasa": (cob_hit / cob_n) if cob_n else None,
                                  "evaluable": cob_n >= MIN_ERRORES}}


def errores_alineados(y, S, modelo, dominio, x_hist=None, x_fut=None):
    """Errores fuera de muestra del modelo elegido por (origen, h), multiplicativos cuando procede (para T17)."""
    cat = _catalogo([int(modelo.rsplit("_", 1)[1])] if modelo.startswith(("PERIODICO_", "INGENUO_ESTACIONAL_")) else [],
                    len(x_hist) if x_hist else 0)
    n = len(y)
    out = {}
    nmin = cat[modelo][1]
    for o in range(max(nmin, 1), n):
        x = None
        if x_hist:
            x = ([h[:o] for h in x_hist], [[(h + x_fut[j])[o + k] for k in range(S)] for j, h in enumerate(x_hist)])
        try:
            pred, _ = _ajustar(cat, modelo, y[:o], S, dominio, x)
        except _Inadmisible:
            continue
        out[o] = {h: (y[o + h - 1], pred[h - 1]) for h in range(1, S + 1) if o + h - 1 < n}
    return out


# =============================================================================== pronóstico de una serie al corte
def historia(datos, corte, primer_objetivo):
    """Tramo contiguo más reciente (sin nulos) con periodo anterior al primer objetivo; nulos ≠ ceros."""
    v = vista_al_corte(datos, corte)
    lim = indice_mes(primer_objetivo)
    pers = sorted(p for p in v if indice_mes(p) < lim)
    traza = []
    if not pers:
        return [], [], ["sin historia conocida al corte"]
    tramo = []
    for p in reversed(pers):
        if v[p] is None:
            traza.append(f"ausencia informada en {p}: la historia usada empieza después (no se imputa cero)")
            break
        if tramo and indice_mes(tramo[-1]) - indice_mes(p) != 1:
            traza.append(f"periodo faltante antes de {tramo[-1]}: la historia usada empieza en {tramo[-1]}")
            break
        tramo.append(p)
    tramo.reverse()
    return tramo, [float(v[p]) for p in tramo], traza


def pronosticar(alm, emp, cod, corte, objetivos, nivel=0.9, regresores=None):
    f = _cargar(alm, emp, cod)
    d = f["datos"]
    pers, y, traza = historia(d, corte, objetivos[0])
    base = {"serie": cod, "version_serie": f["ver"], "huella_serie": f["huella"], "variable": d["variable"], "unidad": d["unidad"],
            "moneda": d.get("moneda"), "ref": d["ref"], "redondeo": d.get("redondeo"), "corte": corte.isoformat(), "objetivos": objetivos,
            "traza": traza}
    if not y:
        return dict(base, estado="NO_ESTIMABLE", motivo="sin historia conocida al corte", puntos={p: None for p in objetivos})
    paso0 = indice_mes(objetivos[0]) - indice_mes(pers[-1])
    S = indice_mes(objetivos[-1]) - indice_mes(pers[-1])
    if S > PASOS_MAX:
        return dict(base, estado="NO_ESTIMABLE", motivo=f"última observación {pers[-1]}: {S} pasos > {PASOS_MAX}",
                    puntos={p: None for p in objetivos})
    x_hist = x_fut = None
    if regresores:
        x_hist, x_fut = [], []
        for rc in regresores:
            rd = _cargar(alm, emp, rc)["datos"]
            if rd["variable"] != "CONOCIDO_EX_ANTE":
                raise ErrorValidacion("REGRESOR_INVALIDO", f"{rc}: solo regresores CONOCIDO_EX_ANTE (sin fuga temporal)")
            rv = vista_al_corte(rd, corte)
            futuros = [mes_de_indice(indice_mes(pers[-1]) + h) for h in range(1, S + 1)]
            if any(rv.get(p) is None for p in pers + futuros):
                raise ErrorValidacion("REGRESOR_INCOMPLETO", f"{rc}: sin valor conocido al corte para todos los periodos")
            x_hist.append([float(rv[p]) for p in pers])
            x_fut.append([float(rv[p]) for p in futuros])
    r = seleccionar(y, S, d["dominio"], nivel, x_hist, x_fut)
    puntos, inter = {}, {}
    for p in objetivos:
        h = indice_mes(p) - indice_mes(pers[-1])
        puntos[p] = _q(r["pronostico"][h - 1], d.get("redondeo"))
        if r.get("intervalos"):
            inter[p] = dict(r["intervalos"][h], h=h)
    out = dict(base, estado=r["estado"], modelo=r["modelo"], puntos=puntos, intervalos=inter or None,
               historia={"desde": pers[0], "hasta": pers[-1], "n": len(pers)}, pasos={"desde": paso0, "hasta": S},
               seleccion={k: v for k, v in r.items() if k not in ("pronostico", "intervalos")})
    if r["estado"] == "RESPALDO":
        out["motivo"] = r["motivo"]
    out["_eval"] = {"y": y, "S": S, "dominio": d["dominio"], "x_hist": x_hist, "x_fut": x_fut, "ultimo": pers[-1]}
    return out


# =============================================================================== inductores: propuesta fundamentada
def _camino_fisico(m, rec, ref):
    """Mecanismo físico en el grafo T13 entre el candidato y el recurso objetivo."""
    if "act" in ref:
        a = m["actividades"].get(ref["act"])
        if a and any(k["rec"] == rec for k in a["consumos"]):
            return f"actividad {ref['act']} consume {rec} (grafo T13)"
        return None
    if "obj" in ref:
        o = m["objetos"].get(ref["obj"])
        if not o:
            return None
        if any(k["rec"] == rec for k in o["materiales"]):
            return f"objeto {ref['obj']} consume {rec} como material"
        for r in o["receta"]:
            if any(k["rec"] == rec for k in m["actividades"][r["act"]]["consumos"]):
                return f"objeto {ref['obj']} → {r['act']} → {rec}"
        for k in o["componentes"]:
            c = _camino_fisico(m, rec, {"obj": k["obj"]})
            if c:
                return f"objeto {ref['obj']} → componente {c}"
        return None
    if "inductor" in ref:
        for oc, o in m["objetos"].items():
            for r in o["receta"]:
                if r.get("inductor") == ref["inductor"] and any(k["rec"] == rec for k in m["actividades"][r["act"]]["consumos"]):
                    return f"inductor externo {ref['inductor']} → {r['act']} ({oc}) → {rec}"
    return None


def _t(coef, se):
    return coef / se if se and se > 0 else (math.inf if coef > 0 else -math.inf)


def evaluar_candidato(y, x, z_tend=True, vol=None, rezagos=(0, 1, 2)):
    """Relación y ~ x con rezago, controles de confusión y validación temporal un paso (x realizado)."""
    mejor = None
    for L in rezagos:
        yy, xx = y[L:], x[:len(x) - L] if L else x
        vv = (vol[L:] if vol else None)
        n = len(yy)
        if n < 8:
            continue
        r = _ols([[1.0, v] for v in xx], yy)
        r0 = _ols([[v] for v in xx], yy)
        if r is None or r0 is None:
            continue
        b, se = r["beta"][1], r["se"][1]
        rt = _ols([[1.0, v, float(t)] for t, v in enumerate(xx)], yy)
        t_tend = _t(rt["beta"][1], rt["se"][1]) if rt else None
        dy = [yy[i] - yy[i - 1] for i in range(1, n)]
        dx = [xx[i] - xx[i - 1] for i in range(1, n)]
        rd = _ols([[1.0, v] for v in dx], dy)
        t_dif = _t(rd["beta"][1], rd["se"][1]) if rd else None
        t_vol = None
        if vv:
            rv = _ols([[1.0, v, w] for v, w in zip(xx, vv)], yy)
            t_vol = _t(rv["beta"][1], rv["se"][1]) if rv else None
        e_ind, e_ing = [], []
        for o in range(6, n):
            ro = _ols([[1.0, v] for v in xx[:o]], yy[:o])
            if ro is None:
                continue
            e_ind.append(abs(yy[o] - (ro["beta"][0] + ro["beta"][1] * xx[o])))
            e_ing.append(abs(yy[o] - yy[o - 1]))
        mae_i = _media(e_ind) if e_ind else None
        mae_n = _media(e_ing) if e_ing else None
        t_int = _t(r["beta"][0], r["se"][0])
        c = {"rezago": L, "n": n, "b": b, "se_b": se, "t_b": _t(b, se), "a": r["beta"][0], "t_a": t_int,
             "b_por_origen": r0["beta"][0], "r2_ajustado": r["r2a"], "t_b_con_tendencia": t_tend, "t_b_en_diferencias": t_dif,
             "t_b_con_volumen_global": t_vol, "mae_oos": mae_i, "mae_oos_ingenuo": mae_n, "n_oos": len(e_ind)}
        if mejor is None or (mae_i is not None and (mejor["mae_oos"] is None or mae_i < mejor["mae_oos"])):
            mejor = c
    return mejor


def proponer_inductores(alm, emp, objetivo, candidatos, corte, modelo_abc=None, volumen=None):
    fo = _cargar(alm, emp, objetivo)["datos"]
    if fo["variable"] not in ("CONSUMO_RECURSO", "COSTO_ACTIVIDAD"):
        raise ErrorValidacion("OBJETIVO_INVALIDO", "objetivo: serie CONSUMO_RECURSO (física) o COSTO_ACTIVIDAD")
    rec = fo["ref"].get("rec")
    m = T13.cargar(alm, emp, modelo_abc)["datos"] if modelo_abc else None
    vo = vista_al_corte(fo, corte)
    vol = vista_al_corte(_cargar(alm, emp, volumen)["datos"], corte) if volumen else None
    filas = []
    for cc in candidatos:
        fc = _cargar(alm, emp, cc)["datos"]
        vc = vista_al_corte(fc, corte)
        comunes = sorted(p for p in vo if vo[p] is not None and vc.get(p) is not None and (vol is None or vol.get(p) is not None))
        fila = {"candidato": cc, "unidad": fc["unidad"], "ref": fc["ref"], "n_comun": len(comunes)}
        # mecanismo antes que estadística: sin mecanismo, ningún R² vuelve causal a un candidato
        if fc["variable"] == "VOLUMEN_GLOBAL" or fc["unidad"] in MONETARIOS:
            fila.update(mecanismo="FACTOR_GLOBAL", texto_mecanismo="factor global de ventas/volumen: no es inductor de un recurso")
        elif fc["ref"].get("rec") == rec:
            fila.update(mecanismo="TAUTOLOGICO", texto_mecanismo="el candidato es el propio recurso")
        else:
            cam = _camino_fisico(m, rec, fc["ref"]) if (m and rec) else None
            mc = fc.get("mecanismo")
            if cam:
                fila.update(mecanismo="FISICO_GRAFO", texto_mecanismo=cam)
            elif mc and (not mc["recursos"] or rec in mc["recursos"]):
                fila.update(mecanismo=f"DECLARADO_{mc['tipo']}", texto_mecanismo=mc["fuente"])
            else:
                fila.update(mecanismo="SIN_MECANISMO", texto_mecanismo="sin vínculo físico ni contractual declarado")
        ev = evaluar_candidato([float(vo[p]) for p in comunes], [float(vc[p]) for p in comunes],
                               vol=[float(vol[p]) for p in comunes] if vol else None) if len(comunes) >= 8 else None
        fila["estadistica"] = ev
        motivos = []
        if ev is None:
            motivos.append("menos de 8 periodos comunes conocidos al corte")
        else:
            if not (ev["b"] > 0 and ev["t_b"] >= 2):
                motivos.append("pendiente no positiva o no significativa (t < 2)")
            if ev["t_b_con_tendencia"] is not None and ev["t_b_con_tendencia"] < 2:
                motivos.append("CONFUNDIDO_TENDENCIA: pierde significancia al controlar el tiempo")
            if ev["t_b_en_diferencias"] is not None and ev["t_b_en_diferencias"] < 2:
                motivos.append("ESPURIO: sin relación en diferencias")
            if ev["t_b_con_volumen_global"] is not None and ev["t_b_con_volumen_global"] < 2:
                motivos.append("CONFUNDIDO_VOLUMEN: pierde significancia al controlar el volumen global")
            if ev["mae_oos"] is None or ev["n_oos"] < MIN_ERRORES or not ev["mae_oos"] < ev["mae_oos_ingenuo"]:
                motivos.append("no mejora fuera de muestra al ingenuo")
        if fila["mecanismo"] in ("FACTOR_GLOBAL", "TAUTOLOGICO"):
            fila["evidencia"] = "RECHAZADO"
        elif fila["mecanismo"] == "SIN_MECANISMO":
            fila["evidencia"] = "SIN_MECANISMO" + ("_CORRELACION_NO_CAUSAL" if ev and ev["t_b"] >= 2 else "")
        else:
            fila["evidencia"] = "SUSTENTADO" if not motivos else ("DEBIL" if ev and ev["b"] > 0 else "NO_SUSTENTADO")
        fila["motivos"] = motivos
        if fila["evidencia"] == "SUSTENTADO":
            ley_mixta = ev["t_a"] is not None and abs(ev["t_a"]) >= 2
            fila["activable"] = ("act" in fc["ref"]) and not ley_mixta and ev["rezago"] == 0
            fila["ley"] = "MIXTA (intercepto significativo: consumo fijo a modelar como actividad E/A)" if ley_mixta \
                else "PROPORCIONAL (intensidad por unidad de actividad)"
            fila["intensidad"] = ev["b_por_origen"] if not ley_mixta else ev["b"]
        filas.append(fila)
    sus = sorted([f for f in filas if f["evidencia"] == "SUSTENTADO"], key=lambda f: (f["estadistica"]["mae_oos"], f["candidato"]))
    return {"objetivo": objetivo, "rec": rec, "unidad": fo["unidad"], "corte": corte.isoformat(), "modelo_abc": modelo_abc,
            "candidatos": filas, "propuesta": sus[0]["candidato"] if sus else None,
            "decision": f"proponer {sus[0]['candidato']}" if sus else "abstención: ningún candidato con mecanismo y evidencia temporal",
            "activa_sin_aprobacion": False,
            "nota": "Correlación o R² no prueban causalidad: se exige mecanismo físico/contractual, control de confusores y "
                    "mejora fuera de muestra. La activación exige POL_APROBAR de un actor distinto."}


def inductores_activos(alm, emp, modelo_abc):
    return [f for f in alm.listar(T_IND, emp) if f["datos"].get("estado") == "ACTIVO" and f["datos"].get("modelo_abc") == modelo_abc]


def aplicar_inductores(m, activos):
    """Copia del modelo con la intensidad aprobada (act→rec); sin aprobación el estándar declarado no se toca."""
    m = copy.deepcopy(m)
    traza = []
    for f in activos:
        d = f["datos"]
        a = m["actividades"].get(d["act"])
        if a is None:
            continue
        for k in a["consumos"]:
            if k["rec"] == d["rec"]:
                traza.append(f"{d['act']}→{d['rec']}: intensidad {k['cant']} → {d['intensidad']} (inductor {f['cod']} aprobado por {d['aprobador']})")
                k["cant"] = d["intensidad"]
    return m, traza


# =============================================================================== ley de respuesta C(X) y valoración
def _condicion(alm, emp, rec, p, esc, corte, cache):
    """Función T02 y condición T01 del recurso×periodo×escenario×corte (no dependen de X: se resuelven una vez)."""
    k = (rec, p, esc, corte)
    if cache is not None and k in cache:
        return cache[k]
    r = (T02._funcion_vigente(alm, emp, rec, corte), T01.resolver_condicion(alm, emp, rec, p, esc, corte))
    if cache is not None:
        cache[k] = r
    return r


def _valorar(alm, emp, rec, q, p, esc, corte, precio=None, cache=None):
    """C(X) con T01/T02 (misma semántica que T02.valorar_recurso para CONDICION_T01); un precio pronosticado
    reemplaza solo un spot de proyección, nunca un contrato vigente ni un escenario declarado."""
    fun, cond = _condicion(alm, emp, rec, p, esc, corte, cache)
    nota = None
    if fun and fun["datos"]["FUN_TIPO"] != "CONDICION_T01":
        return T02.valorar_recurso(alm, emp, rec, q, p, esc, corte), \
            ("función declarada T02: precio pronosticado no aplicable" if precio else None)
    if precio is not None:
        if cond["estado"] != "ESTIMABLE" or cond["regimen"] != "SPOT_PROYECCION":
            nota = f"régimen {cond['regimen']}: el precio pronosticado no reemplaza contrato/escenario declarado"
        else:
            cond = copy.deepcopy(cond)
            cond["tarifa"] = precio["tarifa"]
            cond["regimen"] = "SPOT_PRONOSTICO_T16"
            cond["traza"] = cond["traza"] + [precio["traza"]]
            cond["fuentes"] = cond["fuentes"] + [{"fuente": precio["traza"]}]
    v = T01.costo_condicion(cond, q)
    return {"estado": v["estado"], "costo": v.get("costo"), "detalle": v.get("detalle", []), "regimen": cond["regimen"],
            "motivo": v.get("motivo") or cond.get("motivo"), "fuentes": cond["fuentes"], "funcion": "CONDICION_T01",
            "cond": cond}, nota


def _comportamiento(det):
    c = {x["concepto"] for x in det or []}
    if "bloques" in c:
        return "ESCALONADO"
    if "tramo" in c:
        return "TRAMOS_MARGINALES"
    if "tarifa" in c and any(x.get("minimo_no_consumido") for x in det) or ("tarifa" in c and "monto_fijo" in c):
        return "MIXTO_MINIMO"
    if "tarifa" in c or "excedente_spot" in c or "variable" in c:
        return "VARIABLE"
    if c <= {"monto_fijo", "fijo"} and c:
        return "FIJO"
    return "OTRO" if c else "SIN_COSTO"


def ley_respuesta(alm, emp, rec, X, p, esc, corte, precio, por_objeto, cache=None):
    v, nota = _valorar(alm, emp, rec, X, p, esc, corte, precio, cache)
    out = {"rec": rec, "X": X, "estado": v["estado"], "costo": v.get("costo"), "regimen": v.get("regimen"),
           "motivo": v.get("motivo"), "nota_precio": nota, "comportamiento": _comportamiento(v.get("detalle"))}
    if v["estado"] != "ESTIMABLE":
        return out, v
    v1, _ = _valorar(alm, emp, rec, X + 1, p, esc, corte, precio, cache)
    v0, _ = _valorar(alm, emp, rec, Fraction(0), p, esc, corte, precio, cache)
    out["costo_marginal_mas_1"] = (v1["costo"] - v["costo"]) if v1["estado"] == "ESTIMABLE" else None
    out["restriccion_mas_1"] = v1["estado"] if v1["estado"] != "ESTIMABLE" else None
    out["costo_con_X_cero"] = v0.get("costo") if v0["estado"] == "ESTIMABLE" else None
    blq = next((x for x in v.get("detalle") or [] if x["concepto"] == "bloques"), None)
    if blq:
        cap = blq["capacidad_contratada"] / blq["bloques"] if blq["bloques"] else None
        out.update(bloques=blq["bloques"], holgura=blq["holgura"], umbral_siguiente_bloque=blq["capacidad_contratada"])
        if cap:
            ais = sum(max(1, -((-q) // cap)) for q in (por_objeto or {}).values() if q > 0)
            out["bloques_si_cada_objeto_aislado"] = ais
            out["nota_bloques"] = "carga conjunta agregada antes de activar bloques; la suma por objeto aislado duplicaría bloques"
    tr = [x for x in v.get("detalle") or [] if x["concepto"] == "tramo"]
    if tr:
        out["tramo_marginal"] = {"desde": tr[-1]["desde"], "tarifa": tr[-1]["tarifa"]}
    return out, v


def _precio_pronosticado(alm, emp, rec, p, corte, esc, pron, valores):
    """Precio spot pronosticado en moneda original, convertido una sola vez con TC conocido al corte o pronosticado."""
    s = pron.get(("PRECIO", rec))
    if not s:
        return None, None
    pt = (valores or {}).get(s["serie"], {}).get(p, s["puntos"].get(p))
    if pt is None:
        return None, f"precio {rec} {p} NO_ESTIMABLE"
    mon = s.get("moneda") or T01._mon_fun(alm, emp)
    fun = T01._mon_fun(alm, emp)
    if mon == fun:
        return {"tarifa": pt, "traza": f"precio pronosticado {s['serie']} ({s['modelo']}) {salida(pt)} {mon}"}, None
    tcs = pron.get(("TIPO_CAMBIO", mon))
    if tcs:
        tc = (valores or {}).get(tcs["serie"], {}).get(p, tcs["puntos"].get(p))
        origen = f"TC pronosticado {tcs['serie']}"
    else:
        adf, _ = T01.conocido_al_corte(alm, T01.TABLA_ADF, emp, corte)
        glob = [f for f in adf if not f["datos"].get("ADF_REC")]
        tc, _f = T01._valor_serie(glob, "TIPO_CAMBIO", f"TC_{mon}_{fun}", p, esc)
        origen = "TC declarado en T01"
    if tc is None:
        return None, f"moneda sin TC: {mon}→{fun} en {p} (no se convierte ni se supone 1)"
    return {"tarifa": pt * tc, "traza": f"precio pronosticado {s['serie']} {salida(pt)} {mon} × {origen} {salida(tc)} (conversión única)"}, None


# =============================================================================== predicción física granular
def _valor_spec(v, cod_pron, p, valores):
    if isinstance(v, dict):
        x = v.get(p)
        return None if x is None else num(x, f"declarado.{p}", 0)
    s = cod_pron.get(v)
    if s is None:
        return None
    return (valores or {}).get(v, {}).get(p, s["puntos"].get(p))


def pronosticos_de(alm, emp, spec, corte, periodos, nivel=0.9):
    """Pronostica cada serie referida por la especificación (una sola vez; T17 reutiliza estos objetos)."""
    cods = set()
    for o, x in (spec.get("objetos") or {}).items():
        for k in ("ventas", "pedidos"):
            if isinstance(x.get(k), str):
                cods.add(x[k])
        for v in (x.get("inductores") or {}).values():
            if isinstance(v, str):
                cods.add(v)
    for v in (spec.get("precios") or {}).values():
        cods.add(v)
    for v in (spec.get("tc") or {}).values():
        cods.add(v)
    out, por_rol = {}, {}
    for c in sorted(cods):
        r = pronosticar(alm, emp, codigo(c, "serie"), corte, periodos, nivel, (spec.get("regresores") or {}).get(c))
        out[c] = r
    for rec, c in (spec.get("precios") or {}).items():
        por_rol[("PRECIO", rec)] = out[c]
    for mon, c in (spec.get("tc") or {}).items():
        por_rol[("TIPO_CAMBIO", mon)] = out[c]
    return out, por_rol


def plan_desde(m, spec, periodos, pron, valores):
    """Plan físico T13 desde pronósticos/declarados y la política de inventario EXPLÍCITA."""
    plan = {"objetos": {}}
    traza = []
    pol = spec.get("politica_inventario") or {}
    for o, x in sorted((spec.get("objetos") or {}).items()):
        if o not in m["objetos"]:
            raise ErrorValidacion("OBJETO_INEXISTENTE", f"objetos.{o} no existe en el modelo T13")
        mo = m["objetos"][o]
        po = {}
        ii = None
        pi = pol.get(o)
        if mo["relacion"] == "INVENTARIO_EXPLICITO":
            if not pi:
                raise ErrorValidacion("POLITICA_INVENTARIO_REQUERIDA", f"{o}: ventas ≠ producción por defecto; declarar politica_inventario")
            texto(pi.get("fuente"), f"politica_inventario.{o}.fuente", 200)
            tipo = opcion(pi.get("tipo"), f"politica_inventario.{o}.tipo", {"INVENTARIO_CONSTANTE", "COBERTURA"})
            ii = num(pi.get("inventario_inicial", pi.get("nivel")), f"politica_inventario.{o}.inventario_inicial", 0)
        for p in periodos:
            e = {}
            v = _valor_spec(x.get("ventas"), pron, p, valores)
            if v is None:
                continue      # ausencia: T13 la declarará NO_ESTIMABLE (no cero)
            aj = ((spec.get("ajustes_ventas") or {}).get(o) or {}).get(p)
            if aj is not None:
                v = v + num(aj, f"ajustes_ventas.{o}.{p}")
                if v < 0:
                    raise ErrorValidacion("AJUSTE_INVALIDO", f"ajustes_ventas.{o}.{p}: ventas negativas")
            e["ventas"] = v
            if ii is not None:
                if tipo == "INVENTARIO_CONSTANTE":
                    fi = ii
                else:
                    fi = num(pi.get("meses"), f"politica_inventario.{o}.meses", 0) * v
                e["inventario_inicial"], e["inventario_final"] = ii, fi
                ii = fi
            if x.get("pedidos") is not None:
                pd = _valor_spec(x["pedidos"], pron, p, valores)
                if pd is not None:
                    e["pedidos"] = pd
            for ind, sv in (x.get("inductores") or {}).items():
                iv = _valor_spec(sv, pron, p, valores)
                if iv is not None:
                    e.setdefault("inductores", {})[ind] = iv
            po[p] = e
        plan["objetos"][o] = po
        if pi:
            traza.append(f"{o}: política de inventario {pi['tipo']} ({pi['fuente']})")
    if spec.get("precios_venta"):
        plan["precios"] = {o: {p: num(v, f"precios_venta.{o}.{p}", 0) for p, v in s.items()} for o, s in spec["precios_venta"].items()}
    return plan, traza


def proyectar(alm, emp, m, spec, corte, periodos, esc, pron, por_rol, valores=None, montos=None, cache=None):
    """Plan → T13 inverso (identidad por objeto, carga conjunta) → C(X) por recurso → T13 directo → conciliación."""
    plan, traza = plan_desde(m, spec, periodos, pron, valores)
    inv = T13.recorrido_inverso(m, plan, periodos)
    res = []
    for p in periodos:
        ip = inv[p]
        fila = {"periodo": p, "plan": plan["objetos"] and {o: v.get(p) for o, v in plan["objetos"].items()}}
        if ip["estado"] != "ESTIMABLE":
            res.append(dict(fila, estado="NO_ESTIMABLE", motivos=ip["motivos"]))
            continue
        pools, leyes = {}, {}
        for rec, x in sorted(m["recursos"].items()):
            uso = ip["total_recursos"].get(rec, Fraction(0))
            if montos and rec in montos:
                mt = montos[rec].get(p) if isinstance(montos[rec], dict) else montos[rec]
                pools[rec] = {"estado": "ESTIMABLE" if mt is not None else "NO_ESTIMABLE", "costo": None if mt is None else num(mt, "montos"),
                              "uso": uso, "capacidad": T13._F(x["capacidad"]) if x.get("capacidad") else None, "regimen": "MONTO_DECLARADO"}
                continue
            precio, motivo = _precio_pronosticado(alm, emp, x["rec_t01"], p, corte, esc, por_rol, valores)
            if motivo:
                pools[rec] = {"estado": "NO_ESTIMABLE", "motivo": motivo, "uso": uso}
                leyes[rec] = {"rec": rec, "X": uso, "estado": "NO_ESTIMABLE", "motivo": motivo}
                continue
            ley, v = ley_respuesta(alm, emp, x["rec_t01"], uso, p, esc, corte, precio, ip["recursos_por_objeto"].get(rec), cache)
            ley["incertidumbre_cantidad"] = "SIN_DEMANDA" if uso == 0 else "PRONOSTICADA"
            cl = (v.get("cond") or {}).get("clase_resultado")
            ley["incertidumbre_precio"] = "PRONOSTICADO_T16" if precio and v.get("regimen") == "SPOT_PRONOSTICO_T16" else \
                {"COMPROMISO": "CONOCIDO_CONTRACTUAL", "ESCENARIO": "ESCENARIO_DECLARADO"}.get(cl, "SUPUESTO_DECLARADO")
            leyes[rec] = ley
            if v["estado"] != "ESTIMABLE":
                pools[rec] = {"estado": v["estado"], "motivo": v.get("motivo"), "uso": uso}
                continue
            cap = T13._F(x["capacidad"]) if x.get("capacidad") else T13.capacidad_de_valoracion(v)
            pools[rec] = {"estado": "ESTIMABLE", "costo": v["costo"], "uso": uso, "capacidad": cap, "regimen": v.get("regimen")}
        try:
            d = T13.recorrido_directo(T13.modelo_del_periodo(m, plan, p), ip, pools, p, plan)
        except T13.NoEstimable as ex:
            d = {"estado": "NO_ESTIMABLE", "motivos": [str(ex)]}
        fila.update(estado=d["estado"], fisico={"objetos": ip["objetos"], "actividades": ip["actividades"],
                                                 "total_recursos": ip["total_recursos"], "recursos_por_objeto": ip["recursos_por_objeto"]},
                    leyes=leyes, pools={r: {k: v for k, v in x.items() if k in ("estado", "costo", "uso", "capacidad", "regimen", "motivo")}
                                        for r, x in pools.items()},
                    abc={k: d.get(k) for k in ("objetos", "ocioso", "no_asignado", "saldos", "conciliacion", "tasas", "no_estimables", "motivos")})
        res.append(fila)
    return {"plan_traza": traza, "periodos": res}


def prediccion_fisica(alm, emp, b, corte, valores=None, pron=None):
    """Punto de entrada reutilizable (T12/T17): pronósticos + proyección física y económica."""
    mcod = codigo(b.get("modelo"), "modelo")
    fm = T13.cargar(alm, emp, mcod)
    esc = codigo(b.get("escenario", "BASE"), "escenario")
    desde = periodo(b["desde"], "desde") if b.get("desde") else sumar_meses(periodo_de(corte), 1)
    if indice_mes(desde) <= indice_mes(periodo_de(corte)):
        raise ErrorValidacion("HORIZONTE_INVALIDO", "desde debe ser posterior al mes del corte (sin fuga temporal)")
    H = int(num(b.get("horizonte", H_MAX), "horizonte", 1, H_MAX))
    periodos = [sumar_meses(desde, i) for i in range(H)]
    if pron is None:
        pron = pronosticos_de(alm, emp, b, corte, periodos, float(num(b.get("nivel", "0.9"), "nivel", "0.5", "0.99")))
    series, por_rol = pron
    activos = inductores_activos(alm, emp, mcod)
    m, tr_ind = aplicar_inductores(fm["datos"], activos)
    proy = proyectar(alm, emp, m, b, corte, periodos, esc, series, por_rol, valores, b.get("montos"), {})
    tot, est = Fraction(0), "COMPLETO"
    for x in proy["periodos"]:
        c = (x.get("abc") or {}).get("conciliacion")
        if c is None:
            est = "PARCIAL"
        else:
            tot += c["origen"]
            if x["estado"] != "ESTIMABLE":
                est = "PARCIAL"
    return {"version": VERSION, "emp": emp, "modelo": mcod, "version_modelo": fm["ver"], "huella_modelo": fm["huella"],
            "corte": corte.isoformat(), "emision": corte.isoformat(), "escenario": esc, "periodos_objetivo": periodos,
            "inductores_activos": [{"cod": f["cod"], "ver": f["ver"]} for f in activos], "traza_inductores": tr_ind,
            "series": {c: {k: v for k, v in s.items() if k != "_eval"} for c, s in series.items()},
            "proyeccion": proy, "costo_total_horizonte": tot if est == "COMPLETO" else None, "estado_horizonte": est,
            "costo_total_parcial": tot,
            "separacion": "X(t) por serie (selección fuera de muestra) ≠ C(X) contractual T01/T02 ≠ reparto ABC T13; "
                          "intervalos de serie con respaldo empírico; distribución conjunta en T17",
            "nota": "overlay: proyeccion*.py/inductores.py nativos PENDIENTE_C0"}


# =============================================================================== adaptador para T12
def _fuente_t12(alm, emp, spec, base_m, periodos, corte, esc):
    s = alm.leer_sello(spec.get("sello") or "")
    if s is None or s["tipo"] != "PREDICCION_T16" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "predicción T16 sellada inexistente para la empresa", campo="escenarios")
    c = s["contenido"]
    mapa = spec.get("objetos") or {}
    m = copy.deepcopy(base_m)
    por_p = {x["periodo"]: x for x in c["proyeccion"]["periodos"]}
    traza = [f"predicción T16 {s['huella'][:12]} emitida al {c['emision']} (modelo {c['modelo']} v{c['version_modelo']})"]
    for obj in m["objetos"]:
        o13 = mapa.get(obj, obj)
        for p in periodos:
            x = por_p.get(p)
            if x is None:
                raise ErrorValidacion("FUERA_DE_HORIZONTE", f"{p} fuera del horizonte de la predicción T16", campo="escenarios")
            fo = ((x.get("fisico") or {}).get("objetos") or {}).get(o13)
            if fo is None:
                if x.get("estado") == "NO_ESTIMABLE":
                    m["objetos"][obj]["OBJ_DEM"].pop(p, None)
                    traza.append(f"{obj} {p}: predicción NO_ESTIMABLE ({'; '.join(x.get('motivos') or [])})")
                continue
            m["objetos"][obj]["OBJ_DEM"][p] = fo["buenas"]
        traza.append(f"{obj}: producción buena pronosticada desde T16 ({o13})")
    return m, {"tipo": "PREDICCION_T16", "traza": traza, "clase": "PRONOSTICO_PUNTUAL",
               "probabilidad": "NO_APLICA: punto pronosticado; la distribución conjunta la aporta T17", "corte": c["corte"]}


def iniciar(app):
    try:
        from . import t12_impacto as T12
    except ImportError:
        return
    T12.registrar_fuente_futuro("PREDICCION_T16", _fuente_t12)


# =============================================================================== rutas
def r_serie(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PRONOSTICAR", emp)
    b = ctx.body
    if b.get("clase_dato") == "REAL":
        raise ErrorValidacion("REAL_NO_ADMITIDO", "el overlay no publica REAL")
    datos = _val_serie(ctx.almacen, emp, T01._hoy(ctx), b.get("datos"))
    return ctx.almacen.guardar(T_SER, emp, codigo(b.get("cod"), "cod"), datos, actor.cod, motivo=texto(b.get("motivo"), "motivo", 300, False),
                               clase_dato="SUPUESTO", esperado_ver=b.get("esperado_ver"))


def r_pronosticar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PRONOSTICAR", emp)
    b = ctx.body
    corte = fecha(b.get("corte"), "corte")
    desde = periodo(b["desde"], "desde") if b.get("desde") else sumar_meses(periodo_de(corte), 1)
    if indice_mes(desde) <= indice_mes(periodo_de(corte)):
        raise ErrorValidacion("HORIZONTE_INVALIDO", "desde debe ser posterior al mes del corte")
    H = int(num(b.get("horizonte", H_MAX), "horizonte", 1, H_MAX))
    pers = [sumar_meses(desde, i) for i in range(H)]
    series = b.get("series") or []
    if not series:
        raise ErrorValidacion("CAMPO_REQUERIDO", "series", campo="series")
    nivel = float(num(b.get("nivel", "0.9"), "nivel", "0.5", "0.99"))
    out = []
    for s in series:
        r = pronosticar(ctx.almacen, emp, codigo(s, "series"), corte, pers, nivel, (b.get("regresores") or {}).get(s))
        r.pop("_eval", None)
        out.append(r)
    res = a_json({"version": VERSION, "emp": emp, "corte": corte.isoformat(), "periodos": pers, "pronosticos": out})
    return dict(res, sello=ctx.almacen.sellar("PRONOSTICO_SERIES_T16", emp, res, actor.cod))


def r_fisica(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PRONOSTICAR", emp)
    corte = fecha(ctx.body.get("corte"), "corte")
    res = a_json(prediccion_fisica(ctx.almacen, emp, ctx.body, corte))
    return dict(res, sello=ctx.almacen.sellar("PREDICCION_T16", emp, res, actor.cod))


def r_proponer(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("PRONOSTICAR", emp)
    b = ctx.body
    corte = fecha(b.get("corte"), "corte")
    r = proponer_inductores(ctx.almacen, emp, codigo(b.get("objetivo"), "objetivo"), [codigo(c, "candidatos") for c in b.get("candidatos") or []],
                            corte, b.get("modelo_abc"), b.get("volumen_global"))
    res = a_json(r)
    sello = ctx.almacen.sellar("INDUCTOR_EVALUACION_T16", emp, res, actor.cod)
    if r["propuesta"]:
        f = next(x for x in r["candidatos"] if x["candidato"] == r["propuesta"])
        cod = codigo(b.get("cod") or f"IND-{r['objetivo']}", "cod")
        datos = {"estado": "PROPUESTO", "objetivo": r["objetivo"], "rec": r["rec"], "candidato": f["candidato"],
                 "act": f["ref"].get("act"), "modelo_abc": r["modelo_abc"], "activable": f["activable"], "ley": f["ley"],
                 "intensidad": str(round(float(f["intensidad"]), 6)), "mecanismo": f["texto_mecanismo"], "evidencia_sello": sello,
                 "proponente": actor.cod, "corte": r["corte"]}
        res["registro"] = ctx.almacen.guardar(T_IND, emp, cod, datos, actor.cod, motivo="propuesta automática de inductor",
                                              clase_dato="SUPUESTO")
    return dict(res, sello=sello)


def r_aprobar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("POL_APROBAR", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    f = ctx.almacen.vigente(T_IND, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"propuesta de inductor {cod}")
    d = dict(f["datos"])
    if d["estado"] != "PROPUESTO":
        raise ErrorValidacion("ESTADO_INVALIDO", f"{cod} está {d['estado']}")
    if d["proponente"] == actor.cod:
        raise ErrorValidacion("SEGREGACION_REQUERIDA", "quien propone no aprueba")
    dec = opcion(b.get("decision"), "decision", {"APROBAR", "RECHAZAR"})
    if dec == "APROBAR" and not d["activable"]:
        raise ErrorValidacion("NO_ACTIVABLE", f"{cod}: {d['ley']} (requiere modelado explícito, no activación automática)")
    d.update(estado="ACTIVO" if dec == "APROBAR" else "RECHAZADO", aprobador=actor.cod)
    return ctx.almacen.guardar(T_IND, emp, cod, d, actor.cod, motivo=texto(b.get("motivo"), "motivo", 300), clase_dato="CONFIGURACION",
                               esperado_ver=f["ver"])


def r_sello(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    s = ctx.almacen.leer_sello(ctx.params["huella"])
    if s is None or not s["tipo"].startswith(("PREDICCION_T16", "PRONOSTICO_SERIES_T16", "INDUCTOR_EVALUACION_T16")) or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "predicción inexistente para la empresa")
    return dict(s["contenido"], sello=s["huella"], tipo=s["tipo"])


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    s = ctx.almacen.leer_sello(ctx.q("sello") or "")
    if s is None or s["tipo"] != "PREDICCION_T16" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "predicción T16 inexistente para la empresa")
    import csv
    import io
    c = s["contenido"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# REYNA_SUP_PREDICCION-16 · emp {emp} · modelo {c['modelo']} v{c['version_modelo']} · emitida {c['emision']} · sello {s['huella']}"])
    w.writerow(["seccion", "periodo", "clave", "modelo", "valor", "inferior", "superior", "estado"])
    for cod, x in sorted(c["series"].items()):
        for p, v in (x.get("puntos") or {}).items():
            iv = (x.get("intervalos") or {}).get(p) or {}
            w.writerow(["SERIE", p, cod, x.get("modelo"), v, iv.get("inferior"), iv.get("superior"), x.get("estado")])
    for per in c["proyeccion"]["periodos"]:
        for rec, l in (per.get("leyes") or {}).items():
            w.writerow(["RECURSO", per["periodo"], rec, l.get("comportamiento"), l.get("costo"), l.get("X"), l.get("costo_marginal_mas_1"),
                        l.get("estado")])
        for o in ((per.get("abc") or {}).get("objetos") or []):
            w.writerow(["OBJETO", per["periodo"], o["obj"], "ABC_T13", o.get("costo"), o.get("publicado"), o.get("unitario"), o.get("estado")])
    ctx.almacen.sellar("EXPORTACION", emp, {"prediccion": s["huella"], "formato": "csv"}, actor.cod)
    return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}


RUTAS = [
    Ruta("POST", "/api/superior/prediccion/serie", r_serie, "PRONOSTICAR", "Serie con identidad y vintages (null ≠ 0)"),
    Ruta("GET", "/api/superior/prediccion/series", lambda c: crud_listar(c, T_SER), "LEER", "Series de la empresa"),
    Ruta("POST", "/api/superior/prediccion/pronosticar", r_pronosticar, "PRONOSTICAR", "X(t) por serie: selección fuera de muestra (sellado)"),
    Ruta("POST", "/api/superior/prediccion/fisica", r_fisica, "PRONOSTICAR", "Predicción causal granular producto→recurso→C(X)→ABC (sellado)"),
    Ruta("POST", "/api/superior/prediccion/inductores/proponer", r_proponer, "PRONOSTICAR", "Inductores candidatos con mecanismo y evidencia"),
    Ruta("POST", "/api/superior/prediccion/inductores/aprobar", r_aprobar, "POL_APROBAR", "Activación segregada de un inductor"),
    Ruta("GET", "/api/superior/prediccion/inductores", lambda c: crud_listar(c, T_IND), "LEER", "Propuestas e inductores activos"),
    Ruta("GET", "/api/superior/prediccion/exportar", r_exportar, "EXPORTAR", "Predicción T16 (csv) de la misma corrida"),
    Ruta("GET", "/api/superior/prediccion/{huella}", r_sello, "LEER", "Lee una predicción sellada"),
]

PANEL = {"id": "prediccion", "orden": "16", "titulo": "Predicción causal granular",
         "descripcion": "Causas físicas y económicas a seis meses; C(X) contractual; ABC conciliado.",
         "acciones": [{"titulo": "Series", "metodo": "GET", "ruta": "/api/superior/prediccion/series"}]}

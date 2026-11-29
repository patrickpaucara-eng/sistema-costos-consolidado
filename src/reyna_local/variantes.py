# -*- coding: utf-8 -*-
"""K3 · ¿Dos variantes de un componente son distintas, equivalentes o no se sabe? (docs/diseno/COSTEO_POR_COMPONENTES.md §1, M31–M33).

Por actividad, con las horas (o el costo) observadas de cada variante:
- Diferencia: t de Welch (dos colas). Distintas si p < alfa y |diferencia| > margen.
- Equivalencia: TOST (dos pruebas unilaterales, p = el mayor de los dos) contra ±margen. Equivalentes si p < alfa.
- Ninguna concluye: «sin evidencia» (se mantienen separadas, con ingeniería + historia).
Con más de dos variantes: todos los pares, con corrección de Holm por actividad (en cada familia de pruebas).
El margen es un parámetro con vigencia: por defecto 5 % de la media de la variante de referencia (la primera del par); o absoluto.
Estadística en Python puro (el EXE no lleva scipy): reutiliza la t de Student de `familias` (beta incompleta regularizada).
Solo lee y calcula: no cambia ningún costo ni ninguna agrupación del libro (propone; decide el dueño)."""
import math
from itertools import combinations

from .familias import betai, t_cdf

ALFA = 0.05
MARGEN_PCT = 0.05


def _resumen(x, nombre):
    x = [float(v) for v in x]
    if len(x) < 2 or any(not math.isfinite(v) for v in x):
        raise ValueError(f"{nombre}: se necesitan al menos 2 observaciones finitas")
    n = len(x); m = sum(x) / n
    return n, m, sum((v - m) ** 2 for v in x) / (n - 1)


def _welch_gl(n1, v1, n2, v2):
    a, b = v1 / n1, v2 / n2
    if a + b <= 0: return float(n1 + n2 - 2)
    den = a * a / (n1 - 1) + b * b / (n2 - 1)
    return (a + b) ** 2 / den if den > 0 else float(n1 + n2 - 2)


def welch(a, b):
    """t de Welch de dos colas para media(a) − media(b). Devuelve diferencia, error estándar, t, gl y p."""
    n1, m1, v1 = _resumen(a, "a"); n2, m2, v2 = _resumen(b, "b")
    d = m1 - m2; se = math.sqrt(v1 / n1 + v2 / n2); gl = _welch_gl(n1, v1, n2, v2)
    if se == 0: return dict(diferencia=d, error=0.0, t=None, gl=gl, p=1.0 if d == 0 else 0.0, n=(n1, n2))
    t = d / se
    return dict(diferencia=d, error=se, t=t, gl=gl, p=betai(gl / 2, 0.5, gl / (gl + t * t)), n=(n1, n2))


def tost(a, b, margen):
    """TOST de equivalencia: H0 «|media(a) − media(b)| ≥ margen». p = máx(p_inferior, p_superior)."""
    margen = float(margen)
    if not math.isfinite(margen) or margen <= 0: raise ValueError("el margen de equivalencia debe ser positivo")
    n1, m1, v1 = _resumen(a, "a"); n2, m2, v2 = _resumen(b, "b")
    d = m1 - m2; se = math.sqrt(v1 / n1 + v2 / n2); gl = _welch_gl(n1, v1, n2, v2)
    if se == 0: return dict(diferencia=d, margen=margen, gl=gl, p_inferior=0.0 if d > -margen else 1.0,
                            p_superior=0.0 if d < margen else 1.0, p=0.0 if abs(d) < margen else 1.0)
    p_inf = t_cdf(-(d + margen) / se, gl)      # H0: d ≤ −margen   (cola superior de (d+m)/se)
    p_sup = t_cdf((d - margen) / se, gl)       # H0: d ≥ +margen   (cola inferior de (d−m)/se)
    return dict(diferencia=d, margen=margen, gl=gl, p_inferior=p_inf, p_superior=p_sup, p=max(p_inf, p_sup))


def holm(pvalores):
    """Ajuste de Holm (paso descendente, monótono). Conserva el orden de entrada."""
    m = len(pvalores); orden = sorted(range(m), key=lambda i: pvalores[i]); aj = [None] * m; previo = 0.0
    for k, i in enumerate(orden):
        previo = max(previo, min(1.0, (m - k) * pvalores[i])); aj[i] = previo
    return aj


def _margen(a, margen_pct, margen_abs):
    if margen_abs is not None: return float(margen_abs)
    m = abs(sum(float(v) for v in a) / len(a))
    return margen_pct * m if m > 0 else None


def comparar_par(a, b, margen_pct=MARGEN_PCT, margen_abs=None, alfa=ALFA):
    """Un par de variantes en una actividad: Welch + TOST y veredicto (sin corrección múltiple)."""
    mg = _margen(a, margen_pct, margen_abs)
    if mg is None: raise ValueError("margen relativo sobre una media 0: indique un margen absoluto")
    w, t = welch(a, b), tost(a, b, mg)
    return _veredicto(w, t, w["p"], t["p"], mg, alfa)


def _veredicto(w, t, p_welch, p_tost, mg, alfa):
    if p_welch < alfa and abs(w["diferencia"]) > mg: v = "distintas"
    elif p_tost < alfa: v = "equivalentes"
    else: v = "sin evidencia"
    return dict(veredicto=v, diferencia=w["diferencia"], margen=mg, welch_p=w["p"], welch_gl=w["gl"], welch_t=w["t"],
                tost_p=t["p"], p_welch_ajustado=p_welch, p_tost_ajustado=p_tost, alfa=alfa)


def comparar(variantes, margen_pct=MARGEN_PCT, margen_abs=None, alfa=ALFA):
    """variantes = {nombre: {actividad: [observaciones]}}. Todos los pares, por actividad común, con Holm por actividad.
    Devuelve pares (por actividad y resumen por par) y grupos de variantes equivalentes (solo si TODOS sus pares lo son)."""
    nombres = list(variantes)
    if len(nombres) < 2: raise ValueError("se necesitan al menos 2 variantes")
    actividades = sorted({a for v in variantes.values() for a in v})
    por_act = {}
    for act in actividades:
        con = [n for n in nombres if len(variantes[n].get(act) or []) >= 2]
        pares = list(combinations(con, 2))
        if not pares: continue
        mg = {p: _margen(variantes[p[0]][act], margen_pct, margen_abs) for p in pares}
        if any(m is None for m in mg.values()): raise ValueError(f"{act}: margen relativo sobre una media 0: indique un margen absoluto")
        w = [welch(variantes[a][act], variantes[b][act]) for a, b in pares]
        t = [tost(variantes[a][act], variantes[b][act], mg[(a, b)]) for a, b in pares]
        pw, pt = holm([x["p"] for x in w]), holm([x["p"] for x in t])
        por_act[act] = [dict(a=a, b=b, **_veredicto(w[i], t[i], pw[i], pt[i], mg[(a, b)], alfa)) for i, (a, b) in enumerate(pares)]
    resumen = {}
    for act, filas in por_act.items():
        for f in filas: resumen.setdefault((f["a"], f["b"]), {})[act] = f["veredicto"]
    pares_res = []
    for (a, b), d in resumen.items():
        vs = set(d.values())
        dist = sorted(k for k, v in d.items() if v == "distintas")
        v = "distintas" if dist else ("equivalentes" if vs == {"equivalentes"} else "sin evidencia")
        pares_res.append(dict(a=a, b=b, veredicto=v, actividades_distintas=dist, por_actividad=d))
    ver = {frozenset((p["a"], p["b"])): p["veredicto"] for p in pares_res}
    grupos = []
    for n in nombres:
        for g in grupos:
            if all(ver.get(frozenset((n, m))) == "equivalentes" for m in g): g.append(n); break
        else: grupos.append([n])
    return dict(parametros=dict(alfa=alfa, margen_pct=margen_pct if margen_abs is None else None, margen_abs=margen_abs,
                                correccion="Holm por actividad" if len(nombres) > 2 else "ninguna (2 variantes)"),
                por_actividad=por_act, pares=pares_res, grupos_equivalentes=grupos,
                nota="Propone; el dueño decide si agrupa. «sin evidencia»: se mantienen separadas con ingeniería + historia.")

# -*- coding: utf-8 -*-
"""K9 · Comparar inductores candidatos de una actividad (M32). Solo propone: nunca cambia el criterio del libro.

Candidatos = todos los CRITERIO con MEDIDA (nivel distinto de CAP) en la historia. Por cada uno se corre la regresión
costo de la actividad ~ cantidad del criterio, mes a mes (`fundamento.regresion`, R² ajustado). Si dos candidatos
correlacionan por sí solos (R² ajustado ≥ DEBIL, con n suficiente) se prueba también el compuesto B·C (intensidad: tiempo × personas).
Nivel: transacción (n.º de veces) · duración (tiempo) · intensidad (tiempo × personas o recursos), por la unidad del criterio,
con `niveles` como corrección explícita. Propuesta = mayor R² ajustado con inductor «sustentado» (R² ajustado ≥ 0.70 y b > 0)."""
from itertools import combinations

from .fundamento import regresion, nivel, N_MINIMO, DEBIL

_TRANSACCION = {"veces", "vez", "n", "nro", "evento", "eventos", "transaccion", "transacciones", "transacción", "un", "und", "unidades", "lotes", "lote", "pedidos"}
_DURACION = {"h", "hr", "hrs", "hora", "horas", "min", "minuto", "minutos"}
_INTENSIDAD = {"h-p", "hp", "hh", "h-h", "h-persona", "horas-persona", "horas-hombre", "h×p", "hxp", "h-hombre", "persona-hora"}


def nivel_inductor(unidad, forzado=None):
    if forzado: return forzado
    u = str(unidad or "").strip().lower()
    if u in _INTENSIDAD: return "intensidad"
    if u in _DURACION: return "duración"
    if u in _TRANSACCION: return "transacción"
    return "sin clasificar"


def series_desde_medidas(medidas, periodos, emp=None):
    """{criterio: [cantidad del periodo, ...]} sumando destinos (nivel ≠ CAP) para los periodos dados.
    Un criterio entra solo si tiene MEDIDA en todos los periodos (si no, la serie no es comparable)."""
    acum = {}
    for m in medidas:
        if str(m.get("MED_NIVEL") or "").upper() == "CAP": continue
        if emp not in (None, "") and m.get("MED_EMP") not in (None, "", emp): continue
        per = str(m.get("MED_PER"))
        if per not in periodos: continue
        acum.setdefault(str(m.get("MED_CRIT")), {}); d = acum[str(m.get("MED_CRIT"))]
        d[per] = d.get(per, 0.0) + float(m.get("MED_CAN") or 0)
    return {c: [d[p] for p in periodos] for c, d in acum.items() if all(p in d for p in periodos)}


def _ajuste(codigo, serie, costos, unidad, forzado, compuesto=None):
    reg = regresion(list(zip(serie, costos)))
    return dict(criterio=codigo, compuesto=compuesto, unidad=unidad, nivel_inductor=("intensidad" if compuesto else nivel_inductor(unidad, forzado)),
                n=reg["n"], r2=reg["r2"], r2_ajustado=reg["r2_ajustado"], b=reg["b"], b_ic95=reg["b_ic95"],
                evidencia=nivel(reg), motivo=reg["motivo"])


def comparar_inductores(costos, series, unidades=None, niveles=None, actual=None, margen_cambio=0.05, *, probar_compuestos=True):
    """costos = [costo mensual de la actividad]; series = {criterio: [cantidad mensual]} (misma longitud y orden).
    Devuelve candidatos ordenados por R² ajustado, la propuesta y si conviene cambiar el `actual` (mejora ≥ margen_cambio)."""
    unidades, niveles = unidades or {}, niveles or {}
    costos = [float(c) for c in costos]
    for c, s in series.items():
        if len(s) != len(costos): raise ValueError(f"el criterio {c} no tiene un valor por periodo")
    cand = [_ajuste(c, s, costos, unidades.get(c), niveles.get(c)) for c, s in series.items()]
    ok = [x["criterio"] for x in cand if x["n"] >= N_MINIMO and x["r2_ajustado"] is not None and x["r2_ajustado"] >= DEBIL]
    for b, c in combinations(ok if probar_compuestos else [], 2):
        prod = [x * y for x, y in zip(series[b], series[c])]
        cand.append(_ajuste(f"{b}*{c}", prod, costos, None, None, compuesto=[b, c]))
    clave = lambda x: -(x["r2_ajustado"] if x["r2_ajustado"] is not None else -9)
    cand.sort(key=lambda x: (clave(x), x["criterio"]))
    buenos = [x for x in cand if x["evidencia"] == "sustentado"]
    prop = buenos[0]["criterio"] if buenos else None
    ref = next((x for x in cand if x["criterio"] == actual), None)
    if prop is None: decision = "sin propuesta: ningún candidato sustentado (n ≥ 6, R² ajustado ≥ 0.70, b > 0)"
    elif actual is None or ref is None: decision = f"proponer {prop}"
    elif prop == actual: decision = f"mantener {actual}"
    else:
        mejora = buenos[0]["r2_ajustado"] - (ref["r2_ajustado"] if ref["r2_ajustado"] is not None else 0.0)
        decision = f"proponer cambiar {actual} → {prop}" if mejora >= margen_cambio else f"mantener {actual} (mejora < {margen_cambio:g})"
    return dict(candidatos=cand, propuesta=prop, actual=actual, decision=decision, cambia_el_libro=False,
                nota="Propone; el dueño decide. Un compuesto B·C solo se prueba si B y C correlacionan por sí solos (R² ajustado ≥ 0.50).")

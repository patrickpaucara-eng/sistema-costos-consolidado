# -*- coding: utf-8 -*-
"""K9 · Comparar inductores candidatos de una actividad (M32). Solo propone: nunca cambia el criterio del libro.

Candidatos = todos los CRITERIO con MEDIDA (nivel distinto de CAP) en la historia. Por cada uno se corre la regresión
costo de la actividad ~ cantidad del criterio, mes a mes (`fundamento.regresion`, R² ajustado). Si dos candidatos
correlacionan por sí solos (R² ajustado ≥ DEBIL, con n suficiente) se prueba también el compuesto B·C (intensidad: tiempo × personas).
Nivel: transacción (n.º de veces) · duración (tiempo) · intensidad (tiempo × personas o recursos), por la unidad del criterio,
con `niveles` como corrección explícita. Propuesta = mayor R² ajustado con inductor «sustentado» (R² ajustado ≥ 0.70 y b > 0)."""
from itertools import combinations
import math

from .fundamento import regresion, nivel, N_MINIMO, DEBIL

_TRANSACCION = {"veces", "vez", "n", "nro", "evento", "eventos", "transaccion", "transacciones", "transacción", "un", "und", "unidades", "lotes", "lote", "pedidos"}
_DURACION = {"h", "hr", "hrs", "hora", "horas", "min", "minuto", "minutos"}
_PERSONAS = {"persona", "personas", "pers", "person", "people", "hombre", "hombres", "trabajador", "trabajadores", "operario", "operarios", "recurso", "recursos"}
_INTENSIDAD = {"h-p", "hp", "hh", "h-h", "h-persona", "horas-persona", "horas-hombre", "h×p", "hxp", "h-hombre", "persona-hora",
               "h·pers", "h·persona", "h·personas", "hora-persona", "horas·persona", "horas·personas"}


def nivel_inductor(unidad, forzado=None):
    if forzado: return forzado
    u = str(unidad or "").strip().lower()
    if u in _INTENSIDAD: return "intensidad"
    if u in _DURACION: return "duración"
    if u in _PERSONAS: return "personas"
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
        raw = m.get("MED_CAN")
        criterio = str(m.get("MED_CRIT"))
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            raise ValueError(f"MED_CAN vacío: {criterio}/{per}")
        if isinstance(raw, bool):
            raise ValueError(f"MED_CAN inválido: {criterio}/{per}")
        try:
            cantidad = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"MED_CAN inválido: {criterio}/{per}") from None
        if not math.isfinite(cantidad) or cantidad < 0:
            raise ValueError(f"MED_CAN inválido: {criterio}/{per}")
        acum.setdefault(criterio, {}); d = acum[criterio]
        d[per] = d.get(per, 0.0) + cantidad
    return {c: [d[p] for p in periodos] for c, d in acum.items() if all(p in d for p in periodos)}


def intensidad_por_evento(medidas, periodos, criterios, unidades, empresa):
    """Suma H×personas por evento y mes; nunca multiplica agregados mensuales.

    `criterios` son dos medidas compatibles (duración y personas/recursos) o
    una medida directa de intensidad. La duración en minutos se convierte a
    horas antes de multiplicar. Cada evento debe aportar todos los factores.
    La identidad requiere MED_EVE: MED_DEST identifica un destino contable/objeto
    y, sin una clave de evento, no prueba que ambos factores correspondan a la
    misma labor.
    """
    criterios = list(criterios)
    criterio_duracion = criterio_personas = None
    duracion_en_minutos = False
    if len(criterios) == 1:
        if nivel_inductor(unidades.get(criterios[0])) != "intensidad":
            raise ValueError("La medida directa debe declarar una unidad de intensidad.")
    elif len(criterios) == 2:
        niveles = [nivel_inductor(unidades.get(c)) for c in criterios]
        if set(niveles) != {"duración", "personas"}:
            raise ValueError("Los factores deben combinar duración y personas/recursos.")
        criterio_duracion = criterios[niveles.index("duración")]
        criterio_personas = criterios[niveles.index("personas")]
        unidad_duracion = str(unidades.get(criterio_duracion) or "").strip().lower()
        duracion_en_minutos = unidad_duracion in {"min", "minuto", "minutos"}
    else:
        raise ValueError("Indica una medida directa o dos factores compatibles.")
    por_evento = {}
    for m in medidas:
        if m.get("MED_EMP") not in (None, "", empresa) or str(m.get("MED_NIVEL") or "").upper() == "CAP":
            continue
        per = str(m.get("MED_PER"))
        cod = str(m.get("MED_CRIT"))
        if per not in periodos or cod not in criterios:
            continue
        evento = m.get("MED_EVE")
        if evento in (None, ""):
            raise ValueError(f"Falta MED_EVE para acreditar identidad del evento: {cod}/{per}")
        raw = m.get("MED_CAN")
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            raise ValueError(f"MED_CAN vacío: {cod}/{per}/{evento}")
        if isinstance(raw, bool):
            raise ValueError(f"MED_CAN inválido: {cod}/{per}/{evento}")
        try:
            cantidad = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"MED_CAN inválido: {cod}/{per}/{evento}") from None
        if not math.isfinite(cantidad) or cantidad < 0:
            raise ValueError(f"MED_CAN inválido: {cod}/{per}/{evento}")
        fila = por_evento.setdefault((per, str(evento)), {})
        if cod in fila:
            raise ValueError(f"Medida duplicada en el evento: {cod}/{per}/{evento}")
        fila[cod] = cantidad
    totales = {}
    for (per, evento), fila in por_evento.items():
        if set(fila) != set(criterios):
            raise ValueError(f"Factores incompletos en el evento: {per}/{evento}")
        if len(criterios) == 1:
            valor = fila[criterios[0]]
        else:
            horas = fila[criterio_duracion] / 60.0 if duracion_en_minutos else fila[criterio_duracion]
            valor = horas * fila[criterio_personas]
        totales[per] = totales.get(per, 0.0) + valor
    return {p: totales[p] for p in periodos if p in totales}


def series_actividad(medidas, periodos, empresa, actividad, unidades, criterio_actual=None):
    """Retorna candidatos propios y solo marca HP físico con unidad o evento válido.

    Si la hoja no declara una intensidad directa, intenta derivarla como suma
    de H×personas para cada destino/evento completo. El producto de totales
    mensuales queda disponible únicamente como compuesto exploratorio.
    """
    periodos = list(periodos)
    permitidos = {f"{actividad}_{sufijo}" for sufijo in ("N", "H", "P", "HP")}
    medidas_propias = [m for m in medidas if m.get("MED_CRIT") in permitidos or m.get("MED_CRIT") == criterio_actual]
    base = series_desde_medidas(medidas_propias, periodos, empresa)
    propios = {codigo: valores for codigo, valores in base.items()
               if codigo in permitidos or codigo == criterio_actual}
    unidades_propias = {codigo: unidades.get(codigo) for codigo in propios}
    validadas = set()
    codigo_hp = f"{actividad}_HP"
    if codigo_hp in propios and nivel_inductor(unidades_propias.get(codigo_hp)) == "intensidad":
        validadas.add(codigo_hp)
    elif (f"{actividad}_H" in propios and f"{actividad}_P" in propios
          and nivel_inductor(unidades_propias.get(f"{actividad}_H")) == "duración"
          and nivel_inductor(unidades_propias.get(f"{actividad}_P")) == "personas"):
        try:
            por_evento = intensidad_por_evento(
                medidas, periodos, [f"{actividad}_H", f"{actividad}_P"], unidades, empresa)
        except ValueError:
            por_evento = {}
        if por_evento and set(por_evento) == set(periodos):
            propios[codigo_hp] = [por_evento[p] for p in periodos]
            unidades_propias[codigo_hp] = "h-p"
            validadas.add(codigo_hp)
    return propios, unidades_propias, validadas


def _ajuste(codigo, serie, costos, unidad, forzado, compuesto=None):
    reg = regresion(list(zip(serie, costos)))
    intensidad = compuesto is not None or str(codigo).upper().endswith("_HP") or nivel_inductor(unidad, forzado) == "intensidad"
    nivel_fisico = "intensidad" if intensidad else nivel_inductor(unidad, forzado)
    return dict(criterio=codigo, compuesto=compuesto, unidad=unidad, nivel_inductor=nivel_fisico,
                estado="EXPLORATORIO_AGREGADO" if compuesto or nivel_fisico == "intensidad" else "CANDIDATO",
                recomendable_fisicamente=compuesto is None and nivel_fisico != "intensidad",
                n=reg["n"], r2=reg["r2"], r2_ajustado=reg["r2_ajustado"], b=reg["b"], b_ic95=reg["b_ic95"],
                evidencia=nivel(reg), motivo=reg["motivo"])


def comparar_inductores(costos, series, unidades=None, niveles=None, actual=None, margen_cambio=0.05, *, probar_compuestos=True,
                        intensidades_validadas=None):
    """costos = [costo mensual de la actividad]; series = {criterio: [cantidad mensual]} (misma longitud y orden).
    Devuelve candidatos ordenados por R² ajustado, la propuesta y si conviene cambiar el `actual` (mejora ≥ margen_cambio)."""
    unidades, niveles = unidades or {}, niveles or {}
    intensidades_validadas = set(intensidades_validadas or ())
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
    for x in cand:
        if x["nivel_inductor"] == "intensidad" and x["criterio"] in intensidades_validadas and not x["compuesto"]:
            x["recomendable_fisicamente"] = True
            x["estado"] = "MEDIDA_INTENSIDAD_VALIDADA"
    buenos = [x for x in cand if x["evidencia"] == "sustentado" and x["recomendable_fisicamente"]]
    prop = buenos[0]["criterio"] if buenos else None
    ref = next((x for x in cand if x["criterio"] == actual), None)
    if prop is None: decision = "sin propuesta física: los compuestos mensuales son exploratorios o ningún candidato pasa el umbral"
    elif actual is None or ref is None: decision = f"proponer {prop}"
    elif not ref["recomendable_fisicamente"]:
        decision = f"no recomendar {actual}: producto de agregados mensuales; evaluar {prop} como candidato consultivo"
    elif prop == actual: decision = f"mantener {actual}"
    else:
        mejora = buenos[0]["r2_ajustado"] - (ref["r2_ajustado"] if ref["r2_ajustado"] is not None else 0.0)
        decision = f"proponer cambiar {actual} → {prop}" if mejora >= margen_cambio else f"mantener {actual} (mejora < {margen_cambio:g})"
    return dict(candidatos=cand, propuesta=prop, actual=actual, decision=decision, cambia_el_libro=False,
                nota="Propuesta consultiva; el dueño decide. Intensidad física requiere medida directa o factores compatibles del mismo evento. B·C mensual es exploratorio y no se recomienda como intensidad física.")

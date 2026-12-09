"""R1 · Ficha de fundamento: por qué el sistema confía en cada tasa y cada estándar.

Por cada actividad publica de dónde sale su tasa (costo ÷ capacidad práctica o ÷ uso), el ocio separado,
su relevancia (Oria SEM 03: importa si pesa más del 10 %) y la prueba de que su criterio es directamente
proporcional (Oria SEM 03: correlación de la regresión costo ~ cantidad del criterio, mes a mes).
Por cada material con receta, el estándar del libro frente al aprendido (aprendizaje.calibrar_componentes).
Solo lee: no cambia ningún costo. Oráculo del método estadístico: caso MINCUAD de Oria (SEM 03).
Umbrales (decisión M10, propios): n < 6 «sin datos suficientes»; R² ajustado ≥ 0.70 «sustentado»; < 0.50 «débil»."""
import math

N_MINIMO = 6
SUSTENTADO, DEBIL = 0.70, 0.50
# t de Student de dos colas al 95 % (gl 1..30); para gl > 30 se usa 1.96
_T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def regresion(pares):
    """Mínimos cuadrados y = a + b·x. Devuelve n, a, b, r, r2, r2_ajustado, F e intervalo 95 % de b."""
    p = [(float(x), float(y)) for x, y in pares]
    n = len(p); out = dict(n=n, a=None, b=None, r=None, r2=None, r2_ajustado=None, f=None, b_ic95=None, motivo=None)
    if n < 3: out['motivo'] = 'menos de 3 meses'; return out
    mx = sum(x for x, _ in p) / n; my = sum(y for _, y in p) / n
    sxx = sum((x - mx) ** 2 for x, _ in p); syy = sum((y - my) ** 2 for _, y in p); sxy = sum((x - mx) * (y - my) for x, y in p)
    if sxx <= 0: out['motivo'] = 'la cantidad del criterio no varió entre meses'; return out
    if syy <= 0: out['motivo'] = 'el costo de la actividad no varió entre meses (se comporta como fijo): la proporcionalidad no se puede medir'; return out
    b = sxy / sxx; a = my - b * mx; r = sxy / math.sqrt(sxx * syy); r2 = r * r
    sse = sum((y - a - b * x) ** 2 for x, y in p); gl = n - 2
    r2a = 1 - (1 - r2) * (n - 1) / gl
    f = (r2 / (1 - r2)) * gl if r2 < 1 - 1e-12 else None          # ajuste perfecto: F no finito (no es JSON)
    se_b = math.sqrt(max(sse, 0.0) / gl / sxx); t = _T95[gl - 1] if gl <= 30 else 1.96
    out.update(a=a, b=b, r=r, r2=r2, r2_ajustado=r2a, f=f, b_ic95=[b - t * se_b, b + t * se_b])
    return out


def nivel(reg):
    if (reg.get("n") or 0) < N_MINIMO or reg.get("r2_ajustado") is None: return "sin datos suficientes"
    if reg["r2_ajustado"] >= SUSTENTADO and reg["b_ic95"][0] > 0: return "sustentado"
    if reg["r2_ajustado"] < DEBIL: return "débil"
    return "moderado"


def _serie_actividades(h, emp, prev, periodos):
    """{actividad: [(periodo, cantidad del criterio, costo)]} corriendo el reparto mes a mes (solo lectura)."""
    from metodos import reparto_etapas as R
    serie = {}
    for p in periodos:
        par = dict(PER=p, EMP=emp)
        try:
            _, aristas, _ = R.correr(h, par, prev); filas = R.calcular(h, par, prev)[0]
        except Exception:
            continue
        tot = {a["origen"]: (a["criterio"], float(a["total"])) for a in aristas if a["etapa"] in ("P4C", "P4E")}
        for (tipo, clave, _c, v) in filas:
            if tipo == "ACTIVIDAD" and clave in tot:
                serie.setdefault(clave, []).append((p, tot[clave][1], float(v), tot[clave][0]))
    return serie


def construir(libro, h, emp, periodo, prev, resultado, medidas=None):
    import puerto_lectura as P
    pers = sorted(str(r["CODIGO"]) for r in h.get("PERIODO", []) if str(r["CODIGO"]) <= periodo)
    serie = _serie_actividades(h, emp, prev, pers)
    if medidas is None:
        try: medidas = P.leer(libro, ["MEDIDA"]).get("MEDIDA", [])
        except Exception: medidas = []
    costo_total = sum(float(o.get("costo_total") or 0) for o in resultado.get("objetos", [])) or None
    ocio = {x["origen"]: x for x in resultado.get("capacidad_ociosa") or []}
    acts = []
    for a in resultado.get("actividades", []):
        cod = a["codigo"]; s = serie.get(cod, [])
        actual = next((x for x in s if x[0] == periodo), None)
        crit = actual[3] if actual else None; uso = actual[1] if actual else None
        cap = [m for m in medidas if str(m.get("MED_PER")) == periodo and m.get("MED_NIVEL") == "CAP"
               and str(m.get("MED_DEST")) == cod and m.get("MED_EMP") in (None, "", emp)]
        capacidad = float(cap[0]["MED_CAN"]) if len(cap) == 1 else None
        base = capacidad or uso
        reg = regresion([(q, c) for _, q, c, _ in s if q and q > 1.5])
        rel = round(float(a["costo"]) / costo_total, 4) if costo_total else None
        acts.append(dict(
            codigo=cod, nombre=a.get("nombre"), costo=a["costo"], criterio=a.get("inductor"),
            uso=uso, capacidad_practica=capacidad,
            tasa=round(float(a["costo"]) / base, 6) if base else None,
            base_tasa="capacidad práctica" if capacidad else ("uso del periodo (falta capacidad práctica en el libro)" if uso else None),
            ocio_horas=(ocio[cod]["capacidad_no_usada"] if cod in ocio else (round(capacidad - uso, 4) if capacidad and uso else None)),
            ocio_importe=ocio[cod]["importe"] if cod in ocio else None,
            relevancia=rel, relevante=(rel is not None and rel > 0.10),
            proporcionalidad=dict({k: (round(v, 6) if isinstance(v, float) else v) for k, v in reg.items() if k != "b_ic95"},
                                  b_ic95=[round(x, 6) for x in reg["b_ic95"]] if reg.get("b_ic95") else None,
                                  nivel=nivel(reg), meses=[x[0] for x in s]),
        ))
    materiales = []
    try:
        from .aprendizaje import calibrar_componentes
        for c in calibrar_componentes(libro, emp, hasta=periodo):
            o = c["objeto"]
            materiales.append(dict(producto=o["producto"], recurso=o["recurso"], tipo=c["calibrador"],
                                   valor_libro=c["valor_libro"], valor_aprendido=round(c["valor_aprendido"], 6),
                                   cambio_pct=round(c["cambio_pct"], 4) if c["cambio_pct"] is not None else None,
                                   mae_libro=round(c["mae_libro"], 6), mae_aprendido=round(c["mae_aprendido"], 6),
                                   aplicado="aprendido" if c["estado"] == "APLICADO" else "libro",
                                   motivo=("cambia ≤ 20 % y predice mejor que el libro" if c["estado"] == "APLICADO"
                                           else "no cumple: cambio > 20 % o no predice mejor; queda el libro hasta que el dueño decida"),
                                   vigente_desde=c["vigente_desde"], atipicos=len(c["atipicos"])))
    except Exception as e:                                 # sin COMPONENTE/DIFERENCIA no hay estándar que explicar
        materiales = []
    return dict(
        metodo=("Tasa = costo de la actividad ÷ capacidad práctica (ocio aparte) o ÷ uso si el libro no declara capacidad. "
                "Proporcionalidad del criterio por regresión costo ~ cantidad mes a mes (Oria SEM 03); umbrales propios (M10). "
                "Si el libro es sintético, la estadística demuestra el mecanismo, no es evidencia."),
        umbrales=dict(n_minimo=N_MINIMO, sustentado=SUSTENTADO, debil=DEBIL),
        actividades=acts, materiales=materiales)

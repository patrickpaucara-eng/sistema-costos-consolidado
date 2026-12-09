"""Costeo por atributos: cotizar productos sin historia y afinar con la historia (ATR).

Los atributos y las reglas son DATOS del libro, en tres hojas opcionales (un
libro sin ellas funciona igual que antes):

* ``FAMILIA_ATRIBUTO``: un atributo por fila. ``ATR_SUMA`` vacío = el cliente
  da el valor del pedido; con ``ATR_SUMA`` el atributo es ADITIVO sobre los
  ítems del pedido: ``1`` cuenta ítems, ``kw`` suma kW, ``kw*polos`` suma el
  producto por ítem (criterio compuesto por ítem, no producto de sumas).
* ``FAMILIA_REGLA``: un término por fila de la regla de ingeniería de una
  familia × inductor (actividad, criterio o material). ``TERMINO`` = ``BASE``,
  un atributo o un PRODUCTO de atributos (``A*B``, criterio compuesto de Oria
  SEM 03: si A∝B y A∝C, entonces A∝B·C). ``REG_ORIGEN`` = ``INGENIERIA``
  (declarada; funciona con 0 órdenes) o ``APRENDIDA`` (término a aprender de
  la historia, sin valor previo).
* ``OBJETO_ATRIBUTO``: valor de cada atributo de una OT histórica
  (``OAT_ORIGEN`` = REAL o SUPUESTO). Las cantidades reales de cada inductor
  se leen de los hechos del libro (MEDIDA de nivel OBJ y consumo T15).

Cantidad cotizada = w·historia + (1−w)·ingeniería, con w = n/(n+k) cuando la
historia alcanza para ajustar la regla (n ≥ términos + 2); si no, w = 0.
k es un parámetro de política (supuesto, por defecto 5; decisión M21).
"""
from __future__ import annotations

import math

from .recetas_pedido import _ajustar_lineal, _numero

HOJA_ATRIBUTO = "FAMILIA_ATRIBUTO"
COLUMNAS_ATRIBUTO = ("FAM_COD", "ATR_COD", "ATR_NOMBRE", "ATR_UNIDAD", "ATR_MIN", "ATR_MAX",
                     "ATR_SUMA", "ATR_ORIGEN")
HOJA_REGLA = "FAMILIA_REGLA"
COLUMNAS_REGLA = ("FAM_COD", "IND_COD", "TERMINO", "REG_COEF", "REG_ORIGEN", "REG_NOTA")
HOJA_OBJETO_ATRIBUTO = "OBJETO_ATRIBUTO"
COLUMNAS_OBJETO_ATRIBUTO = ("OBJ_NUM", "FAM_COD", "ATR_COD", "OAT_VAL", "OAT_ORIGEN")

K_CREDIBILIDAD = 5          # supuesto de política (M21): con n = k órdenes, historia e ingeniería pesan igual
UMBRAL_RELEVANCIA = 0.10    # Oria SEM 03 (M17): el criterio fino solo importa si la línea pesa > 10 %
ORIGENES_REGLA = {"INGENIERIA", "APRENDIDA"}
ESTADOS_TERMINADOS = {"T", "L"}   # igual que inventarios.py: OT terminada o liquidada


# ---------------------------------------------------------------- términos
def factores(termino):
    """``A*B`` → (A, B); ``BASE`` → (). Los factores conservan su código."""
    texto = str(termino or "").strip()
    if not texto:
        raise ValueError("Término vacío en la regla")
    if texto.upper() == "BASE":
        return ()
    partes = tuple(p.strip() for p in texto.split("*"))
    if any(not p for p in partes):
        raise ValueError(f"Término mal escrito: {texto}")
    return partes


def canonico(termino):
    partes = factores(termino)
    return "BASE" if not partes else "*".join(sorted(partes))


def valor_termino(termino, atributos):
    valor = 1.0
    for factor in factores(termino):
        if factor not in atributos:
            raise ValueError(f"Falta el atributo {factor}")
        valor *= _numero(atributos[factor], f"Atributo {factor}")
    return valor


# ----------------------------------------------------------- lectura libro
def _filas(libro, hoja, columnas):
    ws = libro[hoja]
    cab = tuple(ws.cell(1, i + 1).value for i in range(len(columnas)))
    if cab != columnas:
        raise ValueError(f"La hoja {hoja} tiene una cabecera incompatible (se espera {', '.join(columnas)})")
    for numero, fila in enumerate(ws.iter_rows(min_row=2, max_col=len(columnas), values_only=True), 2):
        if any(v not in (None, "") for v in fila):
            yield numero, dict(zip(columnas, fila))


def _texto(valor):
    return str(valor if valor is not None else "").strip()


def leer_modelos(libro):
    """{familia: modelo} desde las hojas opcionales; ``{}`` si el libro no las tiene."""
    if HOJA_REGLA not in libro.sheetnames:
        return {}
    modelos = {}
    if HOJA_ATRIBUTO in libro.sheetnames:
        for numero, d in _filas(libro, HOJA_ATRIBUTO, COLUMNAS_ATRIBUTO):
            fam, cod = _texto(d["FAM_COD"]), _texto(d["ATR_COD"])
            if not fam or not cod or "*" in cod or cod.upper() == "BASE":
                raise ValueError(f"{HOJA_ATRIBUTO} fila {numero}: familia o código de atributo inválido")
            nombre, unidad = _texto(d["ATR_NOMBRE"]) or cod, _texto(d["ATR_UNIDAD"])
            minimo = None if d["ATR_MIN"] in (None, "") else _numero(d["ATR_MIN"], f"{HOJA_ATRIBUTO} fila {numero}: ATR_MIN")
            maximo = None if d["ATR_MAX"] in (None, "") else _numero(d["ATR_MAX"], f"{HOJA_ATRIBUTO} fila {numero}: ATR_MAX")
            if minimo is not None and maximo is not None and minimo > maximo:
                raise ValueError(f"{HOJA_ATRIBUTO} fila {numero}: mínimo mayor que máximo")
            suma = _texto(d["ATR_SUMA"]) or None
            if suma is not None and suma != "1":
                factores(suma)
            modelo = modelos.setdefault(fam, {"familia": fam, "parametros": {}, "reglas": {}})
            if cod in modelo["parametros"]:
                raise ValueError(f"{HOJA_ATRIBUTO} fila {numero}: atributo duplicado {fam}/{cod}")
            modelo["parametros"][cod] = {"codigo": cod, "nombre": nombre, "unidad": unidad,
                                         "minimo": minimo, "maximo": maximo, "suma": suma,
                                         "origen": _texto(d["ATR_ORIGEN"]) or None, "quien_sabe": "cliente"}
    for numero, d in _filas(libro, HOJA_REGLA, COLUMNAS_REGLA):
        fam, ind, termino = _texto(d["FAM_COD"]), _texto(d["IND_COD"]), _texto(d["TERMINO"])
        origen = _texto(d["REG_ORIGEN"]).upper()
        if not fam or not ind or not termino:
            raise ValueError(f"{HOJA_REGLA} fila {numero}: faltan familia, inductor o término")
        if origen not in ORIGENES_REGLA:
            raise ValueError(f"{HOJA_REGLA} fila {numero}: REG_ORIGEN debe ser INGENIERIA o APRENDIDA")
        if fam not in modelos:
            raise ValueError(f"{HOJA_REGLA} fila {numero}: la familia {fam} no tiene atributos en {HOJA_ATRIBUTO}")
        modelo = modelos[fam]
        for factor in factores(termino):
            if factor not in modelo["parametros"]:
                raise ValueError(f"{HOJA_REGLA} fila {numero}: el término {termino} usa un atributo no declarado ({factor})")
        regla = modelo["reglas"].setdefault(ind, {"inductor": ind, "ingenieria": None, "terminos": [], "notas": []})
        clave = canonico(termino)
        if origen == "INGENIERIA":
            coef = _numero(d["REG_COEF"], f"{HOJA_REGLA} fila {numero}: REG_COEF")
            ing = regla["ingenieria"] or {"base": 0.0, "coeficientes": {}}
            destino = "base" if clave == "BASE" else clave
            if destino != "base" and destino in ing["coeficientes"]:
                raise ValueError(f"{HOJA_REGLA} fila {numero}: término repetido {termino}")
            if destino == "base":
                ing["base"] = coef
            else:
                ing["coeficientes"][clave] = coef
            regla["ingenieria"] = ing
        if clave != "BASE" and clave not in regla["terminos"]:
            regla["terminos"].append(clave)
        if _texto(d["REG_NOTA"]):
            regla["notas"].append(_texto(d["REG_NOTA"]))
    for fam in list(modelos):
        if not modelos[fam]["reglas"]:
            del modelos[fam]          # atributos sin regla: nada que cotizar
    return modelos


def _tabla(libro, hoja):
    if hoja not in libro.sheetnames:
        return []
    filas = list(libro[hoja].iter_rows(values_only=True))
    if not filas:
        return []
    cab = [c for c in filas[0]]
    return [dict(zip(cab, f)) for f in filas[1:] if f and f[0] not in (None, "")]


def leer_historia(libro, modelo, periodo_base=None):
    """OT terminadas de la familia con sus atributos y la cantidad real de cada inductor.

    Actividad → criterio de su regla P4C → MEDIDA de nivel OBJ (suma de meses).
    Material → consumo T15 de la OT sin el exceso (LIN_CAN − LIN_EXC: la merma
    anormal es pérdida, M3, y no debe entrar al estándar que se cotiza).
    """
    fam = modelo["familia"]
    if HOJA_OBJETO_ATRIBUTO not in libro.sheetnames:
        return []
    atributos = {}
    for numero, d in _filas(libro, HOJA_OBJETO_ATRIBUTO, COLUMNAS_OBJETO_ATRIBUTO):
        if _texto(d["FAM_COD"]) != fam:
            continue
        ot, cod = _texto(d["OBJ_NUM"]), _texto(d["ATR_COD"])
        if cod not in modelo["parametros"]:
            raise ValueError(f"{HOJA_OBJETO_ATRIBUTO} fila {numero}: atributo {cod} no declarado para {fam}")
        fila = atributos.setdefault(ot, {"valores": {}, "origenes": set()})
        if cod in fila["valores"]:
            raise ValueError(f"{HOJA_OBJETO_ATRIBUTO} fila {numero}: valor repetido {ot}/{cod}")
        fila["valores"][cod] = _numero(d["OAT_VAL"], f"{HOJA_OBJETO_ATRIBUTO} fila {numero}: OAT_VAL")
        fila["origenes"].add(_texto(d["OAT_ORIGEN"]).upper() or "REAL")
    if not atributos:
        return []
    objetos = {_texto(o.get("OBJ_NUM")): o for o in _tabla(libro, "OBJETO")}
    estados = {ot: _texto(o.get("OBJ_EST") or "T").upper() for ot,o in objetos.items()}

    def hasta_corte(valor):
        if periodo_base is None:
            return True
        # La fecha de cierre es imprescindible para conocer si la OT
        # estaba terminada a la fecha de cotización. No inferirla de su ID.
        texto = str(valor or '').replace('-', '')[:6]
        return len(texto)==6 and texto.isdigit() and texto<=periodo_base.replace('-', '')
    actividades = {_texto(a.get("ACT_COD")) for a in _tabla(libro, "ACTIVIDAD")}
    criterio_de = {}
    for r in _tabla(libro, "REGLA_REPARTO"):
        if _texto(r.get("RRE_ETAPA")) == "P4C":
            criterio_de.setdefault(_texto(r.get("RRE_ORIGEN")), set()).add(_texto(r.get("RRE_CRIT")))
    materiales = {_texto(r.get("REC_COD")) for r in _tabla(libro, "RECURSO")}
    medidas = {}
    for m in _tabla(libro, "MEDIDA"):
        if _texto(m.get("MED_NIVEL")) == "OBJ" and hasta_corte(m.get("MED_PER")):
            clave = (_texto(m.get("MED_CRIT")), _texto(m.get("MED_DEST")))
            medidas[clave] = medidas.get(clave, 0.0) + _numero(m.get("MED_CAN"), "MEDIDA.MED_CAN")
    consumos = {}
    eventos = {e.get("EVE_NUM"): _texto(e.get("EVE_OBJ")) for e in _tabla(libro, "EVENTO")
               if _texto(e.get("EVE_TRX")) == "T15" and hasta_corte(e.get("EVE_PER"))}
    for li in _tabla(libro, "LINEA"):
        ot = eventos.get(li.get("LIN_EVE"))
        if ot:
            clave = (_texto(li.get("LIN_REC")), ot)
            cantidad = _numero(li.get("LIN_CAN"), "LINEA.LIN_CAN") - _numero(li.get("LIN_EXC") or 0, "LINEA.LIN_EXC")
            consumos[clave] = consumos.get(clave, 0.0) + cantidad

    def cantidad(ind, ot):
        if ind in actividades:
            crits = criterio_de.get(ind, set())
            if len(crits) != 1:
                raise ValueError(f"La actividad {ind} no tiene un criterio P4C único para leer su historia")
            return medidas.get((next(iter(crits)), ot), 0.0)
        if ind in materiales:
            return consumos.get((ind, ot), 0.0)
        return medidas.get((ind, ot), 0.0)

    historia = []
    for ot in sorted(atributos):
        if estados.get(ot) not in ESTADOS_TERMINADOS or not hasta_corte(objetos[ot].get("OBJ_FEC_TER")):
            continue                  # OT abierta o inexistente: su consumo aún no es un hecho completo
        historia.append({"objeto": ot, "atributos": atributos[ot]["valores"],
                         "origen": "SUPUESTO" if "SUPUESTO" in atributos[ot]["origenes"] else "REAL",
                         "inductores": {ind: cantidad(ind, ot) for ind in modelo["reglas"]}})
    return historia


# ------------------------------------------------------------- estadística
def _r2(observado, ajustado, p):
    n = len(observado)
    media = sum(observado) / n
    sst = sum((y - media) ** 2 for y in observado)
    if sst <= 1e-12:
        return None, None
    sse = sum((y - f) ** 2 for y, f in zip(observado, ajustado))
    r2 = max(0.0, 1 - sse / sst)
    r2a = 1 - (1 - r2) * (n - 1) / (n - p - 1) if n - p - 1 > 0 else None
    return r2, r2a


def ajustar(observaciones, terminos):
    """OLS de ``cantidad = base + Σ coef × término``; ``None`` si la historia no alcanza.

    Se exige n ≥ términos + 2 (al menos un grado de libertad residual).
    """
    terminos = list(terminos)
    if len(observaciones) < len(terminos) + 2:
        return None
    filas = [{"parametros": {t: valor_termino(t, o["atributos"]) for t in terminos}, "cantidad": o["cantidad"]}
             for o in observaciones]
    try:
        receta = _ajustar_lineal(filas, terminos) if terminos else None
    except ValueError:
        return None
    if receta is None:
        return None
    ajustados = [receta["base"] + sum(receta["coeficientes"][t] * f["parametros"][t] for t in terminos) for f in filas]
    r2, r2a = _r2([f["cantidad"] for f in filas], ajustados, len(terminos))
    return {"base": receta["base"], "coeficientes": receta["coeficientes"], "n": len(filas),
            "r2": r2, "r2_ajustado": r2a, "terminos": terminos}


def _componentes(termino, parametros):
    """Componentes simples de un término compuesto (producto de la regla o atributo ``ATR_SUMA`` a*b)."""
    partes = factores(termino)
    if len(partes) >= 2:
        return list(partes)
    if len(partes) == 1:
        suma = (parametros.get(partes[0]) or {}).get("suma")
        if suma and suma != "1" and len(factores(suma)) >= 2:
            simples = {canonico(p["suma"]): c for c, p in parametros.items()
                       if p.get("suma") and p["suma"] != "1" and len(factores(p["suma"])) == 1}
            encontrados = [simples.get(f) for f in factores(suma)]
            if all(encontrados):
                return encontrados
    return []


def comparar_terminos(observaciones, parametros, terminos_extra=()):
    """R² y R² ajustado de cada término (regresión de un término); compuesto frente a sus simples (Oria SEM 03).

    El compuesto se marca ``mejora`` solo si su R² ajustado supera al mejor de:
    cada componente solo y la suma lineal de los componentes (dos términos).
    """
    candidatos = list(dict.fromkeys(list(parametros) + [canonico(t) for t in terminos_extra if canonico(t) != "BASE"]))
    simples = []
    for termino in candidatos:
        disponibles = [o for o in observaciones if all(f in o["atributos"] for f in factores(termino))]
        ajuste = ajustar(disponibles, [termino])
        simples.append({"termino": termino, "n": len(disponibles),
                        "compuesto": bool(_componentes(termino, parametros)),
                        "r2": None if ajuste is None else ajuste["r2"],
                        "r2_ajustado": None if ajuste is None else ajuste["r2_ajustado"]})
    por_termino = {s["termino"]: s for s in simples}
    compuestos = []
    for termino in candidatos:
        comp = _componentes(termino, parametros)
        if not comp or por_termino[termino]["r2_ajustado"] is None:
            continue
        rivales = []
        for c in comp:
            s = por_termino.get(c)
            if s is None:
                disponibles = [o for o in observaciones if all(f in o["atributos"] for f in factores(c))]
                a = ajustar(disponibles, [c])
                s = {"termino": c, "r2_ajustado": None if a is None else a["r2_ajustado"]}
            if s["r2_ajustado"] is not None:
                rivales.append((s["r2_ajustado"], c))
        disponibles = [o for o in observaciones if all(f in o["atributos"] for c in comp for f in factores(c))]
        aditivo = ajustar(disponibles, comp)
        if aditivo is not None and aditivo["r2_ajustado"] is not None:
            rivales.append((aditivo["r2_ajustado"], " + ".join(comp)))
        if not rivales:
            continue
        mejor = max(rivales)
        compuestos.append({"termino": termino, "componentes": comp,
                           "r2_ajustado": por_termino[termino]["r2_ajustado"],
                           "mejor_simple": mejor[1], "r2_ajustado_simple": mejor[0],
                           "mejora": por_termino[termino]["r2_ajustado"] > mejor[0] + 1e-12})
    return {"terminos": simples, "compuestos": compuestos}


# ------------------------------------------------------------- el pedido
def resolver_atributos(modelo, atributos=None, items=None):
    """Atributos del pedido: los aditivos se suman sobre ``items``; los demás los da el cliente."""
    atributos = dict(atributos or {})
    items = list(items or [])
    if not isinstance(atributos, dict) or any(not isinstance(i, dict) for i in items):
        raise ValueError("Los atributos deben ser un mapa y los ítems una lista de mapas")
    defs = modelo["parametros"]
    desconocidos = sorted(set(atributos) - set(defs))
    if desconocidos:
        raise ValueError("Atributo no declarado para la familia: " + ", ".join(desconocidos))
    valores, origen = {}, {}
    for cod, d in defs.items():
        if d.get("suma") and items:
            if cod in atributos:
                raise ValueError(f"{d['nombre']} se calcula de los ítems; no lo envíes también como atributo")
            total = 0.0
            for posicion, item in enumerate(items, 1):
                if d["suma"] == "1":
                    total += 1.0
                    continue
                producto = 1.0
                for f in factores(d["suma"]):
                    if item.get(f) in (None, ""):
                        raise ValueError(f"Ítem {posicion}: falta {f} para calcular {d['nombre']}")
                    producto *= _numero(item[f], f"Ítem {posicion}: {f}")
                total += producto
            valores[cod], origen[cod] = total, "suma de ítems"
        elif cod in atributos and atributos[cod] not in (None, ""):
            valores[cod], origen[cod] = _numero(atributos[cod], d["nombre"]), "cliente"
    return valores, origen


def _pct(x):
    return f"{100 * x:.0f} %"


def estimar(modelo, historia, atributos, k=K_CREDIBILIDAD):
    """Cantidad por inductor para el pedido, con origen, credibilidad y avisos."""
    if isinstance(k, bool):
        raise ValueError("k de credibilidad debe ser numérico")
    k = _numero(k, "k de credibilidad")
    if k <= 0:
        raise ValueError("k de credibilidad debe ser positivo")
    defs = modelo["parametros"]
    avisos = []
    # C42-1: rango declarado y rango observado en la historia (solo atributos que usa alguna regla).
    usados = {f for regla in modelo["reglas"].values() for t in regla["terminos"] for f in factores(t)}
    extrapolados, fuera_declarado, fuera_historia = set(), [], []
    for cod, valor in sorted(atributos.items()):
        if cod not in usados:
            continue
        d = defs[cod]
        if (d["minimo"] is not None and valor < d["minimo"]) or (d["maximo"] is not None and valor > d["maximo"]):
            extrapolados.add(cod)
            fuera_declarado.append(f"{d['nombre']} = {valor:g} {d['unidad']} "
                                   f"(declarado {'' if d['minimo'] is None else format(d['minimo'], 'g')}–"
                                   f"{'' if d['maximo'] is None else format(d['maximo'], 'g')})")
        observados = [o["atributos"][cod] for o in historia if cod in o["atributos"]]
        if observados and not min(observados) - 1e-9 <= valor <= max(observados) + 1e-9:
            extrapolados.add(cod)
            fuera_historia.append(f"{d['nombre']} = {valor:g} {d['unidad']} (historia {min(observados):g}–{max(observados):g})")
    if fuera_declarado:
        avisos.append("Extrapolación: el pedido sale del rango declarado en " + "; ".join(fuera_declarado)
                      + ". Confirma con el técnico antes de cotizar.")
    if fuera_historia:
        avisos.append(f"Extrapolación: el pedido sale del rango de la historia ({len(historia)} OT) en "
                      + "; ".join(fuera_historia) + ". La regla aprendida no se probó allí.")
    # Perfil por ítem: atributos aditivos divididos por el conteo (p. ej. kW por motor). Si el perfil cae
    # dentro de lo histórico, la extrapolación es de escala (tamaño del pedido), no de tipo de producto.
    conteo = next((c for c, d in defs.items() if d.get("suma") == "1" and c in atributos), None)
    if conteo and fuera_historia and atributos[conteo] > 0:
        perfil_fuera = []
        for cod in sorted(usados - {conteo}):
            if cod not in atributos or not defs[cod].get("suma"):
                continue
            ratios = [o["atributos"][cod] / o["atributos"][conteo] for o in historia
                      if cod in o["atributos"] and o["atributos"].get(conteo)]
            r = atributos[cod] / atributos[conteo]
            if ratios and not min(ratios) - 1e-9 <= r <= max(ratios) + 1e-9:
                perfil_fuera.append(f"{defs[cod]['nombre']} por {defs[conteo]['unidad'] or 'ítem'} = {r:g} "
                                    f"(historia {min(ratios):.3g}–{max(ratios):.3g})")
        avisos.append("Perfil por ítem fuera de lo histórico (la historia solo tiene estas mezclas): "
                      + "; ".join(perfil_fuera) + "." if perfil_fuera else
                      f"Por {defs[conteo]['unidad'] or 'ítem'}, el pedido está dentro del perfil histórico: "
                      "la extrapolación es de escala (tamaño del pedido), no de tipo de producto.")
    supuestos = sum(1 for o in historia if o["origen"] == "SUPUESTO")
    if supuestos:
        avisos.append(f"{supuestos} de {len(historia)} OT históricas tienen atributos SUPUESTOS: la parte «historia» "
                      "demuestra el mecanismo, no es evidencia estadística.")
    lineas = {}
    for ind, regla in sorted(modelo["reglas"].items()):
        terminos = regla["terminos"]
        faltan = sorted({f for t in terminos for f in factores(t) if f not in atributos})
        if faltan:
            raise ValueError(f"{ind}: faltan los atributos {', '.join(defs[f]['nombre'] for f in faltan)}")
        linea = {"inductor": ind, "k": k, "n": 0, "w": 0.0, "avisos": []}
        ing = regla["ingenieria"]
        if ing is not None:
            q_ing = ing["base"] + sum(c * valor_termino(t, atributos) for t, c in ing["coeficientes"].items())
            if not math.isfinite(q_ing) or q_ing < 0:
                raise ValueError(f"La regla de ingeniería de {ind} da una cantidad negativa para este pedido")
            linea["ingenieria"] = {"cantidad": q_ing, "base": ing["base"], "coeficientes": dict(ing["coeficientes"])}
        else:
            q_ing = None
            linea["ingenieria"] = None
        observaciones = [{"atributos": o["atributos"], "cantidad": o["inductores"][ind]} for o in historia
                         if all(f in o["atributos"] for t in terminos for f in factores(t))]
        ajuste = ajustar(observaciones, terminos) if terminos else None
        linea["n_historia"] = len(observaciones)
        q_hist = None
        if ajuste is not None:
            q_hist = ajuste["base"] + sum(ajuste["coeficientes"][t] * valor_termino(t, atributos) for t in terminos)
            linea["historia"] = {"cantidad": q_hist, "base": ajuste["base"], "coeficientes": ajuste["coeficientes"],
                                 "n": ajuste["n"], "r2": ajuste["r2"], "r2_ajustado": ajuste["r2_ajustado"]}
            if not math.isfinite(q_hist) or q_hist < 0:
                linea["avisos"].append(f"{ind}: la regla aprendida da una cantidad negativa para este pedido "
                                       "(fuera de lo observado); se usa solo ingeniería.")
                q_hist = None
        else:
            linea["historia"] = None
            if observaciones:
                linea["avisos"].append(f"{ind}: {len(observaciones)} OT no alcanzan para ajustar {len(terminos)} término(s) "
                                       f"(se necesitan {len(terminos) + 2} y que los términos varíen); w = 0.")
        if q_hist is not None and q_ing is not None:
            n = ajuste["n"]
            w = n / (n + k)
            linea.update(n=n, w=w, cantidad=w * q_hist + (1 - w) * q_ing,
                         origen=f"ingeniería {_pct(1 - w)} · historia {_pct(w)} (n={n}, k={k:g})")
        elif q_ing is not None:
            linea.update(cantidad=q_ing, origen=f"ingeniería 100 % · historia 0 % (n={len(observaciones)}, k={k:g})")
        elif q_hist is not None:
            linea.update(n=ajuste["n"], w=1.0, cantidad=q_hist,
                         origen=f"historia 100 % (sin regla de ingeniería; n={ajuste['n']})")
            linea["avisos"].append(f"{ind}: sin regla de ingeniería; la cantidad sale solo de la historia.")
        else:
            raise ValueError(f"{ind}: no hay regla de ingeniería ni historia suficiente para cotizar")
        linea["extrapolacion"] = any(f in extrapolados for t in terminos for f in factores(t))
        linea["comparacion"] = comparar_terminos(observaciones, defs, terminos) if len(observaciones) >= 3 else None
        linea["notas"] = list(regla["notas"])
        lineas[ind] = linea
    return {"familia": modelo["familia"], "atributos": dict(atributos), "lineas": lineas,
            "extrapolacion": sorted(extrapolados),
            "cantidades": {ind: l["cantidad"] for ind, l in lineas.items()}, "avisos": avisos,
            "n_historia": len(historia), "k": k}


def recomendar(linea, relevancia):
    """Texto de recomendación del criterio (simple o compuesto) para una línea ya costeada."""
    comp = linea.get("comparacion")
    if not comp or not comp["terminos"]:
        return "Sin historia suficiente (≥ 3 OT) para comparar criterios: se usa la regla declarada."
    medidos = [s for s in comp["terminos"] if s["r2_ajustado"] is not None and not s["compuesto"]]
    if not medidos:
        return "La historia no permite medir R² (la cantidad o los atributos no varían)."
    mejor = max(medidos, key=lambda s: s["r2_ajustado"])
    texto = f"Mejor criterio simple: {mejor['termino']} (R² aj. {mejor['r2_ajustado']:.3f})."
    ganadores = [c for c in comp["compuestos"] if c["mejora"]]
    if relevancia is not None and relevancia <= UMBRAL_RELEVANCIA:
        return texto + f" La línea pesa {_pct(relevancia)} (≤ 10 %): no se exige afinar el criterio (Oria SEM 03)."
    if ganadores:
        g = max(ganadores, key=lambda c: c["r2_ajustado"])
        return texto + (f" Se recomienda el compuesto {g['termino']} (R² aj. {g['r2_ajustado']:.3f} > "
                        f"{g['r2_ajustado_simple']:.3f} de {g['mejor_simple']}); el dueño decide si cambia la regla.")
    if comp["compuestos"]:
        return texto + " Ningún criterio compuesto supera al simple en R² ajustado: se mantiene el simple."
    return texto

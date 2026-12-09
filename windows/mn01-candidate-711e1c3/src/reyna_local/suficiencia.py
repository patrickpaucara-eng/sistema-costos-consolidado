"""Diagnóstico conservador de presencia de datos; no certifica calidad ni capacidad del motor."""
from math import isfinite
from openpyxl import load_workbook

ETIQUETAS = (
    'Totales de costos y ventas',
    'Consumos y horas asociados a órdenes',
    'Centros, actividades e inductores medidos',
    'Capacidad, estándares, merma y rechazos',
    'Al menos siete meses con hechos',
)


def detectar(tablas):
    def rows(n): return tablas.get(n, [])
    eventos = rows('EVENTO'); lineas = rows('LINEA'); medidas = rows('MEDIDA')
    eventos_ot = {e.get('EVE_NUM') for e in eventos if e.get('EVE_OBJ')}
    consumos = any(x.get('LIN_EVE') in eventos_ot and x.get('LIN_CAN') is not None for x in lineas)
    criterios_tiempo = {c.get('CRI_COD') for c in rows('CRITERIO') if str(c.get('CRI_UNI') or '').strip().lower() in ('h', 'hora', 'horas', 'min', 'minuto', 'minutos')}
    horas = any(x.get('MED_NIVEL') == 'OBJ' and x.get('MED_CAN') is not None and x.get('MED_CRIT') in criterios_tiempo for x in medidas)
    criterios = {x.get('MED_CRIT') for x in medidas if x.get('MED_CAN') is not None}
    periodos = {str(e.get('EVE_PER')) for e in eventos if e.get('EVE_PER')}
    costo = any(x.get('LIN_MTO') is not None or (x.get('LIN_CAN') is not None and x.get('LIN_CU_DOC') is not None) for x in lineas)
    venta = any(x.get('VTA_ING') is not None for x in rows('VENTA'))
    flags = [bool(eventos and costo and venta), bool(consumos and horas),
             bool(rows('CENTRO') and rows('ACTIVIDAD') and criterios),
             bool(any(m.get('MED_NIVEL') == 'CAP' for m in medidas) and
                  any(c.get('CMP_CAN_EST') is not None and c.get('CMP_MERMA') is not None for c in rows('COMPONENTE')) and rows('RECHAZO')),
             len(periodos) >= 7]
    nivel = -1
    for i, ok in enumerate(flags):
        if not ok: break
        nivel = i
    return {'nivel': nivel if nivel >= 0 else None, 'requisitos': [dict(nivel=i, descripcion=x, presente=flags[i]) for i,x in enumerate(ETIQUETAS)],
            'falta': ETIQUETAS[nivel + 1] if nivel < 4 else None,
            'aviso': 'Diagnóstico preliminar de datos presentes; no certifica calidad ni habilita cálculos.'}


def detectar_libro(libro):
    nombres = ('EVENTO','LINEA','MEDIDA','VENTA','CENTRO','ACTIVIDAD','COMPONENTE','RECHAZO','CRITERIO')
    wb=load_workbook(libro, read_only=True, data_only=True)
    try:
        tablas={}
        for nombre in nombres:
            if nombre not in wb: continue
            it=wb[nombre].values; headers=next(it, ())
            tablas[nombre]=[dict(zip(headers,row)) for row in it if any(v is not None for v in row)]
        return detectar(tablas)
    finally: wb.close()


_ESTADOS_DATO = {"OBSERVADO", "NO_OBSERVADO", "NA", "SUPUESTO"}


def _dato_tradicional(dato, etiqueta, periodo):
    if not isinstance(dato, dict):
        raise ValueError(f"{etiqueta}: declara valor y estado.")
    estado = str(dato.get("estado") or "").strip().upper().replace(" ", "_")
    if estado not in _ESTADOS_DATO:
        raise ValueError(f"{etiqueta}: estado debe ser OBSERVADO, NO_OBSERVADO, NA o SUPUESTO.")
    unidad = str(dato.get("unidad") or "").strip()
    fuente = str(dato.get("fuente") or "").strip()
    if not unidad or not fuente:
        raise ValueError(f"{etiqueta}: conserva unidad y fuente/procedencia.")
    per = str(dato.get("periodo") or "").strip()
    if not per:
        raise ValueError(f"{etiqueta}: declara el período de la medición.")
    if per != periodo:
        raise ValueError(f"{etiqueta}: el período no coincide con {periodo}.")
    valor = dato.get("valor")
    if estado in {"NO_OBSERVADO", "NA"}:
        if valor is not None:
            raise ValueError(f"{etiqueta}: {estado} requiere valor None; no usar cero.")
    else:
        if isinstance(valor, bool):
            raise ValueError(f"{etiqueta}: valor numérico inválido.")
        try:
            valor = float(valor)
        except (TypeError, ValueError):
            raise ValueError(f"{etiqueta}: valor numérico inválido.") from None
        if not isfinite(valor) or valor < 0:
            raise ValueError(f"{etiqueta}: valor debe ser finito y no negativo.")
    decision = str(dato.get("decision") or "").strip()
    if estado in {"NO_OBSERVADO", "NA"} and not decision:
        raise ValueError(f"{etiqueta}: asocia {estado} a una decisión siguiente.")
    return dict(etiqueta=etiqueta, estado=estado, valor=valor, unidad=unidad,
                fuente=fuente, decision=decision or None)


def _faltantes_tradicional(faltantes):
    if faltantes is None:
        return []
    if not isinstance(faltantes, list):
        raise ValueError("faltantes debe ser una lista de decisiones pendientes.")
    salida = []
    for fila in faltantes:
        if not isinstance(fila, dict):
            raise ValueError("Cada faltante requiere dato, estado y decision.")
        dato = str(fila.get("dato") or "").strip()
        estado = str(fila.get("estado") or "").strip().upper().replace(" ", "_")
        decision = str(fila.get("decision") or "").strip()
        if not dato or estado not in _ESTADOS_DATO or not decision:
            raise ValueError("Cada faltante requiere dato, estado válido y decision siguiente.")
        salida.append(dict(dato=dato, estado=estado, decision=decision))
    return salida


def costeo_tradicional_inicial(caso):
    """Calcula un pool tradicional inicial con tasa única y declara su alcance parcial.

    Fórmula: tasa = costo agregado del pool / total agregado del criterio;
    costo_i = tasa * criterio_i. Requiere el mismo período, unidades compatibles
    entre la base agregada y cada objeto, y un denominador observado o supuesto
    mayor que cero. No identifica actividades ni acredita causalidad. Un `NA`
    no se imputa; un cero observado sí participa como cero; un supuesto conserva
    su etiqueta. El resultado nunca se presenta como costo ABC ni costo completo.
    """
    if not isinstance(caso, dict):
        raise ValueError("El caso debe ser un mapa.")
    periodo = str(caso.get("periodo") or "").strip()
    if not periodo:
        raise ValueError("Declara el período del caso.")
    pool = _dato_tradicional(caso.get("costo_pool"), "costo_pool", periodo)
    base = _dato_tradicional(caso.get("criterio_total"), "criterio_total", periodo)
    faltantes_caso = _faltantes_tradicional(caso.get("faltantes"))
    if pool["unidad"] != "S/":
        raise ValueError("costo_pool: la unidad debe ser S/ para esta tasa.")

    items = caso.get("criterios_por_objeto") or []
    if not isinstance(items, list):
        raise ValueError("criterios_por_objeto debe ser una lista.")
    normalizados = []
    vistos = set()
    for fila in items:
        if not isinstance(fila, dict):
            raise ValueError("Cada criterio por objeto debe ser un mapa.")
        objeto = str(fila.get("objeto") or "").strip()
        if not objeto or objeto in vistos:
            raise ValueError("Cada objeto requiere un identificador único.")
        vistos.add(objeto)
        dato = _dato_tradicional(fila, f"criterio/{objeto}", periodo)
        if dato["unidad"] != base["unidad"]:
            raise ValueError(f"criterio/{objeto}: unidad distinta de criterio_total.")
        normalizados.append(dict(objeto=objeto, **dato))

    conocidos = sum(f["valor"] for f in normalizados if f["estado"] in {"OBSERVADO", "SUPUESTO"})
    if base["estado"] in {"OBSERVADO", "SUPUESTO"} and conocidos > base["valor"] + max(1e-9, abs(base["valor"]) * 1e-12):
        raise ValueError("La suma de criterios por objeto excede el total agregado.")
    faltantes_objeto = [dict(dato=f"criterio/{f['objeto']}", estado=f["estado"], decision=f["decision"])
                        for f in normalizados if f["estado"] in {"NO_OBSERVADO", "NA"}]
    if base["estado"] in {"OBSERVADO", "SUPUESTO"} and base["valor"] <= 0:
        return {
            "tipo": "COSTEO_TRADICIONAL_INICIAL", "estado": "PARCIAL",
            "metodo": "TASA_UNICA_TRADICIONAL", "es_abc": False,
            "periodo": periodo, "tasa": None, "asignaciones": [],
            "criterio_no_asignado": base["valor"],
            "costo_pool_no_asignado": pool["valor"] if pool["estado"] in {"OBSERVADO", "SUPUESTO"} else None,
            "faltantes": [*faltantes_objeto, *faltantes_caso,
                          dict(dato="criterio_total", estado="CERO_OBSERVADO",
                               decision="Obtener una base positiva antes de calcular una tasa; cero no es ausencia.")],
            "limitacion": "No se divide por cero ni se estima una base sustituta.",
        }

    usable_pool = pool["estado"] in {"OBSERVADO", "SUPUESTO"}
    usable_base = base["estado"] in {"OBSERVADO", "SUPUESTO"}
    if usable_pool and usable_base and base["valor"] > 0:
        tasa = pool["valor"] / base["valor"]
        asignaciones = [dict(objeto=f["objeto"], criterio=f["valor"], unidad=f["unidad"],
                             costo=tasa * f["valor"], estado=f["estado"], fuente=f["fuente"])
                        for f in normalizados if f["estado"] in {"OBSERVADO", "SUPUESTO"}]
        asignado = sum(f["costo"] for f in asignaciones)
        criterio_no_asignado = max(0.0, base["valor"] - conocidos)
        costo_no_asignado = max(0.0, pool["valor"] - asignado)
        faltantes = [*faltantes_objeto, *faltantes_caso]
        supuestos = [dict(dato=f["etiqueta"], fuente=f["fuente"], valor=f["valor"])
                     for f in (pool, base, *normalizados) if f["estado"] == "SUPUESTO"]
        return {
            "tipo": "COSTEO_TRADICIONAL_INICIAL", "estado": "PARCIAL",
            "metodo": "TASA_UNICA_TRADICIONAL", "es_abc": False,
            "formula": "tasa = costo_pool / criterio_total; costo_objeto = tasa * criterio_objeto",
            "periodo": periodo, "costo_pool": pool, "criterio_total": base,
            "tasa": tasa, "asignaciones": asignaciones,
            "criterio_no_asignado": criterio_no_asignado,
            "costo_pool_no_asignado": costo_no_asignado,
            "supuestos": supuestos, "faltantes": faltantes,
            "limitacion": "Asigna solo un pool agregado por una tasa tradicional; no es costo completo, ABC ni evidencia causal.",
        }

    faltantes = [*faltantes_objeto, *faltantes_caso]
    for dato in (pool, base):
        if dato["estado"] in {"NO_OBSERVADO", "NA"}:
            faltantes.append(dict(dato=dato["etiqueta"], estado=dato["estado"], decision=dato["decision"]))
    if not usable_pool:
        motivo = "No observado" if pool["estado"] == "NO_OBSERVADO" else "No aplica"
    elif not usable_base:
        motivo = "No observado" if base["estado"] == "NO_OBSERVADO" else "No aplica"
    else:
        motivo = "La tasa no es estimable con las entradas disponibles."
    return {
        "tipo": "COSTEO_TRADICIONAL_INICIAL", "estado": "PARCIAL",
        "metodo": "TASA_UNICA_TRADICIONAL", "es_abc": False,
        "periodo": periodo, "tasa": None, "asignaciones": [],
        "criterio_no_asignado": base["valor"],
        "costo_pool_no_asignado": pool["valor"],
        "faltantes": faltantes,
        "limitacion": f"{motivo}; no se imputa cero ni se fabrica un costo por objeto.",
    }

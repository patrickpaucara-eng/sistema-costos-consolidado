"""Puente de publicación financiera A06. No infiere efectivo desde devengo."""
from decimal import Decimal
from .presentacion_resultados import revisar
from .revelacion_gastos import conciliar

CAMPO = "finanzas_informe_v1"
TITULO = "Resultado y caja: trazabilidad financiera"
COLUMNAS = [("concepto", "Concepto"), ("importe", "Importe"),
            ("estado", "Estado"), ("fuente", "Fuente / alcance")]

def _fila(concepto, importe, fuente, estado=None):
    return dict(concepto=concepto, importe=importe,
                estado=estado or ("NO_DISPONIBLE" if importe is None else "PUBLICADO"),
                fuente=fuente)

def producir(r):
    """Consume el resultado nativo, no suma objetos ni reconstruye hechos."""
    e = revisar(r)
    rv = r.get("revelacion_gastos") or conciliar(r)
    partidas = r["estado_resultados"]
    categorias = {x["categoria"]: x["importe"] for x in e["categorias"]}
    def partida(nombre, categoria):
        v = [x["importe"] for x in partidas
             if x["concepto"] == nombre and x["categoria"] == categoria]
        if len(v) > 1:
            raise ValueError("Partida financiera ambigua: " + nombre)
        return -v[0] if v else None
    filas = [
        _fila("Costo de la síntesis " + r["sintesis"], r["kpi"].get("costo_total"),
              "kpi.costo_total; no equivale al costo de ventas"),
        _fila("Producción vendida (MD + MOD + CIF)",
              partida("Costo de ventas (MD + MOD + CIF de lo vendido)", "OPERACION"),
              "estado_resultados: costo de ventas, no inventario final"),
        _fila("Administración", partida("Gastos de administración", "OPERACION"), "estado_resultados"),
        _fila("Ventas / distribución", partida("Gastos de ventas", "OPERACION"), "estado_resultados"),
        _fila("Financieros", partida("Gastos financieros", "FINANCIACION"), "estado_resultados"),
        _fila("Inversión: resultado publicado", categorias["INVERSION"], "estado_resultados; no desembolso"),
    ]
    for x in e["subtotales"][:-1]:
        filas.append(_fila(x["concepto"], x["importe"], "Conciliación ER: partidas publicadas"))
    completo = all(v is not None for v in categorias.values())
    neto = float(sum(Decimal(str(v)) for v in categorias.values())) if completo else None
    filas.append(_fila("Resultado neto integral", neto,
                       "Cinco categorías ER requeridas; ausencia no significa cero"))
    filas.extend([
        _fila("Caja inicial", None, "No se publican saldos de efectivo", "NO_ESTIMABLE"),
        _fila("Flujo neto de caja", None, "Faltan cobros, pagos y plazos conciliados", "NO_ESTIMABLE"),
        _fila("Caja final", None, "No se infiere caja de utilidad o ahorro ABC", "NO_ESTIMABLE"),
    ])
    # Solo una extensión DT11.6 validada, nunca convertir margen devengado en caja.
    from .productor_puente import vista
    b = vista(r)
    if b is None:
        filas.append(_fila("Resultado con propuestas: no disponible", None,
                          "Falta puente nativo con base, supuestos y controlabilidad acreditados", "NO_ESTIMABLE"))
    else:
        from .puente_resultado_caja import CAMPOS, TOTALES, ETIQUETA
        fuente = ETIQUETA + " " + b['fuente']
        for f in b['filas']:
            for k, etiqueta in CAMPOS[1:]:
                filas.append(_fila(f['periodo'] + " | " + etiqueta, f[k], fuente, "ESCENARIO_CONDICIONADO"))
        for k, etiqueta in TOTALES:
            filas.append(_fila("Escenario seis meses | " + etiqueta, b['totales'][k], fuente, "ESCENARIO_CONDICIONADO"))
    for x in e["controles"]:
        filas.append(_fila("Control: " + x["concepto"], x["diferencia"],
                           "Diferencia respecto de KPI publicado", x["estado"]))
    filas.append(_fila("Naturaleza y función", None, rv["nota"], rv["estado"]))
    for x in rv["control"]:
        filas.append(_fila("Gasto reconocido: " + x["partida"], x["gasto"],
                           "No agregar nuevamente al ER; detalle " + x["estado"], x["estado"]))
        filas.append(_fila("Diferencia naturaleza: " + x["partida"], x["diferencia"],
                           "Partida menos detalle declarado: ver control naturaleza", x["estado"]))
    return dict(version=1, empresa=r["empresa"]["codigo"], periodo=r["periodo_actual"],
                sintesis=r["sintesis"], moneda=r["moneda"], filas=filas,
                naturaleza_funcion=rv["filas"], autorizable=False,
                dependencias=["Cobros/pagos/saldos con fuente y conciliación",
                              "Puente de escenario con base y controlabilidad acreditadas"])

def publicado(r):
    """Valida la extensión emitida por cálculo antes de presentarla; no la inventa."""
    if CAMPO not in r:
        return None
    esperado = producir(r)
    if r[CAMPO] != esperado:
        raise ValueError("Publicación financiera no concilia con resultado nativo")
    return esperado

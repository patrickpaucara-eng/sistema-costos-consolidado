"""Oráculo sintético para el Monte Carlo pedido en CONTRASTE_CLEIN.md, punto 2."""

import pytest

from reyna_local.analisis import escenarios


TOTALES = dict(ventas=500, MD=400, PD=0, SD=0, CIF=0, GAD=0, GVT=0, GFI=0)


def test_escenarios_remuestrea_pares_y_mide_el_riesgo_en_costos():
    # El ingenuo predice el último mes. Sus tres errores a un paso son
    # +100, +20 y +40 en ambas series, porque el margen es siempre 100.
    costos = [400, 400, 400, 400, 400, 400, 500, 520, 560]
    historia = [(f"2026-{mes:02d}", costo + 100, costo) for mes, costo in enumerate(costos, 1)]
    opciones = dict(n=10, semilla=0, presupuesto=440, par={"modelos": ["INGENUO"]})
    filas = escenarios(TOTALES, historia=historia, **opciones)
    assert filas == escenarios(TOTALES, historia=reversed(historia), **opciones)
    base = filas[0]
    assert base["fuente_incertidumbre"] == "MEDIDO"
    assert base["errores_fuera_muestra"] == 3
    assert base["aviso"] == "simula el margen, no recalcula toda la red ABC"
    assert base["semilla"] == 0 and base["simulaciones"] == 10
    assert base["margen_p05"] == base["margen_p50"] == base["margen_p95"] == 100
    assert base["prob_perdida"] == 0

    # Semilla 0: ocho réplicas a 420, una a 440 y una a 500. El P90 es
    # 440 + 0.1 × (500 − 440) = 446 y solo 500 supera el presupuesto y el P90.
    assert base["presupuesto"] == 440
    assert base["prob_superar_presupuesto"] == 0.10
    assert base["costo_p90"] == 446
    assert base["costo_medio_cola_p90"] == 500


def test_escenarios_marca_los_rangos_previos_como_supuesto_con_poca_historia():
    historia = [(f"2026-{mes:02d}", 500, 400) for mes in range(1, 9)]
    filas = escenarios(TOTALES, n=10, semilla=1, historia=historia)
    assert filas == escenarios(TOTALES, n=10, semilla=1)
    assert all(fila["fuente_incertidumbre"] == "SUPUESTO" for fila in filas)
    base = filas[0]
    assert base["presupuesto"] is None and base["prob_superar_presupuesto"] is None
    assert (base["margen_p05"], base["margen_p50"], base["margen_p95"]) == (67.28, 96.64, 117.42)


def test_escenarios_admite_presupuesto_cero_y_una_cola_sin_observaciones():
    historia = [(f"2026-{mes:02d}", 500, 400) for mes in range(1, 10)]
    base = escenarios(TOTALES, n=1, historia=historia, presupuesto=0)[0]
    assert base["fuente_incertidumbre"] == "SUPUESTO"
    assert base["errores_fuera_muestra"] == 3
    assert base["prob_superar_presupuesto"] == 1
    assert base["costo_medio_cola_p90"] is None
    with pytest.raises(ValueError, match="presupuesto.*finito"):
        escenarios(TOTALES, presupuesto=float("nan"))

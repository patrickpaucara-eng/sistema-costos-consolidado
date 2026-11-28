"""C41-5: el método vigente de proyección es el de menor WAPE fuera de muestra (casos a mano)."""
from pathlib import Path

from reyna_local.proyeccion import aplicar_metodo, medir_contra_ingenuos, metodo_vigente, proyectar_vigente, registrar_metodo

ROOT = Path(__file__).resolve().parents[1]


def _medidas():
    # Producto A, reales 100, 110, 120, 130, 140. El sistema proyectó 2 de más los meses 4 y 5: 132, 142.
    reales = {f"2026-0{i}": {"A": v} for i, v in enumerate([100, 110, 120, 130, 140], 1)}
    filas = [dict(periodo="2026-04", producto="A", proyectado=132, real=130),
             dict(periodo="2026-05", producto="A", proyectado=142, real=140)]
    return medir_contra_ingenuos(filas, reales)


def test_gana_el_sistema_cuando_tiene_menor_wape():
    # Sistema: |−2|+|−2| = 4 / 270 = 1.48 %. Último: 10+10 = 20/270 = 7.41 %. Promedio 3: (130−110)+(140−120) = 40/270 = 14.81 %.
    v = metodo_vigente(_medidas(), "2026-05")
    assert v["metodo"] == "sistema"
    assert v["wape_por_metodo"] == {"sistema": 1.48, "ultimo_valor": 7.41, "promedio_3": 14.81}
    assert v["vigente_desde"] == "2026-06" and v["evaluado_con_historia_hasta"] == "2026-05"
    assert "1.48 %" in v["motivo"] and "menor WAPE" in v["criterio"]


def test_gana_el_ultimo_valor_y_la_proyeccion_lo_usa():
    reales = {f"2026-0{i}": {"A": v} for i, v in enumerate([100, 100, 100, 100, 100], 1)}
    filas = [dict(periodo="2026-04", producto="A", proyectado=120, real=100),
             dict(periodo="2026-05", producto="A", proyectado=90, real=100)]
    v = metodo_vigente(medir_contra_ingenuos(filas, reales), "2026-05")
    assert v["metodo"] == "ultimo_valor" and v["wape_pct"] == 0
    assert "no le gana al modelo ingenuo" in v["motivo"]
    proy = {"base": "2026-05", "meses": [{"periodo": "2026-06", "total": {"costo_total": 95, "ingreso": 150, "margen": 55},
                                          "productos": [{"producto": "A", "costo_total": 95, "ingreso": 150, "margen": 55}]}]}
    aplicar_metodo(proy, reales, v)
    m = proy["meses"][0]
    assert m["productos"][0]["costo_total"] == 100 and m["productos"][0]["costo_total_sistema"] == 95
    assert m["total"] == {"costo_total": 100, "ingreso": 150, "margen": 50}
    assert m["total_sistema"]["costo_total"] == 95 and proy["metodo_vigente"]["metodo"] == "ultimo_valor"


def test_empate_y_sin_historia_quedan_en_el_sistema():
    reales = {f"2026-0{i}": {"A": 100} for i in range(1, 5)}
    filas = [dict(periodo="2026-04", producto="A", proyectado=100, real=100)]
    assert metodo_vigente(medir_contra_ingenuos(filas, reales), "2026-04")["metodo"] == "sistema"   # empate a 0 %
    v = metodo_vigente(medir_contra_ingenuos([], {}), "2026-04")
    assert v["metodo"] == "sistema" and v["wape_pct"] is None and "no hay meses comparables" in v["motivo"]


def test_registro_con_vigencia_solo_cuando_cambia(tmp_path):
    a = dict(metodo="sistema", vigente_desde="2026-05", wape_pct=3.0, motivo="x")
    b = dict(metodo="ultimo_valor", vigente_desde="2026-06", wape_pct=1.0, motivo="y")
    registrar_metodo(tmp_path, "E", a); registrar_metodo(tmp_path, "E", a)
    h = registrar_metodo(tmp_path, "E", b)
    assert [(x["metodo"], x["vigente_desde"]) for x in h] == [("sistema", "2026-05"), ("ultimo_valor", "2026-06")]


def test_servitec_proyecta_con_ultimo_valor_y_lo_dice(tmp_path):
    r = proyectar_vigente(ROOT / "casos/libros/segundo.xlsx", "SRV", 2, carpeta_registro=tmp_path)
    v = r["metodo_vigente"]
    assert v["metodo"] == "ultimo_valor" and v["vigente_desde"] == "2025-09"
    assert v["wape_por_metodo"]["ultimo_valor"] < min(v["wape_por_metodo"]["sistema"], v["wape_por_metodo"]["promedio_3"])
    assert "último valor" in v["motivo"]
    for m in r["meses"]:                                   # el último real (2025-08) se repite en el horizonte
        assert all(p["metodo"] == "ultimo_valor" for p in m["productos"])
        assert m["total"]["costo_total"] == round(sum(p["costo_total"] for p in m["productos"]), 2)
    assert r["meses"][0]["total"]["costo_total"] == r["meses"][1]["total"]["costo_total"] == 28882.4
    assert r["historial_metodo"][-1]["metodo"] == "ultimo_valor"


def test_escenarios_del_contrato_dicen_que_no_simulan_la_red():
    from reyna_local.analisis import escenarios
    t = dict(ventas=500, MD=400, PD=0, SD=0, CIF=0, GAD=0, GVT=0, GFI=0)
    hist = [(f"2026-{m:02d}", 500 + 10 * (m % 3), 400 + 7 * (m % 2)) for m in range(1, 13)]
    filas = escenarios(t, n=50, historia=hist, presupuesto=420)
    assert all(f["aviso"] == "simula el margen, no recalcula toda la red ABC" for f in filas)
    assert filas[0]["fuente_incertidumbre"] == "MEDIDO" and filas[0]["prob_superar_presupuesto"] is not None

"""ATR: costeo por atributos (ingeniería con 0 órdenes, credibilidad n/(n+k), compuesto de Oria, extrapolación)."""
from __future__ import annotations

import json
import math
import random
import threading
from pathlib import Path
from urllib.request import Request, urlopen

import pytest
from openpyxl import Workbook, load_workbook

from reyna_local import atributos as A
from reyna_local.__main__ import ReynaServer

ROOT = Path(__file__).resolve().parents[1]
SEGUNDO = ROOT / "casos/libros/segundo.xlsx"


def _libro(atributos, reglas, historia=None):
    """Libro en memoria con las tres hojas opcionales."""
    wb = Workbook()
    hoja = wb.create_sheet(A.HOJA_ATRIBUTO); hoja.append(A.COLUMNAS_ATRIBUTO)
    for fila in atributos: hoja.append(fila)
    hoja = wb.create_sheet(A.HOJA_REGLA); hoja.append(A.COLUMNAS_REGLA)
    for fila in reglas: hoja.append(fila)
    if historia is not None:
        hoja = wb.create_sheet(A.HOJA_OBJETO_ATRIBUTO); hoja.append(A.COLUMNAS_OBJETO_ATRIBUTO)
        for fila in historia: hoja.append(fila)
    return wb


def _modelo_ab():
    wb = _libro([("TOL", "A", "Largo", "m", 1, 10, None, None), ("TOL", "B", "Espesor", "mm", 1, 10, None, None)],
                [("TOL", "SOLD", "BASE", 2, "INGENIERIA", None), ("TOL", "SOLD", "A*B", 0.5, "INGENIERIA", None),
                 ("TOL", "SOLD", "A", 0.0, "APRENDIDA", "término a aprender")])
    return A.leer_modelos(wb)["TOL"]


def _hist(filas):
    return [{"objeto": f"OT{i}", "atributos": at, "origen": "REAL", "inductores": {"SOLD": y}}
            for i, (at, y) in enumerate(filas)]


def test_n0_usa_100_por_ciento_ingenieria_y_lee_productos():
    modelo = _modelo_ab()
    assert modelo["reglas"]["SOLD"]["ingenieria"] == {"base": 2.0, "coeficientes": {"A*B": 0.5}}
    assert modelo["reglas"]["SOLD"]["terminos"] == ["A*B", "A"]
    e = A.estimar(modelo, [], {"A": 4, "B": 3})
    linea = e["lineas"]["SOLD"]
    assert linea["w"] == 0 and linea["n"] == 0
    assert linea["cantidad"] == pytest.approx(2 + 0.5 * 12)
    assert linea["origen"].startswith("ingeniería 100 % · historia 0 %")
    assert linea["historia"] is None


def test_w_es_n_sobre_n_mas_k_exacto():
    modelo = _modelo_ab()
    random.seed(3)
    filas = []
    for _ in range(6):
        a, b = random.uniform(1, 10), random.uniform(1, 10)
        filas.append(({"A": a, "B": b}, 1 + 0.8 * a * b + 0.3 * a + random.uniform(-0.5, 0.5)))
    historia = _hist(filas)
    pedido = {"A": 5, "B": 5}
    ing = 2 + 0.5 * 25
    for k, w in ((5, 6 / 11), (2, 6 / 8)):
        linea = A.estimar(modelo, historia, pedido, k=k)["lineas"]["SOLD"]
        assert linea["n"] == 6 and linea["w"] == w
        hist = linea["historia"]["cantidad"]
        assert linea["cantidad"] == pytest.approx(w * hist + (1 - w) * ing)
        assert f"(n=6, k={k})" in linea["origen"]
    # El ajuste histórico es OLS: reproduce con datos exactos.
    exactos = _hist([({"A": a, "B": b}, 1 + 0.8 * a * b + 0.3 * a) for a, b in ((1, 2), (3, 1), (4, 4), (6, 2), (8, 5))])
    linea = A.estimar(modelo, exactos, pedido)["lineas"]["SOLD"]
    assert linea["historia"]["cantidad"] == pytest.approx(1 + 0.8 * 25 + 0.3 * 5)
    assert linea["historia"]["r2"] == pytest.approx(1)
    # Con n < términos + 2 no se ajusta: w = 0 y lo dice.
    pocos = A.estimar(modelo, exactos[:3], pedido)["lineas"]["SOLD"]
    assert pocos["w"] == 0 and pocos["cantidad"] == pytest.approx(ing)
    assert any("no alcanzan" in a for a in pocos["avisos"])
    with pytest.raises(ValueError):
        A.estimar(modelo, exactos, pedido, k=0)


def test_compuesto_solo_si_mejora_r2_ajustado_y_relevancia():
    parametros = {c: {"codigo": c, "nombre": c, "unidad": "u", "minimo": None, "maximo": None, "suma": None}
                  for c in ("A", "B")}
    random.seed(7)
    puntos = [(random.uniform(1, 10), random.uniform(1, 10)) for _ in range(12)]
    producto = [{"atributos": {"A": a, "B": b}, "cantidad": 0.5 * a * b * (1 + random.uniform(-0.02, 0.02))}
                for a, b in puntos]
    comp = A.comparar_terminos(producto, parametros, ["A*B"])
    fila = next(c for c in comp["compuestos"] if c["termino"] == "A*B")
    assert fila["componentes"] == ["A", "B"] and fila["mejora"] is True
    r2 = {t["termino"]: t for t in comp["terminos"]}
    assert r2["A*B"]["r2_ajustado"] > r2["A"]["r2_ajustado"] and r2["A*B"]["r2_ajustado"] > r2["B"]["r2_ajustado"]
    n = len(producto)
    assert r2["A"]["r2_ajustado"] == pytest.approx(1 - (1 - r2["A"]["r2"]) * (n - 1) / (n - 2))
    linea = {"comparacion": comp}
    assert "Se recomienda el compuesto A*B" in A.recomendar(linea, 0.40)
    assert "no se exige afinar" in A.recomendar(linea, 0.05)

    aditivo = [{"atributos": {"A": a, "B": b}, "cantidad": 3 * a + 2 * b + random.uniform(-0.1, 0.1)}
               for a, b in puntos]
    comp = A.comparar_terminos(aditivo, parametros, ["A*B"])
    fila = next(c for c in comp["compuestos"] if c["termino"] == "A*B")
    assert fila["mejora"] is False and fila["mejor_simple"] == "A + B"
    assert "Se recomienda" not in A.recomendar({"comparacion": comp}, 0.40)


def test_compuesto_por_item_se_compara_con_sus_simples():
    """Atributo aditivo kw*polos (suma por ítem) se trata como compuesto de Σkw y Σpolos."""
    defs = {"N": {"suma": "1"}, "KW": {"suma": "kw"}, "POL": {"suma": "polos"}, "KWP": {"suma": "kw*polos"}}
    assert A._componentes("KWP", defs) == ["KW", "POL"]
    assert A._componentes("KW", defs) == []


def test_extrapolacion_avisa_rango_historia_y_declarado():
    modelo = _modelo_ab()
    historia = _hist([({"A": a, "B": b}, 1 + a * b) for a, b in ((2, 2), (3, 4), (4, 3), (5, 5), (6, 2))])
    dentro = A.estimar(modelo, historia, {"A": 4, "B": 3})
    assert not any("Extrapolación" in a for a in dentro["avisos"]) and dentro["extrapolacion"] == []
    fuera = A.estimar(modelo, historia, {"A": 9, "B": 3})
    assert any("rango de la historia" in a and "Largo = 9" in a for a in fuera["avisos"])
    assert fuera["lineas"]["SOLD"]["extrapolacion"] is True and fuera["extrapolacion"] == ["A"]
    declarado = A.estimar(modelo, [], {"A": 12, "B": 3})
    assert any("rango declarado" in a and "Largo = 12" in a for a in declarado["avisos"])


def test_libros_sin_hojas_nuevas_siguen_funcionando():
    wb = Workbook()
    assert A.leer_modelos(wb) == {}
    frenosa = load_workbook(ROOT / "casos/libros/frenosa.xlsx", read_only=True, data_only=True)
    try:
        assert A.leer_modelos(frenosa) == {}
    finally:
        frenosa.close()
    # Regla sin historia (sin OBJETO_ATRIBUTO): la historia es vacía y se cotiza con ingeniería.
    wb = _libro([("F", "X", "X", "u", None, None, None, None)], [("F", "H", "X", 2, "INGENIERIA", None)])
    modelo = A.leer_modelos(wb)["F"]
    assert A.leer_historia(wb, modelo) == []
    with pytest.raises(ValueError, match="REG_ORIGEN"):
        A.leer_modelos(_libro([("F", "X", "X", "u", None, None, None, None)], [("F", "H", "X", 2, "OTRO", None)]))
    with pytest.raises(ValueError, match="no declarado"):
        A.leer_modelos(_libro([("F", "X", "X", "u", None, None, None, None)], [("F", "H", "X*Y", 2, "INGENIERIA", None)]))


def test_servitec_historia_supuesta_coherente_con_horas_existentes():
    wb = load_workbook(SEGUNDO, read_only=True, data_only=True)
    try:
        modelos = A.leer_modelos(wb)
        historia = {f: A.leer_historia(wb, m) for f, m in modelos.items()}
    finally:
        wb.close()
    assert set(modelos) == {"REB", "MPR"}
    assert all(p["origen"] == "SUPUESTO" for m in modelos.values() for p in m["parametros"].values())
    assert len(historia["REB"]) == len(historia["MPR"]) == 8
    for o in historia["REB"]:
        assert o["origen"] == "SUPUESTO"
        n = o["atributos"]["MOTORES"]
        # horas existentes del generador (no cambiadas): BOB 50 h, DES 20 h, PRU 10 h, cobre normal 14.7 kg por motor
        assert o["inductores"] == pytest.approx({"BOB": 50 * n, "DES": 20 * n, "PRU": 10 * n, "MAT_COBRE": 14.7 * n})


@pytest.fixture
def servidor(tmp_path):
    s = ReynaServer(tmp_path, 0); t = threading.Thread(target=s.serve_forever, daemon=True); t.start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown(); t.join(); s.server_close()


def _post(base, cuerpo):
    req = Request(base + "/api/pedido/cotizar", data=json.dumps(cuerpo).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=60) as r:
        return json.load(r)


def test_servitec_cotiza_motor_nuevo_con_desglose(servidor):
    with urlopen(servidor + "/api/pedido/familias?empresa=segundo", timeout=30) as r:
        familias = json.load(r)
    assert familias["familias"] == []                       # la pantalla actual (E48) sigue en modo actividades
    reb = next(f for f in familias["familias_atributos"] if f["codigo"] == "REB")
    assert reb["n_historia"] == 8 and reb["historia_supuesta"] and reb["items"] == ["kw", "polos", "trifasico"]
    q = _post(servidor, {"empresa": "segundo", "familia": "REB", "producto": "REB", "cliente": "Cliente nuevo",
                         "fecha_requerida": "2026-12-15", "precio_mercado": 3000, "margen_objetivo": 0.2,
                         "items": [{"kw": 15, "polos": 4, "trifasico": 1}]})
    assert q["metodo_cantidades"] == "ATRIBUTOS" and q["cantidad"] == 1
    assert q["atributos"] == {"MOTORES": 1, "SUM_KW": 15, "SUM_POLOS": 4, "SUM_KW_POLOS": 60, "TRIFASICOS": 1}
    lineas = {l["inductor"]: l for l in q["lineas_atributos"]}
    assert set(lineas) == {"DES", "BOB", "PRU", "MAT_COBRE"}
    w = 8 / 13
    esperado = {"BOB": (65.0, 50.0), "DES": (21.0, 20.0), "PRU": (11.0, 10.0), "MAT_COBRE": (17.7, 14.7)}
    for ind, (ing, hist) in esperado.items():
        l = lineas[ind]
        assert l["cantidad_ingenieria"] == pytest.approx(ing) and l["cantidad_historia"] == pytest.approx(hist, abs=1e-6)
        assert l["cantidad"] == pytest.approx(w * hist + (1 - w) * ing, abs=1e-4)
        assert l["origen"] == "ingeniería 38 % · historia 62 % (n=8, k=5)"
        assert l["r2"] == pytest.approx(1) and l["extrapolacion"] is True
    assert sum(l["importe"] for l in lineas.values()) == pytest.approx(q["costo_abc"], abs=0.05)
    assert math.isclose(sum(l["relevancia"] for l in lineas.values()), 1, abs_tol=1e-3)
    assert "Mejor criterio simple: MOTORES" in lineas["BOB"]["recomendacion"]
    assert any("rango de la historia" in a for a in q["avisos"])
    assert any("SUPUESTOS" in a for a in q["avisos"])
    assert q["estado"] == "PRELIMINAR"
    # k de política configurable por pedido; n=0 al pedir otra familia sin historia no aplica aquí.
    q2 = _post(servidor, {"empresa": "segundo", "familia": "REB", "producto": "REB", "cliente": "Cliente nuevo",
                          "fecha_requerida": "2026-12-15", "precio_mercado": 3000, "margen_objetivo": 0.2,
                          "credibilidad_k": 8, "items": [{"kw": 15, "polos": 4, "trifasico": 1}]})
    bob = next(l for l in q2["lineas_atributos"] if l["inductor"] == "BOB")
    assert bob["cantidad"] == pytest.approx(0.5 * 50 + 0.5 * 65, abs=1e-4)

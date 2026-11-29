# -*- coding: utf-8 -*-
"""K3 · Welch + TOST + Holm. Oráculo a mano (OT-K): D1, E1, D2 (horas de la actividad por orden).
Welch D1 vs E1 p ≈ 0.000294 · Welch D2 vs D1 p ≈ 0.806 · TOST(±1 h) D2 vs D1 p ≈ 0.0271 (verificado además con scipy 1.18)."""
import pytest
from reyna_local import variantes as V

D1 = [12.0, 13.0, 11.0, 12.5, 13.5, 12.2]
E1 = [9.0, 10.0, 9.5, 8.5, 10.5]
D2 = [12.4, 12.8, 11.9, 12.1, 13.0, 12.6]


def test_oraculo_welch():
    w = V.welch(D1, E1)
    assert w["p"] == pytest.approx(0.000294, abs=5e-7) and w["t"] == pytest.approx(5.7397, abs=1e-3) and w["gl"] == pytest.approx(8.8844, abs=1e-3)
    w2 = V.welch(D2, D1)
    assert w2["p"] == pytest.approx(0.806, abs=5e-4) and w2["diferencia"] == pytest.approx(0.1, abs=1e-9)


def test_oraculo_tost():
    t = V.tost(D2, D1, 1.0)
    assert t["p"] == pytest.approx(0.0271, abs=5e-5) and t["p"] == t["p_superior"]
    assert t["p_superior"] == pytest.approx(0.027079, abs=1e-6) and t["p_inferior"] == pytest.approx(0.012721, abs=1e-6)


def test_veredictos_de_un_par():
    assert V.comparar_par(D1, E1)["veredicto"] == "distintas"                       # p 0.0003 y |dif| 3.0 > margen 5 % (0.6)
    assert V.comparar_par(D2, D1, margen_abs=1.0)["veredicto"] == "equivalentes"     # TOST 0.0271 < 0.05
    assert V.comparar_par(D2, D1)["veredicto"] == "sin evidencia"                    # margen 5 % (≈0.62): no alcanza a demostrar equivalencia
    assert V.comparar_par(D2, D1, margen_abs=1.0, alfa=0.01)["veredicto"] == "sin evidencia"


def test_diferencia_pequena_aunque_significativa_no_es_distinta():
    a = [10.0, 10.1, 9.9, 10.0, 10.05, 9.95]; b = [10.3, 10.4, 10.2, 10.3, 10.35, 10.25]
    r = V.comparar_par(a, b, margen_abs=1.0)
    assert r["welch_p"] < 0.05 and r["veredicto"] == "equivalentes"                  # |dif| 0.3 < margen: significativa pero irrelevante


def test_holm():
    assert V.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert V.holm([0.5]) == [0.5]
    assert V.holm([0.9, 0.001]) == pytest.approx([0.9, 0.002])


def test_tres_variantes_con_holm():
    r = V.comparar({"D1": {"PRU": D1, "MAQ": [5.0, 5.2, 4.9, 5.1, 5.0, 5.3]}, "D2": {"PRU": D2, "MAQ": [5.1, 5.0, 5.2, 4.9, 5.1, 5.2]},
                    "E1": {"PRU": E1, "MAQ": [5.1, 5.2, 4.8, 5.0, 5.1]}}, margen_abs=1.0)
    par = {(p["a"], p["b"]): p for p in r["pares"]}
    assert par[("D1", "E1")]["veredicto"] == "distintas" and par[("D1", "E1")]["actividades_distintas"] == ["PRU"]
    assert par[("D2", "E1")]["veredicto"] == "distintas"
    pru = {(f["a"], f["b"]): f for f in r["por_actividad"]["PRU"]}
    ps = sorted(f["welch_p"] for f in pru.values())                                    # Holm: menor × 3, siguiente × 2, último × 1 (monótono)
    aj = sorted(f["p_welch_ajustado"] for f in pru.values())
    assert aj[0] == pytest.approx(min(1.0, 3 * ps[0])) and aj[-1] == pytest.approx(max(ps[-1], min(1.0, 2 * ps[1]), min(1.0, 3 * ps[0])))
    assert pru[("D1", "D2")]["p_welch_ajustado"] >= pru[("D1", "D2")]["welch_p"]
    assert r["parametros"]["correccion"].startswith("Holm")


def test_grupos_equivalentes_solo_si_todos_los_pares_lo_son():
    base = [10.0, 10.1, 9.9, 10.0, 10.05, 9.95]
    r = V.comparar({"A": {"X": base}, "B": {"X": [v + 0.05 for v in base]}, "C": {"X": [v + 5 for v in base]}}, margen_abs=1.0)
    assert r["grupos_equivalentes"] == [["A", "B"], ["C"]]


def test_entradas_invalidas():
    with pytest.raises(ValueError): V.welch([1.0], [1.0, 2.0])
    with pytest.raises(ValueError): V.tost(D1, D2, 0)
    with pytest.raises(ValueError): V.comparar({"A": {"X": D1}})
    with pytest.raises(ValueError): V.comparar_par([0.0, 0.0, 0.0], [1.0, 1.0, 1.0])  # margen relativo sobre media 0
    assert V.welch([1.0, 1.0], [1.0, 1.0])["p"] == 1.0                                # sin variación y sin diferencia

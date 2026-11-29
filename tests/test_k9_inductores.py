# -*- coding: utf-8 -*-
"""K9 · Inductores candidatos. Oráculo a mano: 8 meses, horas H, personas P, veces V; costo = 50·H·P exacto.
Calculado aparte (scipy.linregress): R² ajustado H 0.6554 · P 0.8293 · V −0.1143 · H·P 1.0000."""
import pytest
from reyna_local import inductores as I

H = [10, 12, 8, 15, 11, 9, 14, 13]; P = [2, 3, 2, 4, 2, 3, 3, 2]; Vv = [3, 5, 4, 3, 6, 2, 4, 5]
COSTO = [1000, 1800, 800, 3000, 1100, 1350, 2100, 1300]
UNI = dict(HORAS="h", PERS="persona", VECES="veces")


def _r(**kw): return I.comparar_inductores(COSTO, dict(HORAS=H, PERS=P, VECES=Vv), UNI, **kw)


def test_r2_ajustado_de_cada_candidato():
    c = {x["criterio"]: x for x in _r()["candidatos"]}
    assert c["HORAS"]["r2_ajustado"] == pytest.approx(0.6554, abs=5e-5) and c["PERS"]["r2_ajustado"] == pytest.approx(0.8293, abs=5e-5)
    assert c["VECES"]["r2_ajustado"] == pytest.approx(-0.1143, abs=5e-5)
    assert c["HORAS*PERS"]["r2_ajustado"] == pytest.approx(1.0, abs=1e-9)


def test_compuesto_solo_si_ambos_correlacionan():
    nombres = [x["criterio"] for x in _r()["candidatos"]]
    assert "HORAS*PERS" in nombres and not any("VECES" in n and "*" in n for n in nombres)   # V no correlaciona: no entra al compuesto


def test_propone_y_no_cambia_el_libro():
    r = _r(actual="HORAS")
    assert r["propuesta"] == "HORAS*PERS" and r["cambia_el_libro"] is False and r["decision"].startswith("proponer cambiar HORAS")
    assert r["candidatos"][0]["criterio"] == "HORAS*PERS" and r["candidatos"][0]["nivel_inductor"] == "intensidad"
    assert _r(actual="HORAS*PERS")["decision"] == "mantener HORAS*PERS"


def test_niveles_por_unidad_y_correccion():
    c = {x["criterio"]: x for x in _r(niveles=dict(PERS="intensidad"))["candidatos"]}
    assert (c["HORAS"]["nivel_inductor"], c["VECES"]["nivel_inductor"], c["PERS"]["nivel_inductor"]) == ("duración", "transacción", "intensidad")
    assert I.nivel_inductor("kg") == "sin clasificar"


def test_pocos_datos_o_sin_variacion_no_proponen():
    r = I.comparar_inductores([1, 2, 3, 4], dict(A=[1, 2, 3, 4]))
    assert r["propuesta"] is None and r["decision"].startswith("sin propuesta")
    r = I.comparar_inductores([5.0] * 8, dict(A=H))
    assert r["propuesta"] is None and r["candidatos"][0]["motivo"]


def test_series_desde_medidas_incluye_todos_los_criterios_con_historia():
    m = [dict(MED_PER=p, MED_EMP="X", MED_CRIT=c, MED_NIVEL="OBJ", MED_DEST=d, MED_CAN=q)
         for p in ("2025-01", "2025-02") for c, d, q in (("HORAS", "OT1", 2), ("HORAS", "OT2", 3), ("VECES", "OT1", 1))]
    m.append(dict(MED_PER="2025-01", MED_EMP="X", MED_CRIT="HORAS", MED_NIVEL="CAP", MED_DEST="ACT", MED_CAN=999))   # capacidad no es uso
    m.append(dict(MED_PER="2025-01", MED_EMP="X", MED_CRIT="SOLO1", MED_NIVEL="OBJ", MED_DEST="OT1", MED_CAN=1))       # no cubre todos los periodos
    assert I.series_desde_medidas(m, ["2025-01", "2025-02"], "X") == dict(HORAS=[5.0, 5.0], VECES=[1.0, 1.0])
    with pytest.raises(ValueError): I.comparar_inductores([1, 2], dict(A=[1]))

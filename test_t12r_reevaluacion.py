"""T12 reevaluada con futuros predictivos: PREDICCION_T16 como fuente de demanda física y TRAYECTORIA_T17 como riesgo
(NO_INTERVENIR y alternativa sobre la misma trayectoria). Sin dependencia circular: T16/T17 se registran en T12."""
import math
import random

import pytest
from conftest import cargar_fixture

import test_t12_impacto as P12
from test_t16_prediccion import meses, serie

EMP = "SYN-METAL"
OBJ = {"PROD-A": {"ventas": "V-PA"}, "PROD-B": {"ventas": "V-PB"}}


@pytest.fixture
def cli(servidor):
    cargar_fixture(servidor, "t01_ambiente_metal.json")
    cargar_fixture(servidor, "t02_perfil_metal.json")
    P12.propuesta(servidor)
    servidor.ok("POST", "/api/superior/abc/importar_t02", {"emp": EMP, "cod": "DESDE-T02"})
    rnd = random.Random(1201)
    pers = meses("2023-01", 36)
    serie(servidor, EMP, "V-PA", "VENTAS", "u", pers, [100 + 4 * math.sin(t / 2) + rnd.gauss(0, 2) for t in range(36)], {"obj": "PROD-A"})
    serie(servidor, EMP, "V-PB", "VENTAS", "u", pers, [95 + rnd.gauss(0, 3) for _ in range(36)], {"obj": "PROD-B"})
    return servidor


def prediccion(cli, corte="2026-01-01"):
    return cli.ok("POST", "/api/superior/prediccion/fisica", {"emp": EMP, "modelo": "DESDE-T02", "corte": corte, "objetos": OBJ})


def simulacion(cli, **sim):
    return cli.ok("POST", "/api/superior/simulacion/conjunta", {"emp": EMP, "modelo": "DESDE-T02", "corte": "2026-01-01", "objetos": OBJ,
                                                                "simulacion": dict({"n": 20, "semilla": 4}, **sim)})


def esc(p16, declarada):
    return {"BASE": {"escenario": "BASE", "fuente": "predicción T16 sellada", "futuro": {"tipo": "PREDICCION_T16", "sello": p16}},
            "ESTRES": {"escenario": "SHOCK", "fuente": "SHOCK T01 sobre la predicción T16",
                       "futuro": {"tipo": "PREDICCION_T16", "sello": p16}},
            "OPTIMISTA": {"escenario": "BASE", "fuente": "control: misma demanda declarada", "futuro": {"tipo": "DECLARADA", "series": declarada}}}


def test_t12_con_futuro_t16_equivale_a_la_misma_demanda_declarada(cli):
    p = prediccion(cli)
    assert p["series"]["V-PA"]["estado"] == "ESTIMABLE" and p["periodos_objetivo"] == meses("2026-02", 6)
    dem = {o: {x["periodo"]: x["fisico"]["objetos"][o]["buenas"] for x in p["proyeccion"]["periodos"]} for o in OBJ}
    r = cli.ok("POST", "/api/superior/impacto/calcular", {"emp": EMP, "propuesta": "PRO-1", "escenarios": esc(p["sello"], dem),
                                                           "alternativas": ["RENEG-21"]})
    g = P12.alt(r, "RENEG-21")
    b, o = g["escenarios"]["BASE"], g["escenarios"]["OPTIMISTA"]
    assert b["definicion"]["futuro"]["tipo"] == "PREDICCION_T16" and b["definicion"]["futuro"]["corte"] == "2026-01-01"
    assert "PRONOSTICO" in b["definicion"]["futuro"]["clase"]
    # metamórfico: la fuente T16 y la misma demanda declarada dan el mismo Δ (el adaptador no altera la economía)
    assert b["totales"]["delta_resultado"] == o["totales"]["delta_resultado"]
    assert [m["delta_resultado"] for m in b["mensual"]] == [m["delta_resultado"] for m in o["mensual"]]
    # coherencia física: RENEG-21 en marzo = horas de soldador pronosticadas × (20 − 21) − 500 (BASE, contrato vencido)
    h = 4 * dem["PROD-A"]["2026-03"] + 3.5 * dem["PROD-B"]["2026-03"]
    assert b["totales"]["delta_resultado"] == pytest.approx(-h - 500, abs=0.01)
    assert any("coincide con BASE" in a for a in r["advertencias"])
    # corte distinto: futuros no comparables
    p2 = prediccion(cli, corte="2026-01-02")
    cli.err("POST", "/api/superior/impacto/calcular", {"emp": EMP, "propuesta": "PRO-1", "escenarios": esc(p2["sello"], dem),
                                                        "alternativas": ["RENEG-21"]}, codigo="FUTUROS_NO_COMPARABLES")


def test_t12_riesgo_con_trayectorias_t17_y_control_determinista(cli):
    p = prediccion(cli)
    dem = {o: {x["periodo"]: x["fisico"]["objetos"][o]["buenas"] for x in p["proyeccion"]["periodos"]} for o in OBJ}
    s = simulacion(cli)
    assert s["estado"] == "ESTOCASTICO" and s["control_igual_T16"] is True
    body = {"emp": EMP, "propuesta": "PRO-1", "escenarios": esc(p["sello"], dem), "alternativas": ["RENEG-21"],
            "riesgo": {"tipo": "TRAYECTORIA_T17", "sello": s["sello"], "max_trayectorias": 12}}
    r = cli.ok("POST", "/api/superior/impacto/calcular", body)
    k = r["riesgo"]["alternativas"]["RENEG-21"]
    assert r["riesgo"]["n_trayectorias"] == 12 and k["no_estimables"] == 0
    d = k["delta_resultado"]
    assert d["P05"] <= d["P50"] <= d["P95"] and d["P05"] < d["P95"] and k["probabilidad_delta_negativo"] == 1
    # sin incertidumbre: cada trayectoria reproduce el Δ determinístico de T12 BASE con la predicción T16
    s0 = simulacion(cli, incertidumbre=False)
    assert s0["estado"] == "DETERMINISTICO"
    r0 = cli.ok("POST", "/api/superior/impacto/calcular", dict(body, riesgo={"tipo": "TRAYECTORIA_T17", "sello": s0["sello"],
                                                                             "max_trayectorias": 3}))
    d0 = r0["riesgo"]["alternativas"]["RENEG-21"]["delta_resultado"]
    base = P12.alt(r0, "RENEG-21")["escenarios"]["BASE"]["totales"]["delta_resultado"]
    assert d0["P05"] == d0["P95"] == pytest.approx(base, abs=0.01)
    cli.err("POST", "/api/superior/impacto/calcular", dict(body, riesgo={"tipo": "TRAYECTORIA_T17", "sello": "0" * 64}), codigo="NO_EXISTE")

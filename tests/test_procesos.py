"""P1 (OT-K): costeo por procesos continuos como función pura (src/reyna_local/procesos.py).

Oráculo de Oria (GE704W 2026-02), copiado con hoja y celda en tests/datos/oria_procesos/oria_procesos.csv
(generado por _extraer.py; SHA-256 de los libros en la columna sha256):
- SEM 05 «02 P02»: tres procesos en serie, sin inventario inicial; CU PT 14.704118, CT PT 36,760.29, IFPP 30,639.71;
  variante con 1,000 unidades perdidas en el proceso 1: CU 8.95 y costo por unidad perdida 1.79.
- SEM 05 «02 P07»: dos centros, promedio ponderado con inventario inicial, unidades añadidas, pérdidas normales y
  envases; CC1 CU 21.538734 y terminadas 3,446,197.52; CC2 CU 39.446332, terminadas 6,705,876.39, total 7,453,197.52.
- SEM 05 «02 P12»: costos unitarios propios de cada proceso (la solución de Oria no conserva; ver prueba).
- SEM 06 «03 P05»: producción equivalente MP 165 y CC 164; costo estándar de la producción real 169,308.
PEPS, merma anormal, merma normal cargada a terminadas y productos conjuntos: casos calculados a mano (abajo)."""
import csv, pathlib, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from reyna_local import procesos as P

_CSV = pathlib.Path(__file__).parent / "datos/oria_procesos/oria_procesos.csv"
O = {(r["caso"], r["concepto"]): float(r["valor"]) for r in csv.DictReader(open(_CSV, encoding="utf-8"))}
TOL = 1e-5


def o(caso, concepto): return O[(caso, concepto)]


def cerca(a, b, tol=TOL): return abs(a - b) <= tol * max(1.0, abs(b))


# ---------- SEM 05 P02: tres procesos en serie ----------
def _p02(proceso, recibidas=0, costo_recibido=0.0, perdidas=0):
    g = lambda c: o("P02", f"{proceso}.{c}")
    ut, up = g("UT"), g("UP")
    u = dict(iniciadas=0 if recibidas else ut + up + perdidas, recibidas=recibidas, terminadas=ut, final=up,
             perdida_normal=perdidas)
    av_md, av_cc = g("AV_MD"), g("AV_CC")
    el = dict(MD=dict(costo_periodo=g("CT_MD"), avance_final=av_md), PD=dict(costo_periodo=g("CT_PD"), avance_final=av_cc),
              CIF=dict(costo_periodo=g("CT_CIF"), avance_final=av_cc))
    if recibidas: el["TRANS"] = dict(costo_periodo=costo_recibido, avance_final=1)
    return P.costear_proceso(u, el)


def test_p02_cadena_de_tres_procesos():
    r1 = _p02("PR1")
    for c, e in (("CU_MD", "MD"), ("CU_PD", "PD"), ("CU_CIF", "CIF")):
        assert cerca(r1["elementos"][e]["cu"], o("P02", f"PR1.{c}"))
    assert cerca(r1["cu"], o("P02", "PR1.CU"))
    r2 = _p02("PR2", *P.transferir(r1))
    assert cerca(r2["elementos"]["MD"]["peq"], o("P02", "PR2.UEQ_MD")) and cerca(r2["elementos"]["PD"]["peq"], o("P02", "PR2.UEQ_CC"))
    for c, e in (("CU_MD", "MD"), ("CU_PD", "PD"), ("CU_CIF", "CIF")):
        assert cerca(r2["elementos"][e]["cu"], o("P02", f"PR2.{c}"))
    # Oria acumula costos unitarios: el CU propio del proceso es el total menos el transferido
    assert cerca(r2["cu"] - r2["elementos"]["TRANS"]["cu"], o("P02", "PR2.CU"))
    assert cerca(r2["costo_final"], o("P02", "PR2.IFPP"))
    r3 = _p02("PR3", *P.transferir(r2))
    assert cerca(r3["elementos"]["PD"]["peq"], o("P02", "PR3.UEQ_CC"))
    for c, e in (("CU_PD", "PD"), ("CU_CIF", "CIF")):
        assert cerca(r3["elementos"][e]["cu"], o("P02", f"PR3.{c}"))
    assert cerca(r3["cu"] - r3["elementos"]["TRANS"]["cu"], o("P02", "PR3.CU"))
    assert cerca(r3["costo_final"], o("P02", "PR3.IFPP"))
    assert cerca(r3["cu"], o("P02", "CU_PT")) and cerca(r3["costo_terminadas"], o("P02", "CT_PT"))
    assert cerca(r2["costo_final"] + r3["costo_final"], o("P02", "IFPP"))
    costo_propio = sum(r["costo_a_distribuir"] - r["elementos"].get("TRANS", {}).get("costo_total", 0) for r in (r1, r2, r3))
    assert cerca(costo_propio, o("P02", "CP"))  # 67,400 = terminadas + IFPP
    assert cerca(r3["costo_terminadas"] + r2["costo_final"] + r3["costo_final"], o("P02", "CP"))


def test_p02_unidades_perdidas_en_proceso_1():
    """5,000 unidades a costear, 1,000 se pierden: el costo total (35,800) lo absorben las 4,000 que quedan."""
    perd = o("P02", "PR1.PERDIDAS_VARIANTE")
    g = lambda c: o("P02", f"PR1.{c}")
    u = dict(iniciadas=g("UT"), terminadas=g("UT") - perd, perdida_normal=perd)
    el = {e: dict(costo_periodo=g(c), avance_final=1) for e, c in (("MD", "CT_MD"), ("PD", "CT_PD"), ("CIF", "CT_CIF"))}
    r = P.costear_proceso(u, el)
    assert cerca(r["cu"], o("P02", "PR1.CU_SIN_PERDIDAS"))
    assert cerca(sum(v["efecto_merma_normal"] for v in r["elementos"].values()), o("P02", "PR1.COSTO_UNIDAD_PERDIDA"))


# ---------- SEM 05 P07: dos centros, inventario inicial, añadidas, pérdidas y envases ----------
def _cc1():
    g = lambda c: o("P07", f"CC1.{c}")
    u = dict(inicial=g("U_INICIAL"), iniciadas=g("U_INICIADAS"), terminadas=g("U_TERMINADAS"), final=g("U_FINAL"),
             perdida_normal=g("U_PERDIDAS"))
    el = dict(MD=dict(costo_inicial=g("CI_MD"), costo_periodo=g("CP_MD"), avance_final=g("AV_FINAL_MD")),
              MOD=dict(costo_inicial=g("CI_MOD"), costo_periodo=g("CP_MOD"), avance_final=g("AV_FINAL_CC")),
              CIF=dict(costo_inicial=g("CI_CIF"), costo_periodo=g("CP_CIF"), avance_final=g("AV_FINAL_CC")))
    return P.costear_proceso(u, el)


def _cc2(recibidas, costo_recibido):
    g = lambda c: o("P07", f"CC2.{c}")
    u = dict(inicial=g("U_INICIAL"), recibidas=recibidas, anadidas=g("U_ANADIDAS"), terminadas=g("U_TERMINADAS"),
             final=g("U_FINAL"), perdida_normal=g("U_PERDIDAS"))
    el = dict(TRANS=dict(costo_inicial=g("CI_TRANS"), costo_periodo=costo_recibido, avance_final=1),
              MD=dict(costo_inicial=g("CI_MD"), costo_periodo=g("CP_MD"), avance_final=g("AV_FINAL_MD")),
              MOD=dict(costo_inicial=g("CI_MOD"), costo_periodo=g("CP_MOD"), avance_final=g("AV_FINAL_CC")),
              CIF=dict(costo_inicial=g("CI_CIF"), costo_periodo=g("CP_CIF"), avance_final=g("AV_FINAL_CC")),
              ENVASES=dict(costo_periodo=g("C_ENVASES"), avance_final=0))  # solo lo reciben las terminadas
    return P.costear_proceso(u, el)


def test_p07_centro_1():
    r = _cc1(); e = r["elementos"]
    for el in ("MD", "MOD", "CIF"):
        assert cerca(e[el]["costo_total"], o("P07", f"CC1.CT_{el}"))
        assert cerca(e[el]["cu"], o("P07", f"CC1.CU_{el}"))
        assert cerca(e[el]["final"], o("P07", f"CC1.IF_{el}"))
    assert cerca(e["MD"]["peq"], o("P07", "CC1.PEQ_MD")) and cerca(e["MOD"]["peq"], o("P07", "CC1.PEQ_CC"))
    assert cerca(r["cu"], o("P07", "CC1.CU"))
    assert cerca(r["costo_terminadas"], o("P07", "CC1.COSTO_TERMINADAS"))
    assert cerca(r["costo_a_distribuir"], o("P07", "CC1.COSTO_A_DISTRIBUIR"))


def test_p07_centro_2_con_lo_transferido_del_1():
    un, costo = P.transferir(_cc1())
    assert cerca(costo, o("P07", "CC2.CT_TRANS_RECIBIDO"))
    r = _cc2(un, costo); e = r["elementos"]
    for el in ("MD", "MOD", "CIF"):
        assert cerca(e[el]["costo_total"], o("P07", f"CC2.CT_{el}"))
        assert cerca(e[el]["cu"], o("P07", f"CC2.CU_{el}"))
        assert cerca(e[el]["final"], o("P07", f"CC2.IF_{el}"))
    assert cerca(e["MD"]["peq"], o("P07", "CC2.PEQ_MD")) and cerca(e["MOD"]["peq"], o("P07", "CC2.PEQ_CC"))
    # transferido: 4,321,198 / 194,000 = 22.274214 = 21.605988 (con las perdidas) + 0.668226 (costo por unidad perdida)
    assert cerca(e["TRANS"]["cu"], o("P07", "CC2.CU_TRANS"))
    assert cerca(e["TRANS"]["efecto_merma_normal"], o("P07", "CC2.COSTO_UNIDAD_PERDIDA"))
    assert cerca(e["TRANS"]["cu"] - e["TRANS"]["efecto_merma_normal"], o("P07", "CC2.CU_TRANS_CON_PERDIDAS"))
    assert cerca(e["TRANS"]["final"], o("P07", "CC2.IF_TRANS"))
    assert cerca(e["ENVASES"]["cu"], o("P07", "CC2.CU_ENVASES")) and e["ENVASES"]["final"] == 0
    assert cerca(r["cu"], o("P07", "CC2.CU"))
    assert cerca(r["costo_terminadas"], o("P07", "CC2.COSTO_TERMINADAS"))
    assert cerca(r["costo_a_distribuir"], o("P07", "CC2.COSTO_A_DISTRIBUIR"))
    assert cerca(r["costo_terminadas"] + r["costo_final"], o("P07", "CC2.COSTO_A_DISTRIBUIR"))


# ---------- SEM 05 P12 ----------
def test_p12_costos_unitarios_propios():
    g = lambda c: o("P12", c)
    r1 = P.costear_proceso(dict(iniciadas=g("PR1.UT"), terminadas=g("PR1.UT")),
                           {e: dict(costo_periodo=g(f"PR1.CT_{e}"), avance_final=1) for e in ("MD", "PD", "CIF")})
    for e in ("MD", "PD", "CIF"): assert cerca(r1["elementos"][e]["cu"], g(f"PR1.CU_{e}"))
    assert cerca(r1["cu"], g("PR1.CU"))
    ut, up, pe = g("PR2.UT"), g("PR2.UP"), g("PR2.UPERD")
    r2 = P.costear_proceso(dict(recibidas=ut + up + pe, terminadas=ut, final=up, perdida_normal=pe),
                           dict(MD=dict(costo_periodo=g("PR2.CT_MD"), avance_final=g("PR2.AV_MD")),
                                PD=dict(costo_periodo=g("PR2.CT_PD"), avance_final=g("PR2.AV_CC")),
                                CIF=dict(costo_periodo=g("PR2.CT_CIF"), avance_final=g("PR2.AV_CC"))))
    assert cerca(r2["elementos"]["MD"]["peq"], g("PR2.UEQ_MD")) and cerca(r2["elementos"]["PD"]["peq"], g("PR2.UEQ_CC"))
    for e in ("MD", "PD", "CIF"): assert cerca(r2["elementos"][e]["cu"], g(f"PR2.CU_{e}"))
    assert cerca(r2["cu"], g("PR2.CU"))


def test_p12_flujo_de_oria_no_cuadra_y_se_rechaza():
    """El proceso I entrega 1,200 unidades y el II distribuye 800 + 250 + 50 = 1,100. La solución de Oria (CU PT
    31.047619, IFPP 7,411.90) suma costos unitarios sin reasignar lo transferido de las perdidas: no conserva y no se
    reproduce a propósito. La función rechaza el flujo descuadrado."""
    g = lambda c: o("P12", c)
    with pytest.raises(ValueError, match="no cuadra"):
        P.costear_proceso(dict(recibidas=g("PR1.UT"), terminadas=g("PR2.UT"), final=g("PR2.UP"), perdida_normal=g("PR2.UPERD")),
                          dict(MD=dict(costo_periodo=1, avance_final=1)))


# ---------- SEM 06 P05: producción equivalente para el costo estándar ----------
def test_sem06_p05_produccion_equivalente_y_costo_estandar():
    g = lambda c: o("S06P05", c)
    u = dict(iniciadas=g("U_TERMINADAS") + g("U_FINAL"), terminadas=g("U_TERMINADAS"), final=g("U_FINAL"))
    peq_mp = P.produccion_equivalente(u, g("AV_FINAL_MP")); peq_cc = P.produccion_equivalente(u, g("AV_FINAL_CC"))
    assert cerca(peq_mp, g("PEQ_MP")) and cerca(peq_cc, g("PEQ_CC"))
    est = dict(MP=peq_mp * g("EST_MP_UNIT"), PD=peq_cc * g("EST_PD_UNIT"), CI=peq_cc * g("EST_CI_UNIT"))
    for k, v in est.items(): assert cerca(v, g(f"EST_PROD_REAL_{k}"))
    assert cerca(sum(est.values()), g("EST_PROD_REAL_TOTAL"))


# ---------- casos a mano ----------
# Inicial 1,000 u (MD 100 %, CC 40 %; MD 5,000, CC 2,000); iniciadas 9,000; terminadas 8,000; final 2,000
# (MD 100 %, CC 50 %); período MD 45,000, CC 34,400.
# PEPS: PEQ MD = 7,000 + 0 + 2,000 = 9,000 → 5; PEQ CC = 7,000 + 600 + 1,000 = 8,600 → 4.
#   terminadas = 7,000 + 600 × 4 + 7,000 × 9 = 72,400; final = 2,000 × 5 + 1,000 × 4 = 14,000; total 86,400.
# PROMEDIO: PEQ MD 10,000 → 50,000/10,000 = 5; PEQ CC 9,000 → 36,400/9,000 = 4.0444…;
#   final = 10,000 + 4,044.44 = 14,044.44; terminadas = 86,400 − 14,044.44 = 72,355.56.
_U = dict(inicial=1000, iniciadas=9000, terminadas=8000, final=2000)
_E = dict(MD=dict(costo_inicial=5000, costo_periodo=45000, avance_final=1, avance_inicial=1),
          CC=dict(costo_inicial=2000, costo_periodo=34400, avance_final=.5, avance_inicial=.4))


def test_peps_a_mano():
    r = P.costear_proceso(_U, _E, metodo="PEPS")
    assert cerca(r["elementos"]["MD"]["peq"], 9000) and cerca(r["elementos"]["CC"]["peq"], 8600)
    assert cerca(r["elementos"]["MD"]["cu"], 5) and cerca(r["elementos"]["CC"]["cu"], 4)
    assert cerca(r["costo_terminadas"], 72400) and cerca(r["costo_final"], 14000)
    assert cerca(r["costo_a_distribuir"], 86400)


def test_promedio_a_mano():
    r = P.costear_proceso(_U, _E)
    assert cerca(r["elementos"]["MD"]["cu"], 5) and cerca(r["elementos"]["CC"]["cu"], 36400 / 9000)
    assert cerca(r["costo_final"], 14044.444444) and cerca(r["costo_terminadas"], 72355.555556)


def test_peps_sin_avance_inicial_se_rechaza():
    e = {k: {kk: vv for kk, vv in v.items() if kk != "avance_inicial"} for k, v in _E.items()}
    with pytest.raises(ValueError, match="avance_inicial"): P.costear_proceso(_U, e, metodo="PEPS")


# Merma: iniciadas 10,000; terminadas 8,000; final 1,000 (MD 100 %, CC 50 %); normal 500 y anormal 500, detectadas
# al final (avance 1).
# OMITIR: MD 47,500 / (8,000 + 1,000 + 500 anormal) = 5; CC 45,000 / (8,000 + 500 + 500) = 5.
#   anormal = 500 × 10 = 5,000 (sale del costo); final = 5,000 + 2,500 = 7,500; terminadas = 80,000. Total 92,500.
# TERMINADAS: MD 50,000 / 10,000 = 5; CC 47,500 / 9,500 = 5; merma normal 500 × 10 = 5,000 va a las terminadas:
#   terminadas = 80,000 + 5,000 = 85,000; final 7,500; anormal 5,000. Total 97,500.
_UM = dict(iniciadas=10000, terminadas=8000, final=1000, perdida_normal=500, perdida_anormal=500)


def test_merma_anormal_sale_del_costo():
    r = P.costear_proceso(_UM, dict(MD=dict(costo_periodo=47500, avance_final=1), CC=dict(costo_periodo=45000, avance_final=.5)))
    assert cerca(r["elementos"]["MD"]["cu"], 5) and cerca(r["elementos"]["CC"]["cu"], 5)
    assert cerca(r["perdida_anormal"], 5000) and cerca(r["costo_final"], 7500) and cerca(r["costo_terminadas"], 80000)
    assert r["merma_normal_cargada"] == 0


def test_merma_normal_cargada_a_terminadas():
    r = P.costear_proceso(_UM, dict(MD=dict(costo_periodo=50000, avance_final=1), CC=dict(costo_periodo=47500, avance_final=.5)),
                          merma_normal="TERMINADAS")
    assert cerca(r["cu"], 10) and cerca(r["merma_normal_cargada"], 5000)
    assert cerca(r["costo_terminadas"], 85000) and cerca(r["costo_final"], 7500) and cerca(r["perdida_anormal"], 5000)


# Conjuntos: costo conjunto 60,000. A 1,000 u × 50 − separable 10,000 = VNR 40,000; B 2,000 × 20 = 40,000;
# C 500 × 40 = 20,000. VNR: A 24,000 (+10,000 separable = 34,000), B 24,000, C 12,000.
# Unidades (3,500): A 60,000 × 1,000/3,500 = 17,142.857; B 34,285.714; C 8,571.429.
_CONJ = [dict(codigo="A", unidades=1000, precio=50, costo_separable=10000), dict(codigo="B", unidades=2000, precio=20),
         dict(codigo="C", unidades=500, precio=40)]


def test_conjuntos_por_vnr():
    f = {x["codigo"]: x for x in P.repartir_conjuntos(60000, _CONJ)}
    assert cerca(f["A"]["costo_conjunto"], 24000) and cerca(f["A"]["costo"], 34000) and cerca(f["A"]["costo_unitario"], 34)
    assert cerca(f["B"]["costo"], 24000) and cerca(f["C"]["costo"], 12000)
    assert cerca(sum(x["costo_conjunto"] for x in f.values()), 60000)


def test_conjuntos_por_unidades():
    f = {x["codigo"]: x for x in P.repartir_conjuntos(60000, _CONJ, base="UNIDADES")}
    assert cerca(f["A"]["costo"], 17142.857143) and cerca(f["B"]["costo"], 34285.714286) and cerca(f["C"]["costo"], 8571.428571)


def test_conjunto_con_vnr_no_positivo_se_rechaza():
    with pytest.raises(ValueError, match="VNR"):
        P.repartir_conjuntos(100, [dict(codigo="X", unidades=10, precio=1, costo_separable=20), dict(codigo="Y", unidades=1, precio=5)])


# ---------- validaciones ----------
def test_avance_fuera_de_rango_y_costo_sin_unidades():
    with pytest.raises(ValueError, match="entre 0 y 1"):
        P.costear_proceso(dict(iniciadas=10, terminadas=10), dict(MD=dict(costo_periodo=1, avance_final=1.5)))
    with pytest.raises(ValueError, match="sin unidades equivalentes"):
        P.costear_proceso(dict(iniciadas=10, final=10), dict(ENV=dict(costo_periodo=5, avance_final=0)))


# ---------- punto de enlace para K1 ----------
def test_enlace_objeto_proceso_inv_proceso_y_liquidacion():
    """El centro 1 de P07 como OBJETO PROCESO: el inventario inicial llega como filas de INV_PROCESO, sale el
    inventario final por elemento (INV_PROCESO del período) y la liquidación hacia el componente."""
    g = lambda c: o("P07", f"CC1.{c}")
    obj = dict(OBJ_NUM="PR-CC1-2026-06", OBJ_EMP="E1", OBJ_PRO="CC1", OBJ_TIPO="PROCESO")
    ini = [dict(IPR_PER="2026-05", IPR_OBJ="PR-CC1-2026-06", IPR_ELE=e, IPR_VAL=g(f"CI_{e}"), IPR_EMP="E1") for e in ("MD", "MOD", "CIF")]
    ini.append(dict(IPR_PER="2026-05", IPR_OBJ="OTRO", IPR_ELE="MD", IPR_VAL=999, IPR_EMP="E1"))  # otro objeto: no entra
    av = dict(MD=dict(avance_final=g("AV_FINAL_MD")), MOD=dict(avance_final=g("AV_FINAL_CC")), CIF=dict(avance_final=g("AV_FINAL_CC")))
    u = dict(inicial=g("U_INICIAL"), iniciadas=g("U_INICIADAS"), terminadas=g("U_TERMINADAS"), final=g("U_FINAL"),
             perdida_normal=g("U_PERDIDAS"))
    s = P.costear_objeto_proceso(obj, "2026-06", {e: g(f"CP_{e}") for e in ("MD", "MOD", "CIF")}, ini, u, av, recurso="COMP_CC1")
    assert cerca(s["resultado"]["costo_terminadas"], o("P07", "CC1.COSTO_TERMINADAS"))
    ipr = {f["IPR_ELE"]: f for f in s["inv_proceso"]}
    assert set(ipr) == {"MD", "MOD", "CIF"} and all(f["IPR_PER"] == "2026-06" and f["IPR_EMP"] == "E1" for f in ipr.values())
    for e in ("MD", "MOD", "CIF"): assert cerca(ipr[e]["IPR_VAL"], o("P07", f"CC1.IF_{e}"))
    (liq,) = s["liquidacion"]
    assert liq["recurso"] == "COMP_CC1" and liq["unidades"] == g("U_TERMINADAS") and cerca(liq["costo_unitario"], o("P07", "CC1.CU"))
    with pytest.raises(ValueError, match="PROCESO"):
        P.costear_objeto_proceso({**obj, "OBJ_TIPO": ""}, "2026-06", {}, [], u, av)


def test_enlace_con_productos_conjuntos():
    obj = dict(OBJ_NUM="PR-X", OBJ_EMP="E1", OBJ_TIPO="PROCESO")
    s = P.costear_objeto_proceso(obj, "2026-06", dict(MD=60000), [], dict(iniciadas=1000, terminadas=1000),
                                 dict(MD=dict(avance_final=1)), conjuntos=_CONJ)
    assert s["inv_proceso"] == [] and {x["recurso"]: round(x["costo"], 6) for x in s["liquidacion"]} == {"A": 34000, "B": 24000, "C": 12000}

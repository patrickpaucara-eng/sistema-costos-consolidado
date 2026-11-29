"""R4: ABC frente a tradicional con subvención cruzada (`reyna_local.abc_vs_tradicional`).
Oráculos: (1) Oria SEM07 P10 — CIF unitario tradicional TV19 135.5140 · TV20 54.2056 · TV25 216.8224; ABC TV19 89.7222 ·
TV20 83.6364 · TV25 234.5000 (las mismas cifras de `tests/test_regresion_oria.py`). (2) SERVITEC agosto 2025, a mano:
ALQ/ENE/SUP 7,000 → MANT 1,250 · CAL 950 · TALLER 4,800; recíproco M = 1,250 + 0.1 C, C = 950 + 0.2 M → TALLER 7,000 →
DES 2,100 · BOB 3,500 · PRU 1,400 (ocio 12 %: 168) → REB 1,400 + 3,500 + 770 + 105 = 5,775; MPR 700 + 462 + 63 = 1,225.
Tasa única por unidades: 7,000 / 22 = 318.1818 por unidad. (3) Caso de muestra del motor (`reparto_etapas.CASOS[0]`):
LUZ 1,000 por HS 1:2 → 333.33 / 666.67; departamental CORTES/HS → 387.5 / 612.5 (cifra del propio caso)."""
import json, pathlib
import pytest
from metodos import reparto_etapas as R
from reyna_local import abc_vs_tradicional as A

RAIZ = pathlib.Path(__file__).resolve().parents[1]
P10 = RAIZ / "casos/oria/P10.xlsx"
SRV = RAIZ / "casos/libros/segundo.xlsx"
ORIA_TRA = {"TV19": 135.5140, "TV20": 54.2056, "TV25": 216.8224}
ORIA_ABC = {"TV19": 89.7222, "TV20": 83.6364, "TV25": 234.5000}


@pytest.fixture(scope="module")
def p10():
    paq = json.load(open(RAIZ / "casos/oria/P10_paquete_abc.json", encoding="utf-8"))
    return A.comparar(P10, "2026-01", "P10", paquete_abc=paq)


@pytest.fixture(scope="module")
def srv():
    return A.comparar(SRV, "2025-08", "SRV")


@pytest.fixture(scope="module")
def srv_unidades():
    return A.comparar(SRV, "2025-08", "SRV", base="UNIDADES")


def _prod(r):
    return {f["producto"]: f for f in r["productos"]}


def _etiqueta_por_signo(f):
    d = f["diferencia_total"]
    return A.SOBRE if d > 1e-9 else A.SUB if d < -1e-9 else A.IGUAL


# ---------------------------------------------------------------- (a) oráculo Oria P10
@pytest.mark.parametrize("tv", sorted(ORIA_TRA))
def test_p10_seis_cifras_de_oria(p10, tv):
    f = _prod(p10)[tv]
    assert abs(f["cif_unitario_tradicional"] - ORIA_TRA[tv]) < 1e-4
    assert abs(f["cif_unitario_abc"] - ORIA_ABC[tv]) < 1e-4
    assert abs(f["diferencia_unitaria"] - (ORIA_TRA[tv] - ORIA_ABC[tv])) < 2e-4


def test_p10_subvencion_cruzada_segun_signo(p10):
    p = _prod(p10)
    assert p["TV19"]["etiqueta"] == A.SOBRE                       # 135.5140 > 89.7222
    assert p["TV20"]["etiqueta"] == A.SUB and p["TV25"]["etiqueta"] == A.SUB
    assert all(f["etiqueta"] == _etiqueta_por_signo(f) for f in p.values())
    assert abs(p["TV19"]["distorsion_pct"] - (135.5140 / 89.7222 - 1) * 100) < 1e-2


def test_p10_evidencia_y_limites(p10):
    assert p10["evidencia"] == "oráculo Oria SEM07 P10"
    assert p10["base"]["criterio"] == "HR_PD" and p10["base"]["origen"] == "medida HR_PD del libro"
    assert p10["precision"] is None and p10["precision_motivo"]
    assert p10["departamental"]["disponible"] is False and "Un solo centro productivo" in p10["departamental"]["motivo"]


# ---------------------------------------------------------------- (b) conservación
@pytest.mark.parametrize("caso", ["p10", "srv", "srv_unidades"])
def test_conservacion(caso, request):
    r = request.getfixturevalue(caso); c = r["conservacion"]
    assert c["conserva"] is True
    assert abs(c["suma_abc"] - c["cif_periodo"]) < 1e-6 and abs(c["suma_tradicional"] - c["cif_periodo"]) < 1e-6
    assert abs(sum(f["cif_abc"] for f in r["productos"]) - c["cif_periodo"]) < 1e-6
    assert abs(sum(f["cif_tradicional"] for f in r["productos"]) - c["cif_periodo"]) < 1e-6


def test_conservacion_p10_igual_al_indirecto_del_periodo(p10):
    assert abs(p10["conservacion"]["cif_periodo"] - p10["conservacion"]["indirecto_periodo"]) < 1e-6   # P10 no tiene ADM


# ---------------------------------------------------------------- (c) SERVITEC agosto 2025
def test_servitec_abc_a_mano(srv):
    p = _prod(srv)
    assert abs(p["REB"]["cif_abc"] - 5775) < 1e-6 and abs(p["MPR"]["cif_abc"] - 1225) < 1e-6
    assert abs(p["REB"]["ocio_abc"] - 105) < 1e-6 and abs(p["MPR"]["ocio_abc"] - 63) < 1e-6
    assert abs(srv["conservacion"]["cif_periodo"] - 7000) < 1e-6      # 9,000 de indirectos − 2,000 de administración


def test_servitec_corre_conserva_y_etiqueta(srv):
    assert srv["evidencia"] == "demostración (datos sintéticos)"
    assert srv["base"]["origen"] == "derivada" and srv["base"]["nota"]
    assert srv["conserva_todos_los_periodos"] is True and not srv["periodos_sin_calculo"]
    assert all(f["etiqueta"] == _etiqueta_por_signo(f) for f in srv["productos"])
    assert "Un solo centro productivo" in srv["departamental"]["motivo"]


def test_servitec_por_horas_pd_no_hay_subvencion(srv):
    # TALLER → DES/BOB/PRU 30/50/20 es la misma proporción que las horas PD por actividad: el CIF sigue a la PD.
    assert all(f["etiqueta"] == A.IGUAL and abs(f["diferencia_unitaria"]) < 1e-9 for f in srv["productos"])


def test_servitec_por_unidades_subvencion_a_mano(srv_unidades):
    p = _prod(srv_unidades)
    assert abs(p["REB"]["cif_unitario_tradicional"] - 7000 / 22) < 1e-9 and abs(p["MPR"]["cif_unitario_tradicional"] - 7000 / 22) < 1e-9
    assert abs(p["REB"]["cif_unitario_abc"] - 525) < 1e-9 and abs(p["MPR"]["cif_unitario_abc"] - 1225 / 11) < 1e-9
    assert p["REB"]["etiqueta"] == A.SUB and p["MPR"]["etiqueta"] == A.SOBRE
    assert abs(p["REB"]["diferencia_total"] + p["MPR"]["diferencia_total"]) < 1e-6          # lo que uno paga de más, el otro de menos


def test_servitec_precision_fuera_de_muestra(srv_unidades):
    pr = srv_unidades["precision"]
    assert pr is not None and pr["n"] == 14                                                  # 7 meses siguientes × 2 productos
    fila = next(f for f in pr["filas"] if f["periodo"] == "2025-02" and f["producto"] == "MPR")
    assert abs(fila["abc"] - 1225 / 8 * 9) < 1e-9 and abs(fila["real"] - 1225) < 1e-9          # enero: 8 u; febrero: 9 u
    assert abs(fila["tradicional"] - 7000 / 16 * 9) < 1e-9
    for m in ("abc", "tradicional"):
        assert pr[m]["mae"] is not None and pr[m]["wape_pct"] is not None
    assert pr["gana"] == "abc"


def test_base_inexistente_se_dice(srv):
    with pytest.raises(A.SinBase, match="horas máquina"):
        A.comparar(SRV, "2025-08", "SRV", base="HM", historia=False)


# ---------------------------------------------------------------- tasa única y departamental a mano (caso del motor)
_K = R.CASOS[0]; _OBJ = {"OT1": ("OT1", 1), "OT2": ("OT2", 1)}


def _c(**kw):
    return A.comparar_hechos(_K["hechos"], _K["previos"], _OBJ, "X", "E", **kw)


def test_tasa_unica_con_dos_productivos():
    r = _c(base="CRITERIO", criterio_base="HS"); p = _prod(r)
    assert abs(p["OT1"]["cif_tradicional"] - 1000 / 3) < 1e-9 and abs(p["OT2"]["cif_tradicional"] - 2000 / 3) < 1e-9
    assert abs(p["OT1"]["cif_abc"] - 387.5) < 1e-9 and r["conservacion"]["conserva"]
    assert p["OT1"]["etiqueta"] == A.SUB and p["OT2"]["etiqueta"] == A.SOBRE


def test_departamental_con_base_por_centro():
    d = _c(base="CRITERIO", criterio_base="HS", bases_departamentales={"CORTE": "CORTES", "SOLD": "HS"})["departamental"]
    p = _prod(d)
    assert d["disponible"] and d["conserva"]
    assert abs(p["OT1"]["cif_tradicional"] - 387.5) < 1e-9 and abs(p["OT2"]["cif_tradicional"] - 612.5) < 1e-9


def test_departamental_misma_base_es_tasa_unica():
    d = _c(base="CRITERIO", criterio_base="HS", bases_departamentales={"CORTE": "HS", "SOLD": "HS"})["departamental"]
    assert abs(_prod(d)["OT1"]["cif_tradicional"] - 1000 / 3) < 1e-9
    assert "exactamente lo mismo" in _c(base="UNIDADES")["departamental"]["motivo"]

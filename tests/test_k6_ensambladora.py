"""K6: el libro ENSAMBLADORA (casos/libros/ensambladora.xlsx) se carga, valida y cumple la CONVENCIÓN de OT-K.

No se calcula con el motor: espera K1 (niveles). Aquí se comprueba lo que K1, K3, K8 y K9 van a necesitar:
grafo de componentes sin ciclos y de tres niveles, consumo T15 coherente con la producción, conjuntos con VNR, horas EST/EST_E,
correlaciones sembradas por actividad y variantes D1 ≈ D2 ≠ E1. Todo es SUPUESTO y determinista (semilla fija)."""
import importlib.util
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import pytest
from openpyxl import load_workbook

from reyna_local import libro_dbd as B
from reyna_local.familias import t_cdf

ROOT = Path(__file__).resolve().parents[1]
LIBRO = ROOT / "casos/libros/ensambladora.xlsx"


def _generador():
    spec = importlib.util.spec_from_file_location("generar_ensambladora", ROOT / "casos/ensambladora/generar.py")
    mod = importlib.util.module_from_spec(spec); sys.modules[spec.name] = mod; spec.loader.exec_module(mod)
    return mod


G = _generador()


def _hojas(libro, nombres):
    wb = load_workbook(libro, read_only=True, data_only=True); out = {}
    try:
        for n in nombres:
            filas = list(wb[n].iter_rows(values_only=True))
            out[n] = [dict(zip(filas[0], f)) for f in filas[1:] if any(v is not None for v in f)]
    finally:
        wb.close()
    return out


@pytest.fixture(scope="module")
def t():
    return _hojas(LIBRO, ["OBJETO", "RECURSO", "COMPONENTE", "PRODUCTO_PT", "EVENTO", "LINEA", "MEDIDA", "TARIFA", "VENTA", "CRITERIO",
                          "REGLA_REPARTO", "PERIODO", "ACTIVIDAD"])


def test_se_carga_y_valida_y_es_reproducible(tmp_path):
    assert B.validar(LIBRO) == []
    otra = G.generar(ROOT / "casos/plantilla_dbd.xlsx", tmp_path / "otra.xlsx")
    for hoja in ("OBJETO", "MEDIDA", "LINEA", "COMPONENTE", "PRODUCTO_PT", "TARIFA", "VENTA"):
        assert _hojas(LIBRO, [hoja]) == _hojas(otra, [hoja]), f"{hoja}: la semilla fija no reproduce el libro commiteado"


def test_convencion_tipos_y_recursos(t):
    assert len({r["PER_COD"] for r in t["PERIODO"]}) == 12
    tipos = defaultdict(set)
    for o in t["OBJETO"]: tipos[o["OBJ_TIPO"]].add(o["OBJ_PRO"])
    assert tipos["PRODUCTO"] == {"CARRO_D1", "CARRO_D2", "MOTOTAXI_D1", "MOTOTAXI_E1"}
    assert tipos["PROCESO"] == {"FUNDICION"}
    assert tipos["COMPONENTE"] == {"CARROCERIA_C", "CARROCERIA_M", "ELECTRICO_C", "ELECTRICO_M", "RECUBRIMIENTO", "MOTOR_D1", "MOTOR_D2", "MOTOR_E1"}
    vendidos = {v["VTA_REC"] for v in t["VENTA"]}
    assert vendidos == tipos["PRODUCTO"]                                  # solo se vende lo que es PRODUCTO
    comp = {r["REC_COD"] for r in t["RECURSO"] if r["REC_COMP"] == "S"}
    pt = {p["PPT_REC"]: p["PPT_PRO"] for p in t["PRODUCTO_PT"]}
    assert comp == set(pt)                                                # todo recurso componente tiene su PRODUCTO_PT
    assert set(pt.values()) <= tipos["COMPONENTE"] | tipos["PROCESO"]
    assert {r for r, p in pt.items() if p == "FUNDICION"} == {"CMP_BLOQUE_ALU", "CMP_CULATA_ALU"}   # conjuntos de un proceso
    assert all(r["REC_COMP"] is None for r in t["RECURSO"] if r["REC_COD"] not in comp)


def _niveles(t):
    productor = {r: p for r, p in ((p["PPT_REC"], p["PPT_PRO"]) for p in t["PRODUCTO_PT"])}
    hijos = defaultdict(set)
    for c in t["COMPONENTE"]:
        if c["CMP_REC"] in productor: hijos[c["CMP_PRO"]].add(productor[c["CMP_REC"]])
    nivel, visitando = {}, set()
    def n(x):
        if x in nivel: return nivel[x]
        assert x not in visitando, f"ciclo en {x}"
        visitando.add(x); nivel[x] = 1 + max((n(h) for h in hijos[x]), default=-1); visitando.discard(x)
        return nivel[x]
    for o in {o["OBJ_PRO"] for o in t["OBJETO"]}: n(o)
    return nivel


def test_grafo_sin_ciclos_y_tres_niveles(t):
    nivel = _niveles(t)
    assert nivel["FUNDICION"] == 0 and nivel["RECUBRIMIENTO"] == 0 and nivel["MOTOR_E1"] == 0
    assert nivel["MOTOR_D1"] == 1 and nivel["CARROCERIA_C"] == 1
    assert {nivel[p] for p in ("CARRO_D1", "CARRO_D2", "MOTOTAXI_D1", "MOTOTAXI_E1")} == {2}
    assert max(nivel.values()) == 2


def test_consumo_t15_de_componentes_coincide_con_la_produccion(t):
    eve = {e["EVE_NUM"]: e for e in t["EVENTO"]}
    obj = {o["OBJ_NUM"]: o for o in t["OBJETO"]}
    est = {(c["CMP_PRO"], c["CMP_REC"]): c["CMP_CAN_EST"] for c in t["COMPONENTE"]}
    pt = {p["PPT_REC"]: (p["PPT_PRO"], p["PPT_UPT"]) for p in t["PRODUCTO_PT"]}
    consumido, hechos = defaultdict(float), 0
    for l in t["LINEA"]:
        e = eve[l["LIN_EVE"]]
        if e["EVE_TRX"] != "T15": continue
        ot = obj[e["EVE_OBJ"]]
        assert l["LIN_CU_DOC"] is None and l["LIN_MTO"] is None if l["LIN_REC"] in pt else True   # el valor lo pone K1
        if l["LIN_REC"] in pt:
            hechos += 1
            assert l["LIN_CAN"] == pytest.approx(ot["OBJ_CAN"] * est[(ot["OBJ_PRO"], l["LIN_REC"])])
            consumido[(e["EVE_PER"], l["LIN_REC"])] += l["LIN_CAN"]
    assert hechos > 12 * 10
    producido = defaultdict(float)
    for o in t["OBJETO"]:
        for rec, (pro, upt) in pt.items():
            if pro == o["OBJ_PRO"]: producido[(o["OBJ_NUM"][-7:], rec)] += o["OBJ_CAN"] * upt
    acumulado = 0.0                                                    # los conjuntos pueden sobrar (se acumulan), nunca faltar
    for per in sorted({p["PER_COD"] for p in t["PERIODO"]}):
        for rec in pt:
            acumulado = producido[(per, rec)] - consumido[(per, rec)]
            assert acumulado >= -1e-9, f"{rec} {per}: se consume más de lo producido en el mes"
            if pt[rec][0] != "FUNDICION": assert acumulado == pytest.approx(0)


def test_conjuntos_con_vnr_y_reparto_distinto_al_fisico(t):
    vnr = [x for x in t["TARIFA"] if x["TAR_TIPO"] == "VNR"]
    assert {x["TAR_REC"] for x in vnr} == {"CMP_BLOQUE_ALU", "CMP_CULATA_ALU"} and len(vnr) == 24
    per = "2025-06"
    neto = {x["TAR_REC"]: x["TAR_VAL"] - x["TAR_GAS"] for x in vnr if x["TAR_PER"] == per}
    cuota = neto["CMP_BLOQUE_ALU"] / sum(neto.values())
    assert 0.6 < cuota < 0.75                                          # por VNR ≠ 50 % de unidades físicas


def test_horas_estandar_est_y_est_e(t):
    est = [m for m in t["MEDIDA"] if m["MED_NIVEL"] in ("EST", "EST_E")]
    assert {m["MED_NIVEL"] for m in est} == {"EST", "EST_E"}
    assert all(m["MED_CRIT"].endswith("_H") and m["MED_DEST"].startswith(("OT-", "PRC-")) for m in est)
    obj = {o["OBJ_NUM"]: o["OBJ_PRO"] for o in t["OBJETO"]}
    assert {obj[m["MED_DEST"]] for m in est if m["MED_NIVEL"] == "EST_E"} == {"MOTOR_E1", "MOTOTAXI_E1"}
    assert {"MOTOR_D1", "MOTOR_D2", "CARRO_D1", "CARROCERIA_C"} <= {obj[m["MED_DEST"]] for m in est if m["MED_NIVEL"] == "EST"}
    real = {(m["MED_PER"], m["MED_CRIT"], m["MED_DEST"]): m["MED_CAN"] for m in t["MEDIDA"] if m["MED_NIVEL"] == "OBJ"}
    exceso = [real[(m["MED_PER"], m["MED_CRIT"], m["MED_DEST"])] / m["MED_CAN"] - 1 for m in est
              if m["MED_NIVEL"] == "EST" and m["MED_CRIT"] == "ENSAMBLAR_H" and obj[m["MED_DEST"]] == "CARRO_D1"]
    assert max(exceso) > 0.10                                          # ineficiencias sembradas (meses 3, 8 y 11)
    e1 = [real[(m["MED_PER"], m["MED_CRIT"], m["MED_DEST"])] / m["MED_CAN"] for m in est if m["MED_NIVEL"] == "EST_E"]
    assert st.mean(e1) > 1.1                                           # lo estimado de lo nuevo queda por debajo de lo real
    # el reparto no debe mezclar estándar con real: cada (período, criterio, OT) tiene una sola fila OBJ
    llaves = [(m["MED_PER"], m["MED_CRIT"], m["MED_DEST"]) for m in t["MEDIDA"] if m["MED_NIVEL"] == "OBJ"]
    assert len(llaves) == len(set(llaves))


def _r2aj(x, y):
    r = (st.correlation(x, y)) ** 2; n = len(x)
    return 1 - (1 - r) * (n - 1) / (n - 2)


def test_correlaciones_sembradas_por_actividad(t):
    """Costo de la actividad ∝ HORAS_MOD del mes (nivel ACT): el inductor verdadero gana con R² ≥ 0.9 y ventaja ≥ 0.15."""
    pers = sorted({p["PER_COD"] for p in t["PERIODO"]})
    total, esfuerzo = defaultdict(float), {}
    for m in t["MEDIDA"]:
        if m["MED_NIVEL"] == "OBJ": total[(m["MED_CRIT"], m["MED_PER"])] += m["MED_CAN"]
        if m["MED_CRIT"] == "HORAS_MOD": esfuerzo[(m["MED_DEST"], m["MED_PER"])] = m["MED_CAN"]
    criterios = {c["CRI_COD"] for c in t["CRITERIO"]}
    esperados = {"N": {"FUNDIR", "PROBAR_MOT", "RECUBRIR", "INSPECCION"}, "H": {"BOBINAR", "ARMAR_CAR", "CABLEAR"},
                 "HP": {"MECANIZAR", "ARMAR_MOT", "SOLDAR", "ENSAMBLAR"}}
    vistos = 0
    for verdadero, acts in esperados.items():
        for a in acts:
            assert {f"{a}_{s}" for s in ("N", "H", "P", "HP")} <= criterios
            y = [esfuerzo[(a, p)] for p in pers]
            r2 = {s: _r2aj([total[(f"{a}_{s}", p)] for p in pers], y) for s in ("N", "H", "P", "HP")}
            orden = sorted(r2, key=r2.get, reverse=True)
            assert orden[0] == verdadero, (a, r2)
            assert r2[verdadero] >= 0.9 and r2[verdadero] - r2[orden[1]] >= 0.15, (a, r2)
            vistos += 1
    assert vistos == len(G.ACTIVIDADES) == 11
    reglas = {r["RRE_CRIT"] for r in t["REGLA_REPARTO"] if r["RRE_ETAPA"] == "P4C"}
    assert reglas == {f"{a[0]}_H" for a in G.ACTIVIDADES}              # la regla vigente es la duración en todas: K9 propone el cambio
    for a in ("MECANIZAR", "SOLDAR"):                                  # B y C correlacionan por separado: sirve el compuesto B·C
        y = [esfuerzo[(a, p)] for p in pers]
        assert _r2aj([total[(f"{a}_P", p)] for p in pers], y) > 0.3 and _r2aj([total[(f"{a}_H", p)] for p in pers], y) > 0.3
    for a in ("ARMAR_MOT", "ENSAMBLAR"):                               # aquí solo P acompaña: el compuesto no debe ser obligatorio
        y = [esfuerzo[(a, p)] for p in pers]
        assert _r2aj([total[(f"{a}_P", p)] for p in pers], y) > 0.3 and _r2aj([total[(f"{a}_H", p)] for p in pers], y) < 0.3


def _welch(a, b):
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    t_ = (st.mean(a) - st.mean(b)) / math.sqrt(va + vb)
    gl = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    return 2 * (1 - t_cdf(abs(t_), gl))


def _tost(a, b, margen):
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    se, d = math.sqrt(va + vb), st.mean(a) - st.mean(b)
    gl = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    return max(1 - t_cdf((d + margen) / se, gl), t_cdf((d - margen) / se, gl))


def test_variantes_d2_equivale_a_d1_y_e1_es_distinta(t):
    n = {o["OBJ_NUM"]: (o["OBJ_PRO"], o["OBJ_CAN"]) for o in t["OBJETO"]}
    hu = defaultdict(list)
    for m in t["MEDIDA"]:
        if m["MED_NIVEL"] == "OBJ" and m["MED_CRIT"].endswith("_H"):
            pro, cant = n[m["MED_DEST"]]; hu[(m["MED_CRIT"], pro)].append(m["MED_CAN"] / cant)
    for act in ("MECANIZAR_H", "ARMAR_MOT_H", "PROBAR_MOT_H"):
        d1, d2 = hu[(act, "MOTOR_D1")], hu[(act, "MOTOR_D2")]
        assert len(d1) == len(d2) == 12
        assert _welch(d1, d2) > 0.05                                   # no distintas
        assert _tost(d1, d2, 0.05 * st.mean(d1)) < 0.05                # equivalentes dentro de ±5 %
    for act in ("ARMAR_MOT_H", "PROBAR_MOT_H"):
        assert _welch(hu[(act, "MOTOR_D1")], hu[(act, "MOTOR_E1")]) < 1e-6   # E1 distinta, con la diferencia en estas actividades
    assert ("MECANIZAR_H", "MOTOR_E1") not in hu and ("BOBINAR_H", "MOTOR_D1") not in hu   # E1 sin mecanizado; D sin bobinado

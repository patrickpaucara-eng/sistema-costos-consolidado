"""K1 · costeo por niveles, K2 · traza heredada y K8 · estándar e ineficiencia (OT-K, M31–M33).
Oráculo independiente: tests/datos/oraculo_niveles/oraculo_NIVELES.xlsx (fórmulas visibles, hecho a mano) sobre el libro
NIVELES_dos_niveles.xlsx. Cifras a mano: carro 3,180 (MD 1,040 · MOD 1,400 · CIF 410 · adm. 150 · ocio 80 · ineficiencia 100);
chasis 550 (ineficiencia 160 · ocio 240 · adm. 150; su costo de producción 2,050 pasó a existencias: 205 por chasis)."""
import json
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
AQUI = ROOT / "tests/datos/oraculo_niveles"
LIBRO = AQUI / "NIVELES_dos_niveles.xlsx"
OT_C, OT_P = "OT-NIV-CHA-2026-01", "OT-NIV-CAR-2026-01"


def _copia(tmp_path, nombre, cambiar):
    destino = tmp_path / nombre
    shutil.copyfile(LIBRO, destino)
    w = load_workbook(destino)
    cambiar(w)
    w.save(destino); w.close()
    return destino


def _poner(w, hoja, **fila):
    cols = [c.value for c in w[hoja][1]]
    for c in cols:
        if c and c.endswith("_EMP") and c not in fila: fila[c] = "NIV"
    w[hoja].append([fila.get(c) for c in cols])


def _construir(libro, periodo="2026-01", sintesis="REAL"):
    from reyna_local import resultados as RES
    return RES.construir(str(libro), periodo=periodo, sintesis=sintesis)


def _obj(r, codigo):
    return next(o for o in r["objetos"] if o["codigo"] == codigo)


def test_motor_coincide_con_el_oraculo_guardado(tmp_path):
    """Sin LibreOffice: los valores que el oráculo guardó al recalcularse = lo que el motor publica hoy."""
    salida = tmp_path / "m.json"
    p = subprocess.run([sys.executable, "-I", str(AQUI / "motor_niveles.py"), str(ROOT / "src"), str(LIBRO), str(salida)],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    m = json.loads(salida.read_text(encoding="utf-8"))
    assert m["controles_ok"]
    ws = load_workbook(AQUI / "oraculo_NIVELES.xlsx", data_only=True)["COMPARACION_MOTOR"]
    oraculo = {r[0]: r[1] for r in ws.iter_rows(min_row=4, values_only=True) if isinstance(r[0], str)}
    assert set(oraculo) == set(m["valores"]) and len(oraculo) == 42
    for k, v in oraculo.items():
        assert abs(v - m["valores"][k]) < 0.005, k
    assert m["valores"][f"{OT_P} · costo_total"] == 3180.0 and m["valores"][f"{OT_C} · costo_total"] == 550.0
    assert m["valores"]["K1 · CHASIS · costo unitario"] == 205.0


@pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")),
                    reason="El oráculo Excel requiere LibreOffice para recalcular las fórmulas.")
def test_oraculo_niveles_recien_calculado_coincide():
    p = subprocess.run([sys.executable, "-I", str(AQUI / "verificar_niveles.py"), str(ROOT)],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "NIVELES: OK" in p.stdout


def test_sin_componentes_previos_no_cambia():
    """SERVITEC, Frenosa y P10 no tienen REC_COMP ni EST_E: niveles devuelve el MISMO previos."""
    from reyna_local import niveles as NIV
    for libro in (ROOT / "tests/auditoria_mn1/datos/SERVITEC_sintetico.xlsx", ROOT / "casos/libros/frenosa.xlsx", ROOT / "casos/oria/P10.xlsx"):
        base = {"VALUACION_PROMEDIO": [], "EXCESO": {}}
        assert NIV.aplicar(str(libro), base) is base


def test_traza_heredada_suma_el_elemento_y_nombra_el_componente():
    r = _construir(LIBRO)
    raiz, her = defaultdict(float), defaultdict(float)
    for t in r["trazas"]:
        if t["objeto"] == OT_P and t["raiz"]:
            raiz[t["elemento"]] += t["monto"]
            if t.get("heredada"):
                her[t["elemento"]] += t["monto"]
                assert t["componente"] == "CHASIS" and t["orden_componente"] == OT_C
    o = _obj(r, OT_P)
    assert round(raiz["MD"], 2) == o["md"] and round(raiz["PD"] + raiz.get("SD", 0), 2) == o["mod"] and round(raiz["CIF"], 2) == o["cif"]
    assert (round(her["MD"], 2), round(her["PD"], 2), round(her["CIF"], 2)) == (800.0, 640.0, 200.0)
    conector = [t for t in r["trazas"] if t["objeto"] == OT_P and t["origen"] == "CHASIS"]
    assert conector and not any(t["raiz"] for t in conector)          # el consumo del chasis queda como conector, no como material
    assert all(x["ok"] for x in r["control"])


def test_contable_saca_ineficiencia_y_ocio():
    r = _construir(LIBRO, sintesis="CONTABLE")
    assert _obj(r, OT_P)["costo_total"] == 2850.0 and _obj(r, OT_C)["costo_total"] == 0.0
    er = {x["concepto"]: x["importe"] for x in r["estado_resultados"]}
    assert er["Ineficiencia: trabajo sobre el estándar (M31, NIC 2 §16)"] == -260.0
    assert er["Costo de capacidad ociosa (NIC 2 §13)"] == -320.0


def test_ciclo_en_la_estructura_detiene(tmp_path):
    from metodos import reparto_etapas as R
    from reyna_local import resultados as RES
    libro = _copia(tmp_path, "ciclo.xlsx", lambda w: _poner(w, "COMPONENTE", CMP_PRO="CHA", CMP_REC="CHASIS", CMP_CAN_EST=1, CMP_MERMA=0))
    with pytest.raises(R.Rechazo, match="ciclo"):
        RES.previos(str(libro))


def test_entrada_de_produccion_sin_orden_se_rechaza(tmp_path):
    from metodos import reparto_etapas as R
    from reyna_local import resultados as RES

    def quitar(w):
        for r in w["EVENTO"].iter_rows(min_row=2):
            if r[1].value == "T18": r[5].value = None
    with pytest.raises(R.Rechazo, match="no indica la orden"):
        RES.previos(str(_copia(tmp_path, "sin_orden.xlsx", quitar)))


def test_segundo_periodo_consume_existencias_del_primero(tmp_path):
    """Los 2 chasis que quedaron en enero los consume el carro de febrero: 410 abiertos en MD 200 · MOD 160 · CIF 50."""
    def febrero(w):
        _poner(w, "PERIODO", PER_COD="2026-02", PER_INI=20260201, PER_FIN=20260228, PER_EST="A")
        _poner(w, "OBJETO", OBJ_NUM="OT-NIV-CAR-2026-02", OBJ_PRO="CAR", OBJ_CAN=2, OBJ_EST="T", OBJ_TIPO="PRODUCTO", OBJ_FEC_TER=20260228)
        _poner(w, "EVENTO", EVE_NUM=10, EVE_TRX="T15", EVE_FEC=20260205, EVE_PER="2026-02", EVE_OBJ="OT-NIV-CAR-2026-02", EVE_MON="PEN", EVE_TC=1)
        _poner(w, "LINEA", LIN_EVE=10, LIN_NUM=1, LIN_REC="CHASIS", LIN_CAN=2, LIN_EXC=0)
        _poner(w, "KARDEX", KDX_EVE=10, KDX_LIN=1, KDX_ALM="ALM_NIV", KDX_PER="2026-02", KDX_FEC=20260205, KDX_TRX="T15", KDX_CPB="CONSUMO",
               KDX_REC="CHASIS", KDX_CAN=-2)
    libro = _copia(tmp_path, "febrero.xlsx", febrero)
    r = _construir(libro, periodo="2026-02")
    o = _obj(r, "OT-NIV-CAR-2026-02")
    assert (o["md"], o["mod"], o["cif"], o["costo_total"]) == (200.0, 160.0, 50.0, 410.0)
    her = [t for t in r["trazas"] if t["objeto"] == "OT-NIV-CAR-2026-02" and t["raiz"]]
    assert her and all(t.get("heredada") and t["periodo_componente"] == "2026-01" for t in her)
    assert round(sum(t["monto"] for t in her), 2) == 410.0
    assert all(x["ok"] for x in r["control"])


def test_estandar_mayor_que_lo_real_es_eficiencia_y_la_identidad_se_cumple(tmp_path):
    def holgado(w):
        for r in w["MEDIDA"].iter_rows(min_row=2):
            if r[2].value == "H_SOLD" and r[3].value == "EST": r[5].value = 35
    r = _construir(_copia(tmp_path, "holgado.xlsx", holgado))
    assert _obj(r, OT_C)["ineficiencia"] == -160.0                     # 5 h × 32 a favor
    ident = {g["origen"]: g for g in r["estandar"]["identidad"]}
    s = ident["SOLD"]
    assert s["tasa_x_capacidad"] == round(s["producto"] + s["ineficiencia"] + s["ocio"], 2) == 1600.0
    assert all(x["ok"] for x in r["control"])


def test_estimado_sin_causa_registrada_no_es_ineficiencia(tmp_path):
    """M33: sin parada con causa, la diferencia frente a lo estimado es error de estimación y se queda en la orden."""
    def sin_parada(w):
        if w["PARADA"].max_row > 1: w["PARADA"].delete_rows(2, w["PARADA"].max_row - 1)
    r = _construir(_copia(tmp_path, "sin_parada.xlsx", sin_parada))
    g = next(x for x in r["estandar"]["ordenes"] if x["orden"] == OT_P)
    assert (g["ineficiencia"], g["producto"], g["error_estimacion"]) == (0.0, 750.0, 150.0)
    assert _obj(r, OT_P)["ineficiencia"] == 0.0 and _obj(r, OT_P)["costo_total"] == 3180.0

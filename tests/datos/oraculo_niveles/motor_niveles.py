"""Corre calcular() del motor real sobre el libro de NIVELES (enero 2026, REAL y CONTABLE) y guarda las cifras que el oráculo
compara: por orden y elemento, K1 (componente), K8 (estándar e ineficiencia) y K2 (traza heredada por elemento).
Uso: python -I motor_niveles.py <repo>/src <NIVELES_dos_niveles.xlsx> <salida.json>"""
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import reyna_local.calculo_local as CL  # noqa: E402

LIBRO, SALIDA, PER = Path(sys.argv[2]), Path(sys.argv[3]), "2026-01"
OT_C, OT_P = "OT-NIV-CHA-2026-01", "OT-NIV-CAR-2026-01"
ELEMENTOS = ("md", "mod", "cif", "admin", "ocio", "ineficiencia", "costo_total")


def correr(libro=LIBRO):
    c = Path(tempfile.mkdtemp(prefix="oraculo_niv_"))
    ficha, err = CL.registrar(c, libro.read_bytes(), libro.name)
    if err:
        raise SystemExit(f"El libro no pasa validar(): {err[:3]}")
    real = CL.calcular(c, PER, "REAL", ficha["id"])
    cont = CL.calcular(c, PER, "CONTABLE", ficha["id"])
    v = {}
    for o in real["objetos"]:
        for e in ELEMENTOS: v[f"{o['codigo']} · {e}"] = o[e]
    v[f"CONTABLE · {OT_P} · costo_total"] = next(o["costo_total"] for o in cont["objetos"] if o["codigo"] == OT_P)
    v[f"CONTABLE · {OT_C} · costo_total"] = next(o["costo_total"] for o in cont["objetos"] if o["codigo"] == OT_C)
    k1 = real["componentes"]
    x = k1["ordenes"][0]
    v["K1 · CHASIS · costo de producción transferido"] = x["costo"]
    v["K1 · CHASIS · costo unitario"] = x["costo_unitario"]
    for e in ("md", "mod", "cif"): v[f"K1 · CHASIS · {e} transferido"] = x[e]
    y = k1["consumos"][0]
    for e in ("md", "mod", "cif", "importe"): v[f"K1 · CHASIS → {OT_P} · {e}"] = y[e]
    v["K1 · CHASIS · saldo final"] = k1["existencias"][0]["importe"]
    for g in real["estandar"]["ordenes"]:
        for e in ("producto", "ineficiencia", "error_estimacion"): v[f"K8 · {g['origen']} · {g['orden']} · {e}"] = g[e]
    for g in real["estandar"]["identidad"]:
        v[f"K8 · {g['origen']} · tasa × capacidad"] = g["tasa_x_capacidad"]
        v[f"K8 · {g['origen']} · producto + ineficiencia + ocio"] = round(g["producto"] + g["ineficiencia"] + g["ocio"], 2)
    her, raiz = defaultdict(float), defaultdict(float)
    for t in real["trazas"]:
        if t["objeto"] == OT_P and t["raiz"]:
            raiz[t["elemento"]] += t["monto"]
            if t.get("heredada"): her[t["elemento"]] += t["monto"]
    for e in ("MD", "PD", "CIF"):
        v[f"K2 · {OT_P} · {e} · tramos raíz heredados del chasis"] = round(her[e], 2)
        v[f"K2 · {OT_P} · {e} · todos los tramos raíz"] = round(raiz[e], 2)
    return dict(calculado=real["sello"]["calculado"], huella_libro=real["sello"]["huella_libro"], valores=v,
                controles_ok=all(x["ok"] for x in real["control"]), controles=len(real["control"]))


if __name__ == "__main__":
    SALIDA.write_text(json.dumps(correr(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", SALIDA)

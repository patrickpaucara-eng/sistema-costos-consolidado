"""Verificación automática del oráculo de NIVELES (K1 componentes · K2 traza heredada · K8 estándar e ineficiencia).

Uso:
    python -I verificar_niveles.py <repo> [NIVELES_dos_niveles.xlsx] [oraculo_NIVELES.xlsx]

Necesita LibreOffice (soffice) para recalcular las fórmulas. No modifica nada. Comprueba:
  1. que el oráculo recalcule sin errores (#REF!, #DIV/0!, …);
  2. que las hojas de cálculo sean FÓRMULAS: ningún número tecleado fuera de DATOS, de la columna del motor y de las
     «cifras a mano» de RESULTADO (lo esperado, no un cálculo);
  3. que cada fila de DATOS siga siendo igual a la fila del libro de donde salió (hoja y fila anotadas);
  4. que el oráculo dé carro 3,180, chasis 550 y costo unitario del chasis 205 (cifras a mano);
  5. que el oráculo coincida con calcular() del motor real, corrido AHORA, en las 42 cifras de COMPARACION_MOTOR;
  6. que los valores del motor pegados sigan siendo los del motor de hoy.
Sale con código 1 si algo no cuadra."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve()
LIBRO = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else AQUI / "NIVELES_dos_niveles.xlsx"
ORACULO = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else AQUI / "oraculo_NIVELES.xlsx"
sys.argv = [sys.argv[0], str(REPO / "src"), str(LIBRO), str(Path(tempfile.gettempdir()) / "motor_niveles.json")]
sys.path.insert(0, str(AQUI))
from openpyxl import load_workbook                     # noqa: E402
import motor_niveles                                   # noqa: E402  (corre calcular() del repo)

TOL = 0.005
fallas = []


def recalcular(xlsx):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise SystemExit("No se encontró LibreOffice (soffice): instálelo o abra el libro en Excel y guárdelo para recalcular.")
    out = Path(tempfile.mkdtemp(prefix="orniv_")); perfil = Path(tempfile.mkdtemp(prefix="lo_perfil_"))
    subprocess.run([soffice, f"-env:UserInstallation=file://{perfil}", "--headless", "--calc", "--convert-to", "xlsx",
                    "--outdir", str(out), str(xlsx)], check=True, capture_output=True, timeout=180)
    return out / xlsx.name


wv = load_workbook(recalcular(ORACULO), data_only=True)
wf = load_workbook(ORACULO)
errores = [(ws.title, c.coordinate, c.value) for ws in wv.worksheets for row in ws.iter_rows() for c in row
           if isinstance(c.value, str) and c.value.startswith("#") and c.value[1:4].isupper()]
if errores: fallas.append(f"errores de fórmula: {errores[:5]}")
n_formulas = sum(1 for ws in wf.worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))

CALCULO = ["P1_MATERIAL", "P2_P4A", "P4C_K8", "P5_GASTOS", "K1_COMPONENTE", "RESULTADO", "K2_TRAZA", "COMPARACION_MOTOR"]
for n in CALCULO:
    for row in wf[n].iter_rows(min_row=4):
        for c in row:
            if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                if n == "RESULTADO" and "cifra a mano" in str(wf[n].cell(c.row, 1).value or ""): continue
                if n == "COMPARACION_MOTOR" and c.column == 3: continue          # valor del motor pegado
                fallas.append(f"{n}!{c.coordinate} tiene un número tecleado ({c.value}); debería ser fórmula")

lb = load_workbook(LIBRO, read_only=True, data_only=True); cache = {}


def fila_libro(hoja, i):
    if hoja not in cache:
        filas = list(lb[hoja].iter_rows(values_only=True)); cache[hoja] = (filas[0], filas)
    cab, filas = cache[hoja]
    return dict(zip(cab, filas[i - 1]))


CAMPOS = {"KARDEX": ["KDX_REC", "KDX_CAN", "KDX_VAL"], "LINEA": ["LIN_REC", "LIN_MTO"], "MEDIDA": ["MED_CRIT", "MED_NIVEL", "MED_DEST", "MED_CAN"],
          "PARADA": ["PDA_OBJ", "PDA_MIN", "PDA_CIN"], "OBJETO": ["OBJ_NUM", "OBJ_PRO", "OBJ_CAN"]}
revisadas = 0
for row in wf["DATOS"].iter_rows(min_row=4):
    origen = row[8].value if len(row) > 8 else None
    if not isinstance(origen, str): continue
    m_ = re.fullmatch(r"([A-Z_]+) f(\d+)", origen)
    if not m_: continue
    d = fila_libro(m_.group(1), int(m_.group(2)))
    obt = [c.value for c in row[1:1 + len(CAMPOS[m_.group(1)])]]          # los campos copiados van en ese orden (prefijo)
    esp = [d[k] for k in CAMPOS[m_.group(1)]]
    par = [(x, y) for x, y in zip(obt, esp) if x is not None]
    if not par or any(x != y for x, y in par):
        fallas.append(f"DATOS fila {row[0].row} ({origen}) no coincide con el libro: {obt} ≠ {esp}")
    revisadas += 1

rs = wv["RESULTADO"]
for r in range(1, rs.max_row + 1):
    if "cifra a mano" in str(rs.cell(r, 1).value or "") and abs(rs.cell(r, 3).value or 0) > TOL:
        fallas.append(f"RESULTADO: {rs.cell(r, 1).value} {rs.cell(r, 2).value:,.2f}, el oráculo da otra cosa (diferencia {rs.cell(r, 3).value:,.2f})")

m = motor_niveles.correr(LIBRO)
if not m["controles_ok"]: fallas.append("el panel de control del motor tiene controles en falla")
cv, cf = wv["COMPARACION_MOTOR"], wf["COMPARACION_MOTOR"]
vistos = 0
for r in range(4, cv.max_row + 1):
    k = cv.cell(r, 1).value
    if not isinstance(k, str): continue
    orac, pegado, hoy = cv.cell(r, 2).value, cf.cell(r, 3).value, m["valores"].get(k)
    vistos += 1
    if hoy is None: fallas.append(f"{k}: el motor ya no publica esta cifra"); continue
    if abs(orac - hoy) > TOL: fallas.append(f"{k}: oráculo {orac:,.2f} ≠ motor {hoy:,.2f}")
    if abs(pegado - hoy) > TOL: fallas.append(f"{k}: el valor del motor pegado ({pegado:,.2f}) ya no es el de hoy ({hoy:,.2f}): regenerar el oráculo")
faltan = set(m["valores"]) - {cv.cell(r, 1).value for r in range(4, cv.max_row + 1)}
if faltan: fallas.append(f"cifras del motor que el oráculo no tiene: {sorted(faltan)}")

print(f"Oráculo: {ORACULO.name} · {n_formulas} fórmulas · recalculado con LibreOffice · {len(errores)} errores")
print(f"DATOS: {revisadas} filas comparadas contra {LIBRO.name}")
print(f"Motor: calcular(2026-01, REAL y CONTABLE) corrido ahora · huella del libro {m['huella_libro'][:16]}… · {m['controles']} controles")
print(f"Comparado: {vistos} cifras (órdenes, K1, K8, K2)")
for k in (f"{motor_niveles.OT_P} · costo_total", f"{motor_niveles.OT_C} · costo_total", "K1 · CHASIS · costo unitario"):
    print(f"  {k:48} motor {m['valores'][k]:>10,.2f}")
if fallas:
    print("\nFALLAS:")
    for f in fallas: print(" -", f)
    sys.exit(1)
print("\nNIVELES: OK — carro 3,180, chasis 550, chasis unitario 205; el oráculo coincide con el motor en todas las cifras")

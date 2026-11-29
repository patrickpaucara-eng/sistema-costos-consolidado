"""Extrae el oráculo de Oria (GE704W 2026-02, SEM 05 y SEM 06) a oria_procesos.csv, cada cifra con su hoja y celda.
Uso: python -I _extraer.py <carpeta con los xlsx> (lee un libro a la vez: openpyxl read_only, data_only).
Las cifras que el enunciado trae solo como imagen (EMF incrustado) se teclean abajo con origen «enunciado (imagen)»."""
import csv, hashlib, pathlib, sys
import openpyxl

S05 = "SEM 05 Casos GE704W 2026 02 SOLUCION.xlsx"
S06 = "SEM 06 Casos GE704W 2026 02 SOLUCION.xlsx"
# (caso, hoja, celda, concepto, tipo)  tipo: dato = entra a la función · esperado = solución de Oria
CELDAS = {S05: [
    # 02 P02: tres procesos en serie, sin inventario inicial; costos y unidades en celdas
    *[("P02", "02 P02", f"{col}{fila}", f"{pr}.{c}", "dato") for pr, col in (("PR1", "C"), ("PR2", "E"), ("PR3", "G"))
      for fila, c in ((15, "CT_MD"), (16, "CT_PD"), (17, "CT_CIF"), (18, "UT"), (19, "UP"), (20, "AV_MD"), (21, "AV_CC"))],
    ("P02", "02 P02", "C24", "PR1.CU_MD", "esperado"), ("P02", "02 P02", "C25", "PR1.CU_PD", "esperado"),
    ("P02", "02 P02", "C26", "PR1.CU_CIF", "esperado"), ("P02", "02 P02", "C27", "PR1.CU", "esperado"),
    ("P02", "02 P02", "E22", "PR2.UEQ_MD", "esperado"), ("P02", "02 P02", "E23", "PR2.UEQ_CC", "esperado"),
    ("P02", "02 P02", "E24", "PR2.CU_MD", "esperado"), ("P02", "02 P02", "E25", "PR2.CU_PD", "esperado"),
    ("P02", "02 P02", "E26", "PR2.CU_CIF", "esperado"), ("P02", "02 P02", "E27", "PR2.CU", "esperado"),
    ("P02", "02 P02", "E29", "PR2.IFPP", "esperado"),
    ("P02", "02 P02", "G23", "PR3.UEQ_CC", "esperado"), ("P02", "02 P02", "G25", "PR3.CU_PD", "esperado"),
    ("P02", "02 P02", "G26", "PR3.CU_CIF", "esperado"), ("P02", "02 P02", "G27", "PR3.CU", "esperado"),
    ("P02", "02 P02", "G29", "PR3.IFPP", "esperado"),
    ("P02", "02 P02", "J28", "CU_PT", "esperado"), ("P02", "02 P02", "J29", "CT_PT", "esperado"),
    ("P02", "02 P02", "J30", "CP", "esperado"), ("P02", "02 P02", "J31", "IFPP", "esperado"),
    ("P02", "02 P02", "C35", "PR1.PERDIDAS_VARIANTE", "dato"),
    ("P02", "02 P02", "E40", "PR1.CU_SIN_PERDIDAS", "esperado"), ("P02", "02 P02", "E42", "PR1.COSTO_UNIDAD_PERDIDA", "esperado"),
    # 02 P07: dos centros, inventario inicial, unidades añadidas, pérdidas normales, envases al terminar
    ("P07", "02 P07", "F32", "CC1.U_INICIAL", "dato"), ("P07", "02 P07", "F33", "CC1.U_INICIADAS", "dato"),
    ("P07", "02 P07", "F37", "CC1.U_TERMINADAS", "dato"), ("P07", "02 P07", "F39", "CC1.U_PERDIDAS", "dato"),
    ("P07", "02 P07", "G32", "CC2.U_INICIAL", "dato"), ("P07", "02 P07", "G34", "CC2.U_RECIBIDAS", "dato"),
    ("P07", "02 P07", "G35", "CC2.U_ANADIDAS", "dato"), ("P07", "02 P07", "G37", "CC2.U_TERMINADAS", "dato"),
    ("P07", "02 P07", "G39", "CC2.U_PERDIDAS", "dato"), ("P07", "02 P07", "I49", "CC2.CI_TRANS", "dato"),
    ("P07", "02 P07", "I59", "CC2.C_ENVASES", "dato"),
    ("P07", "02 P07", "F54", "CC1.CT_MD", "esperado"), ("P07", "02 P07", "F55", "CC1.CT_MOD", "esperado"),
    ("P07", "02 P07", "F56", "CC1.CT_CIF", "esperado"),
    ("P07", "02 P07", "G54", "CC1.PEQ_MD", "esperado"), ("P07", "02 P07", "G55", "CC1.PEQ_CC", "esperado"),
    ("P07", "02 P07", "H54", "CC1.CU_MD", "esperado"), ("P07", "02 P07", "H55", "CC1.CU_MOD", "esperado"),
    ("P07", "02 P07", "H56", "CC1.CU_CIF", "esperado"), ("P07", "02 P07", "H57", "CC1.CU", "esperado"),
    ("P07", "02 P07", "F61", "CC1.COSTO_TERMINADAS", "esperado"),
    ("P07", "02 P07", "F66", "CC1.IF_MD", "esperado"), ("P07", "02 P07", "F67", "CC1.IF_MOD", "esperado"),
    ("P07", "02 P07", "F68", "CC1.IF_CIF", "esperado"), ("P07", "02 P07", "F69", "CC1.COSTO_A_DISTRIBUIR", "esperado"),
    ("P07", "02 P07", "I50", "CC2.CT_TRANS_RECIBIDO", "esperado"),
    ("P07", "02 P07", "K51", "CC2.CU_TRANS_CON_PERDIDAS", "esperado"),
    ("P07", "02 P07", "I54", "CC2.CT_MD", "esperado"), ("P07", "02 P07", "I55", "CC2.CT_MOD", "esperado"),
    ("P07", "02 P07", "I56", "CC2.CT_CIF", "esperado"),
    ("P07", "02 P07", "J54", "CC2.PEQ_MD", "esperado"), ("P07", "02 P07", "J55", "CC2.PEQ_CC", "esperado"),
    ("P07", "02 P07", "K54", "CC2.CU_MD", "esperado"), ("P07", "02 P07", "K55", "CC2.CU_MOD", "esperado"),
    ("P07", "02 P07", "K56", "CC2.CU_CIF", "esperado"), ("P07", "02 P07", "K58", "CC2.COSTO_UNIDAD_PERDIDA", "esperado"),
    ("P07", "02 P07", "K59", "CC2.CU_ENVASES", "esperado"), ("P07", "02 P07", "K60", "CC2.CU", "esperado"),
    ("P07", "02 P07", "I61", "CC2.COSTO_TERMINADAS", "esperado"),
    ("P07", "02 P07", "I64", "CC2.IF_TRANS", "esperado"), ("P07", "02 P07", "K64", "CC2.CU_TRANS", "esperado"),
    ("P07", "02 P07", "I66", "CC2.IF_MD", "esperado"), ("P07", "02 P07", "I67", "CC2.IF_MOD", "esperado"),
    ("P07", "02 P07", "I68", "CC2.IF_CIF", "esperado"), ("P07", "02 P07", "I69", "CC2.COSTO_A_DISTRIBUIR", "esperado"),
    # 02 P12: dos procesos; la solución de Oria no conserva (ver prueba)
    *[("P12", "02 P12", f"{col}{fila}", f"{pr}.{c}", "dato") for pr, col in (("PR1", "J"), ("PR2", "K"))
      for fila, c in ((3, "CT_MD"), (4, "CT_PD"), (5, "CT_CIF"), (7, "UT"), (8, "UP"))],
    ("P12", "02 P12", "K9", "PR2.UPERD", "dato"), ("P12", "02 P12", "K10", "PR2.AV_MD", "dato"),
    ("P12", "02 P12", "K11", "PR2.AV_CC", "dato"),
    ("P12", "02 P12", "K12", "PR2.UEQ_MD", "esperado"), ("P12", "02 P12", "K13", "PR2.UEQ_CC", "esperado"),
    *[("P12", "02 P12", f"{col}{fila}", f"{pr}.{c}", "esperado") for pr, col in (("PR1", "J"), ("PR2", "K"))
      for fila, c in ((14, "CU_MD"), (15, "CU_PD"), (16, "CU_CIF"), (17, "CU"))],
    ("P12", "02 P12", "M5", "CU_PT", "esperado_no_reproducido"), ("P12", "02 P12", "M9", "IFPP", "esperado_no_reproducido"),
], S06: [
    # 03 P05: producción equivalente para el costo estándar de la producción real
    ("S06P05", "03 P05", "Q1", "PEQ_MP", "esperado"), ("S06P05", "03 P05", "Q2", "PEQ_CC", "esperado"),
    ("S06P05", "03 P05", "O8", "EST_MP_UNIT", "dato"), ("S06P05", "03 P05", "O12", "EST_PD_UNIT", "dato"),
    ("S06P05", "03 P05", "O13", "EST_CI_UNIT", "dato"),
    ("S06P05", "03 P05", "R8", "EST_PROD_REAL_MP", "esperado"), ("S06P05", "03 P05", "R12", "EST_PROD_REAL_PD", "esperado"),
    ("S06P05", "03 P05", "R13", "EST_PROD_REAL_CI", "esperado"), ("S06P05", "03 P05", "R14", "EST_PROD_REAL_TOTAL", "esperado"),
]}
IMAGEN = [  # cifras que solo están en el enunciado (imagen incrustada de la hoja)
    ("P07", S05, "02 P07", "CC1.CI_MD", 480000), ("P07", S05, "02 P07", "CC1.CI_MOD", 260000),
    ("P07", S05, "02 P07", "CC1.CI_CIF", 200000), ("P07", S05, "02 P07", "CC1.CP_MD", 1200000),
    ("P07", S05, "02 P07", "CC1.CP_MOD", 1000000), ("P07", S05, "02 P07", "CC1.CP_CIF", 800000),
    ("P07", S05, "02 P07", "CC1.U_FINAL", 30000), ("P07", S05, "02 P07", "CC1.AV_FINAL_MD", 1.0),
    ("P07", S05, "02 P07", "CC1.AV_FINAL_CC", 0.6),
    ("P07", S05, "02 P07", "CC2.CI_MD", 360000), ("P07", S05, "02 P07", "CC2.CI_MOD", 280000),
    ("P07", S05, "02 P07", "CC2.CI_CIF", 220000), ("P07", S05, "02 P07", "CC2.CP_MD", 900000),
    ("P07", S05, "02 P07", "CC2.CP_MOD", 760000), ("P07", S05, "02 P07", "CC2.CP_CIF", 600000),
    ("P07", S05, "02 P07", "CC2.U_FINAL", 24000), ("P07", S05, "02 P07", "CC2.AV_FINAL_MD", 0.7),
    ("P07", S05, "02 P07", "CC2.AV_FINAL_CC", 0.4),
    ("S06P05", S06, "03 P05", "U_TERMINADAS", 155), ("S06P05", S06, "03 P05", "U_FINAL", 10),
    ("S06P05", S06, "03 P05", "AV_FINAL_MP", 1.0), ("S06P05", S06, "03 P05", "AV_FINAL_CC", 0.9),
]


def main(carpeta):
    carpeta = pathlib.Path(carpeta); filas = []
    for archivo, celdas in CELDAS.items():
        ruta = carpeta / archivo; sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        for caso, hoja, celda, concepto, tipo in celdas:
            v = wb[hoja][celda].value
            if not isinstance(v, (int, float)): raise ValueError(f"{archivo}!{hoja}!{celda} no es número: {v!r}")
            filas.append(dict(caso=caso, concepto=concepto, valor=repr(v), tipo=tipo, archivo=archivo, hoja=hoja, celda=celda, sha256=sha[:16]))
        wb.close()
        for caso, arch, hoja, concepto, v in IMAGEN:
            if arch == archivo:
                filas.append(dict(caso=caso, concepto=concepto, valor=repr(v), tipo="dato", archivo=archivo, hoja=hoja, celda="enunciado (imagen)", sha256=sha[:16]))
    with open(pathlib.Path(__file__).with_name("oria_procesos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
    print(len(filas), "cifras")


if __name__ == "__main__":
    main(sys.argv[1])

"""Libro del oráculo de NIVELES (K1/K2/K8): una ensambladora mínima con dos niveles, armada A MANO (cada número está aquí).

Uso: python -I hacer_libro.py <repo>/casos/plantilla_dbd.xlsx <salida.xlsx>

Caso (enero de 2026, empresa NIV; todo SUPUESTO para probar el mecanismo):
  nivel 1 · OT-NIV-CHA-2026-01 fabrica 10 chasis (OBJ_TIPO COMPONENTE; RECURSO CHASIS con REC_COMP = S; PRODUCTO_PT CHASIS ↔ CHA)
           con 100 kg de acero (S/ 10), soldadura y ensamble. La entrada de los 10 chasis al kardex (T18) trae un valor
           PROVISIONAL de S/ 2,500 que el sistema debe reemplazar por el costo del periodo.
  nivel 0 · OT-NIV-CAR-2026-01 arma 8 carros: consume 8 chasis (T15) y 16 l de pintura (S/ 15).
  Personal 2,000 (HORAS_MOD: soldadura 120 h, ensamble 80 h) · energía 600 (KWH: 400 / 200) · administración 300 (P5 50/50).
  K8: soldadura tiene capacidad práctica 50 h; el chasis usó 30 h con estándar SUSTENTADO 25 h (EST); el carro 10 h.
      Ensamble: el carro usó 15 h con estándar ESTIMADO 12 h (EST_E) y una parada de 120 min con causa (FALLA_EQ).
"""
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

EMP, PER = "NIV", "2026-01"
OT_C, OT_P = "OT-NIV-CHA-2026-01", "OT-NIV-CAR-2026-01"


def generar(plantilla, salida):
    shutil.copyfile(plantilla, salida)
    w = load_workbook(salida)
    for n in ("EMPRESA", "PERIODO", "OBJETO", "RECURSO", "EVENTO", "LINEA", "KARDEX", "REGLA_REPARTO", "CRITERIO", "MEDIDA", "CENTRO",
              "ACTIVIDAD", "VENTA", "CLIENTE", "COMPONENTE", "PRODUCTO_PT", "PARADA", "CAUSA_INEF", "EXISTENCIA", "KARDEX_SALDO"):
        if w[n].max_row > 1: w[n].delete_rows(2, w[n].max_row - 1)

    def put(hoja, **fila):
        cols = [c.value for c in w[hoja][1]]
        for c in cols:
            if c and c.endswith("_EMP") and c not in fila: fila[c] = EMP
        w[hoja].append([fila.get(c) for c in cols])
    put("EMPRESA", EMP_COD=EMP, EMP_NOM="Ensambladora oráculo de niveles (SUPUESTO)", EMP_MON_FUN="PEN")
    put("PERIODO", PER_COD=PER, PER_INI=20260101, PER_FIN=20260131, PER_EST="A")
    put("TIPO_RECURSO", TRE_COD="COMP_FAB", TRE_ELE="MAT", TRE_CAP=0, TRE_INV="S")
    for cod, des, tre, uni, comp in [("MAT_ACERO", "Acero", "MAT_DIR", "kg", None), ("MAT_PINTURA", "Pintura", "MAT_DIR", "l", None),
                                     ("MOD", "Operarios", "PERS_DIR", "S/", None), ("ENE", "Energía", "INDIRECTO", "S/", None),
                                     ("ADM01", "Administración", "INDIRECTO", "S/", None), ("CHASIS", "Chasis fabricado", "COMP_FAB", "unid", "S")]:
        put("RECURSO", REC_COD=cod, REC_DES=des, REC_TRE=tre, REC_UNI=uni, REC_COMP=comp, REC_ACTIVO="S")
    for cod, tipo in [("ADM_NIV", "ADM"), ("ALM_NIV", "ALM")]:
        put("CENTRO", CEN_COD=cod, CEN_TIPO=tipo, CEN_FUN=tipo, CEN_ORD=2, CEN_ACTIVO="S")
    for cod, des in [("SOLD", "Soldadura"), ("ENS", "Ensamble")]: put("ACTIVIDAD", ACT_COD=cod, ACT_DES=des, ACT_UNI="h", ACT_NIVEL="O")
    put("OBJETO", OBJ_NUM=OT_C, OBJ_PRO="CHA", OBJ_CAN=10, OBJ_EST="T", OBJ_TIPO="COMPONENTE", OBJ_FEC_TER=20260131)
    put("OBJETO", OBJ_NUM=OT_P, OBJ_PRO="CAR", OBJ_CAN=8, OBJ_EST="T", OBJ_TIPO="PRODUCTO", OBJ_FEC_TER=20260131)
    put("PRODUCTO_PT", PPT_REC="CHASIS", PPT_PRO="CHA", PPT_UPT=1)
    for pro, rec, q in [("CHA", "MAT_ACERO", 10), ("CAR", "CHASIS", 1), ("CAR", "MAT_PINTURA", 2)]:
        put("COMPONENTE", CMP_PRO=pro, CMP_REC=rec, CMP_CAN_EST=q, CMP_MERMA=0)
    reglas = [("P1", "MAT_ACERO", "CONSUMO", "unid"), ("P1", "MAT_PINTURA", "CONSUMO", "unid"), ("P1", "CHASIS", "CONSUMO", "unid"),
              ("P2", "MOD", "HORAS_MOD", "h"), ("P4A", "ENE", "KWH", "kWh"), ("P4A", "ADM01", "DIR_ADM", "unid"),
              ("P4C", "SOLD", "H_SOLD", "h"), ("P4C", "ENS", "H_ENS", "h"), ("P5", "ADM_NIV", "ADM_OT", "orden")]
    vistos = set()
    for et, org, cri, uni in reglas:
        put("REGLA_REPARTO", RRE_ETAPA=et, RRE_ORIGEN=org, RRE_CRIT=cri, RRE_DESDE=19000101, RRE_FUENTE="Oráculo de niveles (a mano)")
        if cri not in vistos: put("CRITERIO", CRI_COD=cri, CRI_DES=cri, CRI_UNI=uni, CRI_ACTIVO="S"); vistos.add(cri)
    n = 0

    def evento(dia, trx, obj=None):
        nonlocal n
        n += 1
        put("EVENTO", EVE_NUM=n, EVE_TRX=trx, EVE_FEC=20260100 + dia, EVE_PER=PER, EVE_OBJ=obj, EVE_MON="PEN", EVE_TC=1)
        return n

    def kardex(eve, trx, rec, q, val, cpb):
        put("KARDEX", KDX_EVE=eve, KDX_LIN=1, KDX_ALM="ALM_NIV", KDX_PER=PER, KDX_FEC=20260100 + 1, KDX_TRX=trx, KDX_CPB=cpb, KDX_REC=rec,
            KDX_CAN=q, KDX_VAL=val)
    for rec, q, cu in [("MAT_ACERO", 100, 10), ("MAT_PINTURA", 20, 15)]:                 # 1-2 · compras
        e = evento(2, "T14"); put("LINEA", LIN_EVE=e, LIN_NUM=1, LIN_REC=rec, LIN_CAN=q, LIN_CU_DOC=cu, LIN_MTO=q * cu, LIN_EXC=0)
        kardex(e, "T14", rec, q, q * cu, "COMPRA")
    e = evento(5, "T15", OT_C); put("LINEA", LIN_EVE=e, LIN_NUM=1, LIN_REC="MAT_ACERO", LIN_CAN=100, LIN_EXC=0)   # 3 · acero al chasis
    kardex(e, "T15", "MAT_ACERO", -100, None, "CONSUMO")
    e = evento(15, "T18", OT_C)                                                           # 4 · entrada de producción (provisional)
    put("LINEA", LIN_EVE=e, LIN_NUM=1, LIN_REC="CHASIS", LIN_CAN=10, LIN_CU_DOC=250, LIN_MTO=2500, LIN_EXC=0)
    kardex(e, "T18", "CHASIS", 10, 2500, "PRODUCCION")
    for rec, q in [("CHASIS", 8), ("MAT_PINTURA", 16)]:                                  # 5-6 · consumos del carro
        e = evento(20, "T15", OT_P); put("LINEA", LIN_EVE=e, LIN_NUM=1, LIN_REC=rec, LIN_CAN=q, LIN_EXC=0)
        kardex(e, "T15", rec, -q, None, "CONSUMO")
    for rec, m in [("MOD", 2000), ("ENE", 600), ("ADM01", 300)]:                         # 7-9 · planilla y gastos
        e = evento(31, "T17"); put("LINEA", LIN_EVE=e, LIN_NUM=1, LIN_REC=rec, LIN_CAN=1, LIN_CU_DOC=m, LIN_MTO=m)

    def medida(cri, niv, dest, q): put("MEDIDA", MED_PER=PER, MED_CRIT=cri, MED_NIVEL=niv, MED_DEST=dest, MED_CAN=q)
    for cri, niv, dest, q in [("HORAS_MOD", "ACT", "SOLD", 120), ("HORAS_MOD", "ACT", "ENS", 80), ("KWH", "ACT", "SOLD", 400),
                              ("KWH", "ACT", "ENS", 200), ("DIR_ADM", "CEN", "ADM_NIV", 1),
                              ("H_SOLD", "OBJ", OT_C, 30), ("H_SOLD", "OBJ", OT_P, 10), ("H_SOLD", "CAP", "SOLD", 50), ("H_SOLD", "EST", OT_C, 25),
                              ("H_ENS", "OBJ", OT_C, 5), ("H_ENS", "OBJ", OT_P, 15), ("H_ENS", "EST_E", OT_P, 12),
                              ("ADM_OT", "OBJ", OT_C, 1), ("ADM_OT", "OBJ", OT_P, 1)]:
        medida(cri, niv, dest, q)
    put("CAUSA_INEF", CIN_COD="FALLA_EQ", CIN_DES="Falla de equipo", CIN_TIPO="PARADA", CIN_CONTROLABLE="S", CIN_DESTINO="INEF")
    put("PARADA", PDA_NUM=1, PDA_PER=PER, PDA_OBJ=OT_P, PDA_INI=202601221000, PDA_FIN=202601221200, PDA_MIN=120, PDA_CIN="FALLA_EQ")
    put("CLIENTE", CLI_COD="CLIENTE", CLI_NOM="Mercado de prueba", CLI_CANAL="DIRECTO")
    put("VENTA", VTA_EVE=1, VTA_LIN=1, VTA_PER=PER, VTA_CLI="CLIENTE", VTA_REC="CAR", VTA_CAN=8, VTA_ING=4800, VTA_CANAL="DIRECTO")
    for u in w["USUARIO"].iter_rows(min_row=2):
        if u[0].value: u[3].value = EMP
    w.save(salida); w.close()
    return salida


if __name__ == "__main__":
    print(generar(Path(sys.argv[1]), Path(sys.argv[2])))

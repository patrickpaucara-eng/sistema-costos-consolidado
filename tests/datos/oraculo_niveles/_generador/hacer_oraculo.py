"""oraculo_NIVELES.xlsx — recálculo A MANO (fórmulas de Excel visibles) del costeo por niveles K1, la traza heredada K2 y el
estándar K8 del libro NIVELES_dos_niveles.xlsx (enero 2026).

Uso: python -I hacer_oraculo.py <NIVELES_dos_niveles.xlsx> <motor.json> <salida.xlsx>
  motor.json = salida de motor_niveles.py (calcular() del motor real): se pega como VALORES en COMPARACION_MOTOR.
Los datos de entrada se copian del libro como valores (azul) con su hoja y fila de origen; todo lo demás son fórmulas.
El método se escribe aquí sin mirar el código del motor: kardex a promedio ponderado (NIC 2 §25), reparto proporcional,
tasa = costo de la actividad / capacidad práctica (o uso real), estándar × tasa a la orden (M31), lo real menos lo que tiene
causa registrada si el estándar es estimado (M33), y la liquidación del componente al costo de producción (MD + MOD + CIF)."""
import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

LIBRO, MOTOR, SALIDA = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
OT_C, OT_P = "OT-NIV-CHA-2026-01", "OT-NIV-CAR-2026-01"
AZUL = Font(name="Arial", size=10, color="0000FF"); NEG = Font(name="Arial", size=10); BOLD = Font(name="Arial", size=10, bold=True)
TIT = Font(name="Arial", size=13, bold=True); GRIS = Font(name="Arial", size=9, italic=True, color="5B6474")
F_HEAD = PatternFill("solid", fgColor="DCEAFB"); F_RES = PatternFill("solid", fgColor="FFE9B8")
FINO = Side(style="thin", color="C9CED6"); BOX = Border(left=FINO, right=FINO, top=FINO, bottom=FINO)
S = '#,##0.00;(#,##0.00);"-"'

wb = Workbook(); wb.remove(wb.active)
N = {}


def hoja(nombre, titulo, explica):
    ws = wb.create_sheet(nombre)
    ws.cell(1, 1, titulo).font = TIT
    c = ws.cell(2, 1, explica); c.font = GRIS; c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=9); ws.row_dimensions[2].height = 48
    ws.column_dimensions["A"].width = 46
    for j in range(2, 10): ws.column_dimensions[L(j)].width = 16
    return ws


def put(ws, f, c, v, nombre=None, fmt=S, res=False):
    x = ws.cell(f, c, v)
    es_f = isinstance(v, str) and v.startswith("=")
    x.font = NEG if es_f or not isinstance(v, (int, float)) else AZUL
    if isinstance(v, (int, float)) or es_f: x.number_format = fmt
    x.border = BOX
    if res: x.fill = F_RES
    if nombre: N[nombre] = f"'{ws.title}'!${L(c)}${f}"
    return x


def head(ws, f, textos):
    for j, t in enumerate(textos, 1):
        x = ws.cell(f, j, t); x.font = BOLD; x.fill = F_HEAD; x.border = BOX
        x.alignment = Alignment(wrap_text=True, horizontal="center")


def fila(ws, f, etiqueta, formula, nombre=None, res=False, nota=""):
    put(ws, f, 1, etiqueta); put(ws, f, 2, formula, nombre, res=res)
    if nota: ws.cell(f, 3, nota).font = GRIS


# --------------------------------------------------------------------------------------------- DATOS (lo único tecleado)
lb = load_workbook(LIBRO, read_only=True, data_only=True)
tab = {}
for n in ("KARDEX", "LINEA", "MEDIDA", "PARADA", "OBJETO"):
    filas = list(lb[n].iter_rows(values_only=True)); tab[n] = (filas[0], filas)


def buscar(n, **cond):
    cab, filas = tab[n]
    for i, f in enumerate(filas[1:], 2):
        d = dict(zip(cab, f))
        if all(d.get(k) == v for k, v in cond.items()): return i, d
    raise SystemExit(f"{n}: no está {cond}")


D_ = hoja("DATOS", "Datos copiados del libro (azul)", "Únicos números tecleados del oráculo: cada fila dice de qué hoja y fila del libro "
          "NIVELES_dos_niveles.xlsx salió. El verificador vuelve a leer el libro y exige que coincidan.")
head(D_, 3, ["Dato", "A", "B", "C", "D", "", "", "", "Origen en el libro"])
f = 4


def dato(texto, hoja_, cond, campos, nombres):
    global f
    i, d = buscar(hoja_, **cond)
    put(D_, f, 1, texto)
    for j, (cmp, nom) in enumerate(zip(campos, nombres), 2):
        put(D_, f, j, d[cmp], nom)
    D_.cell(f, 9, f"{hoja_} f{i}").font = GRIS
    f += 1


dato("Compra de acero (kg, S/)", "KARDEX", dict(KDX_REC="MAT_ACERO", KDX_TRX="T14"), ["KDX_REC", "KDX_CAN", "KDX_VAL"], [None, "ac_q", "ac_v"])
dato("Compra de pintura (l, S/)", "KARDEX", dict(KDX_REC="MAT_PINTURA", KDX_TRX="T14"), ["KDX_REC", "KDX_CAN", "KDX_VAL"], [None, "pi_q", "pi_v"])
dato("Acero al chasis (salida, kg)", "KARDEX", dict(KDX_REC="MAT_ACERO", KDX_TRX="T15"), ["KDX_REC", "KDX_CAN"], [None, "ac_s"])
dato("Entrada de 10 chasis (T18) · valor PROVISIONAL del libro", "KARDEX", dict(KDX_REC="CHASIS", KDX_TRX="T18"), ["KDX_REC", "KDX_CAN", "KDX_VAL"],
     [None, "ch_q", "ch_prov"])
dato("Chasis al carro (salida, unid)", "KARDEX", dict(KDX_REC="CHASIS", KDX_TRX="T15"), ["KDX_REC", "KDX_CAN"], [None, "ch_s"])
dato("Pintura al carro (salida, l)", "KARDEX", dict(KDX_REC="MAT_PINTURA", KDX_TRX="T15"), ["KDX_REC", "KDX_CAN"], [None, "pi_s"])
for rec, nom in (("MOD", "mod"), ("ENE", "ene"), ("ADM01", "adm")):
    dato(f"Gasto del periodo {rec} (S/)", "LINEA", dict(LIN_REC=rec), ["LIN_REC", "LIN_MTO"], [None, nom])
MED = [("HORAS_MOD", "ACT", "SOLD", "hm_sold"), ("HORAS_MOD", "ACT", "ENS", "hm_ens"), ("KWH", "ACT", "SOLD", "kw_sold"), ("KWH", "ACT", "ENS", "kw_ens"),
       ("DIR_ADM", "CEN", "ADM_NIV", "dir_adm"), ("H_SOLD", "OBJ", OT_C, "s_real_c"), ("H_SOLD", "OBJ", OT_P, "s_real_p"),
       ("H_SOLD", "CAP", "SOLD", "s_cap"), ("H_SOLD", "EST", OT_C, "s_est_c"), ("H_ENS", "OBJ", OT_C, "e_real_c"),
       ("H_ENS", "OBJ", OT_P, "e_real_p"), ("H_ENS", "EST_E", OT_P, "e_est_p"), ("ADM_OT", "OBJ", OT_C, "a_c"), ("ADM_OT", "OBJ", OT_P, "a_p")]
for cri, niv, dest, nom in MED:
    dato(f"Medida {cri} · {niv} · {dest}", "MEDIDA", dict(MED_CRIT=cri, MED_NIVEL=niv, MED_DEST=dest), ["MED_CRIT", "MED_NIVEL", "MED_DEST", "MED_CAN"],
         [None, nom + "_niv", None, nom])
dato("Parada con causa del carro (min)", "PARADA", dict(PDA_OBJ=OT_P), ["PDA_OBJ", "PDA_MIN", "PDA_CIN"], [None, "par_min", None])
dato("Orden del chasis (unidades)", "OBJETO", dict(OBJ_NUM=OT_C), ["OBJ_NUM", "OBJ_PRO", "OBJ_CAN"], [None, None, "q_cha"])
dato("Orden del carro (unidades)", "OBJETO", dict(OBJ_NUM=OT_P), ["OBJ_NUM", "OBJ_PRO", "OBJ_CAN"], [None, None, "q_car"])

# --------------------------------------------------------------------------------------------- P1 · material por kardex
P1 = hoja("P1_MATERIAL", "P1 · Material directo por kardex (promedio ponderado)", "Cada salida se valora al costo promedio de la "
          "existencia en ese momento (NIC 2 §25). El acero va al chasis; la pintura al carro.")
head(P1, 3, ["Concepto", "Monto"])
fila(P1, 4, "Acero: costo promedio por kg", f"={N['ac_v']}/{N['ac_q']}", "ac_cpu")
fila(P1, 5, "Acero al chasis (MD de la orden del chasis)", f"=-{N['ac_s']}*{N['ac_cpu']}", "md_ac", True)
fila(P1, 6, "Pintura: costo promedio por litro", f"={N['pi_v']}/{N['pi_q']}", "pi_cpu")
fila(P1, 7, "Pintura al carro (MD de la orden del carro)", f"=-{N['pi_s']}*{N['pi_cpu']}", "md_pi", True)
fila(P1, 8, "Saldo de pintura (queda en el almacén)", f"={N['pi_v']}-{N['md_pi']}", "pi_saldo")

# --------------------------------------------------------------------------------------------- P2 · P4A · recursos a actividades
P2 = hoja("P2_P4A", "P2 y P4A · Personal, energía y administración", "El personal (MOD) va a las actividades por HORAS_MOD y la energía por "
          "KWH; cada monto conserva su elemento (MOD o CIF). La administración va al centro ADM.")
head(P2, 3, ["Concepto", "Monto"])
fila(P2, 4, "MOD → soldadura", f"={N['mod']}*{N['hm_sold']}/({N['hm_sold']}+{N['hm_ens']})", "sold_pd")
fila(P2, 5, "MOD → ensamble", f"={N['mod']}*{N['hm_ens']}/({N['hm_sold']}+{N['hm_ens']})", "ens_pd")
fila(P2, 6, "Energía → soldadura (CIF)", f"={N['ene']}*{N['kw_sold']}/({N['kw_sold']}+{N['kw_ens']})", "sold_cif")
fila(P2, 7, "Energía → ensamble (CIF)", f"={N['ene']}*{N['kw_ens']}/({N['kw_sold']}+{N['kw_ens']})", "ens_cif")
fila(P2, 8, "Administración → centro ADM", f"={N['adm']}*{N['dir_adm']}/{N['dir_adm']}", "adm_cen")
fila(P2, 9, "Costo de soldadura", f"={N['sold_pd']}+{N['sold_cif']}", "sold_tot", True)
fila(P2, 10, "Costo de ensamble", f"={N['ens_pd']}+{N['ens_cif']}", "ens_tot", True)

# --------------------------------------------------------------------------------------------- P4C · K8 · actividades a órdenes con estándar
K8 = hoja("P4C_K8", "P4C · Actividades a órdenes con estándar (K8, M31/M33)", "Tasa = costo de la actividad / capacidad práctica (sin "
          "capacidad declarada, el uso real). A la orden va tasa × trabajo EFECTIVO: el estándar si es sustentado (EST); lo real menos "
          "la parada con causa si es estimado (EST_E); lo real si no hay estándar. Real − efectivo = ineficiencia. Capacidad − uso = ocio, "
          "que se reparte por el uso real. Identidad: tasa × capacidad = producto + ineficiencia + ocio.")
head(K8, 3, ["Concepto", "Soldadura · chasis", "Soldadura · carro", "Ensamble · chasis", "Ensamble · carro"])
r = 4


def r_(et, fs, nombres=None, res=False):
    global r
    put(K8, r, 1, et)
    for j, x in enumerate(fs, 2):
        put(K8, r, j, x, (nombres or [None] * 4)[j - 2], res=res)
    r += 1


r_("Uso real de la orden (h)", [f"={N['s_real_c']}", f"={N['s_real_p']}", f"={N['e_real_c']}", f"={N['e_real_p']}"], ["sr_c", "sr_p", "er_c", "er_p"])
r_("Marca del estándar (MEDIDA)", [f"={N['s_est_c_niv']}", "sin estándar", "sin estándar", f"={N['e_est_p_niv']}"], ["sn_c", "sn_p", "en_c", "en_p"])
r_("Horas estándar o estimadas", [f"={N['s_est_c']}", "", "", f"={N['e_est_p']}"], ["se_c", "se_p", "ee_c", "ee_p"])
r_("Horas con causa registrada (PARADA min / 60, solo EST_E)", ["=0", "=0", "=0", f"={N['par_min']}/60"], ["sc_c", "sc_p", "ec_c", "ec_p"])
efe = lambda re, n, e, c: f'=IF({N[n]}="EST",{N[e]},IF({N[n]}="EST_E",{N[re]}-{N[c]},{N[re]}))'
r_("Trabajo efectivo (h)", [efe("sr_c", "sn_c", "se_c", "sc_c"), efe("sr_p", "sn_p", "se_p", "sc_p"), efe("er_c", "en_c", "ee_c", "ec_c"),
                            efe("er_p", "en_p", "ee_p", "ec_p")], ["sf_c", "sf_p", "ef_c", "ef_p"])
r_("Uso real total de la actividad (h)", [f"={N['sr_c']}+{N['sr_p']}", f"={N['sr_c']}+{N['sr_p']}", f"={N['er_c']}+{N['er_p']}",
                                           f"={N['er_c']}+{N['er_p']}"], ["s_uso", None, "e_uso", None])
r_("Capacidad (CAP; sin CAP = uso real)", [f"=MAX({N['s_cap']},{N['s_uso']})", f"=MAX({N['s_cap']},{N['s_uso']})", f"={N['e_uso']}", f"={N['e_uso']}"],
   ["s_capx", None, "e_capx", None])
r_("Tasa MOD por hora", [f"={N['sold_pd']}/{N['s_capx']}", f"={N['sold_pd']}/{N['s_capx']}", f"={N['ens_pd']}/{N['e_capx']}", f"={N['ens_pd']}/{N['e_capx']}"],
   ["st_pd", None, "et_pd", None])
r_("Tasa CIF por hora", [f"={N['sold_cif']}/{N['s_capx']}", f"={N['sold_cif']}/{N['s_capx']}", f"={N['ens_cif']}/{N['e_capx']}", f"={N['ens_cif']}/{N['e_capx']}"],
   ["st_cif", None, "et_cif", None])
for el, ts, te in (("MOD", "st_pd", "et_pd"), ("CIF", "st_cif", "et_cif")):
    k = el.lower()
    r_(f"Al producto · {el} (tasa × efectivo)", [f"={N[ts]}*{N['sf_c']}", f"={N[ts]}*{N['sf_p']}", f"={N[te]}*{N['ef_c']}", f"={N[te]}*{N['ef_p']}"],
       [f"sp_{k}_c", f"sp_{k}_p", f"ep_{k}_c", f"ep_{k}_p"], res=True)
    r_(f"Ineficiencia · {el} (tasa × (real − efectivo))", [f"={N[ts]}*({N['sr_c']}-{N['sf_c']})", f"={N[ts]}*({N['sr_p']}-{N['sf_p']})",
                                                         f"={N[te]}*({N['er_c']}-{N['ef_c']})", f"={N[te]}*({N['er_p']}-{N['ef_p']})"],
       [f"si_{k}_c", f"si_{k}_p", f"ei_{k}_c", f"ei_{k}_p"], res=True)
    r_(f"Ocio · {el} (tasa × (capacidad − uso) por uso real)",
       [f"={N[ts]}*({N['s_capx']}-{N['s_uso']})*{N['sr_c']}/{N['s_uso']}", f"={N[ts]}*({N['s_capx']}-{N['s_uso']})*{N['sr_p']}/{N['s_uso']}",
        f"={N[te]}*({N['e_capx']}-{N['e_uso']})*{N['er_c']}/{N['e_uso']}", f"={N[te]}*({N['e_capx']}-{N['e_uso']})*{N['er_p']}/{N['e_uso']}"],
       [f"so_{k}_c", f"so_{k}_p", f"eo_{k}_c", f"eo_{k}_p"])
r_("Error de estimación (EST_E: (efectivo − estimado) × tasa; se queda en la orden)",
   ["=0", "=0", "=0", f"=({N['ef_p']}-{N['ee_p']})*({N['et_pd']}+{N['et_cif']})"], [None, None, None, "e_err_p"])
r += 1
put(K8, r, 1, "Identidad M31", None); K8.cell(r, 1).font = BOLD; r += 1
for act, p_, t1, t2, cap in (("Soldadura", "s", "st_pd", "st_cif", "s_capx"), ("Ensamble", "e", "et_pd", "et_cif", "e_capx")):
    put(K8, r, 1, f"{act}: tasa × capacidad"); put(K8, r, 2, f"=({N[t1]}+{N[t2]})*{N[cap]}", f"{p_}_id_izq"); r += 1
    suma = "+".join(N[f"{p_}{x}_{k}_{o}"] for x in ("p", "i", "o") for k in ("mod", "cif") for o in ("c", "p"))
    put(K8, r, 1, f"{act}: producto + ineficiencia + ocio"); put(K8, r, 2, f"={suma}", f"{p_}_id_der"); r += 1
    put(K8, r, 1, f"{act}: diferencia"); put(K8, r, 2, f"={N[p_ + '_id_izq']}-{N[p_ + '_id_der']}", res=True); r += 1

# --------------------------------------------------------------------------------------------- P5
P5 = hoja("P5_GASTOS", "P5 · Administración a órdenes", "El centro de administración reparte por ADM_OT (una orden, una parte).")
head(P5, 3, ["Concepto", "Monto"])
fila(P5, 4, "Administración → orden del chasis", f"={N['adm_cen']}*{N['a_c']}/({N['a_c']}+{N['a_p']})", "gad_c", True)
fila(P5, 5, "Administración → orden del carro", f"={N['adm_cen']}*{N['a_p']}/({N['a_c']}+{N['a_p']})", "gad_p", True)

# --------------------------------------------------------------------------------------------- K1 · componente
K1 = hoja("K1_COMPONENTE", "K1 · La orden del componente se costea completa y su costo de producción entra a existencias",
          "Nivel 1 (chasis) antes que nivel 0 (carro). A existencias va SOLO el costo de producción normal (MD + MOD + CIF): la "
          "ineficiencia, el ocio y la administración se quedan en la orden del chasis (NIC 2 §16; la merma anormal no se transfiere). "
          "El valor provisional que traía el libro se reemplaza. El carro consume del kardex del chasis a promedio ponderado.")
head(K1, 3, ["Concepto", "Monto"])
rows = [("Orden del chasis · MD (acero)", lambda: f"={N['md_ac']}", "c_md"),
        ("Orden del chasis · MOD al producto", lambda: f"={N['sp_mod_c']}+{N['ep_mod_c']}", "c_mod"),
        ("Orden del chasis · CIF al producto", lambda: f"={N['sp_cif_c']}+{N['ep_cif_c']}", "c_cif"),
        ("Orden del chasis · ineficiencia", lambda: f"={N['si_mod_c']}+{N['si_cif_c']}+{N['ei_mod_c']}+{N['ei_cif_c']}", "c_inef"),
        ("Orden del chasis · ocio", lambda: f"={N['so_mod_c']}+{N['so_cif_c']}+{N['eo_mod_c']}+{N['eo_cif_c']}", "c_ocio"),
        ("Orden del chasis · administración", lambda: f"={N['gad_c']}", "c_gad"),
        ("Orden del chasis · COSTO COMPLETO", lambda: f"={N['c_md']}+{N['c_mod']}+{N['c_cif']}+{N['c_inef']}+{N['c_ocio']}+{N['c_gad']}", "c_completo"),
        ("Costo de producción que entra a existencias (MD + MOD + CIF)", lambda: f"={N['c_md']}+{N['c_mod']}+{N['c_cif']}", "c_trans"),
        ("Valor provisional que traía el libro (se reemplaza)", lambda: f"={N['ch_prov']}", None),
        ("Costo unitario del chasis (del mismo periodo)", lambda: f"={N['c_trans']}/{N['ch_q']}", "c_cu"),
        ("Se queda en la orden del chasis (ineficiencia + ocio + administración)", lambda: f"={N['c_completo']}-{N['c_trans']}", "c_resto"),
        ("Kardex del chasis · salida al carro (unid)", lambda: f"=-{N['ch_s']}", "ch_sal"),
        ("Kardex del chasis · costo promedio", lambda: f"={N['c_trans']}/{N['ch_q']}", "ch_cpu"),
        ("Consumo del carro · total", lambda: f"={N['ch_sal']}*{N['ch_cpu']}", "k_tot"),
        ("Consumo del carro · MD (abierto)", lambda: f"={N['c_md']}*{N['ch_sal']}/{N['ch_q']}", "k_md"),
        ("Consumo del carro · MOD (abierto)", lambda: f"={N['c_mod']}*{N['ch_sal']}/{N['ch_q']}", "k_mod"),
        ("Consumo del carro · CIF (abierto)", lambda: f"={N['c_cif']}*{N['ch_sal']}/{N['ch_q']}", "k_cif"),
        ("Saldo final de chasis (existencias)", lambda: f"={N['c_trans']}-{N['k_tot']}", "ch_saldo")]
for i, (t_, fo, nm) in enumerate(rows, 4): fila(K1, i, t_, fo(), nm, res=nm in ("c_trans", "c_cu", "k_tot", "ch_saldo"))

# --------------------------------------------------------------------------------------------- RESULTADO
RS = hoja("RESULTADO", "Resultado por orden (REAL y CONTABLE) y controles", "REAL: la orden lleva su ineficiencia, ocio y administración "
          "en columnas propias. CONTABLE: solo MD + MOD + CIF. Conservación: los recursos consumidos del periodo = costo de las órdenes + "
          "lo que quedó en existencias de chasis.")
head(RS, 3, ["Elemento", "Carro (nivel 0)", "Chasis (nivel 1)"])
lin = [("md", f"={N['k_md']}+{N['md_pi']}", f"={N['c_md']}-{N['c_md']}"),
       ("mod", f"={N['k_mod']}+{N['sp_mod_p']}+{N['ep_mod_p']}", f"={N['c_mod']}-{N['c_mod']}"),
       ("cif", f"={N['k_cif']}+{N['sp_cif_p']}+{N['ep_cif_p']}", f"={N['c_cif']}-{N['c_cif']}"),
       ("admin", f"={N['gad_p']}", f"={N['c_gad']}"),
       ("ocio", f"={N['so_mod_p']}+{N['so_cif_p']}+{N['eo_mod_p']}+{N['eo_cif_p']}", f"={N['c_ocio']}"),
       ("ineficiencia", f"={N['si_mod_p']}+{N['si_cif_p']}+{N['ei_mod_p']}+{N['ei_cif_p']}", f"={N['c_inef']}")]
for i, (e, a, b) in enumerate(lin, 4):
    put(RS, i, 1, e); put(RS, i, 2, a, f"p_{e}"); put(RS, i, 3, b, f"c_{e}_neto")
put(RS, 10, 1, "costo_total (REAL)")
put(RS, 10, 2, "=" + "+".join(N[f"p_{e}"] for e, _, _ in lin), "p_tot", res=True)
put(RS, 10, 3, "=" + "+".join(N[f"c_{e}_neto"] for e, _, _ in lin), "c_tot", res=True)
put(RS, 11, 1, "costo unitario (REAL)"); put(RS, 11, 2, f"={N['p_tot']}/{N['q_car']}", "p_cu")
put(RS, 12, 1, "costo_total (CONTABLE: MD + MOD + CIF)")
put(RS, 12, 2, f"={N['p_md']}+{N['p_mod']}+{N['p_cif']}", "p_cont", res=True)
put(RS, 12, 3, f"={N['c_md_neto']}+{N['c_mod_neto']}+{N['c_cif_neto']}", "c_cont", res=True)
put(RS, 14, 1, "Recursos consumidos del periodo")
put(RS, 14, 2, f"={N['md_ac']}+{N['md_pi']}+{N['mod']}+{N['ene']}+{N['adm']}", "recursos")
put(RS, 15, 1, "Órdenes (REAL) + existencias de chasis"); put(RS, 15, 2, f"={N['p_tot']}+{N['c_tot']}+{N['ch_saldo']}", "llega")
put(RS, 16, 1, "Conservación: diferencia"); put(RS, 16, 2, f"={N['recursos']}-{N['llega']}", res=True)
for i, (t_, v, ref_) in enumerate([("Carro: cifra a mano", 3180, "p_tot"), ("Chasis: cifra a mano", 550, "c_tot"),
                                   ("Costo unitario del chasis: cifra a mano", 205, "c_cu")], 18):
    put(RS, i, 1, t_); put(RS, i, 2, v); put(RS, i, 3, f"={N[ref_]}-B{i}")

# --------------------------------------------------------------------------------------------- K2 · traza heredada
K2 = hoja("K2_TRAZA", "K2 · Traza heredada del carro", "El chasis no aparece como «material»: sus tramos (acero, personal y energía por "
          "soldadura y ensamble) se heredan escalados a lo consumido (8 de 10). Por elemento, los tramos raíz suman el elemento.")
head(K2, 3, ["Tramo raíz", "Monto", "Heredado del chasis"])
f2 = 4
fr = f"{N['ch_sal']}/{N['ch_q']}"
for el, lineas in (("MD", [("P1 pintura → carro", f"={N['md_pi']}", ""), ("P1 acero → chasis (heredado)", f"={N['c_md']}*{fr}", "sí")]),
                   ("PD", [("P2 MOD → soldadura → carro", f"={N['sp_mod_p']}", ""), ("P2 MOD → ensamble → carro", f"={N['ep_mod_p']}", ""),
                           ("P2 MOD → soldadura → chasis (heredado)", f"={N['sp_mod_c']}*{fr}", "sí"),
                           ("P2 MOD → ensamble → chasis (heredado)", f"={N['ep_mod_c']}*{fr}", "sí")]),
                   ("CIF", [("P4A energía → soldadura → carro", f"={N['sp_cif_p']}", ""), ("P4A energía → ensamble → carro", f"={N['ep_cif_p']}", ""),
                            ("P4A energía → soldadura → chasis (heredado)", f"={N['sp_cif_c']}*{fr}", "sí"),
                            ("P4A energía → ensamble → chasis (heredado)", f"={N['ep_cif_c']}*{fr}", "sí")])):
    ini = f2
    put(K2, f2, 1, f"Elemento {el}"); K2.cell(f2, 1).font = BOLD; f2 += 1
    for t_, fo, h_ in lineas:
        put(K2, f2, 1, t_); put(K2, f2, 2, fo); put(K2, f2, 3, h_); f2 += 1
    put(K2, f2, 1, f"{el}: todos los tramos raíz"); put(K2, f2, 2, f"=SUM(B{ini + 1}:B{f2 - 1})", f"t_{el}"); f2 += 1
    put(K2, f2, 1, f"{el}: tramos raíz heredados del chasis"); put(K2, f2, 2, f'=SUMIF(C{ini + 1}:C{f2 - 2},"sí",B{ini + 1}:B{f2 - 2})', f"h_{el}"); f2 += 1
    ref_el = {"MD": "p_md", "PD": "p_mod", "CIF": "p_cif"}[el]
    put(K2, f2, 1, f"{el}: diferencia con el elemento de la orden"); put(K2, f2, 2, f"={N[f't_{el}']}-{N[ref_el]}", res=True); f2 += 2

# --------------------------------------------------------------------------------------------- COMPARACIÓN
m = json.loads(MOTOR.read_text(encoding="utf-8"))["valores"]
CM = hoja("COMPARACION_MOTOR", "Oráculo frente a calcular() del motor", "Columna B: el oráculo (fórmula). Columna C: lo que publicó el motor "
          "(pegado como valor al generar). El verificador recalcula B y vuelve a correr el motor; ambas deben coincidir al céntimo.")
head(CM, 3, ["Cifra", "Oráculo", "Motor (pegado)", "Diferencia"])
mapa = {}
for o, p_ in ((OT_P, "p"), (OT_C, "c")):
    for e in ("md", "mod", "cif", "admin", "ocio", "ineficiencia"):
        mapa[f"{o} · {e}"] = N[f"p_{e}"] if p_ == "p" else N[f"c_{e}_neto"]
    mapa[f"{o} · costo_total"] = N[f"{p_}_tot"]
mapa[f"CONTABLE · {OT_P} · costo_total"] = N["p_cont"]; mapa[f"CONTABLE · {OT_C} · costo_total"] = N["c_cont"]
mapa.update({"K1 · CHASIS · costo de producción transferido": N["c_trans"], "K1 · CHASIS · costo unitario": N["c_cu"],
             "K1 · CHASIS · md transferido": N["c_md"], "K1 · CHASIS · mod transferido": N["c_mod"], "K1 · CHASIS · cif transferido": N["c_cif"],
             f"K1 · CHASIS → {OT_P} · md": N["k_md"], f"K1 · CHASIS → {OT_P} · mod": N["k_mod"], f"K1 · CHASIS → {OT_P} · cif": N["k_cif"],
             f"K1 · CHASIS → {OT_P} · importe": N["k_tot"], "K1 · CHASIS · saldo final": N["ch_saldo"],
             f"K8 · SOLD · {OT_C} · producto": f"{N['sp_mod_c']}+{N['sp_cif_c']}", f"K8 · SOLD · {OT_C} · ineficiencia": f"{N['si_mod_c']}+{N['si_cif_c']}",
             f"K8 · SOLD · {OT_C} · error_estimacion": "0",
             f"K8 · ENS · {OT_P} · producto": f"{N['ep_mod_p']}+{N['ep_cif_p']}", f"K8 · ENS · {OT_P} · ineficiencia": f"{N['ei_mod_p']}+{N['ei_cif_p']}",
             f"K8 · ENS · {OT_P} · error_estimacion": N["e_err_p"],
             "K8 · SOLD · tasa × capacidad": N["s_id_izq"], "K8 · SOLD · producto + ineficiencia + ocio": N["s_id_der"],
             "K8 · ENS · tasa × capacidad": N["e_id_izq"], "K8 · ENS · producto + ineficiencia + ocio": N["e_id_der"]})
for el in ("MD", "PD", "CIF"):
    mapa[f"K2 · {OT_P} · {el} · tramos raíz heredados del chasis"] = N[f"h_{el}"]
    mapa[f"K2 · {OT_P} · {el} · todos los tramos raíz"] = N[f"t_{el}"]
faltan = set(m) ^ set(mapa)
if faltan: raise SystemExit(f"cifras sin pareja entre oráculo y motor: {sorted(faltan)}")
for i, k in enumerate(m, 4):
    put(CM, i, 1, k); put(CM, i, 2, f"={mapa[k]}", res=True); put(CM, i, 3, m[k]); put(CM, i, 4, f"=B{i}-C{i}")
CM.column_dimensions["A"].width = 62
wb.save(SALIDA)
print("ok", SALIDA, len(m), "cifras")

"""Entrada única del sistema: un libro Excel con la estructura del DBD (Reyna). El sistema no se adapta a los datos de
cada empresa; cada empresa usa un ADAPTADOR propio (p. ej. casos/frenosa/generar.py) que llena este formato.
Aquí: validación estricta con mensajes en español, huella (sello) y plantilla vacía."""
import hashlib, math, re, shutil
from collections import defaultdict
from datetime import date, datetime
from numbers import Real
from pathlib import Path

from openpyxl import load_workbook

from .raiz import RAIZ
PLANTILLA = RAIZ / "casos" / "plantilla_dbd.xlsx"      # plantilla ÚNICA (D-6): operar y costear en el mismo libro
VERSION = "1.0-MN01"

# tablas que la empresa debe llenar (las demás son configuración del método o salidas del sistema)
OBLIGATORIAS = ["EMPRESA", "PERIODO", "OBJETO", "RECURSO", "TIPO_RECURSO", "EVENTO", "LINEA", "REGLA_REPARTO", "CRITERIO", "MEDIDA", "VENTA"]
OPCIONALES = ["CENTRO", "ACTIVIDAD", "KARDEX", "CLIENTE", "BLOQUE", "INV_PROCESO"]
COLUMNAS_OPCIONALES = {"ACT_NIVEL", "REC_COMPORT", "REC_PCT_VAR", "REC_CTRL", "REC_EVIT", "REC_COQ", "CRI_RESP", "CRI_EVID", "IPR_CAN", "IPR_AVA"}     # Modelo 3 (Oria): vacío = actividad operativa; los libros anteriores siguen válidos
# C38-1: dominio de TRE_ELE. Elementos de costo MD/MAT, PD/MOD, SD, IND; PT (producto terminado inventariable de la
# plantilla) y CAP (cargos capitalizables en compras) se conservan: no son reparto directo pero no se pierden.
ELEMENTOS_RECURSO = frozenset({"MD", "MAT", "PD", "MOD", "SD", "IND", "PT", "CAP"})
ETAPAS_VALIDAS = ("P1", "P2", "P3", "P4A", "P4B", "P4D", "P4E", "P4C", "P5", "P6", "P7", "OCIO")   # OCIO: criterio propio del ocio de un origen
DE_DATOS = OBLIGATORIAS + OPCIONALES + ["ESTIMACION", "LIN_ESTIM", "RESULTADO_METODO", "ALERTA", "PARAM_CAMBIO"]
DESCRIPCION = {
    "EMPRESA": "Una fila: código, nombre y moneda funcional.",
    "PERIODO": "Un periodo por mes, código AAAA-MM.",
    "OBJETO": "Objetos de costo: número, producto y cantidad producida; en PROCESO, unidades iniciadas.",
    "RECURSO": "Recursos que consumen costo (materiales, personal, servicios, gastos) con su tipo.",
    "TIPO_RECURSO": "Tipo de recurso → elemento de costo (MD/MAT, PD/MOD, SD, IND; PT y CAP para inventario).",
    "EVENTO": "Cabecera de cada documento del ERP (compra, consumo, planilla, gasto): periodo, fecha, objeto o centro.",
    "LINEA": "Detalle de cada documento: recurso, cantidad, costo unitario e importe.",
    "KARDEX": "Movimientos de almacén de materiales; las entradas llevan su valor (KDX_VAL).",
    "REGLA_REPARTO": "Modelo ABC: en qué etapa (P1…P7; P4D centro→actividad, P4E actividad→actividad escalonado) y con qué inductor se reparte cada origen.",
    "CRITERIO": "Inductores (unidad de medida).",
    "MEDIDA": "Cantidad de cada inductor por destino y periodo (minutos, kg, %, ventas…). Nivel CAP = capacidad práctica de un origen (ocio).",
    "CENTRO": "Centros de costo (producción, apoyo, administración, ventas, financieros).",
    "ACTIVIDAD": "Actividades del modelo ABC; ACT_NIVEL = E estratégica, A apoyo u O operativa (Modelo 3 de Oria, vacío = O).",
    "VENTA": "Ventas del periodo por producto: cantidad e ingreso neto.",
    "CLIENTE": "Clientes o mercados (opcional).",
    "BLOQUE": "Capacidad y costo de bloques escalonados para proyecciones (opcional).",
}


def _tablas(libro, nombres, incluir_fila=False):
    wb = load_workbook(libro, read_only=True, data_only=True); out = {}
    try:
        for n in nombres:
            if n not in wb.sheetnames: continue
            filas = list(wb[n].iter_rows(values_only=True))
            if not filas: out[n] = ([], []); continue
            cab = [c for c in filas[0]]
            datos = []
            for numero, f in enumerate(filas[1:], 2):
                if not f or not any(v not in (None, "") for v in f): continue
                fila = dict(zip(cab, f))
                if incluir_fila: fila["_fila_excel"] = numero
                datos.append(fila)
            out[n] = (cab, datos)
    finally:
        wb.close()
    return out


def cabeceras_plantilla():
    return {n: cab for n, (cab, _) in _tablas(PLANTILLA, DE_DATOS).items()}


def _num(v):
    return isinstance(v, Real) and not isinstance(v, bool) and math.isfinite(v)


def _fecha(v):
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    s = str(v or "")
    if not re.fullmatch(r"\d{8}", s): return None
    try: return datetime.strptime(s, "%Y%m%d").date()
    except ValueError: return None


def _proceso_sin_inicios(obj, objetos, eventos, saldos, periodos):
    """Cero iniciadas solo con arrastre físico identificado y cierre documentado.

    El motor P1 valida las cantidades de salida, pérdidas y avances. Aquí no
    se inventan unidades para pasar la validación de carga.
    """
    if str(obj.get("OBJ_TIPO") or "").strip().upper() != "PROCESO":
        return False
    emp, orden = obj.get("OBJ_EMP"), obj.get("OBJ_NUM")
    producto = obj.get("OBJ_PRO")
    cierres = {str(e.get("EVE_PER")) for e in eventos
               if e.get("EVE_OBJ") == orden and e.get("EVE_EMP") in (None, emp)
               and str(e.get("EVE_TRX") or "").startswith("T18")}
    cierres.update(p for (e, p, o), q in saldos.items()
                   if e == emp and o == orden and p in periodos and q > 0)
    if len(cierres) != 1 or not cierres <= periodos:
        return False
    actual = next(iter(cierres))
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", actual):
        return False
    from .niveles import _periodo_anterior
    previo = _periodo_anterior(actual)
    anteriores = [o for (e, p, o), q in saldos.items()
                  if e == emp and p == previo and q > 0 and o in objetos
                  and objetos[o].get("OBJ_EMP") == emp
                  and objetos[o].get("OBJ_PRO") == producto
                  and str(objetos[o].get("OBJ_TIPO") or "").strip().upper() == "PROCESO"]
    return len(anteriores) == 1


def validar(libro):
    """Lista de errores (vacía = el libro cumple el formato DBD). Nunca corrige: rechaza y explica."""
    err = []
    try:
        from .xlsx_seguro import inspeccionar
        inspeccionar(libro)
    except ValueError as exc:
        return [str(exc)]
    except Exception:
        return ["El archivo no es un libro Excel (.xlsx) legible."]
    try:
        t = _tablas(libro, OBLIGATORIAS + OPCIONALES + ["PARAMETRO"], incluir_fila=True)
    except Exception:
        return ["El archivo no es un libro Excel (.xlsx) legible."]
    modelo = cabeceras_plantilla()
    for n in OBLIGATORIAS + OPCIONALES:
        if n not in t:
            if n in OBLIGATORIAS: err.append(f"Falta la hoja {n}. {DESCRIPCION.get(n, '')}")
            continue
        cab, filas = t[n]
        no_vacias = [c for c in cab if c not in (None, "")]
        if len(no_vacias) != len(set(no_vacias)):
            err.append(f"Hoja {n}: cabecera con columnas repetidas.")
        faltan = [c for c in modelo.get(n, []) if c and c not in cab and c not in COLUMNAS_OPCIONALES]
        if faltan: err.append(f"Hoja {n}: faltan las columnas {', '.join(faltan)}.")
        if n in OBLIGATORIAS and not filas: err.append(f"Hoja {n} está vacía. {DESCRIPCION.get(n, '')}")
    if "PARAMETRO" in t:
        cab = [c for c in t["PARAMETRO"][0] if c not in (None, "")]
        if len(cab) != len(set(cab)): err.append("Hoja PARAMETRO: cabecera con columnas repetidas.")
    if err: return err
    g = lambda n: t.get(n, ([], []))[1]
    from .p1_captura import validar_importacion
    try:
        validar_importacion(*(g(n) for n in ("RECURSO", "EVENTO", "LINEA", "KARDEX", "REGLA_REPARTO", "PERIODO")))
    except (ValueError, TypeError, KeyError, ArithmeticError) as ex:
        err.append("Contrato dimensional de P1: " + str(ex))
    for r in g("TIPO_RECURSO"):                          # C38-1: se normaliza (strip/upper) y fuera del dominio se rechaza
        valor = r.get("TRE_ELE")
        if str(valor or "").strip().upper() not in ELEMENTOS_RECURSO:
            err.append(f"Hoja TIPO_RECURSO, fila {r['_fila_excel']}: elemento «{valor}» no reconocido (TRE_ELE); "
                       f"use {', '.join(sorted(ELEMENTOS_RECURSO))}.")
    from .motor_espejo import claves_primarias_dbd, norm
    try:
        claves = claves_primarias_dbd()
    except Exception:
        return ["Falta el modelo interno del DBD para validar las claves del libro."]
    for nombre, (cab, filas) in t.items():
        columnas = claves.get(nombre, ())
        if not columnas or any(c not in cab for c in columnas): continue
        vistas = {}
        for fila in filas:
            valores = tuple(fila.get(c) for c in columnas)
            if any(v in (None, "") for v in valores):
                faltantes = ", ".join(c for c, v in zip(columnas, valores) if v in (None, ""))
                err.append(f"Hoja {nombre}, fila {fila['_fila_excel']}: falta la clave {faltantes}.")
                continue
            llave = tuple(norm(v) for v in valores)
            if llave in vistas:
                detalle = ", ".join(f"{c} «{v}»" for c, v in zip(columnas, valores))
                err.append(f"Hoja {nombre}, fila {fila['_fila_excel']}: clave {detalle} repetida (ya está en la fila {vistas[llave]}).")
            else: vistas[llave] = fila["_fila_excel"]
    for fila in g("PARAMETRO"):
        if str(fila.get("PAR_COD") or "").strip().upper() == "METODO_PROCESO" and str(fila.get("PAR_VAL") or "").strip().upper() != "PROMEDIO":
            err.append("METODO_PROCESO: solo PROMEDIO está autorizado; PEPS queda archivado.")
    # K2-1: las columnas nuevas son opcionales para los libros históricos.
    cantidades_wip = {}
    for fila in g("INV_PROCESO"):
        clave = tuple(fila.get(k) for k in ("IPR_EMP", "IPR_PER", "IPR_OBJ"))
        cantidad, avance = fila.get("IPR_CAN"), fila.get("IPR_AVA")
        valor = fila.get("IPR_VAL")
        if valor not in (None, "") and (not _num(valor) or valor < 0):
            err.append(f"INV_PROCESO {clave}: IPR_VAL debe ser no negativo y finito")
        if cantidad not in (None, ""):
            if not _num(cantidad) or cantidad < 0:
                err.append(f"INV_PROCESO {clave}: IPR_CAN debe ser no negativo y finito")
            elif clave in cantidades_wip and cantidades_wip[clave] != cantidad:
                err.append(f"INV_PROCESO {clave}: IPR_CAN no coincide entre elementos")
            else:
                cantidades_wip[clave] = cantidad
        if avance not in (None, "") and (not _num(avance) or not 0 <= avance <= 1):
            err.append(f"INV_PROCESO {clave}: IPR_AVA debe estar entre 0 y 1")
    for fila in g("INV_PROCESO"):
        clave = tuple(fila.get(k) for k in ("IPR_EMP", "IPR_PER", "IPR_OBJ"))
        if clave in cantidades_wip and fila.get("IPR_CAN") in (None, ""):
            err.append(f"INV_PROCESO {clave}: falta IPR_CAN en una fila de elemento")
    emp = [r["EMP_COD"] for r in g("EMPRESA")]
    if len(emp) != 1: err.append("Hoja EMPRESA: debe tener exactamente una empresa.")
    pers = {str(r["PER_COD"]) for r in g("PERIODO")}
    for p in pers:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", p): err.append(f"Hoja PERIODO: el código «{p}» no tiene la forma AAAA-MM.")
    for r in g("PERIODO"):
        ini, fin = r.get("PER_INI"), r.get("PER_FIN")
        a, b = _fecha(ini), _fecha(fin)
        if ini not in (None, "") and a is None: err.append(f"Hoja PERIODO, fila {r['_fila_excel']}: PER_INI «{ini}» no es una fecha válida.")
        if fin not in (None, "") and b is None: err.append(f"Hoja PERIODO, fila {r['_fila_excel']}: PER_FIN «{fin}» no es una fecha válida.")
        if a and b and a > b: err.append(f"Hoja PERIODO, fila {r['_fila_excel']}: PER_INI ({ini}) es posterior a PER_FIN ({fin}).")
    recs = {r["REC_COD"] for r in g("RECURSO")}; tipos = {r["TRE_COD"] for r in g("TIPO_RECURSO")}
    cris = {r["CRI_COD"] for r in g("CRITERIO")}; cens = {r["CEN_COD"] for r in g("CENTRO")}; acts = {r["ACT_COD"] for r in g("ACTIVIDAD")}
    objs = {r["OBJ_NUM"]: r for r in g("OBJETO")}; prods = {str(r.get("OBJ_PRO")) for r in objs.values()}
    def ref(n, i, col, valor, conjunto, donde):
        if valor not in conjunto: err.append(f"Hoja {n}, fila {i + 2}: {col} = «{valor}» no existe en {donde}.")
    for i, r in enumerate(g("OBJETO")):
        if not r.get("OBJ_PRO"): err.append(f"Hoja OBJETO, fila {i + 2}: falta el producto (OBJ_PRO).")
        cantidad = r.get("OBJ_CAN")
        cero_con_arrastre = (_num(cantidad) and cantidad == 0 and
                            _proceso_sin_inicios(r, objs, g("EVENTO"), cantidades_wip, pers))
        if not _num(cantidad) or (cantidad <= 0 and not cero_con_arrastre):
            err.append(f"Hoja OBJETO, fila {i + 2}: la cantidad (OBJ_CAN) debe ser mayor que cero; "
                       "en PROCESO se admite cero iniciadas solo con WIP inicial y cierre documentados.")
    for i, r in enumerate(g("RECURSO")):
        ref("RECURSO", i, "REC_TRE", r.get("REC_TRE"), tipos, "TIPO_RECURSO")
        behavior = str(r.get("REC_COMPORT") or "").strip().upper()
        control = str(r.get("REC_CTRL") or "S").strip().upper()
        if behavior not in ("", "F", "V", "M"): err.append(f"Hoja RECURSO, fila {i + 2}: REC_COMPORT debe ser F, V o M.")
        if control not in ("S", "N"): err.append(f"Hoja RECURSO, fila {i + 2}: REC_CTRL debe ser S o N.")
        if behavior == "M" and (not _num(r.get("REC_PCT_VAR")) or not 0 <= float(r["REC_PCT_VAR"]) <= 100): err.append(f"Hoja RECURSO, fila {i + 2}: REC_PCT_VAR debe estar entre 0 y 100.")
        if str(r.get("REC_COQ") or "").strip().upper() not in ("", "PREVENCION", "EVALUACION"):
            err.append(f"Hoja RECURSO, fila {i + 2}: REC_COQ debe ser PREVENCION o EVALUACION.")
    eventos = {r["EVE_NUM"] for r in g("EVENTO")}
    for i, r in enumerate(g("EVENTO")): ref("EVENTO", i, "EVE_PER", str(r.get("EVE_PER")), pers, "PERIODO")
    for i, r in enumerate(g("LINEA")):
        ref("LINEA", i, "LIN_EVE", r.get("LIN_EVE"), eventos, "EVENTO"); ref("LINEA", i, "LIN_REC", r.get("LIN_REC"), recs, "RECURSO")
        x = r.get("LIN_EXC")                             # C38-4 / C38-6: merma en exceso numérica y dentro de lo consumido
        if x not in (None, ""):
            if not _num(x): err.append(f"Hoja LINEA, fila {i + 2}: LIN_EXC = «{x}» no es un número (escriba solo la cantidad).")
            elif float(x) < 0: err.append(f"Hoja LINEA, fila {i + 2}: LIN_EXC = {x} es negativo; el exceso de merma va de 0 a LIN_CAN.")
            elif float(x) > 0 and (not _num(r.get("LIN_CAN")) or float(x) > float(r["LIN_CAN"])):
                err.append(f"Hoja LINEA, fila {i + 2}: exceso mayor que lo consumido (LIN_EXC = {x}, LIN_CAN = {r.get('LIN_CAN')}).")
        for columna in ("LIN_CAN", "LIN_CU_DOC", "LIN_MTO"):
            valor = r.get(columna)
            if valor not in (None, "") and not _num(valor):
                err.append(f"Hoja LINEA, fila {r['_fila_excel']}: {columna} debe ser un número; valor «{valor}».")
    for i, r in enumerate(g("REGLA_REPARTO")):
        ref("REGLA_REPARTO", i, "RRE_ORIGEN", r.get("RRE_ORIGEN"), recs | cens | acts, "RECURSO, CENTRO ni ACTIVIDAD")
        ref("REGLA_REPARTO", i, "RRE_CRIT", r.get("RRE_CRIT"), cris, "CRITERIO")
        if r.get("RRE_ETAPA") not in ETAPAS_VALIDAS:
            err.append(f"Hoja REGLA_REPARTO, fila {i + 2}: la etapa «{r.get('RRE_ETAPA')}» no es {', '.join(ETAPAS_VALIDAS)}.")
    for i, r in enumerate(g("ACTIVIDAD")):
        if str(r.get("ACT_NIVEL") or "O").strip().upper() not in ("E", "A", "O"):
            err.append(f"Hoja ACTIVIDAD, fila {i + 2}: ACT_NIVEL = «{r.get('ACT_NIVEL')}» debe ser E (estratégica), A (apoyo) u O (operativa).")
    for i, r in enumerate(g("MEDIDA")):
        ref("MEDIDA", i, "MED_CRIT", r.get("MED_CRIT"), cris, "CRITERIO"); ref("MEDIDA", i, "MED_PER", str(r.get("MED_PER")), pers, "PERIODO")
        if not _num(r.get("MED_CAN")) or float(r["MED_CAN"]) < 0: err.append(f"Hoja MEDIDA, fila {i + 2}: la cantidad debe ser un número ≥ 0.")
    for i, r in enumerate(g("KARDEX")):
        ref("KARDEX", i, "KDX_REC", r.get("KDX_REC"), recs, "RECURSO")
        if _num(r.get("KDX_CAN")) and float(r["KDX_CAN"]) > 0 and r.get("KDX_VAL") is None:
            err.append(f"Hoja KARDEX, fila {i + 2}: una entrada necesita su valor (KDX_VAL).")
    for i, r in enumerate(g("VENTA")):
        ref("VENTA", i, "VTA_PER", str(r.get("VTA_PER")), pers, "PERIODO"); ref("VENTA", i, "VTA_REC", str(r.get("VTA_REC")), prods, "los productos de OBJETO")
        if not _num(r.get("VTA_ING")): err.append(f"Hoja VENTA, fila {i + 2}: el ingreso (VTA_ING) debe ser un número.")
    if not err:                                          # C38-3: toda entrada al almacén derivada de LINEA debe tener valor
        from .flujo import faltantes, LineaSinValor
        try: faltantes(libro)
        except LineaSinValor as ex: err += str(ex).split("; ")
    if not err:                                          # C37-7 (E44): un inductor usado en un reparto que suma 0 se rechaza al cargar
        err += [a.replace("; revisa si hay costo por repartir.", ": no se puede repartir con un inductor en cero; registra sus medidas o retira la regla.")
                for a in advertencias(libro)]
    if not err:
        from .configuracion_guia import validar_recetas
        try:
            validar_recetas(libro)
        except (ValueError, TypeError, KeyError, OSError) as ex:
            err.append("Receta opcional inválida: " + str(ex))
    return err[:200]


def advertencias(libro):
    """Avisa de inductores declarados con medidas que suman cero, sin inferir su costo."""
    t = _tablas(libro, ["MEDIDA", "REGLA_REPARTO"], incluir_fila=True)
    reglas = {r.get("RRE_CRIT") for r in t.get("REGLA_REPARTO", ([], []))[1]}
    grupos = defaultdict(list)
    for r in t.get("MEDIDA", ([], []))[1]:
        if r.get("MED_CRIT") in reglas and str(r.get("MED_NIVEL") or "").upper() != "CAP":
            grupos[(r.get("MED_PER"), r.get("MED_EMP"), r.get("MED_CRIT"))].append(r)
    avisos = []
    for (periodo, _, criterio), filas in grupos.items():
        if filas and all(_num(f.get("MED_CAN")) and f["MED_CAN"] == 0 for f in filas):
            numeros = ", ".join(str(f["_fila_excel"]) for f in filas[:5])
            avisos.append(f"Hoja MEDIDA, filas {numeros}: el criterio {criterio} suma 0 en {periodo}; revisa si hay costo por repartir.")
    return avisos[:200]


def empresa(libro):
    e = (_tablas(libro, ["EMPRESA"]).get("EMPRESA", ([], [{}]))[1] or [{}])[0]
    return str(e.get("EMP_COD") or ""), str(e.get("EMP_NOM") or e.get("EMP_COD") or "")


def slug(nombre):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "empresa"


def huella(libro):
    """SHA-256 del contenido del libro: la «huella» que sella qué datos entraron al cálculo."""
    h = hashlib.sha256()
    with open(libro, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def plantilla_vacia(destino):
    """Copia de la plantilla DBD sin datos de empresa, con hoja LEEME (qué llenar en cada tabla)."""
    shutil.copy(PLANTILLA, destino); wb = load_workbook(destino)
    for n in DE_DATOS:
        if n == "TIPO_RECURSO": continue                         # catálogo de tipos → elementos: se conserva como guía
        if n in wb.sheetnames and wb[n].max_row > 1: wb[n].delete_rows(2, wb[n].max_row - 1)
    ws = wb.create_sheet("LEEME", 0)
    ws.append(["Plantilla del Sistema de Costos Reyna (formato DBD)"]); ws.append([])
    ws.append(["Hoja", "Obligatoria", "Qué contiene"])
    for n in OBLIGATORIAS + OPCIONALES: ws.append([n, "Sí" if n in OBLIGATORIAS else "No", DESCRIPCION.get(n, "")])
    ws.append([])
    from .configuracion_guia import ampliar_plantilla
    ampliar_plantilla(wb, ws)
    ws.append(["No edites hojas de salidas ni inventes hechos para pasar una validación."])
    ws.append(["Para operar el libro (registrar compras, consumos, cerrar el mes) asigna tu empresa a los usuarios: hoja USUARIO, columna USU_EMP."])
    ws.append(["Si los datos de tu ERP tienen otro formato, escribe un adaptador que llene esta plantilla (ejemplo: casos/frenosa/generar.py)."])
    wb.save(destino); return destino

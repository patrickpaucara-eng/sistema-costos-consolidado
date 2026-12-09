"""Fuente local declarada para el consumidor DT14.2: no confiere autoridad empresarial."""
import hashlib
import json
import re
from copy import deepcopy
from math import isfinite
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from datetime import date
from calendar import monthrange
from zipfile import BadZipFile
from openpyxl.utils.exceptions import InvalidFileException

_contexto = ContextVar("reyna_medicion_local", default=None)
MAX_BYTES = 2 * 1024 * 1024

def _unico(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("clave JSON duplicada")
        out[k] = v
    return out

def _constante(value):
    raise ValueError("constante JSON no finita")

def _fecha(s):
    d = date.fromisoformat(s)
    if d.isoformat() != s:
        raise ValueError("fecha no canónica")
    return d

def _moneda_valida(moneda):
    # El catálogo empresarial es la fuente de identidad monetaria, no un valor
    # por defecto ni un supuesto de conversión; se exige su código canónico.
    return isinstance(moneda, str) and re.fullmatch(r"[A-Z]{3}", moneda) is not None

def _moneda_del_libro(carpeta, empresa_id, empresa, huella_libro):
    from . import calculo_local as C, libro_dbd as B
    libro = C.ruta_libro(carpeta, empresa_id)
    if B.huella(libro) != huella_libro:
        raise ValueError("Versión del libro incompatible")
    cab, filas = B._tablas(libro, ["EMPRESA"]).get("EMPRESA", ([], []))
    if (cab.count("EMP_COD") != 1 or cab.count("EMP_MON_FUN") != 1 or len(filas) != 1
            or str(filas[0].get("EMP_COD") or "") != empresa):
        raise ValueError("Identidad monetaria del libro ausente o ambigua")
    moneda = filas[0].get("EMP_MON_FUN")
    if not _moneda_valida(moneda) or B.huella(libro) != huella_libro:
        raise ValueError("Moneda funcional inválida o libro modificado")
    return libro, moneda

def _unidad_funcional(registro, moneda):
    """Este contrato no convierte monedas. Todo monto declarado ya es funcional.
    La unidad monetaria del documento se hereda cuando el detalle no la repite.
    Cualquier declaración explícita contradictoria se rechaza, nunca se reetiqueta.
    """
    return all(registro.get(k, moneda) == moneda for k in
               ("moneda", "unidad", "moneda_funcional", "moneda_original", "moneda_costos", "unidad_costos"))

def fuente_local(carpeta, empresa_id, empresa, periodo, huella_libro):
    """Carga SOLO archivos del directorio local del servidor; nunca desde body/query.
    Un documento válido autoriza su lectura consultiva, no una operación o adopción.
    La declaración y su hash permiten rastrear, pero no prueban su veracidad.
    """
    estado = {"estado_fuente": "NO_ESTIMABLE", "motivo": "Falta declaración local de medición",
              "autoridad_empresarial_acreditada": False, "ahorro_real_acreditado": False}
    docs = {}
    if not isinstance(empresa_id, str) or not re.fullmatch(r"[a-z0-9_]{1,60}", empresa_id):
        return docs, estado
    if not isinstance(periodo, str) or not re.fullmatch(r"\d{4}-\d{2}", periodo):
        return docs, estado
    if not isinstance(huella_libro, str) or not re.fullmatch(r"[0-9a-f]{64}", huella_libro):
        return docs, estado
    try:
        y, m = map(int, periodo.split("-"))
        fin = date(y, m, monthrange(y, m)[1])
        carpeta = Path(carpeta).resolve()
        ruta = carpeta / "medicion" / empresa_id / (periodo + ".json")
        if ruta.resolve() != ruta or not ruta.is_file():
            return docs, estado
        with ruta.open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("archivo excede límite")
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unico, parse_constant=_constante)
        if not isinstance(doc, dict) or doc.get("schema") != "REYNA_MEDICION_LOCAL_v1":
            raise ValueError("schema incompatible")
        if (doc.get("empresa_id"), doc.get("empresa"), doc.get("periodo"), doc.get("huella_libro")) != (empresa_id, empresa, periodo, huella_libro):
            raise ValueError("identidad o versión del libro incompatible")
        if doc.get("tipo_evidencia") not in ("DECLARACION_LOCAL", "ENSAYO_SINTETICO"):
            raise ValueError("tipo de evidencia no declarado")
        if not all(isinstance(doc.get(k), str) and doc[k].strip() for k in ("declarado_por", "referencia", "disponible_en")):
            raise ValueError("procedencia incompleta")
        disp = _fecha(doc["disponible_en"])
        if disp > fin or disp > date.today():
            raise ValueError("fuente posterior al corte")
        libro, moneda = _moneda_del_libro(carpeta, empresa_id, empresa, huella_libro)
        if not _unidad_funcional(doc, moneda):
            raise ValueError("Moneda de declaración incompatible")
        entradas = doc.get("actividades")
        if not isinstance(entradas, list) or not entradas:
            raise ValueError("actividades ausentes")
        for item in entradas:
            if not isinstance(item, dict):
                raise ValueError("actividad inválida")
            a = item.get("actividad")
            if not isinstance(a, str) or not a.strip() or a in docs:
                raise ValueError("actividad ausente o duplicada")
            if (item.get("empresa"), item.get("periodo")) != (empresa, periodo):
                raise ValueError("ámbito incompatible")
            if item.get("moneda") != moneda or not _unidad_funcional(item, moneda):
                raise ValueError("Moneda de actividad distinta de la funcional")
            alternativas = item.get("alternativas", [])
            if not isinstance(alternativas, list) or any(
                    not isinstance(alt, dict) or not _unidad_funcional(alt, moneda)
                    for alt in alternativas):
                raise ValueError("Moneda de alternativa incompatible")
            freeze = _fecha(item["congelado_en"])
            if freeze > disp:
                raise ValueError("congelación posterior a declaración")
            reserva = item["reserva"]
            if not isinstance(reserva, list) or not reserva:
                raise ValueError("reserva ausente")
            meses = []
            for r in reserva:
                per = _fecha(r["periodo"])
                pred = _fecha(r["pred_disponible_en"])
                real = _fecha(r["real_disponible_en"])
                # El documento declara las fechas; no prueba su autenticidad.
                # Una predicción posterior a la congelación no es ex ante.
                if not pred <= freeze < per <= real <= disp:
                    raise ValueError("reserva posterior a congelación o declaración")
                if not _unidad_funcional(r, moneda) or r.get("regimen", item.get("regimen")) != item.get("regimen"):
                    raise ValueError("unidad o régimen de reserva incompatible")
                if r.get("empresa", empresa) != empresa or r.get("actividad", a) != a:
                    raise ValueError("identidad de reserva incompatible")
                meses.append(per.year * 12 + per.month)
            # El costo declarado es mensual: una observación por mes consecutivo.
            if meses != list(range(meses[0], meses[0] + len(meses))):
                raise ValueError("reserva mensual no comparable")
            docs[a] = item
        from .medicion_politica_local import verificar as verificar_politica_local
        politica = verificar_politica_local(raw, doc)
        from . import libro_dbd as B
        if B.huella(libro) != huella_libro:
            raise ValueError("Libro modificado durante consulta de medición")
        estado.update(estado_fuente="DECLARADA_NO_AUTENTICADA", motivo="Escenario consultivo; no acredita ahorro ni autorización",
                      tipo_evidencia=doc["tipo_evidencia"], declarado_por=doc["declarado_por"],
                      referencia=doc["referencia"], disponible_en=doc["disponible_en"],
                      sha256=hashlib.sha256(raw).hexdigest(), huella_libro=huella_libro,
                      moneda_funcional=moneda, fuente_moneda="EMPRESA.EMP_MON_FUN")
        estado.update(politica)
        return docs, estado
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, BadZipFile, InvalidFileException):
        estado["motivo"] = "Declaración local inválida, incompatible o posterior al corte"
        return {}, estado

@contextmanager
def contexto_local(carpeta, empresa_id, empresa, periodo, huella_libro):
    docs, estado = fuente_local(carpeta, empresa_id, empresa, periodo, huella_libro)
    def proveedor(e, p, a):
        return docs.get(a) if (e, p) == (empresa, periodo) else None
    def admisible(e, p, a, d):
        # Solo admisión del documento al cálculo consultivo. NO aprobación empresarial.
        return (e, p) == (empresa, periodo) and docs.get(a) is d and d is not None
    token = _contexto.set(((proveedor, admisible), estado))
    try:
        yield
    finally:
        _contexto.reset(token)

def actual():
    return _contexto.get()

def etiquetar(valor, estado):
    """Conserva el resultado del consumidor y explicita su alcance, sin cambiar el libro."""
    v = deepcopy(valor)
    v["fuente_local"] = dict(estado)
    v["autoridad_empresarial_acreditada"] = False
    v["ahorro_real_acreditado"] = False
    v["cambia_el_libro"] = False
    v["alcance_monetario"] = "ESCENARIO_DECLARADO_NO_AHORRO_REAL"
    v["congelacion_autenticada"] = False
    def metrica(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and isfinite(x) and x >= 0
    for a in v.get("alternativas", []):
        a["alcance_monetario"] = v["alcance_monetario"]
        if a.get("estado") == "NO_ESTIMABLE":
            continue
        base, cand = a.get("base", {}), a.get("candidato", {})
        if not all(metrica(m.get(k)) for m in (base, cand) for k in ("mae", "wape")):
            a.update(estado="NO_ESTIMABLE", motivo="MAE/WAPE no comparables; denominador o dato ausente")
        elif any(cand[k] > base[k] for k in ("mae", "wape")):
            a.update(estado="NO_RECOMENDAR", motivo="Deterioro MAE/WAPE en la misma reserva")
        # Los importes permanecen como diagnóstico del escenario, no ahorro.
        a["autoridad_empresarial_acreditada"] = False
        a["ahorro_real_acreditado"] = False
    elegibles = [a for a in v.get("alternativas", []) if a.get("estado") == "PILOTO"
                 and metrica(a.get("neto_conservador")) and a["neto_conservador"] > 0]
    elegibles.sort(key=lambda a: -a["neto_conservador"])
    empate = len(elegibles) > 1 and elegibles[0]["neto_conservador"] == elegibles[1]["neto_conservador"]
    if elegibles and not empate:
        v.update(estado="PILOTO_CONSULTIVO", prioridad=elegibles[0]["criterio"])
    else:
        v["prioridad"] = None
        v["estado"] = ("SIN_PRIORIDAD" if any(a.get("estado") != "NO_ESTIMABLE"
                       for a in v.get("alternativas", [])) else "NO_ESTIMABLE")
    if v.get("estado") != "PILOTO_CONSULTIVO":
        v["medir_siguiente"] = [
            "Registrar criterio y unidad de la actividad, con fecha y origen.",
            "Declarar costo fijo y mensual de captura; conservar fuente.",
            "Registrar alternativas factibles, costo evitable y precio externo.",
            "Congelar predicciones antes de la reserva temporal y registrar observaciones."
        ]
    return v

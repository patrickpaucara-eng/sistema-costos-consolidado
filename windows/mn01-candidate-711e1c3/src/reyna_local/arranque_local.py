"""Preparación local de primera ejecución, sin tocar el motor ni el libro fuente."""

import json
import math
import os
from pathlib import Path
import tempfile
from contextlib import contextmanager


LOCK_NAME = ".reyna-inicio.lock"
MARKER_NAME = "inicio_reyna.json"
PREFERENCES_NAME = "preferencias_interfaz.json"
DEMO_ID = "HIST-36"
DEMO_PERIOD = "2025-12"
DEMO_SOURCE_SHA256 = "1d8ec1fd3889a50ab4b5706b2d1d07e23103877e9e3f588fd469affdd286555b"
DEMO_EXPECTED_KPI = {
    "REAL": {"ventas": 1128500.0, "costo_total": 1026133.77,
             "margen_operativo": 128628.43, "rentabilidad": 0.114},
    "CONTABLE": {"ventas": 1128500.0, "costo_total": 1014460.83,
                 "margen_operativo": 128628.43, "rentabilidad": 0.114},
}


class StartupPreparationError(RuntimeError):
    """La demo no pudo prepararse y validarse en forma segura."""


@contextmanager
def _first_run_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, allow_nan=False, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
        if os.name != "nt":
            fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        temporary.unlink(missing_ok=True)


def _read_marker(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise StartupPreparationError("El registro local de inicio está dañado; se conservaron los datos.") from None
    if not isinstance(data, dict) or data.get("version") != 1:
        raise StartupPreparationError("El registro local de inicio no es compatible; se conservaron los datos.")
    return data


def _root_has_user_data(root):
    # La interfaz guarda sus preferencias en la misma raíz, pero eso no
    # constituye un espacio empresarial ni debe bloquear el primer uso.
    ignored = {LOCK_NAME, MARKER_NAME, PREFERENCES_NAME}
    return any(item.name not in ignored and not item.name.startswith(".inicio_reyna.json.")
               and not (item.name.startswith("semilla-") and item.is_dir())
               for item in Path(root).iterdir())


def _find_demo_workspace(store):
    from .semillas import ficha_espacio

    for item in sorted(store.root.iterdir()):
        if not item.is_dir() or len(item.name) != 32 or not (item / "libro.xlsx").is_file():
            continue
        try:
            ficha = ficha_espacio(item / "libro.xlsx")
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if ficha and ficha.get("id") == DEMO_ID:
            return "esp_" + item.name[:12], item.name
    return None, None


def _verified_metrics(result):
    from .contrato import validar

    errors = validar(result)
    if errors:
        raise StartupPreparationError("La empresa demostrativa no superó el contrato de resultados.")
    metrics = result.get("kpi")
    if not isinstance(metrics, dict):
        raise StartupPreparationError("La empresa demostrativa no publicó sus indicadores.")
    required = ("ventas", "costo_total", "margen_operativo", "rentabilidad")
    if any(not isinstance(metrics.get(key), (int, float)) or not math.isfinite(metrics[key]) for key in required):
        raise StartupPreparationError("La empresa demostrativa tiene indicadores incompletos.")
    return {key: metrics[key] for key in required}


def preparar_primer_uso(store):
    """Crea HIST-36 solo tras una solicitud explícita y deja resultados validados y sellados.

    Si ya existe información local, no agrega ni modifica empresas. Una ejecución
    incompleta de SEM-00 puede reanudarse sin crear otra copia.
    """
    from datetime import datetime, timezone
    from hashlib import sha256
    from . import calculo_local, semillas

    root = Path(store.root).resolve()
    lock = root / LOCK_NAME
    marker_path = root / MARKER_NAME
    with _first_run_lock(lock):
        marker = _read_marker(marker_path)
        if marker and marker.get("estado") in {"LISTO", "DATOS_EXISTENTES"}:
            return marker

        if marker is None:
            if _root_has_user_data(root):
                marker = {
                    "version": 1,
                    "estado": "DATOS_EXISTENTES",
                    "motivo": "Se detectaron datos antes del primer inicio; no se agregó la demo.",
                    "registrado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                _write_json(marker_path, marker)
                return marker
            marker = {"version": 1, "estado": "PREPARANDO", "semilla": DEMO_ID,
                      "periodo": DEMO_PERIOD,
                      "registrado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            _write_json(marker_path, marker)

        workspace_id = marker.get("workspace_id")
        empresa = marker.get("empresa")
        if workspace_id and empresa:
            try:
                store.path(workspace_id)
            except Exception:
                workspace_id = empresa = None
        if not workspace_id:
            empresa, workspace_id = _find_demo_workspace(store)
        if not workspace_id:
            if _root_has_user_data(root):
                marker = {"version": 1, "estado": "DATOS_EXISTENTES",
                          "motivo": "Se encontraron datos locales; no se agregó ni reemplazó una empresa.",
                          "registrado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                _write_json(marker_path, marker)
                return marker
            created = semillas.activar(store, {"id": DEMO_ID})
            workspace_id = created["espacio"]["id"]
            empresa = created["empresa"]
            marker.update({"workspace_id": workspace_id, "empresa": empresa,
                           "periodo": created["periodo"], "etapa": "CALCULO"})
            _write_json(marker_path, marker)

        if not empresa:
            empresa = "esp_" + workspace_id[:12]
        if empresa != "esp_" + workspace_id[:12]:
            raise StartupPreparationError("La identidad de la empresa demostrativa no coincide.")
        workbook = store.path(workspace_id)
        seed_record = semillas.ficha_espacio(workbook)
        if not seed_record or seed_record.get("id") != DEMO_ID or seed_record.get("supuesto") is not True:
            raise StartupPreparationError("La empresa inicial no tiene una ficha sintética válida.")
        source = semillas.RAIZ / "casos" / "libros" / seed_record["origen"]
        source_hash_before = sha256(source.read_bytes()).hexdigest()
        if source_hash_before != seed_record.get("sha256_origen") or source_hash_before != DEMO_SOURCE_SHA256:
            raise StartupPreparationError("La fuente de la demo cambió; no se validó el inicio automático.")

        marker.update({"estado": "PREPARANDO", "workspace_id": workspace_id,
                       "empresa": empresa, "periodo": seed_record["periodo"], "etapa": "CALCULO"})
        _write_json(marker_path, marker)
        results = {}
        for synthesis in ("REAL", "CONTABLE"):
            result = calculo_local.calcular(root, seed_record["periodo"], synthesis, empresa)
            metrics = _verified_metrics(result)
            for key, expected in DEMO_EXPECTED_KPI[synthesis].items():
                if not math.isclose(metrics[key], expected, rel_tol=0.0, abs_tol=0.005):
                    raise StartupPreparationError(f"El indicador de referencia {key} para {synthesis} no coincide.")
            seal = calculo_local.verificar_sello(root, result)
            if seal.get("estado") != "VIGENTE":
                raise StartupPreparationError(f"El resultado {synthesis} de la demo no tiene un sello vigente.")
            if result.get("sintesis") != synthesis or result.get("periodo_actual") != seed_record["periodo"]:
                raise StartupPreparationError(f"El resultado {synthesis} no corresponde al período anunciado.")
            results[synthesis] = {"huella_resultado": result["sello"]["huella_resultado"],
                                  "kpi": metrics}
        if sha256(source.read_bytes()).hexdigest() != source_hash_before:
            raise StartupPreparationError("El libro fuente de la demo cambió durante la preparación.")

        marker = {"version": 1, "estado": "LISTO", "datos_sinteticos": True,
                  "semilla": DEMO_ID, "empresa": empresa, "workspace_id": workspace_id,
                  "periodo": seed_record["periodo"], "sintesis_disponibles": results,
                  "validacion": "contrato DBD, sello vigente, cuatro KPI, seis meses proyectados y cinco escenarios contrastados",
                  "sha256_fuente": source_hash_before,
                  "registrado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _write_json(marker_path, marker)
        return marker


def estado_inicio(store):
    """Recupera el estado local sin crear datos ni calcular en el arranque."""
    root = Path(store.root).resolve()
    try:
        marker = _read_marker(root / MARKER_NAME)
    except StartupPreparationError as exc:
        return {"version": 1, "estado": "ERROR", "mensaje": str(exc)}
    if marker and marker.get("estado") in {"LISTO", "DATOS_EXISTENTES"}:
        return marker
    if _root_has_user_data(root):
        return {"version": 1, "estado": "DATOS_EXISTENTES",
                "mensaje": "Se conservaron los datos locales; elige si deseas continuar o crear otra empresa."}
    return {"version": 1, "estado": "DATOS_NO_PREPARADOS",
            "mensaje": "Elige explorar la demo sintética o preparar tu empresa."}


def leer_preferencias(root):
    path = Path(root) / PREFERENCES_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, ValueError):
        data = {}
    if not isinstance(data, dict) or data.get("version") != 1:
        data = {}
    defaults = {"version": 1, "empresa": None, "periodo": None,
                "sintesis": "REAL", "rol": "gerente", "ruta": "portada",
                "menu_plegado": True}
    defaults.update({key: data[key] for key in defaults.keys() - {"version"} if key in data})
    return defaults


def guardar_preferencias(root, changes):
    import re

    if not isinstance(changes, dict) or not changes or set(changes) - {
        "empresa", "periodo", "sintesis", "rol", "ruta", "menu_plegado"
    }:
        raise ValueError("Preferencias de interfaz inválidas.")
    current = leer_preferencias(root)
    for key, value in changes.items():
        if key == "empresa" and value is not None and (not isinstance(value, str) or not re.fullmatch(r"[a-z0-9_]{1,60}", value)):
            raise ValueError("Empresa de interfaz inválida.")
        if key == "periodo" and value is not None and (not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value)):
            raise ValueError("Período de interfaz inválido.")
        if key == "sintesis" and (not isinstance(value, str) or value not in {"REAL", "CONTABLE"}):
            raise ValueError("Síntesis de interfaz inválida.")
        if key == "rol" and (not isinstance(value, str) or value not in {"gerente", "operario"}):
            raise ValueError("Vista de planeamiento inválida.")
        if key == "ruta" and (not isinstance(value, str) or not re.fullmatch(r"[a-z0-9-]{1,40}", value)):
            raise ValueError("Ruta de interfaz inválida.")
        if key == "menu_plegado" and type(value) is not bool:
            raise ValueError("Estado del menú inválido.")
        current[key] = value
    _write_json(Path(root) / PREFERENCES_NAME, current)
    return current

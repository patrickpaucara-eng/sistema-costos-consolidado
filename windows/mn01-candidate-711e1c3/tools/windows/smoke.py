"""Ensayo local del EXE limpio, aislado, sin privilegios ni conexión de red."""

from contextlib import contextmanager
from http.client import HTTPConnection
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


def _read_log(log):
    try:
        return log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


@contextmanager
def running(executable, directory, env, log):
    log.parent.mkdir(parents=True, exist_ok=True)
    log.unlink(missing_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    process = subprocess.Popen(
        [str(executable), "--no-browser"], cwd=directory, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
    )
    port = None
    try:
        deadline = time.monotonic() + 240
        while process.poll() is None and time.monotonic() < deadline:
            text = _read_log(log)
            match = re.search(r"Piloto local disponible en http://127\.0\.0\.1:(\d+)", text)
            if match:
                port = int(match[1])
                break
            time.sleep(0.1)
        if port is None:
            raise RuntimeError("El EXE no inició el servicio local.\n" + _read_log(log)[-6000:])
        yield port, process
    finally:
        if process.poll() is None:
            if port is not None:
                try:
                    request(port, "/api/app/cerrar", 202, {"confirm": True})
                except Exception:
                    pass
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
                    subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   check=True, timeout=10)
                else:
                    process.terminate()
                process.wait(timeout=10)


def request(port, path, expected, data=None, method=None):
    client = HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        headers = {}
        payload = None
        if data is not None:
            method = method or "POST"
            if isinstance(data, (bytes, bytearray)):
                payload = bytes(data)
                headers["Content-Type"] = "application/octet-stream"
            else:
                payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
                headers["Content-Type"] = "application/json"
        else:
            method = method or "GET"
        client.request(method, path, payload, headers)
        response = client.getresponse()
        body = response.read()
        if response.status != expected:
            raise RuntimeError(f"{path} devolvió HTTP {response.status}: {body[:600]!r}")
        return body
    finally:
        client.close()


def wait_ready(port, timeout=240):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = json.loads(request(port, "/api/app/estado", 200))
        if status.get("estado") in {"LISTO", "DATOS_EXISTENTES", "DATOS_NO_PREPARADOS"}:
            return status
        if status.get("estado") == "ERROR":
            raise RuntimeError("La preparación local falló: " + json.dumps(status, ensure_ascii=False))
        time.sleep(0.2)
    raise RuntimeError("REYNA no terminó de verificar el inicio local.")


def _calculate(port, company, period, synthesis):
    query = f"empresa={company}&periodo={period}&sintesis={synthesis}"
    return json.loads(request(port, f"/api/calcular?{query}", 200, {}, method="POST"))


def verify(executable, fixture, index, html_autonomo, directory):
    from openpyxl import load_workbook
    from io import BytesIO

    directory.mkdir()
    isolated_exe = Path(shutil.copy2(executable, directory))
    local_appdata = directory / "Cuenta estándar" / "AppData" / "Local"
    reyna_home = local_appdata / "ReynaCostos"
    data_dir = reyna_home / "datos"
    log = reyna_home / "logs" / "reyna.log"
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("PYTHON", "PIP_"))}
    env.update({
        "LOCALAPPDATA": str(local_appdata),
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "ALL_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "",
        "PATH": "",
    })

    with running(isolated_exe, directory, env, log) as (port, process):
        initial = wait_ready(port)
        if initial.get("estado") != "DATOS_NO_PREPARADOS":
            raise RuntimeError("El primer inicio debe esperar a que el usuario elija demo o carga propia.")
        request(port, "/api/app/demo", 202, {})
        status = wait_ready(port)
        if status.get("estado") != "LISTO" or status.get("datos_sinteticos") is not True:
            raise RuntimeError("El primer inicio no creó una empresa demostrativa sintética verificada.")
        if status.get("semilla") != "HIST-36" or status.get("periodo") != "2025-12":
            raise RuntimeError("La demo inicial no conservó su identidad y período.")
        if process.poll() is not None:
            raise RuntimeError("El proceso del EXE se cerró mientras el servicio seguía iniciando.")
        if request(port, "/", 200) != index.read_bytes():
            raise RuntimeError("La interfaz empaquetada difiere del HTML de origen.")

        listed = json.loads(request(port, "/api/libros", 200))["libros"]
        automatic = [item for item in listed if item.get("inicio_automatico")]
        if len(automatic) != 1 or automatic[0]["id"] != status["empresa"]:
            raise RuntimeError("La empresa de inicio no está identificada como demostración sintética.")
        workspaces = json.loads(request(port, "/api/workspaces", 200))["workspaces"]
        if len(workspaces) != 1 or workspaces[0]["id"] != status["workspace_id"]:
            raise RuntimeError("El primer inicio no creó exactamente un espacio de trabajo.")
        stored = data_dir / status["workspace_id"] / "libro.xlsx"
        if not stored.is_file():
            raise RuntimeError(f"El libro sintético no está guardado en LOCALAPPDATA: {stored}")

        expected = status.get("sintesis_disponibles", {})
        results = {}
        for synthesis in ("REAL", "CONTABLE"):
            reference = expected.get(synthesis, {}).get("kpi", {})
            if not reference:
                raise RuntimeError(f"El inicio no registró indicadores verificados para {synthesis}.")
            cached = json.loads(request(port, f"/api/resultados?empresa={status['empresa']}&periodo={status['periodo']}&sintesis={synthesis}", 200))
            if any(abs(cached["kpi"][name] - value) > 0.005 for name, value in reference.items()):
                raise RuntimeError(f"Los KPI {synthesis} no coinciden con la referencia validada.")
            if (sum(row.get("tipo") == "PROYECTADO_DET" for row in cached.get("serie", [])) != 6
                    or len(cached.get("escenarios", [])) != 5 or not cached.get("proyeccion_info")):
                raise RuntimeError("El resultado inicial no incluye seis meses predictivos y cinco escenarios.")
            results[synthesis] = cached

        # El caso histórico aporta predicción; el caso mensual sintético conserva
        # una ruta independiente para demostrar la exportación de PLAN.
        plan_seed = json.loads(request(port, "/api/semillas/activar", 201, {"id": "SEM-00"}))
        plan_company, plan_period = plan_seed["empresa"], plan_seed["periodo"]
        _calculate(port, plan_company, plan_period, "REAL")
        plan_reply = json.loads(request(port, "/api/semillas/plan", 200,
                                       {"empresa": plan_company, "periodo": plan_period}))
        plan_bytes = base64.b64decode(plan_reply["plan_xlsx"], validate=True)
        plan_book = load_workbook(BytesIO(plan_bytes), read_only=True, data_only=True)
        if "PLAN" not in plan_book.sheetnames:
            raise RuntimeError("La planificación sintética no produjo la hoja PLAN.")
        plan_book.close()

        output = json.loads(request(port, "/api/exportar?tipo=resultados", 201,
                                    {"empresa": status["empresa"], "periodo": status["periodo"],
                                     "sintesis": "REAL"}))
        file_name = Path(output["ruta"]).name
        excel = request(port, f"/api/descargar?archivo={file_name}", 200)
        result_book = load_workbook(BytesIO(excel), read_only=True, data_only=True)
        if not result_book.sheetnames:
            raise RuntimeError("El Excel exportado está vacío.")
        result_book.close()
        if Path(index).read_bytes() == Path(html_autonomo).read_bytes():
            raise RuntimeError("El HTML principal no debe sustituir al HTML autónomo.")

        preference = {"empresa": status["empresa"], "periodo": status["periodo"], "sintesis": "REAL",
                      "rol": "gerente", "ruta": "dashboard", "menu_plegado": True}
        saved = json.loads(request(port, "/api/preferencias", 200, preference))
        if saved != preference | {"version": 1}:
            raise RuntimeError("Las preferencias no se guardaron íntegramente.")
        cierre = json.loads(request(port, "/api/app/cerrar", 202, {"confirm": True}))
        if cierre.get("estado") != "cerrando":
            raise RuntimeError("El botón de cierre no confirmó el apagado local.")
        process.wait(timeout=15)
        if process.poll() is None:
            raise RuntimeError("El servicio no terminó después de confirmar el cierre.")

    before_restart = {syn: (data_dir / "resultados" / f"{status['empresa']}_{status['periodo']}_{syn}.json").read_bytes()
                      for syn in expected}
    with running(isolated_exe, directory, env, log) as (port, _process):
        status_again = wait_ready(port)
        if status_again["estado"] != "LISTO" or status_again["workspace_id"] != status["workspace_id"]:
            raise RuntimeError("El segundo inicio reemplazó o perdió el espacio guardado.")
        workspaces_again = json.loads(request(port, "/api/workspaces", 200))["workspaces"]
        if len(workspaces_again) != 2 or not any(item["id"] == plan_seed["espacio"]["id"] for item in workspaces_again):
            raise RuntimeError("El segundo inicio perdió el caso PLAN o duplicó la empresa demostrativa.")
        preferences = json.loads(request(port, "/api/preferencias", 200))
        if preferences["empresa"] != status["empresa"] or preferences["periodo"] != status["periodo"]:
            raise RuntimeError("El contexto de trabajo no se restauró al volver a abrir.")

    for synthesis in expected:
        path = data_dir / "resultados" / f"{status['empresa']}_{status['periodo']}_{synthesis}.json"
        if path.read_bytes() != before_restart[synthesis]:
            raise RuntimeError("El reinicio modificó un resultado previamente guardado.")
    print("EXE local: HIST-36, cálculo REAL/CONTABLE, 6 meses predictivos, 5 escenarios, PLAN SEM-00, exportación, cierre y reapertura PASS.", flush=True)

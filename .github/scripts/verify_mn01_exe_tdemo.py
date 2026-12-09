"""Aceptación TDEMO sobre el EXE Windows empaquetado; usa solo fixtures sintéticos."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import re
import subprocess
import tempfile
import time
from urllib.parse import urlencode, quote, urlsplit


def request(base: str, path: str, expected: int, *, payload=None, raw=None, headers=None):
    data = raw if raw is not None else (None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    request_headers = dict(headers or {})
    if payload is not None:
        request_headers.setdefault("Content-Type", "application/json")
    if raw is not None:
        request_headers.setdefault("Content-Type", "application/octet-stream")
    url = urlsplit(base)
    client = HTTPConnection(url.hostname, url.port, timeout=240)
    try:
        client.request("POST" if data is not None else "GET", path, data, request_headers)
        response = client.getresponse()
        status, body = response.status, response.read()
    finally:
        client.close()
    if status != expected:
        raise RuntimeError(f"{path}: HTTP {status}, esperado {expected}: {body[:500]!r}")
    try:
        return json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return body


def wait_ready(base: str, process: subprocess.Popen, timeout: int = 240):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"ReynaCostos.exe terminó durante el arranque (code {process.returncode}).")
        status = request(base, "/api/app/estado", 200)
        if status.get("estado") in {"LISTO", "DATOS_EXISTENTES", "DATOS_NO_PREPARADOS"}:
            return status
        if status.get("estado") == "ERROR":
            raise RuntimeError("Error de inicio: " + json.dumps(status, ensure_ascii=False))
        time.sleep(0.25)
    raise RuntimeError("El EXE no terminó de iniciar dentro del plazo.")


@contextmanager
def running(executable: Path, local_appdata: Path, run_dir: Path):
    local_appdata.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    log = local_appdata / "ReynaCostos" / "logs" / "reyna.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.unlink(missing_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "PIP_"))}
    env.update({
        "LOCALAPPDATA": str(local_appdata),
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "ALL_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "",
        "PATH": "",
    })
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process = subprocess.Popen([str(executable), "--no-browser"], cwd=run_dir, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=flags)
    try:
        deadline = time.monotonic() + 240
        port = None
        while time.monotonic() < deadline and process.poll() is None:
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            match = re.search(r"Piloto local disponible en http://127\.0\.0\.1:(\d+)", text)
            if match:
                port = int(match.group(1))
                break
            time.sleep(0.2)
        if port is None:
            detail = log.read_text(encoding="utf-8", errors="replace")[-5000:] if log.exists() else "sin reyna.log"
            raise RuntimeError("El EXE no anunció el servicio local: " + detail)
        base = f"http://127.0.0.1:{port}"
        wait_ready(base, process)
        yield base, process, log
    finally:
        if process.poll() is None:
            match = re.search(r":(\d+)$", locals().get("base", ""))
            if match:
                try:
                    request(locals()["base"], "/api/app/cerrar", 202, payload={"confirm": True})
                except Exception:
                    pass
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
                subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=15)
                process.wait(timeout=15)


def assert_result(result, synthesis: str):
    if result.get("sintesis") != synthesis or not result.get("objetos") or not result.get("actividades"):
        raise RuntimeError(f"Resultado {synthesis} incompleto.")
    if not all(row.get("ok") for row in result.get("control", [])):
        raise RuntimeError(f"Controles del resultado {synthesis} fallaron.")
    if len(result.get("relevancia", [])) < 3 or not result.get("cobertura_diagnostico") or not result.get("costeo_variable"):
        raise RuntimeError(f"El resultado {synthesis} no contiene analítica/relevancia/costeo variable.")
    deterministic = [row for row in result.get("serie", []) if row.get("tipo") == "PROYECTADO_DET"]
    stochastic = [row for row in result.get("serie", []) if row.get("tipo") == "PROYECTADO_EST"]
    months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    if [row.get("periodo") for row in deterministic] != months:
        raise RuntimeError(f"Proyección determinística {synthesis} no cubre jul-dic 2026.")
    if [row.get("periodo") for row in stochastic] != months:
        raise RuntimeError(f"Proyección estocástica {synthesis} no cubre jul-dic 2026.")
    scenarios = result.get("escenarios", [])
    if not scenarios or any(row.get("simulaciones") != 2000 or row.get("fuente_incertidumbre") != "MEDIDO" for row in scenarios):
        raise RuntimeError(f"La simulación {synthesis} no conserva las 2,000 réplicas y su fuente declarada.")
    if not result.get("sello", {}).get("huella_resultado"):
        raise RuntimeError(f"Falta huella de resultado {synthesis}.")
    return result["sello"]["huella_resultado"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--pre-dia", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("Esta aceptación requiere Windows.")
    if not args.exe.is_file() or not args.pre_dia.is_file():
        raise SystemExit("Falta el EXE o el libro sintético PRE_DIA.")

    from docx import Document

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="reyna-mn01-exe-tdemo-") as temp:
        root = Path(temp)
        local_appdata = root / "LOCALAPPDATA"
        raw = args.pre_dia.read_bytes()
        pre_sha = sha256(raw).hexdigest()
        with running(args.exe.resolve(), local_appdata, root / "cwd") as (base, process, log):
            books = request(base, "/api/libros", 200)["libros"]
            if not any(item.get("id") == "tdemo" and item.get("codigo") == "TDEMO" and item.get("datos_sinteticos") is True for item in books):
                raise RuntimeError("El EXE no ofrece el libro TDEMO sintético.")
            checked = request(base, "/api/libros/prevalidar", 200, raw=raw,
                              headers={"Content-Type": "application/octet-stream"})
            if checked.get("formato_valido") is not True or checked.get("publicado") is not False or checked.get("sha256") != pre_sha:
                raise RuntimeError("El EXE no prevalidó el PRE_DIA sintético por su SHA.")
            registered = request(base, "/api/libros", 201, raw=raw,
                                 headers={"Content-Type": "application/octet-stream",
                                          "X-Reyna-Prevalidado-SHA256": pre_sha})
            if registered.get("modo_publicacion") != "BYTES_REVISADOS":
                raise RuntimeError("El EXE no publicó los bytes revisados del PRE_DIA.")
            workspace = request(base, f"/api/libros/operar?id={quote(registered['id'])}", 201,
                                payload={"name": "TDEMO · aceptación EXE"})
            workspace_id = workspace["id"]
            company = "esp_" + workspace_id[:12]

            fingerprints = {}
            for synthesis in ("REAL", "CONTABLE"):
                query = urlencode({"empresa": company, "periodo": "2026-06", "sintesis": synthesis})
                calculated = request(base, f"/api/calcular?{query}", 200, payload={})
                fingerprints[synthesis] = assert_result(calculated, synthesis)
                cached = request(base, f"/api/resultados?{query}", 200)
                if cached.get("sello", {}).get("huella_resultado") != fingerprints[synthesis]:
                    raise RuntimeError(f"La persistencia inicial {synthesis} no conserva su sello.")

            forecast = request(base, "/api/proyeccion?" + urlencode({"empresa": company, "meses": 6}), 200)
            months = [month.get("periodo") for month in forecast.get("meses", [])]
            if months != ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]:
                raise RuntimeError("La ruta de proyección granular no devuelve jul-dic 2026.")

            generated = {}
            for kind in ("informe", "presentacion"):
                query = urlencode({"tipo": kind})
                exported = request(base, f"/api/exportar?{query}", 201,
                                   payload={"empresa": company, "periodo": "2026-06", "sintesis": "REAL"})
                path = Path(exported["ruta"])
                if not path.is_file() or path.stat().st_size == 0:
                    raise RuntimeError(f"La exportación {kind} no creó un archivo.")
                generated[kind] = path

            report = Document(generated["informe"])
            report_text = "\n".join(p.text for p in report.paragraphs)
            report_text += "\n" + "\n".join(cell.text for table in report.tables for row in table.rows for cell in row.cells)
            presentation = generated["presentacion"].read_text(encoding="utf-8", errors="replace")
            for kind, content in (("informe", report_text), ("presentacion", presentation)):
                if "TALLER DEMO REYNA SINTETICO" not in content or "2026-06" not in content:
                    raise RuntimeError(f"La exportación {kind} no conserva empresa sintética y período.")
            output_presentation = args.output_dir / "08_PRESENTACION_EJECUTIVA.html"
            shutil.copy2(generated["presentacion"], output_presentation)

            request(base, "/api/app/cerrar", 202, payload={"confirm": True})
            process.wait(timeout=20)

        with running(args.exe.resolve(), local_appdata, root / "cwd-reopen") as (base, _process, log):
            for synthesis in ("REAL", "CONTABLE"):
                query = urlencode({"empresa": company, "periodo": "2026-06", "sintesis": synthesis})
                reopened = request(base, f"/api/resultados?{query}", 200)
                if reopened.get("sello", {}).get("huella_resultado") != fingerprints[synthesis]:
                    raise RuntimeError(f"La reapertura cambió el resultado {synthesis}.")
        app_log = local_appdata / "ReynaCostos" / "logs" / "reyna.log"
        if app_log.is_file():
            shutil.copy2(app_log, args.output_dir / "reyna-tdemo.log")

    summary = {
        "status": "PASS",
        "application": "compiled Windows EXE",
        "scenario": "TDEMO synthetic, PRE_DIA SHA prevalidation, REAL/CONTABLE, six-month forecast, exports, close/reopen",
        "pre_dia_sha256": pre_sha,
        "result_fingerprints": fingerprints,
        "executive_html": str(output_presentation),
        "network_isolation": "program firewall enforced by calling workflow; invalid proxy environment also set",
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

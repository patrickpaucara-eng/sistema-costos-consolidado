"""Ejecuta AC03 autónomo desde file:// y navegador offline con TDEMO sintético."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--tdemo", type=Path, required=True)
    parser.add_argument("--period", default="2026-06")
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if not args.html.is_file() or not args.tdemo.is_file():
        raise SystemExit("Falta el HTML autónomo o el DBD sintético TDEMO.")

    from playwright.sync_api import sync_playwright

    requests, errors = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox", "--allow-file-access-from-files"])
        context = browser.new_context(offline=True)
        page = context.new_page()
        page.on("request", lambda request: requests.append(request.url))
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(args.html.resolve().as_uri(), wait_until="load", timeout=180000)
            if page.title() != "REYNA | AC03 autónomo":
                raise RuntimeError(f"Título HTML inesperado: {page.title()!r}")
            if not page.locator("#iniciar").is_visible():
                raise RuntimeError("Falta el control para iniciar el motor autónomo.")
            page.locator("#iniciar").click(timeout=30000)
            page.wait_for_function(
                "document.querySelector('#runtime').textContent.includes('Motor listo')",
                timeout=240000,
            )
            page.locator("#libro").set_input_files(str(args.tdemo.resolve()))
            page.wait_for_function(
                "document.querySelector('#empresa').textContent.includes('TDEMO')",
                timeout=240000,
            )
            options = page.locator("#periodo option").evaluate_all("nodes => nodes.map(n => n.value)")
            if args.period not in options:
                raise RuntimeError(f"TDEMO no publica el período {args.period}; disponibles: {options}")
            page.locator("#periodo").select_option(args.period)
            page.locator("#sintesis").select_option("REAL")
            page.locator("#calcular").click(timeout=30000)
            page.wait_for_function(
                "document.querySelector('#status').textContent.includes('Cálculo completado')",
                timeout=240000,
            )
            identity = page.locator("#identidad").inner_text()
            if "TDEMO" not in page.locator("#empresa").inner_text() or args.period not in identity or "REAL" not in identity or "Sello" not in identity:
                raise RuntimeError("El resultado autónomo no conserva empresa/período/síntesis/sello.")
            for name in ("#kpi-ventas", "#kpi-costo_total", "#kpi-margen_operativo"):
                if not page.locator(name).inner_text().strip():
                    raise RuntimeError(f"El indicador {name} quedó vacío.")
            external = [url for url in requests if url.lower().startswith(("http://", "https://"))]
            if external:
                raise RuntimeError("El HTML autónomo solicitó red externa: " + repr(external[:5]))
            if errors:
                raise RuntimeError("Errores del navegador: " + " | ".join(errors[:5]))
            summary = {
                "status": "PASS",
                "html": "ac03_autonomo.html via file://",
                "browser_context": "offline",
                "scenario": "TDEMO synthetic, native embedded engine, REAL calculation",
                "period": args.period,
                "identity": identity,
                "external_network_requests": len(external),
                "page_errors": len(errors),
                "captured_requests": len(requests),
            }
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(summary, ensure_ascii=False), flush=True)
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()

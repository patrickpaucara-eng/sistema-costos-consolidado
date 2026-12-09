"""Lanzador del paquete Windows, sin elevación ni consola visible."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import traceback

from reyna_local.__main__ import main as serve


def _user_data_root():
    # LOCALAPPDATA existe en Windows estándar; el fallback conserva el alcance
    # en la cuenta del usuario y nunca escribe en Program Files ni en la raíz.
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        home = Path.home()
        base = str(home / "AppData" / "Local")
    return Path(base).expanduser().resolve() / "ReynaCostos"


def _log_file(root):
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "reyna.log"
    try:
        if path.is_file() and path.stat().st_size > 3 * 1024 * 1024:
            backup = logs / "reyna.log.1"
            backup.unlink(missing_ok=True)
            path.replace(backup)
    except OSError:
        pass
    return path


def _attach_logs(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    out = path.open("a", encoding="utf-8", buffering=1)
    err = path.open("a", encoding="utf-8", buffering=1)
    sys.stdout = out
    sys.stderr = err
    os.environ["REYNA_LOG_FILE"] = str(path)
    print("\n" + "=" * 72)
    print("REYNA start", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    frozen = bool(getattr(sys, "frozen", False))
    print(f"frozen={frozen} python_included={frozen}")
    return out, err


def _show_launch_error(log_path):
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None,
            "REYNA no pudo abrir el aplicativo. Tus datos locales se conservaron. "
            f"Puedes revisar el registro en:\n{log_path}",
            "REYNA · Inicio",
            0x10,
        )
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="Abre REYNA en el navegador predeterminado.")
    parser.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--self-test-b", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    if getattr(sys, "frozen", False):
        root = Path(sys._MEIPASS)
        sys.path.insert(0, str(root / "src"))
        os.environ.setdefault("REYNA_FUENTE", str(root / "fuente"))
        # PuLP usa el CBC incluido en el paquete, sin depender de PATH ni de
        # otra instalación en el equipo del propietario.
        import pulp
        bundled_cbc = root / "reyna_solver" / "cbc.exe"
        if not bundled_cbc.is_file():
            raise RuntimeError(f"CBC no empaquetado: {bundled_cbc}")
        pulp.PULP_CBC_CMD.pulp_cbc_path = str(bundled_cbc)
        if not pulp.PULP_CBC_CMD(msg=False).available():
            raise RuntimeError(f"CBC empaquetado no ejecutable: {bundled_cbc}")
        from reyna_local import codigo_fuente
        codigo_fuente.ROOT = root
        try:
            from reyna_local import calculo_local
            calculo_local.RAIZ = root
        except ImportError:
            pass

    user_root = _user_data_root()
    log_path = _log_file(user_root)
    _attach_logs(log_path)
    data_dir = user_root / "datos"
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"Carpeta de datos: {data_dir}")
    print(f"Carpeta de registro: {log_path}")

    if args.self_test_b:
        from smoke_b import verificar_b
        verificar_b(root, user_root / "qa_b")
        return 0

    options = ["--data-dir", str(data_dir), "--port", "0"]
    if not args.no_browser:
        options.append("--open-browser")
    result = serve(options)
    if result:
        print(f"REYNA terminó con código {result}.")
        if not args.no_browser:
            _show_launch_error(log_path)
    return result


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        user_root = _user_data_root()
        log_path = _log_file(user_root)
        _attach_logs(log_path)
        traceback.print_exc()
        _show_launch_error(log_path)
        raise SystemExit(1)

"""Compila el ZIP portable en Windows x64 con CPython 3.12.10.

Ejecuta python tools/windows/build.py desde la raíz del repositorio.
"""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import venv
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from smoke import verify


TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
SOURCE = ROOT / "src" / "reyna_local"
INDEX = SOURCE / "web" / "index.html"
HTML_AUTONOMO = SOURCE / "web" / "ac03_autonomo.html"
DESTINATION = ROOT / "dist" / "ReynaCostos-Windows-x64.zip"
PYTHON_VERSION = (3, 12, 10)
SOURCE_DATE_EPOCH = "1735689600"
ZIP_TIMESTAMP = (2025, 1, 1, 0, 0, 0)


def build_environment(work):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("PYTHON", "PIP_"))}
    env.update({
        "PIP_CONFIG_FILE": os.devnull,
        "PYINSTALLER_CONFIG_DIR": str(work / "cache"),
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH,
    })
    return env


def build(work):
    source = work / "source"
    source.mkdir()
    shutil.copy2(ROOT / "pyproject.toml", source)
    shutil.copytree(SOURCE, source / "src" / "reyna_local",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    shutil.copytree(ROOT / "src" / "planeamiento", source / "src" / "planeamiento",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    shutil.copy2(TOOLS / "smoke_b.py", work)
    launcher = Path(shutil.copy2(TOOLS / "reyna_windows.py", work))

    environment = work / "venv"
    venv.EnvBuilder(with_pip=True).create(environment)
    python = environment / "Scripts" / "python.exe"
    env = build_environment(work)
    subprocess.run([
        python, "-m", "pip", "install", "--index-url", "https://pypi.org/simple",
        "--disable-pip-version-check", "--no-cache-dir", "--only-binary=:all:", "--no-deps",
        "--force-reinstall", "--require-hashes", "-r", TOOLS / "requirements-build.txt",
    ], cwd=work, env=env, check=True)
    subprocess.run([
        python, "-m", "pip", "install", "--no-index", "--no-build-isolation", "--no-deps", source,
    ], cwd=work, env=env, check=True)
    subprocess.run([python, "-m", "pip", "check"], cwd=work, env=env, check=True)

    output = work / "bin"
    assets = []
    for name in ("src", "casos", "fuente", "datos", "tools"):
        assets.extend(["--add-data", f"{ROOT / name}{os.pathsep}{name}"])
    for name in ("metodos", "casos"):
        assets.extend(["--add-data", f"{ROOT / "src" / name}{os.pathsep}{name}"])
    for rel in ("docs/planeamiento/fuentes/contrato_A", "docs/planeamiento/plantillas/vistas_B.html",
                "tests/datos/c39/fixture_B.json"):
        p = ROOT / rel
        if not p.exists():
            raise FileNotFoundError(p)
        assets.extend(["--add-data", f"{p}{os.pathsep}{rel if p.is_dir() else Path(rel).parent}"])
    cbc = Path(subprocess.check_output([python, "-c", "import pulp; print(pulp.PULP_CBC_CMD().path)"],
                                         cwd=work, env=env, text=True).strip())
    if not cbc.is_file() or cbc.name.lower() != "cbc.exe":
        raise RuntimeError("CBC Windows x64 no localizado")
    # Preserve the installed PuLP package layout and provide a dedicated,
    # unambiguous runtime location (no reliance on PATH or platform detection).
    pulp_root = Path(subprocess.check_output(
        [python, "-c", "import pulp; print(pulp.__file__)"],
        cwd=work, env=env, text=True).strip()).parent
    relative = cbc.relative_to(pulp_root).parent
    print(f"CBC installed: {cbc}; relative: {relative}", flush=True)
    for p in [cbc, *cbc.parent.glob("*.dll")]:
        for dest in (Path("pulp") / relative, Path("reyna_solver")):
            assets.extend(["--add-binary", f"{p}{os.pathsep}{dest.as_posix()}"])
    probe = os.environ.get("REYNA_NUMERIC_PROBE")
    if probe:
        probe_env = dict(env, PYTHONPATH=str(ROOT / "src"), PYTHONUTF8="1",
                         OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
        print("BEGIN LOCKED NUMERIC PROBE", flush=True)
        result = subprocess.run([python, probe], cwd=ROOT, env=probe_env, check=False)
        print(f"END LOCKED NUMERIC PROBE rc={result.returncode}", flush=True)
    # NumPy >=2.3 requiere este import dinámico; conservar versiones y hashes.
    hidden = ["--collect-submodules", "planeamiento", "--collect-submodules", "pulp",
              "--hidden-import", "numpy._core._exceptions",
              "--hidden-import", "scipy._cyutility",
              "--collect-submodules", "scipy._lib"]
    for module in ("reyna_local.resultados", "reyna_local.analisis", "puerto_lectura", "integra_env", "rutas", "metodos.reparto_etapas", "reyna_local.calculo_local", "reyna_local.flujo", "reyna_local.libro_dbd", "reyna_local.raiz", "defusedxml"):
        # C04 añade calculo_local; se incorpora al integrar esa orden.
        if module == "reyna_local.calculo_local" and not (SOURCE / "calculo_local.py").exists():
            continue
        hidden.extend(["--hidden-import", module])
    subprocess.run([
        python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--noconsole", "--noupx",
        "--manifest", TOOLS / "reyna.manifest",
        "--name", "ReynaCostos", "--collect-data", "reyna_local", "--paths", ROOT / "src", *assets, *hidden, "--distpath", output,
        "--workpath", work / "pyinstaller", "--specpath", work, launcher,
    ], cwd=work, env=env, check=True)
    return output / "ReynaCostos.exe"


def bundle(destination, files):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as staging:
        archive_path = Path(staging) / destination.name
        with ZipFile(archive_path, "w") as archive:
            sums = []
            for path in files:
                data = path.read_bytes()
                sums.append(f"{sha256(data).hexdigest()}  {path.name}\n")
                archive.writestr(ZipInfo(path.name, ZIP_TIMESTAMP), data, ZIP_DEFLATED)
            archive.writestr(ZipInfo("SHA256SUMS.txt", ZIP_TIMESTAMP), "".join(sums), ZIP_DEFLATED)
        archive_path.replace(destination)


def main():
    if (sys.implementation.name != "cpython" or sys.version_info[:3] != PYTHON_VERSION
            or sysconfig.get_platform() != "win-amd64"):
        raise SystemExit("Ejecuta este script en Windows x64 con CPython 3.12.10 de 64 bits.")
    with TemporaryDirectory(prefix="reyna-windows-") as temp:
        work = Path(temp)
        executable = build(work)
        verify(executable, ROOT / "tests" / "fixtures" / "ola1" / "Sistema_Costos.xlsx",
               INDEX, HTML_AUTONOMO, work / "prueba aislada")
        bundle(DESTINATION, [executable, INDEX, HTML_AUTONOMO, TOOLS / "INICIO.txt"])
    print(f"Paquete listo en {DESTINATION}")


if __name__ == "__main__":
    main()

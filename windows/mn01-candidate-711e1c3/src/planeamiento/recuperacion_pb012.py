"""PB01.2: coherent backup and recovery in an isolated inspection root.

Not an HTTP action or authorization. Never mount the recovered root as live
data until the host owner has approved reactivation and reconciled sources.
"""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_STORED
from .persistencia import bloqueo_snapshot
from .puente import PuenteB

LIMIT = 64 * 1024 * 1024
SCHEMA = "REYNA_PB012_BACKUP_v1"
NAMES = ("libro.xlsx", "PRES.xlsx", "REAL.json")


def _hash(data):
    return sha256(data).hexdigest()


def _json(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode()


def _identity(space, period):
    if not isinstance(space, str) or not re.fullmatch(r"[0-9a-f]{32}", space):
        raise ValueError("Espacio invalido")
    if not isinstance(period, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", period):
        raise ValueError("Periodo invalido")


def _paths(root, space, period):
    _identity(space, period)
    alias = "esp_" + space[:12]
    return (root / space / "libro.xlsx",
            root / "planeamiento" / (space + "_PRES.xlsx"),
            root / "resultados" / (alias + "_" + period + "_REAL.json"))


def _read(path):
    if not path.is_file() or path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("Falta archivo regular del conjunto")
    if path.stat().st_size > LIMIT:
        raise ValueError("Archivo excede limite")
    return path.read_bytes()


def _inspect(root, space, period):
    # Existing consumers, not a parallel receipt ledger or snapshot parser.
    from reyna_local.store import Store
    from reyna_local.receipt_audit import audit_receipts
    from planeamiento.enlace_pres import FuenteA
    book, pres, real = _paths(root, space, period)
    for p in (book, pres, real):
        _read(p)
    info = Store(root).get(space)
    audit = audit_receipts(book)
    if not audit["valid"] or audit["workbook_version"] != info["version"]:
        raise ValueError("Recibos o version invalidos")
    source = FuenteA(book, real.read_bytes(), ambito=space)
    s = PuenteB(pres, ambito=space)._abrir().estado()
    f = s["modelo"]["fuente_c39"]
    if (source.periodo != period or info["company_code"] != source.empresa
            or f["empresa"] != source.empresa or f["moneda"] != source.moneda
            or f["sha256_archivo"] != _hash(source.contenido)
            or f["modo_prueba"] is not False):
        raise ValueError("Libro, REAL y PRES no corresponden")
    source.comprobar_corte(f["corte"])
    if f["corte"][:7] != period:
        raise ValueError("Corte distinto del periodo")
    return dict(space=space, period=period, company=source.empresa,
                currency=source.moneda, version=info["version"],
                receipts=audit["receipt_count"], revision=s["revision"],
                publication=f["huella_publicacion"], version_a=s["version_a"],
                engine=info["engine_sha256"])


def _write_set(root, space, period, files):
    for p, data in zip(_paths(root, space, period), files):
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("xb") as fd:
            fd.write(data)
            fd.flush()
            os.fsync(fd.fileno())


def _pack(meta, files):
    entries = dict(zip(NAMES, files))
    manifest = dict(schema=SCHEMA, scope="CUARENTENA_NO_AUTORIZA_OPERACION",
                    identity=meta, files={n: _hash(v) for n, v in entries.items()})
    entries["manifest.json"] = _json(manifest)
    out = BytesIO()
    with ZipFile(out, "w", ZIP_STORED) as z:
        for n, v in sorted(entries.items()):
            z.writestr(ZipInfo(n, (1980, 1, 1, 0, 0, 0)), v)
    return out.getvalue()


def capturar(root, space, period, *, version, revision):
    from reyna_local.store import writer_lock
    from reyna_local import calculo_local, plan_local
    root = Path(root).absolute()
    book, pres, real = _paths(root, space, period)
    for p in (book, pres, real):
        _read(p)
    # Host lock order, then cross-process writers. Open consumer on copied
    # snapshot outside these locks to avoid reentering the snapshot lock.
    with plan_local._LOCK, calculo_local._lock, writer_lock(book.parent), bloqueo_snapshot(pres):
        files = tuple(_read(p) for p in (book, pres, real))
    with tempfile.TemporaryDirectory(prefix="pb012-capture-") as tmp:
        stage = Path(tmp)
        _write_set(stage, space, period, files)
        meta = _inspect(stage, space, period)
    if meta["version"] != version or meta["revision"] != revision:
        raise ValueError("Version/revision distinta del punto autorizado")
    return _pack(meta, files)


def recuperar_aislado(raw, destination, *, sha256_esperado, space, period, company):
    """Copy a validated backup to a NEW quarantine root; no overwrite/re-ID.
    The expected hash and identity must come from the trusted local operator,
    not from the uploaded archive. No PLAN authority is restored.
    """
    _identity(space, period)
    if not isinstance(raw, bytes) or len(raw) > 3 * LIMIT + 65536 or _hash(raw) != sha256_esperado:
        raise ValueError("Hash externo del respaldo no coincide")
    with ZipFile(BytesIO(raw)) as z:
        infos = z.infolist()
        if len(infos) != 4 or {i.filename for i in infos} != set(NAMES) | {"manifest.json"}:
            raise ValueError("Miembros de respaldo invalidos")
        if any(i.file_size > LIMIT or i.compress_type != ZIP_STORED for i in infos):
            raise ValueError("Tamano o compresion no permitidos")
        m = json.loads(z.read("manifest.json"))
        files = tuple(z.read(n) for n in NAMES)
    if m.get("schema") != SCHEMA or m.get("scope") != "CUARENTENA_NO_AUTORIZA_OPERACION":
        raise ValueError("Esquema/alcance invalido")
    meta = m["identity"]
    if (meta.get("space"), meta.get("period"), meta.get("company")) != (space, period, company):
        raise ValueError("Identidad de respaldo incompatible")
    if m.get("files") != {n: _hash(v) for n, v in zip(NAMES, files)}:
        raise ValueError("Hash interno invalido")
    dest = Path(destination).absolute()
    if not dest.parent.is_dir() or any(p.is_symlink() for p in dest.parents):
        raise ValueError("Raiz de cuarentena invalida")
    # Private root, serialized cooperating writers. Destination must not exist.
    with bloqueo_snapshot(dest):
        if dest.exists() or dest.is_symlink():
            raise ValueError("Destino ya existe")
        with tempfile.TemporaryDirectory(prefix=".pb012-", dir=dest.parent) as tmp:
            stage = Path(tmp) / "recovery"
            _write_set(stage, space, period, files)
            observed = _inspect(stage, space, period)
            if observed != meta:
                raise ValueError("Metadatos del respaldo no concilian")
            (stage / "CUARENTENA.json").write_bytes(_json(m))
            os.rename(stage, dest)
    return observed

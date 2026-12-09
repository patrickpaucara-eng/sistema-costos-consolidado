"""A04: frontera local consultiva del consumidor DT17.4; sin autoridad comercial.
La selección HTTP solo contiene una clave. Registro y pin pertenecen al operador.
"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import os
import re
from . import riesgo_ot_local as R
from .calculo_local import verificar_sello

CAMPO = "expediente_riesgo_ot"
ENV_REGISTRO = "REYNA_RIESGO_OT_REGISTRO"
ENV_PIN = "REYNA_RIESGO_OT_REGISTRO_SHA256"
SCHEMA = "REYNA_RIESGO_OT_REGISTRO_v1"
KEY = re.compile(r"[A-Za-z0-9_-]{1,80}")
FIELDS = {"empresa", "solicitud_sha256", "producto", "regimen", "version_publicacion",
          "cutoff", "fuente", "sha256_fuente", "responsable"}

def separar(body):
    """No permitir que el cliente suministre leyes, pins o autoridad."""
    R.require(isinstance(body, dict), "Solicitud inválida")
    forbidden = {"riesgo_ot_servidor", "ley_riesgo_ot", "sha256_fuente",
                 "fuente_riesgo_ot", "autoridad_comercial", "presentacion_riesgo_ot",
                 "escenario_conjunto_ot", "intervalo_validado", "descomposicion_fisica",
                 "universo_nominal_v2", "universo_a04"}
    R.require(not forbidden.intersection(body), "Fuente de riesgo exclusiva del servidor")
    data = dict(body)
    key = data.pop(CAMPO, None)
    if key is not None:
        R.require(isinstance(key, str) and KEY.fullmatch(key), "Expediente de riesgo inválido")
    return data, key, R.fingerprint(data)

def _registro():
    name, pin = os.environ.get(ENV_REGISTRO), os.environ.get(ENV_PIN)
    R.require(bool(name) and bool(pin), "Registro de riesgo local no configurado")
    path = Path(name)
    R.require(path.is_absolute() and path.is_file(), "Registro de riesgo local no disponible")
    pin = R._pin(pin)
    raw = R._read_bounded(path)
    R.require(sha256(raw).hexdigest() == pin, "Pin de registro de riesgo no coincide")
    reg = R._parse(raw)
    R.require(isinstance(reg, dict) and set(reg) == {"schema", "expedientes"}
              and reg["schema"] == SCHEMA and isinstance(reg["expedientes"], dict),
              "Registro de riesgo incompatible")
    return reg["expedientes"], path.resolve().parent

def _config(key, digest, empresa_slug, result, published):
    reg, root = _registro()
    entry = reg.get(key)
    R.require(isinstance(entry, dict) and set(entry) == FIELDS, "Expediente de riesgo no disponible")
    R.require(entry["empresa"] == empresa_slug and entry["solicitud_sha256"] == digest,
              "Expediente ajeno o solicitud modificada")
    R.require(isinstance(entry["responsable"], str) and bool(entry["responsable"].strip()),
              "Responsable funcional local ausente")
    name = entry["fuente"]
    R.require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,120}\.json", name),
              "Nombre de fuente local inválido")
    path = root / name
    R.require(not path.is_symlink() and path.resolve().parent == root, "Fuente fuera del registro local")
    R.require(entry["version_publicacion"] == sha256(Path(published).read_bytes()).hexdigest(),
              "Versión de publicación no coincide")
    cfg = {k:entry[k] for k in ("producto","regimen","version_publicacion","cutoff","sha256_fuente")}
    cfg.update(solicitud=key, publicacion=published, fuente=path)
    return cfg

def normalizar(quote):
    """Usar la traza de la misma cotización; jamás inferir cantidades por importes."""
    out = deepcopy(quote)
    if "periodo_base" not in out and isinstance(out.get("traza_costo"), dict):
        base = out["traza_costo"].get("periodo_base")
        if base is not None:
            out["periodo_base"] = base
    return out

def consumir(root, libro, result, published, empresa_slug, quote, body, key, digest):
    if key is None:
        return quote
    q = normalizar(quote)
    try:
        R.require(Path(published).resolve().parent == (Path(root)/"resultados").resolve(),
                  "Recalcule REAL local para vincular el riesgo")
        R.require(verificar_sello(root, result)["estado"] == "VIGENTE", "REAL no vigente o alterado")
        cfg = _config(key, digest, empresa_slug, result, published)
        base = result["periodo_actual"]
        target = q.get("periodo_objetivo") or body.get("periodo")
        target = target if target and target != base else None
        meses = q.get("meses_proyectados") or body.get("meses") or (1 if target else 0)
        from . import riesgo_mixto_qt as mixto
        R.require(type(meses) is int and (meses > 0 or (meses==0 and target is None and mixto.es_mixto(q))), "Período de riesgo no compatible")
        R.require(q.get("producto") in (None, cfg["producto"]), "Producto incompatible")
        out = R.aplicar_desde_servidor(q, libro, result["empresa"]["codigo"], result,
                                      meses, target, cfg)
        out["expediente_riesgo_ot"] = key
        return out
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError) as exc:
        reason = "Fuente de riesgo local no disponible" if isinstance(exc,OSError) else str(exc)
        out = R.presentar(q, {}, None, reason=reason)
        out["expediente_riesgo_ot"] = key
        return out

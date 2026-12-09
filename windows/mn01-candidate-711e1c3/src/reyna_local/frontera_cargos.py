"""DT13.3: frontera propuesta, sin API ni autoridad empresarial real."""
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from .cargos_standalone import conciliar

SCOPE = ("empresa", "periodo", "moneda", "version", "ot")
REQUEST = {"expediente", *SCOPE}
ENVELOPE = {"expediente", "emisor", "revision", "desde", "hasta",
            "alcance", "desglose", "ocurrencias", "fuente", "modo"}

class Rechazo(ValueError):
    pass

def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")

def digest(record):
    return hashlib.sha256(canonical(record)).hexdigest()

def instant(s):
    if not isinstance(s, str):
        raise Rechazo("vigencia ausente")
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        raise Rechazo("vigencia invalida") from None
    if d.tzinfo is None or d.utcoffset() is None:
        raise Rechazo("vigencia sin zona")
    return d.astimezone(timezone.utc)

def nonempty(x):
    return isinstance(x, str) and bool(x.strip()) and x == x.strip()

def cotizar_standalone(request, *, principal, now, provider, policy):
    """principal/now/provider/policy son del servidor, nunca del body.
    provider(expediente) recupera documento; policy(principal, expediente)
    retorna pin independiente (emisor, revision, sha256, alcance) o None.
    No se admite combinar con la ruta ABC/incremental.
    """
    if not isinstance(request, dict) or set(request) != REQUEST:
        raise Rechazo("solo referencia y alcance; no cargos del cliente")
    if not all(nonempty(request[k]) for k in REQUEST):
        raise Rechazo("identidad incompleta")
    if not nonempty(principal) or provider is None or policy is None:
        raise Rechazo("proveedor o autoridad no disponible")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise Rechazo("reloj servidor invalido")
    scope = {k: request[k] for k in SCOPE}
    key = request["expediente"]
    pin = policy(principal, key)
    if not isinstance(pin, dict) or set(pin) != {"emisor","revision","sha256","alcance"}:
        raise Rechazo("autoridad no acreditada")
    if pin["alcance"] != scope or not all(nonempty(pin[k]) for k in ("emisor","revision","sha256")):
        raise Rechazo("alcance no autorizado")
    if not re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]):
        raise Rechazo("pin invalido")
    record = provider(key)
    if not isinstance(record, dict) or set(record) != ENVELOPE:
        raise Rechazo("expediente no disponible o incompleto")
    # Snapshot de bytes: toda validacion y el calculo usan la misma version.
    try:
        raw = canonical(record)
    except (TypeError, ValueError) as e:
        raise Rechazo("expediente no serializable") from None
    actual = hashlib.sha256(raw).hexdigest()
    if not hmac.compare_digest(actual, pin["sha256"]):
        raise Rechazo("huella no acreditada")
    record = json.loads(raw)
    if (record["expediente"] != key or record["alcance"] != scope
            or record["emisor"] != pin["emisor"] or record["revision"] != pin["revision"]):
        raise Rechazo("identidad/revision incompatible")
    if record["modo"] != "SOLO_CARGOS_INCLUIDOS" or not nonempty(record["fuente"]):
        raise Rechazo("modo o fuente no acreditados")
    if not instant(record["desde"]) <= now.astimezone(timezone.utc) < instant(record["hasta"]):
        raise Rechazo("expediente fuera de vigencia")
    d = record["desglose"]
    if not isinstance(d, dict) or any(d.get(k) != scope[k] for k in SCOPE):
        raise Rechazo("alcance del desglose incompatible")
    if set(d) - {*SCOPE,"modo","cotizaciones","grupos","adicionales"}:
        raise Rechazo("desglose contiene campos ajenos")
    if d.get("adicionales", []) != []:
        raise Rechazo("no combinar cargos incluidos e incrementales")
    quotes = d.get("cotizaciones")
    if not isinstance(quotes, list) or not quotes:
        raise Rechazo("cotizaciones ausentes")
    for c in quotes:
        if not isinstance(c, dict) or not all(nonempty(c.get(k)) for k in ("id","fuente_base")):
            raise Rechazo("identidad de cotizacion/fuente invalida")
        if not isinstance(c.get("cargos"), list):
            raise Rechazo("cargos ausentes")
        for line in c["cargos"]:
            if not isinstance(line, dict) or not all(nonempty(line.get(k)) for k in ("id","grupo","fuente","tipo","operacion","clase")):
                raise Rechazo("identidad de cargo/fuente invalida")
    grupos = d.get("grupos")
    ocurr = record["ocurrencias"]
    if not isinstance(grupos, list) or not isinstance(ocurr, list):
        raise Rechazo("ocurrencias/grupos ausentes")
    index, seen = {}, set()
    for row in ocurr:
        if not isinstance(row, dict) or set(row) != {
            "grupo","id_fisico","fuente","tipo","operacion","clase","miembros"
        }:
            raise Rechazo("ocurrencia incompleta")
        if not all(nonempty(row[k]) for k in ("grupo","id_fisico","fuente","tipo","operacion","clase")):
            raise Rechazo("ocurrencia sin evidencia")
        if row["grupo"] in index or row["id_fisico"] in seen:
            raise Rechazo("ocurrencia fisica duplicada")
        index[row["grupo"]] = row
        seen.add(row["id_fisico"])
    if any(not isinstance(g, dict) or not nonempty(g.get("id")) for g in grupos):
        raise Rechazo("grupo invalido")
    if set(index) != {g["id"] for g in grupos} or len(index) != len(grupos):
        raise Rechazo("ocurrencias no concilian grupos")
    for g in grupos:
        o = index[g["id"]]
        if (g.get("fuente_compatibilidad") != o["fuente"]
                or any(g.get(k) != o[k] for k in ("tipo","operacion","clase","miembros"))):
            raise Rechazo("grupo no coincide con ocurrencia acreditada")
        # El booleano del documento no concede autoridad; la politica y el pin si.
        # Normalizar exclusivamente despues de autenticar el expediente completo.
        if g.get("autorizado") is False:
            raise Rechazo("grupo denegado por fuente")
        g["autorizado"] = True
    try:
        result = conciliar(d)
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        raise Rechazo("desglose rechazado: " + str(e)) from None
    return {**result, "estado":"PRELIMINAR_FUENTE_COTEJADA", "autorizable":False,
            "certifica_entrega":False, "modo":"SOLO_CARGOS_INCLUIDOS",
            "traza":{"expediente":key,"emisor":record["emisor"],"revision":record["revision"],
                     "sha256":actual,"alcance":scope,"fuente":record["fuente"],
                     "desde":record["desde"],"hasta":record["hasta"],
                     "ocurrencias":ocurr,"principal":principal}}

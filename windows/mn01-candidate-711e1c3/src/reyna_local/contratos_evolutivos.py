"""Frontera versionada para resultados T12–T17.

Este módulo valida y enruta sobres; no calcula, no escribe el XLSX y no crea
almacenamiento paralelo. Los hechos T14 solo se publican mediante una
transacción DBD autorizada por el servicio receptor.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re


SCHEMA = "REYNA_EVOLUTIVO_v1"
CAPACIDADES = ("T12", "T13", "T14", "T15", "T16", "T17")
CONSUMIDORES = ("T02", "T03", "T04", "T11")
CONSUMIBLES = {capacidad: CONSUMIDORES for capacidad in CAPACIDADES}
CLASES = {
    "T12": {"PROYECCION", "ESCENARIO"},
    "T13": {"DERIVADO"},
    "T14": {"HECHO"},
    "T15": {"DERIVADO"},
    "T16": {"PROYECCION"},
    "T17": {"ESCENARIO"},
}
ESTADOS = {"DISPONIBLE", "PARCIAL", "ABSTENCION", "NO_ESTIMABLE"}
FUENTES_AUTORIDAD = {"DBD", "MCD", "EXTERNA", "OPERADOR", "MODELO"}
MODOS_ESCRITURA = {"NINGUNA", "TRANSACCION_DBD"}
REDONDEOS = {
    "ROUND_CEILING", "ROUND_DOWN", "ROUND_FLOOR", "ROUND_HALF_DOWN",
    "ROUND_HALF_EVEN", "ROUND_HALF_UP", "ROUND_UP", "ROUND_05UP",
}
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
GIT_SHA = re.compile(r"[0-9a-f]{40}\Z")
CODIGO_MONEDA = re.compile(r"[A-Z]{3}\Z")
DECIMAL_TEXTO = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
NIIF18 = {"OPERACION", "INVERSION", "FINANCIACION", "IMPUESTOS", "OPERACIONES_DISCONTINUADAS"}

IDENTIDAD = ("workspace_id", "workbook_sha256", "company_code", "dbd_scope_sha256", "mcd_sha256")
LINEAJE = ("candidate_commit", "candidate_tree", "producer", "producer_version", "producer_sha256", "run_id", "sources")
PERIODO = ("as_of", "from", "through", "generated_at", "valid_until")
AUTORIDAD = ("source_owner", "writeback", "record_id", "approval_ref")
CAMPOS_PAYLOAD = {
    "T12": ("economic_impact", "cash_impact", "assumptions", "sensitivity", "limitations"),
    "T13": ("physical_path", "monetary_path", "reconciliation", "double_count_controls"),
    "T14": ("event_id", "event_type", "economic_identity", "observed_at", "measurements", "source"),
    "T15": ("integral_cost", "niif18_statement", "inventory_bridge", "reconciliation"),
    "T16": ("forecasts", "causal_inductors", "regime", "nonlinear_terms", "uncertainty"),
    "T17": ("joint_simulation", "dependence_model", "seed", "joint_quantiles", "reproducibility"),
}


def _huella_json(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def huella(sobre):
    """Huella del sobre, calculada sin su propio campo sha256."""
    return _huella_json({k: v for k, v in sobre.items() if k != "sha256"})


def _fecha(value):
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _instante(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def _sha(value, pattern=SHA256):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def _sin_flotantes(value, path="$payload"):
    errors = []
    if isinstance(value, float):
        errors.append(f"{path}: no usar float; serializar decimales como texto")
    elif isinstance(value, dict):
        for key, child in value.items():
            errors.extend(_sin_flotantes(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(_sin_flotantes(child, f"{path}[{index}]"))
    return errors


def _validar_unidades(sobre):
    errors = []
    contexto = sobre.get("numeric_context")
    if not isinstance(contexto, dict):
        return ["numeric_context: debe ser un objeto"]
    currencies = contexto.get("currencies")
    units = contexto.get("quantity_units")
    if not isinstance(currencies, list) or not isinstance(units, list):
        return ["numeric_context: currencies y quantity_units deben ser listas"]
    for i, currency in enumerate(currencies):
        if not isinstance(currency, dict):
            errors.append(f"numeric_context.currencies[{i}]: objeto inválido")
            continue
        code = currency.get("code")
        calc = currency.get("calculation_scale")
        posting = currency.get("posting_scale")
        rounding = currency.get("rounding")
        if not isinstance(code, str) or not CODIGO_MONEDA.fullmatch(code):
            errors.append(f"numeric_context.currencies[{i}].code: use código ISO 4217 en mayúsculas")
        if type(calc) is not int or not 0 <= calc <= 12:
            errors.append(f"numeric_context.currencies[{i}].calculation_scale: escala 0–12 requerida")
        if type(posting) is not int or not 0 <= posting <= 12:
            errors.append(f"numeric_context.currencies[{i}].posting_scale: escala 0–12 requerida")
        if type(calc) is int and type(posting) is int and posting > calc:
            errors.append(f"numeric_context.currencies[{i}]: escala de asiento excede precisión de cálculo")
        if rounding not in REDONDEOS:
            errors.append(f"numeric_context.currencies[{i}].rounding: modo Decimal requerido")
    for i, unit in enumerate(units):
        if not isinstance(unit, dict) or not isinstance(unit.get("code"), str) or not unit["code"].strip():
            errors.append(f"numeric_context.quantity_units[{i}]: código de unidad DBD requerido")
        elif type(unit.get("scale")) is not int or not 0 <= unit["scale"] <= 12:
            errors.append(f"numeric_context.quantity_units[{i}].scale: escala 0–12 requerida")
    return errors


def _validar_medidas(value, currency_by_code, unit_by_code, path="$payload"):
    errors = []
    if isinstance(value, dict):
        if "currency" in value:
            code = value.get("currency")
            raw = value.get("value")
            context = currency_by_code.get(code)
            if not isinstance(code, str) or not CODIGO_MONEDA.fullmatch(code) or context is None:
                errors.append(f"{path}.currency: moneda no declarada en numeric_context")
            if not isinstance(raw, str) or not DECIMAL_TEXTO.fullmatch(raw):
                errors.append(f"{path}.value: monto decimal debe ser texto")
            else:
                try:
                    decimal = Decimal(raw)
                    if not decimal.is_finite():
                        errors.append(f"{path}.value: monto no finito")
                    elif context is not None and type(context.get("calculation_scale")) is int and max(0, -decimal.as_tuple().exponent) > context["calculation_scale"]:
                        errors.append(f"{path}.value: excede calculation_scale")
                except InvalidOperation:
                    errors.append(f"{path}.value: monto decimal inválido")
            if context is not None:
                for key in ("calculation_scale", "posting_scale", "rounding"):
                    if value.get(key) != context[key]:
                        errors.append(f"{path}.{key}: no coincide con numeric_context")
            source_currency = value.get("source_currency")
            if source_currency is not None and source_currency != code:
                fx = value.get("fx")
                if not isinstance(fx, dict) or not DECIMAL_TEXTO.fullmatch(str(fx.get("rate", ""))) or not _fecha(fx.get("date")) or not _sha(fx.get("source_sha256")):
                    errors.append(f"{path}.fx: conversión requiere tasa decimal, fecha y fuente con SHA-256")
        if "unit" in value and "value" in value:
            unit = value.get("unit")
            raw = value.get("value")
            if unit not in unit_by_code:
                errors.append(f"{path}.unit: unidad no declarada en numeric_context")
            if not isinstance(raw, str) or not DECIMAL_TEXTO.fullmatch(raw):
                errors.append(f"{path}.value: cantidad decimal debe ser texto")
            elif unit in unit_by_code and type(unit_by_code[unit]) is int and max(0, -Decimal(raw).as_tuple().exponent) > unit_by_code[unit]:
                errors.append(f"{path}.value: excede escala de la unidad")
        for key, child in value.items():
            errors.extend(_validar_medidas(child, currency_by_code, unit_by_code, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(_validar_medidas(child, currency_by_code, unit_by_code, f"{path}[{index}]"))
    return errors


def validar(sobre, *, identidad_esperada=None, consumidor=None):
    """Valida estructura, identidad y permiso de consumo; no certifica el cálculo."""
    if not isinstance(sobre, dict):
        return ["sobre: debe ser un objeto"]
    errors = []
    if sobre.get("schema") != SCHEMA:
        errors.append("schema: versión incompatible")
    capability = sobre.get("capability")
    if capability not in CAPACIDADES:
        errors.append("capability: debe ser T12–T17")
        return errors
    if consumidor is not None and consumidor not in CONSUMIBLES[capability]:
        errors.append(f"consumer: {consumidor} no está habilitado para {capability}")
    if sobre.get("kind") not in CLASES[capability]:
        errors.append(f"kind: clase incompatible con {capability}")
    if sobre.get("status") not in ESTADOS:
        errors.append("status: estado inválido")

    identity = sobre.get("identity")
    if not isinstance(identity, dict):
        errors.append("identity: objeto requerido")
    else:
        for key in IDENTIDAD:
            if not isinstance(identity.get(key), str) or not identity[key].strip():
                errors.append(f"identity.{key}: requerido")
        for key in ("workbook_sha256", "dbd_scope_sha256", "mcd_sha256"):
            if key in identity and not _sha(identity[key]):
                errors.append(f"identity.{key}: SHA-256 inválido")
        if identidad_esperada is not None and identity != identidad_esperada:
            errors.append("identity: espacio, libro, empresa o contrato DBD/MCD distinto")

    period = sobre.get("period")
    if not isinstance(period, dict):
        errors.append("period: objeto requerido")
    else:
        for key in PERIODO:
            if key not in period:
                errors.append(f"period.{key}: requerido (usar null cuando no aplique)")
        for key in ("as_of", "from", "through", "valid_until"):
            value = period.get(key)
            if value is not None and not _fecha(value):
                errors.append(f"period.{key}: use fecha ISO YYYY-MM-DD")
        if period.get("generated_at") is not None and not _instante(period["generated_at"]):
            errors.append("period.generated_at: requiere instante ISO 8601 con zona")
        start, end = period.get("from"), period.get("through")
        if _fecha(start) and _fecha(end) and start > end:
            errors.append("period: from debe ser menor o igual que through")

    authority = sobre.get("authority")
    if not isinstance(authority, dict):
        errors.append("authority: objeto requerido")
    else:
        for key in AUTORIDAD:
            if key not in authority:
                errors.append(f"authority.{key}: requerido")
        if authority.get("source_owner") not in FUENTES_AUTORIDAD:
            errors.append("authority.source_owner: dueño de fuente inválido")
        if authority.get("writeback") not in MODOS_ESCRITURA:
            errors.append("authority.writeback: modo inválido")
        if capability != "T14" and authority.get("writeback") != "NINGUNA":
            errors.append(f"{capability}: resultados calculados no escriben hechos en DBD")
        if capability == "T14" and authority.get("writeback") == "TRANSACCION_DBD":
            if not authority.get("record_id") or not authority.get("approval_ref"):
                errors.append("T14: escritura requiere record_id y autorización del receptor")
            if authority.get("source_owner") not in {"DBD", "EXTERNA", "OPERADOR"}:
                errors.append("T14: el hecho debe proceder de DBD, fuente externa identificada u operador")

    lineage = sobre.get("lineage")
    if not isinstance(lineage, dict):
        errors.append("lineage: objeto requerido")
    else:
        for key in LINEAJE:
            if key not in lineage:
                errors.append(f"lineage.{key}: requerido")
        if not _sha(lineage.get("candidate_commit"), GIT_SHA):
            errors.append("lineage.candidate_commit: commit Git inválido")
        if not _sha(lineage.get("candidate_tree"), GIT_SHA):
            errors.append("lineage.candidate_tree: árbol Git inválido")
        if not _sha(lineage.get("producer_sha256")):
            errors.append("lineage.producer_sha256: SHA-256 inválido")
        if not isinstance(lineage.get("run_id"), str) or not lineage["run_id"].strip():
            errors.append("lineage.run_id: identificador de ejecución requerido")
        sources = lineage.get("sources")
        if not isinstance(sources, list):
            errors.append("lineage.sources: debe ser una lista")
        else:
            for i, source in enumerate(sources):
                if not isinstance(source, dict):
                    errors.append(f"lineage.sources[{i}]: objeto requerido")
                    continue
                if not source.get("id") or not _sha(source.get("sha256")) or source.get("owner") not in FUENTES_AUTORIDAD:
                    errors.append(f"lineage.sources[{i}]: requiere id, SHA-256 y autoridad")
                if source.get("valid_from") is not None and not _fecha(source.get("valid_from")):
                    errors.append(f"lineage.sources[{i}].valid_from: fecha ISO inválida")
                if source.get("valid_to") is not None and not _fecha(source.get("valid_to")):
                    errors.append(f"lineage.sources[{i}].valid_to: fecha ISO inválida")
                keys = source.get("record_keys")
                if not isinstance(keys, list) or any(not isinstance(key, str) or not key for key in keys):
                    errors.append(f"lineage.sources[{i}].record_keys: claves de origen requeridas")

    errors.extend(_validar_unidades(sobre))
    payload = sobre.get("payload")
    if not isinstance(payload, dict):
        errors.append("payload: debe ser un objeto")
    else:
        errors.extend(f"payload.{key}: requerido" for key in CAMPOS_PAYLOAD[capability] if key not in payload)
        if capability == "T14" and isinstance(authority, dict):
            # The T14 event identity and source stay linked through the DBD write.
            if authority.get("writeback") == "TRANSACCION_DBD":
                if payload.get("event_id") != authority.get("record_id"):
                    errors.append("T14: event_id debe coincidir con el record_id DBD")
                if not isinstance(payload.get("event_type"), str) or not payload["event_type"].strip():
                    errors.append("T14: event_type requerido")
                if not _instante(payload.get("observed_at")):
                    errors.append("T14: observed_at requiere instante con zona horaria")
                source = payload.get("source")
                if not isinstance(source, dict) or not source.get("id") or not _sha(source.get("sha256")):
                    errors.append("T14: source requiere identificador y SHA-256")
        if capability == "T15" and isinstance(payload.get("niif18_statement"), list):
            for i, row in enumerate(payload["niif18_statement"]):
                if not isinstance(row, dict) or row.get("categoria") not in NIIF18:
                    errors.append(f"T15: niif18_statement[{i}] debe usar categoría NIIF 18 del contrato vigente")
        errors.extend(_sin_flotantes(payload))
        context = sobre.get("numeric_context") if isinstance(sobre.get("numeric_context"), dict) else {}
        currencies = {
            item.get("code"): item for item in context.get("currencies", [])
            if isinstance(item, dict) and isinstance(item.get("code"), str)
        }
        units = {
            item.get("code"): item.get("scale") for item in context.get("quantity_units", [])
            if isinstance(item, dict) and isinstance(item.get("code"), str)
        }
        errors.extend(_validar_medidas(payload, currencies, units))

    if sobre.get("sha256") != huella(sobre):
        errors.append("sha256: huella del sobre inválida")
    return errors


def sellar(sobre):
    """Devuelve una copia con huella; el llamador aún debe ejecutar validar()."""
    sealed = deepcopy(sobre)
    sealed.pop("sha256", None)
    sealed["sha256"] = huella(sealed)
    return sealed


def adjuntar(resultado, sobre):
    """Adjunta un resultado validado sin mutar el objeto nativo recibido."""
    errors = validar(sobre)
    if errors:
        raise ValueError("; ".join(errors))
    copied = deepcopy(resultado)
    if not isinstance(copied, dict):
        raise ValueError("resultado: debe ser un objeto")
    extensions = copied.setdefault("extensiones_evolutivas", {})
    if not isinstance(extensions, dict):
        raise ValueError("extensiones_evolutivas: estructura incompatible")
    capability = sobre["capability"]
    current = extensions.get(capability)
    if current is not None and current.get("sha256") != sobre["sha256"]:
        raise ValueError(f"ya existe un resultado {capability} distinto en este snapshot")
    extensions[capability] = deepcopy(sobre)
    return copied


def consumir(resultado, capability, consumidor, identidad_esperada):
    """Entrega el payload ya fabricado a un consumidor autorizado, sin reconstrucción."""
    if capability not in CAPACIDADES:
        raise ValueError("capability: debe ser T12–T17")
    if consumidor not in CONSUMIBLES[capability]:
        raise ValueError(f"consumer: {consumidor} no está habilitado para {capability}")
    sobre = (resultado or {}).get("extensiones_evolutivas", {}).get(capability)
    if sobre is None:
        return None
    errors = validar(sobre, identidad_esperada=identidad_esperada, consumidor=consumidor)
    if errors:
        raise ValueError("; ".join(errors))
    return deepcopy(sobre["payload"])

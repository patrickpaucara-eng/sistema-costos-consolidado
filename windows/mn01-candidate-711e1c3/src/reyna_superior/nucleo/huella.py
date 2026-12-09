"""Huella SHA-256 canónica: misma estructura lógica => misma huella."""
from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from datetime import date


def _canon(o):
    if isinstance(o, Fraction):
        return {"__frac__": f"{o.numerator}/{o.denominator}"} if o.denominator != 1 else int(o)
    if isinstance(o, float):
        f = Fraction(str(o))
        return _canon(f)
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, dict):
        return {str(k): _canon(v) for k, v in sorted(o.items(), key=lambda kv: str(kv[0]))}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    if isinstance(o, set):
        return sorted(_canon(v) for v in o)
    return o


def canonico(o) -> str:
    return json.dumps(_canon(o), ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def huella(o) -> str:
    return hashlib.sha256(canonico(o).encode("utf-8")).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

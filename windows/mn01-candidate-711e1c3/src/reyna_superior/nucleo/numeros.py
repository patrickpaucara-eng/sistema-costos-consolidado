"""Aritmética exacta para magnitudes económicas y físicas del overlay REYNA Superior.

Toda magnitud recibida se convierte con ``Fraction(str(x))`` (criterio recuperado de
ID01 V3: factibilidad exacta sin tolerancia ni redondeo previo). Se rechazan booleanos,
nulos, NaN e infinitos. La salida JSON usa ``salida()`` que redondea solo al presentar.
"""
from __future__ import annotations

from fractions import Fraction
import math


class ErrorValidacion(ValueError):
    """Error de validación con código estable para la API."""

    def __init__(self, codigo: str, mensaje: str, **detalle):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.detalle = detalle

    def como_dict(self):
        d = {"codigo": self.codigo, "mensaje": self.mensaje}
        if self.detalle:
            d["detalle"] = self.detalle
        return d


def num(x, campo: str = "valor", minimo=None, maximo=None, permitir_cero: bool = True) -> Fraction:
    """Convierte a Fraction exacta o lanza ErrorValidacion."""
    if isinstance(x, bool) or x is None:
        raise ErrorValidacion("MAGNITUD_INVALIDA", f"{campo}: magnitud ausente o booleana", campo=campo)
    if isinstance(x, Fraction):
        v = x
    else:
        if isinstance(x, float) and not math.isfinite(x):
            raise ErrorValidacion("MAGNITUD_INVALIDA", f"{campo}: magnitud no finita", campo=campo)
        if isinstance(x, str):
            s = x.strip().replace(",", "")
            if s.lower() in ("nan", "inf", "-inf", "infinity", "-infinity", ""):
                raise ErrorValidacion("MAGNITUD_INVALIDA", f"{campo}: texto no numérico", campo=campo)
        else:
            s = str(x)
        try:
            v = Fraction(s)
        except (ValueError, ZeroDivisionError, TypeError):
            raise ErrorValidacion("MAGNITUD_INVALIDA", f"{campo}: '{x}' no es numérico", campo=campo) from None
    if minimo is not None and v < Fraction(str(minimo)):
        raise ErrorValidacion("FUERA_DE_DOMINIO", f"{campo}: {salida(v)} < mínimo {minimo}", campo=campo)
    if maximo is not None and v > Fraction(str(maximo)):
        raise ErrorValidacion("FUERA_DE_DOMINIO", f"{campo}: {salida(v)} > máximo {maximo}", campo=campo)
    if not permitir_cero and v == 0:
        raise ErrorValidacion("FUERA_DE_DOMINIO", f"{campo}: no admite cero", campo=campo)
    return v


def num_opt(x, campo="valor", **kw):
    return None if x is None else num(x, campo, **kw)


def ceil_frac(x: Fraction) -> int:
    return -((-x.numerator) // x.denominator)


def salida(x, decimales: int = 6):
    """Fraction→float para presentación; None se conserva; enteros exactos como int."""
    if x is None:
        return None
    if isinstance(x, Fraction):
        if x.denominator == 1:
            return int(x)
        return round(float(x), decimales)
    if isinstance(x, (int,)) and not isinstance(x, bool):
        return x
    if isinstance(x, float):
        return round(x, decimales)
    return x


def a_json(obj):
    """Recorre estructuras y convierte Fraction a números presentables."""
    if isinstance(obj, Fraction):
        return salida(obj)
    if isinstance(obj, dict):
        return {str(k): a_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [a_json(v) for v in obj]
    return obj


def centimos(x: Fraction) -> Fraction:
    """Redondeo comercial a céntimos (mitad hacia arriba en magnitud)."""
    s = 1 if x >= 0 else -1
    a = abs(x) * 100
    q = a.numerator // a.denominator
    r = a - q
    if r >= Fraction(1, 2):
        q += 1
    return Fraction(s * q, 100)


def texto(x, campo: str, max_len: int = 200, requerido: bool = True):
    if x is None or (isinstance(x, str) and not x.strip()):
        if requerido:
            raise ErrorValidacion("CAMPO_REQUERIDO", f"{campo}: requerido", campo=campo)
        return None
    if not isinstance(x, str):
        raise ErrorValidacion("TIPO_INVALIDO", f"{campo}: debe ser texto", campo=campo)
    x = x.strip()
    if len(x) > max_len:
        raise ErrorValidacion("LONGITUD_EXCEDIDA", f"{campo}: excede {max_len}", campo=campo)
    return x


def codigo(x, campo: str, max_len: int = 40):
    v = texto(x, campo, max_len)
    permit = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-.:/")
    if any(ch not in permit for ch in v):
        raise ErrorValidacion("CODIGO_INVALIDO", f"{campo}: caracteres no admitidos en '{v}'", campo=campo)
    return v


def opcion(x, campo: str, opciones):
    v = texto(x, campo)
    if v not in opciones:
        raise ErrorValidacion("OPCION_INVALIDA", f"{campo}: '{v}' no está en {sorted(opciones)}", campo=campo)
    return v

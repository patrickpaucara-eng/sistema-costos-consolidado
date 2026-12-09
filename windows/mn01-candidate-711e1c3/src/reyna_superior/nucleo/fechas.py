"""Fechas y periodos (AAAA-MM, AAAA-MM-DD) sin dependencia de reloj del cliente."""
from __future__ import annotations

from datetime import date, datetime, timezone, timedelta
import calendar

from .numeros import ErrorValidacion


def fecha(x, campo="fecha") -> date:
    if isinstance(x, date) and not isinstance(x, datetime):
        return x
    if not isinstance(x, str) or len(x) != 10:
        raise ErrorValidacion("FECHA_INVALIDA", f"{campo}: se espera AAAA-MM-DD", campo=campo)
    try:
        d = date.fromisoformat(x)
    except ValueError:
        raise ErrorValidacion("FECHA_INVALIDA", f"{campo}: '{x}' no es fecha válida", campo=campo) from None
    if d.isoformat() != x:
        raise ErrorValidacion("FECHA_INVALIDA", f"{campo}: formato no canónico", campo=campo)
    return d


def fecha_opt(x, campo="fecha"):
    return None if x in (None, "") else fecha(x, campo)


def periodo(x, campo="periodo") -> str:
    if not isinstance(x, str) or len(x) != 7 or x[4] != "-":
        raise ErrorValidacion("PERIODO_INVALIDO", f"{campo}: se espera AAAA-MM", campo=campo)
    try:
        y, m = int(x[:4]), int(x[5:])
    except ValueError:
        raise ErrorValidacion("PERIODO_INVALIDO", f"{campo}: '{x}'", campo=campo) from None
    if not (1900 <= y <= 9999 and 1 <= m <= 12) or x != f"{y:04d}-{m:02d}":
        raise ErrorValidacion("PERIODO_INVALIDO", f"{campo}: '{x}'", campo=campo)
    return x


def indice_mes(p: str) -> int:
    periodo(p)
    return int(p[:4]) * 12 + int(p[5:]) - 1


def mes_de_indice(i: int) -> str:
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def sumar_meses(p: str, n: int) -> str:
    return mes_de_indice(indice_mes(p) + n)


def inicio_periodo(p: str) -> date:
    periodo(p)
    return date(int(p[:4]), int(p[5:]), 1)


def fin_periodo(p: str) -> date:
    periodo(p)
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, calendar.monthrange(y, m)[1])


def periodo_de(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def rango_periodos(desde: str, hasta: str):
    a, b = indice_mes(desde), indice_mes(hasta)
    if b < a:
        raise ErrorValidacion("RANGO_INVALIDO", "hasta < desde")
    return [mes_de_indice(i) for i in range(a, b + 1)]


def dias(d1: date, d2: date) -> int:
    return (d2 - d1).days


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def dias_habiles(desde: date, n: int, feriados=frozenset(), dias_semana=(0, 1, 2, 3, 4)):
    """Fecha en la que se completan n días hábiles empezando en ``desde`` (incluido)."""
    if n <= 0:
        return desde
    d = desde
    cuenta = 0
    while True:
        if d.weekday() in dias_semana and d.isoformat() not in feriados:
            cuenta += 1
            if cuenta >= n:
                return d
        d += timedelta(days=1)

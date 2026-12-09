"""Absorción de una bolsa productiva documentada (propuesta NIC 2 §13).

No sustituye CAP gerencial ni estima capacidad normal con la producción real.
No crea órdenes ni cambia los hechos REAL. Los valores son Decimal.
"""
from decimal import Decimal, InvalidOperation


def _importe(x, campo):
    try:
        if isinstance(x, bool):
            raise ValueError
        v = Decimal(str(x))
        if not v.is_finite() or v < 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f'Absorción: {campo} debe ser finito y no negativo') from None
    return v


def calcular(fijo, variable, uso, capacidad_normal=None, *, fuente_normal=None):
    """Fijo y variable son importes efectivos, uso y capacidad en igual unidad.

    Sin actividad, no capitalizar ninguna parte de la bolsa. Sin evidencia de
    capacidad normal, no certificar la absorción fija; el total sigue visible.
    """
    f = _importe(fijo, 'fijo')
    v = _importe(variable, 'variable')
    u = _importe(uso, 'uso')
    cap = None if capacidad_normal is None else _importe(capacidad_normal, 'capacidad normal')
    acreditada = cap is not None and cap > 0 and isinstance(fuente_normal, str) and bool(fuente_normal.strip())
    if u == 0:
        return dict(estado='SIN_ACTIVIDAD', fijo_absorbido=Decimal(0),
                    variable_absorbido=Decimal(0), gasto_periodo=f+v,
                    total=f+v, pendiente=Decimal(0))
    if f and not acreditada:
        return dict(estado='SIN_CAPACIDAD_NORMAL_ACREDITADA', fijo_absorbido=None,
                    variable_absorbido=v, gasto_periodo=None, total=f+v, pendiente=f)
    # Producción alta: la tasa fija no capitaliza más que el costo incurrido.
    absorbido = f*u/max(u, cap) if f else Decimal(0)
    return dict(estado='CALCULADO', fijo_absorbido=absorbido, variable_absorbido=v,
                gasto_periodo=f-absorbido, total=f+v, pendiente=Decimal(0))

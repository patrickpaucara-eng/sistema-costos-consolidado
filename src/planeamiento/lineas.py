"""Construcción de vistas N0, no costeo. Los importes los publica A o los aporta la política.
No se convierte automáticamente una compra en costo de consumo.
"""
from .sintesis import validar

def linea(*, ticket, version_plan, concepto, centro, periodo, recurso, base_control, monetario, monto, fecha,
    clase, estado, **extra):
    """Construye y valida una fila de la vista PRES."""
    l = dict(ticket=ticket, version_plan=version_plan, concepto=concepto, centro=centro, periodo=periodo,
        recurso=recurso, base_control=base_control, monetario=monetario, monto=monto,
        fecha_devengo=fecha if base_control == 'DEVENGADO' else None,
        fecha_caja=fecha if base_control == 'CAJA' else None, clase=clase, estado=estado, **extra)
    return validar(l)

"""Acceso de solo lectura a la especificación PRES única del repositorio."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _leer_spec():
    """Carga la fuente canónica, sin copia ni fallback silencioso."""
    import sys
    raiz = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[2]
    ruta = raiz / 'tools' / 'mapa_b' / 'spec.py'
    if not ruta.is_file():
        raise FileNotFoundError(f'Especificación PRES canónica ausente: {ruta}')
    descriptor = spec_from_file_location('reyna_spec_b', ruta)
    modulo = module_from_spec(descriptor)
    descriptor.loader.exec_module(modulo)
    return modulo


spec = _leer_spec()
EVENTOS = spec.EVENTOS
CLASES = spec.CLASES
# Metadatos de la vista de biblioteca (no entidades ni cambios a la spec).
# Preserva el orden del intercambio S4, y exige cualquier campo canónico nuevo.
LINEA_TICKET = list(dict.fromkeys([
    'ticket', 'version_plan', *spec.LINEA_TICKET[:3],
    'recurso', 'base_control', 'monetario', *spec.LINEA_TICKET[3:],
]))

"""Adaptador del sistema A publicado, sin importar reyna_local."""
from pathlib import Path
from ..contrato_a import leer_a
from ..c39 import validar_bloque


class ProveedorA:
    """Lectura de una publicación inmutable del proveedor actual."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def leer(self):
        """Reutiliza el lector del contrato existente."""
        return validar_bloque(leer_a(self.ruta)['planeamiento'])

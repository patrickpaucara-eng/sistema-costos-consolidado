"""Puerto de lectura: retorna exclusivamente el bloque C39-1 validado."""
from typing import Protocol


class Proveedor(Protocol):
    """El motor no conoce el origen de los datos."""

    def leer(self) -> dict:
        """Devuelve una copia validada del bloque publicado."""
        ...

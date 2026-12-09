"""JSON externo con exactamente el mismo esquema C39-1."""
from .a import ProveedorA


class ProveedorJSON(ProveedorA):
    """El mismo lector estricto acepta bloques o publicaciones C39."""

"""Proveedores intercambiables de C39-1."""
from .a import ProveedorA
from .excel import ProveedorExcel
from .json import ProveedorJSON


def proveedor(tipo, ruta):
    """Construye el adaptador sin condicionar el modelo matemático."""
    return {'a':ProveedorA,'excel':ProveedorExcel,'json':ProveedorJSON}[tipo](ruta)

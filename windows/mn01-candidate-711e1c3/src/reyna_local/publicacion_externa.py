"""Salida REAL vigente de MN01. No importa ni ejecuta planeamiento."""
import json
import re
from pathlib import Path

from . import calculo_local as C
from . import c39
from . import libro_dbd as B
from .contrato import validar


def descargar(carpeta, empresa, periodo):
    """Entrega los bytes originales, no una nueva serialización de C39.

    No es una orden aprobada ni garantiza suficiencia de los datos publicados.
    Se conserva el diseño Student del REAL y sus faltantes, si existen.
    """
    if not re.fullmatch(r'[a-z0-9_]{1,60}', empresa):
        raise ValueError('Empresa inválida.')
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periodo):
        raise ValueError('Periodo inválido.')
    with C._lock:
        libro = C.ruta_libro(carpeta, empresa)
        ruta = Path(carpeta) / 'resultados' / f'{empresa}_{periodo}_REAL.json'
        if not ruta.is_file():
            raise ValueError('Calcule REAL para esta empresa y periodo antes de exportar.')
        raw = ruta.read_bytes()
        r = json.loads(raw)
        sello = r.get('sello') or {}
        bloque = r.get('planeamiento')
        if (r.get('sintesis') != 'REAL' or r.get('periodo_actual') != periodo
                or (r.get('empresa') or {}).get('codigo') != B.empresa(libro)[0]
                or not sello.get('huella_resultado')
                or sello['huella_resultado'] != C.huella_resultado(r)
                or sello.get('huella_libro') != B.huella(libro)):
            raise ValueError('Publicación alterada o desactualizada. Vuelva a calcular REAL.')
        if validar(r) or not bloque or c39.validar(bloque):
            raise ValueError('No existe una publicación C39 válida para este resultado.')
        return raw

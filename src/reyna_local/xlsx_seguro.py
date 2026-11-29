"""K5: inspección de paquetes antes de descomprimir/leer un libro DBD.
Límites iguales a los de Store, aplicados también al flujo de costos.
"""
from pathlib import Path
from zipfile import ZipFile
from defusedxml.ElementTree import iterparse
from openpyxl.utils.cell import coordinate_to_tuple, range_boundaries

MAX_BYTES = 16 * 1024 * 1024
MAX_EXPANDED = 80 * 1024 * 1024
MAX_CELLS = 2_000_000
MAX_ROWS = 200_000
MAX_COLS = 1024


def inspeccionar(libro):
    if Path(libro).stat().st_size > MAX_BYTES:
        raise ValueError('El XLSX supera 16 MiB.')
    with ZipFile(libro) as z:
        infos = z.infolist()
        if len(infos) > 3000 or sum(i.file_size for i in infos) > MAX_EXPANDED:
            raise ValueError('El XLSX supera los límites de descompresión.')
        nombres = [i.filename.casefold() for i in infos]
        if len(set(nombres)) != len(nombres) or any(n.endswith('vbaproject.bin') or n.startswith('_xmlsignatures/') for n in nombres):
            raise ValueError('Se requiere XLSX sin macros, firmas ni partes duplicadas.')
        if any(i.flag_bits & 1 for i in infos):
            raise ValueError('No se admiten partes cifradas en el XLSX.')
        total = 0
        for i in infos:
            if not (i.filename.startswith('xl/worksheets/') and i.filename.endswith('.xml') and '/_rels/' not in i.filename):
                continue
            filas = cols = 0
            dimension = None
            with z.open(i) as f:
                for _, e in iterparse(f, events=('end',)):
                    tag = e.tag.rsplit('}', 1)[-1]
                    if tag == 'dimension':
                        _, _, c, r = range_boundaries(e.attrib['ref'])
                        dimension = (r, c)
                        filas, cols = max(filas, r), max(cols, c)
                    elif tag == 'row' and 'r' in e.attrib:
                        filas = max(filas, int(e.attrib['r']))
                    elif tag == 'c' and 'r' in e.attrib:
                        r, c = coordinate_to_tuple(e.attrib['r'])
                        filas, cols = max(filas, r), max(cols, c)
                    if filas > MAX_ROWS or cols > MAX_COLS or filas * cols + total > MAX_CELLS:
                        raise ValueError('El XLSX supera los límites de filas, columnas o celdas.')
                    e.clear()
            if dimension and (filas > dimension[0] or cols > dimension[1]):
                raise ValueError("El XLSX tiene celdas fuera de la dimensión declarada.")
            total += filas * cols

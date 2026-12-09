"""Exclusión entre escritores del snapshot demostrativo de B (sin nueva entidad PRES)."""
from contextlib import contextmanager
import os


class ConflictoEstado(ValueError):
    """El estado cambió en otra sesión; recargar antes de decidir o reintentar."""


@contextmanager
def bloqueo_snapshot(ruta):
    """Bloqueo del SO liberado incluso al morir el proceso; no borrar el lockfile.

    Solo para filesystem local. Todos los escritores deben usar este protocolo.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.with_name(ruta.name + '.lock').open('a+b') as archivo:
        if os.name == 'nt':
            import msvcrt
            archivo.seek(0, os.SEEK_END)
            if archivo.tell() == 0:
                archivo.write(b'\0')
                archivo.flush()
            archivo.seek(0)
            msvcrt.locking(archivo.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                archivo.seek(0)
                msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(archivo.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)


def snapshot_excel(raw):
    """Mismo snapshot PRES existente en XLSX. Fragmentos textuales conservan
    Decimales, IDs y huellas sin el truncamiento de 15 cifras/32767 caracteres.
    No es una tabla de hechos adicional ni otro almacén de autoridad.
    """
    from openpyxl import Workbook
    from io import BytesIO
    from base64 import b64encode
    from hashlib import sha256
    w=Workbook(); h=w.active; h.title='PRES_SNAPSHOT'
    h.append(['PRES_SNAPSHOT_V1',sha256(raw).hexdigest()]); b=b64encode(raw).decode('ascii')
    for j in range(0,len(b),30000): h.append([j//30000,b[j:j+30000]])
    out=BytesIO(); w.save(out); w.close(); return out.getvalue()


def leer_snapshot_excel(ruta):
    from openpyxl import load_workbook
    from base64 import b64decode
    from hashlib import sha256
    w=load_workbook(ruta,read_only=True,data_only=False,keep_links=False)
    try:
        if w.sheetnames!=['PRES_SNAPSHOT']: raise ValueError('Libro PRES inválido')
        rows=iter(w.active.iter_rows()); cab=next(rows)
        if len(cab)!=2 or cab[0].value!='PRES_SNAPSHOT_V1' or cab[1].data_type!='s': raise ValueError('Cabecera PRES inválida')
        chunks=[]
        for i,row in enumerate(rows):
            if len(row)!=2 or row[0].value!=i or row[1].data_type!='s': raise ValueError('Fragmentos PRES inválidos')
            chunks.append(row[1].value)
        raw=b64decode(''.join(chunks),validate=True)
        if sha256(raw).hexdigest()!=cab[1].value: raise ValueError('Snapshot Excel alterado o corrupto')
        return raw
    finally: w.close()

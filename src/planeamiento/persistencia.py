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

"""Auditoría diferencial: registra matrices y delega al solver original.
No cambia backend, resultados ni aserciones; un fallo de dependencia sigue siendo un fallo.
"""
import hashlib
import json
from pathlib import Path
import sys
import pytest
from planeamiento.optimizador import Modelo


class Auditor:
    def __init__(self):
        self.nodo = None
        self.matrices = []

    def pytest_runtest_setup(self, item):
        self.nodo = item.nodeid

    def registrar(self, modelo, objetivo, backend):
        datos = dict(nombres=modelo.nombres, lb=modelo.lb, ub=modelo.ub, ent=modelo.ent,
                     filas=modelo.filas, objetivo=objetivo)
        huella = hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()
        self.matrices.append(dict(prueba=self.nodo, backend=backend,
                                 variables=len(modelo.nombres), restricciones=len(modelo.filas),
                                 sha256=huella))


def main():
    salida = Path(sys.argv[1])
    auditor = Auditor()
    original = Modelo.resolver

    def registrar_y_resolver(modelo, objetivo, backend, tiempo):
        auditor.registrar(modelo, objetivo, backend)
        return original(modelo, objetivo, backend, tiempo)

    Modelo.resolver = registrar_y_resolver
    try:
        codigo = pytest.main(['tests/planeamiento', '-q', '--continue-on-collection-errors'], plugins=[auditor])
    finally:
        Modelo.resolver = original
        salida.write_text(json.dumps(auditor.matrices, ensure_ascii=False, indent=2) + '\n')
    return codigo


if __name__ == '__main__':
    raise SystemExit(main())

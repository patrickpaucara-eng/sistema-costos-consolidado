# Solo diagnóstico local: NO forma parte del producto ni del paquete de pruebas oficial.
from planeamiento.optimizador import Modelo
import pytest
@pytest.fixture(autouse=True)
def _solver_diagnostico(monkeypatch):
    monkeypatch.setattr(Modelo, '_resolver_pulp', Modelo._resolver_scipy)

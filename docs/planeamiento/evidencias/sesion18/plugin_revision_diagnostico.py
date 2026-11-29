"""Diagnóstico exclusivamente: resolver matrices con HiGHS y retirar skip local de pruebas nuevas."""
from planeamiento.optimizador import Modelo
import pytest
@pytest.fixture(autouse=True)
def _diagnostico(monkeypatch):
    monkeypatch.setattr(Modelo,'_resolver_pulp',Modelo._resolver_scipy)
def pytest_collection_modifyitems(items):
    for item in items:
        item.own_markers[:]=[m for m in item.own_markers if not (m.name=='skipif' and m.kwargs.get('reason')=='requiere PuLP/CBC (certifica Claude)')]

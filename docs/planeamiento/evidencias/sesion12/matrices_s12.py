"""Solo evidencia: registra las matrices existentes que resuelve el diagnóstico HiGHS."""
import os, hashlib, json
import pytest
from planeamiento.optimizador import Modelo
original = Modelo._resolver_scipy
filas = []
@pytest.fixture(autouse=True)
def capturar(monkeypatch, request):
    def solve(self,c,tiempo):
        datos = [self.nombres,self.lb,self.ub,self.ent,[(sorted(a.items()),l,u) for a,l,u in self.filas],sorted(c.items())]
        h=hashlib.sha256(json.dumps(datos,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        filas.append([request.node.nodeid,h])
        return original(self,c,tiempo)
    monkeypatch.setattr(Modelo,'_resolver_pulp',solve)
    monkeypatch.setattr(Modelo,'_resolver_scipy',solve)
def pytest_sessionfinish(session,exitstatus):
    with open(os.environ['MATRICES_S12'],'w',encoding='utf8') as f:
        json.dump(sorted(filas),f,ensure_ascii=False,indent=2)

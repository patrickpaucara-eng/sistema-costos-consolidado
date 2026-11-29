"""S13b: cédulas del modelo existente y oráculos independientes de Marbell."""
from copy import deepcopy
import pytest
from importlib.util import find_spec

requiere_cbc = pytest.mark.skipif(find_spec("pulp") is None, reason="requiere PuLP/CBC (certifica Claude)")
from openpyxl import load_workbook
from planeamiento.cedulas import exportar_marbell, cedulas_marbell, NOMBRES, cedulas_optimo
from planeamiento.marbell import DATOS, calcular, estados_replica
from planeamiento.optimizador import optimizar
from planeamiento.c39 import armar_modelo
from test_s13_s14 import acoplar, referencia
from test_s10 import escenario
from test_s15_s18 import plan_carro
from planeamiento.proveedores import proveedor


def _filas(w,n):
    return {r[0]:r[2:] for r in list(w[n].values)[1:]}


def test_marbell_cedulas_oraculo_independiente(tmp_path):
    p = tmp_path/'Marbell.xlsx'
    e = exportar_marbell(p)
    w = load_workbook(p,data_only=True)
    assert w.sheetnames == [*NOMBRES,'CONCILIACION','CONCILIACION_BALANCE']
    assert _filas(w,'CED_PRODUCCION')['plastico · Producción'][:-1] == (21000,23500,26500,29000,31000,33000,37500,39500,36500,30000,22500,50000)
    assert _filas(w,'CED_PRODUCCION')['metal · Producción'][:-1] == (19000,19000,21000,23000,25500,26500,24500,22000,20500,19000,17000,28000)
    assert _filas(w,'CED_COMPRAS_MP')['A · Compra'][:-1] == (188000,116000,127000,138500,145500,148500,145000,134500,117000,96000,184000,100000)
    assert _filas(w,'CED_CONSUMO_MP')['B · unidades'][:-1] == (101000,108500,121500,133000,144000,152000,161500,162500,150500,128000,101500,206000)
    caja = _filas(w,'CED_CAJA')
    assert [round(x) for x in caja['Saldo final'][:-1]] == [18967,20433,23787,18000,21413,18000,18000,18000,186140,444590,704210,768950]
    assert caja['Préstamo'][:-1] == (38000,228000,80000,0,109000,0,0,0,0,0,0,0)
    assert _filas(w,'CED_MOD')['MOD'][-1] == 3887500
    assert _filas(w,'CED_CIF')['CIF aplicado (cuadro 13)'][-1] == 1555000
    assert _filas(w,'CED_GASTOS')['Gastos operativos devengados'][-1] == 1200000
    assert e['utilidad_neta']==pytest.approx(1166325.618151)
    assert _filas(w,'CED_ER')['Utilidad neta Correcto B'][-1]==pytest.approx(1166325.618151)
    assert _filas(w,'CED_BALANCE')['diferencia'] == pytest.approx([0]*13,abs=1e-6)
    c = dict((r[0],r[1]) for r in list(w['CONCILIACION'].values)[1:])
    assert c['PDF reconstruido']==pytest.approx(1258843,abs=1)
    assert all(abs(row[-1])<=1 for row in list(w['CONCILIACION_BALANCE'].values)[1:])
    w.close()


def test_cedulas_usan_resultado_ya_calculado(monkeypatch,tmp_path):
    from planeamiento import marbell
    p=[38000,228000,80000,0,109000]+[0]*7
    x=calcular(desembolsos_fijados=p)
    e=estados_replica(flujos=x)
    def no(*a,**k):
        raise AssertionError('No ejecutar otro cálculo')
    monkeypatch.setattr(marbell,'calcular',no)
    monkeypatch.setattr(marbell,'estados_replica',no)
    exportar_marbell(tmp_path/'salida.xlsx',flujos=x,libro=e)
    assert cedulas_marbell(DATOS,x,e)['CED_CAJA'][1][2] == 158700


def test_s14_desactivado_por_defecto():
    d=acoplar(escenario())
    del d['activar_s14']
    with pytest.raises(ValueError,match='desactivada'):
        optimizar(d)
    b=proveedor('a',referencia()).leer()
    p=plan_carro(b)
    del p['activar_s14']
    with pytest.raises(ValueError,match='desactivada'):
        armar_modelo(b,p)


@requiere_cbc
def test_v3_sin_desglose_no_inventa_cedula():
    d=dict(T=1,M=10,caja_inicial=100,caja_min=0,capacidad={},ordenes=[dict(id='OT',cantidad=1,precio_total=100,costo_venta_a=20,pago_operativo=20,entrega=0,multa=0)])
    r=optimizar(d)
    c=cedulas_optimo(d,r)
    assert c['CED_ER'][-1][-1] == 80
    assert c['CED_CAJA'][-1][-1] == 180
    assert c['CED_MOD'][0][2] is None
    assert c['CED_CIF'][0][2] is None
    assert c['CED_BALANCE'][0][2] is None

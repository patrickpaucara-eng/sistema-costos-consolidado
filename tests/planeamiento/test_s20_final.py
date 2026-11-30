"""S20-4 a 6: exportación y oráculos CBC para aplazar sin relajar V3."""
from pathlib import Path
from importlib.util import find_spec
import pytest
from openpyxl import Workbook
from planeamiento.cedulas import agregar_bandas_riesgo
from planeamiento.alternativa_red import habilitar_alternativa,verificar_alternativa
from planeamiento.optimizador import optimizar
ROOT=Path(__file__).resolve().parents[2]
requiere_cbc=pytest.mark.skipif(find_spec('pulp') is None,reason='requiere PuLP/CBC (certifica Claude)')

def test_bandas_columnas_y_cedula_conservada():
    w=Workbook(); w.active.title='CED_VENTAS'; w.active.append(['Concepto','Unidad','2025-07','Total']); w.active.append(['Ventas','UM',100,100])
    r={k:dict(p10=[90],p50=[100],p90=[110]) for k in ('ventas','caja','utilidad')}; r.update(reserva_p95=[20],prob_caja=[.2],reserva_horizonte_p95=20)
    agregar_bandas_riesgo(w,r,['2025-07'])
    assert w['CED_VENTAS']['C2'].value==100
    assert list(w['CED_CAJA'].values)[0]==('Mes','Concepto prospectivo','P10','P50','P90')
    assert w['DECISION_RIESGO']['F2'].number_format=='0.00%'
    assert '20.00' in w['DECISION_RIESGO']['A3'].value


def _casos():
    import sys
    sys.path.insert(0,str(ROOT/'tools/planeamiento'))
    from certificar_cbc import caso_caja_s20
    return caso_caja_s20


def test_alternativa_no_inventa_ventana_ni_recurso():
    caso=_casos(); d=caso(); verificar_alternativa(d,d['ordenes'][0])
    d['ordenes'][0]['receta']['AL']=1
    with pytest.raises(ValueError,match='consumo neto'): verificar_alternativa(d,d['ordenes'][0])
    with pytest.raises(ValueError): habilitar_alternativa(caso(diferible=False))


@requiere_cbc
@pytest.mark.parametrize('firme,utilidad',[(False,48),(True,45)])
def test_s14_caja_diferir(firme,utilidad):
    d=_casos()(firme=firme); r=optimizar(d,backend='pulp')
    assert r['estado']=='Optimal' and r['programacion']=={'V-CARRO':1}
    assert r['utilidad']==pytest.approx(utilidad,abs=1e-5+1e-7*utilidad)
    assert not r['programacion_fina']


@requiere_cbc
def test_s14_plazo_duro_y_opcional():
    caso=_casos(); f=optimizar(caso(firme=True,diferible=False),backend='pulp')
    o=optimizar(caso(firme=False,diferible=False),backend='pulp')
    assert f['estado']=='Infeasible'
    assert o['estado']=='Optimal' and o['programacion']=={} and o['utilidad']==0

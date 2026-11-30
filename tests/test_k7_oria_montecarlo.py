from pathlib import Path
import pytest
from openpyxl import load_workbook
from reyna_local.estocastico import montecarlo, sensibilidad, triangular

F=Path(__file__).parent/'datos/oria_montecarlo/Modelo_Montecarlo_ABC.xlsx'

@pytest.fixture(scope='module')
def fuente():
    w=load_workbook(F,read_only=True,data_only=True)
    try:
        filas=list(w['Diciembre'].iter_rows(min_row=6,max_row=22,values_only=True))
        acts=[dict(actividad=r[0],base=r[1],a=r[5],m=r[6],b=r[7]) for r in filas]
        u=[r[1:] for r in w['Uniformes'].iter_rows(min_row=6,max_row=10005,max_col=18,values_only=True)]
        return acts,u
    finally: w.close()

def test_oria_semilla(fuente):
    a,_=fuente; r=montecarlo(a); t=r['total']
    for k,v in dict(media=41372.68,p10=39562.74,p90=43292.12,p95=43827.11).items(): assert round(t[k],2)==v
    assert round(next(x['aporte_varianza'] for x in r['actividades'] if x['actividad']=='COM.AC02')*100,1)==18.2
    assert sum(x['aporte_varianza'] for x in r['actividades'])==pytest.approx(1)
    s=sensibilidad(a,rho=.35); assert [round(x['p95'],2) for x in s]==[42482.49,43827.11,44532.97]

def test_uniformes_originales(fuente):
    a,u=fuente; assert montecarlo(a,u=u)['total']==pytest.approx(montecarlo(a)['total'],abs=1e-8)

def test_triangular_extremos_y_degenerada():
    assert list(triangular([0,.5,1],0,1,2))==[0,1,2]
    assert list(triangular([0,.5,1],7,7,7))==[7,7,7]
    with pytest.raises(ValueError): triangular([.5],2,1,3)

from pathlib import Path
import json, sys
import numpy as np
import pytest
from reyna_local import riesgo, historia_actividades as HA, resultados, c39
from reyna_local.contrato import validar
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/entrega'))
from generar_k7c_evidencia import medir, LIBRO

@pytest.fixture(scope='module')
def evidencia(): return medir()


def test_recuperacion_v4(evidencia):
    assert evidencia['recuperados']==evidencia['identificables']==8
    assert evidencia['dificiles']==evidencia['total_dificiles']==3
    assert len(evidencia['cuadres'])==36
    assert max(map(abs,evidencia['cuadres'].values()))<=.01
    assert evidencia['max_diferencia_directo']<.005
    # El motor reparte decimal continuo; la fuente reparte cada pool por restos en céntimos.
    assert evidencia['max_diferencia']<.03
    assert len(evidencia['conciliacion_actividad'])==396


def test_m34_cuantiles_y_regresiones(evidencia):
    b=evidencia['riesgo']; nominal=evidencia['riesgo_nominal']; ss={a['actividad']:a for a in evidencia['actividades']}
    assert sum(x['metodo']=='REGRESION' for x in b['actividades'])==8
    assert not riesgo.validar(b,'2025-06')
    for a,z in zip(b['actividades'],nominal['actividades']):
        if a['metodo']=='REGRESION': assert a==z
        else:
            s=ss[a['actividad']]; t=a['triangular']; assert 'precios del cierre 2025-06' in t['fuente']
            assert [t[k] for k in ('a','m','b')]==pytest.approx(np.quantile(s['costos_precios_cierre'],[.05,.5,.95]))
            assert t['m']>z['triangular']['m']
            assert s['costos_precios_cierre'][-1]==pytest.approx(s['costos_nominales'][-1])
            _,x=riesgo.muestras(b,{a['actividad']:0},seleccionar=[a['actividad']]); _,y=riesgo.muestras(b,{a['actividad']:10000},seleccionar=[a['actividad']]); assert np.array_equal(x,y)
    assert evidencia['backtest']['M34_enmendado']['n']==66
    assert evidencia['backtest']['M34_enmendado']['dentro_motor']==41
    assert evidencia['backtest']['M34_enmendado']['dentro_latente']==41


def test_tarifas_corte_y_ancla(monkeypatch):
    import puerto_lectura as P
    t={'EVENTO':[dict(EVE_NUM=i,EVE_EMP='E',EVE_PER=p) for i,p in enumerate(['2025-01','2025-06','2025-07'])], 'LINEA':[]}
    for i,q in enumerate([10,12,999]): t['LINEA'].append(dict(LIN_EVE=i,LIN_REC='FIJO',LIN_MTO=100,LIN_CU_DOC=q))
    t['LINEA'].append(dict(LIN_EVE=0,LIN_REC='EXTRA',LIN_MTO=40,LIN_CU_DOC=10))
    monkeypatch.setattr(P,'leer',lambda *args:t)
    f=HA.tarifas_cierre('no se lee','E','2025-01','2025-06',{'FIJO':'FIJO','EXTRA':'FIJO'})
    assert f=={('FIJO','2025-01'):1.2,('FIJO','2025-06'):1.,('EXTRA','2025-01'):1.2}
    ar=[dict(org_tipo='REC',origen='EXTRA',nivel='ACT',destino='A',monto=40),dict(org_tipo='REC',origen='NO_TARIFADO',nivel='ACT',destino='A',monto=999)]
    assert HA.ajustes_aristas(ar,'2025-01',f,{'EXTRA':'FIJO'})['A']==pytest.approx(8)
    ar[0]['nivel']='CEN'
    with pytest.raises(ValueError,match='directamente'): HA.ajustes_aristas(ar,'2025-01',f,{'EXTRA':'FIJO'})
    t['LINEA'][1]['LIN_CU_DOC']=0
    with pytest.raises(ValueError,match='tarifa positiva'): HA.tarifas_cierre('no se lee','E','2025-01','2025-06',{'FIJO':'FIJO','EXTRA':'FIJO'})


def test_publicacion_real_v4(evidencia):
    r=resultados.construir(LIBRO,periodo='2025-06'); b=r['planeamiento']
    assert b['riesgo']==evidencia['riesgo']
    assert b['huella']==c39.huella(b)
    assert not validar(r)
    fixture=json.loads((ROOT/'tests/datos/c39/ensambladora36_v4_riesgo.json').read_text())
    assert b==fixture

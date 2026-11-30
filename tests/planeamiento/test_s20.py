"""S20: oráculos independientes, sin editar aserciones heredadas."""
from copy import deepcopy
import json
from pathlib import Path
from importlib.util import find_spec
import numpy as np
import pytest
from openpyxl import Workbook,load_workbook
from planeamiento.pronostico import calibrar,evaluar,intervalos,PRODUCTOS,LANZAMIENTO
from planeamiento.calibracion_riesgo import demanda,matriz_psd,precios
from planeamiento.riesgo_c39 import validar_riesgo
from planeamiento.c39 import validar_bloque,huella
from planeamiento.proveedores.excel import escribir,ProveedorExcel
from planeamiento.montecarlo_calibrado import costos_actividad,simular_calibrado,_financiar
from planeamiento.optimizador import optimizar

ROOT=Path(__file__).resolve().parents[2]
requiere_cbc=pytest.mark.skipif(find_spec('pulp') is None,reason='requiere PuLP/CBC (certifica Claude)')


def _r1():
    reg=dict(actividad='ACT',inductor='H',metodo='REGRESION',n=30,fijo=100,variable_por_unidad=10,se_residual=5,r2_ajustado=.9,nivel='sustentado',triangular=None)
    tri=dict(actividad='TRI',inductor=None,metodo='TRIANGULAR',n=30,fijo=None,variable_por_unidad=None,se_residual=None,r2_ajustado=.1,nivel='débil',triangular=dict(a=10,m=20,b=40,fuente='P5/P50/P95 del costo mensual histórico'))
    return dict(version='R-1',calibracion=dict(desde='2023-01',hasta='2025-06',meses=30),rho_comun=.3,metodo_rho='juicio',actividades=[reg,tri],faltantes=['rho juicio: menos de 3 regresiones'])


def test_corte_temporal_y_prediccion():
    t=np.arange(36); y=20*np.exp(.01*t+.1*np.sin(2*np.pi*t/12)+.03*np.cos(4*np.pi*t/12))
    f=calibrar(y[:30]); y2=y.copy(); y2[30:]=1e8
    f2=calibrar(y2[:30]); assert f['lam']==f2['lam']; assert np.array_equal(f['log_media'],f2['log_media'])
    assert max(f['origenes'])==29 and min(f['origenes'])>=6
    assert evaluar(y,f)['wape_ridge']<.05
    lo,md,hi=intervalos(f); assert (lo<=md).all() and (md<=hi).all()


def test_lanzamiento_y_correlacion():
    rng=np.random.default_rng(9); y={p:np.exp(2+.01*np.arange(36)+rng.normal(0,.12,36)) for p in PRODUCTOS}
    y[PRODUCTOS[-1]][:18]=0
    f,raw,corr,filas=demanda(y)
    assert len(f[PRODUCTOS[-1]]['residuos'])==12
    assert all(r['n']==11 for r in filas if PRODUCTOS[-1] in r['parametro'])
    assert np.linalg.eigvalsh(corr).min()>=0 and np.allclose(np.diag(corr),1)


@pytest.mark.parametrize('mutacion',['sigma','tri','rho','nivel','corte','juicio','duplicado'])
def test_contrato_r1_rechaza(mutacion):
    r=_r1(); a=r['actividades'][0]; b=r['actividades'][1]
    if mutacion=='sigma': a['se_residual']=0
    if mutacion=='tri': b['triangular']['a']=50
    if mutacion=='rho': r['rho_comun']=float('nan')
    if mutacion=='nivel': a['nivel']='débil'
    if mutacion=='corte': r['calibracion']['meses']=29
    if mutacion=='juicio': r['faltantes']=[]
    if mutacion=='duplicado': r['actividades'].append(a)
    with pytest.raises(ValueError): validar_riesgo(r)


def test_r1_c39_huella_excel(tmp_path):
    b=json.loads((ROOT/'tests/datos/c39/ensambladora_2025-03.json').read_text()); original=deepcopy(b)
    assert validar_bloque(b)==original
    b['riesgo']=_r1()
    with pytest.raises(ValueError,match='huella'): validar_bloque(b)
    b['huella']=huella(b); assert validar_bloque(b)==b
    p=tmp_path/'c39.xlsx'; escribir(p,b); assert ProveedorExcel(p).leer()==b


def test_m34_normal_triangular_y_reproducibilidad():
    n=10000; r=_r1(); rng=np.random.default_rng(123); v={'ACT':np.full((n,2),3.)}
    a=costos_actividad(r,v,rng,n,2); b=costos_actividad(r,{'ACT':np.full((n,2),8.)},np.random.default_rng(123),n,2)
    assert np.allclose(b['ACT']-a['ACT'],50)
    assert np.array_equal(b['TRI'],a['TRI'])
    assert abs(a['ACT'].mean()-130)<.15
    assert abs(a['ACT'].std()-5)<.15
    assert a['TRI'].min()>=10 and a['TRI'].max()<=40
    assert abs(a['TRI'].mean()-70/3)<.2
    assert np.corrcoef(a['ACT'].ravel(),a['TRI'].ravel())[0,1]>.2


def test_credito_frances_no_anticipado():
    p=dict(caja_inicial=20,caja_min=0,tem=.012)
    pre,fin,l,i=_financiar(np.array([[-25.,100.]]),p)
    assert pre[0,0]==-5 and l[0,0]==1000 and fin[0,0]==995 and i[0,0]==0
    from planeamiento.finanzas import deuda
    assert i[0,1]==pytest.approx(12); assert fin[0,1]==pytest.approx(1095-deuda(1000,.012,12)[0]['cuota'])


def test_simulacion_y_covarianza():
    fs=[dict(log_media=np.log([10.]*6),phi=.45,sigma=.12) for _ in PRODUCTOS]
    p=dict(nombres=['MP'],ultimo=np.array([2.]),deriva=np.array([0.]),sigma=np.array([.03]),correlacion=np.eye(1),beta_tc=np.array([0.]),tc_sigma=.01,tc_deriva=0.)
    plan=dict(precios_venta=[20]*4,material_por_unidad=[[1.]]*4,inductor_por_unidad={'ACT':[1]*4},caja_inicial=100,caja_min=20,cobros_apertura=[0,0],cxp_apertura=0,tem=.012,deuda=[],depreciacion=0)
    r=simular_calibrado(fs,np.eye(4),p,_r1(),plan,n=10000)
    assert r==simular_calibrado(fs,np.eye(4),p,_r1(),plan,n=10000)
    assert np.allclose(sum(np.array(x) for x in r['aporte'].values()),1)
    assert [x['n'] for x in r['convergencia']]==[2000,5000,10000]
    assert min(r['caja']['p10'])>=20
    assert max(r['prob_caja'])>0

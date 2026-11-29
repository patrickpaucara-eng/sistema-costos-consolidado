"""Oráculos S13–S14; PuLP/CBC es el solver de aceptación."""
from copy import deepcopy
from datetime import datetime,timedelta
import json
from pathlib import Path
import pytest
from importlib.util import find_spec

requiere_cbc = pytest.mark.skipif(find_spec("pulp") is None, reason="requiere PuLP/CBC (certifica Claude)")
from openpyxl import load_workbook
from planeamiento.proveedores import proveedor
from planeamiento.proveedores.excel import escribir, ProveedorExcel
from planeamiento.optimizador import optimizar
from planeamiento.red_productiva import planificar_red
from planeamiento.caso_red_ensambladora import ensayo_carro
from test_s10 import escenario


def referencia():
    """Publicación exacta de A conservada en S8."""
    raiz=Path(__file__).resolve().parents[2]
    p=raiz/'tests/datos/c39/ensambladora_2025-03.json'
    return p if p.exists() else raiz/'docs/planeamiento/evidencias/sesion8/C39_ENSAMBLADORA_REFERENCIA.json'


def acoplar(red, T=2):
    """Apertura común; las entregas del ensayo serán ventas externas V3."""
    r=deepcopy(red)
    ventas=[]
    for k,v in r['entregas'].items():
        if sum(v):
            assert v[-1]==sum(v)
            ventas.append(dict(id='V-'+k,producto=k,cantidad=v[-1],receta={k:1},
                actividades={},precio_total=100,costo_venta_a=52,pago_operativo=0,
                entrega=0,multa=0,cobranza=[(0,1)],ventana=[0]))
            v[-1]=0
    return dict(activar_s14=True,T=T,M=100000,caja_inicial=r['caja_inicial'],caja_min=0,ordenes=ventas,
        capacidad={k:[len(v)]+[0]*(T-1) for k,v in r['capacidad'].items()},
        materiales={k:dict(inicial=v,llegadas=[sum(r['llegadas'][k])]+[0]*(T-1),
            limite_compra=0,precio_compra_a=0) for k,v in r['stock'].items()},
        cobros_externos=[sum(r['cobros'])]+[0]*(T-1),pagos_externos=[sum(r['pagos'])]+[0]*(T-1),red_cercana=r)


def test_proveedores_equivalentes(tmp_path):
    b=proveedor('a',referencia()).leer()
    x=tmp_path/'c39.xlsx'
    escribir(x,b)
    assert proveedor('excel',x).leer()==b==proveedor('json',referencia()).leer()
    assert proveedor('excel',x).leer()['huella']==b['huella']


def test_excel_hoja_ausente(tmp_path):
    b=proveedor('a',referencia()).leer()
    x=tmp_path/'c39.xlsx'
    escribir(x,b)
    w=load_workbook(x)
    del w['ordenes_abiertas']
    w.save(x)
    assert 'Excel: falta hoja ordenes_abiertas' in ProveedorExcel(x).leer()['faltantes']


def test_excel_no_formula(tmp_path):
    x=tmp_path/'c39.xlsx'
    escribir(x,proveedor('a',referencia()).leer())
    w=load_workbook(x)
    w['capacidad']['D2']='=1+2'
    w.save(x)
    with pytest.raises(ValueError,match='fórmula'):
        ProveedorExcel(x).leer()


@requiere_cbc
def test_prestamo_habilita_red_y_frontera():
    """35 pagos antes del cobro; caja 20, sin cobro intermedio: préstamo mínimo 20."""
    r=escenario()
    r['cobros']=[0]*6
    d=acoplar(r)
    assert optimizar(d)['estado']=='Infeasible'
    d['perfiles']=[dict(id='P',multiplo=10,limite=[30,0],coef=[(1,.1)])]
    s=optimizar(d)
    assert s['estado']=='Optimal'
    assert s['prestamos']['0:P']==20
    assert s['caja']==pytest.approx([105,83])
    assert s['utilidad']==pytest.approx(46)
    assert s['inventario']['CARRO:0']==0
    assert s['red']['horas']=={'R1':2,'R2':1,'R3':1}


@requiere_cbc
def test_frontera_producto_para_venta_lejana():
    d=acoplar(escenario())
    d['red_cercana']['cobros']=[0,0,15,0,0,0]
    d['cobros_externos']=[15,0]
    d['ordenes'][0]['ventana']=[1]
    d['ordenes'][0]['entrega']=1
    s=optimizar(d)
    assert s['estado']=='Optimal'
    assert s['inventario']['CARRO:0']==1 and s['inventario']['CARRO:1']==0
    assert s['caja']==pytest.approx([0,100])


@requiere_cbc
def test_carro_fisico_y_financiero():
    b=proveedor('a',referencia()).leer()
    red,_=ensayo_carro(b)
    fisico=planificar_red(red)
    d=acoplar(red,1)
    d['ordenes'][0].update(precio_total=25000,costo_venta_a=21416.97375)
    s=optimizar(d,tiempo=30)
    assert s['estado']=='Optimal'
    assert len(s['red']['programacion'])==9
    def fin(p):
        return sum(v['inicio']+next(l['duracion'] for l in red['lotes'] if l['id']==v['id']) for v in p)
    assert fin(s['red']['programacion'])==fin(fisico['programacion'])
    assert s['utilidad']==pytest.approx(3583.02625)
    assert s['caja']==pytest.approx([25010])


@requiere_cbc
def test_no_duplica_capacidad_materiales_pago():
    d=acoplar(escenario())
    d['capacidad']['R1'][0]=1
    assert optimizar(d)['estado']=='Infeasible'
    d=acoplar(escenario())
    d['ordenes'][0]['pago_operativo']=1
    with pytest.raises(ValueError,match='duplica'):
        optimizar(d)


@requiere_cbc
def test_elige_atrasar_o_financiar_segun_prioridad_v3():
    """Sin 15 de liquidez usa V3 lejano; con préstamo, cumple en cercano."""
    red=escenario()
    red['cobros']=[0]*6
    d=acoplar(red)
    o=d['ordenes'][0]
    o.update(ventana=[0,1],cercana_red=True,receta={'AL':2},multa=3,pago_operativo=[0,35],
             actividades={'F':{'R1':2},'M':{'R2':1},'C':{'R3':1}})
    for r,h in [('R1',2),('R2',1),('R3',1)]:
        d['capacidad'][r][1]=h
    tarde=optimizar(d)
    assert tarde['programacion']=={'V-CARRO':1}
    assert tarde['red']['programacion']==[]
    assert tarde['caja']==pytest.approx([20,82])
    assert tarde['utilidad']==45
    d['perfiles']=[dict(id='P',multiplo=10,limite=[30,0],coef=[(1,.1)])]
    a_tiempo=optimizar(d)
    assert a_tiempo['programacion']=={'V-CARRO':0}
    assert a_tiempo['prestamos']['0:P']==20
    assert len(a_tiempo['red']['programacion'])==3
    assert a_tiempo['utilidad']==46

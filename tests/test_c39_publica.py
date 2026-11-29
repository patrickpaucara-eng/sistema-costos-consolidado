"""Contrato C39 y vistas servidas por API, sin navegador."""
import copy,json,threading,shutil
from pathlib import Path
from urllib.request import urlopen,Request
import pytest
from reyna_local import resultados,c39,decidir
from reyna_local.contrato import validar
from reyna_local.capacidad import escenario
from reyna_local.pedido import cotizar_componentes
from reyna_local.niveles import _leer

ROOT=Path(__file__).resolve().parents[1]; LIBRO=ROOT/'casos/libros/ensambladora.xlsx'; FIXTURE=ROOT/'tests/datos/c39/ensambladora_2025-03.json'
@pytest.fixture(scope='module')
def marzo(): return resultados.construir(LIBRO,periodo='2025-03')

def test_c39_fixture(marzo):
    b=marzo['planeamiento']; assert b==json.loads(FIXTURE.read_text()); assert not validar(marzo); assert b['huella']==c39.huella(b)
    mal=copy.deepcopy(b); mal['capacidad'][0]['libre_h']+=1; mal['huella']=c39.huella(mal); assert c39.validar(mal)
    mal=copy.deepcopy(b); mal['recetas'].append(dict(producto='A',insumo='A',tipo='COMPONENTE',cantidad=1,merma=0,fuente='COMPONENTE')); mal['huella']=c39.huella(mal); assert any('ciclo' in x for x in c39.validar(mal))

def test_k5_mano(marzo):
    r=decidir.producir_o_tercerizar(marzo,8,9000,componente='MOTOR_D1')
    assert r['costo_producir']==64775.72 and r['costo_comprar']==72000 and r['ahorro_tercerizar']==-7224.28
    assert r['estado']=='CALCULADA' and r['decision']=='producir' and r['horas_liberadas']['ARMAR_MOT']>0

@pytest.mark.parametrize('horas,recurrente,esperado,precio',[(15,False,'CAPACIDAD_LIBRE',100),(30,False,'CAPACIDAD_RESTRINGIDA',150),(30,True,'RECURRENTE',200)])
def test_c44_mano(horas,recurrente,esperado,precio):
    # CAP 50, comprometidas 30; OT A: 10 h, MC 50; OT B: 20 h, MC 200.
    r={'planeamiento':{'periodo_base':'2025-03','capacidad':[dict(actividad='A',recurso=None,periodo='2025-03',libre_h=20)],'ordenes_abiertas':[dict(ot='A',pendiente_h={'A':10}),dict(ot='B',pendiente_h={'A':20})]},'costos_relevantes':{'costo_ot':{'A':dict(ingreso=150,variable=100),'B':dict(ingreso=500,variable=300)}}}
    out=escenario(r,{'A':horas},100,200,recurrente); assert out['escenario']==esperado and out['precio_minimo']==precio


def test_mototaxi_y_api(marzo,tmp_path):
    from reyna_local.__main__ import ReynaServer
    from openpyxl import load_workbook
    ot=next(x for x in marzo['objetos'] if x['producto']=='MOTOTAXI_D1'); q=ot['cantidad']; rec=[x for x in marzo['planeamiento']['recetas'] if x['producto']==ot['producto']]
    pedido=dict(producto=ot['producto'],componentes=[[x['insumo'],x['cantidad']*q] for x in rec if x['tipo']=='COMPONENTE'],actividades={x['insumo']:x['cantidad']*q for x in rec if x['tipo']=='ACTIVIDAD'},materiales={x['insumo']:x['cantidad']*q for x in rec if x['tipo']=='MATERIAL'},recurrente=True)
    quote=cotizar_componentes(LIBRO,marzo,_leer(LIBRO,['MEDIDA'])['MEDIDA'],pedido)
    # Comparación con costo producción normal; diferencia documentada de precio de entradas y estándar/historia.
    real=ot['md']+ot['mod']+ot['cif']; assert abs(quote['costo_abc']-real)/real<.05
    assert quote['horas']['ARMAR_MOT']>0 and quote['horas']['FUNDIR']>0 and quote['capacidad']['precio_minimo']==quote['costo_abc']
    (tmp_path/'resultados').mkdir(); (tmp_path/'libros').mkdir(); dest=tmp_path/'libros/ensambladora.xlsx'; shutil.copyfile(LIBRO,dest)
    wb=load_workbook(dest); cols={c.value:c.column for c in wb['PERIODO'][1]};
    for row in wb['PERIODO'].iter_rows(min_row=2):
        if row[0].value=='2025-03': row[4].value='C'
    wb.save(dest); wb.close()
    (tmp_path/'resultados/ensambladora_2025-03_REAL.json').write_text(json.dumps(marzo,allow_nan=False))
    s=ReynaServer(tmp_path,0); th=threading.Thread(target=s.serve_forever,daemon=True); th.start()
    try:
        url=f'http://127.0.0.1:{s.server_port}'
        with urlopen(url+'/api/resultados?empresa=ensambladora&periodo=2025-03&sintesis=REAL',timeout=30) as res: r=json.load(res)
        assert r['componentes']['consumos'][0]['traza'] and r['variantes'] and r['inductores_propuestos']
        req=Request(url+'/api/pedido/cotizar',data=json.dumps(dict(pedido,empresa='ensambladora',periodo='2025-03')).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=30) as res: out=json.load(res)
        assert out['costo_abc']==quote['costo_abc']
    finally: s.shutdown();th.join();s.server_close()


def test_guia_servitec():
    from reyna_local.cotizador import cotizar
    r=json.loads((ROOT/'datos/resultados/segundo_2025-08_REAL.json').read_text()); ms=_leer(ROOT/'casos/libros/segundo.xlsx',['MEDIDA'])['MEDIDA']
    for acts,mat,precio,ct,obj,brecha in [({'DES':40,'BOB':100,'PRU':20},{'MAT_COBRE':29.4},0,4059.71,0,4059.71),({'DES':40,'BOB':100,'PRU':20},{'MAT_COBRE':29.4},6000,4059.71,4200,-140.29),({'DES':20,'BOB':50,'PRU':10},{'MAT_COBRE':14.7},0,2029.85,0,2029.85),({'BOB':10},{},0,172.73,0,172.73),({'DES':5,'PRU':10},{},1000,276.36,700,-423.64)]:
        x=cotizar(r,ms,acts,mat,precio,.3); assert (x['costo_pedido'],x['costo_objetivo'],x['brecha'])==(ct,obj,brecha)

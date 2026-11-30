"""M34: contrato, simulación, API de lectura y cotizador. Sin solver ni navegador."""
import copy,json,shutil,threading
from pathlib import Path
from urllib.request import urlopen,Request
import numpy as np
import pytest
from reyna_local import c39,riesgo,resultados,pedido
from reyna_local.contrato import validar
from reyna_local.niveles import _leer

ROOT=Path(__file__).resolve().parents[1]
LIBRO=ROOT/'casos/libros/ensambladora_36m.xlsx'
FIXTURE=ROOT/'tests/datos/c39/ensambladora36_riesgo.json'

@pytest.fixture(scope='module')
def junio(): return resultados.construir(LIBRO,periodo='2025-06')

def test_c39_11(junio):
    b=junio['planeamiento']; assert b==json.loads(FIXTURE.read_text()); assert not validar(junio)
    z=b['riesgo']; assert z['calibracion']==dict(desde='2023-01',hasta='2025-06',meses=30)
    assert len(z['actividades'])==11 and sum(x['metodo']=='REGRESION' for x in z['actividades'])>=3
    assert z['metodo_rho']==riesgo.METODO_RHO
    assert b['huella']==c39.huella(b)
    # B actual debe leer C39; no exige que el nuevo bloque esté instalado en B.
    from planeamiento.c39 import validar_bloque
    assert validar_bloque(b)==b

@pytest.mark.parametrize('campo,valor',[('se_residual',0),('variable_por_unidad',-1),('r2_ajustado',.69),('n',31),('fijo',float('inf'))])
def test_rechazo_regresion(junio,campo,valor):
    r=copy.deepcopy(junio); b=r['planeamiento']; f=next(a for a in b['riesgo']['actividades'] if a['metodo']=='REGRESION'); f[campo]=valor; b['huella']=c39.huella(b)
    assert validar(r)

def test_triangular_no_depende_volumen(junio):
    b=junio['planeamiento']['riesgo']; f=next(a for a in b['actividades'] if a['metodo']=='TRIANGULAR'); a=f['actividad']
    _,x=riesgo.muestras(b,{a:0},seleccionar=[a]); _,y=riesgo.muestras(b,{a:10000},seleccionar=[a]); assert np.array_equal(x,y)
    assert x.min()>=f['triangular']['a'] and x.max()<=f['triangular']['b']

def test_normal_responde_a_x(junio):
    b=junio['planeamiento']['riesgo']; f=next(a for a in b['actividades'] if a['metodo']=='REGRESION'); a=f['actividad']
    _,x=riesgo.muestras(b,{a:10},seleccionar=[a]); _,y=riesgo.muestras(b,{a:11},seleccionar=[a]); assert np.allclose(y-x,f['variable_por_unidad'])

def test_vista_y_cotizacion_http(junio,tmp_path):
    from reyna_local.__main__ import ReynaServer
    (tmp_path/'libros').mkdir(); (tmp_path/'resultados').mkdir(); shutil.copyfile(LIBRO,tmp_path/'libros/ensambladora36.xlsx')
    (tmp_path/'resultados/ensambladora36_2025-06_REAL.json').write_text(json.dumps(junio,allow_nan=False))
    ms=_leer(LIBRO,['MEDIDA'])['MEDIDA']; req=dict(empresa='ensambladora36',periodo='2025-06',producto='MOTOR_D1',componentes=[['CMP_MOTOR_D1',2]],actividades={},materiales={},recurrente=True)
    sin=copy.deepcopy(junio); sin['planeamiento'].pop('riesgo'); base=pedido.cotizar_componentes(LIBRO,sin,ms,req)
    s=ReynaServer(tmp_path,0); th=threading.Thread(target=s.serve_forever,daemon=True); th.start()
    try:
        url=f'http://127.0.0.1:{s.server_port}'
        with urlopen(url+'/api/resultados?empresa=ensambladora36&periodo=2025-06&sintesis=REAL',timeout=30) as res: r=json.load(res)
        v=r['costo_estocastico']; assert v==junio['costo_estocastico']; assert len(v['actividades'])==11; assert v['total']['p95']>=v['total']['p90']
        assert [x['rho'] for x in v['sensibilidad']]==[0,r['planeamiento']['riesgo']['rho_comun'],.6]; assert sum(x['aporte_varianza'] for x in v['actividades'])==pytest.approx(1)
        def post(body):
            q=Request(url+'/api/pedido/cotizar',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
            with urlopen(q,timeout=30) as res: return json.load(res)
        out=post(req); assert out['costo_pedido']==base['costo_pedido']; z=out['riesgo']; assert z['costo_p90']>=z['costo_p50']; assert 0<=z['prob_superar_cotizado']<=1; assert z['actividades']
        compra=post(dict(req,componentes=[dict(componente='CMP_MOTOR_D1',cantidad=2,fabricar=False)])); assert 'riesgo' not in compra
    finally: s.shutdown();th.join();s.server_close()


def test_asignacion_riesgo_sin_doble_costeo():
    # T(100,200,300) simétrica. La OT ocupa 10% del criterio del mes.
    f=dict(actividad='A',inductor=None,metodo='TRIANGULAR',n=6,fijo=None,variable_por_unidad=None,se_residual=None,r2_ajustado=.2,nivel='débil',triangular=dict(a=100,m=200,b=300,fuente='historia'))
    b=dict(version='R-1',calibracion=dict(desde='2025-01',hasta='2025-06',meses=6),rho_comun=0.,metodo_rho='juicio',actividades=[f],faltantes=['rho: juicio'])
    r=dict(empresa=dict(codigo='E'),planeamiento=dict(riesgo=b,tasas=[dict(actividad='A',inductor='A_H')]))
    ms=[dict(MED_NIVEL='OBJ',MED_EMP='E',MED_PER=p,MED_CRIT='A_H',MED_CAN=q) for p,q in [('2025-06',100),('2025-07',99999)]]
    z=riesgo.cotizar(r,ms,{'A':10},1000)
    assert z['actividades']['A']['fraccion']==.1
    assert z['costo_p50']==pytest.approx(1000,abs=.5)
    assert z['costo_p90']==pytest.approx(1000+.1*(300-(.1*200*100)**.5-200),abs=.5)
    assert z['prob_superar_cotizado']==pytest.approx(.5,abs=.025)
    assert riesgo.cotizar(r,ms,{'A':101},1000) is None
    assert riesgo.cotizar(r,ms,{'B':10},1000) is None
    assert riesgo.cotizar(r,ms[:1],{'A':10},1000)==z
    assert not riesgo.validar(b)
    assert riesgo.validar(dict(b,metodo_rho='estimado'))


def test_vista_malformada_rechazo(junio):
    r=copy.deepcopy(junio); r['costo_estocastico']['total']['p95']=0
    assert any('costo_estocastico' in s for s in validar(r))

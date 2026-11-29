"""Servidor único, publicación real A, PLAN de ensayo S8. CBC solo si instalado."""
import base64,json,threading,urllib.request,urllib.error
from pathlib import Path
import pytest
from reyna_local.__main__ import ReynaServer
from reyna_local.calculo_local import calcular
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture
def servicio(tmp_path):
    p=tmp_path; calcular(p,'2025-03','REAL','ensambladora')
    srv=ReynaServer(p,0); t=threading.Thread(target=srv.serve_forever); t.start()
    def req(a,datos=None,rol='gerente',**extra):
        b=dict(empresa='ensambladora',periodo='2025-03',rol=rol,datos=datos or {},**extra)
        q=urllib.request.Request(f'http://127.0.0.1:{srv.server_port}/api/plan/{a}',data=json.dumps(b).encode(),headers={'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(q) as r:return r.status, json.load(r) if a!='excel' else r.read()
        except urllib.error.HTTPError as e:return e.code,json.load(e)
    try:yield req,p
    finally:srv.shutdown();t.join();srv.server_close()

def plan():return base64.b64encode((ROOT/'docs/entrega/evidencias/PLAN_ENSAMBLADORA_C39_ENSAYO.xlsx').read_bytes()).decode()

def test_cargar_y_roles(servicio):
    req,p=servicio
    assert req('diagnostico')[0]==200
    assert req('cargar',rol='operario',plan_xlsx=plan(),modo_prueba=True)[0]==403
    assert req('cargar',plan_xlsx='not-valid',modo_prueba=True)[0]==422
    st,r=req('cargar',plan_xlsx=plan(),modo_prueba=True); assert st==200,r
    assert r['datos']['modo_prueba'] is True
    st,r=req('gerente');assert st==200 and r['datos']['propuesta'] is None
    rec=r['recursos'][0]
    assert req('operario',{'recurso':rec,'turno':0},rol='operario')[1]['datos']['texto']=='Sin instrucción aprobada'
    assert req('aprobar',{'id':'X','revision':0},rol='operario')[0]==403
    assert req('cargar',plan_xlsx=plan(),modo_prueba=True)[0] in (409,422)
    assert req('operario',{'recurso':'NO_EXISTE','turno':0},rol='operario')[0]==403
    assert req('gerente',actor='externo')[0]==422
    f=p/'resultados/ensambladora_2025-03_REAL.json'; original=f.read_bytes(); f.write_bytes(original+b' ')
    assert req('operario',{'recurso':rec,'turno':0},rol='operario')[0]==409
    f.write_bytes(original)
    assert req('gerente')[0]==200

def test_resolver_aprobar_cbc(request):
    pulp=pytest.importorskip('pulp',reason='PuLP no instalado: resolución, aprobación y exportación requieren CBC oficial')
    if not pulp.PULP_CBC_CMD().available(): pytest.skip('PuLP instalado, CBC oficial no disponible')
    req,_=request.getfixturevalue('servicio')
    if req('gerente')[0]!=200: assert req('cargar',plan_xlsx=plan(),modo_prueba=True)[0]==200
    st,r=req('inicial');assert st==200 and r['datos']['estado']=='Optimal',r
    st,r=req('gerente'); assert st==200; p=r['datos']['propuesta'];assert p
    rec=r['recursos'][0];assert req('aprobar',{'id':p['id'],'revision':p['revision']})[0]==200
    st,r=req('operario',{'recurso':rec,'turno':0},rol='operario');assert st==200 and r['datos']['instrucciones']==[] and r['datos']['texto']=='Datos de prueba: no ejecutar instrucciones'
    st,data=req('excel');assert st==200 and data.startswith(b'PK')

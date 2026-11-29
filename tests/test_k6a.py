from pathlib import Path
from decimal import Decimal as D
import json, threading, urllib.request
import pytest
from openpyxl import load_workbook
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, procesos
from reyna_local.__main__ import ReynaServer
ROOT=Path(__file__).resolve().parents[1]

def test_apertura_documentada(tmp_path):
    f=tmp_path/'ens.xlsx'; w=load_workbook(ROOT/'casos/libros/ensambladora_wip.xlsx'); sh=w['INV_PROCESO']
    for e,v,a in [('MD',600,1),('PD',200,.5),('CIF',100,.5)]: sh.append(['2024-12','PRC-ENS-FUNDICION-2025-01',v,'ENS',e,1,a])
    w.save(f); w.close(); prev=resultados.previos(f); h=P.leer_conceptos(f,R.CONSUME)
    for i in range(1,13):
        per=f'2025-{i:02d}'; _,ar,res=R.correr(h,dict(PER=per,EMP='ENS'),prev)
        for det in res['procesos'].values():
            r=det['resultado']; assert r['costo_a_distribuir']==pytest.approx(r['costo_final']+r['costo_terminadas']+r['perdida_anormal'],abs=.01)
            if i==1:
                assert sum(a['monto'] for a in ar if a['org_tipo']=='IPR')==D(900)
                assert r['unidades']['inicial']==1
                assert all(a['criterio']=='APERTURA_DOCUMENTADA' for a in ar if a['org_tipo']=='IPR')
                for e,x in r['elementos'].items(): assert x['costo_inicial']==pytest.approx({'MD':600,'PD':200,'CIF':100}.get(e,0))
                cfg=prev['COMPONENTES']['PROCESOS'][per][next(iter(res['procesos']))]
                pure=procesos.costear_objeto_proceso(cfg['objeto'],per,{e:x['costo_periodo'] for e,x in r['elementos'].items()},cfg['inv_inicial'],cfg['flujo'],{e:dict(avance_final=cfg['avances_final'].get(e) or (1 if e=='MD' else .5)) for e in r['elementos']},conjuntos=cfg['conjuntos'])['resultado']
                for k in ('costo_terminadas','costo_final','perdida_anormal'): assert r[k]==pytest.approx(pure[k],abs=.01)

def test_decidir_supuestos_api(tmp_path):
    d=tmp_path/'resultados'; d.mkdir(); (d/'demo_2025-03_REAL.json').write_text(json.dumps({'decidir':{'er_gerencial':{'productos':[{'producto':'P','cv_unitario':10,'cf_evitable':100}]}}}))
    server=ReynaServer(tmp_path,0); t=threading.Thread(target=server.serve_forever); t.start()
    try:
        b=dict(empresa='demo',periodo='2025-03',caso='tercerizar',producto='P',unidades=10,precio_compra=20,fraccion_fijo_evitable=.25,oportunidad_total=30)
        req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/decidir',data=json.dumps(b).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req) as resp: assert json.load(resp)['costo_producir']==155
    finally: server.shutdown(); t.join(); server.server_close()

"""Regresiones del cierre K2: energía documentada y ATR a través de API real."""
import json, threading
from pathlib import Path
from urllib.request import Request, urlopen
from collections import defaultdict
from openpyxl import load_workbook
import pytest
from reyna_local import resultados, atributos as A
from reyna_local.niveles import _leer
from reyna_local.__main__ import ReynaServer

ROOT=Path(__file__).resolve().parents[1]
LIBRO=ROOT/'casos/libros/ensambladora.xlsx'

@pytest.fixture(scope='module')
def marzo(): return resultados.construir(LIBRO,periodo='2025-03')

def test_energia_separada_por_fuente(marzo):
    t=_leer(LIBRO,['LINEA','EVENTO','MEDIDA','RECURSO']); periodos={x['EVE_NUM']:x['EVE_PER'] for x in t['EVENTO']}
    tot=defaultdict(float); horas=defaultdict(float)
    for x in t['LINEA']:
        if x['LIN_REC'] in ('ENE','ENE_VAR'): tot[periodos[x['LIN_EVE']],x['LIN_REC']]+=x['LIN_MTO']
    for x in t['MEDIDA']:
        if x['MED_NIVEL']=='OBJ' and x['MED_CRIT'].endswith('_H'): horas[x['MED_PER']]+=x['MED_CAN']
    for per,h in horas.items():
        assert tot[per,'ENE']==5500
        assert tot[per,'ENE_VAR']==pytest.approx(4*h,abs=.01)
    c=marzo['costos_relevantes']; assert not c['faltantes']; assert c['fracciones_recursos']['ENE']==0 and c['fracciones_recursos']['ENE_VAR']==1

def test_atr_integrado_api(marzo,tmp_path):
    # Caso sintético deliberado: ingeniería 2*x, historia 3*x, tres OT anteriores.
    (tmp_path/'libros').mkdir(); (tmp_path/'resultados').mkdir()
    dest=tmp_path/'libros/ensambladora.xlsx'; wb=load_workbook(LIBRO)
    for name,cols in [(A.HOJA_ATRIBUTO,A.COLUMNAS_ATRIBUTO),(A.HOJA_REGLA,A.COLUMNAS_REGLA),(A.HOJA_OBJETO_ATRIBUTO,A.COLUMNAS_OBJETO_ATRIBUTO)]:
        if name not in wb: wb.create_sheet(name).append(cols)
    wb[A.HOJA_ATRIBUTO].append(('MOTOR_NUEVO','X','Escala','u',0,1000,None,'SUPUESTO'))
    wb[A.HOJA_REGLA].append(('MOTOR_NUEVO','ARMAR_MOT','X',2,'INGENIERIA','Fixture independiente'))
    ms=_leer(LIBRO,['MEDIDA'])['MEDIDA']
    elegidas=[m for m in ms if m['MED_CRIT']=='ARMAR_MOT_H' and m['MED_NIVEL']=='OBJ' and str(m['MED_PER'])<='2025-03' and 'MOTOR_D1' in m['MED_DEST']]
    assert len(elegidas)==3
    for m in elegidas: wb[A.HOJA_OBJETO_ATRIBUTO].append((m['MED_DEST'],'MOTOR_NUEVO','X',m['MED_CAN']/3,'SUPUESTO'))
    for row in wb['PERIODO'].iter_rows(min_row=2):
        if row[0].value=='2025-03': row[4].value='C'
    wb.save(dest);wb.close()
    (tmp_path/'resultados/ensambladora_2025-03_REAL.json').write_text(json.dumps(marzo,allow_nan=False))
    s=ReynaServer(tmp_path,0); th=threading.Thread(target=s.serve_forever,daemon=True); th.start()
    try:
        pedido=dict(empresa='ensambladora',periodo='2025-03',componentes=[dict(componente='MOTOR_NUEVO',familia='MOTOR_NUEVO',cantidad=2,atributos={'X':10},credibilidad_k=5)],recurrente=True)
        req=Request(f'http://127.0.0.1:{s.server_port}/api/pedido/cotizar',data=json.dumps(pedido).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=60) as res: r=json.load(res)
        l=r['lineas'][0]; d=l['detalle']['ARMAR_MOT']; w=3/8; esperado=2*(w*30+(1-w)*20)
        assert r['estado']=='PRELIMINAR' and l['fuente']=='PRELIMINAR ATR'
        assert d['n']==3 and d['w']==w and r['horas']['ARMAR_MOT']==pytest.approx(esperado)
        tasa=next(x['tasa'] for x in marzo['planeamiento']['tasas'] if x['actividad']=='ARMAR_MOT')
        assert r['costo_abc']==pytest.approx(esperado*tasa,abs=.02)
        assert r['capacidad']['precio_minimo']==r['costo_abc']
    finally: s.shutdown();th.join();s.server_close()

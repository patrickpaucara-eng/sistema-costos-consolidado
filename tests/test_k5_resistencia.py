"""K5: límites de entrada, importación y conservación por promedio."""
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
from random import Random
import threading, json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import pytest
from openpyxl import load_workbook
from reyna_local import libro_dbd as B, procesos, resultados, calculo_local as C
from reyna_local.__main__ import ReynaServer
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'casos/libros/ensambladora_wip.xlsx'
def mutar(tmp_path, hoja, cambiar):
    w=load_workbook(BASE); cambiar(w[hoja]); f=tmp_path/'mutado.xlsx'; w.save(f); w.close(); return f
@pytest.mark.parametrize('col,val,err',[('IPR_AVA',1.5,'IPR_AVA'),('IPR_CAN',-1,'IPR_CAN'),('IPR_VAL',-1,'IPR_VAL')])
def test_wip_validador(tmp_path,col,val,err):
    f=mutar(tmp_path,'INV_PROCESO',lambda s:s.cell(2,[c.value for c in s[1]].index(col)+1,val))
    assert any(err in x for x in B.validar(f))
def test_duplicidad_cabecera(tmp_path):
    f=mutar(tmp_path,'LINEA',lambda s:s.cell(1,s.max_column+1,'LIN_CAN'))
    assert any('columnas repetidas' in x for x in B.validar(f))
def test_peps_importacion_y_motor(tmp_path):
    def cambio(s):
        row={'PAR_COD':' metodo_proceso ','PAR_VAL':'PEPS','PAR_EMP':'*'}; s.append([row.get(c.value) for c in s[1]])
    f=mutar(tmp_path,'PARAMETRO',cambio)
    assert any('solo PROMEDIO' in e for e in B.validar(f))
    with pytest.raises(ValueError,match='solo PROMEDIO'): resultados.previos(f)
@pytest.mark.parametrize('xml',[b'<worksheet><dimension ref="A1:XFD1048576"/></worksheet>', b'<worksheet><dimension ref="A1:A1"/><sheetData><row r="900000"><c r="A900000"/></row></sheetData></worksheet>'])
def test_xlsx_dimension_real_y_declarada(tmp_path,xml):
    f=tmp_path/'mal.xlsx'
    with ZipFile(f,'w') as z: z.writestr('xl/worksheets/sheet1.xml',xml)
    assert any('límites' in e for e in B.validar(f))
def test_xlsx_rechaza_macros(tmp_path):
    f=tmp_path/'mal.xlsx'
    with ZipFile(f,'w') as z: z.writestr('xl/vbaProject.bin',b'x')
    assert any('sin macros' in e for e in B.validar(f))
def test_api_rechaza_json_repetido_y_xlsx(tmp_path):
    s=ReynaServer(tmp_path,0); t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:
        for path, data, tipo, status in [('/api/calcular?sintesis=REAL&periodo=2025-03',b'{"x":1,"x":2}','application/json',400),('/api/calcular?sintesis=REAL&periodo=2025-03',b'{"x":{"a":1,"a":2}}','application/json',400),('/api/libros',b'no es zip','application/octet-stream',422)]:
            with pytest.raises(HTTPError) as e: urlopen(Request(f'http://127.0.0.1:{s.server_port}'+path,data=data,headers={'Content-Type':tipo}),timeout=10)
            assert e.value.code==status and 'error' in json.load(e.value)
        assert not list((tmp_path/'libros').glob('*.xlsx'))
    finally: s.shutdown();t.join();s.server_close()
@pytest.mark.parametrize('u,e',[(dict(iniciadas=True,terminadas=1),{'MD':dict(costo_periodo=2,avance_final=1)}),(dict(iniciadas=1,terminadas=1),{'MD':dict(costo_periodo=-2,avance_final=1)}),(dict(iniciadas=1e308,recibidas=1e308,terminadas=1e308,final=1e308),{'MD':dict(costo_periodo=2,avance_final=1)})])
def test_proceso_rechaza_invalidos(u,e):
    with pytest.raises(ValueError): procesos.costear_proceso(u,e)
def test_1000_procesos_con_oraculo_independiente():
    rng=Random(20261129)
    for _ in range(1000):
        t=rng.randint(1,10000); f=rng.randint(0,10000); a=rng.randint(0,100); n=rng.randint(0,100); ini=rng.randint(0,t); avances={e:rng.randint(1,100)/100 for e in ('MD','PD','CIF')}
        u=dict(inicial=ini,iniciadas=t+f+a+n-ini,terminadas=t,final=f,perdida_anormal=a,perdida_normal=n)
        el={e:dict(costo_inicial=rng.randint(0,100000)/100 if ini else 0,costo_periodo=rng.randint(1,10000000)/100,avance_final=av) for e,av in avances.items()}
        r=procesos.costear_proceso(u,el); esperado={k:D(0) for k in ('costo_terminadas','costo_final','perdida_anormal')}
        for e,v in el.items():
            av=D(str(avances[e])); tasa=(D(str(v['costo_inicial']))+D(str(v['costo_periodo'])))/(D(t)+D(f)*av+D(a))
            for k,q in zip(esperado,(D(t),D(f)*av,D(a))): esperado[k]+=q*tasa
        for k,v in esperado.items(): assert r[k]==pytest.approx(float(v),abs=1e-7)
        c=resultados.cuadre_proceso(r); assert sum(D(str(c[k])) for k in esperado)+D(str(c['ajuste_redondeo']))==D(str(c['costo_a_distribuir']))
def test_cuadre_no_modifica_original():
    r=dict(costo_a_distribuir=10.005,costo_terminadas=3.335,costo_final=3.335,perdida_anormal=3.335)
    anterior=r.copy(); c=resultados.cuadre_proceso(r)
    assert r==anterior and sum(D(str(c[k])) for k in ('costo_terminadas','costo_final','perdida_anormal','ajuste_redondeo'))==D('10.01')
def test_apertura_ajena_a_periodo_rechazada(tmp_path):
    f=mutar(tmp_path,'INV_PROCESO',lambda s:s.cell(2,[c.value for c in s[1]].index('IPR_PER')+1,'2024-12'))
    with pytest.raises(ValueError,match='fuera de PERIODO'): resultados.previos(f)
def test_restaurar_version_corrupta_no_pisa_actual(tmp_path):
    d=tmp_path/'libros'; v=d/'_versiones';v.mkdir(parents=True); actual=d/'x.xlsx';actual.write_bytes(BASE.read_bytes()); version='x__20261129-120000.xlsx'; (v/version).write_bytes(b'corrupto')
    antes=actual.read_bytes()
    with pytest.raises(ValueError,match='Versión inválida'): C.restaurar(tmp_path,'x',version)
    assert actual.read_bytes()==antes and len(list(v.iterdir()))==1

def test_dimension_subdeclarada_no_silencia_celdas(tmp_path):
    f=tmp_path/'mal.xlsx'
    with ZipFile(f,'w') as z: z.writestr('xl/worksheets/sheet1.xml',b'<worksheet><dimension ref="A1:A1"/><sheetData><row r="2"><c r="A2"/></row></sheetData></worksheet>')
    assert any('fuera de la dimensión' in e for e in B.validar(f))

def test_flujo_no_cachea_ruta_mutable(tmp_path,monkeypatch):
    from reyna_local import flujo
    f1=tmp_path/'a.xlsx';f2=tmp_path/'b.xlsx'; f1.write_bytes(BASE.read_bytes());f2.write_bytes(BASE.read_bytes())
    monkeypatch.setattr(flujo,'_cache',{})
    monkeypatch.setattr(flujo,'faltantes',lambda _:[]);monkeypatch.setattr(flujo,'ajustes_compra',lambda *args:([],[],[]));monkeypatch.setattr(flujo,'_centros_com',lambda _:[])
    assert flujo.preparar(f1)==str(f1)
    f1.write_bytes(b'mutado')
    assert flujo.preparar(f2)==str(f2)

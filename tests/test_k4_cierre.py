"""K4: regresiones operativas, únicamente promedio ponderado."""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
import json
import threading
from urllib.request import Request, urlopen

import pytest
from openpyxl import load_workbook
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import decidir, niveles, resultados
from reyna_local.carga_conjunta import explotar
from reyna_local.__main__ import ReynaServer

ROOT = Path(__file__).resolve().parents[1]
LIBRO = ROOT/'tests/datos/oraculo_niveles/NIVELES_dos_niveles.xlsx'
ORDEN = 'OT-NIV-CHA-2026-01'

def copiar(tmp_path, modificar):
    wb=load_workbook(LIBRO); modificar(wb); dest=tmp_path/'caso.xlsx'; wb.save(dest); wb.close(); return dest

def poner(wb, hoja, **valores):
    w=wb[hoja]; cab=[c.value for c in w[1]]; w.append([valores.get(c) for c in cab])

def test_peps_no_seleccionable_en_libro(tmp_path):
    f=copiar(tmp_path,lambda w:poner(w,'PARAMETRO',PAR_COD='METODO_PROCESO',PAR_VAL='PEPS',PAR_EMP='*'))
    with pytest.raises(R.Rechazo,match='solo PROMEDIO'): resultados.previos(f)


def test_wip_sin_t18_motor_real(tmp_path):
    def modificar(w):
        for hoja in ('EVENTO','LINEA','KARDEX'):
            for i in range(w[hoja].max_row,1,-1):
                if w[hoja].cell(i,1).value in (4,5): w[hoja].delete_rows(i)
        cab=[c.value for c in w['OBJETO'][1]]
        for nombre in ("IPR_CAN","IPR_AVA"): w["INV_PROCESO"].cell(1,w["INV_PROCESO"].max_column+1,nombre)
        w['OBJETO'].cell(2,cab.index('OBJ_TIPO')+1,'PROCESO')
        for ele,ava in [('MD',1),('PD',.5),('CIF',.5)]:
            poner(w,'INV_PROCESO',IPR_OBJ=ORDEN,IPR_PER='2026-01',IPR_EMP='NIV',IPR_ELE=ele,IPR_CAN=8,IPR_AVA=ava)
    f=copiar(tmp_path,modificar); prev=resultados.previos(f)
    assert prev['COMPONENTES']['PRODUCTORES']['2026-01'][ORDEN]==[]
    h=P.leer_conceptos(f,R.CONSUME); sal,ar,res=R.correr(h,dict(PER='2026-01',EMP='NIV'),prev)
    proc=res['procesos'][ORDEN]['resultado']
    assert proc['metodo']=='PROMEDIO' and proc['unidades']['terminadas']==0 and proc['unidades']['perdida_anormal']==2
    # Oráculo independiente: MD 1000, PD 800, CIF 250, sin transferencias.
    # 8 unidades al 100% MD y 50% conversión; 2 anormales completas.
    assert proc['costo_final']==pytest.approx(1000*8/10+1050*4/6,abs=.01)
    assert proc['perdida_anormal']==pytest.approx(1000*2/10+1050*2/6,abs=.01)
    assert not [a for a in ar if a['etapa']=='K1']
    assert sum(a['monto'] for a in ar if a['etapa']=='K1_PERDIDA')==pytest.approx(D('550'),abs=D('.01'))


def test_ratio_no_se_convierte_a_uno():
    t={'OBJETO':[dict(OBJ_NUM='P',OBJ_TIPO='PROCESO',OBJ_PRO='F',OBJ_CAN=2)],'PRODUCTO_PT':[dict(PPT_PRO='F',PPT_REC='C',PPT_UPT=0)],'COMPONENTE':[]}
    with pytest.raises(R.Rechazo,match='PPT_UPT'): niveles._configurar_procesos(t,{'2025-03':{'P':{'C':D(2)}}},'UNIDADES','X')


def datos():
    return {'costos_relevantes':{'costos_unitarios':[dict(producto='C',variable=10,fijo_especifico=20,completo=30)],'totales':{'C':{'fijo_especifico':100}},'horas_unitarias':{'C':{'A':2,'B':3}}}}

@pytest.mark.parametrize('precio,fijo,trans,op,lim,comp',[(14,.25,5,0,6,10),(9,.25,5,0,10,10),(14,1,5,0,10,10),(14,0,15,2,10,6),(14,.5,5,1,8,8)])
def test_mezcla_vs_enumeracion(precio,fijo,trans,op,lim,comp):
    r=decidir.optimizar_mezcla_componente(datos(),'C',10,precio,max_comprar=comp,fraccion_fijo_evitable=fijo,costo_transicion=trans,oportunidad_unitaria=op,horas_disponibles={'A':lim*2,'B':lim*3})
    c=lambda x:(10+op)*x+precio*(10-x)+(100*fijo if x else 0)+(trans if x<10 else 0)
    x=min(range(10-comp,lim+1),key=lambda x:(c(x),-x))
    assert (r['fabricar'],r['comprar'],r['costo_relevante'],r['estado'])==(x,10-x,c(x),'CALCULADA')


def test_mezcla_infactible_y_preliminar():
    assert decidir.optimizar_mezcla_componente(datos(),'C',10,14,max_fabricar=4,max_comprar=5)['estado']=='INFACTIBLE'
    assert decidir.optimizar_mezcla_componente(datos(),'C',10,14,horas_disponibles={'A':12})['estado']=='PRELIMINAR'
    with pytest.raises(ValueError): decidir.optimizar_mezcla_componente(datos(),'C',10.2,14)


def test_mezcla_api_http(tmp_path):
    (tmp_path/'resultados').mkdir(); (tmp_path/'resultados/x_2025-03_REAL.json').write_text(json.dumps(datos()))
    s=ReynaServer(tmp_path,0); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
    try:
        body=dict(empresa='x',periodo='2025-03',caso='mezcla_componente',producto='C',unidades=10,precio_compra=14,horas_disponibles={'A':12,'B':18},fraccion_fijo_evitable=.25,costo_transicion=5)
        req=Request(f'http://127.0.0.1:{s.server_port}/api/decidir',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=10) as res: r=json.load(res)
        # 6 fabricación, 4 compras: 60+56+25+5=146 > compra íntegra 145.
        assert (r['fabricar'],r['comprar'],r['costo_relevante'])==(0,10,145)
    finally: s.shutdown();t.join();s.server_close()

@pytest.mark.parametrize('demanda,ratio,q',[(-1,1,1),(float('nan'),1,1),(1,0,1),(1,1,-1)])
def test_carga_conjunta_rechaza_datos_invalidos(demanda,ratio,q):
    with pytest.raises(ValueError): explotar({'P':[dict(tipo='ACTIVIDAD',insumo='A',cantidad=q,merma=0)]},{'C':('P',ratio)},{'C':demanda})


def test_c44_sobrecompromiso_no_publica_piso():
    from reyna_local.capacidad import escenario
    r={'planeamiento':{'periodo_base':'2025-03','capacidad':[dict(actividad='A',recurso=None,periodo='2025-03',practica_h=10,comprometida_h=20,libre_h=0)],'ordenes_abiertas':[dict(ot='X',pendiente_h={'A':20})]},'costos_relevantes':{'costo_ot':{'X':dict(ingreso=200,variable=100)}}}
    v=escenario(r,{'A':5},20,40)
    assert v['precio_minimo'] is None and any('sobrecomprometida' in f for f in v['faltantes'])
    # El costo completo recurrente sigue siendo referencia, no confirmación de capacidad.
    assert escenario(r,{'A':5},20,40,True)['precio_minimo']==40


def test_atr_generico_api_no_mira_futuro(tmp_path):
    """Mismo libro y resultado de agosto; un hecho de septiembre no cambia cotización."""
    (tmp_path/'libros').mkdir(); (tmp_path/'resultados').mkdir()
    dest=tmp_path/'libros/segundo.xlsx'; wb=load_workbook(ROOT/'casos/libros/segundo.xlsx')
    wb.save(dest); wb.close()
    (tmp_path/'resultados/segundo_2025-08_REAL.json').write_bytes((ROOT/'datos/resultados/segundo_2025-08_REAL.json').read_bytes())
    s=ReynaServer(tmp_path,0); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
    try:
        body=dict(empresa='segundo',familia='REB',producto='REB',cliente='Prueba temporal',fecha_requerida='2026-12-15',precio_mercado=3000,margen_objetivo=.2,items=[dict(kw=15,polos=4,trifasico=1)])
        def cotizar():
            req=Request(f'http://127.0.0.1:{s.server_port}/api/pedido/cotizar',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
            with urlopen(req,timeout=30) as res: return json.load(res)
        anterior=cotizar()
        wb=load_workbook(dest)
        poner(wb,'PERIODO',PER_COD='2025-09',PER_EMP='SRV',PER_INI=20250901,PER_FIN=20250930,PER_EST='A')
        poner(wb,'OBJETO',OBJ_NUM='OT-FUTURA',OBJ_EMP='SRV',OBJ_PRO='REB',OBJ_CAN=1,OBJ_EST='T',OBJ_FEC_TER=20250930)
        for row in list(wb['OBJETO_ATRIBUTO'].values)[1:]:
            if row[0]=='OT-SRV-REB-2025-01': wb['OBJETO_ATRIBUTO'].append(('OT-FUTURA',*row[1:]))
        # Una OT histórica también recibe una medida futura extrema.
        for row in list(wb['MEDIDA'].values)[1:]:
            if row[3]=='OBJ' and row[4]=='OT-SRV-REB-2025-01':
                wb['MEDIDA'].append(('2025-09',*row[1:5],1_000_000))
                wb['MEDIDA'].append(('2025-09',*row[1:4],'OT-FUTURA',1_000_000))
        wb.save(dest); wb.close()
        posterior=cotizar()
        assert anterior['lineas_atributos']==posterior['lineas_atributos']
        assert anterior['costo_total']==posterior['costo_total'] if 'costo_total' in anterior else anterior['costo_pedido']==posterior['costo_pedido']
    finally: s.shutdown();t.join();s.server_close()

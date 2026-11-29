"""Oria SEM 05/06: liquidación real del motor y oráculo de procesos."""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
import csv
import pytest
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, procesos, niveles

ROOT=Path(__file__).resolve().parents[1]; BASE=ROOT/'casos/libros/ensambladora.xlsx'
with (ROOT/'tests/datos/oria_procesos/oria_procesos.csv').open() as f:
    O={(x['caso'],x['concepto']):float(x['valor']) for x in csv.DictReader(f)}

@pytest.mark.parametrize('caso',['P02','S06P05'])
def test_liquidacion_oria(caso):
    g=lambda x:O[caso,x]
    if caso=='P02':
        ut,up=g('PR2.UT'),g('PR2.UP'); av={'MD':g('PR2.AV_MD'),'PD':g('PR2.AV_CC'),'CIF':g('PR2.AV_CC')}
        montos={e:g('PR2.CT_'+e) for e in av}
    else:
        ut,up=g('U_TERMINADAS'),g('U_FINAL'); av={'MD':g('AV_FINAL_MP'),'PD':g('AV_FINAL_CC'),'CIF':g('AV_FINAL_CC')}
        montos={e:g('EST_PROD_REAL_'+x) for e,x in [('MD','MP'),('PD','PD'),('CIF','CI')]}
    obj=dict(OBJ_TIPO='PROCESO',OBJ_NUM='P',OBJ_EMP='X',OBJ_PRO='P'); u=dict(inicial=0,iniciadas=ut+up,terminadas=ut,final=up,perdida_normal=0,perdida_anormal=0)
    config=dict(objeto=obj,periodo='2025-01',flujo=u,avances_final=av,avances_inicial={},metodo='PROMEDIO',conjuntos=[dict(codigo='C',unidades=ut)],base='UNIDADES',inv_inicial=[])
    saldo=defaultdict(lambda:defaultdict(D)); saldo['OBJ','P'].update({e:D(str(v)) for e,v in montos.items()}); detalle={}
    R._liquidar_componentes(saldo,[],{'P':[('C',D(str(ut)))]},{'P':config},detalle)
    puro=procesos.costear_objeto_proceso(obj,'2025-01',montos,[],u,{e:dict(avance_final=v) for e,v in av.items()},recurso='C')['resultado']
    assert float(sum(saldo['INV','C'].values()))==pytest.approx(puro['costo_terminadas'],abs=.01)
    assert float(sum(saldo['OBJ','P'].values()))==pytest.approx(puro['costo_final'],abs=.01)
    if caso=='S06P05': assert puro['costo_a_distribuir']==pytest.approx(g('EST_PROD_REAL_TOTAL'),abs=.01)


def test_wip_arrastre_y_perdida():
    libro=BASE.with_name('ensambladora_wip.xlsx'); prev=resultados.previos(libro); h=P.leer_conceptos(libro,R.CONSUME)
    resultados_mes={}
    for per in ['2025-03','2025-04']:
        _,ar,res=R.correr(h,dict(PER=per,EMP='ENS'),prev); proc=next(iter(res['procesos'].values()))['resultado']; resultados_mes[per]=proc
        assert proc['costo_final']>0
        assert proc['costo_a_distribuir']==pytest.approx(proc['costo_final']+proc['costo_terminadas']+proc['perdida_anormal'],abs=.01)
        if per=='2025-04':
            assert proc['perdida_anormal']>0
            assert float(sum(a['monto'] for a in ar if a['etapa']=='K1_PERDIDA'))==pytest.approx(proc['perdida_anormal'],abs=.01)
            assert float(sum(a['monto'] for a in ar if a['etapa']=='K1' and a['origen'].startswith('PRC-')))==pytest.approx(proc['costo_terminadas'],abs=.01)
            assert float(sum(a['monto'] for a in ar if a['org_tipo']=='IPR'))==pytest.approx(resultados_mes['2025-03']['costo_final'],abs=.01)


def test_trazas_centavo_doce_meses():
    prev=resultados.previos(BASE); h=P.leer_conceptos(BASE,R.CONSUME); objs={x['OBJ_NUM']:x for x in niveles._leer(BASE,['OBJETO'])['OBJETO']}
    for per in sorted(prev['COMPONENTES']['PRODUCTORES']):
        corrida=R.correr(h,dict(PER=per,EMP='ENS'),prev); c=niveles.publicar(prev,per,corrida,[],{},objs,h,'ENS')
        for x in c['consumos']:
            assert sum(D(str(t['monto'])) for t in x['traza'] if t['raiz'])==D(str(x['importe'])),(per,x['orden'],x['recurso'])
            for e,v in x['elementos'].items():
                assert sum(D(str(t['monto'])) for t in x['traza'] if t['raiz'] and t['elemento']==e)==D(str(v))

"""K3: oráculos manuales y regresiones adversariales, sin cambiar los heredados."""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path

import pytest
from openpyxl import Workbook
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import atributos as ATR, capacidad, decidir, niveles, resultados

ROOT = Path(__file__).resolve().parents[1]
LIBRO = ROOT / 'casos/libros/ensambladora_wip.xlsx'


def _capacidad():
    return {'planeamiento': {'periodo_base': '2025-03',
            'capacidad': [dict(actividad=a, recurso=None, periodo='2025-03', libre_h=0) for a in 'AB'],
            'ordenes_abiertas': [dict(ot='X', pendiente_h={'A':10}), dict(ot='Y', pendiente_h={'B':10}),
                                 dict(ot='Z', pendiente_h={'A':10,'B':10})]},
            'costos_relevantes': {'costo_ot': {o:dict(ingreso=m,variable=0) for o,m in [('X',60),('Y',60),('Z',100)]}}}


@pytest.mark.parametrize('horas,margen', [({'A':10,'B':10},100), ({'A':5,'B':8},68), ({'A':10,'B':5},80)])
def test_c44_optimo_simultaneo(horas,margen):
    # x+y separate cost 6/h, Z releases both for 10/h. Use Z for min(A,B)
    # and the remainder of the larger requirement from X or Y.
    r=capacidad.escenario(_capacidad(),horas,100,200)
    assert r['margen_sacrificado']==margen
    assert r['precio_minimo']==100+margen
    assert r['escenario']=='CAPACIDAD_RESTRINGIDA'


def test_c44_no_inventa_optimo():
    for horas,limite in [({'A':21,'B':10},100000),({'A':10,'B':10},1)]:
        r=capacidad.escenario(_capacidad(),horas,100,200,limite_vertices=limite)
        assert r['precio_minimo'] is None and r['faltantes']


def test_k5_evitabilidad_y_oportunidad():
    r={'costos_relevantes':{'costos_unitarios':[dict(producto='C',variable=10,fijo_especifico=20,completo=30)],
                            'totales':{'C':{'fijo_especifico':100}},'horas_unitarias':{'C':{'A':2}}}}
    # 10 unidades: fabricar cuesta 100 + 25 evitables + 30 de oportunidad;
    # comprar 140. Los 75 inevitables no influyen en la decisión.
    v=decidir.producir_o_tercerizar(r,10,14,componente='C',fraccion_fijo_evitable=.25,oportunidad_total=30)
    assert (v['costo_producir'],v['costo_comprar'],v['ahorro_tercerizar'],v['fijo_inevitable'])==(155,140,15,75)
    assert v['decision']=='tercerizar' and v['horas_liberadas']=={'A':20}
    with pytest.raises(ValueError): decidir.consultar_componente(r,'C',10,14,fraccion_fijo_evitable=1.1)


def test_atr_corte_temporal():
    wb=Workbook()
    def hoja(n,cols,filas):
        w=wb.create_sheet(n); w.append(cols)
        for f in filas: w.append(f)
    hoja(ATR.HOJA_ATRIBUTO,ATR.COLUMNAS_ATRIBUTO,[('F','X','Tamaño','u',0,100,None,'REAL')])
    hoja(ATR.HOJA_REGLA,ATR.COLUMNAS_REGLA,[('F','H','X',2,'INGENIERIA','Caso')])
    hoja(ATR.HOJA_OBJETO_ATRIBUTO,ATR.COLUMNAS_OBJETO_ATRIBUTO,[(o,'F','X',x,'REAL') for o,x in [('A',1),('B',2),('C',3),('D',4)]])
    hoja('OBJETO',('OBJ_NUM','OBJ_EST','OBJ_FEC_TER'),[('A','T',20250131),('B','T',20250331),('C','T',20250401),('D','T',None)])
    hoja('MEDIDA',('MED_CRIT','MED_DEST','MED_NIVEL','MED_CAN','MED_PER'),[('H','A','OBJ',3,'2025-01'),('H','A','OBJ',999,'2025-04'),('H','B','OBJ',6,'2025-03'),('H','C','OBJ',999,'2025-04')])
    mod=ATR.leer_modelos(wb)['F']; h=ATR.leer_historia(wb,mod,'2025-03')
    assert {o['objeto']:o['inductores']['H'] for o in h}=={'A':3,'B':6}
    assert len(ATR.leer_historia(wb,mod))==4


@pytest.fixture(scope='module')
def peps():
    prev=resultados.previos(LIBRO,metodo_proceso='PEPS'); h=P.leer_conceptos(LIBRO,R.CONSUME)
    return prev,h


def test_peps_motor_tres_periodos(peps):
    prev,h=peps; anterior={}; total=[]
    for per in ('2025-03','2025-04','2025-05'):
        _,ar,res=R.correr(h,dict(PER=per,EMP='ENS'),prev)
        proc=next(iter(res['procesos'].values()))['resultado']; u=proc['unidades']
        assert proc['metodo']=='PEPS'
        assert u['inicial']+u['iniciadas']==pytest.approx(u['terminadas']+u['final']+u['perdida_normal']+u['perdida_anormal'])
        for e,v in proc['elementos'].items():
            ai=1 if e=='MD' else .5; af=ai
            ini=anterior.get(e,0)
            # Independent formulas; loss anormal at 100% and normal absorbed by good units.
            eq=u['terminadas']-u['inicial']*ai+u['final']*af+u['perdida_anormal']
            tasa=v['costo_periodo']/eq
            assert v['costo_inicial']==pytest.approx(ini,abs=.01)
            assert v['terminadas']==pytest.approx(ini+(u['terminadas']-u['inicial']*ai)*tasa,abs=.01)
            assert v['final']==pytest.approx(u['final']*af*tasa,abs=.01)
            assert v['perdida_anormal']==pytest.approx(u['perdida_anormal']*tasa,abs=.01)
        anterior={e:v['final'] for e,v in proc['elementos'].items()}
        assert proc['costo_a_distribuir']==pytest.approx(proc['costo_terminadas']+proc['costo_final']+proc['perdida_anormal'],abs=.01)
        total.append(round(proc['costo_final'],2))
    assert total[0]>0 and total[1]>0 and total[2]==0


def test_wip_paralelo_rechaza_asignacion_ambigua():
    tablas={'OBJETO':[dict(OBJ_NUM=o,OBJ_TIPO='PROCESO',OBJ_PRO='F',OBJ_CAN=3) for o in ('P1','P2')],
            'INV_PROCESO':[dict(IPR_OBJ='P1',IPR_PER='2025-03',IPR_ELE='MD',IPR_CAN=1,IPR_AVA=1)],
            'PRODUCTO_PT':[dict(PPT_PRO='F',PPT_REC='C',PPT_UPT=1)],'COMPONENTE':[]}
    with pytest.raises(R.Rechazo,match='paralelos'):
        niveles._configurar_procesos(tablas,{'2025-03':{'P1':{'C':D(2)},'P2':{'C':D(3)}}},'UNIDADES','X')


def test_carga_conjunta_anidada_y_compartida():
    from reyna_local.carga_conjunta import explotar
    def r(tipo,insumo,cantidad): return dict(tipo=tipo,insumo=insumo,cantidad=cantidad,merma=0)
    # P1 entrega A y B; requiere salida X de P2. B se necesita también directamente.
    # D: A=12, B=4 + B directo=20; ratios A=2 B=4 => P1=max(6,6)=6.
    # P1 requiere 3 X/lote => 18 X; P2 produce 2 X y 1 Y/lote.
    # Y directo=12 => P2=max(9,12)=12, no 21. Carga: P1 30 h, P2 84 h.
    recetas={'D':[r('COMPONENTE','A',12),r('COMPONENTE','B',4)],
             'P1':[r('COMPONENTE','X',3),r('ACTIVIDAD','H1',5)],
             'P2':[r('ACTIVIDAD','H2',7)]}
    conjuntos={'A':('P1',2),'B':('P1',4),'X':('P2',2),'Y':('P2',1)}
    h,avisos,lotes=explotar(recetas,conjuntos,{'D':1,'B':20,'Y':12})
    assert h=={'H1':30,'H2':84} and not avisos and lotes=={'P1':6,'P2':12}
    recetas['P2'].append(r('COMPONENTE','A',1))
    with pytest.raises(ValueError,match='Ciclo'): explotar(recetas,conjuntos,{'D':1})


def test_ratio_conjunto_no_se_inventa():
    from reyna_local.carga_conjunta import ratios_conjuntos
    filas=[dict(PPT_PRO='P',PPT_REC='A',PPT_UPT=0),dict(PPT_PRO='P',PPT_REC='B',PPT_UPT=2)]
    with pytest.raises(ValueError,match='PPT_UPT'): ratios_conjuntos(filas)


def test_origenes_valorizados_conciliados(peps):
    prev,h=peps; per='2025-04'; corrida=R.correr(h,dict(PER=per,EMP='ENS'),prev)
    objs={x['OBJ_NUM']:x for x in niveles._leer(LIBRO,['OBJETO'])['OBJETO']}
    c=niveles.publicar(prev,per,corrida,[],{},objs,h,'ENS')
    entradas=prev['COMPONENTES']['ENTRADAS']; hay_anterior=False
    for consumo in c['consumos']:
        assert sum(D(str(t['monto'])) for t in consumo['traza'] if t['raiz'])==D(str(consumo['importe']))
        for origen in consumo['origenes_valorizados']:
            if origen['orden'] is not None:
                e=entradas[origen['entrada']]
                assert (origen['orden'],origen['periodo'],consumo['recurso'])==(e['orden'],e['periodo'],e['recurso'])
                hay_anterior |= origen['periodo'] < per
    assert hay_anterior

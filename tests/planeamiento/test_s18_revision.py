"""Refuerzo de cédulas y PLAN común; jamás modifica las pruebas de S12."""
from importlib.util import find_spec
from openpyxl import load_workbook
import pytest
from planeamiento.cedulas import exportar_marbell, cedulas_optimo
from planeamiento.elementos_cedulas import proporciones_real, adjuntar_elementos
from planeamiento.presupuesto_ensambladora import plan_compartido, modelo_compartido, exportar_ensambladora, FUENTE
from planeamiento.plan_proveedor import escribir_plan, leer_plan
from planeamiento.optimizador import optimizar
from planeamiento.proveedores import proveedor
from test_s13_s14 import referencia

requiere_cbc = pytest.mark.skipif(find_spec('pulp') is None, reason='requiere PuLP/CBC (certifica Claude)')


def filas(w,n):
    return {r[0]:r[2:] for r in list(w[n].values)[1:]}


def test_cif_m1_m2_m3_caja_doble(tmp_path):
    p = tmp_path/'marbell.xlsx'
    exportar_marbell(p)
    w = load_workbook(p,data_only=True)
    cif = filas(w,'CED_CIF')
    assert cif['M-1 · Sobreaplicación CIF (aplicado − incurrido)'][-1] == pytest.approx(81950)
    assert cif['M-1 · Reducción inventario PT'][-1] == pytest.approx(7378,abs=.5)
    assert cif['M-1 · Reducción costo de ventas'][-1] == pytest.approx(74572,abs=.5)
    assert cif['M-1 · Efecto neto utilidad (puente PDF, redondeado)'][-1] == 52200
    c = dict((r[0],r[1]) for r in list(w['CONCILIACION'].values)[1:])
    assert c['M-2 · incobrable reconocido como activo en PDF']==206740
    assert c['M-2 · efecto utilidad']==-144718
    assert c['Correcto B (identidad al dólar)']==1166325
    assert 'M-3 · evaluada y rechazada' in c
    ca = filas(w,'CED_CAJA')
    assert ca['Préstamo (b) automático'] == (38000,226000,77000,0,106000,0,0,0,0,0,0,0,447000)
    assert ca['Préstamo · diferencia (b) − (a)'] == (0,-2000,-3000,0,-3000,0,0,0,0,0,0,0,-8000)
    assert ca['Saldo final'][-1] == pytest.approx(768950.4385526914)
    assert ca['Saldo final (b) automático'][-1] == pytest.approx(769073.9427307853)
    w.close()


def lectura_demo(b):
    """Oráculo de reparto sintético; NO representa objetos de ensambladora REAL."""
    return dict(planeamiento=b,sintesis='REAL',periodo=b['periodo_base'],objetos=[
        dict(codigo='O1',producto='CARRO_D1',md=60,mod=30,cif=10),
        dict(codigo='O2',producto='CARRO_D1',md=90,mod=20,cif=40),
        dict(codigo='O3',producto='CARRO_D2',md=75,mod=15,cif=10),
        dict(codigo='O4',producto='MOTOTAXI_D1',md=1,mod=2)])


def test_proporciones_ponderadas_y_faltantes():
    b = proveedor('a',referencia()).leer()
    l = lectura_demo(b)
    r,f = proporciones_real(l,['CARRO_D1','CARRO_D2','MOTOTAXI_D1'])
    assert r['CARRO_D1']['proporciones']=={'md':.6,'mod':.2,'cif':.2}
    assert r['CARRO_D2']['proporciones']=={'md':.75,'mod':.15,'cif':.1}
    assert 'MOTOTAXI_D1' not in r and any('MOTOTAXI_D1' in x for x in f)
    l['periodo']='2025-02'
    assert not proporciones_real(l,['CARRO_D1'])[0]
    l['periodo']=b['periodo_base']; l['sintesis']='CONTABlE'
    assert not proporciones_real(l,['CARRO_D1'])[0]


def test_plan_compartido_lectura(tmp_path):
    b = proveedor('a',referencia()).leer()
    p = plan_compartido(b)
    x = tmp_path/'plan.xlsx'
    escribir_plan(x,p,fuente=FUENTE)
    assert leer_plan(x)==p
    assert p['activar_s14'] is False
    assert {z['producto'] for z in p['propuestas_ensayo']}=={'CARRO_D1','CARRO_D2','MOTOTAXI_D1'}
    assert [z['fecha_plan']['fecha'] for z in p['propuestas_ensayo']]==['2025-03-20','2025-03-25','2025-03-31']
    d = modelo_compartido(b)
    assert not d['elementos_real_cedulas']
    assert d['faltantes_elementos_cedulas']
    assert len(d['ordenes'])==3 and d['fixture_c39']


@requiere_cbc
def test_ensambladora_plan_y_cedulas(tmp_path):
    b = proveedor('a',referencia()).leer()
    d = modelo_compartido(b)
    r = optimizar(d)
    assert r['estado']=='Optimal'
    assert set(r['programacion'])=={'PRUEBA-CARRO_D1','PRUEBA-CARRO_D2','PRUEBA-MOTOTAXI_D1'}
    assert r['utilidad']==pytest.approx(21578.708977)
    assert r['caja']==pytest.approx([87939.162327])
    assert r['flujos'][0]['ventas']==76000
    # Solo metadatos de cédulas: no alteran resultado previo, ni recalculan costos.
    adjuntar_elementos(d,lectura_demo(b))
    c = cedulas_optimo(d,r)
    for producto,costo in [('CARRO_D1',21416.97375),('CARRO_D2',21418.05)]:
        sumado=sum(next(z[-1] for z in c[h] if z[0].startswith(producto+' · '+k))
            for k,h in [('MD','CED_CONSUMO_MP'),('MOD','CED_MOD'),('CIF','CED_CIF')])
        assert sumado==pytest.approx(costo)
    assert any('MOTOTAXI_D1' in x[0] for x in c['CED_FALTANTES'])
    p=tmp_path/'ensambladora.xlsx'
    exportar_ensambladora(p,d,r)
    w=load_workbook(p,data_only=True)
    assert 'BASE_REAL_ELEMENTOS' in w.sheetnames
    assert 'CED_FALTANTES' in w.sheetnames
    w.close()

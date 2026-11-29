"""C43: pruebas E2E de ficha, cotizador por atributos y planta de costo."""
import json
import threading
from pathlib import Path

import pytest
from reyna_local.__main__ import ReynaServer
from nav_helpers import ir_a_pestana


@pytest.fixture
def pantalla(tmp_path, request):
    caso = getattr(request, 'param', {}) or {}
    sync = pytest.importorskip('playwright.sync_api')
    resultado = json.loads((Path(__file__).parents[1] / 'datos/resultados/segundo_2025-08_REAL.json').read_text())
    resultado['hallazgos'] = [dict(mensaje='Hallazgo asociado a MPR', impacto=25, causa='CIF', variacion=.05,
                                  referencia='MPR')]
    resultado['fundamento']={'metodo':'Tasa de actividad = costo ÷ capacidad práctica; ocio aparte.',
      'actividades':[dict(codigo='PRU',nombre='Pruebas',tasa=19,capacidad_practica=200,uso=176,ocio_horas=24,relevancia=.12,
        proporcionalidad=dict(n=8,r2=.91,r2_ajustado=.89,nivel='sustentado')),
        dict(codigo='BOB',nombre='Bobinado',tasa=17.27,capacidad_practica=None,uso=100,ocio_horas=None,relevancia=.2,
        proporcionalidad=dict(n=2,r2=None,r2_ajustado=None,motivo='menos de 3 meses',nivel='sin datos suficientes'))],
      'materiales':[dict(producto='MPR',recurso='COBRE',valor_libro=3,valor_aprendido=2.9,aplicado='libro',motivo='historia insuficiente',mae_libro=None,mae_aprendido=None)]}
    familias={'familias':[], 'familias_atributos':[] if caso.get('modo')=='actividades' else [{'codigo':'MOTOR','atributos':[{'codigo':'kw','nombre':'Potencia (kW)','unidad':'kW','quien_sabe':'cliente','obligatorio':True},{'codigo':'polos','nombre':'Polos','unidad':'polos','quien_sabe':'cliente','obligatorio':True},{'codigo':'fases','nombre':'Fases','unidad':'fases','quien_sabe':'cliente','obligatorio':True}]}]}
    quote={'estado':'PRELIMINAR','cotizacion_firme':False,'producto':'Motor','cliente':'X','fecha_requerida':'2025-08-01','cantidad':1,
      'costo_esperado':2192.97,'costo_abc':2192.97,'costo_pedido':2192.97,'precio_sugerido':None,'precio_mercado':None,'brecha_mercado':None,
      'fundamento':{'formula':'f','supuesto':'s','dato_usado':'d','limite':'l'},'lineas_atributos':[{'inductor':'HORAS_BOB','cantidad':10,'cantidad_ingenieria':10,'cantidad_historia':None,'n':0,'k':5,'w_historia':0,'origen':'ingeniería 100 % · historia 0 % (n=0, k=5)','r2':None,'recomendacion':'Sin historia suficiente'}],
      'avisos':['PRELIMINAR: verificar técnica'],'plazo':{'estado':'NO_DISPONIBLE','motivo':'falta capacidad'}}
    server=ReynaServer(tmp_path,0); thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
      with sync.sync_playwright() as p:
        try: browser=p.chromium.launch(args=['--no-sandbox'])
        except Exception: browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        page=browser.new_page()
        page.route('**/api/resultados**',lambda route:route.fulfill(json=resultado))
        page.route('**/api/pedido/familias**',lambda route:route.fulfill(json=familias))
        page.route('**/api/suficiencia**',lambda route:route.fulfill(json={'nivel':2}))
        page.route('**/api/pedido/cotizar',lambda route:route.fulfill(json=quote))
        page.route('**/api/precision**',lambda route:route.fulfill(json={'por_mes':[]}))
        page.route('**/api/proyeccion**',lambda route:route.fulfill(json={'meses':[]}))
        page.goto(f'http://127.0.0.1:{server.server_port}/')
        page.locator('#result-status').wait_for()
        page.locator('#result-empresa').select_option('segundo')
        page.locator('#result-periodo').fill('2025-08')
        page.locator('#result-cargar').click()
        page.wait_for_timeout(1000)
        assert 'actualizados' in page.locator('#result-status').inner_text()
        yield page,sync.expect,caso
        browser.close()
    finally: server.shutdown();thread.join();server.server_close()


def test_r2_muestra_fundamento_de_actividad_y_material(pantalla):
    page,expect,_=pantalla
    ir_a_pestana(page,'#ruta')
    page.locator('#ruta-objeto').select_option('OT-SRV-MPR-2025-08')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('Pruebas')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('200')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('24')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('sustentado')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('Bobinado')
    expect(page.locator('#ficha-fundamento-actividades')).to_contain_text('falta capacidad')
    expect(page.locator('#ficha-fundamento-materiales')).to_contain_text('historia insuficiente')


def test_r3_pide_atributos_y_presenta_resultado_preliminar(pantalla):
    page,expect,_=pantalla
    ir_a_pestana(page,'#cotizador')
    solicitudes=[]
    page.on('request',lambda req:solicitudes.append(json.loads(req.post_data or '{}')) if req.url.endswith('/api/pedido/cotizar') else None)
    page.locator('#pedido-familia').select_option('MOTOR')
    expect(page.locator('#pedido-atributos')).to_contain_text('Potencia (kW)')
    expect(page.locator('#pedido-atributos')).to_contain_text('Polos')
    page.locator('#pedido-producto').fill('Motor')
    page.locator('#pedido-cantidad').fill('1')
    page.locator('#pedido-cliente').fill('Cliente')
    page.locator('#pedido-fecha').fill('2025-08-01')
    page.locator('#pedido-condicion-pago').fill('Contado')
    for name,val in [('kw','15'),('polos','4'),('fases','3')]: page.locator(f'[data-atributo="{name}"]').fill(val)
    page.locator('#pedido-continuar').click()
    page.locator('#pedido-precio').fill('3000')
    page.locator('#pedido-lote-comparar').fill('1')
    page.locator('#pedido-calcular').click()
    expect(page.locator('#pedido-resultado')).to_contain_text('Cotización preliminar',timeout=10000)
    expect(page.locator('#pedido-resultado')).to_contain_text('2,192.97')
    expect(page.locator('#pedido-lineas-atributos')).to_contain_text('ingeniería 100 % · historia 0 % (n=0, k=5)')
    expect(page.locator('#pedido-escenarios')).to_contain_text('falta dato')
    assert solicitudes[-1]['atributos']=={'kw':15,'polos':4,'fases':3}


def test_e53_separa_exploracion_y_resumen_y_resalta_orden(pantalla):
    page,expect,_=pantalla
    ir_a_pestana(page,'#costos')
    expect(page.locator('#dashboard')).to_contain_text('Explorar el costo (tu selección)')
    expect(page.locator('#dashboard')).to_contain_text('Resumen del mes (empresa, síntesis, periodo)')
    row=page.locator('#result-objetos tbody tr').first
    row.click()
    expect(page.locator('#result-bars rect[stroke="#111"]')).to_have_count(6)
    expect(page.locator('#result-hallazgos article').first).to_have_class('panel seleccionado')


CASOS_GUIA = [
    {'id':'1', 'modo':'actividades', 'lineas':[('actividad','DES',40),('actividad','BOB',100),('actividad','PRU',20),('material','MAT_COBRE',29.4)], 'precio':None, 'costo':4059.71},
    {'id':'2', 'modo':'actividades', 'lineas':[('actividad','DES',40),('actividad','BOB',100),('actividad','PRU',20),('material','MAT_COBRE',29.4)], 'precio':6000, 'costo':4059.71},
    {'id':'3', 'modo':'actividades', 'lineas':[('actividad','DES',20),('actividad','BOB',50),('actividad','PRU',10),('material','MAT_COBRE',14.7)], 'precio':None, 'costo':2029.85},
    {'id':'4', 'modo':'actividades', 'lineas':[('actividad','BOB',10)], 'precio':None, 'costo':172.73},
    {'id':'5', 'modo':'actividades', 'lineas':[('actividad','DES',5),('actividad','PRU',10)], 'precio':1000, 'costo':276.36},
]


@pytest.mark.parametrize('pantalla', CASOS_GUIA, indirect=True, ids=[f"caso-{c['id']}" for c in CASOS_GUIA])
def test_e52_modo_actividades_y_cinco_casos_de_guia(pantalla):
    page,expect,caso=pantalla
    ir_a_pestana(page,'#cotizador')
    expect(page.locator('#pedido-paso-cliente')).to_be_visible()
    expect(page.locator('#cot-avanzado')).to_be_visible()
    expect(page.locator('#cot-avanzado')).to_have_attribute('open','')
    solicitudes=[]
    page.on('request',lambda req:solicitudes.append(json.loads(req.post_data or '{}')) if req.url.endswith('/api/cotizar') else None)
    for tipo,codigo,cantidad in caso['lineas']:
        page.locator('#cot-tipo').select_option(tipo)
        page.locator('#cot-actividad' if tipo=='actividad' else '#cot-material').select_option(codigo)
        page.locator('#cot-linea-cantidad').fill(str(cantidad))
        page.locator('#cot-agregar').click()
    if caso['precio'] is not None:
        page.locator('#cot-precio').fill(str(caso['precio']))
    page.locator('#cotizar-form button[type=submit]').click()
    expect(page.locator('#cot-estado')).to_contain_text(f"Costo: S/ {caso['costo']:,.2f}",timeout=30000)
    assert solicitudes[-1]['actividades']=={c:q for tipo,c,q in caso['lineas'] if tipo=='actividad'}
    assert solicitudes[-1]['materiales']=={c:q for tipo,c,q in caso['lineas'] if tipo=='material'}
    assert solicitudes[-1]['precio_mercado']==caso['precio']
    page.get_by_role('button',name='Ver resultado').click()
    expect(page.locator('#pedido-paso-resultado')).to_be_visible()
    page.get_by_role('button',name='Continuar a Aceptar').click()
    expect(page.locator('#pedido-paso-aceptar')).to_be_visible()
    expect(page.locator('#pedido-resumen-confirmacion')).to_contain_text(f"Costo: S/ {caso['costo']:,.2f}")

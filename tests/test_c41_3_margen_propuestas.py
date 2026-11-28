"""Margen por capas y decisiones de propuestas con un resultado publicado de prueba."""

import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlsplit

import pytest

from nav_helpers import ir_a_pestana
from reyna_local.__main__ import ReynaServer


def _orden(codigo, producto, ingreso, md, mod, cif, gasto_venta, admin):
    return dict(codigo=codigo, producto=producto, ingreso=ingreso, md=md, mod=mod, cif=cif,
                gasto_venta=gasto_venta, admin=admin, financiero=0, cantidad=1,
                costo_total=md + mod + cif + admin + gasto_venta, costo_unitario=1, margen=0)


@pytest.fixture
def pagina(tmp_path):
    sync = pytest.importorskip('playwright.sync_api')
    plantilla = Path(__file__).parent / 'fixtures/contrato/resultados_ejemplo.json'
    resultado = json.loads(plantilla.read_text(encoding='utf-8'))
    resultado['objetos'] = [
        _orden('OT-A1', 'A', 100, 30, 10, 8, 3, 2),
        _orden('OT-A2', 'A', 60, 20, 5, 4, 2, 1),
        _orden('OT-B1', 'B', None, 8, 4, 0, 0, 0),
    ]
    resultado['costeo_variable'] = {'productos': [{'producto': 'A', 'margen_contribucion': 97}]}
    resultado['propuestas'] = [
        dict(codigo=f'P-{n}', descripcion=f'Propuesta {n}', responsable='Compras', impacto_anual=50)
        for n in range(1, 4)
    ]

    def responder_resultado(ruta):
        consulta = parse_qs(urlsplit(ruta.request.url).query)
        ruta.fulfill(json=dict(resultado, periodo_actual=consulta['periodo'][0], sintesis=consulta['sintesis'][0]))

    servidor = ReynaServer(tmp_path, 0)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        with sync.sync_playwright() as p:
            try:
                navegador = p.chromium.launch(args=['--no-sandbox'])
            except Exception:
                navegador = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
            pagina = navegador.new_page()
            pagina.route('**/api/resultados?*', responder_resultado)
            pagina.route('**/api/precision?*', lambda ruta: ruta.fulfill(json={'por_mes': []}))
            pagina.route('**/api/proyeccion?*', lambda ruta: ruta.fulfill(json={'meses': []}))
            pagina.goto(f'http://127.0.0.1:{servidor.server_port}/')
            sync.expect(pagina.locator('#result-status')).to_contain_text('actualizados', timeout=30000)
            yield pagina, sync.expect
            navegador.close()
    finally:
        servidor.shutdown()
        hilo.join()
        servidor.server_close()


def test_margen_por_capas_agrupa_ordenes_y_distingue_cero_de_falta_de_datos(pagina):
    page, expect = pagina
    ir_a_pestana(page, '#decidir')
    expect(page.get_by_role('heading', name='Margen por capas')).to_be_visible()
    filas = page.locator('#margen-capas tbody tr')
    expect(filas).to_have_count(2)
    expect(filas.nth(0).locator('td')).to_have_text(['A', '160', '65', '12', '5', '82', '97', '3'])
    expect(filas.nth(1).locator('td')).to_have_text(['B', 'falta dato', '12', '0', '0', '12', 'falta dato', '0'])


def test_decision_obligatoria_local_con_las_tres_acciones(pagina):
    page, expect = pagina
    posts = []
    page.on('request', lambda request: posts.append(request.url) if request.method == 'POST' else None)
    ir_a_pestana(page, '#propuestas')
    expect(page.get_by_text('Las decisiones y sus motivos', exact=False)).to_contain_text('solo en este navegador y equipo')
    cards = page.locator('[data-propuesta]')
    primera = cards.nth(0)
    primera.get_by_label('Decisión', exact=True).select_option('Aceptar')
    primera.get_by_label('Motivo (obligatorio)').fill('   ')
    primera.get_by_role('button', name='Registrar decisión').click()
    assert primera.get_by_label('Motivo (obligatorio)').evaluate('campo => campo.validity.customError')
    expect(primera.get_by_role('status')).to_be_empty()

    for i, (accion, estado, motivo) in enumerate((
        ('Aceptar', 'Aceptada', 'Hay evidencia suficiente'),
        ('Rechazar', 'Rechazada', 'El proveedor no cumple'),
        ('Posponer', 'Pospuesta', 'Falta la cotización'),
    )):
        card = cards.nth(i)
        card.get_by_label('Decisión', exact=True).select_option(accion)
        card.get_by_label('Motivo (obligatorio)').fill(motivo)
        card.get_by_role('button', name='Registrar decisión').click()
        expect(card.get_by_role('status')).to_have_text(f'{estado}. Motivo: {motivo}')

    page.reload()
    expect(primera.get_by_role('status')).to_have_text('Aceptada. Motivo: Hay evidencia suficiente')
    expect(cards.nth(1).get_by_role('status')).to_have_text('Rechazada. Motivo: El proveedor no cumple')
    expect(cards.nth(2).get_by_role('status')).to_have_text('Pospuesta. Motivo: Falta la cotización')
    expect(cards.nth(2).get_by_role('button', name='Registrar decisión')).to_be_visible()
    ir_a_pestana(page, '#aprendido')
    expect(page.get_by_text('El sistema propone; ejecutar sin aprobación requiere habilitación del dueño.')).to_be_visible()
    assert posts == []


def test_formulario_guiado_envia_numeros_sin_convertir_codigos(pagina):
    page, expect = pagina
    espacio = dict(id='espacio-c41', name='Espacio de prueba', version=0, transactions=['T15'], tables=[])
    campos = [
        dict(nivel='C', variable='MONTO', etiqueta='Importe', tipo='numero'),
        dict(nivel='C', variable='FECHA', etiqueta='Fecha', tipo='fecha'),
        dict(nivel='L', variable='REC', etiqueta='Recurso', tipo='lista', lista=True, valores=['0007']),
        dict(nivel='L', variable='CANT', etiqueta='Cantidad', tipo='numero'),
        dict(nivel='L', variable='NOTA', etiqueta='Nota', tipo='texto'),
    ]
    page.route('**/api/workspaces', lambda ruta: ruta.fulfill(json={'workspaces': [espacio]}))
    page.route('**/api/workspaces/espacio-c41', lambda ruta: ruta.fulfill(json=espacio))
    page.route('**/api/trx-campos?*', lambda ruta: ruta.fulfill(json={'campos': campos, 'transacciones': ['T15']}))
    page.route('**/api/workspaces/espacio-c41/execute',
               lambda ruta: ruta.fulfill(json={'transaction': 'T15', 'version': 1}))

    ir_a_pestana(page, '#espacios')
    page.locator('#reload-workspaces').click()
    page.get_by_role('button', name='Espacio de prueba', exact=False).click()
    ir_a_pestana(page, '#operar')
    page.locator('#transaction').select_option('T15')
    page.locator('#operator').fill('SUPERV1')
    page.locator('[data-variable="MONTO"]').fill('0')
    page.locator('[data-variable="FECHA"]').fill('20101228')
    page.locator('#add-line').click()
    filas = page.locator('#guided-form tbody tr')
    for i, cantidad in enumerate(('1.25', '2')):
        filas.nth(i).locator('[data-variable="REC"]').select_option('0007')
        filas.nth(i).locator('[data-variable="CANT"]').fill(cantidad)

    with page.expect_request('**/api/workspaces/espacio-c41/execute') as envio:
        page.locator('#execute-form button[type="submit"]').click()
    cuerpo = envio.value.post_data_json
    assert cuerpo['header'] == {'MONTO': 0, 'FECHA': '20101228'}
    assert cuerpo['lines'] == [{'REC': '0007', 'CANT': 1.25}, {'REC': '0007', 'CANT': 2}]
    expect(page.locator('#execute-status')).to_contain_text('Transacción T15 confirmada')

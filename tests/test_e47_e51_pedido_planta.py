"""E47–E51: Pedido usable el día 1 (sin FAMILIA_PARAM) y Planta del costo legible, en Chromium con SERVITEC (2025-08)."""
import threading
import pytest
from reyna_local.__main__ import ReynaServer
from nav_helpers import ir_a_pestana


def _abrir(sync, p, server):
    try: b = p.chromium.launch(args=['--no-sandbox'])
    except Exception: b = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = b.new_page(viewport={'width': 1440, 'height': 1000}); page.goto(f'http://127.0.0.1:{server.server_port}/')
    page.locator('#result-status').wait_for()
    page.locator('#result-empresa').select_option('segundo')
    page.locator('#result-periodo').fill('2025-08')
    page.locator('#result-cargar').click()
    sync.expect(page.locator('#result-status')).to_contain_text('actualizados', timeout=30000)
    return b, page


def _agregar(page, tipo, codigo, cantidad):
    page.locator('#cot-tipo').select_option(tipo)
    page.locator('#cot-actividad' if tipo == 'actividad' else '#cot-material').select_option(codigo)
    page.locator('#cot-linea-cantidad').fill(str(cantidad))
    page.locator('#cot-agregar').click()
    sync_expect = __import__('playwright.sync_api', fromlist=['expect']).expect
    sync_expect(page.locator('#cot-estado')).to_contain_text('Agregado:')


@pytest.fixture
def servidor(tmp_path):
    s = ReynaServer(tmp_path, 0); t = threading.Thread(target=s.serve_forever, daemon=True); t.start()
    yield s
    s.shutdown(); t.join(); s.server_close()


def test_e48_e50_e51_cotizar_dia_1_sin_familias(servidor):
    sync = pytest.importorskip('playwright.sync_api')
    with sync.sync_playwright() as p:
        b, page = _abrir(sync, p, servidor)
        ir_a_pestana(page, '#cotizador')
        paso1 = page.locator('#pedido-paso-cliente')
        # E51: la cotización por actividades está en el paso 1, abierta, con su propio precio opcional
        sync.expect(paso1.locator('#cot-avanzado')).to_be_visible(timeout=30000)
        assert page.locator('#cot-avanzado').evaluate('e => e.open')
        sync.expect(paso1.locator('#cot-precio')).to_be_visible()
        assert page.locator('#pedido-cantidad').input_value() == ''
        assert page.locator('#cot-linea-cantidad').input_value() == ''
        # E49: nombre + unidad, con el código secundario
        sync.expect(page.locator('#cot-actividad option[value="BOB"]')).to_have_text('Bobinado (h) · BOB')
        sync.expect(page.locator('#cot-material option[value="MAT_COBRE"]')).to_have_text('Cobre (kg) · MAT_COBRE')
        for tipo, codigo, q in [('actividad', 'DES', 40), ('actividad', 'BOB', 100), ('actividad', 'PRU', 20), ('material', 'MAT_COBRE', 29.4)]:
            _agregar(page, tipo, codigo, q)
        filas = page.locator('#cot-lista tbody tr')
        assert filas.count() == 4                                            # E50: una línea por «Agregar»
        sync.expect(page.locator('#cot-lista')).to_contain_text('Cobre (kg)')
        assert page.locator('#cot-lista tbody tr', has_text='MAT_COBRE').locator('td').nth(3).inner_text() == '29.4'
        # sin precio: da el costo, sin pedir nada de otro paso
        page.locator('#cot-cotizar').click()
        sync.expect(page.locator('#cot-estado')).to_contain_text('Costo: S/ 4,059.71', timeout=30000)
        sync.expect(page.locator('#cot-estado')).to_contain_text('sin precio de mercado')
        assert page.locator('#pedido-paso-resultado').is_hidden()
        sync.expect(page.locator('#cot-resultado')).to_contain_text('Bobinado (h)')
        # con precio 6000
        page.locator('#cot-precio').fill('6000')
        page.locator('#cot-cotizar').click()
        sync.expect(page.locator('#cot-estado')).to_contain_text('brecha', timeout=30000)
        sync.expect(page.locator('#cot-estado')).to_contain_text('Costo: S/ 4,059.71')
        # quitar y vaciar
        page.locator('#cot-lista tbody tr', has_text='MAT_COBRE').get_by_role('button', name='Quitar').click()
        assert page.locator('#cot-lista tbody tr').count() == 3
        page.locator('#cot-vaciar').click()
        assert page.locator('#cot-lista tbody tr').count() == 0
        page.locator('#cot-cotizar').click()
        sync.expect(page.locator('#cot-estado')).to_contain_text('Agrega al menos una línea')
        b.close()


def test_e47_planta_por_bloques_con_montos(servidor):
    sync = pytest.importorskip('playwright.sync_api')
    with sync.sync_playwright() as p:
        b, page = _abrir(sync, p, servidor)
        ir_a_pestana(page, '#dashboard')
        bloques = page.locator('#planta-bloques > button')
        assert bloques.count() == 4
        assert [x.split(' (')[0] for x in bloques.all_inner_texts()] == ['Recursos', 'Centros', 'Actividades', 'Órdenes']
        assert all('S/ ' in x for x in bloques.all_inner_texts())
        assert page.locator('#planta-nodos button').count() == 0             # vista inicial: solo los 4 bloques
        assert page.locator('#planta-enlaces .planta-arista').count() == 0
        page.locator('#planta-bloques > button[data-bloque="Actividades"]').click()
        nodos = page.locator('#planta-nodos button')
        assert nodos.count() == 3 and all(x.split(' · ')[0] in {'Desarmado (h)', 'Bobinado (h)', 'Pruebas (h)'} for x in nodos.all_inner_texts())
        page.locator('#planta-nodos button[data-nodo="BOB"]').click()
        aristas = page.locator('#planta-enlaces .planta-arista')
        assert aristas.count() > 0
        textos = aristas.all_inner_texts()
        assert all('BOB' in x or 'Bobinado' in x for x in textos)
        assert not any('S/ —' in x for x in textos)
        b.close()


def test_e47_monto_ausente_se_explica_no_guion():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[1] / 'src/reyna_local/web/index.html').read_text(encoding='utf-8')
    assert 'este resultado se publicó sin el monto del tramo' in s
    assert "S/ ${value(t.monto_tramo)} → " not in s

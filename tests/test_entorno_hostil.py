"""C37-7: libros dañados, datos ausentes, concurrencia y oráculo independiente."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from openpyxl import load_workbook
from nav_helpers import ir_a_pestana
from reyna_local import calculo_local, libro_dbd
from reyna_local.__main__ import ReynaServer


ROOT = Path(__file__).resolve().parents[1]
HOSTILES = ROOT / 'tests/datos/libros_hostiles'
LIBRO = ROOT / 'casos/libros/segundo.xlsx'


@pytest.mark.parametrize(('archivo', 'esperado'), [
    ('01_hoja_obligatoria_borrada.xlsx', 'Falta la hoja CRITERIO'),
    ('02_celdas_vacias_MEDIDA.xlsx', 'Hoja MEDIDA, fila 184'),
    ('03_texto_en_monto.xlsx', 'Hoja VENTA, fila 14'),
    ('04_fechas_al_reves.xlsx', 'Hoja PERIODO, fila 8: PER_INI (20250731) es posterior a PER_FIN (20250701)'),
    ('05_codigo_duplicado.xlsx', 'Hoja OBJETO, fila 18: clave OBJ_NUM «OT-SRV-REB-2025-07» repetida'),
    ('07_archivo_truncado.xlsx', 'El archivo no es un libro Excel (.xlsx) legible.'),
])
def test_libros_hostiles_se_rechazan_con_explicacion(archivo, esperado):
    fuente = HOSTILES / archivo
    antes = hashlib.sha256(fuente.read_bytes()).digest()
    errores = libro_dbd.validar(fuente)
    assert any(esperado in e for e in errores)
    assert all('Traceback' not in e for e in errores)
    assert hashlib.sha256(fuente.read_bytes()).digest() == antes


def test_clave_compuesta_del_dbd_y_fila_real(tmp_path):
    copia = tmp_path / 'duplicada.xlsx'
    shutil.copyfile(LIBRO, copia)
    wb = load_workbook(copia)
    hoja = wb['LINEA']
    fila = [c.value for c in hoja[2]]
    hoja.append([None] * hoja.max_column)
    hoja.append(fila)
    numero = hoja.max_row
    wb.save(copia)
    wb.close()
    errores = libro_dbd.validar(copia)
    assert any(f'Hoja LINEA, fila {numero}:' in e and 'LIN_EVE' in e and 'LIN_NUM' in e and 'repetida' in e for e in errores)


@pytest.mark.parametrize(('hoja', 'columna'), [('LINEA', 'LIN_MTO'), ('LINEA', 'LIN_CAN'),
                                               ('LINEA', 'LIN_CU_DOC'), ('VENTA', 'VTA_ING')])
def test_numero_como_texto_se_rechaza(tmp_path, hoja, columna):
    copia = tmp_path / f'{hoja}_{columna}.xlsx'
    shutil.copyfile(LIBRO, copia)
    wb = load_workbook(copia)
    ws = wb[hoja]
    cabecera = [c.value for c in ws[1]]
    ws.cell(2, cabecera.index(columna) + 1).value = '30000'
    wb.save(copia)
    wb.close()
    errores = libro_dbd.validar(copia)
    assert any(f'Hoja {hoja}, fila 2:' in e and columna in e for e in errores)


def test_criterio_cero_se_rechaza_al_cargar(tmp_path):
    fuente = HOSTILES / '06_criterio_suma_cero.xlsx'
    ficha, errores = calculo_local.registrar(tmp_path, fuente.read_bytes(), fuente.name)
    assert any('Hoja MEDIDA' in e and 'DES_OT' in e and 'suma 0' in e for e in errores)
    assert any('Hoja MEDIDA' in a and 'DES_OT' in a and 'suma 0' in a for a in libro_dbd.advertencias(fuente))


def test_pieza24_libros_hostiles_con_expectativas_corregidas():
    script = HOSTILES / 'verificar_pieza24.py'
    p = subprocess.run([sys.executable, '-I', str(script), str(ROOT / 'src'), str(HOSTILES)],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    assert 'PIEZA 24: OK' in p.stdout


def test_controles_sanos_y_dos_calculos_simultaneos(tmp_path):
    original = hashlib.sha256(LIBRO.read_bytes()).digest()
    assert libro_dbd.validar(HOSTILES / '00_control_sin_defecto.xlsx') == []
    assert libro_dbd.validar(HOSTILES / '08_columnas_otro_orden.xlsx') == []
    carpeta = tmp_path / 'datos'
    (carpeta / 'libros').mkdir(parents=True)
    shutil.copyfile(LIBRO, carpeta / 'libros' / 'servitec_hostil.xlsx')

    def calcular():
        result = calculo_local.calcular(carpeta, '2025-07', 'REAL', 'servitec_hostil')
        return {o['producto']: o['costo_total'] for o in result['objetos']}

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: calcular(), range(2)))
    assert a == b == {'REB': 22975.0, 'MPR': 5165.0}
    shutil.copyfile(HOSTILES / '08_columnas_otro_orden.xlsx', carpeta / 'libros' / 'columnas_reordenadas.xlsx')
    reordenado = calculo_local.calcular(carpeta, '2025-07', 'REAL', 'columnas_reordenadas')
    assert {o['producto']: o['costo_total'] for o in reordenado['objetos']} == a
    assert hashlib.sha256(LIBRO.read_bytes()).digest() == original


def test_mensajes_de_carga_en_chromium(tmp_path):
    sync = pytest.importorskip('playwright.sync_api')
    server = ReynaServer(tmp_path, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync.sync_playwright() as p:
            try:
                browser = p.chromium.launch(args=['--no-sandbox'])
            except Exception:
                browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
            try:
                page = browser.new_page()
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                ir_a_pestana(page, '#cargar-libro')
                capturas = Path(os.environ['C37_7_CAPTURAS']) if os.environ.get('C37_7_CAPTURAS') else None
                if capturas:
                    capturas.mkdir(parents=True, exist_ok=True)
                for archivo, texto in [('01_hoja_obligatoria_borrada.xlsx', 'CRITERIO'),
                                       ('02_celdas_vacias_MEDIDA.xlsx', 'MEDIDA'),
                                       ('03_texto_en_monto.xlsx', 'VENTA'),
                                       ('07_archivo_truncado.xlsx', 'no es un libro Excel')]:
                    page.locator('#libro-archivo').set_input_files(str(HOSTILES / archivo))
                    sync.expect(page.locator('#libro-errores')).to_contain_text(texto, timeout=30000)
                    assert 'Traceback' not in page.locator('#libro-errores').inner_text()
                    if capturas:
                        page.screenshot(path=str(capturas / f'{archivo[:2]}_error.png'), full_page=True)
            finally:
                browser.close()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_html_de_consulta_con_red_desactivada(tmp_path):
    """Comprueba el HTML de consulta; no sustituye una prueba del EXE de Windows."""
    sync = pytest.importorskip('playwright.sync_api')
    from reyna_local.exportar import sistema_html
    result = json.loads((ROOT / 'datos/resultados/segundo_2025-07_REAL.json').read_text(encoding='utf-8'))
    page_file = sistema_html({'segundo_2025-07_REAL': result},
                             {'id': 'segundo', 'nombre': 'SERVITEC', 'periodos': ['2025-07']}, tmp_path / 'offline.html')
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(args=['--no-sandbox'])
        except Exception:
            browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        try:
            context = browser.new_context(offline=True)
            page = context.new_page()
            page.set_content(page_file.read_text(encoding='utf-8'), wait_until='load')
            page.locator('#result-periodo').fill('2025-07')
            page.locator('#result-cargar').click()
            sync.expect(page.locator('#result-status')).to_contain_text('actualizados', timeout=30000)
            assert page.locator('#result-kpis').inner_text()
        finally:
            browser.close()


@pytest.mark.skipif(not (shutil.which('soffice') or shutil.which('libreoffice')),
                    reason='El oráculo Excel requiere LibreOffice para recalcular las fórmulas.')
def test_oraculo_servitec_recien_calculado_coincide_por_orden_y_etapa():
    script = ROOT / 'tests/datos/oraculo_servitec/verificar_pieza30.py'
    p = subprocess.run([sys.executable, '-I', str(script), str(ROOT), str(LIBRO)],
                       capture_output=True, text=True, timeout=180, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    assert 'PIEZA 30: OK' in p.stdout and p.stdout.count('0.00') >= 2

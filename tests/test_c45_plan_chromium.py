"""Aceptación HTTP reservada a Claude; el fixture jamás habilita ejecución real."""
import threading
from pathlib import Path
import pytest
from reyna_local.__main__ import ReynaServer
from reyna_local.calculo_local import calcular
ROOT=Path(__file__).resolve().parents[1]

def test_c45_plan_gerente_operario(tmp_path):
    pulp=pytest.importorskip('pulp', reason='PuLP no instalado: aceptación del plan requiere CBC oficial')
    if not pulp.PULP_CBC_CMD().available(): pytest.skip('CBC oficial requerido')
    sync=pytest.importorskip('playwright.sync_api')
    calcular(tmp_path,'2025-03','REAL','ensambladora')
    srv=ReynaServer(tmp_path,0); t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
    try:
        with sync.sync_playwright() as p:
            try: b=p.chromium.launch(args=['--no-sandbox'])
            except Exception: b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            try:
                page=b.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{srv.server_port}/#planeamiento')
                page.locator('#result-empresa').select_option('ensambladora');page.locator('#result-periodo').fill('2025-03');page.locator('#result-periodo').dispatch_event('change')
                page.locator('#plan-archivo').set_input_files(ROOT/'docs/entrega/evidencias/PLAN_ENSAMBLADORA_C39_ENSAYO.xlsx')
                page.locator('#plan-ensayo').check();page.locator('#plan-cargar').click();sync.expect(page.locator('#plan-estado')).to_have_text('Consulta completada',timeout=30000)
                page.locator('#plan-rol').select_option('operario');page.locator('#plan-diagnostico').click();sync.expect(page.locator('#plan-estado')).to_have_text('Consulta completada',timeout=30000)
                page.locator('#plan-recurso').select_option(index=0);page.locator('#plan-consultar-operario').click();sync.expect(page.locator('#plan-estado')).to_have_text('Consulta completada',timeout=30000);sync.expect(page.locator('#plan-instruccion')).to_have_text('Sin instrucción aprobada')
                page.locator('#plan-rol').select_option('gerente');page.locator('#plan-inicial').click();sync.expect(page.locator('#plan-aprobar')).to_be_enabled(timeout=40000)
                page.locator('#plan-aprobar').click();sync.expect(page.locator('#plan-propuesta')).to_have_text('Sin propuesta pendiente',timeout=30000)
                page.locator('#plan-rol').select_option('operario');page.locator('#plan-diagnostico').click();sync.expect(page.locator('#plan-estado')).to_have_text('Consulta completada',timeout=30000)
                page.locator('#plan-recurso').select_option(index=0);page.locator('#plan-consultar-operario').click();sync.expect(page.locator('#plan-instruccion')).to_have_text('Datos de prueba: no ejecutar instrucciones',timeout=30000)
                assert not errors,errors
            finally:b.close()
    finally:srv.shutdown();t.join();srv.server_close()

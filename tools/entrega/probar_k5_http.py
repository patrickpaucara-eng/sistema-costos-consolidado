"""Ejecutar con PYTHONPATH=src en repo/ y la ruta al JSON REAL generado."""
import json, shutil, tempfile, threading, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from reyna_local.__main__ import ReynaServer
from reyna_local.decidir import optimizar_mezcla_componente

r=json.loads(Path(sys.argv[1]).read_text())
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); (root/'libros').mkdir(); (root/'resultados').mkdir()
    shutil.copyfile('casos/libros/ensambladora.xlsx',root/'libros/ensambladora.xlsx')
    (root/'resultados/ensambladora_2025-03_REAL.json').write_text(json.dumps(r))
    s=ReynaServer(root,0); t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page(); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{s.server_port}/#decidir',timeout=15000,wait_until='domcontentloaded')
            page.wait_for_function("document.querySelector('#result-empresa option[value=ensambladora]')",timeout=15000)
            page.select_option('#result-empresa','ensambladora');page.fill('#result-periodo','2025-03');page.dispatch_event('#result-periodo','change')
            page.wait_for_function("document.querySelector('#k5-componente option[value=CMP_MOTOR_D1]')",timeout=30000)
            page.select_option('#k5-componente','CMP_MOTOR_D1');page.fill('#k5-unidades','8');page.fill('#k5-precio','9000');page.fill('#k5-max-fab','4');page.fill('#k5-fraccion','.25')
            horas={a:round(h*4.5,4) for a,h in r['costos_relevantes']['horas_unitarias']['CMP_MOTOR_D1'].items()}
            for a,h in horas.items(): page.fill(f'#k5-horas input[data-actividad="{a}"]',str(h))
            esperado=optimizar_mezcla_componente(r,'CMP_MOTOR_D1',8,9000,max_fabricar=4,fraccion_fijo_evitable=.25,horas_disponibles=horas)
            with page.expect_response(lambda res:'/api/decidir' in res.url and res.request.method=='POST',timeout=20000) as response:
                page.click('#k5-evaluar')
            actual=response.value.json(); assert actual==esperado, (actual,esperado)
            page.wait_for_function("document.querySelector('#k5-resultado tbody tr')",timeout=10000)
            assert not errors,errors
            print('HTTP Chromium OK: API, formulario K5, DOM y alternativas',actual['fabricar'],actual['comprar'],actual['costo_relevante']);browser.close()
    finally: s.shutdown();t.join();s.server_close()

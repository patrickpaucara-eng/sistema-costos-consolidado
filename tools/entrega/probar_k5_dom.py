"""Prueba DOM sin navegación: API real por urllib; navegador recibe respuesta congelada."""
import json, shutil, tempfile, threading, sys
from pathlib import Path
from urllib.request import Request, urlopen
from playwright.sync_api import sync_playwright
from reyna_local.__main__ import ReynaServer
r=json.loads(Path(sys.argv[1]).read_text())
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); (root/'libros').mkdir(); (root/'resultados').mkdir()
    shutil.copyfile('casos/libros/ensambladora.xlsx',root/'libros/ensambladora.xlsx')
    (root/'resultados/ensambladora_2025-03_REAL.json').write_text(json.dumps(r))
    s=ReynaServer(root,0); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
    base=f'http://127.0.0.1:{s.server_port}'
    try:
        horas={a:round(h*4.5,4) for a,h in r['costos_relevantes']['horas_unitarias']['CMP_MOTOR_D1'].items()}
        body=dict(empresa='ensambladora',periodo='2025-03',caso='mezcla_componente',producto='CMP_MOTOR_D1',unidades=8,precio_compra=9000,max_fabricar=4,max_comprar=None,fraccion_fijo_evitable=.25,costo_mantener=0,costo_transicion=0,oportunidad_unitaria=0,horas_disponibles=horas)
        with urlopen(Request(base+'/api/decidir',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}),timeout=10) as f: esperado=json.load(f)
        libros={'libros':[{'id':'ensambladora','nombre':'Ensambladora','periodos':['2025-03']}]}
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            mock='''<script>window.__capturaK5=null; const datosK4 = '''+json.dumps({'resultado':r,'libros':libros,'respuesta':esperado},ensure_ascii=True).replace('</','<\\/')+''';window.fetch=async (url,opts)=>{const u=String(url);let d={};if(u.startsWith('/api/libros'))d=datosK4.libros;else if(u.startsWith('/api/resultados'))d=datosK4.resultado;else if(u.startsWith('/api/decidir')){window.__capturaK5=JSON.parse(opts.body);d=datosK4.respuesta;}else return new Response('{}',{status:404});return new Response(JSON.stringify(d),{status:200,headers:{'Content-Type':'application/json'}});};</script>'''
            html=Path('src/reyna_local/web/index.html').read_text();page.set_content(html.replace('<head>','<head>'+mock,1),wait_until='domcontentloaded')
            page.wait_for_function("document.querySelector('#k5-componente option[value=CMP_MOTOR_D1]')",timeout=10000)
            page.evaluate("document.querySelector('#decidir').hidden=false; document.querySelector('#decidir').style.display='block'")
            page.evaluate("""(horas)=>{const d=document;const sel=d.querySelector('#k5-componente');sel.value='CMP_MOTOR_D1';sel.dispatchEvent(new Event('change'));for(const [id,v] of Object.entries({'k5-unidades':'8','k5-precio':'9000','k5-max-fab':'4','k5-fraccion':'0.25'}))d.getElementById(id).value=v;for(const i of d.querySelectorAll('#k5-horas input'))i.value=String(horas[i.dataset.actividad]);d.querySelector('#k5-mezcla-form').requestSubmit();}""",horas)
            page.wait_for_function("window.__capturaK5 && document.querySelector('#k5-resultado tbody tr')",timeout=10000)
            capt=page.evaluate('window.__capturaK5');assert capt==body,(capt,body)
            assert page.locator('#k5-estado').inner_text().startswith(esperado['estado'])
            assert page.locator('#k5-alternativas tbody tr').count()==len(esperado['alternativas'])
            assert not errors,errors
            print('Chromium DOM + API HTTP independiente OK. Resultado:',esperado['fabricar'],esperado['comprar'],esperado['costo_relevante']); browser.close()
    finally: s.shutdown();t.join();s.server_close()

"""Comprueba presentación DOM con resultado obtenido antes por HTTP real.
No equivale a navegación HTTP de Chromium, bloqueada en entorno de chat.
"""
import json, shutil, tempfile, threading
from pathlib import Path
from urllib.request import Request, urlopen
from decimal import Decimal
from playwright.sync_api import sync_playwright
from reyna_local.__main__ import ReynaServer

with tempfile.TemporaryDirectory() as tmp:
    s=ReynaServer(Path(tmp),0); t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:
        u=f'http://127.0.0.1:{s.server_port}/api/calcular?empresa=ensambladora_wip&periodo=2025-03&sintesis=REAL'
        with urlopen(Request(u,data=b'{}',headers={'Content-Type':'application/json'}),timeout=90) as f:r=json.load(f)
        cuadre=r['procesos'][0]['importes_presentacion']; assert Decimal(str(cuadre['ajuste_redondeo']))==Decimal('.01')
        with sync_playwright() as p:
            b=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=b.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            data=json.dumps({'resultado':r,'libros':{'libros':[{'id':'ensambladora_wip','nombre':'Ensambladora WIP','periodos':['2025-03']}]}},ensure_ascii=True).replace('</','<\\/')
            mock='<script>const datos='+data+''';window.fetch=async (url)=>{const u=String(url);const d=u.startsWith('/api/libros')?datos.libros:u.startsWith('/api/resultados')?datos.resultado:{};return new Response(JSON.stringify(d),{status:200,headers:{'Content-Type':'application/json'}});};</script>'''
            html=Path('src/reyna_local/web/index.html').read_text();page.set_content(html.replace('<head>','<head>'+mock,1),wait_until='domcontentloaded')
            page.wait_for_function("document.querySelector('#k5-procesos tbody tr')",timeout=15000)
            c=page.locator('#k5-procesos tbody tr').first.locator('td').all_text_contents()
            assert len(c)==6,c
            def n(x):return Decimal(x.replace(',','').replace(' ','').replace('\xa0',''))
            vals=[n(x) for x in c[1:]]
            assert vals==[Decimal(str(cuadre[k])) for k in ('costo_a_distribuir','costo_terminadas','costo_final','perdida_anormal','ajuste_redondeo')],(c,cuadre)
            assert vals[0]==sum(vals[1:]);assert not errors,errors
            print('HTTP API real + Chromium DOM OK:',c);b.close()
    finally:s.shutdown();t.join();s.server_close()

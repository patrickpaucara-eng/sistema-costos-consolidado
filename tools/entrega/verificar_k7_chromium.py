"""Prueba K7 en Chromium. El modo DOM usa las funciones originales de la vista,
el contrato real y HTML original, sin red; la API se prueba con pytest.
Uso: PYTHONPATH=src python tools/entrega/verificar_k7_chromium.py resultado.json
"""
import json, sys, os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]

def verificar(resultado):
    # La política del entorno bloquea todas las navegaciones. No se cambia.
    # Extraer literalmente la sección y funciones del archivo servido, no una maqueta.
    html=(ROOT/'src/reyna_local/web/index.html').read_text()
    sec=html[html.index('<section id="costos"'):]; sec=sec[:sec.index('</section>')+10]
    helpers=html[html.index('  const $ = id => document.getElementById(id);'):]; helpers=helpers[:helpers.index('  for (const [globalId')]
    k7=html[html.index('  function pintarK7(r)'):html.index('  function render(r,empresa)')]
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']); p=b.new_page(viewport={'width':1440,'height':1000}); errores=[]; p.on('pageerror',lambda e:errores.append(str(e)))
        p.set_content(sec)
        p.evaluate('(r)=>{'+helpers+k7+'pintarK7(r);}',resultado)
        root=p.locator('#k7-niveles'); expect(root).to_be_visible(); producto=root.locator(':scope > details').filter(has_text='MOTOTAXI_D1').first
        producto.locator(':scope > summary').click(); comp=producto.locator(':scope > details').filter(has_text='CMP_MOTOR_D1').first
        if not comp.count(): comp=producto.locator(':scope > details').filter(has_text='MOTOR_D1').first
        comp.locator(':scope > summary').click(); expect(comp.locator(':scope > table')).to_be_visible()
        sub=comp.locator(':scope > details').first; sub.locator(':scope > summary').click()
        proc=sub.locator(':scope > details').filter(has_text='FUNDICION').first; proc.locator(':scope > summary').click(); expect(proc.locator(':scope > table')).to_be_visible()
        expect(p.locator('#k7-variantes table')).to_be_visible(); expect(p.locator('#k7-inductores table')).to_be_visible()
        assert p.locator('#k7-variantes tbody tr').count()>0 and p.locator('#k7-inductores tbody tr').count()==len(resultado['inductores_propuestos'])
        assert not errores,errores
        print('Chromium',b.version,'K7 DOM OK: árbol, traza, proceso, variantes e inductores; errores JS:',errores)
        b.close()

if __name__=='__main__': verificar(json.loads(Path(sys.argv[1]).read_text()))

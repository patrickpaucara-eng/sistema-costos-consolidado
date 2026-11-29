"""Mapa único del sistema (A costos + B planeamiento) en un solo HTML.
No es una unión de páginas: el panorama es la entrada y cada pieza que se toca abre su lente de detalle fino.
Fuentes (se regeneran primero): sistema-actual-reyna.html (panorama, Modelo 3 de Oria), mn01.py (pantallas de A,
reparto P1–P7 con matrices, cotizar, confianza), gen.py (planeamiento B V3). Uso: python tools/mapa_b/integrado.py"""
import re, pathlib, subprocess, sys
R = pathlib.Path(__file__).resolve().parents[2]; D = R / 'docs/diagramas'
for g in ('mn01.py', 'gen.py'):
    subprocess.run([sys.executable, str(R / 'tools/mapa_b' / g)], cwd=R, check=True, capture_output=True)


def partes(html):
    css = '\n'.join(re.findall(r'<style>(.*?)</style>', html, re.S))
    body = re.search(r'<body[^>]*>(.*)</body>', html, re.S).group(1)
    js = '\n'.join(re.findall(r'<script>(.*?)</script>', body, re.S))
    body = re.sub(r'<script>.*?</script>', '', body, flags=re.S)
    return css, body, js


def alcance(css, sc):
    """Antepone el alcance a cada selector (no a :root, body, @-reglas)."""
    out = []
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css):
        sel, dec = m.group(1).strip(), m.group(2)
        if sel.startswith('@') or sel.startswith(':root'): out.append(f'{sel}{{{dec}}}'); continue
        sels = []
        for s in sel.split(','):
            s = s.strip()
            if s in ('body', 'html', '*'): continue
            sels.append(f'{sc} {s}')
        if sels: out.append(f'{",".join(sels)}{{{dec}}}')
    root = re.search(r':root\{[^}]*\}', css)
    return (root.group(0) if root else '') + '\n' + '\n'.join(out)


pan_css, pan_body, _ = partes((D / 'sistema-actual-reyna.html').read_text(encoding='utf-8'))
a_css, a_body, a_js = partes((D / 'mapa-detalle-mn01.html').read_text(encoding='utf-8'))
b_css, b_body, b_js = partes((D / 'mapa-detalle-mn02.html').read_text(encoding='utf-8'))
svg_pan = re.search(r'<svg.*?</svg>', pan_body, re.S).group(0)
ley_pan = re.search(r'<div class="ley">.*?</div>', pan_body, re.S).group(0)

# A: se reparte por títulos h2 en lentes distintas
trozos = re.split(r'(?=<h2>)', re.sub(r'^\s*<div class="w">|</div>\s*$', '', a_body.strip()))
a_pre = re.sub(r'<h1>.*?</h1>', '', trozos[0], flags=re.S)
a = {re.search(r'<h2>(.*?)</h2>', t).group(1): t for t in trozos[1:]}
k = lambda p: next(v for kk, v in a.items() if kk.startswith(p))
reparto, cotizar, conf, codigo = k('EL REPARTO'), k('COTIZAR'), k('CONFIANZA'), k('CÓDIGO')
svgs = re.findall(r"<svg.*?</svg>", conf, re.S)
escalera, cot_vs_pre = svgs[0], svgs[1]
b_body = re.sub(r'<h1>.*?</h1>', '', b_body, flags=re.S)
old = (R / 'tools/mapa_b/tablas_ab.html').read_text(encoding='utf-8')   # tablas de frontera y contaminación (se editan aquí)
tablas = re.findall(r'<h2>(Frontera A → B.*?|Contaminación.*?)</h2>\s*(<table>.*?</table>)', old, re.S)
frontera = next((t for h, t in tablas if h.startswith('Frontera')), '')
contamina = next((t for h, t in tablas if h.startswith('Contaminación')), '')

LENTES = [  # id, botón, pregunta que responde
 ('pan', 'Panorama', '¿Qué hace el sistema completo y cómo se conectan sus partes?'),
 ('costo', 'Formar el costo', '¿Cómo pasa cada sol del recurso a la orden? (Modelo 3 de Oria, P1–P7)'),
 ('pant', 'Pantallas de A', '¿Qué pantalla usa qué dato, qué decisión permite y qué falla?'),
 ('cot', 'Cotizar', '¿Cómo cotizo un pedido, incluso de un producto nuevo?'),
 ('conf', 'Confianza', '¿Por qué creerle a cada número?'),
 ('plan', 'Planeamiento (B)', '¿Cómo se programa lo comprometido y salen los presupuestos?'),
 ('front', 'Frontera A ↔ B', '¿Qué pasa de costos a planeamiento y qué no?'),
 ('pend', 'Estado y pendientes', '¿Qué corre, qué falta y qué está contaminado por los ejercicios?'),
]
# pieza del panorama → lente (por la primera palabra de su <title>)
ENLACE = {'Lo': 'costo', 'Centro': 'costo', 'Actividad': 'costo', 'Costo': 'costo', 'Producto': 'costo', 'Material': 'costo',
          'El': 'pant', 'REAL:': 'pant', 'CONTABLE:': 'pant', 'ESTIMADO:': 'pant', 'Inventarios': 'pant', 'Gerencia:': 'pant',
          'Contabilidad:': 'pant', 'Analítica:': 'pant', 'ERP': 'pant', 'Libro': 'pant', 'Validación': 'pant', 'Operación': 'pant',
          'Adaptador': 'pant', 'Cotizar': 'cot', 'Planeamiento': 'plan', 'Pruebas': 'conf', 'Ruta': 'conf', 'Cierre': 'conf',
          'Sello': 'conf', 'Reportes': 'pant', 'Ficha': 'conf', 'ABC': 'conf', 'Oráculo': 'conf', 'Precisión': 'conf'}
css = f"""
*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ee;color:#1d2433;font:15px/1.35 "Segoe UI",system-ui,sans-serif}}
.top{{position:sticky;top:0;z-index:20;background:#1d2433;color:#fff;padding:10px 18px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.top b{{font-size:16px;margin-right:8px}}.top button{{font:inherit;font-size:13px;padding:5px 12px;border-radius:16px;border:1px solid #5b6474;background:#2b3448;color:#fff;cursor:pointer}}
.top button[aria-pressed=true]{{background:#ffb627;color:#1d2433;border-color:#ffb627;font-weight:700}}
.lente{{display:none;max-width:1320px;margin:0 auto;padding:10px 18px 30px}}.lente.on{{display:block}}
.preg{{font-size:18px;font-weight:700;margin:10px 0 4px}}.miga{{color:#5b6474;font-size:13px;margin-bottom:8px}}
.vuelve{{font:inherit;font-size:13px;border:1px solid #9aa3b2;background:#fff;border-radius:14px;padding:3px 10px;cursor:pointer}}
.nota{{background:#fff;border-left:5px solid #7a4bd1;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:14px}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px}}th,td{{border:1px solid #d5d9e0;padding:5px 7px;text-align:left;vertical-align:top}}th{{background:#eef1f5}}
.tag{{font-size:11px;padding:1px 6px;border-radius:8px;color:#fff}}.t-ok{{background:#3a9a5b}}.t-par{{background:#d08a1e}}.t-no{{background:#8a8f98}}.t-dec{{background:#d6453d}}
#l-pan g.p{{cursor:pointer}}#l-pan g.p:hover>rect{{stroke:#e0567a!important;stroke-width:3!important}}
.dos{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}.dos svg{{background:#fff;border-radius:12px}}
"""
css += alcance(pan_css, '#l-pan') + alcance(a_css, '.ja') + alcance(b_css, '#l-plan')


def lente(i, cuerpo, nota=''):
    _, nom, preg = next(x for x in LENTES if x[0] == i)
    vuelve = '' if i == 'pan' else '<button class="vuelve" data-ir="pan">← Panorama</button> '
    return (f'<section class="lente" id="l-{i}"><div class="miga">{vuelve}Mapa del sistema › {nom}</div>'
            f'<div class="preg">{preg}</div>{nota}{cuerpo}</section>')


html = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa del sistema · costos (MN 01) y planeamiento (MN 02)</title><style>{css}</style></head><body>
<nav class="top"><b>Mapa del sistema</b>{''.join(f'<button data-ir="{i}" aria-pressed="false">{n}</button>' for i, n, _ in LENTES)}</nav>
{lente('pan', f'<div class="lienzo">{svg_pan}</div>{ley_pan}', '<div class="nota">Toca cualquier pieza del dibujo: se abre su lente con el detalle fino. Arriba están las mismas lentes por pregunta.</div>')}
{lente('costo', f'<div class="ja">{reparto}</div>', '<div class="nota">Lo que en el panorama es «recurso → centro → actividad → producto» aquí se ve etapa por etapa, con la <b>matriz de configuración</b> (cuánto le toca a cada destino) y la <b>matriz de cálculo</b> (cuánto le llega), como enseña Oria. El recíproco (P4B/P4E) se resuelve como sistema lineal.</div>')}
{lente('pant', f'<div class="ja">{a_pre}</div>', '<div class="nota">Cada pantalla de A: qué datos usa (y de dónde vienen), qué entrega y qué decisión permite. Los cinco semáforos son: datos · Oria · práctico · rápido · formato. Toca una pantalla para ver su detalle.</div>')}
{lente('cot', f'<div class="ja">{cotizar}</div>' + '<div class="nota"><b>Producto sin historia (atributos):</b> el cliente da kW, polos y fases → horas por actividad = regla de ingeniería mezclada con la historia, peso n/(n+k) → costo = horas × tasa ABC. Ejemplo SERVITEC: motor de 15 kW, 4 polos, trifásico = <b>S/ 2,192.97</b> (ingeniería 38 % · historia 62 %, n = 8), PRELIMINAR porque extrapola. Pantalla pendiente (OT-C43).</div>')}
{lente('conf', f'<div class="ja"><div style="max-width:700px">{escalera}</div></div>' + '<div class="nota"><b>Ficha de fundamento (R1):</b> tasa, base, ocio, relevancia y proporcionalidad por regresión (Oria SEM 03); reproduce MINCUAD (R² 0.9655 / 0.3019). <b>ABC frente a tradicional (R4):</b> caso P10 de Oria, TV19 135.51 frente a 89.72 (sobrecosteado), TV20 54.21 frente a 83.64 (subcosteado). <b>Oráculo SERVITEC:</b> diferencia 0.00. <b>Precisión:</b> se mide contra lo ingenuo y se dice cuándo no se gana.</div>')}
{lente('plan', b_body)}
{lente('front', f'<div class="ja"><div style="max-width:700px">{cot_vs_pre}</div></div><h3>Lo que B lee de A</h3>{frontera}')}
{lente('pend', f'<div class="ja">{codigo}</div><h3>Contaminación por los ejercicios (Marbell, Superiora)</h3>{contamina}')}
<script>
const L=[...document.querySelectorAll('.lente')],B=[...document.querySelectorAll('[data-ir]')];
function ir(i){{L.forEach(x=>x.classList.toggle('on',x.id==='l-'+i));document.querySelectorAll('.top button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.ir===i));
 history.replaceState(null,'','#'+i);window.scrollTo({{top:0}});}}
B.forEach(b=>b.addEventListener('click',()=>ir(b.dataset.ir)));
const E={ENLACE!r};
document.querySelectorAll('#l-pan g.p').forEach(g=>{{const t=(g.querySelector('title')||{{}}).textContent||'';const w=t.split(/\\s+/)[0];const d=E[w];
 if(d){{g.addEventListener('click',()=>ir(d));const tt=g.querySelector('title');if(tt)tt.textContent=t+'  → clic: ver detalle';}}}});
ir((location.hash||'#pan').slice(1)||'pan');
(function(){{{a_js}}})();
(function(){{{b_js}}})();
</script></body></html>"""
(D / 'mapa-sistema.html').write_text(html, encoding='utf-8')
print('ok', len(html))

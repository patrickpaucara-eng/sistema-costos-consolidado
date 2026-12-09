"""Genera un documento Word con las fuentes Python, HTML y otros textos del proyecto."""
from pathlib import Path
from hashlib import sha256
from docx import Document
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]


EXTENSIONES={'.py', '.html', '.css', '.js', '.json', '.txt', '.md', '.ps1', '.bat', '.spec', '.tpl'}


def _ordenar_rutas(rutas, raiz):
    # Identidad POSIX exacta; comparación portable y rechazo de colisiones.
    por_clave = {}
    for p in rutas:
        nombre = p.relative_to(raiz).as_posix()
        clave = nombre.casefold()
        if clave in por_clave:
            raise ValueError('Ruta duplicada o colisión portable: ' + nombre)
        por_clave[clave] = p
    return [por_clave[k] for k in sorted(por_clave)]


def rutas_fuente(raiz=ROOT):
    raiz=Path(raiz)
    return _ordenar_rutas((p for d in ('src', 'tools', 'casos') for p in (raiz / d).rglob('*')
                         if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts
                         and p.suffix.lower() in EXTENSIONES), raiz)


def generar_word(destino, raiz=ROOT):
    raiz=Path(raiz)
    rutas=rutas_fuente(raiz)
    doc = Document()
    doc.add_heading('Código fuente del proyecto', 0)
    doc.add_paragraph('Textos de src, tools y casos. Los libros binarios y otros insumos se conservan en el repositorio; no se convierten en código. Cada huella corresponde al archivo original, no a la maquetación de Word.')
    doc.add_heading('Índice', level=1)
    for ruta in rutas:
        doc.add_paragraph(ruta.relative_to(raiz).as_posix() + ' · SHA-256 ' + sha256(ruta.read_bytes()).hexdigest(), style='List Bullet')
    for ruta in rutas:
        doc.add_heading(ruta.relative_to(raiz).as_posix(), level=1)
        contenido = ruta.read_text(encoding='utf-8')
        # Un párrafo por archivo con saltos de línea (python-docx convierte '\n' en <w:br/>):
        # un párrafo por línea tardaba ~37 s al sumarse src/planeamiento (B) y vencía la descarga (RA-K6-2).
        parrafo = doc.add_paragraph()
        run = parrafo.add_run(contenido)
        run.font.name = 'Consolas'
        run.font.size = Pt(8)
    doc.save(destino)

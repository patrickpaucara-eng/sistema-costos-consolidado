"""C38-1: clasificación verificable sin alterar el libro recibido."""
from pathlib import Path
import shutil

from openpyxl import load_workbook

from reyna_local import flujo, libro_dbd

BASE = Path(__file__).resolve().parents[1] / 'casos' / 'libros' / 'segundo.xlsx'


def _libro(tmp_path, valor):
    p = tmp_path / 'caso.xlsx'
    shutil.copy(BASE, p)
    wb = load_workbook(p)
    ws = wb['TIPO_RECURSO']
    col = [c.value for c in ws[1]].index('TRE_ELE') + 1
    ws.cell(2, col, valor)
    wb.save(p)
    wb.close()
    return p


def test_desconocido_menciona_hoja_fila_y_valor(tmp_path):
    p = _libro(tmp_path, ' DESCONOCIDO ')
    errores = libro_dbd.validar(p)
    assert any('TIPO_RECURSO' in e and 'fila 2' in e and ' DESCONOCIDO ' in e for e in errores), errores


def test_tipo_se_normaliza_en_copia_no_en_original(tmp_path):
    p = _libro(tmp_path, ' mAt ')
    antes = p.read_bytes()
    assert libro_dbd.validar(p) == []
    preparado = flujo.preparar(p)
    assert p.read_bytes() == antes
    assert preparado != str(p)
    registros = libro_dbd._tablas(preparado, ['TIPO_RECURSO'])['TIPO_RECURSO'][1]
    assert registros[0]['TRE_ELE'] == 'MAT'


def test_catalogo_reconoce_producto_terminado_de_plantilla(tmp_path):
    p = _libro(tmp_path, 'MAT')
    assert not any('TIPO_RECURSO' in e and 'PT' in e for e in libro_dbd.validar(p))

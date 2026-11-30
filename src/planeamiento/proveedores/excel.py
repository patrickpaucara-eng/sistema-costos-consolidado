"""Libro C39-1 sin fórmulas ni valores por defecto. JSON escalar conserva precisión."""
import json
from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from ..c39 import SECCIONES, huella, validar_bloque

CAMPOS = {
    'capacidad': ('actividad','recurso','periodo','practica_h','comprometida_h','libre_h','ocio_h','fuente'),
    'recetas': ('producto','insumo','tipo','cantidad','merma','fuente'),
    'ordenes_abiertas': ('ot','producto','cantidad','valor_en_proceso','pendiente_h','fecha_compromiso'),
    'stock': ('recurso','almacen','cantidad','valor','costo_unitario'),
    'tasas': ('actividad','periodo','tasa','base','inductor'),
    'costos_unitarios': ('producto','variable','fijo_especifico','completo'),
    'faltantes': ('aviso',),
}
TEXTOS = {'version','actividad','recurso','periodo','fuente','producto','insumo','tipo','ot',
          'fecha_compromiso','almacen','base','inductor','aviso'}
NULOS = {'recurso','fecha_compromiso'}


def _valor(celda, campo):
    """Conserva tipos JSON; blancos no sustituyen números ni textos requeridos."""
    v = celda.value
    if celda.data_type in ('f','e'):
        raise ValueError('C39 Excel: fórmula/error en '+celda.coordinate)
    if campo in TEXTOS:
        if v is None and campo in NULOS:
            return None
        if not isinstance(v, str) or not v.strip():
            raise ValueError('C39 Excel: texto ausente '+campo)
        return v
    if isinstance(v, str):
        v = json.loads(v, object_pairs_hook=_pares)
    if v is None or isinstance(v, bool):
        raise ValueError('C39 Excel: valor ausente/inválido '+campo)
    return v


def _pares(pares):
    """No permite claves repetidas en las horas pendientes."""
    out = {}
    for k,v in pares:
        if k in out:
            raise ValueError('Clave repetida '+k)
        out[k] = v
    return out


def _leer_hoja(ws, campos):
    """Lee filas completas y exige cabeceras exactas."""
    filas = iter(ws.iter_rows())
    cab = next(filas, ())
    if tuple(c.value for c in cab) != campos:
        raise ValueError('C39 Excel: cabecera incorrecta '+ws.title)
    out = []
    for fila in filas:
        if all(c.value is None for c in fila):
            continue
        out.append({k:_valor(c,k) for k,c in zip(campos,fila)})
    return out


class ProveedorExcel:
    """Adaptador del libro con las siete listas del contrato."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def leer(self):
        """Una hoja ausente se declara; nunca se inventan filas."""
        w = load_workbook(self.ruta, read_only=True, data_only=False)
        try:
            if 'META' not in w:
                raise ValueError('C39 Excel: falta META')
            meta = _leer_hoja(w['META'], ('version','periodo'))
            if len(meta)!=1:
                raise ValueError('C39 Excel: META requiere una fila')
            b = dict(version=meta[0]['version'], periodo_base=meta[0]['periodo'])
            faltan = []
            for k in SECCIONES:
                if k not in w:
                    b[k] = []
                    faltan.append('Excel: falta hoja '+k)
                    continue
                filas = _leer_hoja(w[k], CAMPOS[k])
                b[k] = [r['aviso'] for r in filas] if k=='faltantes' else filas
            if 'riesgo' in w:
                filas = _leer_hoja(w['riesgo'], ('bloque',))
                if len(filas) != 1:
                    raise ValueError('C39 Excel: riesgo requiere una fila')
                b['riesgo'] = filas[0]['bloque']
            b['faltantes'].extend(faltan)
            b['huella'] = huella(b)
            return validar_bloque(b)
        finally:
            w.close()


def _escribir_hoja(w, nombre, campos, filas):
    """Números como texto JSON: Excel no trunca a quince dígitos."""
    s = w.create_sheet(nombre)
    s.append(campos)
    for fila in filas:
        s.append([fila[k] if k in TEXTOS or k=='version' else json.dumps(fila[k],ensure_ascii=False,allow_nan=False) for k in campos])
        for c in s[s.max_row]:
            if isinstance(c.value,str):
                c.data_type = 's'
    s.freeze_panes = 'A2'
    s.auto_filter.ref = s.dimensions
    for c in s[1]:
        c.font = Font(bold=True,color='FFFFFF')
        c.fill = PatternFill('solid',fgColor='17365D')
        s.column_dimensions[c.column_letter].width = max(19,len(c.value)+3)


def escribir(ruta, bloque=None):
    """Genera plantilla vacía o copia exacta de un bloque C39-1."""
    b = validar_bloque(bloque) if bloque is not None else None
    w = Workbook()
    w.remove(w.active)
    _escribir_hoja(w,'META',('version','periodo'),[dict(version='C39-1',periodo=b['periodo_base'] if b else 'AAAA-MM')])
    for k in SECCIONES:
        filas = b[k] if b else []
        if k=='faltantes':
            filas = [dict(aviso=x) for x in filas]
        _escribir_hoja(w,k,CAMPOS[k],filas)
    if b and "riesgo" in b:
        _escribir_hoja(w,"riesgo",("bloque",),[{"bloque":b["riesgo"]}])
    w.save(ruta)

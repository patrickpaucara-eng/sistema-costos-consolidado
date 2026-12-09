"""Representación Excel del sobre local PRES; sin fórmulas ni escritura HTTP.
No es un nuevo almacén: alternativamente sustituye al archivo JSON existente.
"""
from io import BytesIO
from math import isfinite
from pathlib import Path
from zipfile import BadZipFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from .xlsx_seguro import inspeccionar

HOJAS = {'IDENTIDAD': ('ambito','real_sha256'), 'AUTORIDADES': ('autoridades',),
         'COBERTURA': ('cobertura',), 'PLAN': ('plan',), 'APERTURA': ('apertura',),
         'PENDIENTES': ('pendientes',), 'CONSTANCIAS': ('constancias',)}
CAB = ('Ruta de campo', 'Tipo', 'Valor')


def _segmento(s):
    return str(s).replace('~','~0').replace('/','~1')


def _filas(v, ruta):
    if type(v) in (dict,list):
        yield ruta, 'objeto' if isinstance(v,dict) else 'lista', None
        items = v.items() if isinstance(v,dict) else enumerate(v)
        for k,x in items:
            yield from _filas(x, ruta+'/'+_segmento(k))
    else:
        t = {str:'texto', int:'entero', float:'numero', bool:'booleano', type(None):'nulo'}.get(type(v))
        if t is None or (t=='numero' and not isfinite(v)):
            raise ValueError('Valor de fuente no representable')
        # Enteros exactos, incluso identificadores de más de 15 cifras.
        yield ruta, t, str(v) if t in ('entero','numero') else v


def exportar(d, destino):
    w=Workbook(); w.remove(w.active)
    guia=w.create_sheet('INSTRUCCIONES')
    for linea in ['Sobre local PRES: declaraciones del responsable; no es una certificación externa.',
                  'Guardar como: '+str(destino),
                  'Mantener una sola fuente activa (.xlsx o .json), no ambas.',
                  'Cada ruta identifica un campo. Use / para niveles, ~1 para barra y ~0 para tilde.',
                  'Objeto/lista: deje Valor vacío. Listas: índices consecutivos desde 0. Texto, entero, numero, booleano, nulo.',
                  'Complete cobertura y documentos reales; no cambie huellas ni invente importes.',
                  'La descarga no registra hechos. La validación no los acepta automáticamente.']:
        guia.append([linea])
    guia.column_dimensions['A'].width=110
    for hoja, claves in HOJAS.items():
        ws=w.create_sheet(hoja); ws.append(CAB)
        for k in claves:
            for ruta,t,v in _filas(d[k],'/'+k):
                ws.append([ruta,t,v]); c=ws.cell(ws.max_row,3)
                if isinstance(v,str): c.data_type='s'
        for c in ws[1]: c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='234A64')
        ws.freeze_panes='C2'; ws.auto_filter.ref=ws.dimensions
        for k, ancho in [('A',78),('B',18),('C',65)]: ws.column_dimensions[k].width=ancho
    b=BytesIO();w.save(b);w.close();return b.getvalue()


def _valor(t,v):
    if t in ('objeto','lista','nulo') and v is None:
        return {'objeto':{},'lista':[],'nulo':None}[t]
    if t=='texto' and (v is None or isinstance(v,str)): return '' if v is None else v
    if t=='entero' and type(v) in (str,int) and str(v).lstrip('-').isdigit(): return int(v)
    if t=='numero' and type(v) in (float,int,str):
        try: n=float(v)
        except ValueError: n=float('nan')
        if isfinite(n): return n
    if t=='booleano' and type(v) is bool: return v
    raise ValueError('Tipo y valor de fuente no concilian: '+str(t))


def _ruta(r):
    if not isinstance(r,str) or not r.startswith('/') or len(r)>2048:
        raise ValueError('Ruta de fuente inválida')
    partes=r[1:].split('/')
    import re
    if len(partes)>24 or any(not p or re.search(r'~(?![01])',p) for p in partes):
        raise ValueError('Ruta de fuente inválida')
    return tuple(p.replace('~1','/').replace('~0','~') for p in partes)


def _insertar(root, ruta, v):
    nodo=root
    for p in ruta[:-1]:
        if isinstance(nodo,list):
            if not p.isdigit() or str(int(p))!=p or int(p)>=len(nodo): raise ValueError('Índice de lista inválido')
            nodo=nodo[int(p)]
        elif isinstance(nodo,dict) and p in nodo: nodo=nodo[p]
        else: raise ValueError('Falta padre de ruta de fuente')
    k=ruta[-1]
    if isinstance(nodo,list):
        if k!=str(len(nodo)): raise ValueError('Índices deben ser consecutivos')
        nodo.append(v)
    elif isinstance(nodo,dict) and k not in nodo: nodo[k]=v
    else: raise ValueError('Ruta repetida o padre escalar')


def leer(path):
    p=Path(path)
    if p.stat().st_size>8*1024*1024: raise ValueError('Sobre PRES excede límite')
    raw=p.read_bytes()
    if len(raw)>8*1024*1024: raise ValueError('Sobre PRES excede límite')
    from tempfile import TemporaryDirectory
    try:
        with TemporaryDirectory() as tmp:
            copia=Path(tmp)/'sobre.xlsx'; copia.write_bytes(raw); inspeccionar(copia)
        w=load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    except (OSError,BadZipFile,KeyError) as exc:
        raise ValueError('Sobre PRES XLSX inválido') from exc
    root={}; vistos=set()
    try:
        if set(w.sheetnames)!=set(HOJAS)|{'INSTRUCCIONES'}: raise ValueError('Hojas de sobre PRES inválidas')
        for nombre,claves in HOJAS.items():
            it=w[nombre].iter_rows()
            if tuple(c.value for c in next(it,()))!=CAB: raise ValueError('Cabecera incorrecta: '+nombre)
            for f in it:
                if all(c.value is None for c in f): continue
                if len(f)!=3 or any(c.data_type in ('f','e') for c in f): raise ValueError('No se admiten fórmulas o errores Excel')
                ruta=_ruta(f[0].value)
                if ruta[0] not in claves or ruta in vistos: raise ValueError('Ruta duplicada o ajena a hoja')
                vistos.add(ruta)
                _insertar(root,ruta,_valor(f[1].value,f[2].value))
                if len(vistos)>30000: raise ValueError('Sobre PRES excede 30000 campos')
            if not set(claves)<=root.keys(): raise ValueError('Faltan campos en '+nombre)
    finally:w.close()
    return root

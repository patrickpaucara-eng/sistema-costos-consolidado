"""PLAN.xlsx de políticas complementarias para C39 (no otro contrato C39).
Reutiliza el intercambio JSON estricto de plan_operativo, por campo y fragmento.
"""
from openpyxl import Workbook, load_workbook
from .plan_operativo import _json, _load, _tabla

CAB = ('Campo PLAN','Fragmento','Datos JSON','Fuente')


def escribir_plan(ruta,plan,*,fuente):
    """Fragmenta campos largos sin pérdida por el límite de celdas Excel."""
    if not isinstance(plan,dict) or not isinstance(fuente,str) or not fuente.strip():
        raise ValueError('PLAN y fuente requeridos')
    w = Workbook()
    w.remove(w.active)
    filas = []
    for k,v in sorted(plan.items()):
        s = _json(v)
        for i,j in enumerate(range(0,len(s),20000)):
            filas.append((k,i,s[j:j+20000],fuente))
    _tabla(w,'PLAN_C39',CAB,filas)
    for fila in w['PLAN_C39'].iter_rows(min_row=2):
        for c in fila:
            if isinstance(c.value,str):
                c.data_type='s'
    w.save(ruta)


def leer_plan(ruta):
    """No rellena datos faltantes; el lector de C39 valida el PLAN resultante."""
    w = load_workbook(ruta,read_only=True,data_only=False)
    try:
        if w.sheetnames!=['PLAN_C39']:
            raise ValueError('PLAN.xlsx requiere hoja PLAN_C39')
        filas = iter(w['PLAN_C39'].iter_rows())
        if tuple(c.value for c in next(filas,()))!=CAB:
            raise ValueError('Cabecera PLAN inválida')
        out = {}
        for fila in filas:
            if all(c.value is None for c in fila):
                continue
            if any(c.data_type in ('f','e') for c in fila):
                raise ValueError('Fórmula o error en PLAN')
            k,i,s,f = (c.value for c in fila)
            if not all(isinstance(x,str) and x for x in (k,s,f)) or type(i) is not int:
                raise ValueError('Campo PLAN incompleto')
            a = out.setdefault(k,[])
            if i!=len(a):
                raise ValueError('Fragmento PLAN duplicado o ausente')
            a.append(s)
        return {k:_load(''.join(v)) for k,v in out.items()}
    finally:
        w.close()

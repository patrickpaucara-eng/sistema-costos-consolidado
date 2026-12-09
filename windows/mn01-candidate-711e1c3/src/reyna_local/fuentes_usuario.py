"""Descarga y revisión de sobre declarativo local. Nunca registra ni firma hechos."""
from hashlib import sha256
from .fuente_plan_local import ruta_fuentes, _leer_sobre, leer_fuentes, _validar_cobertura
from .fuentes_excel import exportar
from planeamiento.enlace_pres import FuenteA


def plantilla(carpeta, ambito, contenido, plan=None):
    p=ruta_fuentes(carpeta,ambito); x=p.with_suffix('.xlsx')
    if p.is_file() or x.is_file():
        d=_leer_sobre(carpeta,ambito)
        if not isinstance(d,dict) or d.get('ambito')!=ambito: raise ValueError('Sobre de otro ámbito')
        # No volver a sellar por defecto un sobre viejo. Nueva cobertura explícita.
        if plan is not None and plan!=d['plan']:
            d['plan']=plan; d['cobertura']={'responsable':None,'corte':plan.get('fecha_corte'),'referencia':None,'autoridades_revisadas':[]}
        if d.get('real_sha256')!=sha256(contenido).hexdigest():
            d['real_sha256']=sha256(contenido).hexdigest()
            d['cobertura']={'responsable':None,'corte':d['plan'].get('fecha_corte'),'referencia':None,'autoridades_revisadas':[]}
    else:
        if not isinstance(plan,dict): raise ValueError('Adjunte PLAN para preparar una apertura')
        corte=plan.get('fecha_corte')
        d=dict(ambito=ambito,real_sha256=sha256(contenido).hexdigest(),autoridades={},plan=plan,
               cobertura=dict(responsable=None,corte=corte,referencia=None,autoridades_revisadas=[]),
               apertura=dict(referencia=None,responsable=None,fecha=corte,datos={k:{} for k in ('compromisos','documentos','tesoreria','partidas','parametros','recursos')}),pendientes=[],constancias=[])
    return exportar(d,x)


def validar(carpeta, ambito, libro, contenido):
    d=leer_fuentes(carpeta,ambito,contenido)
    f=FuenteA(libro.read_bytes(),contenido,ambito=ambito,autoridades=d['autoridades'])
    _validar_cobertura(d,f)
    from .plan_local import _validar_credito_disponible, _CONTROLES
    if _CONTROLES & d['plan'].keys(): raise ValueError('Control económico no procede de constancia')
    _validar_credito_disponible(d['plan'])
    from planeamiento.enlace_pres import _fuente_declarada
    _fuente_declarada(d['apertura'])
    return dict(estado='FORMATO_Y_COBERTURA_VALIDOS',autorizable=False,ambito=ambito,corte=d['cobertura']['corte'],
                constancias=len(d['constancias']),pendientes_declarados=len(d['pendientes']),
                advertencia='No valida contenido documental ni aprueba hechos; apertura y conciliación se verifican al procesar.')

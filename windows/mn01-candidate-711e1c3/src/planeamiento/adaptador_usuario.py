"""Funciones de montaje sin HTTP, sin servidor ni acceso a rutas del navegador."""
from io import BytesIO
from .plan_proveedor import leer_plan
from .archivos_usuario import leer_historia, leer_cargas
from .contrato_a import leer_a_contenido
from .puente import comprobar_anexo
from .analitica_operativa import _exigir


def publicacion_plan(contenido,plan_excel,*,modo_prueba=False):
    """El anfitrión autoriza los bytes, selecciona empresa y sesión antes de llamar."""
    comprobar_anexo(contenido)
    _exigir(isinstance(plan_excel,bytes),'Falta PLAN.xlsx')
    from openpyxl import load_workbook
    w=load_workbook(BytesIO(plan_excel),read_only=True)
    try: avanzado=w.sheetnames==['PLAN_C39']
    finally:w.close()
    if avanzado:plan=leer_plan(BytesIO(plan_excel))
    else:
        from .plan_mensual_usuario import leer_mensual
        plan=leer_mensual(plan_excel)
    from .puente import preparar_publicacion
    preparar_publicacion(contenido,plan,modo_prueba=modo_prueba)
    return dict(contenido=contenido,plan=plan,modo_prueba=modo_prueba)


def publicacion_pronostico(historia_excel,*,empresa,fuente,corte,solo_prueba=False):
    return leer_historia(historia_excel,empresa=empresa,fuente=fuente,corte=corte,solo_prueba=solo_prueba)


def publicacion_riesgo(contenido,inductores_excel,*,periodos,version,revision,fuente,modo_costos,diseno=None):
    comprobar_anexo(contenido)
    b=leer_a_contenido(contenido)['planeamiento']; r=b.get('riesgo')
    _exigir(r is not None,'No se publicó R-1')
    inductores={a['actividad']:a['inductor'] for a in r['actividades'] if a['metodo']=='REGRESION'}
    p=dict(perfil='ACTIVIDAD_PLAN',contenido=contenido,fuente=fuente,version=version,revision=revision,modo_costos=modo_costos)
    p.update(leer_cargas(inductores_excel,periodos=periodos,inductores=inductores))
    if diseno is not None:p['diseno_student']=diseno
    return p

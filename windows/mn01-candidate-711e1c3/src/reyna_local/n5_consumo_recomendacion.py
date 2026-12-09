"""Puente consultivo N5: nominal de recomendación ya registrada por L02.

Uso interno del host. No concede permisos ni recibe importes del cliente.
Las cohortes, los hechos, el periodo, los factores y la moneda son resueltos
por el host autorizado; las acciones de las cohortes no se infieren del diario.
"""
from copy import deepcopy
from . import n5_decisiones as D, n5_l03 as N
from .proyeccion import proyectar_alternativas_precio_md_n5, _mes


def proyectar_recomendacion(hechos, previos, empresa, periodo_base, objetos,
                            recursos, criterios, ventas, factores, servicio,
                            identidad, recomendacion_id, cohortes, corte,
                            moneda_funcional, *, h=1, bloques=(), estandares=None):
    """Relee nominales de L02, verifica fuente exacta, preserva elección.

    El consumidor granular hace los controles de alcance, unidad, permiso
    L03 y conciliación. No invocar con cohortes aportadas por el cliente.
    No escribe ni autoriza. Una fuente no verificable provoca abstención.
    """
    def abstener(motivo):
        return dict(estado="NO_ESTIMABLE", motivo=motivo, ranking=None,
                    condicional=True, autorizable=False, causalidad=False)

    if type(servicio) is not N.Servicio or type(servicio.d) is not D.Servicio:
        return abstener("SERVICIO_N5_NO_ACREDITADO")
    diario=servicio.d
    try:
        i=D.identidad(identidad)
        rid=D.texto(recomendacion_id)
        corte=D.iso(corte)
        if i["empresa"]!=empresa or diario.empresa!=empresa:
            return abstener("AMBITO_RECOMENDACION_INCOMPATIBLE")
        if D.fecha(corte)>D.fecha(D.iso(diario.reloj())):
            return abstener("CORTE_FUTURO")
        filas=[r for r in diario.consultar(i,corte) if r["id"]==rid]
        if len(filas)!=1:
            return abstener("RECOMENDACION_NO_DISPONIBLE_AL_CORTE")
        r=filas[0]
        rec=r["recomendacion"]["fuente"]
        datos=rec["datos"]
        # Usar el mismo resolutor acreditado de L02, con corte exacto.
        # No basta una coincidencia textual de ID ni el hash del registro.
        actual=diario._fuente("RECOMENDACION",rec["ref"],i,corte)
        if actual!=rec:
            return abstener("FUENTE_RECOMENDACION_CAMBIO")
        if type(h) is not int or not 1<=h<=24 or _mes(periodo_base,h)!=datos["horizonte"]:
            return abstener("HORIZONTE_RECOMENDACION_INCOMPATIBLE")
        if type(cohortes) not in (list,tuple) or len(cohortes)!=len(datos["alternativas"]):
            return abstener("COHORTES_INCOMPLETAS")
        por_alt={}
        for c in cohortes:
            # Normalización original de L03; no aceptar una cantidad externa.
            cc=N.cohorte(c["identidad"],c["alternativa"],c["accion"])
            if c!=cc or cc["identidad"]!=i or cc["alternativa"] in por_alt:
                return abstener("COHORTE_INCOMPATIBLE")
            por_alt[cc["alternativa"]]=cc
        if set(por_alt)!={x["id"] for x in datos["alternativas"]}:
            return abstener("COHORTES_INCOMPLETAS")
        alts=[(deepcopy(por_alt[x["id"]]),x["esperado"]) for x in datos["alternativas"]]
        resultado=proyectar_alternativas_precio_md_n5(
            hechos,previos,empresa,periodo_base,objetos,recursos,criterios,ventas,
            factores,alts,servicio,corte,moneda_funcional,h=h,bloques=bloques,
            estandares=estandares)
        if resultado["estado"]!="ESCENARIOS_CONDICIONALES":
            return resultado
        return {**resultado,"origen_nominal":{
            "id":rid,"ref":rec["ref"],"version":rec["version"],
            "capturado":r["recomendacion"]["capturado"],
            "disponible":rec["disponible"],"corte":corte,"identidad":deepcopy(i),
            "recomendacion_original":datos["recomendada"],
            "alternativas":deepcopy(datos["alternativas"]),
            "decision_humana":deepcopy(r.get("decision")),
            "accion_contexto":"COHORTES_RESUELTAS_POR_HOST_NO_AUTENTICADAS_POR_ESTE_PUENTE"
        }}
    except PermissionError:
        return abstener("AUTORIDAD_RECOMENDACION_NO_ACREDITADA")
    except (ValueError,KeyError,TypeError,ArithmeticError,OSError):
        return abstener("FUENTE_O_IDENTIDAD_RECOMENDACION_NO_CONCILIADA")

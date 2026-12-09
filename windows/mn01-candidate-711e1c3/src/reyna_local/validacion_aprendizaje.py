"""INT-A05.2: validación de calibración existente con reserva temporal abierta."""
from math import isfinite
from .experiencias_aprendizaje import preparar,huella,cantidad

def evaluar(filas, identidad, corte, evaluacion, nominal, calibrador, *, n_minimo=3, mejora_minima=0.05):
    nominal=cantidad(nominal)
    if nominal is None: raise ValueError("falta estándar nominal")
    if type(n_minimo)!=int or n_minimo<3 or isinstance(mejora_minima,bool) or not isinstance(mejora_minima,(float,int)) or not isfinite(mejora_minima) or not 0<=mejora_minima<1:
        raise ValueError("política inválida")
    prep=preparar(filas,identidad,corte,evaluacion,minimo=n_minimo)
    t=prep["entrenamiento"];v=prep["validacion"]
    res=dict(identidad=dict(identidad),corte=corte,evaluacion=evaluacion,nominal=nominal,
             n_entrenamiento=len(t),n_validacion=len(v),huella_entrenamiento=prep["huella_entrenamiento"],
             huella_validacion=huella(v),politica=dict(n_minimo=n_minimo,mejora_minima=mejora_minima),
             estado="NO_ESTIMABLE",valor_aprendido=None,mae_nominal=None,mae_aprendido=None,
             mejora_relativa=None,aplicado=False)
    if len(t)<n_minimo or len(v)<n_minimo:return res
    propuesta=calibrador([x["valor"] for x in t],nominal,t[-1]["periodo"],identidad["magnitud"],dict(identidad))
    nuevo=cantidad(propuesta["valor_aprendido"])
    if nuevo is None:raise ValueError("calibrador sin estimación")
    a=sum(abs(x["valor"]-nominal) for x in v)/len(v)
    b=sum(abs(x["valor"]-nuevo) for x in v)/len(v)
    mejora=(a-b)/a if a else None
    estado="VALIDADO_NO_APLICADO" if a>0 and b<a and mejora>=mejora_minima else "RECHAZADO_SIN_MEJORA"
    res.update(estado=estado,valor_aprendido=nuevo,mae_nominal=a,mae_aprendido=b,mejora_relativa=mejora,
               metodo=propuesta.get("metodo"))
    res["id_evidencia"]=huella(res)
    return res

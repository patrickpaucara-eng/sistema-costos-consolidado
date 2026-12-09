"""A05.1: selección temporal de experiencias mensuales; no cambia REAL."""
from datetime import date
from statistics import median
from math import isfinite
from hashlib import sha256
import json, re

IDENTIDAD = ("empresa", "objeto", "recurso", "magnitud", "unidad", "regimen")
def huella(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def fecha(x):
    if not isinstance(x,str) or date.fromisoformat(x).isoformat()!=x:
        raise ValueError("fecha ISO requerida")
    return x

def periodo(x):
    if not isinstance(x,str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",x):
        raise ValueError("periodo YYYY-MM requerido")
    fecha(x+"-01")
    return x

def cantidad(x):
    if x is None: return None
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not isfinite(x) or x<0:
        raise ValueError("cantidad no negativa finita requerida")
    return x

def preparar(filas, identidad, corte, evaluacion, *, minimo=3):
    """Una observación mensual consolidada por identidad; faltante != cero.
    La ventana de evaluación no participa en el cálculo de atípicos.
    No elimina atípicos automáticamente ni acredita la autoridad de una fuente.
    """
    if set(identidad)!=set(IDENTIDAD) or not all(isinstance(v,str) and v.strip() for v in identidad.values()):
        raise ValueError("identidad incompleta")
    corte,evaluacion=fecha(corte),fecha(evaluacion)
    if evaluacion<=corte or type(minimo)!=int or minimo<3: raise ValueError("política temporal inválida")
    admitidos={}; excluidos=[]; desconocidos=[]
    for f in filas:
        if not isinstance(f,dict): raise ValueError("observación inválida")
        if any(f.get(k)!=identidad[k] for k in IDENTIDAD):
            excluidos.append({"id":f.get("id"),"motivo":"IDENTIDAD_O_REGIMEN"})
            continue
        p=periodo(f.get("periodo")); disponible=fecha(f.get("disponible"))
        if disponible[:7]<p: raise ValueError("observación antes de su periodo")
        if not isinstance(f.get("fuente"),str) or not f["fuente"].strip() or not isinstance(f.get("id"),str) or not f["id"].strip():
            raise ValueError("falta procedencia")
        # El material futuro no participa ni en entrenamiento ni en validación.
        if disponible>evaluacion or p>=evaluacion[:7]:
            excluidos.append({"id":f["id"],"motivo":"FUTURO_O_MES_ABIERTO"}); continue
        x=cantidad(f.get("valor"))
        # No se tolera doble fuente para el mismo mes: es necesaria conciliación previa.
        fila={**{k:f[k] for k in IDENTIDAD},"id":f["id"],"periodo":p,"disponible":disponible,"fuente":f["fuente"],"valor":x}
        if p in admitidos:
            if admitidos[p]!=fila: raise ValueError("observaciones mensuales contradictorias")
            continue
        if any(a["id"]==fila["id"] for a in admitidos.values()): raise ValueError("id reutilizado")
        admitidos[p]=fila
    train=[]; valid=[]
    for p,f in sorted(admitidos.items()):
        if f["valor"] is None:
            desconocidos.append(p);continue
        if p<corte[:7] and f["disponible"]<=corte: train.append(f)
        elif p>=corte[:7]: valid.append(f)
        else: excluidos.append({"id":f["id"],"motivo":"PUBLICACION_TARDIA"})
    valores=[f["valor"] for f in train]
    atipicos=[]
    if len(valores)>=minimo:
        centro=median(valores);mad=median(abs(v-centro) for v in valores)
        limite=3*1.4826*mad
        atipicos=[f["id"] for f in train if abs(f["valor"]-centro)>limite]
    salida=dict(identidad=dict(identidad),corte=corte,evaluacion=evaluacion,entrenamiento=train,
                 validacion=valid,atipicos=atipicos,desconocidos=desconocidos,excluidos=excluidos,
                 estado="LISTO_PARA_CALIBRAR" if len(train)>=minimo else "NO_ESTIMABLE")
    salida["huella_entrenamiento"]=huella(dict(identidad=identidad,corte=corte,filas=train))
    return salida

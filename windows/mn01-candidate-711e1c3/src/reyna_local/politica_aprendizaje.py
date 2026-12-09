"""Política de aprendizaje en PARAMETRO del libro DBD, sin catálogo paralelo."""
from contextlib import contextmanager
from datetime import date
from pathlib import Path
import json
from math import isfinite
from .calculo_local import ruta_libro
from .store import content_bytes, load_data
from .experiencias_aprendizaje import fecha
from . import aprendizaje_v2 as V

def politicas(root, clave):
    root=Path(root).resolve()
    ruta=ruta_libro(root,clave)
    if ruta.is_symlink() or ruta.parent.is_symlink():
        raise ValueError("Ruta de política inválida")
    if not ruta.resolve().is_relative_to(root):
        return []
    T,_=load_data(content_bytes(ruta),{"EMPRESA","PARAMETRO"})
    def filas(t):
        h=T[t]["h"]
        if len(h)!=len(set(h)):raise ValueError("Cabecera ambigua")
        return [dict(zip(h,r)) for r in T[t]["r"]]
    emp=filas("EMPRESA")
    if len(emp)!=1:raise ValueError("Empresa ambigua")
    code=emp[0]["EMP_COD"]
    ps=[r for r in filas("PARAMETRO") if r.get("PAR_COD")=="A05_POLITICAS"]
    if not ps:return []
    if len(ps)!=1 or ps[0].get("PAR_EMP")!=code:
        raise ValueError("Política A05 ambigua o ajena")
    desde=ps[0].get("PAR_DESDE")
    if type(desde) is int and len(str(desde))==8:
        d=str(desde);desde=f"{d[:4]}-{d[4:6]}-{d[6:]}"
    if isinstance(desde,date):desde=desde.isoformat()[:10]
    if ps[0].get("PAR_PROT")!="S" or not isinstance(ps[0].get("PAR_DUENO"),str) or not ps[0]["PAR_DUENO"].strip():
        raise ValueError("Política sin propietario o protección")
    if not isinstance(desde,str) or fecha(desde)>date.today().isoformat():
        raise ValueError("Vigencia de política inválida")
    entries=json.loads(ps[0]["PAR_VAL"])
    if not isinstance(entries,list):raise ValueError("Política inválida")
    keys=set()
    for p in entries:
        if set(p)!={"identidad","corte","evaluacion","politica_id","n_minimo","mejora_minima"}:
            raise ValueError("Campos de política inválidos")
        i=p["identidad"]
        if set(i)!={"empresa","objeto","recurso","magnitud","unidad","regimen"} or i["empresa"]!=code or i["magnitud"] not in ("consumo","merma"):
            raise ValueError("Identidad de política inválida")
        for v in i.values():V._texto(v)
        V._texto(p["politica_id"])
        if not fecha(p["corte"])<fecha(p["evaluacion"])<=date.today().isoformat():
            raise ValueError("Cortes de política inválidos")
        if type(p["n_minimo"]) is not int or p["n_minimo"]<6 or type(p["mejora_minima"]) not in (int,float) or not isfinite(p["mejora_minima"]) or not 0<=p["mejora_minima"]<=1:
            raise ValueError("Umbrales inválidos")
        k=(i["objeto"],i["recurso"],i["magnitud"])
        if k in keys:raise ValueError("Política duplicada")
        keys.add(k)
    return entries

def resolver(root,clave,objeto,recurso,magnitud,accion):
    pp=[p for p in politicas(root,clave) if tuple(p["identidad"][k] for k in ("objeto","recurso","magnitud"))==(objeto,recurso,magnitud)]
    if len(pp)!=1:raise ValueError("No hay política A05 acreditada")
    return pp[0]

@contextmanager
def contexto(root,clave):
    with V.contexto_validado(clave,[p["identidad"] for p in politicas(root,clave)]):
        yield

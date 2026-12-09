"""A05: gobernanza nativa sobre el JSON de aprendizaje, sin nueva base ni motor.
La fuente y la autoridad son objetos suministrados por el servidor, no por el cliente.
Sin proveedor acreditado, las rutas de activación se cierran. La integración de
autoridad de producción es un requisito separado; el fixture no la sustituye.
"""
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from tempfile import NamedTemporaryFile
import json, os, re
from . import aprendizaje as A
from .experiencias_aprendizaje import huella, fecha, periodo, cantidad
from .validacion_aprendizaje import evaluar

SCHEMA = "A05-2"
_SCOPE = ContextVar("reyna_aprendizaje_v2", default=None)

@dataclass(frozen=True)
class Autoridad:
    actor: str
    clave: str
    empresa: str
    permisos: frozenset
    referencia: str

def _texto(x):
    if not isinstance(x,str) or not x.strip():
        raise ValueError("Texto requerido")
    return x

def _hash(x):
    if not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{64}",x):
        raise ValueError("Huella inválida")
    return x

def _ruta(root,clave):
    if not isinstance(clave,str) or not re.fullmatch(r"[A-Za-z0-9_]{1,60}",clave):
        raise ValueError("Empresa inválida")
    p=Path(root)/"aprendizaje"/(clave+".json")
    if p.is_symlink() or p.parent.is_symlink():
        raise ValueError("Ruta inválida")
    return p

def _autorizar(a,clave,empresa,permiso):
    if not isinstance(a,Autoridad) or a.clave!=clave or a.empresa!=empresa or permiso not in a.permisos:
        raise PermissionError("No hay autoridad de servidor acreditada para esta empresa y acción")
    _texto(a.actor); _texto(a.referencia)
    return a

def _identidad(f):
    i=f["identidad"]
    if i.get("magnitud") not in ("consumo","merma"):
        raise ValueError("Magnitud sin consumidor nativo")
    return i

def _carga(root,clave):
    data=A.leer_capa(clave,root)
    # Una huella íntegra no autoriza el traslado entre espacios de almacenamiento.
    # Validar también propuestas, decisiones y reversas antes de leer o escribir.
    for r in _registros(data):
        if r["inmutable"].get("clave")!=clave:
            raise ValueError("A05: clave de almacenamiento incompatible con el registro")
    return data

def _guardar(path,data):
    # Usa el mismo archivo y exclusión RLock del producto; no reemplaza libro/REAL.
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as f:
            temp=f.name
            json.dump(data,f,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)
            f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp and os.path.exists(temp): os.unlink(temp)

def _integridad(r):
    # Integridad de evidencia y de historial. No equivale a firma ni autenticación.
    if r.get("schema_aprendizaje")!=SCHEMA:
        raise ValueError("Versión de aprendizaje incompatible")
    if r["id"] != huella(r["inmutable"]):
        raise ValueError("Identidad de evidencia alterada")
    if r.get("huella_registro") != huella({k:v for k,v in r.items() if k!="huella_registro"}):
        raise ValueError("Registro alterado")
    return r

def _sellar(r):
    return {**r,"huella_registro":huella({k:v for k,v in r.items() if k!="huella_registro"})}

def _registros(data):
    rows=[_integridad(r) for r in data if r.get("schema_aprendizaje")==SCHEMA]
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("Identificador duplicado")
    return rows

def _mismo(r,identidad):
    return r["inmutable"]["identidad"]==identidad

def _secuencia(rows,identidad,mes,conocido_hasta=None):
    periodo(mes)
    if conocido_hasta is not None:
        fecha(conocido_hasta)
        rows=[r for r in rows if r.get("fecha_decision") and fecha(r["fecha_decision"])<=conocido_hasta]
    activos={}
    for r in sorted((r for r in rows if _mismo(r,identidad) and
                     r.get("estado") in ("APLICADO","REVERSA") and r["vigente_desde"]<=mes),
                    key=lambda r:(r["vigente_desde"],r["id"])):
        if r["estado"]=="APLICADO":
            activos[r["id"]]=r
        else:
            if r["inmutable"]["objetivo_id"] not in activos:
                raise ValueError("Reversa sin antecedente activo")
            del activos[r["inmutable"]["objetivo_id"]]
    return sorted(activos.values(),key=lambda r:(r["vigente_desde"],r["id"]))

@A._sincronizado
def proponer(root,clave,fuente,hoy):
    # fuente es provista por backend acreditado; API nunca acepta observaciones cliente.
    fecha(hoy); path=_ruta(root,clave)
    if fuente["clave"]!=clave: raise ValueError("Fuente de otra empresa")
    i=_identidad(fuente)
    version=_hash(fuente["version_fuente"])
    politica=_texto(fuente["politica_id"])
    if fecha(fuente["evaluacion"])>hoy: raise ValueError("Evaluación futura")
    res=evaluar(fuente["filas"],i,fuente["corte"],fuente["evaluacion"],fuente["nominal"],
                A.calibrar_mediana,n_minimo=fuente["n_minimo"],mejora_minima=fuente["mejora_minima"])
    # Se conserva la evidencia exacta de INT-A05.2, incluido corte y ambas huellas.
    inmutable=dict(tipo="PROPUESTA",clave=clave,identidad=i,version_fuente=version,
                   politica_id=politica,resultado=res,huella_fuente=huella(fuente))
    id_=huella(inmutable)
    status={"VALIDADO_NO_APLICADO":"PENDIENTE","RECHAZADO_SIN_MEJORA":"RECHAZADO_VALIDACION","NO_ESTIMABLE":"NO_ESTIMABLE"}[res["estado"]]
    row=dict(id=id_,schema_aprendizaje=SCHEMA,inmutable=inmutable,estado=status,
             calibrador=i["magnitud"],objeto=dict(empresa=i["empresa"],producto=i["objeto"],recurso=i["recurso"],
             unidad=i["unidad"],regimen=i["regimen"]),metodo=res.get("metodo"),valor_libro=res["nominal"],
             valor_aprendido=res["valor_aprendido"],n_observaciones=res["n_entrenamiento"],
             n_validacion=res["n_validacion"],mae_libro=res["mae_nominal"],mae_aprendido=res["mae_aprendido"],
             corte_entrenamiento=fuente["corte"],evaluacion=fuente["evaluacion"],fecha=hoy,
             vigente_desde=A.mes_siguiente(fuente["evaluacion"][:7]),decidido_por=None,
             motivo=res["estado"])
    data=_carga(root,clave);_registros(data)
    found=[r for r in data if r.get("id")==id_]
    if found: return _integridad(found[0])
    row=_sellar(row);data.append(row);_guardar(path,data)
    return row

@A._sincronizado
def decidir(root,clave,identificador,accion,hoy,autoridad,motivo):
    fecha(hoy);_hash(identificador);_texto(motivo)
    if accion not in ("APROBAR","RECHAZAR","REVERSAR"):raise ValueError("Acción inválida")
    path=_ruta(root,clave); data=_carga(root,clave);rows=_registros(data)
    r=next((x for x in rows if x["id"]==identificador),None)
    if r is None: raise ValueError("Propuesta inexistente")
    i=r["inmutable"]["identidad"]
    a=_autorizar(autoridad,clave,i["empresa"],accion)
    if hoy<r["fecha"]: raise ValueError("Decisión anterior al registro")
    start=A.mes_siguiente(hoy[:7])
    if accion=="REVERSAR":
        active=_secuencia(rows,i,hoy[:7])
        if not active or active[-1]["id"]!=identificador:
            raise ValueError("Solo se revierte estándar vigente")
    else:
        if r["estado"]!="PENDIENTE":raise ValueError("Propuesta no pendiente")
        if accion=="APROBAR":
            ev=r["inmutable"]["resultado"]
            if ev["estado"]!="VALIDADO_NO_APLICADO" or not ev["mae_aprendido"]<ev["mae_nominal"]:
                raise ValueError("Validación no favorable")
            start=max(start,r["vigente_desde"])
    if accion in ("APROBAR","REVERSAR") and any(_mismo(x,i) and x.get("estado") in ("APLICADO","REVERSA")
                                              and x["vigente_desde"]>hoy[:7] for x in rows):
        raise ValueError("Ya existe una decisión futura; no sobrescribir")
    if accion=="REVERSAR":
        anterior=active[-2]["id"] if len(active)>1 else None
        imm=dict(tipo="REVERSA",clave=clave,identidad=i,objetivo_id=identificador,
                 restaura_id=anterior,fecha=hoy,actor=a.actor,referencia=a.referencia,motivo=motivo)
        row=_sellar(dict(id=huella(imm),schema_aprendizaje=SCHEMA,inmutable=imm,estado="REVERSA",
                         calibrador=i["magnitud"],objeto=r["objeto"],fecha=hoy,vigente_desde=start,
                         decidido_por=a.actor,fecha_decision=hoy,referencia_autoridad=a.referencia,motivo=motivo))
        data.append(row)
    else:
        row=_sellar({**r,"estado":"APLICADO" if accion=="APROBAR" else "RECHAZADO",
                     "vigente_desde":start if accion=="APROBAR" else r["vigente_desde"],
                     "decidido_por":a.actor,"fecha_decision":hoy,"referencia_autoridad":a.referencia,
                     "motivo":motivo})
        data=[row if x.get("id")==identificador else x for x in data]
    _guardar(path,data)
    return row

def vigente(root,clave,identidad,mes,conocido_hasta=None):
    # Consulta por identidad íntegra. Ausencia de versión/contexto => nominal.
    rows=_registros(_carga(root,clave)); active=_secuencia(rows,identidad,mes,conocido_hasta)
    return active[-1] if active else None

def diagnosticar_reversion(root,clave,identidad,fuente,mes):
    """Evaluación posterior al despliegue, no modifica datos ni autoriza reversión."""
    rows=_registros(_carga(root,clave));active=_secuencia(rows,identidad,mes)
    if not active:return {"estado":"NO_ESTIMABLE","motivo":"SIN_ESTANDAR_VIGENTE"}
    r=active[-1]; anterior=active[-2]["valor_aprendido"] if len(active)>1 else r["valor_libro"]
    if fuente["clave"]!=clave or fuente["identidad"]!=identidad:
        raise ValueError("Identidad de seguimiento incompatible")
    _hash(fuente["version_fuente"])
    if fecha(fuente["evaluacion"])[:7]>mes:raise ValueError("Seguimiento futuro")
    from .experiencias_aprendizaje import preparar
    p=preparar(fuente["filas"],identidad,r["vigente_desde"]+"-01",fuente["evaluacion"])
    v=p["validacion"]; minimo=r["inmutable"]["resultado"]["politica"]["n_minimo"]
    if len(v)<minimo:return {"estado":"NO_ESTIMABLE","n":len(v)}
    a=sum(abs(x["valor"]-anterior) for x in v)/len(v)
    b=sum(abs(x["valor"]-r["valor_aprendido"]) for x in v)/len(v)
    return dict(estado="PROPONER_REVERSA" if b>a else "MANTENER",n=len(v),mae_anterior=a,
                mae_vigente=b,identificador=r["id"],fuente=fuente["version_fuente"],huella=huella(v))

@contextmanager
def contexto_validado(clave,identidades):
    """Solo código de backend acreditado puede establecer este contexto, nunca JSON cliente."""
    token=_SCOPE.set((clave,tuple(dict(i) for i in identidades)))
    try: yield
    finally:_SCOPE.reset(token)

def consumir(root,clave,producto,recurso,mes,conocido_hasta=None):
    ctx=_SCOPE.get()
    if ctx is None or ctx[0]!=clave:return None
    ids=[i for i in ctx[1] if i["objeto"]==producto and i["recurso"]==recurso]
    vals={}
    for i in ids:
        k=i["magnitud"]
        if k in vals:raise ValueError("Contexto de estándar ambiguo")
        # A estándar de u_eq no se aplica a cantidades iniciadas sin puente físico.
        if i["regimen"].startswith("FISICO-V1:PROCESO:"):
            vals[k]=None
            continue
        r=vigente(root,clave,i,mes,conocido_hasta)
        vals[k]=r["valor_aprendido"] if r else None
    return (vals.get("consumo"),vals.get("merma")) if ids else None

def ambito_consumidor(empresa,clave=None):
    """Separar código DBD de clave de almacenamiento, sin cambiar empresa por el cliente."""
    ctx=_SCOPE.get()
    key=clave or empresa
    if ctx is not None:
        if ctx[0]!=key or any(i["empresa"]!=empresa for i in ctx[1]):
            raise ValueError("Contexto de proyección de otra empresa o clave")
    return key


def regimen_consumidor(clave,producto,recurso):
    ctx=_SCOPE.get()
    if ctx is None or ctx[0]!=clave:return None
    regimes={i["regimen"] for i in ctx[1] if i["objeto"]==producto and i["recurso"]==recurso}
    if len(regimes)>1 and any(r.startswith("FISICO-V1:") for r in regimes):raise ValueError("No mezclar regímenes físicos")
    return next(iter(regimes)) if len(regimes)==1 else None

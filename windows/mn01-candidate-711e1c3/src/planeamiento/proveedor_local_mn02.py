"""Montaje local externo MN02: no importa MN01 ni crea otro motor.

La política y la huella del sobre las entrega el anfitrión de confianza;
jamás el navegador ni el propio documento. Una huella no autentica una empresa.
"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from .adaptador_sync import AdaptadorSincronizacion, RespuestaC02
from .enlace_pres import FuenteExterna
from .proveedores.json import ProveedorJSON
from .proveedores.excel import ProveedorExcel
from .plan_proveedor import leer_plan
from .plan_operativo import _load
from io import BytesIO

def _sha(data):
    return sha256(data).hexdigest()

def _read(path, digest, limite=32*1024*1024):
    if not isinstance(digest,str) or len(digest)!=64:
        raise ValueError("Huella autorizada requerida")
    with path.open("rb") as file:
        data=file.read(limite+1)
    if len(data)>limite or _sha(data)!=digest:
        raise ValueError("Archivo excede límite o huella autorizada no coincide")
    return data

def montar_externo(puente, carpeta, *, politica, otros=None):
    """El anfitrión elige carpeta y política, fuera de los datos HTTP.

    Cada nueva lectura revalida el sobre y los archivos; cambiar el corte exige
    una nueva huella autorizada por el dueño. No se concede autoridad por
    auto-declaración de un archivo. REAL requiere aprobación externa explícita.
    """
    carpeta=Path(carpeta).resolve()
    pol=deepcopy(politica)
    if set(pol)!={"destino","proveedor","regimen","autorizacion","autoridades","sobre_sha256"}:
        raise ValueError("Política receptora incompleta")
    if not isinstance(pol["destino"],dict) or set(pol["destino"])!={"empresa","moneda","ambito"} or any(not isinstance(v,str) or not v.strip() for v in pol["destino"].values()):
        raise ValueError("Destino externo incompleto")
    if not isinstance(pol["autoridades"],dict):
        raise ValueError("Autoridades receptoras inválidas")
    if pol["proveedor"]=="MN01" or not isinstance(pol["proveedor"],str) or not pol["proveedor"].strip():
        raise ValueError("Se requiere proveedor externo")
    if pol["regimen"] not in ("REAL","SINTETICO_AUTORIZADO") or not isinstance(pol["autorizacion"],str) or not pol["autorizacion"].strip():
        raise ValueError("Régimen o autorización ausente")
    if pol["regimen"]=="SINTETICO_AUTORIZADO" and not pol["autorizacion"].startswith("ENSAYO:"):
        raise ValueError("Autorización sintética inválida")
    if pol["regimen"]=="REAL" and pol["autorizacion"].startswith("ENSAYO:"):
        raise ValueError("Un ensayo no autoriza REAL")
    def lectura(accion,ref):
        d=_load(_read(carpeta/"sobre.json",pol["sobre_sha256"]).decode("utf-8"))
        if not isinstance(d,dict) or set(d)!={"identidad","formato","c39_sha256","plan_sha256","apertura","pendientes","hechos"}:
            raise ValueError("Sobre externo incompleto")
        if d["formato"] not in ("json","xlsx"):
            raise ValueError("Formato C39 externo inválido")
        identidad=d["identidad"]
        if not isinstance(identidad,dict) or identidad.get("proveedor")!=pol["proveedor"]:
            raise ValueError("Proveedor externo no autorizado")
        if any(identidad.get(k)!=v for k,v in pol["destino"].items()):
            raise ValueError("Identidad externa ajena")
        raw=_read(carpeta/("C39."+d["formato"]),d["c39_sha256"])
        plan=leer_plan(BytesIO(_read(carpeta/"PLAN.xlsx",d["plan_sha256"])))
        # Parsear exactamente los bytes validados, sin releer el archivo mutable.
        with TemporaryDirectory() as tmp:
            ruta=Path(tmp)/("C39."+d["formato"]);ruta.write_bytes(raw)
            lector=(ProveedorJSON if d["formato"]=="json" else ProveedorExcel)(ruta)
            f=FuenteExterna(lector,identidad=identidad,autoridades=pol["autoridades"])
        campos=dict(version="C02-1",regimen=pol["regimen"],autorizacion=pol["autorizacion"],
                    identidad=f.identidad,sha256_publicacion=_sha(f.contenido),fuente=f,plan=plan)
        if not isinstance(d["pendientes"],list) or not isinstance(d["hechos"],list):
            raise ValueError("Cobertura de hechos no declarada")
        if accion=="cargar":
            if d["pendientes"]:
                raise ValueError("Apertura con pendientes: conciliar primero")
            campos["constancia"]=d["apertura"]
        elif accion=="vigencia":
            campos["referencias_pendientes"]=d["pendientes"]
        elif accion in ("evento","rectificar","conciliar"):
            matches=[h for h in d["hechos"] if isinstance(h,dict) and h.get("hecho")==ref]
            if len(matches)!=1 or set(matches[0])!={"hecho","registro","constancia"}:
                raise ValueError("Falta hecho externo único acreditado")
            campos.update(registro=matches[0]["registro"],constancia=matches[0]["constancia"])
        return RespuestaC02(**campos)
    return AdaptadorSincronizacion(puente,lectura,otros=otros,
        identidad_destino=pol["destino"],
        autorizaciones_c02={pol["regimen"]:{pol["autorizacion"]}},
        autoridades_c02=pol["autoridades"])

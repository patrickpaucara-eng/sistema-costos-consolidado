"""A02.2: policy local independiente para consulta, NO autentica al actor ni ahorro."""
from datetime import date
from hashlib import sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
import re

ENV_ARCHIVO="REYNA_MEDICION_POLITICA"
ENV_PIN="REYNA_MEDICION_POLITICA_SHA256"
SCHEMA="REYNA_MEDICION_POLITICA_v1"
MAX_BYTES=2*1024*1024
SCOPE=("empresa_id","empresa","periodo","huella_libro")
FIELDS=set(SCOPE)|{"sha256_fuente","declarado_por","referencia","tipo_evidencia",
                   "revisado_por","referencia_revision","desde","hasta","finalidad"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def pin(x):return isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x) is not None
def nonempty(x):return isinstance(x,str) and bool(x.strip()) and x==x.strip()
def fecha(x):
    need(isinstance(x,str),"Fecha de política inválida")
    d=date.fromisoformat(x)
    need(d.isoformat()==x,"Fecha de política no canónica")
    return d
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"Clave de política duplicada");out[k]=v
    return out
def constant(x):raise ValueError("Constante de política no finita")
def verificar(raw_doc,doc,*,hoy=None):
    """Invocar tras validar fuente local; dos pines independientes del documento.
    El operador del proceso controla la ruta/pin de política. Un hash no certifica
    identidad del revisor, veracidad del costo, adopción, ni disponibilidad histórica.
    Sin configuración se conserva el contrato legado de declaración consultiva.
    Con configuración parcial o inválida se abstiene, sin fallback.
    """
    path=os.environ.get(ENV_ARCHIVO);expected=os.environ.get(ENV_PIN)
    if path is None and expected is None:return {}
    need(bool(path) and pin(expected),"Política local incompleta")
    p=Path(path)
    need(p.is_absolute() and p.resolve()==p and p.is_file(),"Política local no disponible")
    with p.open("rb") as stream:raw=stream.read(MAX_BYTES+1)
    need(len(raw)<=MAX_BYTES and compare_digest(sha256(raw).hexdigest(),expected),"Pin de política local inválido")
    reg=json.loads(raw.decode("utf-8"),object_pairs_hook=unique,parse_constant=constant)
    need(isinstance(reg,dict) and set(reg)=={"schema","autorizaciones"} and reg["schema"]==SCHEMA,
         "Formato de política inválido")
    rows=reg["autorizaciones"]
    need(isinstance(rows,list) and 0<len(rows)<=500,"Política sin autorizaciones")
    by={}
    for row in rows:
        need(isinstance(row,dict) and set(row)==FIELDS and all(nonempty(row[k]) for k in FIELDS),"Autorización incompleta")
        need(pin(row["huella_libro"]) and pin(row["sha256_fuente"]) and
             row["finalidad"]=="PILOTO_CONSULTIVO" and row["tipo_evidencia"] in ("DECLARACION_LOCAL","ENSAYO_SINTETICO"),
             "Finalidad o huella no admisible")
        need(re.fullmatch(r"[a-z0-9_]{1,60}",row["empresa_id"]) is not None and
             re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])",row["periodo"]) is not None,"Ámbito de política inválido")
        need(fecha(row["desde"])<=fecha(row["hasta"]),"Vigencia de política inválida")
        k=tuple(row[x] for x in SCOPE)
        need(k not in by,"Autorización de ámbito duplicada");by[k]=row
    k=tuple(doc.get(x) for x in SCOPE);entry=by.get(k)
    need(entry is not None,"No hay autorización consultiva para esta fuente")
    now=date.today() if hoy is None else hoy
    need(type(now) is date and fecha(entry["desde"])<=now<=fecha(entry["hasta"]),"Política fuera de vigencia")
    need(compare_digest(sha256(raw_doc).hexdigest(),entry["sha256_fuente"]) and
         all(doc.get(x)==entry[x] for x in ("declarado_por","referencia","tipo_evidencia")),"Fuente difiere de política fijada")
    return {"integridad_fuente":"PIN_VERIFICADO","autorizacion_consulta_local":True,
            "politica_sha256":expected,"referencia_revision":entry["referencia_revision"],
            "revisado_por_declarado":entry["revisado_por"],"vigencia_politica":{"desde":entry["desde"],"hasta":entry["hasta"]},
            "alcance_politica":"CONSULTA_LOCAL_NO_AUTENTICA_ACTOR_NO_ACREDITA_AHORRO"}

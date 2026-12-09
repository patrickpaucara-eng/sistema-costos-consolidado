"""N5-L02: evidencia de decisiones empresariales, sin activar aprendizaje.
Puertos de servidor obligatorios: autoridad y fuente observada. No es un endpoint.
Persistencia suplementaria con primitivas nativas de store, sin modificar Excel/REAL.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re

from .store import encode, writer_lock, temporary, sync_dir

SCHEMA = "REYNA_N5_DECISIONES_V1"
IDENTIDAD = ("empresa", "objeto", "recurso", "unidad", "regimen", "metrica")
ETAPAS = ("recomendacion", "decision", "ejecucion", "medicion")


def texto(x):
    if type(x) is not str or not x.strip() or len(x) > 1024 or x != x.strip() or any(ord(c) < 32 for c in x):
        raise ValueError("texto invalido")
    return x


def fecha(x):
    if type(x) is not str:
        raise ValueError("fecha invalida")
    d = datetime.fromisoformat(x)
    if d.tzinfo is None or d.utcoffset() is None:
        raise ValueError("fecha sin zona")
    return d.astimezone(timezone.utc)


def iso(x):
    return fecha(x).isoformat()


def periodo(x):
    if type(x) is not str or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", x):
        raise ValueError("periodo invalido")
    datetime.fromisoformat(x + "-01")
    return x


def numero(x):
    if type(x) not in (int, float) or abs(x) > 1e20 or not math.isfinite(x):
        raise ValueError("medida no disponible o invalida")
    return x


def huella(x):
    return sha256(encode(x).encode("utf-8")).hexdigest()


def copia(x):
    return json.loads(encode(x))


def identidad(i):
    if type(i) is not dict or set(i) != set(IDENTIDAD):
        raise ValueError("identidad incompleta")
    return {k: texto(i[k]) for k in IDENTIDAD}


@dataclass(frozen=True)
class Autoridad:
    actor: str
    clave: str
    empresa: str
    permisos: frozenset
    referencia: str
    desde: str
    hasta: str
    humana: bool


class Servicio:
    """Solo el host autorizado construye el servicio y sus callbacks.
    Los cuerpos cliente no contienen actor, permiso, hechos, ni reloj.
    """
    def __init__(self, root, clave, empresa, resolver_autoridad, resolver_fuente, reloj):
        if any(type(x) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", x) for x in (clave, empresa)):
            raise ValueError("ambito invalido")
        self.root = Path(root).resolve(strict=True)
        self.clave, self.empresa = clave, empresa
        self.autoridad, self.fuente, self.reloj = resolver_autoridad, resolver_fuente, reloj

    def _carpeta(self):
        p = self.root
        for nombre in ("decisiones_n5", self.clave, self.empresa):
            p = p / nombre
            if p.is_symlink():
                raise ValueError("ruta no permitida")
            p.mkdir(exist_ok=True)
            if p.is_symlink() or not p.is_dir():
                raise ValueError("ruta no permitida")
        for n in (".lock", "experiencias.json"):
            if (p / n).is_symlink():
                raise ValueError("ruta no permitida")
        return p

    def _permiso(self, accion, i, ahora):
        if i["empresa"] != self.empresa:
            raise PermissionError("empresa ajena")
        a = self.autoridad(accion, self.clave, copia(i))
        if (type(a) is not Autoridad or a.clave != self.clave or a.empresa != self.empresa
                or type(a.permisos) is not frozenset or type(a.humana) is not bool
                or accion not in a.permisos or not fecha(a.desde) <= fecha(ahora) < fecha(a.hasta)
                or (accion == "DECIDIR" and a.humana is not True)):
            raise PermissionError("autoridad no acreditada")
        return {"actor": texto(a.actor), "autoridad": texto(a.referencia), "humana": a.humana}

    def _leer(self, p):
        if not p.exists():
            return {}
        def pares(xs):
            d = {}
            for k, v in xs:
                if k in d:
                    raise ValueError("clave duplicada")
                d[k] = v
            return d
        d = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=pares)
        if (set(d) != {"schema", "registros", "integridad"} or d["schema"] != SCHEMA
                or type(d["registros"]) is not dict or d["integridad"] != huella(d["registros"])):
            raise ValueError("registro alterado o incompatible")
        return d["registros"]

    def _guardar(self, p, registros):
        d = {"schema": SCHEMA, "registros": registros, "integridad": huella(registros)}
        with temporary(p.parent) as tmp:
            with tmp.open("w", encoding="utf-8") as f:
                f.write(encode(d) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
            sync_dir(p.parent)

    def _fuente(self, tipo, ref, i, ahora):
        s = self.fuente(tipo, texto(ref), self.clave, copia(i))
        if type(s) is not dict or set(s) != {"tipo", "ref", "version", "identidad", "ocurrido", "disponible", "datos"}:
            raise ValueError("fuente no acreditada")
        if (s["tipo"] != tipo or s["ref"] != ref or identidad(s["identidad"]) != i
                or type(s["version"]) is not str or not re.fullmatch(r"[a-f0-9]{64}", s["version"])
                or not fecha(s["ocurrido"]) <= fecha(s["disponible"]) <= fecha(ahora)
                or type(s["datos"]) is not dict):
            raise ValueError("fuente incompatible o futura")
        s = copia(s)
        s["ocurrido"], s["disponible"] = iso(s["ocurrido"]), iso(s["disponible"])
        return s

    def _mutar(self, accion, i, rid, etapa, construir):
        i, rid = identidad(i), texto(rid)
        p = self._carpeta()
        with writer_lock(p):
            ahora = iso(self.reloj())
            actor = self._permiso(accion, i, ahora)
            archivo = p / "experiencias.json"
            rows = self._leer(archivo)
            r = rows.get(rid, {})
            if r and r["identidad"] != i:
                raise ValueError("identidad contradictoria")
            evento = construir(r, i, ahora)
            payload = {**evento, **actor}
            previo = r.get(etapa)
            if previo is not None:
                if {k: v for k, v in previo.items() if k != "capturado"} != payload:
                    raise ValueError("duplicado contradictorio")
                return copia(previo)
            if etapa != "recomendacion" and not r:
                raise ValueError("sin recomendacion")
            if "fuente" in payload:
                f = payload["fuente"]
                for otro in rows.values():
                    for e in ETAPAS:
                        anterior = otro.get(e, {}).get("fuente")
                        if anterior and (anterior["tipo"], anterior["ref"]) == (f["tipo"], f["ref"]):
                            raise ValueError("fuente ya vinculada")
            r = {**r, "identidad": i, etapa: {**payload, "capturado": ahora}}
            rows[rid] = r
            self._guardar(archivo, rows)
            return copia(r[etapa])

    def recomendar(self, i, rid, ref):
        def construir(r, i, ahora):
            s = self._fuente("RECOMENDACION", ref, i, ahora)
            d = s["datos"]
            if set(d) != {"id", "recomendada", "alternativas", "horizonte"} or d["id"] != rid:
                raise ValueError("recomendacion incompatible")
            a = d["alternativas"]
            if type(a) is not list or not a or any(type(x) is not dict or set(x) != {"id", "esperado"} for x in a):
                raise ValueError("alternativas invalidas")
            ids = [texto(x["id"]) for x in a]
            if len(set(ids)) != len(ids) or texto(d["recomendada"]) not in ids:
                raise ValueError("alternativas ambiguas")
            for x in a:
                numero(x["esperado"])
            if periodo(d["horizonte"]) <= s["ocurrido"][:7]:
                raise ValueError("horizonte debe ser un mes posterior completo")
            return {"fuente": s}
        return self._mutar("PUBLICAR", i, rid, "recomendacion", construir)

    def decidir(self, i, rid, alternativa, motivo):
        def construir(r, i, ahora):
            rec = r.get("recomendacion")
            if not rec or fecha(rec["capturado"]) > fecha(ahora):
                raise ValueError("recomendacion no disponible")
            d = rec["fuente"]["datos"]
            if ahora[:7] >= d["horizonte"] and "decision" not in r:
                raise ValueError("horizonte vencido")
            if texto(alternativa) not in {x["id"] for x in d["alternativas"]}:
                raise ValueError("alternativa no factible")
            return {"elegida": alternativa, "motivo": texto(motivo),
                    "coincide": alternativa == d["recomendada"]}
        return self._mutar("DECIDIR", i, rid, "decision", construir)

    def ejecutar_observada(self, i, rid, ref):
        def construir(r, i, ahora):
            dec = r.get("decision")
            if not dec:
                raise ValueError("sin decision humana")
            s = self._fuente("EJECUCION", ref, i, ahora)
            d = s["datos"]
            if (set(d) != {"id", "alternativa", "accion"} or d["id"] != rid or
                    d["alternativa"] != dec["elegida"] or fecha(s["ocurrido"]) <= fecha(dec["capturado"]) or
                    s["ocurrido"][:7] >= r["recomendacion"]["fuente"]["datos"]["horizonte"]):
                raise ValueError("ejecucion no corresponde a decision")
            texto(d["accion"])
            return {"fuente": s}
        return self._mutar("REGISTRAR_EJECUCION", i, rid, "ejecucion", construir)

    def medir(self, i, rid, ref):
        def construir(r, i, ahora):
            eje = r.get("ejecucion")
            if not eje:
                raise ValueError("sin ejecucion observada")
            s = self._fuente("MEDICION", ref, i, ahora)
            d = s["datos"]
            rec = r["recomendacion"]["fuente"]["datos"]
            if (set(d) != {"id", "alternativa", "ejecucion_ref", "periodo", "real"} or d["id"] != rid or
                    d["alternativa"] != r["decision"]["elegida"] or d["ejecucion_ref"] != eje["fuente"]["ref"] or
                    periodo(d["periodo"]) != rec["horizonte"] or s["ocurrido"][:7] <= d["periodo"] or
                    fecha(s["ocurrido"]) <= fecha(eje["fuente"]["ocurrido"]) or fecha(eje["capturado"]) > fecha(ahora)):
                raise ValueError("medicion no corresponde a ejecucion/horizonte cerrado")
            numero(d["real"])
            return {"fuente": s}
        return self._mutar("REGISTRAR_MEDICION", i, rid, "medicion", construir)

    def consultar(self, i, corte):
        i, corte = identidad(i), iso(corte)
        p = self._carpeta()
        with writer_lock(p):
            ahora = iso(self.reloj())
            if fecha(corte) > fecha(ahora):
                raise ValueError("corte futuro")
            self._permiso("LEER", i, ahora)
            salida = []
            for rid, r in sorted(self._leer(p / "experiencias.json").items()):
                if r["identidad"] != i:
                    continue
                visible = {e: r[e] for e in ETAPAS if e in r and fecha(r[e]["capturado"]) <= fecha(corte)}
                if "recomendacion" not in visible:
                    continue
                estado = "MEDIDA" if "medicion" in visible else "EJECUTADA_OBSERVADA" if "ejecucion" in visible else "DECIDIDA" if "decision" in visible else "PROPUESTA"
                experiencia = None
                if estado == "MEDIDA":
                    rec = visible["recomendacion"]["fuente"]["datos"]
                    dec = visible["decision"]
                    med = visible["medicion"]["fuente"]
                    esperado = next(a["esperado"] for a in rec["alternativas"] if a["id"] == dec["elegida"])
                    real = med["datos"]["real"]
                    experiencia = {"id": rid, "identidad": i, "alternativa": dec["elegida"],
                                   "recomendada": rec["recomendada"], "periodo": med["datos"]["periodo"],
                                   "esperado_elegido": esperado, "real": real, "error_absoluto": abs(real-esperado),
                                   "disponible": visible["medicion"]["capturado"], "fuente": med["ref"],
                                   "version_fuente": med["version"], "estado": "PENDIENTE_VALIDACION_L03",
                                   "autorizable": False, "causalidad": False}
                salida.append({"id": rid, "identidad": i, "estado": estado, **visible, "experiencia": experiencia})
            return copia(salida)

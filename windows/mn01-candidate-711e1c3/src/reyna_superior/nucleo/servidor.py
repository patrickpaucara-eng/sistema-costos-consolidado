"""Servidor HTTP local del overlay REYNA Superior (biblioteca estándar).

Sigue las convenciones observadas en ``src/reyna_local/__main__.py`` (ReynaHandler):
JSON estricto (sin claves duplicadas ni constantes NaN/Infinity), solo par local,
errores con código estable. Las rutas viven bajo ``/api/superior/`` y se descubren en los
módulos ``reyna_superior.tNN_*`` (cada tanda aporta archivos nuevos: parches aditivos).
``integracion_c0.despachar`` permite montarlas en el manejador del candidato C0.
"""
from __future__ import annotations

import importlib
import json
import os
import pkgutil
import re
import threading
import time
import traceback
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse, parse_qs

from .almacen import Almacen
from .autoridad import RegistroActores, rechazar_autoridad_en_cuerpo, Actor
from .numeros import ErrorValidacion, a_json

MAX_BODY = 8 * 1024 * 1024
WEB = Path(__file__).resolve().parent.parent / "web"
PAQUETE = "reyna_superior"


@dataclass
class Ruta:
    metodo: str
    patron: str
    funcion: Callable
    permiso: str | None = None
    descripcion: str = ""
    publica: bool = False
    _regex: Any = field(default=None, repr=False)

    def compilar(self):
        rx = "^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", self.patron) + "$"
        self._regex = re.compile(rx)
        return self


@dataclass
class Ctx:
    app: "Aplicacion"
    almacen: Almacen
    actor: Actor | None
    query: dict
    body: dict
    params: dict
    metodo: str
    ruta: str

    def q(self, k, defecto=None):
        v = self.query.get(k)
        return v if v not in (None, "") else defecto

    def emp(self, requerido=True):
        e = self.body.get("emp") if isinstance(self.body, dict) and self.body.get("emp") else self.q("emp")
        if requerido and not e:
            raise ErrorValidacion("EMPRESA_REQUERIDA", "emp requerido (identidad empresa)")
        if e and self.actor is not None and "*" not in self.actor.empresas and e not in self.actor.empresas:
            raise PermisoDenegado(f"actor {self.actor.cod} sin acceso a empresa {e}")
        return e

    def exigir(self, permiso: str, emp: str | None = None):
        if self.actor is None:
            raise PermisoDenegado("actor no resuelto por el host (cabecera X-Reyna-Token)")
        if not self.actor.puede(permiso, emp):
            raise PermisoDenegado(f"actor {self.actor.cod} sin permiso {permiso}" + (f" en {emp}" if emp else ""))
        return self.actor


class PermisoDenegado(Exception):
    pass


def _sin_duplicados(pares):
    d = {}
    for k, v in pares:
        if k in d:
            raise ErrorValidacion("JSON_CLAVE_DUPLICADA", f"clave duplicada '{k}'")
        d[k] = v
    return d


def _constante_invalida(c):
    raise ErrorValidacion("JSON_CONSTANTE_INVALIDA", f"constante no admitida {c}")


def parse_json(raw: bytes):
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_sin_duplicados, parse_constant=_constante_invalida)
    except ErrorValidacion:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ErrorValidacion("JSON_INVALIDO", f"cuerpo JSON inválido: {e}") from None


class Aplicacion:
    """Ensambla almacén, actores y rutas descubiertas. Reutilizable desde C0 o pruebas."""

    def __init__(self, ruta_db: str, actores: RegistroActores, reloj=None, log_path: str | None = None,
                 modulos: list[str] | None = None):
        self.almacen = Almacen(ruta_db, reloj=reloj)
        self.actores = actores
        self.rutas: list[Ruta] = []
        self.paneles: list[dict] = []
        self.modulos = {}
        self.log_path = log_path
        self.log: list[dict] = []
        self._log_lock = threading.Lock()
        self._registrar_nucleo()
        self._descubrir(modulos)

    def _descubrir(self, solo=None):
        pkg = importlib.import_module(PAQUETE)
        nombres = sorted(m.name for m in pkgutil.iter_modules(pkg.__path__) if re.match(r"t\d\d_", m.name))
        for n in nombres:
            if solo is not None and n[:3] not in solo and n not in solo:
                continue
            mod = importlib.import_module(f"{PAQUETE}.{n}")
            self.modulos[n] = mod
            if hasattr(mod, "ESQUEMA"):
                self.almacen.ejecutar_esquema(mod.ESQUEMA)
            for r in getattr(mod, "RUTAS", []):
                self.rutas.append(r.compilar())
            if hasattr(mod, "PANEL"):
                self.paneles.append(dict(mod.PANEL, modulo=n))
            if hasattr(mod, "iniciar"):
                mod.iniciar(self)

    def _registrar_nucleo(self):
        def salud(ctx):
            return {"estado": "OK", "modulos": sorted(self.modulos), "rutas": len(self.rutas),
                    "alcance": "OVERLAY_AISLADO_SIN_C0", "base_c0": "NO_MATERIALIZADA"}

        def rutas(ctx):
            return [{"metodo": r.metodo, "patron": r.patron, "permiso": r.permiso, "descripcion": r.descripcion}
                    for r in self.rutas]

        def paneles(ctx):
            return sorted(self.paneles, key=lambda p: p.get("orden", p["modulo"]))

        def yo(ctx):
            return ctx.actor.publico() if ctx.actor else None

        def historial(ctx):
            emp = ctx.emp()
            ctx.exigir("LEER", emp)
            return self.almacen.historial(ctx.params["tabla"], emp, ctx.params["cod"])

        def bitacora(ctx):
            emp = ctx.emp()
            ctx.exigir("LEER", emp)
            return self.almacen.bitacora(emp=emp, tabla=ctx.q("tabla"), limite=int(ctx.q("limite", 200)))

        def sello(ctx):
            s = self.almacen.leer_sello(ctx.params["huella"])
            if s is None:
                raise ErrorValidacion("NO_EXISTE", "sello inexistente")
            ctx.exigir("LEER", s["emp"])
            return s

        def sellos(ctx):
            emp = ctx.emp()
            ctx.exigir("LEER", emp)
            return self.almacen.sellos(tipo=ctx.q("tipo"), emp=emp)

        for r in [Ruta("GET", "/api/superior/salud", salud, publica=True, descripcion="Estado del overlay"),
                  Ruta("GET", "/api/superior/rutas", rutas, publica=True, descripcion="Contrato de rutas"),
                  Ruta("GET", "/api/superior/paneles", paneles, publica=True, descripcion="Paneles de UI"),
                  Ruta("GET", "/api/superior/yo", yo, publica=True, descripcion="Actor resuelto por el host"),
                  Ruta("GET", "/api/superior/historial/{tabla}/{cod}", historial, "LEER", "Versiones de un registro"),
                  Ruta("GET", "/api/superior/bitacora", bitacora, "LEER", "Bitácora de cambios"),
                  Ruta("GET", "/api/superior/sello/{huella}", sello, "LEER", "Resultado sellado"),
                  Ruta("GET", "/api/superior/sellos", sellos, "LEER", "Lista de sellos")]:
            self.rutas.append(r.compilar())

    # ------------------------------------------------------------------ despacho
    def despachar(self, metodo: str, url: str, raw: bytes, token: str | None):
        """Devuelve (status, objeto). Punto de entrada común: servidor propio o adaptador C0."""
        t0 = time.perf_counter()
        u = urlparse(url)
        status, out = 404, {"error": {"codigo": "RUTA_INEXISTENTE", "mensaje": u.path}}
        actor = None
        try:
            ruta, params = None, None
            for r in self.rutas:
                m = r._regex.match(u.path)
                if m and r.metodo == metodo:
                    ruta, params = r, m.groupdict()
                    break
            if ruta is not None:
                if len(raw) > MAX_BODY:
                    raise ErrorValidacion("CUERPO_EXCESIVO", "cuerpo demasiado grande")
                body = parse_json(raw) if metodo in ("POST", "PUT") else {}
                if not isinstance(body, dict):
                    raise ErrorValidacion("JSON_INVALIDO", "el cuerpo debe ser objeto JSON")
                rechazar_autoridad_en_cuerpo(body)
                query = {k: v[-1] for k, v in parse_qs(u.query).items()}
                resolver_contextual = getattr(self.actores, "resolver_contextual", None)
                if callable(resolver_contextual):
                    emp = body.get("emp") or query.get("emp")
                    actor = resolver_contextual(token, emp, metodo=metodo, ruta=u.path, body=body, query=query)
                else:
                    actor = self.actores.resolver(token)
                ctx = Ctx(self, self.almacen, actor, query, body, params, metodo, u.path)
                if not ruta.publica and actor is None:
                    raise PermisoDenegado("actor no resuelto por el host (cabecera X-Reyna-Token)")
                res = ruta.funcion(ctx)
                if isinstance(res, dict) and isinstance(res.get("_binario"), (bytes, bytearray)):
                    status, out = 200, res  # exportación binaria (xlsx/csv) servida tal cual
                else:
                    status, out = 200, {"ok": True, "resultado": a_json(res)}
        except ErrorValidacion as e:
            st = {"CONFLICTO_VERSION": 409, "NO_EXISTE": 404}.get(e.codigo, 400)
            status, out = st, {"ok": False, "error": a_json(e.como_dict())}
        except PermisoDenegado as e:
            status, out = 403, {"ok": False, "error": {"codigo": "PERMISO_DENEGADO", "mensaje": str(e)}}
        except Exception as e:  # pragma: no cover - registrado como evidencia
            status, out = 500, {"ok": False, "error": {"codigo": "ERROR_INTERNO", "mensaje": repr(e),
                                                         "traza": traceback.format_exc()[-2000:]}}
        dur = round((time.perf_counter() - t0) * 1000, 2)
        entrada = {"ts": self.almacen.reloj(), "metodo": metodo, "ruta": u.path, "query": u.query, "status": status,
                   "ms": dur, "actor": actor.cod if actor else None,
                   "error": out.get("error", {}).get("codigo") if isinstance(out, dict) and out.get("error") else None}
        with self._log_lock:
            self.log.append(entrada)
            if self.log_path:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        return status, out


class Manejador(BaseHTTPRequestHandler):
    server_version = "REYNA-Superior/2.1"
    app: Aplicacion = None  # se asigna por subclase

    def log_message(self, fmt, *args):  # silencio en consola; el log va a app.log
        pass

    def _peer_ok(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _send(self, status, payload: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _handle(self, metodo):
        if not self._peer_ok():
            return self._send(403, b'{"ok":false,"error":{"codigo":"PAR_NO_LOCAL"}}')
        path = urlparse(self.path).path
        if metodo == "GET" and path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if metodo == "GET" and (path == "/" or path.startswith("/web/")):
            nombre = "index.html" if path == "/" else path[len("/web/"):]
            f = (WEB / nombre).resolve()
            if WEB.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"no encontrado", "text/plain")
            ctype = {"html": "text/html; charset=utf-8", "js": "text/javascript", "css": "text/css",
                     "svg": "image/svg+xml", "json": "application/json"}.get(f.suffix[1:], "application/octet-stream")
            return self._send(200, f.read_bytes(), ctype)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._send(413, b'{"ok":false,"error":{"codigo":"CUERPO_EXCESIVO"}}')
        raw = self.rfile.read(n) if n else b""
        status, out = self.app.despachar(metodo, self.path, raw, self.headers.get("X-Reyna-Token"))
        if isinstance(out, dict) and out.get("_binario"):
            return self._send(status, out["_binario"], out.get("_ctype", "application/octet-stream"))
        self._send(status, json.dumps(out, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def crear_servidor(app: Aplicacion, host="127.0.0.1", puerto=0):
    cls = type("ManejadorApp", (Manejador,), {"app": app})
    srv = ThreadingHTTPServer((host, puerto), cls)
    srv.daemon_threads = True
    return srv


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Servidor local REYNA Superior (overlay)")
    ap.add_argument("--db", default=os.environ.get("REYNA_SUPERIOR_DB", "reyna_superior.sqlite"))
    ap.add_argument("--actores", required=True, help="JSON de actores del host (token→actor)")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--log", default=None)
    a = ap.parse_args(argv)
    app = Aplicacion(a.db, RegistroActores.desde_archivo(a.actores), log_path=a.log)
    srv = crear_servidor(app, puerto=a.puerto)
    print(f"REYNA Superior en http://127.0.0.1:{srv.server_address[1]}/ (db={a.db})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        app.almacen.cerrar()

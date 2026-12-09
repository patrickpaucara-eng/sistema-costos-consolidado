"""Montaje reversible de SUPERIA T00–T11 en el servidor local C0.

La base de la extensión vive en la carpeta de datos del usuario; los motores y
libros DBD nativos permanecen como fuente. Las empresas y recursos DBD se espejan
como configuración de solo lectura, y los cálculos nativos se publican como sellos
ESTIMADO hasta que exista cierre REAL.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from reyna_local.superior_autoridad import HostActorResolver


def aplicacion(server):
    app = getattr(server, "reyna_superior_app", None)
    if app is not None:
        return app
    from .nucleo.servidor import Aplicacion

    root = Path(server.store.root).resolve()
    db = root / "reyna_superior.sqlite"
    app = Aplicacion(str(db), HostActorResolver(server))
    server.reyna_superior_app = app
    _registrar_fuente_c0()
    return app


def _registrar_fuente_c0():
    from . import t07_tablero
    if "C0_COSTEO" in t07_tablero.FUENTES:
        return
    t07_tablero.registrar_fuente(
        "C0_COSTEO", _adaptar_costeo_nativo,
        "Cálculo del motor nativo C0; no equivale a un cierre REAL",
        ["periodo", "escenario"],
        {
            "VENTAS": {"etiqueta": "Ventas calculadas", "unidad": "MON", "kpi": True, "serie": True},
            "COSTO_TOTAL": {"etiqueta": "Costo total calculado", "unidad": "MON", "kpi": True, "serie": True},
            "MARGEN": {"etiqueta": "Margen calculado", "unidad": "MON", "kpi": True, "serie": True},
        },
    )


def _adaptar_costeo_nativo(contenido):
    from . import t07_tablero
    hechos = [t07_tablero._hecho(
        h.get("periodo"), h["metrica"], h.get("valor"), h["unidad"], h["naturaleza"], **(h.get("dim") or {}))
        for h in contenido["hechos"]]
    return {**{k: contenido[k] for k in ("escalares", "corte", "escenario", "avisos", "riesgo", "bandas")},
            "hechos": hechos}


def publicar_calculo_nativo(server, resultado):
    """Publica un recorte del resultado C0 sin reescribir el DBD ni certificar cierre."""
    empresa = (resultado.get("empresa") or {}).get("codigo")
    periodo = resultado.get("periodo_actual")
    sintesis = resultado.get("sintesis")
    sello = resultado.get("sello") or {}
    corte = str(sello.get("calculado") or "")[:10]
    if not isinstance(empresa, str) or not empresa or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", corte):
        raise ValueError("El cálculo nativo no contiene empresa o fecha sellada.")
    if sintesis not in {"REAL", "CONTABLE"}:
        raise ValueError("Síntesis nativa no admitida para el tablero.")
    from . import t07_tablero

    hechos = []
    mapa = (("ventas", "VENTAS"), ("costo_total", "COSTO_TOTAL"), ("margen", "MARGEN"))
    for fila in resultado.get("serie") or []:
        p = fila.get("periodo")
        if not isinstance(p, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", p):
            continue
        for campo, metrica in mapa:
            valor = fila.get(campo)
            if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
                continue
            hechos.append(t07_tablero._hecho(p, metrica, valor, "MON", "ESTIMADO", escenario=sintesis))
    if not hechos:
        raise ValueError("El cálculo nativo no publicó series económicas utilizables.")
    contenido = {
        "hechos": hechos, "escalares": [], "corte": corte, "escenario": sintesis,
        "avisos": ["Fuente C0: recálculo del motor nativo; no es cierre contable ni observación REAL acreditada."],
        "riesgo": None, "bandas": None, "periodo_actual": periodo, "sintesis": sintesis,
        "huella_nativa": sello.get("huella_resultado"), "clase_dato": "CALCULADO_NO_CERRADO",
    }
    app = aplicacion(server)
    return app.almacen.sellar("C0_COSTEO", empresa, contenido, "SERVIDOR_C0")


def _ruta_permiso(app, metodo, path):
    for ruta in app.rutas:
        if ruta.metodo == metodo and ruta._regex.match(path):
            return ruta.permiso
    return None


def _peticion_emp(handler, raw):
    parsed = urlsplit(handler.path)
    q = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=32)
    if len(q.get("emp", [])) > 1:
        from reyna_local.store import Problem
        from http import HTTPStatus
        raise Problem(HTTPStatus.BAD_REQUEST, "Indica una sola empresa en la solicitud.")
    emp = q.get("emp", [None])[0]
    body = {}
    if handler.command in {"POST", "PUT"} and raw:
        try:
            from .nucleo.servidor import parse_json
            body = parse_json(raw)
        except Exception:
            return emp, {}
        if not isinstance(body, dict):
            return emp, {}
        emp = body.get("emp") or emp
    return emp, body


def _libro_nativo(root, emp):
    from reyna_local.calculo_local import libros
    from reyna_local.libro_dbd import empresa
    candidatos = []
    for clave, ruta in libros(root).items():
        try:
            codigo, _ = empresa(ruta)
        except Exception:
            continue
        if codigo == emp:
            candidatos.append((clave, Path(ruta)))
    return candidatos[0] if len(candidatos) == 1 else None


def _snapshot(tabla, emp, cod, datos, digest, almacen):
    actual = almacen.vigente(tabla, emp, cod)
    motivo = f"DBD_SHA256:{digest}"
    if actual and actual["motivo"] == motivo and actual["clase_dato"] == "CONFIGURACION":
        return
    if actual and not str(actual["motivo"] or "").startswith("DBD_SHA256:"):
        from .nucleo.numeros import ErrorValidacion
        raise ErrorValidacion("FUENTE_DBD_CONFLICTO", f"{tabla}/{emp}/{cod}: existe configuración manual; no se sobrescribe")
    almacen.guardar(tabla, emp, cod, datos, "HOST_DBD_READ_ADAPTER", motivo=motivo,
                    clase_dato="CONFIGURACION", esperado_ver=actual["ver"] if actual else None)


def sincronizar_catalogo_nativo(server, app, emp):
    """Importa únicamente EMPRESA/RECURSO desde el libro nativo y los deja versionados como solo lectura."""
    if not isinstance(emp, str) or not emp or emp.startswith("SYN-"):
        return False
    encontrado = _libro_nativo(server.store.root, emp)
    if not encontrado:
        return False
    from reyna_local.libro_dbd import _tablas, huella
    clave, libro = encontrado
    tablas = _tablas(libro, ["EMPRESA", "RECURSO"])
    empresas = (tablas.get("EMPRESA") or ([], []))[1]
    if len(empresas) != 1:
        raise ValueError("EMPRESA DBD no es única; no se importa al perfil económico.")
    fila = empresas[0]
    moneda = str(fila.get("EMP_MON_FUN") or "")
    if moneda not in {"PEN", "USD", "EUR"}:
        raise ValueError("Moneda funcional DBD ausente o fuera del contrato T01.")
    digest = huella(libro)
    empresa_datos = {k: fila.get(k) for k in ("EMP_COD", "EMP_NOM", "EMP_MON_FUN")}
    _snapshot("EMPRESA", emp, emp, empresa_datos, digest, app.almacen)

    recursos = (tablas.get("RECURSO") or ([], []))[1]
    presentes = set()
    for r in recursos:
        codigo = str(r.get("REC_COD") or "")
        if not codigo:
            continue
        datos = {k: r[k] for k in ("REC_COD", "REC_DES", "REC_UNI", "REC_COMPORT", "REC_PCT_VAR", "REC_CTRL", "REC_EVIT")
                 if k in r and r[k] not in (None, "")}
        if not all(datos.get(k) not in (None, "") for k in ("REC_COD", "REC_DES", "REC_UNI")):
            continue
        presentes.add(codigo)
        _snapshot("RECURSO", emp, codigo, datos, digest, app.almacen)
    for anterior in app.almacen.listar("RECURSO", emp):
        if (anterior["cod"] not in presentes and str(anterior.get("motivo") or "").startswith("DBD_SHA256:")):
            app.almacen.anular("RECURSO", emp, anterior["cod"], "HOST_DBD_READ_ADAPTER",
                               motivo=f"DBD retiró recurso; fuente SHA-256 {digest}")
    return True


def _body(handler):
    if handler.command not in {"POST", "PUT"}:
        return b""
    types = handler.headers.get_all("Content-Type", [])
    if len(types) != 1 or handler.headers.get_content_type() != "application/json":
        from reyna_local.store import Problem
        from http import HTTPStatus
        raise Problem(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Envía los datos como application/json.")
    from .nucleo.servidor import MAX_BODY
    return handler._raw_body(limite=MAX_BODY)


def _estatico(handler, path):
    if handler.command != "GET":
        handler._json(405, {"ok": False, "error": {"codigo": "METODO_NO_ADMITIDO"}})
        return True
    from .nucleo.servidor import WEB
    relativo = "index.html" if path.rstrip("/") == "/superior/web" else unquote(path[len("/superior/web/"):])
    raiz = WEB.resolve()
    destino = (raiz / relativo).resolve()
    if raiz not in destino.parents or not destino.is_file():
        handler._send(404, b"No encontrado", "text/plain; charset=utf-8")
        return True
    ctype = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
             "css": "text/css; charset=utf-8", "svg": "image/svg+xml", "json": "application/json",
             "png": "image/png", "ico": "image/x-icon"}.get(destino.suffix.lower().lstrip("."), "application/octet-stream")
    handler._send(200, destino.read_bytes(), ctype)
    return True


def despachar_superior(handler) -> bool:
    """Sirve la shell integrada, monta T00–T11 y conserva descargas binarias."""
    path = urlsplit(handler.path).path
    if path == "/favicon.ico" and handler.command == "GET":
        handler._send(204, b"", "image/x-icon")
        return True
    if path == "/superior/web" or path.startswith("/superior/web/"):
        return _estatico(handler, path)
    if not path.startswith("/api/superior/"):
        return False

    raw = _body(handler)
    app = aplicacion(handler.server)
    emp, payload = _peticion_emp(handler, raw)
    actor = app.actores.resolver_contextual(handler.headers.get("X-Reyna-Token"), emp,
                                             metodo=handler.command, ruta=path,
                                             body=payload if isinstance(payload, dict) else {})
    permiso = _ruta_permiso(app, handler.command, path)
    if emp and actor and permiso and actor.puede(permiso, emp):
        rutas_con_catalogo_nativo = path.startswith(("/api/superior/ambiente/", "/api/superior/perfil/",
            "/api/superior/ingenieria/", "/api/superior/cotizador/", "/api/superior/tablero/",
            "/api/superior/diagnostico/", "/api/superior/relevancia/", "/api/superior/prescriptiva/",
            "/api/superior/impacto/", "/api/superior/abc/", "/api/superior/prediccion/",
            "/api/superior/simulacion/"))
        if (rutas_con_catalogo_nativo and not emp.startswith("SYN-")
                and handler.command == "POST" and path in {
                "/api/superior/ambiente/empresa", "/api/superior/ambiente/recurso"}):
            handler._json(409, {"ok": False, "error": {"codigo": "FUENTE_DBD_SOLO_LECTURA",
                "mensaje": "EMPRESA y RECURSO provienen del libro DBD; actualiza el origen nativo."}})
            return True
        if rutas_con_catalogo_nativo:
            try:
                sincronizar_catalogo_nativo(handler.server, app, emp)
            except Exception as exc:
                from reyna_local.store import Problem
                from http import HTTPStatus
                if isinstance(exc, Problem):
                    raise
                from .nucleo.numeros import ErrorValidacion
                if isinstance(exc, ErrorValidacion):
                    handler._json(409, {"ok": False, "error": exc.como_dict()})
                    return True
                raise Problem(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from None

    status, out = app.despachar(handler.command, handler.path, raw, handler.headers.get("X-Reyna-Token"))
    if path == "/api/superior/salud" and isinstance(out, dict) and out.get("ok"):
        resultado = out.get("resultado")
        if isinstance(resultado, dict):
            resultado["alcance"] = "C0_HOST_INTEGRACION_PARCIAL"
            resultado["base_c0"] = "7b5b554cc1baca053dcd5554792f7f3fce95f256"
    if isinstance(out, dict) and isinstance(out.get("_binario"), (bytes, bytearray)):
        handler._send(status, bytes(out["_binario"]), out.get("_ctype", "application/octet-stream"))
    else:
        handler._json(status, out)
    return True

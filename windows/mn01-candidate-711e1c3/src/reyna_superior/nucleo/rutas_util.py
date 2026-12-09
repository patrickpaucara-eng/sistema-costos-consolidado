"""Utilidades comunes para módulos de tanda: CRUD versionado genérico con permisos."""
from __future__ import annotations

from .numeros import ErrorValidacion, codigo, texto


def crud_guardar(ctx, tabla: str, validar, permiso: str, clase_dato_defecto="SUPUESTO"):
    emp = ctx.emp()
    actor = ctx.exigir(permiso, emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    datos = b.get("datos")
    if not isinstance(datos, dict):
        raise ErrorValidacion("DATOS_REQUERIDOS", "datos debe ser objeto")
    clase = b.get("clase_dato", clase_dato_defecto)
    if clase == "REAL":
        raise ErrorValidacion("REAL_NO_ADMITIDO", "el overlay no publica REAL; REAL proviene del cierre del host C0")
    datos = validar(ctx, emp, cod, datos)
    return ctx.almacen.guardar(tabla, emp, cod, datos, actor.cod, motivo=texto(b.get("motivo"), "motivo", 300, False),
                               clase_dato=clase, esperado_ver=b.get("esperado_ver"))


def crud_anular(ctx, tablas_permitidas, permiso):
    emp = ctx.emp()
    actor = ctx.exigir(permiso, emp)
    tabla = ctx.body.get("tabla")
    if tabla not in tablas_permitidas:
        raise ErrorValidacion("TABLA_NO_PERMITIDA", f"tabla {tabla}")
    return ctx.almacen.anular(tabla, emp, codigo(ctx.body.get("cod"), "cod"), actor.cod,
                              texto(ctx.body.get("motivo"), "motivo", 300))


def crud_revertir(ctx, tablas_permitidas, permiso):
    emp = ctx.emp()
    actor = ctx.exigir(permiso, emp)
    tabla = ctx.body.get("tabla")
    if tabla not in tablas_permitidas:
        raise ErrorValidacion("TABLA_NO_PERMITIDA", f"tabla {tabla}")
    a_ver = ctx.body.get("a_ver")
    if not isinstance(a_ver, int) or isinstance(a_ver, bool) or a_ver < 1:
        raise ErrorValidacion("VERSION_INVALIDA", "a_ver entero >= 1")
    return ctx.almacen.revertir(tabla, emp, codigo(ctx.body.get("cod"), "cod"), a_ver, actor.cod,
                                texto(ctx.body.get("motivo"), "motivo", 300))


def crud_listar(ctx, tabla, filtro=None):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    filas = ctx.almacen.listar(tabla, emp, incluir_anulados=ctx.q("anulados") == "1")
    if filtro:
        filas = [f for f in filas if filtro(f)]
    return filas

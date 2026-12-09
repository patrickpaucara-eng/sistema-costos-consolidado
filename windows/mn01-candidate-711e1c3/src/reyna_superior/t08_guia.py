"""T08 — Recorrido guiado y usabilidad.

El estado de cada paso (empresa → cargar/revisar → calcular → analizar → decidir → exportar) se
deriva de datos reales del almacén (registros y sellos de la empresa), nunca de banderas de UI.
Cada paso indica el panel que lo resuelve, el permiso que exige y qué hacer si el actor no lo
tiene: no hay callejones sin salida. ``AYUDA_ERRORES`` traduce códigos estables a una acción
concreta y al campo donde debe mostrarse el error.
"""
from __future__ import annotations

from .nucleo.numeros import ErrorValidacion
from .nucleo.servidor import Ruta

PASOS = [
    {"id": "empresa", "titulo": "Seleccionar empresa", "panel": "ambiente", "permiso": "LEER",
     "ayuda": "Elija la empresa en la cabecera. Si no existe, regístrela en Ambiente (identidad, moneda funcional)."},
    {"id": "cargar", "titulo": "Cargar y revisar datos", "panel": "ambiente", "permiso": "AMB_EDITAR",
     "ayuda": "Registre recursos, contratos y datos futuros (Ambiente) y actividades/objetos (Perfil); revise vigencias."},
    {"id": "calcular", "titulo": "Calcular", "panel": "perfil", "permiso": "PERFIL_CALCULAR",
     "ayuda": "Evalúe una alternativa (Perfil) o cotice un pedido (Cotizador). El resultado queda sellado."},
    {"id": "analizar", "titulo": "Analizar", "panel": "tablero", "permiso": "LEER",
     "ayuda": "Abra el Tablero, elija la fuente sellada, la síntesis y el ámbito."},
    {"id": "decidir", "titulo": "Decidir", "panel": "cotizador", "permiso": "DECIDIR_PEDIDO",
     "ayuda": "Registre la decisión humana (pedido o diario de decisiones). Recomendar no es aprobar."},
    {"id": "exportar", "titulo": "Exportar", "panel": "tablero", "permiso": "EXPORTAR",
     "ayuda": "Exporte la vista sellada (CSV/Excel) o la cotización (MN01/MN02)."},
]

AYUDA_ERRORES = {
    "EMPRESA_REQUERIDA": ("emp", "Indique la empresa en la cabecera."),
    "PERMISO_DENEGADO": ("token", "Su actor no tiene ese permiso o empresa; use un token del host con el permiso indicado."),
    "JSON_INVALIDO": ("cuerpo", "Revise el JSON: comillas dobles, comas y llaves balanceadas."),
    "JSON_CLAVE_DUPLICADA": ("cuerpo", "Elimine la clave repetida del JSON."),
    "CAMPO_REQUERIDO": (None, "Complete el campo indicado en el mensaje."),
    "OPCION_INVALIDA": (None, "Elija uno de los valores permitidos que se listan."),
    "AMBITO_INVALIDO": ("ambito", "Elija un ámbito de la lista (dimensiones de la fuente)."),
    "SINTESIS_NO_APLICA": ("sintesis", "Esa síntesis no existe para la fuente elegida; use otra."),
    "RANGO_INVALIDO": ("desde", "‘Desde’ debe ser anterior o igual a ‘Hasta’ (AAAA-MM)."),
    "PERIODO_INVALIDO": ("desde", "Use el formato AAAA-MM."),
    "HORIZONTE_INVALIDO": ("horizonte", "El horizonte futuro es de 0 a 6 meses."),
    "NO_EXISTE": (None, "El registro o sello no existe para esta empresa; recargue la lista."),
    "CONFLICTO_VERSION": (None, "Otro usuario cambió el registro; recargue y vuelva a aplicar su cambio."),
    "REAL_NO_ADMITIDO": ("clase_dato", "El overlay no publica REAL; use SUPUESTO/ESCENARIO."),
    "SEGREGACION_FUNCIONES": (None, "Quien propone o cotiza no puede aprobar/decidir; pida a otro actor autorizado."),
}


def _cuenta_registros(alm, emp, tablas):
    return sum(len(alm.listar(t, emp)) for t in tablas)


def _cuenta_sellos(alm, emp, tipos):
    out = {}
    for t in tipos:
        n = len(alm.sellos(tipo=t, emp=emp, limite=1000))
        if n:
            out[t] = n
    return out


def estado_guia(alm, emp, actor):
    empresa = alm.vigente("EMPRESA", emp, emp)
    evid = {
        "empresa": {"registrada": empresa is not None, "nombre": (empresa or {}).get("datos", {}).get("EMP_NOM")},
        "cargar": {"registros": {t: len(alm.listar(t, emp)) for t in
                                 ("RECURSO", "AMB_DATO_FUTURO", "PERF_ACTIVIDAD", "PERF_OBJETO", "FAMILIA")
                                 if alm.listar(t, emp)}},
        "calcular": {"sellos": _cuenta_sellos(alm, emp, ("PERF_EVALUACION", "COTIZACION"))},
        "analizar": {"sellos": _cuenta_sellos(alm, emp, ("TABLERO_VISTA",))},
        "decidir": {"sellos": _cuenta_sellos(alm, emp, ("DECISION_PEDIDO", "DIARIO_DECIDIDA", "DIARIO_CERRADA",
                                                           "APROBACION_PROPUESTA"))},
        "exportar": {"sellos": _cuenta_sellos(alm, emp, ("EXPORTACION",))},
    }
    hecho = {
        "empresa": evid["empresa"]["registrada"],
        "cargar": bool(evid["cargar"]["registros"].get("RECURSO")) and (
            bool(evid["cargar"]["registros"].get("PERF_ACTIVIDAD")) or bool(evid["cargar"]["registros"].get("FAMILIA"))),
        "calcular": bool(evid["calcular"]["sellos"]),
        "analizar": bool(evid["analizar"]["sellos"]),
        "decidir": bool(evid["decidir"]["sellos"]),
        "exportar": bool(evid["exportar"]["sellos"]),
    }
    alternativas = {"calcular": [("perfil", "PERFIL_CALCULAR"), ("cotizador", "COTIZAR")],
                    "decidir": [("cotizador", "DECIDIR_PEDIDO"), ("conocimiento", "DECIDIR"), ("prescriptiva", "APROBAR_PROPUESTA")],
                    "exportar": [("tablero", "EXPORTAR"), ("cotizador", "EXPORTAR")]}
    pasos, siguiente, previo_ok = [], None, True
    for p in PASOS:
        opciones = alternativas.get(p["id"], [(p["panel"], p["permiso"])])
        habilitadas = [(pan, per) for pan, per in opciones if actor.puede(per, emp)]
        if hecho[p["id"]]:
            est = "HECHO"
        elif not habilitadas:
            est = "SIN_PERMISO"
        elif not previo_ok:
            est = "REQUIERE_PASO_ANTERIOR"
        else:
            est = "PENDIENTE"
        panel = (habilitadas or opciones)[0][0]
        accion = p["ayuda"] if est != "SIN_PERMISO" else (
            f"Su actor no tiene {' ni '.join(per for _, per in opciones)} en {emp}: pida este paso a un actor autorizado "
            f"o continúe con los pasos de consulta (Analizar).")
        pasos.append({"id": p["id"], "titulo": p["titulo"], "estado": est, "panel": panel,
                      "paneles": [pan for pan, _ in opciones], "permisos": [per for _, per in opciones],
                      "accion": accion, "evidencia": evid[p["id"]]})
        if siguiente is None and est in ("PENDIENTE", "REQUIERE_PASO_ANTERIOR"):
            siguiente = p["id"]
        previo_ok = previo_ok and hecho[p["id"]]
    return {"emp": emp, "actor": actor.cod, "pasos": pasos, "siguiente": siguiente,
            "completo": all(hecho.values()),
            "nota": "estado derivado de registros y sellos reales de la empresa; ninguna bandera de interfaz"}


def r_estado(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("LEER", emp)
    return estado_guia(ctx.almacen, emp, actor)


def r_ayuda_errores(ctx):
    return {k: {"campo": c, "accion": a} for k, (c, a) in sorted(AYUDA_ERRORES.items())}


def r_empresas(ctx):
    if ctx.actor is None:
        raise ErrorValidacion("ACTOR_REQUERIDO", "sin actor resuelto por el host")
    reg = set(ctx.almacen.empresas())
    emps = sorted(reg) if "*" in ctx.actor.empresas else sorted(ctx.actor.empresas)
    return [{"emp": e, "con_datos": e in reg} for e in emps]


RUTAS = [
    Ruta("GET", "/api/superior/guia/estado", r_estado, "LEER", "Estado real del recorrido guiado por empresa"),
    Ruta("GET", "/api/superior/guia/ayuda_errores", r_ayuda_errores, publica=True, descripcion="Código de error → campo y acción"),
    Ruta("GET", "/api/superior/guia/empresas", r_empresas, "LEER", "Empresas accesibles para el actor del host"),
]

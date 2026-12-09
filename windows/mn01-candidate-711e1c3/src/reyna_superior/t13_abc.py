"""T13 — Universalidad ABC y doble recorrido (MN01+SUP04).

Un MODELO ABC es un documento de datos versionado por empresa (sin programar por empresa): recursos, centros,
actividades (niveles E/A/O), objetos (productos, servicios, componentes, coproductos), recetas con inductores
(UNIDAD, LOTE, PEDIDO, FIJO_PERIODO, EXTERNO:<inductor>), materiales, BOM, rendimientos (merma normal),
coproductos, reglas de reparto por origen y medidas. Se valida completo antes de guardar: un modelo inválido no
se persiste (ciclos inválidos, unidades, doble regla, niveles hacia atrás, referencias inexistentes).

RECORRIDO INVERSO FÍSICO (``recorrido_inverso``): ventas/pedidos por objeto → producción SOLO por relación explícita
(inventario inicial/final, servicio no almacenable o contra pedido; nunca ventas=producción por defecto) →
unidades iniciadas (rendimiento) → explosión BOM y coproductos → cantidades de actividad por inductor →
requerimientos físicos de recursos, conservando la identidad por objeto, y agregación de requerimientos compartidos
antes de dimensionar capacidad. No se invierte ninguna matriz monetaria.

RECORRIDO DIRECTO MONETARIO (``recorrido_directo``): pools por recurso (montos declarados o C(X) de T01/T02 con la
carga conjunta) → reglas por origen: CONSUMO_FISICO (consumo del recorrido inverso) o MEDIDA:<criterio>;
denominador CAPACIDAD_PRACTICA (revela capacidad ociosa) o USO_REAL; centros de apoyo recíprocos solo si se declara
el grupo (solución exacta en racionales); actividades escalonadas E→A→O; objetos; transferencia de componentes a
padres y coproductos por base declarada; inventario/WIP como saldo. Invariante por periodo y por pool:
costo de origen = asignado a objetos + ocioso + no asignado + saldos, exacto; publicación ALG-09 (2 decimales,
residuo al mayor bruto, empate al menor código): Σ publicado = redondeo(Σ bruto) en cada pool.

Ejecutor referencial del overlay: NO sustituye a ``metodos/reparto_etapas.py`` de C0. ``hechos_nativos`` emite
REGLA_REPARTO/MEDIDA con la forma nativa para que Codex ejecute el motor nativo y concilie (PENDIENTE_C0).
"""
from __future__ import annotations

import copy
from fractions import Fraction

from .nucleo.fechas import fecha, periodo
from .nucleo.numeros import ErrorValidacion, a_json, codigo, num, opcion, salida, texto, ceil_frac
from .nucleo.servidor import Ruta
from .nucleo.rutas_util import crud_listar
from . import t01_ambiente as T01
from . import t02_perfil as T02

T_MOD = "ABC_MODELO"
VERSION = "T13-2.2.0"
TIPOS_OBJ = {"PRODUCTO", "SERVICIO", "COMPONENTE", "COPRODUCTO", "PEDIDO", "CLIENTE"}
RELACIONES = {"INVENTARIO_EXPLICITO", "SERVICIO_NO_ALMACENABLE", "CONTRA_PEDIDO", "DERIVADA"}
BASES = {"UNIDAD", "LOTE", "PEDIDO", "FIJO_PERIODO", "EXTERNO"}
DENOMINADORES = {"CAPACIDAD_PRACTICA", "USO_REAL"}
NIVELES = {"E": 0, "A": 1, "O": 2}
CENT = Fraction(1, 100)

CORRESPONDENCIA_NATIVA = {
    "RECURSO→OBJETO (material)": "P1 MD → OBJETO",
    "RECURSO→ACTIVIDAD": "P2/P3 (PD/SD) → ACTIVIDAD o P4A IND → ACTIVIDAD",
    "RECURSO→CENTRO": "P4A IND → CENTRO",
    "CENTRO(APOYO)→CENTRO": "P4B APR → PRO (recíproco exacto si hay servicios entre pares)",
    "CENTRO→ACTIVIDAD": "P4D CENTRO DE ACTIVIDAD → ACTIVIDAD",
    "ACTIVIDAD→ACTIVIDAD": "P4E escalonado E→A→O",
    "ACTIVIDAD→OBJETO": "P4C ACTIVIDAD → OBJETO",
    "OCIO": "«|OCIO» MEDIDA nivel CAP: se publica aparte, no se reparte a objetos",
    "COMPONENTE→PADRE": "K1 liquidación de componentes (traza heredada)",
    "redondeo": "ALG-09",
    "estado": "PENDIENTE_C0: correspondencia por inspección de la referencia histórica, no de la preimagen C0",
}


class NoEstimable(Exception):
    pass


def _F(x):
    return Fraction(str(x)) if not isinstance(x, Fraction) else x


def _ex(v):
    """Almacenamiento exacto: entero o racional en texto («1/3»); nunca un float redondeado."""
    return int(v) if v.denominator == 1 else str(v)


# =============================================================================== validación del modelo
def _lista(d, k):
    v = d.get(k) or []
    if not isinstance(v, list):
        raise ErrorValidacion("ESTRUCTURA_INVALIDA", f"{k}: lista")
    return v


def validar_modelo(alm, emp, cod, d):
    """Normaliza y valida el modelo completo; cualquier defecto impide guardarlo."""
    if not isinstance(d, dict):
        raise ErrorValidacion("ESTRUCTURA_INVALIDA", "datos del modelo: objeto")
    m = {"MOD_DES": texto(d.get("MOD_DES"), "MOD_DES", 120), "MOD_TIPO": opcion(d.get("MOD_TIPO"), "MOD_TIPO",
                                                                                {"MANUFACTURA", "SERVICIO", "MIXTO"}),
         "MOD_FUENTE": texto(d.get("MOD_FUENTE"), "MOD_FUENTE", 200),
         "coproductos_base": opcion(d.get("coproductos_base", "UNIDADES_FISICAS"), "coproductos_base",
                                    {"UNIDADES_FISICAS", "VALOR_VENTA"}),
         "recursos": {}, "centros": {}, "actividades": {}, "objetos": {}, "reglas": {}, "medidas": [], "reciprocidad": []}
    vistos = set()

    def nuevo(c, campo):
        c = codigo(c, campo)
        if c in vistos:
            raise ErrorValidacion("CODIGO_DUPLICADO", f"{campo}: {c} ya existe en el modelo (códigos únicos entre nodos)")
        vistos.add(c)
        return c
    for i, r in enumerate(_lista(d, "recursos")):
        c = nuevo(r.get("cod"), f"recursos[{i}].cod")
        x = {"uni": codigo(r.get("uni"), f"recursos[{i}].uni", 12), "rec_t01": codigo(r.get("rec_t01") or c, f"recursos[{i}].rec_t01"),
             "permitir_negativo": bool(r.get("permitir_negativo", False))}
        t01 = alm.vigente(T01.TABLA_REC, emp, x["rec_t01"])
        if t01 is not None and t01["datos"]["REC_UNI"] != x["uni"]:
            raise ErrorValidacion("UNIDAD_INCONSISTENTE", f"recurso {c}: {x['uni']} ≠ REC_UNI {t01['datos']['REC_UNI']} en T01")
        if r.get("capacidad") is not None:
            x["capacidad"] = _ex(num(r["capacidad"], f"recursos[{i}].capacidad", 0, permitir_cero=False))
            x["capacidad_fuente"] = texto(r.get("capacidad_fuente"), f"recursos[{i}].capacidad_fuente", 200)
        m["recursos"][c] = x
    for i, r in enumerate(_lista(d, "centros")):
        c = nuevo(r.get("cod"), f"centros[{i}].cod")
        m["centros"][c] = {"tipo": opcion(r.get("tipo", "PRODUCTIVO"), f"centros[{i}].tipo", {"APOYO", "PRODUCTIVO"})}
    for i, a in enumerate(_lista(d, "actividades")):
        c = nuevo(a.get("cod"), f"actividades[{i}].cod")
        x = {"uni": codigo(a.get("uni"), f"actividades[{i}].uni", 12), "nivel": opcion(a.get("nivel", "O"), f"actividades[{i}].nivel", set(NIVELES)),
             "centro": a.get("centro"), "consumos": []}
        if x["centro"] is not None and x["centro"] not in m["centros"]:
            raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"actividad {c}: centro {x['centro']}")
        rv = set()
        for j, k in enumerate(a.get("consumos") or []):
            rec = k.get("rec")
            if rec not in m["recursos"]:
                raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"actividad {c}: recurso {rec}")
            if rec in rv:
                raise ErrorValidacion("DOBLE_CONTEO", f"actividad {c}: recurso {rec} repetido")
            rv.add(rec)
            x["consumos"].append({"rec": rec, "cant": _ex(num(k.get("cant"), f"actividades[{i}].consumos[{j}].cant", 0))})
        if a.get("capacidad_practica") is not None:
            x["capacidad_practica"] = _ex(num(a["capacidad_practica"], f"actividades[{i}].capacidad_practica", 0, permitir_cero=False))
        m["actividades"][c] = x
    for i, o in enumerate(_lista(d, "objetos")):
        c = nuevo(o.get("cod"), f"objetos[{i}].cod")
        x = {"tipo": opcion(o.get("tipo", "PRODUCTO"), f"objetos[{i}].tipo", TIPOS_OBJ), "uni": codigo(o.get("uni", "u"), f"objetos[{i}].uni", 12),
             "relacion": opcion(o.get("relacion", "INVENTARIO_EXPLICITO"), f"objetos[{i}].relacion", RELACIONES),
             "rendimiento": _ex(num(o.get("rendimiento", 1), f"objetos[{i}].rendimiento", 0, 1, permitir_cero=False)),
             "receta": [], "materiales": [], "componentes": [], "coproductos": []}
        if x["relacion"] in ("SERVICIO_NO_ALMACENABLE", "CONTRA_PEDIDO"):
            x["relacion_fuente"] = texto(o.get("relacion_fuente"), f"objetos[{i}].relacion_fuente", 200)
        for j, r in enumerate(o.get("receta") or []):
            base = r.get("base", "UNIDAD")
            ind = None
            if isinstance(base, str) and base.startswith("EXTERNO:"):
                ind = codigo(base.split(":", 1)[1], f"objetos[{i}].receta[{j}].inductor")
                base = "EXTERNO"
            base = opcion(base, f"objetos[{i}].receta[{j}].base", BASES)
            y = {"act": r.get("act"), "cant": _ex(num(r.get("cant"), f"objetos[{i}].receta[{j}].cant", 0)), "base": base}
            if y["act"] not in m["actividades"]:
                raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"objeto {c}: actividad {y['act']}")
            if base == "LOTE":
                y["lote"] = _ex(num(r.get("lote"), f"objetos[{i}].receta[{j}].lote", 0, permitir_cero=False))
            if ind:
                y["inductor"] = ind
            x["receta"].append(y)
        mv = set()
        for j, r in enumerate(o.get("materiales") or []):
            if r.get("rec") not in m["recursos"]:
                raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"objeto {c}: material {r.get('rec')}")
            if r["rec"] in mv:
                raise ErrorValidacion("DOBLE_CONTEO", f"objeto {c}: material {r['rec']} repetido")
            mv.add(r["rec"])
            x["materiales"].append({"rec": r["rec"], "cant": _ex(num(r.get("cant"), f"objetos[{i}].materiales[{j}].cant", 0))})
        for j, r in enumerate(o.get("componentes") or []):
            x["componentes"].append({"obj": codigo(r.get("obj"), f"objetos[{i}].componentes[{j}].obj"),
                                     "cant": _ex(num(r.get("cant"), f"objetos[{i}].componentes[{j}].cant", 0, permitir_cero=False))})
        for j, r in enumerate(o.get("coproductos") or []):
            x["coproductos"].append({"obj": codigo(r.get("obj"), f"objetos[{i}].coproductos[{j}].obj"),
                                     "factor": _ex(num(r.get("factor"), f"objetos[{i}].coproductos[{j}].factor", 0, permitir_cero=False))})
        m["objetos"][c] = x
    for c, o in m["objetos"].items():
        for k in o["componentes"] + o["coproductos"]:
            if k["obj"] not in m["objetos"]:
                raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"objeto {c}: {k['obj']}")
        for k in o["coproductos"]:
            cp = m["objetos"][k["obj"]]
            if cp["tipo"] != "COPRODUCTO" or cp["relacion"] != "DERIVADA":
                raise ErrorValidacion("COPRODUCTO_INVALIDO", f"{k['obj']}: tipo COPRODUCTO con relacion DERIVADA (su cantidad la fija el proceso conjunto)")
    for c, o in m["objetos"].items():
        if o["relacion"] == "DERIVADA" and not any(k["obj"] == c for x in m["objetos"].values() for k in x["coproductos"]):
            raise ErrorValidacion("RELACION_INVALIDA", f"{c}: DERIVADA solo para coproductos de un proceso conjunto")
    m["orden_bom"] = _orden_bom(m["objetos"])
    m["orden_costo"] = _orden_costo(m["objetos"])
    # reglas: una por origen (evita doble asignación)
    for i, r in enumerate(_lista(d, "reglas")):
        org = r.get("origen")
        tipo_o = _tipo(m, org)
        if tipo_o is None or tipo_o == "OBJETO":
            raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"reglas[{i}].origen {org}: recurso, centro o actividad del modelo")
        if org in m["reglas"]:
            raise ErrorValidacion("DOBLE_REGLA", f"{org}: más de una regla de reparto (doble asignación)")
        crit = texto(r.get("criterio"), f"reglas[{i}].criterio", 60)
        dest = opcion(r.get("destino_tipo"), f"reglas[{i}].destino_tipo", {"CENTRO", "ACTIVIDAD", "OBJETO"})
        permitidos = {"RECURSO": {"CENTRO", "ACTIVIDAD", "OBJETO"}, "CENTRO": {"CENTRO", "ACTIVIDAD"}, "ACTIVIDAD": {"ACTIVIDAD", "OBJETO"}}
        if dest not in permitidos[tipo_o]:
            raise ErrorValidacion("ETAPA_INVALIDA", f"{org} ({tipo_o}) no reparte a {dest}")
        if crit != "CONSUMO_FISICO" and not crit.startswith("MEDIDA:"):
            raise ErrorValidacion("CRITERIO_INVALIDO", f"reglas[{i}].criterio: CONSUMO_FISICO o MEDIDA:<criterio>")
        if crit == "CONSUMO_FISICO" and (tipo_o == "CENTRO" or dest == "CENTRO"):
            raise ErrorValidacion("CRITERIO_INVALIDO", f"{org}: hacia/desde centros se reparte por MEDIDA declarada")
        if crit == "CONSUMO_FISICO" and tipo_o == "ACTIVIDAD" and dest == "ACTIVIDAD":
            raise ErrorValidacion("CRITERIO_INVALIDO", f"{org}: actividad→actividad por MEDIDA declarada")
        m["reglas"][org] = {"origen": org, "origen_tipo": tipo_o, "destino_tipo": dest, "criterio": crit,
                            "denominador": opcion(r.get("denominador", "USO_REAL"), f"reglas[{i}].denominador", DENOMINADORES),
                            "fuente": texto(r.get("fuente"), f"reglas[{i}].fuente", 200)}
        if r.get("wip") is not None:
            m["reglas"][org]["wip"] = opcion(r["wip"], f"reglas[{i}].wip", {"MAT", "CONV"})
        if crit == "CONSUMO_FISICO" and tipo_o == "RECURSO":
            en_act = any(k["rec"] == org for a in m["actividades"].values() for k in a["consumos"])
            en_obj = any(k["rec"] == org for o in m["objetos"].values() for k in o["materiales"])
            if (dest == "ACTIVIDAD" and en_obj) or (dest == "OBJETO" and en_act):
                raise ErrorValidacion("REGLA_INCOMPLETA", f"{org}: consumo físico en actividades y en objetos; una regla por origen "
                                                          "no puede cubrir ambos (separar el recurso)")
    for i, x in enumerate(_lista(d, "medidas")):
        dest = x.get("destino")
        if _tipo(m, dest) is None:
            raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"medidas[{i}].destino {dest}")
        m["medidas"].append({"criterio": texto(x.get("criterio"), f"medidas[{i}].criterio", 60), "destino": dest,
                             "nivel": opcion(x.get("nivel", "DESTINO"), f"medidas[{i}].nivel", {"DESTINO", "CAP"}),
                             "cant": _ex(num(x.get("cant"), f"medidas[{i}].cant", 0))})
    for i, g in enumerate(_lista(d, "reciprocidad")):
        if not isinstance(g, list) or len(g) < 2 or any(m["centros"].get(c, {}).get("tipo") != "APOYO" for c in g):
            raise ErrorValidacion("RECIPROCIDAD_INVALIDA", f"reciprocidad[{i}]: ≥2 centros de APOYO")
        for c in g:
            r = m["reglas"].get(c)
            if r is None or r["denominador"] != "USO_REAL":
                raise ErrorValidacion("RECIPROCIDAD_INVALIDA", f"{c}: centro recíproco con regla MEDIDA y denominador USO_REAL")
        if any(c in x for x in m["reciprocidad"] for c in g):
            raise ErrorValidacion("RECIPROCIDAD_INVALIDA", f"reciprocidad[{i}]: un centro en dos grupos")
        m["reciprocidad"].append(sorted(g))
    _validar_grafo_reparto(m)
    return m


def _tipo(m, c):
    for t, k in (("RECURSO", "recursos"), ("CENTRO", "centros"), ("ACTIVIDAD", "actividades"), ("OBJETO", "objetos")):
        if c in m[k]:
            return t
    return None


def _orden_bom(objs):
    """Orden topológico padres→componentes; un ciclo de BOM es inválido (un objeto no puede contenerse)."""
    hijos = {c: [k["obj"] for k in o["componentes"] + o["coproductos"]] for c, o in objs.items()}
    orden, estado = [], {}

    def visita(c, pila):
        if estado.get(c) == 1:
            raise ErrorValidacion("CICLO_BOM_INVALIDO", "ciclo en la estructura de componentes: " + " → ".join(pila + [c]))
        if estado.get(c) == 2:
            return
        estado[c] = 1
        for h in sorted(hijos[c]):
            visita(h, pila + [c])
        estado[c] = 2
        orden.append(c)
    for c in sorted(objs):
        visita(c, [])
    return list(reversed(orden))


def _orden_costo(objs):
    """Flujo de costo: componente → padre y proceso conjunto → coproducto. Un ciclo aquí es inválido."""
    sal = {c: set() for c in objs}
    for c, o in objs.items():
        for k in o["componentes"]:
            sal[k["obj"]].add(c)
        for k in o["coproductos"]:
            sal[c].add(k["obj"])
    ent = {c: 0 for c in objs}
    for c in sal:
        for d in sal[c]:
            ent[d] += 1
    listos, orden = sorted(c for c, k in ent.items() if k == 0), []
    while listos:
        c = listos.pop(0)
        orden.append(c)
        for d in sorted(sal[c]):
            ent[d] -= 1
            if ent[d] == 0:
                listos.append(d)
        listos.sort()
    if len(orden) != len(objs):
        raise ErrorValidacion("CICLO_COSTO_INVALIDO", "el flujo de costo componente→padre / conjunto→coproducto forma un ciclo")
    return orden


def _destinos_regla(m, regla):
    """Destinos posibles de una regla (para validar el grafo): por consumo físico o por medidas declaradas."""
    org = regla["origen"]
    if regla["criterio"] == "CONSUMO_FISICO":
        if regla["origen_tipo"] == "RECURSO":
            ds = [a for a, x in m["actividades"].items() if any(k["rec"] == org for k in x["consumos"])] if regla["destino_tipo"] == "ACTIVIDAD" \
                else [o for o, x in m["objetos"].items() if any(k["rec"] == org for k in x["materiales"])]
        else:
            ds = [o for o, x in m["objetos"].items() if any(k["act"] == org for k in x["receta"])]
        return ds
    crit = regla["criterio"].split(":", 1)[1]
    return sorted({x["destino"] for x in m["medidas"] if x["criterio"] == crit and x["nivel"] == "DESTINO"})


def _validar_grafo_reparto(m):
    aristas = {}
    for org, r in m["reglas"].items():
        ds = _destinos_regla(m, r)
        for dd in ds:
            t = _tipo(m, dd)
            if t != r["destino_tipo"]:
                raise ErrorValidacion("ETAPA_INVALIDA", f"regla {org}: destino {dd} es {t}, no {r['destino_tipo']}")
            if dd == org:
                raise ErrorValidacion("CICLO_INVALIDO", f"{org} se reparte a sí mismo")
            if r["origen_tipo"] == "ACTIVIDAD" and t == "ACTIVIDAD" and \
                    NIVELES[m["actividades"][dd]["nivel"]] <= NIVELES[m["actividades"][org]["nivel"]]:
                raise ErrorValidacion("CICLO_INVALIDO", f"escalonado {org}({m['actividades'][org]['nivel']}) → {dd}"
                                                        f"({m['actividades'][dd]['nivel']}): solo hacia niveles inferiores")
        aristas[org] = ds
    # ciclos entre centros: válidos solo dentro de un grupo de reciprocidad declarado
    grupos = {c: tuple(g) for g in m["reciprocidad"] for c in g}
    estado = {}

    def visita(c, pila):
        estado[c] = 1
        for dd in aristas.get(c, []):
            if estado.get(dd) == 1:
                ciclo = pila[pila.index(dd):] + [dd] if dd in pila else [c, dd]
                g = grupos.get(dd)
                if not g or any(grupos.get(x) != g for x in ciclo):
                    raise ErrorValidacion("CICLO_INVALIDO", "ciclo de reparto no declarado como recíproco: " + " → ".join(ciclo))
                continue
            if estado.get(dd) != 2:
                visita(dd, pila + [dd])
        estado[c] = 2
    for c in sorted(aristas):
        if estado.get(c) is None:
            visita(c, [c])


# =============================================================================== recorrido inverso físico
def _produccion(m, cod, o, plan_o, p, requerido_padres, coprod):
    """Unidades buenas a producir en p, con la relación declarada; nunca ventas = producción por defecto."""
    e = (plan_o or {}).get(p) or {}
    traza = []
    if o["relacion"] == "DERIVADA":
        q = coprod
        traza.append(f"{cod}: producción conjunta derivada {salida(q)}")
        return q, Fraction(0), traza
    ventas = None if e.get("ventas") is None else num(e["ventas"], f"plan.{cod}.{p}.ventas", 0)
    if e.get("produccion") is not None:
        q = num(e["produccion"], f"plan.{cod}.{p}.produccion", 0)
        traza.append(f"{cod}: producción declarada {salida(q)}")
        return q + requerido_padres, Fraction(0), traza
    if ventas is None and requerido_padres == 0:
        if o["tipo"] == "COMPONENTE":
            return Fraction(0), Fraction(0), traza
        raise NoEstimable(f"{cod} {p}: sin ventas ni producción declaradas (ausencia ≠ cero: declarar 0 si no se produce)")
    ventas = ventas or Fraction(0)
    if o["relacion"] in ("SERVICIO_NO_ALMACENABLE", "CONTRA_PEDIDO"):
        if e.get("inventario_final") not in (None, 0) or e.get("inventario_inicial") not in (None, 0):
            raise ErrorValidacion("RELACION_INCONSISTENTE", f"{cod}: {o['relacion']} no admite inventario")
        traza.append(f"{cod}: producción = ventas ({o['relacion']}: {o['relacion_fuente']})")
        return ventas + requerido_padres, Fraction(0), traza
    if e.get("inventario_inicial") is None or e.get("inventario_final") is None:
        if ventas == 0 and requerido_padres > 0 and o["tipo"] == "COMPONENTE":
            return requerido_padres, Fraction(0), [f"{cod}: requerimiento de padres {salida(requerido_padres)} (sin inventario declarado)"]
        raise NoEstimable(f"{cod} {p}: ventas sin inventario inicial/final declarado (ventas ≠ producción por defecto)")
    ii = num(e["inventario_inicial"], f"plan.{cod}.{p}.inventario_inicial", 0)
    fi = num(e["inventario_final"], f"plan.{cod}.{p}.inventario_final", 0)
    q = ventas + requerido_padres + fi - ii
    if q < 0:
        raise ErrorValidacion("INVENTARIO_INCONSISTENTE", f"{cod} {p}: producción negativa ({salida(q)})")
    traza.append(f"{cod}: producción = ventas {salida(ventas)} + padres {salida(requerido_padres)} + inv.final {salida(fi)} − inv.inicial {salida(ii)}")
    return q, fi - ii, traza


def recorrido_inverso(m, plan, periodos):
    """Demanda → producción → actividades → recursos, con identidad por objeto. Devuelve dict por periodo."""
    pobj = plan.get("objetos") or {}
    for c in pobj:
        if c not in m["objetos"]:
            raise ErrorValidacion("OBJETO_INEXISTENTE", f"plan.objetos.{c}")
    out = {}
    for p in periodos:
        R = {"objetos": {}, "actividades": {}, "recursos": {}, "estado": "ESTIMABLE", "motivos": [], "traza": []}
        req_padres = {c: Fraction(0) for c in m["objetos"]}
        coprod = {c: Fraction(0) for c in m["objetos"]}
        consumo_comp = {c: {} for c in m["objetos"]}
        try:
            for c in m["orden_bom"]:
                o = m["objetos"][c]
                po = pobj.get(c) or {}
                buenas, dinv, tr = _produccion(m, c, o, po, p, req_padres[c], coprod[c])
                R["traza"] += tr
                rend = _F(o["rendimiento"])
                iniciadas = buenas / rend
                e = po.get(p) or {}
                wip = e.get("wip")
                eq_act, eq_mat = iniciadas, iniciadas
                if wip:
                    wi, wf = wip.get("inicial") or {}, wip.get("final") or {}
                    qi, ai = num(wi.get("q", 0), "wip.inicial.q", 0), num(wi.get("avance", 0), "wip.inicial.avance", 0, 1)
                    qf, af = num(wf.get("q", 0), "wip.final.q", 0), num(wf.get("avance", 0), "wip.final.avance", 0, 1)
                    eq_act = iniciadas - qi * ai + qf * af
                    eq_mat = iniciadas - qi + qf
                    if eq_act < 0 or eq_mat < 0:
                        raise ErrorValidacion("WIP_INCONSISTENTE", f"{c} {p}: unidades equivalentes negativas")
                    R["traza"].append(f"{c}: WIP (PEPS) eq.actividad {salida(eq_act)}, eq.material {salida(eq_mat)} (materiales al inicio)")
                R["objetos"][c] = {"ventas": e.get("ventas"), "buenas": buenas, "iniciadas": iniciadas, "merma": iniciadas - buenas,
                                   "variacion_inventario": dinv, "equivalentes_actividad": eq_act, "equivalentes_material": eq_mat,
                                   "wip": wip, "requerido_por_padres": req_padres[c]}
                for k in o["componentes"]:
                    q = eq_mat * _F(k["cant"])          # componentes entran al inicio, como materiales
                    req_padres[k["obj"]] += q
                    consumo_comp[k["obj"]][c] = consumo_comp[k["obj"]].get(c, Fraction(0)) + q
                for k in o["coproductos"]:
                    coprod[k["obj"]] += iniciadas * _F(k["factor"])
                if iniciadas == 0 and not o["receta"]:
                    continue
                for r in o["receta"]:
                    cant = _F(r["cant"])
                    if r["base"] == "UNIDAD":
                        qa = eq_act * cant
                    elif r["base"] == "LOTE":
                        qa = ceil_frac(iniciadas / _F(r["lote"])) * cant
                    elif r["base"] == "FIJO_PERIODO":
                        qa = cant if iniciadas > 0 else Fraction(0)
                    elif r["base"] == "PEDIDO":
                        if iniciadas == 0:
                            qa = Fraction(0)
                        elif e.get("pedidos") is None:
                            raise NoEstimable(f"{c} {p}: actividad {r['act']} por PEDIDO sin número de pedidos declarado")
                        else:
                            qa = num(e["pedidos"], f"plan.{c}.{p}.pedidos", 0) * cant
                    else:
                        ind = r["inductor"]
                        val = (e.get("inductores") or {}).get(ind)
                        if val is None:
                            if iniciadas == 0:
                                qa = Fraction(0)
                            else:
                                raise NoEstimable(f"{c} {p}: inductor externo {ind} de {r['act']} ausente (no se sustituye por volumen)")
                        else:
                            qa = num(val, f"plan.{c}.{p}.inductores.{ind}", 0) * cant
                    if qa:
                        R["actividades"].setdefault(r["act"], {})
                        R["actividades"][r["act"]][c] = R["actividades"][r["act"]].get(c, Fraction(0)) + qa
                for k in o["materiales"]:
                    q = eq_mat * _F(k["cant"])
                    if q:
                        R["recursos"].setdefault(k["rec"], {})
                        R["recursos"][k["rec"]][("OBJ", c)] = R["recursos"][k["rec"]].get(("OBJ", c), Fraction(0)) + q
            for a, por_obj in R["actividades"].items():
                qa = sum(por_obj.values(), Fraction(0))
                for k in m["actividades"][a]["consumos"]:
                    q = qa * _F(k["cant"])
                    if q:
                        R["recursos"].setdefault(k["rec"], {})
                        R["recursos"][k["rec"]][("ACT", a)] = R["recursos"][k["rec"]].get(("ACT", a), Fraction(0)) + q
            # identidad física por objeto (para T16/T17: cada objeto mueve solo su propio requerimiento)
            R["recursos_por_objeto"] = _recursos_por_objeto(m, R)
            R["consumo_componentes"] = consumo_comp
            R["total_recursos"] = {r: sum(v.values(), Fraction(0)) for r, v in R["recursos"].items()}
        except NoEstimable as ex:
            R = {"estado": "NO_ESTIMABLE", "motivos": [str(ex)], "objetos": {}, "actividades": {}, "recursos": {},
                 "recursos_por_objeto": {}, "total_recursos": {}, "traza": R["traza"], "consumo_componentes": {}}
        out[p] = R
    return out


def _recursos_por_objeto(m, R):
    """Requerimiento de cada recurso atribuible físicamente a cada objeto (vía actividades o material directo)."""
    out = {}
    for rec, por in R["recursos"].items():
        d = {}
        for (t, c), q in por.items():
            if t == "OBJ":
                d[c] = d.get(c, Fraction(0)) + q
            else:
                qa = sum(R["actividades"][c].values(), Fraction(0))
                for o, x in R["actividades"][c].items():
                    d[o] = d.get(o, Fraction(0)) + q * x / qa
        out[rec] = d
    return out


# =============================================================================== valoración de pools
def capacidad_de_valoracion(val):
    """Capacidad física pagada que se desprende de la ley de respuesta: bloques contratados o mínimo facturable."""
    cap = None
    for x in val.get("detalle") or []:
        if x["concepto"] == "bloques":
            cap = (cap or 0) + _F(x["capacidad_contratada"])
        elif x["concepto"] == "tarifa":
            cap = (cap or 0) + _F(x["facturable"])
    return cap


def valorar_pools(alm, emp, m, inv_p, p, esc, corte, montos=None):
    """C(X) por recurso con la carga conjunta del periodo (una sola vez por recurso compartido)."""
    pools = {}
    for rec, x in sorted(m["recursos"].items()):
        uso = inv_p["total_recursos"].get(rec, Fraction(0))
        if montos is not None and rec in montos:
            mt = montos[rec].get(p) if isinstance(montos[rec], dict) else montos[rec]
            if mt is None:
                pools[rec] = {"estado": "NO_ESTIMABLE", "motivo": f"monto de {rec} en {p} ausente", "uso": uso}
                continue
            mt = num(mt, f"montos.{rec}.{p}", None if x["permitir_negativo"] else 0)
            pools[rec] = {"estado": "ESTIMABLE", "costo": mt, "uso": uso, "capacidad": _F(x["capacidad"]) if x.get("capacidad") else None,
                          "regimen": "MONTO_DECLARADO", "fuentes": [{"fuente": "monto declarado en la corrida"}]}
            continue
        v = T02.valorar_recurso(alm, emp, x["rec_t01"], uso, p, esc, corte)
        if v["estado"] != "ESTIMABLE":
            pools[rec] = {"estado": v["estado"], "motivo": v.get("motivo"), "uso": uso}
            continue
        cap = _F(x["capacidad"]) if x.get("capacidad") else capacidad_de_valoracion(v)
        pools[rec] = {"estado": "ESTIMABLE", "costo": v["costo"], "uso": uso, "capacidad": cap, "regimen": v.get("regimen"),
                      "detalle": v.get("detalle"), "fuentes": v.get("fuentes")}
    return pools


# =============================================================================== recorrido directo monetario
def alg09(brutos):
    """Publica con el ALG-09 nativo de C0 (suma publicada = suma bruta redondeada a céntimos)."""
    if not brutos:
        return {}
    from decimal import Decimal, localcontext
    from metodos.reparto_etapas import alg09 as publicar_nativo
    with localcontext() as contexto:
        contexto.prec = 60
        entradas = {
            clave: Decimal(valor.numerator) / Decimal(valor.denominator)
            if isinstance(valor, Fraction) else Decimal(str(valor))
            for clave, valor in brutos.items()
        }
    return {clave: Fraction(valor) for clave, valor in publicar_nativo(entradas).items()}


def _medidas(m, crit):
    dest, cap = {}, None
    for x in m["medidas"]:
        if x["criterio"] != crit:
            continue
        if x["nivel"] == "CAP":
            cap = (cap or 0) + _F(x["cant"])
        else:
            dest[x["destino"]] = dest.get(x["destino"], Fraction(0)) + _F(x["cant"])
    return dest, cap


def modelo_del_periodo(m, plan, p):
    """Medidas sobrescritas por periodo en el plan: se validan como el modelo (tipos, ciclos, niveles)."""
    sobre = ((plan or {}).get("medidas") or {}).get(p)
    if not sobre:
        return m
    if not isinstance(sobre, list):
        raise ErrorValidacion("PLAN_INVALIDO", f"plan.medidas.{p}: lista")
    mp = copy.deepcopy(m)
    crits = set()
    nuevas = []
    for i, x in enumerate(sobre):
        crit = texto(x.get("criterio"), f"plan.medidas.{p}[{i}].criterio", 60)
        if f"MEDIDA:{crit}" not in {r["criterio"] for r in m["reglas"].values()}:
            raise ErrorValidacion("CRITERIO_INVALIDO", f"plan.medidas.{p}[{i}]: ninguna regla usa MEDIDA:{crit}")
        if _tipo(m, x.get("destino")) is None:
            raise ErrorValidacion("REFERENCIA_INEXISTENTE", f"plan.medidas.{p}[{i}].destino {x.get('destino')}")
        crits.add(crit)
        nuevas.append({"criterio": crit, "destino": x["destino"],
                       "nivel": opcion(x.get("nivel", "DESTINO"), f"plan.medidas.{p}[{i}].nivel", {"DESTINO", "CAP"}),
                       "cant": _ex(num(x.get("cant"), f"plan.medidas.{p}[{i}].cant", 0))})
    mp["medidas"] = [x for x in m["medidas"] if x["criterio"] not in crits] + nuevas
    _validar_grafo_reparto(mp)
    return mp


def _afectados_por_pool(m, inv_p, rec):
    """Objetos cuyo costo queda incompleto si el pool ``rec`` no es estimable (ausencia ≠ cero)."""
    r = m["reglas"].get(rec)
    if r is None:
        return set()
    if r["criterio"] == "CONSUMO_FISICO":
        return set((inv_p["recursos_por_objeto"].get(rec) or {}).keys())
    return set(inv_p["objetos"].keys())


def recorrido_directo(m, inv_p, pools, p, plan=None):
    """Reparte pools por etapas con trazas: recursos → centros → actividades (E→A→O) → objetos → componentes/coproductos.

    Devuelve la asignación a objetos, ocio, no asignado y saldos, con la conciliación exacta y la publicación ALG-09
    única sobre los destinos finales (Σ publicado = redondeo del costo de origen, sin diferencia de redondeo)."""
    plan = plan or {}
    if inv_p["estado"] != "ESTIMABLE":
        return {"estado": "NO_ESTIMABLE", "motivos": inv_p["motivos"]}
    traza, finales, recibido, cat = [], {}, {}, {}
    origen_total = Fraction(0)
    for rec, x in sorted(pools.items()):
        if x["estado"] == "ESTIMABLE":
            recibido[rec] = x["costo"]
            origen_total += x["costo"]
    no_estim = {r: x.get("motivo") for r, x in pools.items() if x["estado"] != "ESTIMABLE"}

    def final(tipo, k, v):
        if v:
            finales[(tipo, k)] = finales.get((tipo, k), Fraction(0)) + v

    def abonar(dd, b, categoria):
        recibido[dd] = recibido.get(dd, Fraction(0)) + b
        if dd in m["objetos"]:
            cat.setdefault(dd, {"MAT": Fraction(0), "CONV": Fraction(0)})
            cat[dd][categoria] += b

    def no_asignar(org, monto, etapa, motivo, criterio=None):
        if monto:
            final("NO_ASIGNADO", org, monto)
            traza.append({"etapa": etapa, "origen": org, "destino": "|NO_ASIGNADO", "criterio": criterio, "monto_bruto": monto,
                          "motivo": motivo})

    def repartir(org, monto, destinos, cap, etapa, criterio, denominador, categoria):
        usado = sum(destinos.values(), Fraction(0))
        if denominador == "CAPACIDAD_PRACTICA":
            if cap is None:
                return no_asignar(org, monto, etapa, "CAPACIDAD_PRACTICA sin capacidad determinable", criterio)
            if usado > cap:
                raise NoEstimable(f"INFACTIBLE: {org} {p} uso {salida(usado)} > capacidad práctica {salida(cap)}")
            den = cap
        else:
            den = usado
        if den == 0:
            return no_asignar(org, monto, etapa, "sin consumo del inductor en el periodo: no se fuerza el reparto", criterio)
        tasa = monto / den
        brutos = {dd: tasa * q for dd, q in sorted(destinos.items()) if q}
        if denominador == "CAPACIDAD_PRACTICA" and cap > usado:
            brutos["|OCIO"] = tasa * (cap - usado)
            final("OCIO", org, brutos["|OCIO"])
        pub = alg09(brutos)
        for dd, b in brutos.items():
            traza.append({"etapa": etapa, "origen": org, "destino": dd, "criterio": criterio,
                          "cantidad_destino": destinos.get(dd, cap - usado if dd == "|OCIO" else None),
                          "total_criterio": den, "tasa": tasa, "monto_bruto": b, "monto_publicado": pub[dd]})
            if dd != "|OCIO":
                abonar(dd, b, categoria)

    def destinos_regla(org, r):
        if r["criterio"] == "CONSUMO_FISICO":
            if r["origen_tipo"] == "RECURSO":
                quiere = "ACT" if r["destino_tipo"] == "ACTIVIDAD" else "OBJ"
                return {c: q for (t, c), q in inv_p["recursos"].get(org, {}).items() if t == quiere}, None
            return dict(inv_p["actividades"].get(org, {})), None
        return _medidas(m, r["criterio"].split(":", 1)[1])

    # 1) recursos
    for rec in sorted(m["recursos"]):
        if rec not in recibido:
            continue
        monto = recibido.pop(rec)
        r = m["reglas"].get(rec)
        if r is None:
            no_asignar(rec, monto, "RECURSO", "inductor faltante: sin regla de reparto (no se fuerza ni se sustituye por ventas)")
            continue
        dest, cap = destinos_regla(rec, r)
        if r["criterio"] == "CONSUMO_FISICO":
            cap = pools[rec].get("capacidad")
        categoria = r.get("wip") or ("MAT" if r["destino_tipo"] == "OBJETO" else "CONV")
        repartir(rec, monto, dest, cap, f"RECURSO→{r['destino_tipo']}", r["criterio"], r["denominador"], categoria)
    # 2) centros en orden topológico; los grupos recíprocos se resuelven exactos como un solo nodo
    for nodo in _orden_centros(m):
        if isinstance(nodo, tuple):
            _reciproco(m, list(nodo), recibido, traza, abonar)
            continue
        c = nodo
        if c not in recibido:
            continue
        monto = recibido.pop(c)
        r = m["reglas"].get(c)
        if r is None:
            no_asignar(c, monto, "CENTRO", "centro sin regla de reparto")
            continue
        dest, cap = destinos_regla(c, r)
        repartir(c, monto, dest, cap, f"CENTRO→{r['destino_tipo']}", r["criterio"], r["denominador"], "CONV")
    # 3) actividades escalonadas E → A → O
    for niv in ("E", "A", "O"):
        for a in sorted(x for x, d in m["actividades"].items() if d["nivel"] == niv):
            if a not in recibido:
                continue
            monto = recibido.pop(a)
            r = m["reglas"].get(a)
            if r is None:
                no_asignar(a, monto, "ACTIVIDAD", "actividad sin regla de reparto")
                continue
            dest, cap = destinos_regla(a, r)
            if r["criterio"] == "CONSUMO_FISICO" and m["actividades"][a].get("capacidad_practica") is not None:
                cap = _F(m["actividades"][a]["capacidad_practica"])
            repartir(a, monto, dest, cap, f"ACTIVIDAD→{r['destino_tipo']}", r["criterio"], r["denominador"], "CONV")
    # 4) objetos en orden de costo (componentes antes que padres; proceso conjunto antes que coproductos)
    unit, motivos_obj = {}, {}
    pobj = (plan.get("objetos") or {})
    for c in m["orden_costo"]:
        o = m["objetos"][c]
        info = inv_p["objetos"].get(c) or {}
        monto = recibido.pop(c, Fraction(0))
        e = (pobj.get(c) or {}).get(p) or {}
        if not monto and not (inv_p["consumo_componentes"].get(c)):
            continue
        k = cat.get(c, {"MAT": monto, "CONV": Fraction(0)})
        # WIP (PEPS): el WIP final queda como saldo; el costo del WIP inicial solo si está declarado
        w = info.get("wip")
        if w:
            wf, wi = w.get("final") or {}, w.get("inicial") or {}
            qf, af = _F(wf.get("q", 0)), _F(wf.get("avance", 0))
            s = Fraction(0)
            if qf:
                if info["equivalentes_material"]:
                    s += k["MAT"] * qf / info["equivalentes_material"]
                if info["equivalentes_actividad"]:
                    s += k["CONV"] * qf * af / info["equivalentes_actividad"]
            if s:
                final("SALDO", f"WIP_FINAL:{c}", s)
                traza.append({"etapa": "WIP_FINAL", "origen": c, "destino": "|SALDO_WIP", "criterio": "UNIDADES_EQUIVALENTES_PEPS",
                              "monto_bruto": s, "material_periodo": k["MAT"], "conversion_periodo": k["CONV"]})
                monto -= s
            if _F(wi.get("q", 0)):
                if wi.get("costo") is None:
                    motivos_obj[c] = "WIP inicial sin costo declarado: unitario de terminadas no estimable (el costo del periodo sí)"
                else:
                    ci = num(wi["costo"], f"plan.objetos.{c}.{p}.wip.inicial.costo", 0)
                    final("SALDO", f"WIP_INICIAL:{c}", -ci)
                    traza.append({"etapa": "WIP_INICIAL", "origen": "|SALDO_WIP", "destino": c, "monto_bruto": ci,
                                  "nota": "costo del periodo anterior declarado: se libera del saldo, no es costo del periodo"})
                    monto += ci
        if o["coproductos"]:
            monto = _coproductos(m, c, o, monto, info, inv_p, p, plan.get("precios"), traza, abonar)
        consumo = inv_p["consumo_componentes"].get(c) or {}
        buenas = info.get("buenas", Fraction(0))
        if consumo:
            usado = sum(consumo.values(), Fraction(0))
            extra = Fraction(0)
            if usado > buenas:
                cu = e.get("costo_unitario_inventario_inicial")
                if cu is None:
                    raise NoEstimable(f"{c} {p}: los padres consumen {salida(usado)} > producción {salida(buenas)} y el costo "
                                      f"unitario del inventario inicial no está declarado")
                extra = (usado - buenas) * num(cu, f"plan.objetos.{c}.{p}.costo_unitario_inventario_inicial", 0)
                final("SALDO", f"INVENTARIO:{c}", -extra)
                transferido = monto + extra
            else:
                transferido = monto * usado / buenas if buenas else Fraction(0)
            if transferido:
                brutos = {pad: transferido * q / usado for pad, q in sorted(consumo.items())}
                pub = alg09(brutos)
                for pad, b in brutos.items():
                    traza.append({"etapa": "COMPONENTE→PADRE", "origen": c, "destino": pad, "criterio": "UNIDADES_CONSUMIDAS",
                                  "cantidad_destino": consumo[pad], "total_criterio": usado, "tasa": transferido / usado,
                                  "monto_bruto": b, "monto_publicado": pub[pad],
                                  "nota": "transferencia: no crea costo" + (" (incluye inventario inicial declarado)" if extra else "")})
                    abonar(pad, b, "MAT")
            monto = monto + extra - transferido
        final("OBJ", c, monto)
        if buenas and c not in motivos_obj:
            unit[c] = monto / buenas
    for k, v in sorted(recibido.items()):
        no_asignar(k, v, "RESIDUAL", "nodo sin salida")
    # conciliación exacta y publicación ALG-09 única
    tot = {t: sum((v for (tt, _), v in finales.items() if tt == t), Fraction(0)) for t in ("OBJ", "OCIO", "NO_ASIGNADO", "SALDO")}
    pub = alg09({f"{t}|{k}": v for (t, k), v in finales.items()})
    ptot = {t: sum((v for kk, v in pub.items() if kk.split("|", 1)[0] == t), Fraction(0)) for t in tot}
    from .nucleo.numeros import centimos
    incompletos = {}
    for rec, mot in no_estim.items():
        for o in _afectados_por_pool(m, inv_p, rec):
            incompletos.setdefault(o, []).append(rec)
    # la incompletitud viaja con el costo: componente → padre y proceso conjunto → coproducto
    for c in m["orden_costo"]:
        if c not in incompletos:
            continue
        o = m["objetos"][c]
        for d in [k["obj"] for k in o["coproductos"]] + sorted((inv_p["consumo_componentes"].get(c) or {}).keys()):
            for rec in incompletos[c]:
                if rec not in incompletos.setdefault(d, []):
                    incompletos[d].append(rec)
    objetos = []
    for (t, c), v in sorted(finales.items()):
        if t != "OBJ":
            continue
        buenas = (inv_p["objetos"].get(c) or {}).get("buenas", Fraction(0))
        x = {"obj": c, "costo": v, "publicado": pub[f"OBJ|{c}"], "buenas": buenas, "unitario": unit.get(c)}
        if c in motivos_obj:
            x["motivo_unitario"] = motivos_obj[c]
        if c in incompletos:
            x["estado"] = "INCOMPLETO"
            x["recursos_no_estimables"] = sorted(incompletos[c])
            x["unitario"] = None
        else:
            x["estado"] = "COMPLETO"
        objetos.append(x)
    for c in sorted(incompletos):
        if not any(x["obj"] == c for x in objetos):
            objetos.append({"obj": c, "estado": "INCOMPLETO", "recursos_no_estimables": sorted(incompletos[c]), "costo": None,
                            "publicado": None, "unitario": None})
    conc = {"origen": origen_total, "asignado_objetos": tot["OBJ"], "ocioso": tot["OCIO"], "no_asignado": tot["NO_ASIGNADO"],
            "saldos": tot["SALDO"]}
    conc["cuadra_exacto"] = origen_total == sum(tot.values(), Fraction(0))
    conc["publicado"] = {"origen": centimos(origen_total), "asignado_objetos": ptot["OBJ"], "ocioso": ptot["OCIO"],
                         "no_asignado": ptot["NO_ASIGNADO"], "saldos": ptot["SALDO"]}
    conc["publicado"]["cuadra_al_centimo"] = conc["publicado"]["origen"] == sum(ptot.values(), Fraction(0))
    por_pool = {}
    for t in traza:
        if "monto_publicado" in t:
            kk = (t["etapa"], t["origen"])
            por_pool.setdefault(kk, [Fraction(0), Fraction(0)])
            por_pool[kk][0] += t["monto_bruto"]
            por_pool[kk][1] += t["monto_publicado"]
    conc["pools_al_centimo"] = all(centimos(b) == pb for b, pb in por_pool.values())
    return {"estado": "ESTIMABLE" if not no_estim else "PARCIAL", "no_estimables": no_estim, "objetos": objetos,
            "ocioso": {k: v for (t, k), v in finales.items() if t == "OCIO"},
            "no_asignado": {k: v for (t, k), v in finales.items() if t == "NO_ASIGNADO"},
            "saldos": {k: v for (t, k), v in finales.items() if t == "SALDO"},
            "publicacion_final": pub, "conciliacion": conc, "traza": traza,
            "tasas": {f"{t['etapa']}|{t['origen']}": t["tasa"] for t in traza if t.get("tasa") is not None}}


def _coproductos(m, c, o, monto, info, inv_p, p, precios, traza, abonar):
    """Costo conjunto (ya neto de WIP) repartido entre c y sus coproductos con la base declarada."""
    base = m["coproductos_base"]
    partes = {c: info.get("buenas", Fraction(0))}
    for k in o["coproductos"]:
        partes[k["obj"]] = (inv_p["objetos"].get(k["obj"]) or {}).get("buenas", Fraction(0))
    if base == "VALOR_VENTA":
        for x in list(partes):
            pr = ((precios or {}).get(x) or {}).get(p)
            if pr is None:
                raise NoEstimable(f"coproducto {x}: base VALOR_VENTA sin precio declarado en {p}")
            partes[x] = partes[x] * num(pr, f"plan.precios.{x}.{p}", 0)
    tot = sum(partes.values(), Fraction(0))
    if tot == 0:
        return monto
    brutos = {x: monto * v / tot for x, v in sorted(partes.items())}
    pub = alg09(brutos)
    for x, b in brutos.items():
        traza.append({"etapa": "CONJUNTO→COPRODUCTO", "origen": c, "destino": x, "criterio": base, "cantidad_destino": partes[x],
                      "total_criterio": tot, "tasa": monto / tot, "monto_bruto": b, "monto_publicado": pub[x],
                      "nota": "reparto del costo conjunto: no crea costo"})
        if x != c:
            abonar(x, b, "CONV")
    return brutos[c]


def _orden_centros(m):
    """Orden topológico de centros; cada grupo recíproco declarado es un nodo (tupla)."""
    grupo = {c: tuple(g) for g in m["reciprocidad"] for c in g}
    nodo = {c: grupo.get(c, c) for c in m["centros"]}
    aristas = {n: set() for n in set(nodo.values())}
    entrantes = {n: 0 for n in aristas}
    for c in m["centros"]:
        r = m["reglas"].get(c)
        if r is None or r["destino_tipo"] != "CENTRO":
            continue
        for dd in _medidas(m, r["criterio"].split(":", 1)[1])[0]:
            a, b = nodo[c], nodo[dd]
            if a != b and b not in aristas[a]:
                aristas[a].add(b)
                entrantes[b] += 1
    clave = lambda n: (0 if isinstance(n, tuple) or m["centros"][n]["tipo"] == "APOYO" else 1, str(n))  # noqa: E731
    listos = sorted((n for n, k in entrantes.items() if k == 0), key=clave)
    orden = []
    while listos:
        n = listos.pop(0)
        orden.append(n)
        for b in sorted(aristas[n], key=clave):
            entrantes[b] -= 1
            if entrantes[b] == 0:
                listos.append(b)
        listos.sort(key=clave)
    if len(orden) != len(aristas):
        raise ErrorValidacion("CICLO_INVALIDO", "ciclo entre centros no declarado como recíproco")
    return orden


def _reciproco(m, g, recibido, traza, abonar):
    """T_i = D_i + Σ_k s_k→i · T_k resuelto exacto en racionales; se entrega fuera del grupo T_i · s_i→d."""
    s, cant = {}, {}
    for j in g:
        r = m["reglas"][j]
        dest, _ = _medidas(m, r["criterio"].split(":", 1)[1])
        tot = sum(dest.values(), Fraction(0))
        if tot == 0:
            raise NoEstimable(f"centro recíproco {j}: medidas nulas en el periodo")
        s[j] = {d: q / tot for d, q in dest.items()}
        cant[j] = (dest, tot)
    n = len(g)
    A = [[Fraction(int(i == k)) - s[g[k]].get(g[i], Fraction(0)) for k in range(n)] + [recibido.get(g[i], Fraction(0))]
         for i in range(n)]
    T = _gauss(A)
    if T is None:
        raise NoEstimable(f"sistema recíproco singular {g}: los centros se prestan todo entre sí")
    directo = sum((recibido.pop(j, Fraction(0)) for j in g), Fraction(0))
    entregado = Fraction(0)
    for i, j in enumerate(g):
        externos = {d: T[i] * f for d, f in sorted(s[j].items()) if d not in g}
        pub = alg09(externos)
        for d, b in externos.items():
            traza.append({"etapa": "CENTRO_APOYO→(RECÍPROCO)", "origen": j, "destino": d, "criterio": m["reglas"][j]["criterio"],
                          "cantidad_destino": cant[j][0][d], "total_criterio": cant[j][1], "tasa": T[i] / cant[j][1],
                          "monto_bruto": b, "monto_publicado": pub[d], "costo_reciproco_total": T[i]})
            abonar(d, b, "CONV")
            entregado += b
        for d, f in sorted(s[j].items()):
            if d in g:
                traza.append({"etapa": "TRANSFERENCIA_RECÍPROCA", "origen": j, "destino": d, "monto_bruto": T[i] * f,
                              "nota": "servicio entre centros de apoyo del grupo: no crea costo"})
    traza.append({"etapa": "CONTROL_RECÍPROCO", "grupo": g, "directo": directo, "entregado_fuera": entregado,
                  "cuadra": directo == entregado})
    if directo != entregado:
        raise ErrorValidacion("RECIPROCIDAD_INVALIDA", f"grupo {g}: entregado {salida(entregado)} ≠ directo {salida(directo)}")


def _gauss(A):
    n = len(A)
    A = [row[:] for row in A]
    for j in range(n):
        piv = next((i for i in range(j, n) if A[i][j] != 0), None)
        if piv is None:
            return None
        A[j], A[piv] = A[piv], A[j]
        v = A[j][j]
        A[j] = [x / v for x in A[j]]
        for i in range(n):
            if i != j and A[i][j] != 0:
                f = A[i][j]
                A[i] = [a - f * b for a, b in zip(A[i], A[j])]
    return [A[i][-1] for i in range(n)]


# =============================================================================== corrida completa
def cargar(alm, emp, cod):
    f = alm.vigente(T_MOD, emp, cod)
    if f is None:
        raise ErrorValidacion("NO_EXISTE", f"modelo ABC {cod} de {emp}", campo="modelo")
    return f


def ejecutar(alm, emp, modelo_cod, plan, periodos, esc="BASE", corte=None, montos=None, modelo=None, version=None):
    if modelo is None:
        f = cargar(alm, emp, modelo_cod)
        m, ver, h = f["datos"], f["ver"], f["huella"]
    else:
        m, ver, h = modelo, version, None
    inv = recorrido_inverso(m, plan, periodos)
    res = []
    for p in periodos:
        if inv[p]["estado"] != "ESTIMABLE":
            res.append({"periodo": p, "estado": "NO_ESTIMABLE", "motivos": inv[p]["motivos"]})
            continue
        if corte is None and any(r not in (montos or {}) for r in m["recursos"]):
            raise ErrorValidacion("CAMPO_REQUERIDO", "corte requerido para valorar con T01/T02 los recursos sin monto declarado",
                                  campo="corte")
        pools = valorar_pools(alm, emp, m, inv[p], p, esc, corte, montos)
        try:
            d = recorrido_directo(modelo_del_periodo(m, plan, p), inv[p], pools, p, plan)
        except NoEstimable as ex:
            d = {"estado": "NO_ESTIMABLE", "motivos": [str(ex)]}
        d["periodo"] = p
        d["pools"] = {r: {k: v for k, v in x.items() if k in ("estado", "costo", "uso", "capacidad", "regimen", "motivo")}
                      for r, x in pools.items()}
        d["fisico"] = {"objetos": inv[p]["objetos"], "actividades": inv[p]["actividades"],
                       "recursos": {r: {f"{t}:{c}": q for (t, c), q in v.items()} for r, v in inv[p]["recursos"].items()},
                       "recursos_por_objeto": inv[p]["recursos_por_objeto"], "total_recursos": inv[p]["total_recursos"],
                       "traza": inv[p]["traza"]}
        res.append(d)
    return {"version": VERSION, "modelo": modelo_cod, "version_modelo": ver, "huella_modelo": h, "emp": emp, "escenario": esc,
            "corte": corte.isoformat() if corte else None, "periodos": res,
            "nota": "Ejecutor referencial del overlay; la paridad con reparto_etapas nativo queda PENDIENTE_C0."}


def hechos_nativos(m, inv_p, p, emp):
    """REGLA_REPARTO y MEDIDA en la forma nativa (para ejecutar reparto_etapas de C0 y conciliar)."""
    etapa = {("RECURSO", "OBJETO"): "P1", ("RECURSO", "ACTIVIDAD"): "P4A", ("RECURSO", "CENTRO"): "P4A",
             ("CENTRO", "CENTRO"): "P4B", ("CENTRO", "ACTIVIDAD"): "P4D", ("ACTIVIDAD", "ACTIVIDAD"): "P4E",
             ("ACTIVIDAD", "OBJETO"): "P4C"}
    reglas = [{"ETAPA": etapa[(r["origen_tipo"], r["destino_tipo"])], "ORIGEN": o,
               "CRITERIO": r["criterio"] if r["criterio"] != "CONSUMO_FISICO" else f"CONS_{o}", "DESDE": 0}
              for o, r in sorted(m["reglas"].items())]
    medidas = []
    for rec, por in sorted(inv_p["recursos"].items()):
        for (t, c), q in sorted(por.items()):
            medidas.append({"PERIODO": p, "EMPRESA": emp, "CRITERIO": f"CONS_{rec}", "NIVEL": "OBJ" if t == "OBJ" else "ACT",
                            "DESTINO": c, "CANTIDAD": q})
    for a, por in sorted(inv_p["actividades"].items()):
        for o, q in sorted(por.items()):
            medidas.append({"PERIODO": p, "EMPRESA": emp, "CRITERIO": f"CONS_{a}", "NIVEL": "OBJ", "DESTINO": o, "CANTIDAD": q})
    for x in m["medidas"]:
        medidas.append({"PERIODO": p, "EMPRESA": emp, "CRITERIO": f"MEDIDA:{x['criterio']}",
                        "NIVEL": "CAP" if x["nivel"] == "CAP" else {"CENTRO": "CEN", "ACTIVIDAD": "ACT", "OBJETO": "OBJ"}.get(_tipo(m, x["destino"]), "?"),
                        "DESTINO": x["destino"], "CANTIDAD": x["cant"]})
    return {"REGLA_REPARTO": reglas, "MEDIDA": medidas, "correspondencia": CORRESPONDENCIA_NATIVA,
            "nota": "forma nativa para ejecutar reparto_etapas de C0 y conciliar; no se escribe en MCD/DBD (PENDIENTE_C0)"}


# =============================================================================== importador desde T02
def importar_t02(alm, emp, periodos=None):
    """Modelo ABC y plan equivalentes al perfil T02 (atribución proporcional al consumo físico, base PEDIDO = una vez
    por periodo con demanda). Permite verificar la paridad T02↔T13 y migrar perfiles sin reprogramar."""
    acts = {f["cod"]: f["datos"] for f in alm.listar(T02.T_ACT, emp)}
    objs = {f["cod"]: f["datos"] for f in alm.listar(T02.T_OBJ, emp)}
    recs = {f["cod"]: f["datos"] for f in alm.listar(T01.TABLA_REC, emp)}
    if not objs:
        raise ErrorValidacion("NO_EXISTE", f"perfil T02 de {emp} sin objetos")
    consumidos = sorted({k["rec"] for a in acts.values() for k in a["ACT_RECURSOS"]})
    tipo = {"PRODUCTO": "PRODUCTO", "PEDIDO": "PEDIDO", "SERVICIO": "SERVICIO", "COMPONENTE": "COMPONENTE", "CARTERA": "CLIENTE"}
    fuente = "importado de T02: atribución proporcional al consumo físico"
    d = {"MOD_DES": f"Importado del perfil T02 de {emp}", "MOD_TIPO": "MIXTO", "MOD_FUENTE": fuente,
         "recursos": [{"cod": r, "uni": x["REC_UNI"]} for r, x in sorted(recs.items())],
         "actividades": [{"cod": a, "uni": x["ACT_UNI"], "nivel": "O", "consumos": x["ACT_RECURSOS"]} for a, x in sorted(acts.items())],
         "objetos": [{"cod": c, "tipo": tipo[x["OBJ_TIPO"]] if tipo[x["OBJ_TIPO"]] != "COMPONENTE" else "PRODUCTO",
                      "uni": x.get("OBJ_UNI", "u"), "relacion": "CONTRA_PEDIDO",
                      "relacion_fuente": "T02: OBJ_DEM es la demanda física producida en el periodo",
                      "receta": [{"act": r["act"], "cant": r["cant"], "base": "FIJO_PERIODO" if r["base"] == "PEDIDO" else r["base"],
                                  **({"lote": r["lote"]} if r["base"] == "LOTE" else {})} for r in x["OBJ_RUTA"]]}
                     for c, x in sorted(objs.items())],
         "reglas": [{"origen": r, "destino_tipo": "ACTIVIDAD", "criterio": "CONSUMO_FISICO", "denominador": "USO_REAL",
                     "fuente": fuente} for r in consumidos] +
                   [{"origen": a, "destino_tipo": "OBJETO", "criterio": "CONSUMO_FISICO", "denominador": "USO_REAL",
                     "fuente": fuente} for a in sorted(acts)]}
    pers = periodos or sorted({p for x in objs.values() for p in (x.get("OBJ_DEM") or {})})
    plan = {"objetos": {c: {p: {"ventas": (x.get("OBJ_DEM") or {}).get(p, 0)} for p in pers} for c, x in objs.items()}}
    return d, plan, pers


# =============================================================================== rutas
def r_modelo(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("MODELO_EDITAR", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    datos = validar_modelo(ctx.almacen, emp, cod, b.get("datos"))
    if b.get("clase_dato") == "REAL":
        raise ErrorValidacion("REAL_NO_ADMITIDO", "el overlay no publica REAL")
    return ctx.almacen.guardar(T_MOD, emp, cod, datos, actor.cod, motivo=texto(b.get("motivo"), "motivo", 300, False),
                               clase_dato="CONFIGURACION", esperado_ver=b.get("esperado_ver"))


def r_modelo_get(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    f = cargar(ctx.almacen, emp, ctx.params["cod"])
    return f


def _plan_body(b):
    plan = b.get("plan") or {}
    if not isinstance(plan, dict):
        raise ErrorValidacion("PLAN_INVALIDO", "plan: objeto")
    periodos = [periodo(x, "periodos") for x in (b.get("periodos") or [])]
    if not periodos:
        raise ErrorValidacion("CAMPO_REQUERIDO", "periodos", campo="periodos")
    return plan, periodos


def r_inverso(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("CALCULAR", emp)
    b = ctx.body
    f = cargar(ctx.almacen, emp, codigo(b.get("modelo"), "modelo"))
    plan, periodos = _plan_body(b)
    inv = recorrido_inverso(f["datos"], plan, periodos)
    out = a_json({"modelo": f["cod"], "version_modelo": f["ver"], "periodos": {p: {
        "estado": x["estado"], "motivos": x["motivos"], "objetos": x["objetos"], "actividades": x["actividades"],
        "recursos": {r: {f"{t}:{c}": q for (t, c), q in v.items()} for r, v in x["recursos"].items()},
        "recursos_por_objeto": x["recursos_por_objeto"], "total_recursos": x["total_recursos"], "traza": x["traza"]}
        for p, x in inv.items()}})
    return dict(out, sello=ctx.almacen.sellar("ABC_INVERSO", emp, out, actor.cod))


def r_directo(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("CALCULAR", emp)
    b = ctx.body
    plan, periodos = _plan_body(b)
    corte = fecha(b["corte"], "corte") if b.get("corte") else None
    out = a_json(ejecutar(ctx.almacen, emp, codigo(b.get("modelo"), "modelo"), plan, periodos,
                          codigo(b.get("escenario", "BASE"), "escenario"), corte, b.get("montos")))
    return dict(out, sello=ctx.almacen.sellar("ABC_CORRIDA", emp, out, actor.cod))


def r_corrida(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    s = ctx.almacen.leer_sello(ctx.params["huella"])
    if s is None or s["tipo"] != "ABC_CORRIDA" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "corrida ABC inexistente para la empresa")
    return dict(s["contenido"], sello=s["huella"])


def r_hechos(ctx):
    emp = ctx.emp()
    ctx.exigir("LEER", emp)
    b = ctx.body
    f = cargar(ctx.almacen, emp, codigo(b.get("modelo"), "modelo"))
    plan, periodos = _plan_body(b)
    inv = recorrido_inverso(f["datos"], plan, periodos)
    return a_json({p: hechos_nativos(f["datos"], inv[p], p, emp) for p in periodos if inv[p]["estado"] == "ESTIMABLE"})


def r_importar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("MODELO_EDITAR", emp)
    b = ctx.body
    cod = codigo(b.get("cod"), "cod")
    pers = [periodo(x, "periodos") for x in b["periodos"]] if b.get("periodos") else None
    d, plan, pers = importar_t02(ctx.almacen, emp, pers)
    datos = validar_modelo(ctx.almacen, emp, cod, d)
    f = ctx.almacen.guardar(T_MOD, emp, cod, datos, actor.cod, motivo="importación desde el perfil T02", clase_dato="CONFIGURACION",
                            esperado_ver=b.get("esperado_ver"))
    return {"modelo": f, "plan": plan, "periodos": pers}


def r_exportar(ctx):
    emp = ctx.emp()
    actor = ctx.exigir("EXPORTAR", emp)
    s = ctx.almacen.leer_sello(ctx.q("sello") or "")
    if s is None or s["tipo"] != "ABC_CORRIDA" or s["emp"] != emp:
        raise ErrorValidacion("NO_EXISTE", "corrida ABC inexistente para la empresa")
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# REYNA_SUP_ABC · emp {emp} · modelo {s['contenido']['modelo']} v{s['contenido']['version_modelo']} · sello {s['huella']}"])
    w.writerow(["periodo", "etapa", "origen", "destino", "criterio", "cantidad_destino", "total_criterio", "tasa", "monto_bruto",
                "monto_publicado", "motivo"])
    for per in s["contenido"]["periodos"]:
        for t in per.get("traza") or []:
            w.writerow([per["periodo"], t.get("etapa"), t.get("origen"), t.get("destino"), t.get("criterio"), t.get("cantidad_destino"),
                        t.get("total_criterio"), t.get("tasa"), t.get("monto_bruto"), t.get("monto_publicado"), t.get("motivo")])
    ctx.almacen.sellar("EXPORTACION", emp, {"abc": s["huella"], "formato": "csv"}, actor.cod)
    return {"_binario": buf.getvalue().encode("utf-8"), "_ctype": "text/csv; charset=utf-8"}


RUTAS = [
    Ruta("POST", "/api/superior/abc/modelo", r_modelo, "MODELO_EDITAR", "Alta/versión de modelo ABC por datos (validado completo)"),
    Ruta("GET", "/api/superior/abc/modelo/{cod}", r_modelo_get, "LEER", "Modelo ABC vigente"),
    Ruta("GET", "/api/superior/abc/modelos", lambda c: crud_listar(c, T_MOD), "LEER", "Modelos ABC de la empresa"),
    Ruta("POST", "/api/superior/abc/inverso", r_inverso, "CALCULAR", "Recorrido inverso físico producto→recurso (sellado)"),
    Ruta("POST", "/api/superior/abc/directo", r_directo, "CALCULAR", "Recorrido directo monetario y conciliación al céntimo (sellado)"),
    Ruta("POST", "/api/superior/abc/hechos_nativos", r_hechos, "LEER", "REGLA_REPARTO/MEDIDA en forma nativa (paridad C0)"),
    Ruta("POST", "/api/superior/abc/importar_t02", r_importar, "MODELO_EDITAR", "Modelo ABC y plan equivalentes al perfil T02"),
    Ruta("GET", "/api/superior/abc/exportar", r_exportar, "EXPORTAR", "Trazas de reparto de una corrida (csv)"),
    Ruta("GET", "/api/superior/abc/corrida/{huella}", r_corrida, "LEER", "Lee una corrida ABC sellada"),
]

PANEL = {"id": "abc", "orden": "13", "titulo": "Modelo ABC universal",
         "descripcion": "Modelo por datos; recorrido inverso físico y directo monetario conciliado al céntimo.",
         "acciones": [{"titulo": "Modelos", "metodo": "GET", "ruta": "/api/superior/abc/modelos"}]}

"""DT16.4: consumidor de cargos incluidos, opt-in, preliminar y de solo lectura.

El registro local es configurado por el operador del proceso, no por HTTP.
Su pin se configura por separado. No acredita identidad del usuario ni venta.
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import math
import os
from pathlib import Path
import re

from .frontera_cargos import cotizar_standalone, digest, Rechazo, nonempty
from .libro_dbd import huella

CAMPO = "expediente_cargos"
ENV_ARCHIVO = "REYNA_CARGOS_REGISTRO"
ENV_PIN = "REYNA_CARGOS_REGISTRO_SHA256"
PRINCIPAL = "CONFIG_LOCAL_PRELIMINAR"
MAX_BYTES = 2 * 1024 * 1024
CAMPOS = {"empresa", "producto", "cantidad", "componentes", CAMPO, "ot",
          "periodo", "meses", "recurrente"}
ITEM = {"id_linea", "componente", "variante", "cantidad", "familia",
        "atributos", "items", "credibilidad_k", "fabricar"}


def exigir(ok, msg):
    if not ok:
        raise Rechazo(msg)


def numero(value, positivo=False):
    exigir(not isinstance(value, bool), "cantidad inválida")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise Rechazo("cantidad inválida") from None
    exigir(d.is_finite() and d >= 0 and (not positivo or d > 0)
           and d <= Decimal("1e18"), "cantidad inválida")
    return d


def centimos(value):
    return int((numero(value) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def validar_solicitud(pedido):
    exigir(set(pedido) <= CAMPOS, "No combinar modalidad de cargos incluidos con adicionales, autoridad o parámetros ajenos.")
    exigir(nonempty(pedido.get(CAMPO)) and nonempty(pedido.get("ot")), "Falta expediente u OT.")
    exigir(nonempty(pedido.get("producto")), "Falta producto del pedido.")
    numero(pedido.get("cantidad"), True)
    items = pedido.get("componentes")
    exigir(isinstance(items, list) and 0 < len(items) <= 500, "Componentes requeridos.")
    ids = set()
    for item in items:
        exigir(isinstance(item, dict) and set(item) <= ITEM, "Componente inválido para cargos incluidos.")
        lid = item.get("id_linea")
        exigir(nonempty(lid) and lid not in ids, "Identificador de línea ausente o duplicado.")
        ids.add(lid)
        exigir(nonempty(item.get("componente") or item.get("variante")), "Componente sin código.")
        exigir(not ("componente" in item and "variante" in item), "Código de componente ambiguo.")
        numero(item.get("cantidad"), True)
        if "fabricar" in item:
            exigir(type(item["fabricar"]) is bool, "Fabricación requiere booleano explícito.")
    # Canonical input must be serializable with no NaN.
    digest(pedido)


def version_fuente(libro, resultado):
    h = huella(libro)
    sello = resultado.get("sello") or {}
    exigir(sello.get("huella_libro") == h, "Resultado REAL sin sello del libro vigente.")
    exigir(resultado.get("sintesis") == "REAL", "Se requiere fuente REAL.")
    return digest({"libro_sha256": h, "resultado_sha256": digest(resultado)})


def alcance(libro, resultado, pedido):
    s = {"empresa": resultado["empresa"]["codigo"], "periodo": resultado["periodo_actual"],
         "moneda": resultado.get("moneda"), "version": version_fuente(libro, resultado),
         "ot": pedido["ot"]}
    exigir(all(nonempty(v) for v in s.values()), "Identidad de fuente incompleta.")
    exigir(s["moneda"] == "PEN", "Moneda no soportada en este alcance.")
    exigir(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s["periodo"]), "Período base inválido.")
    return s


def _pares(pairs):
    out = {}
    for k, v in pairs:
        exigir(k not in out, "Clave de registro duplicada.")
        out[k] = v
    return out


def _no_constante(v):
    raise Rechazo("Constante no finita en registro.")


def registro_local():
    # Ruta y pin exclusivamente del entorno del proceso. No se deriva un pin
    # del body, del libro cargado ni de la respuesta del proveedor.
    path, pin = os.environ.get(ENV_ARCHIVO), os.environ.get(ENV_PIN)
    exigir(path and pin and re.fullmatch(r"[0-9a-f]{64}", pin), "Registro local y pin no configurados.")
    p = Path(path)
    exigir(p.is_absolute() and p.is_file(), "Registro local no disponible.")
    with p.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    exigir(len(raw) <= MAX_BYTES, "Registro local supera límite.")
    exigir(hmac.compare_digest(sha256(raw).hexdigest(), pin), "Pin del registro local no coincide.")
    reg = json.loads(raw.decode("utf-8"), object_pairs_hook=_pares, parse_constant=_no_constante)
    exigir(isinstance(reg, dict) and set(reg) == {"schema", "expedientes"}
           and reg["schema"] == "REYNA_CARGOS_LOCAL_v1" and isinstance(reg["expedientes"], dict),
           "Formato de registro local incompatible.")
    return reg["expedientes"], pin


def _carga_monetaria(lineas, pedido, completo):
    exigir(len(lineas) == len(pedido["componentes"]), "Desglose nativo de componentes no concilia.")
    importe = {}
    for item, linea in zip(pedido["componentes"], lineas):
        exigir(linea.get("tipo") == "componente"
               and numero(linea["cantidad"]) == numero(item["cantidad"]),
               "Cantidad o tipo de línea nativa incompatible.")
        importe[item["id_linea"]] = centimos(linea["importe"])
    exigir(sum(importe.values()) == centimos(completo), "Importes de líneas y suma nativa no concilian.")
    return importe


def verificar_ejecuciones(entry, pedido, registro):
    """Una fila del grupo equivale a una ocurrencia; no deduplicar por nombre.

    Cantidades por miembro se declaran en la misma unidad de capacidad. Cada
    operación que contiene cargos debe cubrir la cantidad del componente y el
    número de ocurrencias standalone es ceil(q/cap). Se verifica el cupo común.
    """
    d = registro["desglose"]
    unidades, ejec = entry["unidades"], entry["ejecuciones"]
    items = {x["id_linea"]: numero(x["cantidad"], True) for x in pedido["componentes"]}
    exigir(isinstance(unidades, dict) and set(unidades) == set(items)
           and all(nonempty(v) for v in unidades.values()), "Unidades de componentes no declaradas.")
    grupos = {g["id"]: g for g in d["grupos"]}
    exigir(isinstance(ejec, dict) and set(ejec) == set(grupos), "Ejecuciones físicas no concilian grupos.")
    por_cargo = {}
    for c in d["cotizaciones"]:
        for l in c["cargos"]:
            exigir(l["id"] not in por_cargo, "Cargo repetido.")
            por_cargo[l["id"]] = (c["id"], l)
    cantidades = defaultdict(Decimal)
    capacidades = defaultdict(set)
    ocurrencias = defaultdict(int)
    for gid, group in grupos.items():
        e = ejec[gid]
        exigir(isinstance(e, dict) and set(e) == {"unidad", "capacidad", "tasa_cent", "fuente", "miembros"},
               "Ejecución física incompleta.")
        cap = numero(e["capacidad"], True)
        exigir(nonempty(e["unidad"]) and nonempty(e["fuente"]) and
               type(e["tasa_cent"]) is int and e["tasa_cent"] >= 0 and e["tasa_cent"] == group["importe"],
               "Tarifa o fuente de ocurrencia incompatible.")
        miembros = e["miembros"]
        exigir(isinstance(miembros, dict) and set(miembros) == set(group["miembros"]),
               "Cantidades físicas no concilian miembros.")
        asignado = Decimal(0)
        for lid, q0 in miembros.items():
            cid, l = por_cargo[lid]
            exigir(l["grupo"] == gid and unidades[cid] == e["unidad"], "Unidad o grupo físico incompatible.")
            q = numero(q0, True)
            clave = (cid, l["tipo"], l["operacion"])
            capacidades[clave].add(cap)
            cantidades[clave] += q
            ocurrencias[clave] += 1
            asignado += q
        exigir(asignado <= cap, "Ocurrencia excede capacidad declarada.")
    for (cid, tipo, op), q in cantidades.items():
        clave = (cid, tipo, op)
        exigir(q == items[cid] and len(capacidades[clave]) == 1,
               "Partición de cantidad o capacidad standalone incompatible.")
        exigir(ocurrencias[clave] == math.ceil(q / next(iter(capacidades[clave]))),
               "Número de lotes/viajes no concilia techo(q/cap).")


def escenario_precedencias(plan, horas, resultado, *, materiales=None):
    """Agenda declarada, finita y no certificada. No promete un óptimo global."""
    no = {"estado": "NO_DISPONIBLE", "dias_earliest": None, "dias_tarde": None,
          "certifica_entrega": False, "motivo": "Falta calendario y precedencias declarados."}
    if plan is None:
        return no
    exigir(isinstance(plan, dict) and {"fuente", "operaciones", "capacidades"} <= set(plan) <= {"fuente", "operaciones", "capacidades", "materiales", "economia"},
           "Plan de precedencias incompleto.")
    exigir(nonempty(plan["fuente"]), "Falta fuente de calendario.")
    ops, caps = plan["operaciones"], plan["capacidades"]
    exigir(isinstance(ops, list) and 0 < len(ops) <= 500 and isinstance(caps, dict),
           "Plan de operaciones inválido.")
    modelo = resultado.get("modelo") or {}
    ind = {x["codigo"]: x.get("unidad") for x in modelo.get("inductores", [])}
    reglas = defaultdict(list)
    for r in modelo.get("reglas", []):
        if r.get("etapa") == "P4C":
            reglas[r["origen"]].append(r.get("inductor"))
    cargas = {k: numero(v) for k, v in horas.items() if numero(v) > 0}
    exigir(set(caps) == set(cargas), "Agenda no cubre cargas nativas.")
    disponibles = {}
    h = None
    unidades = {}
    for a, c in caps.items():
        exigir(isinstance(c, dict) and set(c) == {"unidad", "capacidad", "comprometida", "fuente"},
               "Agenda incompleta.")
        exigir(len(reglas[a]) == 1 and nonempty(c["unidad"])
               and c["unidad"] == ind.get(reglas[a][0]) and nonempty(c["fuente"]),
               "Unidad/fuente de agenda no concilia inductor.")
        cap, com = c["capacidad"], c["comprometida"]
        exigir(isinstance(cap, list) and isinstance(com, list) and 0 < len(cap) == len(com) <= 366,
               "Horizonte de calendario inválido.")
        h = len(cap) if h is None else h
        exigir(h == len(cap), "Horizontes de calendario incompatibles.")
        libre = [numero(x) - numero(y) for x, y in zip(cap, com)]
        exigir(all(x >= 0 for x in libre), "Compromisos superan capacidad.")
        disponibles[a] = libre
        unidades[a] = c["unidad"]
    # Calendar physical stock: daily receipts and committed consumption,
    # materials allocated at operation start. Validate the whole horizon,
    # since operations processed earlier may be scheduled later in time.
    con_mat = "materiales" in plan
    saldo = {}
    materiales = {k:numero(v) for k,v in (materiales or {}).items() if numero(v)>0}
    if con_mat:
        exigir(h is not None and isinstance(plan["materiales"],dict) and set(plan["materiales"])==set(materiales),
               "Calendario material no cubre la demanda física.")
        unidades_mat={x["codigo"]:x["unidad"] for x in modelo.get("recursos",[]) if x.get("elemento")=="MAT"}
        for k,m in plan["materiales"].items():
            exigir(isinstance(m,dict) and set(m)=={"unidad","saldo_inicial","recepciones","comprometido","fuente"} and
                   m["unidad"]==unidades_mat.get(k) and nonempty(m["fuente"]), "Material con unidad/fuente incompatible.")
            rec,com=m["recepciones"],m["comprometido"]
            exigir(isinstance(rec,list) and isinstance(com,list) and len(rec)==len(com)==h,
                   "Horizonte material no concilia calendario.")
            acum=numero(m["saldo_inicial"]); saldos=[]
            for r0,c0 in zip(rec,com):
                acum+=numero(r0)-numero(c0)
                exigir(acum>=0,"Compromisos de material exceden disponibilidad base.")
                saldos.append(acum)
            saldo[k]=saldos
    byid, sumas = {}, defaultdict(Decimal)
    consumos=defaultdict(Decimal)
    for o in ops:
        exigir(isinstance(o, dict) and set(o) == ({"id", "actividad", "unidad", "cantidad", "predecesores"}|({"consumos"} if con_mat else set())),
               "Operación incompleta.")
        i, a = o["id"], o["actividad"]
        exigir(nonempty(i) and i not in byid and a in cargas and o["unidad"] == unidades[a],
               "Identidad/unidad de operación incompatible.")
        pred = o["predecesores"]
        exigir(isinstance(pred, list) and all(nonempty(x) for x in pred) and len(pred) == len(set(pred)),
               "Predecesores inválidos.")
        byid[i] = o
        sumas[a] += numero(o["cantidad"], True)
        if con_mat:
            cm=o["consumos"]
            exigir(isinstance(cm,dict) and set(cm)<=set(materiales),"Consumo de operación ajeno a demanda física.")
            for k,v in cm.items():consumos[k]+=numero(v)
    exigir(dict(sumas) == cargas, "Operaciones no conservan carga nativa.")
    if con_mat:
        # Declared schedule can differ from a Decimal->float serialization by
        # at most 1e-9 absolute/relative; use exact declared ledger afterwards.
        exigir(set(consumos)==set(materiales) and all(abs(consumos[k]-materiales[k])<=max(Decimal("1e-9"),materiales[k]*Decimal("1e-9")) for k in materiales),
               "Operaciones no conservan cantidades de materiales.")
    orden, pendientes = [], set(byid)
    exigir(all(set(o["predecesores"]) <= pendientes for o in ops), "Predecesor desconocido.")
    while pendientes:
        elegibles = sorted(i for i in pendientes if set(byid[i]["predecesores"]) <= set(orden))
        exigir(elegibles, "Ciclo de precedencias.")
        i = elegibles[0]
        orden.append(i)
        pendientes.remove(i)
    fin, filas = {}, []
    movimientos=[]
    for i in orden:
        o = byid[i]; a = o["actividad"]
        carga = numero(o["cantidad"], True)
        inicio = max((fin[x] + 1 for x in o["predecesores"]), default=0)
        usados = []; consumidos={}
        # Try candidate start days. Commit capacity and material only when
        # the complete operation fits. This is a feasible greedy scenario,
        # not a proof of global optimality or global infeasibility.
        for candidato in range(inicio,h):
            if disponibles[a][candidato]<=0:continue
            cm={k:numero(v) for k,v in o.get("consumos",{}).items() if numero(v)>0}
            if any(min(saldo[k][candidato:])<v for k,v in cm.items()):continue
            restante=carga; propuesta=[]
            for dia in range(candidato,h):
                usa=min(restante,disponibles[a][dia])
                if usa:propuesta.append((dia,usa));restante-=usa
                if not restante:break
            if restante:continue
            for dia,usa in propuesta:disponibles[a][dia]-=usa
            for k,v in cm.items():
                for dia in range(candidato,h):saldo[k][dia]-=v
                movimientos.append({"operacion":i,"material":k,"dia":candidato+1,"cantidad":float(v)})
            usados=[(dia+1,float(usa)) for dia,usa in propuesta]
            fin[i]=propuesta[-1][0];consumidos={k:float(v) for k,v in cm.items()}
            break
        if not usados:
            return {**no, "estado": "SIN_HUECO_EN_ESCENARIO",
                    "motivo": "Agenda declarada insuficiente para este orden topológico y restricciones físicas."}
        fila={"id": i, "actividad": a, "asignaciones": usados,"inicio": usados[0][0], "fin": fin[i]+1}
        if con_mat:fila["consumos_inicio"]=consumidos
        filas.append(fila)
    out={"estado": "ESCENARIO_CALENDARIO_DECLARADO", "dias_earliest": None,
            "dias_tarde": None, "dias_escenario": max(fin.values())+1,
            "certifica_entrega": False, "fuente": plan["fuente"], "operaciones": filas}
    if con_mat:
        out.update(restricciones_simultaneas="CAPACIDAD_PRECEDENCIAS_MATERIALES",
                   consumo_material=movimientos, saldo_material_por_dia={k:[float(v) for v in vs] for k,vs in saldo.items()},
                   optimizacion="HEURISTICA_FACTIBLE_NO_OPTIMO_GLOBAL")
    return out


def no_futuro(resultado, pedido):
    return {"estado": "PRELIMINAR", "cotizacion_firme": False, "autorizable": False,
            "producto": pedido.get("producto"), "periodo_base": resultado.get("periodo_actual"),
            "costo_pedido": None, "costo_abc": None, "total": None,
            "cargos_incluidos": {"estado": "NO_ESTIMABLE", "motivo": "Falta desglose y tasas físicas futuras acreditadas."},
            "intervalo_costo_ot": {"estado": "NO_ESTIMABLE"},
            "plazo": {"estado": "NO_DISPONIBLE", "certifica_entrega": False, "dias_earliest": None},
            "avisos": ["No se extrapolan cargos standalone ni tasas históricas sin fuente futura."]}


def resolver(libro, resultado, pedido, version_inicial, lineas, horas, completo, traza_conjunta, avisos):
    """Consumidor nativo: se llama después de valorar componentes, antes de lotes/riesgo."""
    out = {"estado": "PRELIMINAR", "cotizacion_firme": False, "autorizable": False,
           "producto": pedido.get("producto"), "periodo_base": resultado.get("periodo_actual"),
           "costo_abc": None, "costo_pedido": round(completo, 2), "total": round(completo, 2),
           "costo_standalone_bruto": round(completo, 2),
           "lineas": [{**l, "id_linea": i["id_linea"]} for l, i in zip(lineas, pedido["componentes"])],
           "horas": dict(horas), "traza_carga_conjunta": traza_conjunta,
           "capacidad": {"escenario": "NO_DISPONIBLE", "precio_minimo": None, "margen_sacrificado": None},
           "intervalo_costo_ot": {"estado": "NO_ESTIMABLE", "motivo": "No hay distribución acreditada del costo conjunto."},
           "plazo": {"estado": "NO_DISPONIBLE", "dias_earliest": None, "certifica_entrega": False},
           "avisos": list(avisos)}
    try:
        actual = alcance(libro, resultado, pedido)
        exigir(version_inicial is not None and actual["version"] == version_inicial, "Fuente cambió o no estaba sellada.")
        importes = _carga_monetaria(lineas, pedido, completo)
        registros, pin_registro = registro_local()
        entry = registros.get(pedido[CAMPO])
        exigir(isinstance(entry, dict) and set(entry) == {"pin", "expediente", "solicitud_sha256", "unidades", "ejecuciones", "plan"},
               "Expediente local no disponible o incompleto.")
        exigir(entry["solicitud_sha256"] == digest(pedido), "La solicitud no coincide con el expediente fijado.")
        record = entry["expediente"]
        # DT13.3 checks exact scope, version, pin, physical occurrence and monetary reconciliation.
        z = cotizar_standalone({"expediente": pedido[CAMPO], **actual}, principal=PRINCIPAL,
                               now=datetime.now(timezone.utc),
                               provider=lambda key: record if key == pedido[CAMPO] else None,
                               policy=lambda principal, key: entry["pin"] if
                               principal == PRINCIPAL and key == pedido[CAMPO] else None)
        quotes = record["desglose"]["cotizaciones"]
        exigir({c["id"]: c["total"] for c in quotes} == importes and z["bruto"] == centimos(completo),
               "Importes del expediente no concilian cotizaciones nativas.")
        verificar_ejecuciones(entry, pedido, record)
        plan = escenario_precedencias(entry["plan"], horas, resultado)
        z["traza"]["principal"] = None
        z["traza"]["autoridad"] = "CONFIG_LOCAL_VERIFICADA_NO_AUTENTICA_ACTOR"
        z["traza"]["registro_sha256"] = pin_registro
        z["traza"]["solicitud_sha256"] = entry["solicitud_sha256"]
        z["traza"]["ejecuciones"] = entry["ejecuciones"]
        z["traza"]["desglose"] = record["desglose"]
        out.update(costo_pedido=z["neto"]/100, total=z["neto"]/100, cargos_incluidos=z,
                   plazo=plan)
        out["avisos"].append("Escenario de cargos incluidos; no es costo ABC excluyente ni autorización de venta.")
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation, OverflowError) as exc:
        # Do not disclose filesystem paths or a foreign expediente. Only the
        # independently calculated gross remains as conservative reference.
        motivo = str(exc) if isinstance(exc, Rechazo) else "Registro, identidad o formato no admisible."
        out["cargos_incluidos"] = {"estado": "NO_ESTIMABLE", "motivo": motivo, "eliminado": None}
        out["avisos"].append("No se acreditó ahorro por cargos compartidos. " + motivo)
    return out

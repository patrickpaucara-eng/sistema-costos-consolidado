"""A03: valoración consultiva futura de cantidades físicas con fuente local fijada.

El expediente declara una receta física standalone, sin cargos compartibles en
las tasas de base. No presume que el costo unitario REAL sea una receta, ni
que una tasa histórica siga vigente. La configuración se fija fuera de HTTP.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
import re
from . import cargos_pedido_local as c
from .frontera_cargos import cotizar_standalone, digest, nonempty, Rechazo

CAMPO_FUTURO = "fuente_futura"
SCHEMA = "REYNA_CARGOS_FUTURO_v1"
FIELDS = {"schema", "empresa", "periodo", "moneda", "version_base", "revision",
          "fuente", "base_excluye_cargos", "componentes"}
ITEM_FIELDS = {"id_linea", "codigo", "cantidad", "unidad", "insumos"}
INSUMO_FIELDS = {"tipo", "codigo", "unidad", "cantidad_por_unidad", "tasa",
                 "fuente_cantidad", "fuente_tasa"}


def objetivo(resultado, pedido):
    """Un período calendario exacto. No distribuir un pedido plurimensual sin plan."""
    p = pedido.get("periodo")
    b = resultado.get("periodo_actual")
    if (not isinstance(p, str) or not isinstance(b, str) or
            not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", p) or
            not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", b) or p <= b):
        raise Rechazo("Para cargos futuros indique un período objetivo exacto posterior al REAL.")
    if pedido.get("meses") not in (None, "", 0, 1):
        raise Rechazo("No combinar período exacto con un horizonte de varios meses.")
    return p


def alcance(libro, resultado, pedido):
    return {**c.alcance(libro, resultado, pedido), "periodo": objetivo(resultado, pedido)}


def _cat(rows):
    out = {}
    for row in rows:
        k, u = row.get("codigo"), row.get("unidad")
        if not nonempty(k) or not nonempty(u):
            continue
        c.exigir(k not in out or out[k] == u, "Catálogo de unidades ambiguo.")
        out[k] = u
    return out


def _cent(d):
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _atr(libro, resultado, item, nombre):
    """Sólo usar cantidades del estimador nativo, no sus importes históricos."""
    from openpyxl import load_workbook
    from .atributos import leer_modelos, leer_historia, resolver_atributos, estimar, K_CREDIBILIDAD
    from .pedido import _mapear_inductores
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        mods = leer_modelos(wb)
        fam = item.get("familia") or nombre
        c.exigir(fam in mods, "Componente sin C39 ni familia ATR acreditada.")
        mod = mods[fam]
        ats, _ = resolver_atributos(mod, item.get("atributos") or {}, item.get("items") or [])
        est = estimar(mod, leer_historia(wb, mod, resultado["periodo_actual"]), ats,
                      item.get("credibilidad_k", K_CREDIBILIDAD))
    finally:
        wb.close()
    q = c.numero(item["cantidad"], True)
    if item.get("items"):
        c.exigir(len(item["items"]) == q, "Cantidad no coincide con ítems ATR.")
    escala = 1 if item.get("items") else float(q)
    a, m = _mapear_inductores({k: v * escala for k, v in est["cantidades"].items()}, resultado)
    return {**{("ACTIVIDAD", k): c.numero(v) for k, v in a.items() if v},
            **{("MATERIAL", k): c.numero(v) for k, v in m.items() if v}}


def receta_dbd(libro, resultado, item, codigo):
    """Derive physical quantities from sealed C39 recipes, not from prices.
    Joint processes are not valued separately per output: the caller must
    use a joint scenario (no invented allocation to standalone lines).
    """
    from .carga_conjunta import explotar, ratios_conjuntos
    from .niveles import _leer
    recetas = defaultdict(list)
    for fila in (resultado.get("planeamiento") or {}).get("recetas", []):
        recetas[fila["producto"]].append(fila)
    conjuntos = ratios_conjuntos(_leer(libro, ["PRODUCTO_PT"])["PRODUCTO_PT"],
                                  resultado["empresa"]["codigo"])
    fisico, conjunta = {}, []
    q = c.numero(item["cantidad"], True)
    _, faltantes, _ = explotar(recetas, conjuntos, {codigo: float(q)},
                               detalle=fisico, traza=conjunta)
    c.exigir(not faltantes, "Receta DBD incompleta: " + "; ".join(faltantes))
    c.exigir(not conjunta, "Coproductos: requiere escenario conjunto, no repetir su costo standalone.")
    cant = {**{("ACTIVIDAD", k): c.numero(v) for k, v in fisico["actividades"].items() if v},
            **{("MATERIAL", k): c.numero(v) for k, v in fisico["materiales"].items() if v}}
    c.exigir(bool(cant), "Receta DBD sin cantidades físicas.")
    return cant, fisico


def derivar_borrador(libro, resultado, pedido, borrador):
    """Populate only technical quantities supported by the native book.
    The operator still supplies/pins future rates, currency, scope and charges.
    """
    modelo = resultado.get("modelo") or {}
    unidades = {"ACTIVIDAD": _cat(modelo.get("actividades", [])),
                "MATERIAL": _cat([x for x in modelo.get("recursos", []) if x.get("elemento") == "MAT"])}
    recursos = _cat(modelo.get("recursos", []))
    unitarios = {x["producto"] for x in (resultado.get("planeamiento") or {}).get("costos_unitarios", [])}
    items = {x["id_linea"]: x for x in pedido["componentes"]}
    from .ingenieria_pedido import preparar_conjuntos
    conjunta={}; pools=[]
    if "conjuntos" in borrador["fuente_futura"]:
        conjunta,pools=preparar_conjuntos(libro,resultado,pedido,borrador["fuente_futura"]["conjuntos"])
    unidades["TRANSFERENCIA"]=recursos
    transfer={lid:pool["transferencias"] for pool in pools for lid in pool["lineas"]}
    for fila in borrador["fuente_futura"]["componentes"]:
        item = items[fila["id_linea"]]
        codigo = fila["codigo"]
        nombre = item.get("componente") or item.get("variante")
        q = c.numero(item["cantidad"], True)
        if fila["id_linea"] in conjunta:
            cantidades=conjunta[fila["id_linea"]]
            fuente="C39_CONJUNTO_ATRIBUIDO"
        elif codigo in unitarios:
            cantidades, _ = receta_dbd(libro, resultado, item, codigo)
            fuente = "C39_DBD_DERIVADO"
        else:
            cantidades = _atr(libro, resultado, item, nombre)
            fuente = "ATR_NATIVO_DERIVADO"
        fila["unidad"] = recursos.get(codigo, "u")
        borrador["unidades"][fila["id_linea"]] = fila["unidad"]
        fila["insumos"] = [
            {"tipo": tipo, "codigo": k, "unidad": unidades[tipo][k],
             "cantidad_por_unidad": round(float(v/q),12), "tasa": None,
             "fuente_cantidad": fuente, "fuente_tasa": ""}
            for (tipo, k), v in sorted(cantidades.items())]
        for ins in fila["insumos"]:
            if ins["tipo"]=="TRANSFERENCIA":
                t=transfer[fila["id_linea"]][ins["codigo"]]
                ins.update(tasa=t["tasa"],fuente_tasa=t["fuente_tasa"])
    return borrador


def evidencia_a04(pedido, resultado, scope, trace, quotes):
    """Emit the A04 V4 declared-physical shape, without asserting risk.
    The published A04 V4 consumer only admits current-period quotes; its
    owner must extend the period guard. Never mislabel a future quote as REAL.
    """
    byid = {q["id"]: q for q in quotes}
    componentes = []
    for lid, t in sorted(trace.items()):
        rows = []
        for i, ins in enumerate(t["insumos"], 1):
            if ins["tipo"]=="TRANSFERENCIA":
                return {"estado":"NO_ESTIMABLE","motivo":"Contrato A04 V4 no distingue transferencia de consumo de material."}
            partes=ins.get("tramos_aplicados",[{"tramo":0,"cantidad":ins["cantidad_total"],"tasa":ins["tasa"]}])
            for parte in partes:
                q,rate=c.numero(parte["cantidad"]),c.numero(parte["tasa"])
                value=q*rate
                # Published V4 requires exact cents; don't change Q/T to hide rounding.
                if value*100 != (value*100).to_integral_value():
                    return {"estado":"NO_ESTIMABLE","motivo":"A04 V4 exige Q×T exacto en céntimos; falta contrato de redondeo."}
                rows.append({"id":f"{i}:{parte['tramo']}","tipo":ins["tipo"].lower(),"codigo":ins["codigo"],
                             "unidad":ins["unidad"],"cantidad":float(q),"tasa":float(rate),
                             "importe":float(value),"fuente":digest({"id_linea":lid,"ocurrencia":i,
                                "tramo":parte["tramo"],"cantidad":ins["fuente_cantidad"],
                                "tasa":ins["fuente_tasa"],"scope":scope})})
        if sum(_cent(c.numero(x["importe"])) for x in rows) != byid[lid]["base_sin_cargos"]:
            return {"estado": "NO_ESTIMABLE", "motivo": "Base física no concilia contrato A04 V4."}
        componentes.append({"id_linea": lid, "fuente_base": byid[lid]["fuente_base"], "lineas": rows})
    return {"estado": "UNIVERSO_NOMINAL_FUTURO_DISPONIBLE",
            "contexto": {"empresa": scope["empresa"], "producto": pedido["producto"],
                         "moneda": scope["moneda"], "periodo_base": resultado["periodo_actual"],
                         "periodos_objetivo": [scope["periodo"]]},
            "descomposicion_fisica": {"schema": "REYNA_A04_MIXTO_QT_v1",
                                      **{k:scope[k] for k in ("empresa","periodo","version","ot","moneda")},
                                      "componentes": componentes},
            "compatibilidad": "Forma V4; guard temporal del consumidor A04 aún rechaza futuro. No se certifica riesgo."}


def _dependencias(rows, unidades):
    """DAG of explicitly configured activity-to-activity rules, no expressions.
    A destination is exclusively derived, never a second direct consumption.
    """
    c.exigir(isinstance(rows, list) and len(rows) <= 500, "Dependencias técnicas inválidas.")
    reglas = {}
    campos = {"origen","destino","factor","unidad_origen","unidad_destino","fuente"}
    for row in rows:
        c.exigir(isinstance(row, dict) and set(row)==campos, "Dependencia técnica incompleta.")
        o,d=row["origen"],row["destino"]
        c.exigir(o!=d and o in unidades and d in unidades and d not in reglas and
                 row["unidad_origen"]==unidades[o] and row["unidad_destino"]==unidades[d] and
                 nonempty(row["fuente"]), "Dependencia ambigua, cíclica o con unidad ajena.")
        reglas[d]=(o,c.numero(row["factor"]),row)
    orden=[];pend=set(reglas)
    while pend:
        libres=sorted(d for d in pend if reglas[d][0] not in pend)
        c.exigir(bool(libres), "Ciclo de dependencias técnicas.")
        orden.extend(libres);pend.difference_update(libres)
    return reglas,orden


def valorar(libro, resultado, pedido, fuente, scope):
    """Native physical quantities, priced by a pinned period-specific source.
    Existing C39/ATR semantics and shared-charge conservation remain intact.
    Optional technology DAG and marginal bands are local operator declarations.
    """
    c.exigir(isinstance(fuente, dict) and FIELDS <= set(fuente) <= FIELDS|{"conjuntos","gobernanza_familias","proyeccion_qt"} and fuente["schema"] == SCHEMA,
             "Fuente física futura incompleta.")
    c.exigir(all(fuente[k] == scope[k] for k in ("empresa", "periodo", "moneda"))
             and fuente["version_base"] == scope["version"] and nonempty(fuente["revision"])
             and nonempty(fuente["fuente"]) and fuente["base_excluye_cargos"] is True,
             "Fuente futura fuera de alcance o sin separación de cargos.")
    from .ingenieria_pedido import verificar_tasas
    verificar_tasas(libro,resultado,pedido,fuente)
    from .tramos_cantidad import validar_tramos, desglosar_tramos
    modelo = resultado.get("modelo") or {}
    rec, act = _cat(modelo.get("recursos", [])), _cat(modelo.get("actividades", []))
    materiales = _cat([x for x in modelo.get("recursos", []) if x.get("elemento") == "MAT"])
    unidades = {"MATERIAL": materiales, "ACTIVIDAD": act, "TRANSFERENCIA": rec}
    planeamiento = resultado.get("planeamiento") or {}
    unitarios = {x["producto"] for x in planeamiento.get("costos_unitarios", [])}
    alias = (resultado.get("costos_relevantes") or {}).get("aliases", {})
    items = {x["id_linea"]: x for x in pedido["componentes"]}
    filas = fuente["componentes"]
    c.exigir(isinstance(filas, list) and len(filas) == len(items), "Faltan componentes de fuente física.")
    from .ingenieria_pedido import preparar_conjuntos, conciliar_centimos
    conjunta,pools=({},[])
    if "conjuntos" in fuente:
        conjunta,pools=preparar_conjuntos(libro,resultado,pedido,fuente["conjuntos"])
    transfer={lid:pool["transferencias"] for pool in pools for lid in pool["lineas"]}
    seen, bases, horas, traza, tasas = set(), {}, defaultdict(Decimal), {}, {}
    consumido=defaultdict(Decimal)
    # Stable ID order allocates the marginal bands to individual lines without
    # restarting the first band for each component. Total is order-independent.
    c.exigir(all(isinstance(x,dict) and nonempty(x.get("id_linea")) for x in filas),
             "Identidad de componente inválida.")
    for fila in sorted(filas,key=lambda x:x["id_linea"]):
        c.exigir(set(fila) in (ITEM_FIELDS, ITEM_FIELDS|{"dependencias"}), "Componente de fuente incompleto.")
        lid = fila["id_linea"]
        c.exigir(lid in items and lid not in seen, "Línea futura ajena o duplicada.")
        seen.add(lid)
        item = items[lid]
        nombre = item.get("componente") or item.get("variante")
        cod = alias.get(nombre, nombre)
        q = c.numero(item["cantidad"], True)
        c.exigir(fila["codigo"] == cod and c.numero(fila["cantidad"], True) == q
                 and nonempty(fila["unidad"]), "Componente/cantidad de fuente futura no concilia.")
        if cod in rec:
            c.exigir(fila["unidad"] == rec[cod], "Unidad de componente no concilia catálogo.")
        # Purchasing/stock transfer needs a separate purchase valuation, not a
        # manufacturing recipe with suppressed hours (would misstate capacity).
        c.exigir(item.get("fabricar",True), "Componente no fabricado: falta tasa de adquisición/transferencia acreditada.")
        fis = fila["insumos"]
        c.exigir(isinstance(fis, list) and 0 < len(fis) <= 500, "Faltan cantidades y tasas físicas.")
        deps,orden=_dependencias(fila.get("dependencias",[]),act)
        local, det, cantidades, por_clave = set(), [], {}, {}
        for ins in fis:
            c.exigir(isinstance(ins, dict) and set(ins) in (INSUMO_FIELDS, INSUMO_FIELDS|{"tramos"}), "Insumo futuro incompleto.")
            tipo, codigo = ins["tipo"], ins["codigo"]
            k = (tipo, codigo)
            c.exigir(tipo in unidades and codigo in unidades[tipo] and k not in local
                     and ins["unidad"] == unidades[tipo][codigo], "Insumo/unidad ajena, ambigua o repetida.")
            if tipo=="TRANSFERENCIA":
                t=transfer.get(lid,{}).get(codigo)
                c.exigir(t is not None and ins["tasa"]==t["tasa"] and ins["fuente_tasa"]==t["fuente_tasa"] and "tramos" not in ins,
                         "Transferencia sin inventario acreditado o tasa modificada.")
            local.add(k);por_clave[k]=ins
            c.exigir(nonempty(ins["fuente_cantidad"]) and nonempty(ins["fuente_tasa"]),
                     "Falta procedencia de cantidad o tasa futura.")
            if tipo=="ACTIVIDAD" and codigo in deps:
                # Destination quantity will be derived from the DAG, not input.
                continue
            cantidades[k]=c.numero(ins["cantidad_por_unidad"], True)*q
        origen = "RECETA_DECLARADA_C39" if cod in unitarios else "ATR_COTEJADO"
        detalle_dbd = None
        nat = None
        if lid in conjunta:
            c.exigir(not deps and all(i["fuente_cantidad"]=="C39_CONJUNTO_ATRIBUIDO" for i in por_clave.values()),
                     "El pool conjunto solo admite atribución de cantidades C39 acreditada.")
            nat=conjunta[lid]
            origen="C39_CONJUNTO_COTEJADO"
        elif cod not in unitarios:
            nat = _atr(libro, resultado, item, nombre)
        elif any(i["fuente_cantidad"] == "C39_DBD_DERIVADO" for k,i in por_clave.items() if k[0]!="ACTIVIDAD" or k[1] not in deps):
            c.exigir(all(i["fuente_cantidad"] == "C39_DBD_DERIVADO" for k,i in por_clave.items() if k[0]!="ACTIVIDAD" or k[1] not in deps),
                     "No combinar receta DBD con cantidades manuales sin conciliación.")
            nat, detalle_dbd = receta_dbd(libro, resultado, item, cod)
            origen = "C39_DBD_COTEJADO"
        if nat is not None:
            c.exigir(set(nat) == set(cantidades) and all(
                abs(nat[k] - cantidades[k]) <= max(Decimal("0.000001"), abs(nat[k])*Decimal("0.00000001"))
                for k in nat), "Cantidades derivadas no concilian receta nativa o dependencia duplicada.")
            if lid in conjunta:
                cantidades=dict(nat)
        for d in orden:
            o,factor,row=deps[d]
            k=("ACTIVIDAD",d);ko=("ACTIVIDAD",o)
            c.exigir(k in por_clave and ko in cantidades and k not in cantidades,
                     "Dependencia sin tasa de destino, sin origen o con consumo duplicado.")
            qty=cantidades[ko]*factor
            declarado=por_clave[k]["cantidad_por_unidad"]
            c.exigir(declarado is None or abs(c.numero(declarado)*q-qty)<=Decimal("0.000001"),
                     "Cantidad declarada contradice dependencia técnica.")
            cantidades[k]=qty
        raw=Decimal(0)
        for k,ins in por_clave.items():
            tipo,codigo=k
            qty=cantidades[k]
            try:
                tasa = c.numero(ins["tasa"])
            except Rechazo:
                raise Rechazo(f"Falta tasa futura válida para {tipo} {codigo} ({ins['unidad']}) en {scope['periodo']}.") from None
            tabla=validar_tramos(ins["tramos"]) if "tramos" in ins else None
            firma=(ins["unidad"],tasa,ins["fuente_tasa"],digest(tabla) if tabla is not None else None)
            c.exigir(k not in tasas or tasas[k]==firma, "Tasa futura contradictoria en la misma fuente.")
            tasas[k]=firma
            detalle={**ins,"cantidad_total":float(qty),"cantidad_por_unidad":float(qty/q)}
            if tabla is None:
                importe=qty*tasa
                detalle["traza_decimal"]=[{"tramo":0,"cantidad":str(qty),"tasa":str(tasa),"importe":str(importe)}]
            else:
                partes=desglosar_tramos(qty,tabla,consumido=consumido[k])
                importe=sum((v*t for _,v,t in partes),Decimal(0))
                detalle["tramos_aplicados"]=[{"tramo":n,"cantidad":float(v),"tasa":float(t),
                                              "importe":float(v*t)} for n,v,t in partes]
                detalle["traza_decimal"]=[{"tramo":n,"cantidad":str(v),"tasa":str(t),"importe":str(v*t)} for n,v,t in partes]
                detalle["criterio_asignacion_tramos"]="ID_LINEA_ASCENDENTE_TOTAL_CONSOLIDADO"
            consumido[k]+=qty
            raw+=importe
            if tipo=="ACTIVIDAD":
                horas[codigo]+=qty
                if codigo in deps:
                    detalle["dependencia_tecnica"]=deps[codigo][2]
            detalle.update(importe_sin_redondear=float(importe),importe_decimal=str(importe),periodo=scope["periodo"],
                           empresa=scope["empresa"],moneda=scope["moneda"],
                           version_fuente=scope["version"],modelo_origen=origen)
            det.append(detalle)
        bases[lid]=_cent(raw)
        traza[lid]={"id_linea":lid,"codigo":cod,"cantidad":float(q),"unidad":fila["unidad"],
                     "base_sin_cargos_cent":bases[lid],"insumos":det,"origen_cantidad":origen}
        if detalle_dbd is not None:
            traza[lid]["explosion_dbd"]=detalle_dbd
    conciliar_centimos(bases,traza,pools)
    for pool in pools:
        for lid in pool["lineas"]:
            traza[lid]["pool_conjunto"]=pool["id"]
    return bases,{k:float(v) for k,v in horas.items()},traza,pools

def resolver(libro, resultado, pedido, version_inicial):
    """Misma frontera del modo base, sin fallback a costos históricos."""
    out = c.no_futuro(resultado, pedido)
    out.update(costo_standalone_bruto=None)
    try:
        scope = alcance(libro, resultado, pedido)
        out["periodo_objetivo"] = scope["periodo"]
        c.exigir(version_inicial is not None and scope["version"] == version_inicial,
                 "Fuente REAL no sellada o cambió durante la cotización.")
        registros, registro_pin = c.registro_local()
        entry = registros.get(pedido[c.CAMPO])
        c.exigir(isinstance(entry, dict) and set(entry) ==
                 {"pin", "expediente", "solicitud_sha256", "unidades", "ejecuciones", "plan", CAMPO_FUTURO},
                 "No hay expediente físico futuro fijado.")
        c.exigir(entry["solicitud_sha256"] == digest(pedido), "Solicitud no coincide con expediente futuro.")
        bases, horas, traza, pools = valorar(libro, resultado, pedido, entry[CAMPO_FUTURO], scope)
        record = entry["expediente"]
        c.exigir(entry[CAMPO_FUTURO]["revision"] == record["revision"],
                 "Revisión de tasas futuras y expediente no concilia.")
        c.exigir(entry["unidades"] == {i: t["unidad"] for i, t in traza.items()},
                 "Unidades de las cantidades y de los cargos no concilian.")
        z = cotizar_standalone({"expediente": pedido[c.CAMPO], **scope}, principal=c.PRINCIPAL,
                               now=datetime.now(timezone.utc),
                               provider=lambda key: record if key == pedido[c.CAMPO] else None,
                               policy=lambda principal, key: entry["pin"] if
                               principal == c.PRINCIPAL and key == pedido[c.CAMPO] else None)
        quotes = record["desglose"]["cotizaciones"]
        c.exigir({q["id"]: q["base_sin_cargos"] for q in quotes} == bases,
                 "Desglose monetario no concilia cantidades por tasas futuras.")
        c.verificar_ejecuciones(entry, pedido, record)
        from .ingenieria_pedido import comprobar_familias, materiales_de_traza
        gobernanza=comprobar_familias(pedido,entry[CAMPO_FUTURO],traza,record)
        plan = c.escenario_precedencias(entry["plan"], horas, resultado, materiales=materiales_de_traza(traza))
        z["traza"].update(principal=None, autoridad="CONFIG_LOCAL_VERIFICADA_NO_AUTENTICA_ACTOR",
                          registro_sha256=registro_pin, solicitud_sha256=entry["solicitud_sha256"],
                          fuente_futura_sha256=digest(entry[CAMPO_FUTURO]),
                          ejecuciones=entry["ejecuciones"], desglose=record["desglose"],
                          valoracion_fisica=traza, pools_conjuntos=pools, gobernanza_familias=gobernanza)
        from .ingenieria_pedido import economia_futura
        economia=economia_futura(entry["plan"],horas,traza,z,pedido)
        lineas = [{**traza[q["id"]], "tipo": "componente", "importe": q["total"]/100,
                   "fuente": "PRELIMINAR_FUTURA_FISICA"} for q in quotes]
        interfaz_a04 = evidencia_a04(pedido, resultado, scope, traza, quotes)
        from .ingenieria_pedido import universo_nominal_v2
        universo_v2=universo_nominal_v2(pedido,scope,traza,z,entry[CAMPO_FUTURO],pools)
        universo_v2.update(periodo_base=resultado["periodo_actual"],vigencia={"desde":record["desde"],"hasta":record["hasta"]},
                           modelo=entry[CAMPO_FUTURO].get("proyeccion_qt",{}).get("schema","TASAS_FISICAS_DECLARADAS"),
                           registro_sha256=registro_pin,libro_sha256=(resultado.get("sello") or {}).get("huella_libro"))
        out.update(periodo_objetivo=scope["periodo"], costo_standalone_bruto=z["bruto"]/100,
                   costo_pedido=z["neto"]/100, total=z["neto"]/100, lineas=lineas,
                   costo_unitario_pedido=round(z["neto"]/100/float(c.numero(pedido["cantidad"], True)), 6),
                   universo_a04=interfaz_a04, universo_nominal_v2=universo_v2,
                   horas=horas, plazo=plan, cargos_incluidos=z, pools_conjuntos=pools, gobernanza_familias=gobernanza,
                   capacidad=economia or {"escenario":"NO_DISPONIBLE","motivo":"Falta clasificación económica futura acreditada."},
                   avisos=["Tasas y cantidades físicas futuras declaradas por operador local; no constituyen REAL ni autorización."])
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
        motivo = str(exc) if isinstance(exc, Rechazo) else "Registro futuro, identidad o formato no admisible."
        out["cargos_incluidos"].update(motivo=motivo, eliminado=None)
        out["avisos"].append(motivo)
    return out

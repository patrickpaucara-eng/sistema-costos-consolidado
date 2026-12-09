"""DT17.4: ley conjunta OT consultiva, reutiliza DT11.4/DT12.8. Sin autoridad comercial."""
from copy import deepcopy
from hashlib import sha256
import json
import math
import re

EPS = 1e-9


def nonnegative(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def no(motivo):
    return {"estado": "NO_ESTIMABLE", "motivo": motivo, "cobertura_empirica": None}


def summarize_joint(expected, rows, dependency, source, fixed=0):
    """Fail closed on malformed or overflowing inputs."""
    try:
        return _summarize_joint(expected, rows, dependency, source, fixed)
    except (TypeError, ValueError, AttributeError, OverflowError, KeyError):
        return no("estructura o magnitud inválida")


def _summarize_joint(expected, rows, dependency, source, fixed=0):
    """expected: {unique_line_id: quantity_unit}; rows: [(mass,{id:(Q,T,unit)})].
    T is PEN per declared quantity unit. Inputs already resolved for shared loads,
    scope, dates and feasible trajectories by the caller. Fixed is not in rows.
    dependency: DETERMINISTA, SUPUESTO_EXPLICITO, LEY_CONJUNTA_DOCUMENTADA.
    No category here grants calibration or authority for a firm quotation.
    """
    if dependency not in ("DETERMINISTA", "SUPUESTO_EXPLICITO", "LEY_CONJUNTA_DOCUMENTADA") or not isinstance(source, str) or not source.strip():
        return no("dependencia/procedencia no identificada")
    if not isinstance(expected, dict) or not expected or not rows or not nonnegative(fixed):
        return no("universo, trayectorias o fijo inválidos")
    if any(not isinstance(k, str) or not k or not isinstance(u, str) or not u for k,u in expected.items()):
        return no("identidad/unidad inválida")
    totals, vectors = [], []
    for p, lines in rows:
        if not nonnegative(p) or set(lines) != set(expected):
            return no("masa o líneas faltantes/sobrantes")
        cost = fixed
        for k, (q,t,u) in lines.items():
            if u != expected[k] or not nonnegative(q) or not nonnegative(t):
                return no("unidad incompatible o cantidad/tasa inválida")
            cost += q*t
        if not nonnegative(cost):
            return no("costo no finito")
        if p:
            totals.append((cost,p))
            vectors.append(lines)
    if not totals or abs(math.fsum(p for _,p in totals)-1) > EPS:
        return no("masa no unitaria")
    if dependency == "DETERMINISTA" and any(v != vectors[0] for v in vectors):
        return no("trayectorias variables declaradas deterministas")
    totals.sort()
    mass = math.fsum(p for _,p in totals)
    mean = math.fsum(c*p/mass for c,p in totals)
    var = math.fsum(p/mass*(c-mean)**2 for c,p in totals)
    if not math.isfinite(mean) or not math.isfinite(var):
        return no("momentos no finitos")
    def quantile(prob):
        acc = 0.0
        for c,p in totals:
            acc += p/mass
            if acc + 1e-12 >= prob:
                return c
        return totals[-1][0]
    lo,mid,hi = (quantile(x) for x in (.1,.5,.9))
    return dict(estado="ESCENARIO_CONJUNTO", dependencia=dependency, fuente=source,
                media=mean,varianza=var,sd=math.sqrt(var),p10=lo,p50=mid,p90=hi,
                cobertura_ley=math.fsum(p/mass for c,p in totals if lo<=c<=hi),
                cobertura_empirica=None, autorizacion_precio_firme=False)

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def fingerprint(quote):
    return sha256(json.dumps(quote, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def month(s):
    require(isinstance(s, str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s), "periodo inválido")
    return int(s[:4])*12 + int(s[5:])

def amount(x):
    require(nonnegative(x), "cantidad/tasa/importe ausente o inválido")
    return float(x)

def close(a,b):
    return abs(a-b) <= 0.010000001

def universe(quote, context):
    """Derive complete, unique nominal trace; unsupported decompositions abstain."""
    require(isinstance(context,dict), "contexto ausente")
    for key in ("empresa","solicitud","producto","regimen","version_publicacion"):
        require(isinstance(context.get(key),str) and context[key].strip(), "falta "+key)
    require(context.get("moneda")=="PEN", "moneda no compatible")
    base=month(context.get("periodo_base"))
    periods=context.get("periodos_objetivo")
    require(isinstance(periods,list) and periods and len(periods)<=24, "horizonte ausente")
    numbers=[month(x) for x in periods]
    require(numbers==list(range(numbers[0],numbers[0]+len(numbers))) and numbers[0]>=base, "horizonte incompatible")
    require(quote.get("producto") in (None,context["producto"]), "producto incompatible")
    require(not any(x.get("tipo")=="componente" for x in quote.get("lineas",[])), "BOM sin descomposición de costo completo")
    tr=quote.get("traza_costo") or quote
    require(tr.get("periodo_base",quote.get("periodo_base"))==context["periodo_base"], "base distinta")
    if quote.get("fecha_requerida"):
        require(quote["fecha_requerida"][:7] in periods, "fecha de pedido incompatible")
    lines=tr.get("lineas_base") or tr.get("lineas") or quote.get("lineas_base")
    require(isinstance(lines,list) and lines, "traza nominal incompleta")
    bycode={}
    for row in lines:
        c,t,u=row["codigo"],row["tipo"],row["unidad"]
        require(isinstance(c,str) and c and t in ("actividad","material") and
                isinstance(u,str) and u.strip() and "%" not in u, "tipo/unidad no resueltos")
        require(c not in bycode,"código ambiguo/duplicado")
        q,r=amount(row["cantidad"]),amount(row["tasa"])
        require(close(q*r,amount(row["importe"])), "importe base no conciliado")
        bycode[c]=(t,u,q,r)
    nominal={}
    def insert(c,q,r,first,last):
        t,u,_,_=bycode[c]
        key=json.dumps([t,c,first,last],ensure_ascii=False,separators=(",",":"))
        require(key not in nominal,"línea nominal duplicada")
        nominal[key]={"codigo":c,"tipo":t,"unidad":u,"cantidad":amount(q),"tasa":amount(r),
                      "desde":first,"hasta":last}
    intervals=tr.get("intervalos") or quote.get("intervalos") or []
    if intervals:
        objective=quote.get("periodo_objetivo")
        require((objective==periods[0] and len(periods)==1 and numbers[0]>base) if objective else numbers[0]==base+1,
                "calendario de proyección incompatible")
        next_i=1; accumulated={c:0.0 for c in bycode}
        for row in intervals:
            a,b,m=row["desde_mes"],row["hasta_mes"],row["mes_medio"]
            require(all(type(x) is int for x in (a,b,m)) and a==next_i and a<=m<=b<=len(periods),"intervalos no contiguos")
            trace=row["traza"]; codes=[x["codigo"] for x in trace]
            require(len(codes)==len(set(codes)) and set(codes)==set(bycode),"traza intervalo incompleta/duplicada")
            subtotal=0.0
            for x in trace:
                c=x["codigo"]; q=amount(x["cantidad_intervalo"]); r=amount(x["tasa"])
                require(math.isclose(amount(x["cantidad_total"]),bycode[c][2],rel_tol=1e-9,abs_tol=1e-9),"cantidad total distinta")
                require(close(q*r,amount(x["importe_sin_redondear"])),"importe intervalo distinto")
                accumulated[c]+=q;subtotal+=q*r
                insert(c,q,r,periods[a-1],periods[b-1])
            require(close(subtotal,amount(row["costo"])),"subtotal intervalo distinto")
            next_i=b+1
        require(next_i==len(periods)+1 and all(math.isclose(accumulated[c],bycode[c][2],rel_tol=1e-9,abs_tol=1e-9) for c in bycode),"cantidad/horizonte no conservados")
    else:
        require(len(periods)==1,"sin traza de múltiples periodos")
        for c,(_,_,q,r) in bycode.items(): insert(c,q,r,periods[0],periods[0])
    abc=math.fsum(x["cantidad"]*x["tasa"] for x in nominal.values())
    if "costo_abc" in quote: require(close(abc,amount(quote["costo_abc"])),"ABC incompleto")
    fixed=0.0
    lote=quote.get("costo_lote")
    if lote is not None:
        require(close(abc,amount(lote["costo_variable"])),"variable de lote distinto")
        extras=lote["conceptos_adicionales"]
        require(all(x.get("tipo")=="importe" for x in extras),"adicional porcentual o incierto no modelado")
        added=math.fsum(amount(x["importe"]) for x in extras)
        require(close(added,amount(lote["costo_adicionales"])),"adicionales no conciliados")
        fixed=amount(lote["costo_preparacion"])+added
        require(close(abc+fixed,amount(lote["costo_pedido"])),"lote no conciliado")
    total_keys=[k for k in ("total","costo_esperado","costo_pedido") if k in quote]
    require(total_keys and all(close(abc+fixed,amount(quote[k])) for k in total_keys),"costo total no conciliado")
    return nominal,fixed

def attach(quote, context, law):
    """Only trusted server-side context/law; never body, label, or user boolean as authorization."""
    out=deepcopy(quote)
    try:
        from . import riesgo_mixto_qt as mixto
        if quote.get("universo_nominal_v2") is not None:
            from . import riesgo_mixto_qt_v2 as v2
            require(not isinstance(law,dict) or "descomposicion_fisica" not in law,"V2 usa exclusivamente el universo nativo")
            nominal,fixed=v2.universe(quote,context)
        elif mixto.es_mixto(quote) and isinstance(law,dict) and "descomposicion_fisica" in law:
            nominal,fixed=mixto.universe(quote,context,law["descomposicion_fisica"])
        else:
            nominal,fixed=universe(quote,context)
            require(not isinstance(law,dict) or "descomposicion_fisica" not in law,"Descomposición mixta ajena")
        require(isinstance(law,dict) and law.get("contexto")==context and
                law.get("huella_cotizacion")==fingerprint(quote),"ley no vinculada a cotización/contexto")
        src=law["fuente"]
        for k in ("referencia","version"):
            require(isinstance(src.get(k),str) and src[k].strip(),"procedencia incompleta")
        require(month(src["hasta_observado"])<=month(context["periodo_base"]),"fuga temporal")
        require(month(src["vigente_desde"])<=month(context["periodos_objetivo"][0]) and
                month(src["vigente_hasta"])>=month(context["periodos_objetivo"][-1]),"ley fuera de vigencia")
        require(fixed==0 or law.get("fijo_constante") is True,"fijo sin supuesto explícito")
        expected={k:x["unidad"] for k,x in nominal.items()}
        rows=[]
        for scenario in law["trayectorias"]:
            detail={}
            for x in scenario["lineas"]:
                k=x["id"]
                require(k in expected and k not in detail,"trayectoria con línea desconocida/duplicada")
                require(x.get("moneda")=="PEN","moneda de tasa incompatible")
                detail[k]=(x["cantidad"],x["tasa"],x["unidad"])
            rows.append((scenario["masa"],detail))
        risk=summarize_joint(expected,rows,law["dependencia"],src["referencia"],fixed)
        risk.update(contexto=deepcopy(context),fuente_detalle=deepcopy(src),huella_cotizacion=law["huella_cotizacion"],
                    universo=nominal,fijo_pen=fixed,numero_trayectorias=len(rows),
                    interpretacion="Ley de escenario, no intervalo validado ni cobertura empírica; costos sin redondeo por trayectoria.")
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError) as exc:
        risk={"estado":"NO_ESTIMABLE","motivo":str(exc),"cobertura_empirica":None}
    risk["autorizacion_precio_firme"]=False
    out["escenario_conjunto_ot"]=risk
    out.setdefault("intervalo_costo_ot",{"estado":"NO_ESTIMABLE","motivo":"No hay intervalo completo validado."})
    reason="Escenario conjunto diagnóstico; no acredita intervalo P05–P95 ni precio firme."
    if risk["estado"]=="NO_ESTIMABLE": reason+=" "+risk.get("motivo","")
    out.update(estado="PRELIMINAR",cotizacion_firme=False,
               abstencion_riesgo=out.get("abstencion_riesgo") or reason)
    out.pop("autorizacion_cotizacion",None)
    # Mirror abstener_riesgo's commercial veto; nominal costs and sensitivity remain intact.
    for key in ("decision","recomendacion","recomendacion_precio"):
        if key in out: out[key]=out["abstencion_riesgo"]
    if "precio_sugerido" in out:
        out.update(precio_sugerido=None,brecha_mercado=None)
    if isinstance(out.get("capacidad"),dict):
        out["capacidad"].update(escenario="NO_DISPONIBLE",precio_minimo=None,margen_sacrificado=None)
        out["capacidad"]["faltantes"]=list(out["capacidad"].get("faltantes") or [])+[out["abstencion_riesgo"]]
    out["avisos"]=list(out.get("avisos") or [])+[reason]
    return out

# Fuente local consultiva: el servidor controla ruta y pin; nunca el body HTTP.
from datetime import datetime, timezone
from pathlib import Path

MAX_SOURCE_BYTES = 8 * 1024 * 1024
SCHEMA = "REYNA_RIESGO_OT_LOCAL_v1"
SERVER_FIELDS = frozenset({
    "solicitud", "producto", "regimen", "version_publicacion", "cutoff",
    "publicacion", "fuente", "sha256_fuente"
})

def _unique_object(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "clave JSON duplicada")
        out[key] = value
    return out

def _parse(raw):
    def invalid(value):
        raise ValueError("constante JSON no finita")
    return json.loads(raw, object_pairs_hook=_unique_object, parse_constant=invalid)

def _read_bounded(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_SOURCE_BYTES + 1)
    require(len(raw) <= MAX_SOURCE_BYTES, "fuente local excede límite de bytes")
    return raw

def _instant(value):
    require(isinstance(value, str), "timestamp ausente")
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(instant.tzinfo is not None, "timestamp sin zona")
    return instant.astimezone(timezone.utc)

def _pin(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
            "pin SHA256 ausente/inválido")
    return value

def _periods(base, months, target):
    start = month(base)
    if target is not None:
        require(months == 1 and 1 <= month(target) - start <= 24,
                "período objetivo incompatible")
        return [target]
    require(type(months) is int and 1 <= months <= 24, "horizonte incompatible")
    # month() uses year*12+month, so convert with offset 1.
    return [f"{(n-1)//12:04d}-{(n-1)%12+1:02d}" for n in range(start+1, start+months+1)]

def _binding(libro, resultado, publicacion, cutoff):
    # Binding is recomputed, not accepted as a caller assertion.
    raw = Path(publicacion).read_bytes()
    require(fingerprint(_parse(raw)) == fingerprint(resultado),
            "publicación no corresponde al resultado consumido")
    return {"book_sha256": sha256(Path(libro).read_bytes()).hexdigest(),
            "publication_sha256": sha256(raw).hexdigest(), "cutoff": cutoff}

def _source(config, quote, context, binding, now):
    pin = _pin(config["sha256_fuente"])
    require(config["fuente"] is not None, "fuente local no disponible")
    raw = _read_bounded(config["fuente"])
    require(sha256(raw).hexdigest() == pin, "pin de fuente local no coincide")
    envelope = _parse(raw)
    require(isinstance(envelope, dict) and set(envelope) == {
        "schema", "purpose", "binding", "observed_at", "available_at",
        "issued_at", "expires_at", "law"
    }, "sobre local inválido")
    require(envelope["schema"] == SCHEMA and envelope["purpose"] == "ESCENARIO_CONSULTIVO",
            "schema o finalidad de fuente incompatible")
    require(envelope["binding"] == binding, "huella libro/publicación/corte incompatible")
    observed, available, issued, expires = (
        _instant(envelope[x]) for x in ("observed_at","available_at","issued_at","expires_at")
    )
    cutoff = _instant(binding["cutoff"])
    require(observed <= available <= cutoff <= now and available <= issued <= now < expires,
            "evidencia no disponible al corte, emisión futura o caducidad")
    law = envelope["law"]
    require(isinstance(law, dict) and law.get("contexto") == context and
            law.get("huella_cotizacion") == fingerprint(quote),
            "ley no vinculada a la cotización y al contexto")
    require(law["fuente"]["hasta_observado"] == observed.strftime("%Y-%m"),
            "corte observado no coincide")
    require(law["dependencia"] in ("DETERMINISTA", "SUPUESTO_EXPLICITO", "LEY_CONJUNTA_DOCUMENTADA"),
            "dependencia no identificada")
    rows = law["trayectorias"]
    require(isinstance(rows,list) and 1 <= len(rows) <= 10000, "trayectorias fuera de límite")
    require(all(isinstance(s,dict) and isinstance(s.get("lineas"),list)
                and len(s["lineas"]) <= 500 for s in rows), "líneas fuera de límite")
    return law, pin

def presentar(quote, context, law, *, reason=None, source_pin=None):
    """Explicitly consultative mode: preserves nominal, never confers authority."""
    out = attach(quote, context, law)
    risk = out["escenario_conjunto_ot"]
    if reason is not None:
        risk["motivo"] = reason
    risk["integridad_fuente"] = ("PIN_VERIFICADO" if source_pin else "NO_VERIFICADA")
    risk["sha256_fuente"] = source_pin
    risk["autoridad_comercial"] = False
    risk["cobertura_empirica"] = None
    risk["metodo"] = "LEY_FINITA_ENUMERADA" if risk["estado"] == "ESCENARIO_CONJUNTO" else "NO_ESTIMABLE"
    risk["semilla"] = None  # no random draws; full enumeration of the finite joint law
    risk["interpretacion"] = (
        "Cuantiles de la ley de escenario conjunta, no percentiles calibrados de la OT."
        if risk["estado"] == "ESCENARIO_CONJUNTO" else
        "No se publican cuantiles sin evidencia conjunta completa y vinculada."
    )
    out["intervalo_costo_ot"] = {
        "estado": "NO_ESTIMABLE",
        "motivo": "No hay validación temporal independiente de cobertura de OT."
    }
    for name in ("rango_95", "rango_p05_p95"):
        if name in out:
            out[name] = None
    if quote.get("universo_nominal_v2") is not None:
        out["autorizable"]=False
        if isinstance(quote.get("capacidad"),dict):
            out["economia_nominal_consultiva"]={**deepcopy(quote["capacidad"]),"autorizable":False}
    out["estado"], out["cotizacion_firme"] = "PRELIMINAR", False
    out.pop("autorizacion_cotizacion", None)
    out["presentacion_riesgo_ot"] = {
        "estado": risk["estado"], "nominal": next(
            (out[x] for x in ("costo_pedido","total","costo_esperado") if x in out), None),
        "moneda": "PEN", "sensibilidad": out.get("escenario_sensibilidad"),
        "cuantiles_escenario": ({x: risk[x] for x in ("p10","p50","p90")}
                               if risk["estado"] == "ESCENARIO_CONJUNTO" else None),
        "intervalo_validado": None, "cobertura_empirica": None,
        "motivo": risk.get("motivo"), "lectura": risk["interpretacion"],
        "autorizable": False,
    }
    return out

def aplicar_desde_servidor(quote, libro, empresa, resultado, meses, periodo_objetivo,
                           config, *, now=None):
    """Called from native consumer only with explicit server-owned config.
    Never route a HTTP body to config; do not issue signatures or persist data.
    """
    context, law, pin, reason = {}, None, None, None
    try:
        require(isinstance(config, dict) and set(config) == SERVER_FIELDS,
                "configuración de servidor incompleta o ajena")
        require(resultado.get("sintesis") == "REAL" and resultado.get("moneda") == "PEN"
                and resultado["empresa"]["codigo"] == empresa, "resultado incompatible")
        base = resultado["periodo_actual"]
        require(quote.get("periodo_base") == base, "base de cotización incompatible")
        context = {key: config[key] for key in ("solicitud","producto","regimen","version_publicacion")}
        from . import riesgo_mixto_qt as mixto
        mixed=mixto.es_mixto(quote)
        periods=[base] if mixed and meses==0 and periodo_objetivo is None else _periods(base,meses,periodo_objetivo)
        context.update(empresa=empresa, moneda="PEN", periodo_base=base,periodos_objetivo=periods)
        future_v2=quote.get("universo_nominal_v2") is not None
        if future_v2:
            from . import riesgo_mixto_qt_v2 as v2
            v2.universe(quote,context)
        elif mixed:
            mixto.fuente_nativa(quote,context)
        else:
            universe(quote,context)
        binding = _binding(libro, resultado, config["publicacion"], config["cutoff"])
        if future_v2:
            require(quote["universo_nominal_v2"]["libro_sha256"]==binding["book_sha256"],"Libro futuro distinto de publicación")
        now = now if now is not None else datetime.now(timezone.utc)
        require(isinstance(now,datetime) and now.tzinfo is not None, "reloj sin zona")
        law, pin = _source(config, quote, context, binding, now)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError) as exc:
        # No raw file paths, secrets or external data in the client response.
        reason = ("No se pudo leer la fuente o publicación local" if isinstance(exc,OSError)
                  else "Estructura de fuente o contexto incompatible" if isinstance(exc,(KeyError,TypeError,AttributeError))
                  else str(exc))
    return presentar(quote, context, law, reason=reason, source_pin=pin)

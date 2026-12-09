"""A04: recepción aditiva del universo físico futuro A03 V2.
No cambia contrato mixto V1, no inventa ley ni autoridad comercial.
Las transferencias se mantienen separadas, el redondeo nominal no altera Q/T.
"""
from decimal import Decimal, InvalidOperation
from .frontera_cargos import digest
from .ingenieria_pedido import universo_nominal_v2
from .riesgo_mixto_qt import require, centint, cents, txt
from .riesgo_ot_local import month
import re

SCHEMA="REYNA_A03_UNIVERSO_NOMINAL_v2"

def pin(x):
    require(isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x) is not None,"Huella de universo ausente o inválida")
    return x

def dec(x):
    require(isinstance(x,str) and 0<len(x)<=120,"Decimal físico requerido")
    try: d=Decimal(x)
    except InvalidOperation: raise ValueError("Decimal físico inválido") from None
    require(d.is_finite() and 0<=d<=Decimal("1e18"),"Magnitud física fuera de límite")
    return d

def universe(q,ctx):
    u=q.get("universo_nominal_v2")
    require(isinstance(u,dict) and u.get("schema")==SCHEMA and u.get("estado")=="NOMINAL_FUTURO_CONCILIADO","Universo futuro nativo incompleto")
    target=u["periodo"];base=ctx["periodo_base"]
    require(ctx["moneda"]==u["moneda"]=="PEN" and 1<=month(target)-month(base)<=24 and ctx["periodos_objetivo"]==[target],"Período futuro incompatible")
    require(q["periodo_base"]==u["periodo_base"]==base and q["periodo_objetivo"]==target,"Corte u objetivo distinto")
    require(q["producto"]==u["producto"]==ctx["producto"] and u["empresa"]==ctx["empresa"],"Empresa/producto ajeno")
    require(q["estado"]=="PRELIMINAR" and q["cotizacion_firme"] is False and q["autorizable"] is False and u["autorizable"] is False,"Universo no consultivo")
    z=q["cargos_incluidos"];tr=z["traza"];d=tr["desglose"];scope=tr["alcance"]
    require(z["estado"]=="PRELIMINAR_FUENTE_COTEJADA" and z["autorizable"] is False and tr["autoridad"]=="CONFIG_LOCAL_VERIFICADA_NO_AUTENTICA_ACTOR","Falta conciliación local nativa")
    require(scope=={k:u[k] for k in ("empresa","periodo","moneda","version","ot")} and all(d[k]==scope[k] for k in scope),"Alcance físico/monetario ajeno")
    pin(u["libro_sha256"]);pin(u["fuente_sha256"]);pin(u["registro_sha256"])
    require(u["fuente_sha256"]==tr["fuente_futura_sha256"] and u["registro_sha256"]==tr["registro_sha256"],"Fuente física no concilia registro")
    require(d["modo"]=="DESGLOSE_STANDALONE" and d.get("adicionales",[])==[],"Modo de costos incompatible")
    quotes=d["cotizaciones"];trace=tr["valoracion_fisica"];pools=tr["pools_conjuntos"]
    require(isinstance(quotes,list) and len(quotes)==len(trace)>0 and len(trace)<=500,"Componentes incompletos")
    by={}
    for c in quotes:
        lid=txt(c["id"])
        require(lid not in by and lid in trace and c["desglose_completo"] is True and all(c[k]==scope[k] for k in scope),"Componente incompatible")
        require(centint(c["base_sin_cargos"])==centint(trace[lid]["base_sin_cargos_cent"]) and centint(c["total"])==c["base_sin_cargos"]+sum(centint(a["importe"]) for a in c["cargos"]),"Componente no concilia")
        by[lid]=c
    require(len(q["lineas"])==len(by) and {l["id_linea"] for l in q["lineas"]}==set(by) and all(l["tipo"]=="componente" and cents(l["importe"])==by[l["id_linea"]]["total"] for l in q["lineas"]),"Líneas nativas ajenas")
    # Recompute physical rows, grouped occurrence and largest-remainder amounts
    # from the native trace, not from amounts or client-provided evidence.
    recomputed=universo_nominal_v2({"producto":u["producto"]},scope,trace,z,{},pools)
    for k,v in recomputed.items():
        if k!="fuente_sha256":require(u[k]==v,"Universo no corresponde a traza nativa: "+k)
    require(sum(c["base_sin_cargos"] for c in quotes)==centint(u["base_cent"]) and sum(c["total"] for c in quotes)==centint(u["bruto_cent"]),"Suma de componentes no concilia")
    require(all(centint(u[k])==centint(z[v]) for k,v in (("base_cent","base"),("cargos_unicos_cent","cargos_unicos"),("neto_cent","neto"),("bruto_cent","bruto"),("eliminado_cent","eliminado"))),"Totales del universo incompatibles")
    require(u["neto_cent"]==u["base_cent"]+u["cargos_unicos_cent"]==u["bruto_cent"]-u["eliminado_cent"] and cents(q["costo_pedido"])==cents(q["total"])==u["neto_cent"] and cents(q["costo_standalone_bruto"])==u["bruto_cent"],"Conservación económica fallida")
    require(isinstance(u["filas"],list) and 0<len(u["filas"])<=500,"Universo fuera de límite")
    nominal={};attrs={lid:0 for lid in by}
    for row in u["filas"]:
        key=pin(row["id_ocurrencia"])
        require(key not in nominal and row["periodo"]==target and row["tipo"] in ("MATERIAL","ACTIVIDAD","TRANSFERENCIA"),"Ocurrencia física duplicada o tipo ajeno")
        code,unit=txt(row["codigo"]),txt(row["unidad"])
        require("%" not in unit and unit.lower() not in ("pen","soles","s/","importe"),"Unidad no física")
        qty,rate,raw=map(dec,(row["cantidad_decimal"],row["tasa_decimal"],row["importe_decimal"]))
        require(abs(qty*rate-raw)<=Decimal("1e-15")*max(Decimal(1),raw),"Q×T no conserva importe decimal")
        require(row["regimen"] in ("ESCENARIO_REFERENCIAL","INGENIERIA_DECLARADA") and bool(txt(row["fuente_tasa"])),"Procedencia de escenario ausente")
        aq=Decimal(0);ac=0
        for at in row["atribuciones"]:
            lid=at["id_linea"];require(lid in attrs,"Atribución a componente ajeno")
            aq+=dec(at["cantidad_decimal"]);v=centint(at["importe_cent"]);ac+=v;attrs[lid]+=v
            txt(at["fuente_cantidad"])
        require(aq==qty and ac==centint(row["importe_cent"]),"Atribuciones físicas/monetarias no conservadas")
        nominal[key]={"codigo":code,"tipo":row["tipo"],"unidad":unit,"cantidad":float(qty),"tasa":float(rate),"desde":target,"hasta":target,
                      "cantidad_decimal":row["cantidad_decimal"],"tasa_decimal":row["tasa_decimal"],"importe_decimal":row["importe_decimal"],
                      "importe_cent":row["importe_cent"],"pool":row["pool"],"fuente":row["fuente_tasa"],"atribuciones":row["atribuciones"]}
    require(attrs=={k:c["base_sin_cargos"] for k,c in by.items()},"Atribuciones no conservan costo por componente")
    seen=set(nominal);fixed=0
    for g in u["cargos_unicos"]:
        k=txt(g["id_ocurrencia"]);require(k not in seen and g["periodo"]==target and g["cantidad_decimal"]=="1" and centint(g["tasa_cent"])==centint(g["importe_cent"]),"Cargo fijo duplicado o incompatible")
        seen.add(k);fixed+=g["importe_cent"]
    require(fixed==u["cargos_unicos_cent"] and sum(r["importe_cent"] for r in nominal.values())==u["base_cent"],"Cargos/filas no conservados")
    return nominal,fixed/100

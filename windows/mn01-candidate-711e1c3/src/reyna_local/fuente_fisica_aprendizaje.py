"""A05 physical source v1, on existing DBD entities, never a new fact store.

The standard is net material per good equivalent unit. Scrap is percent
of net material, matching CMP_MERMA's multiplier (1 + pct/100).
For process WIP require resource-specific measured opening/closing equivalent
units in MEDIDA, bounded by the sealed native P1 physical flow. No monetary
allocation, no default zero waste, no reconstruction of historical availability.
"""
from math import isclose
from datetime import date
from .experiencias_aprendizaje import cantidad
from .procesos import flujo_fisico

PREFIX = "FISICO-V1:"
CRIT_INI = "A05_EQ_INI:"
CRIT_FIN = "A05_EQ_FIN:"

def _n(x, label):
    n = cantidad(x)
    if n is None:
        raise ValueError("Medición física ausente: " + label)
    return n

def _one(rows, label):
    if len(rows) != 1:
        raise ValueError("Medición física ausente o ambigua: " + label)
    return rows[0]

def _eq(tables, emp, mes, orden, rec, prefix, limite):
    code = prefix + rec
    c = _one([r for r in tables["CRITERIO"] if r.get("CRI_COD")==code
              and r.get("CRI_EMP")==emp], code)
    if (c.get("CRI_UNI")!="u_eq" or c.get("CRI_ACTIVO")!="S" or
        not c.get("CRI_RESP") or not c.get("CRI_EVID")):
        raise ValueError("Criterio físico sin unidad, responsable o evidencia: "+code)
    r = _one([r for r in tables["MEDIDA"] if r.get("MED_EMP")==emp
              and r.get("MED_PER")==mes and r.get("MED_CRIT")==code
              and r.get("MED_NIVEL")=="OBJ" and str(r.get("MED_DEST"))==orden], code)
    q = _n(r.get("MED_CAN"),code)
    if q>limite+1e-8:
        raise ValueError("Unidades equivalentes exceden flujo P1: "+code)
    return q

def _fecha_mes(v, mes):
    s=str(v)
    if len(s)==8 and s.isdigit():
        s=f"{s[:4]}-{s[4:6]}-{s[6:]}"
    try:
        d=date.fromisoformat(s[:10])
    except (ValueError,TypeError):
        raise ValueError("Fecha física de desecho inválida") from None
    if d.isoformat()[:7]!=mes:
        raise ValueError("Desecho fuera del periodo")

def medir(t, r, identidad, mes, cmp):
    emp, prod, rec = (identidad[k] for k in ("empresa","objeto","recurso"))
    if not any(identidad["regimen"].startswith(PREFIX+k+":") and identidad["regimen"].split(":",2)[2].strip() for k in ("TERMINAL","PROCESO")):
        raise ValueError("Régimen físico versionado requerido")
    if identidad["magnitud"] not in ("consumo","merma"):
        raise ValueError("Magnitud física desconocida")
    orders=[o for o in r.get("objetos",[]) if str(o.get("producto"))==prod]
    if not orders or len({str(o["codigo"]) for o in orders})!=len(orders):
        raise ValueError("Órdenes físicas no identificadas")
    detail=[]; gross=net=waste=equiv=0.0
    for o in orders:
        code=str(o["codigo"])
        obj=_one([x for x in t["OBJETO"] if str(x.get("OBJ_NUM"))==code and x.get("OBJ_EMP")==emp],code)
        es_proceso=str(obj.get("OBJ_TIPO") or "").upper()=="PROCESO"
        if identidad["regimen"].split(":")[1]!=("PROCESO" if es_proceso else "TERMINAL"):
            raise ValueError("Régimen físico no coincide con flujo de producción")
        if str(obj.get("OBJ_PRO"))!=prod:
            raise ValueError("Orden de otro producto")
        # A rejected unit may carry this material; reject rather than double count
        # it with an aggregate scrap observation.
        if any(str(x.get("RCZ_OBJ"))==code and x.get("RCZ_EMP")==emp and x.get("RCZ_PER")==mes
               and _n(x.get("RCZ_CAN"),"rechazo")>0 for x in t["RECHAZO"]):
            raise ValueError("Rechazo de producto sin desagregación física")
        ev=[x for x in t["EVENTO"] if x.get("EVE_EMP")==emp and x.get("EVE_PER")==mes
            and str(x.get("EVE_OBJ"))==code and x.get("EVE_TRX")=="T15"]
        ids={str(x["EVE_NUM"]) for x in ev}
        if len(ids)!=len(ev): raise ValueError("Evento físico duplicado")
        lines=[x for x in t["LINEA"] if str(x.get("LIN_EVE")) in ids and str(x.get("LIN_REC"))==rec]
        if not lines or len({(str(x["LIN_EVE"]),str(x["LIN_NUM"])) for x in lines})!=len(lines):
            raise ValueError("Líneas de consumo ausentes o duplicadas")
        g=sum(_n(x.get("LIN_CAN"),"consumo T15") for x in lines)
        v=_one([x for x in r.get("variaciones",[]) if str(x.get("orden"))==code and str(x.get("material"))==rec],"variación REAL")
        if not isclose(g,_n(v.get("q_real"),"q_real"),rel_tol=1e-8,abs_tol=5.1e-5):
            raise ValueError("Consumo T15 no concilia publicación REAL")
        ds=[x for x in t["DESECHO"] if x.get("DSC_EMP")==emp and x.get("DSC_PER")==mes
            and str(x.get("DSC_OBJ"))==code and str(x.get("DSC_REC"))==rec]
        if not ds or any(x.get("DSC_NUM") in (None,"") for x in ds) or len({str(x["DSC_NUM"]) for x in ds})!=len(ds):
            raise ValueError("Merma física no medida (incluido cero explícito) o duplicada")
        scrap=recuperado=0.0
        for d in ds:
            _fecha_mes(d.get("DSC_FEC"),mes)
            gen=_n(d.get("DSC_CAN_GEN"),"desecho generado")
            recup=_n(d.get("DSC_CAN_REC"),"desecho recuperado")
            if recup>gen:
                raise ValueError("Recuperación superior a desecho generado")
            scrap+=gen;recuperado+=recup
        if scrap>g or g-scrap<=0:
            raise ValueError("Desecho no concilia consumo bruto")
        ini=fin=0.0
        if str(obj.get("OBJ_TIPO") or "").upper()=="PROCESO":
            pr=_one([x for x in r.get("procesos",[]) if str(x.get("orden"))==code],"P1 REAL")
            u=flujo_fisico({k:pr["unidades"][k] for k in ("inicial","iniciadas","recibidas","anadidas","terminadas","final","perdida_normal","perdida_anormal")})
            if not isclose(u["iniciadas"],_n(obj.get("OBJ_CAN"),"iniciadas"),abs_tol=1e-8):
                raise ValueError("P1 no concilia OBJETO")
            # Measurement is per resource, NOT aggregate MD progress.
            ini=_eq(t,emp,mes,code,rec,CRIT_INI,u["inicial"])
            fin=_eq(t,emp,mes,code,rec,CRIT_FIN,u["final"])
            q=u["terminadas"]+fin-ini
            if u["perdida_normal"]+u["perdida_anormal"]>0 and scrap<=0:
                raise ValueError("Pérdida de unidades P1 sin merma física medida")
        else:
            if obj.get("OBJ_EST")!="T":
                raise ValueError("Orden no terminal sin flujo P1")
            q=_n(obj.get("OBJ_CAN"),"producción buena")
            if not isclose(q,_n(o.get("cantidad"),"cantidad REAL"),abs_tol=1e-8):
                raise ValueError("Producción no conciliada")
        if q<=0:
            raise ValueError("Sin producción equivalente neta positiva")
        net+=g-scrap;gross+=g;waste+=scrap;equiv+=q
        detail.append(dict(orden=code,bruto=g,neto=g-scrap,merma=scrap,recuperado=recuperado,
                           equivalentes=q,wip_ini_equiv=ini,wip_fin_equiv=fin,
                           eventos=sorted(ids),desechos=[str(d["DSC_NUM"]) for d in ds]))
    nominal=_n(cmp.get("CMP_CAN_EST" if identidad["magnitud"]=="consumo" else "CMP_MERMA"),"nominal")
    valor=net/equiv if identidad["magnitud"]=="consumo" else 100*waste/net
    return dict(nominal=nominal,valor=valor,detalle=detail,bruto=gross,neto=net,merma=waste,
                equivalentes=equiv,metodo_fisico="NETO_POR_U_EQ; MERMA_PCT_NETO")

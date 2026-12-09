"""N5-L06: frontera focal de política y procedencia, sin motor ni API nuevos.
Reutiliza PRE04, FIN01 y A06.3 exactos. Solo declaraciones sintéticas/consultivas.
"""
from copy import deepcopy
from datetime import date
from hashlib import sha256
from json import dumps
from math import expm1, log1p, isfinite
from .fin02_cppc_focal import evaluar_cppc, need, finite, text, period_end
from reyna_local.cartera import evaluar, _leer_proyectos, _numero
from reyna_local.decision_escenarios_a06 import decidir

SCHEMA = "REYNA_N5_L06_v1"
FCL = "FCL_EMPRESA_DESPUES_IR_SIN_FINANCIACION"
FCP = "FLUJO_PATRIMONIO_DESPUES_IR_CON_FINANCIACION"
CAMPOS = {"schema","identidad","datos","politica","fuentes"}
DATOS = {"presupuesto","horas_disponibles","periodicidad","moneda","proyectos_csv"}
POLITICA = {"modo","base_flujo","tipo_flujo","fecha_fuente","fuente","tasa_nominal_ef_anual",
            "patrimonio","deuda","ke_nominal_ef_anual","kd_despues_ir_nominal_ef_anual",
            "inflacion_ef_anual","fuente_inflacion","fecha_inflacion"}
FUENTE = {"identidad","fuente","fecha","version","tipo_flujo","base_flujo","periodicidad",
          "horizonte_periodos","capex","capital_trabajo","ir","deuda","terminal","origen"}

def huella(x):
    return sha256(dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,
                        separators=(",",":")).encode()).hexdigest()

def fecha_valida(f, corte):
    need(text(f) and date.fromisoformat(f).isoformat()==f and date.fromisoformat(f)<=period_end(corte),
         "Fecha de fuente inválida o posterior al corte")

def validar(doc):
    need(isinstance(doc,dict) and set(doc)==CAMPOS and doc["schema"]==SCHEMA,"Contrato L06 inválido")
    i,d,p,fs=(doc[k] for k in ("identidad","datos","politica","fuentes"))
    need(isinstance(i,dict) and set(i)=={"empresa","corte","moneda","sintesis","ambito"} and
         all(text(v) for v in i.values()) and i["ambito"]=="MN01" and i["sintesis"]=="REAL","Identidad fuente REAL MN01 explícita requerida")
    period_end(i["corte"])
    need(isinstance(d,dict) and set(d)==DATOS and d["moneda"]==i["moneda"] and
         d["periodicidad"] in ("MES","ANIO"),"Moneda, periodicidad o datos incompatibles")
    need(isinstance(p,dict) and set(p)==POLITICA and text(p["fuente"]),"Política incompleta")
    fecha_valida(p["fecha_fuente"],i["corte"])
    need(p["tipo_flujo"] in (FCL,FCP) and p["base_flujo"] in ("NOMINAL","REAL"),"Base financiera incompatible")
    if p["base_flujo"]=="REAL":
        need(finite(p["inflacion_ef_anual"],"inflación")>-1 and text(p["fuente_inflacion"]),"Inflación requerida")
        fecha_valida(p["fecha_inflacion"],i["corte"])
    else:
        need(all(p[k] is None for k in ("inflacion_ef_anual","fuente_inflacion","fecha_inflacion")),
             "No reajustar flujos nominales")
    projects=_leer_proyectos(d["proyectos_csv"])
    need(isinstance(fs,dict) and set(fs)=={q["id"] for q in projects},"Fuente por proyecto requerida")
    for q in projects:
        f=fs[q["id"]]
        need(isinstance(f,dict) and set(f)==FUENTE and f["identidad"]==i and
             f["fuente"]==q["fuente"] and text(f["version"]),"Fuente/identidad de flujo incompatible")
        fecha_valida(f["fecha"],i["corte"])
        need(f["origen"]=="FLUJOS_INCREMENTALES_EXPLICITOS_NO_AUTENTICADOS",
             "No convertir ABC, margen, AC02, PLAN o PRES en caja")
        need(f["tipo_flujo"]==p["tipo_flujo"] and f["base_flujo"]==p["base_flujo"] and
             f["periodicidad"]==d["periodicidad"] and type(f["horizonte_periodos"]) is int and
             f["horizonte_periodos"]==len(q["flujos_incrementales"]),"Horizonte/base de flujos incompatible")
        need(f["ir"]=="DESPUES_IR_DECLARADO" and f["deuda"]==
             ("EXCLUIDA" if p["tipo_flujo"]==FCL else "INCLUIDA_NETA_DECLARADA"),"IR/deuda incompatibles")
        for k in ("capex","capital_trabajo","terminal"):
            need(f[k] in ("INCLUIDO_EN_FLUJO_DECLARADO","NO_APLICA_DECLARADO"),k+" sin tratamiento explícito")
    return i,d,p,projects

def evaluar_l06(doc, codigos_abc=None):
    i,d,p,projects=validar(doc)
    if p["modo"]=="CPPC":
        need(p["tipo_flujo"]==FCL and p["tasa_nominal_ef_anual"] is None,
             "CPPC solo FCL y sin tasa manual simultánea")
        pol={k:p[k] for k in ("fecha_fuente","fuente","patrimonio","deuda","ke_nominal_ef_anual",
               "kd_despues_ir_nominal_ef_anual","base_flujo","tipo_flujo","inflacion_ef_anual","fuente_inflacion")}
        pol.update({k:i[k] for k in ("empresa","corte","moneda")})
        out=evaluar_cppc(d,pol,codigos_abc)
    else:
        need(p["modo"]==("KE_DECLARADO" if p["tipo_flujo"]==FCP else "TASA_DECLARADA"),
             "Flujo patrimonial exige Ke; no CPPC")
        need(all(p[k] is None for k in ("patrimonio","deuda","ke_nominal_ef_anual","kd_despues_ir_nominal_ef_anual")),
             "No combinar tasa declarada con estructura CPPC")
        nominal=finite(p["tasa_nominal_ef_anual"],"tasa nominal efectiva anual")
        need(nominal>=0,"Tasa nominal fuera del dominio FIN01")
        annual=nominal if p["base_flujo"]=="NOMINAL" else (1+nominal)/(1+p["inflacion_ef_anual"])-1
        need(isfinite(annual) and annual>=0,"Tasa real negativa/no finita fuera del dominio FIN01")
        rate=expm1(log1p(annual)/12) if d["periodicidad"]=="MES" else annual
        out=evaluar(deepcopy(d)|{"tasa_por_periodo_pct":rate*100},codigos_abc)
        out["base_descuento"]=p["modo"]+"_NO_AUTENTICADO"
        out["politica_descuento"]={"cppc_nominal_ef_anual":None,"tasa_anual_base_flujo":annual,
                                 "tasa_ef_por_periodo":rate,"tasa_nominal_ef_anual":nominal}
    return out|{"schema":SCHEMA,"identidad":deepcopy(i),"documento_sha256":huella(doc),
                "fuentes_flujo":deepcopy(doc["fuentes"]),"politica_entrada":deepcopy(p),
                "presupuesto_base":"CAPITAL_EMPRESARIAL" if p["tipo_flujo"]==FCL else "CAPITAL_PATRIMONIAL",
                "autoridad":"NO_AUTENTICADA","autorizable":False}

def sensibilidad_tasa(doc, politicas, codigos_abc=None):
    """Reevaluaciones FIN01 con idénticos flujos; no probabilidades ni ranking nuevo."""
    base=evaluar_l06(doc,codigos_abc)
    need(isinstance(politicas,dict) and politicas and "BASE" not in politicas and
         all(text(k) for k in politicas),"Sensibilidades identificadas requeridas")
    sal={"BASE":base}
    for nombre,p in politicas.items():
        need(isinstance(p,dict) and set(p)==POLITICA and all(p[k]==doc["politica"][k] for k in
             ("modo","tipo_flujo","base_flujo","inflacion_ef_anual","fuente_inflacion","fecha_inflacion")),
             "Sensibilidad de tasa no comparable")
        sal[nombre]=evaluar_l06(deepcopy(doc)|{"politica":deepcopy(p)},codigos_abc)
    return {"evaluaciones":sal,"misma_seleccion":all(x["mejor"]["proyectos"]==base["mejor"]["proyectos"] for x in sal.values()),
            "probabilidades":None,"autorizable":False}

def decision_escenarios(base, estres, codigos_abc=None):
    """Composición con A06.3 sin modificar su criterio ni equiparar margen a caja."""
    out={}
    for nombre,doc in (("BASE",base),("ESTRES",estres)):
        i,d,p,proyectos=validar(doc)
        need(i==base["identidad"] and p==base["politica"],"Escenarios de flujo no comparables")
        r=evaluar_l06(doc,codigos_abc)
        ident={"empresa":i["empresa"],"moneda":i["moneda"],"periodo":i["corte"],"ambito":i["ambito"]}
        for q in proyectos:
            q.update(tasa=r["tasa_por_periodo"],moneda=d["moneda"],periodicidad=d["periodicidad"])
        out[nombre]=dict(identidad=ident,fuente=huella(doc),base_flujos="INCREMENTAL_DESPUES_IR",
                         presupuesto=_numero(d["presupuesto"],"presupuesto",0),
                         horas=_numero(d["horas_disponibles"],"horas",0),proyectos=proyectos)
    # La decisión nativa conserva abstención por cambio de selección, VAN no positivo,
    # exclusiones o incompatibilidad. No se trata de autorización de inversión.
    return decidir(out,ident)|{"identidad_l06":deepcopy(base["identidad"]),
                              "documentos_sha256":{k:v["fuente"] for k,v in out.items()}}

"""A06.3: recomendación conservadora sobre escenarios, sin autorización real."""
from copy import deepcopy
from analitica.valor_economico import cartera
from math import isfinite

def decidir(escenarios, identidad, *, obligatorios=("BASE","ESTRES")):
    """Cada escenario declara sus propios flujos, restricciones y fuente.
    No inferir probabilidades ni calcular un VAN esperado sin distribución.
    Usa el optimizador nativo de carteras; solo recomienda si el mismo
    conjunto es óptimo y positivo en TODOS los escenarios obligatorios.
    """
    def abst(motivo, resultados=None):
        return dict(estado="ABSTENCION",motivo=motivo,resultados=resultados or {},
                    seleccion=None,autorizable=False)
    if set(identidad)!={"empresa","moneda","periodo","ambito"} or not all(isinstance(v,str) and v.strip() for v in identidad.values()):
        raise ValueError("identidad incompleta")
    if not isinstance(obligatorios,(tuple,list)) or len(obligatorios)<2 or len(set(obligatorios))!=len(obligatorios):
        raise ValueError("política requiere escenarios distintos")
    if not isinstance(escenarios,dict) or set(escenarios)!=set(obligatorios):
        return abst("ESCENARIOS_INCOMPLETOS")
    resultados={}; base=None; firma_base=None
    for nombre in obligatorios:
        s=escenarios[nombre]
        if not isinstance(s,dict) or s.get("identidad")!=identidad:
            return abst("IDENTIDAD_INCOMPATIBLE")
        if not isinstance(s.get("fuente"),str) or not s["fuente"].strip():
            return abst("FUENTE_NO_DECLARADA")
        if s.get("base_flujos")!="INCREMENTAL_DESPUES_IR":
            return abst("BASE_FLUJOS_NO_ACREDITADA")
        if any(s.get(k) is None for k in ("presupuesto","horas","proyectos")):
            return abst("DATOS_INSUFICIENTES")
        try:
            proy=deepcopy(s["proyectos"])
            if not isinstance(proy,list) or not proy: return abst("SIN_PROYECTOS")
            if any(p.get("moneda")!=identidad["moneda"] or not p.get("periodicidad") for p in proy):
                return abst("UNIDADES_INCOMPATIBLES")
            # Identidad y términos físicos del proyecto permanecen fijos;
            # solo flujos y disponibilidad del escenario pueden variar.
            firma=sorted((p["id"],p["inversion"],p["horas"],p["tasa"],p["periodicidad"],p["moneda"],
                          len(p["flujos_incrementales"]),tuple(sorted(p.get("excluye",[])))) for p in proy)
            if firma_base is None: firma_base=firma
            elif firma!=firma_base: return abst("PROYECTOS_NO_COMPARABLES")
            res=cartera(proy,s["presupuesto"],s["horas"])
        except (ValueError,KeyError,TypeError,OverflowError) as exc:
            return abst("ESCENARIO_INVALIDO: "+str(exc))
        if res.get("autorizable") is not False:
            return abst("CONTRATO_NATIVO_INCOMPATIBLE")
        mejor=res["mejor"]
        if not isfinite(mejor["van"]):return abst("VAN_NO_FINITO")
        resultados[nombre]=deepcopy(mejor)
        if base is None:base=mejor["proyectos"]
    if not base or any(v["van"]<=0 for v in resultados.values()):
        return abst("SIN_BENEFICIO_ROBUSTO",resultados)
    if any(v["proyectos"]!=base for v in resultados.values()):
        return abst("CONFLICTO_ENTRE_ESCENARIOS",resultados)
    return dict(estado="RECOMENDACION_CONDICIONADA",motivo="OPTIMO_POSITIVO_EN_TODOS",
                seleccion=base,resultados=resultados,
                van_minimo=min(v["van"] for v in resultados.values()),
                autorizable=False)

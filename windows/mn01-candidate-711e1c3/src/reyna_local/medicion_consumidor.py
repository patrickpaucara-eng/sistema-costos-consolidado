"""DT14.2: consumidor consultivo opt-in. No escribe REAL ni cambia K9."""
from datetime import date
from calendar import monthrange
from math import isfinite
from .adoptabilidad_dt import recomendar_medicion
from .medicion_local_dt import _moneda_valida, _unidad_funcional

def _fecha(s):
    return date.fromisoformat(s)

def _fin_mes(s):
    y,m=map(int,s.split("-"))
    return date(y,m,monthrange(y,m)[1])

def _texto(x):
    return isinstance(x,str) and bool(x.strip())

def evaluar(comparacion, resultado, empresa, periodo, actividad, meses_fisicos, contexto):
    def abstener(m):
        return dict(estado="NO_ESTIMABLE",motivo=m,alternativas=[],cambia_el_libro=False,
                    causalidad_acreditada=False)
    if contexto is None:
        return abstener("sin fuente/costo de captura declarado")
    proveedor, autorizar = contexto  # dependencias inyectadas por servidor, no body
    try:
        doc=proveedor(empresa,periodo,actividad)
        if not isinstance(doc,dict) or not autorizar(empresa,periodo,actividad,doc):
            return abstener("fuente/costo sin autoridad acreditada")
        if (doc.get("empresa"),doc.get("periodo"),doc.get("actividad"))!=(empresa,periodo,actividad):
            return abstener("ambito incompatible")
        moneda=resultado.get("moneda")
        if (not _moneda_valida(moneda) or resultado.get("empresa",{}).get("codigo")!=empresa
                or resultado.get("periodo_actual")!=periodo or resultado.get("sintesis")!="REAL"):
            return abstener("moneda funcional o ámbito REAL no acreditado")
        if doc.get("moneda")!=moneda or not _unidad_funcional(doc,moneda):
            return abstener("moneda funcional de medición incompatible")
        if doc.get("objetivo")!="COSTO_INTERNO_EVITABLE_HACER_COMPRAR":
            return abstener("objetivo monetario/contrafactual no acreditado")
        if not all(_texto(doc.get(k)) for k in ("fuente_contrafactual","regimen","politica")):
            return abstener("fuente/regimen/politica ausente")
        rel=[a for a in resultado.get("fundamento",{}).get("actividades",[]) if a.get("codigo")==actividad]
        if len(rel)!=1 or not isinstance(rel[0].get("relevancia"),(int,float)) or not isfinite(rel[0]["relevancia"]) or rel[0]["relevancia"]<=.10 or rel[0].get("relevante") is not True:
            return abstener("relevancia monetaria no acreditada (>10%)")
        train,vd,vh,freeze=map(_fecha,(doc["train_hasta"],doc["valid_desde"],doc["valid_hasta"],doc["congelado_en"]))
        end=_fin_mes(periodo)
        rows=doc["reserva"]
        fechas=[_fecha(f["periodo"]) for f in rows]
        if not fechas or fechas!=sorted(set(fechas)) or not train<vd<=vh<=freeze<fechas[0] or fechas[-1]>end:
            return abstener("cortes/reserva incompatibles")
        if not meses_fisicos or max(_fin_mes(p) for p in meses_fisicos)>freeze:
            return abstener("comparacion fisica posterior a congelacion")
        for f in rows:
            if (not _unidad_funcional(f,moneda) or f.get("regimen",doc["regimen"])!=doc["regimen"]
                    or f.get("empresa",empresa)!=empresa or f.get("actividad",actividad)!=actividad):
                return abstener("unidad/identidad de reserva incompatible")
            if not (_fecha(f["pred_disponible_en"])<=freeze<_fecha(f["periodo"])<=_fecha(f["real_disponible_en"])<=end):
                return abstener("fuga temporal/disponibilidad no acreditada")
            if f.get("estado")!="OBSERVADO" or not _texto(f.get("fuente")):
                return abstener("observacion de reserva ausente")
        cand={c["criterio"]:c for c in comparacion["candidatos"]}
        alt=doc["alternativas"]
        if not isinstance(alt,list) or not alt or len({a["criterio"] for a in alt})!=len(alt):
            return abstener("alternativas ausentes/duplicadas")
        salidas=[]
        for a in alt:
            code=a["criterio"]; c=cand.get(code)
            no=lambda m:dict(criterio=code,estado="NO_ESTIMABLE",motivo=m)
            if (not c or code==comparacion.get("actual") or c.get("recomendable_fisicamente") is not True
                    or c.get("evidencia")!="sustentado" or c.get("nivel_inductor") not in ("duración","intensidad","transacción")
                    or c.get("unidad")!=a.get("unidad_inductor")):
                salidas.append(no("inductor no admisible/compatible")); continue
            if not _unidad_funcional(a,moneda):
                salidas.append(no("unidad monetaria de alternativa incompatible")); continue
            if not _texto(a.get("fuente_costos")) or a.get("fijo") is None or a.get("mensual") is None:
                salidas.append(no("costo de captura no declarado")); continue
            pred=a["predicciones"]
            if len(pred)!=len(rows):
                salidas.append(no("cobertura incompleta")); continue
            rr=[dict(periodo=f["periodo"],real=f["real"],base=f["base"],candidato=p,externo=f["externo"],
                     unidad=moneda,regimen=doc["regimen"],disponible=True,estado=f["estado"],fuente=f["fuente"],
                     politica_congelada=True) for f,p in zip(rows,pred)]
            val=recomendar_medicion(rr,fijo=a["fijo"],mensual=a["mensual"],
                fuente_costos=a["fuente_costos"],fuente_contrafactual=doc["fuente_contrafactual"],
                unidad=moneda,unidad_objetivo=moneda,regimen=doc["regimen"],horizonte=len(rows),
                retencion=a["retencion"],piloto_validado=False)
            salidas.append(dict(criterio=code,unidad_inductor=c["unidad"],r2_ajustado=c["r2_ajustado"],**val))
        pos=[v for v in salidas if v.get("estado")=="PILOTO" and v.get("neto_conservador",0)>0]
        pos.sort(key=lambda v:-v["neto_conservador"])
        empate=len(pos)>1 and pos[0]["neto_conservador"]==pos[1]["neto_conservador"]
        return dict(estado="PILOTO_CONSULTIVO" if pos and not empate else
                    "SIN_PRIORIDAD" if any(v.get("estado")!="NO_ESTIMABLE" for v in salidas) else "NO_ESTIMABLE",
                    prioridad=pos[0]["criterio"] if pos and not empate else None,
                    alternativas=salidas,relevancia=rel[0]["relevancia"],politica=doc["politica"],
                    congelado_en=doc["congelado_en"],fuente_contrafactual=doc["fuente_contrafactual"],
                    cambia_el_libro=False,causalidad_acreditada=False)
    except (KeyError,TypeError,ValueError,AttributeError):
        return abstener("contrato de medicion incompleto/invalido")

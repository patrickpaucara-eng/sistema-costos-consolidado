"""Propuesta DT11.3; servicio consultivo puro, sin persistencia ni autorización."""
from math import isfinite
from datetime import date
from statistics import median
from copy import deepcopy

def num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not isfinite(x) or x < 0:
        raise ValueError("valor no finito/no negativo requerido")
    return x

def fecha(x):
    if not isinstance(x, str) or date.fromisoformat(x).isoformat() != x:
        raise ValueError("fecha ISO requerida")
    return x

def texto(x):
    if not isinstance(x, str) or not x.strip():
        raise ValueError("identidad/fuente requerida")
    return x

def identidad(d):
    return tuple(texto(d[k]) for k in ("empresa","producto","recurso","metrica","unidad","regimen"))

def metricas(real, pred):
    if not real or len(real) != len(pred):
        raise ValueError("pares comparables requeridos")
    e = sum(abs(num(y)-num(p)) for y,p in zip(real,pred))
    den = sum(real)
    return {"mae": e/len(real), "wape": e/den if den else None}

def recomendar_medicion(filas, *, fijo, mensual, fuente_costos, fuente_contrafactual,
                        unidad, unidad_objetivo, regimen, horizonte, retencion,
                        piloto_validado=False):
    """Solo decisión hacer/comprar: precios y costos evitables por decisión, en PEN.
    filas: periodo, real, base, candidato, externo, unidad, regimen, disponible,
    estado, fuente. Costo captura mensual; horizonte debe coincidir con reserva.
    """
    def abstener(m):
        return {"estado":"NO_ESTIMABLE","motivo":m,"causalidad_acreditada":False}
    if not isinstance(horizonte,int) or isinstance(horizonte,bool) or horizonte<=0:
        raise ValueError("horizonte inválido")
    if unidad != unidad_objetivo:
        return abstener("unidad incompatible")
    if not fuente_costos or not fuente_contrafactual or fijo is None or mensual is None or retencion is None:
        return abstener("falta fuente de costo, contrafactual o sensibilidad")
    fijo,mensual,retencion = map(num,(fijo,mensual,retencion))
    if retencion>1:
        raise ValueError("retención debe estar entre 0 y 1")
    if len(filas)!=horizonte:
        return abstener("cobertura incompleta")
    periodos=[fecha(f["periodo"]) for f in filas]
    if periodos!=sorted(set(periodos)):
        return abstener("reserva no cronológica o duplicada")
    if any(f.get("unidad")!=unidad or f.get("regimen")!=regimen or
           f.get("disponible") is not True or f.get("estado")!="OBSERVADO" or
           not f.get("fuente") or f.get("politica_congelada") is not True for f in filas):
        return abstener("identidad, evidencia o disponibilidad ex ante insuficiente")
    if any(f.get(k) is None for f in filas for k in ("real","base","candidato","externo")):
        return abstener("dato ausente")
    y,b,p,x=([num(f[k]) for f in filas] for k in ("real","base","candidato","externo"))
    def perdida(pred):
        return sum((ext if est>ext else real)-min(real,ext)
                   for real,est,ext in zip(y,pred,x))
    lb,lc=perdida(b),perdida(p)
    beneficio=lb-lc
    costo=fijo+horizonte*mensual
    neto=beneficio-costo
    conservador=beneficio*retencion-costo if beneficio>=0 else beneficio-costo
    estado=("NO_RECOMENDAR" if conservador<=0 else
            "PROPUESTA_CONSULTIVA" if piloto_validado is True else "PILOTO")
    return dict(estado=estado, perdida_base=lb, perdida_candidato=lc, beneficio=beneficio,
                costo=costo, neto=neto, neto_conservador=conservador,
                equilibrio_mensual=(beneficio-fijo)/horizonte,
                base=metricas(y,b), candidato=metricas(y,p), n=horizonte,
                causalidad_acreditada=False, fuente_costos=fuente_costos,
                fuente_contrafactual=fuente_contrafactual, unidad=unidad, regimen=regimen)

def evaluar_corte(clave, referencia, train, valid, test, *, congelado_en, minimos,
                  confirmar_referencia=False):
    """Validación de mediana, con mínimos declarados por evaluador; NO altera K9.
    Referencia técnica ya compatible; si cambia régimen, exigir referencia nueva.
    No abrir test si validación no mejora. Cada fila: fecha, identidad, valor,
    estado, fuente, disponible_en. congelado_en posterior a train+valid, anterior a test.
    """
    key=identidad(clave)
    if identidad(referencia["identidad"])!=key or not referencia.get("fuente"):
        return {"estado":"NO_ESTIMABLE","motivo":"referencia de unidad/régimen incompatible"}
    ref=num(referencia["valor"])
    cutoff=fecha(congelado_en)
    def leer(rows,n,antes):
        if len(rows)<n: raise ValueError("observaciones insuficientes")
        dias=[fecha(r["fecha"]) for r in rows]
        if dias!=sorted(set(dias)): raise ValueError("fechas no únicas/ordenadas")
        for r in rows:
            if identidad(r["identidad"])!=key or r.get("estado")!="OBSERVADO" or not r.get("fuente"):
                raise ValueError("identidad/estado/fuente incompatible")
            disp=fecha(r["disponible_en"])
            if disp<r["fecha"] or (antes and disp>cutoff):
                raise ValueError("fuga temporal o fecha de disponibilidad inválida")
        return dias,[num(r["valor"]) for r in rows]
    try:
        if len(minimos)!=3 or any(type(n) is not int or n<1 for n in minimos):
            raise ValueError("mínimos declarados inválidos")
        dt,yt=leer(train,minimos[0],True)
        dv,yv=leer(valid,minimos[1],True)
        if not dt[-1]<dv[0] or dv[-1]>cutoff: raise ValueError("cortes solapados")
        cand=median(yt)
        a,b=metricas(yv,[ref]*len(yv)),metricas(yv,[cand]*len(yv))
        out={"candidato":cand,"valid_ref":a,"valid_candidato":b}
        mejora=b["mae"]<a["mae"]
        confirma=confirmar_referencia is True and cand==ref
        if not mejora and not confirma:
            return dict(out,estado="RECHAZAR",test_abierto=False)
        ds,ys=leer(test,minimos[2],False)
        if ds[0]<=cutoff: raise ValueError("test anterior a congelación")
        c,d=metricas(ys,[ref]*len(ys)),metricas(ys,[cand]*len(ys))
        estado=("PROPUESTA" if mejora and d["mae"]<c["mae"] else
                "CONFIRMAR_REFERENCIA" if confirma and d["mae"]==c["mae"] else "RECHAZAR")
        return dict(out,estado=estado,identidad=deepcopy(clave),test_hasta=max(r["disponible_en"] for r in test),
                    test_abierto=True,test_ref=c,test_candidato=d)
    except (ValueError,KeyError,TypeError) as e:
        return {"estado":"NO_ESTIMABLE","motivo":str(e)}

def activar(historial, propuesta, *, version, vigencia, aprobado_en, actor, autoridad,
            evidencia, revierte=None, antecedente=None):
    """Evento nuevo, no mutación de historial. Autoridad viene de servidor verificado.
    revierte referencia versión compatible; candidato debe igualar valor previo.
    """
    key=identidad(propuesta["identidad"])
    if propuesta.get("estado") not in ("PROPUESTA","CONFIRMAR_REFERENCIA") or autoridad is not True:
        raise ValueError("falta propuesta aprobable o autoridad")
    for v in (version,actor,evidencia): texto(v)
    inicio,aprob=fecha(vigencia),fecha(aprobado_en)
    if inicio<=aprob or inicio[8:]!="01" or aprob<fecha(propuesta["test_hasta"]):
        raise ValueError("vigencia prospectiva mensual requerida")
    if any(e["version"]==version for e in historial):
        raise ValueError("versión duplicada")
    compatibles=[e for e in historial if identidad(e["identidad"])==key]
    if compatibles and inicio<=max(e["vigencia"] for e in compatibles):
        raise ValueError("no sobrescribir vigencia histórica")
    valor=num(propuesta["candidato"])
    if revierte is not None:
        anterior=[e for e in compatibles if e["version"]==revierte]
        if len(anterior)!=1 or anterior[0]["valor"]!=valor:
            raise ValueError("reversa incompatible; requiere nueva validación técnica")
    if antecedente is not None and not any(e["version"]==antecedente for e in historial):
        raise ValueError("antecedente inexistente")
    evento=dict(version=version, identidad=deepcopy(propuesta["identidad"]),
                valor=valor,vigencia=inicio,aprobado_en=aprob,actor=actor,
                evidencia=evidencia,revierte=revierte,antecedente=antecedente)
    return [*deepcopy(historial),evento]

def vigente(historial, clave, periodo):
    per=fecha(periodo)
    candidatos=[e for e in historial if identidad(e["identidad"])==identidad(clave)
                and e["vigencia"]<=per]
    return deepcopy(max(candidatos,key=lambda e:e["vigencia"])) if candidatos else None

def intensidad_h_persona(tramos):
    """Ruta auxiliar de prueba; no cambia MEDIDA. Requiere tramos homogéneos únicos."""
    vistos=set(); total=0; alcance=None
    for r in tramos:
        k=tuple(texto(r[x]) for x in ("empresa","periodo","evento","tramo"))
        if alcance is None: alcance=k[:2]
        if k[:2]!=alcance: raise ValueError("mezcla empresa/periodo")
        if k in vistos or r["unidad_personas"]!="persona" or r["unidad_tiempo"] not in ("h","min"):
            raise ValueError("tramo duplicado o unidad incompatible")
        if r.get("estado")!="OBSERVADO" or not r.get("fuente"):
            raise ValueError("medición no acreditada")
        vistos.add(k)
        total+=num(r["duracion"])*num(r["personas"])/(60 if r["unidad_tiempo"]=="min" else 1)
    if not vistos: raise ValueError("sin observaciones")
    return total

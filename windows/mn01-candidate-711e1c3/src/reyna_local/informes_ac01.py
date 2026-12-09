"""AC01: lectura ejecutiva común. Transcribe el contrato; no estima hechos ni ahorros."""
from math import isfinite

def numero(x):
    return type(x) in (int,float) and isfinite(x)

def importe(x, moneda):
    return f"{moneda} {x:,.2f}" if numero(x) else "No disponible"

def porcentaje(x):
    return f"{100*x:.1f} %" if numero(x) else "No disponible"

def horizonte(r):
    """No suma bandas ni extrapola meses. Los dos tipos se cotejan por periodo."""
    d={}
    for row in r.get("serie",[]):
        t=row.get("tipo")
        if t not in ("PROYECTADO_DET","PROYECTADO_EST"):continue
        p=row.get("periodo")
        if not isinstance(p,str):continue
        f=d.setdefault(p,{"periodo":p})
        if t=="PROYECTADO_DET":
            for k in ("ventas","costo_total","margen"):f[k]=row.get(k)
        else:
            for k in ("p05","p50","p95"):f[k]=row.get(k)
    return [dict(f,estado_banda="Publicada" if all(numero(f.get(k)) for k in ("p05","p50","p95")) else "No estimable / no disponible") for _,f in sorted(d.items())]

def lectura(r, propuestas, hallazgos):
    moneda=r["moneda"]; k=r["kpi"]
    rel=[x for x in r.get("relevancia",[]) if numero(x.get("importe"))]
    mayor=max(rel,key=lambda x:x["importe"],default=None)
    h=horizonte(r); completas=[x for x in h if x["estado_banda"]=="Publicada"]
    negativas=[x["periodo"] for x in completas if x["p05"]<0]
    top=max((p for p in propuestas if numero(p.get("impacto_anual"))),key=lambda p:p["impacto_anual"],default=None)
    controles=r.get("control") or []
    n_ok=sum(c.get("ok") is True for c in controles)
    base="La síntesis "+str(r["sintesis"])+" conserva el alcance del resultado publicado."
    descriptivo="Ventas "+importe(k.get("ventas"),moneda)+"; costo de la síntesis "+importe(k.get("costo_total"),moneda)+"; margen operativo "+importe(k.get("margen_operativo"),moneda)+" ("+porcentaje(k.get("rentabilidad"))+")."
    diagnostico=(f"Mayor elemento por importe: {mayor.get('elemento')} ({importe(mayor['importe'],moneda)}; {porcentaje(mayor.get('porcentaje'))}). " if mayor else "Relevancia no disponible. ")
    diagnostico+=f"{len(hallazgos)} hallazgos publicados. Una contribución contable no confirma una causa física."
    predictivo=f"{len(h)} meses proyectados; {len(completas)} con P05, P50 y P95 publicados."
    if negativas:predictivo+=" P05 negativo en "+", ".join(negativas)+". No es probabilidad de pérdida conjunta."
    prescriptivo=(f"Prioridad por impacto individual publicado: {top.get('codigo')} ({importe(top['impacto_anual'],moneda)} anual); responsable: {top.get('responsable') or 'por validar'}. " if top else "Sin propuesta cuantificada elegible para priorizar. ")
    prescriptivo+="Validar causa, controlabilidad y compatibilidad antes de aprobar; no sumar impactos."
    return [
      ("Descriptivo",descriptivo,"kpi; objetos; estado_resultados","¿Qué ocurrió? Revisar alcance REAL / CONTABLE."),
      ("Diagnóstico",diagnostico,"relevancia; hallazgos","¿Por qué ocurrió? Contrastar hipótesis con datos físicos."),
      ("Predictivo",predictivo,"serie; proyeccion_info; escenarios","¿Qué puede ocurrir? Revisar incertidumbre y datos faltantes."),
      ("Prescriptivo",prescriptivo,"propuestas filtradas; decidir","¿Qué hacer? Validar antes de autorizar."),
      ("Calidad y alcance",f"{n_ok}/{len(controles)} controles con ok=true. "+base,"control; sello","No acredita conformidad NIIF 18 ni aceptación empresarial."),
    ]

HORIZONTE_FIELDS=[("periodo","Periodo"),("ventas","Ventas DET"),("costo_total","Costo DET"),("margen","Margen DET"),("p05","P05 margen"),("p50","P50 margen"),("p95","P95 margen"),("estado_banda","Estado banda")]

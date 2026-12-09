"""A04.2: validacion prequential de trazas Q/T versionadas.
El archivo es aportado y fijado por el operador; el pin no certifica cronologia real.
No reemplaza la retrospectiva nativa DT17.3 ni acredita percentiles de OT completa.
"""
from collections import defaultdict
from datetime import datetime,timezone
from hashlib import sha256
import math,os,re
from pathlib import Path
from . import riesgo_ot_local as R

SCHEMA="REYNA_QT_ARCHIVO_v1"
ENV_ARCHIVO="REYNA_QT_ARCHIVO"
ENV_PIN="REYNA_QT_ARCHIVO_SHA256"
FIELDS=("tipo","codigo","etapa","criterio","unidad","base")
MAG=("cantidad","tasa","importe")
def mes(s):
    R.month(s)
    return int(s[:4])*12+int(s[5:])-1
def inicio(n):
    return datetime(n//12,n%12+1,1,tzinfo=timezone.utc)
def texto(v):
    R.require(isinstance(v,str) and bool(v.strip()),"Identidad Q/T incompleta")
    return v
def filas(t):
    out={}
    for f in t["filas"]:
        if f.get("estado")!="ESCENARIO_REFERENCIAL":continue
        key=tuple(texto(f[k]) for k in FIELDS)
        R.require(key not in out,"Identidad Q/T duplicada")
        values=tuple(R.amount(f[k]) for k in MAG)
        R.require(math.isclose(values[0]*values[1],values[2],rel_tol=1e-8,abs_tol=.01),"Q/T no concilia")
        out[key]=values
    return out
def metric(rows,index):
    n=len(rows)
    if not n:return {"n":0,"mae":None,"wape_pct":None}
    err=math.fsum(abs(x[0]-x[index]) for x in rows)
    den=math.fsum(abs(x[0]) for x in rows)
    return {"n":n,"mae":err/n,"wape_pct":100*err/den if den else None}
def evaluar(doc,empresa,moneda):
    R.require(isinstance(doc,dict) and set(doc)=={"schema","modo","alpha","n_minimo","registros"} and doc["schema"]==SCHEMA,"Archivo Q/T incompatible")
    modo=doc["modo"];alpha=doc["alpha"];minimum=doc["n_minimo"]
    R.require(modo in ("ENSAYO_ABIERTO","LOCAL_DECLARADO") and R.nonnegative(alpha) and 0<alpha<1 and type(minimum) is int and minimum>=6,"Politica de validacion invalida")
    registros=doc["registros"]
    R.require(isinstance(registros,list) and len(registros)<=10000,"Archivo fuera de limite")
    forecasts=[];actuals={};seen=set();omitted=0
    for row in registros:
        R.require(isinstance(row,dict) and set(row)=={"tipo","regimen","disponible","sha256_traza","traza"},"Registro Q/T invalido")
        t=row["traza"]
        R.require(isinstance(t,dict) and t.get("schema")=="REYNA_QT_PROYECCION_v1","Traza nativa Q/T requerida")
        if (t.get("empresa"),t.get("moneda"))!=(empresa,moneda):continue
        R.require(R.fingerprint(t)==R._pin(row["sha256_traza"]),"Traza alterada")
        R._pin(t["version_fuente"])
        period=mes(t["periodo"]);cut=mes(t["corte"]);available=R._instant(row["disponible"])
        regime=texto(row["regimen"]);typ=row["tipo"]
        R.require(typ in ("PRONOSTICO","OBSERVACION"),"Tipo de registro invalido")
        ident=(typ,regime,period,cut)
        R.require(ident not in seen,"Registro ambiguo o duplicado");seen.add(ident)
        data=filas(t)
        if typ=="OBSERVACION":
            R.require(period==cut and available>=inicio(period+1),"Observacion no disponible al cierre")
            actuals[regime,period]=(available,data)
        else:
            R.require(cut<period and inicio(cut)<=available<inicio(period),"Pronostico no emitido antes de su objetivo")
            forecasts.append((available,regime,period,cut,data))
    evaluated=defaultdict(list);calibration=defaultdict(list);intervals=defaultdict(list)
    for issued,regime,period,cut,data in sorted(forecasts,key=lambda x:(x[0],x[2],x[3],x[1])):
        real=actuals.get((regime,period))
        if real is None:
            omitted+=len(data);continue
        observed,actual=real
        for key,values in data.items():
            if key not in actual:omitted+=1;continue
            prior=[(p,arr[key]) for (reg,p),(date,arr) in actuals.items()
                   if reg==regime and p<=cut and date<=issued and key in arr]
            prior.sort()
            if len(prior)<3:omitted+=1;continue
            for i,name in enumerate(MAG):
                group=(regime,period-cut,*key,name)
                actual_value=actual[key][i];pred=values[i]
                evaluated[group].append((actual_value,pred,prior[-1][1][i],math.fsum(x[1][i] for x in prior[-3:])/3))
                # Solo errores de pronosticos previos cuya observacion ya estaba disponible.
                scores=sorted(err for known,err in calibration[group] if known<=issued)
                n=len(scores);rank=math.ceil((n+1)*(1-alpha))
                if n>=minimum and rank<=n:
                    radius=scores[rank-1];lo=max(0,pred-radius);hi=pred+radius
                    intervals[group].append({"periodo":f"{period//12:04d}-{period%12+1:02d}","n_calibracion":n,"inferior":lo,"superior":hi,"observado":actual_value,"cubierto":lo<=actual_value<=hi})
                calibration[group].append((observed,abs(actual_value-pred)))
    result=[]
    for group,rows in sorted(evaluated.items()):
        ints=intervals[group];n=len(ints)
        result.append({"regimen":group[0],"horizonte":group[1],"identidad":list(group[2:-1]),"magnitud":group[-1],
                       "modelos":{name:metric(rows,i) for i,name in enumerate(("sistema","ultimo_valor","promedio_3"),1)},
                       "cobertura_archivada":sum(x["cubierto"] for x in ints)/n if n else None,
                       "n_intervalos":n,"intervalos":ints})
    from .cobertura_qt_10x import enriquecer
    return enriquecer({"estado":"VALIDACION_ARCHIVADA_"+modo if result else "NO_ESTIMABLE","modo":modo,"objetivo_cobertura":1-alpha,
            "resultados":result,"omitidas":omitted,"cobertura_ex_ante_acreditada":False,"autorizable":False,
            "nota":"Intervalos prequential por identidad y horizonte, no por OT total. Fechas declaradas por operador; pin no acredita disponibilidad historica ni cobertura futura. Regimenes separados; no garantia de intercambiabilidad."})
def consumir(projection):
    name,pin=os.environ.get(ENV_ARCHIVO),os.environ.get(ENV_PIN)
    if not name and not pin:return projection
    try:
        path=Path(name or "")
        R.require(path.is_absolute(),"Archivo Q/T no configurado")
        raw=R._read_bounded(path);R.require(sha256(raw).hexdigest()==R._pin(pin),"Pin archivo Q/T distinto")
        first=projection["meses"][0]["qt"]
        report=evaluar(R._parse(raw),first["empresa"],first["moneda"])
        report["archivo_sha256"]=pin
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
        report={"estado":"NO_ESTIMABLE","motivo":"Archivo Q/T no disponible" if isinstance(exc,OSError) else str(exc),"autorizable":False}
    projection.setdefault("validacion_temporal_qt",{})["archivo_versionado"]=report
    return projection

"""A06 integral: escenarios declarados sobre proyección nativa sellada.

No contabiliza hechos, no altera REAL/CONTABLE, no acredita autoridad empresarial.
Plazos: saldos iniciales y fracción a crédito se cobran/pagan al mes siguiente.
IR mensual modelado, sin compensación de pérdidas ni impuesto diferido.
VAN de flujo libre incremental sin financiación, seis meses, sin valor terminal.
"""
from copy import deepcopy
from decimal import Decimal
from . import a06_finanzas as A
from .decision_escenarios_a06 import decidir
from .productor_puente import admisibles

VERSION="REYNA_A06_INTEGRAL_v1"
ESC=("BASE","ESTRES","OPTIMISTA")
CAB={"schema","identidad","fuente","apertura","politica","base","alternativas"}
AP={"caja","cxc","cxp","inventario","activo_neto","deuda","ir_pagar"}
POL={"caja_minima","presupuesto_capex","horas_total","tasa_descuento_mes","ir_tasa"}
BASE={"periodo","unidades","consumo","precio","otros_efectivo","depreciacion",
      "inventario_final","capex","prestamo","amortizacion","interes",
      "otros_ingresos","otros_egresos","ajuste_fiscal","cobro_contado","pago_contado","ir_contado"}
ALT={"periodo","consumo","precio","control","implementacion","depreciacion_extra",
     "inventario_final","capex","prestamo","amortizacion","interes",
     "otros_ingresos","otros_egresos","ajuste_fiscal","cobro_contado","pago_contado","ir_contado",
     "horas","capacidad","calidad","calidad_minima","plazo_conforme"}
def exact(x,fields,label):
    A.exigir(isinstance(x,dict) and set(x)==fields,label+": campos incompletos/adicionales")
def nums(x,skip=(),signed=()):
    return {k:A.num(v,k,negativo=k in signed) for k,v in x.items() if k not in skip}
def cash(x):return A.dinero(x)
def floats(x):
    if isinstance(x,Decimal):return float(x)
    if isinstance(x,dict):return {k:floats(v) for k,v in x.items()}
    if isinstance(x,list):return [floats(v) for v in x]
    return x
def ratios(n,keys):
    A.exigir(all(n[k]<=1 for k in keys),"proporción fuera de [0,1]")
def balance(s):return s["caja"]+s["cxc"]+s["inventario"]+s["activo_neto"]-s["cxp"]-s["deuda"]-s["ir_pagar"]

def mensual(s,ventas,md,otros,depr,n,tasa,periodo,ir_sin_fin_previo=None):
    """Movimiento desde entradas, con conciliación directa/indirecta y patrimonio."""
    ratios(n,("cobro_contado","pago_contado","ir_contado"))
    inv=cash(n["inventario_final"])
    compra=md+inv-s["inventario"]
    A.exigir(compra>=0,"consumo e inventario implican compra negativa")
    capex=cash(n["capex"]);prestamo=cash(n["prestamo"]);amort=cash(n["amortizacion"])
    interes=cash(n["interes"]);oi=cash(n["otros_ingresos"]);oe=cash(n["otros_egresos"])
    activo=s["activo_neto"]+capex-depr
    deuda=s["deuda"]+prestamo-amort
    A.exigir(activo>=0 and deuda>=0,"depreciación o amortización sin saldo suficiente")
    margen=ventas-md-otros-depr
    antes_ir=margen-interes+oi-oe
    impuesto=cash(max(Decimal(0),antes_ir+cash(n["ajuste_fiscal"]))*tasa)
    neto=antes_ir-impuesto
    cobro_mes=cash(ventas*n["cobro_contado"]);cobros=s["cxc"]+cobro_mes
    pago_mes=cash(compra*n["pago_contado"]);pagos=s["cxp"]+pago_mes
    ir_mes=cash(impuesto*n["ir_contado"]);ir_pagado=s["ir_pagar"]+ir_mes
    cxc=ventas-cobro_mes;cxp=compra-pago_mes;ir_pagar=impuesto-ir_mes
    operativo=cobros-pagos-otros-oe+oi-interes-ir_pagado
    flujo=operativo-capex+prestamo-amort
    nuevo=dict(caja=s["caja"]+flujo,cxc=cxc,cxp=cxp,inventario=inv,activo_neto=activo,deuda=deuda,ir_pagar=ir_pagar)
    indirecto=neto+depr-(cxc-s["cxc"])-(inv-s["inventario"])+(cxp-s["cxp"])+(ir_pagar-s["ir_pagar"])-capex+prestamo-amort
    A.exigir(indirecto==flujo and balance(nuevo)-balance(s)==neto,"conciliación caja/patrimonio fallida")
    # Separar la evaluación económica de los desembolsos de deuda y del escudo fiscal.
    # El saldo de IR operativo inicial es común a todas las alternativas y se arrastra mes a mes.
    ir_sin_fin=cash(max(Decimal(0),margen+oi-oe+cash(n["ajuste_fiscal"]))*tasa)
    ir_sin_fin_mes=cash(ir_sin_fin*n["ir_contado"])
    ir_sin_fin_pagado=(s["ir_pagar"] if ir_sin_fin_previo is None else ir_sin_fin_previo)+ir_sin_fin_mes
    ir_sin_fin_saldo=ir_sin_fin-ir_sin_fin_mes
    flujo_libre=cobros-pagos-otros-oe+oi-ir_sin_fin_pagado-capex
    return nuevo,dict(periodo=periodo,ventas=ventas,material_consumido=md,compras=compra,otros_efectivo=otros,
       depreciacion=depr,margen=margen,interes=interes,otros_ingresos=oi,otros_egresos=oe,
       resultado_antes_ir_modelado=antes_ir,ir_modelado=impuesto,resultado_neto_modelado=neto,
       cobros=cobros,pagos_proveedor=pagos,ir_pagado=ir_pagado,flujo_operativo=operativo,
       capex=capex,prestamo=prestamo,amortizacion=amort,flujo=flujo,
       **nuevo,patrimonio_modelado=balance(nuevo),diferencia_directo_indirecto=flujo-indirecto,
       ir_sin_fin_modelado=ir_sin_fin,ir_sin_fin_pagado=ir_sin_fin_pagado,
       ir_sin_fin_pagar=ir_sin_fin_saldo,flujo_libre_sin_financiacion=flujo_libre)

def evaluar(r,empresa_id,doc):
    exact(doc,CAB,"documento integral")
    ident=A.identidad(r,empresa_id)
    A.exigir(doc["schema"]==VERSION and doc["identidad"]==ident,"versión, empresa o base divergente")
    A.exigir(isinstance(doc["fuente"],str) and 0<len(doc["fuente"].strip())<=500,"fuente declarada requerida")
    exact(doc["apertura"],AP,"apertura")
    exact(doc["politica"],POL,"política")
    ap={k:cash(v) for k,v in nums(doc["apertura"]).items()}
    pol=nums(doc["politica"]);ratios(pol,("ir_tasa","tasa_descuento_mes"))
    serie=[x for x in r["serie"] if x["tipo"]=="PROYECTADO_DET"]
    A.exigir(isinstance(doc["base"],list) and len(doc["base"])==6,"base mensual de seis meses requerida")
    s=ap.copy(); bases=[]; normal=[]; ir_sf=ap["ir_pagar"]
    for f,t in zip(doc["base"],serie):
        exact(f,BASE,"base mensual");A.exigir(f["periodo"]==t["periodo"],"horizonte divergente")
        n=nums(f,("periodo",),("ajuste_fiscal",));A.exigir(n["unidades"]>0,"producción positiva requerida")
        ventas=cash(A.num(t["ventas"],"ventas nativas"))
        md=cash(n["unidades"]*n["consumo"]*n["precio"])
        otros=cash(n["otros_efectivo"]);depr=cash(n["depreciacion"])
        A.exigir(md+otros+depr==cash(A.num(t["costo_total"],"costo nativo")) and
            abs(ventas-md-otros-depr-A.num(t["margen"],"margen nativo",negativo=True))<=A.CENT,"descomposición no concilia proyección")
        s,fila=mensual(s,ventas,md,otros,depr,n,pol["ir_tasa"],f["periodo"],ir_sf)
        ir_sf=fila["ir_sin_fin_pagar"]
        bases.append(fila);normal.append(n)
    alternativas=doc["alternativas"]
    A.exigir(isinstance(alternativas,list) and 1<=len(alternativas)<=8,"entre 1 y 8 alternativas")
    elegibles=admisibles(r);ids=[];resultados={};proyectos={n:[] for n in ESC}
    for alt in alternativas:
        exact(alt,{"id","propuesta","fuente","inversion_inicial","escenarios"},"alternativa")
        ident_alt=alt["id"]
        import re
        A.exigir(isinstance(ident_alt,str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,48}",ident_alt)) and ident_alt not in ids,"identificador duplicado/inválido")
        ids.append(ident_alt)
        A.exigir(alt["propuesta"] in elegibles,"propuesta no controlable/admisible")
        A.exigir(isinstance(alt["fuente"],str) and 0<len(alt["fuente"].strip())<=500,"fuente de alternativa")
        inv0=cash(A.num(alt["inversion_inicial"],"inversión inicial"))
        exact(alt["escenarios"],set(ESC),"escenarios")
        res={}
        for esc in ESC:
            filas=alt["escenarios"][esc]
            A.exigir(isinstance(filas,list) and len(filas)==6,"seis meses por escenario")
            s=ap.copy();s["caja"]-=inv0;s["activo_neto"]+=inv0
            motivos=[]; out=[]; deltas=[]; libres=[]; ir_sf=ap["ir_pagar"]; total_h=Decimal(0);total_capex=inv0
            if s["caja"]<pol["caja_minima"]:motivos.append("APERTURA:LIQUIDEZ")
            for f,b,n0 in zip(filas,bases,normal):
                exact(f,ALT,"fila alternativa");A.exigir(f["periodo"]==b["periodo"] and type(f["plazo_conforme"]) is bool,"periodo/plazo inválido")
                n=nums(f,("periodo","plazo_conforme"),("ajuste_fiscal",))
                ratios(n,("calidad","calidad_minima"))
                md=cash(n0["unidades"]*n["consumo"]*n["precio"])
                otros=b["otros_efectivo"]+cash(n["control"])+cash(n["implementacion"])
                depr=b["depreciacion"]+cash(n["depreciacion_extra"])
                s,fila=mensual(s,b["ventas"],md,otros,depr,n,pol["ir_tasa"],f["periodo"],ir_sf)
                ir_sf=fila["ir_sin_fin_pagar"]
                total_h+=n["horas"];total_capex+=fila["capex"]
                if n["horas"]>n["capacidad"]:motivos.append(f["periodo"]+":CAPACIDAD")
                if n["calidad"]<n["calidad_minima"]:motivos.append(f["periodo"]+":CALIDAD")
                if not f["plazo_conforme"]:motivos.append(f["periodo"]+":PLAZO")
                if s["caja"]<pol["caja_minima"]:motivos.append(f["periodo"]+":LIQUIDEZ")
                delta=fila["flujo"]-b["flujo"];deltas.append(delta)
                libre=fila["flujo_libre_sin_financiacion"]-b["flujo_libre_sin_financiacion"];libres.append(libre)
                out.append(dict(fila,delta_margen=fila["margen"]-b["margen"],
                      delta_resultado_neto=fila["resultado_neto_modelado"]-b["resultado_neto_modelado"],delta_flujo=delta,delta_flujo_libre=libre))
            if sum(x["delta_resultado_neto"] for x in out)<=0:motivos.append("HORIZONTE:SIN_MEJORA_RESULTADO")
            if total_h>pol["horas_total"]:motivos.append("HORIZONTE:HORAS")
            if total_capex>pol["presupuesto_capex"]:motivos.append("HORIZONTE:CAPEX")
            A.exigir(out[-1]["caja"]-bases[-1]["caja"]==sum(deltas)-inv0,"caja incremental no concilia")
            res[esc]=dict(filas=out,motivos=motivos,horas=total_h,capex=total_capex,
                delta_margen=sum(x["delta_margen"] for x in out),
                delta_neto=sum(x["delta_resultado_neto"] for x in out),
                delta_caja=sum(deltas)-inv0,delta_flujo_libre=sum(libres)-inv0,flujos_incrementales=libres)
        resultados[ident_alt]=dict(propuesta=alt["propuesta"],fuente=alt["fuente"],inversion_inicial=inv0,escenarios=res)
    # Solamente alternativas factibles en TODOS los escenarios; exclusión mutua evita doble contar ahorros.
    factibles=[k for k,v in resultados.items() if all(not z["motivos"] for z in v["escenarios"].values())]
    iddec=dict(empresa=ident["empresa"],moneda=ident["moneda"],periodo=ident["corte"],ambito=ident["empresa_id"])
    for k in factibles:
        v=resultados[k]; horas=max(z["horas"] for z in v["escenarios"].values())
        for esc in ESC:
            z=v["escenarios"][esc]
            proyectos[esc].append(dict(id=k,inversion=float(v["inversion_inicial"]),flujos_incrementales=floats(z["flujos_incrementales"]),
                horas=float(horas),tasa=float(pol["tasa_descuento_mes"]),periodicidad="MES",moneda=ident["moneda"],
                fuente=v["fuente"],flujos_independientes=True,excluye=[j for j in factibles if j!=k]))
    escenarios={esc:dict(identidad=iddec,fuente=doc["fuente"],base_flujos="INCREMENTAL_DESPUES_IR",
         presupuesto=float(pol["presupuesto_capex"]),horas=float(pol["horas_total"]),proyectos=proyectos[esc]) for esc in ESC}
    decision=decidir(escenarios,iddec,obligatorios=ESC)
    riesgo=[{k:x.get(k) for k in ("periodo","p05","p50","p95")} for x in r["serie"] if x["tipo"]=="PROYECTADO_EST"]
    from .finanzas_informe import publicado
    return floats(dict(schema=VERSION,identidad=ident,documento_sha256=A.huella(doc),
        fuente_declarada=doc["fuente"],naturaleza="ESCENARIO_DECLARADO_NO_REAL",
        autoridad="SOLO_SIMULACION_LOCAL",autorizable=False,estado=decision["estado"],
        base_margen="PROYECCION_NATIVA; RESULTADO E IR MODELADOS SEGUN ALCANCE DECLARADO",
        base=bases,alternativas=resultados,decision=decision,riesgo_nativo=riesgo,
        diagnostico=r.get("hallazgos",[]),finanzas_publicadas=publicado(r),
        nota="Otros ingresos/egresos e interés declarados fuera del margen; depreciación base incluida en costo proyectado. IR mensual simplificado sin pérdidas ni diferidos. Crédito a un mes. VAN de flujo libre incremental sin financiación ni escudo fiscal, después de IR modelado, seis meses, sin valor terminal. No es utilidad neta empresarial ni autoriza ejecución. Bandas nativas no son probabilidades conjuntas de las alternativas."))

def plantilla(r,empresa_id):
    """Solo propone estructura y datos publicados; ningún dato financiero faltante se convierte en cero."""
    iden=A.identidad(r,empresa_id)
    base=[dict({k:None for k in BASE},periodo=x["periodo"]) for x in r["serie"] if x["tipo"]=="PROYECTADO_DET"]
    alt=[dict({k:None for k in ALT},periodo=x["periodo"]) for x in base]
    return dict(schema=VERSION,identidad=iden,fuente="",apertura={k:None for k in AP},
        politica={k:None for k in POL},base=base,alternativas=[dict(id="ALT1",propuesta="",fuente="",inversion_inicial=None,
           escenarios={n:deepcopy(alt) for n in ESC})])

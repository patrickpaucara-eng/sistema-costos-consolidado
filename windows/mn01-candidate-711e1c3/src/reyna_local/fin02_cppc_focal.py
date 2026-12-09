"""Connection proposal FIN02/03: native CPPC -> FIN01 portfolio.
Only declared post-tax unlevered incremental flows. No new financial engine.
No HTTP exposure, source authentication or automatic investment authority.
"""
from datetime import date
from calendar import monthrange
from math import isfinite, log1p, expm1
import re
from copy import deepcopy
from planeamiento.finanzas import cppc
from reyna_local.cartera import evaluar


def need(condition, message):
    if not condition: raise ValueError(message)


def finite(v, label):
    need(type(v) in (int,float) and isfinite(v),label+' explícito y finito requerido')
    return v


def text(v): return isinstance(v,str) and bool(v.strip())


def period_end(p):
    need(isinstance(p,str) and bool(re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',p)),'Corte mensual inválido')
    y,m=map(int,p.split('-'));return date(y,m,monthrange(y,m)[1])


def evaluar_cppc(datos, politica, codigos_abc=None):
    """Derive the discount rate from an explicit, scoped structure and reuse FIN01.
    Weights and effective annual rates are declared. Kd is already after tax:
    no additional shield. Nominal to real conversion is Fisher-consistent.
    """
    fields={'presupuesto','horas_disponibles','periodicidad','moneda','proyectos_csv'}
    required={'empresa','corte','moneda','fecha_fuente','fuente','patrimonio','deuda',
              'ke_nominal_ef_anual','kd_despues_ir_nominal_ef_anual','base_flujo',
              'tipo_flujo','inflacion_ef_anual','fuente_inflacion'}
    need(isinstance(datos,dict) and set(datos)==fields,'Datos de cartera sin tasa manual requeridos')
    need(isinstance(politica,dict) and set(politica)==required,'Estructura de descuento incompleta')
    need(text(politica['empresa']) and text(politica['fuente']),'Identidad/fuente declarada requerida')
    need(isinstance(politica['moneda'],str) and bool(re.fullmatch('[A-Z]{3}',politica['moneda'])) and politica['moneda']==datos['moneda'],'Moneda incompatible')
    f=politica['fecha_fuente'];need(isinstance(f,str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}',f)),'Fecha de fuente requerida')
    need(date.fromisoformat(f)<=period_end(politica['corte']),'Fuente de capital posterior al corte')
    need(politica['tipo_flujo']=='FCL_EMPRESA_DESPUES_IR_SIN_FINANCIACION','CPPC solo para flujo libre empresarial sin financiación')
    e,d,ke,kd=(finite(politica[k],k) for k in ('patrimonio','deuda','ke_nominal_ef_anual','kd_despues_ir_nominal_ef_anual'))
    need(e>=0 and d>=0 and e+d>0 and ke>=0 and kd>=0,'Capital/tasas fuera del dominio declarado')
    nominal=cppc(e,d,ke,kd)
    base=politica['base_flujo'];need(base in ('NOMINAL','REAL'),'Base de flujos explícita requerida')
    inflation=politica['inflacion_ef_anual'];source=politica['fuente_inflacion']
    if base=='REAL':
        f=finite(inflation,'Inflación');need(f>-1 and text(source),'Inflación/fuente inválida')
        annual=(1+nominal)/(1+f)-1
    else:
        need(inflation is None and source is None,'No ajustar inflación otra vez en flujo nominal')
        annual=nominal
    need(isfinite(annual) and annual>=0,'Tasa real negativa/no finita fuera del dominio de cartera FIN01; abstener')
    per=datos['periodicidad'];need(per in ('MES','ANIO'),'Periodicidad inválida')
    rate=expm1(log1p(annual)/12) if per=='MES' else annual
    # Native adapter accepts percentage. No changes to original FIN01 or its ranking.
    result=evaluar(deepcopy(datos)|{'tasa_por_periodo_pct':rate*100},codigos_abc=codigos_abc)
    return result|dict(politica_descuento=dict(empresa=politica['empresa'],corte=politica['corte'],
        moneda=politica['moneda'],fecha_fuente=politica['fecha_fuente'],fuente=politica['fuente'],
        cppc_nominal_ef_anual=nominal,tasa_anual_base_flujo=annual,tasa_ef_por_periodo=rate,
        base_flujo=base,tipo_flujo=politica['tipo_flujo'],inflacion_ef_anual=inflation,
        fuente_inflacion=source,metodo='CPPC_NATIVO_KD_DECLARADO_DESPUES_IR',
        procedencia='ESTRUCTURA_DECLARADA_NO_AUTENTICADA',autorizable=False),
        base_descuento='CPPC_CALCULADO_SOBRE_ESTRUCTURA_DECLARADA_NO_AUTENTICADA',autorizable=False)

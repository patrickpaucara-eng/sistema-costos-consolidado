"""Inspección declarativa T7; no modifica el motor ni certifica el cálculo."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from metodos.reparto_etapas import NIVELES, NO_DESTINO

def _fecha(v):
    if isinstance(v, (date, datetime)):
        return int(v.strftime("%Y%m%d"))
    try:
        n=int(v)
        if isinstance(v,bool) or Decimal(str(v))!=n: return None
        datetime.strptime(str(n),"%Y%m%d")
        return n
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        return None

def _cantidad(v):
    if isinstance(v,bool) or v is None: return None
    try:
        n=Decimal(str(v))
        return n if n.is_finite() and n>=0 else None
    except (ValueError, InvalidOperation):
        return None

def requisitos_modelo(tablas, huella):
    """Guía de declaraciones por empresa/corte; no prueba autoridad ni ejecuta reparto.
    Se reutiliza el vocabulario de niveles del motor ABC. CONSUMO se abstiene de
    inferir base a partir de MEDIDA: requiere valorar los hechos nativos.
    """
    def filas(n): return tablas.get(n,([],[]))[1]
    criterios, reglas_emp, medidas_idx = defaultdict(list), defaultdict(lambda:defaultdict(list)), defaultdict(list)
    for c in filas("CRITERIO"):
        criterios[(c.get("CRI_EMP"),c.get("CRI_COD"))].append(c)
    for r in filas("REGLA_REPARTO"):
        reglas_emp[r.get("RRE_EMP")][(r.get("RRE_ETAPA"),r.get("RRE_ORIGEN"))].append(r)
    for m in filas("MEDIDA"):
        medidas_idx[(m.get("MED_EMP"),str(m.get("MED_PER")),m.get("MED_CRIT"))].append(m)
    salida=[]
    for per in filas("PERIODO"):
        emp, periodo=per.get("PER_EMP"), str(per.get("PER_COD") or "")
        inicio=_fecha(per.get("PER_INI"))
        if not emp or not periodo: continue
        for (et,ori), reglas in sorted(reglas_emp.get(emp,{}).items(),key=lambda x:str(x[0])):
            fechas=[(_fecha(r.get("RRE_DESDE")),r) for r in reglas]
            disponibles=[(f,r) for f,r in fechas if f is not None and inicio is not None and f<=inicio]
            ultima=max((f for f,r in disponibles),default=None)
            vig=[r for f,r in disponibles if f==ultima]
            crit=vig[0].get("RRE_CRIT") if len(vig)==1 else None
            cs=criterios.get((emp,crit),[])
            unidad=str(cs[0].get("CRI_UNI") or "").strip() if len(cs)==1 else "NO_ACREDITADA"
            unidad=unidad or "NO_DECLARADA"
            fuente=str(vig[0].get("RRE_FUENTE") or "").strip() if len(vig)==1 else "NO_ACREDITADA"
            fuente=fuente or "NO_DECLARADA"
            medidas=medidas_idx.get((emp,periodo,crit),[]) if crit is not None else []
            niveles=NIVELES.get(et)
            compatibles=[m for m in medidas if niveles and m.get("MED_NIVEL") in niveles]
            ordinarias=[m for m in medidas if m.get("MED_NIVEL") not in NO_DESTINO]
            otras=[m for m in ordinarias if m.get("MED_NIVEL") not in (niveles or ())]
            vals=[_cantidad(m.get("MED_CAN")) for m in compatibles]
            control=[m for m in medidas if m.get("MED_NIVEL") in NO_DESTINO]
            destinos=", ".join(f"{m.get('MED_NIVEL')}:{m.get('MED_DEST')}={m.get('MED_CAN')}" for m in compatibles)
            if inicio is None or any(f is None for f,r in fechas): estado="FECHA_NO_ACREDITADA"
            elif not vig: estado="SIN_REGLA_AL_CORTE"
            elif len(vig)!=1: estado="REGLA_AMBIGUA"
            elif not crit or len(cs)!=1 or unidad=="NO_DECLARADA": estado="CRITERIO_NO_ACREDITADO"
            elif niveles is None: estado="DECLARACION_SIN_INFERIR_BASE"
            elif crit=="CONSUMO":
                estado=("CONSUMO_REQUIERE_REVISION_CAP_EST" if et=="P1" and control
                        else "CONSUMO_DIRECTO_REQUIERE_HECHOS")
            elif not compatibles: estado="SIN_MEDIDAS_COMPATIBLES"
            elif any(v is None or not m.get("MED_DEST") for v,m in zip(vals,compatibles)): estado="MEDIDA_INCOMPLETA"
            elif any(_cantidad(m.get("MED_CAN")) is None or _cantidad(m.get("MED_CAN"))>0 for m in otras): estado="NIVEL_ORDINARIO_INCOMPATIBLE"
            elif any(v>0 and str(m.get("MED_DEST"))==str(ori) for m,v in zip(compatibles,vals)): estado="AUTORREPARTO_DECLARADO"
            elif not sum(vals): estado="CERO_DECLARADO_NO_AUDITADO"
            elif et=="P4A" and len({m.get("MED_NIVEL") for m,v in zip(compatibles,vals) if v>0})>1: estado="NIVELES_MEZCLADOS"
            elif fuente=="NO_DECLARADA": estado="FUENTE_NO_DECLARADA"
            else: estado="BASE_DECLARADA_NO_AUDITADA"
            salida.append(dict(periodo=periodo,decision="CONFIGURAR",
                dato=f"Modelo {et}: {ori} → {crit or 'sin criterio confirmado'}",
                unidad=unidad,estado=estado,filas=len(compatibles),
                filas_completas=sum(v is not None and bool(m.get("MED_DEST")) for v,m in zip(vals,compatibles)),
                ceros_declarados=sum(v==0 for v in vals if v is not None),
                procedencia=f"Libro SHA-256 {huella}; empresa {emp}; regla desde {ultima}; fuente {fuente}; destinos: {destinos or 'sin declaración compatible'}; CAP/EST: {len(control)}; otros niveles: {len(otras)}",
                impacto="Inspección de parámetros, no autoriza cálculo ni imputa datos. CAP/EST no se usan como base ordinaria; CONSUMO requiere hechos."))
    return salida

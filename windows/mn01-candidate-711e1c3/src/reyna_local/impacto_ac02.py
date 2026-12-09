"""AC02: impacto incremental de seis meses sobre proyección MN01 publicada.
No recostea, no altera sellos, no suma oportunidades anuales, no autoriza.
Los planes son ensayos declarados, no evidencia empresarial.
"""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json

CENT = Decimal("0.01")
N = 6

def huella(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def exigir(ok, msg):
    if not ok:
        raise ValueError(msg)

def num(v, minimo=None, maximo=None):
    exigir(type(v) in (int, float), "Número explícito requerido")
    d = Decimal(str(v))
    exigir(d.is_finite() and abs(d) <= Decimal("1000000000000"), "Número fuera de dominio")
    exigir((minimo is None or d >= minimo) and (maximo is None or d <= maximo), "Número fuera de rango")
    return d

def money(v):
    return v.quantize(CENT, rounding=ROUND_HALF_UP)

def texto(v):
    exigir(isinstance(v, str) and bool(v.strip()), "Texto/evidencia requerida")
    return v

def vector(v, maximo=None):
    exigir(isinstance(v, list) and len(v) == N, "Seis valores mensuales requeridos")
    return [num(x, 0, maximo) for x in v]

def vector_monetario(v):
    out = vector(v)
    exigir(all(x == money(x) for x in out), "Importes de bolsa/costo a centavos")
    return out

def meses(corte):
    from datetime import date
    d = date.fromisoformat(corte + "-01")
    return [f"{(d.year*12+d.month-1+i)//12:04d}-{(d.year*12+d.month-1+i)%12+1:02d}" for i in range(1, N+1)]

def identidad(r):
    return dict(empresa=r["empresa"]["codigo"], corte=r["periodo_actual"],
                moneda=r["moneda"], sintesis=r["sintesis"], huella=huella(r))

def evaluar(r, plan, admisibles):
    """Admisibles proviene del filtro nativo de propuestas; plan separado del resultado.
    Cada bolsa es un conjunto DISJUNTO de costo elegible (declaración del ensayo).
    El ahorro se reconoce sobre la bolsa, jamás sobre horas o impacto anual.
    """
    ident = identidad(r)
    exigir(plan["identidad"] == ident, "Identidad/huella de base incompatible")
    exigir(plan["naturaleza"] == "SINTETICO" and plan["autorizable"] is False, "Solo ensayo no autorizable")
    exigir(plan["bolsas_disjuntas"] is True, "Independencia de bolsas no declarada")
    fuente = texto(plan["fuente"])
    periodos = meses(ident["corte"])
    base = [s for s in r["serie"] if s["tipo"] == "PROYECTADO_DET"]
    exigir([s["periodo"] for s in base] == periodos, "Proyección nativa incompleta o desordenada")
    ventas = [num(s["ventas"], 0) for s in base]
    costos = [num(s["costo_total"], 0) for s in base]
    margen = [num(s["margen"]) for s in base]
    exigir(all(x == money(x) for x in ventas+costos+margen), "Precisión monetaria de base")
    exigir(all(abs(v-c-m) <= CENT for v,c,m in zip(ventas,costos,margen)), "Base no conciliada")
    cv = r.get("costeo_variable")
    exigir(isinstance(cv, dict) and isinstance(cv.get("no_controlables"), list), "Controlabilidad no informada")
    codigos = [p["codigo"] for p in r["propuestas"]]
    exigir(len(codigos) == len(set(codigos)), "Códigos nativos ambiguos")
    elegibles = set(admisibles)
    exigir(elegibles <= set(codigos), "Filtro nativo incompatible")
    items = plan["alternativas"]
    exigir(isinstance(items, list) and 0 < len(items) <= 100, "Alternativas requeridas")
    ids = [texto(p["id"]) for p in items]
    exigir(len(ids) == len(set(ids)), "Alternativa duplicada")
    seleccion = plan["seleccion"]
    exigir(isinstance(seleccion, list) and len(seleccion)==len(set(seleccion)) and set(seleccion)<=set(ids),
           "Selección inválida")
    datos = {}
    for p in items:
        k = p["id"]
        exigir(p["propuesta"] in elegibles, "Propuesta no admisible: "+str(p["propuesta"]))
        exigir(p["controlable"] is True and p["calidad_plazo_conforme"] is True,
               "Falta condición de controlabilidad/calidad/plazo")
        for campo in ("bolsa","fuente","responsable","indicador","meta","accion"):
            texto(p[campo])
        exigir(type(p["inicio"]) is int and 1<=p["inicio"]<=N, "Inicio inválido")
        exigir(type(p["medicion"]) is int and p["inicio"]<=p["medicion"]<=N, "Medición inválida")
        for campo in ("excluye","depende"):
            v = p[campo]
            exigir(isinstance(v,list) and len(v)==len(set(v)) and set(v)<=set(ids)-{k},
                   "Relación de compatibilidad inválida")
        datos[k] = dict(p=p, bolsa=vector_monetario(p["costo_elegible"]), tasa=num(p["reduccion"],0,1),
                        impl=vector_monetario(p["implementacion"]), recurrente=vector_monetario(p["recurrente"]),
                        horas=vector(p["horas"]))
    elegidos = [datos[k] for k in seleccion]
    pools = [x["p"]["bolsa"] for x in elegidos]
    props = [x["p"]["propuesta"] for x in elegidos]
    exigir(len(pools)==len(set(pools)) and len(props)==len(set(props)), "Solapamiento de bolsa o propuesta")
    for x in elegidos:
        p=x["p"]
        exigir(not set(seleccion).intersection(p["excluye"]), "Alternativas incompatibles")
        exigir(set(p["depende"])<=set(seleccion), "Dependencia no satisfecha")
    presupuesto = vector(plan["presupuesto_mensual"])
    horas = vector(plan["horas_disponibles"])
    exigir(all(sum(x["bolsa"][i] for x in elegidos)<=costos[i] for i in range(N)), "Bolsas exceden costo nativo")
    exigir(all(sum(x["horas"][i] for x in elegidos)<=horas[i] for i in range(N)), "Capacidad excedida")
    escenarios = plan["escenarios"]
    exigir(isinstance(escenarios,dict) and set(escenarios)=={"ESTRES","OBJETIVO"}, "Escenarios explícitos requeridos")
    salidas = {}; detalle = []
    for nombre, esc in sorted(escenarios.items()):
        texto(esc["fuente"])
        exigir(set(esc["logro"])==set(ids), "Logro incompleto")
        logro = {k:vector(v,1) for k,v in esc["logro"].items()}
        factor = vector(esc["factor_costos"])
        filas = []
        for i, periodo in enumerate(periodos):
            bruto=impl=recur=Decimal(0)
            for x in elegidos:
                p=x["p"]; k=p["id"]; l=logro[k][i]
                exigir(i+1>=p["inicio"] or l==0, "Ahorro anterior al inicio")
                a=money(x["bolsa"][i]*x["tasa"]*l)
                b=money(x["impl"][i]*factor[i])
                c=money(x["recurrente"][i]*factor[i])
                bruto+=a; impl+=b; recur+=c
                detalle.append(dict(escenario=nombre, periodo=periodo, alternativa=k,
                                    propuesta=p["propuesta"], bolsa=p["bolsa"], costo_elegible=float(x["bolsa"][i]),
                                    logro=float(l), horas=float(x["horas"][i]), ahorro_bruto=float(a),
                                    implementacion=float(b), recurrente=float(c), delta=float(a-b-c)))
            exigir(impl+recur<=presupuesto[i], "Presupuesto mensual excedido: "+nombre+" "+periodo)
            delta=bruto-impl-recur
            filas.append(dict(periodo=periodo, ventas=float(ventas[i]), costo_base=float(costos[i]),
                 margen_base=float(margen[i]), ahorro_bruto=float(bruto), implementacion=float(impl),
                 recurrente=float(recur), delta_margen=float(delta),
                 costo_alternativa=float(costos[i]-delta), margen_alternativa=float(margen[i]+delta),
                 presupuesto_disponible=float(presupuesto[i]), horas_disponibles=float(horas[i]),
                 horas_requeridas=float(sum(x["horas"][i] for x in elegidos))))
        totales={k:float(sum(Decimal(str(f[k])) for f in filas)) for k in filas[0] if k!="periodo"}
        salidas[nombre]=dict(fuente=esc["fuente"], filas=filas, totales=totales)
    plan_visible=[dict(id=x["p"]["id"], propuesta=x["p"]["propuesta"], bolsa=x["p"]["bolsa"],
         responsable=x["p"]["responsable"], accion=x["p"]["accion"], indicador=x["p"]["indicador"],
         meta=x["p"]["meta"], inicio=periodos[x["p"]["inicio"]-1],
         medicion=periodos[x["p"]["medicion"]-1], fuente=x["p"]["fuente"]) for x in elegidos]
    return dict(schema="REYNA_AC02_v1", estado="ESCENARIO_SINTETICO_CONDICIONADO",
         autorizable=False, identidad=ident, huella_plan=huella(plan), fuente=fuente,
         base_metrica="Margen PROYECTADO_DET de la síntesis; no utilidad neta ni flujo de caja",
         escenarios=salidas, detalle=detalle, plan=plan_visible, seleccion=list(seleccion),
         caja=None, impuesto=None, van=None,
         nota="Bolsas e independencia declaradas en ensayo. Se conserva el redondeo de margen nativo. Sin probabilidades ni autorización real.")

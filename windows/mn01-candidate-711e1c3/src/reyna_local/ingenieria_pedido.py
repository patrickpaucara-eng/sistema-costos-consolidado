"""A03: reglas locales verificadas de ingeniería del pedido, no movimientos contables.
Las cantidades provienen del mismo árbol C39/ATR; la fuente del operador
define reparto, calendario, clasificación económica y compatibilidad.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from . import cargos_pedido_local as c
from .frontera_cargos import nonempty, digest

def _catalogo(resultado):
    from .cargos_futuro import _cat
    modelo=resultado.get("modelo") or {}
    return {"ACTIVIDAD":_cat(modelo.get("actividades",[])),
            "MATERIAL":_cat([x for x in modelo.get("recursos",[]) if x.get("elemento")=="MAT"]),
            "RECURSO":_cat(modelo.get("recursos",[]))}

def preparar_conjuntos(libro,resultado,pedido,politicas):
    """Pool físico C39. Explota una sola vez todas las demandas del grupo.
    El reparto a líneas es atribución declarada del costo de la producción
    inducida, no otra ejecución ni un asiento de valoración de inventario.
    """
    from .carga_conjunta import explotar, ratios_conjuntos
    from .niveles import _leer
    c.exigir(isinstance(politicas,list) and 0<len(politicas)<=100,"Grupos conjuntos inválidos.")
    rec=defaultdict(list)
    for fila in (resultado.get("planeamiento") or {}).get("recetas",[]):
        rec[fila["producto"]].append(fila)
    mapa=ratios_conjuntos(_leer(libro,["PRODUCTO_PT"])["PRODUCTO_PT"],resultado["empresa"]["codigo"])
    cat=_catalogo(resultado)
    alias=(resultado.get("costos_relevantes") or {}).get("aliases",{})
    items={x["id_linea"]:x for x in pedido["componentes"]}
    codigos={lid:alias.get(x.get("componente") or x.get("variante"),x.get("componente") or x.get("variante")) for lid,x in items.items()}
    # Conocer el universo de procesos de cada BOM sin inferir importes.
    def procesos(cod):
        if cod not in mapa and cod not in rec:return set()
        t=[];h,err,_=explotar(rec,mapa,{cod:1},traza=t)
        c.exigir(not err,"Receta C39 incompleta: "+"; ".join(err))
        return {x["proceso"] for x in t}
    universos={lid:procesos(cod) for lid,cod in codigos.items()}
    vistos=set(); ids=set(); pools=[]; atrib={}
    for g in politicas:
        c.exigir(isinstance(g,dict) and {"id","lineas","inventarios","procesos_enteros","reparto","fuente"}<=set(g)<={"id","lineas","inventarios","procesos_enteros","reparto","fuente","ratios_futuros"} and
                 nonempty(g["id"]) and g["id"] not in ids and nonempty(g["fuente"]),"Política conjunta incompleta.")
        ids.add(g["id"])
        ls=g["lineas"]
        c.exigir(isinstance(ls,list) and len(ls)>0 and len(ls)==len(set(ls)) and set(ls)<=set(items) and not vistos.intersection(ls),"Líneas conjuntas repetidas o desconocidas.")
        ls=sorted(ls);vistos.update(ls)
        ps=set().union(*(universos[l] for l in ls))
        c.exigir(ps,"Grupo sin proceso de coproductos acreditado por PRODUCTO_PT.")
        # Todos los demandantes del mismo proceso deben estar en el mismo pool.
        c.exigir(not any(ps.intersection(v) for l,v in universos.items() if l not in ls),"Proceso conjunto también solicitado fuera del grupo.")
        enteros=g["procesos_enteros"]
        c.exigir(isinstance(enteros,list) and len(enteros)==len(set(enteros)) and set(enteros)==ps,
                 "Declare indivisibilidad de todos los procesos conjuntos de este escenario.")
        # Inventario declarado exclusivamente de salidas de este pool. No
        # se admite stock de materia prima como reducción de consumo ABC.
        stock=g["inventarios"]
        c.exigir(isinstance(stock,dict) and set(stock)<={x for x,(p,_) in mapa.items() if p in ps},"Inventario fuera del pool de coproductos.")
        cantidades_stock={}
        for k,v in stock.items():
            c.exigir(isinstance(v,dict) and set(v)=={"unidad","cantidad","fuente","tasa_transferencia","fuente_tasa"} and
                     v["unidad"]==cat["RECURSO"].get(k) and nonempty(v["fuente"]) and nonempty(v["fuente_tasa"]),"Inventario sin unidad, fuente o tasa de transferencia acreditada.")
            c.numero(v["tasa_transferencia"])
            cantidades_stock[k]=float(c.numero(v["cantidad"]))
        demanda=defaultdict(float)
        for l in ls:
            x=items[l];cod=codigos[l]
            c.exigir(x.get("fabricar",True) and (cod in rec or cod in mapa),"Componente conjunto no fabricable.")
            demanda[cod]+=float(c.numero(x["cantidad"],True))
        # A future engineering yield can differ from historical T18. Its
        # output identities are still those of the sealed DBD, and all
        # ratios must be declared together for each affected process.
        mapa_futuro=dict(mapa)
        if "ratios_futuros" in g:
            rf=g["ratios_futuros"]
            c.exigir(isinstance(rf,dict) and set(rf)=={x for x,(pr,_) in mapa.items() if pr in ps},
                     "Ratios futuros deben cubrir todos los coproductos del pool.")
            for k,row in rf.items():
                c.exigir(isinstance(row,dict) and set(row)=={"ratio","unidad","periodo","fuente"} and
                         row["unidad"]==cat["RECURSO"].get(k) and row["periodo"]==pedido.get("periodo") and nonempty(row["fuente"]),
                         "Ratio futuro con unidad, período o procedencia inválidos.")
                mapa_futuro[k]=(mapa[k][0],float(c.numero(row["ratio"],True)))
        t=[];d={}
        _,err,_=explotar(rec,mapa_futuro,dict(demanda),traza=t,detalle=d,inventarios=cantidades_stock,procesos_enteros=enteros)
        c.exigir(not err,"Explosión conjunta incompleta: "+"; ".join(err))
        reparto=g["reparto"]
        c.exigir(isinstance(reparto,dict) and set(reparto)=={"metodo","ponderadores","fuente"} and
                 reparto["metodo"]=="COSTO_LOTE_COMPLETO_OT" and nonempty(reparto["fuente"]) and
                 isinstance(reparto["ponderadores"],dict) and set(reparto["ponderadores"])==set(ls),
                 "Falta política explícita de reparto de costo conjunto.")
        pesos={l:c.numero(v,True) for l,v in reparto["ponderadores"].items()}
        total_peso=sum(pesos.values())
        fis={**{("ACTIVIDAD",k):c.numero(v) for k,v in d["actividades"].items() if v},
             **{("MATERIAL",k):c.numero(v) for k,v in d["materiales"].items() if v}}
        transferencias={}
        for proc in t:
            for sal in proc["salidas"]:
                us=c.numero(sal.get("inventario_usado",0))
                if us:
                    k=sal["recurso"]; row=stock[k]
                    c.exigir(k not in transferencias,"Transferencia repetida.")
                    transferencias[k]={"cantidad":float(us),"unidad":row["unidad"],"tasa":row["tasa_transferencia"],"fuente_tasa":row["fuente_tasa"]}
                    fis[("TRANSFERENCIA",k)]=us
        c.exigir(bool(fis),"Pool sin producción inducida ni existencias transferidas.")
        for l in ls:atrib[l]={}
        for k,v in fis.items():
            saldo=v
            for l in ls:
                # Última línea absorbe residuo decimal de atribución, no otro consumo.
                q=saldo if l==ls[-1] else v*pesos[l]/total_peso
                saldo-=q
                atrib[l][k]=q
        pools.append({"id":g["id"],"lineas":ls,"politica":reparto,"fuente":g["fuente"],
                      "inventarios_declarados":stock,"transferencias":transferencias,"ratios_futuros_declarados":g.get("ratios_futuros"),"explosion":d,"ocurrencias_conjuntas":t,
                      "cantidades_totales":[{"tipo":k[0],"codigo":k[1],"unidad":cat["RECURSO" if k[0]=="TRANSFERENCIA" else k[0]][k[1]],"cantidad":float(v)} for k,v in sorted(fis.items())],
                      "atribucion":"REPARTO_DEL_LOTE_COMPLETO_NO_MOVIMIENTO_CONTABLE"})
    return atrib,pools

def conciliar_centimos(bases,traza,pools):
    """Atribuir el redondeo del costo del pool, no inventar nuevos consumos."""
    for pool in pools:
        ids=pool["lineas"]
        vals={lid:sum(c.numero(x.get("importe_decimal",x["importe_sin_redondear"])) for x in traza[lid]["insumos"])*100 for lid in ids}
        total=int(sum(vals.values()).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
        suelos={lid:int(v.to_integral_value(rounding=ROUND_FLOOR)) for lid,v in vals.items()}
        rest=total-sum(suelos.values())
        c.exigir(0<=rest<=len(ids),"Redondeo conjunto incoherente.")
        for lid in sorted(ids,key=lambda k:(-(vals[k]-suelos[k]),k))[:rest]:suelos[lid]+=1
        for lid,v in suelos.items():
            traza[lid]["ajuste_redondeo_conjunto_cent"]=v-bases[lid]
            traza[lid]["base_sin_cargos_cent"]=v;bases[lid]=v
        transfer=sum((c.numero(x.get("importe_decimal",x["importe_sin_redondear"])) for lid in ids for x in traza[lid]["insumos"] if x["tipo"]=="TRANSFERENCIA"),Decimal(0))
        pool.update(costo_total_cent=total,reparto_cent=suelos,
                    costo_transferencias_cent=int((transfer*100).quantize(Decimal("1"),rounding=ROUND_HALF_UP)),
                    costo_excedente="INCLUIDO_EN_LOTE_INDUCIDO_NO_VALORADO_CONTABLEMENTE")
    return bases

def comprobar_familias(pedido,fuente,traza,record):
    """Gobernanza explícita del operador; jamás equipara familias por ANOVA.
    Exige coincidencia con la identidad, tecnología y unidades derivadas.
    """
    gov=fuente.get("gobernanza_familias")
    if gov is None:return None
    c.exigir(isinstance(gov,dict) and set(gov)=={"fuente","familias","clases"} and nonempty(gov["fuente"]),"Gobernanza de familias incompleta.")
    fs=gov["familias"]; clases=gov["clases"]
    c.exigir(isinstance(fs,dict) and isinstance(clases,dict),"Catálogos de compatibilidad inválidos.")
    atr={x["id_linea"]:x for x in pedido["componentes"] if traza[x["id_linea"]]["origen_cantidad"]=="ATR_COTEJADO"}
    esperadas={x.get("familia") or (x.get("componente") or x.get("variante")) for x in atr.values()}
    c.exigir(set(fs)==esperadas,"Familias técnicas no cubren las líneas ATR.")
    for lid,item in atr.items():
        nombre=item.get("componente") or item.get("variante")
        fam=item.get("familia") or nombre
        f=fs[fam]
        c.exigir(isinstance(f,dict) and set(f)=={"variantes","insumos","fuente"} and nonempty(f["fuente"]) and
                 isinstance(f["variantes"],list) and nombre in f["variantes"] and len(set(f["variantes"]))==len(f["variantes"]),
                 "Variante sin compatibilidad técnica declarada.")
        firma=sorted((i["tipo"],i["codigo"],i["unidad"]) for i in traza[lid]["insumos"])
        c.exigir(isinstance(f["insumos"],list) and all(isinstance(x,list) and len(x)==3 for x in f["insumos"]) and
                 sorted(tuple(x) for x in f["insumos"])==firma,"Firma material/tecnológica/unidad de familia incompatible.")
    # Clases independientes de los grupos monetarios. Cada ocurrencia debe
    # respetar la matriz técnica de compatibilidad por línea y operación.
    d=record["desglose"]; members={l["id"]:(q["id"],l) for q in d["cotizaciones"] for l in q["cargos"]}
    claves={(cid,l["tipo"],l["operacion"]) for cid,l in members.values()}
    c.exigir(set(clases)=={lid for lid,_,_ in claves},"Clases técnicas no cubren los cargos.")
    for lid,lista in clases.items():
        c.exigir(isinstance(lista,list) and all(isinstance(x,dict) and set(x)=={"tipo","operacion","clase","fuente"} and nonempty(x["clase"]) and nonempty(x["fuente"]) for x in lista),"Clase técnica incompleta.")
        firmas={(x["tipo"],x["operacion"]):x["clase"] for x in lista}
        c.exigir(len(firmas)==len(lista) and set(firmas)=={(t,o) for i,t,o in claves if i==lid},"Clase de operación repetida o faltante.")
        for cid,l in members.values():
            if cid==lid:c.exigir(firmas[(l["tipo"],l["operacion"])]==l["clase"],"Cargo incompatible con clase tecnológica.")
    return {"estado":"COMPATIBILIDAD_TECNICA_DECLARADA_COTEJADA","fuente":gov["fuente"],"familias":sorted(esperadas),"sha256":digest(gov)}

def materiales_de_traza(traza):
    out=defaultdict(Decimal)
    for t in traza.values():
        for row in t["insumos"]:
            if row["tipo"]=="MATERIAL":out[row["codigo"]]+=c.numero(row["cantidad_total"])
    return dict(out)

def economia_futura(plan,horas,traza,z,pedido):
    """Costos relevantes y oportunidad con datos futuros locales fijados.
    El optimizador existente decide una cota/escenario de cobertura de horas,
    no reprograma órdenes ni modifica una publicación.
    """
    if plan is None or "economia" not in plan:return None
    from .capacidad import escenario
    e=plan["economia"]
    c.exigir(isinstance(e,dict) and set(e)=={"fuente","fracciones","cargos","ordenes"} and nonempty(e["fuente"]),
             "Escenario económico futuro incompleto.")
    fr=e["fracciones"]
    c.exigir(isinstance(fr,list),"Clasificación de costo relevante inválida.")
    claves={(x["tipo"],x["codigo"]) for t in traza.values() for x in t["insumos"]}
    fs={}
    for row in fr:
        c.exigir(isinstance(row,dict) and set(row)=={"tipo","codigo","fraccion","fuente"} and nonempty(row["fuente"]),
                 "Fracción relevante sin fuente.")
        key=(row["tipo"],row["codigo"]); frac=c.numero(row["fraccion"])
        c.exigir(key in claves and key not in fs and frac<=1,"Fracción relevante duplicada o ajena.")
        fs[key]=frac
    c.exigir(set(fs)==claves,"Clasificación de recursos/actividades incompleta.")
    grupo={g["grupo"]:g["importe"] for g in z["grupos"]}
    cg=e["cargos"];c.exigir(isinstance(cg,dict) and set(cg)==set(grupo),"Clasificación de cargos únicos incompleta.")
    piso=Decimal(0)
    for t in traza.values():
        for x in t["insumos"]:piso+=c.numero(x.get("importe_decimal",x["importe_sin_redondear"]))*fs[(x["tipo"],x["codigo"])]
    for k,row in cg.items():
        c.exigir(isinstance(row,dict) and set(row)=={"fraccion","fuente"} and nonempty(row["fuente"]),"Cargo sin clasificación.")
        v=c.numero(row["fraccion"]);c.exigir(v<=1,"Fracción relevante de cargo inválida.")
        piso+=Decimal(grupo[k])*v/100
    piso=piso.quantize(Decimal(".01"),rounding=ROUND_HALF_UP)
    caps=plan["capacidades"];base=z["traza"]["alcance"]["periodo"]
    # Aggregate remaining capacity is the same source as the daily calendar.
    disponibles={a:sum(c.numero(v)-c.numero(w) for v,w in zip(k["capacidad"],k["comprometida"])) for a,k in caps.items()}
    comprometidas={a:sum(c.numero(w) for w in k["comprometida"]) for a,k in caps.items()}
    ordenes=e["ordenes"];c.exigir(isinstance(ordenes,list) and len(ordenes)<=100,"Órdenes competidoras inválidas.")
    costos={};pend=[];sumas=defaultdict(Decimal)
    for o in ordenes:
        c.exigir(isinstance(o,dict) and set(o)=={"ot","pendiente_h","indivisible","ingreso","variable","fuente"} and
                 nonempty(o["ot"]) and o["ot"] not in costos and nonempty(o["fuente"]) and type(o["indivisible"]) is bool and
                 isinstance(o["pendiente_h"],dict) and set(o["pendiente_h"])<=set(caps),"Orden competidora sin identidad, divisibilidad o fuente.")
        for a,v in o["pendiente_h"].items():sumas[a]+=c.numero(v)
        costos[o["ot"]]={"ingreso":float(c.numero(o["ingreso"],True)),"variable":float(c.numero(o["variable"]))}
        pend.append({"ot":o["ot"],"pendiente_h":o["pendiente_h"],"indivisible":o["indivisible"]})
    c.exigir(all(v<=comprometidas[a] for a,v in sumas.items()),"Órdenes desplazables exceden carga comprometida.")
    r={"planeamiento":{"periodo_base":base,"capacidad":[{"actividad":a,"recurso":None,"periodo":base,
       "libre_h":float(v)} for a,v in disponibles.items()],"ordenes_abiertas":pend},
       "costos_relevantes":{"costo_ot":costos}}
    out=escenario(r,horas,float(piso),z["neto"]/100,False)
    out.update(periodo=base,fuente=e["fuente"],piso_incremental=float(piso),costo_completo_conciliado=z["neto"]/100,
               precio_minimo_recurrente=z["neto"]/100,
               nota="Costo de oportunidad del horizonte agregado, no calendario reprogramado ni precio autorizado.")
    return out

def _meses(base,periodo):
    a,m=map(int,base.split("-"));b,n=map(int,periodo.split("-"))
    h=(b-a)*12+n-m
    c.exigir(1<=h<=24,"Período objetivo fuera del horizonte DT17.3.")
    return h

from functools import lru_cache
@lru_cache(maxsize=6)
def _proyeccion_cotejada(path,hash_libro,empresa,corte,periodo):
    from .libro_dbd import huella
    from .proyeccion import proyectar_granular
    c.exigir(huella(path)==hash_libro,"Libro cambió antes de proyectar.")
    r=proyectar_granular(path,empresa,_meses(corte,periodo),hasta=corte)
    qt=r["meses"][-1]["qt"]
    c.exigir(huella(path)==hash_libro and r["base"]==corte and qt["version_fuente"]==hash_libro and
             qt["empresa"]==empresa and qt["moneda"]=="PEN" and qt["periodo"]==periodo and
             qt["corte"]==corte and qt["schema"]=="REYNA_QT_PROYECCION_v1","Traza de proyección ajena al corte, libro o empresa.")
    # Cache immutable canonical representation only. Never hand out a cached
    # mutable object or use a cache with a different book fingerprint.
    from .frontera_cargos import canonical
    return canonical(qt)

def proyeccion_nativa(libro,resultado,pedido):
    import json
    from pathlib import Path
    from .libro_dbd import huella
    path=str(Path(libro).resolve());h=huella(path)
    c.exigir((resultado.get("sello") or {}).get("huella_libro")==h,"Falta sello REAL para proyección.")
    return json.loads(_proyeccion_cotejada(path,h,resultado["empresa"]["codigo"],resultado["periodo_actual"],pedido["periodo"]))

def _fila_tasa(qt,tipo,codigo,unidad):
    kind="recurso" if tipo=="MATERIAL" else "actividad"
    rows=[x for x in qt["filas"] if x["tipo"]==kind and x["codigo"]==codigo]
    if len(rows)!=1:return None,"Identidad física ausente o ambigua en DT17.3."
    r=rows[0]
    if r.get("unidad")!=unidad:return None,"Unidad de proyección incompatible."
    if r["estado"]!="ESCENARIO_REFERENCIAL":return None,r.get("motivo") or "Tasa de uso normal no estimable."
    c.exigir(r["base"]==("P1_CONSUMO_NORMAL" if tipo=="MATERIAL" else "P4C_USO_NORMAL"),"Base de tasa DT17.3 incompatible.")
    c.numero(r["tasa"])
    return r,None

def completar_tasas(libro,resultado,pedido,fuente,declaradas=None):
    """Deriva tasas DT17.3 cuando están sustentadas; no inventa las faltantes.
    Excepciones son tasas explícitas de ingeniería, con origen y razón propios,
    nunca un fallback silencioso a una tasa histórica.
    """
    qt=proyeccion_nativa(libro,resultado,pedido)
    fuente["proyeccion_qt"]={"schema":"REYNA_A03_TASAS_DT17_3_v1","traza":qt,
                             "sha256":digest(qt),"declaradas":declaradas or []}
    _aplicar_o_verificar_tasas(fuente,qt,completar=True)
    return fuente

def _aplicar_o_verificar_tasas(fuente,qt,*,completar=False):
    d=fuente["proyeccion_qt"]
    c.exigir(isinstance(d,dict) and set(d)=={"schema","traza","sha256","declaradas"} and
             d["schema"]=="REYNA_A03_TASAS_DT17_3_v1" and d["sha256"]==digest(qt) and d["traza"]==qt,
             "Traza DT17.3 alterada o ajena al libro, corte o período.")
    decl=d["declaradas"]
    c.exigir(isinstance(decl,list),"Tasas de ingeniería declaradas inválidas.")
    manual={}
    for r in decl:
        c.exigir(isinstance(r,dict) and set(r)=={"tipo","codigo","unidad","tasa","fuente","motivo","periodo"} and
                 r["tipo"] in ("MATERIAL","ACTIVIDAD") and nonempty(r["fuente"]) and nonempty(r["motivo"]) and
                 r["periodo"]==qt["periodo"],"Tasa de ingeniería sin procedencia, motivo o período.")
        key=(r["tipo"],r["codigo"],r["unidad"])
        c.exigir(key not in manual,"Tasa declarada duplicada.");c.numero(r["tasa"]);manual[key]=r
    vistos=set()
    for comp in fuente["componentes"]:
        for x in comp["insumos"]:
            if x["tipo"]=="TRANSFERENCIA":continue
            k=(x["tipo"],x["codigo"],x["unidad"])
            fila,problema=_fila_tasa(qt,*k)
            if k in manual:
                c.exigir(fila is None,"No reemplazar tasa DT17.3 disponible con tasa declarada en este modo.")
                r=manual[k];vistos.add(k);t=r["tasa"];f="INGENIERIA_DECLARADA:"+digest(r)
            elif fila is not None:
                c.exigir("tramos" not in x,"Una tasa media DT17.3 no acredita tramos marginales.")
                t=fila["tasa"];f="DT17.3:"+digest(fila)
            else:
                if completar:
                    x.update(tasa=None,fuente_tasa="FALTANTE_DT17.3:"+str(problema));continue
                raise c.Rechazo(f"Falta tasa DT17.3 para {k[0]} {k[1]} ({k[2]}): {problema}")
            if completar:x.update(tasa=t,fuente_tasa=f)
            else:c.exigir(c.numero(x["tasa"])==c.numero(t) and x["fuente_tasa"]==f,
                          "Tasa futura no concilia fuente DT17.3/ingeniería.")
    c.exigir(vistos==set(manual),"Tasa declarada no corresponde a demanda física.")

def verificar_tasas(libro,resultado,pedido,fuente):
    if "proyeccion_qt" not in fuente:return
    qt=proyeccion_nativa(libro,resultado,pedido)
    _aplicar_o_verificar_tasas(fuente,qt)

def universo_nominal_v2(pedido,scope,traza,z,fuente,pools):
    """Exportación determinista: exactitud decimal y céntimos conciliados.
    Una fila representa una ocurrencia (o tramo de una ocurrencia). Para
    pools, el reparto a componentes es atribución, no otro consumo físico.
    No calcula riesgo ni falsea fecha de corte para A04 V4.
    """
    pools_ids={lid:p["id"] for p in pools for lid in p["lineas"]}
    filas={}
    for lid,t in sorted(traza.items()):
        rows=[]
        for i,ins in enumerate(t["insumos"],1):
            for part in ins["traza_decimal"]:
                q,tasa,raw=(c.numero(part[k]) for k in ("cantidad","tasa","importe"))
                c.exigir(q*tasa==raw,"Inconsistencia decimal de salida.")
                key=(("pool",pools_ids[lid]) if lid in pools_ids else ("linea",lid),ins["tipo"],ins["codigo"],ins["unidad"],part["tramo"],part["tasa"],ins["fuente_tasa"])
                rid=digest({"scope":scope,"identidad":list(key)})
                rows.append((rid,ins,part,raw*100))
        # Largest remainder allocation consistent with component rounded base.
        cent=[int(x[3].to_integral_value(rounding=ROUND_FLOOR)) for x in rows]
        rem=t["base_sin_cargos_cent"]-sum(cent)
        c.exigir(0<=rem<=len(rows),"Redondeo de líneas no conserva base monetaria.")
        for j in sorted(range(len(rows)),key=lambda j:(-(rows[j][3]-cent[j]),rows[j][0]))[:rem]:cent[j]+=1
        for j,(rid,ins,part,_) in enumerate(rows):
            if rid not in filas:
                filas[rid]={"id_ocurrencia":rid,"pool":pools_ids.get(lid),"tipo":ins["tipo"],"codigo":ins["codigo"],
                            "unidad":ins["unidad"],"periodo":scope["periodo"],"tasa_decimal":part["tasa"],
                            "fuente_tasa":ins["fuente_tasa"],"modelo_origen":ins["modelo_origen"],
                            "regimen":"ESCENARIO_REFERENCIAL" if ins["fuente_tasa"].startswith("DT17.3:") else "INGENIERIA_DECLARADA",
                            "tramo":part["tramo"],"cantidad":Decimal(0),"importe":Decimal(0),"importe_cent":0,"atribuciones":[]}
            f=filas[rid];f["cantidad"]+=c.numero(part["cantidad"]);f["importe"]+=c.numero(part["importe"]);f["importe_cent"]+=cent[j]
            f["atribuciones"].append({"id_linea":lid,"cantidad_decimal":part["cantidad"],"importe_cent":cent[j],"fuente_cantidad":ins["fuente_cantidad"]})
    for f in filas.values():
        c.exigir(abs(f["cantidad"]*c.numero(f["tasa_decimal"])-f["importe"])<=Decimal("1e-15")*max(1,f["importe"]),"Pool físico no conserva Q×T.")
        f["cantidad_decimal"]=str(f.pop("cantidad"));f["importe_decimal"]=str(f.pop("importe"))
    cargos=[]
    for g in z["traza"]["desglose"]["grupos"]:
        ejec=z["traza"]["ejecuciones"][g["id"]]
        ocurr=next(o for o in z["traza"]["ocurrencias"] if o["grupo"]==g["id"])
        cargos.append({"id_ocurrencia":ocurr["id_fisico"],"grupo":g["id"],"tipo":g["tipo"],"operacion":g["operacion"],
                       "unidad":"ocurrencia","cantidad_decimal":"1","tasa_cent":g["importe"],"importe_cent":g["importe"],
                       "fuente_tasa":ejec["fuente"],"periodo":scope["periodo"],"miembros":g["miembros"]})
    c.exigir(sum(f["importe_cent"] for f in filas.values())==z["base"] and
             sum(g["importe_cent"] for g in cargos)==z["cargos_unicos"] and z["base"]+z["cargos_unicos"]==z["neto"] and
             z["bruto"]-z["eliminado"]==z["neto"],"Universo nominal no concilia costo del pedido.")
    return {"schema":"REYNA_A03_UNIVERSO_NOMINAL_v2","estado":"NOMINAL_FUTURO_CONCILIADO","empresa":scope["empresa"],
            "moneda":scope["moneda"],"version":scope["version"],"ot":scope["ot"],"producto":pedido["producto"],
            "periodo":scope["periodo"],"fuente_sha256":digest(fuente),"filas":list(filas.values()),"cargos_unicos":cargos,
            "base_cent":z["base"],"cargos_unicos_cent":z["cargos_unicos"],"neto_cent":z["neto"],
            "bruto_cent":z["bruto"],"eliminado_cent":z["eliminado"],"autorizable":False,
            "redondeo":"ROUND_HALF_UP por base; distribución de céntimos por mayor residuo; Q y T no se alteran."}

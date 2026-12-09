"""K1 · Costeo por niveles · K2 · traza heredada · K8 · causas registradas (OT-K, 29-nov-2026; M31–M33).

CONVENCIÓN (ordenes/OT-K_COMPONENTES.md; no se crean entidades):
- RECURSO.REC_COMP = 'S'  → el recurso es un componente fabricado.
- Su producción entra al kardex con la línea de la orden que lo produjo (T18 «entrada de producción»: EVENTO.EVE_OBJ = la orden,
  LINEA.LIN_REC = el componente, KARDEX con cantidad positiva). El valor que el libro trae en esa entrada es PROVISIONAL: el
  sistema lo reemplaza por el costo de producción de la orden en el MISMO periodo.
- PRODUCTO_PT (PPT_REC ↔ PPT_PRO) y COMPONENTE (CMP_PRO → CMP_REC) dan la estructura; el NIVEL sale de ese grafo y de los
  consumos T15 (componente antes que su padre); un ciclo detiene el cálculo.
- El padre consume el componente con una línea T15 (como cualquier material): se valora con el promedio ponderado del kardex
  del componente, que ya tiene el costo del periodo.

Orden de cálculo (por periodo, en orden cronológico): para cada altura h = 0, 1, … de los productos que producen componentes,
se corre el reparto con los valores ya fijados, se toma lo que la etapa K1 del motor pasó a existencias desde las órdenes de
altura h y se fija el valor (y la composición MD/PD/SD/CIF) de sus entradas en el kardex. Al final el kardex completo queda
valuado y cualquier llamador del motor (resultados, proyección, fundamento…) ve el mismo costo.

Sin componentes (REC_COMP vacío) y sin estándar estimado con paradas, previos sale IGUAL que antes: SERVITEC, Frenosa y P10
no cambian."""
import os
from collections import OrderedDict, defaultdict
from decimal import Decimal as D, InvalidOperation

import puerto_lectura as P
from metodos import reparto_etapas as R
from metodos import valuacion as V

_CACHE = {}


def _leer(libro, hojas):
    """Hojas opcionales: la que no existe vuelve vacía (libros anteriores siguen válidos)."""
    from openpyxl import load_workbook
    wb = load_workbook(libro, read_only=True, data_only=True)
    try:
        out = {}
        for n in hojas:
            if n not in wb.sheetnames: out[n] = []; continue
            filas = list(wb[n].iter_rows(values_only=True))
            cab = [c for c in filas[0]] if filas else []
            out[n] = [dict(zip(cab, f)) for f in filas[1:] if f and f[0] not in (None, "")]
        return out
    finally:
        wb.close()


def _n(v):
    return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)


def _llave(libro):
    st = os.stat(libro)
    return (os.path.abspath(str(libro)), st.st_mtime_ns, st.st_size)


def recursos_componente(libro):
    t = _leer(libro, ["RECURSO"])
    return sorted({str(r["REC_COD"]) for r in t["RECURSO"] if str(r.get("REC_COMP") or "").strip().upper() in ("S", "SI", "SÍ")})


_DETECTA = {}


def aplicar(libro, base, base_conjuntos="VNR", metodo_proceso="PROMEDIO"):
    """previos con K1 (kardex de componentes valuado por niveles) y K8 (causas registradas). Sin nada de eso devuelve base.
    La detección se guarda por versión del archivo (ruta, fecha, tamaño): previos() se llama muchas veces por cálculo."""
    k = _llave(libro)
    if k not in _DETECTA: _DETECTA[k] = (recursos_componente(libro), causas(libro))
    rc, cz = _DETECTA[k]
    if not rc and not cz: return base
    out = dict(base)
    if cz: out["CAUSAS"] = dict(cz)
    if not rc: return out
    clave = (k, base_conjuntos, metodo_proceso)
    if base.get("ABSORCION_CIF"):
        out.update(_niveles(libro, base, set(rc), cz, base_conjuntos, metodo_proceso))
        return out
    if clave not in _CACHE:
        _CACHE[clave] = _niveles(libro, base, set(rc), cz, base_conjuntos, metodo_proceso)
    out.update(_CACHE[clave])
    return out


# ------------------------------------------------------------------------------------------------------------ K1 · niveles
def _niveles(libro, base, rc, cz, base_conjuntos, metodo_proceso):
    t = _leer(libro, ["EMPRESA", "OBJETO", "EVENTO", "LINEA", "PRODUCTO_PT", "COMPONENTE", "INV_PROCESO", "TARIFA", "AJUSTE_VNR", "PARAMETRO"])
    emp = (t["EMPRESA"] or [{}])[0].get("EMP_COD")
    h = P.leer_conceptos(libro, R.CONSUME)
    hv = P.leer_conceptos(libro, V.CONSUME)
    ev = {_n(e["EVE_NUM"]): e for e in t["EVENTO"]}
    pro = {str(o["OBJ_NUM"]): str(o.get("OBJ_PRO") or o["OBJ_NUM"]) for o in t["OBJETO"]}
    tipo = {str(o["OBJ_NUM"]): str(o.get("OBJ_TIPO") or "").strip().upper() for o in t["OBJETO"]}
    can = {str(o["OBJ_NUM"]): o.get("OBJ_CAN") for o in t["OBJETO"]}
    avisos = []
    # 1 · entradas de producción de componentes en el kardex
    entradas = OrderedDict()
    for r in hv["(sin MCD) KARDEX"]:
        if str(r["RECURSO"]) not in rc or float(r.get("KDX_CAN") or 0) <= 0: continue
        e = ev.get(_n(r["KDX_EVE"])) or {}
        o = e.get("EVE_OBJ"); trx = str(r.get("KDX_TRX") or e.get("EVE_TRX") or "")
        cod = f"{r['KDX_EVE']}-{r['KDX_LIN']}-{r['ALMACEN']}"
        if not o:
            if trx.startswith(("T18", "T23")):
                raise R.Rechazo(f"K1: la entrada {cod} del componente {r['RECURSO']} ({trx}) no indica la orden que lo produjo (EVENTO.EVE_OBJ)")
            continue                                      # componente comprado o saldo inicial: se valora como material
        o = str(o)
        if o not in pro: raise R.Rechazo(f"K1: la entrada {cod} del componente {r['RECURSO']} dice venir de la orden {o}, que no existe en OBJETO")
        entradas[cod] = dict(periodo=str(e.get("EVE_PER")), orden=o, recurso=str(r["RECURSO"]), cantidad=D(str(r["KDX_CAN"])),
                             provisional=float(r.get("KDX_VAL") or 0), linea=R._clave(r["KDX_EVE"], r["KDX_LIN"]))
    productores = defaultdict(lambda: defaultdict(lambda: defaultdict(D)))
    for x in entradas.values(): productores[x["periodo"]][x["orden"]][x["recurso"]] += x["cantidad"]
    # Un cierre de proceso sin T18 también tiene flujo y costo. El IPR
    # identifica de forma explícita la orden/período; no se infiere del código.
    pers = sorted({str(p["CODIGO"]) for p in h.get("PERIODO", []) if p.get("EMPRESA") == emp})
    apertura = _periodo_anterior(pers[0]) if pers else None
    for fila in t["INV_PROCESO"]:
        orden, per = str(fila.get("IPR_OBJ")), str(fila.get("IPR_PER"))
        if fila.get("IPR_EMP") not in (None, "", emp): continue
        if per == apertura and tipo.get(orden) != "PROCESO":
            raise R.Rechazo(f"P1 apertura {per}/{orden}: objeto de proceso inexistente")
        if tipo.get(orden) != "PROCESO": continue
        if per == apertura:
            # Una apertura no puede atribuirse a una OT que empieza después del primer período.
            periodos_obj = sorted(str(e.get('EVE_PER')) for e in t['EVENTO'] if str(e.get('EVE_OBJ')) == orden)
            if periodos_obj and periodos_obj[0] > pers[0]:
                raise R.Rechazo(f"P1 {per}/{orden}: saldo fuera de PERIODO atribuido a una orden futura")
            if fila.get("IPR_CAN") in (None, "") or fila.get("IPR_AVA") in (None, "") or fila.get("IPR_VAL") in (None, "") or fila.get("IPR_ELE") not in R.PROD_BASE:
                raise R.Rechazo(f"P1 apertura {per}/{orden}: requiere cantidad, avance, valor y elemento válido")
            continue
        if fila.get("IPR_CAN") in (None, "") and fila.get("IPR_VAL") in (None, "", 0): continue
        if per not in pers:
            raise R.Rechazo(f"P1 {per}/{orden}: saldo IPR fuera de PERIODO; no se puede acreditar un origen inicial sin período registrado")
        productores[per].setdefault(orden, {})
    # 2 · estructura y niveles (grafo de productos; un ciclo es error)
    hace = defaultdict(set)                               # recurso componente → productos que lo producen
    for x in entradas.values(): hace[x["recurso"]].add(pro[x["orden"]])
    ppt = defaultdict(set)
    for r in t["PRODUCTO_PT"]:
        if str(r.get("PPT_REC")) in rc: hace[str(r["PPT_REC"])].add(str(r["PPT_PRO"])); ppt[str(r["PPT_PRO"])].add(str(r["PPT_REC"]))
    usa = defaultdict(set)                                # producto → componentes que consume
    for r in t["COMPONENTE"]:
        if str(r.get("CMP_REC")) in rc: usa[str(r["CMP_PRO"])].add(str(r["CMP_REC"]))
    lineas_ent = {x["linea"] for x in entradas.values()}
    for l in t["LINEA"]:
        if str(l.get("LIN_REC")) not in rc or R._clave(l["LIN_EVE"], l["LIN_NUM"]) in lineas_ent: continue
        o = (ev.get(_n(l["LIN_EVE"])) or {}).get("EVE_OBJ")
        if o and str(o) in pro: usa[pro[str(o)]].add(str(l["LIN_REC"]))
    altura, en_curso = {}, []

    def alt(p):
        if p in altura: return altura[p]
        if p in en_curso:
            ciclo = en_curso[en_curso.index(p):] + [p]
            raise R.Rechazo("K1: la estructura de componentes tiene un ciclo: " + " → ".join(ciclo))
        en_curso.append(p)
        hijos = [q for rcx in sorted(usa.get(p, ())) for q in sorted(hace.get(rcx, ())) if True]
        altura[p] = 1 + max((alt(q) for q in hijos), default=-1)
        en_curso.pop()
        return altura[p]
    for p in sorted(set(usa) | {q for v in hace.values() for q in v}): alt(p)
    nivel = {}                                            # nivel en la estructura (diseño K1): producto vendido 0, su componente 1, …

    def niv(p):
        if p not in nivel:
            padres = [q for q, rs in usa.items() if any(p in hace.get(rcx, ()) for rcx in rs)]
            nivel[p] = 1 + max((niv(q) for q in padres), default=-1)
        return nivel[p]
    for p in altura: niv(p)
    # avisos de consistencia (no detienen el cálculo)
    for o, tp in sorted(tipo.items()):
        if tp == "COMPONENTE" and not any(x["orden"] == o for x in entradas.values()):
            avisos.append(f"La orden {o} es COMPONENTE pero ninguna entrada al kardex sale de ella: su costo se queda en la orden.")
    for x in entradas.values():
        if ppt and x["recurso"] not in ppt.get(pro[x["orden"]], set()):
            avisos.append(f"PRODUCTO_PT no declara que el producto {pro[x['orden']]} (orden {x['orden']}) produce {x['recurso']}.")
    upt = {(str(r["PPT_PRO"]), str(r["PPT_REC"])): r.get("PPT_UPT") for r in t["PRODUCTO_PT"]}
    for p_, por in productores.items():
        for o, recs in por.items():
            if tipo.get(o) == "PROCESO":
                continue  # OBJ_CAN son iniciadas; P1 contrasta T18 con el flujo completo.
            for rcx, q in recs.items():
                u = upt.get((pro[o], rcx))
                if u not in (None, "") and can.get(o) not in (None, "") and abs(float(u) * float(can[o]) - float(q)) > 1e-6:
                    avisos.append(f"La orden {o} produjo {float(q):g} de {rcx}; PRODUCTO_PT espera {float(u) * float(can[o]):g} ({float(can[o]):g} × {float(u):g}).")
    procesos = _configurar_procesos(t, productores, base_conjuntos, emp, metodo_proceso, apertura=apertura)
    # 3 · por periodo y por altura: fijar el valor de cada entrada con el costo del mismo periodo
    vals, comp_ent = {}, {}
    for p in pers:
        prods_p = productores.get(p)
        if not prods_p: continue
        for hgt in sorted({altura.get(pro[o], 0) for o in prods_p}):
            prev = _previo(base, hv, vals, comp_ent, entradas, rc, productores, cz, altura, avisos, procesos)
            _, aristas, resumen = R.correr(h, dict(PER=p, EMP=emp), prev)
            for orden, detalle in resumen.get("procesos", {}).items():
                if altura.get(pro[orden], 0) != hgt: continue
                for futuro in procesos.values():
                    for config in futuro.values():
                        if config.get("anterior") == (p, orden):
                            config["inv_inicial"] = [dict(f, IPR_OBJ=config["objeto"]["OBJ_NUM"]) for f in detalle["inv_proceso"]]
                            config["incorporado_inicial"] = dict(detalle.get("incorporado_final", {}))
            trans = defaultdict(lambda: defaultdict(D))
            for a in aristas:
                if a["etapa"] == "K1": trans[(a["origen"], a["destino"])][a["elemento"]] += a["monto"]
            for cod, x in entradas.items():
                if x["periodo"] != p or altura.get(pro[x["orden"]], 0) != hgt: continue
                f = x["cantidad"] / prods_p[x["orden"]][x["recurso"]]
                comp_ent[cod] = {e: m * f for e, m in sorted(trans[(x["orden"], x["recurso"])].items())}
                vals[cod] = sum(comp_ent[cod].values(), D(0))
    for cod, x in entradas.items():
        if x["periodo"] not in pers:
            avisos.append(f"La entrada {cod} de {x['recurso']} es del periodo {x['periodo']}, que no está en PERIODO: queda con su valor provisional.")
        elif vals.get(cod, D(0)) == 0:
            avisos.append(f"La orden {x['orden']} no tiene costo de producción en {x['periodo']}: su entrada {cod} de {x['recurso']} vale 0.")
    final = _previo(base, hv, vals, comp_ent, entradas, rc, productores, cz, altura, avisos, procesos)
    final["COMPONENTES"]["NIVEL"] = dict(nivel)
    return {"VALUACION_PROMEDIO": final["VALUACION_PROMEDIO"], "COMPONENTES": final["COMPONENTES"]}


def _periodo_anterior(per):
    y, m = map(int, per.split('-'))
    return f'{y if m > 1 else y-1:04d}-{m-1 if m > 1 else 12:02d}'


def _configurar_procesos(tablas, productores, base, emp, metodo="PROMEDIO", *, apertura=None):
    """K2-1 / Oria SEM 05-06: flujo físico en unidad del proceso, no en unidades de coproductos."""
    from reyna_local import procesos
    if base not in ("VNR", "UNIDADES") or metodo not in procesos.METODOS:
        raise R.Rechazo("P1: método/base de procesos desconocido")
    def numero(v, nombre):
        try: x = D(str(v))
        except (InvalidOperation, TypeError, ValueError): raise R.Rechazo(f"P1: {nombre} no es número") from None
        if not x.is_finite(): raise R.Rechazo(f"P1: {nombre} debe ser finito")
        return x
    objetos = {str(o["OBJ_NUM"]): o for o in tablas["OBJETO"]
               if str(o.get("OBJ_TIPO") or "").upper() == "PROCESO"}
    filas = defaultdict(list); sin_cantidad = set()
    for i in tablas.get("INV_PROCESO", []):
        if str(i.get("IPR_OBJ")) not in objetos or i.get("IPR_EMP") not in (None, "", emp): continue
        if i.get("IPR_CAN") in (None, ""):
            if i.get("IPR_VAL") not in (None, "", 0):
                raise R.Rechazo("P1: INV_PROCESO no declara cantidades y avances por elemento")
            sin_cantidad.add((str(i.get("IPR_PER")), str(i["IPR_OBJ"])))
            continue
        q = numero(i["IPR_CAN"], "IPR_CAN")
        if not q.is_finite() or q < 0: raise R.Rechazo("P1: IPR_CAN inválido")
        a = i.get("IPR_AVA")
        if a not in (None, "") and not D(0) <= numero(a, "IPR_AVA") <= D(1): raise R.Rechazo("P1: IPR_AVA inválido")
        filas[(str(i.get("IPR_PER")), str(i["IPR_OBJ"]))].append(i)
    for llave, fs in filas.items():
        if llave in sin_cantidad: raise R.Rechazo(f"P1 {llave}: falta IPR_CAN en una fila de elemento")
        if len({str(f["IPR_ELE"]) for f in fs}) != len(fs):
            raise R.Rechazo(f"P1 {llave}: elemento IPR repetido")
        if len({D(str(f["IPR_CAN"])) for f in fs}) != 1: raise R.Rechazo(f"P1 {llave}: IPR_CAN no coincide")
    ppt = {}
    for r in tablas.get("PRODUCTO_PT", []):
        if r.get("PPT_EMP") not in (None, "", emp): continue
        clave = (str(r.get("PPT_PRO")), str(r.get("PPT_REC")))
        v = r.get("PPT_UPT")
        ratio = numero(v, "PPT_UPT") if v not in (None, "") else D(1)
        if not ratio.is_finite() or ratio <= 0: raise R.Rechazo(f"P1 {clave}: PPT_UPT debe ser positivo")
        if clave in ppt and ppt[clave] != ratio: raise R.Rechazo(f"P1 {clave}: ratios de salida ambiguos")
        ppt[clave] = ratio
    from reyna_local.procesos_incorporados import productos_declarados
    try:
        incorporados = productos_declarados(tablas.get('PARAMETRO', []), emp,
            sorted(productores), {str(o.get('OBJ_PRO') or n) for n,o in objetos.items()})
    except ValueError as exc:
        raise R.Rechazo(str(exc)) from exc
    configuracion, anterior = {}, {}
    aperturas = {}
    for (per, orden), fs in filas.items():
        if per != apertura: continue
        producto = str(objetos[orden].get("OBJ_PRO") or orden)
        if producto in aperturas: raise R.Rechazo(f"P1 apertura {producto}: origen ambiguo")
        if any(numero(f['IPR_VAL'], 'IPR_VAL') < 0 for f in fs): raise R.Rechazo("P1 apertura: valor negativo")
        q = D(str(fs[0]['IPR_CAN']))
        if not q and any(numero(f['IPR_VAL'], 'IPR_VAL') for f in fs): raise R.Rechazo("P1 apertura: valor sin unidades")
        if producto in incorporados and q and any(numero(f['IPR_VAL'], 'IPR_VAL') for f in fs):
            raise R.Rechazo('P1: apertura externa sin desglose de incorporación acreditado')
        aperturas[producto] = fs
        anterior[producto] = (per, orden, q, {str(f['IPR_ELE']): f['IPR_AVA'] for f in fs})
    # WIP requires a unique chain per product. Parallel closed processes are
    # independent, but an unidentified opening balance cannot be assigned.
    for per, ordenes in sorted(productores.items()):
        grupos = defaultdict(list)
        for orden in ordenes:
            if orden in objetos:
                grupos[str(objetos[orden].get("OBJ_PRO") or orden)].append(orden)
        for producto, ordenes_producto in grupos.items():
            ant = anterior.get(producto)
            tiene_wip = any(any(D(str(f["IPR_CAN"]))>0 for f in filas.get((per,o),[])) for o in ordenes_producto)
            if len(ordenes_producto)>1 and (tiene_wip or (ant and ant[2]>0)):
                raise R.Rechazo(f"P1 {per}/{producto}: procesos paralelos con WIP sin identificación de arrastre")
        for orden, salidas in ordenes.items():
            if orden not in objetos: continue
            obj = objetos[orden]; producto = str(obj.get("OBJ_PRO") or orden)
            iniciadas = numero(obj.get("OBJ_CAN") or 0, "OBJ_CAN")
            if not iniciadas.is_finite() or iniciadas < 0: raise R.Rechazo(f"P1 {orden}: OBJ_CAN inválido")
            terminadas = {q / ppt.get((producto, rec), D(1)) for rec,q in salidas.items()}
            if len(terminadas) > 1: raise R.Rechazo(f"P1 {orden}: T18 no coincide en unidades de proceso")
            term = terminadas.pop() if terminadas else D(0); fs = filas.get((per, orden), [])
            final = D(str(fs[0]["IPR_CAN"])) if fs else D(0)
            ant = anterior.get(producto)
            if ant and ant[0] == per: ant = None
            inicial = ant[2] if ant else D(0)
            if not inicial and not iniciadas: raise R.Rechazo(f"P1 {orden}: no hay unidades iniciales ni iniciadas")
            perdidas = inicial + iniciadas - term - final
            if perdidas < 0: raise R.Rechazo(f"P1 {orden}: flujo físico negativo")
            tasas = {numero(r.get("CMP_MERMA") or 0, "CMP_MERMA")/100 for r in tablas.get("COMPONENTE", []) if str(r.get("CMP_PRO")) == producto}
            if any(not t.is_finite() or not D(0) <= t <= D(1) for t in tasas): raise R.Rechazo(f"P1 {orden}: CMP_MERMA inválida")
            if perdidas and len(tasas) > 1: raise R.Rechazo(f"P1 {orden}: merma normal ambigua")
            normal = min(perdidas, iniciadas * next(iter(tasas), D(0)))
            conjuntos = []
            for rec, cantidad in sorted(salidas.items()):
                item = dict(codigo=rec, unidades=float(cantidad))
                if base == "VNR" and len(salidas) > 1: item["vnr"] = float(cantidad * _vnr_unitario(tablas, per, rec, emp))
                conjuntos.append(item)
            config = dict(objeto=obj, periodo=per, unidades=float(iniciadas), conjuntos=conjuntos, base=base, metodo=metodo,
                          flujo=dict(inicial=float(inicial), iniciadas=float(iniciadas), terminadas=float(term), final=float(final),
                                     perdida_normal=float(normal), perdida_anormal=float(perdidas-normal)),
                          avances_final={str(f["IPR_ELE"]): f.get("IPR_AVA") for f in fs},
                          avances_inicial=ant[3] if ant else {}, anterior=ant[:2] if ant else None, inv_inicial=[])
            if producto in incorporados:
                if metodo != 'PROMEDIO':
                    raise R.Rechazo('P1: incorporación solo en PROMEDIO')
                if final and config['avances_final'].get('MD') in (None, ''):
                    raise R.Rechazo('P1: incorporación necesita avance MD explícito')
                if inicial and config['avances_inicial'].get('MD') in (None, ''):
                    raise R.Rechazo('P1: incorporación necesita avance MD inicial explícito')
                config['avance_incorporado'] = True
            if ant and ant[0] == apertura:
                config['inv_inicial'] = [dict(f, IPR_OBJ=obj['OBJ_NUM']) for f in aperturas.pop(producto)]
                config['apertura_documentada'] = True
            configuracion.setdefault(per, {})[orden] = config
            anterior[producto] = (per, orden, final, config["avances_final"])
    if aperturas: raise R.Rechazo("P1 apertura: no existe proceso posterior para el saldo documentado")
    return configuracion


def _vnr_unitario(tablas, per, rec, emp):
    """NIC 2 / Oria: AVN_VNR unitario o tarifa neta vigente del periodo."""
    ajustes = [r for r in tablas["AJUSTE_VNR"] if str(r.get("AVN_PER")) == per
               and r.get("AVN_REC") == rec and r.get("AVN_EMP") in (None, "", emp)]
    tarifas = [r for r in tablas["TARIFA"] if str(r.get("TAR_PER")) == per
               and r.get("TAR_REC") == rec and r.get("TAR_TIPO") == "VNR"
               and r.get("TAR_EMP") in (None, "", emp)]
    if len(ajustes) == 1:
        vnr = D(str(ajustes[0]["AVN_VNR"]))
    elif not ajustes and len(tarifas) == 1:
        vnr = D(str(tarifas[0]["TAR_VAL"])) - D(str(tarifas[0].get("TAR_GAS") or 0))
    else:
        raise R.Rechazo(f"P1 proceso {per}/{rec}: VNR ausente o ambiguo")
    if not vnr.is_finite() or vnr <= 0:
        raise R.Rechazo(f"P1 proceso {per}/{rec}: VNR debe ser positivo")
    return vnr


def _previo(base, hv, vals, comp_ent, entradas, rc, productores, cz, altura, avisos, procesos):
    """previos para el motor: kardex con las entradas de componentes ya valuadas y composición de cada salida de componente."""
    filas = [dict(r, KDX_VAL=vals[c]) if (c := f"{r['KDX_EVE']}-{r['KDX_LIN']}-{r['ALMACEN']}") in vals else r
             for r in hv["(sin MCD) KARDEX"]]
    sim = V._simular({"(sin MCD) KARDEX": filas})
    valuacion, salidas, origen = [], {}, {}
    for (rec, alm), g in sim.items():                    # mismo orden y forma que valuacion_alg01 (V.calcular, solo SALIDA)
        for s in g["salidas"]:
            valuacion += [("SALIDA", s["cod"], "CU", float(s["cpu"])), ("SALIDA", s["cod"], "MONTO", float(s["monto"]))]
            if str(rec) not in rc: continue
            por, org = defaultdict(D), {}
            for k, m in (s["consumo"] or {}).items():
                ce = comp_ent.get(k) or {"MD": D(1)}       # entrada comprada o saldo inicial: es material
                tot = sum(ce.values(), D(0))
                fr = {b: v / tot for b, v in ce.items()} if tot else {"MD": D(1)}
                org[k] = {b: m * f for b, f in fr.items()}
                for b, v in org[k].items(): por[b] += v
            salidas[s["cod"]] = dict(por) if por else {"MD": s["monto"]}
            origen[s["cod"]] = org
    prev = dict(base, VALUACION_PROMEDIO=valuacion)
    if cz: prev["CAUSAS"] = cz
    prev["COMPONENTES"] = dict(
        RECURSOS=sorted(rc), LINEAS_ENTRADA=sorted({x["linea"] for x in entradas.values()}), SALIDAS=salidas, ORIGEN_SALIDA=origen,
        PRODUCTORES={p: {o: sorted(r.items()) for o, r in por.items()} for p, por in productores.items()},
        ENTRADAS={c: dict(x, valor=vals.get(c), composicion=dict(comp_ent.get(c, {}))) for c, x in entradas.items()},
        PROCESOS=procesos, ALTURA=dict(altura), AVISOS=list(dict.fromkeys(avisos)))
    return prev


# ------------------------------------------------------------------------------------------------------------ K8 · causas
def _por_minuto(unidad):
    u = str(unidad or "").strip().lower().rstrip(".")
    if u in ("min", "mins", "minuto", "minutos", "mn"): return 1.0
    if u in ("h", "hr", "hrs", "hora", "horas", "hh", "h-h", "hh-mm", "hora-hombre", "horas-hombre"): return 1 / 60
    return None


def causas(libro):
    """K8 · M33: {(periodo, criterio, orden): cantidad con causa registrada}, solo para órdenes con estándar ESTIMADO (EST_E).
    Fuente: PARADA (T18.4) con causa (PDA_CIN) que no sea normal del proceso (CAUSA_INEF.CIN_DESTINO = CIF). Los minutos se
    pasan a la unidad del criterio (CRI_UNI: minutos u horas). Si la orden tiene varios criterios EST_E, la parada se reparte en
    proporción al exceso (real − estimado) de cada uno; si ninguno excede, en proporción a lo real."""
    t = _leer(libro, ["MEDIDA", "PARADA", "CAUSA_INEF", "CRITERIO", "EMPRESA"])
    est_e = [m for m in t["MEDIDA"] if str(m.get("MED_NIVEL") or "").strip().upper() == "EST_E"]
    if not est_e or not t["PARADA"]: return {}
    emp = (t["EMPRESA"] or [{}])[0].get("EMP_COD")
    normal = {str(c["CIN_COD"]) for c in t["CAUSA_INEF"] if str(c.get("CIN_DESTINO") or "").strip().upper() == "CIF"}
    minutos = defaultdict(float)
    for p in t["PARADA"]:
        if p.get("PDA_EMP") not in (None, "", emp) or not p.get("PDA_OBJ") or p.get("PDA_CIN") in (None, ""): continue
        if str(p["PDA_CIN"]) in normal: continue
        minutos[(str(p.get("PDA_PER")), str(p["PDA_OBJ"]))] += float(p.get("PDA_MIN") or 0)
    med = [m for m in t["MEDIDA"] if m.get("MED_EMP") in (None, "", emp)]
    real = defaultdict(float)
    for m in med:
        if str(m.get("MED_NIVEL") or "").upper() == "OBJ": real[(str(m["MED_PER"]), str(m["MED_CRIT"]), str(m["MED_DEST"]))] += float(m.get("MED_CAN") or 0)
    uni = {str(c["CRI_COD"]): c.get("CRI_UNI") for c in t["CRITERIO"]}
    out = {}
    for (per, ot), mins in sorted(minutos.items()):
        crits = []
        for m in est_e:
            if str(m["MED_PER"]) == per and str(m["MED_DEST"]) == ot and m.get("MED_EMP") in (None, "", emp):
                f = _por_minuto(uni.get(str(m["MED_CRIT"])))
                if f is not None: crits.append((str(m["MED_CRIT"]), real.get((per, str(m["MED_CRIT"]), ot), 0.0), float(m.get("MED_CAN") or 0), f))
        pesos = [max(q - s, 0.0) for _, q, s, _ in crits]
        if not sum(pesos): pesos = [q for _, q, _, _ in crits]
        W = sum(pesos)
        for (c, _, _, f), w in zip(crits, pesos):
            if W and w: out[(per, c, ot)] = mins * f * w / W
    return out


# ------------------------------------------------------------------------------------------------------------ K2 · traza heredada
def heredar(lineas, prev, h, emp, periodo, corridas=None, _prof=0):
    """Abre cada tramo raíz que viene de un componente (P1 desde un recurso REC_COMP) en los tramos de la orden que lo produjo:
    sus elementos (MD/PD/SD/CIF) y sus actividades de origen, escalados a lo consumido. El tramo del consumo queda como
    conector (raiz=False) y los heredados (heredada=True) toman su lugar como raíz: Σ raíz sigue siendo igual al elemento.
    Varios niveles: se aplica de nuevo sobre la traza del componente. Lo que vino de una compra o del saldo inicial del
    componente se queda como material (raíz)."""
    comp = prev.get("COMPONENTES") or {}
    rc = set(comp.get("RECURSOS") or ())
    if not rc or not any(l["raiz"] and (l["etapa"] == "IPR" or (l["etapa"] == "P1" and l["origen"] in rc)) for l in lineas): return lineas
    if _prof > 30: raise R.Rechazo("K2: la traza heredada no termina (revise la estructura de componentes)")
    corridas = {} if corridas is None else corridas

    def corrida(p):
        if p not in corridas: corridas[p] = R.correr(h, dict(PER=p, EMP=emp), prev)
        return corridas[p]
    org = corrida(periodo)[2].get("origen_componentes") or {}
    entradas = comp.get("ENTRADAS") or {}
    out = []
    for l in lineas:
        if l["raiz"] and l["etapa"] == "IPR":
            anterior = l["periodo_anterior"]
            if l['criterio'] == 'APERTURA_DOCUMENTADA':
                out.append(dict(l, hechos_fuente=[f"INV_PROCESO:{anterior}/{l['origen']}/{l['elemento']}"]))
                continue
            sub = R.trazar(h, dict(PER=anterior, EMP=emp), prev, "OBJETO", l["origen"], l["elemento"], corrida=corrida(anterior))
            sub = heredar(sub, prev, h, emp, anterior, corridas, _prof+1)
            total = sum((x["monto_atribuido"] for x in sub if x["raiz"]), D(0))
            if not total: raise R.Rechazo("K2: inventario inicial sin origen valorizado")
            out.append(dict(l, raiz=False))
            out.extend(dict(x, monto_atribuido=x["monto_atribuido"]*l["monto_atribuido"]/total,
                            heredada=True, periodo_componente=anterior) for x in sub)
            continue
        if not (l["raiz"] and l["etapa"] == "P1" and l["origen"] in rc):
            out.append(l); continue
        b, nat = R.separar(l["elemento"])
        pool = org.get((l["origen"], l["destino"] if nat == "PERDIDA" else None)) or {}
        tot = sum((v.get(b, D(0)) for v in pool.values()), D(0))
        if not tot:
            out.append(l); continue
        out.append(dict(l, raiz=False, componente=l["origen"]))
        hijas = []
        for ent in sorted(pool):
            c = l["monto_atribuido"] * pool[ent].get(b, D(0)) / tot
            if c == 0: continue
            x = entradas.get(ent)
            ar_k = corrida(x["periodo"])[1] if x and x.get("orden") else []
            bruto = sum((a["monto"] for a in ar_k if a["etapa"] == "K1" and a["origen"] == x["orden"] and a["org_ele"] == b), D(0))
            if not bruto:                                 # comprado o saldo inicial: el componente es material
                hijas.append(dict(l, monto_atribuido=c, heredada=True, componente=l["origen"], entrada=ent)); continue
            entrada_total = sum((a["monto"] for a in ar_k if a["nivel"] == "OBJ" and a["destino"] == x["orden"] and a["elemento"] == b), D(0))
            sub = R.trazar_aristas(ar_k, {(("OBJ", x["orden"]), b): bruto / entrada_total})
            sub = heredar(sub, prev, h, emp, x["periodo"], corridas, _prof + 1)
            k = c / bruto
            for s_ in sub:
                hijas.append(dict(s_, monto_atribuido=s_["monto_atribuido"] * k, heredada=True,
                                  componente=s_.get("componente") or l["origen"], orden_componente=s_.get("orden_componente") or x["orden"],
                                  periodo_componente=s_.get("periodo_componente") or x["periodo"], via=l["origen"], consumido_en=l["destino"]))
        out += hijas
    return out


def mayor_residuo(brutos, objetivo=None):
    """K2-2: redondeo por mayor fracción descartada, sin perder céntimos."""
    from decimal import ROUND_FLOOR
    if not brutos: return {}
    cent = D("0.01")
    publicados = {k: v.quantize(cent, rounding=ROUND_FLOOR) for k,v in brutos.items()}
    objetivo = R.red(sum(brutos.values(), D(0))) if objetivo is None else objetivo
    pasos = int((objetivo-sum(publicados.values(), D(0)))/cent)
    orden = sorted(brutos, key=lambda k: (-(brutos[k]-publicados[k]), str(k)))
    if pasos < 0 or pasos > len(orden):
        raise R.Rechazo("K2: objetivo de redondeo incompatible con los tramos")
    for k in orden[:pasos]: publicados[k] += cent
    return publicados


# ------------------------------------------------------------------------------------------------------------ contrato
def _f(x, n=2): return round(float(x), n)


def publicar(prev, periodo, corrida, kardex, nom, objetos_info, hechos=None, emp=None):
    """Sección «componentes» del contrato (K1): órdenes que produjeron componentes en el periodo (costo completo, costo
    unitario y composición), consumos de cada orden padre (abiertos por elemento), existencias y avisos."""
    comp = prev.get("COMPONENTES")
    if not comp: return None
    _, aristas, res = corrida
    altura = comp.get("ALTURA") or {}; nivel = comp.get("NIVEL") or {}
    pro = {o: str(v.get("OBJ_PRO") or o) for o, v in objetos_info.items()}
    ordenes = []
    for cod, x in comp["ENTRADAS"].items():
        if x["periodo"] != periodo: continue
        ce = x.get("composicion") or {}; v = x.get("valor") or D(0)
        ordenes.append(dict(orden=x["orden"], producto=pro.get(x["orden"], x["orden"]), recurso=x["recurso"], recurso_nombre=nom.get(x["recurso"], x["recurso"]),
                            entrada=cod, nivel=nivel.get(pro.get(x["orden"]), 1),
                            orden_calculo=altura.get(pro.get(x["orden"]), 0), cantidad=float(x["cantidad"]), costo=_f(v),
                            costo_unitario=_f(v / x["cantidad"], 6) if x["cantidad"] else 0.0,
                            md=_f(ce.get("MD", 0)), mod=_f(ce.get("PD", 0) + ce.get("SD", 0)), cif=_f(ce.get("CIF", 0)),
                            valor_provisional_libro=x.get("provisional")))
    cons = defaultdict(lambda: defaultdict(D))
    rc = set(comp["RECURSOS"])
    for a in aristas:
        if a["etapa"] == "P1" and a["org_tipo"] == "REC" and a["origen"] in rc and a["nivel"] == "OBJ":
            cons[(a["destino"], a["origen"])][R.separar(a["elemento"])[0]] += a["monto"]
    consumos = []
    corridas = {periodo: corrida}
    for (o, recurso), v in sorted(cons.items()):
        publicados = mayor_residuo(dict(v))
        fila = dict(orden=o, recurso=recurso, recurso_nombre=nom.get(recurso, recurso),
                    md=_f(publicados.get("MD", 0)), mod=_f(publicados.get("PD", 0)+publicados.get("SD", 0)),
                    cif=_f(publicados.get("CIF", 0)), importe=_f(sum(publicados.values(), D(0))),
                    elementos={e:float(m) for e,m in publicados.items()})
        if hechos is not None:
            # El reparto P1 usa el fondo valorizado del período por recurso.
            # No confundirlo con identificación física de lotes ni con todas
            # las OT que fabricaron el mismo recurso en este mes.
            origenes = set()
            pools = res.get("origen_componentes", {})
            for a in aristas:
                if a["etapa"] != "P1" or a["origen"] != recurso or a["destino"] != o:
                    continue
                base, naturaleza = R.separar(a["elemento"])
                pool = pools.get((recurso, o if naturaleza == "PERDIDA" else None), {})
                origenes.update(ent for ent, montos in pool.items() if montos.get(base, D(0)))
            fila["origenes_valorizados"] = []
            for ent in sorted(origenes):
                entrada = comp["ENTRADAS"].get(ent)
                fila["origenes_valorizados"].append(dict(
                    entrada=ent, orden=entrada["orden"] if entrada else None,
                    periodo=entrada["periodo"] if entrada else None))
            traza = []
            for e, objetivo in publicados.items():
                seleccion = [a for a in aristas if a["etapa"] == "P1" and a["origen"] == recurso and a["destino"] == o and R.separar(a["elemento"])[0] == e]
                lineas = [dict(etapa=a["etapa"], origen=recurso, destino=o, elemento=a["elemento"], criterio=a["criterio"],
                              cantidad_destino=a["medida"], total_criterio=a["total"], tasa=a["monto"]/a["medida"] if a["medida"] else D(0),
                              monto_atribuido=a["monto"], raiz=True) for a in seleccion]
                lineas = heredar(lineas, prev, hechos, emp, periodo, corridas)
                raices = {i:l["monto_atribuido"] for i,l in enumerate(lineas) if l["raiz"]}
                pub = mayor_residuo(raices, objetivo)
                for i,l in enumerate(lineas):
                    traza.append(dict(elemento=e, origen=l["origen"], destino=l["destino"], etapa=l["etapa"],
                                      raiz=l["raiz"], monto=float(pub.get(i,R.red(l["monto_atribuido"]))),
                                      heredada=bool(l.get("heredada")), periodo_componente=l.get("periodo_componente")))
            fila["traza"] = traza
        consumos.append(fila)
    exist = []
    for r_ in sorted(rc):
        fil = [k for k in kardex or [] if k["material"] == r_]
        if fil: exist.append(dict(recurso=r_, recurso_nombre=nom.get(r_, r_), cantidad=fil[-1]["saldo_cantidad"], importe=fil[-1]["saldo_importe"]))
    return dict(ordenes=ordenes, consumos=consumos, existencias=exist, niveles=dict(sorted(nivel.items())), orden_calculo=dict(sorted(altura.items())),
                transferido=_f(sum((a["monto"] for a in aristas if a["etapa"] == "K1"), D(0))), avisos=list(comp.get("AVISOS") or []))


def estandar(corrida):
    """Sección «estandar» del contrato (K8): por actividad (origen), criterio y orden: real, estándar, efectivo, tasa,
    lo que va al producto, la ineficiencia y el error de estimación (EST_E, se queda en la orden)."""
    _, aristas, res = corrida
    out = []
    for g in res.get("estandar") or []:
        tasa = (g["producto"] + g["ineficiencia"]) / g["real"] if g["real"] else D(0)
        out.append(dict(origen=g["origen"], criterio=g["criterio"], orden=g["orden"], nivel=g["nivel"],
                        sustentado=g["nivel"] == "EST", real=float(g["real"]), estandar=float(g["estandar"]), causada=float(g["causada"]),
                        efectivo=float(g["efectivo"]), tasa=_f(tasa, 6), producto=_f(g["producto"]), ineficiencia=_f(g["ineficiencia"]),
                        error_estimacion=_f((g["efectivo"] - g["estandar"]) * tasa) if g["nivel"] == "EST_E" else 0.0,
                        capacidad=float(g["capacidad"]), uso_total=float(g["uso_total"])))
    return out


def identidad_estandar(corrida):
    """K8 · M31: por cada origen con estándar, tasa × capacidad = producto + ineficiencia + ocio (sin CAP, capacidad = uso real)."""
    _, aristas, res = corrida
    filas = []
    for org, crit in sorted({(g["origen"], g["criterio"]) for g in res.get("estandar") or []}):
        g0 = next(g for g in res["estandar"] if g["origen"] == org and g["criterio"] == crit)
        base = max(g0["capacidad"], g0["uso_total"])
        tasa = g0["costo_origen"] / base if base else D(0)
        sal = [a for a in aristas if a["origen"] == org and a["org_tipo"] != "REC" and a["etapa"] not in ("K1",)]
        if g0.get("excluye_cif"): sal = [a for a in sal if a["org_ele"] != "CIF"]
        prod = sum((a["monto"] for a in sal if a["naturaleza"] == "NORMAL"), D(0))
        inef = sum((a["monto"] for a in sal if a["naturaleza"] == "INEF"), D(0))
        ocio = sum((a["monto"] for a in sal if a["naturaleza"] == "OCIO"), D(0))
        filas.append(dict(origen=org, criterio=crit, tasa=_f(tasa, 6), capacidad=float(base), tasa_x_capacidad=_f(tasa * base),
                          producto=_f(prod), ineficiencia=_f(inef), ocio=_f(ocio)))
    return filas

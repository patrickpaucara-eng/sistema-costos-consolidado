# -*- coding: utf-8 -*-
"""MÉTODO · REPARTO_ETAPAS (ARQUITECTURA_V4_1 §7.4, §7.5 ALG-04, §7.11 trazar/ALG-11, §7.12 ALG-09).
Un solo mecanismo de asignación por etapas para todo elemento de costo:
  P1 MD, P2 PD, P3 SD  → OBJETO o ACTIVIDAD (P2 también INEF)
  P4A IND → CENTRO o ACTIVIDAD · P4B APR → PRO · P4D CENTRO DE ACTIVIDAD → ACTIVIDAD
  P4E ACTIVIDAD → ACTIVIDAD escalonado (Estratégica → Apoyo/Operativa; Apoyo → Operativa) · P4C PRO/ACTIVIDAD → OBJETO
  P5 ADM → OBJETO · P6 VTA → OBJETO · P7 FIN → OBJETO
Modelos ABC de Oria (GE704W sem. 07) como DATOS, no como programas: Modelo 1 EC→AC→OC (P4A a actividades, P4C);
Modelo 2 EC→CA→AC→OC (P4A a centros, P4D, P4C); Modelo 3 escalonado EC→CA→ACE→ACA→ACO→OC (P4A, P4D, P4E, P4C), con
los costos directos que pueden entrar a la actividad operativa (P1-P3 a ACT). El nivel de la actividad (ACT_NIVEL: E, A, O;
vacío = O) ordena el escalonado: una actividad solo entrega a niveles inferiores, nunca hacia atrás ni entre pares.
NATURALEZA DEL COSTO (punto 1 del plan, 23-nov): cada monto viaja con su naturaleza en la clave del elemento:
  «MD» = NORMAL · «MD|PERDIDA» = merma en exceso del estándar (va a la orden que la causó, criterio CAUSANTE)
  «PD|OCIO» = capacidad no usada del origen (MEDIDA nivel CAP): se queda en el origen y baja por la misma cadena, con el mismo
  inductor o con el criterio propio del libro (REGLA_REPARTO etapa OCIO). El motor NO decide si es costo o gasto: lo decide la
  síntesis (resultados.POLITICA_NATURALEZA). Invariante: Σ recursos = Σ llegado a objetos, por naturaleza y en total.
  «PD|INEF» = ineficiencia (K8, M31/M33): con MEDIDA EST/EST_E de la orden, a la orden va estándar × tasa y (real − estándar) × tasa
  viaja con esta etiqueta. Identidad: tasa × capacidad = producto + ineficiencia + ocio.
COMPONENTES (K1, 29-nov): si previos trae COMPONENTES, la orden que produjo un componente pasa su costo de producción NORMAL
(MD, PD, SD, CIF) a existencias del recurso componente (etapa K1, nivel INV) y la orden padre lo consume por P1 con la
composición por elemento que trae el kardex (traza heredada, K2). El orden por niveles lo arma reyna_local.niveles.
Monto del destino = monto del origen × medida del destino / Σ medidas (Decimal). El elemento viaja con el monto
(MD, PD, SD, CIF, GAD, GVT). Estado en memoria; orden por código; I1 por etapa; I8 y R-53 detienen el cálculo.
Publicación con ALG-09 (2 decimales, residuo al mayor bruto; empate, menor código)."""
from decimal import Decimal as D, ROUND_HALF_UP, getcontext
from collections import OrderedDict, defaultdict
from reyna_local.flujo import valor_linea, LineaSinValor

getcontext().prec = 28
PENDIENTE = False
REDONDEO = "ALG-09"   # V4.1 §4.3: calcular() entrega valores internos; se redondean al publicar
FICHA = dict(nombre="REPARTO_ETAPAS", version="2.0", vigente_desde="2026-01-01", eje="REPARTO", objetivo="REAL",
    que_hace="Asigna todo elemento de costo por etapas (P1 a P6) a objetos con la matriz de configuración (REGLA_REPARTO + MEDIDA)",
    formula="destino = origen × medida(destino) / Σ medidas; el elemento viaja con el monto; ALG-09 al publicar",
    fuente="ARQUITECTURA_V4_1 ALG-04; Oria (2026) procesos P1-P6 y ABC; Horngren caps. 4 y 15; NIC 2 §13",
    supuestos="Medidas del periodo cargadas; un criterio vigente por (etapa, origen); costo de material valorizado por el eje VALUACION",
    limites="Directo, escalonado y recíproco salen de los datos: sin servicios entre pares es directo/escalonado; con servicios "
            "entre pares del mismo nivel (P4B centros de apoyo, P4E actividades) se resuelve el recíproco exacto")
CONSUME = {
    "(sin MCD) REGLA_REPARTO": ["ETAPA", "ORIGEN", "CRITERIO", "DESDE"],
    "(sin MCD) MEDIDA": ["PERIODO", "EMPRESA", "CRITERIO", "NIVEL", "DESTINO", "CANTIDAD"],
    "(sin MCD) LINEA": ["EVENTO", "NUMERO", "RECURSO", "CANTIDAD", "COSTO_UNITARIO_DOCUMENTO", "LIN_MTO"],
    "EVENTO": ["NUMERO", "PERIODO", "EMPRESA", "OBJETO", "CENTRO"],
    "RECURSO": ["CODIGO", "TIPO_RECURSO"],
    "(sin MCD) TIPO_RECURSO": ["CODIGO", "ELEMENTO_COSTO"],
    "CENTRO": ["CODIGO", "EMPRESA", "TIPO"],
    "(sin MCD) OBJETO": ["NUMERO", "EMPRESA", "TIPO"],
    "ACTIVIDAD": ["CODIGO", "NIVEL"],
    "PERIODO": ["CODIGO", "EMPRESA", "INICIO"],
}
DEPENDE_DE = {"VALUACION_PROMEDIO": [("SALIDA", "MONTO")]}
PARAMETROS = [dict(id="PER", etq="Periodo", tipo="texto"), dict(id="EMP", etq="Empresa", tipo="texto")]
ENTREGA = {"OBJETO": ["MD", "PD", "SD", "CIF", "GAD", "GVT", "GFI", "PERDIDA", "OCIO", "INEF"],
           "CENTRO": ["COSTO_PROPIO", "RECIBIDO", "CIF_RECIBIDO", "DISTRIBUIDO", "OCIO"], "ACTIVIDAD": ["COSTO"],
           "ORIGEN": ["ELEMENTO", "MONTO", "MEDIDA_TOTAL", "CRITERIO", "CPU_CIERRE", "PRECIO_ULTIMA_COMPRA"], "ARISTA": ["ELEMENTO", "MEDIDA", "MONTO"],
           "RECURSO": ["INEF"]}

ETAPAS = ["P1", "P2", "P3", "P4A", "P4B", "P4D", "P4E", "P4C", "P5", "P6", "P7", "K1"]   # K1: liquidación de componentes; P7 FIN → OBJETO (mono, D-9: financieros por capa)
# Pasadas de ejecución: P4E corre dos veces (primero las estratégicas, luego las de apoyo) para que el escalonado
# reparta también lo que el apoyo recibió de la estratégica.
PASES = ["P1", "P2", "P3", "P4A", "P4B", "P4D", ("P4E", "E"), ("P4E", "A"), "P4C", "P5", "P6", "P7"]
NIVEL_ACT = {"E": 0, "A": 1, "O": 2}          # Estratégica, Apoyo, Operativa (Oria, Modelo 3)
ELEM = {"MD": "MD", "MAT": "MD", "PD": "PD", "MOD": "PD", "SD": "SD", "IND": "IND"}
ELEM_ETAPA = {"MD": "P1", "PD": "P2", "SD": "P3", "IND": "P4A"}
CENTS = D("0.01")
NATURALEZAS = ("NORMAL", "PERDIDA", "OCIO", "INEF")
# K8 (M31/M33): MEDIDA con nivel EST (estándar sustentado) o EST_E (estimado) por orden y criterio. No son destinos del reparto:
# fijan el trabajo efectivo que va a la orden. Sin filas EST la orden recibe lo real (nada cambia).
NIVELES_ESTANDAR = ("EST", "EST_E")
NO_DESTINO = ("CAP",) + NIVELES_ESTANDAR
PROD_BASE = ("MD", "PD", "SD", "CIF")             # costo de producción: lo que la liquidación de un componente pasa a existencias (K1)


def _es_destino(k):
    """Una MEDIDA es destino del reparto salvo la capacidad (CAP) y el estándar (EST, EST_E)."""
    return k[0] not in NO_DESTINO


def etiqueta(base, naturaleza):
    """«MD» + NORMAL → «MD»; «MD» + PERDIDA → «MD|PERDIDA»."""
    return base if naturaleza == "NORMAL" else f"{base}|{naturaleza}"


def separar(clave):
    """«MD|PERDIDA» → («MD», «PERDIDA»); «MD» → («MD», «NORMAL»)."""
    b, _, n = str(clave).partition("|")
    return b, (n or "NORMAL")


class Rechazo(ValueError):
    """Condición que detiene el cálculo (I1, I8, R-52, R-53): nunca se imputa en silencio."""


def _d(x):
    return D(repr(float(x))) if isinstance(x, float) else D(str(x if x not in (None, "") else 0))


def red(x):
    return x.quantize(CENTS, rounding=ROUND_HALF_UP)


def alg09(brutos):
    """ALG-09: {destino: Decimal bruto} → {destino: Decimal publicado}. Σ publicados = red(Σ brutos) exacto."""
    if not brutos: return {}
    pub = {k: red(v) for k, v in brutos.items()}
    r = red(sum(brutos.values())) - sum(pub.values())
    orden = sorted(brutos, key=lambda k: (-brutos[k], str(k)))
    paso = CENTS if r > 0 else -CENTS
    i = 0
    while r != 0:
        k = orden[i % len(orden)]
        if pub[k] + paso >= 0 or paso > 0:
            pub[k] += paso; r -= paso
        i += 1
        if i > 10 * len(orden) + 1000: raise Rechazo("ALG-09: residuo no distribuible")
    return pub


def _contexto(hechos, per, emp):
    tre = {r["CODIGO"]: ELEM.get(str(r["ELEMENTO_COSTO"]), None) for r in hechos["(sin MCD) TIPO_RECURSO"]}
    ele = {r["CODIGO"]: tre.get(r["TIPO_RECURSO"]) for r in hechos["RECURSO"]}
    cen = {r["CODIGO"]: str(r["TIPO"]) for r in hechos["CENTRO"] if r["EMPRESA"] == emp}
    obj = {r["NUMERO"]: str(r["TIPO"]) for r in hechos["(sin MCD) OBJETO"] if r["EMPRESA"] == emp}
    act = {r["CODIGO"]: nivel_actividad(r.get("NIVEL"), r["CODIGO"]) for r in hechos["ACTIVIDAD"]}
    p = next((r for r in hechos["PERIODO"] if r["CODIGO"] == per and r["EMPRESA"] == emp), None)
    if not p: raise Rechazo(f"No existe el periodo {per} de la empresa {emp}")
    ini = int(p["INICIO"])
    reglas = {}
    for r in sorted(hechos["(sin MCD) REGLA_REPARTO"], key=lambda r: (str(r["ETAPA"]), str(r["ORIGEN"]), int(r["DESDE"] or 0))):
        if int(r["DESDE"] or 0) <= ini: reglas[(str(r["ETAPA"]), str(r["ORIGEN"]))] = str(r["CRITERIO"])   # la vigente: mayor DESDE ≤ inicio
    med = defaultdict(OrderedDict)
    for r in hechos["(sin MCD) MEDIDA"]:
        if r["PERIODO"] == per and r["EMPRESA"] == emp:
            med[str(r["CRITERIO"])][(str(r["NIVEL"]), str(r["DESTINO"]))] = med[str(r["CRITERIO"])].get((str(r["NIVEL"]), str(r["DESTINO"])), D(0)) + _d(r["CANTIDAD"])
    eventos = {r["NUMERO"]: r for r in hechos["EVENTO"] if r["PERIODO"] == per and r["EMPRESA"] == emp}
    return ele, cen, obj, act, reglas, med, eventos


def _clave(evento, numero):
    n = lambda v: str(int(v)) if isinstance(v, float) and v == int(v) else str(v)
    return f"{n(evento)}-{n(numero)}"


def _origenes(hechos, previos, ele, eventos):
    """Montos de origen por (etapa, recurso) y consumos implícitos (criterio CONSUMO) por destino."""
    monto = defaultdict(D); consumo = defaultdict(lambda: defaultdict(D)); directo_cen = defaultdict(D)
    perdida = defaultdict(lambda: [D(0), D(0)])            # (recurso, orden, elemento) → [monto, cantidad en exceso]
    comp = previos.get("COMPONENTES") or {}
    entradas_comp = set(comp.get("LINEAS_ENTRADA") or ())   # K1: la línea que registra la producción del componente no es consumo
    sal_comp = comp.get("SALIDAS") or {}                   # K1: salida del kardex → {elemento: monto} (composición heredada)
    org_comp = comp.get("ORIGEN_SALIDA") or {}             # K2: salida → {entrada: {elemento: monto}}
    monto_comp = defaultdict(lambda: defaultdict(D))      # recurso componente → {elemento: monto normal}
    origen_comp = defaultdict(lambda: defaultdict(lambda: defaultdict(D)))   # (recurso, orden|None) → {entrada: {elemento: monto}}
    val = {}
    repetidas = set()
    exceso = {str(k): v for k, v in (previos.get("EXCESO") or {}).items()}   # merma en exceso: naturaleza PERDIDA (NIC 2 §16 a)
    for t, k, c, v in (previos.get("VALUACION_PROMEDIO") or []):
        if t == "SALIDA" and c == "MONTO":
            if str(k) in val: repetidas.add(str(k))
            val[str(k)] = _d(v)
    for r in hechos["(sin MCD) LINEA"]:
        ev = eventos.get(r["EVENTO"])
        if not ev: continue
        e = ele.get(r["RECURSO"])
        if e is None: continue
        rec, obj, cen = str(r["RECURSO"]), ev["OBJETO"], ev["CENTRO"]
        if e == "MD":
            if not obj: continue          # entradas al almacén (sin OT); una salida de MD sin OT la rechaza K0 (R-51)
            if entradas_comp and _clave(r["EVENTO"], r["NUMERO"]) in entradas_comp: continue   # K1: entrada de producción
            clave = _clave(r["EVENTO"], r["NUMERO"])
            coincidencias = [kk for kk in val if kk.startswith(clave + "-")]
            if not coincidencias:
                raise Rechazo(f"P1: la salida {clave} de {rec} no tiene valorización (eje VALUACION)")
            if len(coincidencias) != 1 or coincidencias[0] in repetidas:
                raise Rechazo(f"P1 {rec}: salida {clave} con valorización ambigua por almacén")
            k = coincidencias[0]
            raw = r.get("CANTIDAD")
            raw_x = exceso.get(clave, D(0))
            if any(v is None or isinstance(v, bool) or str(v).strip() == "" for v in (raw, raw_x)):
                raise Rechazo(f"P1 {rec}: cantidad/exceso ausente o inválido")
            try:
                q, x = _d(raw), _d(raw_x)
            except (ValueError, ArithmeticError):
                raise Rechazo(f"P1 {rec}: cantidad/exceso inválido") from None
            if not q.is_finite() or not x.is_finite() or q < 0 or x < 0 or x > q:
                raise Rechazo(f"P1 {rec}: cantidad/exceso inválido")
            if not val[k].is_finite() or (q == 0 and val[k] != 0):
                raise Rechazo(f"P1 {rec}: valorización inválida para el consumo")
            parte = (q - x) / q if q and x else D(1)
            consumo[rec][("OBJ", str(obj))] += q - x
            if k in sal_comp:             # K1: el componente llega abierto en sus elementos (MD, PD, SD, CIF) del periodo de producción
                tot = sum(sal_comp[k].values(), D(0))
                fr = {b: v / tot for b, v in sal_comp[k].items() if v} if tot else {"MD": D(1)}
                for b, f in sorted(fr.items()):
                    monto_comp[rec][b] += val[k] * parte * f
                    if x: perdida[(rec, str(obj), b)][0] += (val[k] - val[k] * parte) * f; perdida[(rec, str(obj), b)][1] += x * f
                for ent, por in (org_comp.get(k) or {}).items():
                    for b, v in por.items():
                        origen_comp[(rec, None)][ent][b] += v * parte
                        if x: origen_comp[(rec, str(obj))][ent][b] += v - v * parte
                continue
            monto[("P1", rec)] += val[k] * parte
            if x: perdida[(rec, str(obj), "MD")][0] += val[k] - val[k] * parte; perdida[(rec, str(obj), "MD")][1] += x
        else:
            try:                                  # C38-2: regla única del valor de la línea (monto; si no, cantidad × costo unitario)
                m = valor_linea(r, mto="LIN_MTO", can="CANTIDAD", cu="COSTO_UNITARIO_DOCUMENTO", eve="EVENTO", num="NUMERO", decimal=True, contraste=False)
            except LineaSinValor as ex:
                raise Rechazo(str(ex)) from None
            if e == "IND" and cen and not obj:
                directo_cen[(rec, str(cen))] += m       # K3: el documento ya identifica el centro
            else:
                monto[(ELEM_ETAPA[e], rec)] += m
                if obj: consumo[rec][("OBJ", str(obj))] += _d(r["CANTIDAD"])
    return monto, consumo, directo_cen, perdida, monto_comp, origen_comp


NIVELES = {"P1": {"OBJ", "ACT"}, "P2": {"OBJ", "ACT"}, "P3": {"OBJ", "ACT"}, "P4A": {"CEN", "ACT"}, "P4B": {"CEN"},
           "P4D": {"ACT"}, "P4E": {"ACT"}, "P4C": {"OBJ"}, "P5": {"OBJ"}, "P6": {"OBJ"}, "P7": {"OBJ"}}


def nivel_actividad(v, codigo=""):
    """E, A u O (vacío = O, la actividad operativa de los modelos 1 y 2). Otro valor detiene el cálculo."""
    n = str(v or "O").strip().upper()[:1] or "O"
    if n not in NIVEL_ACT: raise Rechazo(f"ACTIVIDAD {codigo}: nivel «{v}» no es E (estratégica), A (apoyo) ni O (operativa)")
    return n


def _elemento_llegada(etapa, elemento, nivel, dest, cen):
    """Elemento BASE con que llega el monto (la naturaleza la agrega quien llama)."""
    if etapa == "P4A":
        if nivel == "CEN" and cen.get(dest) == "ADM": return "GAD"
        if nivel == "CEN" and cen.get(dest) == "VTA": return "GVT"
        if nivel == "CEN" and cen.get(dest) == "FIN": return "GFI"      # gastos financieros (D-9): la síntesis decide si van al costo
        return "CIF"
    return elemento


def _validar_destinos(et, origen, crit, dest, lvl, act, cen, pares=True):
    """Reglas de destino de una etapa; se aplican igual al reparto normal y al criterio propio del ocio."""
    malos = [k for k in dest if k[0] not in NIVELES[et]]
    if malos: raise Rechazo(f"{et} {origen}: el criterio {crit} apunta a niveles no permitidos {sorted({k[0] for k in malos})}")
    if et == "P4A" and {k[0] for k in dest if dest[k]} >= {"CEN", "ACT"}:     # R-26: nunca a centros y actividades a la vez
        raise Rechazo(f"R-26 {et} {origen}: el criterio {crit} reparte a centros y a actividades a la vez (contaría el costo dos veces)")
    if any(k[1] == origen for k in dest): raise Rechazo(f"{et} {origen}: el criterio {crit} se reparte a sí mismo")
    if et == "P4E":                                          # escalonado: solo baja; entre pares del mismo nivel, recíproco
        malo = sorted(k[1] for k in dest if NIVEL_ACT[act.get(k[1], "O")] < NIVEL_ACT[lvl] + (0 if pares else 1))
        if malo: raise Rechazo(f"P4E {origen} (nivel {lvl}): el escalonado solo entrega a niveles inferiores; {', '.join(malo)} no lo son")
    if et == "P4B" and any(cen.get(k[1]) not in (("PRO", "APR") if pares else ("PRO",)) for k in dest):
        raise Rechazo(f"R-25: P4B {origen} reparte a un centro que no es productivo ni de apoyo")


def _reciproco(pares, dests):
    """Método recíproco (Horngren cap. 15; Oria: «el ideal y el mejor»). pares: orígenes del mismo nivel; dests: {par: {destino: peso}}.
    Resuelve X = propio + Pᵀ X y devuelve, por origen, pesos EFECTIVOS sobre destinos finales (sin pares) que suman 1:
    efectivo[j][k] = Σ_i N[j][i] · s[i][k], N = (I − P)⁻¹, P[j][i] = parte de j que va al par i. Sin servicios mutuos coincide con el
    escalonado; así la ruta del costo queda sin ciclos y el reparto conserva exacto."""
    idx = {p: i for i, p in enumerate(pares)}; n = len(pares)
    sh = {p: {k: v / sum(dests[p].values()) for k, v in dests[p].items()} for p in pares}
    M = [[(D(1) if i == j else D(0)) - (sh[pares[i]].get(pares[j], D(0))) for j in range(n)] + [D(1) if i == j else D(0) for j in range(n)] for i in range(n)]
    for c in range(n):                                       # Gauss-Jordan en Decimal
        f = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[f][c]) < D("1e-20"): raise Rechazo("Recíproco: los servicios entre pares forman un ciclo cerrado (nada sale a los destinos finales)")
        M[c], M[f] = M[f], M[c]; piv = M[c][c]; M[c] = [x / piv for x in M[c]]
        for r in range(n):
            if r != c and M[r][c] != 0:
                k = M[r][c]; M[r] = [a - k * b for a, b in zip(M[r], M[c])]
    N = [row[n:] for row in M]
    efectivo = {}
    for p in pares:
        acc = defaultdict(D)
        for q in pares:
            for k, v in sh[q].items():
                if k not in idx: acc[k] += N[idx[p]][idx[q]] * v
        efectivo[p] = OrderedDict(sorted((k, v) for k, v in acc.items() if v != 0))
    return efectivo


def _reciproco_detalle(et, lvl, pares, dests, propio):
    """C38-11: lo que el recíproco resolvió, para publicarlo. X = propio + Pᵀ X (Gauss-Jordan en Decimal); envío de i a k =
    X_i × fracción(i→k). Σ envíos a destinos finales = Σ propio (conserva)."""
    n = len(pares); idx = {p: i for i, p in enumerate(pares)}
    sh = {p: {k: v / sum(dests[p].values()) for k, v in dests[p].items()} for p in pares}
    A = [[(D(1) if i == j else D(0)) - sh[pares[j]].get(pares[i], D(0)) for j in range(n)] + [propio[pares[i]]] for i in range(n)]
    for c in range(n):
        f = max(range(c, n), key=lambda r: abs(A[r][c])); A[c], A[f] = A[f], A[c]; piv = A[c][c]; A[c] = [x / piv for x in A[c]]
        for r in range(n):
            if r != c and A[r][c] != 0:
                k = A[r][c]; A[r] = [x - k * y for x, y in zip(A[r], A[c])]
    X = {pares[i]: A[i][n] for i in range(n)}
    nombre = lambda nd: nd[1]
    centros = [dict(codigo=nombre(p), tipo=p[0], propio=float(red(propio[p])), reciproco=float(red(X[p]))) for p in pares]
    fracc, envios, ecuaciones = [], [], []
    for p in pares:
        for k, v in sorted(sh[p].items()):
            fracc.append(dict(origen=nombre(p), destino=k[1], destino_nivel=k[0], par=k in idx, fraccion=float(round(v, 6))))
            envios.append(dict(origen=nombre(p), destino=k[1], destino_nivel=k[0], par=k in idx, monto=float(red(X[p] * v))))
        terminos = " + ".join(f"{float(round(sh[q][p], 6)):g}·{nombre(q)}" for q in pares if p in sh[q])
        ecuaciones.append(f"{nombre(p)} = {float(red(propio[p])):,.2f}" + (f" + {terminos}" if terminos else ""))
    return dict(etapa=et, nivel=lvl, centros=centros, fracciones=fracc, envios=envios, ecuaciones=ecuaciones)


def correr(hechos, parametros, previos):
    """Ejecuta ALG-04 en memoria. Devuelve (saldos finales de OBJETO por elemento, aristas, resumen de centros)."""
    per, emp = parametros["PER"], parametros["EMP"]
    ele, cen, obj, act, reglas, med, eventos = _contexto(hechos, per, emp)
    comp = previos.get("COMPONENTES") or {}
    for rc in comp.get("RECURSOS") or ():                  # K1: el componente se consume como cualquier material (P1)
        ele[rc] = "MD"
    est = _estandares(med)                                 # K8: {criterio: {orden: (nivel, cantidad estándar)}}
    causas = {(str(c), str(o)): _d(v) for (p_, c, o), v in (previos.get("CAUSAS") or {}).items() if p_ == per}
    monto, consumo, directo_cen, perdida, monto_comp, origen_comp = _origenes(hechos, previos, ele, eventos)
    saldo = defaultdict(lambda: defaultdict(D))           # (tipo_nodo, codigo) → {elemento: Decimal}
    origen_ini = {}
    for (et, rec), m in monto.items():
        e = {"P1": "MD", "P2": "PD", "P3": "SD", "P4A": "IND"}[et]
        saldo[("REC", rec)][e] += m; origen_ini[("REC", rec)] = et
    for rec, por in sorted(monto_comp.items()):           # K1: el componente abierto en sus elementos (traza heredada, K2)
        for b, m in sorted(por.items()): saldo[("REC", rec)][b] += m
        origen_ini[("REC", rec)] = "P1"
    detalle_est = OrderedDict()                            # K8: (origen, criterio, orden) → detalle publicado
    aristas = []
    recibido = defaultdict(D); propio = defaultdict(D); distrib = defaultdict(D)
    for (rec, c), m in sorted(directo_cen.items()):
        e = _elemento_llegada("P4A", "IND", "CEN", c, cen)
        saldo[("CEN", c)][e] += m; propio[c] += m
        aristas.append(dict(etapa="K3", origen=rec, org_tipo="REC", org_ele="IND", destino=c, nivel="CEN", elemento=e, criterio="DOCUMENTO", medida=D(1), total=D(1), monto=m, naturaleza="NORMAL"))
    for (rec, o, b), (m, x) in sorted(perdida.items()):       # merma en exceso: directo a la orden que la causó (criterio CAUSANTE)
        if m == 0: continue
        le = etiqueta(b, "PERDIDA")
        saldo[("OBJ", o)][le] += m
        aristas.append(dict(etapa="P1", origen=rec, org_tipo="REC", org_ele=le, destino=o, nivel="OBJ", elemento=le,
                            criterio="CAUSANTE", medida=x, total=x, monto=m, naturaleza="PERDIDA"))
    ocio_gen = []; reciproco_pub = []; gasto_sin_actividad = []
    politicas = {k[2:4]+(v.get("elemento", "CIF"),): v for k,v in (previos.get("ABSORCION_CIF") or {}).items() if k[:2] == (emp, per)}
    traza_cif = {}
    for paso in PASES:
        et, lvl = paso if isinstance(paso, tuple) else (paso, None)
        if et in ("P1", "P2", "P3", "P4A"):
            nodos = [n for n in saldo if n[0] == "REC" and origen_ini.get(n) == et]
        elif et == "P4B":
            nodos = [n for n in saldo if n[0] == "CEN" and cen.get(n[1]) == "APR" and ("P4D", n[1]) not in reglas]   # el CA de apoyo del Modelo 3 va en P4D
        elif et == "P4D":
            nodos = [n for n in saldo if n[0] == "CEN" and (et, n[1]) in reglas]
        elif et == "P4E":
            nodos = [n for n in saldo if n[0] == "ACT" and act.get(n[1], "O") == lvl]
        elif et == "P4C":
            nodos = [n for n in saldo if (n[0] == "CEN" and cen.get(n[1]) == "PRO") or n[0] == "ACT"]
        elif et == "P5":
            nodos = [n for n in saldo if n[0] == "CEN" and cen.get(n[1]) == "ADM"]
        elif et == "P6":
            nodos = [n for n in saldo if n[0] == "CEN" and cen.get(n[1]) == "VTA"]
        else:
            nodos = [n for n in saldo if n[0] == "CEN" and cen.get(n[1]) == "FIN"]
        antes = sum(sum(v.values()) for v in saldo.values())
        recip = {}
        if et in ("P4B", "P4E"):                                # pares del mismo nivel que se prestan servicios → recíproco
            if et == "P4B": elig = [("CEN", c) for c, t in cen.items() if t == "APR" and (et, c) in reglas and ("P4D", c) not in reglas]
            else: elig = [("ACT", a) for a, nv in act.items() if nv == lvl and (et, a) in reglas]
            dd = {}
            for n in elig:
                c0 = reglas[(et, n[1])]
                dd[n] = OrderedDict(sorted((k, v) for k, v in med.get(c0, {}).items() if v > 0 and _es_destino(k)))
                _validar_destinos(et, n[1], c0, dd[n], lvl, act, cen)
            if any(k in dd for n in dd for k in dd[n]):
                recip = _reciproco(sorted(dd), dd)
                reciproco_pub.append(_reciproco_detalle(et, lvl, sorted(dd), dd, {n: sum(saldo[n].values(), D(0)) for n in dd}))
                for n in [x for x in recip if x not in nodos and any(saldo[x].values())]: nodos.append(n)
        for n in sorted(nodos, key=lambda n: (n[0], n[1])):
            tot_n = sum(saldo[n].values())
            if all(v == 0 for v in saldo[n].values()): continue      # revisión R01-1: un saldo mixto que suma cero también se reparte
            crit = reglas.get((et, n[1]))
            if crit is None: raise Rechazo(f"R-52: {et} {n[1]} tiene monto {red(tot_n)} y no tiene regla de reparto vigente")
            if crit == "CONSUMO":
                dest = OrderedDict(sorted((k, v) for k, v in consumo[n[1]].items() if v > 0))
            else:
                dest = OrderedDict(sorted((k, v) for k, v in med.get(crit, {}).items() if v > 0 and _es_destino(k)))
            _validar_destinos(et, n[1], crit, dest, lvl, act, cen)
            if et == "P1" and crit == "CONSUMO":
                m_con = med.get(crit, {})
                if ("CAP", n[1]) in m_con or any(
                    niv in NIVELES_ESTANDAR and ("OBJ", d) in dest for niv, d in m_con
                ):
                    raise Rechazo(f"P1 {n[1]}: CAP/EST CONSUMO sin ámbito dimensional acreditado")
            T_uso = sum(dest.values())                        # uso del inductor original (para la capacidad)
            crit_cap = crit                                  # R02: la capacidad se busca con el inductor original
            if n in recip: crit, dest = crit + "+RECIPROCO", recip[n]
            elif et in ("P4B", "P4E") and any(k[0] == n[0] and ((et == "P4B" and cen.get(k[1]) == "APR") or (et == "P4E" and act.get(k[1]) == lvl)) for k in dest):
                raise Rechazo(f"{et} {n[1]}: reparte a un par pero el par no tiene regla de reparto")
            T = sum(dest.values())
            if T == 0 and et == "P4C" and any(k[:2]==n for k in politicas):
                if n[0] == "CEN": distrib[n[1]] += tot_n
                for e, monto_ in sorted(saldo[n].items()):
                    if not monto_: continue
                    clave = (*n, e)
                    if clave not in politicas:
                        raise Rechazo("Bolsa sin actividad incluye elementos no clasificados: " + e)
                    from reyna_local.politica_cif import aplicar
                    try:
                        pol = aplicar(politicas[clave], saldo[n], T_uso, False)
                    except ValueError as exc:
                        raise Rechazo(str(exc)) from exc
                    traza_cif[clave] = pol
                    partes_gasto = ((pol["no_absorbido"], "OCIO"), (pol["variable_sin_actividad"]+pol["directo_sin_actividad"], "SIN_ACTIVIDAD"))
                    for importe, naturaleza in partes_gasto:
                        if not importe: continue
                        elemento = etiqueta(e, naturaleza)
                        destino = n[0] + ":" + n[1]
                        saldo[("GASTO", destino)][elemento] += importe
                        aristas.append(dict(etapa=et, origen=n[1], org_tipo=n[0], org_ele=e, destino=destino,
                            nivel="GASTO", elemento=elemento, criterio="SIN_TRABAJO_ACREDITADO", medida=D(0), total=D(0), monto=importe, naturaleza=naturaleza))
                    saldo[n][e] = D(0)
                    if pol["no_absorbido"]:
                        ocio_gen.append(dict(origen=n[1], org_tipo=n[0], etapa=et, criterio="CAP_NORMAL_DECLARADA",
                            capacidad=pol["normal_est"], usado=D(0), monto=pol["no_absorbido"], por_elemento={e:pol["no_absorbido"]}))
                    if partes_gasto[1][0]:
                        gasto_sin_actividad.append(dict(origen=n[1], org_tipo=n[0], elemento=e, monto=partes_gasto[1][0]))
                continue
            if T == 0: raise Rechazo(f"I8: {et} {n[1]} tiene monto {red(tot_n)} y su criterio {crit} suma cero")
            cap = med.get(crit_cap, {}).get(("CAP", n[1]), D(0))  # capacidad práctica del origen (MEDIDA nivel CAP)
            f_ocio = (cap - T_uso) / cap if cap > T_uso else D(0)  # parte del costo NORMAL que nadie usó (NIC 2 §13)
            c_ocio, dest_ocio = crit, dest
            if f_ocio and reglas.get(("OCIO", n[1])):              # criterio propio del ocio en el libro; si no, el mismo inductor
                c_ocio = reglas[("OCIO", n[1])]
                dest_ocio = OrderedDict(sorted((k, v) for k, v in med.get(c_ocio, {}).items() if v > 0 and _es_destino(k)))
                if not dest_ocio: raise Rechazo(f"OCIO {n[1]}: el criterio {c_ocio} no tiene destinos")
                _validar_destinos(et, n[1], c_ocio, dest_ocio, lvl, act, cen, pares=False)   # R01-3: el ocio solo baja (sin pares)
            politica_cif = None
            if et == "P4C" and (*n, "CIF") in politicas:
                from reyna_local.politica_cif import aplicar
                tiene_estandar = any(d in est.get(crit_cap, {}) for _, d in dest)
                try:
                    politica_cif = aplicar(politicas[(*n, "CIF")], saldo[n], T_uso, tiene_estandar)
                except ValueError as exc:
                    raise Rechazo(str(exc)) from exc
                traza_cif[(*n, "CIF")] = politica_cif
            if n[0] == "CEN": distrib[n[1]] += tot_n
            m_ocio = defaultdict(D)                               # ocio por elemento base de llegada
            for e in sorted(saldo[n]):
                m = saldo[n][e]
                if m == 0: continue
                base, nat = separar(e)
                partes = [(m, nat, dest, crit)]
                if politica_cif and e == "CIF":
                    no = politica_cif["no_absorbido"]
                    partes = [(m-no, "NORMAL", dest, crit), (no, "OCIO", dest, crit)]
                elif f_ocio and nat == "NORMAL":
                    partes = [(m - m * f_ocio, "NORMAL", dest, crit), (m * f_ocio, "OCIO", dest_ocio, c_ocio)]
                for mm, nn, dd, cc in partes:
                    if politica_cif and e == "CIF" and not mm: continue
                    TT = sum(dd.values())
                    for (niv, d), q in dd.items():
                        a = mm * q / TT
                        b_ll = _elemento_llegada(et, base, niv, d, cen)
                        le = etiqueta(b_ll, nn)
                        if nn == "OCIO" and nat == "NORMAL": m_ocio[separar(le)[0]] += a
                        if niv == "CEN":
                            (propio if et == "P4A" else recibido)[d] += a
                        trozos = [(a, le, q, nn)]
                        if nn == "NORMAL" and nat == "NORMAL" and niv == "OBJ" and d in est.get(crit_cap, {}) and not (politica_cif and e == "CIF"):
                            trozos = _partir_estandar(a, q, b_ll, le, est[crit_cap][d], causas.get((crit_cap, d), D(0)),
                                                      detalle_est, (n[1], crit_cap, d), T_uso, cap, tot_n - (politica_cif["total"] if politica_cif else D(0)))
                            if politica_cif: detalle_est[(n[1], crit_cap, d)]["excluye_cif"] = True
                        for aa, ll, qq, nz in trozos:
                            saldo[(niv, d)][ll] += aa
                            aristas.append(dict(etapa=et, origen=n[1], org_tipo=n[0], org_ele=e, destino=d, nivel=niv, elemento=ll, criterio=cc,
                                                medida=qq, total=TT, monto=aa, naturaleza=nz))
                saldo[n][e] = D(0)
            if politica_cif and m_ocio.get("CIF"):
                importe = m_ocio.pop("CIF")
                ocio_gen.append(dict(origen=n[1], org_tipo=n[0], etapa=et, criterio="CAP_NORMAL_DECLARADA",
                    capacidad=politica_cif["denominador"], usado=politica_cif["uso_est"],
                    monto=importe, por_elemento={"CIF": importe}))
            if m_ocio:
                ocio_gen.append(dict(origen=n[1], org_tipo=n[0], etapa=et, criterio=c_ocio, capacidad=cap, usado=T_uso,
                                     monto=sum(m_ocio.values(), D(0)), por_elemento=dict(m_ocio)))
        despues = sum(sum(v.values()) for v in saldo.values())
        if abs(despues - antes) > D("1e-12"): raise Rechazo(f"I1: la etapa {et} no conserva ({antes} → {despues})")
    if set(politicas) != set(traza_cif):
        raise Rechazo("Política CIF sin bolsa P4C correspondiente")
    detalle_procesos = {}
    inventario = _liquidar_componentes(saldo, aristas, (comp.get("PRODUCTORES") or {}).get(per) or {},
                                       (comp.get("PROCESOS") or {}).get(per) or {}, detalle_procesos)   # K1
    varados = [(n, sum(v.values())) for n, v in saldo.items() if n[0] in ("CEN", "ACT", "REC") and any(abs(x) > D("1e-12") for x in v.values())]
    if varados: raise Rechazo("R-53: monto varado en " + ", ".join(f"{n[1]} ({red(m)})" for n, m in sorted(varados)))
    final = {n[1]: dict(v) for n, v in saldo.items() if n[0] == "OBJ"}
    resumen = dict(propio=propio, recibido=recibido, distribuido=distrib, ocio=ocio_gen, reciproco=reciproco_pub)
    if traza_cif: resumen["absorcion_cif"] = list(traza_cif.values())
    if gasto_sin_actividad: resumen["gasto_sin_actividad"] = gasto_sin_actividad
    if est: resumen["estandar"] = list(detalle_est.values())
    if detalle_procesos: resumen["procesos"] = detalle_procesos
    if comp:
        resumen["inventario_componentes"] = inventario
        resumen["origen_componentes"] = {k: {e: dict(v) for e, v in por.items()} for k, por in origen_comp.items()}
    return final, aristas, resumen


def _estandares(med):
    """K8: {criterio: {orden: (EST | EST_E, cantidad)}} desde MEDIDA. Las dos marcas para la misma orden y criterio se rechazan."""
    est = defaultdict(dict)
    for crit, m in med.items():
        for (niv, d), q in m.items():
            if niv not in NIVELES_ESTANDAR: continue
            if d in est[crit] and est[crit][d][0] != niv:
                raise Rechazo(f"K8: la orden {d} tiene estándar sustentado (EST) y estimado (EST_E) para el criterio {crit}; deje uno")
            est[crit][d] = (niv, q)
    return {c: v for c, v in est.items() if v}


def _partir_estandar(a, q, base, le, nivel_est, causada, detalle, clave, uso, cap, tot):
    """K8 · M31/M33. a = parte normal de la orden con su uso real q. EST (sustentado): a la orden va estándar × tasa y
    (real − estándar) × tasa es ineficiencia (negativa = eficiencia). EST_E (estimado): a la orden va lo real menos lo que
    tiene causa registrada (PARADA); esa parte es ineficiencia y el resto de la diferencia es error de estimación (queda)."""
    nivel, s = nivel_est
    tasa = a / q
    if nivel == "EST":
        efectivo = s
    else:
        efectivo = q - min(max(causada, D(0)), q)
    std = tasa * efectivo
    trozos = [(std, le, efectivo, "NORMAL")]
    if q - efectivo != 0: trozos.append((a - std, etiqueta(base, "INEF"), q - efectivo, "INEF"))
    g = detalle.setdefault(clave, dict(origen=clave[0], criterio=clave[1], orden=clave[2], nivel=nivel, real=q, estandar=s,
                                       causada=causada if nivel == "EST_E" else D(0), efectivo=efectivo, uso_total=uso, capacidad=cap,
                                       costo_origen=tot, producto=D(0), ineficiencia=D(0), por_elemento={}))
    g["producto"] += std; g["ineficiencia"] += a - std
    pe = g["por_elemento"].setdefault(base, [D(0), D(0)]); pe[0] += std; pe[1] += a - std
    return trozos


def _costear_proceso(saldo, config, incorporados=None):
    """Oria SEM 05/06 y Horngren cap.18: producción equivalente por elemento."""
    from reyna_local import procesos
    montos = {e: float(m) for e,m in saldo.items() if e in PROD_BASE}
    inicial = config.get("inv_inicial", [])
    nombres = set(montos) | {f["IPR_ELE"] for f in inicial}
    if not nombres: montos = {"MD": 0.0}; nombres = set(montos)
    avances = {}; supuestos = []
    for e in sorted(nombres):
        avances[e] = {}
        for tipo in ("final", "inicial"):
            v = config["avances_"+tipo].get(e)
            if v in (None, ""):
                v = 1.0 if e == "MD" else 0.5
                if config["flujo"][tipo]: supuestos.append(f"SUPUESTO: avance {tipo} {e}={v}")
            avances[e]["avance_"+tipo] = float(v)
    if config.get('avance_incorporado'):
        from reyna_local.procesos_incorporados import costear
        resultado = costear(montos, inicial, avances, config, incorporados or {})
        supuestos.append('POLÍTICA DOCUMENTADA: componente incorporado usa avance MD; '
                         'detalle por subbolsas, IPR_AVA por elemento corresponde a conversión local.')
    else:
        resultado = procesos.costear_objeto_proceso(config["objeto"], config["periodo"], montos, inicial,
                      config["flujo"], avances, metodo=config["metodo"], recurso=config["conjuntos"][0]["codigo"] if config["conjuntos"] else config["objeto"].get("OBJ_PRO"),
                      conjuntos=config["conjuntos"] if len(config["conjuntos"]) > 1 else None, base=config["base"])
    for f in resultado["inv_proceso"]:
        f.update(IPR_CAN=config["flujo"]["final"], IPR_AVA=avances[f["IPR_ELE"]]["avance_final"])
    resultado["supuestos"] = supuestos
    return resultado


def _liquidar_componentes(saldo, aristas, productores, procesos=None, detalle=None):
    """K1/K2-1: transfiere solo terminadas; WIP queda en proceso y pérdida anormal en resultados."""
    if not productores: return {}
    procesos = procesos or {}; detalle = {} if detalle is None else detalle
    # P1 lleva costo por elemento de origen; su incorporación física puede
    # tener avance distinto de la conversión local (política explícita).
    incorporados = defaultdict(lambda: defaultdict(D))
    for a in aristas:
        if (a['etapa']=='P1' and a['nivel']=='OBJ' and a['naturaleza']=='NORMAL'
                and a['elemento'] in ('PD','SD','CIF')):
            incorporados[a['destino']][a['elemento']] += a['monto']
    # El saldo inicial es una entrada del período distinta de los recursos consumidos.
    for o, config in procesos.items():
        n = ("OBJ", str(o))
        resultado = _costear_proceso(saldo[n], config, incorporados.get(str(o))); detalle[o] = resultado
        for f in config.get("inv_inicial", []):
            e = f["IPR_ELE"]; m = _d(f["IPR_VAL"])
            saldo[n][e] += m
            if m: aristas.append(dict(etapa="IPR", origen=config["anterior"][1], periodo_anterior=config["anterior"][0], org_tipo="IPR", org_ele=e, destino=str(o), nivel="OBJ",
                                     elemento=e, criterio="APERTURA_DOCUMENTADA" if config.get("apertura_documentada") else "INVENTARIO_INICIAL", medida=D(1), total=D(1), monto=m, naturaleza="NORMAL"))
    antes = sum(sum(v.values()) for v in saldo.values()); inv = defaultdict(lambda: defaultdict(D))
    for o in sorted(productores):
        n = ("OBJ", str(o)); sal = [(str(rc), _d(w)) for rc,w in productores[o] if _d(w)>0]
        config = procesos.get(o); res = detalle.get(o)
        if not sal and not res: continue
        pesos = dict(sal)
        if config and len(sal)>1:
            from reyna_local.procesos import repartir_conjuntos
            pesos = {f["codigo"]: _d(f["peso"]) for f in repartir_conjuntos(1, config["conjuntos"], config["base"])}
        total_pesos = sum(pesos.values(), D(0))
        for e in sorted(saldo.get(n, {})):
            b, nat = separar(e); m = saldo[n][e]
            if nat != "NORMAL" or b not in PROD_BASE or not m: continue
            transferir = m
            if res:
                ele = res["resultado"]["elementos"][e]
                total = ele["costo_total"]
                transferir = m * _d(ele["terminadas"]) / _d(total) if total else D(0)
                perdida = m * _d(ele["perdida_anormal"]) / _d(total) if total else D(0)
                if perdida:
                    etiqueta_perdida = etiqueta(e,"PERDIDA")
                    saldo[n][etiqueta_perdida] += perdida
                    aristas.append(dict(etapa="K1_PERDIDA", origen=str(o), org_tipo="OBJ", org_ele=e, destino=str(o), nivel="OBJ", elemento=etiqueta_perdida,
                                        criterio="MERMA_ANORMAL", medida=D(1), total=D(1), monto=perdida, naturaleza="PERDIDA"))
                    saldo[n][e] -= perdida
            for rc,w in sal:
                x = transferir * pesos[rc] / total_pesos
                saldo[("INV", rc)][e] += x; inv[rc][e] += x
                aristas.append(dict(etapa="K1", origen=str(o), org_tipo="OBJ", org_ele=e, destino=rc, nivel="INV", elemento=e,
                                    criterio=config["base"] if config else "LIQUIDACION", medida=pesos[rc], total=total_pesos, monto=x, naturaleza="NORMAL"))
            saldo[n][e] -= transferir
    despues = sum(sum(v.values()) for v in saldo.values())
    if abs(despues - antes) > D("1e-12"): raise Rechazo(f"I1: la liquidación de componentes no conserva ({antes} → {despues})")
    return {rc:dict(v) for rc,v in inv.items()}


def calcular(hechos, parametros, previos):
    final, aristas, cen = correr(hechos, parametros, previos)
    res, expl = [], []
    # Valores INTERNOS (sin redondear): así viajan entre métodos (DEPENDE_DE). El redondeo ALG-09 se aplica al publicar
    # (metodos.publicar.redondear_alg09), por grupo (método, tipo, concepto).
    for e in ENTREGA["OBJETO"]:
        for o in sorted(final):
            if e in ("PERDIDA", "OCIO", "INEF"): x = sum((v for k, v in final[o].items() if separar(k)[1] == e), D(0))
            else: x = final[o].get(e, D(0))
            if x != 0: res.append(("OBJETO", o, e, float(x)))
    ocio_cen = defaultdict(D)
    for g in cen.get("ocio", []):
        if g["org_tipo"] == "CEN": ocio_cen[g["origen"]] += g["monto"]
    for c in sorted(set(cen["propio"]) | set(cen["recibido"])):
        res += [("CENTRO", c, "COSTO_PROPIO", float(cen["propio"][c])), ("CENTRO", c, "RECIBIDO", float(cen["recibido"][c])),
                ("CENTRO", c, "CIF_RECIBIDO", float(cen["recibido"][c])), ("CENTRO", c, "DISTRIBUIDO", float(cen["distribuido"][c])),
                ("CENTRO", c, "OCIO", float(ocio_cen[c]))]   # capacidad no usada del centro (MEDIDA nivel CAP)
    # ORIGEN y ARISTA: insumo de PROYECCION_OT (tarifas) y de la consulta (contrato de B0)
    org = defaultdict(lambda: [None, D(0), D(0), None]); vistos = set()
    for a in aristas:
        if a["org_tipo"] != "REC": continue
        o = org[a["origen"]]; o[0] = a["org_ele"]; o[1] += a["monto"]; o[3] = a["criterio"]
        if (a["origen"], a["destino"]) not in vistos: o[2] += a["medida"]; vistos.add((a["origen"], a["destino"]))
    ultima = {}
    for r in sorted(hechos["(sin MCD) LINEA"], key=lambda r: (int(r["EVENTO"] or 0), int(r["NUMERO"] or 0))):
        if r["COSTO_UNITARIO_DOCUMENTO"] not in (None, ""): ultima[r["RECURSO"]] = _d(r["COSTO_UNITARIO_DOCUMENTO"])
    for k in sorted(org):
        e, m, q, c = org[k]
        res += [("ORIGEN", k, "ELEMENTO", e), ("ORIGEN", k, "MONTO", float(m)), ("ORIGEN", k, "MEDIDA_TOTAL", float(q)), ("ORIGEN", k, "CRITERIO", c)]
        if e == "MD" and q: res.append(("ORIGEN", k, "CPU_CIERRE", float(m / q)))   # costo promedio de lo consumido en el periodo (ALG-07)
        if e == "SD" and k in ultima: res.append(("ORIGEN", k, "PRECIO_ULTIMA_COMPRA", float(ultima[k])))
    for a in aristas:
        if a["org_tipo"] == "REC" and a["etapa"] in ("P1", "P2", "P3"):
            k = f"{a['origen']}>{a['destino']}"
            res += [("ARISTA", k, "ELEMENTO", a["elemento"]), ("ARISTA", k, "MEDIDA", float(a["medida"])), ("ARISTA", k, "MONTO", float(a["monto"]))]
    if "INEF" in final:
        res.append(("RECURSO", "INEF", "INEF", float(sum(final["INEF"].values()))))
    acts = defaultdict(D)
    for a in aristas:
        if a["nivel"] == "ACT": acts[a["destino"]] += a["monto"]
    for k in sorted(acts): res.append(("ACTIVIDAD", k, "COSTO", float(acts[k])))
    for et in ETAPAS:
        n = sum(1 for a in aristas if a["etapa"] == et)
        if n: expl.append(f"{et}: {n} asignaciones; total {red(sum(a['monto'] for a in aristas if a['etapa'] == et))}")
    return res, expl


def interno(hechos, parametros, previos):
    """Valores internos (Decimal, sin redondear) por (objeto, elemento): lo que comparan las pruebas de oráculo (§4.3)."""
    return correr(hechos, parametros, previos)[0]


def trazar(hechos, parametros, previos, tipo, clave, concepto, corrida=None):
    """ALG-11: líneas que explican (tipo, clave, concepto). Cada arista lleva su monto atribuido: la parte de su monto que
    termina en el valor pedido. Las líneas con raiz=True (origen = recurso) suman exactamente el valor interno pedido (I9).
    tipo OBJETO (orden) o INVENTARIO (existencias de un componente, K1). corrida = salida ya calculada de correr() (opcional).
    Si parte del concepto sale del nodo (K1: la orden que produjo un componente lo pasa a existencias), se explica solo lo que queda."""
    _, aristas, _ = corrida or correr(hechos, parametros, previos)
    nodo = {"OBJETO": "OBJ", "INVENTARIO": "INV"}.get(tipo)
    if nodo is None: raise ValueError("trazar: en esta versión se traza tipo OBJETO o INVENTARIO")
    meta = ((nodo, str(clave)), concepto)
    entra = sum((a["monto"] for a in aristas if ((a["nivel"], a["destino"]), a["elemento"]) == meta), D(0))
    sale = sum((a["monto"] for a in aristas if ((a["org_tipo"], a["origen"]), a["org_ele"]) == meta), D(0))
    return trazar_aristas(aristas, {meta: (entra - sale) / entra if sale and entra else D(1)})


def trazar_aristas(aristas, semillas):
    """Recorrido de ALG-11 sobre aristas ya calculadas: semillas = {((nivel, código), elemento): parte}."""
    share = defaultdict(D)
    for k, v in semillas.items(): share[k] = v
    salida = defaultdict(D)
    for a in aristas: salida[((a["org_tipo"], a["origen"]), a["org_ele"])] += a["monto"]
    # Un proceso puede conservar WIP; al retroceder desde una salida, el denominador es todo lo recibido.
    entrada_obj = defaultdict(D)
    for a in aristas:
        if a["nivel"] == "OBJ": entrada_obj[(("OBJ", a["destino"]), a["elemento"])] += a["monto"]
    lineas = []
    for a in reversed(aristas):
        s_ = share.get(((a["nivel"], a["destino"]), a["elemento"]), D(0))
        if s_ == 0: continue
        org = ((a["org_tipo"], a["origen"]), a["org_ele"])
        att = a["monto"] * s_
        share[org] += att / (entrada_obj[org] if org[0][0] == "OBJ" and entrada_obj[org] > salida[org] else salida[org])
        lineas.append(dict(etapa=a["etapa"], origen=a["origen"], destino=a["destino"], elemento=a["elemento"], criterio=a["criterio"],
                           cantidad_destino=a["medida"], total_criterio=a["total"], tasa=(a["monto"] / a["medida"]) if a["medida"] else D(0),
                           monto_atribuido=att, raiz=a["org_tipo"] in ("REC", "IPR"),
                           **({"periodo_anterior": a["periodo_anterior"]} if "periodo_anterior" in a else {}),
                           hechos_fuente=([f"LINEA:{a['origen']}"] if a["org_tipo"] == "REC" else []) +
                                         ([f"MEDIDA:{a['criterio']}|{a['destino']}"] if a["criterio"] not in ("CONSUMO", "DOCUMENTO") else [])))
    lineas.reverse()
    return lineas


CASOS = [dict(
    nombre="Dos recursos, un apoyo, dos productivos, dos OT (conservación y elemento)",
    hechos={
        "(sin MCD) REGLA_REPARTO": [dict(ETAPA="P4A", ORIGEN="LUZ", CRITERIO="KWH", DESDE=19000101),
                                     dict(ETAPA="P4B", ORIGEN="MANT", CRITERIO="HM", DESDE=19000101),
                                     dict(ETAPA="P4C", ORIGEN="CORTE", CRITERIO="CORTES", DESDE=19000101),
                                     dict(ETAPA="P4C", ORIGEN="SOLD", CRITERIO="HS", DESDE=19000101)],
        "(sin MCD) MEDIDA": [dict(PERIODO="X", EMPRESA="E", CRITERIO="KWH", NIVEL="CEN", DESTINO=d, CANTIDAD=q) for d, q in (("MANT", 100), ("CORTE", 300), ("SOLD", 600))]
                            + [dict(PERIODO="X", EMPRESA="E", CRITERIO="HM", NIVEL="CEN", DESTINO=d, CANTIDAD=q) for d, q in (("CORTE", 1), ("SOLD", 3))]
                            + [dict(PERIODO="X", EMPRESA="E", CRITERIO="CORTES", NIVEL="OBJ", DESTINO=d, CANTIDAD=q) for d, q in (("OT1", 1), ("OT2", 1))]
                            + [dict(PERIODO="X", EMPRESA="E", CRITERIO="HS", NIVEL="OBJ", DESTINO=d, CANTIDAD=q) for d, q in (("OT1", 1), ("OT2", 2))],
        "(sin MCD) LINEA": [dict(EVENTO=1, NUMERO=1, RECURSO="LUZ", CANTIDAD=1, COSTO_UNITARIO_DOCUMENTO=1000)],
        "EVENTO": [dict(NUMERO=1, PERIODO="X", EMPRESA="E", OBJETO=None, CENTRO=None)],
        "RECURSO": [dict(CODIGO="LUZ", TIPO_RECURSO="IND_T")],
        "(sin MCD) TIPO_RECURSO": [dict(CODIGO="IND_T", ELEMENTO_COSTO="IND")],
        "CENTRO": [dict(CODIGO="MANT", EMPRESA="E", TIPO="APR"), dict(CODIGO="CORTE", EMPRESA="E", TIPO="PRO"), dict(CODIGO="SOLD", EMPRESA="E", TIPO="PRO")],
        "(sin MCD) OBJETO": [dict(NUMERO="OT1", EMPRESA="E", TIPO="OT"), dict(NUMERO="OT2", EMPRESA="E", TIPO="OT")],
        "ACTIVIDAD": [], "PERIODO": [dict(CODIGO="X", EMPRESA="E", INICIO=20260101)]},
    parametros=dict(PER="X", EMP="E"), previos={"VALUACION_PROMEDIO": []},
    # LUZ 1000 → MANT 100, CORTE 300, SOLD 600; MANT 100 → CORTE 25, SOLD 75; CORTE 325 → 162.5/162.5; SOLD 675 → 225/450
    espera=[("OBJETO", "OT1", "CIF", 387.5), ("OBJETO", "OT2", "CIF", 612.5)])]

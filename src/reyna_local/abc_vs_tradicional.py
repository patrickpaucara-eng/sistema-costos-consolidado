"""R4 · Prueba de precisión: ABC frente a costeo tradicional, con subvención cruzada (M7, M19).

No reimplementa el reparto: corre el MISMO motor (`metodos.reparto_etapas`) dos veces sobre copias de los hechos.
  (a) ABC = las reglas vigentes del libro (más un paquete de reglas opcional, como `casos/oria/P10_paquete_abc.json`).
  (b) Tradicional de TASA ÚNICA DE PLANTA: todo indirecto que en (a) termina como CIF se junta en un solo pozo productivo
      en P4A y baja a los objetos con UNA base declarada (horas de personal directo por defecto; horas máquina, unidades
      u otro criterio del libro). Lo que va a administración, ventas o finanzas no se toca.
  (c) Tradicional DEPARTAMENTAL (opcional, solo con más de un centro productivo): P4A y el prorrateo de apoyo P4B quedan
      como en el libro y cada centro productivo baja a los objetos con su propia base.
Cambia solo reglas y medidas de una copia (igual que el paquete P10); el libro no se escribe.
Salida por producto: CIF unitario ABC y tradicional, diferencia (tradicional − ABC), % de distorsión y la etiqueta de
subvención cruzada. Verifica la conservación Σ ABC = Σ tradicional = CIF del periodo y, si hay historia, el error fuera de
muestra (MAE y WAPE, como en C41) de cada método al predecir el CIF del mes siguiente por producto."""
import copy
from collections import defaultdict, OrderedDict
from decimal import Decimal as D

from metodos import reparto_etapas as R

TOL = D("1e-9")
POZO = "_PLANTA"                       # centro productivo sintético cuando la planta tiene más de uno
BASE = "_R4_BASE"                      # criterio sintético de la base tradicional
SOBRE, SUB, IGUAL = "sobrecosteado por el tradicional", "subcosteado por el tradicional", "sin distorsión"
EVIDENCIA = {"SRV": "demostración (datos sintéticos)", "P10": "oráculo Oria SEM07 P10"}
CRIT_HM = ("HM", "HR_MAQ", "HORAS_MAQ", "HORAS_MAQUINA")
NO_CIF = ("ADM", "VTA", "FIN")         # centros cuyo costo llega como GAD, GVT o GFI (no es CIF)


class SinBase(ValueError):
    """La base pedida no existe en el libro para el periodo: se dice con texto, nunca se usa 0."""


# --------------------------------------------------------------------------------------------- reglas sobre copias
def aplicar_paquete(hechos, paquete):
    """Aplica un paquete de reglas (formato `P10_paquete_abc.json`) a una COPIA de los hechos."""
    h = copy.deepcopy(hechos); rr = h["(sin MCD) REGLA_REPARTO"]
    for f in (paquete or {}).get("filas", []):
        if f["col"] == "(NUEVA)":
            et, org, crit, desde, _ = f["nuevo"].split("|")
            rr.append(dict(ETAPA=et, ORIGEN=org, CRITERIO=crit, DESDE=int(desde)))
        else:
            et, org = f["clave"].split("|")
            for r in rr:
                if r["ETAPA"] == et and r["ORIGEN"] == org: r["CRITERIO"] = f["nuevo"]
    return h


def _inicio(h, per, emp):
    p = next((r for r in h["PERIODO"] if r["CODIGO"] == per and r["EMPRESA"] == emp), None)
    if not p: raise R.Rechazo(f"No existe el periodo {per} de la empresa {emp}")
    return int(p["INICIO"])


def _vigentes(h, per, emp):
    """{(etapa, origen): criterio} vigente en el periodo (misma regla que el motor: mayor DESDE ≤ inicio)."""
    ini, out = _inicio(h, per, emp), {}
    for r in sorted(h["(sin MCD) REGLA_REPARTO"], key=lambda r: (str(r["ETAPA"]), str(r["ORIGEN"]), int(r["DESDE"] or 0))):
        if int(r["DESDE"] or 0) <= ini: out[(str(r["ETAPA"]), str(r["ORIGEN"]))] = str(r["CRITERIO"])
    return out


def _medidas(h, per, emp, crit):
    out = OrderedDict()
    for r in h["(sin MCD) MEDIDA"]:
        if r["PERIODO"] == per and r["EMPRESA"] == emp and str(r["CRITERIO"]) == crit and str(r["NIVEL"]) not in R.NO_DESTINO:   # CAP y estándar (K8) no son destinos
            k = (str(r["NIVEL"]), str(r["DESTINO"])); out[k] = out.get(k, D(0)) + R._d(r["CANTIDAD"])
    return out


def _con_reglas(h, per, emp, reglas, medidas_nuevas):
    """Copia de los hechos con las reglas `reglas` (vigentes desde siempre) y medidas sintéticas agregadas."""
    h = copy.deepcopy(h)
    h["(sin MCD) REGLA_REPARTO"] = [dict(ETAPA=e, ORIGEN=o, CRITERIO=c, DESDE=0) for (e, o), c in sorted(reglas.items())]
    for crit, dests in medidas_nuevas.items():
        for (niv, dst), q in dests.items():
            h["(sin MCD) MEDIDA"].append(dict(PERIODO=per, EMPRESA=emp, CRITERIO=crit, NIVEL=niv, DESTINO=dst, CANTIDAD=q))
    return h


def _productivos(h, emp):
    return sorted(str(r["CODIGO"]) for r in h["CENTRO"] if r["EMPRESA"] == emp and str(r["TIPO"]) == "PRO")


def tasa_unica(h, per, emp, base_obj):
    """Hechos del tradicional de tasa única de planta. `base_obj`: {objeto: cantidad de la base}."""
    reglas = _vigentes(h, per, emp); cen = {str(r["CODIGO"]): str(r["TIPO"]) for r in h["CENTRO"] if r["EMPRESA"] == emp}
    pro = _productivos(h, emp)
    pozo = pro[0] if len(pro) == 1 else POZO              # ninguno (modelo 3, planta = centro de actividad) o varios: pozo sintético
    h = copy.deepcopy(h)
    if pozo == POZO: h["CENTRO"].append(dict(CODIGO=POZO, EMPRESA=emp, TIPO="PRO"))
    nuevas = {BASE: {("OBJ", o): q for o, q in base_obj.items()}}
    for (et, org), crit in list(reglas.items()):
        if et != "P4A" or crit == "CONSUMO": continue
        dest = _medidas(h, per, emp, crit)
        if not any(not (n == "CEN" and cen.get(d) in NO_CIF) for n, d in dest): continue   # todo va a ADM/VTA/FIN
        sint = defaultdict(D)
        for (n, d), q in dest.items():                       # lo que no es CIF conserva su destino; lo demás, al pozo
            sint[(n, d) if n == "CEN" and cen.get(d) in NO_CIF else ("CEN", pozo)] += q
        reglas[(et, org)] = f"_R4_P4A_{org}"; nuevas[f"_R4_P4A_{org}"] = dict(sint)
    for e in h["EVENTO"]:                                    # K3: el indirecto cargado a un centro de planta va al pozo
        if e["PERIODO"] == per and e["EMPRESA"] == emp and cen.get(str(e.get("CENTRO"))) in ("APR", "PRO", "PRD"): e["CENTRO"] = pozo
    reglas.pop(("P4D", pozo), None); reglas[("P4C", pozo)] = BASE
    return _con_reglas(h, per, emp, reglas, nuevas), pozo


def departamental(h, per, emp, bases):
    """Hechos del tradicional departamental: P4A y P4B como en el libro; cada centro productivo baja con su base.
    `bases`: {centro productivo: criterio del libro a nivel OBJ}. Devuelve (hechos, None) o (None, motivo)."""
    pro = _productivos(h, emp); reglas = _vigentes(h, per, emp)
    cen = {str(r["CODIGO"]): str(r["TIPO"]) for r in h["CENTRO"] if r["EMPRESA"] == emp}
    if len(pro) < 2:
        return None, (f"{'Un solo centro productivo' if pro else 'Ningún centro productivo (PRO)'}: "
                      "la tasa departamental coincide con la tasa única de planta.")
    if not bases:
        return None, ("Falta la base de cada centro productivo; con la misma base en todos, la tasa departamental da "
                      "exactamente lo mismo que la tasa única (Σ_d CIF_d·b/B = CIF·b/B).")
    a_act = sorted(o for (e, o), c in reglas.items() if e == "P4A" and any(n == "ACT" for n, _ in _medidas(h, per, emp, c)))
    if a_act:
        return None, f"El indirecto {', '.join(a_act)} va directo a actividades (modelo 1): no pertenece a ningún departamento."
    apr_act = sorted(o for (e, o) in reglas if e == "P4D" and cen.get(o) == "APR")
    if apr_act:
        return None, f"El centro de apoyo {', '.join(apr_act)} reparte a actividades (P4D): falta su criterio hacia centros productivos."
    falta = [c for c in pro if c not in bases]
    if falta: return None, f"Falta la base de {', '.join(falta)}."
    for c in pro:
        if not _medidas(h, per, emp, bases[c]): return None, f"El criterio {bases[c]} de {c} no tiene medidas a nivel OBJ en {per}."
        reglas.pop(("P4D", c), None); reglas[("P4C", c)] = bases[c]
    return _con_reglas(h, per, emp, reglas, {}), None


# --------------------------------------------------------------------------------------------- base declarada
def _base(h, abc, objetos, per, emp, base, criterio_base):
    """{objeto: cantidad} y su descripción. Nunca inventa: si la base no existe, SinBase con el motivo."""
    obj_abc = sorted(abc)
    def de_criterio(c, nombre):
        m = {d: q for (n, d), q in _medidas(h, per, emp, c).items() if n == "OBJ"}
        if not m: raise SinBase(f"El criterio {c} ({nombre}) no tiene medidas a nivel OBJ en {per}.")
        return m, dict(tipo=base, criterio=c, origen=f"medida {c} del libro", nota=None)
    if base == "UNIDADES":
        sin = [o for o in obj_abc if o not in objetos or not objetos[o][1]]
        if sin: raise SinBase(f"Sin unidades (OBJ_CAN) para {', '.join(sin)}.")
        return {o: objetos[o][1] for o in obj_abc}, dict(tipo=base, criterio="OBJ_CAN", origen="unidades de la orden (OBJETO.OBJ_CAN)", nota=None)
    if base == "CRITERIO":
        if not criterio_base: raise SinBase("La base CRITERIO necesita el código del criterio.")
        return de_criterio(criterio_base, "criterio declarado")
    if base == "HM":
        cands = [criterio_base] if criterio_base else list(CRIT_HM)
        for c in cands:
            if any(n == "OBJ" for n, _ in _medidas(h, per, emp, c)): return de_criterio(c, "horas máquina")
        raise SinBase(f"No hay criterio de horas máquina a nivel OBJ en {per} (buscado: {', '.join(cands)}).")
    if base != "HR_PD": raise SinBase(f"Base desconocida «{base}»: use HR_PD, HM, UNIDADES o CRITERIO.")
    c = criterio_base or "HR_PD"
    if any(n == "OBJ" for n, _ in _medidas(h, per, emp, c)): return de_criterio(c, "horas de personal directo")
    # Sin medida de horas PD por objeto: horas equivalentes = PD que el motor ya asignó al objeto ÷ tasa horaria de PD.
    pd = {o: sum((v for k, v in abc[o].items() if R.separar(k)[0] == "PD"), D(0)) for o in obj_abc}
    tot = sum(pd.values(), D(0))
    if not tot: raise SinBase(f"No hay medida {c} por objeto ni personal directo asignado en {per}.")
    reg = _vigentes(h, per, emp)
    crs = sorted({cr for (e, _), cr in reg.items() if e == "P2" and cr != "CONSUMO"})
    horas = sum((sum(_medidas(h, per, emp, cr).values(), D(0)) for cr in crs), D(0))
    tasa = tot / horas if horas else D(1)
    return ({o: v / tasa for o, v in pd.items() if v}, dict(tipo=base, criterio=c, origen="derivada",
            nota=(f"El libro no mide {c} por objeto. Horas equivalentes = PD asignada por el motor ÷ tasa de PD por unidad "
                  f"de {', '.join(crs) or 'su criterio'} (S/ {float(tasa):.4f}). Es exacta con una sola tasa de PD; "
                  "el reparto no depende de la escala.")))


# --------------------------------------------------------------------------------------------- un periodo
def _cif(final):
    """CIF por objeto (todas las naturalezas: NORMAL, OCIO, PERDIDA) y su parte de ocio."""
    cif = {o: sum((v for k, v in e.items() if R.separar(k)[0] == "CIF"), D(0)) for o, e in final.items()}
    ocio = {o: sum((v for k, v in e.items() if k == "CIF|OCIO"), D(0)) for o, e in final.items()}
    return cif, ocio


def _no_cif(final):
    return sum((v for e in final.values() for k, v in e.items() if R.separar(k)[0] in ("GAD", "GVT", "GFI")), D(0))


def _indirecto_periodo(h, per, emp):
    """Σ de los indirectos (elemento IND) del periodo, leído de las líneas: control independiente del reparto."""
    tre = {r["CODIGO"]: R.ELEM.get(str(r["ELEMENTO_COSTO"])) for r in h["(sin MCD) TIPO_RECURSO"]}
    ele = {r["CODIGO"]: tre.get(r["TIPO_RECURSO"]) for r in h["RECURSO"]}
    ev = {r["NUMERO"] for r in h["EVENTO"] if r["PERIODO"] == per and r["EMPRESA"] == emp}
    from reyna_local.flujo import valor_linea
    return sum((valor_linea(l, mto="LIN_MTO", can="CANTIDAD", cu="COSTO_UNITARIO_DOCUMENTO", eve="EVENTO", num="NUMERO",
                            decimal=True, contraste=False) for l in h["(sin MCD) LINEA"] if l["EVENTO"] in ev and ele.get(l["RECURSO"]) == "IND"), D(0))


def _por_producto(cif_abc, cif_tra, ocio, objetos):
    agr = defaultdict(lambda: dict(abc=D(0), tra=D(0), ocio=D(0), can=D(0), sin_can=False))
    for o in sorted(set(cif_abc) | set(cif_tra)):
        prod, can = objetos.get(o, (o, None))
        g = agr[prod]; g["abc"] += cif_abc.get(o, D(0)); g["tra"] += cif_tra.get(o, D(0)); g["ocio"] += ocio.get(o, D(0))
        if can: g["can"] += R._d(can)
        else: g["sin_can"] = True
    filas = []
    for p, g in sorted(agr.items()):
        if not g["abc"] and not g["tra"]: continue
        u = None if g["sin_can"] or not g["can"] else g["can"]
        ua, ut = (g["abc"] / u, g["tra"] / u) if u else (None, None)
        dif_t = g["tra"] - g["abc"]
        filas.append(dict(producto=p, unidades=float(u) if u else None,
                          cif_abc=float(g["abc"]), cif_tradicional=float(g["tra"]), ocio_abc=float(g["ocio"]),
                          cif_unitario_abc=float(ua) if u else None, cif_unitario_tradicional=float(ut) if u else None,
                          diferencia_unitaria=float(ut - ua) if u else None, diferencia_total=float(dif_t),
                          distorsion_pct=float(dif_t / g["abc"] * 100) if g["abc"] else None,
                          etiqueta=SOBRE if dif_t > TOL else SUB if dif_t < -TOL else IGUAL))
    return filas


def comparar_hechos(hechos, previos, objetos, periodo, empresa, base="HR_PD", criterio_base=None, paquete_abc=None,
                    bases_departamentales=None, evidencia=None):
    """Función pura (no lee ni escribe archivos). `objetos`: {objeto: (producto, unidades)}."""
    par = dict(PER=periodo, EMP=empresa)
    h_abc = aplicar_paquete(hechos, paquete_abc) if paquete_abc else hechos
    abc = R.interno(h_abc, par, previos)
    base_obj, base_desc = _base(h_abc, abc, objetos, periodo, empresa, base, criterio_base)
    h_tra, pozo = tasa_unica(h_abc, periodo, empresa, base_obj)
    tra = R.interno(h_tra, par, previos)
    cif_abc, ocio = _cif(abc); cif_tra, _ = _cif(tra)
    ind = _indirecto_periodo(h_abc, periodo, empresa)
    cif_per = ind - _no_cif(abc)
    s_abc, s_tra = sum(cif_abc.values(), D(0)), sum(cif_tra.values(), D(0))
    dif = max(abs(s_abc - cif_per), abs(s_tra - cif_per), abs(_no_cif(tra) - _no_cif(abc)))
    out = dict(periodo=periodo, empresa=empresa, evidencia=evidencia or EVIDENCIA.get(empresa, "sin clasificar: declare la evidencia"),
               metodo_abc="reglas vigentes del libro" + (f" + paquete {paquete_abc.get('paquete')}" if paquete_abc else ""),
               metodo_tradicional=f"tasa única de planta (pozo {pozo}) sobre {base_desc['criterio']}",
               base=base_desc, tasa_planta=float(s_tra / sum(base_obj.values(), D(0))),
               conservacion=dict(indirecto_periodo=float(ind), cif_periodo=float(cif_per), suma_abc=float(s_abc),
                                 suma_tradicional=float(s_tra), diferencia_max=float(dif), conserva=dif <= TOL),
               productos=_por_producto(cif_abc, cif_tra, ocio, objetos))
    h_dep, motivo = departamental(h_abc, periodo, empresa, bases_departamentales)
    if h_dep is None:
        out["departamental"] = dict(disponible=False, motivo=motivo, productos=None)
    else:
        dep = _cif(R.interno(h_dep, par, previos))[0]; s_dep = sum(dep.values(), D(0))
        out["departamental"] = dict(disponible=True, motivo=None, bases=dict(bases_departamentales),
                                    conserva=abs(s_dep - cif_per) <= TOL, productos=_por_producto(cif_abc, dep, ocio, objetos))
    return out


# --------------------------------------------------------------------------------------------- historia
def precision_fuera_de_muestra(por_periodo):
    """Error al predecir el CIF del mes siguiente por producto (origen móvil: solo se usa el mes t para predecir t+1).
    Pronóstico de cada método = su CIF unitario del mes t × unidades del mes t+1. Referencia («real») = CIF del mes
    t+1 según ABC (el costo que causaron las actividades por sus inductores medidos). MAE y WAPE como en C41."""
    from reyna_local.proyeccion import _medidas as medidas
    pers = sorted(p for p, r in por_periodo.items() if isinstance(r, dict))
    filas = []
    for t, t1 in zip(pers, pers[1:]):
        ant = {f["producto"]: f for f in por_periodo[t]["productos"]}
        for f in por_periodo[t1]["productos"]:
            a = ant.get(f["producto"])
            if not a or a["cif_unitario_abc"] is None or f["unidades"] is None: continue
            filas.append(dict(periodo=t1, producto=f["producto"], real=f["cif_abc"],
                              abc=a["cif_unitario_abc"] * f["unidades"], tradicional=a["cif_unitario_tradicional"] * f["unidades"]))
    if not filas:
        motivo = ("Un solo periodo calculable: no hay mes siguiente con qué medir." if len(pers) < 2
                  else "Ningún producto se repite en meses consecutivos con unidades.")
        return None, motivo
    res = {m: medidas([(f["real"], f[m]) for f in filas]) for m in ("abc", "tradicional")}
    w = {m: v["wape_pct"] for m, v in res.items() if v["wape_pct"] is not None}
    gana = None if len(w) < 2 else ("empate" if abs(w["abc"] - w["tradicional"]) < 1e-9 else min(w, key=w.get))
    return dict(n=len(filas), abc=res["abc"], tradicional=res["tradicional"], gana=gana, filas=filas,
                pronostico="CIF unitario del mes t × unidades del mes t+1",
                referencia="CIF del mes t+1 según ABC (si la referencia fuera el tradicional, el resultado se invertiría por construcción)"), None


# --------------------------------------------------------------------------------------------- entrada desde el libro
def comparar(libro, periodo, empresa, base="HR_PD", criterio_base=None, paquete_abc=None, bases_departamentales=None,
             historia=True, evidencia=None):
    """Lee el libro (sin escribirlo) y compara ABC con tradicional en `periodo`; con `historia`, mide también el error
    fuera de muestra sobre todos los periodos de la empresa."""
    import puerto_lectura as P
    from reyna_local.resultados import previos as _previos
    h = P.leer_conceptos(str(libro), R.CONSUME); prev = _previos(str(libro))
    objetos = {str(r["OBJ_NUM"]): (str(r.get("OBJ_PRO") or r["OBJ_NUM"]), r.get("OBJ_CAN"))
               for r in P.leer(str(libro), ["OBJETO"])["OBJETO"] if r.get("OBJ_EMP") in (None, "", empresa)}
    kw = dict(base=base, criterio_base=criterio_base, paquete_abc=paquete_abc, bases_departamentales=bases_departamentales, evidencia=evidencia)
    out = comparar_hechos(h, prev, objetos, periodo, empresa, **kw)
    if not historia:
        out["precision"], out["precision_motivo"] = None, "No pedida."
        return out
    por, fallas = {periodo: out}, {}
    for p in sorted(str(r["CODIGO"]) for r in h["PERIODO"] if r["EMPRESA"] == empresa):
        if p in por: continue
        try: por[p] = comparar_hechos(h, prev, objetos, p, empresa, **kw)
        except (R.Rechazo, SinBase) as e: fallas[p] = str(e)
    prec, motivo = precision_fuera_de_muestra(por)
    out["precision"], out["precision_motivo"] = prec, motivo
    out["periodos_sin_calculo"] = fallas
    out["conserva_todos_los_periodos"] = all(r["conservacion"]["conserva"] for r in por.values())
    return out

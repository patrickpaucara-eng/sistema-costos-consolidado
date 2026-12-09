"""DT17.3: traza Q/T de la misma corrida ABC; no genera otra valoración."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import re

SCHEMA = "REYNA_QT_PROYECCION_v1"
# Unidades de medida aditivas admitidas explícitamente. No convertir ni
# confundir personas únicas, porcentajes o unidades no documentadas.
_ADITIVAS = {"h","hora","horas","min","minuto","minutos","h-p","hh",
             "h·pers","h-persona","h-personas","horas-persona","horas-hombre",
             "kg","g","t","ton","l","litro","litros","m","cm","mm","m2","m3",
             "m²","m³","u","un","und","unidad","unidades","vez","veces",
             "evento","eventos","lote","lotes","pedido","pedidos"}

def _d(x):
    if x is None or isinstance(x, bool) or x == "":
        raise ValueError("magnitud ausente")
    try:
        d = Decimal(str(x))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("magnitud inválida") from None
    if not d.is_finite():
        raise ValueError("magnitud no finita")
    return d

def _n(x):
    d = _d(x)
    if d < 0:
        raise ValueError("magnitud negativa")
    return d

def _float(d):
    if d is None:
        return None
    import math
    f = float(d)
    if not math.isfinite(f):
        raise ValueError("magnitud fuera de rango")
    return f

def _catalogo(rows, code, unit):
    out = {}
    for r in rows:
        k = str(r.get(code) or "")
        u = str(r.get(unit) or "").strip()
        if not k:
            continue
        if k in out and out[k] != u:
            out[k] = None
        elif k not in out:
            out[k] = u or None
    return out

def traza_qt(aristas, recursos, criterios, *, empresa, moneda, corte, periodo, version_fuente):
    """Deriva únicamente cantidades sustentadas por la traza existente.
    Cada fila es una capa de reparto. No se suman capas para calcular total.
    """
    rec = _catalogo([r for r in recursos if r.get("REC_EMP") in (None,"",empresa)], "REC_COD", "REC_UNI")
    cri = _catalogo([r for r in criterios if r.get("CRI_EMP") in (None,"",empresa)], "CRI_COD", "CRI_UNI")
    grupos = defaultdict(list)
    for a in aristas:
        key = (a.get("etapa"), a.get("org_tipo"))
        if key in (("P1","REC"), ("P4C","ACT")):
            grupos[(key[0], key[1], str(a.get("origen")))].append(a)
    filas = []
    for (etapa, tipo, codigo), items in sorted(grupos.items()):
        normal = [a for a in items if a.get("naturaleza") == "NORMAL"]
        crits = {str(a.get("criterio") or "") for a in normal}
        criterio = next(iter(crits)) if len(crits) == 1 else None
        unidad = rec.get(codigo) if etapa == "P1" else cri.get(criterio)
        base = "P1_CONSUMO_NORMAL" if etapa == "P1" else "P4C_USO_NORMAL"
        f = dict(tipo="recurso" if tipo == "REC" else "actividad", codigo=codigo,
                 etapa=etapa, criterio=criterio, unidad=unidad, base=base,
                 cantidad=None, tasa=None, importe=None, importe_motor=None,
                 estado="NO_ESTIMABLE", motivo=None,
                 procedencia="R.correr/aristas: naturaleza NORMAL; total/medida/monto")
        try:
            # Mantener monto normal observado aun si Q/T no puede acreditarse.
            monto = sum((_d(a.get("monto")) for a in normal), Decimal(0))
            f["importe_motor"] = _float(monto) if normal else None
            if not normal or len(normal) != len(items):
                raise ValueError("naturaleza no normal o sin arista normal; no mezclar ocio/pérdida")
            if not empresa or not moneda or not version_fuente:
                raise ValueError("identidad, moneda o versión no acreditada")
            if criterio is None or (etapa == "P1" and criterio != "CONSUMO"):
                raise ValueError("criterio físico único no acreditado")
            if unidad is None or unidad.casefold() not in _ADITIVAS:
                raise ValueError("unidad aditiva no acreditada")
            if monto < 0:
                raise ValueError("monto normal negativo")
            if any(a.get("nivel") != "OBJ" for a in normal):
                raise ValueError("destino no es objeto; base no comparable")
            totals = {_n(a.get("total")) for a in normal}
            if len(totals) != 1 or next(iter(totals)) <= 0:
                raise ValueError("denominador ausente, cero o ambiguo")
            q = next(iter(totals))
            # Los elementos de costo repiten la misma medida por destino:
            # deduplicarla, nunca sumar nuevamente por cada elemento.
            destinos = {}
            ocurrencias = set()
            for a in normal:
                d = str(a.get("destino") or "")
                v = _n(a.get("medida"))
                if not d or (d in destinos and destinos[d] != v):
                    raise ValueError("medida por destino ambigua")
                # En el motor, las aristas se generan una vez por elemento/destino.
                # Una repetición identificada del mismo elemento no acredita otra Q.
                if a.get("org_ele") is not None:
                    llave = (d, str(a["org_ele"]))
                    if llave in ocurrencias:
                        raise ValueError("ocurrencia de elemento/destino duplicada")
                    ocurrencias.add(llave)
                destinos[d] = v
            if sum(destinos.values(), Decimal(0)) != q:
                raise ValueError("medidas no concilian con total del criterio")
            t = monto/q
            f.update(cantidad=_float(q), tasa=_float(t), importe=_float(monto),
                     estado="ESCENARIO_REFERENCIAL", motivo=None)
        except (ValueError, ArithmeticError) as exc:
            f["motivo"] = str(exc)
        filas.append(f)
    return dict(schema=SCHEMA, empresa=empresa, moneda=moneda, corte=corte,
                periodo=periodo, version_fuente=version_fuente,
                sintesis_fuente="REAL", disponibilidad=None,
                modelo="ABC granular: proyección del sistema (no del ingenuo)",
                cobertura_condicional="NO_ESTIMABLE",
                cobertura_ex_ante="NO_ESTIMABLE", autorizable=False,
                nota="Capas no sumables; tasa de uso distribuido, no precio firme ni capacidad acreditada.",
                filas=filas)

def comparar_temporal_qt(reales, pronosticos):
    """Comparación retrospectiva del escenario ABC sobre el mismo universo.
    Entradas: meses->traza, pronósticos emitidos desde corte anterior. Un hash
    actual no acredita una versión disponible en el pasado. No autoriza
    decisiones ni calcula cobertura ex ante de intervalos inexistentes.
    """
    def mes_valido(p):
        if not isinstance(p, str) or re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", p) is None:
            raise ValueError("periodo inválido en comparación Q/T")
        return p
    def key(t, f):
        k = (t.get("empresa"), t.get("moneda"), f["tipo"], f["codigo"],
             f["etapa"], f["criterio"], f["unidad"], f["base"])
        if any(not isinstance(x, str) or not x.strip() for x in k):
            raise ValueError("identidad Q/T incompleta")
        return k
    def filas(t):
        out = {}
        for f in t.get("filas", []):
            if f.get("estado") != "ESCENARIO_REFERENCIAL":
                continue
            k = key(t,f)
            if k in out:
                raise ValueError("identidad Q/T duplicada")
            q, tasa, importe = (_n(f[c]) for c in ("cantidad","tasa","importe"))
            if abs(q*tasa-importe) > max(Decimal("0.01"), Decimal("1e-8")*importe):
                raise ValueError("Q/T no concilia en comparación temporal")
            out[k] = f
        return out
    obs = {}
    for p,t in reales.items():
        mes_valido(p)
        if mes_valido(t["periodo"]) != p or mes_valido(t["corte"]) != p:
            raise ValueError("observación Q/T incompatible con mes y corte")
        obs[p] = filas(t)
    series = defaultdict(list)
    omitidas = []
    vistos = set()
    for t in sorted(pronosticos,key=lambda x:mes_valido(x["periodo"])):
        p,corte = mes_valido(t["periodo"]),mes_valido(t["corte"])
        y,m = map(int,corte.split("-"))
        siguiente = f"{y+(m==12):04d}-{m%12+1:02d}"
        if p!=siguiente:
            omitidas.append({"periodo":p,"motivo":"no es horizonte de un mes"})
            continue
        for k,f in filas(t).items():
            identidad = (p,corte,k)
            if identidad in vistos:
                raise ValueError("pronóstico Q/T duplicado para identidad, periodo y corte")
            vistos.add(identidad)
            if k not in obs.get(p,{}):
                omitidas.append({"periodo":p,"identidad":list(k),"motivo":"real ausente o base no comparable"})
                continue
            hist=[obs[a][k] for a in sorted(obs) if a<=corte and k in obs[a]]
            if len(hist)<3:
                omitidas.append({"periodo":p,"identidad":list(k),"motivo":"menos de tres observaciones previas"})
                continue
            for campo in ("cantidad","tasa","importe"):
                real=_n(obs[p][k][campo]); previsto=_n(f[campo])
                prev=[_n(x[campo]) for x in hist[-3:]]
                series[(k,campo)].append((real,previsto,prev[-1],sum(prev,Decimal(0))/3))
    def medidas(rows,i):
        dif=[abs(x[0]-x[i]) for x in rows];den=sum((abs(x[0]) for x in rows),Decimal(0))
        return {"n":len(rows),"mae":_float(sum(dif,Decimal(0))/len(rows)),
                "wape_pct":_float(100*sum(dif,Decimal(0))/den) if den else None}
    resultados=[]
    for (k,campo),rows in sorted(series.items(),key=lambda x:str(x[0])):
        resultados.append({"identidad":list(k),"magnitud":campo,
                          "modelos":{n:medidas(rows,i) for i,n in enumerate(
                              ("sistema","ultimo_valor","promedio_3"),1)}})
    return {"estado":"RETROSPECTIVA_CONDICIONAL_SNAPSHOT_ACTUAL",
            "resultados":resultados,"omitidas":omitidas,
            "cobertura_condicional":"NO_ESTIMABLE","cobertura_ex_ante":"NO_ESTIMABLE",
            "disponibilidad_historica_acreditada":False,"autorizable":False,
            "nota":"Cortes efectivos, no reconstrucción del conocimiento histórico. Sin intervalos ni versiones históricas acreditadas."}

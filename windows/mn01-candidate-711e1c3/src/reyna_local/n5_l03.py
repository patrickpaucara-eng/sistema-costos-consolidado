"""N5-L03: residual aislado para efectividad de una alternativa observada.
Solo host: Servicio L02, reloj y resolutores de servidor. No es API ni modifica REAL.
"""
from contextlib import contextmanager
from datetime import timedelta
import json
import os

from . import n5_decisiones as D
from .aprendizaje import calibrar_mediana
from .experiencias_aprendizaje import preparar, cantidad
from .validacion_aprendizaje import evaluar
from .analisis import margen_escenario
from .store import writer_lock, temporary, sync_dir, encode

POLITICA = "N5-R5-12-6-6-MAE-05-V1"
METRICA = "AHORRO_MD_PRECIO_OBSERVADO"
SCHEMA = "N5-EFECTIVIDAD-1"


def mes(p, n):
    D.periodo(p)
    y, m = map(int, p.split("-"))
    y, m = divmod(y*12+m-1+n, 12)
    return f"{y:04d}-{m+1:02d}"


def cohorte(i, alternativa, accion):
    i = D.identidad(i)
    if i["metrica"] != METRICA or i["unidad"] != "PEN":
        raise ValueError("magnitud sin puente semantico acreditado")
    return dict(identidad=i, alternativa=D.texto(alternativa), accion=D.texto(accion))


def _cohorte(c):
    if type(c) is not dict or set(c) != {"identidad", "alternativa", "accion"}:
        raise ValueError("cohorte invalida")
    return cohorte(**{"i": c["identidad"], "alternativa": c["alternativa"], "accion": c["accion"]})


def _a05(c):
    i = c["identidad"]
    return {**{k: i[k] for k in ("empresa", "objeto", "recurso", "regimen")},
            "magnitud": "efectividad:" + D.huella(c), "unidad": "ratio"}


def _filas(serv, c, inicio, fin, corte):
    """Lee L02 al instante exacto antes de adaptar fechas a A05."""
    out = []
    for r in serv.consultar(c["identidad"], corte):
        e = r["experiencia"]
        if r["estado"] != "MEDIDA" or e is None:
            continue
        if not inicio <= e["periodo"] < fin or e["alternativa"] != c["alternativa"]:
            continue
        if r["ejecucion"]["fuente"]["datos"]["accion"] != c["accion"]:
            continue
        if D.fecha(e["disponible"]) > D.fecha(corte):
            raise ValueError("fuga de disponibilidad")
        esperado, real = cantidad(e["esperado_elegido"]), cantidad(e["real"])
        if esperado is None or esperado <= 0 or real is None:
            raise ValueError("ratio no estimable")
        valor = cantidad(real / esperado)
        out.append(dict(**_a05(c), id=e["id"], periodo=e["periodo"],
                        disponible=D.fecha(e["disponible"]).date().isoformat(),
                        fuente=D.huella(r), valor=valor, experiencia=D.copia(e),
                        fuentes={k: r[k]["fuente"] for k in ("recomendacion", "ejecucion", "medicion")},
                        decision=r["decision"]))
    return sorted(out, key=lambda f: (f["periodo"], f["id"]))


def _ventana(filas, inicio, n):
    p = [r["periodo"] for r in filas]
    if len(set(p)) != len(p):
        raise ValueError("mes contradictorio: conciliacion requerida")
    return p == [mes(inicio, k) for k in range(n)]


class Servicio:
    def __init__(self, diario):
        if type(diario) is not D.Servicio:
            raise TypeError("diario L02 requerido")
        self.d = diario

    def _permiso(self, accion, c, ahora, humana=False):
        a = self.d._permiso(accion, c["identidad"], ahora)
        if humana and a["humana"] is not True:
            raise PermissionError("decision humana requerida")
        return a

    @contextmanager
    def _estado(self, guardar=False):
        p = self.d._carpeta()
        f = p / "efectividad_n5.json"
        with writer_lock(p):
            if f.is_symlink():
                raise ValueError("ruta no permitida")
            rows = {}
            if f.exists():
                def pares(xs):
                    d={}
                    for k,v in xs:
                        if k in d:
                            raise ValueError("clave duplicada")
                        d[k]=v
                    return d
                x = json.loads(f.read_text(encoding="utf-8"),object_pairs_hook=pares)
                if set(x) != {"schema", "registros", "integridad"} or x["schema"] != SCHEMA or D.huella(x["registros"]) != x["integridad"]:
                    raise ValueError("evidencia alterada")
                rows = x["registros"]
                if type(rows) is not dict or any(k!=D.huella(r["inmutable"]) for k,r in rows.items()):
                    raise ValueError("identidad de evidencia alterada")
            yield rows
            if guardar:
                x = dict(schema=SCHEMA, registros=rows, integridad=D.huella(rows))
                with temporary(p) as t:
                    with t.open("w", encoding="utf-8") as w:
                        w.write(encode(x)+"\n")
                        w.flush()
                        os.fsync(w.fileno())
                    os.replace(t, f)
                    sync_dir(p)

    def congelar(self, c):
        c = _cohorte(c)
        ahora = D.iso(self.d.reloj())
        if D.fecha(ahora).day != 1:
            raise ValueError("congelar al inicio del mes")
        a = self._permiso("CALIBRAR_EFECTIVIDAD", c, ahora)
        corte = ahora[:7]
        train = _filas(self.d, c, mes(corte,-12), corte, ahora)
        if not _ventana(train, mes(corte,-12), 12):
            return dict(estado="NO_ESTIMABLE", n=len(train))
        base = self.vigente(c,corte,ahora)
        v = calibrar_mediana([f["valor"] for f in train], base["factor"], train[-1]["periodo"], _a05(c)["magnitud"], _a05(c))
        imm = dict(cohorte=c, politica=POLITICA, corte=ahora, evaluacion_mes=mes(corte,6),
                   train=train, candidato=v["valor_aprendido"], nominal=base["factor"],
                   base_id=base["id"], autoridad=a)
        rid = D.huella(imm)
        with self._estado(True) as rows:
            act=self._activos(rows,c,corte,ahora)
            if (act[-1] if act else None)!=base["id"]:
                raise ValueError("baseline cambio durante congelacion")
            if any(r["inmutable"]["cohorte"] == c and r["inmutable"]["corte"][:7] == corte and k != rid for k,r in rows.items()):
                raise ValueError("candidato del corte ya congelado")
            rows.setdefault(rid, dict(inmutable=imm, eventos=[]))
        return dict(id=rid, estado="CONGELADO", candidato=imm["candidato"], n=12)

    def validar(self, rid):
        ahora = D.iso(self.d.reloj())
        with self._estado() as rows:
            r = D.copia(rows[rid])
        im = r["inmutable"]
        c = im["cohorte"]
        a = self._permiso("CALIBRAR_EFECTIVIDAD", c, ahora)
        if ahora[:7] != im["evaluacion_mes"] or D.fecha(ahora).day != 1:
            raise ValueError("evaluacion fuera de ventana")
        v = _filas(self.d,c,im["corte"][:7],ahora[:7],ahora)
        if not _ventana(v, im["corte"][:7], 6):
            res = dict(estado="NO_ESTIMABLE", n_validacion=len(v))
        else:
            res = evaluar(im["train"]+v,_a05(c),im["corte"][:10],ahora[:10],im["nominal"],calibrar_mediana,mejora_minima=.05)
            if res["n_entrenamiento"] != 12 or res["n_validacion"] != 6 or res["valor_aprendido"] != im["candidato"]:
                raise ValueError("candidato no congelado")
            if not 0 <= im["candidato"] <= 1.5:
                res = {**res, "estado": "RECHAZADO_DOMINIO"}
        ev = dict(tipo="VALIDACION", fecha=ahora, resultado=res, holdout=v, autoridad=a)
        with self._estado(True) as rows:
            e = rows[rid]["eventos"]
            if e:
                if e[0] != ev:
                    raise ValueError("validacion ya sellada")
            else:
                e.append(ev)
        return D.copia(res)

    @staticmethod
    def _activos(rows,c,periodo,corte):
        eventos = sorted((e["fecha"],k,e) for k,r in rows.items() if r["inmutable"]["cohorte"]==c
                         for e in r["eventos"] if e["tipo"] in ("APROBAR","REVERSAR")
                         and D.fecha(e["fecha"])<=D.fecha(corte) and e["vigente_desde"]<=periodo)
        stack=[]
        for _,k,e in eventos:
            if e["tipo"]=="APROBAR":
                stack.append(k)
            else:
                if not stack or stack[-1]!=k:
                    raise ValueError("historial de reversa contradictorio")
                stack.pop()
        return stack

    def decidir(self,rid,accion,motivo):
        if accion not in ("APROBAR","RECHAZAR","REVERSAR"):
            raise ValueError("accion invalida")
        ahora = D.iso(self.d.reloj())
        with self._estado(True) as rows:
            r=rows[rid]; c=r["inmutable"]["cohorte"]; es=r["eventos"]
            a=self._permiso(accion+"_EFECTIVIDAD",c,ahora,True)
            if not es or D.fecha(ahora)<D.fecha(es[-1]["fecha"]):
                raise ValueError("sin validacion o reloj anterior")
            if any(e["tipo"] in ("APROBAR","REVERSAR") and e["vigente_desde"]>ahora[:7]
                   for z in rows.values() if z["inmutable"]["cohorte"]==c for e in z["eventos"]):
                raise ValueError("decision futura existente")
            if accion=="REVERSAR":
                act=self._activos(rows,c,ahora[:7],ahora)
                if not act or act[-1]!=rid:
                    raise ValueError("solo se revierte vigente")
            elif len(es)!=1 or es[0]["resultado"]["estado"]!="VALIDADO_NO_APLICADO":
                raise ValueError("propuesta no validada o decidida")
            if accion=="APROBAR":
                act=self._activos(rows,c,ahora[:7],ahora)
                if (act[-1] if act else None)!=r["inmutable"]["base_id"]:
                    raise ValueError("baseline vigente cambio desde congelacion")
            ev=dict(tipo=accion,fecha=ahora,autoridad=a,motivo=D.texto(motivo),vigente_desde=mes(ahora[:7],1))
            es.append(ev)
        return D.copia(ev)

    def vigente(self,c,periodo,corte):
        c=_cohorte(c); D.periodo(periodo); corte=D.iso(corte)
        ahora=D.iso(self.d.reloj())
        if D.fecha(corte)>D.fecha(ahora):
            raise ValueError("corte futuro")
        self._permiso("LEER_EFECTIVIDAD",c,ahora)
        with self._estado() as rows:
            stack=self._activos(rows,c,periodo,corte)
            return dict(id=stack[-1],factor=rows[stack[-1]]["inmutable"]["candidato"]) if stack else dict(id=None,factor=1.)

    def seguimiento(self,rid):
        ahora=D.iso(self.d.reloj())
        with self._estado() as rows:
            r=D.copia(rows[rid]); c=r["inmutable"]["cohorte"]
            a=self._permiso("SEGUIR_EFECTIVIDAD",c,ahora)
            ev=next((e for e in r["eventos"] if e["tipo"]=="APROBAR"),None)
            if ev is None or any(self._activos(rows,c,mes(ev["vigente_desde"],k),ahora)[-1:]!=[rid] for k in range(6)):
                raise ValueError("sin exposicion vigente completa")
            start=ev["vigente_desde"]
            prev=self._activos(rows,c,mes(start,-1),ev["fecha"])
            baseline=rows[prev[-1]]["inmutable"]["candidato"] if prev else 1.
        if ahora[:7]!=mes(start,6) or D.fecha(ahora).day!=1:
            raise ValueError("seguimiento fuera de ventana")
        v=_filas(self.d,c,start,ahora[:7],ahora)
        if not _ventana(v,start,6):
            return dict(estado="NO_ESTIMABLE",n=len(v))
        old=sum(abs(f["valor"]-baseline) for f in v)/6
        new=sum(abs(f["valor"]-r["inmutable"]["candidato"]) for f in v)/6
        return dict(estado="PROPONER_REVERSA" if new>old else "MANTENER",n=6,mae_anterior=old,mae_vigente=new,
                    evidencia=D.huella(v),observaciones=v,autoridad=a,aplicado=False)

    def proyectar(self,c,periodo,corte,totales,esperado):
        """Escenario condicional de precio MD, no ahorro causal ni caja.
        Entradas de servidor: mismos recurso/alcance/volumen y totales conciliados.
        No aplica el factor a todo ABC ni modifica el resultado REAL.
        """
        if periodo<D.iso(corte)[:7]:
            raise ValueError("proyeccion retrospectiva")
        v=self.vigente(c,periodo,corte)
        t=D.copia(totales)
        if set(t)!={"ventas","MD","PD","SD","CIF","GAD","GVT","GFI"}:
            raise ValueError("totales incompletos")
        if any(cantidad(x) is None for x in t.values()):
            raise ValueError("total ausente")
        esperado=cantidad(esperado)
        if esperado is None or t["MD"]<=0 or esperado>t["MD"] or esperado*v["factor"]>t["MD"]:
            raise ValueError("puente de precio incompatible")
        f=1.-esperado*v["factor"]/t["MD"]
        base=margen_escenario(t,{})
        marginal=margen_escenario(t,{"precio_material":f})
        return dict(**v,precio_material=f,margen=marginal,impacto_esperado=marginal-base,
                    periodo=periodo,condicional=True,causalidad=False,autorizable=False)

    def recomendar(self,alternativas,periodo,corte,totales):
        # Orden consultivo por el margen del escenario, no orden ejecutiva.
        if len(alternativas)<2 or len({c["alternativa"] for c,_ in alternativas})!=len(alternativas):
            raise ValueError("alternativas ambiguas")
        if len({D.huella(c["identidad"]) for c,_ in alternativas})!=1:
            raise ValueError("ambitos no comparables")
        return sorted([dict(alternativa=c["alternativa"],**self.proyectar(c,periodo,corte,totales,x))
                       for c,x in alternativas],key=lambda r:(-r["margen"],r["alternativa"]))

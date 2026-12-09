"""T15-R: consulta consolidada de aprendizaje y valor de medición.
Usar desde un checkout autorizado, con REYNA detenido para una lectura coherente.
No captura, no decide, no instala, no recalcula ni modifica fuentes.
"""
import argparse
from calendar import monthrange
from datetime import date
from pathlib import Path
from copy import deepcopy
import json, re
from reyna_local import aprendizaje_v2 as V, medicion_local_dt as M
from reyna_local import calculo_local as C, libro_dbd as B
from reyna_local.contrato import validar
from reyna_local.experiencias_aprendizaje import IDENTIDAD, periodo, huella

def _need(ok, msg):
    if not ok: raise ValueError(msg)

def _json(path):
    def pairs(rows):
        d={}
        for k,v in rows:
            _need(k not in d,"JSON duplicado")
            d[k]=v
        return d
    def constant(x): raise ValueError("JSON no finito")
    _need(path.resolve()==path and path.is_file(),"Publicación ausente o ruta no válida")
    with path.open("rb") as f: raw=f.read(32*1024*1024+1)
    _need(len(raw)<=32*1024*1024,"Publicación excede límite")
    r=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=constant)
    _need(isinstance(r,dict),"Publicación inválida")
    return raw,r

def _moneda_funcional(libro, empresa, publicada):
    """Cotejo de identidad y moneda; nunca corrige etiquetas de resultados sellados."""
    cab, filas = B._tablas(libro, ["EMPRESA"]).get("EMPRESA", ([], []))
    _need(cab.count("EMP_COD")==1 and cab.count("EMP_MON_FUN")==1 and
          len(filas)==1 and str(filas[0].get("EMP_COD") or "")==empresa,
          "EMPRESA: identidad del libro ausente o ambigua")
    moneda = filas[0].get("EMP_MON_FUN")
    _need(isinstance(moneda,str) and re.fullmatch(r"[A-Z]{3}",moneda) is not None,
          "EMPRESA: moneda funcional ausente o inválida")
    _need(publicada==moneda,"Moneda funcional de publicación incompatible; no relabelar REAL")
    return moneda


def _monetario(r, docs, fuente_actual, actividad, moneda):
    """Consume únicamente una medición ya publicada, en su unidad original."""
    candidatos=[i for i in r.get("inductores_propuestos",[]) if i.get("actividad")==actividad]
    _need(len(candidatos)<=1,"Actividad ambigua")
    v=candidatos[0].get("valor_medicion") if candidatos else None
    motivo="Diagnóstico G01 ausente"
    monetario=dict(actividad=actividad,unidad=moneda,estado="NO_ESTIMABLE",valor_medicion=None)
    if isinstance(v,dict):
        if actividad not in docs or fuente_actual.get("sha256") is None or v.get("fuente_local")!=fuente_actual:
            motivo="Fuente/política actual no coincide con la publicación; recalcular REAL"
        elif docs[actividad].get("moneda")!=moneda:
            motivo="Moneda declarada en la fuente de medición incompatible"
        elif not all(v.get(k) is False for k in ("cambia_el_libro","ahorro_real_acreditado","autoridad_empresarial_acreditada","causalidad_acreditada")):
            motivo="Límites consultivos incompatibles"
        elif any(a.get("estado")!="NO_ESTIMABLE" and a.get("unidad")!=moneda for a in v.get("alternativas",[])):
            motivo="Unidad monetaria incompatible"
        elif v.get("estado") not in ("PILOTO_CONSULTIVO","SIN_PRIORIDAD","NO_ESTIMABLE"):
            motivo="Estado monetario incompatible"
        else:
            monetario.update(estado=v["estado"],valor_medicion=deepcopy(v))
            motivo=v.get("motivo")
    monetario["motivo"]=motivo
    return monetario


def _fecha_fx(valor):
    _need(isinstance(valor,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",valor) is not None,
          "FX: fecha explícita ISO requerida")
    return date.fromisoformat(valor)


def _numero_fx(valor, positivo=False):
    from decimal import Decimal, InvalidOperation
    from math import isfinite
    _need(valor is not None and not isinstance(valor,bool),"FX: número explícito requerido")
    try:
        d=Decimal(str(valor))
    except (InvalidOperation,ValueError):
        raise ValueError("FX: número inválido") from None
    _need(d.is_finite() and isfinite(float(d)) and (d>0 if positivo else d>=0),"FX: número fuera de dominio")
    # El motor nativo recibe TC float: no permitir un TC que se vuelva cero al convertirlo.
    _need(not positivo or float(d)>0,"FX: TC no representable")
    return d


def _exposicion_fx(libro, empresa, mes, moneda, huella_libro, filas):
    """Escenario consultivo declarado por el backend; sin fuente, se abstiene.
    Cada fila es una exposición bruta futura de un recurso. No es posición neta,
    diferencia contable, caja, precio firme ni una revalorización histórica.
    """
    from decimal import Decimal
    from math import isfinite
    from reyna_local.flujo import valor_linea
    estado=dict(estado="NO_ESTIMABLE",moneda_funcional=moneda,filas=[],
                alcance="EXPOSICION_BRUTA_FUTURA_DECLARADA_NO_CAJA_NI_POSICION_NETA",
                cambia_el_libro=False)
    if filas is None or filas==[]:
        return estado|dict(motivo="Sin fuente explícita de exposición futura")
    _need(isinstance(filas,list),"FX: filas de escenario requeridas")
    _need(isinstance(huella_libro,str) and re.fullmatch(r"[0-9a-f]{64}",huella_libro) is not None,
          "FX: versión del libro ausente")
    moneda=_moneda_funcional(libro,empresa,moneda)
    cab, recursos=B._tablas(libro,["RECURSO"]).get("RECURSO",([],[]))
    _need(all(cab.count(k)==1 for k in ("REC_COD","REC_EMP","REC_UNI")),"FX: catálogo de recursos sin identidad/unidad")
    y,m=map(int,mes.split("-"))
    fin=date(y,m,monthrange(y,m)[1])
    corte=y*12+m
    campos={"empresa","recurso","periodo","unidad","moneda_original","moneda_funcional",
            "cantidad","precio_documento","tc_base","tc_escenario","fecha_tc","fuente_tc",
            "disponible_en","fuente_escenario","huella_libro"}
    vistos=set()
    salidas=[]
    for f in filas:
        _need(isinstance(f,dict) and set(f)==campos,"FX: contrato de escenario incompleto")
        _need((f["empresa"],f["moneda_funcional"],f["huella_libro"])==(empresa,moneda,huella_libro),
              "FX: ámbito, moneda funcional o versión incompatible")
        _need(all(isinstance(f[k],str) and f[k].strip() for k in
                  ("recurso","unidad","fuente_tc","fuente_escenario")),"FX: recurso, unidad o fuente ausente")
        rec=[r for r in recursos if str(r.get("REC_COD") or "")==f["recurso"] and str(r.get("REC_EMP") or "")==empresa]
        _need(len(rec)==1 and rec[0].get("REC_UNI")==f["unidad"],"FX: recurso o unidad física incompatible")
        orig=f["moneda_original"]
        _need(isinstance(orig,str) and re.fullmatch(r"[A-Z]{3}",orig) is not None,"FX: moneda original inválida")
        futuro=f["periodo"]
        _need(isinstance(futuro,str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])",futuro) is not None,
              "FX: periodo de escenario inválido")
        yy,mm=map(int,futuro.split("-"))
        _need(corte<yy*12+mm<=corte+6,"FX: escenario fuera de seis meses futuros")
        _need(_fecha_fx(f["fecha_tc"])<=_fecha_fx(f["disponible_en"])<=fin,
              "FX: tipo de cambio o fuente posterior al corte")
        k=(f["recurso"],futuro,orig,moneda)
        _need(k not in vistos,"FX: exposición duplicada")
        vistos.add(k)
        q,p=(_numero_fx(f[x]) for x in ("cantidad","precio_documento"))
        tb,te=(_numero_fx(f[x],True) for x in ("tc_base","tc_escenario"))
        _need(orig!=moneda or tb==te==1,"FX: moneda idéntica exige TC=1")
        # Reutilizar C38-2: un único mecanismo de valoración. No convertir hechos.
        lin={"LIN_CAN":str(q),"LIN_CU_DOC":str(p)}
        v=lambda tc: valor_linea(lin,tc=float(tc),decimal=True)
        original,base,estres=v(Decimal(1)),v(tb),v(te)
        _need(all(x.is_finite() and isfinite(float(x)) for x in (original,base,estres,estres-base)),"FX: valor no finito")
        salidas.append(dict(f,importe_original=float(original),
            valor_funcional_base=float(base),valor_funcional_escenario=float(estres),
            exposicion_original=float(original) if orig!=moneda else 0.0,
            sensibilidad_fx=float(estres-base),convencion="FUNCIONAL_POR_ORIGINAL",
            procedencia="DECLARACION_BACKEND_NO_AUTENTICADA",
            unidad_importe_original=orig,unidad_impacto=moneda))
    return estado|dict(estado="ESCENARIO_DECLARADO",filas=salidas,motivo=None)


def consultar(root, clave, mes, identidad, actividad, *, seguimiento=None):
    """Seguimiento opcional SOLO para backend confiable: (Autoridad, proveedor nativo).
    CLI no acepta autoridad ni fuentes de seguimiento del usuario.
    """
    root=Path(root).resolve()
    _need(root.is_dir() and isinstance(clave,str) and re.fullmatch(r"[a-z0-9_]{1,60}",clave),"Ámbito inválido")
    periodo(mes)
    _need(mes<date.today().strftime("%Y-%m"),"Solo períodos cerrados")
    _need(isinstance(identidad,dict) and set(identidad)==set(IDENTIDAD) and
          all(isinstance(v,str) and v.strip() for v in identidad.values()) and
          identidad["magnitud"] in ("consumo","merma"),"Identidad física incompleta")
    _need(isinstance(actividad,str) and actividad.strip(),"Actividad requerida")
    y,m=map(int,mes.split("-")); fin=date(y,m,monthrange(y,m)[1]).isoformat()
    p=root/"resultados"/f"{clave}_{mes}_REAL.json"
    raw,r=_json(p)
    _need(not validar(r),"Contrato RESULTADOS inválido")
    s=r.get("sello") or {}
    _need(r["sintesis"]=="REAL" and r["periodo_actual"]==mes and
          r["empresa"].get("codigo")==identidad["empresa"] and
          (s.get("empresa_id") or Path(s.get("libro","")).stem)==clave,"Publicación de otro ámbito")
    _need(C.verificar_sello(root,r).get("estado")=="VIGENTE","Sello REAL no vigente")
    libro=C.ruta_libro(root,clave)
    _need(B.empresa(libro)[0]==identidad["empresa"],"Libro de otra empresa")
    moneda=_moneda_funcional(libro,identidad["empresa"],r["moneda"])
    activo=V.vigente(root,clave,identidad,mes,conocido_hasta=fin)
    fisico=dict(identidad=deepcopy(identidad),estado="SIN_VERSION_A05_VIGENTE",registro=None,
                seguimiento={"estado":"NO_CONSULTADO","motivo":"Requiere fuente y autoridad nativas"})
    if activo:
        fisico.update(estado="VERSION_A05_VIGENTE",registro=deepcopy(activo))
    if seguimiento is not None:
        auth,provider=seguimiento
        V._autorizar(auth,clave,identidad["empresa"],"SEGUIMIENTO")
        _need(callable(provider),"Falta proveedor nativo")
        fuente=provider(clave,identidad["objeto"],identidad["recurso"],identidad["magnitud"],"seguimiento")
        _need(fuente["clave"]==clave and fuente["identidad"]==identidad and fuente["evaluacion"]<=fin,
              "Fuente de seguimiento incompatible o posterior al corte")
        seg=V.diagnosticar_reversion(root,clave,identidad,fuente,mes)
        _need(seg.get("identificador") in (None,(activo or {}).get("id")),"Versión de seguimiento inconsistente")
        fisico["seguimiento"]=seg
    docs,fuente_actual=M.fuente_local(root,clave,identidad["empresa"],mes,s["huella_libro"])
    monetario=_monetario(r,docs,fuente_actual,actividad,moneda)
    # Detectar cambios durante la consulta. No sustituye el requisito de detener REYNA.
    _need(_json(p)[0]==raw and C.verificar_sello(root,r).get("estado")=="VIGENTE","Publicación/libro cambió")
    _need(V.vigente(root,clave,identidad,mes,conocido_hasta=fin)==activo,"Historial A05 cambió")
    _need(M.fuente_local(root,clave,identidad["empresa"],mes,s["huella_libro"])[1]==fuente_actual,"Fuente de medición cambió")
    out=dict(schema="REYNA_T15R_CONSULTA_V1",empresa_id=clave,empresa=identidad["empresa"],periodo=mes,
             fecha_consulta=date.today().isoformat(),sello_real=deepcopy(s),fisico=fisico,monetario=monetario,
             procedencia_resultado=r.get("tipo_evidencia","PUBLICACION_LOCAL_SELLADA_NO_CERTIFICADA"),
             alcance_integridad="SELLO DE CONTENIDO NO AUTENTICA ACTOR NI HECHOS",
             relacion="MISMA_EMPRESA_Y_CORTE; NO PRUEBA NEXO CAUSAL ENTRE OBJETO/RECURSO Y ACTIVIDAD",
             autoriza_operacion=False,ahorro_real_acreditado=False,cambia_el_libro=False)
    out["huella_informe"]=huella(out)
    return out

def consultar_exposicion(root, clave, mes, identidad, actividad, filas, *, seguimiento=None):
    """Puerto focal separado para T17/C0. No se habilita en HTTP/HTML ni CLI.
    Las filas deben provenir del backend, con procedencia explícita. El informe
    consultivo original conserva su contrato. No autoriza fuentes ni operaciones.
    """
    informe=consultar(root,clave,mes,identidad,actividad,seguimiento=seguimiento)
    root=Path(root).resolve()
    p=root/"resultados"/f"{clave}_{mes}_REAL.json"
    raw,r=_json(p)
    _need(r.get("sello")==informe["sello_real"] and r.get("moneda")==informe["monetario"]["unidad"] and
          C.verificar_sello(root,r).get("estado")=="VIGENTE","FX: publicación cambió")
    libro=C.ruta_libro(root,clave)
    fx=_exposicion_fx(libro,identidad["empresa"],mes,r["moneda"],r["sello"]["huella_libro"],filas)
    _need(_json(p)[0]==raw and C.verificar_sello(root,r).get("estado")=="VIGENTE",
          "FX: publicación/libro cambió")
    out=dict(consulta=informe,exposicion_fx=fx,autoriza_operacion=False,cambia_el_libro=False)
    out["huella_informe"]=huella(out)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos",required=True,type=Path);p.add_argument("--empresa-id",required=True)
    p.add_argument("--periodo",required=True);p.add_argument("--actividad",required=True)
    for k in IDENTIDAD:p.add_argument("--"+k,required=True)
    a=p.parse_args()
    i={k:getattr(a,k) for k in IDENTIDAD}
    print(json.dumps(consultar(a.datos,a.empresa_id,a.periodo,i,a.actividad),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=="__main__":main()

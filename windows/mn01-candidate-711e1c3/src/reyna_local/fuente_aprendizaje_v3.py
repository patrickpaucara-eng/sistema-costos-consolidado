"""A05 residual: captura prospectiva desde publicación REAL nativa sellada.

No reconstruye disponibilidad histórica, no admite filas del navegador, no inventa
régimen, no usa costo asignado como consumo. Solo órdenes terminadas y material
con variación física completa; proceso/WIP, merma sin dato y fuentes incompletas
se abstienen. La autoridad se inyecta desde el servidor; no se configura aquí.
"""
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
import json, os
from . import aprendizaje_v2 as V
from . import aprendizaje as A
from .experiencias_aprendizaje import fecha, periodo, cantidad, huella, preparar
from . import calculo_local as C
from . import libro_dbd as B

def _dir(root,clave,identidad):
    return V._ruta(root,clave).parent / "fuentes_a05" / clave / huella(identidad)

def _disponibilidad_cerrada(row):
    """El archivo nativo solo contiene meses ya cerrados, también al releer."""
    mes=periodo(row["periodo"])
    disponible=fecha(row["disponible"])
    if disponible[:7]<=mes:
        raise ValueError("Fuente sin mes cerrado al momento de captura")
    return disponible

def _unico(filas,pred,nombre):
    rows=[r for r in filas if pred(r)]
    if len(rows)!=1:raise ValueError(f"{nombre}: identidad ausente o ambigua")
    return rows[0]

def _capturar_fila(root,clave,identidad,mes,hoy):
    import puerto_lectura as P
    if set(identidad)!={"empresa","objeto","recurso","magnitud","unidad","regimen"}:
        raise ValueError("Identidad incompleta")
    for x in identidad.values():V._texto(x)
    from .fuente_fisica_aprendizaje import PREFIX, medir
    fisico=identidad["regimen"].startswith(PREFIX)
    if not fisico and identidad["magnitud"]!="consumo":raise ValueError("Merma: fuente física nativa no acreditada")
    V._ruta(root,clave)
    periodo(mes); fecha(hoy)
    if mes>=hoy[:7]:raise ValueError("Periodo no terminado")
    path=Path(root)/"resultados"/f"{clave}_{mes}_REAL.json"
    if path.is_symlink() or path.parent.is_symlink():raise ValueError("Publicación no admisible")
    r=json.loads(path.read_text(encoding="utf-8"))
    emp,prod,rec=(identidad[k] for k in ("empresa","objeto","recurso"))
    if r.get("sintesis")!="REAL" or r.get("periodo_actual")!=mes or r.get("empresa",{}).get("codigo")!=emp:
        raise ValueError("Publicación de otro ámbito")
    if not r.get("control") or any(x.get("ok") is not True for x in r["control"]):
        raise ValueError("Publicación sin controles de conciliación favorables")
    if C.verificar_sello(root,r).get("estado")!="VIGENTE":
        raise ValueError("Publicación no vigente o alterada")
    libro=C.ruta_libro(root,clave)
    if libro.is_symlink():raise ValueError("Libro no admisible")
    original=B.huella(libro)
    if original!=r["sello"]["huella_libro"]:raise ValueError("Libro no conciliado")
    if B.empresa(libro)[0]!=emp:raise ValueError("Empresa del libro incompatible")
    tables=P.leer(libro,["COMPONENTE","OBJETO","RECURSO"])
    recurso=_unico(tables["RECURSO"],lambda x:str(x.get("REC_COD"))==rec and x.get("REC_EMP")==emp,"Recurso")
    unidad="%" if fisico and identidad["magnitud"]=="merma" else str(recurso.get("REC_UNI"))+"/u"
    if identidad["unidad"]!=unidad:
        raise ValueError("Unidad incompatible con el libro")
    cmp=_unico(tables["COMPONENTE"],lambda x:str(x.get("CMP_PRO"))==prod and str(x.get("CMP_REC"))==rec and x.get("CMP_EMP")==emp,"Componente")
    if fisico:
        tables.update(P.leer(libro,["EVENTO","LINEA","DESECHO","RECHAZO","MEDIDA","CRITERIO"]))
        m=medir(tables,r,identidad,mes,cmp)
        if B.huella(libro)!=original:raise ValueError("El libro cambió durante la captura")
        return dict(m,identidad=dict(identidad),periodo=mes,disponible=hoy,
                    huella_libro=original,huella_resultado=r["sello"]["huella_resultado"],
                    fuente=f"REAL:{clave}:{mes}:{r['sello']['huella_resultado']}")
    nominal=cantidad(cmp.get("CMP_CAN_EST"))
    if nominal is None:raise ValueError("Estándar nominal ausente")
    # El motor existente multiplica consumo por (1+merma). No aprender
    # consumo bruto como neto cuando la merma física no está desagregada.
    if cantidad(cmp.get("CMP_MERMA")) != 0:
        raise ValueError("Merma no nula o desconocida: falta fuente física neta")
    if r.get("perdidas") or r.get("rechazos"):
        raise ValueError("Pérdidas o rechazos: requiere desagregación física por orden")
    orders=[o for o in r.get("objetos",[]) if str(o.get("producto"))==prod]
    if not orders or len({str(o["codigo"]) for o in orders})!=len(orders):
        raise ValueError("Órdenes no identificadas")
    suma=0.0; unidades=0.0; detalle=[]
    for o in orders:
        code=str(o["codigo"])
        obj=_unico(tables["OBJETO"],lambda x:str(x.get("OBJ_NUM"))==code and x.get("OBJ_EMP")==emp,"Orden")
        if str(obj.get("OBJ_PRO"))!=prod or obj.get("OBJ_EST")!="T" or str(obj.get("OBJ_TIPO") or "").upper()=="PROCESO":
            raise ValueError("Orden no terminal o proceso no admitido")
        q=cantidad(o.get("cantidad")); qlib=cantidad(obj.get("OBJ_CAN"))
        if q is None or q<=0 or q!=qlib:raise ValueError("Producción buena no conciliada")
        var=_unico(r.get("variaciones",[]),lambda x:str(x.get("orden"))==code and str(x.get("material"))==rec,"Consumo físico")
        real=cantidad(var.get("q_real")); standard=cantidad(var.get("q_estandar"))
        if real is None or standard is None:raise ValueError("Consumo físico ausente")
        from math import isclose
        if not isclose(standard,nominal*q,rel_tol=1e-8,abs_tol=1e-5):
            raise ValueError("Estándar físico no conciliado")
        suma+=real;unidades+=q
        detalle.append({"orden":code,"cantidad":q,"consumo":real})
    if B.huella(libro)!=original:raise ValueError("El libro cambió durante la captura")
    return {"identidad":dict(identidad),"periodo":mes,"disponible":hoy,"nominal":nominal,
            "valor":suma/unidades,"detalle":detalle,"huella_libro":original,
            "huella_resultado":r["sello"]["huella_resultado"],
            "fuente":f"REAL:{clave}:{mes}:{r['sello']['huella_resultado']}"}

@A._sincronizado
def capturar(root,clave,identidad,mes,autoridad):
    """Registro append-only. Fecha real del servidor, no fecha histórica declarada."""
    V._autorizar(autoridad,clave,identidad["empresa"],"CAPTURAR")
    row=_capturar_fila(root,clave,identidad,mes,date.today().isoformat())
    row.update(actor=autoridad.actor,referencia=autoridad.referencia)
    directory=_dir(root,clave,identidad)
    if any(x.is_symlink() for x in (directory,directory.parent,directory.parent.parent)):
        raise ValueError("Ruta fuente inválida")
    directory.mkdir(parents=True,exist_ok=True)
    path=directory/(mes+".json")
    if path.is_symlink():raise ValueError("Ruta fuente inválida")
    if path.exists():
        old=json.loads(path.read_text(encoding="utf-8"))
        if old.get("huella")!=huella({k:v for k,v in old.items() if k!="huella"}):
            raise ValueError("Fuente anterior alterada")
        _disponibilidad_cerrada(old)
        if any(old.get(k)!=row.get(k) for k in ("identidad","periodo","nominal","valor","huella_libro","huella_resultado")):
            raise ValueError("Fuente ya registrada con otra versión; requiere rectificación autorizada")
        return old
    row["huella"]=huella(row)
    tmp=None
    try:
        with NamedTemporaryFile("w",encoding="utf-8",dir=directory,delete=False) as f:
            tmp=Path(f.name);json.dump(row,f,ensure_ascii=False,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
        # Link is atomic and never overwrites a prior captured month.
        os.link(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
    return row

def fuente(root,clave,identidad,corte,evaluacion,politica_id,*,n_minimo=6,mejora_minima=.05):
    """Forma el contrato V2 sin aceptar datos ni fechas de disponibilidad del cliente."""
    fecha(corte);fecha(evaluacion)
    if evaluacion>date.today().isoformat():raise ValueError("Evaluación futura")
    rows=[]
    directory=_dir(root,clave,identidad)
    if any(x.is_symlink() for x in (directory,directory.parent,directory.parent.parent)):
        raise ValueError("Ruta fuente inválida")
    for path in sorted(directory.glob("*.json")):
        if path.is_symlink():raise ValueError("Ruta fuente inválida")
        x=json.loads(path.read_text(encoding="utf-8"))
        if x.get("huella")!=huella({k:v for k,v in x.items() if k!="huella"}) or x.get("identidad")!=identidad or path.stem!=x.get("periodo"):
            raise ValueError("Fuente alterada o identidad incompatible")
        if _disponibilidad_cerrada(x)<=evaluacion and x["periodo"]<evaluacion[:7]:rows.append(x)
    # Nominal contemporáneo al corte, no una versión posterior.
    base=[x for x in rows if x["periodo"]<corte[:7] and x["disponible"]<=corte]
    if not base:raise ValueError("Sin nominal acreditado al corte; no estimable")
    nominal=base[-1]["nominal"]
    if any(x["nominal"]!=nominal for x in rows):
        raise ValueError("Cambio de nominal; separar régimen antes de aprender")
    filas=[dict(identidad,id=x["huella"],periodo=x["periodo"],disponible=x["disponible"],fuente=x["fuente"],valor=x["valor"]) for x in rows]
    prep=preparar(filas,identidad,corte,evaluacion,minimo=max(6,n_minimo))
    if len(prep["entrenamiento"])<12 or len(prep["validacion"])<6:
        raise ValueError(f'No estimable: requiere 12+6 observaciones disponibles; {len(prep["entrenamiento"])}+{len(prep["validacion"])}')
    return dict(clave=clave,identidad=dict(identidad),version_fuente=huella(rows),politica_id=V._texto(politica_id),
        filas=filas,corte=corte,evaluacion=evaluacion,nominal=nominal,n_minimo=max(6,n_minimo),mejora_minima=mejora_minima)

def proveedor_nativo(root,politica):
    """Callback compatible con el host V2; politica viene de servidor acreditado.
    No se instala automáticamente ni se permite que el cliente suministre política.
    """
    if not callable(politica):raise TypeError("Falta política acreditada")
    def resolver(clave,objeto,recurso,magnitud,accion):
        p=politica(clave,objeto,recurso,magnitud,accion)
        if not isinstance(p,dict):raise ValueError("No hay política aplicable")
        i=p["identidad"]
        if any(i.get(k)!=v for k,v in (("objeto",objeto),("recurso",recurso),("magnitud",magnitud))):
            raise ValueError("Política de otro ámbito")
        return fuente(root,clave,i,p["corte"],p["evaluacion"],p["politica_id"],
                      n_minimo=p.get("n_minimo",6),mejora_minima=p.get("mejora_minima",.05))
    return resolver

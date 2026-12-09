"""Frontera local A06 v2. Escenarios declarados, nunca hechos REAL.
Los importes de la proyección se leen del motor; no se vuelve a valorar ABC.
Registro SQLite separado, autorizado por el propietario local para simulaciones.
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from hashlib import sha256
from datetime import date, datetime, timezone
from contextlib import closing
from copy import deepcopy
import json, re, sqlite3

VERSION = "REYNA_A06_ESCENARIO_v2"
CENT = Decimal("0.01")
def exigir(ok, mensaje):
    if not ok:
        raise ValueError(mensaje)

def canon(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")

def huella(x):
    return sha256(canon(x)).hexdigest()

def num(x, campo, *, negativo=False):
    exigir(type(x) in (int,float), campo+" ausente o no numérico")
    try:
        d=Decimal(str(x))
        exigir(d.is_finite() and abs(d)<=Decimal("1000000000000") and (negativo or d>=0),campo+" fuera de dominio")
        return d
    except InvalidOperation as exc:
        raise ValueError(campo+" inválido") from exc

def dinero(x):
    return x.quantize(CENT,rounding=ROUND_HALF_UP)

def meses(corte):
    exigir(isinstance(corte,str) and bool(re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",corte)),"corte inválido")
    d=date.fromisoformat(corte+"-01")
    return [f"{(d.year*12+d.month-1+i)//12:04d}-{(d.year*12+d.month-1+i)%12+1:02d}" for i in range(1,7)]

def identidad(r, empresa_id):
    exigir(isinstance(empresa_id,str) and bool(re.fullmatch(r"[a-z0-9_]{1,60}",empresa_id)),"ámbito inválido")
    exigir(r.get("sintesis")=="ESTIMADO","se requiere síntesis ESTIMADO")
    sello=r.get("sello") or {}
    exigir(isinstance(sello.get("huella_libro"),str) and bool(re.fullmatch(r"[a-f0-9]{64}",sello["huella_libro"])),"libro sin huella")
    from .calculo_local import huella_resultado
    exigir(sello.get("huella_resultado")==huella_resultado(r),"resultado alterado")
    exigir(sello.get("empresa_id")==empresa_id if empresa_id.startswith("esp_") else not sello.get("empresa_id") and Path(sello.get("libro","")).stem==empresa_id,"ámbito o libro divergente")
    exigir(isinstance(r.get("moneda"),str) and bool(re.fullmatch(r"[A-Z]{3}",r["moneda"])),"moneda inválida")
    serie=[s for s in r["serie"] if s["tipo"]=="PROYECTADO_DET"]
    exigir([s["periodo"] for s in serie]==meses(r["periodo_actual"]),"faltan seis meses proyectados nativos")
    exigir(isinstance(r.get("costeo_variable"),dict) and isinstance(r["costeo_variable"].get("no_controlables"),list),"controlabilidad no publicada")
    from .exportar import _propuestas_profesionales
    p,_=_propuestas_profesionales(r)
    exigir(all(isinstance(x.get("codigo"),str) and x["codigo"] for x in p) and len({x["codigo"] for x in p})==len(p),"propuestas ambiguas")
    return dict(empresa_id=empresa_id,empresa=r["empresa"]["codigo"],moneda=r["moneda"],corte=r["periodo_actual"],
        libro=sello["huella_libro"],base=huella(dict(serie=serie,propuestas=p,controlabilidad=r["costeo_variable"]["no_controlables"])))

CAB = {"schema","identidad","propuesta","fuente","modelo","caja_inicial","cxc_inicial","cxp_inicial","caja_minima","escenarios"}
FILA = {"periodo","unidades","consumo_base","consumo_alt","precio_base","precio_alt","otros_costos",
        "implementacion","control","horas","capacidad","calidad","calidad_minima","cobro_contado","pago_md_contado"}
def evaluar(r, empresa_id, doc):
    from . import a06_integral as integral
    if isinstance(doc,dict) and doc.get("schema")==integral.VERSION:
        return integral.evaluar(r,empresa_id,doc)
    ident=identidad(r,empresa_id)
    exigir(isinstance(doc,dict) and set(doc)==CAB and doc["schema"]==VERSION,"contrato A06 inválido")
    exigir(doc["identidad"]==ident,"identidad o proyección desactualizada")
    exigir(doc["modelo"]=="SIN_STOCK_OTROS_CONTADO_IR_NO_MODELADO","modelo de caja no soportado")
    exigir(isinstance(doc["fuente"],str) and 0<len(doc["fuente"].strip())<=500,"fuente declarada requerida")
    from .exportar import _propuestas_profesionales
    propuestas,_=_propuestas_profesionales(r)
    exigir(doc["propuesta"] in {x["codigo"] for x in propuestas},"propuesta no admisible")
    exigir(isinstance(doc["escenarios"],dict) and set(doc["escenarios"])=={"BASE","ESTRES"},"se requieren BASE y ESTRES")
    series=[s for s in r["serie"] if s["tipo"]=="PROYECTADO_DET"]
    saldo=[dinero(num(doc[k],k)) for k in ("caja_inicial","cxc_inicial","cxp_inicial")]
    minimo=dinero(num(doc["caja_minima"],"caja_minima"))
    salida={}
    for nombre,filas in doc["escenarios"].items():
        exigir(isinstance(filas,list) and len(filas)==6,"horizonte de seis meses requerido")
        cb=ca=saldo[0]; ar=saldo[1]; ab=aa=saldo[2]
        dr=dc=Decimal(0); resultados=[]; motivos=[]
        for f,s in zip(filas,series):
            exigir(isinstance(f,dict) and set(f)==FILA and f["periodo"]==s["periodo"],"fila mensual incompleta o fuera de horizonte")
            n={k:num(v,k) for k,v in f.items() if k!="periodo"}
            exigir(n["unidades"]>0 and all(n[k]<=1 for k in ("calidad","calidad_minima","cobro_contado","pago_md_contado")),"cantidad o proporción inválida")
            ventas=dinero(num(s["ventas"],"ventas"))
            coste=dinero(num(s["costo_total"],"costo_total"))
            mb=dinero(n["unidades"]*n["consumo_base"]*n["precio_base"])
            ma=dinero(n["unidades"]*n["consumo_alt"]*n["precio_alt"])
            otros=dinero(n["otros_costos"]); extra=dinero(n["implementacion"]+n["control"])
            exigir(mb+otros==coste and abs(ventas-coste-num(s["margen"],"margen",negativo=True))<=CENT,"base no concilia con proyección publicada")
            rb=ventas-mb-otros; ra=ventas-ma-otros-extra
            cobro=ar+dinero(ventas*n["cobro_contado"]); ar=ventas-dinero(ventas*n["cobro_contado"])
            pago_b=ab+dinero(mb*n["pago_md_contado"]); pago_a=aa+dinero(ma*n["pago_md_contado"])
            ab=mb-dinero(mb*n["pago_md_contado"]); aa=ma-dinero(ma*n["pago_md_contado"])
            fb=cobro-pago_b-otros; fa=cobro-pago_a-otros-extra
            cb+=fb; ca+=fa; dr+=ra-rb; dc+=fa-fb
            if n["horas"]>n["capacidad"]: motivos.append(f["periodo"]+":CAPACIDAD")
            if n["calidad"]<n["calidad_minima"]: motivos.append(f["periodo"]+":CALIDAD")
            if ca<minimo: motivos.append(f["periodo"]+":LIQUIDEZ")
            exigir(dc==dr+aa-ab and ca-cb==dc,"conciliación incremental fallida")
            resultados.append(dict(periodo=f["periodo"],ventas=float(ventas),margen_base=float(rb),margen_alt=float(ra),
                delta_margen=float(ra-rb),flujo_base=float(fb),flujo_alt=float(fa),delta_flujo=float(fa-fb),
                caja_base=float(cb),caja_alt=float(ca),cxc=float(ar),cxp_base=float(ab),cxp_alt=float(aa),
                cobros=float(cobro),pagos_md_base=float(pago_b),pagos_md_alt=float(pago_a)))
        salida[nombre]=dict(filas=resultados,delta_margen=float(dr),delta_caja=float(dc),caja_final_base=float(cb),caja_final_alt=float(ca),motivos=motivos)
    # No se llama VAN a margen ni a flujo antes IR. No se inventa probabilidad.
    recomendado=all(not x["motivos"] and x["delta_margen"]>0 and x["delta_caja"]>0 for x in salida.values())
    from .presentacion_resultados import revisar
    er=revisar(r)
    return dict(schema=VERSION,identidad=ident,documento_sha256=huella(doc),propuesta=doc["propuesta"],fuente_declarada=doc["fuente"],
        naturaleza="ESCENARIO_DECLARADO_NO_REAL",base_margen="MARGEN_DE_PROYECCION_PUBLICADO_NO_UTILIDAD_NETA",
        autoridad="SOLO_SIMULACION_LOCAL",autorizable=False,estado="RECOMENDACION_CONDICIONADA" if recomendado else "ABSTENCION",
        escenarios=salida,resultado_publicado=er,nota="Sin stock, otros costos al contado, saldo pendiente cobrado/pagado al mes siguiente; IR, CAPEX y gastos fuera de la proyección no modelados. No autoriza ejecución.")

def _db(root):
    path=Path(root)/"a06_escenarios.sqlite"
    exigir(not path.is_symlink(),"registro inválido")
    con=sqlite3.connect(path,timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS versiones (ambito TEXT, corte TEXT, revision INTEGER, documento TEXT NOT NULL, digest TEXT NOT NULL, fecha TEXT NOT NULL, PRIMARY KEY (ambito,corte,revision))")
    return con

def _nativo(root, empresa_id,corte, *, recalcular=False):
    from .calculo_local import calcular, verificar_sello
    from .contrato import validar
    exigir(isinstance(empresa_id,str) and bool(re.fullmatch(r"[a-z0-9_]{1,60}",empresa_id)),"ámbito inválido")
    meses(corte)
    if recalcular:
        r=calcular(root,corte,"ESTIMADO",empresa_id)
    else:
        ruta=Path(root)/"resultados"/f"{empresa_id}_{corte}_ESTIMADO.json"
        exigir(ruta.is_file() and not ruta.is_symlink(),"prepare primero la proyección ESTIMADO")
        r=json.loads(ruta.read_text(encoding="utf-8"))
    exigir(not validar(r) and r.get("periodo_actual")==corte and r.get("sintesis")=="ESTIMADO","publicación inválida")
    exigir(verificar_sello(root,r)["estado"]=="VIGENTE","resultado no vigente")
    identidad(r,empresa_id)
    return r

def preparar(root,empresa_id,corte):
    r=_nativo(root,empresa_id,corte,recalcular=True)
    ident=identidad(r,empresa_id)
    from .exportar import _propuestas_profesionales
    pro,_=_propuestas_profesionales(r)
    from .a06_integral import plantilla
    with closing(_db(root)) as con:
        rev=con.execute("SELECT COALESCE(MAX(revision),0) FROM versiones WHERE ambito=? AND corte=?",(empresa_id,corte)).fetchone()[0]
    return dict(identidad=ident,propuestas=pro,serie=[s for s in r["serie"] if s["tipo"]=="PROYECTADO_DET"],
        riesgo=[s for s in r["serie"] if s["tipo"]=="PROYECTADO_EST"],plantilla=plantilla(r,empresa_id),revision=rev,autorizable=False)

def registrar(root,empresa_id,corte,doc,revision):
    exigir(type(revision) is int and revision>=0,"revisión inválida")
    r=_nativo(root,empresa_id,corte)
    out=evaluar(r,empresa_id,doc)
    from .calculo_local import verificar_sello
    with closing(_db(root)) as con:
        with con:
            con.execute("BEGIN IMMEDIATE")
            exigir(verificar_sello(root,r)["estado"]=="VIGENTE","libro cambió durante captura")
            exigir(identidad(_nativo(root,empresa_id,corte),empresa_id)==out["identidad"],"proyección cambió durante captura")
            anterior=con.execute("SELECT revision,documento,digest FROM versiones WHERE ambito=? AND corte=? ORDER BY revision DESC LIMIT 1",(empresa_id,corte)).fetchone()
            actual=anterior[0] if anterior else 0
            if anterior:
                exigir(huella(json.loads(anterior[1]))==anterior[2],"registro previo alterado")
                if anterior[2]==out["documento_sha256"]:
                    return dict(revision=actual,repetido=True,resultado=out)
            exigir(revision==actual,"conflicto de revisión")
            con.execute("INSERT INTO versiones VALUES (?,?,?,?,?,?)",(empresa_id,corte,actual+1,canon(doc).decode(),out["documento_sha256"],datetime.now(timezone.utc).isoformat()))
            return dict(revision=actual+1,repetido=False,resultado=out)

def consultar(root,empresa_id,corte,revision=None):
    exigir(revision is None or type(revision) is int and revision>0,"revisión inválida")
    r=_nativo(root,empresa_id,corte)
    with closing(_db(root)) as con:
        sql="SELECT revision,documento,digest,fecha FROM versiones WHERE ambito=? AND corte=?"
        args=(empresa_id,corte)
        if revision is not None: sql+=" AND revision=?";args+=(revision,)
        x=con.execute(sql+" ORDER BY revision DESC LIMIT 1",args).fetchone()
    exigir(x is not None,"escenario no registrado")
    doc=json.loads(x[1]);exigir(huella(doc)==x[2],"registro alterado")
    return dict(revision=x[0],fecha=x[3],documento=doc,resultado=evaluar(r,empresa_id,doc))

def atender(root, body):
    exigir(isinstance(body,dict),"solicitud inválida")
    a=body.get("accion")
    campos={"preparar":{"accion","empresa","corte"},"registrar":{"accion","empresa","corte","documento","revision"},
            "consultar":{"accion","empresa","corte","revision"}}
    exigir(a in campos and set(body)==campos[a],"acción o campos inválidos")
    e,c=body["empresa"],body["corte"]
    if a=="preparar":return preparar(root,e,c)
    if a=="registrar":return registrar(root,e,c,body["documento"],body["revision"])
    return consultar(root,e,c,body["revision"])


def informe(root, body):
    """Exportación del escenario persistido y vigente, no de totales enviados por cliente."""
    from io import BytesIO
    from html import escape
    exigir(isinstance(body,dict) and set(body)=={"empresa","corte","revision","formato"},"solicitud de informe inválida")
    exigir(body["formato"] in ("xlsx","html","docx"),"formato no soportado")
    registro=consultar(root,body["empresa"],body["corte"],body["revision"])
    x=registro["resultado"]
    from .a06_integral import VERSION as INTEGRAL_VERSION
    if x["schema"]==INTEGRAL_VERSION:
        from .a06_documentos import exportar_integral
        return exportar_integral(registro,body["formato"])
    exigir(body["formato"] in ("xlsx","html"),"formato no soportado para versión v2")
    cab=[("Naturaleza",x["naturaleza"]),("Estado",x["estado"]),("Autorizable",False),
         ("Empresa",x["identidad"]["empresa"]),("Ámbito",x["identidad"]["empresa_id"]),
         ("Corte",x["identidad"]["corte"]),("Moneda",x["identidad"]["moneda"]),
         ("Revisión",registro["revision"]),("Propuesta",x["propuesta"]),
         ("Fuente declarada",x["fuente_declarada"]),("Documento SHA256",x["documento_sha256"]),
         ("Base SHA256",x["identidad"]["base"]),("Base de margen",x["base_margen"]),("Limitaciones",x["nota"])]
    resumen=[(n,v["delta_margen"],v["delta_caja"],v["caja_final_base"],v["caja_final_alt"],"; ".join(v["motivos"])) for n,v in x["escenarios"].items()]
    cols=["Escenario","Delta margen","Delta caja","Caja final base","Caja final alternativa","Motivos"]
    if body["formato"]=="html":
        def tabla(rows):
            return "<table>"+"".join("<tr>"+"".join("<td>"+escape(str(c))+"</td>" for c in fila)+"</tr>" for fila in rows)+"</table>"
        h="<!doctype html><html lang='es'><meta charset='utf-8'><title>A06: escenario financiero</title><style>body{font:15px system-ui;margin:2rem;color:#183047}table{border-collapse:collapse;margin:1rem 0}td{border:1px solid #cbd5e1;padding:.45rem}h1,h2{color:#163b56}</style><h1>REYNA · Escenario financiero (no REAL)</h1>"+tabla(cab)+"<h2>Resumen</h2>"+tabla([cols]+resumen)
        for n,v in x["escenarios"].items():
            claves=list(v["filas"][0]);h+="<h2>"+escape(n)+"</h2>"+tabla([claves]+[[f[k] for k in claves] for f in v["filas"]])
        return h.encode("utf-8"),"text/html; charset=utf-8","a06-escenario.html"
    from openpyxl import Workbook
    w=Workbook(); a=w.active;a.title="Identidad"
    def anexar(hoja,fila):
        hoja.append(list(fila))
        # Los textos declarados se preservan como texto, no fórmulas.
        for c in hoja[hoja.max_row]:
            if isinstance(c.value,str):c.data_type="s"
    for f in cab:anexar(a,f)
    a=w.create_sheet("Resumen");anexar(a,cols)
    for f in resumen:anexar(a,f)
    for n,v in x["escenarios"].items():
        a=w.create_sheet(n);claves=list(v["filas"][0]);anexar(a,claves)
        for f in v["filas"]:anexar(a,[f[k] for k in claves])
    for a in w:
        a.freeze_panes="B2"
        for c in a[1]:c.font=__import__("openpyxl").styles.Font(bold=True)
    b=BytesIO();w.save(b)
    return b.getvalue(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","a06-escenario.xlsx"

"""A04: preparar y validar expedientes consultivos mediante el cotizador nativo.
El responsable declara la evidencia; este comando no inventa probabilidades ni certifica precio.
"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
import argparse,json,threading,os
from . import riesgo_ot_host as H,riesgo_ot_local as R,riesgo_mixto_qt as M
from .calculo_local import ruta_libro,verificar_sello
from .__main__ import ReynaServer

def leer(path):return R._parse(R._read_bounded(path))
def raw(doc):return json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def digest(doc):return sha256(raw(doc)).hexdigest()

def nominal(root,solicitud,endpoint,key,producto,cutoff,evidence=None):
    R.require(endpoint in ("/api/cotizar","/api/pedido/cotizar"),"Ruta de cotizacion invalida")
    body,selected,d=H.separar(solicitud)
    R.require(selected is None and isinstance(key,str) and H.KEY.fullmatch(key),"Solicitud o expediente invalido")
    R.require(isinstance(producto,str) and producto.strip(),"Producto requerido")
    slug=body.get("empresa");R.require(isinstance(slug,str) and H.KEY.fullmatch(slug),"Empresa invalida")
    s=ReynaServer(root,0);t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:
        with urlopen(Request(f"http://127.0.0.1:{s.server_port}"+endpoint,data=raw(body),headers={"Content-Type":"application/json"}),timeout=120) as f:
            q=H.normalizar(json.load(f))
    finally:s.shutdown();t.join();s.server_close()
    base=q["periodo_base"];R.month(base)
    pub=Path(root)/"resultados"/f"{slug}_{base}_REAL.json";result=leer(pub)
    libro=ruta_libro(root,slug);R.require(verificar_sello(root,result)["estado"]=="VIGENTE","REAL no vigente")
    target=q.get("periodo_objetivo") or body.get("periodo");target=target if target and target!=base else None
    months=q.get("meses_proyectados") or body.get("meses") or (1 if target else 0)
    ctx=dict(empresa=result["empresa"]["codigo"],solicitud=key,producto=producto,regimen="CONSULTIVO",
             version_publicacion=sha256(pub.read_bytes()).hexdigest(),moneda="PEN",periodo_base=base,
             periodos_objetivo=[base] if M.es_mixto(q) and months==0 and target is None else R._periods(base,months,target))
    if q.get("universo_nominal_v2") is not None:
        from . import riesgo_mixto_qt_v2 as v2
        R.require(evidence is None,"V2 no acepta descomposición externa")
        universe,fixed=v2.universe(q,ctx)
    elif M.es_mixto(q):
        if evidence is None:
            _,fixed=M.borrador(q,ctx);universe=None
        else:universe,fixed=M.universe(q,ctx,evidence)
    else:
        R.require(evidence is None,"Descomposición mixta ajena")
        universe,fixed=R.universe(q,ctx)
    binding=R._binding(libro,result,pub,cutoff)
    return q,ctx,universe,fixed,binding,libro,result,pub,d,months,target
def borrador(root,solicitud,endpoint,key,producto,cutoff):
    q,ctx,u,f,b,*_=nominal(root,solicitud,endpoint,key,producto,cutoff)
    out={"estado":"BORRADOR_NO_VALIDADO","contexto":ctx,"binding":b,"huella_cotizacion":R.fingerprint(q),
            "universo":u,"fijo_pen":f,"entrada_requerida":{"dependencia":None,"fuente":None,"fijo_constante":None,"trayectorias":[],
            "observed_at":None,"available_at":None,"issued_at":None,"expires_at":None}}
    if M.es_mixto(q) and q.get("universo_nominal_v2") is None:out["entrada_requerida"]["descomposicion_fisica"]=M.borrador(q,ctx)[0]
    return out
def validar(root,solicitud,endpoint,key,producto,cutoff,entrada,responsable,salida):
    R.require(isinstance(responsable,str) and responsable.strip(),"Responsable requerido")
    keys={"dependencia","fuente","fijo_constante","trayectorias","observed_at","available_at","issued_at","expires_at"}
    R.require(isinstance(entrada,dict) and set(entrada) in (keys,keys|{"descomposicion_fisica"}),"Entrada de evidencia incompleta")
    physical=entrada.get("descomposicion_fisica")
    q,ctx,u,f,b,book,result,pub,d,months,target=nominal(root,solicitud,endpoint,key,producto,cutoff,physical)
    R.require(not M.es_mixto(q) or q.get("universo_nominal_v2") is not None or physical is not None,"Falta descomposición física mixta")
    law={k:entrada[k] for k in ("dependencia","fuente","fijo_constante","trayectorias")}
    if physical is not None:law["descomposicion_fisica"]=physical
    law.update(contexto=ctx,huella_cotizacion=R.fingerprint(q))
    envelope={k:entrada[k] for k in ("observed_at","available_at","issued_at","expires_at")}
    envelope.update(schema=R.SCHEMA,purpose="ESCENARIO_CONSULTIVO",binding=b,law=law)
    data=raw(envelope);pin=sha256(data).hexdigest()
    entry={"empresa":solicitud["empresa"],"solicitud_sha256":d,"producto":producto,"regimen":"CONSULTIVO","version_publicacion":ctx["version_publicacion"],"cutoff":cutoff,"fuente":"ley.json","sha256_fuente":pin,"responsable":responsable.strip()}
    register=raw({"schema":H.SCHEMA,"expedientes":{key:entry}})
    with TemporaryDirectory() as td:
        source=Path(td)/"ley.json";source.write_bytes(data)
        cfg={k:entry[k] for k in ("producto","regimen","version_publicacion","cutoff","sha256_fuente")}
        cfg.update(solicitud=key,publicacion=pub,fuente=source)
        z=R.aplicar_desde_servidor(q,book,result["empresa"]["codigo"],result,months,target,cfg)
        R.require(z["escenario_conjunto_ot"]["estado"]=="ESCENARIO_CONJUNTO","Evidencia rechazada: "+str(z["escenario_conjunto_ot"].get("motivo")))
        R.require(z["cotizacion_firme"] is False and not z["presentacion_riesgo_ot"]["autorizable"],"Contrato consultivo incumplido")
    out=Path(salida);out.mkdir(parents=False,exist_ok=False)
    (out/"ley.json").write_bytes(data);(out/"registro.json").write_bytes(register)
    return {"estado":"ESCENARIO_CONSULTIVO","registro":str((out/"registro.json").resolve()),"pin":sha256(register).hexdigest(),"presentacion":z["presentacion_riesgo_ot"]}
def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("accion",choices=["borrador","validar"])
    for k in ("root","solicitud","endpoint","id","producto","cutoff","salida"):a.add_argument("--"+k,required=True)
    a.add_argument("--entrada");a.add_argument("--responsable");a.add_argument("--confirmar-configuracion-local",action="store_true")
    o=a.parse_args(argv)
    try:
        args=(Path(o.root),leer(o.solicitud),o.endpoint,o.id,o.producto,o.cutoff)
        if o.accion=="borrador":
            z=borrador(*args)
            with Path(o.salida).open("xb") as f:f.write(raw(z))
        else:
            R.require(o.confirmar_configuracion_local and o.entrada,"Confirme evidencia y configuracion funcional local")
            z=validar(*args,leer(o.entrada),o.responsable,o.salida)
        print(json.dumps(z,ensure_ascii=False,indent=2));return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
        print("RECHAZADO: "+str(exc));return 2
if __name__=="__main__":raise SystemExit(main())

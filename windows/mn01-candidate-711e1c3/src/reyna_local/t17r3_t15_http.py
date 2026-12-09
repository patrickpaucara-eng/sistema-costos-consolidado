"""Read-only T15-R HTTP boundary. Identity and permissions from native DBD."""
from calendar import monthrange
from datetime import date
from re import fullmatch

FIELDS={"empresa","periodo","objeto","recurso","magnitud","actividad","seguimiento"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def consultar_http(handler,root,body):
    from reyna_local import aprendizaje_v2 as V
    from reyna_local.politica_aprendizaje import resolver as politica
    from reyna_local.t15r_consulta import consultar
    need(isinstance(body,dict) and set(body)==FIELDS,"Campos de consulta inválidos")
    e,cut=body["empresa"],body["periodo"]
    need(isinstance(e,str) and fullmatch(r"[a-z0-9_]{1,60}",e),"Empresa inválida")
    need(isinstance(cut,str) and fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",cut)
         and cut<date.today().strftime("%Y-%m"),"Seleccione un periodo cerrado")
    y,m=map(int,cut.split("-"));fin=date(y,m,monthrange(y,m)[1]).isoformat()
    need(all(isinstance(body[k],str) and 0<len(body[k].strip())<=100
             for k in ("objeto","recurso","actividad"))
         and body["magnitud"] in ("consumo","merma") and type(body["seguimiento"]) is bool,
         "Identidad o seguimiento inválido")
    resolver=getattr(handler.server,"autoridad_aprendizaje_v2",None)
    if not callable(resolver):raise PermissionError("Falta autoridad DBD")
    auth=resolver(handler,e,"SEGUIMIENTO")
    if not isinstance(auth,V.Autoridad) or auth.clave!=e or "SEGUIMIENTO" not in auth.permisos:
        raise PermissionError("Autoridad DBD no acreditada")
    # Current policy is an input to read-only consultation, not evidence of past policy.
    # Recheck after consultation to reject a concurrent policy change.
    p=politica(root,e,body["objeto"],body["recurso"],body["magnitud"],"seguimiento")
    ident=p["identidad"]
    need(all(ident[k]==body[k] for k in ("objeto","recurso","magnitud")),"Política ajena")
    V._autorizar(auth,e,ident["empresa"],"SEGUIMIENTO")
    follow=None
    if body["seguimiento"]:
        provider=getattr(handler.server,"fuente_aprendizaje_v2",None)
        if not callable(provider):raise PermissionError("Falta proveedor nativo")
        need(p["evaluacion"]<=fin,"Evaluación de seguimiento posterior al corte")
        follow=(auth,provider)
    out=consultar(root,e,cut,ident,body["actividad"],seguimiento=follow)
    need(politica(root,e,body["objeto"],body["recurso"],body["magnitud"],"seguimiento")==p,
         "Política cambió durante consulta")
    need(out.get("empresa_id")==e and out.get("empresa")==ident["empresa"]
         and out.get("periodo")==cut and out.get("autoriza_operacion") is False
         and out.get("ahorro_real_acreditado") is False and out.get("cambia_el_libro") is False,
         "Consulta no cumple identidad o alcance")
    return out

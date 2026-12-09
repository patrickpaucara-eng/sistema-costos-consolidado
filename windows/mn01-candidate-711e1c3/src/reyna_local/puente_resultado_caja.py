"""DT11.6: propuesta opcional, no motor ni autorización de ejecución."""
from decimal import Decimal, InvalidOperation
from datetime import date

CAMPO = "puente_resultado_caja_v1"
MENSAJE = "Resultado con propuestas: no disponible en el contrato."
CAMPOS = (
    ("periodo", "Periodo"),
    ("resultado_base", "Resultado antes IR base"),
    ("resultado_alternativa", "Resultado antes IR alternativa"),
    ("delta_resultado", "Delta resultado antes IR"),
    ("flujo_base", "Flujo neto antes IR base"),
    ("flujo_alternativa", "Flujo neto antes IR alternativa"),
    ("delta_caja", "Delta flujo antes IR"),
    ("caja_final_base", "Caja final base"),
    ("caja_final_alternativa", "Caja final alternativa"),
)
TOTALES = (
    ("delta_resultado", "Delta resultado antes IR"),
    ("delta_caja", "Delta flujo antes IR"),
    ("caja_final_base", "Caja final base"),
    ("caja_final_alternativa", "Caja final alternativa"),
)
ETIQUETA = "Escenario sintético condicionado; PEN antes de IR; no autoriza ejecución."

def _exigir(condicion, mensaje):
    if not condicion:
        raise ValueError(mensaje)

def _num(x):
    _exigir(type(x) in (int, float), "importe ausente o tipo inválido")
    d = Decimal(str(x))
    _exigir(d.is_finite() and d == d.quantize(Decimal(".01")), "importe no finito o precisión inválida")
    return d

def _meses(corte):
    d = date.fromisoformat(corte + "-01")
    return [f"{(d.year*12+d.month-1+i)//12:04d}-{(d.year*12+d.month-1+i)%12+1:02d}" for i in range(1,7)]

def validar(r, propuestas_admisibles):
    """Solo validar datos preparados aguas arriba. No construir flujos en exportador."""
    b = r[CAMPO]
    _exigir(b["schema"] == "REYNA_PUENTE_RESULTADO_CAJA_v1", "schema")
    _exigir(b["estado"] == "ESCENARIO_CONDICIONADO" and b["autorizable"] is False, "autoridad")
    _exigir(b["naturaleza"] == "SINTETICO" and r["sintesis"] == "ESTIMADO", "alcance de este kit")
    _exigir(b["empresa"] == r["empresa"]["codigo"] and b["corte"] == r["periodo_actual"] and b["moneda"] == r["moneda"] == "PEN", "identidad")
    _exigir(b["base_impuestos"] == "ANTES_IR" and b["base_margen"] == "RESULTADO_ANTES_IR", "alcance contable")
    _exigir(isinstance(b["fuente"], str) and bool(b["fuente"].strip()), "fuente")
    _exigir(b["propuesta"] in propuestas_admisibles, "propuesta no admisible")
    _exigir(b["controlable"] is True and b["evidencia_fisica"] is True, "controlabilidad/evidencia")
    _exigir(b["calidad_pct"] is not None and 0 <= _num(b["calidad_pct"]) <= 1 and b["plazo_conforme"] is True, "calidad/plazo")
    _exigir(b["compatibilidad"] == "UNA_ALTERNATIVA" and b["oportunidad_monetizada"] is False, "doble conteo")
    _exigir(b["modelo_caja"] == "MD_30_DIAS_RESTO_CONTADO_SIN_STOCK", "modelo caja")
    _exigir(_num(b["inversion"]) == 0, "este fixture no modela CAPEX")
    meses = _meses(b["corte"])
    filas = b["filas"]
    _exigir([f["periodo"] for f in filas] == meses, "horizonte")
    base = [s for s in r["serie"] if s["tipo"] == "PROYECTADO_DET"]
    _exigir([s["periodo"] for s in base] == meses, "serie base")
    caja_b = caja_a = _num(b["caja_inicial"])
    ap_b = ap_a = _num(b["proveedor_inicial"])
    dr = dc = Decimal(0)
    for f,s in zip(filas,base):
        ventas, md_b, md_a, otros, control, impl = (_num(f[k]) for k in (
            "ventas","md_base","md_alternativa","otros_costos","control","implementacion"))
        _exigir(min(ventas,md_b,md_a,otros,control,impl) >= 0, "costos negativos")
        u, qb, qa, tasa, h, cap = (_num(f[k]) for k in ("unidades","kg_u_base","kg_u_alternativa","precio_kg","horas_tecnico","horas_disponibles"))
        _exigir(min(u,qb,qa,tasa,h,cap) >= 0 and u > 0 and h <= cap, "capacidad/cantidad")
        _exigir(md_b == u*qb*tasa and md_a == u*qa*tasa, "cantidad por tasa")
        rb,ra,fb,fa = (_num(f[k]) for k in ("resultado_base","resultado_alternativa","flujo_base","flujo_alternativa"))
        _exigir(rb == ventas-md_b-otros and ra == ventas-md_a-otros-control-impl, "resultado")
        _exigir(_num(s["ventas"]) == ventas and _num(s["costo_total"]) == md_b+otros and _num(s["margen"]) == rb, "base divergente")
        _exigir(fb == ventas-ap_b-otros and fa == ventas-ap_a-otros-control-impl, "flujo")
        caja_b += fb; caja_a += fa
        ap_b,ap_a = md_b,md_a
        _exigir(_num(f["proveedor_final_base"]) == ap_b and _num(f["proveedor_final_alternativa"]) == ap_a, "proveedor")
        _exigir(_num(f["caja_final_base"]) == caja_b and _num(f["caja_final_alternativa"]) == caja_a, "saldo caja")
        _exigir(_num(f["delta_resultado"]) == ra-rb and _num(f["delta_caja"]) == fa-fb, "delta")
        dr += ra-rb; dc += fa-fb
    t = b["totales"]
    _exigir([_num(t[k]) for k in ("delta_resultado","delta_caja","caja_final_base","caja_final_alternativa")] == [dr,dc,caja_b,caja_a], "totales")
    _exigir(dr + ap_a-ap_b == dc and caja_a-caja_b == dc, "conciliación")
    return b

def publicable(r, propuestas_admisibles):
    try:
        return validar(r, propuestas_admisibles)
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError, AttributeError):
        return None

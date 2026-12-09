"""Productor separado para el contrato DT11.6; solo ensayo condicionado.
No registra hechos, no autentica fuente empresarial y no cambia contrato.py.
La frontera local autorizada de Costos aún debe resolver la fuente y su vigencia.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from . import puente_resultado_caja as V

ENTRADAS = frozenset(('periodo','ventas','otros_costos','control','implementacion',
                      'unidades','kg_u_base','kg_u_alternativa','precio_kg',
                      'horas_tecnico','horas_disponibles'))
CAB = frozenset(('schema','estado','autorizable','naturaleza','empresa','corte','moneda',
                 'base_impuestos','base_margen','fuente','propuesta','controlable',
                 'evidencia_fisica','calidad_pct','plazo_conforme','compatibilidad',
                 'oportunidad_monetizada','modelo_caja','inversion','caja_inicial',
                 'proveedor_inicial'))


def admisibles(r):
    # Reutiliza el filtro del consumidor real; cobertura ausente no es aprobación.
    from .exportar import _propuestas_profesionales
    cv=r.get('costeo_variable')
    if not isinstance(cv,dict) or not isinstance(cv.get('no_controlables'),list):
        return set()
    propuestas,_=_propuestas_profesionales(r)
    codigos=[p.get('codigo') for p in propuestas]
    if any(not isinstance(c,str) or not c for c in codigos) or len(codigos)!=len(set(codigos)):
        return set()
    return set(codigos)


def vista(r):
    return V.publicable(r,admisibles(r)) if V.CAMPO in r else None


def construir(resultado, cabecera, filas):
    """Calcula; el llamador debe aportar una base y supuestos explícitos de ensayo.
    No acepta importes calculados como entrada ni modifica el resultado de origen.
    El modelo DT11.6 supone venta al contado y MD pagado al mes siguiente;
    no lo generaliza a cuentas por cobrar, stock, CAPEX, IR o real empresarial.
    """
    if not isinstance(cabecera,dict) or set(cabecera) != CAB or V.CAMPO in resultado:
        raise ValueError('Cabecera no reconocida o puente ya presente')
    if cabecera['naturaleza'] != 'SINTETICO' or cabecera['autorizable'] is not False:
        raise ValueError('Solo escenario sintético no autorizable')
    if resultado.get('sintesis') != 'ESTIMADO':
        raise ValueError('No escribir escenarios sobre REAL/CONTABLE')
    if not isinstance(filas,list) or len(filas)!=6:
        raise ValueError('Seis meses explícitos requeridos')
    try:
        caja_b=caja_a=V._num(cabecera['caja_inicial'])
        ap_b=ap_a=V._num(cabecera['proveedor_inicial'])
        if min(caja_b,ap_b)<0:
            raise ValueError('Saldos iniciales negativos fuera de alcance')
        dr=dc=Decimal(0); salida=[]
        for f in filas:
            if not isinstance(f,dict) or set(f)!=ENTRADAS:
                raise ValueError('Entrada mensual incompleta o contiene resultado calculado')
            n={k:V._num(v) for k,v in f.items() if k!='periodo'}
            md_b=n['unidades']*n['kg_u_base']*n['precio_kg']
            md_a=n['unidades']*n['kg_u_alternativa']*n['precio_kg']
            otros=n['otros_costos']; extra=n['control']+n['implementacion']; ventas=n['ventas']
            rb=ventas-md_b-otros; ra=ventas-md_a-otros-extra
            fb=ventas-ap_b-otros; fa=ventas-ap_a-otros-extra
            caja_b+=fb; caja_a+=fa; ap_b,ap_a=md_b,md_a
            dr+=ra-rb; dc+=fa-fb
            calc=dict(md_base=md_b,md_alternativa=md_a,resultado_base=rb,resultado_alternativa=ra,
                      flujo_base=fb,flujo_alternativa=fa,delta_resultado=ra-rb,delta_caja=fa-fb,
                      caja_final_base=caja_b,caja_final_alternativa=caja_a,
                      proveedor_final_base=ap_b,proveedor_final_alternativa=ap_a)
            salida.append(dict(f,**{k:float(v) for k,v in calc.items()}))
        b=dict(deepcopy(cabecera),filas=salida,totales=dict(delta_resultado=float(dr),delta_caja=float(dc),
                   caja_final_base=float(caja_b),caja_final_alternativa=float(caja_a)))
        candidato=dict(resultado,**{V.CAMPO:b})
        return V.validar(candidato,admisibles(resultado))
    except (InvalidOperation,OverflowError,TypeError,KeyError,AttributeError) as e:
        raise ValueError('Supuestos incompatibles o incompletos') from e

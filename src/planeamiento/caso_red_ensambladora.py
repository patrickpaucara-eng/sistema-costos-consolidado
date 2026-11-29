"""Caso de ensayo multinivel desde C39 marzo 2025, sin fabricar coproductos.

Las rutas y tamaño de lotes se declaran; se consumen bloque y culata de stock.
Los 48 slots y pagos/costos incrementales de 10/15 por actividad son SUPUESTOS
para aislar programación física; no son tasas, costos ni precios reales de A.
"""
from collections import defaultdict
from datetime import datetime,timedelta
from math import ceil
from .caso_ensambladora import HUELLA
from .c39 import validar_bloque


def _operaciones(b,grupo,prod,q,ruta):
    """Convierte receta publicada en ensayo de operaciones no interrumpibles."""
    rs=[r for r in b['recetas'] if r['producto']==prod]
    horas={r['insumo']:r['cantidad']*q for r in rs if r['tipo']=='ACTIVIDAD'}
    # Convención de ensayo explícita: merma como incremento sobre cantidad nominal.
    ins={r['insumo']:r['cantidad']*q*(1+r['merma']) for r in rs if r['tipo']!='ACTIVIDAD'}
    salida=[]
    for i,a in enumerate(ruta):
        salida.append(dict(id=grupo+':'+a,grupo=grupo,fuente='[SUPUESTO: secuencia, pago y merma; horas C39]',
            duracion=ceil(horas[a]),recursos=[a],insumos=ins if i==0 else {},
            salidas={prod:q} if i==len(ruta)-1 else {},pago=10,costo_incremental=15,
            obligatorio=False,predecesoras=[grupo+':'+ruta[i-1]] if i else []))
    return salida


def ensayo_carro(b):
    """Demanda ficticia: 1 carro D1, fabricación de cuatro componentes internos."""
    b=validar_bloque(b)
    if b['huella']!=HUELLA:
        raise ValueError('Caso de ensayo requiere C39 real exacto')
    fichas=[('REC','CMP_RECUBRIMIENTO',18,['RECUBRIR']),
            ('CAR','CMP_CARROCERIA_C',1,['ARMAR_CAR','SOLDAR']),
            ('ELE','CMP_ELECTRICO_C',1,['CABLEAR']),
            ('MOT','CMP_MOTOR_D1',1,['MECANIZAR','ARMAR_MOT','PROBAR_MOT']),
            ('FIN','CARRO_D1',1,['ENSAMBLAR','INSPECCION'])]
    grupos={g:dict(producto=p,cantidad=q) for g,p,q,_ in fichas}
    lotes=[l for g,p,q,r in fichas for l in _operaciones(b,g,p,q,r)]
    ks=sorted({k for l in lotes for k in list(l['insumos'])+list(l['salidas'])})
    stock={k:0.0 for k in ks}
    for x in b['stock']:
        if x['almacen']=='ALM_ENS' and x['recurso'] in ks:
            stock[x['recurso']]+=x['cantidad']
    n=48
    inicio=datetime(2025,3,1)
    slots=[dict(desde=(inicio+timedelta(hours=i)).isoformat(),hasta=(inicio+timedelta(hours=i+1)).isoformat()) for i in range(n)]
    periodos=[dict(nivel='DIA',desde=slots[i]['desde'],hasta=slots[i+23]['hasta']) for i in (0,24)]
    recursos={r:[r,None] for l in lotes for r in l['recursos']}
    entregas={k:[0]*(n+1) for k in ks}
    entregas['CARRO_D1'][-1]=1
    d=dict(fuente='[SUPUESTO: demanda, calendario, caja, costos y pagos de ensayo; C39 marzo 2025]',
           slots=slots,periodos=periodos,capacidad={r:[1]*n for r in recursos},stock=stock,
           llegadas={k:[0]*(n+1) for k in ks},entregas=entregas,lotes=lotes,
           caja_inicial=100,caja_min=[0]*(n+1),cobros=[0]*(n+1),pagos=[0]*(n+1))
    return d,dict(grupos=grupos,recursos=recursos,almacenes=['ALM_ENS'],aperturas_ensayo={'CARRO_D1':0.0})

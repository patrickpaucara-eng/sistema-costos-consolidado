"""PLAN compartido de ensayo V3; sin A instalado ni activación de S14.
Demanda, precios, ofertas y tesorería explícitamente sintéticos. Recetas, stock y
costos completos proceden de C39 REAL del caso ensambladora marzo 2025.
"""
from collections import defaultdict
from .caso_ensambladora import HUELLA
from .c39 import validar_bloque, armar_modelo
from .elementos_cedulas import adjuntar_elementos

FUENTE = '[SUPUESTO: ensayo compartido MN02; no son pedidos ni ofertas reales]'
DEMANDA = (('CARRO_D1', 30000, 1000, '2025-03-20'),
           ('CARRO_D2', 30000, 1000, '2025-03-25'),
           ('MOTOTAXI_D1', 16000, 500, '2025-03-31'))


def plan_compartido(b):
    """Tres propuestas de una unidad; compra declarada de componentes externos.

    La ruta estable V3 no fabrica internamente componentes inexistentes. Los
    precios de oferta del ensayo se fijan al costo completo publicado del insumo.
    """
    b = validar_bloque(b)
    if b['huella'] != HUELLA:
        raise ValueError('PLAN compartido requiere C39 de ensambladora marzo 2025')
    propuestas, ordenes, necesidad = [], {}, defaultdict(float)
    for p, precio, pago, fecha in DEMANDA:
        ot = 'PRUEBA-'+p
        consumos = {r['insumo']:r['cantidad']*(1+r['merma']) for r in b['recetas']
                    if r['producto']==p and r['tipo']!='ACTIVIDAD'}
        for k,v in consumos.items():
            necesidad[k] += v
        propuestas.append(dict(ot=ot,producto=p,cantidad=1,fecha_plan=dict(
            fecha=fecha,fuente=FUENTE,vigente_desde='2025-03-01')))
        ordenes[ot] = dict(precio_total=precio,pago_operativo=pago,multa=0,
                           cobranza_dias=[[0,1]],consumo_pendiente=consumos)
    return dict(periodos=['2025-03'],M=1000000,caja_inicial=50000,caja_min=500,
                fecha_corte='2025-03-01',almacenes=['ALM_ENS'],ordenes=ordenes,
                propuestas_ensayo=propuestas,ir=0,igv=0,activar_s14=False,
                politica_compras=_ofertas(b,necesidad),
                inductores_horas={r['actividad']:r['inductor'] for r in b['tasas']})


def _ofertas(b,necesidad):
    """Cubre el faltante de componentes en stock; no altera existencias de A."""
    stock = {r['recurso']:r['cantidad'] for r in b['stock'] if r['almacen']=='ALM_ENS'}
    costos = {r['producto']:r['completo'] for r in b['costos_unitarios']}
    out = {}
    for k,q in necesidad.items():
        faltan = max(0,q-stock[k])
        if faltan:
            if k not in costos:
                raise ValueError('Falta precio explícito de oferta para '+k)
            out[k] = dict(limite_compra=faltan,precio_compra_a=costos[k],plazo_pago_dias=0)
    return out


def modelo_compartido(b, lectura=None):
    """Mismo modelo V3 con/sin elementos REAL; solo cambian las cédulas."""
    d = armar_modelo(b,plan_compartido(b))
    return adjuntar_elementos(d,lectura or dict(planeamiento=b))


def exportar_ensambladora(ruta, modelo, resultado):
    """Exporta una solución almacenada, no llama al solver."""
    from openpyxl import Workbook
    from .cedulas import agregar_cedulas,cedulas_optimo
    from .plan_operativo import _tabla
    if resultado.get('estado')!='Optimal':
        raise ValueError('No se exporta presupuesto no óptimo')
    w = Workbook()
    w.remove(w.active)
    agregar_cedulas(w,cedulas_optimo(modelo,resultado),modelo['periodos_c39'])
    _tabla(w,'PROCEDENCIA',('Concepto','Dato'),[
        ('Condición',FUENTE),('Backend',resultado['backend']),('C39 huella',modelo['c39_huella']),
        ('S14','Apagado; componentes comprados con ofertas de ensayo'),
        ('Elementos','Proporciones ponderadas por importes MD/MOD/CIF REAL; no recosteo'),
        ('Balance','Solo se certifica con apertura y movimientos contables explícitos'),
        ('Impuestos','IR e IGV 0, hipótesis didáctica, no política tributaria real')])
    base = _tabla(w,'BASE_REAL_ELEMENTOS',('Producto','Período','OT fuente','MD REAL','MOD REAL','CIF REAL','%MD','%MOD','%CIF'),[
        (p,v['periodo'],', '.join(v['ordenes']),*(v['montos_real'][k] for k in ('md','mod','cif')),
         *(v['proporciones'][k] for k in ('md','mod','cif'))) for p,v in modelo.get('elementos_real_cedulas',{}).items()])
    for row in base.iter_rows(min_row=2,min_col=7,max_col=9):
        for c in row:
            c.number_format = '0.00%'
    w.save(ruta)

"""Formulario Excel mensual de PLAN: convierte filas a las claves V3 vigentes.
No reemplaza PLAN_C39 avanzado ni modifica el contrato de A.
"""
from .archivos_usuario import _libro, _filas, _exigir
from .plan_operativo import _tabla
from io import BytesIO
from datetime import date

CAB={
 'PARAMETROS':('Campo','Valor'), 'ALMACENES':('Almacen',),
 'FLUJOS':('Periodo','CajaMin','CobrosExternos','PagosExternos','Aportes','Dividendos','GastoDevengado','IngresoDevengado'),
 'ORDENES':('OT','PrecioTotal','PagoOperativo','Multa','Descuento','Incobrable'),
 'CONSUMOS':('OT','Insumo','PendienteTotal'), 'COBRANZA':('OT','Dias','Fraccion'),
 'COMPRAS':('Insumo','LimitePorMes','Precio','DiasPago'),
 'CREDITO':('Perfil','LimitePorMes','Multiplo','TEM','Cuotas','Esquema'),
 'RUBROS':('Cuenta','Tipo','EsCaja','Apertura'),
 'PARTIDAS':('Id','Periodo','Fuente','Cuenta','Debe','Haber')}
IR_CAB=('Ejercicio','MesPago')
PARAM=('fecha_corte','caja_inicial','M','igv','igv_plazo','ir','arrastre','ir_pago_indice','tope_credito_nuevo','permitir_deuda_terminal','compras','credito','contabilidad')


def plantilla_mensual(b, *, incluir_fuente_credito=False):
    from openpyxl import Workbook
    w=Workbook();w.remove(w.active)
    filas={k:[] for k in CAB}; filas['PARAMETROS']=[(k,None) for k in PARAM]
    if incluir_fuente_credito:
        filas['PARAMETROS'].append(('fuente_credito_disponible','SIN_CREDITO'))
    filas['ALMACENES']=[(x,) for x in sorted({s['almacen'] for s in b['stock']})]
    filas['FLUJOS']=[(t,*([None]*7)) for t in sorted({r['periodo'] for r in b['capacidad']})]
    for o in b['ordenes_abiertas']:
        k=o['ot']; filas['ORDENES'].append((k,*([None]*5))); filas['COBRANZA'].append((k,None,None))
        filas['CONSUMOS'] += [(k,r['insumo'],None) for r in b['recetas'] if r['producto']==o['producto'] and r['tipo']!='ACTIVIDAD']
    meses=[x[0] for x in filas['FLUJOS']]
    anios=sorted({m[:4] for m in meses})
    if len(anios)>1:
        try:
            fechas=[date.fromisoformat(m+'-01') for m in meses]
        except (TypeError,ValueError):
            raise ValueError('Formulario multianual: períodos mensuales válidos requeridos') from None
        if (not fechas or fechas[0].month!=1 or fechas[-1].month!=12
                or any(b.year*12+b.month!=a.year*12+a.month+1 for a,b in zip(fechas,fechas[1:]))):
            raise ValueError('Formulario multianual: ejercicios completos enero-diciembre; otro caso requiere PLAN avanzado')
        filas['PARAMETROS']=[x for x in filas['PARAMETROS'] if x[0]!='ir_pago_indice']
    for k,c in CAB.items():_tabla(w,k,c,filas[k])
    if len(anios)>1:
        _tabla(w,'IR_PAGOS',IR_CAB,[(int(a),None) for a in anios])
    f=BytesIO();w.save(f);return f.getvalue()


def _parametros(f,multianual=False):
    p={x['Campo']:x['Valor'] for x in f}
    requeridos=set(PARAM)-({'ir_pago_indice'} if multianual else set())
    _exigir(len(p)==len(f) and requeridos<=set(p)<=requeridos|{'fuente_credito_disponible'},
             'Parámetros faltantes o duplicados')
    for k in ('permitir_deuda_terminal','compras','credito','contabilidad'):
        _exigir(p[k] in ('SI','NO'),k+': escriba SI o NO')
        p[k]=p[k]=='SI'
    if not multianual:
        i=p.pop('ir_pago_indice');_exigir(type(i) is int and i>=0,'Índice de pago IR no negativo (0=primer mes)')
        p['ir_pago']={'0':i}
    return p


def _ordenes(f):
    os={}
    for x in f['ORDENES']:
        k=x['OT'];_exigir(k not in os,'OT duplicada'); os[k]=dict(precio_total=x['PrecioTotal'],pago_operativo=x['PagoOperativo'],multa=x['Multa'],descuento=x['Descuento'],incobrable=x['Incobrable'],consumo_pendiente={},cobranza_dias=[])
    for x in f['CONSUMOS']:
        d=os[x['OT']]['consumo_pendiente']; _exigir(x['Insumo'] not in d,'Consumo duplicado');d[x['Insumo']]=x['PendienteTotal']
    for x in f['COBRANZA']:
        d=os[x['OT']]['cobranza_dias'];_exigir(x['Dias'] not in [k for k,_ in d],'Tramo duplicado');d.append([x['Dias'],x['Fraccion']])
    _exigir(all(x['cobranza_dias'] for x in os.values()),'Cada OT requiere al menos un tramo de cobranza')
    return os


def _compras(f,p):
    filas=f['COMPRAS']; permite=p.pop('compras');_exigir(permite==bool(filas),'Compras: SI requiere filas; NO exige hoja vacía')
    compras={x['Insumo']:dict(limite_compra=x['LimitePorMes'],precio_compra_a=x['Precio'],plazo_pago_dias=x['DiasPago']) for x in filas}
    _exigir(len(compras)==len(filas),'Compra duplicada');return compras


def _credito(f,p):
    from .finanzas import deuda
    filas=f['CREDITO']; permite=p.pop('credito');_exigir(permite==bool(filas),'Crédito: SI requiere filas; NO exige hoja vacía')
    if not permite:_exigir(p['tope_credito_nuevo']==0,'Sin crédito requiere tope cero')
    out=[]
    for x in filas:
        _exigir(type(x['TEM']) in (int,float) and 0<=x['TEM']<1 and type(x['Cuotas']) is int and 1<=x['Cuotas']<=120,'TEM o número de cuotas inválido')
        coef=[[a['amortizacion'],a['interes']] for a in deuda(1,x['TEM'],x['Cuotas'],x['Esquema'])]
        out.append(dict(id=x['Perfil'],limite=x['LimitePorMes'],multiplo=x['Multiplo'],coef=coef))
    return out


def _contabilidad(f,p):
    usa=p.pop('contabilidad'); cat={}; apert={}; mov={}
    _exigir(usa==bool(f['RUBROS']) and (usa or not f['PARTIDAS']),'Contabilidad: declare SI con rubros o NO sin partidas')
    if not usa:return
    for x in f['RUBROS']:
        k=x['Cuenta'];_exigir(k not in cat and x['EsCaja'] in ('SI','NO'),'Rubro repetido o EsCaja inválido')
        cat[k]=dict(tipo=x['Tipo'],caja=x['EsCaja']=='SI');apert[k]=x['Apertura']
    for x in f['PARTIDAS']:
        t=p['periodos'].index(x['Periodo']);m=mov.setdefault(x['Id'],dict(id=x['Id'],periodo=t,fuente=x['Fuente'],partidas=[]))
        _exigir(m['periodo']==t and m['fuente']==x['Fuente'],'Asiento con período/fuente contradictorios')
        m['partidas'].append(dict(cuenta=x['Cuenta'],debe=x['Debe'],haber=x['Haber']))
    p['contabilidad_proyectada']=dict(catalogo=cat,apertura=apert,movimientos=list(mov.values()))


def _ejercicios(p, pagos):
    """Calendario explícito por ejercicio, sin asumir un vencimiento tributario."""
    ms=p['periodos']
    try:
        ds=[date.fromisoformat(m+'-01') for m in ms]
    except (TypeError,ValueError):
        raise ValueError('Períodos de FLUJOS: use AAAA-MM') from None
    _exigir(ds and all(d.isoformat()[:7]==m for d,m in zip(ds,ms)) and all(b.year*12+b.month==a.year*12+a.month+1 for a,b in zip(ds,ds[1:])), 'Períodos mensuales consecutivos requeridos')
    anios=sorted({d.year for d in ds})
    if pagos is None:
        _exigir(len(anios)==1,'Varios ejercicios requieren hoja IR_PAGOS')
        _exigir(p['ir_pago']['0']>=len(ms)-1,'IR no se paga antes del cierre del ejercicio modelado')
        return
    _exigir(len(anios)>1 and ds[0].month==1 and ds[-1].month==12,'Formulario multianual: ejercicios completos enero-diciembre; otro caso requiere PLAN avanzado')
    por={x['Ejercicio']:x['MesPago'] for x in pagos}
    _exigir(len(por)==len(pagos) and all(type(k) is int for k in por) and set(por)==set(anios),'IR_PAGOS: una fila por ejercicio')
    p['ejercicios']=[];p['ir_pago']={}
    for i,a in enumerate(anios):
        e=[j for j,d in enumerate(ds) if d.year==a]
        try: pago=date.fromisoformat(por[a]+'-01')
        except (TypeError,ValueError): raise ValueError('MesPago: use AAAA-MM') from None
        _exigir(pago.isoformat()[:7]==por[a] and pago>=ds[e[-1]],'Pago IR anterior al cierre del ejercicio')
        p['ejercicios'].append(e)
        p['ir_pago'][str(i)]=(pago.year-ds[0].year)*12+pago.month-ds[0].month


def leer_mensual(raw):
    w=_libro(raw)
    try:
        multi='IR_PAGOS' in w.sheetnames
        _exigir(set(w.sheetnames)==set(CAB)|({'IR_PAGOS'} if multi else set()),'Hojas PLAN mensual no coinciden')
        f={k:_filas(w,k,c) for k,c in CAB.items()}
        pagos=_filas(w,'IR_PAGOS',IR_CAB) if multi else None
    finally:w.close()
    p=_parametros(f['PARAMETROS'],multi);p['periodos']=[x['Periodo'] for x in f['FLUJOS']]
    _ejercicios(p,pagos)
    for k,c in zip(('caja_min','cobros_externos','pagos_externos','aportes','dividendos','gasto_devengado','ingreso_devengado_externo'),CAB['FLUJOS'][1:]):p[k]=[x[c] for x in f['FLUJOS']]
    p['almacenes']=[x['Almacen'] for x in f['ALMACENES']];p['ordenes']=_ordenes(f)
    p['politica_compras']=_compras(f,p);p['perfiles']=_credito(f,p);_contabilidad(f,p);p['activar_s14']=False
    return p

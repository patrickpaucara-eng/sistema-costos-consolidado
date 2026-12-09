"""S14: red de 0–48 h como prefijo de la matriz financiera V3.

El primer período agregado contiene todos los slots. Las ventas y compras
agregadas posteriores conservan V3. No se crean asientos de transferencia ni
se suman costos incrementales de lotes al costo de ventas publicado.
"""
from copy import deepcopy
from math import isclose
from .optimizador import sumar, total, term, _receta_periodo
from .red_productiva import validar_red, _posiciones, _enlazar_operaciones, _ocupacion, auditar_red


def _primero(v):
    """Primer período de una serie o escalar."""
    return v if isinstance(v,(int,float)) else v[0]


def _igual(a,b,campo):
    """Rechaza doble apertura o dos calendarios contradictorios."""
    if not isclose(a,b,rel_tol=0,abs_tol=1e-7):
        raise ValueError('Acople red: no concilia '+campo)


def _validar_apertura(d, red, n, slots):
    """Red y V3 comparten apertura, recursos y flujos exógenos cercanos."""
    if 'cercano' in d:
        raise ValueError('No combinar dos modelos finos en un período')
    horas = (slots[-1][1]-slots[0][0]).total_seconds()/3600
    vigencia = d.get('politicas_resueltas',{}).get('horizonte',{})
    if horas > vigencia.get('horas_cercano',48) or horas > 48:
        raise ValueError('Red supera horizonte cercano autorizado')
    if 'calendario_horizonte' in d:
        from .calendario import _intervalos
        ps = _intervalos(d['calendario_horizonte'])
        if len(ps)!=d['T'] or ps[0]!=(slots[0][0],slots[-1][1]):
            raise ValueError('Frontera de red distinta de calendario V3')
    _igual(d['caja_inicial'],red['caja_inicial'],'caja inicial')
    if min(red['caja_min'])<_primero(d['caja_min']):
        raise ValueError('Caja mínima de red inferior a política V3')
    if any(k['pago']==0 or k['inicio']==0 for k in d.get('inversiones',[])):
        raise ValueError('Inversión cercana requiere cronología explícita; no anticipar capacidad')
    for k in ('cobros','pagos'):
        _igual(_primero(d.get(k+'_externos',0)),sum(red[k]),k)
    if _primero(d.get('aportes',0)) or _primero(d.get('dividendos',0)):
        raise ValueError('Aportes/dividendos cercanos requieren cronología explícita')
    _validar_recursos_apertura(d,red)


def _validar_recursos_apertura(d,red):
    """Protege apertura física y pagos de producción contra duplicaciones."""
    if set(red['stock']) != set(d.get('materiales',{})):
        raise ValueError('Red requiere balance V3 para cada recurso material')
    for k,v in d['materiales'].items():
        _igual(v['inicial'],red['stock'][k],k+' apertura')
        _igual(_primero(v.get('llegadas',0)),sum(red['llegadas'][k]),k+' llegadas')
        if _primero(v['limite_compra']):
            raise ValueError('Compras cercanas deben ser llegadas/pagos fechados')
    if set(red['capacidad']) - set(d.get('capacidad',{})):
        raise ValueError('Recursos de red sin capacidad V3')
    for o in d.get('ordenes',[]):
        if 'cercana_red' in o and type(o['cercana_red']) is not bool:
            raise ValueError('cercana_red debe ser booleano')
        if o.get('cercana_red') and o.get('producto') not in red['stock']:
            raise ValueError('Producto cercano sin balance de salida')
        if 0 in o.get('ventana',range(d['T'])) and (_primero(o['pago_operativo']) or (o.get('actividades') and not o.get('cercana_red'))):
            raise ValueError('Venta cercana no duplica actividades/pagos de lote')


def _consumo_orden(d,ctx,k):
    """Venta/retiro agregado al cierre cercano, jamás venta interna."""
    return {ctx['z'][o['id'],0]:o['cantidad']*_receta_periodo(d,o,0).get(k,0) for o in d.get('ordenes',[])}


def _neto(lote,s,t,k):
    """Salida disponible al finalizar; consumo al iniciar."""
    return (lote['salidas'].get(k,0) if s+lote['duracion']<=t else 0)-(lote['insumos'].get(k,0) if s<=t else 0)


def _materiales_red(d,ctx,red,op,n):
    """Restricciones físicas por frontera y expresión neta para inventario V3."""
    m = ctx['m']
    lotes = {l['id']:l for l in red['lotes']}
    netos = {}
    for k,inicial in red['stock'].items():
        for t in range(n+1):
            neto = {j:_neto(lotes[i],s,t,k) for (i,r,s),j in op.items()}
            saldo = inicial+sum(red['llegadas'][k][:t+1])-sum(red['entregas'][k][:t+1])
            consumo = _consumo_orden(d,ctx,k) if t==n else {}
            m.restr(sumar(neto,{j:-v for j,v in consumo.items()}),l=-saldo)
        netos[k] = neto
    return netos


def agregar_red(d,ctx):
    """Agrega columnas de red antes de capacidad, inventario y caja V3."""
    red = d['red_cercana']
    n,slots,_ = validar_red(red)
    _validar_apertura(d,red,n,slots)
    m = ctx['m']
    op,cambios,_,fin = _posiciones(m,red,n)
    _enlazar_operaciones(m,red,op)
    _ocupacion(m,red,op)
    netos = _materiales_red(d,ctx,red,op,n)
    lotes = {l['id']:l for l in red['lotes']}
    pagos = {j:lotes[i]['pago'] for (i,r,s),j in op.items()}
    ctx['add'](ctx['pag'],0,pagos)
    horas_slot = (slots[0][1]-slots[0][0]).total_seconds()/3600
    horas = {r:{j:lotes[i]['duracion']*horas_slot for (i,rr,s),j in op.items() if rr==r} for r in red['capacidad']}
    # V3 mantiene su penalización de cambios, luego desempata por fin de operaciones.
    return dict(op=op,fin=fin,cambio=cambios,netos=netos,horas=horas,pagos=pagos,n=n)


def caja_red(d,ctx,acople):
    """Préstamos V3 disponibles al inicio; ventas de período al cierre, no antes."""
    m = ctx['m']
    red = d['red_cercana']
    lotes = {l['id']:l for l in red['lotes']}
    perfiles = {p['id']:p.get('multiplo',1000) for p in d.get('perfiles',[])}
    prestamos = {j:perfiles[p] for (t,p),j in ctx['L'].items() if t==0}
    for t in range(acople['n']+1):
        base = red['caja_inicial']+sum(red['cobros'][:t+1])-sum(red['pagos'][:t+1])
        pagos = {j:-lotes[i]['pago'] for (i,r,s),j in acople['op'].items() if s<=t}
        m.restr(sumar(prestamos,pagos),l=red['caja_min'][t]-base)
    acople['prestamos'] = prestamos


def extraer_red(d,ctx,sol,resultado):
    """Auditoría de posiciones y saldos, incluyendo la frontera V3."""
    a = ctx['red']
    red = deepcopy(d['red_cercana'])
    programa = [dict(id=i,recurso=r,inicio=s) for (i,r,s),j in a['op'].items() if sol[j]>.5]
    red['cobros'][0] += float(total(a['prestamos'],sol))
    for k in red['stock']:
        red['entregas'][k][-1] += float(total(_consumo_orden(d,ctx,k),sol))
    filas = auditar_red(red,programa)
    for k,v in filas[-1]['stock'].items():
        _igual(v,resultado['inventario'][f'{k}:0'],k+' frontera')
    f = resultado['flujos'][0]
    neto = f['cobros']-sum(d['red_cercana']['cobros'])-f['pagos']+sum(red['pagos'])+total(a['pagos'],sol)
    neto -= f['amortizacion']+f['interes']+f['igv']+f['ir']
    if not isclose(filas[-1]['caja']+neto,resultado['caja'][0],rel_tol=0,abs_tol=.01):
        raise ValueError('Caja frontera no concilia')
    resultado['programacion_fina'] = programa
    resultado['red'] = dict(programacion=programa,saldos=filas,caja_cierre_v3=resultado['caja'][0],
                            horas={r:float(total(v,sol)) for r,v in a['horas'].items()})
    return resultado

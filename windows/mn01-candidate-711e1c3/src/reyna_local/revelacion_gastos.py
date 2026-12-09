"""Revelación auxiliar de gastos reconocidos, no de recursos incurridos.
No infiere naturaleza de CIF, inventarios ni rótulos contables. La fuente debe
identificar la partida de ER y aportar importes reconocidos (no capitalizados).
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from math import isfinite

NATURALEZAS=('DEPRECIACION','AMORTIZACION','BENEFICIOS_EMPLEADOS','DETERIORO_ACTIVOS','REBAJA_INVENTARIOS','OTRA','NO_CLASIFICADA')
CAB=('Empresa','Periodo','Sintesis','Categoria','Partida','Naturaleza','Importe','Referencia','Fuente')
# Extensión opcional y retrocompatible: una función declarada no se infiere ni
# convierte por sí sola la hoja en una revelación normativa completa.
CAB_CON_FUNCION=(*CAB,'Funcion')


def _monto(x):
    if type(x) not in (int,float) or not isfinite(x):
        raise ValueError('Importe reconocido no numérico o no finito')
    return Decimal(str(x))


def conciliar(r, filas=()):
    """Importe positivo = gasto; negativo = reversión. No netear funciones distintas.
    Solo las partidas de ER con importe neto negativo son objetivo.
    Ingresos y tributos sobre la renta no se descomponen aquí.
    """
    er={}
    for f in r['estado_resultados']:
        if f['categoria'] in ('IMPUESTOS','OPERACIONES_DISCONTINUADAS') or f['importe']>=0:continue
        k=(f['categoria'],f['concepto'])
        if k in er:raise ValueError('Partida de resultados no identificable de forma única')
        er[k]=-_monto(f['importe'])
    montos=defaultdict(lambda:Decimal(0)); refs=set(); detalle=[]; funciones_faltantes=[]
    for f in filas:
        k=f['Categoria'],f['Partida']; n=f['Naturaleza']; ref=f['Referencia']; fuente=f['Fuente']
        if k not in er or n not in NATURALEZAS:raise ValueError('Partida de gasto o naturaleza desconocida')
        if not isinstance(ref,str) or not ref.strip() or ref in refs or not isinstance(fuente,str) or not fuente.strip():
            raise ValueError('Referencia única y fuente requeridas')
        funcion=f.get('Funcion',f.get('funcion'))
        if funcion is not None and (not isinstance(funcion,str) or not funcion.strip()):
            raise ValueError('Función declarada inválida')
        funcion=funcion.strip() if isinstance(funcion,str) else None
        if not funcion or funcion=='NO_CLASIFICADA':funciones_faltantes.append(ref)
        m=_monto(f['Importe']);refs.add(ref);montos[k,n,funcion]+=m
        detalle.append(dict(categoria=k[0],partida=k[1],naturaleza=n,funcion=funcion,
                            importe=float(m),referencia=ref,fuente=fuente))
    control=[]; pendientes=[]; agrupado=[]
    for k,importe in er.items():
        hay_detalle=any(partida==k for (partida,_naturaleza,_funcion) in montos)
        declarados=sum((m for (partida,n,funcion),m in montos.items() if partida==k),Decimal(0))
        dif=importe-declarados if hay_detalle else None
        for n in NATURALEZAS:
            funciones=sorted({funcion for (partida,nat,funcion) in montos if partida==k and nat==n},key=lambda x:x or '')
            for funcion in funciones:
                agrupado.append(dict(categoria=k[0],partida=k[1],naturaleza=n,funcion=funcion,
                                     importe=float(montos[k,n,funcion])))
        estado='FALTA DETALLE' if not hay_detalle else 'CONCILIA' if abs(dif)<=Decimal('.01') else 'REVISAR'
        control.append(dict(categoria=k[0],partida=k[1],gasto=float(importe),
                            declarado=float(declarados) if hay_detalle else None,
                            diferencia=float(dif) if hay_detalle else None,estado=estado))
        naturaleza_sin_clasificar = any(partida == k and n == 'NO_CLASIFICADA'
                                        for partida, n, _funcion in montos)
        if estado!='CONCILIA' or naturaleza_sin_clasificar:pendientes.append(k[1])
    estado='CONCILIADO_DECLARADO' if er and not pendientes else 'PARCIAL' if detalle else 'NO DISPONIBLE'
    return dict(estado=estado,filas=agrupado,detalle=detalle,control=control,pendientes=pendientes,
        funcion_estado='DECLARADA' if detalle and not funciones_faltantes else 'NO DISPONIBLE',
        pendientes_funcion=sorted(funciones_faltantes),
        nota='Importes de gasto reconocido por naturaleza y partida de ER; no es certificación NIIF 18 ni del documento fuente. Sin detalle no se presume cero. No incluye IR.')


def desde_libro(libro,r):
    """Hoja opcional del adaptador contable; no altera tablas congeladas del DBD."""
    from openpyxl import load_workbook
    w=load_workbook(libro,read_only=True,data_only=False)
    try:
        if 'NIIF18_GASTOS' not in w.sheetnames:return None
        it=w['NIIF18_GASTOS'].iter_rows()
        cabecera=tuple(c.value for c in next(it,()))
        if cabecera not in (CAB,CAB_CON_FUNCION):raise ValueError('Cabecera NIIF18_GASTOS inválida')
        filas=[]
        for cells in it:
            if all(c.value is None for c in cells):continue
            if len(cells)!=len(cabecera) or any(c.data_type in ('f','e') or c.value is None for c in cells[:len(CAB)]):raise ValueError('Fila NIIF18_GASTOS incompleta o fórmula')
            if any(c.data_type in ('f','e') for c in cells):raise ValueError('Fila NIIF18_GASTOS incompleta o fórmula')
            x=dict(zip(cabecera,(c.value for c in cells)))
            if (x['Empresa'],x['Periodo'],x['Sintesis'])==(r['empresa']['codigo'],r['periodo_actual'],r['sintesis']):filas.append(x)
        return conciliar(r,filas)
    finally:w.close()


def presupuesto(d,r):
    """Lee las partidas de gasto de los movimientos que conciliaron el óptimo.
    Los campos naturaleza y funcion del catálogo son metadatos declarados.
    """
    from planeamiento.estado_optimo import proyectar_optimo, _d
    c=d.get('contabilidad_proyectada'); es=r.get('estados_financieros')
    if not c or not es or r.get('estado')!='Optimal':return None
    if proyectar_optimo(r,**c)!=es:raise ValueError('Revelación presupuestal: estados no conciliados')
    n=len(es); cat=c['catalogo']; serie={}; sin=set()
    for m in c['movimientos']:
        for p in m['partidas']:
            k=p['cuenta']; a=cat[k]
            if a['tipo']!='GASTO':continue
            nat=a.get('naturaleza') or 'NO_CLASIFICADA';fun=a.get('funcion') or 'SIN FUNCION'
            if nat not in NATURALEZAS:raise ValueError('Naturaleza presupuestal desconocida')
            if nat=='NO_CLASIFICADA' or fun=='SIN FUNCION':sin.add(k)
            xs=serie.setdefault((fun,nat),[Decimal(0)]*n)
            xs[m['periodo']]+=_d(p['debe'])-_d(p['haber'])
    for i in range(n):
        if abs(sum((x[i] for x in serie.values()),Decimal(0))-_d(es[i]['gastos']))>Decimal('.01'):
            raise ValueError('Gastos presupuestados no concilian')
    return dict(filas=[(f,nat,*[float(v) for v in xs],float(sum(xs))) for (f,nat),xs in sorted(serie.items())],
                pendientes=sorted(sin))

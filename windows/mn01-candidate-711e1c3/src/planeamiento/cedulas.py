"""S13b: síntesis del presupuesto maestro. No optimiza ni recostea.
Los importes de detalle se toman de la corrida y de sus políticas declaradas.
Cuando V3 no trae un desglose, la cédula lo declara en vez de inventar un cero.
"""
from .plan_operativo import _tabla
from .optimizador import _receta_periodo

MESES = ('Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic')
NOMBRES = ('CED_VENTAS','CED_PRODUCCION','CED_COMPRAS_MP','CED_CONSUMO_MP',
           'CED_MOD','CED_CIF','CED_GASTOS','CED_CAJA','CED_ER','CED_BALANCE')
NATURALEZAS_GASTO = ('DEPRECIACION','AMORTIZACION','BENEFICIOS_EMPLEADOS',
                     'DETERIORO_ACTIVOS','REBAJA_INVENTARIOS','OTRA','NO_CLASIFICADA')


def fila(concepto,unidad,serie,modo='SUMA'):
    """Total de flujo, apertura/cierre de saldo o parámetro constante."""
    serie = list(serie)
    total = None if not serie or any(x is None for x in serie) else (
        serie[-1] if modo=='CIERRE' else serie[0] if modo in ('APERTURA','TASA') else sum(serie))
    return (concepto,unidad,*serie,total)


def faltante(concepto,n):
    """La ausencia de evidencia no es un importe de cero."""
    return fila(concepto,'No publicado',[None]*n)


def _naturaleza_optimo(d,r,estados):
    """Agrupa el gasto contable declarado, conciliándolo al óptimo almacenado."""
    c=d.get('contabilidad_proyectada')
    if not c or not estados or r.get('estado')!='Optimal':
        return None
    from .estado_optimo import proyectar_optimo, _d
    if proyectar_optimo(r,**c)!=estados:
        raise ValueError('Cédula de gastos: estados no conciliados')
    n=len(estados); catalogo=c['catalogo']; series={}; pendientes=set()
    for movimiento in c['movimientos']:
        for partida in movimiento['partidas']:
            cuenta=partida['cuenta']; rubro=catalogo[cuenta]
            if rubro['tipo']!='GASTO':
                continue
            naturaleza=rubro.get('naturaleza') or 'NO_CLASIFICADA'
            funcion=rubro.get('funcion') or 'SIN FUNCION'
            if naturaleza not in NATURALEZAS_GASTO:
                raise ValueError('Naturaleza presupuestal desconocida')
            if naturaleza=='NO_CLASIFICADA' or funcion=='SIN FUNCION':
                pendientes.add(cuenta)
            importes=series.setdefault((funcion,naturaleza),[0]*n)
            importes[movimiento['periodo']]+=_d(partida['debe'])-_d(partida['haber'])
    for i,estado in enumerate(estados):
        total=sum((importes[i] for importes in series.values()),_d(0))
        if abs(total-_d(estado['gastos']))>_d('0.01'):
            raise ValueError('Gastos presupuestados no concilian')
    return dict(filas=[(funcion,naturaleza,*[float(v) for v in importes],float(sum(importes)))
                       for (funcion,naturaleza),importes in sorted(series.items())],
                pendientes=sorted(pendientes))


def _serie(filas,k):
    """Selecciona un campo existente sin recalcular la fuente."""
    return [f[k] for f in filas]


def _partidas(filas,campos,unidad='UM'):
    """Selección de conceptos del mismo resultado."""
    return [fila(nombre,unidad,_serie(filas,k),modo) for nombre,k,modo in campos]


def _cantidades_marbell(d,x):
    """Cuadros 8–11: las unidades salen del plan de cantidades existente."""
    v,p,c,u = [],[],[],[]
    for prod,fs in x['produccion'].items():
        v.extend([fila(prod+' · unidades','u',_serie(fs,'ventas')),
                  fila(prod+' · precio','UM/u',[d['precio_venta'][prod]]*12,'TASA'),
                  fila(prod+' · ventas','UM',[f['ventas']*d['precio_venta'][prod] for f in fs])])
        p.extend(_partidas(fs,[(prod+' · '+a,k,m) for a,k,m in [('Inicial','inicial','APERTURA'),
                 ('Ventas','ventas','SUMA'),('Producción','produccion','SUMA'),('Final','final','CIERRE')]],'u'))
    v.append(fila('Ventas totales','UM',x['ventas']))
    for mat,fs in x['materiales'].items():
        c.extend(_partidas(fs,[(mat+' · '+a,k,m) for a,k,m in [('Inicial','inicial','APERTURA'),
                 ('Consumo','uso','SUMA'),('Compra','compra','SUMA'),('Final','final','CIERRE')]],'u'))
        c.append(fila(mat+' · compra valorizada','UM',_serie(fs,'importe')))
        u.append(fila(mat+' · unidades','u',_serie(fs,'uso')))
        u.append(fila(mat+' · consumo valorizado','UM',[f['uso']*d['precio_mp'][mat] for f in fs]))
    c.append(fila('Compras totales','UM',x['compras']))
    return dict(zip(NOMBRES[:4],(v,p,c,u)))


def _costos_marbell(d,x,e):
    """Horas, MOD, CIF y gastos de las mismas cédulas del motor."""
    mod = [fila('Horas directas','h',x['hh']),fila('Tasa MOD','UM/h',[d['mod_hh']]*12,'TASA'),fila('MOD','UM',x['mod'])]
    for p,fs in x['produccion'].items():
        mod.insert(0,fila(p+' · horas','h',[f['produccion']*d['hh'][p] for f in fs]))
    cif = [fila('CIF aplicado (cuadro 13)','UM',x['cif']),fila('CIF incurrido (Correcto B)','UM',x['cif_inc']),
           fila('CIF base de pagos PDF','UM',x['cif_pago']),fila('Depreciación','UM',_serie(e['filas'],'depreciacion')),
           fila('Seguro','UM',_serie(e['filas'],'seguro')),fila('Ajuste CIF resultado','UM',_serie(e['filas'],'ajuste_cif_resultado'))]
    cif.extend(_puente_cif(d,x,e))
    cif.extend([fila('CIF fijo (política)','UM',[d['cif_fijo']/12]*12),
                fila('CIF variable (política)','UM',[v-d['cif_fijo']/12 for v in x['cif_inc']])])
    gastos = [fila('Gastos operativos devengados','UM',_serie(e['filas'],'gasto'))]
    return dict(zip(NOMBRES[4:7],(mod,cif,gastos)))


def _puente_cif(d,x,e):
    """M1: signo aplicado−incurrido; distribución anual al cierre (diciembre)."""
    return [fila('M-1 · Sobreaplicación CIF (aplicado − incurrido)','UM',
                 [a-b for a,b in zip(x['cif'],x['cif_inc'])]),
            fila('M-1 · Reducción inventario PT','UM',[0]*11+[e['ajuste_pt']]),
            fila('M-1 · Reducción costo de ventas','UM',[0]*11+[e['ajuste_cv']]),
            fila('M-1 · Efecto neto utilidad (puente PDF, redondeado)','UM',[0]*11+[round(e['ajuste_cv']*(1-d['ir']))]),
            fila('Reparto M-1: aplicado excede incurrido; ajuste anual','Nota',[None]*12)]


def caja_automatica(d,x):
    """Misma tesorería y calendario de pagos PDF, solo cambia el préstamo."""
    from .finanzas import caja_revolvente
    return caja_revolvente(d['apertura']['caja'],d['caja_min'],d['tasa_anual']/12,
                           d['multiplo'],x['cobros'],x['pagos'])


def _caja_comparada(d,x):
    """No reconstruye producción, ER ni balance para una segunda política de deuda."""
    pdf,auto = x['caja'],caja_automatica(d,x)
    from .dominancia_marbell import PDF_L
    es_pdf = _serie(pdf,'prestamo') == list(PDF_L)
    etiqueta = 'cuadro 15 PDF' if es_pdf else 'préstamos de la corrida suministrada'
    filas = [fila(f"Versión (a): {etiqueta}; saldo final {pdf[-1]['final']:,.2f}",'Nota',[None]*12),
             fila('Versión (b): regla automática; mismo calendario CIF/pagos','Nota',[None]*12)]
    for nombre,k,modo in [('Préstamo','prestamo','SUMA'),('Saldo final','final','CIERRE'),
                         ('Amortización','amortizacion','SUMA'),('Interés','interes','SUMA')]:
        filas.append(fila(nombre+' (b) automático','UM',_serie(auto,k),modo))
        filas.append(fila(nombre+' · diferencia (b) − (a)','UM',
                          [b[k]-a[k] for a,b in zip(pdf,auto)],modo))
    return filas


def _finanzas_marbell(x,e):
    """Cuadro 15 y Correcto B: ER y balance salen del mismo libro conciliado."""
    f = e['filas']
    caja = _partidas(x['caja'],[(a,k,m) for a,k,m in [('Saldo inicial','inicial','APERTURA'),('Cobros','cobro','SUMA'),
         ('Pagos antes de financiación','pago','SUMA'),('Préstamo','prestamo','SUMA'),('Interés corriente','interes','SUMA'),
         ('Amortización corriente','amortizacion','SUMA'),('Saldo final','final','CIERRE'),('Deuda corriente final','saldo','CIERRE')]])
    caja.extend(_partidas(f,[(a,k,'SUMA') for a,k in [('Pago a proveedores y gastos','pago_proveedor_gasto'),
         ('Pago nómina','pago_nomina'),('Pago IR e interés','pago_ir_interes'),('Inversión','capex'),
         ('Amortización total','amortizacion'),('Dividendos','dividendo')]]))
    er = _partidas(f,[(a,k,'SUMA') for a,k in [('Ventas brutas','venta'),('Descuento','descuento'),('Incobrables','incobrable'),
          ('Costo de ventas','costo_venta'),('Gasto operativo','gasto'),('Interés','interes'),('Ajuste CIF resultado','ajuste_cif_resultado')]])
    er.extend(_partidas(e['estados'],[('Utilidad antes IR','resultado','SUMA'),('Impuesto','impuesto','SUMA'),('Utilidad neta Correcto B','neto','SUMA')]))
    bal = [fila(k,'UM',[s['saldos'][k] for s in e['estados']],'CIERRE') for k in e['estados'][0]['saldos']]
    bal.extend(_partidas(e['estados'],[(k,k,'CIERRE') for k in ('activo','pasivo_patrimonio','diferencia')]))
    return dict(zip(NOMBRES[7:],(caja,er,bal)))


def cedulas_marbell(d,x,e):
    """Sintetiza resultados existentes; compara la financiación con la misma tesorería."""
    tablas = {**_cantidades_marbell(d,x),**_costos_marbell(d,x,e),**_finanzas_marbell(x,e)}
    tablas['CED_CAJA'].extend(_caja_comparada(d,x))
    return tablas


def _por_producto(d,r,n):
    """Agrupa OT seleccionadas por producto y período, sin resolver otra vez."""
    ventas,produccion = {},{}
    for o in d.get('ordenes',[]):
        if o['id'] not in r['programacion']:
            continue
        t = r['programacion'][o['id']]
        p = o.get('producto',o['id'])
        ventas.setdefault(p,[0]*n)[t] += o['cantidad']
        # V3 agregado identifica producción=venta; venta de stock de red no es producción.
        if not (t==0 and d.get('red_cercana')):
            produccion.setdefault(p,[0]*n)[t] += o['cantidad']
    if r.get('red'):
        lotes = {l['id']:l for l in d['red_cercana']['lotes']}
        for pos in r['red']['programacion']:
            for p,q in lotes[pos['id']]['salidas'].items():
                produccion.setdefault(p,[0]*n)[0] += q
    return ventas,produccion


def _materiales(d,r,n):
    """Compras y consumos derivados de las cantidades certificadas."""
    compras,consumo = [],[]
    for k,m in d.get('materiales',{}).items():
        qs = [r['compras'][f'{k}:{t}'] for t in range(n)]
        compras.append(fila(k+' · compra','u',qs))
        precio = m['precio_compra_a']
        precios = [precio]*n if isinstance(precio,(int,float)) else precio
        compras.append(fila(k+' · importe','UM',[a*b for a,b in zip(qs,precios)]))
        saldos = [r['inventario'][f'{k}:{t}'] for t in range(n)]
        compras.append(fila(k+' · saldo','u',saldos,'CIERRE'))
        usos = [0]*n
        for o in d.get('ordenes',[]):
            t = r['programacion'].get(o['id'])
            if t is not None:
                usos[t] += o['cantidad']*_receta_periodo(d,o,t).get(k,0)
        if r.get('red'):
            lotes = {l['id']:l for l in d['red_cercana']['lotes']}
            usos[0] += sum(lotes[p['id']]['insumos'].get(k,0) for p in r['red']['programacion'])
        consumo.append(fila(k+' · retiro','u',usos))
    return compras,consumo


def cedulas_optimo(d,r):
    """V3: presupuesto maestro desde solución almacenada, no segunda optimización."""
    f = r['flujos']
    n = len(f)
    v,p = _por_producto(d,r,n)
    compras,consumo = _materiales(d,r,n)
    er = _partidas(f,[(k,k,'SUMA') for k in ('ventas','ingresos_externos','costos_y_gastos','depreciacion','interes_devengado','ir_devengado')])
    er.append(fila('Utilidad neta devengada','UM',[z['ventas']+z['ingresos_externos']-sum(z[k] for k in ('costos_y_gastos','depreciacion','interes_devengado','ir_devengado')) for z in f]))
    estados = r.get('estados_financieros') or r.get('capas_proyectadas',{}).get('estados')
    balance = _balance_optimo(estados,n)
    caja = _partidas(f,[(k,k,'CIERRE' if k=='caja_final' else 'SUMA') for k in ('cobros','desembolsos','aportes','pagos','amortizacion','interes','igv','ir','dividendos','caja_final')])
    caja.insert(0,fila('Caja inicial','UM',[d['caja_inicial']]+_serie(f,'caja_final')[:-1],'APERTURA'))
    # Conservar el saldo publicado como fila final; el control no lo sustituye.
    caja[-1:-1] = _cuadre_caja(d,f)
    ventas = [fila(k,'u',s) for k,s in v.items()]+[fila('Ventas devengadas','UM',_serie(f,'ventas'))]
    prod = [fila(k,'u',s) for k,s in p.items()]
    mod,cif,gasto = _detalle_costos(d,r,n)
    tablas = (ventas,prod,compras,consumo,mod,cif,gasto,caja,er,balance)
    out = {k:fs or [faltante('Sin registros aplicables',n)] for k,fs in zip(NOMBRES,tablas)}
    _agregar_elementos(out,d,r,n)
    from .dupont import cedula as cedula_dupont
    out['CED_DUPONT'] = cedula_dupont(d,r)
    rg=_naturaleza_optimo(d,r,estados)
    if rg is not None:
        out['CED_NATURALEZA']=[(fun+' / '+nat,'UM',*xs) for fun,nat,*xs in rg['filas']]
        if rg['pendientes']:out['CED_NATURALEZA'].append(faltante('Cuentas sin función o naturaleza: '+', '.join(rg['pendientes']),n))
    from .conciliacion_financiera import cedulas_conciliadas
    out.update(cedulas_conciliadas(d,r,estados))
    if 'indicadores_valor' in d:
        from .finanzas import indicadores_valor
        iv=indicadores_valor(d,r)
        if iv['filas']:
            for k in ('capital_invertido_inicial','patrimonio_inicial','activo_inicial','ebit','nopat','eva','ingreso_residual','roic','roe','roa','cppc_mensual','ke_mensual'):
                serie=[f[k] for f in iv['filas']]
                total=sum(serie) if k in ('ebit','nopat','eva','ingreso_residual') else None
                out.setdefault('CED_VALOR',[]).append((k, 'razón' if k in ('roic','roe','roa','cppc_mensual','ke_mensual') else 'UM', *serie,total))
            out['CED_VALOR'].append(faltante(iv['base']+' | '+iv['fuente'],n))
        else:
            out['CED_VALOR']=[faltante(iv['motivo'],n)]
    return out


def _agregar_elementos(tablas,d,r,n):
    """Muestra la distribución de costo A como proyección, no como costo real nuevo."""
    from .elementos_cedulas import importes_por_producto
    montos,avisos = importes_por_producto(d,r,n)
    claves = {'md':'CED_CONSUMO_MP','mod':'CED_MOD','cif':'CED_CIF'}
    if montos:
        for k in ('mod','cif'):
            tablas[claves[k]].pop(0)  # reemplaza el marcador genérico por datos disponibles
    for producto,series in sorted(montos.items()):
        for k,hoja in claves.items():
            tablas[hoja].append(fila(f'{producto} · {k.upper()} proyectado (proporción REAL A)', 'UM',series[k]))
    for aviso in avisos:
        for hoja in claves.values():
            tablas[hoja].append(faltante(aviso,n))
    faltantes = [(x,'Elementos') for x in avisos]+[(x,'C39') for x in d.get('faltantes_c39',[])]
    for hoja in ('CED_GASTOS','CED_BALANCE'):
        faltantes.extend((f[0],hoja) for f in tablas[hoja] if f[1]=='No publicado')
    if faltantes:
        tablas['CED_FALTANTES'] = faltantes


def _detalle_costos(d,r,n):
    """Clasificación explícita de PLAN, sin repartir tasas ABC por conveniencia."""
    # V3 publica costo agregado; un desglose MOD/CIF no se deduce del costo completo.
    mod = [faltante('MOD monetaria: requiere desglose publicado',n)]
    cif = [faltante('CIF monetario: requiere desglose publicado',n)]
    gasto = [faltante('Gasto operativo separado: requiere desglose publicado',n)]
    if 'gasto_devengado' in d:
        v = d['gasto_devengado']
        gasto.append(fila('Gasto devengado declarado (sin clasificación adicional)','UM',[v]*n if isinstance(v,(int,float)) else v))
    ordenes = {o['id']:o for o in d.get('ordenes',[])}
    hs = {}
    for i,a,rec,t in r.get('asignacion',[]):
        o = ordenes[i]
        hs.setdefault(a,[0]*n)[t] += o['cantidad']*o['actividades'][a][rec]
    mod.extend(fila('Actividad '+k+' (sin clasificación MOD)','h',s) for k,s in hs.items())
    return mod,cif,gasto


def _balance_optimo(estados,n):
    """Solo balance certificado por N5, jamás un saldo inventado."""
    if estados is None:
        return [faltante('Balance requiere apertura y partidas de detalle conciliadas',n)]
    return _partidas(estados,[(k,k,'CIERRE') for k in ('activo','pasivo','patrimonio','diferencia')])+[
        fila(k,'UM',[float(e['saldos'][k]) for e in estados],'CIERRE') for k in estados[0]['saldos']]


def agregar_cedulas(w,tablas,periodos):
    """Una hoja por cédula; montos y saldos visibles, sin fórmulas paralelas."""
    from openpyxl.styles import Alignment
    for nombre in (*NOMBRES, *(k for k in ('CED_DUPONT','CED_VALOR','CED_NATURALEZA','CED_CAP_TRABAJO','CED_DISCONTINUADAS') if k in tablas)):
        s = _tabla(w,nombre,('Concepto','Unidad',*periodos,'Total / saldo'),tablas[nombre])
        s.freeze_panes = 'C2'
        s.column_dimensions['A'].width = 58
        for c in list(s.columns)[0][1:]:
            if len(str(c.value)) > 55:
                c.alignment = Alignment(wrap_text=True,vertical='center')
                s.row_dimensions[c.row].height = 32
        for col in list(s.columns)[2:]:
            s.column_dimensions[col[0].column_letter].width = 17
            for c in col[1:]:
                if isinstance(c.value,(float,int)):
                    c.number_format = '#,##0.00;[Red](#,##0.00);–'
    if tablas.get('CED_FALTANTES'):
        _tabla(w,'CED_FALTANTES',('Faltante','Origen'),tablas['CED_FALTANTES'])


def exportar_marbell(ruta,*,flujos=None,libro=None):
    """Caso académico: política PDF fija, Correcto B y conciliación anual."""
    from openpyxl import Workbook
    from .marbell import DATOS,calcular,estados_replica
    from .dominancia_marbell import PDF_L
    x = calcular(desembolsos_fijados=PDF_L) if flujos is None else flujos
    e = estados_replica(flujos=x) if libro is None else libro
    w = Workbook()
    w.remove(w.active)
    agregar_cedulas(w,cedulas_marbell(DATOS,x,e),MESES)
    _conciliacion(w,e,DATOS['ir'])
    _conciliacion_balance(w,e)
    w.save(ruta)
    return e


def _conciliacion(w,e,tasa_ir):
    """M1/M2: el impreso se reconstruye solo como puente, no libro operativo."""
    m1 = round(e['ajuste_cv']*(1-tasa_ir))
    incobrable = sum(v['incobrable'] for v in e['filas'])
    m2 = -round(incobrable*(1-tasa_ir))
    s = _tabla(w,'CONCILIACION',('Concepto','Correcto B / puente','Fuente'),[
        ('PDF impreso',1258843,'Cuadro 18; cifra entera de referencia'),
        ('M-1 · sobreaplicación CIF',e['ajuste_cif'],'1,555,000 aplicado − 1,473,050 incurrido'),
        ('M-1 · ajuste inventario PT',e['ajuste_pt'],'Reducción de activo; reparto por HH'),
        ('M-1 · ajuste costo de ventas',e['ajuste_cv'],'Reducción del costo de ventas'),
        ('M-1 · efecto utilidad',m1,'+74,572 − IR 22,372; puente al dólar'),
        ('M-2 · incobrable reconocido como activo en PDF',incobrable,'No es activo de B; reversión completa'),
        ('M-2 · efecto utilidad',m2,'−206,740 + IR 62,022'),
        ('Correcto B (identidad al dólar)',1258843+m1+m2,'1,258,843 + 52,200 − 144,718 = 1,166,325'),
        ('Utilidad Correcto B',e['utilidad_neta'],'N5 estados_replica, valor sin redondear'),
        ('Revertir M2',-m2,'Cuadro 18, efecto neto IR'),
        ('Revertir M1',-m1,'Cuadro 18, efecto neto IR'),
        ('PDF reconstruido',e['utilidad_neta']-m1-m2,'Puente, no asiento real'),
        ('M-3 · evaluada y rechazada',None,'El supuesto hueco 81,950 corrige solo un lado. Al ajustar PT, costo de ventas, IR, CxP y superávit, el balance cuadra.'),
        ('Nota',None,'Caja y ER/balance con préstamos cuadro 15; automático es una comparación financiera. Diferencia < 1 UM por redondeo del PDF.')])
    from openpyxl.styles import Alignment
    for c in list(s.columns)[2][1:]:
        c.alignment = Alignment(wrap_text=True,vertical='center')
        if len(str(c.value)) > 70:
            s.row_dimensions[c.row].height = 44


def _conciliacion_balance(w,e):
    """Cierre publicado del cuadro 18, reversión redondeada de M1 y M2."""
    pdf = dict(caja=768950,cxc=689400,incobrables=206740,mp=140000,pt=696997,equipo=1785500,seguro=140000,
               deuda=0,cxp=398000,nomina=460000,ir_interes=536924,dep_acum=852000,capital=1065000,superavit=1115663)
    m1 = dict(pt=7378,cxp=81950,ir_interes=-22372,superavit=-52200)
    m2 = dict(incobrables=206740,ir_interes=62022,superavit=144718)
    b = e['estados'][-1]['saldos']
    filas = []
    for k,v in pdf.items():
        a = b.get(k,0)
        x,y = m1.get(k,0),m2.get(k,0)
        filas.append((k,a,x,y,a+x+y,v,a+x+y-v))
    _tabla(w,'CONCILIACION_BALANCE',('Partida','Correcto B','Reversión M1','Reversión M2','PDF reconstruido','PDF impreso','Diferencia'),filas)


def agregar_bandas_riesgo(w,riesgo,periodos):
    """Añade columnas P10/P50/P90 de una corrida; conserva cédulas deterministas."""
    from openpyxl.styles import Font, PatternFill
    periodos=list(periodos)
    for nombre,k in [('CED_VENTAS','ventas'),('CED_CAJA','caja'),('CED_ER','utilidad')]:
        datos=riesgo[k]
        if any(len(datos[q])!=len(periodos) for q in ('p10','p50','p90')):
            raise ValueError('Bandas: horizonte inconsistente')
        etiqueta={'ventas':'Ventas','caja':'Caja con crédito supuesto','utilidad':'Utilidad antes IR'}[k]
        filas=[(m,etiqueta,*(datos[q][i] for q in ('p10','p50','p90'))) for i,m in enumerate(periodos)]
        cab=('Mes','Concepto prospectivo','P10','P50','P90')
        if nombre in w:
            s=w[nombre]
            existentes=[str(c.value).split(': ')[-1] for c in s[1][2:-1]]
            if existentes!=periodos:
                raise ValueError('Bandas: períodos de la cédula determinista no coinciden')
            s.append(['Bandas prospectivas · fuente S20; no sustituyen la corrida determinista'])
            s.append(cab)
            for c in s[s.max_row][:5]:
                c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='17365D')
            for f in filas:
                s.append(f)
                for c in s[s.max_row][2:5]: c.number_format='#,##0.00'
        else:
            _tabla(w,nombre,cab,filas)
    _decision_riesgo(w,riesgo,periodos)


def _decision_riesgo(w,riesgo,periodos):
    """Reserva del déficit máximo de trayectoria, no suma de percentiles mensuales."""
    s=_tabla(w,'DECISION_RIESGO',('Mes','Ventas P50','Caja P50','Utilidad antes IR P50','Reserva P95 sin crédito','P(caja sin crédito bajo mínimo)'),
           [(m,riesgo['ventas']['p50'][i],riesgo['caja']['p50'][i],riesgo['utilidad']['p50'][i],riesgo['reserva_p95'][i],riesgo['prob_caja'][i]) for i,m in enumerate(periodos)])
    for i in range(2,len(periodos)+2): s.cell(i,6).number_format='0.00%'
    med=riesgo['caja']['p50'][0]; reserva=riesgo['reserva_horizonte_p95']
    s.append([f'Presupuestar con S/ {med:,.2f} (caja P50 primer mes); reservar S/ {reserva:,.2f} para cubrir el 95 % del déficit máximo sin crédito adicional.'])
    s.append(['Reserva de liquidez, no gasto; estimación condicionada a supuestos y R-1.'])


def _cuadre_caja(d, flujos):
    """Identidad sobre los importes ya publicados, sin resolver otra vez."""
    apertura = [d['caja_inicial']] + _serie(flujos,'caja_final')[:-1]
    entradas = [sum(z[k] for k in ('cobros','desembolsos','aportes')) for z in flujos]
    salidas = [sum(z[k] for k in ('pagos','amortizacion','interes','igv','ir','dividendos')) for z in flujos]
    calculada = [a+b-c for a,b,c in zip(apertura,entradas,salidas)]
    diferencia = [a-z['caja_final'] for a,z in zip(calculada,flujos)]
    return [fila('Entradas = cobros + desembolsos + aportes','UM',entradas),
            fila('Salidas = pagos + amortización + interés + IGV + IR + dividendos','UM',salidas),
            fila('Caja calculada = inicial + entradas − salidas','UM',calculada,'CIERRE'),
            fila('Diferencia de cuadre = calculada − publicada','UM',diferencia)]

"""Intercambio Excel de analítica: tablas de entrada legibles, no nuevo C39.
El anfitrión valida empresa/sesión, selecciona publicaciones y pasa bytes.
"""
from io import BytesIO
from .plan_operativo import _tabla
from .analitica_operativa import _meses, _exigir


def _libro(raw):
    from openpyxl import load_workbook
    _exigir(isinstance(raw,bytes),'Se requiere archivo Excel')
    return load_workbook(BytesIO(raw),read_only=True,data_only=False)


def _filas(w,n,cab):
    it=iter(w[n].iter_rows()); _exigir(tuple(c.value for c in next(it,()))==cab,'Cabecera incorrecta: '+n)
    out=[]
    for f in it:
        if all(c.value is None for c in f):continue
        _exigir(len(f)==len(cab) and all(c.data_type not in ('f','e') and c.value is not None for c in f),'Fila incompleta o fórmula en '+n)
        out.append(dict(zip(cab,(c.value for c in f))))
    return out


def leer_historia(raw,*,empresa,fuente,corte,solo_prueba):
    """Mes/producto/pedidos/lanzamiento (mes ISO del primer producto disponible)."""
    w=_libro(raw); meses=_meses(corte,30); por={}
    try:
        _exigir(w.sheetnames==['PEDIDOS'],'Se requiere solo hoja PEDIDOS')
        for f in _filas(w,'PEDIDOS',('Mes','Producto','Pedidos','Lanzamiento')):
            k,m,l=f['Producto'],f['Mes'],f['Lanzamiento']; _exigir(isinstance(k,str) and k.strip() and m in meses and l in meses,'Mes/producto/lanzamiento inválido')
            s=por.setdefault(k,dict(l=l,filas={}))
            _exigir(s['l']==l and m not in s['filas'],'Lanzamiento contradictorio o duplicado')
            s['filas'][m]=f['Pedidos']
        _exigir(por and all(set(s['filas'])==set(meses) for s in por.values()),'Cada producto requiere 30 filas, incluyendo ceros anteriores al lanzamiento')
        pub=dict(empresa=empresa,fuente=fuente,solo_prueba=solo_prueba,corte=corte,meses=meses,series={k:dict(pedidos=[s['filas'][m] for m in meses],lanzamiento=meses.index(s['l'])) for k,s in por.items()})
        from .analitica_operativa import pronostico
        pronostico(pub)
        return pub
    finally:w.close()


def leer_cargas(raw,*,periodos,inductores):
    """Histórico agregado por mes + X planificado; cada actividad usa su inductor publicado."""
    w=_libro(raw); hist=[]; datos={k:{} for k in inductores}
    try:
        _exigir(set(w.sheetnames)=={'HISTORIA_X','CARGAS_X'},'Hojas de inductores incorrectas')
        for f in _filas(w,'HISTORIA_X',('Mes','Actividad','Inductor','Valor')):
            k=f['Actividad']; _exigir(inductores.get(k)==f['Inductor'],'Inductor histórico incompatible')
            hist.append({'mes':f['Mes'],'actividad':k,f['Inductor']:f['Valor']})
        for f in _filas(w,'CARGAS_X',('Periodo','Actividad','Inductor','Valor')):
            k,t=f['Actividad'],f['Periodo']; _exigir(inductores.get(k)==f['Inductor'] and t in periodos and t not in datos[k],'Carga duplicada o incompatible')
            datos[k][t]=f['Valor']
        _exigir(all(set(s)==set(periodos) for s in datos.values()),'Falta carga en algún período')
        return dict(historia_inductores=hist,cargas={k:[s[t] for t in periodos] for k,s in datos.items()})
    finally:w.close()


def plantilla(tipo):
    from openpyxl import Workbook
    w=Workbook();w.remove(w.active)
    if tipo=='pedidos':_tabla(w,'PEDIDOS',('Mes','Producto','Pedidos','Lanzamiento'),[])
    elif tipo=='inductores':
        _tabla(w,'HISTORIA_X',('Mes','Actividad','Inductor','Valor'),[])
        _tabla(w,'CARGAS_X',('Periodo','Actividad','Inductor','Valor'),[])
    elif tipo=='aprendizaje':
        from openpyxl.comments import Comment
        c=_tabla(w,'CONTROL',('producto','unidad','corte','hasta','presupuesto_id','revision','publicado','estado','fuente'),[])
        c['A1'].comment=Comment('Solo ensayo declarado; 30 meses de entrenamiento y 6 de evaluación. No acredita fuente REAL.','REYNA')
        _tabla(w,'OBSERVACIONES',('mes','disponible','cantidad','fuente'),[])
        _tabla(w,'PRESUPUESTO',('mes','cantidad'),[])
    elif tipo=='real_mensual':
        from openpyxl.comments import Comment
        from .forecast_trimestral import CAMPOS
        _tabla(w,'CONTROL',('Campo','Valor'),[(k,None) for k in ('empresa','moneda','corte','fuente','solo_prueba')])
        _tabla(w,'REAL_MENSUAL',('mes',*CAMPOS),[])
        cierre=_tabla(w,'SALDOS_CIERRE',('cuenta','saldo_post_cierre'),[])
        cierre['A1'].comment=Comment(
            'Código de cuenta del catálogo contable de la revisión. Registre todas las cuentas, sin duplicados.', 'REYNA')
        cierre['B1'].comment=Comment(
            'Saldo de cierre posterior al cierre de ingresos y gastos, a la fecha CONTROL.corte. No deje cuentas en blanco; no use cero para un dato desconocido.', 'REYNA')
        w['CONTROL']['A1'].comment=Comment(
            'Para conciliar la apertura fiscal, SALDOS_CIERRE debe contener el balance post-cierre del mes indicado en corte y la fuente debe identificar su procedencia.', 'REYNA')
    else:raise ValueError('Plantilla desconocida')
    f=BytesIO();w.save(f);return f.getvalue()


def exportar_consulta(accion,d):
    """Cada salida de lectura tiene Excel; nunca sustituye el estado por cero."""
    from openpyxl import Workbook
    import json
    w=Workbook();w.remove(w.active)
    _tabla(w,'CONDICION',('Campo','Valor'),[(k,json.dumps(d[k],ensure_ascii=False,allow_nan=False) if isinstance(d[k],(dict,list)) else d[k]) for k in ('estado','autorizable','version','revision','moneda','fuente','solo_prueba','motivos','motivo','limites','faltantes','c39_huella','empresa','corte','original','revision','estado_revision','apertura_fiscal','nota') if k in d])
    if d.get('estado')=='ABSTENCION':
        _tabla(w,'INADMISIBLES',('Actividad','Índice','Importe','Tipo'),[(x['actividad'],str(x['indice']),x['importe'],x['tipo']) for x in d.get('negativos_detalle',[])])
    elif accion=='presupuesto':
        from .cedulas import agregar_cedulas
        agregar_cedulas(w,d['cedulas'],d['periodos'])
        h=d.get('horizonte_12_3',{})
        if h.get('estado')=='CALCULADO':
            _tabla(w,'HORIZONTE_12_3',('Concepto','Unidad',*h['periodos']),h['filas'])
            _tabla(w,'BASE_HORIZONTE',('Campo','Valor'),[('Método',h['nota'])])
    elif accion=='comparar_dupont':
        ks=('factor','base','alternativa','efecto_roe_pp')
        _tabla(w,'DUPONT_ALTERNATIVAS',ks,[[x[k] for k in ks] for x in d['filas']])
        _tabla(w,'EFECTO_ECONOMICO',('Concepto','Valor'),[(k,d.get(k)) for k in ('delta_roe_pp','delta_utilidad','delta_caja_final')])
    elif accion in ('forecast_trimestral','comparacion_real'):
        ks=('mes','concepto','original','real','revisado','forecast','variacion','variacion_pct','clase')
        _tabla(w,'COMPARACION',ks,[[x[k] for k in ks] for x in d['filas']])
        af=d.get('apertura_fiscal')
        if af:
            if af.get('cuentas'):
                campos=('cuenta','saldo_cierre','apertura_revision','diferencia','estado')
                _tabla(w,'APERTURA_FISCAL',campos,[[x.get(k) for k in campos] for x in af['cuentas']])
            else:
                _tabla(w,'APERTURA_FISCAL',('estado','motivo'),[(af.get('estado'),af.get('motivo'))])
            if af.get('errores') or af.get('faltan') or af.get('sobran'):
                _tabla(w,'CONTROL_APERTURA',('Tipo','Detalle'),
                       [('error',x) for x in af.get('errores',[])]+
                       [('cuenta faltante',x) for x in af.get('faltan',[])]+
                       [('cuenta no reconocida',x) for x in af.get('sobran',[])])
        if d.get('control_cierre_a'):
            campos=('mes','cierre','ventas_a','ventas_declaradas','resultado_a','resultado_declarado','ingresos_a','ingresos_declarados','gastos_a','gastos_declarados','depreciacion_a','depreciacion_declarada','interes_a','interes_declarado','costos_y_gastos_a','costos_y_gastos_declarados','ir_a','ir_declarado','estado','nota')
            _tabla(w,'COTEJO_COSTOS',campos,[[x.get(k) for k in campos] for x in d['control_cierre_a']])
        ce=d.get('comparacion_elementos')
        if ce:
            _tabla(w,'ESTADO_ELEMENTOS',('estado','nota'),[(ce.get('estado'),ce.get('nota'))])
            campos=('mes','producto','elemento','presupuesto','real','variacion','variacion_pct','base_cero','estado','fuente_real','base_presupuesto')
            _tabla(w,'COTEJO_ELEMENTOS',campos,[[x.get(k) for k in campos] for x in ce.get('filas',[])])
            if ce.get('faltantes'):
                _tabla(w,'FALTANTES_ELEMENTOS',('Faltante',),[(x,) for x in ce['faltantes']])
    elif accion=='matriz_modelo':
        for nombre, campos in [('variables',('variable','inferior','superior','entero','valor')),('restricciones',('fila','familia','inferior','superior','evaluado','holgura_inferior','holgura_superior')),('coeficientes',('fila','variable','coeficiente')),('objetivos',('nivel','valor','sentido')),('coef_objetivo',('nivel','variable','coeficiente'))]:
            hoja=_tabla(w,nombre.upper(),campos,[[r[k] for k in campos] for r in d[nombre]])
            for fila in hoja.iter_rows(min_row=2):
                for celda in fila:
                    if isinstance(celda.value,float):
                        celda.number_format='General'
        _tabla(w,'PROCEDENCIA',('Campo','Valor'),[(k,d[k]) for k in ('backend','huella_modelo')])
    elif accion=='pronostico':
        _tabla(w,'PRONOSTICO',('Producto','Mes','P10','P50','P90','Ingenuo'),[(p['producto'],m,*(p[k][i] for k in ('p10','p50','p90','ingenuo'))) for p in d['productos'] for i,m in enumerate(d['periodos'])])
        if any('politica_aprendizaje' in p for p in d['productos']):
            _tabla(w,'POLITICA_APRENDIZAJE',('Producto','Decisión','Desde','Método','Presupuesto','Revisión','Evidencia SHA256','Solo prueba','Autorizable'),[
                (p['producto'],e['id'],e['desde'],e['metodo'],e['presupuesto_id'],e['presupuesto_revision'],e['evidencia_sha256'],e['solo_prueba'],e['autorizable'])
                for p in d['productos'] if (e:=p.get('politica_aprendizaje'))])
    elif accion=='aprendizaje_estado':
        identidad=d['identidad']
        _tabla(w,'AMBITO',('Campo','Valor'),[(k,identidad[k]) for k in ('empresa','ambito','solo_prueba')]+[('revision',d['revision']),('autorizable',False)])
        evs=[(e,e['evaluacion']) for e in d['eventos'] if e['tipo']=='EVALUACION']
        _tabla(w,'EVALUACIONES',('Evaluación','Producto','Corte','Hasta','Método','Estado','Fuente','Presupuesto','Revisión','N ajuste','N evaluación','Entrada SHA256','Ajuste SHA256'),[
            (e['id'],v['producto'],v['corte'],v['hasta'],v['metodo'],v['estado'],v['fuente'],v['presupuesto_id'],v['presupuesto_revision'],v['n_train'],v['n_holdout'],v['entrada_sha256'],v['entrenamiento_sha256']) for e,v in evs])
        _tabla(w,'METRICAS',('Evaluación','Método','N','MAE','WAPE (fracción)'),[(e['id'],k,m['n'],m['mae'],m['wape']) for e,v in evs for k,m in v['metricas'].items()])
        _tabla(w,'OBSERVACIONES',('Evaluación','Mes','Cantidad observada','Síntesis','Disponible','Fuente','Ventana'),[(e['id'],r['mes'],r['cantidad'],r['sintesis'],r['disponible'],r['fuente'],'AJUSTE' if i<30 else 'EVALUACION') for e,v in evs for i,r in enumerate(e['entrada']['real'])])
        _tabla(w,'HOLDOUT',('Evaluación','Mes','Cantidad observada','Síntesis','Estimación candidato','Estimación último','Estimación estacional','Presupuesto ex ante'),[(e['id'],r['mes'],r['cantidad'],r['sintesis'],*(v['predicciones'][k][i] for k in ('candidato','ultimo','estacional','presupuesto'))) for e,v in evs for i,r in enumerate(e['entrada']['real'][30:])])
        _tabla(w,'DECISIONES',('Revisión','ID','Tipo','Actor','Registrado','Desde','Propuesta','Motivo','Producto','Método','Evidencia SHA256','Evento SHA256'),[(e['revision'],e['id'],e['tipo'],e['actor'],e['registrado'],e['desde'],e['propuesta'],e['motivo'],e['producto'],e['metodo'],e['evidencia_sha256'],e['sha256']) for e in d['eventos'] if e['tipo']!='EVALUACION'])
    elif accion=='alternativas':
        ks=('limite','estado','backend','niveles','utilidad','resultado_neto','desembolsos','caja_minima','caja_final','ordenes','deuda_terminal','diferencia_objetivo','diagnostico')
        planes = bool(d['alternativas']) and all('id' in a for a in d['alternativas'])
        _tabla(w,'ALTERNATIVAS',('Caso',*ks),[(i,*(json.dumps(a.get(k),ensure_ascii=False) if isinstance(a.get(k),(dict,list)) else a.get(k) for k in ks)) for i,a in [('Base',d['base'])]+[(a['id'] if planes else str(i+1),a) for i,a in enumerate(d['alternativas'])]])
        if planes:
            # Detailed fixed-plan comparisons; preserve absent outcomes as None.
            # Do not export infeasible plans as financial results.
            aa=d['alternativas']; periodos=d['periodos']
            _tabla(w,'PLAN_SUPUESTOS',('Caso','Orden','Periodo comprometido en escenario','Diferimiento cobro (meses)'),[
                (a['id'],ot,periodos[t],a['supuestos'].get('diferir_inmediato',{}).get(ot))
                for a in aa for ot,t in sorted(a['supuestos']['programacion'].items())])
            _tabla(w,'CAPACIDAD_PLAN',('Caso','Recurso','Periodo','Horas','Límite base','Cota inferior'),[
                (a['id'],f['recurso'],periodos[f['periodo']],f['horas'],f['limite_base'],f['cota_inferior'])
                for a in aa for f in a['capacidad']])
            _tabla(w,'MATERIALES_PLAN',('Caso','Material','Periodo','Compra','Llegada','Consumo','Stock','Límite compra'),[
                (a['id'],f['material'],periodos[f['periodo']],*(f[k] for k in ('compra','llegada','consumo','stock','limite_compra')))
                for a in aa for f in a['materiales']])
            flujo=('ventas','ingresos_externos','costos_y_gastos','depreciacion','interes_devengado','ir_devengado','cobros','pagos','desembolsos','aportes','amortizacion','interes','igv','ir','dividendos','caja_final')
            _tabla(w,'FLUJOS_PLAN',('Caso','Periodo',*flujo),[(a['id'],periodos[t],*(f[k] for k in flujo))
                for a in aa if a['estado']=='Optimal' for t,f in enumerate(a['flujos'])])
            _tabla(w,'RESTRICCIONES_PLAN',('Caso','Tipo','Periodo','Testigo declarado'),[
                (a['id'],f['tipo'],periodos[f['periodo']],json.dumps(f,ensure_ascii=False,allow_nan=False))
                for a in aa for f in a.get('restricciones_demostradas',[])])
            _tabla(w,'COMPARACION_PLAN',('Par','Prioridades comparables','Delta utilidad objetivo','Delta caja final','Delta caja mínima','Nota'),[
                (f['id'],f['prioridades_comparables'],f.get('delta_utilidad'),f.get('delta_caja_final'),f.get('delta_caja_minima'),f.get('nota')) for f in d['comparaciones']])
            _tabla(w,'SELECCION_PLAN',('Estrés cobros','Estado','Preferencia','Método','Autorizable'),[
                (json.dumps(f['diferir_inmediato'],ensure_ascii=False),f['estado'],f['seleccion'],f['metodo'],f['autorizable']) for f in d.get('seleccion_consultiva',[])])
            _tabla(w,'IMPACTO_PLAN',('Preferencia','Referencia','Indicador','Variación UM','Variación %'),[
                (f['seleccion'],i['referencia'],k,z['delta_um'],z['delta_pct'])
                for f in d.get('seleccion_consultiva',[]) for i in f['impactos'] for k,z in i['indicadores'].items()])
    elif accion=='riesgo_actividad':
        _tabla(w,'CONVERSION',('Actividad','Periodo','Media','P10','P50','P90','P95'),[(k,m,*(s[q][i] for q in ('media','p10','p50','p90','p95'))) for k,s in [('TOTAL',d['conversion'])]+list(d['actividades'].items()) for i,m in enumerate(d['periodos'])])
        if 'traza' in d:
            from .traza_riesgo import CAMPOS
            tr=d['traza']
            _tabla(w,'TRAZA_RIESGO',('Periodo',*CAMPOS),[(d['periodos'][f['mes_indice']],*(f[k] for k in CAMPOS)) for f in tr['filas']])
            _tabla(w,'METODO_RIESGO',('Campo','Valor'),[(k,json.dumps(v,ensure_ascii=False) if isinstance(v,dict) else v) for k,v in tr.items() if k!='filas']+[(k,d[k]) for k in ('n','semilla','modo_costos','c39_archivo_sha256')])
    elif accion=='riesgo_caja':
        _tabla(w,'CAJA',('Periodo','P05','P50','P95','Prob perforación'),[(m,*(d['caja_condicional'][i][q] for q in ('p05','p50','p95')),d['prob_caja'][i]) for i,m in enumerate(d['periodos'])])
    elif accion=='proyecto':
        ks=('flujo','tasa','van','tir','recuperacion','recuperacion_descontada');_tabla(w,'PROYECTO',ks,[[f[k] for k in ks] for f in d['filas']]);_tabla(w,'CAPITAL',('CPPC','Periodicidad'),[(d['cppc'],d['periodicidad'])])
    elif accion=='seguimiento':
        ks=('tipo','programado','ejecutado','umbral','desviacion','disparo','nota');_tabla(w,'SEGUIMIENTO',ks,[[d[k] for k in ks]])
    else:raise ValueError('Consulta no exportable')
    f=BytesIO();w.save(f);return f.getvalue()

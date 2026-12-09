"""Documentos ejecutivos de una versión almacenada; no resuelve ni publica K4."""
from html import escape
from .analitica_operativa import presupuesto
from .dupont import comparar_versiones


def _txt(x):
    if x is None:
        return 'No disponible'
    return escape(f'{x:,.2f}' if type(x) in (int,float) else str(x))


def _tabla(cab, filas):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{_txt(x)}</th>' for x in cab)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{_txt(x)}</td>' for x in f)+'</tr>' for f in filas)+'</tbody></table></div>'


def generar(snapshot, *, presentacion=False, borrador=False, forecast=None, escenarios=None):
    """Técnico: todas las cédulas. Ejecutivo: resultado, caja, DuPont y decisiones pendientes."""
    p=presupuesto(snapshot,borrador)
    titulo='Presentación ejecutiva presupuestal' if presentacion else 'Informe técnico presupuestal'
    v=snapshot['borrador' if borrador else 'vigente']
    if forecast is not None and forecast['revision'] != v['id']:
        raise ValueError('La versión del informe debe ser la revisión del forecast seleccionada')
    c=next(x for x in snapshot['corridas'] if x['id']==v['corrida'])
    m,r=c['modelo_resuelto'],c['resultado']
    fs=r['flujos']; minima=m['caja_min']; minimas=[minima]*len(fs) if type(minima) in (float,int) else minima
    brechas=[(mes,f['caja_final'],lim,f['caja_final']-lim) for mes,f,lim in zip(p['periodos'],fs,minimas)]
    estado='ENSAYO SINTÉTICO' if p['solo_prueba'] else 'PROYECCIÓN'
    condicion=estado+' · '+('BORRADOR' if borrador else 'VERSIÓN APROBADA')+(' · DESACTUALIZADA/BLOQUEADA' if p['desactualizada'] else '')
    sec=[]
    def bloque(t,b):sec.append('<section><h2>'+_txt(t)+'</h2>'+b+'</section>')
    bloque(titulo,'<p class="estado">'+_txt(condicion)+'</p><p>Versión '+_txt(p['version'])+' · revisión '+_txt(p['revision'])+' · moneda '+_txt(p['moneda'])+'</p><p>Huella del modelo: '+_txt(c.get('huella_modelo'))+'<br>Huella del resultado: '+_txt(v['huella_resultado'])+'</p><p>No es una orden de ejecución ni un cierre real.</p>')
    cab=['Concepto','Unidad',*p['periodos'],'Total / saldo']
    for k in ('CED_ER','CED_CAJA','CED_BALANCE','CED_DUPONT','CED_CAP_TRABAJO','CED_DISCONTINUADAS'):
        bloque(k.replace('CED_','').replace('_',' '),_tabla(cab,p['cedulas'][k]))
    bloque('Alcance de clasificación contable','<p>Clasificaciones declaradas por cuenta; no certifican NIIF 18 ni NIIF 5 ni sustituyen el cierre contable.</p>')
    bloque('Liquidez y límite declarado',_tabla(['Período','Caja final','Caja mínima exigida','Holgura'],brechas))
    h=p['horizonte_12_3']
    bloque('Horizonte 12+3',_tabla(['Concepto','Unidad',*h['periodos']],h['filas']) if h['estado']=='CALCULADO' else '<p>'+_txt(h['motivo'])+'</p>')
    anteriores = ([forecast['original']] if forecast is not None else
                 [x['id'] for x in reversed(snapshot.get('versiones', [])) if x.get('estado') == 'sustituida'])
    comparacion = None
    motivo = 'No hay presupuesto aprobado anterior comparable.'
    referencia = ''
    for original in anteriores:
        referencia = '<p>Base DuPont '+_txt(original)+' · Versión '+_txt(v['id'])+'</p>'
        try:
            comparacion = comparar_versiones(snapshot, original, v['id'])
            break
        except ValueError as exc:
            motivo = str(exc)
    if comparacion and comparacion['estado']=='CONDICIONADO':
        bloque('DuPont de alternativas',referencia+_tabla(['Factor','Original','Alternativa','Efecto ROE (pp)'],[[f[k] for k in ('factor','base','alternativa','efecto_roe_pp')] for f in comparacion['filas']])+'<p>Variación de utilidad: '+_txt(comparacion['delta_utilidad'])+' · Caja final: '+_txt(comparacion['delta_caja_final'])+'. No equivale a causalidad ni ahorro realizado.</p>')
    else:bloque('DuPont de alternativas',referencia+'<p>'+_txt(comparacion.get('motivo') if comparacion else motivo)+'</p>')
    if forecast is not None:
        bloque('Forecast trimestral y desviaciones', '<p>Original '+_txt(forecast['original'])+' · Revisión '+_txt(forecast['revision'])+' · Corte '+_txt(forecast['corte'])+' · Fuente '+_txt(forecast['fuente'])+'</p><p>'+_txt(forecast['nota'])+'</p>'+_tabla(['Mes','Concepto','Original','Real','Revisado','Forecast','Variación','Variación %','Clase'],[[f.get(k) for k in ('mes','concepto','original','real','revisado','forecast','variacion','variacion_pct','clase')] for f in forecast['filas']]))
        if forecast.get('control_cierre_a'):
            campos=('mes','cierre','ventas_a','ventas_declaradas','resultado_a','resultado_declarado','ingresos_a','ingresos_declarados','gastos_a','gastos_declarados','depreciacion_a','depreciacion_declarada','interes_a','interes_declarado','costos_y_gastos_a','costos_y_gastos_declarados','ir_a','ir_declarado','estado','nota')
            bloque('Cotejo con cierres CONTABLE',_tabla(campos,[[f.get(k) for k in campos] for f in forecast['control_cierre_a']]))
        ce=forecast.get('comparacion_elementos') or {}
        if ce:
            campos=('mes','producto','elemento','presupuesto','real','variacion','variacion_pct','estado','fuente_real','base_presupuesto')
            detalle=_tabla(campos,[[f.get(k) for k in campos] for f in ce.get('filas',[])])
            bloque('Costos por producto y elemento',
                '<p>Estado: '+_txt(ce.get('estado'))+'. '+_txt(ce.get('nota'))+'</p>'+detalle+
                (_tabla(['Falta dato'],[[x] for x in ce.get('faltantes',[])]) if ce.get('faltantes') else ''))
    else:
        bloque('Forecast trimestral','<p>No adjuntado a este informe. Use la comparación de versiones con reales mensuales.</p>')
    if escenarios is not None:
        base=escenarios['base']
        filas=[['Base',None,base.get('limite'),base.get('estado'),base.get('backend'),
                base.get('niveles'),base.get('utilidad'),base.get('resultado_neto'),
                base.get('desembolsos'),base.get('caja_minima'),base.get('caja_final'),
                base.get('ordenes'),base.get('deuda_terminal')]]
        for i,a in enumerate(escenarios['alternativas'],1):
            filas.append([f'Alternativa {i}',a.get('tope_solicitado'),a.get('limite'),
                a.get('estado'),a.get('backend'),a.get('niveles'),a.get('utilidad'),
                a.get('resultado_neto'),a.get('desembolsos'),a.get('caja_minima'),
                a.get('caja_final'),a.get('ordenes'),a.get('deuda_terminal')])
        supuestos='; '.join(escenarios.get('limites',[]))
        topes=', '.join(_txt(x) for x in [a.get('tope_solicitado') for a in escenarios['alternativas']])
        bloque('Escenarios de tope de crédito nuevo',
            '<p>Versión '+_txt(escenarios.get('version'))+' · revisión '+_txt(escenarios.get('revision'))+
            ' · moneda '+_txt(escenarios.get('moneda'))+'</p><p>Topes solicitados: '+topes+
            '. Supuestos y límites: '+_txt(supuestos)+'. Son comparaciones hipotéticas; no cambian el presupuesto ni autorizan desembolsos.</p>'+
            _tabla(['Escenario','Tope solicitado','Tope aplicado','Estado solver','Backend',
                    'Prioridades','Utilidad objetivo','Resultado neto','Desembolsos',
                    'Caja mínima','Caja final','Órdenes','Deuda terminal'],filas)+
            '<p>'+_txt(escenarios.get('nota'))+'</p>')
    faltantes=p['cedulas'].get('CED_FALTANTES',[])
    acciones=[]
    if not p['balance_disponible']:acciones.append(('Contabilidad','Incorporar saldos de apertura y movimientos conciliados','Antes de evaluar ROE','Impacto no cuantificado'))
    if any(f[-1]<0 for f in brechas):acciones.append(('Tesorería','Evaluar calendario de cobros/pagos y financiación firme','Antes de aprobar','Brecha de caja mínima: '+_txt(min(f[-1] for f in brechas))))
    if faltantes:acciones.append(('Costos y operaciones','Completar los datos faltantes publicados','Antes de aprobar ejecución','No cuantificar sin nueva corrida'))
    if p['desactualizada']:acciones.append(('Gerente','Conciliar cambios y generar una nueva versión','Antes de ejecutar','No usar resultados obsoletos'))
    if not acciones:acciones.append(('Gerente','Contrastar alternativas bajo los mismos límites y revisar riesgo','Antes de aprobar cambios','No inferir ahorro sin comparación'))
    bloque('Conclusiones y plan de actuación',_tabla(['Responsable sugerido','Acción','Momento','Impacto'],acciones)+'<p>'+_txt(p['nota'])+'</p>')
    if faltantes:bloque('Datos faltantes',_tabla(['Concepto','Origen'],faltantes))
    if not presentacion:
        for k,filas in p['cedulas'].items():
            if k not in ('CED_ER','CED_CAJA','CED_BALANCE','CED_DUPONT','CED_CAP_TRABAJO','CED_DISCONTINUADAS','CED_FALTANTES'):bloque(k,_tabla(cab,filas))
    css='body{font:16px/1.5 system-ui,sans-serif;background:#f4f6fa;color:#16283c;margin:0}main{max-width:1200px;margin:auto;padding:24px}section{background:white;padding:24px;margin:0 0 18px;border-radius:8px}h2{margin-top:0;color:#173f5b}.estado{font-weight:bold}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:14px}td,th{text-align:left;padding:8px;border-bottom:1px solid #dbe3ea}th{background:#edf3f6}p{overflow-wrap:anywhere}@media print{body{background:white}section{break-inside:avoid}}'
    if presentacion:css+='section{min-height:65vh}@media print{section{break-after:page}}'
    return ('<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+titulo+'</title><style>'+css+'</style><main>'+''.join(sec)+'</main></html>').encode('utf-8')

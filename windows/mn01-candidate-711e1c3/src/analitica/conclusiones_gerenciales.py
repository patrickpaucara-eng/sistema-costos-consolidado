"""Lectura gerencial de resultados publicados. No recalcula los motores."""
from .valor_economico import distinguir_ahorros, puente_consumos
from reyna_local.comparar_laboratorio import comparar as comparar_costos


def comparar(base, caso):
    """Contrafactual sintético; diferencia observada no es evidencia causal empresarial."""
    def delta(x,y): return round(x-y,2) if x is not None and y is not None else None
    def fin(d): return (d.get('caja_plan') or [None])[-1]
    def suma(xs,k): return round(sum(x[k] for x in xs),2) if xs and all(k in x for x in xs) else None
    def soles(x): return 'no acreditado' if x is None else f'S/ {x:,.2f}'
    materiales=caso.get('variaciones_material') or []
    # El laboratorio usa los códigos CMP_ de su ensambladora. Separar transferencias internas evita doble conteo multinivel.
    externos=[x for x in materiales if not str(x.get('material','')).startswith('CMP_')]
    transferidos=[x for x in materiales if str(x.get('material','')).startswith('CMP_')]
    precio=suma(externos,'var_precio')
    cantidad=suma(externos,'var_cantidad')
    conciliacion_material={'externos':{'precio':precio,'cantidad':cantidad,'total':suma(externos,'var_total')},
        'componentes_internos':{'precio':suma(transferidos,'var_precio'),'cantidad':suma(transferidos,'var_cantidad'),'total':suma(transferidos,'var_total')},
        'nota':'No sumar ambos niveles como costo total de empresa; las transferencias pueden incorporar efectos anteriores.'}
    inef=suma(caso.get('estandar_motor',{}).get('identidad'),'ineficiencia')
    base_activ={x['codigo']:x['costo'] for x in base['actividades_motor']}
    actual_activ={x['codigo']:x['costo'] for x in caso['actividades_motor']}
    abc=round(sum(base_activ.values())-sum(actual_activ.values()),2) if base_activ and actual_activ else None
    u=delta(caso.get('utilidad_plan'),base.get('utilidad_plan'))
    c=delta(fin(caso),fin(base))
    dm=delta(caso['kpi'].get('margen_operativo'),base['kpi'].get('margen_operativo'))
    niveles=caso.get('niveles_plan')
    nb=base.get('niveles_plan')
    comparable=bool(niveles and nb and niveles[:2]==nb[:2] and caso.get('estado_mn02')==base.get('estado_mn02')=='Optimal')
    minc=min(caso['caja_plan']) if caso.get('caja_plan') else None
    umbral=(caso.get('parametros') or {}).get('caja_min')
    holgura=delta(minc,umbral)
    cambios=caso.get('parametros',{})
    hallazgos=caso.get('hallazgos_motor',[])
    hechos=[f"Margen operativo del período: {soles(caso['kpi']['margen_operativo'])}; cambio frente a referencia: {soles(dm)}."]
    if caso.get('estado_mn02')=='Optimal':
        hechos.append(f"El plan programa {len(caso.get('programacion') or {})} órdenes; utilidad objetivo {soles(caso.get('utilidad_plan'))}, caja final {soles(fin(caso))}, holgura mínima sobre piso {soles(holgura)}.")
        if not comparable: hechos.append('No se acredita comparabilidad de las primeras prioridades lexicográficas; no interpretar diferencia de utilidad como beneficio incremental.')
    else:
        hechos.append('El plan no está certificado como óptimo; no hay decisión aprobable.')
    if c is not None and c<0 and u is not None and abs(u)<.01 and comparable:
        hechos.append(f"Con igual utilidad objetivo, la caja final cae {soles(-c)}: el problema del ensayo es liquidez, no rentabilidad devengada.")
    recomendaciones=[]
    if precio is not None and precio>0:
        recomendaciones.append(dict(accion='Validar cotizaciones y costo puesto en almacén',responsable='Compras',
          evidencia=f'Efecto precio frente a referencia: {soles(precio)}',hipotesis='Una cotización alternativa podría reducir pagos; falta precio contratado y calendario.',
          criterio='Recalcular MN01 y PLAN; aceptar solo si mejora flujo incremental sin incumplir calidad, capacidad ni caja.'))
    if (cantidad is not None and cantidad>0) or (inef is not None and inef>0):
        recomendaciones.append(dict(accion='Contrastar consumo y tiempos por actividad',responsable='Producción',
          evidencia=f'Efecto cantidad: {soles(cantidad)}; ineficiencia estándar parcial: {soles(inef)}',
          hipotesis='Merma, fallas o cambios de mezcla son posibilidades, no causas acreditadas.',
          criterio='Verificar hechos, medir horas utilizables y distinguir pagos evitables de costos asignados.'))
    if c is not None and c<0:
        recomendaciones.append(dict(accion='Comparar condiciones de cobranza y financiación',responsable='Tesorería',
          evidencia=f'Cambio caja final: {soles(c)}; holgura mínima: {soles(holgura)}',
          hipotesis='Cobranza anticipada puede mejorar caja a cambio de descuento explícito.',
          criterio='Comparar planes con las mismas perturbaciones y evaluar utilidad, liquidez y costo financiero.'))
    if u is not None and u<0 and comparable:
        recomendaciones.append(dict(accion='Comparar planes alternativos antes de aprobar',responsable='Gerencia',
          evidencia=f'Cambio del objetivo: {soles(u)}',hipotesis='El cambio de entrada explica una diferencia contrafactual, no causalidad empírica.',
          criterio='Mantener prioridades lexicográficas y restricciones; evaluar VAN solo con flujos futuros explícitos.'))
    if not recomendaciones:
        recomendaciones.append(dict(accion='Conservar la referencia y verificar condiciones de ejecución',responsable='Gerencia',
          evidencia=hechos[-1],hipotesis='Los parámetros del laboratorio son supuestos.',
          criterio='No autorizar operación real sin fuentes y capacidades certificadas.'))
    valor = distinguir_ahorros(abc=abc,horas=None)
    valor['alcance_abc']='Diferencia de costos publicados de actividades, no ahorro total de empresa.'
    def usos(d):
        out={}
        for x in d.get('estandar_motor',{}).get('ordenes',[]):
            if x.get('criterio','').endswith('_H') and x.get('uso_total') is not None:
                key=(x['origen'],x['criterio'])
                if key in out and out[key]!=x['uso_total']:
                    return {}
                out[key]=x['uso_total']
        return out
    ub,uc=usos(base),usos(caso)
    valor['variacion_horas_por_actividad']=[{'actividad':k[0],'inductor':k[1],'uso_base':ub[k],'uso_ensayo':uc[k],
      'reduccion_uso_h':round(ub[k]-uc[k],4)} for k in sorted(ub.keys() & uc.keys())]
    valor['nota_capacidad']='Menor uso observado en ensayo no acredita horas evitables ni intercambiables entre actividades.'
    dif_costos=[]
    if base.get('resultado_comparable') and caso.get('resultado_comparable'):
        dif_costos=[{k:float(v) if k in ('original','copia','diferencia') else v for k,v in x.items()}
                    for x in comparar_costos(base['resultado_comparable'],caso['resultado_comparable']) if x['diferencia']]

    puente=None
    if base.get('resultado_comparable') and caso.get('resultado_comparable'):
        puente=puente_consumos(base['resultado_comparable']|{'variaciones':base.get('variaciones_material',[])},
                               caso['resultado_comparable']|{'variaciones':caso.get('variaciones_material',[])})
        puente['resumen']={k:sum(f[k] for f in puente['filas'] if not f['transferencia']) for k in ('volumen','mezcla','eficiencia','precio')}
        puente['nota_precisión']='Comparación contra SEM-00 al precio y cantidad publicados; el acta histórica V3 concilia al céntimo con el kardex.'
    cartera=caso.get('cartera')
    financiacion=None
    if cartera and cambios.get('caja_inicial') is not None and umbral is not None:
        libre=max(0,cambios['caja_inicial']-umbral)
        inversion=cartera['mejor']['inversion']
        financiacion={'caja_libre_inicial':libre,'inversion':inversion,'brecha_si_pago_inicial':max(0,inversion-libre),
            'nota':'Presupuesto no equivale a caja. El proyecto no se incorporó al flujo PRES: se requiere fecha de pago y financiación explícita.'}
    return dict(descriptivo={'ventas':caso['kpi']['ventas'],'margen':caso['kpi']['margen_operativo'],
        'delta_margen':dm,'caja_final_plan':fin(caso),'caja_minima_plan':minc,'holgura_caja':holgura,'delta_caja_plan':c,
        'utilidad_plan':caso.get('utilidad_plan'),'delta_utilidad_plan':u if comparable else None,
        'prioridades_comparables':comparable,'ordenes_programadas':len(caso.get('programacion') or {})},
        hechos=hechos,diagnostico={'precio_material':precio,'cantidad_material':cantidad,'ineficiencia_estandar_parcial':inef,
            'mezcla':'No estimable sin grupo sustituible y estándar acreditado; no se agrega a cantidad.',
            'causalidad':'Cambios de entradas declarados; no prueba causal de empresa real.',
            'hallazgos_motor':hallazgos,'puente_consumos_contrafactual':puente,'conciliacion_material_por_nivel':conciliacion_material,'diferencias_por_orden':dif_costos},
        predictivo=caso['prediccion_motor'],
        prescriptivo=[f"{x['responsable']}: {x['accion']}. {x['evidencia']}. {x['criterio']}" for x in recomendaciones],
        recomendaciones=recomendaciones,valor=valor,decidir_motor=caso.get('decidir_motor'),estrategico_motor=caso.get('estrategico_motor'),
        finanzas_valor_motor=caso.get('finanzas_valor_motor'),cartera=cartera,financiacion_proyectos=financiacion,proyectos=caso.get('proyectos'),
        riesgo='Escenarios hipotéticos; sin probabilidad calibrada nueva.',autorizacion='ENSAYO: nunca habilita instrucciones de operación real.')

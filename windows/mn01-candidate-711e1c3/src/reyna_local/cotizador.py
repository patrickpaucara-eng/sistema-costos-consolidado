"""Cotización TDABC basada solo en resultados y medidas del periodo cerrado."""
from datetime import date
import math


def _fecha_orden(fecha):
    if isinstance(fecha, date):
        texto = fecha.isoformat()
    else:
        texto = str(fecha or "").strip()
    if texto.isdigit() and len(texto) == 8:
        return f"{texto[:4]}-{texto[4:6]}-{texto[6:8]}"
    if texto.isdigit() and len(texto) == 6:
        return f"{texto[:4]}-{texto[4:6]}"
    return texto


def _periodo_fecha(fecha):
    """Normaliza una fecha de kardex a AAAA-MM; None si la procedencia no se conoce."""
    texto = _fecha_orden(fecha)
    if len(texto) == 7 and texto[:4].isdigit() and texto[4] == "-" and texto[5:7].isdigit():
        periodo = texto
    elif (len(texto) >= 10 and texto[:4].isdigit() and texto[4] == "-"
          and texto[5:7].isdigit() and texto[7] == "-"):
        try:
            date.fromisoformat(texto[:10])
        except ValueError:
            return None
        periodo = texto[:7]
    else:
        return None
    mes = int(periodo[5:7])
    return periodo if 1 <= mes <= 12 else None


def _number(value, label):
    if isinstance(value, bool): raise ValueError(f'{label} debe ser numérico')
    try: result = float(value)
    except (ValueError, TypeError): raise ValueError(f'{label} debe ser numérico') from None
    if not math.isfinite(result) or result < 0: raise ValueError(f'{label} debe ser finito y no negativo')
    return result


def cotizar(resultado, medidas, actividades, materiales, precio_mercado, margen_objetivo, producto=None, carpeta_aprendizaje=None, empresa_aprendizaje=None, recurrente=False, *, tramos=None):
    if producto is not None and (not isinstance(producto,str) or not producto.strip()): raise ValueError('Producto inválido')
    if not isinstance(actividades,dict) or not isinstance(materiales,dict): raise ValueError('Las actividades y materiales deben ser mapas de cantidades')
    price = _number(precio_mercado,'Precio de mercado'); margin = _number(margen_objetivo,'Margen objetivo')
    if margin > 1: raise ValueError('El margen objetivo debe estar entre 0 y 1')
    if resultado.get('sintesis') != 'REAL': raise ValueError('La cotización requiere el resultado REAL')
    period = resultado['periodo_actual']; emp = resultado['empresa']['codigo']
    available = {str(a['codigo']):a for a in resultado.get('actividades',[])}
    if len(available) != len(resultado.get('actividades', [])): raise ValueError('Actividades duplicadas en el resultado')
    rules = (resultado.get('modelo') or {}).get('reglas',[])
    lines, warnings = [], []
    for code, qty0 in actividades.items():
        qty = _number(qty0, f'Cantidad de {code}')
        if code not in available: raise ValueError(f'Actividad inexistente: {code}')
        matches = [r for r in rules if r.get('etapa') == 'P4C' and str(r.get('origen')) == code]
        if len(matches) != 1 or not matches[0].get('inductor'): raise ValueError(f'La actividad {code} no tiene un inductor único')
        criterion = matches[0]['inductor']
        rows = [m for m in medidas if str(m.get('MED_PER')) == period and m.get('MED_EMP') in (None,'',emp) and m.get('MED_CRIT') == criterion]
        capacity = [m for m in rows if m.get('MED_NIVEL') == 'CAP' and str(m.get('MED_DEST')) == code]
        if len(capacity) > 1: raise ValueError(f'Capacidad práctica ambigua para {code}')
        if capacity: base = _number(capacity[0].get('MED_CAN'),f'Capacidad de {code}'); basis='capacidad práctica'
        else:
            base = sum(_number(m.get('MED_CAN'),f'Medida de {code}') for m in rows if m.get('MED_NIVEL') == 'OBJ')
            basis='uso'; warnings.append(f'{code}: sin capacidad práctica: tasa sobre uso')
        if base <= 0: raise ValueError(f'No hay capacidad o uso positivo para {code}')
        rate = _number(available[code].get('costo'),f'Costo de {code}') / base
        unidad = next((str(i.get('unidad') or '') for i in (resultado.get('modelo') or {}).get('inductores', []) if i.get('codigo') == criterion), '')
        if '%' in unidad: warnings.append(f'{code}: su inductor ({criterion}) es un porcentaje, no una cantidad física: la cotización por esta actividad no es confiable (registra la cantidad real del inductor).')
        lines.append({'tipo':'actividad','codigo':code,'cantidad':qty,'unidad':unidad,'tasa':rate,'importe':round(rate*qty,2),'base':basis,'inductor':criterion, 'costo_origen':available[code]['costo'], 'base_cantidad':base, 'periodo_base':period, 'formula':'costo_origen / base_cantidad × cantidad'})
    kdx = resultado.get('kardex') or []
    for code, qty0 in materiales.items():
        qty = _number(qty0, f'Cantidad de {code}')
        candidates = [(i, row, _periodo_fecha(row.get('fecha')), _fecha_orden(row.get('fecha')))
                      for i, row in enumerate(kdx)
                      if str(row.get('material')) == code and row.get('costo_unitario') is not None
                      and row.get('movimiento') != 'AJUSTE DE VALOR']
        candidates = [(i, row, fecha, orden) for i, row, fecha, orden in candidates
                      if fecha is not None and fecha <= period]
        if not candidates:
            raise ValueError(f'Material sin costo unitario fechado hasta {period}: {code}')
        latest = max(candidates, key=lambda x:(x[2], x[3], x[0]))[1]
        rate = _number(latest['costo_unitario'],f'Costo unitario de {code}')
        unidad = next((str(r.get('unidad') or '') for r in (resultado.get('modelo') or {}).get('recursos', [])
                       if r.get('codigo') == code), '') or str(latest.get('unidad') or '')
        line = {'tipo':'material','codigo':code,'cantidad':qty,'unidad':unidad,'tasa':rate,'importe':round(rate*qty,2), 'fecha_fuente':latest.get('fecha'), 'periodo_base':period, 'formula':'costo unitario de kardex × cantidad'}
        if producto:
            from .aprendizaje import estandar_vigente, mes_siguiente
            standard = estandar_vigente(empresa_aprendizaje or emp, producto, code, mes_siguiente(period), carpeta_aprendizaje)
            if standard is not None:
                line['estandar_aprendido'] = {'consumo':standard[0], 'merma':standard[1]}
                warnings.append(f'{code}: existe un estándar aprendido vigente para {producto}; la cantidad solicitada se conserva.')
        lines.append(line)
    # Tablas opcionales leídas por el consumidor desde el libro sellado.
    # El escalón se aplica sobre la cantidad TOTAL de esta cotización por código,
    # no sobre cada tramo ni multiplicando la última tasa por toda la cantidad.
    lineal = round(sum(x['importe'] for x in lines), 2)
    aplicados = []
    if tramos:
        from .tramos_cantidad import calcular_costo_recurso, validar_tramos
        if set(actividades) & set(materiales):
            raise ValueError('Código ambiguo de actividad/material para tramos.')
        if set(tramos) - {x['codigo'] for x in lines}:
            raise ValueError('Tabla de tramos fuera del alcance de la cotización.')
        for x in lines:
            tabla = tramos.get(x['codigo'])
            if not tabla:
                continue
            importe = round(calcular_costo_recurso(x['cantidad'], x['tasa'], tabla), 2)
            x.update(tasa_abc_referencia=x['tasa'], importe_abc_referencia=x['importe'],
                     importe=importe, tasa=importe/x['cantidad'] if x['cantidad'] else x['tasa'],
                     tramos=validar_tramos(tabla), formula='Suma de cantidad marginal × tasa de cada tramo',
                     fuente_tramos='COSTO_TRAMO')
            aplicados.append(x['codigo'])
        warnings.append('COSTO_TRAMO: escenario tarifario; no modifica el resultado ABC REAL.')
    total = round(sum(x['importe'] for x in lines),2); target = round(price*(1-margin),2)
    salida = {'periodo_base':period,'lineas':lines,'costo_pedido':total,'precio_mercado':price,'margen_objetivo':margin,
            'costo_objetivo':target,'brecha':round(total-target,2),'avisos':warnings}
    if aplicados:
        salida.update(tramos_aplicados=aplicados, costo_abc_lineal_referencia=lineal)
    if 'planeamiento' in resultado:
        from .capacidad import escenario, piso_lineas
        salida['capacidad'] = escenario(resultado, actividades, piso_lineas(resultado, lines, producto), total, recurrente)
    return salida


def cotizar_intervalos_parejos(cantidades, tasas_por_intervalo, meses, intervalo):
    """Prototipo explícito: intervalos uniformes y tasas ya suministradas.

    No registra ni acepta órdenes. Las tasas deben venir de una fuente validada.
    """
    from decimal import Decimal
    from .intervalos_proyectados import importe_intervalos
    if isinstance(meses, bool) or isinstance(intervalo, bool) or not isinstance(meses, int) or not isinstance(intervalo, int) or meses <= 0 or intervalo <= 0 or meses % intervalo:
        raise ValueError('Los meses deben formar intervalos completos.')
    if not isinstance(cantidades, dict) or not cantidades or len(tasas_por_intervalo) != meses // intervalo:
        raise ValueError('Faltan cantidades o tasas por intervalo.')
    partes = len(tasas_por_intervalo)
    filas = []
    for tasas in tasas_por_intervalo:
        if set(tasas) != set(cantidades):
            raise ValueError('Cada intervalo requiere una tasa por recurso.')
        filas.append([{'cantidad': Decimal(str(_number(cantidad, codigo))) / partes,
                       'tasa': _number(tasas[codigo], codigo)} for codigo, cantidad in cantidades.items()])
    importes, total = importe_intervalos(filas)
    return {'intervalos': importes, 'total': total}


def costo_por_intervalos(cantidades, tasa_mes, meses, intervalo, curva='pareja'):
    """Costo proyectado de la OT (decisión 25-nov): las cantidades totales se reparten entre intervalos según la curva
    (pareja / inicio / final / s) y cada intervalo se valora con la tasa proyectada de su MES MEDIO.
    tasa_mes(codigo, mes) → tasa del mes (1 = primer mes de ejecución)."""
    if isinstance(meses, bool) or isinstance(intervalo, bool) or not isinstance(meses, int) or not isinstance(intervalo, int) or meses <= 0 or intervalo <= 0:
        raise ValueError('Duración e intervalo deben ser enteros positivos.')
    if curva not in ('pareja', 'inicio', 'final', 's'): raise ValueError('Curva inválida.')
    tramos = [(i + 1, min(i + intervalo, meses)) for i in range(0, meses, intervalo)]; k = len(tramos)
    if curva == 's':
        # Perfil base de seis intervalos: 1-2-3-3-2-1. Para otro número de
        # intervalos se interpola linealmente entre esos seis puntos y luego se normaliza.
        perfil = (1, 2, 3, 3, 2, 1)
        if k == 1:
            pesos_curva = [3.0]
        else:
            posiciones = [i * (len(perfil) - 1) / (k - 1) for i in range(k)]
            pesos_curva = []
            for posicion in posiciones:
                abajo = int(posicion); arriba = min(abajo + 1, len(perfil) - 1)
                fraccion = posicion - abajo
                pesos_curva.append(perfil[abajo] * (1 - fraccion) + perfil[arriba] * fraccion)
    else:
        pesos_curva = [{'pareja': 1, 'inicio': k - i, 'final': i + 1}[curva] for i in range(k)]
    pesos = [(b - a + 1) * pesos_curva[i] for i, (a, b) in enumerate(tramos)]
    total_p = sum(pesos); filas = []
    for (a, b), w in zip(tramos, pesos):
        medio = a + (b - a) // 2; parte = w / total_p
        tasas = {c: _number(tasa_mes(c, medio), f'Tasa proyectada {c}') for c in cantidades}
        det = {c: _number(q, c) * parte * tasas[c] for c, q in cantidades.items()}
        traza = [dict(codigo=c, cantidad_total=_number(q,c), proporcion=parte, cantidad_intervalo=_number(q,c)*parte, tasa=tasas[c], importe_sin_redondear=det[c]) for c,q in cantidades.items()]
        filas.append({'desde_mes': a, 'hasta_mes': b, 'mes_medio': medio, 'proporcion': round(parte, 6),
                      'costo': round(sum(det.values()), 2), 'traza':traza, 'detalle': {c: round(v, 2) for c, v in det.items()}})
    return {'intervalos': filas, 'total': round(sum(f['costo'] for f in filas), 2)}


def cotizar_proyectado(libro, emp, resultado, medidas, actividades, materiales, precio_mercado, margen_objetivo,
                       meses, intervalo=3, curva='pareja', contrato='CERRADO', familia=None, unidades=None,
                       periodo_objetivo=None, *, riesgo_ot_servidor=None):
    """Cotizador por intervalos + familias (bloques B y G). Las tasas de cada mes salen del costo PROYECTADO por el mismo
    motor (bloque A): actividad = tasa base × (costo proyectado de la actividad / costo base); material = costo unitario × factor de precio.
    familia: {inductor: receta} (familias.receta); con unidades, explota la receta y da el rango al 95 %."""
    from .proyeccion import proyectar_granular
    rango_fam = None
    if familia:
        from .familias import explotar
        if not unidades: raise ValueError('Indica cuántas unidades del componente')
        ex = explotar(familia, _number(unidades, 'Unidades'))
        actividades = {k: v['cantidad'] for k, v in ex.items() if k in {str(a['codigo']) for a in resultado.get('actividades', [])}}
        materiales = {**(materiales or {}), **{k: v['cantidad'] for k, v in ex.items() if k not in actividades}}
        rango_fam = ex
    if set(actividades) & set(materiales or {}):
        raise ValueError('Código ambiguo entre actividad y material en proyección')
    base = cotizar(resultado, medidas, actividades, materiales or {}, precio_mercado, margen_objetivo)
    indice_objetivo = None
    periodo_base = str(resultado.get('periodo_actual') or '')
    if periodo_objetivo is None:
        pronostico = proyectar_granular(libro, emp, meses=meses, hasta=periodo_base)
        if str(pronostico.get('base')) != periodo_base:
            raise ValueError('La base del proyector no coincide con el período del resultado REAL.')
        proy = pronostico['meses']
    else:
        import re
        if meses != 1:
            raise ValueError('Un período calendario objetivo cotiza un mes; usa meses=1 o separa el horizonte.')
        objetivo = str(periodo_objetivo)
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', objetivo):
            raise ValueError('El período objetivo debe tener formato AAAA-MM.')
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', periodo_base):
            raise ValueError('El resultado REAL no tiene un período base calendario válido.')
        anio_b, mes_b = (int(x) for x in periodo_base.split('-'))
        anio_t, mes_t = (int(x) for x in objetivo.split('-'))
        indice_objetivo = (anio_t - anio_b) * 12 + mes_t - mes_b
        if not 1 <= indice_objetivo <= 24:
            raise ValueError('El período objetivo debe estar entre 1 y 24 meses después de la base REAL.')
        pronostico = proyectar_granular(libro, emp, meses=indice_objetivo, hasta=periodo_base)
        if str(pronostico.get('base')) != periodo_base:
            raise ValueError('La base del proyector no coincide con el período del resultado REAL.')
        meses_calendario = pronostico.get('meses') or []
        if (len(meses_calendario) < indice_objetivo
                or str(meses_calendario[indice_objetivo - 1].get('periodo')) != objetivo):
            raise ValueError(f'La proyección no produjo el período calendario solicitado: {objetivo}.')
        proy = [meses_calendario[indice_objetivo - 1]]
    costo_base = {str(a['codigo']): float(a.get('costo') or 0) for a in resultado.get('actividades', [])}
    tasa0 = {l['codigo']: (l['tipo'], l['tasa']) for l in base['lineas']}
    fuentes_tasa = {}
    def tasa_mes(c, m):
        mes = proy[min(m, len(proy)) - 1]; tipo, t = tasa0[c]
        if tipo == 'actividad':
            act = {x['actividad']: x['monto'] for x in mes['desglose']['actividades']}
            # La interfaz actual no aporta denominador proyectado. Preservar el
            # escenario legado, pero no presentarlo como tasa unitaria acreditada.
            fuentes_tasa[(c,m)] = dict(estado='SUPUESTO_BASE_CONSTANTE' if c in act and costo_base.get(c) else 'NO_ESTIMABLE',
                periodo=mes.get('periodo'), denominador_proyectado=None,
                motivo='Sin base física proyectada compatible; importe legado es escenario')
            return t * (act.get(c, costo_base.get(c, 0)) / costo_base[c]) if costo_base.get(c) else t
        factores = mes['factores'].get('pre', {})
        fuentes_tasa[(c,m)] = dict(estado='FACTOR_DECLARADO_EN_PROYECCION' if c in factores else 'NO_ESTIMABLE',
            periodo=mes.get('periodo'), factor=factores.get(c),
            motivo='Factor de precio del proyector' if c in factores else 'Factor ausente; valor legado constante solo referencial')
        return t * float(factores.get(c, 1.0))
    cant = {**actividades, **(materiales or {})}
    r = costo_por_intervalos(cant, tasa_mes, meses, intervalo, curva)
    for fila in r['intervalos']:
        for traza in fila['traza']:
            traza['procedencia_tasa'] = fuentes_tasa[(traza['codigo'], fila['mes_medio'])]
    if indice_objetivo is not None:
        for fila in r['intervalos']:
            mes_calendario = proy[fila['mes_medio'] - 1]['periodo']
            fila.update(desde_periodo=mes_calendario, periodo_medio=mes_calendario,
                        hasta_periodo=mes_calendario)
    lo = hi = None
    if rango_fam:
        lo = costo_por_intervalos({k: v['minimo'] for k, v in rango_fam.items()}, tasa_mes, meses, intervalo, curva)['total']
        hi = costo_por_intervalos({k: v['maximo'] for k, v in rango_fam.items()}, tasa_mes, meses, intervalo, curva)['total']
    objetivo = base['costo_objetivo']
    salida = {**r, 'costo_base_mes_actual': base['costo_pedido'], 'costo_objetivo': objetivo, 'brecha': round(r['total'] - objetivo, 2),
            'rango_95': None,
            'escenario_sensibilidad': ({'estado': 'ESCENARIO_SENSIBILIDAD', 'costo_bajo': lo, 'costo_alto': hi,
                                        'metodo': 'Extremos mínimo y máximo de la receta declarada.',
                                        'interpretacion': 'Escenario de sensibilidad; no son percentiles del costo completo de la OT.'}
                                       if lo is not None else None),
            'intervalo_costo_ot': {'estado': 'NO_ESTIMABLE',
                                   'motivo': 'La receta proyectada no proporciona percentiles validados del costo completo de la OT.'},
            'contrato': contrato,
            'recomendacion': ('Precio cerrado: revisar el costo esperado y los extremos del escenario de sensibilidad; no hay intervalo calibrado para autorizar precio firme.' if contrato == 'CERRADO'
                              else 'Con reajuste: el escenario es sensibilidad de receta, no intervalo calibrado del costo completo.'),
            'lineas_base':base['lineas'], 'periodo_base':base['periodo_base'], 'avisos': base['avisos'], 'intervalo_meses': intervalo, 'curva': curva}
    if indice_objetivo is not None:
        salida.update(periodo_objetivo=str(periodo_objetivo), indice_periodo_objetivo=indice_objetivo)
    if riesgo_ot_servidor is not None:
        from .riesgo import aplicar_riesgo_ot_local
        return aplicar_riesgo_ot_local(salida, libro, emp, resultado, meses, periodo_objetivo,
                                      riesgo_ot_servidor)
    return salida

"""Comparación trimestral de lectura: presupuesto original, real declarado y revisión.
No aprueba, no contabiliza hechos, no modifica versiones. La publicación de real
requiere trazabilidad del anfitrión; las cifras aquí no se certifican como contables.
"""
from datetime import date
from math import isfinite, isclose
from .horizonte import meses_completos

CAMPOS=('ventas','ingresos_externos','costos_y_gastos','depreciacion',
        'interes_devengado','ir_devengado','caja_final')


def _version(snapshot, ident):
    from .coordinador import _huella
    vs=[*snapshot.get('versiones',[]),snapshot.get('vigente'),snapshot.get('borrador')]
    vs=[v for v in vs if v and v.get('id')==ident]
    if len(vs)!=1 or vs[0]['estado'] not in ('vigente','sustituida','borrador'):
        raise ValueError('Versión no disponible para comparación')
    v=vs[0]
    cs=[c for c in snapshot['corridas'] if c['id']==v['corrida']]
    if len(cs)!=1:raise ValueError('Corrida no identificable')
    c=cs[0];d,r=c['modelo_resuelto'],c['resultado']
    if c['estado']!='Optimal' or r['estado']!='Optimal' or _huella(d)!=c['huella_modelo'] or _huella(r)!=v['huella_resultado']:
        raise ValueError('Versión sin huellas conciliadas')
    ms=meses_completos(d,len(r['flujos']))
    return v,d,dict(zip(ms,r['flujos']))


def _valores(f):
    if any(type(f[k]) not in (int,float) or not isfinite(f[k]) for k in CAMPOS):
        raise ValueError('Importe no numérico o faltante')
    return {**{k:f[k] for k in CAMPOS},'Utilidad neta':f['ventas']+f['ingresos_externos']-sum(f[k] for k in CAMPOS[2:6])}


def _indices_ejercicio(ms, corte, *, completo=False):
    """Ubica el YTD dentro del horizonte explícito, aunque el corte no sea el primer año."""
    fecha=date.fromisoformat(corte+'-01')
    if fecha.isoformat()[:7]!=corte:
        raise ValueError('Corte mensual inválido')
    try:
        indice_corte=ms.index(corte)
    except ValueError:
        raise ValueError('El corte no pertenece al horizonte del presupuesto') from None
    ejercicio=[m for m in ms if m.startswith(f'{fecha.year:04d}-')]
    if not ejercicio:
        raise ValueError('El presupuesto no cubre el ejercicio del corte')
    inicio=ms.index(ejercicio[0])
    if completo and ejercicio!=[f'{fecha.year:04d}-{m:02d}' for m in range(1,13)]:
        raise ValueError('El presupuesto original debe cubrir el ejercicio completo de enero a diciembre')
    return inicio,indice_corte,ejercicio


def _comparacion_elementos(snapshot, version, modelo, meses, publicado):
    """Coteja MD/MOD/CIF por producto usando cierres REAL y cédulas existentes.

    Las cédulas presupuestadas de elementos se distribuyen con la proporción
    REAL A declarada en C39. No se recostea ni se convierte en clasificación
    contable de gastos. La ausencia de cualquiera de las dos fuentes queda visible.
    """
    controles = publicado.get('control_cierre_a') or []
    if not controles:
        return dict(estado='NO DISPONIBLE', filas=[], faltantes=[
            'Falta cierre aprobado de Costos con detalle REAL por producto y elemento',
            'Falta clasificación contable conciliada de gastos por función y naturaleza'],
            nota='El cotejo agregado permanece disponible; sin cierre con detalle no se informa cero.')

    corrida_id = version.get('corrida')
    corridas = [c for c in snapshot.get('corridas', []) if c.get('id') == corrida_id]
    if len(corridas) != 1:
        return dict(estado='NO DISPONIBLE', filas=[], faltantes=[
            'No se identificó una única corrida para generar las cédulas presupuestadas'],
            nota='No se generó una comparación granular sin una corrida identificable.')

    from .cedulas import cedulas_optimo
    cedulas = cedulas_optimo(modelo, corridas[0]['resultado'])
    meses = list(meses)
    presupuesto = {m: {} for m in meses}
    presupuesto_naturaleza = {m: {} for m in meses}
    presupuesto_funcion_naturaleza = {m: {} for m in meses}
    presupuestos_sin_clasificar = set()
    hojas = {'CED_CONSUMO_MP': 'md', 'CED_MOD': 'mod', 'CED_CIF': 'cif'}
    for hoja, elemento in hojas.items():
        for fila in cedulas.get(hoja, []):
            if not isinstance(fila, (list, tuple)) or len(fila) < 2 or not isinstance(fila[0], str):
                continue
            sufijo = f' · {elemento.upper()} proyectado (proporción REAL A)'
            if not fila[0].endswith(sufijo):
                continue
            producto = fila[0][:-len(sufijo)]
            if not producto:
                continue
            for i, mes in enumerate(meses):
                valor = fila[2+i] if len(fila) > 2+i else None
                if type(valor) in (int, float) and isfinite(valor):
                    presupuesto[mes][(producto, elemento)] = float(valor)

    # El presupuesto sí declara función/naturaleza en sus movimientos. El cierre
    # REAL vigente solo declara naturaleza; se comparará esa dimensión común y
    # se mantendrá visible la falta de función real, sin asignarla por inferencia.
    for fila in cedulas.get('CED_NATURALEZA', []):
        if not isinstance(fila, (list, tuple)) or len(fila) < 3 or fila[1] != 'UM':
            continue
        etiqueta = fila[0]
        if not isinstance(etiqueta, str) or ' / ' not in etiqueta:
            continue
        funcion, naturaleza = etiqueta.split(' / ', 1)
        if funcion == 'SIN FUNCION' or naturaleza == 'NO_CLASIFICADA':
            presupuestos_sin_clasificar.add(etiqueta)
            continue
        for i, mes in enumerate(meses):
            valor = fila[2+i] if len(fila) > 2+i else None
            if type(valor) in (int, float) and isfinite(valor):
                por_naturaleza = presupuesto_naturaleza[mes]
                por_naturaleza[naturaleza] = por_naturaleza.get(naturaleza, 0.0) + float(valor)
                clave = funcion, naturaleza
                por_funcion = presupuesto_funcion_naturaleza[mes]
                por_funcion[clave] = por_funcion.get(clave, 0.0) + float(valor)

    controles_mes = {x.get('mes'): x for x in controles if isinstance(x, dict) and x.get('mes')}
    filas = []
    faltantes = []
    for mes, control in sorted(controles_mes.items()):
        if mes not in presupuesto:
            continue
        real = {}
        if control.get('estado') != 'COINCIDE PARCIAL':
            faltantes.append(f'{mes}: el cierre no coincide con los importes reales declarados ({control.get("estado", "SIN ESTADO")})')
        elif control.get('desglose_elementos_estado') in ('DISPONIBLE', 'PARCIAL'):
            for item in control.get('desglose_elementos_a') or []:
                if (not isinstance(item, dict) or not isinstance(item.get('producto'), str)
                        or item.get('elemento') not in hojas.values()
                        or type(item.get('importe')) not in (int, float)
                        or not isfinite(item['importe'])):
                    continue
                clave = item['producto'], item['elemento']
                real[clave] = real.get(clave, 0.0) + float(item['importe'])
            if control.get('desglose_elementos_estado') == 'PARCIAL':
                faltantes.extend(control.get('desglose_elementos_faltantes') or [
                    f'{mes}: detalle REAL por producto/elemento incompleto'])
        else:
            faltantes.append(f'{mes}: detalle REAL por producto/elemento {control.get("desglose_elementos_estado", "NO DISPONIBLE")}')

        claves = sorted(set(real) | set(presupuesto[mes]))
        if not claves:
            filas.append(dict(mes=mes, producto=None, elemento=None, presupuesto=None,
                real=None, variacion=None, variacion_pct=None, estado='FALTA DATO',
                fuente_real=control.get('desglose_elementos_fuente'),
                base_presupuesto='Cédula sin desglose REAL A'))
            faltantes.append(f'{mes}: no hay líneas MD/MOD/CIF cotejables')
        else:
            for producto, elemento in claves:
                p = presupuesto[mes].get((producto, elemento))
                a = real.get((producto, elemento))
                if a is None:
                    estado = 'FALTA DATO REAL'
                    delta = porcentaje = None
                    faltantes.append(f'{mes} {producto}/{elemento}: falta REAL')
                elif p is None:
                    estado = 'FALTA DATO PRESUPUESTO'
                    delta = porcentaje = None
                    faltantes.append(f'{mes} {producto}/{elemento}: falta cédula presupuestada')
                else:
                    delta = a - p
                    porcentaje = 100 * delta / abs(p) if p else None
                    estado = 'COMPARADO'
                filas.append(dict(mes=mes, producto=producto, elemento=elemento,
                    presupuesto=p, real=a, variacion=delta, variacion_pct=porcentaje,
                    base_cero=p == 0 if p is not None else None, estado=estado,
                    fuente_real=control.get('desglose_elementos_fuente'),
                    base_presupuesto='Cédula de presupuesto con proporción REAL A'))

        gastos = control.get('desglose_gastos_a') or []
        estado_gastos = control.get('desglose_gastos_estado', 'NO DISPONIBLE')
        if (control.get('estado') == 'COINCIDE PARCIAL'
                and estado_gastos in ('CONCILIADO_DECLARADO', 'PARCIAL') and gastos):
            real_naturaleza = {}
            real_funcion_naturaleza = {}
            filas_sin_funcion = 0
            for gasto in gastos:
                if not isinstance(gasto, dict):
                    continue
                naturaleza = gasto.get('naturaleza')
                funcion = gasto.get('funcion')
                importe = gasto.get('importe')
                if (not isinstance(naturaleza, str) or not naturaleza.strip()
                        or naturaleza == 'NO_CLASIFICADA'
                        or type(importe) not in (int, float) or not isfinite(importe)):
                    faltantes.append(f'{mes}: gasto real sin naturaleza publicada')
                    continue
                real_naturaleza[naturaleza] = real_naturaleza.get(naturaleza, 0.0) + float(importe)
                if isinstance(funcion, str) and funcion.strip() and funcion != 'NO_CLASIFICADA':
                    clave = funcion.strip(), naturaleza
                    real_funcion_naturaleza[clave] = real_funcion_naturaleza.get(clave, 0.0) + float(importe)
                else:
                    filas_sin_funcion += 1
            if real_naturaleza:
                if estado_gastos == 'PARCIAL':
                    faltantes.extend(f'{mes}: clasificación real pendiente {x}'
                        for x in control.get('desglose_gastos_faltantes', []))
                if presupuestos_sin_clasificar:
                    faltantes.append(f'{mes}: presupuesto con función/naturaleza pendiente: '
                        + ', '.join(sorted(presupuestos_sin_clasificar)))
                naturalezas = sorted(set(real_naturaleza) | set(presupuesto_naturaleza[mes]))
                for naturaleza in naturalezas:
                    real_gasto = real_naturaleza.get(naturaleza)
                    presupuesto_gasto = presupuesto_naturaleza[mes].get(naturaleza)
                    if real_gasto is None:
                        estado = 'FALTA DATO REAL'
                        delta = porcentaje = None
                        faltantes.append(f'{mes} GASTO/{naturaleza}: falta gasto REAL clasificado')
                    elif presupuesto_gasto is None:
                        estado = 'FALTA DATO PRESUPUESTO'
                        delta = porcentaje = None
                        faltantes.append(f'{mes} GASTO/{naturaleza}: falta cédula presupuestada clasificada')
                    else:
                        delta = real_gasto - presupuesto_gasto
                        porcentaje = 100 * delta / abs(presupuesto_gasto) if presupuesto_gasto else None
                        estado = 'COMPARADO'
                    filas.append(dict(mes=mes, producto='GASTOS',
                        elemento='Naturaleza: ' + naturaleza,
                        presupuesto=presupuesto_gasto, real=real_gasto,
                        variacion=delta, variacion_pct=porcentaje,
                        base_cero=presupuesto_gasto == 0 if presupuesto_gasto is not None else None,
                        estado=estado,
                        fuente_real=control.get('desglose_gastos_fuente'),
                        base_presupuesto='CED_NATURALEZA; funciones presupuestarias agregadas por naturaleza'))
                if filas_sin_funcion:
                    faltantes.append(f'{mes}: la función real no está publicada; {filas_sin_funcion} partida(s) REAL sin función declarada; cotejo disponible solo por naturaleza para esas filas')
                if real_funcion_naturaleza:
                    pares_funcion = sorted(set(real_funcion_naturaleza) | set(presupuesto_funcion_naturaleza[mes]))
                    for funcion, naturaleza in pares_funcion:
                        clave = funcion, naturaleza
                        real_gasto = real_funcion_naturaleza.get(clave)
                        presupuesto_gasto = presupuesto_funcion_naturaleza[mes].get(clave)
                        if real_gasto is None:
                            estado = 'FALTA DATO REAL'
                            delta = porcentaje = None
                            faltantes.append(f'{mes} GASTO/{funcion}/{naturaleza}: falta gasto REAL clasificado')
                        elif presupuesto_gasto is None:
                            estado = 'FALTA DATO PRESUPUESTO'
                            delta = porcentaje = None
                            faltantes.append(f'{mes} GASTO/{funcion}/{naturaleza}: falta cédula presupuestada clasificada')
                        else:
                            delta = real_gasto - presupuesto_gasto
                            porcentaje = 100 * delta / abs(presupuesto_gasto) if presupuesto_gasto else None
                            estado = 'COMPARADO'
                        filas.append(dict(mes=mes, producto='GASTOS',
                            elemento=f'Función y naturaleza: {funcion} / {naturaleza}',
                            presupuesto=presupuesto_gasto, real=real_gasto,
                            variacion=delta, variacion_pct=porcentaje,
                            base_cero=presupuesto_gasto == 0 if presupuesto_gasto is not None else None,
                            estado=estado,
                            fuente_real=control.get('desglose_gastos_fuente'),
                            base_presupuesto='CED_NATURALEZA; función y naturaleza declaradas'))
                elif not filas_sin_funcion:
                    faltantes.append(f'{mes}: la función real no está publicada; cotejo de gastos solo por naturaleza')
            else:
                faltantes.append(f'{mes}: gastos por función/naturaleza sin filas comparables')
        else:
            faltantes.append(f'{mes}: Gastos por función y naturaleza: falta detalle conciliado en ambas fuentes')

    if not any(f['estado'] == 'COMPARADO' for f in filas):
        estado = 'NO DISPONIBLE'
    elif faltantes:
        estado = 'PARCIAL'
    else:
        estado = 'COMPARADO COSTOS Y GASTOS'
    alcance = 'COSTOS_Y_GASTOS_FUNCION_NATURALEZA' if filas and not faltantes else 'PARCIAL'
    return dict(estado=estado, alcance=alcance, filas=filas, faltantes=sorted(set(faltantes)),
        nota=('MD/MOD/CIF por producto: real del cierre publicado y presupuesto de cédula; '
              'la cédula distribuye el costo con proporciones REAL A de C39. No recostea, '
              'no demuestra causa de variación ni sustituye contabilidad. En estructuras '
              'multinivel no se deben sumar niveles como si fueran componentes independientes. '
              'Los gastos se comparan por naturaleza y, cuando ambas fuentes publican la clasificación, '
              'por función y naturaleza; la ausencia de función nunca se infiere.'))


def _identidad(d):
    f=d.get('fuente_c39',{})
    a=f.get('empresa'),f.get('moneda')
    if not all(isinstance(x,str) and x.strip() for x in a):raise ValueError('Falta empresa o moneda')
    return a


def _comparar_apertura_fiscal(modelo_revision, publicado, corte):
    """Coteja saldos post-cierre declarados con la apertura de la revisión.

    No reconstruye asientos ni certifica el origen de los saldos. La evidencia
    de entrada debe venir en SALDOS_CIERRE; si no existe, el forecast agregado
    sigue visible pero la apertura fiscal queda NO DISPONIBLE.
    """
    from decimal import Decimal, InvalidOperation

    faltante = dict(estado='NO DISPONIBLE', corte=corte, cuentas=[],
                    motivo='Falta dato: saldos post-cierre por cuenta en SALDOS_CIERRE')
    contabilidad = modelo_revision.get('contabilidad_proyectada')
    cierre = publicado.get('saldos_contables_finales')
    if not contabilidad or cierre is None:
        return faltante
    catalogo = contabilidad.get('catalogo')
    apertura = contabilidad.get('apertura')
    if (not isinstance(catalogo, dict) or not catalogo or not isinstance(apertura, dict)
            or any(not isinstance(k, str) or not k.strip() or not isinstance(v, dict) for k, v in catalogo.items())):
        raise ValueError('Apertura fiscal de la revisión incompleta')
    cuentas_modelo = set(catalogo)
    if set(apertura) != cuentas_modelo:
        raise ValueError('Apertura fiscal de la revisión no cubre el catálogo completo')
    if not isinstance(cierre, dict) or not cierre:
        return faltante

    def saldo(valor, campo):
        if isinstance(valor, bool) or not isinstance(valor, (int, float, str, Decimal)):
            raise ValueError(f'Saldo contable inválido en {campo}')
        try:
            importe = Decimal(str(valor))
        except InvalidOperation as exc:
            raise ValueError(f'Saldo contable inválido en {campo}') from exc
        if not importe.is_finite():
            raise ValueError(f'Saldo contable no finito en {campo}')
        return importe

    if any(not isinstance(k, str) or not k.strip() for k in cierre):
        raise ValueError('Código de cuenta vacío en SALDOS_CIERRE')
    faltan = sorted(cuentas_modelo - set(cierre))
    sobran = sorted(set(cierre) - cuentas_modelo)
    if faltan or sobran:
        return dict(estado='NO CONCILIADA', corte=corte, cuentas=[], faltan=faltan,
                    sobran=sobran, motivo='El cierre fiscal no cubre exactamente el catálogo de la revisión')

    tolerancia = Decimal('0.01')
    cierres = {k: saldo(v, f'SALDOS_CIERRE.{k}') for k, v in cierre.items()}
    aperturas = {k: saldo(v, f'apertura.{k}') for k, v in apertura.items()}
    errores = []
    if abs(sum(cierres.values(), Decimal(0))) > tolerancia:
        errores.append('saldos de cierre descuadrados')
    if abs(sum(aperturas.values(), Decimal(0))) > tolerancia:
        errores.append('apertura de revisión descuadrada')
    for cuenta, dato in catalogo.items():
        if dato.get('tipo') in ('INGRESO', 'GASTO') and abs(cierres[cuenta]) > tolerancia:
            errores.append(f'{cuenta}: requiere saldo post-cierre en cero')

    diferencias = []
    filas = []
    for cuenta in sorted(cuentas_modelo):
        diferencia = cierres[cuenta] - aperturas[cuenta]
        conciliada = abs(diferencia) <= tolerancia
        filas.append(dict(cuenta=cuenta, saldo_cierre=float(cierres[cuenta]),
                          apertura_revision=float(aperturas[cuenta]),
                          diferencia=float(diferencia), estado='CONCILIA' if conciliada else 'DIFIERE'))
        if not conciliada:
            diferencias.append(cuenta)

    caja = {k for k, dato in catalogo.items() if dato.get('caja', False)}
    caja_cierre = caja_real = caja_revision = None
    if not caja or any(catalogo[k].get('tipo') != 'ACTIVO' for k in caja):
        errores.append('catálogo de caja inválido')
    else:
        caja_cierre = sum((cierres[k] for k in caja), Decimal(0))
        caja_apertura = sum((aperturas[k] for k in caja), Decimal(0))
        caja_real = saldo(next(x['caja_final'] for x in publicado['filas'] if x['mes'] == corte), 'caja_final')
        caja_revision = saldo(modelo_revision.get('caja_inicial'), 'caja_inicial')
        if any(abs(x - y) > tolerancia for x, y in ((caja_cierre, caja_real), (caja_cierre, caja_revision), (caja_apertura, caja_revision))):
            errores.append('caja por cuenta no concilia con el cierre real y la apertura de la revisión')

    ok = not errores and not diferencias
    return dict(estado='CONCILIADA' if ok else 'NO CONCILIADA', corte=corte,
                tolerancia=float(tolerancia), cuentas=filas,
                diferencias=diferencias, errores=errores,
                caja_cierre=float(caja_cierre) if caja_cierre is not None else None,
                caja_real=float(caja_real) if caja_real is not None else None,
                caja_revision=float(caja_revision) if caja_revision is not None else None,
                motivo='Saldos post-cierre cotejados cuenta por cuenta con la apertura de la revisión' if ok
                       else '; '.join(errores) if errores else 'Diferencias en: '+', '.join(diferencias),
                nota='El cotejo valida igualdad de saldos declarados; no acredita fuente, aprobación ni cierre contable externo.')


def comparar(snapshot, original, revision, publicado):
    """Corte de marzo/junio/septiembre; real YTD y revisión futura.
    `publicado` es un insumo declarado con procedencia, no un registro real creado.
    La revisión debe comenzar después del corte y conservar la caja de apertura.
    """
    v,d,base=_version(snapshot,original)
    w,e,futuro=_version(snapshot,revision)
    if v['estado'] not in ('vigente','sustituida') or original==revision:
        raise ValueError('El presupuesto base debe ser aprobado y distinto de la revisión')
    ident=_identidad(d)
    if _identidad(e)!=ident or (publicado['empresa'],publicado['moneda'])!=ident:
        raise ValueError('Empresa o moneda incompatibles')
    if not isinstance(publicado.get('fuente'),str) or not publicado['fuente'].strip() or type(publicado.get('solo_prueba')) is not bool:
        raise ValueError('Procedencia y condición de prueba obligatorias')
    corte=publicado['corte'];fecha=date.fromisoformat(corte+'-01')
    if fecha.month not in (3,6,9) or fecha.isoformat()[:7]!=corte:
        raise ValueError('Se requiere corte trimestral de marzo, junio o septiembre')
    ms=list(base)
    inicio_ejercicio,indice_corte,_=_indices_ejercicio(ms,corte,completo=True)
    meses_futuros=ms[indice_corte+1:]
    meses_revision=list(futuro)
    if meses_revision[:len(meses_futuros)]!=meses_futuros:
        raise ValueError('El original debe cubrir el año y la revisión todos los meses futuros del horizonte original')
    # Una revisión rodante puede añadir meses; no tienen presupuesto original
    # comparable. Se declaran aparte, sin extrapolar ni fabricar una base.
    fuera=meses_revision[len(meses_futuros):]
    reales=publicado['filas'];real={x['mes']:_valores(x) for x in reales}
    meses_reales=ms[inicio_ejercicio:indice_corte+1]
    if len(real)!=len(reales) or set(real)!=set(meses_reales):
        raise ValueError('Faltan meses reales cerrados o existen duplicados')
    if not isclose(real[corte]['caja_final'],e['caja_inicial'],rel_tol=0,abs_tol=.01):
        raise ValueError('Caja real al corte y apertura de revisión no concilian')
    apertura_fiscal = _comparar_apertura_fiscal(e, publicado, corte)
    filas=[]
    for i,m in enumerate(ms):
        b=_valores(base[m])
        if i<inicio_ejercicio:
            for k,p in b.items():
                filas.append(dict(mes=m,concepto=k,original=p,real=None,revisado=None,
                    forecast=None,variacion=None,variacion_pct=None,base_cero=p==0,
                    clase='PERIODO PREVIO AL EJERCICIO DEL CORTE'))
            continue
        cerrado=i<=indice_corte; x=real[m] if cerrado else _valores(futuro[m])
        for k,p in b.items():
            dif=x[k]-p
            filas.append(dict(mes=m,concepto=k,original=p,real=x[k] if cerrado else None,
                 revisado=None if cerrado else x[k],forecast=x[k],variacion=dif,
                 variacion_pct=100*dif/abs(p) if p else None,base_cero=p==0,
                 clase='REAL DECLARADO' if cerrado else 'PROYECCION REVISADA'))
    detalle = _comparacion_elementos(snapshot, v, d, ms, publicado)
    return dict(estado='CONDICIONADO',autorizable=False,empresa=ident[0],moneda=ident[1],
                fuente=publicado['fuente'],solo_prueba=publicado['solo_prueba'] or bool(d.get('fixture_c39')) or bool(e.get('fixture_c39')),
                corte=corte,original=original,revision=revision,estado_revision=w['estado'],filas=filas,
                meses_comparados=len(ms),hasta=ms[-1],meses_revision_sin_base=fuera,
                apertura_fiscal=apertura_fiscal,
                control_cierre_a=publicado.get('control_cierre_a', []),
                comparacion_elementos=detalle,
                nota='No modifica el histórico ni aprueba el borrador. Variación = forecast - original; % sobre |original|. Base cero: no aplicable. Real declarado, no acreditado contablemente. '
                     +('Los meses anteriores al ejercicio del corte se conservan como referencia original sin real declarado ni forecast revisado. ' if inicio_ejercicio else '')
                     +f'Horizonte comparado: {len(ms)} meses, hasta {ms[-1]}. '
                     +('Meses adicionales de revisión sin base comparable: '+', '.join(fuera)+'.' if fuera else 'Sin meses adicionales fuera de la base.'))


ETIQUETAS = dict(ventas='Ventas netas', ingresos_externos='Otros ingresos',
    costos_y_gastos='Costos y gastos (sin depreciación, intereses ni IR)',
    depreciacion='Depreciación', interes_devengado='Interés devengado',
    ir_devengado='IR devengado', caja_final='Caja al cierre')


def versiones_consultables(snapshot):
    """Solo corridas íntegras y consultables; no habilita su aprobación."""
    candidatas = [*snapshot.get('versiones', []), snapshot.get('vigente'), snapshot.get('borrador')]
    salida = []
    for v in candidatas:
        if not v or v.get('estado') not in ('vigente', 'sustituida', 'borrador'):
            continue
        try:
            _, d, meses = _version(snapshot, v['id'])
            empresa, moneda = _identidad(d)
        except (ValueError, KeyError, TypeError):
            continue
        salida.append(dict(id=v['id'], estado=v['estado'], desde=next(iter(meses)),
            hasta=next(reversed(meses)), empresa=empresa, moneda=moneda))
    return dict(estado='CONSULTA', autorizable=False, versiones=salida)


def comparar_real(snapshot, original, publicado):
    """Contraste acumulado hasta el corte; no requiere pronóstico de meses futuros."""
    v, d, base = _version(snapshot, original)
    ident = _identidad(d)
    if v['estado'] not in ('vigente', 'sustituida'):
        raise ValueError('Seleccione un presupuesto aprobado')
    if (publicado['empresa'], publicado['moneda']) != ident:
        raise ValueError('Empresa o moneda incompatibles')
    corte = publicado['corte']
    inicio_ejercicio,indice_corte,_=_indices_ejercicio(list(base),corte)
    ms = list(base)[inicio_ejercicio:indice_corte+1]
    if not isinstance(publicado.get('fuente'), str) or not publicado['fuente'].strip() or type(publicado.get('solo_prueba')) is not bool:
        raise ValueError('Procedencia y condición de prueba obligatorias')
    reales = publicado['filas']; real = {x['mes']: _valores(x) for x in reales}
    if len(real) != len(reales) or set(real) != set(ms):
        raise ValueError('Faltan meses cerrados o existen duplicados')
    filas = []
    for m in ms:
        for k, p in _valores(base[m]).items():
            x = real[m][k]; dif = x-p
            filas.append(dict(mes=m, concepto=k, original=p, real=x, revisado=None,
                forecast=None, variacion=dif, variacion_pct=100*dif/abs(p) if p else None,
                base_cero=p==0, clase='REAL DECLARADO'))
    detalle = _comparacion_elementos(snapshot, v, d, list(base), publicado)
    return dict(estado='CONDICIONADO', autorizable=False, empresa=ident[0], moneda=ident[1],
        fuente=publicado['fuente'], solo_prueba=publicado['solo_prueba'] or bool(d.get('fixture_c39')),
        corte=corte, original=original, filas=filas,
        control_cierre_a=publicado.get('control_cierre_a', []),
        comparacion_elementos=detalle,
        nota='Variación = real declarado - presupuesto aprobado; % sobre |presupuesto|. Base cero: no aplicable. No acredita contabilidad ni cambia versiones.')


def leer_real_excel(raw):
    """Importe declarado: no implica cierre contable acreditado por A."""
    from .archivos_usuario import _libro, _filas
    from hashlib import sha256
    w = _libro(raw)
    try:
        if set(w.sheetnames) not in ({'CONTROL', 'REAL_MENSUAL'}, {'CONTROL', 'REAL_MENSUAL', 'SALDOS_CIERRE'}):
            raise ValueError('Use la plantilla de real mensual')
        f = _filas(w, 'CONTROL', ('Campo', 'Valor'))
        met = {x['Campo']: x['Valor'] for x in f}
        if len(f) != len(met) or set(met) != {'empresa','moneda','corte','fuente','solo_prueba'}:
            raise ValueError('Complete los cinco campos CONTROL, sin duplicados')
        if any(not isinstance(met[k], str) or not met[k].strip() for k in ('empresa','moneda','corte','fuente')):
            raise ValueError('CONTROL requiere texto no vacío')
        if met['solo_prueba'] not in ('SI','NO'):
            raise ValueError('solo_prueba debe ser SI o NO')
        met['solo_prueba'] = met['solo_prueba'] == 'SI'
        filas = _filas(w, 'REAL_MENSUAL', ('mes', *CAMPOS))
        for fila in filas:
            _valores(fila)
        met['fuente'] += '; Excel declarado, SHA256 '+sha256(raw).hexdigest()
        saldos = None
        if 'SALDOS_CIERRE' in w.sheetnames:
            detalle = _filas(w, 'SALDOS_CIERRE', ('cuenta', 'saldo_post_cierre'))
            saldos = {}
            for fila in detalle:
                cuenta, importe = fila['cuenta'], fila['saldo_post_cierre']
                if not isinstance(cuenta, str) or not cuenta.strip() or cuenta in saldos:
                    raise ValueError('Cuenta vacía o duplicada en SALDOS_CIERRE')
                if isinstance(importe, bool) or type(importe) not in (int, float) or not isfinite(importe):
                    raise ValueError('Saldo no numérico o no finito en SALDOS_CIERRE: '+cuenta)
                saldos[cuenta] = importe
            if not saldos:
                saldos = None
        return dict(met, filas=filas, saldos_contables_finales=saldos)
    finally:
        w.close()

"""N9/N10: vistas de la corrida certificada. No asigna costos ni inventa fechas.
Movimientos se extraen de la misma matriz del solver y se concilian aparte.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from math import isfinite
from .lineas import linea
from .sintesis import sintetizar

# nombre, clase, reloj, signo explícito solo en deuda/aporte
CAJA=(('cobros','COBRANZA',None),('desembolsos','FINANCIAMIENTO','entrada'),('aportes','APORTE','entrada'),('pagos','EGRESO-ORDINARIO',None),('amortizacion','FINANCIAMIENTO','salida'),('interes','INTERES',None),('igv','IMPUESTO',None),('ir','IMPUESTO',None),('dividendos','DIVIDENDO',None))
DEVENGO=(('ventas','INGRESO'),('ingresos_externos','INGRESO'),('costos_y_gastos','EGRESO-ORDINARIO'),('depreciacion','EGRESO-ORDINARIO'),('interes_devengado','INTERES'),('ir_devengado','IMPUESTO'))

def reconstruir_caja_desde_flujos(filas, inicial):
    """Reconstruye saldos desde los flujos reportados y conserva la salida CBC cruda.

    CBC serializa algunas variables grandes con precisión de ocho cifras significativas.
    La caja es una variable de balance determinada por los flujos, así que se vuelve a
    calcular sin redondear. El residuo entre el valor recibido del solver y la identidad
    se devuelve por período para que la reparación de representación no oculte el dato.
    """
    try:
        saldo = Decimal(str(inicial))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('caja inicial inválida para reconstrucción') from exc
    if not saldo.is_finite():
        raise ValueError('caja inicial no finita para reconstrucción')
    entradas = ('cobros', 'desembolsos', 'aportes')
    salidas = ('pagos', 'amortizacion', 'interes', 'igv', 'ir', 'dividendos')
    saldo_solver_anterior = saldo
    saldos, auditoria = [], []
    for periodo, fila in enumerate(filas):
        if fila.get('periodo') != periodo:
            raise ValueError('secuencia de períodos inválida para reconstrucción de caja')
        try:
            valores = {k: Decimal(str(fila[k])) for k in (*entradas, *salidas, 'caja_final')}
        except (KeyError, InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError('flujo incompleto para reconstrucción de caja') from exc
        if any(not v.is_finite() for v in valores.values()):
            raise ValueError('flujo no finito para reconstrucción de caja')
        calculado = saldo + sum((valores[k] for k in entradas), Decimal(0)) - sum(
            (valores[k] for k in salidas), Decimal(0))
        ecuacion_solver = saldo_solver_anterior + sum(
            (valores[k] for k in entradas), Decimal(0)) - sum(
            (valores[k] for k in salidas), Decimal(0))
        solver = valores['caja_final']
        saldos.append(float(calculado))
        auditoria.append({
            'periodo': periodo,
            'caja_solver': float(solver),
            'caja_reconstruida': float(calculado),
            'residuo_solver': float(solver - ecuacion_solver),
            'desviacion_solver_acumulada': float(solver - calculado),
        })
        saldo = calculado
        saldo_solver_anterior = solver
    return saldos, auditoria

def verificar_flujos(filas, inicial, minimo):
    """Identidad independiente sobre importes desagregados; sin compensar períodos."""
    ant=inicial
    for t,f in enumerate(filas):
        if f['periodo']!=t or not all(isfinite(f[k]) and f[k]>=-1e-6 for k,_,_ in CAJA):raise ValueError('movimientos de caja inválidos')
        v=ant+sum(f[k] for k in ('cobros','desembolsos','aportes'))-sum(f[k] for k in ('pagos','amortizacion','interes','igv','ir','dividendos'))
        # Tolerancia escalada a la precisión de CBC (~8 dígitos): 0.000327 en S/ 87,939 (RA-S18-1).
        escala=max([1.0,abs(v),abs(f['caja_final'])]+[f[k] for k,_,_ in CAJA])
        holgura=1e-5+1e-7*escala
        if abs(v-f['caja_final'])>holgura or f['caja_final']<minimo[t]-holgura:raise ValueError('flujo de caja no concilia o perfora colchón')
        ant=f['caja_final']
    return True

def vistas(resultado, fechas, *, version, centro, recurso, periodos=None):
    """Vista PRES: fecha de devengo/caja y clave de período se conservan separadas.

    Para períodos de turno puede repetirse la fecha económica; la clave de período
    debe ser explícita y única. Las síntesis no mezclan bases de control.
    """
    if resultado['estado'] != 'Optimal':
        raise ValueError('corrida sin certificado')
    filas = resultado['flujos']
    fs = [date.fromisoformat(x) for x in fechas]
    claves = [f.isoformat() for f in fs] if periodos is None else list(periodos)
    if len(fs) != len(filas) or fs != sorted(fs) or len(claves) != len(fs):
        raise ValueError('calendario incompleto o no creciente')
    if len(set(claves)) != len(claves) or any(not isinstance(k, str) or not k for k in claves):
        raise ValueError('claves de períodos deben ser únicas y explícitas')
    out = []
    for f, dt, clave in zip(filas, fs, claves):
        out.extend(_filas_pres(f, dt.isoformat(), clave, version, centro, recurso))
    caja = sintetizar(out, 'Presupuesto de efectivo', version=version)
    for f, clave in zip(filas, claves):
        delta = sum(f[k] for k in ('cobros', 'desembolsos', 'aportes')) - sum(f[k] for k in ('pagos', 'amortizacion', 'interes', 'igv', 'ir', 'dividendos'))
        if abs(float(caja.get((clave,), 0)) - delta) > 1e-5:
            raise ValueError('vista PRES no concilia')
    return out


def _filas_pres(f, fecha, periodo, version, centro, recurso):
    """Proyecta importes sin crear hechos ni reclasificar el costo de A."""
    out = []
    for base, campos in [('CAJA', CAJA), ('DEVENGADO', [(k, c, None) for k, c in DEVENGO])]:
        for k, clase, sentido in campos:
            valor = f[k]
            if abs(valor) < 1e-8:
                continue
            extra = {'sentido': sentido} if sentido else {}
            out.append(linea(ticket=f"CORRIDA:{version}:{f['periodo']}", version_plan=version,
                             concepto=base + ':' + k, centro=centro, periodo=periodo,
                             recurso=recurso, base_control=base,
                             monetario='N' if k == 'depreciacion' else 'S', monto=valor,
                             fecha=fecha, clase=clase, estado='programado', **extra))
    return out


def vistas_modelo(resultado, modelo, *, version):
    """Construye la vista solo cuando PLAN declara centro y recurso PRES."""
    if 'fechas_periodos' in modelo:
        return vistas(resultado, modelo['fechas_periodos'], version=version,
                      centro=modelo['centro_pres'], recurso=modelo['recurso_pres'])
    calendario = modelo.get('calendario_horizonte')
    if not calendario or not {'centro_pres', 'recurso_pres'} <= modelo.keys():
        return None
    from .calendario import referencia_temporal
    fechas = [p['desde'][:10] for p in calendario]
    return vistas(resultado, fechas, version=version, centro=modelo['centro_pres'],
                  recurso=modelo['recurso_pres'], periodos=referencia_temporal(modelo)['periodos'])

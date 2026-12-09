"""Vista MN02 de 12 meses y tres años adicionales, sin una segunda corrida.
La fuente son 48 meses explícitos del modelo y su resultado; no extrapola.
"""
from datetime import date
from math import isfinite


def meses_completos(modelo, n):
    ms = modelo.get('periodos_c39') or modelo.get('fechas_periodos')
    if not isinstance(ms, list) or len(ms) != n or modelo.get('desagregacion_c39'):
        raise ValueError('Se requieren períodos mensuales explícitos')
    ds = [date.fromisoformat(m+'-01' if len(m)==7 else m) for m in ms]
    if any(d.day != 1 for d in ds) or any(b.year*12+b.month != a.year*12+a.month+1 for a,b in zip(ds,ds[1:])):
        raise ValueError('Los meses deben ser completos y consecutivos')
    if modelo.get('fecha_corte') and date.fromisoformat(modelo['fecha_corte']) != ds[0]:
        raise ValueError('El corte no coincide con el primer mes completo')
    return [d.isoformat()[:7] for d in ds]


def resumen(modelo, resultado):
    """Conserva flujos por suma, saldos de cierre y caja de apertura por separado."""
    def falta(motivo):
        return dict(estado='NO DISPONIBLE', motivo=motivo, periodos=[], filas=[])
    try:
        f = resultado['flujos']
        if resultado['estado'] != 'Optimal' or len(f) != 48 or modelo['T'] != 48:
            return falta('La vista 12+3 requiere una corrida óptima de 48 meses con datos explícitos')
        ms = meses_completos(modelo, 48)
        from .proyeccion import verificar_flujos
        minimo = modelo['caja_min']
        if isinstance(minimo, (int,float)):
            minimo = [minimo]*48
        verificar_flujos(f, modelo['caja_inicial'], minimo)
        grupos = [(i,i+1) for i in range(12)] + [(i,i+12) for i in (12,24,36)]
        etiquetas = [ms[a] if b-a==1 else ms[a]+' a '+ms[b-1] for a,b in grupos]
        filas = _flujos(modelo, f, grupos)
        filas += _balances(modelo, resultado, grupos)
        return dict(estado='CALCULADO', periodos=etiquetas, filas=filas,
                    nota='12 meses y tres bloques anuales de la misma corrida. Flujos sumados; saldos al cierre. No es pronóstico adicional ni nueva aprobación.')
    except (ValueError, KeyError, TypeError, ArithmeticError, IndexError) as e:
        return falta(str(e))


def _flujos(modelo, fs, grupos):
    campos = ('ventas','ingresos_externos','costos_y_gastos','depreciacion',
              'interes_devengado','ir_devengado','cobros','pagos','aportes',
              'desembolsos','amortizacion','interes','igv','ir','dividendos')
    if any(type(f[k]) not in (int,float) or not isfinite(f[k]) for f in fs for k in (*campos,'caja_final')):
        raise ValueError('Importes mensuales inválidos')
    filas = [(k,'UM',*[sum(f[k] for f in fs[a:b]) for a,b in grupos]) for k in campos]
    neto = [f['ventas']+f['ingresos_externos']-sum(f[k] for k in campos[2:6]) for f in fs]
    filas.append(('Utilidad neta','UM',*[sum(neto[a:b]) for a,b in grupos]))
    filas.append(('Caja inicial','UM',*[modelo['caja_inicial'] if a==0 else fs[a-1]['caja_final'] for a,b in grupos]))
    filas.append(('Caja final','UM',*[fs[b-1]['caja_final'] for a,b in grupos]))
    filas.append(('Caja mínima observada al cierre de mes','UM',*[min(f['caja_final'] for f in fs[a:b]) for a,b in grupos]))
    return filas


def _balances(modelo, resultado, grupos):
    from .estado_optimo import proyectar_optimo
    c = modelo.get('contabilidad_proyectada')
    es = resultado.get('estados_financieros')
    if not c or not es:
        return [('Balance / DuPont: faltan estados conciliados de la corrida','No disponible',*([None]*len(grupos)))]
    if proyectar_optimo(resultado, **c) != es:
        raise ValueError('Balance publicado no coincide con los movimientos conciliados')
    from .dupont import _apertura, _intervalo
    fs = resultado['flujos']
    apertura = _apertura(c)
    d = [_intervalo(fs[a:b], es[a:b], apertura if a==0 else (es[a-1]['activo'],es[a-1]['patrimonio']),str(a)) for a,b in grupos]
    filas = [(k,'UM',*[es[b-1][k] for a,b in grupos]) for k in ('activo','pasivo','patrimonio','diferencia')]
    for nombre,k,u in [('Margen neto','margen','%'),('Rotación de activos','rotacion','veces'),('Multiplicador patrimonial','multiplicador','veces'),('ROE','roe','%')]:
        filas.append((nombre,u,*[x[k]*100 if x[k] is not None and u=='%' else x[k] for x in d]))
    return filas

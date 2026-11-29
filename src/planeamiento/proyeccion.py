"""N9/N10: vistas de la corrida certificada. No asigna costos ni inventa fechas.
Movimientos se extraen de la misma matriz del solver y se concilian aparte.
"""
from datetime import date
from math import isfinite
from .lineas import linea
from .sintesis import sintetizar

# nombre, clase, reloj, signo explícito solo en deuda/aporte
CAJA=(('cobros','COBRANZA',None),('desembolsos','FINANCIAMIENTO','entrada'),('aportes','APORTE','entrada'),('pagos','EGRESO-ORDINARIO',None),('amortizacion','FINANCIAMIENTO','salida'),('interes','INTERES',None),('igv','IMPUESTO',None),('ir','IMPUESTO',None),('dividendos','DIVIDENDO',None))
DEVENGO=(('ventas','INGRESO'),('ingresos_externos','INGRESO'),('costos_y_gastos','EGRESO-ORDINARIO'),('depreciacion','EGRESO-ORDINARIO'),('interes_devengado','INTERES'),('ir_devengado','IMPUESTO'))

def verificar_flujos(filas, inicial, minimo):
    """Identidad independiente sobre importes desagregados; sin compensar períodos."""
    ant=inicial
    for t,f in enumerate(filas):
        if f['periodo']!=t or not all(isfinite(f[k]) and f[k]>=-1e-6 for k,_,_ in CAJA):raise ValueError('movimientos de caja inválidos')
        v=ant+sum(f[k] for k in ('cobros','desembolsos','aportes'))-sum(f[k] for k in ('pagos','amortizacion','interes','igv','ir','dividendos'))
        if abs(v-f['caja_final'])>1e-5 or f['caja_final']<minimo[t]-1e-5:raise ValueError('flujo de caja no concilia o perfora colchón')
        ant=f['caja_final']
    return True

def vistas(resultado, fechas, *,version,centro,recurso):
    """Vista PRES por fecha explícita. Los pagos agregados no se etiquetan como consumo.
    Se conserva la clasificación agregada hasta recibir componentes C39.
    """
    if resultado['estado']!='Optimal':raise ValueError('corrida sin certificado')
    filas=resultado['flujos']; fs=[date.fromisoformat(x) for x in fechas]
    if len(fs)!=len(filas) or fs!=sorted(set(fs)):raise ValueError('calendario incompleto o no creciente')
    out=[]
    for f,dt in zip(filas,fs):
        fecha=dt.isoformat()
        for base,campos in [('CAJA',CAJA),('DEVENGADO',[(k,c,None) for k,c in DEVENGO])]:
            for k,c,sentido in campos:
                v=f[k]
                if abs(v)<1e-8:continue
                extra={'sentido':sentido} if sentido else {}
                out.append(linea(ticket='CORRIDA:'+version+':'+str(f['periodo']),version_plan=version,concepto=base+':'+k,centro=centro,periodo=fecha,recurso=recurso,base_control=base,monetario='N' if k=='depreciacion' else 'S',monto=v,fecha=fecha,clase=c,estado='programado',**extra))
    # Contraste de la vista con el flujo original; cada fecha es un período explícito.
    caja=sintetizar(out,'Presupuesto de efectivo',version=version)
    for f,dt in zip(filas,fs):
        delta=sum(f[k] for k in ('cobros','desembolsos','aportes'))-sum(f[k] for k in ('pagos','amortizacion','interes','igv','ir','dividendos'))
        if abs(float(caja.get((dt.isoformat(),),0))-delta)>1e-5:raise ValueError('vista PRES no concilia')
    return out

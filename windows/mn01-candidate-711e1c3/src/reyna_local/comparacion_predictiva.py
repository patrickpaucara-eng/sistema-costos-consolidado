"""P05 experimental: informe derivado de REAL sellado, no modifica C39 ni M34.
No autoriza decisiones, no proyecta caja y no suma cuantiles marginales.
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import re
import numpy as np
from . import riesgo, prediccion_ex_ante as E
from .estocastico import triangular

VERSION = 'P05-COMPARACION-1'
N = 2048
NOTA = ('Comparación experimental a precios del corte; M34 con cantidad estacional fija '
        'es referencia condicionada, no demanda futura cierta. Positivo usa ratios históricos; '
        'no acredita cobertura independiente ni dependencia conjunta, no autoriza K4, caja ni cotización. '
        'La historia proviene del libro actual, no de versiones históricas certificadas.')


def ordinal(p):
    if not isinstance(p,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',p):
        raise ValueError('Mes inválido')
    return int(p[:4])*12+int(p[5:])-1


def mes(n):
    y,m=divmod(n,12)
    return f'{y:04d}-{m+1:02d}'


def intervalo(v):
    a=np.asarray(v,dtype=float)
    if a.shape!=(3,) or not np.isfinite(a).all() or np.any(np.diff(a)<0):
        raise ValueError('Intervalo no finito o desordenado')
    return [float(x) for x in a]


def comparar(series, bloque, disenos, *, semilla):
    """Usa exclusivamente la calibración acreditada y seis horizontes.
    No elige automáticamente el candidato por métricas de historias reveladas.
    """
    corte=bloque['calibracion']['hasta']; desde=bloque['calibracion']['desde']; o=ordinal(corte)
    filas=[]
    for f in bloque['actividades']:
        a=f['actividad']; s=series[a]; ps=s['periodos']; fechas=[ordinal(p) for p in ps]
        if fechas!=sorted(set(fechas)) or any(not ordinal(desde)<=p<=o for p in fechas):
            raise ValueError('Historia duplicada, desordenada o posterior al corte')
        y=riesgo._costos_cierre(s,desde,corte,{})
        if len(fechas)!=f['n'] or len(y)!=len(fechas):
            raise ValueError('Historia no corresponde a calibración')
        for h in range(1,7):
            rng=np.random.default_rng(int.from_bytes(sha256(f'{semilla}|{a}|{h}'.encode()).digest()[:8],'little'))
            r=dict(actividad=a,periodo=mes(o+h),horizonte=h,metodo_m34=f['metodo'],inductor=f['inductor'],
                   cantidad_fija=None,metodo_cantidad=None,errores_cantidad=None,cantidad_intervalo=None,
                   m34=None,positivo=None,estado='ABSTENCION',motivo=None)
            z=None
            if f['metodo']=='REGRESION':
                x=riesgo.serie_inductor(s['series'],riesgo.criterio(a,f['inductor']))
                if x is None or len(x)!=len(fechas): raise ValueError('Inductor ausente o desalineado')
                serie=dict(zip(fechas,x)); q0=E.pronostico(serie,o,o+h,'ESTACIONAL12')
                r['cantidad_fija']=q0
                r['m34']=intervalo(riesgo.intervalo_prediccion(f,q0,disenos[a],[.1,.5,.9]))
                q,meta=E.distribucion_x(serie,o,h,N,rng)
                r.update(metodo_cantidad=meta['metodo'],errores_cantidad=meta['n_errores'])
                if q is None: r['motivo']=meta['motivo']
                else:
                    r['cantidad_intervalo']=intervalo(np.quantile(q,[.1,.5,.9]))
                    z=E.mezcla_positiva(x,y,f,q,rng)
            elif f['metodo']=='TRIANGULAR':
                t=f['triangular']; r['m34']=intervalo(triangular([.1,.5,.9],t['a'],t['m'],t['b']))
                if len(y)>=12:
                    b=E.ajuste_lineal(fechas,y); razones=E.razones_costo(fechas,y)
                    media=None if b is None else float(b[0]+b[1]*(o+h))
                    if razones is not None and media is not None and media>0:
                        z=media*rng.choice(razones,size=N)
            else: raise ValueError('Método M34 desconocido')
            if z is not None:
                z=np.asarray(z,dtype=float)
                if z.shape==(N,) and np.isfinite(z).all() and np.all(z>=0):
                    r.update(positivo=intervalo(np.quantile(z,[.1,.5,.9])),estado='EXPERIMENTAL')
                else: r['motivo']='Muestras no finitas o fuera de soporte'
            if r['estado']=='ABSTENCION' and not r['motivo']: r['motivo']='Historia o soporte condicional insuficiente'
            filas.append(r)
    return filas


def informe(carpeta, empresa, periodo):
    """Lectura autorizada por el mismo sello de publicación A; sin persistencia."""
    from . import calculo_local as C, libro_dbd as B, historia_actividades as HA
    from .publicacion_externa import descargar
    from .flujo import preparar
    from .resultados import previos
    import puerto_lectura as P
    from metodos import reparto_etapas as R
    with C._lock:
        raw=descargar(carpeta,empresa,periodo); a=json.loads(raw); b=a['planeamiento']
        libro=C.ruta_libro(carpeta,empresa); emp=a['empresa']['codigo']; origen=B.huella(libro)
        huella=sha256(raw).hexdigest()
        out=dict(version=VERSION,estado='ABSTENCION',autorizable=False,empresa=emp,periodo_base=periodo,
                 moneda=a['moneda'],sha256_real=huella,huella_c39=b['huella'],huella_libro=origen,
                 calibracion=None,filas=[],faltantes=[],nota=NOTA)
        bloque=b.get('riesgo')
        if not bloque:
            out['faltantes']=['No hay calibración M34 publicada para REAL']; return out
        out['calibracion']=bloque['calibracion']; out['faltantes']=list(bloque['faltantes'])
        if bloque['calibracion']['hasta']!=periodo:
            out['faltantes'].append('Calibración no vigente al periodo base; no extrapolar desde un corte anterior'); return out
        costeo=preparar(libro,'REAL'); h=P.leer_conceptos(costeo,R.CONSUME); prev=previos(costeo)
        t=P.leer(costeo,['MEDIDA','PARAMETRO']); cfg=riesgo.configuracion(t['PARAMETRO'],emp,periodo)
        if cfg is None: raise ValueError('Falta configuración de calibración')
        reglas={x['origen']:x['inductor'] for x in a['modelo']['reglas'] if x['etapa']=='P4C'}
        medidas=[m for m in t['MEDIDA'] if m.get('MED_EMP') in (None,'',emp) and str(m['MED_PER'])<=periodo]
        s=HA.extraer(costeo,h,prev,emp,cfg['desde'],cfg['hasta'],reglas,medidas,cfg['recursos_tarifa'])
        rec,_,d=riesgo.calibrar_prediccion(s,**cfg)
        if rec!=bloque or d!=(a.get('costo_estocastico') or {}).get('prediccion'):
            raise ValueError('Calibración reconstruida distinta de REAL sellado')
        out['filas']=comparar(s,rec,d,semilla=huella)
        if any(r['estado']=='EXPERIMENTAL' for r in out['filas']): out['estado']='EXPERIMENTAL'
        if B.huella(libro)!=origen or descargar(carpeta,empresa,periodo)!=raw:
            raise ValueError('Fuente modificada durante la consulta')
        return out


def excel(informe):
    """Exportador del sistema: solo transcribe el informe, sin recalcular."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from .exportar import _celda
    w=Workbook(); m=w.active; m.title='Identificacion'
    for k,v in informe.items():
        if k!='filas': m.append([k,_celda(v)])
    m.column_dimensions['A'].width=28; m.column_dimensions['B'].width=105
    from openpyxl.styles import Alignment
    for row in m.iter_rows():
        row[1].alignment=Alignment(wrap_text=True,vertical='top')
        if row[0].value=='nota': m.row_dimensions[row[0].row].height=75
    s=w.create_sheet('Comparacion P05'); cols=['actividad','periodo','horizonte','metodo_m34','inductor','cantidad_fija','metodo_cantidad','errores_cantidad','estado','motivo']
    s.append(cols+['X P10','X P50','X P90','M34 P10','M34 P50','M34 P90','Positivo P10','Positivo P50','Positivo P90'])
    for r in informe['filas']:
        s.append([_celda(r[k]) for k in cols]+sum([r[k] if r[k] is not None else [None]*3 for k in ('cantidad_intervalo','m34','positivo')],[]))
    for c in s[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='24445C')
    from openpyxl.utils import get_column_letter
    for i in range(1,s.max_column+1): s.column_dimensions[get_column_letter(i)].width=23 if i!=10 else 48
    s.freeze_panes='C2'; s.auto_filter.ref=s.dimensions
    for row in s.iter_rows(min_row=2,min_col=11):
        for c in row: c.number_format='#,##0.00'
    b=BytesIO(); w.save(b); w.close(); return b.getvalue()

"""Riesgo de conversión sobre cargas declaradas del plan, sin perfil de empresa.
No mezcla costo ABC, costo de ventas ni desembolso. Sin una conciliación de
partidas no existe una proyección estocástica contable/financiera genérica.
"""
from hashlib import sha256
import numpy as np
from .analitica_operativa import _exigir, _numeros, _meses
from .alternativas_operativas import corrida_vigente
from .elegibilidad import negativos_muestras
from .diseno_student import NORMAL, STUDENT, cargar_diseno_contenido, validar_historia
from .montecarlo_calibrado import costos_actividad, resumen


def _publicacion(pub,d):
    from .contrato_a import leer_a_contenido
    from .puente import comprobar_anexo
    _exigir(isinstance(pub,dict) and set(pub)<={'perfil','contenido','diseno_student','modo_costos','fuente','historia_inductores','cargas','version','revision'}, 'Publicación de riesgo por actividad inválida')
    _exigir(pub.get('perfil')=='ACTIVIDAD_PLAN' and isinstance(pub.get('fuente'),str) and pub['fuente'].strip(), 'Perfil y procedencia requeridos')
    raw=pub.get('contenido'); comprobar_anexo(raw)
    b=leer_a_contenido(raw).get('planeamiento',{})
    _exigir(b.get('huella')==d.get('c39_huella'), 'El bloque R-1 no corresponde al C39 del plan')
    r=b.get('riesgo'); _exigir(r and r['actividades'],'No existe R-1 publicado')
    _exigir(not any('fixture B' in x for x in b['faltantes']+r['faltantes']), 'Fixture de costo no admisible')
    _exigir(r['calibracion']['hasta']==b['periodo_base'],'R-1 fuera del período base')
    return b,r


def _cargas(pub,r,h):
    filas=pub.get('historia_inductores'); cargas=pub.get('cargas')
    regs={a['actividad']:a for a in r['actividades'] if a['metodo']=='REGRESION'}
    _exigir(isinstance(cargas,dict) and set(cargas)==set(regs), 'Inductores proyectados incompletos o duplicados')
    _exigir(isinstance(filas,list) and all(isinstance(f,dict) for f in filas), 'Falta historia de inductores')
    c=r['calibracion']; meses=_meses(c['hasta'],c['meses']); x={}; soporte={}
    _exigir(all(f.get('mes') in meses and f.get('actividad') in regs for f in filas),'Historia fuera del corte o actividad ajena')
    for k,a in regs.items():
        f=[z for z in filas if z['actividad']==k]; ind=a['inductor']; ms=[z['mes'] for z in f]
        _exigir(len(f)==a['n'] and len(ms)==len(set(ms)) and c['hasta'] in ms, k+': requiere una observación mensual por inductor')
        y=_numeros([z.get(ind) for z in f],(len(f),),k+' histórico')
        x[k]=_numeros(cargas[k],(h,),k+' proyectado'); lo,hi=float(y.min()),float(y.max())
        soporte[k]=dict(minimo=lo,maximo=hi,fuera=np.flatnonzero((x[k]<lo)|(x[k]>hi)).tolist())
    return x,soporte


def riesgo_actividad(snapshot,pub,borrador=False):
    p,v,d,_=corrida_vigente(snapshot,borrador)
    _exigir(isinstance(pub,dict) and pub.get('version')==v['id'] and type(pub.get('revision')) is int and pub['revision']==v['revision'],'Cargas no corresponden a esta versión y revisión')
    b,r=_publicacion(pub,d); h=d['T']; meses=p['periodos']
    _exigir(isinstance(meses,list) and meses and all(isinstance(m,str) and len(m)==7 for m in meses) and meses==_meses(meses[-1],h) and meses[0]>b['periodo_base'], 'R-1 mensual requiere períodos futuros mensuales consecutivos')
    x,soporte=_cargas(pub,r,h); modo=pub.get('modo_costos'); ds=None
    if modo==STUDENT:
        ds=cargar_diseno_contenido(pub['contenido'],pub.get('diseno_student')); validar_historia(r,ds,pub['historia_inductores'])
    else:
        _exigir(modo==NORMAL and 'diseno_student' not in pub,'Seleccione Normal o Student con diseño vinculado')
    traza=[]
    actos=costos_actividad(r,x,np.random.default_rng(20270103),10000,h,modo_costos=modo,diseno_student=ds,traza=traza)
    malos=negativos_muestras(actos); fuera=[k for k,s in soporte.items() if s['fuera']]
    motivos=(['Costos simulados inadmisibles'] if malos else [])+(['Extrapolación fuera del soporte: '+', '.join(fuera)] if fuera else [])
    out=dict(estado='ABSTENCION' if motivos else 'CONDICIONADO',autorizable=False,version=v['id'],revision=v['revision'],periodos=meses,moneda=p['moneda'],solo_prueba=p['solo_prueba'],
        fuente=pub['fuente'],c39_huella=b['huella'],c39_archivo_sha256=sha256(pub['contenido']).hexdigest(),modo_costos=modo,n=10000,semilla=20270103,
        soporte=soporte,motivos=motivos,negativos_detalle=malos,faltantes=b['faltantes']+r['faltantes'],limites=['Riesgo de conversión condicional a X declarado; no costo de ventas ni caja','Sin distribución conjunta de demanda, compras y cobranzas validada, no se publican bandas financieras','No autoriza K4; tarifas triangulares y juicio se conservan'])
    if not motivos:
        out['traza']={'trayectoria':0,'rho_comun':r['rho_comun'],'generador':'PCG64',
                      'filas':traza,'calibracion':r['calibracion'],
                      'diseno_sha256':ds.diseno_sha256 if ds else None,
                      'nota':'Primera trayectoria, no percentil. Cuantiles sobre sumas por trayectoria; no sumar cuantiles marginales.'}
        out['conversion']=resumen(sum(actos.values())); out['actividades']={k:resumen(a) for k,a in actos.items()}
    return out

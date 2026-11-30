"""Consumidor del bloque opcional R-1, sin cambiar C39-1 ni recalcular A."""
from math import isfinite
from datetime import date
from copy import deepcopy


def _num(x):
    return type(x) in (int,float) and isfinite(x)


def _mes(x):
    return isinstance(x,str) and date.fromisoformat(x+'-01').isoformat()[:7]==x


def validar_riesgo(r):
    """Regla M34; la evidencia del IC de pendiente es responsabilidad del publicador."""
    if not isinstance(r,dict) or r.get('version')!='R-1':
        raise ValueError('R-1 versión inválida')
    c=r.get('calibracion',{}); a=c.get('desde'); b=c.get('hasta'); n=c.get('meses')
    if not _mes(a) or not _mes(b) or type(n) is not int or n<1 or n!=(int(b[:4])-int(a[:4]))*12+int(b[5:])-int(a[5:])+1:
        raise ValueError('R-1 calibración inválida')
    rho=r.get('rho_comun')
    if not _num(rho) or not 0<=rho<=.9 or not isinstance(r.get('metodo_rho'),str) or not r['metodo_rho'].strip():
        raise ValueError('R-1 dependencia inválida')
    fs=r.get('faltantes'); acts=r.get('actividades')
    if not isinstance(fs,list) or not all(isinstance(x,str) for x in fs) or not isinstance(acts,list):
        raise ValueError('R-1 actividades/faltantes inválidos')
    vistos=set()
    for x in acts:
        _actividad(x,n,vistos)
    if sum(x['metodo']=='REGRESION' for x in acts)<3 and not fs:
        raise ValueError('R-1 rho de juicio debe declararse')
    return deepcopy(r)


def _actividad(x,n,vistos):
    campos={'actividad','inductor','metodo','n','fijo','variable_por_unidad','se_residual','r2_ajustado','nivel','triangular'}
    if not isinstance(x,dict) or set(x)!=campos or not isinstance(x['actividad'],str) or not x['actividad'].strip() or x['actividad'] in vistos:
        raise ValueError('R-1 actividad inválida/duplicada')
    vistos.add(x['actividad'])
    if type(x['n']) is not int or not 1<=x['n']<=n or x['nivel'] not in ('sin datos suficientes','débil','moderado','sustentado'):
        raise ValueError('R-1 n/nivel inválido')
    r2=x['r2_ajustado']
    if r2 is not None and (not _num(r2) or r2>1):
        raise ValueError('R-1 R2 inválido')
    if x['metodo']=='REGRESION':
        if not isinstance(x['inductor'],str) or not x['inductor'].strip() or x['nivel']!='sustentado' or x['n']<6 or r2 is None or r2<.7 or x['triangular'] is not None:
            raise ValueError('R-1 regresión sin sustento')
        if not all(_num(x[k]) for k in ('fijo','variable_por_unidad','se_residual')) or min(x['variable_por_unidad'],x['se_residual'])<=0:
            raise ValueError('R-1 parámetros regresión inválidos')
    elif x['metodo']=='TRIANGULAR':
        t=x['triangular']
        if any(x[k] is not None for k in ('fijo','variable_por_unidad','se_residual')) or not isinstance(t,dict) or set(t)!={'a','m','b','fuente'}:
            raise ValueError('R-1 triangular inválida')
        if not all(_num(t[k]) for k in ('a','m','b')) or not 0<=t['a']<=t['m']<=t['b'] or not isinstance(t['fuente'],str) or not t['fuente'].strip():
            raise ValueError('R-1 triangular parámetros inválidos')
        if x['n']<6 and 'juicio' not in t['fuente'].lower():
            raise ValueError('R-1 falta declarar juicio')
    else:
        raise ValueError('R-1 método desconocido')

"""C44: costo incremental y oportunidad. No supone márgenes ni capacidad ausentes."""
from math import isfinite


def escenario(resultado, horas, piso, completo, recurrente=False):
    if not isinstance(recurrente, bool):
        raise ValueError('recurrente debe ser booleano')
    if any(not isfinite(float(v)) or float(v)<0 for v in [completo,*horas.values()] + ([] if piso is None else [piso])):
        raise ValueError('Costo o carga inválidos')
    p = resultado.get('planeamiento') or {}
    libres = {a['actividad']:a['libre_h'] for a in p.get('capacidad', []) if a['recurso'] is None and a['periodo']==p.get('periodo_base')}
    faltan = sorted(a for a,q in horas.items() if q>0 and a not in libres)
    deficit = {a:max(0,float(q)-libres[a]) for a,q in horas.items() if a in libres}
    out = dict(escenario='NO_DISPONIBLE', piso=piso, costo_completo_abc=round(completo,2), margen_sacrificado=None,
               precio_minimo=None, horas_libres=libres, deficit_h=deficit, desplazamientos=[], faltantes=[])
    if recurrente:
        out.update(escenario='RECURRENTE',precio_minimo=round(completo,2)); return out
    faltan += [f for f in p.get('faltantes',[]) if 'horas pendientes' in f or 'orden no publicada' in f]
    if piso is None or faltan:
        out['faltantes'] = (['clasificación variable o fija específica incompleta'] if piso is None else []) + [f'{a}: falta CAP' for a in faltan]
        return out
    if not any(deficit.values()):
        out.update(escenario='CAPACIDAD_LIBRE',margen_sacrificado=0.,precio_minimo=round(piso,2)); return out
    costos = resultado.get('costos_relevantes',{}).get('costo_ot',{})
    pendientes = {o['ot']:o['pendiente_h'] for o in p.get('ordenes_abiertas',[])}
    margenes = {}
    for ot,h in pendientes.items():
        if not any(h.get(a,0)>0 and q>0 for a,q in deficit.items()): continue
        c=costos.get(ot,{})
        if c.get('ingreso') is None or c.get('variable') is None or c['ingreso']<=0:
            out['faltantes'].append(f'{ot}: margen de contribución no disponible'); continue
        margenes[ot]=max(0,c['ingreso']-c['variable'])
    if out['faltantes']: return out
    # Se desplaza una fracción de cada OT, evitando contar dos veces el mismo margen.
    fracciones={o:0. for o in margenes}; sacrificio=0.
    for act in sorted(deficit):
        falta=deficit[act]-sum(pendientes[o].get(act,0)*f for o,f in fracciones.items())
        for ot in sorted((o for o in margenes if pendientes[o].get(act,0)>0),key=lambda o:(margenes[o]/pendientes[o][act],o)):
            if falta<=1e-9: break
            h=pendientes[ot][act]; f=min(1-fracciones[ot],falta/h)
            fracciones[ot]+=f; falta-=f*h; sacrificio+=f*margenes[ot]
        if falta>1e-9: out['faltantes'].append(f'{act}: no hay horas desplazables suficientes')
    if out['faltantes']: return out
    out.update(escenario='CAPACIDAD_RESTRINGIDA',margen_sacrificado=round(sacrificio,2),precio_minimo=round(piso+sacrificio,2),
               desplazamientos=[dict(ot=o,fraccion=f,margen=round(f*margenes[o],2)) for o,f in fracciones.items() if f])
    return out


def piso_lineas(resultado,lineas,producto=None):
    c=resultado.get('costos_relevantes',{});
    if c.get('faltantes'): return None
    acts=c.get('actividades',{}); rec=c.get('fracciones_recursos',{})
    total=0.
    for l in lineas:
        cod=l['codigo']; importe=l['cantidad']*l['tasa']
        if l['tipo']=='actividad':
            if cod not in acts: return None
            a=acts[cod]; f=a['fraccion_variable']; total+=importe*(1 if producto and a['exclusivo']==producto else f)
        else:
            if cod not in rec: return None
            total+=importe*rec[cod]
    return total

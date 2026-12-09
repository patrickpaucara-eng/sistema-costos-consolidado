"""C44: costo incremental y oportunidad. No supone márgenes ni capacidad ausentes."""
from math import isfinite, comb
from fractions import Fraction
from itertools import combinations, product



def _resolver_vertices(matriz, objetivos, costos, limite_vertices, *, racional=False):
    """LP de cobertura fraccional, costos relevantes (Horngren).

    Minimiza c*x, A*x >= d, 0 <= x <= 1. Enumera vértices con
    aritmética racional, sin agregar un solver al EXE. El límite es de
    cómputo, no económico; si se excede no se publica un óptimo ficticio.
    """
    n, m = len(costos), len(objetivos)
    A = [[Fraction(str(x)) for x in fila] for fila in matriz]
    d = [Fraction(str(x)) for x in objetivos]
    c = [Fraction(str(x)) for x in costos]
    if any(sum(fila) < q for fila, q in zip(A, d)):
        return None, 'no hay horas desplazables suficientes'
    # En un vértice, a lo sumo m variables están estrictamente entre 0 y 1.
    total = sum(comb(n,k)*comb(m,k)*2**(n-k) for k in range(min(n,m)+1))
    if total > limite_vertices:
        return None, 'optimización multirrestricción supera el límite de vértices; requiere solver'
    mejor, valor = None, None
    for k in range(min(n,m)+1):
        for libres in combinations(range(n), k):
            fijos = [j for j in range(n) if j not in libres]
            for bits in product((0,1), repeat=len(fijos)):
                x = [Fraction(0)]*n
                for j,b in zip(fijos,bits): x[j] = Fraction(b)
                fijo = sum(c[j]*x[j] for j in fijos)
                if valor is not None and fijo >= valor: continue
                rhs = [q-sum(fila[j]*x[j] for j in fijos) for fila,q in zip(A,d)]
                for activas in combinations(range(m), k):
                    sistema = [[A[i][j] for j in libres]+[rhs[i]] for i in activas]
                    solucion = _gauss(sistema)
                    if solucion is None or any(v<0 or v>1 for v in solucion): continue
                    if any(sum(A[i][j]*v for j,v in zip(libres,solucion))<rhs[i] for i in range(m)): continue
                    v = fijo + sum(c[j]*z for j,z in zip(libres,solucion))
                    if valor is None or v<valor:
                        valor=v; mejor=x.copy()
                        for j,z in zip(libres,solucion): mejor[j]=z
    return ((mejor if racional else [float(x) for x in mejor]), None) if mejor is not None else (None,'sin solución factible')


def _resolver_mixto(matriz, objetivos, costos, indivisibles, limite):
    """Cobertura exacta: fija órdenes indivisibles en 0/1 y resuelve el resto.
    El límite cubre la enumeración completa; nunca se vende una solución parcial como óptima.
    """
    n, m = len(costos), len(objetivos)
    fijos = [j for j in range(n) if indivisibles[j]]
    libres = [j for j in range(n) if not indivisibles[j]]
    k = len(libres)
    vertices = sum(comb(k,i)*comb(m,i)*2**(k-i) for i in range(min(k,m)+1))
    if 2**len(fijos)*vertices > limite:
        return None, 'optimización de órdenes indivisibles supera el límite de enumeración'
    A=[[Fraction(str(v)) for v in fila] for fila in matriz]
    d=[Fraction(str(v)) for v in objetivos]
    c=[Fraction(str(v)) for v in costos]
    mejor, valor=None,None
    for bits in product((0,1),repeat=len(fijos)):
        x=[Fraction(0)]*n
        for j,b in zip(fijos,bits): x[j]=Fraction(b)
        rhs=[max(Fraction(0),q-sum(fila[j]*b for j,b in zip(fijos,bits))) for fila,q in zip(A,d)]
        if not any(rhs):
            sol=[Fraction(0)]*k
        elif not libres:
            continue
        else:
            sol,error=_resolver_vertices([[fila[j] for j in libres] for fila in A],rhs,[c[j] for j in libres],vertices,racional=True)
            if error: continue
        for j,v in zip(libres,sol): x[j]=v
        if any(sum(fila[j]*x[j] for j in range(n))<q for fila,q in zip(A,d)): continue
        v=sum(c[j]*x[j] for j in range(n))
        if valor is None or v<valor:
            valor=v;mejor=x
    return ([float(v) for v in mejor],None) if mejor is not None else (None,'sin solución factible para órdenes indivisibles')


def _gauss(sistema):
    """Resuelve un sistema cuadrado racional; None si es singular."""
    n=len(sistema)
    for j in range(n):
        pivote=next((i for i in range(j,n) if sistema[i][j]),None)
        if pivote is None: return None
        sistema[j],sistema[pivote]=sistema[pivote],sistema[j]
        v=sistema[j][j]; sistema[j]=[x/v for x in sistema[j]]
        for i in range(n):
            if i!=j and sistema[i][j]:
                v=sistema[i][j]; sistema[i]=[a-v*b for a,b in zip(sistema[i],sistema[j])]
    return [fila[-1] for fila in sistema]

def escenario(resultado, horas, piso, completo, recurrente=False, *, limite_vertices=100000):
    if not isinstance(recurrente, bool):
        raise ValueError('recurrente debe ser booleano')
    if any(not isfinite(float(v)) or float(v)<0 for v in [completo,*horas.values()] + ([] if piso is None else [piso])):
        raise ValueError('Costo o carga inválidos')
    p = resultado.get('planeamiento') or {}
    filas = [a for a in p.get('capacidad', []) if a['recurso'] is None and a['periodo']==p.get('periodo_base')]
    libres, invalidas = {}, []
    def valido(v): return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>=0
    for a in filas:
        cod = a['actividad']
        if cod in libres: invalidas.append(f'{cod}: capacidad duplicada')
        if not valido(a.get('libre_h')):
            invalidas.append(f'{cod}: capacidad libre inválida'); continue
        libres[cod] = a['libre_h']
        if 'practica_h' in a or 'comprometida_h' in a:
            practica, comprometida = a.get('practica_h'), a.get('comprometida_h')
            if not valido(practica) or not valido(comprometida):
                invalidas.append(f'{cod}: capacidad práctica/comprometida inválida')
            elif comprometida > practica:
                invalidas.append(f'{cod}: línea base sobrecomprometida; reprogramar antes de cotizar incrementalmente')
            elif abs(a['libre_h']-(practica-comprometida))>.01000001:
                invalidas.append(f'{cod}: horas libres inconsistentes')
    faltan = sorted(a for a,q in horas.items() if q>0 and a not in libres)
    deficit = {a:max(0,float(q)-libres[a]) for a,q in horas.items() if a in libres}
    out = dict(escenario='NO_DISPONIBLE', piso=piso, costo_completo_abc=round(completo,2), margen_sacrificado=None,
               precio_minimo=None, horas_libres=libres, deficit_h=deficit, desplazamientos=[], faltantes=[])
    if recurrente:
        out.update(escenario='RECURRENTE',precio_minimo=round(completo,2),faltantes=invalidas); return out
    faltan += [f for f in p.get('faltantes',[]) if 'horas pendientes' in f or 'orden no publicada' in f]
    if invalidas:
        out['faltantes']=invalidas; return out
    if piso is None or faltan:
        out['faltantes'] = (['clasificación variable o fija específica incompleta'] if piso is None else []) + [f'{a}: falta CAP' for a in faltan]
        return out
    if not any(deficit.values()):
        out.update(escenario='CAPACIDAD_LIBRE',margen_sacrificado=0.,precio_minimo=round(piso,2)); return out
    costos = resultado.get('costos_relevantes',{}).get('costo_ot',{})
    pendientes, indivisibles = {}, {}
    for o in p.get('ordenes_abiertas',[]):
        ot, h = o['ot'], o.get('pendiente_h')
        if ot in pendientes or not isinstance(h,dict) or any(not valido(q) for q in h.values()):
            out['faltantes'].append(f'{ot}: carga pendiente inválida o duplicada'); continue
        if "indivisible" in o and not isinstance(o["indivisible"],bool):
            out['faltantes'].append(f'{ot}: indivisibilidad debe ser booleana'); continue
        pendientes[ot]=h
        if "indivisible" in o: indivisibles[ot]=o["indivisible"]
    if out['faltantes']: return out
    margenes = {}
    for ot,h in pendientes.items():
        if not any(h.get(a,0)>0 and q>0 for a,q in deficit.items()): continue
        c=costos.get(ot,{})
        if not valido(c.get('ingreso')) or not valido(c.get('variable')) or c['ingreso']<=0:
            out['faltantes'].append(f'{ot}: margen de contribución no disponible'); continue
        margenes[ot]=max(0,c['ingreso']-c['variable'])
    if out['faltantes']: return out
    # Una sola restricción: el orden por margen/hora es óptimo. Varias:
    # resolver simultáneamente, no por orden alfabético de actividad.
    activos = sorted(a for a,q in deficit.items() if q>0)
    fracciones = {o:0. for o in margenes}
    modelo='COTA_FRACCIONAL_NO_PLAN_EJECUTABLE'
    if any(indivisibles.get(o) for o in margenes):
        ots=sorted(margenes)
        if any(o not in indivisibles for o in ots):
            out['faltantes'].append('Falta declarar divisibilidad de órdenes competidoras')
            return out
        xs,error=_resolver_mixto([[pendientes[o].get(a,0) for o in ots] for a in activos],
                                  [deficit[a] for a in activos],[margenes[o] for o in ots],
                                  [indivisibles[o] for o in ots],limite_vertices)
        if error: out['faltantes'].append(error)
        else:
            fracciones=dict(zip(ots,xs))
            modelo='ESCENARIO_MIXTO_BINARIO_CONTINUO_NO_AUTORIZADO'
    elif len(activos)==1:
        act=activos[0]; falta=deficit[act]
        for ot in sorted(margenes,key=lambda o:(margenes[o]/pendientes[o][act],o)):
            if falta<=1e-9: break
            h=pendientes[ot][act]; f=min(1.,falta/h)
            fracciones[ot]=f; falta-=f*h
        if falta>1e-9: out['faltantes'].append(f'{act}: no hay horas desplazables suficientes')
    else:
        ots=sorted(margenes)
        xs,error=_resolver_vertices([[pendientes[o].get(a,0) for o in ots] for a in activos],
                                    [deficit[a] for a in activos], [margenes[o] for o in ots],limite_vertices)
        if error: out['faltantes'].append(error)
        else: fracciones=dict(zip(ots,xs))
    if out['faltantes']: return out
    sacrificio=sum(f*margenes[o] for o,f in fracciones.items())
    out.update(escenario='CAPACIDAD_RESTRINGIDA',margen_sacrificado=round(sacrificio,2),precio_minimo=round(piso+sacrificio,2),
               desplazamientos=[dict(ot=o,fraccion=f,margen=round(f*margenes[o],2)) for o,f in fracciones.items() if f],
               modelo_desplazamiento=modelo,
               certifica_desplazamiento=False)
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

"""Analítica incremental de sólo lectura. Importes y tasas explícitos, sin probabilidades inferidas."""
from itertools import combinations
from math import isfinite
from planeamiento.finanzas import van, tir, recuperacion


def numero(x, nombre, minimo=None):
    if type(x) not in (int, float) or not isfinite(x) or (minimo is not None and x < minimo):
        raise ValueError(f'{nombre}: valor numérico finito fuera de dominio')
    return x


def variaciones_mezcla(filas):
    """Descomposición exacta por un grupo de materiales sustituibles de igual unidad.
    Signo positivo = costo desfavorable. El estándar se refiere a la producción real.
    Mezcla y rendimiento son componentes de cantidad, no efectos adicionales.
    """
    if not filas or len({x['unidad'] for x in filas}) != 1 or len({x['material'] for x in filas}) != len(filas):
        raise ValueError('Se exige grupo homogéneo sustituible, unidad única y materiales únicos')
    for x in filas:
        for k in ('q_estandar','q_real','p_estandar','p_real'): numero(x[k],k,0)
    qs=sum(x['q_estandar'] for x in filas); qr=sum(x['q_real'] for x in filas)
    if not qs: raise ValueError('No existe mezcla estándar positiva')
    out=[]
    for x in filas:
        e=x['q_estandar']; a=x['q_real']; p=x['p_estandar']; r=x['p_real']; m=qr*e/qs
        out.append(dict(material=x['material'], precio=(r-p)*a, cantidad=(a-e)*p,
                        mezcla=(a-m)*p, rendimiento=(m-e)*p, total=a*r-e*p))
    return out


def eficiencia(h_real,h_estandar,t_real,t_estandar):
    for v in (h_real,h_estandar,t_real,t_estandar): numero(v,'hora/tarifa',0)
    return dict(tarifa=(t_real-t_estandar)*h_real, eficiencia=(h_real-h_estandar)*t_estandar,
                total=h_real*t_real-h_estandar*t_estandar)


def evaluar_proyecto(p):
    """Flujos de caja incrementales explícitos, después de impuestos; tasa por período.
    No se transforma una reducción de ABC en caja. EVA requiere NOPAT/capital acreditados
    (o declarados SUPUESTO en laboratorio). Escenarios sin probabilidades: rango, no esperanza.
    """
    if not isinstance(p.get('fuente'),str) or not p['fuente'].strip(): raise ValueError('fuente requerida')
    inversion=numero(p['inversion'],'inversion',0); tasa=numero(p['tasa'],'tasa',0)
    flujos=p['flujos_incrementales'];
    if not isinstance(flujos,list) or not flujos: raise ValueError('flujos requeridos')
    for f in flujos: numero(f,'flujo')
    vpn=van([-inversion,*flujos],tasa)
    eva=None
    if ('nopat' in p) != ('capital_invertido' in p): raise ValueError('EVA requiere NOPAT y capital')
    if 'nopat' in p:
        if len(p['nopat'])!=len(flujos) or len(p['capital_invertido'])!=len(flujos): raise ValueError('horizonte EVA incoherente')
        eva=[numero(n,'NOPAT')-tasa*numero(c,'capital',0) for n,c in zip(p['nopat'],p['capital_invertido'])]
    sensibilidades={}
    for nombre,fs in p.get('sensibilidades',{}).items():
        if len(fs)!=len(flujos): raise ValueError('horizonte sensibilidad incoherente')
        sensibilidades[nombre]=van([-inversion,*[numero(f,'flujo') for f in fs]],tasa)
    try: tasa_interna=tir([-inversion,*flujos])
    except ValueError: tasa_interna=None
    return dict(van=vpn,eva=eva,tir=tasa_interna,recuperacion_descontada=recuperacion([-inversion,*flujos],tasa) if inversion else None,
                base_eva='Indicador de proyecto condicionado: tasa del proyecto asumida como cargo de capital; no EVA empresarial certificado',
                sensibilidades=sensibilidades,fuente=p['fuente'],autorizable=False,
                recomendacion='EVALUAR IMPLEMENTACIÓN CON RESTRICCIONES Y VALIDACIÓN' if vpn>0 else 'NO JUSTIFICADO CON ESTOS SUPUESTOS')


def distinguir_ahorros(*, abc, horas, caja=None, margen_alternativo=None, demanda_confirmada=False):
    if abc is not None: numero(abc,'reducción ABC')
    if horas is not None: numero(horas,'horas liberadas',0)
    if caja is not None: numero(caja,'caja efectiva')
    if margen_alternativo is not None: numero(margen_alternativo,'margen alternativo')
    return dict(reduccion_abc=abc, capacidad_liberada_h=horas, ahorro_efectivo_caja=caja,
                costo_oportunidad=(margen_alternativo if demanda_confirmada else None),
                nota='Magnitudes no aditivas; caja y oportunidad requieren mecanismo independiente y no doble conteo.')


def cartera(proyectos, presupuesto, horas_disponibles):
    """Enumeración exacta pequeña; independencia de flujos declarada, exclusiones y recursos.
    Los VAN solo se suman si todos los proyectos comparten tasa por período,
    horizonte, periodicidad y moneda. No se aplica a carteras con sinergias no
    cuantificadas. No se inventan VAN.
    """
    numero(presupuesto,'presupuesto',0); numero(horas_disponibles,'horas',0)
    if not isinstance(proyectos, (list, tuple)) or len(proyectos)>16:
        raise ValueError('cartera: se admite una lista de hasta 16 proyectos')
    if any(not isinstance(p, dict) for p in proyectos):
        raise ValueError('cartera: cada proyecto debe ser un registro')
    ids=[p.get('id') for p in proyectos]
    if any(not isinstance(i,str) or not i.strip() for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('cartera: identificadores de proyecto únicos y no vacíos')
    if proyectos:
        tasas={numero(p.get('tasa'),'tasa',0) for p in proyectos}
        horizontes={len(p.get('flujos_incrementales')) if isinstance(p.get('flujos_incrementales'),(list,tuple)) else -1 for p in proyectos}
        periodicidades={p.get('periodicidad','PERIODO') for p in proyectos}
        monedas={p.get('moneda','') for p in proyectos}
        if len(tasas)!=1 or len(horizontes)!=1 or 0 in horizontes:
            raise ValueError('cartera: tasa por período y horizonte deben ser iguales y explícitos')
        if len(periodicidades)!=1 or len(monedas)!=1:
            raise ValueError('cartera: periodicidad o moneda incompatibles')
        conocidos=set(ids)
        for p in proyectos:
            excluye=p.get('excluye',[])
            if not isinstance(excluye,(list,tuple)) or any(not isinstance(x,str) for x in excluye):
                raise ValueError(f"cartera: exclusiones inválidas en {p['id']}")
            if (len(set(excluye))!=len(excluye)
                    or any(x not in conocidos or x==p['id'] for x in excluye)):
                raise ValueError(f"cartera: exclusiones inválidas en {p['id']}")
    for p in proyectos:
        if p.get('flujos_independientes') is not True: raise ValueError('dependencia de proyectos no resuelta')
        numero(p['horas'],'horas',0)
    vals={p['id']:evaluar_proyecto(p)['van'] for p in proyectos}
    candidatos=[]
    for n in range(len(proyectos)+1):
        for grupo in combinations(proyectos,n):
            ids={p['id'] for p in grupo}; inv=sum(p['inversion'] for p in grupo); h=sum(p['horas'] for p in grupo)
            if inv<=presupuesto and h<=horas_disponibles and not any(ids.intersection(p.get('excluye',[])) for p in grupo):
                candidatos.append(dict(proyectos=sorted(ids),inversion=inv,horas=h,van=sum(vals[i] for i in ids)))
    candidatos.sort(key=lambda x:(-x['van'],x['inversion'],x['proyectos']))
    return dict(mejor=candidatos[0],factibles=len(candidatos),van_individual=vals,autorizable=False)


def variaciones_volumen_mezcla(base, real):
    """Puente exacto C = Q sum(m_i a_i p_i), por un recurso y nivel homogéneo.

    Cada fila (producto) contiene producción q, consumo por unidad a y precio p.
    Orden de sustitución: volumen, mezcla, eficiencia de consumo, precio. No es
    evidencia causal; los efectos de interacción quedan en el último factor.
    Sin imputaciones a productos nuevos/retirados: se deben separar antes.
    """
    from decimal import Decimal, localcontext
    if not base or set(base) != set(real):
        raise ValueError('Se requieren los mismos productos con producción positiva')
    def D(x):
        numero(x,'factor',0)
        return Decimal(str(x))
    with localcontext() as ctx:
        ctx.prec=40
        b={k:tuple(D(v) for v in base[k]) for k in base}
        r={k:tuple(D(v) for v in real[k]) for k in real}
        if any(len(v)!=3 or v[0]<=0 for v in (*b.values(),*r.values())):
            raise ValueError('Producción positiva y tres factores por producto')
        qb=sum(v[0] for v in b.values()); qr=sum(v[0] for v in r.values())
        etapas=[sum(q*a*p for q,a,p in b.values()),
                sum(qr*q/qb*a*p for q,a,p in b.values()),
                sum(r[k][0]*b[k][1]*b[k][2] for k in b),
                sum(r[k][0]*r[k][1]*b[k][2] for k in b),
                sum(q*a*p for q,a,p in r.values())]
        efectos=dict(zip(('volumen','mezcla','eficiencia','precio'),[float(y-x) for x,y in zip(etapas,etapas[1:])]))
        cambio=float(etapas[-1]-etapas[0]); efectos.update(costo_base=float(etapas[0]),costo_real=float(etapas[-1]),total=cambio,
          diferencia=cambio-sum(efectos.values()),q_base=float(qb),q_real=float(qr))
        return efectos


def puente_consumos(base, real):
    """Agrega por recurso/producto desde filas publicadas por MN01, no recalcula ABC.
    Promedio de precio ponderado por consumo; mantiene externos y transferencias
    separados. Costos del kardex si se adjunta importe_real; en otro caso q_real × p_real publicados. No saldo contable.
    """
    def grupos(d):
        objetos={x['codigo']:x for x in d['objetos']}
        out={}; no_cubierto=[]
        for x in d.get('variaciones',[]):
            o=objetos.get(x['orden']); q=x['q_real']; p=x['p_real']
            if not o or not o['cantidad']>0 or q<=0:
                no_cubierto.append(dict(orden=x['orden'],material=x['material'],importe=x.get('importe_real',q*p)));continue
            nivel='COMPONENTE' if o.get('tipo')=='COMPONENTE' else 'FINAL'
            # Un mismo material y nivel; unidades de producto (no sumar kg y litros).
            key=(nivel,x['material']); prod=o['producto']; g=out.setdefault(key,{}).setdefault(prod,{'ordenes':{},'consumo':0.,'costo':0.})
            g['ordenes'][o['codigo']]=o['cantidad'];g['consumo']+=q;g['costo']+=x.get('importe_real',q*p)
        return out,no_cubierto
    b,nb=grupos(base); r,nr=grupos(real); filas=[]; excluidos=[]
    for key in sorted(b.keys()|r.keys()):
        bb=b.get(key,{}); rr=r.get(key,{})
        comun=bb.keys()&rr.keys()
        def factores(g):
            return {k:(sum(g[k]['ordenes'].values()),g[k]['consumo']/sum(g[k]['ordenes'].values()),g[k]['costo']/g[k]['consumo']) for k in comun}
        if comun:
            vb,vr=factores(bb),factores(rr)
            fila=variaciones_volumen_mezcla(vb,vr)
            filas.append(dict(nivel=key[0],material=key[1],transferencia=key[1].startswith('CMP_'),productos=sorted(comun),factores_base=vb,factores_real=vr,**fila))
        for etiqueta,g in [('base',bb),('real',rr)]:
            for k in sorted(g.keys()-comun): excluidos.append(dict(nivel=key[0],material=key[1],producto=k,periodo=etiqueta,costo=g[k]['costo'],razon='Sin producto comparable con consumo positivo en ambos períodos'))
    def total(g):return sum(p['costo'] for f in g.values() for p in f.values())
    cb=total(b)+sum(x['importe'] for x in nb);cr=total(r)+sum(x['importe'] for x in nr)
    fuera=sum(x['costo']*(1 if x['periodo']=='real' else -1) for x in excluidos)+sum(x['importe'] for x in nr)-sum(x['importe'] for x in nb)
    delta=sum(x['total'] for x in filas)
    return dict(filas=filas,excluidos=excluidos,sin_cantidad_base=nb,sin_cantidad_real=nr,costo_base=cb,costo_real=cr,
       delta_comparable=delta,delta_no_comparable=fuera,diferencia=cr-cb-delta-fuera,
       nota='Puente de consumo valorizado por recurso, no costo total de empresa. No sumar transferencias internas a externos como ahorro. Mezcla de productos, no sustitución de materiales. Eficiencia es intensidad observada, no causa física.')

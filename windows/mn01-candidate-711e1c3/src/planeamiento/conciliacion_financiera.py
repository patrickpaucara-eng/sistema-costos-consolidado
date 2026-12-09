"""Cédulas consultivas sobre rubros declarados; no recostea ni altera PLAN/PRES.

La clasificación opcional pertenece al catálogo contable ya declarado, nunca
se deduce del código, nombre, signo o naturaleza de una cuenta. No certifica
NIIF 18 ni NIIF 5: reproduce las clasificaciones aportadas por el responsable.
"""
from decimal import Decimal
from .estado_optimo import _d, proyectar_optimo


def _clasificacion(catalogo, tipos, atributo):
    cuentas = {k: v for k, v in catalogo.items() if v['tipo'] in tipos}
    faltan = sorted(k for k, v in cuentas.items()
                    if type(v.get(atributo)) is not bool
                    or not isinstance(v.get('fuente_clasificacion'), str)
                    or not v['fuente_clasificacion'].strip())
    return cuentas, faltan


def cedulas_conciliadas(modelo, resultado, estados):
    """Flujos por período, capital de trabajo por saldo; faltante != cero."""
    from .cedulas import fila, faltante
    n = len(resultado['flujos'])
    contabilidad = modelo.get('contabilidad_proyectada')
    if not contabilidad or not estados:
        return {k: [faltante('Faltan apertura y movimientos contables conciliados', n)]
                for k in ('CED_CAP_TRABAJO', 'CED_DISCONTINUADAS')}
    if proyectar_optimo(resultado, **contabilidad) != estados:
        raise ValueError('Clasificación financiera requiere estados conciliados')
    catalogo = contabilidad['catalogo']
    balance, faltan = _clasificacion(catalogo, {'ACTIVO', 'PASIVO'}, 'corriente')
    if faltan:
        ct = [faltante('Falta clasificación corriente y fuente: ' + ', '.join(faltan), n)]
    else:
        ac, pc = [], []
        def saldos_corrientes(saldos):
            a = sum((_d(saldos[k]) for k,v in balance.items() if v['tipo']=='ACTIVO' and v['corriente']), Decimal(0))
            p = -sum((_d(saldos[k]) for k,v in balance.items() if v['tipo']=='PASIVO' and v['corriente']), Decimal(0))
            return a,p
        apertura_a, apertura_p = saldos_corrientes(contabilidad['apertura'])
        for e in estados:
            a,p = saldos_corrientes(e['saldos']); ac.append(a); pc.append(p)
        fin = [a-p for a,p in zip(ac,pc)]
        ini = [apertura_a-apertura_p,*fin[:-1]]
        ct = [fila('Activo corriente declarado','UM',map(float,ac),'CIERRE'),
              fila('Pasivo corriente declarado','UM',map(float,pc),'CIERRE'),
              fila('Capital de trabajo inicial','UM',map(float,ini),'APERTURA'),
              fila('Capital de trabajo final','UM',map(float,fin),'CIERRE'),
              fila('Variación capital de trabajo','UM',[float(b-a) for a,b in zip(ini,fin)])]
        ct.extend(fila(f'Fuente {k}: {v["fuente_clasificacion"]}','Declarado',[None]*n) for k,v in sorted(balance.items()))
    resultado_cuentas, faltan = _clasificacion(catalogo, {'INGRESO','GASTO'}, 'discontinuada')
    if faltan:
        disc = [faltante('Falta clasificación de operación y fuente: ' + ', '.join(faltan),n)]
    else:
        # Los impuestos y gastos financieros forman parte del gasto clasificado
        # por la fuente; no se les asigna una operación por inferencia.
        series = {k: [Decimal(0)]*n for k in ('ic','gc','id','gd')}
        for m in contabilidad['movimientos']:
            for p in m['partidas']:
                v = resultado_cuentas.get(p['cuenta'])
                if v is None: continue
                valor = _d(p['debe'])-_d(p['haber'])
                ingreso = v['tipo']=='INGRESO'
                k = ('i' if ingreso else 'g') + ('d' if v['discontinuada'] else 'c')
                series[k][m['periodo']] += -valor if ingreso else valor
        nc = [i-g for i,g in zip(series['ic'],series['gc'])]
        nd = [i-g for i,g in zip(series['id'],series['gd'])]
        for t,e in enumerate(estados):
            if (abs(series['ic'][t]+series['id'][t]-_d(e['ingresos']))>Decimal('0.01')
                or abs(series['gc'][t]+series['gd'][t]-_d(e['gastos']))>Decimal('0.01')
                or abs(nc[t]+nd[t]-_d(e['neto']))>Decimal('0.01')):
                raise ValueError('Operaciones declaradas no concilian con ER')
        disc = [fila(etiqueta,'UM',map(float,serie)) for etiqueta,serie in (
            ('Ingresos operaciones continuadas',series['ic']),('Gastos operaciones continuadas',series['gc']),
            ('Resultado operaciones continuadas',nc),('Ingresos operaciones discontinuadas',series['id']),
            ('Gastos operaciones discontinuadas',series['gd']),('Resultado operaciones discontinuadas',nd),
            ('Resultado total conciliado',[a+b for a,b in zip(nc,nd)]) )]
        disc.extend(fila(f'Fuente {k}: {v["fuente_clasificacion"]}','Declarado',[None]*n) for k,v in sorted(resultado_cuentas.items()))
    return {'CED_CAP_TRABAJO':ct,'CED_DISCONTINUADAS':disc}

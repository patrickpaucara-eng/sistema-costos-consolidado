"""Diagnóstico auxiliar: núcleo infactible por grupos y déficit mínimo unilateral.

Nunca modifica el modelo de producción ni aprueba una relajación. Los límites
están en unidades de la fila; no se suman dinero, horas y materiales.
"""
from copy import deepcopy
from math import isfinite, inf
from time import monotonic
from .optimizador import Modelo, total, sumar, term


def _submodelo(modelo, filas):
    """Replica dominios y solo las filas indicadas; conserva el original."""
    m = deepcopy(modelo)
    m.filas = [deepcopy(modelo.filas[i]) for i in filas]
    return m


def _validar_grupos(m, grupos):
    """Cada fila pertenece exactamente a un grupo, sin omisiones."""
    if not isinstance(grupos,dict) or any(not isinstance(k,str) or not k.strip() or not isinstance(v,(list,tuple)) for k,v in grupos.items()):
        raise ValueError('Grupos inválidos')
    ids = [i for v in grupos.values() for i in v]
    if any(type(i) is not int for i in ids) or sorted(ids) != list(range(len(m.filas))):
        raise ValueError('Grupos deben particionar todas las filas')


def _probar(modelo, grupos, activos, limite, backend):
    """Solo un estado demostrado sirve para reducir un núcleo."""
    restante = limite-monotonic()
    if restante <= 0:
        return 'Límite'
    filas = sorted(i for k in activos for i in grupos[k])
    estado,_ = _submodelo(modelo,filas).resolver({},backend,restante)
    return estado


def nucleo_conflicto(modelo, grupos, *, backend='pulp', tiempo=10):
    """Núcleo por eliminación de grupos; irreducible solo si todas las pruebas concluyen.

    No es IIS de filas individuales ni prueba de cardinalidad mínima. Incluye
    siempre dominios de variables. La cota de tiempo es compartida.
    """
    _validar_grupos(modelo,grupos)
    if type(tiempo) not in (int,float) or not isfinite(tiempo) or tiempo <= 0:
        raise ValueError('Tiempo inválido')
    limite = monotonic()+tiempo
    activos = list(grupos)
    estado = _probar(modelo,grupos,activos,limite,backend)
    if estado != 'Infeasible':
        return dict(estado=estado,grupos=[],irreducible=False,pruebas=[])
    pruebas = []
    for k in list(activos):
        candidatos = [a for a in activos if a != k]
        e = _probar(modelo,grupos,candidatos,limite,backend)
        pruebas.append(dict(sin=k,estado=e))
        if e == 'Infeasible':
            activos = candidatos
    certificado = all(p['estado'] in ('Optimal','Infeasible') for p in pruebas)
    return dict(estado='Infeasible',grupos=activos,irreducible=certificado,pruebas=pruebas,
                aviso='Dominio fijo; núcleo por grupos, no reparación autorizada')


def deficit_fila(modelo, fila, lado, *, backend='pulp', tiempo=10):
    """Mínima relajación de UN límite manteniendo todas las otras restricciones.

    Si otra causa impide factibilidad, no devuelve cero ni inventa corrección.
    """
    if type(fila) is not int or not 0 <= fila < len(modelo.filas) or lado not in ('inferior','superior'):
        raise ValueError('Fila/lado inválido')
    a,l,u = modelo.filas[fila]
    if not isfinite(l if lado=='inferior' else u):
        raise ValueError('Límite no finito')
    m = _submodelo(modelo,[i for i in range(len(modelo.filas)) if i!=fila])
    j = m.var('diagnostico_holgura:'+str(len(m.nombres)),0,inf)
    if lado=='inferior':
        m.restr(sumar(a,term(j,1)),l=l)
        m.restr(a,u=u)
    else:
        m.restr(sumar(a,term(j,-1)),u=u)
        m.restr(a,l=l)
    estado,x = m.resolver(term(j,1),backend,tiempo)
    return dict(estado=estado, fila=fila,lado=lado,deficit=float(x[j]) if x is not None and estado=='Optimal' else None,
                aviso='Solo diagnóstico; no se aplicó ninguna relajación')

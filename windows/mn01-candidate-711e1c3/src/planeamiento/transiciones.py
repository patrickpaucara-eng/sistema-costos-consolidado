"""Máquinas de estado PRES V3; vocabulario publicado, no tablas nuevas."""
MAQUINAS = {'COMPROMISO': {'propuesto': {'comprometido'}, 'comprometido': {'en ejecución', 'cancelado'},
    'en ejecución': {'ejecutado', 'cancelado'}, 'ejecutado': set(), 'cancelado': set()},
    'CUENTA-PARTIDA': {'abierta': {'bloqueada'}, 'bloqueada': {'cerrada'}, 'cerrada': set()},
    'PLAN-FINANCIAMIENTO': {'propuesto': {'desembolsado'}, 'desembolsado': {'pagado'}, 'pagado': set()},
    'PROYECTO-INVERSIÓN': {'propuesto': {'elegido'}, 'elegido': {'aprobado'}, 'aprobado': {'en ejecución'},
    'en ejecución': {'cerrado'}, 'cerrado': set()}}

def transicion(entidad, origen, destino):
    """Verifica que la transición pertenece a la máquina PRES."""
    if destino not in MAQUINAS.get(entidad, {}).get(origen, set()):
        raise ValueError('transición PRES no permitida')
    return destino

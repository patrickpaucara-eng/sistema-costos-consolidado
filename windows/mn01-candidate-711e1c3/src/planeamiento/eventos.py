"""N0: catálogo de recepción V3. El motor de reproducción anterior queda en legado.
No simula que registra hechos ni que reoptimiza: esa integración sigue pendiente.
"""
from .especificacion import EVENTOS
TIPOS_EVENTO = tuple((e[0] for e in EVENTOS))
TICKET_DE_EVENTO = {e[0]: e[2] for e in EVENTOS}
PEDIDO = TIPOS_EVENTO[0]
DATO_MAESTRO = TIPOS_EVENTO[-1]

def compromiso_desde_pedido(hecho):
    """Proyección sin persistir de pedido aceptado en A a COMPROMISO.
    La asignación contra CUENTA-PARTIDA, idempotencia, registro y disparo son integración pendiente.
    No se genera una OT de A ni se asume una multa.
    """
    from datetime import date
    from .sintesis import monto
    if hecho.get('tipo') != PEDIDO:
        raise ValueError('se espera un pedido aceptado en A')
    for k in ('ot', 'cliente', 'fecha_entrega', 'precio', 'multa'):
        if k not in hecho or hecho[k] is None:
            raise ValueError(f'falta {k}')
    for k in ('ot', 'cliente'):
        if not isinstance(hecho[k], str) or not hecho[k].strip():
            raise ValueError(f'{k} obligatorio')
    f = hecho['fecha_entrega']
    if not isinstance(f, str) or date.fromisoformat(f).isoformat() != f:
        raise ValueError('fecha de entrega inválida')
    return dict(origen_a=hecho['ot'], cliente=hecho['cliente'], fecha_entrega=f, monto=monto(hecho['precio']),
        multa=monto(hecho['multa']), estado='comprometido')


def compromisos_desde_pedido(hecho):
    """Proyecta una OT a un compromiso por actividad explícitamente asignada.

    Recurso, período e importe reservado son datos de entrada, nunca
    calculados desde el precio de venta. No es un adaptador de C39.
    La forma histórica de un solo compromiso se conserva para regresión.
    """
    from .sintesis import monto

    pedido = compromiso_desde_pedido(hecho)
    if 'actividades' not in hecho:
        return [dict(pedido, id=hecho['compromiso'], partida=hecho['partida'],
                     importe_comprometido=monto(hecho['importe_comprometido']))]
    actividades = hecho['actividades']
    if not isinstance(actividades, list) or not actividades:
        raise ValueError('actividades explícitas del pedido requeridas')
    resultado = []
    ids = set()
    codigos = set()
    _actividades_del_pedido(actividades, resultado, ids, codigos, pedido, monto)
    return resultado


def _aceptar_pedido(estado, hecho):
    """Reserva todas las partidas en la copia transaccional del estado."""
    from .sintesis import monto

    compromisos = compromisos_desde_pedido(hecho)
    if any(c.get('origen_a') == hecho['ot'] for c in estado['compromisos'].values()):
        raise ValueError('pedido/compromiso duplicado')
    afectados = []
    for compromiso in compromisos:
        ident = compromiso['id']
        if ident in estado['compromisos']:
            raise ValueError('pedido/compromiso duplicado')
        recurso = compromiso.get('recurso')
        if recurso is not None and estado['recursos'] and recurso not in estado['recursos']:
            raise ValueError('recurso no registrado')
        partida = estado['partidas'][compromiso['partida']]
        importe = compromiso['importe_comprometido']
        reservado = monto(partida['comprometido'])
        disponible = monto(partida['asignado']) - reservado - monto(partida['ejecutado'])
        if importe > disponible:
            raise ValueError('disponible insuficiente')
        partida['comprometido'] = reservado + importe
        estado['compromisos'][ident] = compromiso
        afectados.append(ident)
    return afectados


def _recibir_compra(s, h, ident, alertas):
    """Aplica el hecho validado recibir compra a la copia transaccional."""
    from datetime import date
    from .sintesis import monto
    c = s['compromisos'][h['compromiso']]
    q = monto(h['cantidad'])
    importe = monto(h['importe_a'])
    doc = h['documento']
    p = s['partidas'][c['partida']]
    if c.get('tipo') != 'COMPRA' or c['estado'] != 'comprometido' or doc in s['documentos']:
        raise ValueError('compra o documento inválido')
    total = monto(c['cantidad'])
    rec = monto(c.get('cantidad_recibida', 0))
    saldo = monto(c.get('saldo_comprometido', c['importe_comprometido']))
    if not 0 < q <= total - rec:
        raise ValueError('recepción excede cantidad pendiente o es cero')
    liberar = saldo if q == total - rec else saldo * q / (total - rec)
    if liberar > monto(p['comprometido']):
        raise ValueError('compromiso no concilia con partida')
    p['comprometido'] = monto(p['comprometido']) - liberar
    p['ejecutado'] = monto(p['ejecutado']) + importe
    c['cantidad_recibida'] = rec + q
    c['saldo_comprometido'] = saldo - liberar
    c['importe_recibido'] = monto(c.get('importe_recibido', 0)) + importe
    if q == total - rec:
        c['estado'] = 'terminado'
        c['fecha_real'] = h['fecha']
    if importe != liberar:
        alertas.append('variación de precio contra compromiso')
    if monto(p['asignado']) - monto(p['comprometido']) - monto(p['ejecutado']) < 0:
        alertas.append('partida sobreejecutada; hecho conservado')
    date.fromisoformat(h['vencimiento'])
    s['documentos'][doc] = dict(tipo='PAGAR', saldo=importe, vencimiento=h['vencimiento'],
        origen=c['id'])
    af = [c['id']]
    return af


def _registrar_parada(s, h, ident, alertas):
    """Aplica el hecho validado registrar parada a la copia transaccional."""
    from datetime import date
    from .sintesis import monto
    r = s['recursos'][h['recurso']]
    a = date.fromisoformat(h['desde'])
    b = date.fromisoformat(h['hasta'])
    if a > b or h['accion'] not in ('parar', 'reiniciar'):
        raise ValueError('ventana/acción inválida')
    r.setdefault('ventanas',
        []).append(dict(desde=h['desde'], hasta=h['hasta'], accion=h['accion'], evento=ident))
    af = [k for k,
        v in s['compromisos'].items() if v.get('recurso') == h['recurso'] and v['estado'] in ('comprometido', 'en_ejecucion')]
    return af


def _registrar_pago(s, h, ident, alertas):
    """Aplica el hecho validado registrar pago a la copia transaccional."""
    from datetime import date
    from .sintesis import monto
    doc = s['documentos'][h['documento']]
    a = monto(h['monto'])
    tes = h['tesoreria']
    saldo = monto(doc['saldo'])
    caja = s['tesoreria'][tes]
    from decimal import Decimal
    if isinstance(caja, bool) or not isinstance(caja, (Decimal, int, float)):
        raise ValueError('saldo tesorería inválido')
    caja = Decimal(str(caja))
    if not caja.is_finite():
        raise ValueError('saldo tesorería inválido')
    if doc['tipo'] not in ('COBRAR', 'PAGAR') or not 0 < a <= saldo:
        raise ValueError('importe o documento inválido')
    nuevo = caja + a if doc['tipo'] == 'COBRAR' else caja - a
    if nuevo < 0:
        alertas.append('tesorería negativa; pago real conservado, requiere conciliación')
    s['tesoreria'][tes] = nuevo
    doc['saldo'] = saldo - a
    af = [doc.get('origen', h['documento'])]
    return af


def _registrar_no_conformidad(s, h, ident, alertas):
    """Aplica el hecho validado registrar no conformidad a la copia transaccional."""
    from datetime import date
    from .sintesis import monto
    c = s['compromisos'][h['compromiso']]
    q = monto(h['cantidad_mala'])
    if not q or q > monto(c['cantidad']):
        raise ValueError('cantidad no conforme inválida')
    c['cantidad_reproceso'] = monto(c.get('cantidad_reproceso', 0)) + q
    af = [c['id']]
    return af

class EstadoPlan:
    """Receptor provisional en memoria, con copia transaccional e idempotencia por id externo.
    El registro de hechos es evidencia de CORRIDA, no tabla persistente nueva.
    No ejecuta el solver al registrar: devuelve horizonte solicitado para el coordinador.
    """

    def __init__(self, *, compromisos=None, documentos=None, tesoreria=None, partidas=None, parametros=None,
        recursos=None):
        """Inicializa las vistas de estado y el registro de hechos."""
        from copy import deepcopy
        self._s = deepcopy(dict(compromisos=compromisos or {}, documentos=documentos or {},
            tesoreria=tesoreria or {}, partidas=partidas or {}, parametros=parametros or {},
            recursos=recursos or {}, hechos={}))

    def estado(self):
        """Devuelve una copia del estado."""
        from copy import deepcopy
        return deepcopy(self._s)

    def historial_maestro(self, clave):
        """Obtiene los valores históricos de una clave."""
        return self.estado()['parametros'].get(clave, [])

    def valor_vigente(self, clave, fecha):
        """Consulta el valor de un parámetro en una fecha."""
        from .parametros import vigente
        return vigente(self.historial_maestro(clave), fecha)

    def registrar(self, h):
        """Aplica un hecho validado de forma transaccional e idempotente."""
        from copy import deepcopy
        from datetime import date
        from .sintesis import monto
        from .parametros import cambiar
        try:
            if not isinstance(h, dict) or not isinstance(h.get('id'), str) or (not h['id']):
                raise ValueError('id de evento externo requerido')
            h = deepcopy(h)
            ident = h['id']
            tipo = h['tipo']
            s = self.estado()
            alertas = []
            if ident in s['hechos']:
                if s['hechos'][ident] != h:
                    raise ValueError('id ya usado con contenido distinto')
                return dict(aceptado=True, repetido=True, afectados=[], recalcular=None)
            date.fromisoformat(h['fecha'])
            if 'fuente_a' in h:
                from .enlace_pres import aplicar_hecho
                af = aplicar_hecho(s, h, alertas)
            else:
                if tipo not in TIPOS_EVENTO:
                    raise ValueError('evento desconocido')
                af = _despachar_hecho(s, h, ident, tipo, alertas, cambiar)
            s['hechos'][ident] = h
            self._s = s
            return dict(aceptado=True, repetido=False, afectados=af,
                recalcular='cercano' if tipo not in (TIPOS_EVENTO[-1],) else 'cercano_y_lejano',
                pendiente='resolver y confirmar K4', alertas=alertas)
        except (KeyError, ValueError, TypeError, ArithmeticError) as e:
            return dict(aceptado=False, errores=[str(e)], afectados=[], recalcular=None)


def _actividades_del_pedido(actividades, resultado, ids, codigos, pedido, monto):
    """Valida y proyecta los compromisos sin duplicar precio ni multa."""
    for actividad in actividades:
        if not isinstance(actividad, dict):
            raise ValueError('actividad inválida')
        for campo in ('id', 'actividad', 'recurso', 'partida'):
            valor = actividad[campo]
            if not isinstance(valor, str) or not valor.strip():
                raise ValueError(f'{campo} de actividad obligatorio')
        periodo = actividad['periodo']
        if not ((type(periodo) is int and periodo >= 0) or
                (isinstance(periodo, str) and periodo.strip())):
            raise ValueError('período de actividad inválido')
        ident = actividad['id']
        codigo = actividad['actividad']
        if ident in ids or codigo in codigos:
            raise ValueError('compromiso o actividad duplicados')
        ids.add(ident)
        codigos.add(codigo)
        importe = monto(actividad['importe_comprometido'])
        # No duplicar el precio ni la multa de la OT en sus actividades.
        resultado.append(dict(
            id=ident, origen_a=pedido['origen_a'], cliente=pedido['cliente'],
            fecha_entrega=pedido['fecha_entrega'], estado='comprometido',
            actividad=codigo, recurso=actividad['recurso'], periodo=periodo,
            partida=actividad['partida'], importe_comprometido=importe,
        ))


def _despachar_hecho(s, h, ident, tipo, alertas, cambiar):
    """Aplica los efectos de cada tipo de hecho en el estado de trabajo."""
    af = []
    if tipo == PEDIDO:
        af = _aceptar_pedido(s, h)
    elif tipo == TIPOS_EVENTO[1]:
        af = _recibir_compra(s, h, ident, alertas)
    elif tipo == TIPOS_EVENTO[2]:
        af = _registrar_parada(s, h, ident, alertas)
    elif tipo == TIPOS_EVENTO[3]:
        af = _registrar_pago(s, h, ident, alertas)
    elif tipo == TIPOS_EVENTO[4]:
        af = _registrar_no_conformidad(s, h, ident, alertas)
    else:
        clave = h['entidad']
        s['parametros'][clave] = cambiar(s['parametros'].get(clave, []), h['valor'], h['vigencia'])
        af = [k for k, v in s['compromisos'].items() if v['estado'] == 'comprometido']
    return af

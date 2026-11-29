"""C8–C10: fixtures de taller explícitos, independientes del contrato C39."""
from datetime import date, timedelta
from time import perf_counter

import pytest

from planeamiento.coordinador import Coordinador
from planeamiento.eventos import DATO_MAESTRO, PEDIDO, TIPOS_EVENTO, EstadoPlan
from planeamiento.programacion import programar


def _verificar_slots(tareas, capacidad, resultado):
    """Verificación independiente: no solapamientos, ventanas ni paradas."""
    por_id = {t['id']: t for t in tareas}
    ubicaciones = {t['id']: t for t in resultado['programacion']}
    assert len(ubicaciones) == len(resultado['programacion']) == len(tareas)
    assert set(ubicaciones) == set(por_id)
    ocupados = set()
    for ident, ubicacion in ubicaciones.items():
        tarea = por_id[ident]
        recurso, inicio = ubicacion['recurso'], ubicacion['inicio']
        assert recurso in tarea['recursos']
        assert tarea.get('inicio_min', 0) <= inicio
        fin = inicio + tarea['duracion']
        assert fin <= tarea.get('fin_max', len(capacidad[recurso]))
        for turno in range(inicio, fin):
            assert capacidad[recurso][turno] == 1
            assert (recurso, turno) not in ocupados
            ocupados.add((recurso, turno))
        for anterior in tarea.get('predecesoras', []):
            assert ubicaciones[anterior]['inicio'] + por_id[anterior]['duracion'] <= inicio
        if tarea.get('en_curso'):
            assert [recurso, inicio] == tarea['comunicado']
    return ubicaciones


def test_c8_reprogramacion_20_ot_3_recursos_48_turnos_cbc(record_property):
    """Cronometra la reoptimización tras la falla de R2 desde el turno 5."""
    recursos = ['R1', 'R2', 'R3']
    capacidad = {r: [1] * 48 for r in recursos}
    tareas = [dict(id=f'OT-{i:02d}', duracion=2, recursos=recursos,
                   comunicado=[recursos[i % 3], 2 * (i // 3)], en_curso=(i == 0))
              for i in range(20)]
    inicial = programar(tareas, capacidad, backend='pulp', tiempo=10)
    assert inicial['estado'] == 'Optimal' and inicial['cambios'] == 0
    _verificar_slots(tareas, capacidad, inicial)
    # Turnos numerados desde 1; falla a partir del turno 5 (índice 4).
    capacidad['R2'][4:] = [0] * 44
    inicio = perf_counter()
    resultado = programar(tareas, capacidad, backend='pulp', tiempo=10)
    segundos = perf_counter() - inicio
    record_property('segundos_cbc', segundos)
    print(f'C8 PuLP/CBC: {segundos:.6f} s; {resultado.get("cambios")} cambios')
    assert resultado['estado'] == 'Optimal'
    assert segundos <= 10
    posiciones = _verificar_slots(tareas, capacidad, resultado)
    # Cota inferior independiente: todo compromiso que toca R2 fuera de
    # servicio debe cambiar. Una solución que iguala la cota es mínima.
    obligatorios = sum(t['comunicado'][0] == 'R2' and t['comunicado'][1] + t['duracion'] > 4
                       for t in tareas)
    cambios = sum([posiciones[t['id']]['recurso'], posiciones[t['id']]['inicio']]
                  != t['comunicado'] for t in tareas)
    assert resultado['cambios'] == cambios == obligatorios == 5
    assert resultado['pendiente'].startswith('confirmación K4')


def _pedido_actividades():
    """Datos de entrada sintéticos; C39 no se supone ni se consume."""
    actividades = [dict(id=f'C-{a}', actividad=a, recurso=r, periodo=p,
                        partida='P', importe_comprometido=importe)
                   for a, r, p, importe in [('DES', 'R1', 0, 10),
                                             ('BOB', 'R2', 1, 20),
                                             ('PRU', 'R3', 2, 30)]]
    return dict(id='E-OT', tipo=PEDIDO, fecha='2026-11-29', ot='OT-1', cliente='X',
                fecha_entrega='2026-12-03', precio=150, multa=10, actividades=actividades)


def test_c9_pedido_crea_tres_compromisos():
    """Las actividades nacen con asignación explícita; no triplican el precio."""
    estado = EstadoPlan(partidas={'P': dict(asignado=100, comprometido=0, ejecutado=0)},
                        recursos={r: {} for r in ('R1', 'R2', 'R3')})
    hecho = _pedido_actividades()
    resultado = estado.registrar(hecho)
    assert resultado['aceptado'] and len(resultado['afectados']) == 3
    compromisos = estado.estado()['compromisos']
    assert {(c['actividad'], c['recurso'], c['periodo']) for c in compromisos.values()} == {
        ('DES', 'R1', 0), ('BOB', 'R2', 1), ('PRU', 'R3', 2)}
    assert all(c['origen_a'] == 'OT-1' and c['estado'] == 'comprometido'
               for c in compromisos.values())
    assert sum(c['importe_comprometido'] for c in compromisos.values()) == 60
    assert estado.estado()['partidas']['P']['comprometido'] == 60
    assert all('monto' not in c for c in compromisos.values())
    antes = estado.estado()
    assert estado.registrar(hecho)['repetido']
    assert estado.estado() == antes
    assert not estado.registrar(hecho | {'id': 'OT-REPETIDA'})['aceptado']
    assert estado.estado() == antes


def test_c9_reserva_atomica_si_ultima_actividad_no_tiene_disponible():
    estado = EstadoPlan(partidas={'P': dict(asignado=59, comprometido=0, ejecutado=0)})
    antes = estado.estado()
    assert not estado.registrar(_pedido_actividades())['aceptado']
    assert estado.estado() == antes


def _ot(ident, comunicado, recursos, *, cantidad=1, receta=None):
    """OT con datos A sintéticos y rentabilidad constante entre períodos."""
    return dict(id=ident, cantidad=cantidad, precio_total=100 * cantidad,
                costo_venta_a=20 * cantidad, pago_operativo=20 * cantidad,
                entrega=5, multa=0, comunicado=comunicado,
                actividades={'ACT': {r: 1 for r in recursos}}, receta=receta or {})


def _taller(ordenes):
    """Modelo de seis días, dos slots por día; períodos y recursos explícitos."""
    recursos = ['R1', 'R2', 'R3']
    capacidad = {r: [2] * 6 for r in recursos}
    tareas = [dict(id=o['id'] + ':ACT', ot=o['id'], actividad='ACT', duracion=2,
                   recursos=list(o['actividades']['ACT']),
                   comunicado=[next(iter(o['actividades']['ACT'])), 2 * o['comunicado']])
              for o in ordenes]
    return dict(T=6, M=1, caja_inicial=1000, caja_min=0, capacidad=capacidad,
                ordenes=ordenes, penalizacion_cambio=10,
                cercano=dict(periodos=[t for t in range(6) for _ in range(2)],
                             capacidad={r: [1] * 12 for r in recursos}, tareas=tareas))


def _parar(modelo, recursos, dias):
    """Aplica el calendario explícito del fixture a ambos horizontes."""
    for recurso in recursos:
        for dia in dias:
            modelo['capacidad'][recurso][dia] = 0
            modelo['cercano']['capacidad'][recurso][2 * dia:2 * dia + 2] = [0, 0]
    return modelo


def _adaptar_fixture(modelo, estado, hecho):
    """Solo traduce hechos sintéticos de estas pruebas, no datos reales de A."""
    if hecho['tipo'] == DATO_MAESTRO:
        cambio = hecho['valor']
        if hecho['entidad'] == 'llegada confirmada M':
            modelo['materiales']['M']['llegadas'] = cambio
        elif hecho['entidad'] == 'cancelacion confirmada OT':
            modelo['ordenes'] = [o for o in modelo['ordenes'] if o['id'] != cambio]
            modelo['cercano']['tareas'] = [t for t in modelo['cercano']['tareas'] if t['ot'] != cambio]
        else:
            raise ValueError('dato del fixture desconocido')
    elif hecho['tipo'] == TIPOS_EVENTO[2]:
        recursos = list(modelo['capacidad']) if hecho['recurso'] == 'PLANTA' else [hecho['recurso']]
        _parar(modelo, recursos, hecho['dias_fixture'])
    else:
        raise ValueError('hecho del fixture desconocido')
    return modelo


def _ejecutar_evento(tmp_path, modelo, hecho, cambios_minimos, canceladas=()):
    """Exige nuevo borrador factible, mínimo de cambios y vigente inalterado."""
    recursos = {r: {} for r in (*modelo['capacidad'], 'PLANTA')}
    c = Coordinador(tmp_path / 'estado.json', estado=dict(recursos=recursos), modelo=modelo,
                    version_a='FIXTURE [SUPUESTO: falta C39]', adaptador=_adaptar_fixture,
                    backend='pulp')
    inicial = c.planificar_inicial(tiempo=10)
    assert inicial['estado'] == 'Optimal', inicial
    vigente = c.aprobar('V-0', 0, 'GERENTE')
    antes = {x['id']: (x['recurso'], x['inicio']) for x in vigente['programacion_fina']}
    assert antes == {t['id']: tuple(t['comunicado']) for t in modelo['cercano']['tareas']}
    recibido = c.registrar(hecho, tiempo=10)
    assert recibido['aceptado'] and recibido['corrida']['estado'] == 'Optimal', recibido
    estado = c.estado()
    assert estado['vigente'] == vigente
    assert estado['borrador']['estado'] == 'borrador'
    assert estado['borrador']['anterior'] == 'V-0'
    assert estado['revision'] == 1 and c.verificar_replay()
    sol = recibido['corrida']['resultado']
    despues = {x['id']: (x['recurso'], x['inicio']) for x in sol['programacion_fina']}
    assert set(despues) == set(antes) - {i + ':ACT' for i in canceladas}
    assert sum(antes[i] != despues[i] for i in despues) == cambios_minimos
    _verificar_slots(estado['modelo']['cercano']['tareas'], estado['modelo']['cercano']['capacidad'],
                     dict(programacion=sol['programacion_fina']))
    assert all(x >= -1e-6 for x in sol['caja'])
    assert all(x >= -1e-6 for x in sol['inventario'].values())
    return sol


def _dato_maestro(entidad, valor):
    return dict(id='E1', tipo=DATO_MAESTRO, fecha='2026-11-29',
                vigencia='2026-11-29', entidad=entidad, valor=valor)


def _hecho_parada(recurso, dias):
    return dict(id='E1', tipo=TIPOS_EVENTO[2], fecha='2026-11-29', recurso=recurso,
                desde='2026-11-29', hasta=(date(2026, 11, 29) + timedelta(days=max(dias))).isoformat(),
                accion='parar', dias_fixture=dias)


def test_c10_camion_no_llega(tmp_path):
    """A necesita material; B no. Solo A debe desplazarse al día 1."""
    d = _taller([_ot('A', 0, ['R1'], receta={'M': 1}), _ot('B', 0, ['R3'])])
    d['materiales'] = {'M': dict(inicial=0, llegadas=[1, 0, 0, 0, 0, 0],
                                limite_compra=0, precio_compra_a=10)}
    hecho = _dato_maestro('llegada confirmada M', [0, 1, 0, 0, 0, 0])
    sol = _ejecutar_evento(tmp_path, d, hecho, cambios_minimos=1)
    assert sol['programacion'] == {'A': 1, 'B': 0}
    assert sol['inventario']['M:0'] == 0


def test_c10_clausura_dos_dias(tmp_path):
    """Dos días cerrados; las dos OT afectadas cambian y la restante no."""
    d = _taller([_ot('A', 0, ['R1']), _ot('B', 1, ['R2']), _ot('C', 4, ['R3'])])
    sol = _ejecutar_evento(tmp_path, d, _hecho_parada('PLANTA', [0, 1]), cambios_minimos=2)
    assert min(sol['programacion'].values()) >= 2
    assert sol['programacion']['C'] == 4


def test_c10_cancelacion_pedido_grande(tmp_path):
    """La cancelación confirmada libera recursos; no mueve las otras OT."""
    d = _taller([_ot('GRANDE', 0, ['R1'], cantidad=2), _ot('B', 1, ['R1']), _ot('C', 2, ['R3'])])
    hecho = _dato_maestro('cancelacion confirmada OT', 'GRANDE')
    sol = _ejecutar_evento(tmp_path, d, hecho, cambios_minimos=0, canceladas=('GRANDE',))
    assert sol['programacion'] == {'B': 1, 'C': 2}
    assert sol['utilidad'] == pytest.approx(160)


def test_c10_falla_maquina(tmp_path):
    """R2 no está disponible; A se reasigna, B conserva el comunicado."""
    d = _taller([_ot('A', 0, ['R2', 'R1']), _ot('B', 1, ['R3'])])
    sol = _ejecutar_evento(tmp_path, d, _hecho_parada('R2', list(range(6))), cambios_minimos=1)
    assert ('A', 'ACT', 'R1', 0) in sol['asignacion']
    assert sol['programacion']['B'] == 1

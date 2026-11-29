"""S6-3/5: mismo taller C10, flujo completo y JSON sin efectos laterales."""
from copy import deepcopy
import json
import pytest
from planeamiento.confirmacion import diferencias, aprobacion_automatica
from planeamiento.coordinador import Coordinador
from planeamiento.parametros import cambiar
from planeamiento.politicas_vigencia import parametros_arranque
from planeamiento.vistas import vista_gerente, vista_operario
from test_s5_reprogramacion import _ot, _taller, _dato_maestro, _hecho_parada, _adaptar_fixture


def escenario(nombre):
    if nombre == 'camion':
        d = _taller([_ot('A', 0, ['R1'], receta={'M': 1}), _ot('B', 0, ['R3'])])
        d['materiales'] = {'M': dict(inicial=0, llegadas=[1, 0, 0, 0, 0, 0], limite_compra=0, precio_compra_a=10)}
        return d, _dato_maestro('llegada confirmada M', [0, 1, 0, 0, 0, 0]), 1
    if nombre == 'clausura':
        d = _taller([_ot('A', 0, ['R1']), _ot('B', 1, ['R2']), _ot('C', 4, ['R3'])])
        return d, _hecho_parada('PLANTA', [0, 1]), 2
    if nombre == 'cancelacion':
        d = _taller([_ot('GRANDE', 0, ['R1'], cantidad=2), _ot('B', 1, ['R1']), _ot('C', 2, ['R3'])])
        return d, _dato_maestro('cancelacion confirmada OT', 'GRANDE'), 1
    d = _taller([_ot('A', 0, ['R2', 'R1']), _ot('B', 1, ['R3'])])
    return d, _hecho_parada('R2', list(range(6))), 1


def iniciar(tmp_path, nombre, modo='SIEMPRE'):
    d, hecho, cambios = escenario(nombre)
    hs = parametros_arranque('2026-11-28', horas_turno=8)
    if modo != 'SIEMPRE':
        hs['modo_confirmacion'] = cambiar(hs['modo_confirmacion'], dict(modo=modo, n=2, autorizado_por='DUEÑO'), '2026-11-29')
    d.update(parametros_vigencia=hs, fecha_corte='2026-11-28')
    c = Coordinador(tmp_path / 'estado.json', estado=dict(recursos={r: {} for r in (*d['capacidad'], 'PLANTA')}), modelo=d, version_a='FIXTURE', adaptador=_adaptar_fixture, backend='pulp')
    assert c.planificar_inicial()['estado'] == 'Optimal'
    assert vista_operario(c.estado(), 'R1', 0)['instrucciones'] == []
    vigente = c.aprobar('V-0', 0, 'GERENTE')
    return c, hecho, cambios, vigente


@pytest.mark.parametrize('nombre', ['camion', 'clausura', 'cancelacion', 'falla'])
def test_c10_k4_siempre_evento_propuesta_aprobacion(tmp_path, nombre):
    """C10 conserva vigente; cambios esperados 1, 2, 1 (baja), 1; después aprueba."""
    c, hecho, cambios, vigente = iniciar(tmp_path, nombre)
    r = c.registrar(hecho)
    assert r['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['vigente'] == vigente
    assert len(s['borrador']['cambios']) == cambios
    g = vista_gerente(s)
    assert g['propuesta']['id'] == 'V-1'
    assert g['caja_minima'] == 0
    assert [x['accion'] for x in g['propuesta']['acciones']] == ['aprobar', 'rechazar', 'ajustar']
    assert vista_operario(s, 'R1', 0)['version'] == 'V-0'
    nueva = c.aprobar('V-1', 1, 'GERENTE')
    assert nueva['aprobador'] == 'GERENTE'
    assert nueva['aprobado_en']
    assert c.estado()['borrador'] is None
    assert vista_operario(c.estado(), 'R1', 0)['version'] == 'V-1'
    assert vista_gerente(c.estado())['propuesta'] is None
    assert json.dumps(g, ensure_ascii=False)


def test_k4_auto_si_menos_de_dos_y_limite(tmp_path):
    """Con umbral 2, un cambio se activa; exactamente 2 queda pendiente."""
    c, hecho, _, _ = iniciar(tmp_path, 'camion', 'AUTO_SI_CAMBIOS_MENORES_A')
    assert c.registrar(hecho)['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['borrador'] is None
    assert s['vigente']['id'] == 'V-1'
    assert s['vigente']['aprobador'] == 'DUEÑO'
    assert s['vigente']['modo_aprobacion'] == 'AUTO'
    assert not aprobacion_automatica(dict(modo='AUTO_SI_CAMBIOS_MENORES_A', n=2), dict(cambios=[{}, {}]), s['vigente'])


def test_k4_rechazar_y_ajustar(tmp_path):
    """Rechazo no activa; ajuste infactible no cambia estado; ajuste válido se certifica."""
    c, hecho, _, v = iniciar(tmp_path, 'camion')
    c.registrar(hecho)
    antes = c.estado()
    with pytest.raises(ValueError):
        c.ajustar('V-1', 1, 'GERENTE', {'z:A:0': 1})
    assert c.estado() == antes
    nueva = c.ajustar('V-1', 1, 'GERENTE', {'z:A:2': 1})
    assert nueva['programacion']['A'] == 2
    assert nueva['modo_aprobacion'] == 'AJUSTE'
    assert nueva['aprobador'] == 'GERENTE'
    other = tmp_path / 'otro'
    other.mkdir()
    c2, h2, _, v2 = iniciar(other, 'falla')
    c2.registrar(h2)
    rechazo = c2.rechazar('V-1', 1, 'GERENTE', 'Validar parada')
    assert rechazo['estado'] == 'rechazada'
    assert c2.estado()['vigente'] == v2
    assert c2.estado()['borrador'] is None


def test_vistas_puras_json_y_ninguna_instruccion_del_borrador():
    """Snapshot mínimo de prueba de presentación, no un oráculo de solver."""
    tarea = dict(id='A:ACT', ot='A', actividad='SOLDAR', duracion=2, instruccion='Suelda 3 chasis de la orden A')
    v = dict(id='V0', estado='vigente', aprobador='G', corrida='C0', programacion={'A':0}, asignacion=[['A','SOLDAR','R1',0]], programacion_fina=[dict(id='A:ACT',recurso='R1',inicio=0)], tareas=[tarea], flujos=[dict(periodo=0,caja_final=9)])
    b = deepcopy(v)
    b.update(id='V1', revision=1, estado='borrador', motivo='Falla', corrida='C1')
    b['programacion_fina'][0]['recurso'] = 'R2'
    b['asignacion'][0][2] = 'R2'
    b['cambios'] = diferencias(v,b)
    m = dict(caja_min=10, ordenes=[dict(id='A', entrega=0)], calendario_horizonte=[dict(desde='2026-11-29T00:00:00',hasta='2026-11-30T00:00:00')])
    s = dict(vigente=v,borrador=b,corridas=[dict(id='C0',estado='Optimal',modelo_resuelto=m),dict(id='C1',estado='Optimal',modelo_resuelto=m)])
    anterior = deepcopy(s)
    g = vista_gerente(s)
    assert g['dias_en_riesgo'] == 1
    assert len(g['propuesta']['cambios']) == 1
    assert vista_operario(s | {'borrador': None}, 'R1', 0)['texto'] == 'Turno 1: Suelda 3 chasis de la orden A'
    retenida = vista_operario(s, 'R1', 0)
    assert retenida['version'] == 'V0'
    assert retenida['tareas_retenidas'][0]['tarea'] == 'A:ACT'
    assert not retenida['instrucciones']
    assert vista_operario(s,'R2',0)['instrucciones'] == []
    assert vista_operario(s | {'vigente':None},'R2',0)['instrucciones'] == []
    assert s == anterior
    assert json.dumps(g, ensure_ascii=False)


def test_k4_persistencia_decision_manual_sin_solver(tmp_path):
    """Unidad de transición: propuesta sintética; prueba CAS, rechazo, fecha y persistencia."""
    c = Coordinador(tmp_path / 'estado.json', modelo={'T': 1}, version_a='FIXTURE')
    s = c.estado()
    s['borrador'] = dict(id='V-0', revision=0, estado='borrador', cambios=[])
    c._commit(s)
    with pytest.raises(ValueError, match='obsoleto'):
        c.aprobar('V-0', 1, 'G')
    assert c.estado()['vigente'] is None
    v = c.aprobar('V-0', 0, 'G')
    assert v['aprobador'] == 'G'
    assert v['aprobado_en']
    s = c.estado()
    s['revision'] = 1
    s['borrador'] = dict(id='V-1', revision=1, estado='borrador', cambios=[{}])
    c._commit(s)
    c.rechazar('V-1', 1, 'G', 'Verificar stock')
    reabierto = Coordinador(tmp_path / 'estado.json').estado()
    assert reabierto['vigente'] == v
    assert reabierto['versiones'][-1]['estado'] == 'rechazada'
    assert reabierto['borrador'] is None


def test_k4_auto_total_y_umbral_sin_solver():
    """Política pura: AUTO autorizado, umbral estricto, primera versión manual."""
    from planeamiento.politicas_vigencia import validar_valor
    v = dict(id='V0')
    p = validar_valor('modo_confirmacion', dict(modo='AUTO', autorizado_por='DUEÑO'))
    assert aprobacion_automatica(p, {'cambios': [{}] * 3}, v)
    assert not aprobacion_automatica(p, {'cambios': []}, None)
    p = validar_valor('modo_confirmacion', dict(modo='AUTO_SI_CAMBIOS_MENORES_A', n=2, autorizado_por='DUEÑO'))
    assert aprobacion_automatica(p, {'cambios': [{}]}, v)
    assert not aprobacion_automatica(p, {'cambios': [{}, {}]}, v)
    with pytest.raises(ValueError, match='autorización'):
        validar_valor('modo_confirmacion', dict(modo='AUTO'))

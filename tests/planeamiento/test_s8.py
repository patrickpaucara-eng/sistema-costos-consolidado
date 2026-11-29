"""S8: oráculos independientes; el backend oficial permanece CBC."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import json
import pytest

from planeamiento.optimizador import optimizar
from planeamiento.c39 import armar_modelo, huella
from planeamiento.preparacion_c39 import diagnosticar
from planeamiento.caso_ensambladora import plan_cercano_ensayo, HUELLA
from planeamiento.puente import preparar_publicacion
from planeamiento.auditoria_slots import auditar_slots
from test_s7_integracion import _matriz
from test_c39_consume import bloque, plan


def modelo_etapas():
    """Primera operación cuesta 10, segunda 20 y consume M; ingreso llega en slot 1."""
    return dict(T=1, M=1, caja_inicial=10, caja_min=0, cobros_externos=[20],
        capacidad={'R': 2}, ordenes=[dict(id='OT', cantidad=1, precio_total=100,
        costo_venta_a=30, pago_operativo=30, entrega=0, multa=0,
        actividades={'A': {'R': 1}, 'B': {'R': 1}}, receta={'M': 1})],
        materiales={'M': dict(inicial=0, llegadas=1, limite_compra=0, precio_compra_a=0)},
        cercano=dict(periodos=[0, 0], capacidad={'R': [1, 1]}, tareas=[
        dict(id='A', ot='OT', actividad='A', duracion=1, recursos=['R']),
        dict(id='B', ot='OT', actividad='B', duracion=1, recursos=['R'], predecesoras=['A'])],
        reserva_intraperiodo=dict(modo='POR_ACTIVIDAD', llegadas_confirmadas={'M': [0, 1]},
        cobros_confirmados=[0, 20], pagos_externos_slots=[0, 0], perfiles_actividad={
        'OT': dict(materiales={'M': {'A': 0, 'B': 1}}, pago={'A': 1/3, 'B': 2/3})})))


def conservador(d):
    d = deepcopy(d)
    p = d['cercano']['reserva_intraperiodo']
    d['cercano']['reserva_intraperiodo'] = dict(primera_actividad={'OT': 'A'},
        llegadas_confirmadas=p['llegadas_confirmadas'], cobros_confirmados=p['cobros_confirmados'])
    return d


def _candidato(m, a, b):
    valores = {'z:OT:0': 1, 'x:OT:A:R:0': 1, 'x:OT:B:R:0': 1,
               'compra:M:0': 0, 'stock:M:0': 0, 'u+:0': 70, 'u-:0': 0,
               'signo_u:0': 1, 'ir:0': 0, 'caja:0': 100}
    for i, s in [('A', a), ('B', b)]:
        for t in range(2):
            valores[f'fino:{i}:R:{t}'] = int(s == t)
    assert set(m.nombres) == set(valores)
    return [valores[n] for n in m.nombres]


def test_enumeracion_temporal_supera_reserva_total():
    """Por enumeración de cuatro asignaciones: única factible (0,1)."""
    d = modelo_etapas()
    m = _matriz(d)
    viejo = _matriz(conservador(d))
    agregado = deepcopy(d)
    del agregado['cercano']['reserva_intraperiodo']
    libre = _matriz(agregado)
    candidatos = list(product(range(2), repeat=2))
    assert [x for x in candidatos if m.verificar(_candidato(m, *x))] == [(0, 1)]
    assert not any(viejo.verificar(_candidato(viejo, *x)) for x in candidatos)
    assert [x for x in candidatos if libre.verificar(_candidato(libre, *x))] == [(0, 1)]


@pytest.mark.parametrize('caso', ['pago', 'material', 'externo', 'modo', 'tarea'])
def test_temporal_rechaza_particiones_incompletas(caso):
    d = modelo_etapas()
    p = d['cercano']['reserva_intraperiodo']
    perfil = p['perfiles_actividad']['OT']
    if caso == 'pago': perfil['pago']['A'] = .5
    if caso == 'material': perfil['materiales']['M']['B'] = .9
    if caso == 'externo': p['pagos_externos_slots'] = [1, 0]
    if caso == 'modo': p['modo'] = 'ERROR'
    if caso == 'tarea': perfil['pago']['C'] = 0
    with pytest.raises(ValueError):
        _matriz(d)


def test_temporal_cbc_factible_y_saldos():
    d = modelo_etapas()
    assert optimizar(conservador(d), backend='pulp')['estado'] == 'Infeasible'
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert {x['id']: x['inicio'] for x in r['programacion_fina']} == {'A': 0, 'B': 1}
    assert r['utilidad'] == pytest.approx(70)
    assert r['caja'] == pytest.approx([100])
    assert [x['caja_minima_certificada'] for x in r['saldos_slots']] == pytest.approx([0, 0])
    assert auditar_slots(d, r) == r['saldos_slots']
    r['programacion_fina'][1]['inicio'] = 0
    with pytest.raises(ValueError, match='Saldo temporal'):
        auditar_slots(d, r)


def _real():
    p = Path(__file__).resolve().parents[2] / 'docs/planeamiento/evidencias/sesion8/C39_ENSAMBLADORA_REFERENCIA.json'
    return json.loads(p.read_text(encoding='utf8'))


def test_c39_ensambladora_fuente_y_limites():
    b = _real()
    assert huella(b) == HUELLA
    di = diagnosticar(b)
    assert di['filas_capacidad'] == 11
    assert di['ordenes_abiertas'] == 0
    assert di['sin_receta_propia'] == ['CMP_BLOQUE_ALU', 'CMP_CULATA_ALU']
    p = plan_cercano_ensayo(b)
    d = armar_modelo(b, p)
    assert len(d['ordenes']) == 3 and len(d['cercano']['tareas']) == 9
    assert d['fixture_c39'] and d['c39_huella'] == HUELLA
    assert d['materiales']['CMP_BLOQUE_ALU']['inicial'] == 24
    assert all(not o['comprometida'] for o in d['ordenes'])
    with pytest.raises(ValueError, match='Fixture'):
        preparar_publicacion(json.dumps(b).encode(), p)
    assert preparar_publicacion(json.dumps(b).encode(), p, modo_prueba=True)['fixture_c39']


def test_no_inventar_receta_coproducto():
    b = _real()
    p = plan_cercano_ensayo(b)
    p['propuestas_ensayo'][0]['producto'] = 'CMP_BLOQUE_ALU'
    with pytest.raises(ValueError, match='sin receta propia'):
        armar_modelo(b, p)


def test_fecha_faltante_requiere_evidencia_y_no_degrada():
    b = bloque()
    b['ordenes_abiertas'][0]['fecha_compromiso'] = None
    b['faltantes'].append('fecha_compromiso: falta dato')
    b['huella'] = huella(b)
    p = plan() | {'fecha_corte': '2026-03-01'}
    with pytest.raises(ValueError, match='sin fecha'):
        armar_modelo(b, p)
    p['fechas_compromiso_plan'] = {'OT-A': dict(fecha='2026-03-20', fuente='gerencia', vigente_desde='2026-03-01')}
    d = armar_modelo(b, p)
    assert d['ordenes'][0]['comprometida'] is True
    assert d['ordenes'][0]['fecha_origen'] == 'PLAN'
    assert b['ordenes_abiertas'][0]['fecha_compromiso'] is None
    p['fechas_compromiso_plan']['OT-A']['vigente_desde'] = '2026-03-02'
    with pytest.raises(ValueError, match='vigente'):
        armar_modelo(b, p)


def test_ensambladora_cbc_oraculo_financiero_y_capacidad():
    b = _real()
    d = armar_modelo(b, plan_cercano_ensayo(b))
    r = optimizar(d, backend='pulp', tiempo=30)
    assert r['estado'] == 'Optimal' and len(r['programacion_fina']) == 9
    assert r['utilidad'] == pytest.approx(31000 - 2*8695.019112 - 7092.215643)
    assert r['caja'] == pytest.approx([5000 + 31000 - 2900])
    assert r['inventario'] == pytest.approx({'BATERIA:0': .26, 'CMP_BLOQUE_ALU:0': 22,
        'CMP_CULATA_ALU:0': 22, 'KIT_ELEC:0': .26, 'KIT_MEC:0': 6.58})
    assert min(f['caja_minima_certificada'] for f in r['saldos_slots']) == pytest.approx(2100)
    assert all(v['valor'] is not None for v in r['valor_actividades_a'])
    assert sum(v['horas'] for v in r['valor_actividades_a']) == pytest.approx(27.72583333)


def test_reservas_a_no_se_cuentan_dos_veces():
    b, p = bloque(), plan()
    p['reservas_a_reprogramables'] = [dict(ot='OT-A', actividad='ENSAMBLAR', recurso='R1',
        periodo='2026-03', horas=2, fuente='Reserva declarada por gerente')]
    d = armar_modelo(b, p)
    assert d['capacidad']['R1'] == [5, 3]
    assert b['capacidad'][0]['libre_h'] == 3
    p['reservas_a_reprogramables'][0]['horas'] = 3
    with pytest.raises(ValueError, match='horas pendientes'):
        armar_modelo(b, p)


def test_reservas_a_sobrecompromiso_no_crea_horas_libres():
    b, p = bloque(), plan()
    b['capacidad'][0].update(practica_h=3, comprometida_h=4, libre_h=0)
    b['faltantes'].append('sobrecompromiso en ENSAMBLAR')
    b['huella'] = huella(b)
    p['reservas_a_reprogramables'] = [dict(ot='OT-A', actividad='ENSAMBLAR', recurso='R1',
        periodo='2026-03', horas=2, fuente='Reserva declarada por gerente')]
    assert armar_modelo(b, p)['capacidad']['R1'][0] == 1


def test_servidor_b_permiso_actor_recurso_y_error():
    from planeamiento.api_servidor import atender
    from planeamiento.persistencia import ConflictoEstado
    class P:
        def decidir(self, accion, ident, revision, *, actor, **kwargs):
            assert actor == 'GERENTE'
            return {'id': ident}
        def operario(self, recurso, turno):
            raise ConflictoEstado('interno: ruta privada')
    p = P()
    assert atender(p, 'aprobar', {'id': 'V-1', 'revision': 1}, actor='O', permisos={'operar'})['codigo'] == 403
    assert atender(p, 'aprobar', {'id': 'V-1', 'revision': 1, 'actor': 'OTRO'}, actor='GERENTE', permisos={'decidir'})['codigo'] == 422
    assert atender(p, 'aprobar', {'id': 'V-1', 'revision': 1}, actor='GERENTE', permisos={'decidir'})['datos'] == {'id': 'V-1'}
    assert atender(p, 'operario', {'recurso': 'R2', 'turno': 0}, actor='O', permisos={'operar'}, recursos={'R1'})['codigo'] == 403
    r = atender(p, 'operario', {'recurso': 'R1', 'turno': 0}, actor='O', permisos={'operar'}, recursos={'R1'})
    assert r['codigo'] == 409 and 'privada' not in str(r)


def test_servidor_b_ensayo_e2e_cbc(tmp_path):
    from planeamiento.api_servidor import atender
    from planeamiento.puente import PuenteB
    from io import BytesIO
    from openpyxl import load_workbook
    b = _real()
    pub = dict(contenido=json.dumps(b).encode(), plan=plan_cercano_ensayo(b), modo_prueba=True)
    puente = PuenteB(tmp_path / 's.json')
    def llamada(a, d=None):
        return atender(puente, a, d or {}, actor='GERENTE', permisos={'leer', 'gerencia', 'operar', 'planificar', 'decidir'}, recursos={'MECANIZAR'}, proveedor=lambda a, d: pub)
    assert llamada('diagnostico')['datos']['filas_capacidad'] == 11
    assert llamada('cargar')['codigo'] == 200
    assert llamada('inicial')['datos']['estado'] == 'Optimal'
    g = llamada('gerente')['datos']
    assert g['solo_prueba'] and g['indicadores']['ordenes_programadas'] == 3
    assert g['indicadores']['caja_final'] == pytest.approx(33100)
    assert g['version_vigente'] is None
    assert llamada('aprobar', {'id': g['propuesta']['id'], 'revision': g['propuesta']['revision']})['codigo'] == 200
    assert llamada('operario', {'recurso': 'MECANIZAR', 'turno': 0})['datos']['instrucciones'] == []
    x = llamada('excel')['datos']
    w = load_workbook(BytesIO(x['contenido']), read_only=True)
    try:
        assert {'VERSION', 'TURNOS', 'FLUJOS'} <= set(w.sheetnames)
        assert w['TURNOS'].max_row == 10
    finally:
        w.close()


def test_dos_eventos_combinados_no_anticipan_y_protegen_k4_cbc(tmp_path):
    """Falla R2 y camión demorado: la OT se conserva y requiere aprobación."""
    from planeamiento.coordinador import Coordinador
    from test_s5_reprogramacion import _taller, _ot, _dato_maestro
    d = _taller([_ot('A', 0, ['R2', 'R1'], receta={'M': 1}), _ot('B', 0, ['R3'])])
    d['materiales'] = {'M': dict(inicial=0, llegadas=[1, 0, 0, 0, 0, 0], limite_compra=0, precio_compra_a=0)}
    def adaptar(modelo, estado, hecho):
        modelo['capacidad']['R2'] = [0]*6
        modelo['cercano']['capacidad']['R2'] = [0]*12
        modelo['materiales']['M']['llegadas'] = [0, 1, 0, 0, 0, 0]
        return modelo
    c = Coordinador(tmp_path / 's.json', modelo=d, version_a='FIXTURE', adaptador=adaptar)
    assert c.planificar_inicial()['estado'] == 'Optimal'
    v = c.aprobar('V-0', 0, 'GERENTE')
    r = c.registrar(_dato_maestro('fallo y demora fixture', 1))
    assert r['aceptado'] and r['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['vigente'] == v and s['borrador']['estado'] == 'borrador'
    assert r['corrida']['resultado']['programacion'] == {'A': 1, 'B': 0}
    assert ('A', 'ACT', 'R1', 1) in r['corrida']['resultado']['asignacion']
    assert c.verificar_replay()


def test_evento_caja_insuficiente_no_publica_instruccion_cbc(tmp_path):
    from planeamiento.coordinador import Coordinador
    from planeamiento.vistas import vista_operario
    from test_s5_reprogramacion import _taller, _ot, _dato_maestro
    d = _taller([_ot('A', 0, ['R1'])])
    d['caja_inicial'] = 100
    d['caja_min'] = 50
    def adaptar(modelo, estado, hecho):
        modelo['caja_inicial'] = 0
        modelo['cobros_externos'] = [0]*6
        modelo['pagos_externos'] = [1000, 0, 0, 0, 0, 0]
        return modelo
    c = Coordinador(tmp_path / 's.json', modelo=d, version_a='FIXTURE', adaptador=adaptar)
    assert c.planificar_inicial()['estado'] == 'Optimal'
    c.aprobar('V-0', 0, 'G')
    r = c.registrar(_dato_maestro('cobro demorado fixture', 1))
    assert r['aceptado'] and r['corrida']['estado'] == 'Infeasible'
    assert c.estado()['borrador'] is None and len(c.estado()['orden_hechos']) == 1
    assert not vista_operario(c.estado(), 'R1', 0)['instrucciones']

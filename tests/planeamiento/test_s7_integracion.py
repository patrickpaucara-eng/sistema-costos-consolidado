"""S7: contratos, recuperación, calendarios y oráculos CBC; sin modificar pruebas S6."""
from copy import deepcopy
from datetime import datetime
from io import BytesIO
import json

import pytest
from openpyxl import load_workbook

from planeamiento.c39 import armar_modelo, huella, valorizar_actividades
from planeamiento.calendario import cortar_por_mes, referencia_temporal, validar_slots_fechados
from planeamiento.confirmacion import aplicar_comunicado, diferencias, aprobacion_automatica
from planeamiento.coordinador import Coordinador, _huella
from planeamiento.eventos import DATO_MAESTRO
from planeamiento.persistencia import ConflictoEstado
from planeamiento.optimizador import optimizar, _componentes_modelo, _armar_matriz
from planeamiento.puente import PuenteB, preparar_publicacion, paquete_publicacion, adaptar_publicacion
from planeamiento.proyeccion import vistas_modelo
from planeamiento.sintesis import sintetizar
from planeamiento.estado_optimo import proyectar_optimo
from planeamiento.plan_operativo import exportar_version
from test_c39_consume import bloque, plan, FIXTURE
from test_s5_reprogramacion import _taller, _ot, _adaptar_fixture, _dato_maestro, _hecho_parada


def _hecho(ident, fecha='2026-03-01', valor=1):
    return dict(id=ident, tipo=DATO_MAESTRO, fecha=fecha, entidad='P:' + ident,
                vigencia=fecha, valor=valor)


def _plan_c39(fecha='2026-03-01'):
    return plan() | {'fecha_corte': fecha}


def _publicar(b):
    b = deepcopy(b)
    b['huella'] = huella(b)
    return json.dumps(b, ensure_ascii=False).encode('utf8')


def test_snapshot_cas_impide_perdida_de_hecho(tmp_path):
    """Dos escritores abiertos: la segunda sesión no pisa el primer hecho."""
    ruta = tmp_path / 's.json'
    a = Coordinador(ruta)
    b = Coordinador(ruta)
    assert a.registrar(_hecho('A'))['aceptado']
    with pytest.raises(ConflictoEstado, match='otra sesión'):
        b.registrar(_hecho('B'))
    c = Coordinador(ruta)
    assert list(c.estado()['estado']['hechos']) == ['A']
    assert c.registrar(_hecho('B'))['aceptado']
    assert c.verificar_replay()
    assert c.estado()['orden_hechos'] == ['A', 'B']


def test_snapshot_creacion_exclusiva_y_corrupcion(tmp_path):
    """Un segundo inicializador o contenido alterado no reemplaza el original."""
    ruta = tmp_path / 's.json'
    c = Coordinador(ruta, crear_exclusivo=True)
    antes = ruta.read_bytes()
    with pytest.raises(ConflictoEstado, match='ya existe'):
        Coordinador(ruta, crear_exclusivo=True)
    assert ruta.read_bytes() == antes
    d = json.loads(antes)
    d['contenido']['revision'] = 9
    ruta.write_text(json.dumps(d))
    with pytest.raises(ValueError, match='corrupto'):
        c.registrar(_hecho('A'))


def test_recuperacion_de_hecho_entre_guardado_y_solver(tmp_path, monkeypatch):
    """Simula apagado tras persistir E1: E2 debe reconstruir E1+E2, no solo E2."""
    ruta = tmp_path / 's.json'
    def adaptar(modelo, estado, hecho):
        return modelo | {'suma': modelo['suma'] + hecho['valor']}
    c = Coordinador(ruta, modelo={'suma': 0}, version_a='FIXTURE', adaptador=adaptar)
    def cortar(*args, **kwargs):
        raise RuntimeError('Interrupción de prueba antes de resolver')
    with monkeypatch.context() as m:
        m.setattr(c, '_resolver_pendiente', cortar)
        with pytest.raises(RuntimeError, match='Interrupción'):
            c.registrar(_hecho('A', valor=2))
    reabierto = Coordinador(ruta, adaptador=adaptar)
    assert reabierto.estado()['modelo_desactualizado']
    recibido = reabierto.registrar(_hecho('B', valor=3))
    # El modelo sintético carece de T deliberadamente. No se simula resultado del solver.
    assert recibido['corrida']['estado'] == 'bloqueada'
    assert reabierto.estado()['modelo']['suma'] == 5
    assert reabierto.verificar_replay()


def test_puente_fixture_prohibido_en_operacion_real(tmp_path):
    """La huella no convierte un fixture en contrato real; apertura inmutable."""
    api = PuenteB(tmp_path / 's.json')
    with pytest.raises(ValueError, match='Fixture'):
        api.cargar(FIXTURE.read_bytes(), _plan_c39())
    r = api.cargar(FIXTURE.read_bytes(), _plan_c39(), modo_prueba=True)
    assert r['modo_prueba']
    assert r['version_a'] == bloque()['huella']
    assert api.operario('R1', 0)['instrucciones'] == []
    with pytest.raises(ConflictoEstado):
        api.cargar(FIXTURE.read_bytes(), _plan_c39(), modo_prueba=True)


def test_adaptador_publicacion_inmutable_y_cadena():
    """Nueva publicación conserva procedencia; cadena desfasada no sobreescribe."""
    modelo = preparar_publicacion(FIXTURE.read_bytes(), _plan_c39(), modo_prueba=True)
    b = bloque()
    b['stock'][0].update(cantidad=1, valor=10)
    publicacion = paquete_publicacion(_publicar(b), _plan_c39('2026-03-02'), modelo['c39_huella'])
    h = _hecho('E1', '2026-03-02') | {'publicacion_c39': publicacion}
    nuevo = adaptar_publicacion(modelo, {}, h)
    assert nuevo['materiales']['CMP_MOTOR_D1']['inicial'] == 1
    assert nuevo['c39_huella'] != modelo['c39_huella']
    assert modelo['materiales']['CMP_MOTOR_D1']['inicial'] == 2
    assert adaptar_publicacion(modelo, {}, deepcopy(h)) == nuevo
    with pytest.raises(ValueError, match='desfasada'):
        adaptar_publicacion(nuevo, {}, h)
    with pytest.raises(ValueError, match='retrocede|coincide'):
        adaptar_publicacion(modelo, {}, h | {'fecha': '2026-02-28'})


def test_hecho_sin_publicacion_no_se_pierde(tmp_path):
    """La ausencia de C39 actualizado bloquea propuesta, pero conserva el hecho."""
    api = PuenteB(tmp_path / 's.json')
    api.cargar(FIXTURE.read_bytes(), _plan_c39(), modo_prueba=True)
    h = _hecho('A')
    r = api.evento(h)
    assert r['aceptado']
    assert r['corrida']['estado'] == 'bloqueada'
    assert 'modelo_resuelto' not in r['corrida']
    s = Coordinador(api.ruta).estado()
    assert s['estado']['hechos']['A'] == h
    assert s['modelo_desactualizado']
    assert api.evento(h)['repetido']
    assert api.gerente()['propuesta'] is None


def _desagregacion():
    calendario = [dict(nivel='DIA', desde=a, hasta=b) for a, b in (
        ('2026-03-30T00:00', '2026-03-31T00:00'),
        ('2026-03-31T00:00', '2026-04-01T00:00'),
        ('2026-04-01T00:00', '2026-04-02T00:00'))]
    return _plan_c39('2026-03-30') | {'desagregacion': dict(calendario=calendario,
                                                          capacidad={'R1': [2, 1, 3]})}


def test_c39_desagregacion_no_duplica_horas_y_fecha_limite():
    """Marzo 2+1=3; abril 3; fecha compromiso abril 30 queda fuera del horizonte."""
    d = armar_modelo(bloque(), _desagregacion())
    assert d['T'] == 3
    assert d['capacidad']['R1'] == [2, 1, 3]
    assert d['periodos_c39'] == ['2026-03', '2026-03', '2026-04']
    assert [o['entrega'] for o in d['ordenes']] == [1, 3]
    assert valorizar_actividades(d, [('OT-A', 'ENSAMBLAR', 'R1', 1)])[0]['valor'] == 20
    p = _desagregacion()
    p['desagregacion']['capacidad']['R1'] = [3, 1, 3]
    with pytest.raises(ValueError, match='excede libre_h'):
        armar_modelo(bloque(), p)


def test_corte_mes_y_desplazamiento_temporal():
    """Una semana atraviesa mes; un mismo turno real no cambia solo por índice."""
    semanas = [dict(nivel='SEMANA', desde='2026-03-30T00:00', hasta='2026-04-06T00:00')]
    partes = cortar_por_mes(semanas)
    assert len(partes) == 2
    assert partes[0]['hasta'] == partes[1]['desde'] == '2026-04-01T00:00:00'
    v0 = dict(programacion={'A': 1}, referencia_temporal={'periodos': ['2026-03', '2026-04'], 'slots': None})
    v1 = dict(programacion={'A': 0}, referencia_temporal={'periodos': ['2026-04', '2026-05'], 'slots': None})
    assert diferencias(v0, v1) == []
    d = dict(T=2, ordenes=[dict(id='A')], periodos_c39=['2026-04', '2026-05'])
    assert aplicar_comunicado(d, v0)['ordenes'][0]['comunicado'] == 0
    assert not aprobacion_automatica(dict(modo='AUTO', autorizado_por='DUEÑO'),
                                       {'requiere_revision_temporal': True, 'cambios': []}, v0)


def test_slots_fechados_validan_horas_y_no_cruzan_periodo():
    """Dos slots de 1h dentro de 2h asignadas; no se convierten en 2h por slot."""
    d = _modelo_reserva()
    d['calendario_horizonte'] = [dict(nivel='DIA', desde='2026-03-01T00:00', hasta='2026-03-02T00:00')]
    c = d['cercano']
    c.update(fechas_slots=['2026-03-01T08:00', '2026-03-01T09:00'], duracion_slot_h=1)
    assert validar_slots_fechados(d)
    assert referencia_temporal(d)['slots'][1] == '2026-03-01T09:00:00'
    d['capacidad']['R'][0] = 1
    with pytest.raises(ValueError, match='exceden horas'):
        validar_slots_fechados(d)
    d['capacidad']['R'][0] = 2
    d['ordenes'][0]['actividades']['ACT']['R'] = 2
    with pytest.raises(ValueError, match='Duración'):
        validar_slots_fechados(d)


def _modelo_reserva():
    """Una OT, consumo 1, pago 20; stock/cobro solo en slot 1."""
    o = dict(id='A', cantidad=1, precio_total=100, costo_venta_a=20, pago_operativo=20,
             entrega=0, multa=0, actividades={'ACT': {'R': 1}}, receta={'M': 1})
    t = dict(id='A:ACT', ot='A', actividad='ACT', duracion=1, recursos=['R'])
    return dict(T=1, M=1, caja_inicial=10, caja_min=0, cobros_externos=[20],
                capacidad={'R': [2]}, ordenes=[o],
                materiales={'M': dict(inicial=0, llegadas=[1], limite_compra=0, precio_compra_a=0)},
                cercano=dict(periodos=[0, 0], capacidad={'R': [1, 1]}, tareas=[t],
                             reserva_intraperiodo=dict(primera_actividad={'A': 'A:ACT'},
                                                       llegadas_confirmadas={'M': [0, 1]}, cobros_confirmados=[0, 20])))


def _matriz(d):
    c = _componentes_modelo(d)
    _armar_matriz(d, c)
    return c['m']


def _candidato(m, slot):
    """Solución calculada a mano: caja=110, utilidad 80, stock 0, una OT."""
    valores = {'z:A:0': 1, 'x:A:ACT:R:0': 1, 'compra:M:0': 0, 'stock:M:0': 0,
               'u+:0': 80, 'u-:0': 0, 'signo_u:0': 1, 'ir:0': 0, 'caja:0': 110,
               'fino:A:ACT:R:0': int(slot == 0), 'fino:A:ACT:R:1': int(slot == 1)}
    assert set(m.nombres) == set(valores)
    return [valores[n] for n in m.nombres]


@pytest.mark.parametrize('material_adelantado,cobro_adelantado,admite_temprano', [
    (False, False, False), (True, False, False), (False, True, False), (True, True, True)])
def test_reserva_matriz_oraculo_independiente(material_adelantado, cobro_adelantado, admite_temprano):
    """Enumeración de los dos únicos inicios: solo ambos recursos permiten slot 0."""
    d = _modelo_reserva()
    p = d['cercano']['reserva_intraperiodo']
    if material_adelantado:
        p['llegadas_confirmadas']['M'] = [1, 0]
    if cobro_adelantado:
        p['cobros_confirmados'] = [20, 0]
    m = _matriz(d)
    assert m.verificar(_candidato(m, 1))
    assert m.verificar(_candidato(m, 0)) is admite_temprano


def test_reserva_rechaza_cobros_y_llegadas_inventados():
    d = _modelo_reserva()
    d['cercano']['reserva_intraperiodo']['cobros_confirmados'] = [20, 20]
    with pytest.raises(ValueError, match='exceden el agregado'):
        _matriz(d)
    d = _modelo_reserva()
    d['cercano']['reserva_intraperiodo']['llegadas_confirmadas']['M'] = [1, 1]
    with pytest.raises(ValueError, match='exceden el agregado'):
        _matriz(d)


def test_reserva_cbc_no_anticipa_material_ni_caja():
    """CBC debe elegir slot 1; agregado permitiría slot 0 y autofinanciarse."""
    r = optimizar(_modelo_reserva(), backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['programacion_fina'][0]['inicio'] == 1
    assert r['caja'] == pytest.approx([110])
    assert r['utilidad'] == pytest.approx(80)
    assert r['inventario']['M:0'] == pytest.approx(0)
    assert 'reserva_intraperiodo' in r


def test_c39_desagregado_cbc_respeta_capacidad_mensual():
    """OT A necesita 2h antes de marzo 31; la OT B queda en abril."""
    d = armar_modelo(bloque(), _desagregacion())
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['programacion'] == {'OT-A': 0, 'OT-B': 2}
    assert r['utilidad'] == pytest.approx(140)


def test_eventos_combinados_cbc_cas_k4(tmp_path):
    """Camión retrasado al día 1 y R1 parado día 1: A al día 2, B sin cambios."""
    d = _taller([_ot('A', 0, ['R1'], receta={'M': 1}), _ot('B', 0, ['R3'])])
    d['materiales'] = {'M': dict(inicial=0, llegadas=[1, 0, 0, 0, 0, 0], limite_compra=0, precio_compra_a=0)}
    c = Coordinador(tmp_path / 's.json', estado={'recursos': {r: {} for r in d['capacidad']}},
                    modelo=d, version_a='FIXTURE', adaptador=_adaptar_fixture)
    assert c.planificar_inicial()['estado'] == 'Optimal'
    vigente = c.aprobar('V-0', 0, 'GERENTE')
    h1 = _dato_maestro('llegada confirmada M', [0, 1, 0, 0, 0, 0])
    assert c.registrar(h1)['corrida']['estado'] == 'Optimal'
    v1 = c.estado()['borrador']
    h2 = _hecho_parada('R1', [1]) | {'id': 'E2'}
    assert c.registrar(h2)['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['vigente'] == vigente
    assert s['borrador']['programacion'] == {'A': 2, 'B': 0}
    with pytest.raises(ValueError, match='obsoleto'):
        c.aprobar(v1['id'], v1['revision'], 'GERENTE')
    assert c.aprobar(s['borrador']['id'], s['revision'], 'GERENTE')['estado'] == 'vigente'
    assert c.verificar_replay()


def _flujo(periodo, caja, *, ventas=0, cobros=0, pagos=0, gastos=0):
    return dict(periodo=periodo, caja_final=caja, ventas=ventas, cobros=cobros, pagos=pagos,
                costos_y_gastos=gastos, desembolsos=0, aportes=0, amortizacion=0, interes=0,
                igv=0, ir=0, dividendos=0, ingresos_externos=0, depreciacion=0,
                interes_devengado=0, ir_devengado=0)


def test_pres_separa_dos_turnos_del_mismo_dia():
    """Reloj económico día 1; períodos separados: +30 y −10, no un único 20."""
    d = dict(centro_pres='CENTRO', recurso_pres='CAJA', calendario_horizonte=[
        dict(nivel='TURNO', desde='2026-03-01T00:00', hasta='2026-03-01T08:00'),
        dict(nivel='TURNO', desde='2026-03-01T08:00', hasta='2026-03-01T16:00')])
    r = dict(estado='Optimal', flujos=[_flujo(0, 30, cobros=30), _flujo(1, 20, pagos=10)])
    filas = vistas_modelo(r, d, version='V')
    assert len(filas) == 2
    assert {f['fecha_caja'] for f in filas} == {'2026-03-01'}
    assert list(sintetizar(filas, 'Presupuesto de efectivo', version='V').values()) == [30, -10]


def test_estado_no_acepta_inflar_ingresos_y_gastos_con_mismo_neto():
    """ER correcto 100−20=80; 120−40=80 no es una conciliación válida."""
    r = dict(estado='Optimal', flujos=[_flujo(0, 80, ventas=100, cobros=100, pagos=20, gastos=20)])
    catalogo = {'CAJA': {'tipo': 'ACTIVO', 'caja': True}, 'V': {'tipo': 'INGRESO'}, 'G': {'tipo': 'GASTO'}}
    apertura = dict(CAJA=0, V=0, G=0)
    def movimientos(v, g):
        return [dict(id='V', fuente='ORACULO', periodo=0, partidas=[dict(cuenta='CAJA', debe=v, haber=0), dict(cuenta='V', debe=0, haber=v)]),
                dict(id='G', fuente='ORACULO', periodo=0, partidas=[dict(cuenta='G', debe=g, haber=0), dict(cuenta='CAJA', debe=0, haber=g)])]
    assert proyectar_optimo(r, catalogo=catalogo, apertura=apertura, movimientos=movimientos(100, 20))[0]['neto'] == 80
    with pytest.raises(ValueError, match='no concilia'):
        proyectar_optimo(r, catalogo=catalogo, apertura=apertura, movimientos=movimientos(120, 40))


def test_exportacion_persistida_fixture_incluye_saldos():
    """Fixture manual de formato, no oráculo del optimizador; exporta sin resolver."""
    r = dict(estado='Optimal', programacion={'A': 0}, programacion_fina=[],
             asignacion=[['A', 'ACT', 'R', 0]], flujos=[_flujo(0, 0)],
             compras={}, inventario={'M:0': 2}, prestamos={}, utilidad=0)
    modelo = {'fixture_c39': True}
    v = dict(id='V', estado='vigente', revision=0, corrida='C', huella_resultado=_huella(r))
    s = dict(vigente=v, revision=1, corridas=[dict(id='C', estado='Optimal', resultado=r,
                                                  modelo_resuelto=modelo, huella_modelo=_huella(modelo))])
    out = BytesIO()
    exportar_version(s, out)
    w = load_workbook(BytesIO(out.getvalue()), data_only=True)
    assert {'ACTIVIDADES', 'INVENTARIO', 'COMPRAS', 'DEUDA', 'SALDOS'} <= set(w.sheetnames)
    version = dict(w['VERSION'].values)
    assert 'fixture B' in version['Condición']
    assert 'anterior' in version['Condición']
    assert list(w['INVENTARIO'].values)[1] == ('M:0', 2)
    w.close()


def test_plazo_calendario_cruza_mes_y_no_anticipa():
    """Venta 30-mar + 1 día = 31-mar; 31-mar + 1 día = 1-abr."""
    from planeamiento.plazos import destino_dias, destinos_cobro
    p = _desagregacion()
    p['ordenes']['OT-A'].pop('cobranza')
    p['ordenes']['OT-A']['cobranza_dias'] = [(1, 1)]
    d = armar_modelo(bloque(), p)
    assert destinos_cobro(d, 0, [(1, 1)], True) == [(1, 1)]
    assert destino_dias(d, 1, 1, al_cierre=True) == 2
    assert destino_dias(d, 2, 2, al_cierre=True) == 3
    p['ordenes']['OT-A'].pop('cobranza_dias')
    p['ordenes']['OT-A']['cobranza'] = [(1, 1)]
    with pytest.raises(ValueError, match='días calendario'):
        armar_modelo(bloque(), p)


def test_compra_declarada_no_reemplaza_stock_a():
    """Stock publicado 2; precio de oferta 15 y límite 1 son políticas separadas."""
    p = plan()
    mat = 'CMP_MOTOR_D1'
    p['politica_compras'] = {mat: dict(limite_compra=1, precio_compra_a=15)}
    d = armar_modelo(bloque(), p)
    assert d['materiales'][mat] == dict(inicial=2, limite_compra=1, precio_compra_a=15)
    p['politica_compras'][mat]['inicial'] = 100
    with pytest.raises(ValueError, match='stock A'):
        armar_modelo(bloque(), p)


def test_k4_real_exige_autorizacion_por_evento_y_revision_economica():
    """El modo AUTO no autoriza por sí mismo compras o cambios económicos."""
    from planeamiento.confirmacion import revision_economica
    vigente = {'id': 'V0'}
    prop = dict(operacion_c39_real=True, motivo={'tipo': DATO_MAESTRO}, cambios=[])
    politica = dict(modo='AUTO', autorizado_por='DUEÑO')
    assert not aprobacion_automatica(politica, prop, vigente)
    politica['tipos_evento_autorizados'] = [DATO_MAESTRO]
    assert aprobacion_automatica(politica, prop, vigente)
    anterior = dict(modelo_resuelto={'caja_inicial': 10}, resultado={'compras': {}})
    assert revision_economica({'caja_inicial': 20}, {'compras': {}}, anterior)
    assert revision_economica({'caja_inicial': 10}, {'compras': {'M:0': 1}}, anterior)
    assert not revision_economica({'caja_inicial': 10}, {'compras': {}}, anterior)
    prop['requiere_revision_economica'] = True
    assert not aprobacion_automatica(politica, prop, vigente)


def test_puente_cbc_c39_rectificar_y_exportar(tmp_path):
    """2 OT rentables, stock 2→1 (infactible)→3, sin ejecutar fixture ni perder hechos."""
    api = PuenteB(tmp_path / 's.json')
    apertura = api.cargar(FIXTURE.read_bytes(), _plan_c39(), modo_prueba=True)
    assert api.inicial()['estado'] == 'Optimal'
    v = api.gerente()['propuesta']
    api.decidir('aprobar', v['id'], v['revision'], actor='GERENTE')
    b = bloque()
    b['stock'][0].update(cantidad=1, valor=10)
    pub = paquete_publicacion(_publicar(b), _plan_c39('2026-03-02'), apertura['version_a'])
    r = api.evento(_hecho('E1', '2026-03-02'), publicacion=pub)
    assert r['corrida']['estado'] == 'Infeasible'
    assert api.gerente()['proyeccion_desactualizada']
    b['stock'][0].update(cantidad=3, valor=30)
    pub = paquete_publicacion(_publicar(b), _plan_c39('2026-03-02'), apertura['version_a'])
    assert api.rectificar('E1', _hecho('E2', '2026-03-02'), publicacion=pub,
                         actor='GERENTE', motivo='Stock rectificado por A')['estado'] == 'Optimal'
    v = api.gerente()['propuesta']
    api.decidir('aprobar', v['id'], v['revision'], actor='GERENTE')
    assert api.operario('R1', 0)['instrucciones'] == []
    w = load_workbook(BytesIO(api.excel()), data_only=True)
    assert 'ACTIVIDADES' in w.sheetnames
    w.close()


def test_comercio_cbc_oraculo_independiente():
    """Compra 30, pago 20, cobro 100, caja inicial 100: final 150; costo A 60, UN 40."""
    o = dict(id='VENTA', cantidad=1, precio_total=100, costo_venta_a=60, pago_operativo=20,
             entrega=0, multa=0, actividades={}, receta={'M': 1})
    d = dict(T=1, M=1, caja_inicial=100, caja_min=0, capacidad={}, ordenes=[o],
             materiales={'M': dict(inicial=0, limite_compra=1, precio_compra_a=30)})
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['compras']['M:0'] == pytest.approx(1)
    assert r['caja'] == pytest.approx([150])
    assert r['utilidad'] == pytest.approx(40)


def test_servicio_cbc_oraculo_independiente():
    """Una hora disponible/día; 100−20 y 80−10; UN 150, caja 130 y 200."""
    a = _ot('A', 0, ['R']) | {'entrega': 0}
    b = _ot('B', 1, ['R']) | {'entrega': 1, 'precio_total': 80, 'costo_venta_a': 10, 'pago_operativo': 10}
    d = dict(T=2, M=1, caja_inicial=50, caja_min=0, capacidad={'R': [1, 1]}, ordenes=[a,b])
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['programacion'] == {'A': 0, 'B': 1}
    assert r['caja'] == pytest.approx([130, 200])
    assert r['utilidad'] == pytest.approx(150)

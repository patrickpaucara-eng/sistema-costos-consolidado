import importlib.util
from copy import deepcopy
from itertools import product
from random import Random
import pytest
from planeamiento.optimizador import Modelo, optimizar
from planeamiento.dominancia_marbell import comparar
from planeamiento.marbell import reproyectar_julio, estados_replica, evaluar_riesgo_marbell
from planeamiento.simulacion import simular_riesgo
from planeamiento.eventos import EstadoPlan, TIPOS_EVENTO
from planeamiento.coordinador import Coordinador

def base(t=2, **kw):
    return dict(T=t, M=1, caja_inicial=100, caja_min=0, capacidad={}, ordenes=[], **kw)

def ot(i='A', **kw):
    return dict(id=i, cantidad=1, precio_total=100, costo_venta_a=20, pago_operativo=20, entrega=0, multa=0) | kw

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_matriz_certifica(backend):
    """Instancia matriz certifica. Esperado: e == 'Optimal' and m.verificar(v); not m.verificar([0.5])."""
    m = Modelo()
    x = m.var('x', 0, 1, True)
    m.restr({x: 1}, 1, 1)
    e, v = m.resolver({x: 1}, backend, 2)
    assert e == 'Optimal' and m.verificar(v)
    assert not m.verificar([0.5])
    assert not m.verificar([float('nan')])
    m.restr({x: 1}, u=0)
    assert m.resolver({}, backend, 2)[0] == 'Infeasible'

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_marbell_politica_y_dominancia(backend):
    """Instancia marbell politica y dominancia. Esperado: r['estado'] == 'Optimal' and r['dominancia'] and r['politica_factible']; r['utilidad_politica'] == pytest.approx(1166325.618151)."""
    r = comparar(backend=backend)
    assert r['estado'] == 'Optimal' and r['dominancia'] and r['politica_factible']
    assert r['utilidad_politica'] == pytest.approx(1166325.618151)
    assert r['utilidad_optima'] == pytest.approx(1176925.644497)
    assert not r['capacidad_certificada']
    assert max((abs(f['diferencia']) for f in r['estados']['estados'])) < 1e-05

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_integrado_respeta_fino_y_caja(backend):
    """Instancia integrado respeta fino y caja. Esperado: r['estado'] == 'Optimal' and r['programacion'] == {'A': 1}; f['b']['inicio'] >= f['a']['inicio'] + 1."""
    d = base()
    d['capacidad'] = {'R': [2, 2], 'S': [2, 2]}
    d['ordenes'] = [ot(actividades={'a': {'R': 1, 'S': 1}, 'b': {'R': 1}})]
    d['cercano'] = dict(periodos=[0, 0, 1, 1], capacidad={'R': [1, 0, 1, 1], 'S': [0, 0, 1, 1]}, tareas=[dict(id='a', ot='A', actividad='a', duracion=1, recursos=['R', 'S']), dict(id='b', ot='A', actividad='b', duracion=1, recursos=['R'], predecesoras=['a'])])
    r = optimizar(d, backend=backend)
    assert r['estado'] == 'Optimal' and r['programacion'] == {'A': 1}
    f = {x['id']: x for x in r['programacion_fina']}
    assert f['b']['inicio'] >= f['a']['inicio'] + 1
    assert {(x['actividad'] if 'actividad' in x else x['id'], x['recurso']) for x in f.values()} == {(a, rec) for _, a, rec, t in r['asignacion']}
    d['caja_inicial'] = 0
    d['ordenes'][0]['cobranza'] = [(2, 1)]
    assert optimizar(d, backend=backend)['estado'] == 'Infeasible'

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_cotas_derivadas_y_terminales(backend):
    """Instancia cotas derivadas y terminales. Esperado: r['estado'] == 'Optimal'; r['cxc_terminal'] == pytest.approx(118)."""
    d = base(igv=0.18, ir=0.3, igv_plazo=2, ir_pago={'0': 2}, perdidas_apertura={'-1': 20}, materiales={'M': dict(inicial=0, limite_compra=[1, 0], precio_compra_a=10, plazo_pago=3)})
    d['ordenes'] = [ot(ventana=[0], receta={'M': 1}, cobranza=[(3, 1)])]
    r = optimizar(d, backend=backend)
    assert r['estado'] == 'Optimal'
    assert r['cxc_terminal'] == pytest.approx(118)
    assert r['cxp_terminal'] == pytest.approx(11.8)
    assert r['igv_por_pagar_terminal'] == pytest.approx(16.2)
    assert r['ir_por_pagar_terminal'] == pytest.approx(18)
    assert r['utilidad'] == pytest.approx(62)

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_comparacion_enumeracion(backend):
    """Instancia comparacion enumeracion. Esperado: r['estado'] == 'Optimal'; tuple(r['niveles']) == pytest.approx(k)."""
    rng = Random(97)
    for i in range(5):
        d = base(3)
        d['capacidad'] = {'R': [1, 1, 1]}
        d['ordenes'] = [ot(str(j), precio_total=[rng.randrange(70, 140) for _ in range(3)], entrega=rng.randrange(3), multa=rng.randrange(1, 5), actividades={'a': {'R': 1}}) for j in range(3)]

        def key(ts):
            tard = [max(0, t - o['entrega']) for t, o in zip(ts, d['ordenes'])]
            mul = sum((a * o['multa'] for a, o in zip(tard, d['ordenes'])))
            u = sum((o['precio_total'][t] - 20 for t, o in zip(ts, d['ordenes']))) - mul
            return (sum(tard), mul, -u)
        k = min((key(ts) for ts in product(range(3), repeat=3) if len(set(ts)) == 3))
        r = optimizar(d, backend=backend)
        assert r['estado'] == 'Optimal'
        assert tuple(r['niveles']) == pytest.approx(k)

@pytest.mark.parametrize('c', [{'T': 0}, {'ir': 1.1}, {'arrastre': 'X'}, {'caja_min': [1]}, {'capacidad': {'R': [1, float('nan')]}}, {'perfiles': [dict(id='P', limite=100, coef=[(0.1, 0.01)])]}, {'ejercicios': [[1], [0]]}])
def test_rechaza_datos_invalidos(c):
    """Instancia rechaza datos invalidos. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    with pytest.raises(ValueError):
        optimizar(base() | c, backend='pulp')

def test_ciclo_precedencias():
    """Instancia ciclo precedencias. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    from planeamiento.programacion import programar
    ts = [dict(id='A', duracion=1, recursos=['R'], predecesoras=['B']), dict(id='B', duracion=1, recursos=['R'], predecesoras=['A'])]
    with pytest.raises(ValueError, match='cíclica'):
        programar(ts, {'R': [1, 1]}, backend='pulp')

def test_recepcion_parcial_y_variacion():
    """Instancia recepcion parcial y variacion. Esperado: r['aceptado'] and len(r['alertas']) == 2; s.registrar(h)['repetido']."""
    s = EstadoPlan(compromisos={'C': dict(id='C', tipo='COMPRA', cantidad=10, estado='comprometido', importe_comprometido=100, partida='P')}, partidas={'P': dict(asignado=100, comprometido=100, ejecutado=0)})
    h = dict(id='E', tipo=TIPOS_EVENTO[1], fecha='2026-11-29', compromiso='C', cantidad=4, importe_a=50, documento='D1', vencimiento='2026-12-29')
    r = s.registrar(h)
    assert r['aceptado'] and len(r['alertas']) == 2
    assert s.registrar(h)['repetido']
    assert s.estado()['partidas']['P']['comprometido'] == 60
    h.update(id='E2', cantidad=6, importe_a=60, documento='D2')
    assert s.registrar(h)['aceptado']
    p = s.estado()['partidas']['P']
    assert p['comprometido'] == 0 and p['ejecutado'] == 110
    assert s.estado()['compromisos']['C']['estado'] == 'terminado'

def pago(i='E'):
    return dict(id=i, tipo=TIPOS_EVENTO[3], fecha='2026-11-29', documento='D', monto=10, tesoreria='T')

def test_coordinador_persistencia_aprobacion_y_obsolescencia(tmp_path):
    """Instancia coordinador persistencia aprobacion y obsolescencia. Esperado: r['corrida']['estado'] == 'Optimal'; s['borrador']['estado'] == 'borrador' and s['vigente'] is None."""
    f = tmp_path / 's.json'
    d = base()
    d['ordenes'] = [ot()]

    def adaptar(m, e, h):
        m['caja_inicial'] = float(e['tesoreria']['T'])
        return m
    c = Coordinador(f, estado=dict(documentos={'D': dict(tipo='PAGAR', saldo=30)}, tesoreria={'T': 100}), modelo=d, version_a='A1', adaptador=adaptar, backend='pulp')
    r = c.registrar(pago())
    assert r['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['borrador']['estado'] == 'borrador' and s['vigente'] is None
    c = Coordinador(f, adaptador=adaptar, backend='pulp')
    assert c.registrar(pago())['repetido']
    assert c.estado()['revision'] == 1
    b = c.aprobar('V-1', 1, 'G')
    assert b['estado'] == 'vigente'
    c.registrar(pago('E2'))
    c.registrar(pago('E3'))
    with pytest.raises(ValueError):
        c.aprobar('V-2', 2, 'G')
    c.aprobar('V-3', 3, 'G')
    assert c.estado()['versiones'][0]['estado'] == 'sustituida'
    assert c.estado()['vigente']['anterior'] == 'V-1'

def test_coordinador_conserva_hecho_sin_solver(tmp_path):
    """Instancia coordinador conserva hecho sin solver. Esperado: r['aceptado'] and r['alertas'] and (r['corrida']['estado'] == 'bloqueada'); c.estado()['estado']['tesoreria']['T'] == -5."""
    f = tmp_path / 's.json'
    c = Coordinador(f, estado=dict(documentos={'D': dict(tipo='PAGAR', saldo=20)}, tesoreria={'T': 5}), modelo=base(), version_a='A1', backend='pulp')
    r = c.registrar(pago())
    assert r['aceptado'] and r['alertas'] and (r['corrida']['estado'] == 'bloqueada')
    assert c.estado()['estado']['tesoreria']['T'] == -5
    assert c.estado()['borrador'] is None
    c = Coordinador(f, adaptador=lambda m, e, h: m | {'caja_inicial': float(e['tesoreria']['T'])}, backend='pulp')
    r = c.reintentar()
    assert r['estado'] == 'Infeasible'
    assert c.estado()['estado']['tesoreria']['T'] == -5

def test_julio_preserva_historia_y_cuadre():
    """Instancia julio preserva historia y cuadre. Esperado: r['estados']['estados'][:6] == estados_replica()['estados'][:6]; r['desviacion_caja_julio'] == pytest.approx(-39552)."""
    r = reproyectar_julio()
    assert r['estados']['estados'][:6] == estados_replica()['estados'][:6]
    assert r['desviacion_caja_julio'] == pytest.approx(-39552)
    assert all((abs(x['diferencia']) < 1e-06 for x in r['estados']['estados']))
    assert all((x['final'] >= 18000 - 1e-06 for x in r['flujos']['caja'][7:]))

def test_mc_riesgo_condicionado():
    """Instancia mc riesgo condicionado. Esperado: a == simular_riesgo(ev, f, 100, 9, 18000); 0 < a['infactibles'] < 100."""
    f = {'demanda': (0.95, 1, 1.05), 'costo_compra': (0.95, 1, 1.05)}
    ev = lambda x: evaluar_riesgo_marbell(x, limite=380000)
    a = simular_riesgo(ev, f, 100, 9, 18000)
    assert a == simular_riesgo(ev, f, 100, 9, 18000)
    assert 0 < a['infactibles'] < 100
    assert a['factibles'] + a['infactibles'] == 100
    for p in a['caja_condicional']:
        assert p['p05'] <= p['p50'] <= p['p95']

def test_n2_n10_intercambio_generico(tmp_path):
    """Instancia n2 n10 intercambio generico. Esperado: x['ordenes'] == d['ordenes'] and meta['Version A'] == 'FIXTURE-A'; f['ORDENES:A'].startswith('[SUPUESTO]')."""
    from planeamiento.plan_operativo import escribir, leer, ejecutar
    from openpyxl import load_workbook
    p = tmp_path / 'plan.xlsx'
    q = tmp_path / 'salida.xlsx'
    d = base()
    d['ordenes'] = [ot()]
    escribir(p, d, version_a='FIXTURE-A', fuente='[SUPUESTO] datos sintéticos')
    x, meta, f = leer(p)
    assert x['ordenes'] == d['ordenes'] and meta['Version A'] == 'FIXTURE-A'
    assert f['ORDENES:A'].startswith('[SUPUESTO]')
    assert ejecutar(p, q, backend='pulp')['estado'] == 'Optimal'
    w = load_workbook(q, read_only=True)
    assert {'CORRIDA', 'PROGRAMACION', 'CAJA', 'SALDOS'} <= set(w.sheetnames)
    w.close()
    w = load_workbook(p)
    w['ORDENES']['B2'] = '=1+1'
    w.save(p)
    w.close()
    with pytest.raises(ValueError, match='fórmula'):
        leer(p)

def test_n7_c38_validado_sin_fabricar_c39():
    """Instancia n7 c38 validado sin fabricar c39. Esperado: r['c38_validado'] and r['huella_declarada_no_autenticada'] and (len(r['sha256_archivo']) == 64); 'contrato C39' in r['faltantes']."""
    from planeamiento.contrato_a import leer_a
    from planeamiento.rutas import fuentes
    r = leer_a(fuentes() / 'contrato_A' / 'segundo_2025-08_REAL.json')
    assert r['c38_validado'] and r['huella_declarada_no_autenticada'] and (len(r['sha256_archivo']) == 64)
    assert 'contrato C39' in r['faltantes']

def test_rechazo_hecho_invalida_borrador(tmp_path):
    """Instancia rechazo hecho invalida borrador. Esperado: c.estado()['borrador']; not c.registrar(pago('E2') | {'monto': 999})['aceptado']."""
    f = tmp_path / 's.json'
    c = Coordinador(f, estado=dict(documentos={'D': dict(tipo='PAGAR', saldo=30)}, tesoreria={'T': 100}), modelo=base(), version_a='A1', adaptador=lambda m, e, h: m | {'caja_inicial': float(e['tesoreria']['T'])}, backend='pulp')
    c.registrar(pago())
    assert c.estado()['borrador']
    assert not c.registrar(pago('E2') | {'monto': 999})['aceptado']
    assert c.estado()['borrador'] is None
    with pytest.raises(ValueError, match='conciliar'):
        c.aprobar('V-1', 1, 'G')

def test_n11_dispersion_cero_con_riesgo():
    """Instancia n11 dispersion cero con riesgo. Esperado: s['factibles'] == 5; s['utilidad_condicional']['p50'] == pytest.approx(estados_replica()['utilidad_neta'])."""
    s = simular_riesgo(lambda x: evaluar_riesgo_marbell(x, limite=500000), {'demanda': (1, 1, 1), 'costo_compra': (1, 1, 1)}, 5, 9, 18000)
    assert s['factibles'] == 5
    assert s['utilidad_condicional']['p50'] == pytest.approx(estados_replica()['utilidad_neta'])
    assert s['probabilidad_perforacion_o_infactibilidad'] == 0

@pytest.mark.parametrize('nombre', ['test_n8_instancia_a_ir', 'test_n8_instancia_b_igv', 'test_n8_instancia_c_reconstruida', 'test_n8_instancia_d_actividades', 'test_n8_instancia_e_prestamo', 'test_n8_instancia_f_reconstruida', 'test_n8_instancia_g_contradiccion', 'test_n8_dominancia_pequena'])
@pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional')
def test_oraculos_existentes_scipy(nombre, monkeypatch):
    """Instancia oraculos existentes scipy. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    import test_n1_n11 as t

    def scipy(d, **kw):
        return optimizar(d, **kw | {'backend': 'scipy'})
    monkeypatch.setattr(t, 'optimizar', scipy)
    getattr(t, nombre)()

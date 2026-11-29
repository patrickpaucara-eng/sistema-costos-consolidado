"""S6-2: ejemplos calculados a mano y PLAN con historiales editables."""
import pytest
from openpyxl import load_workbook
from planeamiento.parametros import cambiar
from planeamiento.politicas_vigencia import parametros_arranque, resolver_politicas, periodos_horizonte, preparar_modelo
from planeamiento.finanzas import impuesto_anual, superiora, van
from planeamiento.plan_operativo import escribir, leer
from planeamiento.optimizador import optimizar


def test_horizonte_vigente_cambia_turnos():
    """48 h en turnos de 8 h son 6; si ventana pasa a 24 h, 3 turnos y 1 día."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    inicial = resolver_politicas(h, '2026-01-01')['horizonte']
    h['horizonte'] = cambiar(h['horizonte'], inicial | {'horas_cercano': 24}, '2026-02-01')
    a = periodos_horizonte('2026-03-01T00:00', '2026-03-03T00:00', inicial)
    b = periodos_horizonte('2026-03-01T00:00', '2026-03-03T00:00', resolver_politicas(h, '2026-02-01')['horizonte'])
    assert [p['nivel'] for p in a] == ['TURNO'] * 6
    assert [p['nivel'] for p in b] == ['TURNO'] * 3 + ['DIA']
    extendido = periodos_horizonte('2026-03-01T00:00', '2026-08-01T00:00', inicial)
    assert list(dict.fromkeys(p['nivel'] for p in extendido)) == ['TURNO', 'DIA', 'SEMANA', 'MES']
    assert all(x['hasta'] == y['desde'] for x, y in zip(extendido, extendido[1:]))


def test_arrastre_y_van_desde_historial():
    """Pérdida 100 y renta 120: A IR 6, B IR 18; VAN -100+110/1.1 = 0."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    h['arrastre'] = cambiar(h['arrastre'], dict(sistema='B', fraccion=.5, anos=None), '2026-02-01')
    h['tasa_van'] = cambiar(h['tasa_van'], dict(modo='CPPC', tasa_usuario=.1), '2026-02-01')
    a = resolver_politicas(h, '2026-01-01')
    b = resolver_politicas(h, '2026-02-01')
    assert impuesto_anual([-100, 120], .3, politica=a['arrastre'])[-1]['impuesto'] == 6
    assert impuesto_anual([-100, 120], .3, politica=b['arrastre'])[-1]['impuesto'] == 18
    assert impuesto_anual([-100, 0, 0, 0, 0, 120], .3, politica=a['arrastre'])[-1]['impuesto'] == 36
    assert impuesto_anual([-100, 0, 0, 0, 0, 120], .3, politica=b['arrastre'])[-1]['impuesto'] == 18
    assert van([-100, 110], b['tasa_van']['tasa_usuario']) == pytest.approx(0)
    r = superiora(politica_van=b['tasa_van'])
    assert r['tasa_van'] == pytest.approx(.07341875)
    assert r['vane'] == pytest.approx(van(r['flujo_e'], r['cppc']))
    assert r['vanf'] == pytest.approx(van(r['flujo_f'], r['cppc']))
    assert r['vane_usuario'] == pytest.approx(van(r['flujo_e'], .1))
    assert r['vane_usuario'] < r['vane']


def modelo(h):
    return dict(T=2, M=1, caja_inicial=500, caja_min=0, capacidad={}, ordenes=[],
                gasto_devengado=[100, 0], ingreso_devengado_externo=[0, 120],
                ejercicios=[[0], [1]], ir=.3, parametros_vigencia=h, fecha_corte='2026-02-01')


def test_plan_edita_vigencia_y_no_reescribe_historia(tmp_path):
    """PLAN conserva A y permite introducir B con fecha posterior, sin reescribir A."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    d = modelo(h)
    ruta = tmp_path / 'PLAN.xlsx'
    escribir(ruta, d, version_a='FIXTURE', fuente='S6')
    w = load_workbook(ruta)
    s = w['PARAMETROS_VIGENCIA']
    for fila in s.iter_rows(min_row=2):
        if fila[0].value == 'arrastre':
            fila[2].value = '2026-01-31'
    s.append(['arrastre', '2026-02-01', None, '{"sistema":"B","fraccion":0.5,"anos":null}'])
    w.save(ruta)
    w.close()
    datos, _, _ = leer(ruta)
    assert preparar_modelo(datos)['arrastre'] == 'B'
    assert preparar_modelo(datos | {'fecha_corte': '2026-01-15'})['arrastre'] == 'A'


def test_arrastre_cbc_respeta_politica_de_plan():
    """Mismo caso de pérdida y renta con CBC: IR A 6, B 18."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    h['arrastre'] = cambiar(h['arrastre'], dict(sistema='B', fraccion=.5, anos=None), '2026-02-01')
    d = modelo(h)
    a = optimizar(d | {'fecha_corte': '2026-01-15'}, backend='pulp')
    b = optimizar(d, backend='pulp')
    assert a['estado'] == b['estado'] == 'Optimal'
    assert a['impuesto'] == pytest.approx([0, 6])
    assert b['impuesto'] == pytest.approx([0, 18])


def test_van_cambia_con_parametro_editado_en_plan(tmp_path):
    """CPPC 5 %: VAN 4.7619; tasa declarada 10 %: VAN 0, ambas visibles."""
    from planeamiento.finanzas import evaluar_van_plan
    h = parametros_arranque('2026-01-01', horas_turno=8)
    d = modelo(h)
    d['evaluacion_proyecto'] = dict(patrimonio=100, deuda_total=0, ke=.05, kd=.04,
                                   flujo_e=[-100, 110], flujo_f=[-100, 110])
    ruta = tmp_path / 'PLAN.xlsx'
    escribir(ruta, d, version_a='FIXTURE', fuente='S6')
    a, _, _ = leer(ruta)
    assert evaluar_van_plan(a)['vane'] == pytest.approx(110 / 1.05 - 100)
    assert evaluar_van_plan(a)['vane_usuario'] is None
    w = load_workbook(ruta)
    s = w['PARAMETROS_VIGENCIA']
    for fila in s.iter_rows(min_row=2):
        if fila[0].value == 'tasa_van':
            fila[2].value = '2026-01-31'
    s.append(['tasa_van', '2026-02-01', None, '{"modo":"CPPC","tasa_usuario":0.1}', '{"fuente":"Dueño"}'])
    w.save(ruta)
    w.close()
    b, _, _ = leer(ruta)
    r = evaluar_van_plan(b)
    assert r['vane'] == pytest.approx(110 / 1.05 - 100)
    assert r['vane_usuario'] == pytest.approx(0)
    assert b['parametros_vigencia']['tasa_van'][-1]['fuente'] == 'Dueño'

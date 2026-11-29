import pytest
from copy import deepcopy
from pathlib import Path
from planeamiento.parametros import cambiar, vigente
from planeamiento.marbell import DATOS, calcular, estados_replica
from planeamiento.finanzas import superiora, impuesto_anual, igv, deuda, van
from planeamiento.plan_xlsx import escribir, leer
from planeamiento.integracion import exportar_plan
from planeamiento.contrato_a import leer_a
from planeamiento.versiones import reproyectar, aprobar
from planeamiento.simulacion import simular
PDF_L = [38000, 228000, 80000, 0, 109000, 0, 0, 0, 0, 0, 0, 0]
PDF_CAJA = [18967, 20433, 23787, 18000, 21413, 18000, 18000, 18000, 186140, 444590, 704210, 768950]

def test_n1_vigencia():
    """Instancia n1 vigencia. Esperado: h[0]['hasta'] is None; j[0]['hasta'] == '2026-02-28'."""
    h = cambiar([], 0.015, '2026-01-01')
    j = cambiar(h, 0.02, '2026-03-01')
    assert h[0]['hasta'] is None
    assert j[0]['hasta'] == '2026-02-28'
    assert vigente(j, '2026-02-28') == 0.015
    assert vigente(j, '2026-03-01') == 0.02
    with pytest.raises(ValueError):
        cambiar(j, 0, '2026-02-01')
    with pytest.raises(LookupError):
        vigente(j, '2025-01-01')

def test_n2_valores(tmp_path):
    """Instancia n2 valores. Esperado: d == DATOS; len(c) == 4."""
    f = tmp_path / 'PLAN.xlsx'
    escribir(f)
    d, c = leer(f)
    assert d == DATOS
    assert len(c) == 4
    assert d['apertura']['caja'] == 24820 and d['apertura']['capital'] == 1065000 and (d['cif_fijo'] == 1084300)

@pytest.mark.parametrize('producto,esperado', [('plastico', [21000, 23500, 26500, 29000, 31000, 33000, 37500, 39500, 36500, 30000, 22500, 50000]), ('metal', [19000, 19000, 21000, 23000, 25500, 26500, 24500, 22000, 20500, 19000, 17000, 28000])])
def test_n3_cuadro8(producto, esperado):
    """Instancia n3 cuadro8. Esperado: [f['produccion'] for f in fs] == esperado; f['inicial'] + f['produccion'] - f['ventas'] == f['final']."""
    fs = calcular()['produccion'][producto]
    assert [f['produccion'] for f in fs] == esperado
    for f in fs:
        assert f['inicial'] + f['produccion'] - f['ventas'] == f['final']

@pytest.mark.parametrize('m,usos,compras,importes', [('A', [99000, 104000, 116000, 127000, 138500, 145500, 148500, 145000, 134500, 117000, 96000, 184000], [188000, 116000, 127000, 138500, 145500, 148500, 145000, 134500, 117000, 96000, 184000, 100000], [150400, 92800, 101600, 110800, 116400, 118800, 116000, 107600, 93600, 76800, 147200, 80000]), ('B', [101000, 108500, 121500, 133000, 144000, 152000, 161500, 162500, 150500, 128000, 101500, 206000], [184500, 121500, 133000, 144000, 152000, 161500, 162500, 150500, 128000, 101500, 206000, 100000], [110700, 72900, 79800, 86400, 91200, 96900, 97500, 90300, 76800, 60900, 123600, 60000])])
def test_n3_cuadros9_10(m, usos, compras, importes):
    """Instancia n3 cuadros9 10. Esperado: [f['uso'] for f in fs] == usos; [f['compra'] for f in fs] == compras."""
    fs = calcular()['materiales'][m]
    assert [f['uso'] for f in fs] == usos
    assert [f['compra'] for f in fs] == compras
    assert [f['importe'] for f in fs] == pytest.approx(importes)
    for f in fs:
        assert f['inicial'] + f['compra'] - f['uso'] == f['final']

def test_n4_pdf_caja():
    """Instancia n4 pdf caja. Esperado: [round(x['final']) for x in f] == PDF_CAJA; [round(x['interes']) for x in f] == [253, 1773, 2307, 2307, 2447, 2447, 1889, 1773, 453, 0, 0, 0]."""
    r = calcular(desembolsos_fijados=PDF_L)
    f = r['caja']
    assert [round(x['final']) for x in f] == PDF_CAJA
    assert [round(x['interes']) for x in f] == [253, 1773, 2307, 2307, 2447, 2447, 1889, 1773, 453, 0, 0, 0]
    assert r['cobros'] == pytest.approx([158700, 456840, 661800, 745820, 825560, 901640, 968160, 1007000, 1015980, 973600, 880820, 745540])
    assert r['pagos'] == [202300, 681600, 736140, 661400, 928700, 818790, 948950, 807250, 779400, 715150, 621200, 680800]

def test_n4_automatico_minimo():
    """Instancia n4 automatico minimo. Esperado: [x['prestamo'] for x in f] == [38000, 226000, 77000, 0, 106000, 0, 0, 0, 0, 0, 0, 0]; f[-1]['final'] > 768950."""
    f = calcular()['caja']
    assert [x['prestamo'] for x in f] == [38000, 226000, 77000, 0, 106000, 0, 0, 0, 0, 0, 0, 0]
    for x in f:
        assert x['final'] >= 18000 - 1e-07
        if x['prestamo']:
            assert x['final'] - 1000 * (1 - 0.08 / 12) < 18000
    assert f[-1]['final'] > 768950

def test_n5_cuadre_conciliacion():
    """Instancia n5 cuadre conciliacion. Esperado: r['ajuste_cif'] == 81950; r['ajuste_pt'] == pytest.approx(7378, abs=1)."""
    r = estados_replica(desembolsos_fijados=PDF_L)
    assert r['ajuste_cif'] == 81950
    assert r['ajuste_pt'] == pytest.approx(7378, abs=1)
    assert r['ajuste_cv'] == pytest.approx(74572, abs=1)
    assert r['utilidad_neta'] == pytest.approx(1166325, abs=1)
    for f in r['estados']:
        assert f['diferencia'] == pytest.approx(0, abs=1e-05)
    s = r['estados'][-1]['saldos']
    assert s['cxp'] == pytest.approx(398000 - 81950)
    assert s['pt'] == pytest.approx(696997 - 7378, abs=1)
    assert s['cxc'] == 689400
    assert s['superavit'] == pytest.approx(1115663 + 52200 - 144718, abs=1)

@pytest.mark.parametrize('s,ir,u,perdida', [('A', 6, 14, 0), ('B', 18, 2, 40), ('SIN', 36, -16, 0)])
def test_n5_instancia_a(s, ir, u, perdida):
    """Instancia n5 instancia a. Esperado: r[-1]['impuesto'] == ir; sum((x['neto'] for x in r)) == u."""
    r = impuesto_anual([-100, 120], 0.3, s)
    assert r[-1]['impuesto'] == ir
    assert sum((x['neto'] for x in r)) == u
    assert r[-1]['perdida'] == perdida

def test_n5_vencimiento():
    """Instancia n5 vencimiento. Esperado: impuesto_anual([-100, 0, 0, 0, 0, 120], 0.3, 'A')[-1]['impuesto'] == 36; impuesto_anual([-100, 0, 0, 0, 120], 0.3, 'A')[-1]['impuesto'] == 6."""
    assert impuesto_anual([-100, 0, 0, 0, 0, 120], 0.3, 'A')[-1]['impuesto'] == 36
    assert impuesto_anual([-100, 0, 0, 0, 120], 0.3, 'A')[-1]['impuesto'] == 6

def test_n5_instancia_b():
    """Instancia n5 instancia b. Esperado: r == [dict(favor=18, pago=0), dict(favor=0, pago=18)]; (c1, c2) == (182, 370)."""
    r = igv([100, 200], [200, 0], 0.18)
    assert r == [dict(favor=18, pago=0), dict(favor=0, pago=18)]
    c1 = 300 + 118 - 236
    c2 = c1 + 236 - r[-1]['pago'] - 30
    assert (c1, c2) == (182, 370)

def test_n6_superiora():
    """Instancia n6 superiora. Esperado: [round(x['cuota']) for x in s['deuda']] == [194257] * 10; s['netos_deuda'] == pytest.approx([171757, 173546, 175424, 177396, 179467, 181641, 183924, 186322, 188839, 191482], abs=1)."""
    s = superiora()
    assert [round(x['cuota']) for x in s['deuda']] == [194257] * 10
    assert s['netos_deuda'] == pytest.approx([171757, 173546, 175424, 177396, 179467, 181641, 183924, 186322, 188839, 191482], abs=1)
    assert s['flujo_e'] == [-2000000, 539000, 574000, 595000, 609000, 574000, 550000, 550000, 550000, 490000, 525000]
    assert [round(x / 1000) for x in s['flujo_f']] == [-500, 194, 221, 234, 239, 194, 550, 550, 550, 490, 525]
    assert s['tire'] == pytest.approx(0.2524, abs=0.0005)
    assert s['tirf'] == pytest.approx(0.4942, abs=0.0005)

def test_n6b_cppc_recuperacion():
    """Instancia n6b cppc recuperacion. Esperado: s['kd'] == pytest.approx(0.071225); s['ke'] == 0.08."""
    s = superiora()
    assert s['kd'] == pytest.approx(0.071225)
    assert s['ke'] == 0.08
    assert s['cppc'] == pytest.approx(0.0734, abs=0.0001)
    assert s['recuperacion_e'] == pytest.approx(3 + 292000 / 609000)
    assert s['recuperacion_f'] == pytest.approx(2 + (500000 - s['flujo_f'][1] - s['flujo_f'][2]) / s['flujo_f'][3])
    assert van([-100, 110], 0.1) == pytest.approx(0)

def test_n7_contrato_real():
    """Instancia n7 contrato real. Esperado: a['empresa']['codigo'] == 'SRV' and a['periodo'] == '2025-08'; a['fundamento'] is None."""
    from planeamiento.rutas import fuentes
    a = leer_a(fuentes() / 'contrato_A' / 'segundo_2025-08_REAL.json')
    assert a['empresa']['codigo'] == 'SRV' and a['periodo'] == '2025-08'
    assert a['fundamento'] is None
    assert a['fuente_r1']['disponible'] and (not a['fuente_r1']['publicada'])
    assert any(('resultado R1' in k for k in a['faltantes']))
    assert len(a['compras']) == 1 and a['compras'][0]['importe'] == 8700
    t = {x['codigo']: x['tasa'] for x in a['actividades']}
    assert t['BOB'] == pytest.approx(9500 / 550)
    assert t['PRU'] == pytest.approx(21.590909)

def test_n9_linaje():
    """Instancia n9 linaje. Esperado: a['estado'] == 'vigente' and v['estado'] == 'borrador'; anterior['estado'] == 'sustituida' and nuevo['estado'] == 'vigente'."""
    a = dict(id='V1', estado='vigente', compromisos=[dict(id='C1', estado='en_ejecucion', recurso='R', periodo=1, cantidad=1), dict(id='C2', estado='comprometido', recurso='R', periodo=2, cantidad=1)])
    hijos = [dict(x, id=x['id'] + 'b', origen=x['id']) for x in a['compromisos']]
    hijos[1]['periodo'] = 3
    v = reproyectar(a, 'V2', '2026-11-29', 'A1', hijos)
    assert a['estado'] == 'vigente' and v['estado'] == 'borrador'
    anterior, nuevo = aprobar(a, v, 'gerente')
    assert anterior['estado'] == 'sustituida' and nuevo['estado'] == 'vigente'
    hijos[0]['periodo'] = 2
    with pytest.raises(ValueError):
        reproyectar(a, 'V3', '2026-11-29', 'A1', hijos)

def test_n10_excel(tmp_path):
    """Instancia n10 excel. Esperado: q.exists() and q.stat().st_size > 5000; r['caja'][-1]['final'] == pytest.approx(768950, abs=1)."""
    p = tmp_path / 'PLAN.xlsx'
    escribir(p)
    q = tmp_path / 'SALIDA.xlsx'
    r, e = exportar_plan(p, q, desembolsos_fijados=PDF_L)
    assert q.exists() and q.stat().st_size > 5000
    assert r['caja'][-1]['final'] == pytest.approx(768950, abs=1)

def test_n11_dispersion_cero_y_semilla():
    """Instancia n11 dispersion cero y semilla. Esperado: z['utilidad']['p50'] == central['utilidad_neta']; [x['p50'] for x in z['caja']] == central['cajas']."""
    base = estados_replica(desembolsos_fijados=PDF_L)

    def evaluar(f):
        d = deepcopy(DATOS)
        d['ventas'] = {k: [x * f['demanda'] for x in v] for k, v in d['ventas'].items()}
        r = estados_replica(d)
        return dict(cajas=[x['saldos']['caja'] for x in r['estados']], utilidad_neta=r['utilidad_neta'])
    central = evaluar({'demanda': 1})
    z = simular(evaluar, {'demanda': (1, 1, 1)}, 5, 42, 18000)
    assert z['utilidad']['p50'] == central['utilidad_neta']
    assert [x['p50'] for x in z['caja']] == central['cajas']
    r = simular(evaluar, {'demanda': (0.95, 1, 1.05)}, 20, 42, 18000)
    assert r == simular(evaluar, {'demanda': (0.95, 1, 1.05)}, 20, 42, 18000)
    assert r['utilidad']['p05'] <= r['utilidad']['p50'] <= r['utilidad']['p95']
from planeamiento.optimizador import optimizar

def _base(t=2, **kw):
    return dict(T=t, M=1000000, caja_inicial=1000, caja_min=0, capacidad={}, ordenes=[], **kw)

def _ot(i, precio, costo, **kw):
    return dict(id=i, cantidad=1, precio_total=precio, costo_venta_a=costo, pago_operativo=costo, entrega=0, multa=0, **kw)

def test_n8_instancia_d_actividades():
    """Instancia n8 instancia d actividades. Esperado: r['estado'] == 'Optimal'; sorted(r['programacion'].values()) == [0, 1]."""
    d = _base()
    d['capacidad'] = {'BOB': [2, 2], 'PRU': [1, 1]}
    d['ordenes'] = [_ot(i, [200, 190], 30, actividades={'BOB': {'BOB': 1}, 'PRU': {'PRU': 1}}) for i in ('A', 'B')]
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert sorted(r['programacion'].values()) == [0, 1]
    assert len(r['asignacion']) == 4
    assert r['utilidad'] == pytest.approx(330)

def test_n8_instancia_e_prestamo():
    """Instancia n8 instancia e prestamo. Esperado: r['estado'] == 'Optimal'; r['prestamos']['0:P'] == 4000."""
    d = _base(3, gasto_devengado=[2500, 0, 0], pagos_externos=[2500, 0, 0], cobros_externos=[0, 3000, 8000], ingreso_devengado_externo=[0, 3000, 8000], perfiles=[dict(id='P', multiplo=1000, limite=5000, coef=[(0.5, 0.01), (0.5, 0.005)])])
    d['caja_inicial'] = 0
    d['caja_min'] = 1000
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['prestamos']['0:P'] == 4000
    assert r['caja'] == pytest.approx([1500, 2460, 8440])
    assert r['utilidad'] == pytest.approx(8440)

def test_n8_instancia_g_contradiccion():
    """Instancia n8 instancia g contradiccion. Esperado: optimizar(d, backend='pulp', criterio='neto_con_multa')['programacion'] == {'A': 0}; a['programacion'] == {'A': 0} and a['utilidad'] == pytest.approx(25)."""
    d = _base()
    o = _ot('A', 100, [75, 60])
    d['ordenes'] = [o]
    o['multa'] = 20
    assert optimizar(d, backend='pulp', criterio='neto_con_multa')['programacion'] == {'A': 0}
    o['multa'] = 10
    a = optimizar(d, backend='pulp')
    b = optimizar(d, backend='pulp', criterio='neto_con_multa')
    assert a['programacion'] == {'A': 0} and a['utilidad'] == pytest.approx(25)
    assert b['programacion'] == {'A': 1} and b['utilidad'] == pytest.approx(30)

def test_n8_instancia_a_ir():
    """Instancia n8 instancia a ir. Esperado: r['impuesto'] == pytest.approx([0, im]); r['utilidad'] == pytest.approx(u)."""
    d = _base(ejercicios=[[0], [1]], ir=0.3)
    d['ordenes'] = [_ot('A', 100, 200, ventana=[0]), _ot('B', 200, 80, ventana=[1])]
    for s, im, u in [('A', 6, 14), ('B', 18, 2), ('SIN', 36, -16)]:
        r = optimizar(d | {'arrastre': s}, backend='pulp')
        assert r['impuesto'] == pytest.approx([0, im])
        assert r['utilidad'] == pytest.approx(u)

def test_n8_instancia_b_igv():
    """Instancia n8 instancia b igv. Esperado: r['caja'] == pytest.approx([182, 370]); r['impuesto'] == pytest.approx([30])."""
    d = _base(igv=0.18, igv_plazo=0, ir=0.3)
    d['caja_inicial'] = 300
    d['ordenes'] = [_ot('A', 100, 200, ventana=[0], receta={'M': 1}), _ot('B', 200, 0, ventana=[1])]
    d['ordenes'][0]['pago_operativo'] = 0
    d['materiales'] = {'M': dict(inicial=0, limite_compra=[1, 0], precio_compra_a=200)}
    r = optimizar(d, backend='pulp')
    assert r['caja'] == pytest.approx([182, 370])
    assert r['impuesto'] == pytest.approx([30])
    assert r['utilidad'] == pytest.approx(70)

def test_n8_dominancia_pequena():
    """Instancia n8 dominancia pequena. Esperado: r['estado'] == s['estado'] == 'Optimal'; s['utilidad'] >= r['utilidad']."""
    d = _base()
    d['ordenes'] = [_ot('A', [100, 120], 20)]
    d['ordenes'][0]['entrega'] = 1
    r = optimizar(d, backend='pulp', fijaciones={'z:A:0': 1})
    s = optimizar(d, backend='pulp')
    assert r['estado'] == s['estado'] == 'Optimal'
    assert s['utilidad'] >= r['utilidad']
    assert s['programacion'] == {'A': 1}

def test_n0_receptor_transaccional():
    """Instancia n0 receptor transaccional. Esperado: s.registrar(h)['aceptado']; s.registrar(h)['repetido']."""
    from planeamiento.eventos import EstadoPlan, PEDIDO, TIPOS_EVENTO
    s = EstadoPlan(partidas={'P': dict(asignado=100, comprometido=0, ejecutado=0)}, documentos={'D': dict(tipo='PAGAR', saldo=50)}, tesoreria={'T': 100})
    h = dict(id='E1', tipo=PEDIDO, fecha='2026-11-29', ot='A-1', cliente='X', fecha_entrega='2026-12-01', precio=150, multa=10, compromiso='C1', partida='P', importe_comprometido=80)
    assert s.registrar(h)['aceptado']
    assert s.registrar(h)['repetido']
    assert s.estado()['partidas']['P']['comprometido'] == 80
    before = s.estado()
    assert not s.registrar(h | {'id': 'E2', 'ot': 'A-2', 'compromiso': 'C2', 'importe_comprometido': 30})['aceptado']
    assert s.estado() == before
    p = dict(id='E3', tipo=TIPOS_EVENTO[3], fecha='2026-11-29', documento='D', monto=20, tesoreria='T')
    assert s.registrar(p)['aceptado']
    assert s.estado()['documentos']['D']['saldo'] == 30
    assert s.estado()['tesoreria']['T'] == 80

def test_n9_programacion_cercana():
    """Instancia n9 programacion cercana. Esperado: r['estado'] == 'Optimal' and r['cambios'] == 1; {x['id']: x['inicio'] for x in r['programacion']} == {'A': 0, 'B': 2}."""
    from planeamiento.programacion import programar
    ts = [dict(id='A', duracion=2, recursos=['M1'], comunicado=['M1', 0], en_curso=True), dict(id='B', duracion=1, recursos=['M1', 'M2'], predecesoras=['A'], comunicado=['M1', 2])]
    r = programar(ts, {'M1': [1, 1, 0, 1], 'M2': [1, 1, 1, 1]}, backend='pulp')
    assert r['estado'] == 'Optimal' and r['cambios'] == 1
    assert {x['id']: x['inicio'] for x in r['programacion']} == {'A': 0, 'B': 2}

def test_n9_julio_menos_20():
    """Instancia n9 julio menos 20. Esperado: r['apertura_pt'] == {'plastico': 27300, 'metal': 16700}; [x['produccion'] for x in r['produccion']['plastico']] == [32700, 36500, 30000, 22500, 50000]."""
    from planeamiento.marbell import julio_menos_20
    r = julio_menos_20()
    assert r['apertura_pt'] == {'plastico': 27300, 'metal': 16700}
    assert [x['produccion'] for x in r['produccion']['plastico']] == [32700, 36500, 30000, 22500, 50000]
    assert [x['produccion'] for x in r['produccion']['metal']] == [16800, 20500, 19000, 17000, 28000]
    assert r['materiales']['A'][0]['uso'] == 115800
    assert r['materiales']['A'][0]['compra'] == 105300
    assert r['materiales']['B'][0]['uso'] == 131700
    assert r['materiales']['B'][0]['compra'] == 119700

def test_n6_deuda_lineas():
    """Instancia n6 deuda lineas. Esperado: len(ls) == 4; sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): 100, ('2027-02',): -110}."""
    from planeamiento.finanzas import lineas_deuda
    from planeamiento.sintesis import sintetizar
    p = deuda(100, 0.1, 1)
    ls = lineas_deuda(100, p, ['2027-01-01', '2027-02-01'], ticket='L1', version='V1', centro='FIN', recurso='BANCO')
    assert len(ls) == 4
    assert sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): 100, ('2027-02',): -110}

def test_n1_medido():
    """Instancia n1 medido. Esperado: vigente(r, '2027-02-01') == 3 and r[-1]['condicion'] == 'MEDIDO'."""
    from planeamiento.parametros import cerrar_con_evidencia
    h = cambiar([], 1, '2027-01-01')
    r = cerrar_con_evidencia(h, [2, 4], '2027-02-01', minimo=2, aprobador='G')
    assert vigente(r, '2027-02-01') == 3 and r[-1]['condicion'] == 'MEDIDO'

def test_api_biblioteca():
    """C6: conserva el oráculo de cálculo y de umbral sin endpoint HTTP."""
    from planeamiento.versiones import desviacion
    assert round(calcular(desembolsos_fijados=PDF_L)['caja'][-1]['final']) == 768950
    assert not desviacion(100, 110)['disparo']
    assert desviacion(100, 111)['disparo']

def test_n8_instancia_c_reconstruida():
    """Instancia n8 instancia c reconstruida. Esperado: r['caja'] == pytest.approx([19.2, 97.6]); r['utilidad'] == pytest.approx(97.6)."""
    d = _base()
    d['caja_inicial'] = 0
    o = _ot('A', 100, 0, ventana=[0], cobranza=[(0, 0.192), (1, 0.784)], descuento=0.008, incobrable=0.016)
    d['ordenes'] = [o]
    r = optimizar(d, backend='pulp')
    assert r['caja'] == pytest.approx([19.2, 97.6])
    assert r['utilidad'] == pytest.approx(97.6)

def test_n8_instancia_f_reconstruida():
    """Instancia n8 instancia f reconstruida. Esperado: r['caja'] == pytest.approx([0, 50]); r['cxc_terminal'] == pytest.approx(100)."""
    d = _base()
    d['caja_inicial'] = 0
    d['ordenes'] = [_ot('A', 150, 0, ventana=[0], cobranza=[(1, 1 / 3), (2, 1 / 3), (3, 1 / 3)])]
    r = optimizar(d, backend='pulp')
    assert r['caja'] == pytest.approx([0, 50])
    assert r['cxc_terminal'] == pytest.approx(100)

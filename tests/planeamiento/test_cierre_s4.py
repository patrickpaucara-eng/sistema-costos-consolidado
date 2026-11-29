"""Aceptación local MN02: las pruebas de integración no sustituyen C39 ni PuLP."""
import importlib.util
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import json
import pytest
from openpyxl import load_workbook
from planeamiento.coordinador import Coordinador
from planeamiento.eventos import TIPOS_EVENTO
from planeamiento.finanzas import caja_revolvente
from planeamiento.marbell import DATOS, calcular, estados_replica
from planeamiento.estados import proyectar
from planeamiento.optimizador import optimizar
from planeamiento.proyeccion import vistas, verificar_flujos
from planeamiento.sintesis import sintetizar
from planeamiento.plan_operativo import exportar_version, escribir, ejecutar
from planeamiento.sesion import adaptar_demo, SesionPlaneamiento
from planeamiento.transiciones import transicion

def modelo():
    return dict(T=2, M=1, caja_inicial=100, caja_min=0, capacidad={}, ordenes=[dict(id='OT', cantidad=1, precio_total=100, costo_venta_a=20, pago_operativo=20, entrega=0, multa=0)], fechas_periodos=['2026-12-01', '2027-01-01'], centro_pres='C', recurso_pres='R', modo_impacto='DEMO_CAJA_APERTURA')

def apertura():
    return dict(documentos={'D': dict(tipo='PAGAR', saldo=30)}, tesoreria={'T': 100})

def pago(ident='E', monto=10):
    return dict(id=ident, tipo=TIPOS_EVENTO[3], fecha='2026-11-29', documento='D', monto=monto, tesoreria='T')

def test_n0_transicion_v3():
    """Instancia n0 transicion v3. Esperado: transicion('COMPROMISO', 'comprometido', 'en ejecución') == 'en ejecución'."""
    assert transicion('COMPROMISO', 'comprometido', 'en ejecución') == 'en ejecución'
    with pytest.raises(ValueError):
        transicion('PLAN-FINANCIAMIENTO', 'propuesto', 'pagado')

@pytest.mark.parametrize('politica', ['pdf', 'incurrido'])
def test_n4_n5_cif_explicito(politica):
    """Instancia n4 n5 cif explicito. Esperado: p['politica_cif'] == politica; z['saldos']['cxp'] == pytest.approx(saldo)."""
    p = calcular(politica_cif=politica)
    r = estados_replica(flujos=p)
    a = DATOS['apertura']
    saldo = a['cxp']
    caja = a['caja']
    deuda = 0
    for t, (z, f) in enumerate(zip(r['estados'], p['caja'])):
        inc = 1084300 / 12 + 0.05 * p['hh'][t]
        pagado = a['cxp'] if t == 0 else p['compras'][t - 1] + 100000 + (p['cif'][t - 1] if politica == 'pdf' else 1084300 / 12 + 0.05 * p['hh'][t - 1]) - 26000
        saldo += p['compras'][t] + 100000 + inc - 26000 - pagado
        caja += p['cobros'][t] - p['pagos'][t] + f['prestamo'] - f['interes'] - f['amortizacion']
        deuda += f['prestamo'] - f['amortizacion']
        assert z['saldos']['cxp'] == pytest.approx(saldo)
        assert z['saldos']['caja'] == pytest.approx(caja)
        assert f['saldo'] == pytest.approx(deuda)
        assert abs(z['diferencia']) < 1e-05
        assert caja >= 18000 - 1e-06
    assert p['politica_cif'] == politica
    if politica == 'incurrido':
        assert p['cif_pago'] == pytest.approx(p['cif_inc'])
    else:
        assert p['cif_pago'] == p['cif']

@pytest.mark.parametrize('campo', ['mov_caja', 'costo_produccion'])
def test_n5_no_acepta_libro_descuadrado(campo):
    """Instancia n5 no acepta libro descuadrado. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    r = estados_replica()
    fs = deepcopy(r['filas'])
    fs[2][campo] += 100
    with pytest.raises(ValueError, match='concilia|descuadrado'):
        proyectar(DATOS['apertura'], fs, 0.3)

@pytest.mark.parametrize('dato', [float('nan'), float('inf'), -1, True])
def test_n4_rechaza_cobro_invalido(dato):
    """Instancia n4 rechaza cobro invalido. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    with pytest.raises(ValueError):
        caja_revolvente(10, 0, 0.01, 100, [dato], [0])

@pytest.mark.parametrize('backend', ['pulp', pytest.param('scipy', marks=pytest.mark.skipif(importlib.util.find_spec('scipy') is None, reason='SciPy opcional'))])
def test_n8_n9_n10_flujos_pers(backend):
    """Instancia n8 n9 n10 flujos pers. Esperado: r['estado'] == 'Optimal'; r['caja'] == pytest.approx([190, 185])."""
    d = modelo()
    d['aportes'] = [10, 0]
    d['dividendos'] = [0, 5]
    r = optimizar(d, backend=backend)
    assert r['estado'] == 'Optimal'
    assert r['caja'] == pytest.approx([190, 185])
    assert verificar_flujos(r['flujos'], 100, [0, 0])
    ls = vistas(r, d['fechas_periodos'], version='V', centro='C', recurso='R')
    assert {k: float(v) for k, v in sintetizar(ls, 'Presupuesto de efectivo').items()} == pytest.approx({('2026-12-01',): 90, ('2027-01-01',): -5})
    f = deepcopy(r['flujos'])
    f[0]['cobros'] += 1
    with pytest.raises(ValueError):
        verificar_flujos(f, 100, [0, 0])

def test_n0_n9_replay_conciliacion_y_exportacion(tmp_path):
    """Instancia n0 n9 replay conciliacion y exportacion. Esperado: c.registrar(pago())['corrida']['estado'] == 'Optimal'; not c.registrar(pago('E2', 999))['aceptado']."""
    p = tmp_path / 'snapshot.json'
    c = Coordinador(p, estado=apertura(), modelo=modelo(), version_a='A-DEMO', adaptador=adaptar_demo, backend='pulp')
    assert c.registrar(pago())['corrida']['estado'] == 'Optimal'
    assert not c.registrar(pago('E2', 999))['aceptado']
    s = c.estado()
    clave = next(iter(s['hechos_pendientes']))
    assert c.conciliar_rechazo(clave, motivo='importe digitado incorrecto', gerente='G', hecho_corregido=pago('E3', 5))['estado'] == 'Optimal'
    assert c.verificar_replay()
    s = c.estado()
    assert s['estado']['tesoreria']['T'] == 85
    assert s['hechos_pendientes'][clave]['hecho']['monto'] == 999
    assert s['borrador']['lineas_pres']
    buf = BytesIO()
    exportar_version(s, buf, borrador=True)
    with pytest.raises(ValueError):
        exportar_version(s, BytesIO())
    c.aprobar(s['borrador']['id'], s['revision'], 'G')
    c = Coordinador(p, adaptador=adaptar_demo, backend='pulp')
    assert c.verificar_replay()
    buf = BytesIO()
    exportar_version(c.estado(), buf)
    buf.seek(0)
    w = load_workbook(buf, read_only=True)
    assert {'VERSION', 'FLUJOS', 'PRES'} <= set(w.sheetnames)
    assert w['VERSION']['B3'].value == 'vigente'
    w.close()
    s = c.estado()
    s['corridas'][-1]['resultado']['flujos'][0]['caja_final'] += 1
    with pytest.raises(ValueError, match='certificable'):
        exportar_version(s, BytesIO())

def test_n10_api_interna_snapshot_extremo_a_extremo(tmp_path):
    """C6: misma transacción y exportación que la prueba HTTP, sin servidor."""
    p = tmp_path / 'api.json'
    sesion = SesionPlaneamiento(p, backend='pulp', adaptador=adaptar_demo)
    assert sesion.procesar('cargar', dict(datos=modelo(), estado=apertura(), version_a='A-DEMO'))['cargado']
    assert sesion.procesar('evento', pago())['corrida']['estado'] == 'Optimal'
    estado = sesion.procesar('estado', {})
    assert estado['vigente'] is None and estado['borrador']['flujos']
    aprobacion = dict(id=estado['borrador']['id'], revision=estado['revision'], gerente='G')
    assert sesion.procesar('aprobar', aprobacion)['estado'] == 'vigente'
    assert sesion.procesar('replay', {})['reproducible']
    buffer = BytesIO()
    exportar_version(sesion.procesar('estado', {}), buffer)
    buffer.seek(0)
    w = load_workbook(buffer, read_only=True)
    try:
        assert 'PRES' in w.sheetnames
    finally:
        w.close()
    c = Coordinador(p, adaptador=adaptar_demo, backend='pulp')
    assert c.estado()['vigente']['id'] == 'V-1' and c.verificar_replay()

def test_n10_plan_xlsx_vistas(tmp_path):
    """Instancia n10 plan xlsx vistas. Esperado: r['estado'] == 'Optimal'; {'FLUJOS', 'PRES'} <= set(w.sheetnames)."""
    p = tmp_path / 'entrada.xlsx'
    q = tmp_path / 'salida.xlsx'
    escribir(p, modelo(), version_a='A-DEMO', fuente='[SUPUESTO: falta C39]')
    r = ejecutar(p, q, backend='pulp')
    assert r['estado'] == 'Optimal'
    w = load_workbook(q, read_only=True)
    assert {'FLUJOS', 'PRES'} <= set(w.sheetnames)
    w.close()

def test_n7_r1_codigo_presente_no_publicacion():
    """Instancia n7 r1 codigo presente no publicacion. Esperado: r['fuente_r1']['disponible']; not r['fuente_r1']['publicada']."""
    from planeamiento.contrato_a import leer_a
    from planeamiento.rutas import fuentes
    r = leer_a(fuentes() / 'contrato_A' / 'segundo_2025-08_REAL.json')
    assert r['fuente_r1']['disponible']
    assert not r['fuente_r1']['publicada']
    assert len(r['fuente_r1']['sha256']) == 64
    assert '[SUPUESTO: falta C39]' in r['estado']

def test_n10_excel_coordinador_ciclo_completo(tmp_path):
    """Instancia n10 excel coordinador ciclo completo. Esperado: s.procesar('inicial', {})['estado'] == 'Optimal'; s.procesar('aprobar', dict(id='V-0', revision=0, gerente='G'))['estado'] == 'vigente'."""
    p = tmp_path / 'entrada.xlsx'
    escribir(p, modelo(), version_a='A-DEMO', fuente='[SUPUESTO: falta C39]')
    s = SesionPlaneamiento(tmp_path / 'snapshot.json', backend='pulp', adaptador=adaptar_demo)
    s.cargar_xlsx(p, estado=apertura())
    assert s.procesar('inicial', {})['estado'] == 'Optimal'
    assert s.procesar('aprobar', dict(id='V-0', revision=0, gerente='G'))['estado'] == 'vigente'
    assert s.procesar('evento', pago())['corrida']['estado'] == 'Optimal'
    assert s.procesar('aprobar', dict(id='V-1', revision=1, gerente='G'))['anterior'] == 'V-0'
    assert s.c.verificar_replay()
    q = tmp_path / 'vigente.xlsx'
    exportar_version(s.c.estado(), q)
    w = load_workbook(q, read_only=True)
    assert w['VERSION']['B2'].value == 'V-1'
    w.close()

def test_n5_identidad_final_pdf_partida_por_partida():
    """Instancia n5 identidad final pdf partida por partida. Esperado: set(pdf) == set(s); s[k] == pytest.approx(v, abs=1)."""
    f = estados_replica(desembolsos_fijados=[38000, 228000, 80000, 0, 109000, 0, 0, 0, 0, 0, 0, 0])
    s = f['estados'][-1]['saldos']
    pdf = {'caja': 768950, 'cxc': 689400, 'mp': 140000, 'pt': 696997, 'equipo': 1785500, 'seguro': 140000, 'deuda': 0, 'cxp': 398000, 'nomina': 460000, 'ir_interes': 536924, 'dep_acum': 852000, 'capital': 1065000, 'superavit': 1115663}
    delta_cv = 74572
    incobrables = 206740
    pdf['pt'] -= 7378
    pdf['cxp'] -= 81950
    pdf['ir_interes'] += (delta_cv - incobrables) * 0.3
    pdf['superavit'] += (delta_cv - incobrables) * 0.7
    assert set(pdf) == set(s)
    for k, v in pdf.items():
        assert s[k] == pytest.approx(v, abs=1), k

def test_n0_rectificacion_replay_preserva_original_y_version(tmp_path):
    """Instancia n0 rectificacion replay preserva original y version. Esperado: c.estado() == s; r['estado'] == 'Optimal'."""
    c = Coordinador(tmp_path / 's.json', estado=apertura(), modelo=modelo(), version_a='A-DEMO', adaptador=adaptar_demo, backend='pulp')
    c.registrar(pago())
    c.aprobar('V-1', 1, 'G')
    c.registrar(pago('E2', 5))
    s = c.estado()
    with pytest.raises(ValueError, match='rompe replay'):
        c.rectificar('E', pago('E3', 29), motivo='prueba', gerente='G')
    assert c.estado() == s
    r = c.rectificar('E', pago('E3', 8), motivo='importe corregido por fuente', gerente='G')
    assert r['estado'] == 'Optimal'
    x = c.estado()
    assert x['estado']['tesoreria']['T'] == 87
    assert x['registro_hechos']['E']['monto'] == 10
    assert x['orden_hechos'] == ['E3', 'E2']
    assert x['vigente']['id'] == 'V-1'
    assert c.registrar(pago())['repetido']
    assert c.verificar_replay()
    assert x['modelo']['caja_inicial'] == 87

def test_n9_reconstruye_modelo_si_falla_adaptador(tmp_path):
    """Instancia n9 reconstruye modelo si falla adaptador. Esperado: c.registrar(pago())['corrida']['estado'] == 'bloqueada'; c.registrar(pago('E2', 5))['corrida']['estado'] == 'Optimal'."""

    def falla(m, e, h):
        raise ValueError('fuente temporalmente ausente')
    p = tmp_path / 's.json'
    c = Coordinador(p, estado=apertura(), modelo=modelo(), version_a='A-DEMO', adaptador=falla, backend='pulp')
    assert c.registrar(pago())['corrida']['estado'] == 'bloqueada'

    def incremental(m, e, h):
        m['caja_inicial'] -= h['monto']
        return m
    c = Coordinador(p, adaptador=incremental, backend='pulp')
    assert c.registrar(pago('E2', 5))['corrida']['estado'] == 'Optimal'
    assert c.estado()['modelo']['caja_inicial'] == 85

def test_n5_balance_generico_conciliado_con_optimo():
    """Instancia n5 balance generico conciliado con optimo. Esperado: e[0]['activo'] == 180 and e[0]['neto'] == 80 and (e[1]['patrimonio'] == 180) and (e[1]['neto'] == 0)."""
    from planeamiento.estado_optimo import proyectar_optimo
    d = modelo()
    r = optimizar(d, backend='pulp')
    c = {'C': dict(tipo='ACTIVO', caja=True), 'P': dict(tipo='PATRIMONIO'), 'I': dict(tipo='INGRESO'), 'G': dict(tipo='GASTO')}
    a = {'C': 100, 'P': -100, 'I': 0, 'G': 0}
    m = [dict(id='V', periodo=0, fuente='fixture A', partidas=[dict(cuenta='C', debe=100, haber=0), dict(cuenta='I', debe=0, haber=100)]), dict(id='P', periodo=0, fuente='fixture A', partidas=[dict(cuenta='G', debe=20, haber=0), dict(cuenta='C', debe=0, haber=20)])]
    e = proyectar_optimo(r, catalogo=c, apertura=a, movimientos=m)
    assert e[0]['activo'] == 180 and e[0]['neto'] == 80 and (e[1]['patrimonio'] == 180) and (e[1]['neto'] == 0)
    with pytest.raises(ValueError, match='no concilia'):
        proyectar_optimo(r, catalogo=c, apertura=a, movimientos=m[:1])
    m[1]['partidas'][0]['debe'] = 19
    with pytest.raises(ValueError, match='descuadrado'):
        proyectar_optimo(r, catalogo=c, apertura=a, movimientos=m)

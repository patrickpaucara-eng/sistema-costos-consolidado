from decimal import Decimal
import pytest
from planeamiento import eventos
from planeamiento.especificacion import spec
from planeamiento.lineas import linea
from planeamiento.sintesis import sintetizar, control_ejecucion, autorizar_compromiso, LineaInvalida, validar

def fila(**c):
    d = dict(ticket='OT1', version_plan='V1', concepto='VENTA', centro='PLANTA', periodo='2027-01', recurso='R1', base_control='DEVENGADO', monetario='S', monto=100, fecha='2027-01-15', clase='INGRESO', estado='comprometido')
    return linea(**d | c)

def test_eventos_v3():
    """Instancia eventos v3. Esperado: eventos.TIPOS_EVENTO == tuple((e[0] for e in spec.EVENTOS)); eventos.TICKET_DE_EVENTO[eventos.PEDIDO] == 'COMPROMISO'."""
    assert eventos.TIPOS_EVENTO == tuple((e[0] for e in spec.EVENTOS))
    assert eventos.TICKET_DE_EVENTO[eventos.PEDIDO] == 'COMPROMISO'
    assert eventos.TICKET_DE_EVENTO['Se cobra o se paga'] == 'DOCUMENTO-ABIERTO'

def test_dos_relojes_sin_sumar_ni_cobrar_depreciacion():
    """Instancia dos relojes sin sumar ni cobrar depreciacion. Esperado: sintetizar(ls, 'Presupuesto operativo') == {('PLANTA', '2027-01'): Decimal(80)}; sintetizar(ls, 'Presupuesto de efectivo') == {('2027-03',): Decimal(100)}."""
    ls = [fila(), fila(base_control='CAJA', concepto='COBRO', clase='COBRANZA', periodo='2027-03', fecha='2027-03-15'), fila(concepto='DEP', clase='EGRESO-ORDINARIO', monetario='N', monto=20)]
    assert sintetizar(ls, 'Presupuesto operativo') == {('PLANTA', '2027-01'): Decimal(80)}
    assert sintetizar(ls, 'Presupuesto de efectivo') == {('2027-03',): Decimal(100)}

def test_compra_caja_y_consumo_publicado_a():
    """Instancia compra caja y consumo publicado a. Esperado: sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): Decimal(-90)}; sintetizar(ls, 'Presupuesto operativo') == {('PLANTA', '2027-01'): Decimal(-30)}."""
    ls = [fila(base_control='CAJA', concepto='COMPRA', clase='EGRESO-ORDINARIO', monto=90), fila(concepto='CONSUMO A', clase='EGRESO-ORDINARIO', monto=30)]
    assert sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): Decimal(-90)}
    assert sintetizar(ls, 'Presupuesto operativo') == {('PLANTA', '2027-01'): Decimal(-30)}

def test_solo_caja_apertura_y_deuda():
    """Instancia solo caja apertura y deuda. Esperado: sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): Decimal(15)}; sintetizar(ls, 'Presupuesto operativo') == {}."""
    ls = [fila(base_control='CAJA', concepto='COBRO', clase='COBRANZA', monto=40), fila(base_control='CAJA', concepto='DEUDA', clase='FINANCIAMIENTO', sentido='salida', monto=20), fila(base_control='CAJA', concepto='INT', clase='INTERES', monto=5)]
    assert sintetizar(ls, 'Presupuesto de efectivo') == {('2027-01',): Decimal(15)}
    assert sintetizar(ls, 'Presupuesto operativo') == {}

def test_versiones_no_se_suman():
    """Instancia versiones no se suman. Esperado: sintetizar(ls, 'Presupuesto operativo', version='V2') == {('PLANTA', '2027-01'): Decimal(120)}."""
    ls = [fila(), fila(version_plan='V2', monto=120)]
    with pytest.raises(LineaInvalida, match='versión'):
        sintetizar(ls, 'Presupuesto operativo')
    assert sintetizar(ls, 'Presupuesto operativo', version='V2') == {('PLANTA', '2027-01'): Decimal(120)}

def test_disponible_por_partida_y_reloj():
    """Instancia disponible por partida y reloj. Esperado: r[k]['disponible'] == 50 and r[k2]['disponible'] == 5; autorizar_compromiso(r[k], 50)."""
    ls = [fila(monto=20), fila(estado='ejecutado', monto=30), fila(estado='programado', monto=90), fila(base_control='CAJA', concepto='COBRO', monto=80), fila(periodo='2027-02', fecha='2027-02-01', monto=15)]
    k = ('VENTA', 'PLANTA', '2027-01')
    k2 = ('VENTA', 'PLANTA', '2027-02')
    r = control_ejecucion(ls, {k: 100, k2: 20}, base='DEVENGADO')
    assert r[k]['disponible'] == 50 and r[k2]['disponible'] == 5
    assert autorizar_compromiso(r[k], 50)
    with pytest.raises(LineaInvalida, match='insuficiente'):
        autorizar_compromiso(r[k], 51)

@pytest.mark.parametrize('c', [{'monto': float('nan')}, {'monto': True}, {'monto': -1}, {'fecha': '2027-02-30'}, {'clase': 'DEPRECIACION'}, {'base_control': 'CAJA', 'monetario': 'N'}, {'sentido': 'entrada'}, {'version_plan': ''}])
def test_rechaza(c):
    """Instancia rechaza. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    with pytest.raises(LineaInvalida):
        fila(**c)

def test_rechaza_doble_reloj():
    """Instancia rechaza doble reloj. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    with pytest.raises(LineaInvalida, match='mezcla'):
        validar(fila() | {'fecha_caja': '2027-02-01'})

def test_concepto_no_puede_cambiar_base_en_una_version():
    """Instancia concepto no puede cambiar base en una version. Esperado: Rechazo explícito de entrada inválida (pytest.raises).."""
    with pytest.raises(LineaInvalida, match='una sola base'):
        sintetizar([fila(), fila(base_control='CAJA')], 'Presupuesto operativo')

def test_pedido_aceptado_con_origen_de_a_y_multa():
    """Instancia pedido aceptado con origen de a y multa. Esperado: eventos.compromiso_desde_pedido(h) == dict(origen_a='A-47', cliente='C1', fecha_entrega='2027-02-03', monto=100, multa=0, estado='comprometido')."""
    h = dict(tipo=eventos.PEDIDO, ot='A-47', cliente='C1', fecha_entrega='2027-02-03', precio=100, multa=0)
    assert eventos.compromiso_desde_pedido(h) == dict(origen_a='A-47', cliente='C1', fecha_entrega='2027-02-03', monto=100, multa=0, estado='comprometido')
    h.pop('multa')
    with pytest.raises(ValueError, match='falta multa'):
        eventos.compromiso_desde_pedido(h)

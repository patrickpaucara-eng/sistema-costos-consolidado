"""S6-4: oráculo C39 sintético; el archivo de A lo reemplazará Claude."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from planeamiento.contrato_a import leer_a
from planeamiento.c39 import validar_bloque, huella, armar_modelo
from planeamiento.optimizador import optimizar

FIXTURE = Path(__file__).resolve().parents[1] / 'datos/c39/fixture_B.json'


def plan():
    """PLAN sintético explícito; C39 no contiene precio, cobranza ni caja."""
    return dict(periodos=['2026-03', '2026-04'], M=1, caja_inicial=100, caja_min=0,
                almacenes=['ALM_ENS'], ordenes={i: dict(precio_total=100, pago_operativo=20,
                    multa=0, cobranza=[(0, 1)], consumo_pendiente={'CMP_MOTOR_D1': 1})
                    for i in ('OT-A', 'OT-B')})


def bloque():
    return json.loads(FIXTURE.read_text(encoding='utf8'))


def test_c39_valida_y_construye_sin_recostear():
    """Horas libres 3/3; cada OT consume 2 horas y 1 componente; costo de A = 30."""
    a = leer_a(FIXTURE, plan=plan())
    d = a['modelo']
    assert a['fixture']
    assert d['capacidad'] == {'R1': [3, 3]}
    assert d['materiales']['CMP_MOTOR_D1']['inicial'] == 2
    assert all(o['costo_venta_a'] == 30 for o in d['ordenes'])
    assert all(o['actividades'] == {'ENSAMBLAR': {'R1': 2}} for o in d['ordenes'])
    assert d['tasas_a'] == bloque()['tasas']
    assert d['costos_unitarios_a'] == bloque()['costos_unitarios']
    assert leer_a(FIXTURE)['modelo'] is None


def test_c39_cbc_respeta_libre_h_y_stock():
    """Dos OT de 2 h no caben en 3 h libres de un mes; stock 2→1→0; UN 140."""
    d = leer_a(FIXTURE, plan=plan())['modelo']
    r = optimizar(d, backend='pulp')
    assert r['estado'] == 'Optimal'
    assert r['programacion'] == {'OT-A': 0, 'OT-B': 1}
    assert r['inventario'] == {'CMP_MOTOR_D1:0': 1, 'CMP_MOTOR_D1:1': 0}
    assert all(x == 0 for x in r['compras'].values())
    for t in range(2):
        horas = sum(2 for _, _, rec, p in r['asignacion'] if rec == 'R1' and p == t)
        assert horas <= d['capacidad']['R1'][t]
    assert r['utilidad'] == pytest.approx(140)


def test_c39_cbc_sin_stock_es_infactible():
    """Stock 1 y dos consumos obligatorios de 1: no se inventan compras."""
    b = bloque()
    b['stock'][0].update(cantidad=1, valor=10)
    b['huella'] = huella(b)
    assert optimizar(armar_modelo(b, plan()), backend='pulp')['estado'] == 'Infeasible'


@pytest.mark.parametrize('cambio', ['huella', 'libre', 'ciclo', 'tasa', 'numero', 'duplicado', 'sobrecompromiso'])
def test_c39_rechaza_contrato_invalido(cambio):
    """El error se detecta antes de invocar el solver, incluso con huella recalculada."""
    b = bloque()
    if cambio == 'huella':
        b['stock'][0]['cantidad'] = 3
    elif cambio == 'libre':
        b['capacidad'][0]['libre_h'] = 5
    elif cambio == 'ciclo':
        b['recetas'].append(dict(producto='CMP_MOTOR_D1', insumo='CARRO_D1', tipo='COMPONENTE', cantidad=1, merma=0, fuente='COMPONENTE'))
    elif cambio == 'tasa':
        b['tasas'][0]['base'] = 'ESTIMADA'
    elif cambio == 'numero':
        b['stock'][0]['cantidad'] = True
    elif cambio == 'duplicado':
        b['stock'].append(deepcopy(b['stock'][0]))
    elif cambio == 'sobrecompromiso':
        b['capacidad'][0].update(comprometida_h=6, libre_h=0)
    if cambio != 'huella':
        b['huella'] = huella(b)
    with pytest.raises(ValueError):
        validar_bloque(b)


def test_c39_sobrecompromiso_declarado_y_sin_inventar_datos():
    b = bloque()
    b['capacidad'][0].update(comprometida_h=6, libre_h=0)
    b['faltantes'].append('sobrecompromiso en ENSAMBLAR')
    b['huella'] = huella(b)
    assert validar_bloque(b)['capacidad'][0]['libre_h'] == 0
    p = plan()
    del p['ordenes']['OT-A']['precio_total']
    with pytest.raises(ValueError, match='precio'):
        armar_modelo(b, p)
    p = plan()
    p['periodos'].append('2026-05')
    with pytest.raises(ValueError, match='capacidad no publicada'):
        armar_modelo(b, p)


def test_c39_valor_tasa_publicada_sin_duplicar_costos():
    """2 h × tasa 10 = 20, como vista separada; costo publicado sigue en 30."""
    from planeamiento.c39 import valorizar_actividades
    d = leer_a(FIXTURE, plan=plan())['modelo']
    f = valorizar_actividades(d, [('OT-A', 'ENSAMBLAR', 'R1', 0)])
    assert f[0]['valor'] == 20
    assert d['ordenes'][0]['costo_venta_a'] == 30
    assert d['fixture_c39']

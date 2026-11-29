"""C3–C4: oráculos independientes, transcritos de los cuadros 15, 16 y 18."""
from math import ceil

import pytest

from planeamiento.marbell import calcular, estados_replica


PRESTAMOS_PDF = [38000, 228000, 80000, 0, 109000, 0, 0, 0, 0, 0, 0, 0]
CAJA_PDF = [18967, 20433, 23787, 18000, 21413, 18000, 18000, 18000, 186140, 444590, 704210, 768950]
ACTIVO_PDF = {
    'caja': 768950, 'cxc': 689400, 'incobrables': 206740,
    'mp': 140000, 'pt': 696997, 'equipo': 1785500, 'seguro': 140000,
}
PASIVO_PDF = {
    'deuda': 0, 'cxp': 398000, 'nomina': 460000, 'ir_interes': 536924,
    'dep_acum': 852000, 'capital': 1065000, 'superavit': 1115663,
}


def test_c3_identidad_utilidad_y_balance_en_sentido_inverso():
    """Reconstituye el PDF desde B; no alimenta al motor con el balance final."""
    libro = estados_replica(desembolsos_fijados=PRESTAMOS_PDF)
    assert 1166325 + 144718 - 52200 == 1258843
    assert libro['utilidad_neta'] + 144718 - 52200 == pytest.approx(1258843, abs=1)
    final = libro['estados'][-1]
    b = final['saldos']
    # M1: restituir CIF aplicado y sus efectos contables; M2: activo ficticio
    # del impreso, impuesto y utilidad. Los incobrables no se registran en B.
    reconstruido = dict(b)
    reconstruido['incobrables'] = 206740
    reconstruido['pt'] += 7378
    reconstruido['cxp'] += 81950
    reconstruido['ir_interes'] += 62022 - 22372
    reconstruido['superavit'] += 144718 - 52200
    esperado = ACTIVO_PDF | PASIVO_PDF
    assert set(reconstruido) == set(esperado)
    for partida, importe in esperado.items():
        assert reconstruido[partida] == pytest.approx(importe, abs=1), partida
    # El cuadro impreso suma las partidas ya redondeadas; el total publicado
    # difiere en un dólar de esas sumas. Conservar la cifra impresa.
    for lado in (ACTIVO_PDF, PASIVO_PDF):
        assert sum(lado.values()) == pytest.approx(4427588, abs=1)
        assert sum(reconstruido[k] for k in lado) == pytest.approx(4427588, abs=1)
    assert final['diferencia'] == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize('mes', range(12))
def test_c4_automatico_mes_a_mes(mes):
    """Contrasta la regla mínima con el cuadro 15 sin forzar su coincidencia."""
    auto = calcular()['caja']
    fila = auto[mes]
    anterior = auto[mes - 1]['saldo'] if mes else 0
    tasa = .08 / 12
    esperado = max(0, ceil((18000 - fila['previa'] + tasa * anterior) / (1000 * (1 - tasa)))) * 1000
    assert fila['prestamo'] == esperado
    assert fila['final'] >= 18000 - 1e-6
    if esperado:
        assert fila['final'] - 1000 * (1 - tasa) < 18000
        assert fila['amortizacion'] == 0
    else:
        assert fila['amortizacion'] == pytest.approx(min(anterior, max(0, fila['previa'] - tasa * anterior - 18000)))
    diferencia_prestamo = [0, -2000, -3000, 0, -3000, 0, 0, 0, 0, 0, 0, 0]
    diferencia_caja = [0, -1986, -4954, 0, -2980, 0, 0, 0, 124, 124, 124, 124]
    assert fila['prestamo'] - PRESTAMOS_PDF[mes] == diferencia_prestamo[mes]
    assert round(fila['final']) - CAJA_PDF[mes] == diferencia_caja[mes]

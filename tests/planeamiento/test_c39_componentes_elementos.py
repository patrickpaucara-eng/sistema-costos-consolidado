"""RA-S18-2: las cédulas de B toman MD/MOD/CIF de los componentes desde `componentes.ordenes` de A.

Oráculo: contrato REAL de la ensambladora 2025-03 calculado por A. La orden de FUNDICION publica
CMP_BLOQUE_ALU con md 7,981.14 · mod 755.14 · cif 5,406.18 (costo 14,142.46).
"""
import json

import pytest

from planeamiento.contrato_a import leer_a_contenido
from planeamiento.elementos_cedulas import proporciones_real


@pytest.fixture(scope='module')
def contenido():
    from reyna_local import resultados
    r = resultados.construir('casos/libros/ensambladora.xlsx', periodo='2025-03')
    return json.dumps(r, ensure_ascii=False).encode('utf-8')


def test_componentes_tienen_proporciones_real(contenido):
    lectura = leer_a_contenido(contenido)
    datos, faltan = proporciones_real(lectura, ['CMP_BLOQUE_ALU', 'CMP_MOTOR_D1', 'CARRO_D1'])
    assert not faltan
    bloque = datos['CMP_BLOQUE_ALU']['montos_real']
    assert bloque['md'] == pytest.approx(7981.14)
    assert bloque['mod'] == pytest.approx(755.14)
    assert bloque['cif'] == pytest.approx(5406.18)
    for producto in ('CMP_BLOQUE_ALU', 'CMP_MOTOR_D1', 'CARRO_D1'):
        assert sum(datos[producto]['proporciones'].values()) == pytest.approx(1.0)

"""OT-K: integración del proceso cerrado y conservación en los doce meses K6."""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path

import pytest
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import niveles, procesos, resultados

LIBRO = Path(__file__).resolve().parents[1] / 'casos/libros/ensambladora.xlsx'
PER = '2025-12'
EMP = 'ENS'


@pytest.fixture(scope='module')
def contexto():
    hechos = P.leer_conceptos(LIBRO, R.CONSUME)
    tablas = P.leer(LIBRO, ['OBJETO', 'TARIFA', 'PRODUCTO_PT'])
    return hechos, tablas


def test_proceso_contra_funcion_pura_y_bases(contexto):
    hechos, tablas = contexto
    obj = next(o for o in tablas['OBJETO'] if o['OBJ_TIPO'] == 'PROCESO'
               and o['OBJ_NUM'].endswith(PER))
    orden = obj['OBJ_NUM']
    unidades = obj['OBJ_CAN']
    tarifas = {r['TAR_REC']: r['TAR_VAL'] - r['TAR_GAS']
               for r in tablas['TARIFA'] if r['TAR_PER'] == PER and r['TAR_TIPO'] == 'VNR'}
    conjuntos = [dict(codigo=r['PPT_REC'], unidades=unidades * r['PPT_UPT'],
                      precio=tarifas[r['PPT_REC']]) for r in tablas['PRODUCTO_PT']
                 if r['PPT_PRO'] == obj['OBJ_PRO']]
    valores = {}
    for base in ('VNR', 'UNIDADES'):
        previo = resultados.previos(LIBRO, base)
        _, aristas, _ = R.correr(hechos, dict(PER=PER, EMP=EMP), previo)
        montos = defaultdict(D)
        for a in aristas:
            if a['nivel'] == 'OBJ' and a['destino'] == orden and a['elemento'] in R.PROD_BASE:
                montos[a['elemento']] += a['monto']
        puro = procesos.costear_objeto_proceso(
            obj, PER, {e: float(m) for e, m in montos.items()}, [],
            dict(iniciadas=unidades, terminadas=unidades),
            {e: dict(avance_final=0) for e in montos}, conjuntos=conjuntos, base=base)
        entradas = [x for x in previo['COMPONENTES']['ENTRADAS'].values() if x['orden'] == orden]
        valores[base] = {}
        for fila in puro['liquidacion']:
            entrada = next(x for x in entradas if x['recurso'] == fila['recurso'])
            assert float(entrada['valor']) == pytest.approx(fila['costo'], abs=0.01)
            cu = float(entrada['valor'] / entrada['cantidad'])
            assert cu == pytest.approx(fila['costo_unitario'], abs=0.01)
            valores[base][fila['recurso']] = cu
        assert sum(float(x['valor']) for x in entradas) == pytest.approx(float(sum(montos.values())), abs=0.01)
    assert valores['VNR']['CMP_BLOQUE_ALU'] > valores['UNIDADES']['CMP_BLOQUE_ALU']
    assert valores['VNR']['CMP_CULATA_ALU'] < valores['UNIDADES']['CMP_CULATA_ALU']


def test_doce_meses_conservan_y_construir(contexto):
    hechos, _ = contexto
    previo = resultados.previos(LIBRO)
    comp = previo['COMPONENTES']
    recursos = set(comp['RECURSOS'])
    periodos = sorted(comp['PRODUCTORES'])
    assert len(periodos) == 12
    acumulado = D(0)
    for per in periodos:
        final, aristas, _ = R.correr(hechos, dict(PER=per, EMP=EMP), previo)
        externo = sum(a['monto'] for a in aristas if a['org_tipo'] == 'REC' and a['origen'] not in recursos)
        consumido = sum(a['monto'] for a in aristas if a['org_tipo'] == 'REC' and a['origen'] in recursos)
        transferido = sum(a['monto'] for a in aristas if a['etapa'] == 'K1')
        ordenes = sum(sum(v.values()) for v in final.values())
        delta = transferido - consumido
        assert abs(externo - ordenes - delta) <= D('0.01'), per
        acumulado += delta
    resultado = resultados.construir(LIBRO)
    assert len([x for x in resultado['serie'] if x['tipo'] in ('ACTUAL', 'HISTORICO')]) == 12
    assert all(x['ok'] for x in resultado['control'])
    assert float(acumulado) == pytest.approx(sum(x['importe'] for x in resultado['componentes']['existencias']), abs=0.01)


def test_wip_no_se_convierte_en_avance_inventado(contexto):
    _, tablas = contexto
    obj = next(o for o in tablas['OBJETO'] if o['OBJ_TIPO'] == 'PROCESO')
    tablas = dict(tablas, INV_PROCESO=[dict(IPR_OBJ=obj['OBJ_NUM'], IPR_VAL=100)], AJUSTE_VNR=[])
    with pytest.raises(R.Rechazo, match='cantidades y avances'):
        niveles._configurar_procesos(tablas, {'2025-01': {obj['OBJ_NUM']: {'CMP_BLOQUE_ALU': D(30)}}}, 'VNR', EMP)

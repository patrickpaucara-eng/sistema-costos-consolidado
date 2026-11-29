"""S6 cierre: controles de seguridad operativa, vigencias y contratos.
Los snapshots explícitos prueban las vistas y K4, nunca sustituyen un oráculo CBC.
"""
from copy import deepcopy
from datetime import datetime
import json

import pytest
from openpyxl import load_workbook

from planeamiento.c39 import armar_modelo, huella
from planeamiento.confirmacion import aplicar_comunicado, aprobacion_automatica, diferencias
from planeamiento.plan_operativo import escribir, leer
from planeamiento.politicas_vigencia import parametros_arranque, preparar_modelo
from planeamiento.vistas import vista_gerente, vista_operario
from test_c39_consume import bloque, plan
from test_s6_k4_vistas import escenario, iniciar


def test_horizonte_editado_en_plan_exige_series_reconciliadas(tmp_path):
    """PLAN: 48h / 8h = seis turnos; 24h cercanas = tres turnos y un día."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    d = dict(T=6, M=1, caja_inicial=100, caja_min=[0] * 6,
             capacidad={'R': [1] * 6}, ordenes=[], parametros_vigencia=h,
             fecha_corte='2026-03-01', inicio_horizonte='2026-03-01T00:00',
             fin_horizonte='2026-03-03T00:00')
    ruta = tmp_path / 'PLAN.xlsx'
    escribir(ruta, d, version_a='FIXTURE', fuente='S6')
    inicial, _, _ = leer(ruta)
    assert [p['nivel'] for p in preparar_modelo(inicial)['calendario_horizonte']] == ['TURNO'] * 6
    w = load_workbook(ruta)
    hoja = w['PARAMETROS_VIGENCIA']
    for fila in hoja.iter_rows(min_row=2):
        if fila[0].value == 'horizonte':
            fila[2].value = '2026-02-28'
            nueva = json.loads(fila[3].value) | {'horas_cercano': 24}
    hoja.append(['horizonte', '2026-03-01', None, json.dumps(nueva), '{}'])
    w.save(ruta)
    w.close()
    with pytest.raises(ValueError, match='horizonte vigente no coincide'):
        leer(ruta)
    w = load_workbook(ruta)
    for fila in w['CONFIG'].iter_rows(min_row=2):
        if fila[0].value == 'T':
            fila[1].value = '4'
        elif fila[0].value == 'caja_min':
            fila[1].value = '[0,0,0,0]'
    w['RECURSOS']['B2'] = '[1,1,1,1]'
    w.save(ruta)
    w.close()
    nuevo, _, _ = leer(ruta)
    niveles = [p['nivel'] for p in preparar_modelo(nuevo)['calendario_horizonte']]
    assert niveles == ['TURNO', 'TURNO', 'TURNO', 'DIA']
    assert preparar_modelo(nuevo)['capacidad']['R'] == [1] * 4
    assert nuevo['parametros_vigencia']['horizonte'][0]['valor']['horas_cercano'] == 48


def test_horizonte_rechaza_un_solo_limite():
    """No se ignora una fecha de horizonte sin su contraparte."""
    h = parametros_arranque('2026-01-01', horas_turno=8)
    with pytest.raises(ValueError, match='inicio y fin'):
        preparar_modelo(dict(T=1, parametros_vigencia=h, fecha_corte='2026-01-01',
                             inicio_horizonte='2026-01-01T00:00'))


def test_c39_ausencia_de_capacidad_no_se_convierte_en_cero():
    """R2 publicado solo en marzo no autoriza inventar su capacidad de abril."""
    b = bloque()
    r2 = deepcopy(b['capacidad'][0])
    r2['recurso'] = 'R2'
    b['capacidad'].append(r2)
    b['huella'] = huella(b)
    with pytest.raises(ValueError, match='R2/2026-04'):
        armar_modelo(b, plan())
    abril = r2 | dict(periodo='2026-04', practica_h=3, comprometida_h=3, libre_h=0)
    b['capacidad'].append(abril)
    b['huella'] = huella(b)
    assert armar_modelo(b, plan())['capacidad']['R2'][-1] == 0


def test_k4_auto_sin_autorizacion_jamas_activa():
    """Aun con cero cambios, la autonomía requiere autorización identificada."""
    v = {'id': 'V0'}
    for modo in ('AUTO', 'AUTO_SI_CAMBIOS_MENORES_A'):
        assert not aprobacion_automatica(dict(modo=modo, n=2), {'cambios': []}, v)
        assert not aprobacion_automatica(dict(modo=modo, n=2, autorizado_por='  '), {'cambios': []}, v)
        assert aprobacion_automatica(dict(modo=modo, n=2, autorizado_por='DUEÑO'), {'cambios': []}, v)


def test_k4_solo_penaliza_posiciones_realmente_comunicadas():
    """Una tarea no aprobada no hereda el comunicado de una propuesta antigua."""
    d, _, _ = escenario('clausura')
    vigente = dict(programacion={'A': 2}, programacion_fina=[dict(id='A:ACT', recurso='R1', inicio=4)])
    previo = deepcopy(d)
    nuevo = aplicar_comunicado(d, vigente)
    ordenes = {o['id']: o for o in nuevo['ordenes']}
    tareas = {t['id']: t for t in nuevo['cercano']['tareas']}
    assert ordenes['A']['comunicado'] == 2
    assert tareas['A:ACT']['comunicado'] == ['R1', 4]
    assert 'comunicado' not in ordenes['B']
    assert 'comunicado' not in tareas['B:ACT']
    assert d == previo


def _snapshot():
    """Versión aprobada: una tarea de dos turnos, caja 9 < mínimo 10."""
    tarea = dict(id='A:ACT', ot='A', actividad='SOLDAR', duracion=2,
                 instruccion='Suelda 3 chasis de la orden A')
    v = dict(id='V0', estado='vigente', aprobador='G', corrida='C0', revision=0,
             programacion={'A': 0}, asignacion=[['A', 'SOLDAR', 'R1', 0]],
             programacion_fina=[dict(id='A:ACT', recurso='R1', inicio=0)],
             tareas=[tarea], flujos=[dict(periodo=0, caja_final=9)])
    m = dict(caja_min=10, ordenes=[dict(id='A', entrega=0)],
             calendario_horizonte=[dict(desde='2026-11-29T00:00', hasta='2026-11-30T00:00')],
             cercano=dict(capacidad={'R1': [1, 1]}, tareas=[tarea]))
    return dict(vigente=v, borrador=None, modelo=deepcopy(m), revision=0,
                corridas=[dict(id='C0', estado='Optimal', modelo_resuelto=m)], hechos_pendientes={})


def test_operario_no_inicia_si_parada_impide_terminar():
    """R1 está disponible en el primer turno, pero no en el segundo: retener."""
    s = _snapshot()
    assert len(vista_operario(s, 'R1', 0)['instrucciones']) == 1
    s['modelo']['cercano']['capacidad']['R1'][1] = 0
    v = vista_operario(s, 'R1', 0)
    assert v['version'] == 'V0'
    assert v['instrucciones'] == []
    assert 'no disponible' in v['tareas_retenidas'][0]['motivo']


def test_hecho_pendiente_visibiliza_riesgo_y_retiene_instrucciones():
    """Un hecho sin conciliar no elimina la versión vigente ni autoriza su ejecución."""
    s = _snapshot()
    s['hechos_pendientes']['E1'] = dict(estado='pendiente')
    previo = deepcopy(s)
    g = vista_gerente(s)
    assert g['version_vigente'] == 'V0'
    assert g['hechos_por_conciliar'] == 1
    assert g['proyeccion_desactualizada']
    assert 'conciliar' in g['motivo_bloqueo']
    op = vista_operario(s, 'R1', 0)
    assert op['version'] == 'V0'
    assert op['instrucciones'] == []
    assert 'conciliar' in op['tareas_retenidas'][0]['motivo']
    assert s == previo
    s['hechos_pendientes']['E1']['estado'] = 'conciliado'
    assert len(vista_operario(s, 'R1', 0)['instrucciones']) == 1


@pytest.mark.parametrize('caso,antes,despues', [
    ('camion', {'A': ('R1', 0), 'B': ('R3', 0)}, {'A': ('R1', 2), 'B': ('R3', 0)}),
    ('clausura', {'A': ('R1', 0), 'B': ('R2', 2), 'C': ('R3', 8)},
     {'A': ('R1', 4), 'B': ('R2', 4), 'C': ('R3', 8)}),
    ('cancelacion', {'GRANDE': ('R1', 0), 'B': ('R1', 2), 'C': ('R3', 4)},
     {'B': ('R1', 2), 'C': ('R3', 4)}),
    ('falla', {'A': ('R2', 0), 'B': ('R3', 2)}, {'A': ('R1', 0), 'B': ('R3', 2)}),
])
def test_vistas_c10_snapshots_manual_no_emitir_borrador(caso, antes, despues):
    """Cuatro pares de posiciones manuales; comprueba JSON K4, no el MILP."""
    d, hecho, cambios = escenario(caso)
    def version(pos, ident, estado):
        return dict(id=ident, estado=estado, revision=int(ident[-1]), corrida=ident,
                    aprobador='G' if estado == 'vigente' else None,
                    programacion={i: t // 2 for i, (_, t) in pos.items()},
                    asignacion=[(i, 'ACT', r, t // 2) for i, (r, t) in pos.items()],
                    programacion_fina=[dict(id=i + ':ACT', recurso=r, inicio=t) for i, (r, t) in pos.items()],
                    tareas=[t for t in d['cercano']['tareas'] if t['ot'] in pos], flujos=[])
    v = version(antes, 'V0', 'vigente')
    b = version(despues, 'V1', 'borrador')
    b.update(motivo=hecho, cambios=diferencias(v, b))
    s = dict(vigente=v, borrador=b, revision=1, corridas=[dict(id=i, estado='Optimal', modelo_resuelto=d) for i in ('V0', 'V1')])
    assert len(vista_gerente(s)['propuesta']['cambios']) == cambios
    for ot, (recurso, turno) in antes.items():
        op = vista_operario(s, recurso, turno)
        assert op['version'] == 'V0'
        if antes[ot] != despues.get(ot):
            assert ot + ':ACT' in {t['tarea'] for t in op['tareas_retenidas']}
    b.update(estado='vigente', aprobador='G')
    s.update(vigente=b, borrador=None)
    assert vista_gerente(s)['propuesta'] is None
    for ot, (recurso, turno) in despues.items():
        op = vista_operario(s, recurso, turno)
        assert ot + ':ACT' in {t['tarea'] for t in op['instrucciones']}
        assert op['version'] == 'V1'
        assert json.loads(json.dumps(op, ensure_ascii=False)) == op


def test_k4_cbc_auto_total_y_umbral_igual_a_dos(tmp_path):
    """Con dos cambios, AUTO activa y AUTO_SI... n=2 queda pendiente."""
    auto = tmp_path / 'auto'
    umbral = tmp_path / 'umbral'
    auto.mkdir()
    umbral.mkdir()
    c, hecho, _, _ = iniciar(auto, 'clausura', 'AUTO')
    assert c.registrar(hecho)['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['vigente']['id'] == 'V-1'
    assert s['vigente']['aprobador'] == 'DUEÑO'
    assert datetime.fromisoformat(s['vigente']['aprobado_en']).tzinfo is not None
    assert s['borrador'] is None
    c, hecho, _, _ = iniciar(umbral, 'clausura', 'AUTO_SI_CAMBIOS_MENORES_A')
    assert c.registrar(hecho)['corrida']['estado'] == 'Optimal'
    s = c.estado()
    assert s['vigente']['id'] == 'V-0'
    assert len(s['borrador']['cambios']) == 2

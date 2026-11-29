"""S9: contraejemplos y pruebas adversariales. No cambia oráculos S8.
Los casos que resuelven modelos conservan el backend oficial PuLP.
"""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from planeamiento.api_servidor import atender
from planeamiento.c39 import armar_modelo, huella, validar_bloque
from planeamiento.confirmacion import revision_economica
from planeamiento.coordinador import Coordinador
from planeamiento.diagnostico import diagnosticar_infactibilidad
from planeamiento.finanzas import CajaInfactible
from planeamiento.optimizador import optimizar
from planeamiento.puente import preparar_publicacion, adaptar_publicacion, paquete_publicacion
from planeamiento.simulacion import simular, simular_riesgo, percentil
from planeamiento.vistas import vista_gerente
from test_c39_consume import bloque, plan
from test_s7_integracion import _modelo_reserva, _hecho, _plan_c39
from test_s8 import _real
from planeamiento.caso_ensambladora import plan_cercano_ensayo


@pytest.mark.parametrize('permisos', ['no-decidir', {'decidir': False}, None])
def test_no_autorizar_por_subcadena_o_clave(permisos):
    """Permisos mal formados no pueden invocar operaciones privilegiadas."""
    assert atender(None, 'aprobar', {'id':'V-0','revision':0}, actor='G', permisos=permisos)['codigo'] == 403


@pytest.mark.parametrize('accion, datos, permisos, recursos, codigo', [
    ([], {}, {'leer'}, [], 404),
    ('operario', {'recurso':'R1','turno':0}, {'operar'}, 'R10', 403),
    ('operario', {'recurso':'R1','turno':True}, {'operar'}, ['R1'], 422),
    ('evento', {'hecho':{'publicacion_c39':{}}}, {'registrar'}, [], 422),
    ('evento', {'hecho':None}, {'registrar'}, [], 422),
    ('ajustar', {'id':'V','revision':0,'fijaciones':[]}, {'decidir'}, [], 422),
])
def test_api_malformada_no_invoca_proveedor(accion, datos, permisos, recursos, codigo):
    """La validación ocurre antes de acceder a una publicación del anfitrión."""
    def no_invocar(*args):
        pytest.fail('no debe acceder a proveedor ni estado')
    r = atender(None, accion, datos, actor='G', permisos=permisos,
                recursos=recursos, proveedor=no_invocar)
    assert r['codigo'] == codigo


@pytest.mark.parametrize('status', ['Factible no óptima', 'Not Solved', 'Undefined'])
def test_reintento_de_solver_no_certificado(tmp_path, monkeypatch, status):
    """Se conserva la corrida y se permite nuevo intento sin duplicar un hecho."""
    def limite(*args, **kwargs):
        return {'estado': status}
    monkeypatch.setattr('planeamiento.coordinador.optimizar', limite)
    c = Coordinador(tmp_path/'s.json', modelo={'T':1}, version_a='A')
    assert c.planificar_inicial()['estado'] == status
    assert c.reintentar()['estado'] == status
    s = c.estado()
    assert s['revision'] == 0 and s['borrador'] is None and s['vigente'] is None
    assert len(s['corridas'][0]['intentos']) == 1
    assert c.verificar_replay()


def test_gerente_advierte_vigente_rechazado_desactualizado():
    """Un óptimo de otra revisión no convierte la versión anterior en actual."""
    v = dict(id='V-0', revision=0, corrida='C-0', version_a='A')
    s = dict(vigente=v, revision=1, corridas=[dict(id='C-0', estado='Optimal'),
                                             dict(id='C-1', estado='Optimal')])
    r = vista_gerente(s)
    assert r['proyeccion_desactualizada'] and r['revision_actual'] == 1
    assert 'anterior' in r['motivo_bloqueo']


@pytest.mark.parametrize('clave, nuevo', [('ir_pago', {0: 2}), ('gasto_devengado', 5), ('igv_plazo_dias', 30)])
def test_k4_cambio_economico_no_se_automatiza(clave, nuevo):
    """Una política económica distinta requiere decisión aunque no cambie la secuencia."""
    d = dict(ordenes=[])
    r = dict(compras={}, prestamos={})
    previa = dict(modelo_resuelto=d, resultado=r)
    assert not revision_economica(d, r, previa)
    assert revision_economica(d | {clave:nuevo}, r, previa)
    assert revision_economica(d, r | {'flujos':[{'caja_final':7}]}, previa)


def test_c39_horas_ausentes_no_son_cero():
    """El contrato sigue legible, pero una OT con EST ausente no es programable."""
    b = bloque()
    b['ordenes_abiertas'][0]['pendiente_h'] = {}
    b['faltantes'].append('OT-A/ENSAMBLAR: falta EST de horas pendientes')
    b['huella'] = huella(b)
    assert validar_bloque(b)['faltantes']
    with pytest.raises(ValueError, match='horas pendientes no certificadas'):
        armar_modelo(b, plan())


def test_ensayo_nuevo_no_puede_omitir_insumo_nominal():
    """El ensayo de un motor nuevo no puede consumir cero kits sin antecedente."""
    b = _real()
    p = plan_cercano_ensayo(b)
    p['ordenes']['ENSAYO-D1']['consumo_pendiente']['KIT_MEC'] = 0
    with pytest.raises(ValueError, match='inferior a receta nominal'):
        armar_modelo(b,p)


def test_compartir_stock_sin_duplicar_ni_incluir_propuestas():
    """Dos OT obligatorias requieren 2 motores, solo hay uno; propuesta no aumenta mínimo."""
    b = bloque()
    b['stock'][0].update(cantidad=1, valor=10)
    b['huella'] = huella(b)
    d = armar_modelo(b, plan())
    o = deepcopy(d['ordenes'][0])
    o.update(id='OPCIONAL', comprometida=False, cantidad=10)
    d['ordenes'].append(o)
    r = diagnosticar_infactibilidad(d)
    fila = r['cotas_violadas'][0]
    assert fila['material'] == 'CMP_MOTOR_D1'
    assert fila['requerido'] == 2 and fila['maximo'] == 1 and fila['deficit'] == 1
    assert fila['ordenes'] == ['OT-A','OT-B'] and not r['completo']


def test_diagnostico_cbc_sin_stock():
    """Solver oficial no inventa producción de componente ni relaja la obligación."""
    b = bloque()
    b['stock'][0].update(cantidad=1, valor=10)
    b['huella'] = huella(b)
    r = optimizar(armar_modelo(b,plan()),backend='pulp')
    assert r['estado'] == 'Infeasible'
    assert r['diagnostico']['cotas_violadas'][0]['deficit'] == 1
    assert 'programacion' not in r


def test_calendario_no_programa_pasado():
    from planeamiento.calendario import validar_corte_operativo
    d = {'periodos_c39':['2026-03'], 'cercano':{'fechas_slots':['2026-03-01T08:00']}}
    with pytest.raises(ValueError, match='Slot operativo anterior'):
        validar_corte_operativo(d,'2026-03-02')
    validar_corte_operativo(d,'2026-03-01')


def test_cadena_a_plan_detecta_stale_con_misma_huella_a():
    """Cambiar solo PLAN no cambia C39; la preimagen completa sí debe cambiar."""
    raw = json.dumps(bloque()).encode()
    p = _plan_c39()
    viejo = preparar_publicacion(raw,p,modo_prueba=True)
    nuevo_plan = p | {'caja_inicial':200}
    prev = viejo['fuente_c39']['huella_publicacion']
    paquete = paquete_publicacion(raw,nuevo_plan,viejo['c39_huella'],anterior_publicacion=prev)
    h = _hecho('A') | {'publicacion_c39':paquete}
    nuevo = adaptar_publicacion(viejo,{},h)
    assert nuevo['c39_huella'] == viejo['c39_huella']
    assert nuevo['fuente_c39']['huella_publicacion'] != prev
    with pytest.raises(ValueError, match='A\\+PLAN desfasada'):
        adaptar_publicacion(nuevo,{},h)


def _eval(v):
    return dict(cajas=[v['a']-2*v['b']], utilidad_neta=v['a']-v['b'])


def test_simulacion_semilla_no_depende_orden_json():
    a,b = (0,1,2),(10,12,20)
    assert simular(_eval,{'a':a,'b':b},30,42,0) == simular(_eval,{'b':b,'a':a},30,42,0)


@pytest.mark.parametrize('funcion',[simular,simular_riesgo])
def test_simulacion_no_acepta_nan_colchon(funcion):
    with pytest.raises(ValueError, match='parámetros'):
        funcion(_eval,{'a':(1,1,1),'b':(1,1,1)},3,42,float('nan'))


def test_riesgo_no_oculta_dato_invalido_en_infactibilidad():
    def ev(_):
        raise CajaInfactible('ensayo',periodo=0,previa=float('nan'))
    with pytest.raises(ValueError, match='caja previa infactible'):
        simular_riesgo(ev,{},3,42,0)


def test_riesgo_todos_inviables_no_inventa_cuantiles():
    def ev(_):
        raise CajaInfactible('ensayo',periodo=0,previa=-1)
    r=simular_riesgo(ev,{},3,42,0)
    assert r['infactibles']==3 and r['probabilidad_infactibilidad']==1
    assert r['utilidad_condicional'] is None and r['caja_condicional']==[]
    assert r['probabilidad_previa_observada']==1


@pytest.mark.parametrize('p',[-0.1,1.1,float('nan')])
def test_percentil_invalido(p):
    with pytest.raises(ValueError,match='percentil'):
        percentil([1,2],p)


def test_replay_s8_sin_preimagen_completa_no_rompe_historico():
    """El primer replay de hechos S8 no obliga retroactivamente una huella S9."""
    raw=json.dumps(bloque()).encode()
    d=preparar_publicacion(raw,_plan_c39(),modo_prueba=True)
    d['fuente_c39'].pop('huella_publicacion')
    d['fuente_c39'].pop('cadena_publicacion')
    for i in (1,2):
        p=_plan_c39() | {'caja_inicial':100+i}
        h=_hecho(str(i)) | {'publicacion_c39':paquete_publicacion(raw,p,d['c39_huella'])}
        d=adaptar_publicacion(d,{},h)
        assert d['fuente_c39']['cadena_publicacion'] is False
    prev=d['fuente_c39']['huella_publicacion']
    h=_hecho('3') | {'publicacion_c39':paquete_publicacion(raw,p,d['c39_huella'],anterior_publicacion=prev)}
    d=adaptar_publicacion(d,{},h)
    assert d['fuente_c39']['cadena_publicacion'] is True


def test_cadena_real_nueva_exige_preimagen_a_plan(monkeypatch):
    """Adaptador real no admite la preimagen incompleta; fixture de contrato aislado."""
    raw=json.dumps(bloque()).encode()
    d=preparar_publicacion(raw,_plan_c39(),modo_prueba=True)
    d['fuente_c39']['modo_prueba']=False
    h=_hecho('X') | {'publicacion_c39':paquete_publicacion(raw,_plan_c39(),d['c39_huella'])}
    def no_leer(*args, **kwargs):
        pytest.fail('no leer publicación sin preimagen')
    monkeypatch.setattr('planeamiento.puente.preparar_publicacion',no_leer)
    with pytest.raises(ValueError,match='sin preimagen completa'):
        adaptar_publicacion(d,{},h)


def test_excel_informa_hechos_pendientes_aunque_revision_igual():
    from planeamiento.plan_operativo import _condicion_exportacion
    s=dict(revision=0, hechos_pendientes={'E':{'estado':'pendiente'}})
    texto=_condicion_exportacion(s,{'revision':0},{})
    assert 'pendientes de conciliación' in texto and 'no actualizada' in texto


def test_orden_obligatoria_no_admite_cadena_booleana():
    from planeamiento.validacion_datos import validar_datos
    d=_modelo_reserva()
    d['ordenes'][0]['comprometida']='false'
    with pytest.raises(ValueError,match='booleano'):
        validar_datos(d)


def test_ensambladora_carro_sin_componentes_no_inventa_transferencias_cbc():
    """Carro tiene receta propia, pero requiere componentes con stock cero.
    La propuesta no compromete recursos ni se convierte en una compra inventada.
    """
    from planeamiento.caso_ensambladora import plan_ensayo
    b=_real()
    p=plan_ensayo(b)
    p['propuestas_ensayo']=[dict(ot='CARRO', producto='CARRO_D1',cantidad=1,
        fecha_plan=dict(fecha='2025-03-31',fuente='ensayo',vigente_desde='2025-03-01'))]
    p['ordenes']={'CARRO':dict(precio_total=50000,pago_operativo=1000,multa=0,
        cobranza_dias=[[0,1]],consumo_pendiente={'CMP_CARROCERIA_C':1,'CMP_ELECTRICO_C':1,
        'CMP_MOTOR_D1':1,'KIT_INTERIOR':1})}
    d=armar_modelo(b,p)
    assert d['materiales']['CMP_MOTOR_D1']['inicial']==0
    assert len(d['ordenes'])==1 and not d['ordenes'][0]['comprometida']
    r=optimizar(d,backend='pulp')
    assert r['estado']=='Optimal' and r['programacion']=={}
    assert all(x==0 for x in r['compras'].values())
    assert r['caja']==[5000]


def test_eventos_sucesivos_publicacion_obsoleta_y_rectificacion_cbc(tmp_path):
    """Mismo C39, PLAN cambia dos veces: la preimagen vieja no puede activar K4."""
    from planeamiento.puente import PuenteB
    raw=json.dumps(bloque()).encode()
    p=_plan_c39()
    api=PuenteB(tmp_path/'estado.json')
    apertura=api.cargar(raw,p,modo_prueba=True)
    assert api.inicial()['estado']=='Optimal'
    api.decidir('aprobar','V-0',0,actor='G')
    a=paquete_publicacion(raw,p|{'caja_inicial':120},apertura['version_a'],
                         anterior_publicacion=apertura['huella_publicacion'])
    assert api.evento(_hecho('E1'),publicacion=a)['corrida']['estado']=='Optimal'
    api.decidir('aprobar','V-1',1,actor='G')
    g=api.gerente()
    b=paquete_publicacion(raw,p|{'caja_inicial':130},apertura['version_a'],
                         anterior_publicacion=apertura['huella_publicacion'])
    assert api.evento(_hecho('E2'),publicacion=b)['corrida']['estado']=='bloqueada'
    assert api.gerente()['proyeccion_desactualizada']
    assert not api.operario('R1',0)['instrucciones']
    bueno=paquete_publicacion(raw,p|{'caja_inicial':130},apertura['version_a'],
                         anterior_publicacion=g['huella_publicacion_actual'])
    r=api.rectificar('E2',_hecho('E2R'),publicacion=bueno,actor='G',motivo='corregir preimagen')
    assert r['estado']=='Optimal'
    s=Coordinador(api.ruta).estado()
    assert s['orden_hechos']==['E1','E2R'] and 'E2' in s['registro_hechos']
    assert s['vigente']['id']=='V-1' and s['borrador']['id']=='V-3'
    assert Coordinador(api.ruta).verificar_replay()


def test_riesgo_denominadores_de_cuantiles_parciales():
    datos=iter([dict(cajas=[1],utilidad_neta=1,saldo_deuda=[10],cajas_pre_financiar=[0]),
                dict(cajas=[2],utilidad_neta=2)])
    r=simular_riesgo(lambda _:next(datos),{},2,42,0)
    assert r['factibles']==2
    assert r['cobertura_deuda_condicional']==0.5
    assert r['cobertura_caja_previa_condicional']==0.5
    assert r['deuda_condicional']==[dict(p05=10,p50=10,p95=10)]

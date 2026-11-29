"""S10: oráculos físicos independientes, sin asumir costos ni salidas de A."""
from copy import deepcopy
from datetime import datetime, timedelta
from itertools import product
import pytest
from planeamiento.red_productiva import planificar_red, auditar_red, preparar_reprogramacion, validar_red, diagnosticar_red


def escenario():
    """Ensayo: un lote conjunto da bloque+culata; ambos alimentan un motor."""
    fecha = datetime(2026,3,31,22)
    slots = [dict(desde=(fecha+timedelta(hours=i)).isoformat(),hasta=(fecha+timedelta(hours=i+1)).isoformat()) for i in range(5)]
    periodos = [dict(nivel='DIA',desde=slots[0]['desde'],hasta=slots[1]['hasta']),dict(nivel='SEMANA',desde=slots[2]['desde'],hasta=slots[-1]['hasta'])]
    stock = dict(AL=2,BLOQUE=0,CULATA=0,MOTOR=0,CARRO=0)
    lotes = [lote('F','R1',2,{'AL':2},{'BLOQUE':1,'CULATA':1},20,30),
             lote('M','R2',1,{'BLOQUE':1,'CULATA':1},{'MOTOR':1},10,15),
             lote('C','R3',1,{'MOTOR':1},{'CARRO':1},5,7)]
    entregas = {k:[0]*6 for k in stock}
    entregas['CARRO'][-1]=1
    return dict(fuente='[SUPUESTO: ensayo S10]',slots=slots,periodos=periodos,
                capacidad={r:[1]*5 for r in ('R1','R2','R3')},stock=stock,
                llegadas={k:[0]*6 for k in stock},entregas=entregas,caja_inicial=20,
                caja_min=[0]*6,cobros=[0,0,15,0,0,100],pagos=[0]*6,lotes=lotes)


def lote(i,r,d,ins,sal,pago,costo):
    """Cada costo es incremental de ese lote, no un costo total de padre."""
    return dict(id=i,fuente='[SUPUESTO: lote]',duracion=d,recursos=[r],insumos=ins,
                salidas=sal,pago=pago,costo_incremental=costo,obligatorio=False)


def test_oraculo_multinivel_coproductos():
    """Enumeración directa de precedencias F+2<=M, M+1<=C, C+1<=5."""
    d=escenario()
    factibles=[(f,m,c) for f,m,c in product(range(4),range(5),range(5))
               if f+2<=m and m+1<=c and c+1<=5 and m>=2]
    mejor=min(factibles,key=lambda p:p[0]+2+p[1]+1+p[2]+1)
    assert mejor==(0,2,3)
    r=planificar_red(d,backend='pulp')
    assert r['estado']=='Optimal'
    assert {p['id']:p['inicio'] for p in r['programacion']}==dict(zip(('F','M','C'),mejor))
    assert r['costo_incremental']==52
    assert r['saldos'][-1]['caja']==100
    assert r['saldos'][-1]['stock']==dict.fromkeys(d['stock'],0)
    assert not r['operativo']
    assert sum(p['horas'].get('R1',0) for p in r['periodos'])==2
    assert r['periodos'][0]['cierre_frontera']==r['periodos'][1]['apertura_frontera']


def test_fundicion_cruza_periodos_sin_duplicar():
    """Una parada fuerza F en 1..3; sus dos horas se imputan una por período."""
    d=escenario()
    d['capacidad']['R1'][0]=0
    r=planificar_red(d,backend='pulp')
    assert r['estado']=='Optimal'
    assert [p['horas']['R1'] for p in r['periodos']]==[1,1]
    assert [p['inicio'] for p in r['programacion']]==[1,3,4]
    assert r['saldos'][-1]['caja']==100


@pytest.mark.parametrize('causa',['aluminio','cobro','plazo','doble_consumo'])
def test_no_inventar_stock_o_caja(causa):
    d=escenario()
    if causa=='aluminio':
        d['stock']['AL']=1
    elif causa=='cobro':
        d['cobros'][2]=0
    elif causa=='plazo':
        d['entregas']['CARRO']=[0,0,0,1,0,0]
    else:
        d['entregas']['BLOQUE'][-1]=1
    r=planificar_red(d,backend='pulp')
    assert r['estado']=='Infeasible'
    assert r['programacion']==[] and not r['operativo']


def test_auditoria_rechaza_consumo_antes_de_salida():
    d=escenario()
    with pytest.raises(ValueError,match='Saldo'):
        auditar_red(d,[dict(id='F',recurso='R1',inicio=1),dict(id='M',recurso='R2',inicio=1),dict(id='C',recurso='R3',inicio=4)])


@pytest.mark.parametrize('campo,valor',[('salidas',{}),('pago',None),('costo_incremental',float('nan')),('fuente','')])
def test_rechaza_lote_sin_evidencia(campo,valor):
    d=escenario()
    d['lotes'][0][campo]=valor
    with pytest.raises(ValueError):
        validar_red(d)


def test_reprograma_sin_mover_iniciadas():
    d=escenario()
    a=planificar_red(d,backend='pulp')
    nuevo=deepcopy(d)
    nuevo['capacidad']['R2'][2]=0
    nuevo['lotes'][0]['obligatorio']=True
    p=preparar_reprogramacion(d,a['programacion'],nuevo,iniciadas=['F'])
    r=planificar_red(p['modelo'],backend='pulp')
    assert r['estado']=='Optimal'
    assert r['cambios']==2
    assert {v['id']:v['inicio'] for v in r['programacion']}=={'F':0,'M':3,'C':4}


def test_no_retirar_lote_iniciado():
    d=escenario()
    programa=[dict(id=i,recurso=r,inicio=s) for i,r,s in [('F','R1',0),('M','R2',2),('C','R3',3)]]
    nuevo=deepcopy(d)
    nuevo['lotes'].pop(0)
    with pytest.raises(ValueError,match='retirar'):
        preparar_reprogramacion(d,programa,nuevo,iniciadas=['F'])


def test_diagnostico_red_identifica_grupo():
    d=escenario()
    d['stock']['AL']=0
    r=diagnosticar_red(d,backend='pulp')
    assert r['estado']=='Infeasible'
    assert r['irreducible']
    assert 'disponibilidad' in r['grupos']


def test_cancela_solo_con_motivo_explicito():
    d=escenario()
    programa=[dict(id=i,recurso=r,inicio=s) for i,r,s in [('F','R1',0),('M','R2',2),('C','R3',3)]]
    nuevo=deepcopy(d)
    nuevo['lotes'].pop()
    nuevo['entregas']['CARRO'][-1]=0
    with pytest.raises(ValueError,match='cancelación explícita'):
        preparar_reprogramacion(d,programa,nuevo)
    p=preparar_reprogramacion(d,programa,nuevo,cancelaciones={'C':'Pedido cancelado de ensayo'})
    assert p['canceladas']==['C']
    assert p['motivos_cancelacion']['C']=='Pedido cancelado de ensayo'


def test_no_modificar_receta_iniciada():
    d=escenario()
    programa=[dict(id=i,recurso=r,inicio=s) for i,r,s in [('F','R1',0),('M','R2',2),('C','R3',3)]]
    nuevo=deepcopy(d)
    nuevo['lotes'][0].update(obligatorio=True,insumos={'AL':1})
    with pytest.raises(ValueError,match='conciliación'):
        preparar_reprogramacion(d,programa,nuevo,iniciadas=['F'])


def test_una_salida_conjunta_no_duplica_fundicion_ni_venta():
    from planeamiento.red_productiva import movimientos_red
    d=escenario()
    programa=[dict(id=i,recurso=r,inicio=s) for i,r,s in [('F','R1',0),('M','R2',2),('C','R3',3)]]
    mov=movimientos_red(d,programa)
    salidas=[m for m in mov if m['tipo']=='SALIDA_INTERNA' and m['lote']=='F']
    assert {(m['recurso'],m['cantidad'],m['frontera']) for m in salidas}=={('BLOQUE',1,2),('CULATA',1,2)}
    assert len([m for m in mov if m['tipo']=='ENTREGA_EXTERNA'])==1
    assert not any('venta' in m or 'costo' in m for m in mov)


def _real_red():
    import json
    from pathlib import Path
    from planeamiento.caso_red_ensambladora import ensayo_carro
    p=Path(__file__).resolve().parents[2]/'docs/planeamiento/evidencias/sesion8/C39_ENSAMBLADORA_REFERENCIA.json'
    b=json.loads(p.read_text(encoding='utf8'))
    d,k=ensayo_carro(b)
    return b,d,k


def test_c39_carro_completo_desde_componentes_publicados():
    """Un carro: cuatro componentes internos, 9 actividades y bloque/culata en stock."""
    from planeamiento.red_c39 import ensayar_red_c39
    b,d,k=_real_red()
    r=ensayar_red_c39(b,d,**k,backend='pulp',tiempo=30)
    assert r['estado']=='Optimal'
    assert len(r['programacion'])==9
    assert r['origen_c39']['huella']==b['huella']
    assert r['saldos'][-1]['stock']['CMP_BLOQUE_ALU']==23
    assert r['saldos'][-1]['stock']['CMP_CULATA_ALU']==23
    assert r['saldos'][-1]['stock']['CARRO_D1']==0
    assert r['saldos'][-1]['caja']==10
    assert not r['operativo']
    assert len([m for m in r['movimientos'] if m['tipo']=='ENTREGA_EXTERNA'])==1
    assert sum(sum(p['horas'].values()) for p in r['periodos'])==46


@pytest.mark.parametrize('causa',['stock','capacidad','receta','coproductos'])
def test_red_c39_no_inventa_dato_de_a(causa):
    from planeamiento.red_c39 import validar_red_c39
    b,d,k=_real_red()
    if causa=='stock':
        d['stock']['CMP_BLOQUE_ALU']+=1
    elif causa=='capacidad':
        b['capacidad'][0].update(practica_h=1,libre_h=1)
        from planeamiento.c39 import huella
        b['huella']=huella(b)
    elif causa=='receta':
        d['lotes'][0]['insumos']['PINTURA']=0
    else:
        k['grupos']['MOT']['producto']='CMP_BLOQUE_ALU'
    with pytest.raises(ValueError):
        validar_red_c39(b,d,**k)


def test_grupo_no_publica_salida_antes_de_ultima_actividad():
    b,d,k=_real_red()
    programa=[dict(id='MOT:PROBAR_MOT',recurso='PROBAR_MOT',inicio=0)]
    with pytest.raises(ValueError,match='parcial|Precedencia'):
        auditar_red(d,programa)

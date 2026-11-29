"""Oráculos S15–S18 independientes. CBC es obligatorio en la aceptación."""
from copy import deepcopy
from datetime import datetime,timedelta
from pathlib import Path
from time import monotonic
import importlib.util
import json
import sys
import pytest
from importlib.util import find_spec

requiere_cbc = pytest.mark.skipif(find_spec("pulp") is None, reason="requiere PuLP/CBC (certifica Claude)")
from planeamiento.c39 import huella
from planeamiento.capas_proyectadas import proyectar_capas, Capas
from planeamiento.coordinador import Coordinador
from planeamiento.optimizador import optimizar
from planeamiento.proveedores import proveedor
from planeamiento.proveedores.excel import escribir
from planeamiento.plan_proveedor import escribir_plan,leer_plan
from planeamiento.puente import PuenteB, paquete_publicacion
from planeamiento.caso_red_ensambladora import ensayo_carro
from planeamiento.vistas import vista_operario
from test_s13_s14 import referencia,acoplar
from test_s10 import escenario,lote
from test_s5_reprogramacion import _dato_maestro


def bloque_capas():
    """Oráculo: MP 5 + actividad 5 -> componente 10; padre 10 + 10 -> PT 20."""
    b=dict(version='C39-1',periodo_base='2026-01',capacidad=[dict(actividad='A',recurso='R',periodo='2026-01',practica_h=10,comprometida_h=0,libre_h=10,ocio_h=0,fuente='ENSAYO')],
        recetas=[dict(producto='C',insumo='MP',tipo='MATERIAL',cantidad=1,merma=0,fuente='ENSAYO'),dict(producto='P',insumo='C',tipo='COMPONENTE',cantidad=1,merma=0,fuente='ENSAYO')],
        ordenes_abiertas=[],stock=[dict(recurso='MP',almacen='ALM',cantidad=1,valor=5,costo_unitario=5)],
        tasas=[dict(actividad='A',periodo='2026-01',tasa=5,base='REAL',inductor='HORAS')],
        costos_unitarios=[dict(producto='C',variable=10,fijo_especifico=0,completo=10),dict(producto='P',variable=20,fijo_especifico=0,completo=20)],faltantes=[])
    b['huella']=huella(b)
    return b


def apertura():
    return dict(caja=100,cxc=0,pep={},cxp=0,deuda=0,capital=-105,ventas=0,costo_ventas=0,gasto_periodo=0)


def mov(i,t,tipo,**kw):
    return dict(id=i,periodo=t,tipo=tipo,fuente='[SUPUESTO: oráculo]',**kw)


def prueba_capas():
    ms=[mov('m1',0,'consumir',recurso='MP',cantidad=1,lote='C'),mov('m2',0,'actividad',lote='C',actividad='A',periodo_tasa='2026-01',horas_productivas=1),
        mov('m3',1,'terminar',lote='C',salidas={'C':1}),mov('m4',2,'consumir',recurso='C',cantidad=1,lote='P'),
        mov('m5',2,'actividad',lote='P',actividad='A',periodo_tasa='2026-01',horas_productivas=2),mov('m6',3,'terminar',lote='P',salidas={'P':1}),
        mov('m7',4,'vender',recurso='P',cantidad=1,precio_total=30),mov('m8',5,'cobrar',importe=30),mov('m9',5,'pagar',importe=15),
        mov('m10',6,'gasto',importe=2),mov('m11',6,'pagar',importe=2)]
    filas=[]
    for t in range(12):
        f=dict(periodo=t,ventas=30 if t==4 else 0,ingresos_externos=0,costos_y_gastos=20 if t==4 else 2 if t==6 else 0,
               depreciacion=0,interes_devengado=0,ir_devengado=0,cobros=30 if t==5 else 0,pagos=15 if t==5 else 2 if t==6 else 0,
               caja_final=100 if t<5 else 115 if t==5 else 113,desembolsos=0,aportes=0,amortizacion=0,interes=0,igv=0,ir=0,dividendos=0)
        filas.append(f)
    return ms,dict(estado='Optimal',flujos=filas)


def test_12_meses_capas_no_venta_interna():
    ms,r=prueba_capas()
    p=proyectar_capas(bloque_capas(),r,almacenes=['ALM'],apertura=apertura(),movimientos=ms)
    assert len(p['estados'])==12
    assert all(e['diferencia']==0 for e in p['estados'])
    assert [float(c['valor_pep']) for c in p['capas'][:4]]==[10,0,20,0]
    assert [float(c['valor_inventario']) for c in p['capas'][:5]]==[0,10,0,20,0]
    assert [e['neto'] for e in p['estados'][:7]]==[0,0,0,0,10,0,-2]
    assert p['estados'][-1]['caja']==113 and p['estados'][-1]['patrimonio']==113


def test_capas_rechaza_diferencia_no_explicada():
    ms,r=prueba_capas()
    ms[1]['horas_productivas']=2
    with pytest.raises(ValueError,match='Diferencia'):
        proyectar_capas(bloque_capas(),r,almacenes=['ALM'],apertura=apertura(),movimientos=ms)


def test_transferencia_no_mueve_caja():
    c=Capas(bloque_capas(),['ALM'],apertura())
    ms,_=prueba_capas()
    for m in ms[:6]:
        c.aplicar(m)
        assert c.saldos['caja']==100 and c.saldos['ventas']==0 and c.saldos['costo_ventas']==0


def red_evento(nombre):
    """Tres niveles, seis slots; una ventana libre permite recuperar demoras."""
    r=escenario()
    extra=r['slots'][-1]['hasta']
    ini=datetime.fromisoformat(extra)
    r['slots'].append(dict(desde=extra,hasta=(ini+timedelta(hours=1)).isoformat()))
    r['periodos'][-1]['hasta']=r['slots'][-1]['hasta']
    for serie in r['capacidad'].values():
        serie.append(1)
    for k in r['stock']:
        r['llegadas'][k].append(0)
        r['entregas'][k].append(0)
    r['entregas']['CARRO']=[0]*6+[1]
    r['caja_inicial']=100
    r['caja_min']=[0]*7
    r['cobros']=[0]*7
    r['pagos']=[0]*7
    r['stock']['AL']=0
    r['llegadas']['AL'][0]=2
    d=acoplar(r,1)
    d['penalizacion_cambio']=1
    return d


def _adaptar_red(nombre):
    def adaptar(d,s,h):
        d=deepcopy(d)
        r=d['red_cercana']
        if nombre=='camion':
            r['llegadas']['AL'][0]=0
            r['llegadas']['AL'][1]=2
        elif nombre=='clausura':
            for v in r['capacidad'].values():
                v[0:2]=[0,0]
        elif nombre=='falla':
            r['capacidad']['R2'][2]=0
            r['lotes'][0]['obligatorio']=True
            d['iniciadas_red']=['F']
        elif nombre=='cancelacion':
            d['cancelaciones_red']={l['id']:'Pedido cancelado' for l in r['lotes']}
            r['lotes']=[]
            d['ordenes']=[]
        return d
    return adaptar


@pytest.mark.parametrize('nombre',['camion','clausura','cancelacion','falla'])
@requiere_cbc
def test_k4_multinivel_c10(tmp_path,nombre):
    d=red_evento(nombre)
    c=Coordinador(tmp_path/'s.json',modelo=d,version_a='ENSAYO',adaptador=_adaptar_red(nombre),backend='pulp')
    assert c.planificar_inicial()['estado']=='Optimal'
    assert vista_operario(c.estado(),'R1',0)['instrucciones']==[]
    v=c.aprobar('V-0',0,'G')
    assert vista_operario(c.estado(),'R1',0)['instrucciones']
    h=_dato_maestro('ensayo red',nombre)
    rr=c.registrar(h)
    assert rr['corrida']['estado']=='Optimal'
    s=c.estado()
    assert s['vigente']==v and s['borrador']['red_integrada']
    assert s['borrador']['cambios']
    assert all('nivel' in (x['despues'] or x['antes']) for x in s['borrador']['cambios'] if (x['despues'] or x['antes']).get('tarea'))
    assert not vista_operario(s,'R1',0)['instrucciones']
    nueva=c.aprobar('V-1',1,'G')
    if nombre=='falla':
        assert next(p for p in nueva['programacion_fina'] if p['id']=='F')['inicio']==0
    if nombre=='cancelacion':
        assert nueva['programacion_fina']==[]


def plan_carro(b):
    red,contexto=ensayo_carro(b)
    d=acoplar(red,1)
    d['ordenes'][0].update(precio_total=25000,costo_venta_a=21416.97375)
    d['calendario_horizonte']=[dict(nivel='DIA',desde=red['slots'][0]['desde'],hasta=red['slots'][-1]['hasta'])]
    return dict(activar_s14=True,fecha_corte='2025-03-01',red_integrada=dict(modelo=d,contexto=contexto))


@requiere_cbc
def test_tres_proveedores_mismo_optimo(tmp_path):
    b=proveedor('a',referencia()).leer()
    x=tmp_path/'p.xlsx'
    escribir(x,b)
    p=plan_carro(b)
    resultados=[]
    for tipo,ruta in [('a',referencia()),('excel',x),('json',referencia())]:
        pb=PuenteB(tmp_path/(tipo+'.json'))
        pub=json.dumps(proveedor(tipo,ruta).leer(),ensure_ascii=False).encode()
        pb.cargar(pub,p,modo_prueba=True)
        assert pb.inicial(tiempo=30)['estado']=='Optimal'
        resultados.append(pb._abrir().estado()['corridas'][-1]['resultado'])
    a= resultados[0]
    for r in resultados[1:]:
        assert r['niveles'][:3]==pytest.approx(a['niveles'][:3])
        assert r['inventario']==pytest.approx(a['inventario'])
        assert r['caja']==pytest.approx(a['caja'])
        assert r['red']['horas']==pytest.approx(a['red']['horas'])
    assert a['utilidad']==pytest.approx(3583.02625)


@requiere_cbc
def test_cli_sin_A_excel(tmp_path,monkeypatch):
    monkeypatch.setitem(sys.modules,'reyna_local',None)
    b=proveedor('a',referencia()).leer()
    x=tmp_path/'prov.xlsx'
    p=tmp_path/'plan.xlsx'
    escribir(x,b)
    plan=plan_carro(b)
    escribir_plan(p,plan,fuente='[SUPUESTO: ensayo]')
    assert leer_plan(p)==json.loads(json.dumps(plan))
    raiz=Path(__file__).resolve().parents[2]
    spec=importlib.util.spec_from_file_location('plan_cli',raiz/'tools/planeamiento/plan_cli.py')
    cli=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    s=tmp_path/'sesion.json'
    pref=['--estado',str(s)]
    assert cli.main(pref+['cargar','--proveedor','excel',str(x),'--plan',str(p)])==0
    assert cli.main(pref+['resolver'])==0
    assert cli.main(pref+['aprobar','V-0','--actor','G'])==0
    assert cli.main(pref+['exportar',str(tmp_path/'salida.xlsx')])==0
    assert (tmp_path/'salida.xlsx').is_file()
    assert not PuenteB(s).operario('RECUBRIR',0)['instrucciones']


def _taller_20():
    """Veinte cadenas de tres niveles, ventanas escalonadas y 48 turnos."""
    inicio=datetime(2026,4,1)
    slots=[dict(desde=(inicio+timedelta(hours=i)).isoformat(),hasta=(inicio+timedelta(hours=i+1)).isoformat()) for i in range(48)]
    stock={'MP':20}
    lotes=[]
    for i in range(20):
        anterior='MP'
        for nivel in range(3):
            k=f'P{i}-{nivel}'
            stock[k]=0
            l=lote(k,f'R{nivel+1}',1,{anterior:1},{k:1},1,1)
            l.update(inicio_min=2*i+nivel,fin_max=2*i+nivel+3,comunicado=[f'R{nivel+1}',2*i+nivel])
            lotes.append(l)
            anterior=k
    d=dict(fuente='[SUPUESTO: prueba 20 OT]',slots=slots,periodos=[dict(nivel='DIA',desde=slots[0]['desde'],hasta=slots[-1]['hasta'])],
           capacidad={f'R{k}':[1]*48 for k in range(1,4)},stock=stock,llegadas={k:[0]*49 for k in stock},
           entregas={k:[0]*49 for k in stock},caja_inicial=100,caja_min=[0]*49,cobros=[0]*49,pagos=[0]*49,lotes=lotes)
    for i in range(20):
        d['entregas'][f'P{i}-2'][-1]=1
    modelo=acoplar(d,1)
    modelo['penalizacion_cambio']=1
    return modelo


@requiere_cbc
def test_s18_rendimiento_reprogramacion_20_ot():
    """Una falla fuerza mover R2 y, por precedencia, R3; no toda la planta."""
    d=_taller_20()
    previo=optimizar(d,tiempo=10)
    assert previo['estado']=='Optimal'
    d['red_cercana']['capacidad']['R2'][5]=0
    t=monotonic()
    r=optimizar(d,tiempo=10)
    segundos=monotonic()-t
    print(f'S18 reprogramación CBC (o backend diagnóstico explícito): {segundos:.6f} s')
    assert r['estado']=='Optimal' and segundos<=10
    assert len(r['red']['programacion'])==60
    a={p['id']:(p['recurso'],p['inicio']) for p in previo['red']['programacion']}
    b={p['id']:(p['recurso'],p['inicio']) for p in r['red']['programacion']}
    assert {k for k in a if a[k]!=b[k]}=={'P2-1','P2-2'}
    assert r['red']['horas']=={'R1':20,'R2':20,'R3':20}


@requiere_cbc
def test_capas_con_misma_corrida_v3():
    """No calcular ER independiente: el diario debe conciliar con la matriz resuelta."""
    ms,_=prueba_capas()
    pagos=[0]*12
    gastos=[0]*12
    pagos[5:7]=[15,2]
    gastos[6]=2
    d=dict(T=12,M=1000,caja_inicial=100,caja_min=0,capacidad={},pagos_externos=pagos,gasto_devengado=gastos,
           ordenes=[dict(id='V-P',producto='P',cantidad=1,precio_total=30,costo_venta_a=20,pago_operativo=0,
                         entrega=4,multa=0,cobranza=[(1,1)],ventana=[4])],bloque_c39_capas=bloque_capas(),
           capas_proyectadas=dict(almacenes=['ALM'],apertura=apertura(),movimientos=ms))
    r=optimizar(d)
    assert r['estado']=='Optimal'
    assert r['utilidad']==8 and r['caja'][-1]==113
    assert len(r['capas_proyectadas']['estados'])==12
    assert all(e['diferencia']==0 for e in r['capas_proyectadas']['estados'])


@requiere_cbc
def test_equivalencia_v3_por_defecto_tres_proveedores(tmp_path):
    """La ruta estable no requiere optar por S14 ni importar el motor A."""
    from planeamiento.caso_ensambladora import plan_ensayo
    from planeamiento.c39 import armar_modelo
    b=proveedor('a',referencia()).leer()
    x=tmp_path/'p.xlsx'
    escribir(x,b)
    rs=[]
    for tipo,ruta in [('a',referencia()),('excel',x),('json',referencia())]:
        datos=proveedor(tipo,ruta).leer()
        m=armar_modelo(datos,plan_ensayo(b))
        assert 'red_cercana' not in m
        rs.append(optimizar(m))
    a=rs[0]
    assert a['estado']=='Optimal'
    for r in rs[1:]:
        assert r['estado']=='Optimal'
        for k in ('utilidad','caja','inventario','compras','niveles'):
            assert r[k]==pytest.approx(a[k])
        assert r['valor_actividades_a']==a['valor_actividades_a']


@requiere_cbc
def test_cli_evento_sin_A(tmp_path,monkeypatch):
    """El proveedor Excel puede reemplazar su propia publicación sin A instalado."""
    from planeamiento.caso_ensambladora import plan_ensayo
    from planeamiento.eventos import DATO_MAESTRO
    monkeypatch.setitem(sys.modules,'reyna_local',None)
    b=proveedor('a',referencia()).leer()
    x,p,s=(tmp_path/k for k in ('prov.xlsx','plan.xlsx','estado.json'))
    escribir(x,b)
    plan=plan_ensayo(b)
    escribir_plan(p,plan,fuente='[SUPUESTO: ensayo]')
    raiz=Path(__file__).resolve().parents[2]
    spec=importlib.util.spec_from_file_location('cli',raiz/'tools/planeamiento/plan_cli.py')
    cli=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    pref=['--estado',str(s)]
    assert cli.main(pref+['cargar','--proveedor','excel',str(x),'--plan',str(p)])==0
    assert cli.main(pref+['resolver'])==0
    assert cli.main(pref+['aprobar','V-0','--actor','G'])==0
    pb=PuenteB(s)
    fuente=pb._abrir().estado()['modelo']['fuente_c39']
    plan['fecha_corte']='2025-03-02'
    plan['ordenes']['ENSAYO-D1']['precio_total']=12000
    pub=paquete_publicacion(json.dumps(b,ensure_ascii=False,sort_keys=True).encode(),plan,b['huella'],anterior_publicacion=fuente['huella_publicacion'])
    h=dict(id='E1',tipo=DATO_MAESTRO,fecha='2025-03-02',vigencia='2025-03-02',entidad='Precio ensayo',valor=12000)
    hecho=tmp_path/'hecho.json'
    hecho.write_text(json.dumps(dict(hecho=h,publicacion=pub)))
    assert cli.main(pref+['evento',str(hecho)])==0
    estado=pb._abrir().estado()
    assert estado['borrador']['id']=='V-1' and estado['vigente']['id']=='V-0'
    assert cli.main(pref+['aprobar','V-1','--actor','G'])==0
    assert cli.main(pref+['exportar',str(tmp_path/'salida.xlsx')])==0

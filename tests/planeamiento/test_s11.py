"""S11: conflictos certificados, riesgo correlacionado y recuperación prolongada."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from planeamiento.optimizador import Modelo
from planeamiento.conflictos import nucleo_conflicto, deficit_fila
from planeamiento.diagnostico import diagnosticar_modelo
from planeamiento.simulacion import simular_riesgo, sensibilidad
from planeamiento.coordinador import Coordinador
from planeamiento.persistencia import ConflictoEstado
from planeamiento.finanzas import CajaInfactible
from test_s7_integracion import _hecho
from test_c39_consume import bloque, plan
from planeamiento.c39 import armar_modelo, huella


def test_nucleo_y_deficit_sin_mutar_modelo():
    """x>=5 y x<=3: falta capacidad 2; la fila x<=10 es redundante."""
    m=Modelo()
    x=m.var('horas',0,20)
    m.restr({x:1},l=5)
    m.restr({x:1},u=3)
    m.restr({x:1},u=10)
    original=deepcopy(m.filas)
    r=nucleo_conflicto(m,{'demanda':[0],'capacidad':[1],'otra':[2]},backend='pulp')
    assert r['estado']=='Infeasible' and r['irreducible']
    assert set(r['grupos'])=={'demanda','capacidad'}
    assert deficit_fila(m,1,'superior',backend='pulp')['deficit']==pytest.approx(2)
    assert m.filas==original


def test_conflicto_con_otras_causas_no_inventa_cero():
    m=Modelo()
    x=m.var('x',0,10)
    y=m.var('y',0,10)
    m.restr({x:1},l=5)
    m.restr({x:1},u=3)
    m.restr({y:1},l=5)
    m.restr({y:1},u=3)
    assert deficit_fila(m,1,'superior',backend='pulp')['deficit'] is None


def test_grupos_incompletos_rechazados():
    m=Modelo()
    m.restr({},0,0)
    with pytest.raises(ValueError,match='particionar'):
        nucleo_conflicto(m,{'omitida':[]},backend='pulp')


def test_limite_no_se_confunde_con_infactibilidad(monkeypatch):
    m=Modelo()
    m.restr({},0,0)
    estados=iter(['Infeasible','Límite'])
    monkeypatch.setattr(Modelo,'resolver',lambda *a,**k:(next(estados),None))
    r=nucleo_conflicto(m,{'a':[0]},backend='pulp')
    assert r['grupos']==['a'] and not r['irreducible']


def test_diagnostico_matriz_real_agregada():
    b=bloque()
    b['stock'][0].update(cantidad=1,valor=10)
    b['huella']=huella(b)
    r=diagnosticar_modelo(armar_modelo(b,plan()),backend='pulp')
    assert r['estado']=='Infeasible'
    assert r['irreducible']
    assert 'materiales' in r['grupos']


def test_correlacion_perfecta_y_semilla():
    factores={'a':(0,1,2),'b':(0,1,2)}
    corr={'a':{'a':1,'b':1},'b':{'a':1,'b':1}}
    def ev(v):
        assert v['a']==v['b']
        return dict(cajas=[v['a']-v['b']],utilidad_neta=0)
    r=simular_riesgo(ev,factores,100,17,0,correlacion=corr)
    assert r['probabilidad_infactibilidad']==0
    assert r['caja_condicional']==[dict(p05=0,p50=0,p95=0)]
    assert r==simular_riesgo(ev,dict(reversed(list(factores.items()))),100,17,0,correlacion=corr)


def test_correlacion_no_psd():
    f=dict.fromkeys('abc',(0,1,2))
    corr={k:{j:1 if j==k else -.9 for j in f} for k in f}
    with pytest.raises(ValueError,match='semidefinida'):
        simular_riesgo(lambda v:None,f,10,42,0,correlacion=corr)


def test_sensibilidad_extremos_y_caja_infactible():
    def ev(v):
        if v['a']==0:
            raise CajaInfactible('ensayo',periodo=0,previa=-1)
        return dict(cajas=[v['a']+v['b']],utilidad_neta=2*v['b'])
    r=sensibilidad(ev,{'a':(0,1,2),'b':(1,2,3)})
    assert not r['factores'][0]['bajo']['factible']
    assert r['factores'][0]['diferencia'] is None
    assert r['factores'][1]['diferencia']==dict(caja_min=2,utilidad=4)


def test_concurrencia_real_dos_hilos_no_pierde_hechos(tmp_path):
    ruta=tmp_path/'s.json'
    Coordinador(ruta)
    barrera=Barrier(2,timeout=5)
    def escribir(i):
        c=Coordinador(ruta)
        barrera.wait()
        try:
            c.registrar(_hecho(i))
            return i
        except ConflictoEstado:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados=list(pool.map(escribir,['A','B']))
    assert resultados.count(None)==1
    c=Coordinador(ruta)
    faltante=next(i for i in ('A','B') if i not in resultados)
    assert c.registrar(_hecho(faltante))['aceptado']
    assert c.verificar_replay()
    assert set(c.estado()['orden_hechos'])=={'A','B'}


def test_50_reaperturas_y_repeticion_sin_duplicar(tmp_path):
    ruta=tmp_path/'s.json'
    for i in range(50):
        c=Coordinador(ruta)
        h=_hecho(f'E{i}',valor=i)
        assert c.registrar(h)['aceptado']
        assert c.registrar(h)['repetido']
    c=Coordinador(ruta)
    assert c.estado()['revision']==50
    assert len(c.estado()['orden_hechos'])==50
    assert c.verificar_replay()


def test_fallo_antes_del_rename_no_destruye_snapshot(tmp_path,monkeypatch):
    ruta=tmp_path/'s.json'
    c=Coordinador(ruta)
    anterior=ruta.read_bytes()
    def fallo(*a,**k):
        raise OSError('Fallo simulado antes de rename')
    with monkeypatch.context() as m:
        m.setattr('planeamiento.coordinador.os.replace',fallo)
        with pytest.raises(OSError,match='rename'):
            c.registrar(_hecho('A'))
    assert ruta.read_bytes()==anterior
    assert Coordinador(ruta).registrar(_hecho('A'))['aceptado']
    assert Coordinador(ruta).verificar_replay()


def test_lock_liberado_al_terminar_otro_proceso(tmp_path):
    import subprocess, sys, os
    from pathlib import Path
    ruta=tmp_path/'s.json'
    # El hijo adquiere el lock y termina abruptamente sin ejecutar finally.
    codigo='from pathlib import Path; import os,sys\nfrom planeamiento.persistencia import bloqueo_snapshot\nwith bloqueo_snapshot(Path(sys.argv[1])):\n os._exit(19)'
    src=str(Path(__file__).resolve().parents[2]/'src')
    env=dict(os.environ,PYTHONPATH=src+os.pathsep+os.environ.get('PYTHONPATH',''))
    hijo=subprocess.run([sys.executable,'-c',codigo,str(ruta)],env=env,timeout=10)
    assert hijo.returncode==19
    # Segunda adquisición en otro proceso, con límite externo de tiempo.
    codigo='from pathlib import Path; import sys\nfrom planeamiento.persistencia import bloqueo_snapshot\nwith bloqueo_snapshot(Path(sys.argv[1])):\n print("liberado")'
    siguiente=subprocess.run([sys.executable,'-c',codigo,str(ruta)],env=env,timeout=10,capture_output=True,text=True)
    assert siguiente.returncode==0 and 'liberado' in siguiente.stdout

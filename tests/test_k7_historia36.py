from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
import json
import pytest
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, historia_actividades

ROOT=Path(__file__).resolve().parents[1]
LIBRO=ROOT/'casos/libros/ensambladora_36m.xlsx'
FUENTE=ROOT/'tests/datos/historia_ensambladora/HISTORIA_ENSAMBLADORA_36M_v3.zip'

@pytest.fixture(scope='module')
def hechos():
    from reyna_local.libro_dbd import validar
    assert validar(LIBRO)==[]
    prev=resultados.previos(LIBRO); h=P.leer_conceptos(LIBRO,R.CONSUME)
    ms=P.leer(LIBRO,['MEDIDA'])['MEDIDA']; costos=defaultdict(dict); cuadres={}
    for p in sorted(str(x['CODIGO']) for x in h['PERIODO']):
        _,ar,c=R.correr(h,dict(PER=p,EMP='ENS'),prev)
        ini=sum((x['monto'] for x in ar if x['org_tipo'] in ('REC','IPR')),D(0))
        fin=sum((x['monto'] for x in ar if x['nivel']=='OBJ' and x['etapa']!='K1_PERDIDA'),D(0))
        cuadres[p]=float(fin-ini)
        for x in c['procesos'].values():
            r=x['resultado']; assert r['costo_a_distribuir']==pytest.approx(r['costo_terminadas']+r['costo_final']+r['perdida_anormal'],abs=.01)
        for x in ar:
            if x['nivel']=='ACT': costos[x['destino']][p]=costos[x['destino']].get(p,0)+float(x['monto'])
    return costos,cuadres,ms

def test_36_meses_conservacion(hechos):
    _,c,_=hechos; assert len(c)==36 and max(map(abs,c.values()))<=.01

def test_k7_recuperacion_y_diferencias(hechos):
    costos,_,ms=hechos
    # La verdad se abre solo después del cálculo, nunca para asignar costos.
    with ZipFile(FUENTE) as z: verdad=json.loads(z.read('verdad.json'))
    series=historia_actividades.desde_corridas(ms,costos,'ENS','2023-01','2025-06',{a:a+'_H' for a in costos})
    assert set(series)==set(verdad['identificabilidad'])
    for a,x in series.items():
        esperado=verdad['identificabilidad'][a]['inductor']
        prop=x['propuesta']; nivel=x['candidatos'][0]['evidencia'] if x['candidatos'] else 'sin datos suficientes'
        diferencia=sum(costos[a].get(p,0)-v[a] for p,v in verdad['costo_actividad_verdadero'].items())
        print(a, 'esperado',esperado,'propuesto',prop,'nivel',nivel,'diferencia acumulada',round(diferencia,2))
        assert max(x['periodos'])<='2025-06'
        # No se declara 8/8 si el costo por actividad no está observado en el XLSX.
        if prop: assert any(c['criterio']==prop and c['evidencia']=='sustentado' for c in x['candidatos'])


def test_oraculo_estadistico_y_tres_debiles(hechos):
    from reyna_local import inductores, fundamento
    costos,_,ms=hechos
    s=historia_actividades.desde_corridas(ms,costos,'ENS','2023-01','2025-06',{a:a+'_H' for a in costos})
    with ZipFile(FUENTE) as z: verdad=json.loads(z.read('verdad.json'))
    for a,x in s.items():
        v=verdad['identificabilidad'][a]
        # Oráculo del método, no se alimenta al calibrador operativo.
        c=[verdad['costo_actividad_verdadero'][p][a] for p in x['periodos']]
        oracle=inductores.comparar_inductores(c,x['series'],probar_compuestos=False)
        if v['clase']=='identificable': assert oracle['propuesta']==a+'_'+v['inductor']
        else:
            assert oracle['propuesta'] is None
            assert x['propuesta'] is None
            assert fundamento.nivel(fundamento.regresion(zip(x['series'][a+'_H'],x['costos']))) in ('débil','sin datos suficientes')


@pytest.mark.xfail(strict=True,reason='K7-3: el XLSX solo observa costos por centro y recurso; 2/8 inductores recuperados con reparto vigente. No se usa verdad.json para fabricar los costos por actividad.')
def test_mandato_ocho_inductores_recuperados_del_motor(hechos):
    costos,_,ms=hechos
    s=historia_actividades.desde_corridas(ms,costos,'ENS','2023-01','2025-06',{a:a+'_H' for a in costos})
    with ZipFile(FUENTE) as z: verdad=json.loads(z.read('verdad.json'))
    mal=[a for a,v in verdad['identificabilidad'].items() if v['clase']=='identificable' and s[a]['propuesta']!=a+'_'+v['inductor']]
    assert not mal,mal

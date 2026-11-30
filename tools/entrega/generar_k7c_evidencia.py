"""K7-C: calibrar solo con DBD; abrir verdad exclusivamente al evaluar.
PYTHONPATH=src python tools/entrega/generar_k7c_evidencia.py
"""
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
import json
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, riesgo, historia_actividades as HA, fundamento, inductores
from reyna_local.estocastico import resumir

ROOT=Path(__file__).resolve().parents[2]
LIBRO=ROOT/'casos/libros/ensambladora_36m_v4.xlsx'
FUENTE=ROOT/'tests/datos/historia_ensambladora/HISTORIA_ENSAMBLADORA_36M_v4.zip'
DESDE,HASTA='2023-01','2025-06'


def medir(libro=LIBRO, fuente=FUENTE):
    from reyna_local.libro_dbd import validar
    errores=validar(libro)
    if errores: raise ValueError(errores)
    prev=resultados.previos(libro); h=P.leer_conceptos(libro,R.CONSUME)
    t=P.leer(libro,['MEDIDA','PARAMETRO']); ms=t['MEDIDA']; cfg=riesgo.configuracion(t['PARAMETRO'],'ENS',HASTA)
    recursos=cfg['recursos_tarifa']; factores=HA.tarifas_cierre(libro,'ENS',DESDE,HASTA,recursos)
    costos=defaultdict(dict); ajustes=defaultdict(dict); cuadres={}; directo=defaultdict(dict); compartido=defaultdict(dict)
    for p in sorted(str(x['CODIGO']) for x in h['PERIODO']):
        _,ar,c=R.correr(h,dict(PER=p,EMP='ENS'),prev)
        ini=sum((x['monto'] for x in ar if x['org_tipo'] in ('REC','IPR')),D(0)); fin=sum((x['monto'] for x in ar if x['nivel']=='OBJ' and x['etapa']!='K1_PERDIDA'),D(0))
        cuadres[p]=float(fin-ini)
        for x in ar:
            if x['nivel']!='ACT': continue
            a=x['destino']; m=float(x['monto']); costos[a][p]=costos[a].get(p,0)+m
            bolsa=directo if x['org_tipo']=='REC' else compartido
            bolsa[a][p]=bolsa[a].get(p,0)+m
        if p<=HASTA:
            for a,v in HA.ajustes_aristas(ar,p,factores,recursos).items(): ajustes[a][p]=v
    reglas={a:a+'_H' for a in costos}; s=HA.desde_corridas(ms,costos,'ENS',DESDE,HASTA,reglas,ajustes)
    b,ref=riesgo.calibrar(s,**cfg)
    nominal,_=riesgo.calibrar(HA.desde_corridas(ms,costos,'ENS',DESDE,HASTA,reglas),DESDE,HASTA)
    # El oráculo se abre SOLO DESPUÉS de construir y calibrar ambos modelos.
    with ZipFile(fuente) as z: verdad=json.loads(z.read('verdad.json'))
    actividades=[]; diferencias=[]
    for a,x in sorted(s.items()):
        v=verdad['identificabilidad'][a]; mejor=x['candidatos'][0]; r1=fundamento.regresion(zip(x['series'][reglas[a]],x['costos']))
        actividades.append(dict(actividad=a,clase=v['clase'],esperado=v['inductor'],propuesta=x['propuesta'],r2_ajustado=mejor['r2_ajustado'],nivel_mejor=mejor['evidencia'],nivel_R1=fundamento.nivel(r1),r2_R1=r1['r2_ajustado'],n=len(x['periodos']),costos_nominales=x['costos'],costos_precios_cierre=x['costos_precios_cierre'],periodos=x['periodos']))
        for p,dd in verdad['costo_actividad_desglose'].items():
            oracle=dd[a]; real=costos[a].get(p,0); dir_=directo[a].get(p,0); comp=compartido[a].get(p,0)
            diferencias.append(dict(actividad=a,periodo=p,motor=real,verdad=oracle['total'],directo_motor=dir_,directo_verdad=oracle['directo'],compartido_motor=comp,compartido_verdad=oracle['compartido'],diferencia=real-oracle['total']))
    filas=[]
    for p in sorted(p for p in cuadres if p>HASTA):
        m=[x for x in ms if x.get('MED_NIVEL')=='OBJ' and str(x.get('MED_PER'))==p]; ss=inductores.series_desde_medidas(m,[p],'ENS')
        for nombre,bloque in [('M34_enmendado',b),('nominal_sin_enmienda',nominal)]:
            refs={f['actividad']:riesgo.serie_inductor(ss,riesgo.criterio(f['actividad'],f['inductor']))[0] for f in bloque['actividades'] if f['metodo']=='REGRESION'}
            fs,x=riesgo.muestras(bloque,refs)
            for r in resumir(x,[f['actividad'] for f in fs])['actividades']:
                a=r['actividad']; real=costos[a][p]; latente=verdad['costo_actividad_verdadero'][p][a]
                filas.append(dict(modelo=nombre,periodo=p,actividad=a,p10=r['p10'],p90=r['p90'],costo_motor=real,costo_latente=latente,dentro_motor=r['p10']<=real<=r['p90'],dentro_latente=r['p10']<=latente<=r['p90']))
    resumen={}
    for nombre in ('M34_enmendado','nominal_sin_enmienda'):
        f=[x for x in filas if x['modelo']==nombre]; resumen[nombre]=dict(n=len(f),dentro_motor=sum(x['dentro_motor'] for x in f),dentro_latente=sum(x['dentro_latente'] for x in f),por_actividad={a:dict(n=sum(x['actividad']==a for x in f),dentro_motor=sum(x['actividad']==a and x['dentro_motor'] for x in f),dentro_latente=sum(x['actividad']==a and x['dentro_latente'] for x in f)) for a in sorted(s)})
    ids=[a for a in actividades if a['clase']=='identificable']; dif=[a for a in actividades if a['clase']!='identificable']
    return dict(cuadres=cuadres,actividades=actividades,recuperados=sum(a['propuesta']==a['actividad']+'_'+a['esperado'] for a in ids),identificables=len(ids),dificiles=sum(a['propuesta'] is None and a['nivel_R1'] in ('débil','sin datos suficientes') for a in dif),total_dificiles=len(dif),conciliacion_actividad=diferencias,max_diferencia=max(abs(x['diferencia']) for x in diferencias),max_diferencia_directo=max(abs(x['directo_motor']-x['directo_verdad']) for x in diferencias),riesgo=b,riesgo_nominal=nominal,vista=riesgo.vista(b,ref),backtest=resumen,detalle_backtest=filas,nota='Cobertura condicional con X realizado; no pronóstico ex ante. V4 comparte criterio H con el oráculo; no prueba independencia de la elección de reparto. Comparación de costos nominales de prueba contra calibración a precios de junio 2025.')

if __name__=='__main__':
    d=medir(); out=ROOT/'docs/entrega/evidencias/K7C_EVIDENCIA.json'; out.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print('Recuperación',d['recuperados'],d['identificables'],'difíciles',d['dificiles'],d['total_dificiles'],'máxima diferencia',d['max_diferencia'],'directo',d['max_diferencia_directo'])
    print(json.dumps(d['backtest'],ensure_ascii=False,indent=2)); print('rho',d['riesgo']['rho_comun']); print(out)

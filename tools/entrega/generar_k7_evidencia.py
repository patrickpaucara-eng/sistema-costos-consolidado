"""Evidencia K7: primero calcula el motor, luego abre la verdad exclusivamente para evaluación."""
import argparse
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile
import json
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, historia_actividades, fundamento, inductores, riesgo
from reyna_local.estocastico import montecarlo,sensibilidad
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[2]
LIBRO=ROOT/'casos/libros/ensambladora_36m.xlsx'
FUENTE=ROOT/'tests/datos/historia_ensambladora/HISTORIA_ENSAMBLADORA_36M_v3.zip'
DESDE,HASTA='2023-01','2025-06'


def medir():
    prev=resultados.previos(LIBRO); h=P.leer_conceptos(LIBRO,R.CONSUME)
    ms=P.leer(LIBRO,['MEDIDA'])['MEDIDA']; costos=defaultdict(dict); cuadres={}
    for p in sorted(str(x['CODIGO']) for x in h['PERIODO']):
        _,ar,c=R.correr(h,dict(PER=p,EMP='ENS'),prev)
        entrada=sum((x['monto'] for x in ar if x['org_tipo'] in ('REC','IPR')),Decimal(0))
        salida=sum((x['monto'] for x in ar if x['nivel']=='OBJ' and x['etapa']!='K1_PERDIDA'),Decimal(0))
        cuadres[p]=dict(entrada=float(entrada),salida=float(salida),diferencia=float(salida-entrada))
        for x in ar:
            if x['nivel']=='ACT': costos[x['destino']][p]=costos[x['destino']].get(p,0)+float(x['monto'])
    reglas={a:a+'_H' for a in costos}
    serie=historia_actividades.desde_corridas(ms,costos,'ENS',DESDE,HASTA,reglas)
    # A partir de aquí se abre el oráculo, sin modificar el libro ni la calibración.
    with ZipFile(FUENTE) as z: verdad=json.loads(z.read('verdad.json'))
    detalle=[]
    for a,x in serie.items():
        esperado=verdad['identificabilidad'][a]['inductor']; clase=verdad['identificabilidad'][a]['clase']
        mejor=x['candidatos'][0] if x['candidatos'] else None
        vigente=fundamento.regresion(zip(x['series'].get(reglas[a],[]),x['costos']))
        # Diagnóstico independiente de identificabilidad sobre los costos latentes, NO es recuperación del DBD.
        cs=[verdad['costo_actividad_verdadero'][p][a] for p in x['periodos']]
        oracle=inductores.comparar_inductores(cs,x['series'],probar_compuestos=False)
        d=[costos[a].get(p,0)-v[a] for p,v in verdad['costo_actividad_verdadero'].items()]
        detalle.append(dict(actividad=a,clase=clase,esperado=esperado,propuesta_motor=x['propuesta'],nivel_mejor=mejor['evidencia'] if mejor else 'sin datos suficientes',r2_mejor=mejor['r2_ajustado'] if mejor else None,nivel_R1_vigente=fundamento.nivel(vigente),r2_R1_vigente=vigente['r2_ajustado'],n=len(x['periodos']),propuesta_oraculo=oracle['propuesta'],nivel_oraculo=oracle['candidatos'][0]['evidencia'],diferencia_total=round(sum(d),2),mae_mensual=round(sum(map(abs,d))/len(d),2),diferencias_mes={p:round(costos[a].get(p,0)-v[a],2) for p,v in verdad['costo_actividad_verdadero'].items()}))
    return dict(calibracion={'desde':DESDE,'hasta':HASTA},cuadres=cuadres,actividades=detalle), costos,ms,serie


def oraculo():
    w=load_workbook(ROOT/'tests/datos/oria_montecarlo/Modelo_Montecarlo_ABC.xlsx',read_only=True,data_only=True)
    try: acts=[dict(actividad=r[0],base=r[1],a=r[5],m=r[6],b=r[7]) for r in w['Diciembre'].iter_rows(min_row=6,max_row=22,values_only=True)]
    finally: w.close()
    return dict(**montecarlo(acts),sensibilidad=sensibilidad(acts,rho=.35))


def medir_riesgo(d,costos,ms,serie):
    """Ajuste solo con los 30 meses. X realizado del holdout: cobertura condicional."""
    b,ref=riesgo.calibrar(serie,DESDE,HASTA)
    fixture=json.loads((ROOT/'tests/datos/c39/ensambladora36_riesgo.json').read_text())
    if b!=fixture['riesgo']: raise ValueError('Calibración no coincide con fixture publicado')
    with ZipFile(FUENTE) as z: verdad=json.loads(z.read('verdad.json'))
    holdout=sorted(p for p in d['cuadres'] if p>HASTA)
    filas=[]
    for p in holdout:
        m=[x for x in ms if x.get('MED_NIVEL')=='OBJ' and str(x.get('MED_PER'))==p]
        ss=inductores.series_desde_medidas(m,[p],'ENS'); refs={}; sel=[]
        for f in b['actividades']:
            a=f['actividad']
            if f['metodo']=='REGRESION':
                x=riesgo.serie_inductor(ss,riesgo.criterio(a,f['inductor']))
                if x is None: continue
                refs[a]=x[0]
            sel.append(a)
        fs,x=riesgo.muestras(b,refs,seleccionar=sel)
        from reyna_local.estocastico import resumir
        for r in resumir(x,[f['actividad'] for f in fs])['actividades']:
            a=r['actividad']; real=costos[a].get(p,0); latente=verdad['costo_actividad_verdadero'][p][a]
            filas.append(dict(periodo=p,actividad=a,p10=r['p10'],p90=r['p90'],costo_motor=real,costo_latente=latente,dentro_motor=r['p10']<=real<=r['p90'],dentro_latente=r['p10']<=latente<=r['p90']))
    ag=[]
    for f in b['actividades']:
        a=f['actividad']; xs=[x for x in filas if x['actividad']==a]; n=len(xs)
        ag.append(dict(actividad=a,metodo=f['metodo'],inductor=f['inductor'],n=n,dentro_motor=sum(x['dentro_motor'] for x in xs),dentro_latente=sum(x['dentro_latente'] for x in xs)))
    return dict(calibracion=b['calibracion'],rho_comun=b['rho_comun'],metodo_rho=b['metodo_rho'],huella_c39=fixture['huella'],vista=riesgo.vista(b,ref),ventana=holdout,detalle=filas,por_actividad=ag,n=len(filas),dentro_motor=sum(x['dentro_motor'] for x in filas),dentro_latente=sum(x['dentro_latente'] for x in filas),nota='X realizado de la ventana de prueba, no pronóstico de demanda; costos latentes abiertos solo para evaluación posterior. No se recalibra.')


def capitulo(d):
    r=d['riesgo']; o=d['oria']['total']; n=r['n']; nreal=r['dentro_motor']; nlatent=r['dentro_latente']; act=d['actividades']
    ids=[x for x in act if x['clase']=='identificable']; dif=[x for x in act if x['clase']!='identificable']; rec=sum(x['propuesta_motor']==x['actividad']+'_'+x['esperado'] for x in ids); oracle=sum(x['propuesta_oraculo']==x['actividad']+'_'+x['esperado'] for x in ids); deb=sum(x['nivel_R1_vigente'] in ('débil','sin datos suficientes') for x in dif)
    t=['# MN 01 — 9. ABC dinámico inteligente estocástico predictivo (DIEP)', '', '## Fundamento y reproducción', 'El modelo de Oria (CLEIN 2026, Modelo_Montecarlo_ABC.xlsx, Supuestos/Diciembre/Uniformes/Método) simula costos de actividad triangulares vinculados por una cópula gaussiana de factor común. El ABC conserva su base de asignación; el nivel estocástico describe incertidumbre, no sustituye el costo realizado. La propuesta M34 distingue regresión sustentada de triangular histórica o de juicio declarado. La regresión usa costo mensual = fijo + pendiente × inductor + error normal. Con evidencia insuficiente la triangular P5/P50/P95 es una distribución de costo mensual, no una tasa dependiente de volumen.', '', f"Oráculo de diciembre, 10.000 escenarios, semilla 20261201, ρ=0,35: media S/ {o['media']:,.2f}; P10 S/ {o['p10']:,.2f}; P50 S/ {o['p50']:,.2f}; P90 S/ {o['p90']:,.2f}; P95 S/ {o['p95']:,.2f}. El aporte al riesgo es Cov(actividad,total)/Var(total). La sensibilidad se calcula manteniendo los demás supuestos.", '', '## Recuperación de verdad sintética', f'En 36 meses el motor conserva los costos al centavo. Calibración 2023-01–2025-06: K9 recupera {rec}/{len(ids)} inductores desde el reparto DBD y R1 vigente identifica {deb}/{len(dif)} difíciles; con el costo latente usado únicamente como oráculo independiente, el comparador recupera {oracle}/{len(ids)}. No se observan costos por actividad en el XLSX v3: el reparto por HP a partir de bolsas por centro no identifica la descomposición latente. No se cambian los umbrales M30 ni se usa la verdad para calibrar.', '', '## Validación temporal',f"C39-1.1 R-1: ρ={r['rho_comun']:.6f}. En julio–diciembre 2025, cobertura P10–P90 sobre el costo del motor: {nreal}/{n} ({100*nreal/n:.2f} %); contra el costo latente independiente: {nlatent}/{n} ({100*nlatent/n:.2f} %). El objetivo nominal es 80 %, no una condición garantizada. Se utilizan los inductores realizados de los seis meses, sin volver a ajustar: es cobertura condicional, no pronóstico ex ante de demanda.", '', '| Actividad | Método | Inductor | Motor dentro/n | Latente dentro/n |','|---|---|---|---:|---:|']
    for f in r['por_actividad']: t.append(f"| {f['actividad']} | {f['metodo']} | {f['inductor'] or '—'} | {f['dentro_motor']}/{f['n']} | {f['dentro_latente']}/{f['n']} |")
    v=r['vista']; t.extend(['','## Aplicación y límites',f"Escenario mensual de referencia: P95 S/ {v['total']['p95']:,.2f} de actividades cubiertas. No es reserva total de caja ni costo integral de una empresa. Cotizar mantiene el ABC determinista e imputa las desviaciones de las bolsas mensuales por participación del criterio vigente frente al mes comparable; este supuesto no se ha calibrado por OT. No se imputan actividades ausentes ni se extrapola un pedido superior al mes de referencia. La distribución triangular mensual no cambia con X. El modelo normal no se trunca. La cobertura de seis meses es pequeña, la historia es SUPUESTO y falta una medición real por actividad, validación comercial y predicción de la carga. Las capacidades prácticas no observadas no se publican desde la verdad. M34 es predicción separada de REAL.", '', 'Fuente de cifras: `PYTHONPATH=src python tools/entrega/generar_k7_evidencia.py --etapa B`. Detalle completo en `docs/entrega/evidencias/K7B_EVIDENCIA.json`.'])
    return '\n'.join(t)+'\n'


def main():
    p=argparse.ArgumentParser(); p.add_argument('--etapa',choices=['A','B'],default='A'); p.add_argument('--salida',type=Path); args=p.parse_args()
    d,costos,ms,serie=medir(); d['oria']=oraculo()
    if args.etapa=='B':
        d['riesgo']=medir_riesgo(d,costos,ms,serie)
        (ROOT/'docs/entrega/contenido/MN01_9_estocastico.md').write_text(capitulo(d),encoding='utf-8')
    salida=args.salida or ROOT/f'docs/entrega/evidencias/K7{args.etapa}_EVIDENCIA.json'
    salida.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(salida)

if __name__=='__main__': main()

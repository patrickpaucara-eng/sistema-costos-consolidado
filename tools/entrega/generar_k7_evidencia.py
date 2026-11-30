"""Evidencia K7: primero calcula el motor, luego abre la verdad exclusivamente para evaluación."""
import argparse
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile
import json
import puerto_lectura as P
from metodos import reparto_etapas as R
from reyna_local import resultados, historia_actividades, fundamento, inductores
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


def main():
    p=argparse.ArgumentParser(); p.add_argument('--salida',type=Path,default=ROOT/'docs/entrega/evidencias/K7A_EVIDENCIA.json'); args=p.parse_args()
    d,*_=medir(); d['oria']=oraculo(); args.salida.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(args.salida)

if __name__=='__main__': main()

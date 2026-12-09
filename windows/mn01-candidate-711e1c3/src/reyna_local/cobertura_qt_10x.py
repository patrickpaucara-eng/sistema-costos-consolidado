"""A04.2: quantify conditional empirical coverage, not external assurance.
The upstream prequential evaluator owns chronological split and residuals.
Wilson bounds describe sample uncertainty, not a future coverage guarantee.
"""
import math

def wilson(success,n,z=1.959963984540054):
    if type(success) is not int or type(n) is not int or not 0<=success<=n: raise ValueError('Conteos inválidos')
    if n==0:return None
    p=success/n; den=1+z*z/n; middle=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,middle-half),min(1,middle+half)]

def enriquecer(report):
    target=report.get('objetivo_cobertura')
    if not isinstance(target,(int,float)) or isinstance(target,bool) or not 0<target<1: return report
    for row in report.get('resultados',[]):
        intervals=row['intervalos'];n=len(intervals);k=sum(x['cubierto'] is True for x in intervals)
        if n!=row['n_intervalos'] or any(type(x['cubierto']) is not bool for x in intervals):raise ValueError('Cobertura incoherente')
        coverage=k/n if n else None
        if row['cobertura_archivada']!=coverage:raise ValueError('Cobertura incoherente')
        row['cobertura_condicional']={'estado':'EMPIRICA_ARCHIVADA' if n else 'NO_ESTIMABLE','n':n,'cubiertos':k,'proporcion':coverage,'objetivo':target,'ic_wilson_95_descriptivo':wilson(k,n),'brecha':coverage-target if n else None,'condicion':{'regimen':row['regimen'],'horizonte':row['horizonte'],'identidad':row['identidad'],'magnitud':row['magnitud']},'nota':'Por grupo; intervalos temporales pueden depender entre sí; IC descriptivo, no garantía.'}
    report['cobertura_ex_ante']={'estado':'NO_ACREDITADA','motivo':'No hay constancia independiente de disponibilidad histórica ni evaluación reservada; pin y timestamps declarados no prueban cronología.'}
    report['cobertura_ex_ante_acreditada']=False;report['autorizable']=False
    return report

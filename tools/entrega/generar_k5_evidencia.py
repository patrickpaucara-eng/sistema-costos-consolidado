"""Auditoría temporal y medición local de costos. No usa historia futura ni PEPS."""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
from time import perf_counter
import json
from openpyxl import load_workbook
from reyna_local import atributos as A, resultados, libro_dbd as B
from metodos import reparto_etapas as R
import puerto_lectura as P
ROOT=Path(__file__).resolve().parents[2]

def backtest():
    p=ROOT/'casos/libros/segundo.xlsx'; wb=load_workbook(p,read_only=True,data_only=True)
    filas=[]; cobertura=[]; grupos=defaultdict(list)
    try:
        modelos=A.leer_modelos(wb)
        for m in range(1,13):
            periodo=f'2025-{m:02}'; corte=f'2025-{m-1:02}' if m>1 else '2024-12'
            for fam,modelo in sorted(modelos.items()):
                historia=A.leer_historia(wb,modelo,corte); al_cierre=A.leer_historia(wb,modelo,periodo)
                anteriores={o['objeto'] for o in historia}; nuevos=[o for o in al_cierre if o['objeto'] not in anteriores]
                cobertura.append(dict(periodo=periodo,familia=fam,entrenamiento=len(historia),evaluacion=len(nuevos)))
                for o in nuevos:
                    assert o['objeto'] not in anteriores
                    try: est=A.estimar(modelo,historia,o['atributos'])
                    except ValueError as e:
                        filas.append(dict(periodo=periodo,familia=fam,ot=o['objeto'],error=str(e)));continue
                    for ind,l in est['lineas'].items():
                        observado=o['inductores'][ind]; pred=l['cantidad']; ing=(l['ingenieria'] or {}).get('cantidad')
                        f=dict(periodo=periodo,familia=fam,ot=o['objeto'],origen=o['origen'],inductor=ind,n=l['n_historia'],w=l['w'],observado=observado,atr=pred,ingenieria=ing)
                        filas.append(f);grupos[fam,ind].append(f)
    finally: wb.close()
    metricas=[]
    for (fam,ind),fs in sorted(grupos.items()):
        den=sum(abs(f['observado']) for f in fs); pares=[f for f in fs if f['ingenieria'] is not None]; den_ing=sum(abs(f['observado']) for f in pares)
        metricas.append(dict(familia=fam,inductor=ind,n=len(fs),wape_atr=100*sum(abs(f['atr']-f['observado']) for f in fs)/den if den else None,wape_ingenieria=100*sum(abs(f['ingenieria']-f['observado']) for f in pares)/den_ing if den_ing else None,n_ingenieria=len(pares)))
    return dict(libro=p.name,sha256=sha256(p.read_bytes()).hexdigest(),metodo='Corte al mes anterior, OT de evaluación no incluidas en ajuste; atributos SUPUESTOS; métricas por inductor, no por costo ni agregado de unidades heterogéneas.',cobertura=cobertura,filas=filas,metricas=metricas)

def medir():
    p=ROOT/'casos/libros/ensambladora_wip.xlsx'; t=perf_counter(); errores=B.validar(p); validacion=perf_counter()-t; assert not errores,errores
    t=perf_counter(); prev=resultados.previos(p); hechos=P.leer_conceptos(p,R.CONSUME); preparar=perf_counter()-t
    meses=[]
    for m in range(1,13):
        per=f'2025-{m:02}'; t=perf_counter(); _,_,res=R.correr(hechos,dict(PER=per,EMP='ENS'),prev); dt=perf_counter()-t
        procs=[dict(orden=o,**resultados.cuadre_proceso(v['resultado'])) for o,v in res.get('procesos',{}).items()]
        meses.append(dict(periodo=per,segundos=dt,procesos=procs))
    t=perf_counter(); r=resultados.construir(p,periodo='2025-03'); publicacion=perf_counter()-t
    from reyna_local.contrato import validar
    assert not validar(r)
    assert all('importes_presentacion' in x for x in r['procesos'])
    import resource,sys
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(libro=p.name,sha256=sha256(p.read_bytes()).hexdigest(),validacion_s=validacion,preparar_s=preparar,meses=meses,publicacion_marzo_s=publicacion,memoria_pico_proceso_MiB=rss/(1024 if sys.platform!='darwin' else 1024**2),contrato_procesos=r['procesos'])

def main():
    r=dict(atr=backtest(),medicion=medir()); path=ROOT/'docs/entrega/evidencias/K5_VALIDACION.json';path.write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');print(path); print('ATR filas:',len(r['atr']['filas']),'métricas:',len(r['atr']['metricas']));print('medición:',{k:v for k,v in r['medicion'].items() if k not in ('meses','contrato_procesos')})
if __name__=='__main__': main()
